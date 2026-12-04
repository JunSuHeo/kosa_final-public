"""Evidence pack for API specs: extra fixed excerpts next to the confirmed plan's base evidence.

The revision's source_context.evidence never changes. The pack is stored once on the spec row, pinned to the
code snapshot and a hash, and every place that resolves an evidence ID for the spec reads base and pack."""

import hashlib
import json
import logging
from pathlib import PurePosixPath
import re

import httpx
from psycopg import Error as DatabaseError

from . import source_knowledge
from .config import settings
from .repositories import MAX_MODEL_BYTES, RULE_FILES, SECRET, evidence_item, fuse, take_evidence

log = logging.getLogger(__name__)
PACK_VERSION = "api_spec_pack.v1"
MAX_ITEMS = 20
MAX_BYTES = MAX_MODEL_BYTES // 2
QUERY_CHARS = 2000
WINDOW = 16
SEEDS = 8
# One batch call for all feature queries: the timeout grows with the query count, within a fixed ceiling.
EMBED_TIMEOUT, EMBED_PER_QUERY, EMBED_MAX_TIMEOUT = 5, 1, 30


def queries(plan):
    """One search text per feature: its title and description, related flow nodes and its requirement."""
    requirements = {item["id"]: item for item in plan["requirements"]}
    for feature in plan["features"]:
        requirement = requirements.get(feature["requirement_id"], {})
        nodes = [node["title"] for node in plan["flow"]["nodes"] if feature["id"] in node["feature_ids"]]
        parts = [feature["title"], feature["description"], *nodes,
                 requirement.get("title", ""), requirement.get("description", "")]
        yield "\n".join(part for part in parts if part)[:QUERY_CHARS]


def windows(analysis):
    """The same 16-line excerpts planning_context uses, so IDs match the base evidence format."""
    found = {}
    for entry in analysis["manifest"]:
        path = entry["path"]
        if PurePosixPath(path.lower()).name in RULE_FILES:
            continue
        lines = analysis["files"][path].split("\n")
        for offset in range(0, len(lines), WINDOW):
            quote = "\n".join(lines[offset:offset + WINDOW])
            if quote.strip() and len(quote.encode()) <= 3000 and not SECRET.search(quote):
                found.setdefault(path, []).append((offset, quote, entry["sha256"]))
    return found


def folded(excerpts):
    """Case-folded paths and quotes, computed once per pack and reused for every feature query."""
    return {path: (path.casefold(), [(offset, quote.casefold()) for offset, quote, _ in items])
            for path, items in excerpts.items()}


def keyword_scores(normalized, text):
    """Word matches per excerpt (path matches count four times), as in planning_context."""
    words = {word.casefold() for word in re.findall(r"[\w]+", text) if len(word) >= 2}
    scores = {}
    for path, (folded_path, items) in normalized.items():
        path_score = sum(word in folded_path for word in words) * 4
        for offset, quote in items:
            score = path_score + sum(word in quote for word in words)
            if score:
                scores[path, offset] = score
    return scores


def ranked_paths(scores):
    best = {}
    for (path, _), score in scores.items():
        best[path] = max(score, best.get(path, 0))
    return sorted(best, key=lambda path: (-best[path], path))


def neighbours(graph, seeds):
    """One graph hop from the seed paths, strongest link first."""
    links = source_knowledge.path_links(graph)
    best = {}
    for seed in seeds:
        for other, weight in links.get(seed, {}).items():
            if other not in seeds:
                best[other] = max(weight, best.get(other, 0))
    return sorted(best, key=lambda path: (-best[path], path))


def vector_graph(c, snapshot_id, graph, vector, base_paths):
    """Replaceable retriever: the best-matching source files (one chunk each, rule files excluded) plus one
    graph hop as in the knowledge search, then neighbours of the base evidence files.

    Takes an already embedded query; returns ranked paths and the matched chunks as (path, character offset)."""
    found = source_knowledge.vector_paths(c, snapshot_id, vector, RULE_FILES)
    top = list(found)[:source_knowledge.MAX_HITS]
    paths = list(dict.fromkeys([*source_knowledge.related_paths(graph, top), *neighbours(graph, base_paths)]))
    return paths, [(path, found[path]) for path in top]


RETRIEVER = vector_graph


def knowledge_index(c, snapshot):
    if snapshot["analysis"].get("knowledge_status") != "ready":
        return None
    with c.transaction():
        if not c.execute("SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS present").fetchone()["present"]:
            return None
        return c.execute("SELECT graph, embedding_model FROM studio_source_knowledge WHERE snapshot_id=%s",
                         (snapshot["id"],)).fetchone()


