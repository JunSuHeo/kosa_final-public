"""Evidence pack for API specs: extra fixed excerpts next to the confirmed plan's base evidence.

The revision's source_context.evidence never changes. The pack is stored once on the spec row, pinned to the
code snapshot and a hash, and every place that resolves an evidence ID for the spec reads base and pack."""

import hashlib
import json
from pathlib import PurePosixPath
import re

import httpx
from psycopg import Error as DatabaseError

from . import source_knowledge
from .config import settings
from .repositories import MAX_MODEL_BYTES, RULE_FILES, SECRET, evidence_item, fuse, take_evidence

PACK_VERSION = "api_spec_pack.v1"
MAX_ITEMS = 20
MAX_BYTES = MAX_MODEL_BYTES // 2
QUERY_CHARS = 2000
WINDOW = 16
SEEDS = 8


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


def keyword_scores(excerpts, text):
    """Word matches per excerpt (path matches count four times), as in planning_context."""
    words = {word.casefold() for word in re.findall(r"[\w]+", text) if len(word) >= 2}
    scores = {}
    for path, items in excerpts.items():
        path_score = sum(word in path.casefold() for word in words) * 4
        for offset, quote, _ in items:
            score = path_score + sum(word in quote.casefold() for word in words)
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


def vector_graph(c, snapshot_id, graph, text, base_paths):
    """Replaceable retriever: pgvector hits plus one graph hop, then neighbours of the base evidence files.

    Returns ranked paths and the matched source chunks as (path, body)."""
    hits, related = source_knowledge.search(c, snapshot_id, text)
    paths = list(dict.fromkeys([*related, *neighbours(graph, base_paths)]))
    return paths, [(hit["source_ref"], hit["body"]) for hit in hits if hit["kind"] == "source"]


RETRIEVER = vector_graph


def knowledge_index(c, snapshot):
    if snapshot["analysis"].get("knowledge_status") != "ready":
        return None
    with c.transaction():
        if not c.execute("SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS present").fetchone()["present"]:
            return None
        return c.execute("SELECT graph FROM studio_source_knowledge WHERE snapshot_id=%s", (snapshot["id"],)).fetchone()


def hit_windows(files, chunks):
    """Excerpt offsets covered by each matched chunk, best chunk first."""
    rank = {}
    for position, (path, body) in enumerate(chunks):
        text = body.split("\n", 2)[-1]  # drop the "path\nsymbols\n" prefix added for embedding
        start = files.get(path, "").find(text) if text else -1
        if start < 0:
            continue
        first = files[path][:start].count("\n")
        for offset in range(first // WINDOW * WINDOW, first + text.count("\n") + 1, WINDOW):
            rank.setdefault((path, offset), position)
    return rank


def digest(evidence):
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def build(c, snapshot, plan):
    """Select at most MAX_ITEMS excerpts within MAX_BYTES, three per file, none already in the base evidence.

    vector_graph needs the knowledge index and the embedding server; otherwise keyword_graph, then keyword."""
    base = plan["source_context"]["evidence"]
    base_ids = {item["id"] for item in base}
    base_paths = list(dict.fromkeys(item["path"] for item in base))
    excerpts = windows(snapshot["analysis"])
    texts = list(queries(plan))
    scores = [keyword_scores(excerpts, text) for text in texts]
    index = knowledge_index(c, snapshot)
    rankings, chunks, retrieval = None, [], "keyword"
    if index and settings().source_embedding_url:
        try:
            found = [RETRIEVER(c, snapshot["id"], index["graph"], text, base_paths) for text in texts]
            rankings = [paths for paths, _ in found]
            chunks = [chunk for _, hits in found for chunk in hits]
            retrieval = "vector_graph"
        except (source_knowledge.KnowledgeError, DatabaseError, httpx.HTTPError, KeyError, TypeError, ValueError):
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
    return {"version": PACK_VERSION, "snapshot_id": str(snapshot["id"]), "retrieval": retrieval,
            "evidence": evidence, "hash": digest(evidence)}


def matches(pack, source_context):
    """The pack belongs to the plan's code snapshot and is unchanged since it was stored."""
    return (pack.get("snapshot_id") == (source_context or {}).get("snapshot_id")
            and pack.get("hash") == digest(pack.get("evidence")))


def merge(source_context, pack):
    """Base evidence followed by the pack's; the stored revision is not modified."""
    if not pack:
        return source_context
    return {**source_context, "evidence": [*source_context["evidence"], *pack["evidence"]]}