def embedded(index, texts):
    """Query vectors, or None (keyword_graph). Called with no connection open, like planning_vector."""
    if not index or not settings().source_embedding_url:
        return None
    timeout = min(EMBED_TIMEOUT + EMBED_PER_QUERY * len(texts), EMBED_MAX_TIMEOUT)
    try:
        return source_knowledge.embed(index["embedding_model"], texts, timeout)
    except (source_knowledge.KnowledgeError, httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        log.warning("api_spec_pack_fallback reason=embedding type=%s queries=%s", type(exc).__name__, len(texts))
        return None


def hit_windows(files, chunks):
    """Excerpt offsets covered by each matched chunk (path, character offset), best chunk first."""
    rank = {}
    for position, (path, start) in enumerate(chunks):
        if path not in files:
            continue
        first = files[path][:start].count("\n")
        last = files[path][:start + source_knowledge.CHUNK_CHARS].count("\n")
        for offset in range(first // WINDOW * WINDOW, last + 1, WINDOW):
            rank.setdefault((path, offset), position)
    return rank


def digest(evidence):
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def build(connect, snapshot, plan, texts=None, version=PACK_VERSION):
    """Select at most MAX_ITEMS excerpts within MAX_BYTES, three per file, none already in the base evidence.

    texts are the search texts (default: one per feature, queries) and version is recorded on the pack, so the
    implementation plan and role review packs (stage_evidence) reuse this retriever, limits and fallbacks.

    vector_graph needs the knowledge index, the embedding server and at least one code candidate; otherwise
    keyword_graph (with the index), then keyword. A plan without features is not searched: "none", empty pack.
    The queries are embedded between two connections, so no transaction or lock is held during the call."""
    base = plan["source_context"]["evidence"]
    base_ids = {item["id"] for item in base}
    base_paths = list(dict.fromkeys(item["path"] for item in base))
    excerpts = windows(snapshot["analysis"])
    texts = list(queries(plan)) if texts is None else texts
    if not texts:
        return {"version": version, "snapshot_id": str(snapshot["id"]), "retrieval": "none",
                "evidence": [], "hash": digest([])}
    normalized = folded(excerpts)
    scores = [keyword_scores(normalized, text) for text in texts]
    with connect() as c:
        index = knowledge_index(c, snapshot)
    vectors = embedded(index, texts)
    rankings, chunks, retrieval = None, [], "keyword"
    if vectors:
        try:
            with connect() as c:
                found = [RETRIEVER(c, snapshot["id"], index["graph"], vector, base_paths) for vector in vectors]
            chunks = [chunk for _, hits in found for chunk in hits]
            # A candidate must add something: a file with an excerpt the base evidence does not already hold.
            if any(any(evidence_item(snapshot, path, offset, quote, sha)["id"] not in base_ids
                       for offset, quote, sha in excerpts.get(path, ())) for path in {path for path, _ in chunks}):
                rankings, retrieval = [paths for paths, _ in found], "vector_graph"
            else:  # as in planning (hybrid_evidence): no new code candidate from the vectors means keyword_graph
                log.warning("api_spec_pack_fallback reason=no_code_candidates queries=%s", len(texts))
                chunks = []
        except (source_knowledge.KnowledgeError, DatabaseError, KeyError, TypeError, ValueError) as exc:
            log.warning("api_spec_pack_fallback reason=vector_query type=%s", type(exc).__name__)
            rankings, chunks = None, []
    if rankings is None and index:
        retrieval = "keyword_graph"
        rankings = []
        for score in scores:
            paths = ranked_paths(score)
            seeds = {*paths[:SEEDS], *base_paths}
            rankings.append(list(dict.fromkeys([*paths, *neighbours(index["graph"], seeds)])))
    if rankings is None:
        rankings = [ranked_paths(score) for score in scores]
    hits = hit_windows(snapshot["analysis"]["files"], chunks)
    best = {}
    for score in scores:
        for key, value in score.items():
            best[key] = max(value, best.get(key, 0))
    ordered = []
    for path in fuse(*rankings):
        for offset, quote, sha in sorted(excerpts.get(path, []), key=lambda item: (
                (path, item[0]) not in hits, hits.get((path, item[0]), 0), -best.get((path, item[0]), 0), item[0])):
            if evidence_item(snapshot, path, offset, quote, sha)["id"] not in base_ids:
                ordered.append((path, offset, quote, sha))
    evidence, _ = take_evidence(snapshot, ordered, MAX_BYTES, MAX_ITEMS)
    return {"version": version, "snapshot_id": str(snapshot["id"]), "retrieval": retrieval,
            "evidence": evidence, "hash": digest(evidence)}


def matches(pack, source_context):
    """The pack belongs to the plan's code snapshot and is unchanged since it was stored."""
    return (pack.get("snapshot_id") == (source_context or {}).get("snapshot_id")
            and pack.get("hash") == digest(pack.get("evidence")))


def fixed(pack, snapshot):
    """Every pack excerpt is exactly the window of the pinned code snapshot it claims: path, file hash,
    line range, quote and ID are rebuilt from the stored analysis and must be equal."""
    analysis = snapshot["analysis"]
    hashes = {entry["path"]: entry["sha256"] for entry in analysis["manifest"]}
    try:
        for item in pack["evidence"]:
            path, offset = item["path"], item["start_line"] - 1
            if path not in hashes or path not in analysis["files"] or not isinstance(offset, int) or offset < 0:
                return False
            lines = analysis["files"][path].split("\n")
            quote = "\n".join(lines[offset:offset + WINDOW])
            # Past the end of the file the window is empty and would rebuild to the same empty item.
            if offset >= len(lines) or not quote.strip() or evidence_item(snapshot, path, offset, quote, hashes[path]) != item:
                return False
    except (KeyError, TypeError, AttributeError):
        return False
    return True


def merge(source_context, pack):
    """Base evidence followed by the pack's; the stored revision is not modified."""
    if not pack:
        return source_context
    return {**source_context, "evidence": [*source_context["evidence"], *pack["evidence"]]}
