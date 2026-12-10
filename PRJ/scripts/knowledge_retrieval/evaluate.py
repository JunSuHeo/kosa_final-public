"""Offline retrieval evaluation for Studio source knowledge (golden.json).

Calls the product retrieval code unchanged and reports recall@5/@10 and MRR per case,
overall, per repository, per golden version and for the needs_graph subsets.

Strategies (add one by registering a function in STRATEGIES):
  keyword        repositories.planning_context without a DB connection (keyword ranking only)
  keyword_graph  repositories.planning_context with the knowledge graph (-2 neighbour boost)
  vector_graph   source_knowledge.search (pgvector top hits + one graph hop), the knowledge search API path
  vector_graph_v4  the same on the knowledge-v4 snapshot (edges must keep the v3 order)
  hybrid         planning_context with SOURCE_HYBRID_RETRIEVAL (keyword + pgvector RRF + weighted two-hop graph)
  hybrid_tests   hybrid with test files after production code (DEMOTE_TESTS)
  hybrid_tests_nokw  hybrid_tests without the keyword list in the fusion (FUSE_KEYWORD=False)
  vector         embedding search only: no keyword vote, no graph expansion, keyword-ordered filler dropped
  hybrid_tests_nograph  hybrid_tests without the graph expansion only
  hybrid_tests_fb_keyword, hybrid_tests_fb_keyword_graph
                 the product default's fallbacks: no knowledge index (keyword) and no request vector (keyword_graph)
  ai_perf_keyword  feat/ai-perf-retrieval planning_context (ai_perf_keyword.py) with the knowledge graph
  tune_kw{1|0.5|0}_gw{0.5|1}_d{20|40}
                 hybrid_tests with the keyword vote weight, GRAPH_WEIGHT and RRF_DEPTH set (tuning grid)
  llm_vote_w{0.5|1|2}
                 hybrid_tests plus a stored LLM file pick as one more fused ranking (KNOWLEDGE_EVAL_LLM_PICKS)
  hybrid_aiperf[_fb_keyword|_fb_keyword_graph]
                 hybrid_tests and its fallbacks with the ai_perf_keyword scores as the keyword list and chunk scores
  fuse_*         llm_vote_w2 with one or more fusion rules changed (FUSION, docs/retrieval-miss-fusion-preregistration.md)
  rerank_*       llm_vote_w2 with the last fusion's top candidates reordered by a stored LLM rerank (RERANK,
                 KNOWLEDGE_EVAL_RERANKS from content_rerank.py export, docs/retrieval-content-rerank-preregistration.md);
                 rerank_fill and rerank_fill_repeat go through the product planning_rerank with the stored answers;
                 rerank_fill40 the same with 40 candidates (docs/retrieval-rerank-top40-preregistration.md);
                 rerank_twice_* merge rerank_fill's answer with a second stored answer for the same candidates
                 (docs/retrieval-rerank-twice-preregistration.md)
recall@bundle is recall over the whole de-duplicated evidence path list (the evidence bundle), precision@bundle the
share of bundle files that are expected; each score keeps the whole bundle order ("bundle"), and each case keeps the
full keyword/vector/graph/LLM pick rankings of the last fusion per strategy ("retrievers"). ndcg@10 uses
binary relevance. --golden PATH selects another golden file; "comparisons" holds paired bootstrap differences.
Each strategy is also scored as "<name>:no_rules": the same ranking without RULE_FILES (README,
AGENTS.md, package.json...), which planning_context always ranks first regardless of the request.

Run from PRJ/backend against an isolated pgvector DB (never the service DB):
  docker compose -f ../scripts/knowledge_retrieval/compose.yaml up -d --wait
  uv run --frozen python ../scripts/knowledge_retrieval/evaluate.py \\
      --database-url postgresql://studio:studio@127.0.0.1:54341/studio_knowledge_eval \\
      --repos-root /abs/scratch/repos --graphify /abs/graphify-venv/bin/graphify \\
      --embedding-url http://127.0.0.1:11434 --embedding-model embeddinggemma
  docker compose -f ../scripts/knowledge_retrieval/compose.yaml down
"""

import argparse
from datetime import datetime, timezone
import json
import os
import random
from pathlib import Path
import subprocess
import sys
from math import log2

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
GOLDEN = HERE / "golden.json"
OUT = HERE.parents[1] / ".research" / "knowledge-retrieval"
OWNER = "knowledge-eval"
METRICS = ("recall@5", "recall@10", "mrr", "recall@bundle", "ndcg@10", "precision@bundle", "bundle_files")
BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED = 10_000, 20261207
COMPARISONS = (("hybrid_tests", "keyword"), ("hybrid_tests", "vector"), ("hybrid_tests", "hybrid_tests_nograph"))


# ---------- metrics (pure) ----------

def recall_at(ranked, expected, k):
    return len(set(ranked[:k]) & set(expected)) / len(expected)


def reciprocal_rank(ranked, expected):
    for rank, path in enumerate(ranked, 1):
        if path in expected:
            return 1 / rank
    return 0.0


def ndcg_at(ranked, expected, k):
    """Binary relevance: DCG of the top k over the DCG of an ideal ranking."""
    dcg = sum(1 / log2(rank + 1) for rank, path in enumerate(ranked[:k], 1) if path in expected)
    return dcg / sum(1 / log2(rank + 1) for rank in range(1, min(len(expected), k) + 1))


def score(ranked, expected):
    ranked = list(dict.fromkeys(ranked))
    hits = len(set(ranked) & set(expected))
    return {"recall@5": recall_at(ranked, expected, 5), "recall@10": recall_at(ranked, expected, 10),
            "mrr": reciprocal_rank(ranked, expected), "recall@bundle": recall_at(ranked, expected, len(ranked)),
            "ndcg@10": ndcg_at(ranked, expected, 10), "precision@bundle": hits / len(ranked) if ranked else 0.0,
            "bundle_files": len(ranked), "ranked": ranked[:10], "bundle": ranked}


def paired_bootstrap(first, second, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """Mean of first - second per case with a 95% percentile interval over case resamples (with replacement)."""
    diffs = [a - b for a, b in zip(first, second)]
    rng = random.Random(seed)
    count = len(diffs)
    means = sorted(sum(map(diffs.__getitem__, rng.choices(range(count), k=count))) / count for _ in range(resamples))
    return {"n": count, "mean": sum(diffs) / count, "lo": means[int(resamples * 0.025)],
            "hi": means[int(resamples * 0.975) - 1]}


def cluster_bootstrap(first, second, groups, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """Mean of first - second per case with a 95% interval that resamples whole groups (repos) with replacement
    and keeps every case of each drawn group (docs/retrieval-golden-v4-preregistration.md)."""
    by_group = {}
    for a, b, group in zip(first, second, groups):
        by_group.setdefault(group, []).append(a - b)
    names = sorted(by_group)
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        drawn = [d for name in rng.choices(names, k=len(names)) for d in by_group[name]]
        means.append(sum(drawn) / len(drawn))
    means.sort()
    diffs = [d for name in names for d in by_group[name]]
    return {"groups": len(names), "n": len(diffs), "mean": sum(diffs) / len(diffs),
            "lo": means[int(resamples * 0.025)], "hi": means[int(resamples * 0.975) - 1],
            "groups_positive": sum(sum(v) > 0 for v in by_group.values()),
            "groups_zero": sum(sum(v) == 0 for v in by_group.values()),
            "groups_negative": sum(sum(v) < 0 for v in by_group.values())}


def compare(cases, metric="recall@bundle"):
    """Paired bootstrap of each COMPARISONS pair that was run, for all cases, each repo and the mes-* repos pooled."""
    subsets = {"all": cases}
    subsets.update({"repo:" + repo: [c for c in cases if c["repo"] == repo] for repo in dict.fromkeys(c["repo"] for c in cases)})
    if any(c["repo"].startswith("mes-") for c in cases):
        subsets["mes-pooled"] = [c for c in cases if c["repo"].startswith("mes-")]
    result = {}
    for left, right in COMPARISONS:
        if not all(left in c["strategies"] and right in c["strategies"] for c in cases):
            continue
        result[f"{left}-{right}"] = {name: {"metric": metric, **paired_bootstrap(
            [c["strategies"][left][metric] for c in rows], [c["strategies"][right][metric] for c in rows])}
            for name, rows in subsets.items() if rows}
    return result


def comparisons_markdown(comparisons):
    lines = ["| 비교 | 범위 | n | 평균 차이 | 95% 구간 |", "| --- | --- | --- | --- | --- |"]
    for pair, subsets in comparisons.items():
        for subset, row in subsets.items():
            lines.append(f"| {pair} | {subset} | {row['n']} | {row['mean']:+.3f} | [{row['lo']:+.3f}, {row['hi']:+.3f}] |")
    return "\n".join(lines)


def without_rule_files(ranked, rule_files):
    """planning_context always puts each rule file (README, AGENTS.md, package.json...) first; drop them."""
    return [path for path in ranked if path.rsplit("/", 1)[-1].casefold() not in rule_files]


def summarize(cases):
    """Mean metrics per strategy for all cases, needs_graph true/false and each repository."""
    subsets = {"all": cases, "needs_graph": [c for c in cases if c["needs_graph"]],
               "no_graph": [c for c in cases if not c["needs_graph"]]}
    versions = sorted({c.get("version", 1) for c in cases})
    if len(versions) > 1:  # golden cases carry the version that added them (default 1)
        for version in versions:
            subsets[f"version:{version}"] = [c for c in cases if c.get("version", 1) == version]
    for repo in dict.fromkeys(c["repo"] for c in cases):
        subsets["repo:" + repo] = [c for c in cases if c["repo"] == repo]
    strategies = list(dict.fromkeys(name for c in cases for name in c["strategies"]))
    summary = {}
    for name in strategies:
        summary[name] = {}
        for subset, rows in subsets.items():
            rows = [c["strategies"][name] for c in rows if name in c["strategies"]]
            if rows:
                summary[name][subset] = {"n": len(rows), **{m: round(sum(r[m] for r in rows) / len(rows), 4)
                                                            for m in METRICS}}
    return summary


def markdown(summary):
    lines = ["| 전략 | 범위 | n | recall@5 | recall@10 | MRR | recall@bundle | nDCG@10 | precision@bundle | 묶음 파일 수 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, subsets in summary.items():
        for subset, row in subsets.items():
            lines.append(f"| {name} | {subset} | {row['n']} | {row['recall@5']:.3f} | {row['recall@10']:.3f} | {row['mrr']:.3f} "
                         f"| {row['recall@bundle']:.3f} | {row['ndcg@10']:.3f} | {row['precision@bundle']:.3f} | {row['bundle_files']:.1f} |")
    return "\n".join(lines)


def validate_golden(golden):
    errors = []
    repos = {repo["id"] for repo in golden["repos"]}
    for repo in golden["repos"]:
        if len(repo.get("commit", "")) != 40:
            errors.append(f"{repo['id']}: commit must be a full SHA")
    seen = set()
    for case in golden["cases"]:
        if case["id"] in seen:
            errors.append(f"{case['id']}: duplicate id")
        seen.add(case["id"])
        if case["repo"] not in repos:
            errors.append(f"{case['id']}: unknown repo")
        if not case["request"].strip() or not case["expected_paths"]:
            errors.append(f"{case['id']}: request and expected_paths are required")
        if len(set(case["expected_paths"])) != len(case["expected_paths"]):
            errors.append(f"{case['id']}: duplicate expected path")
        if not isinstance(case["needs_graph"], bool):
            errors.append(f"{case['id']}: needs_graph must be a boolean")
        version = case.get("version", 1)
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            errors.append(f"{case['id']}: version must be a positive integer")
    return errors


# ---------- strategies (product code, unchanged) ----------

def keyword(ctx, request):
    from app.config import settings
    from app.repositories import planning_context
    settings().source_hybrid_retrieval = False
    return [item["path"] for item in planning_context(ctx["source"], ctx["snapshot"], request)["evidence"]]


def keyword_graph(ctx, request):
    from app.config import settings
    from app.repositories import planning_context
    settings().source_hybrid_retrieval = False
    return [item["path"] for item in planning_context(ctx["source"], ctx["snapshot"], request, ctx["c"])["evidence"]]


def vector_graph(ctx, request):
    from app import source_knowledge
    _, related = source_knowledge.search(ctx["c"], ctx["snapshot"]["id"], request)
    return related


def hybrid_variant(fuse_keyword, demote_tests):
    def strategy(ctx, request):
        from app import repositories
        from app.config import settings
        settings().source_hybrid_retrieval = True
        repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS = fuse_keyword, demote_tests
        return hybrid(ctx, request)
    return strategy


def hybrid(ctx, request, picks=None, rerank=None):
    from app.repositories import planning_context
    context = planning_context(ctx["source"], ctx["snapshot"], request, ctx["c"], picks=picks, rerank=rerank)
    if context["retrieval"] != "hybrid":  # a silent fallback would understate the strategy
        raise RuntimeError("retrieval fell back to " + context["retrieval"])
    return [item["path"] for item in context["evidence"]]


def patched_hybrid(vector_only, graph):
    """hybrid_tests with module state patched only for the call: vector_only drops the keyword vote, graph=False drops expansion."""
    def strategy(ctx, request):
        from app import repositories, source_knowledge
        from app.config import settings
        settings().source_hybrid_retrieval = True
        saved = repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS, source_knowledge.expand, source_knowledge.vector_paths
        hits = {}

        def record(*args, **kwargs):
            hits.update(saved[3](*args, **kwargs))
            return hits

        repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS = not vector_only, True
        if not graph:
            source_knowledge.expand = lambda *args, **kwargs: {}
        if vector_only:
            source_knowledge.vector_paths = record
        try:
            paths = hybrid(ctx, request)
        finally:
            repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS, source_knowledge.expand, source_knowledge.vector_paths = saved
        if vector_only:  # keep vector hits and the always-on rule files; drop the keyword-ordered filler after them
            paths = [p for p in paths if p in hits or p.rsplit("/", 1)[-1].casefold() in repositories.RULE_FILES]
        return paths
    return strategy


def index_of(ctx, analysis, seed_paths):
    """The knowledge index row planning_context reads (graph, embedding_model)."""
    if ctx["c"] is None or analysis.get("knowledge_status") != "ready" or not seed_paths and not ctx.get("hybrid"):
        return None
    with ctx["c"].transaction():
        return ctx["c"].execute("SELECT graph, embedding_model FROM studio_source_knowledge WHERE snapshot_id=%s",
                                (ctx["snapshot"]["id"],)).fetchone()


def ai_perf_keyword(ctx, request):
    import ai_perf_keyword as ai
    from app import source_knowledge
    from app.config import settings
    from app.repositories import RULE_FILES, SECRET, take_evidence
    settings().source_hybrid_retrieval = False
    analysis = ctx["snapshot"]["analysis"]
    chunks, seed_paths = ai.score_chunks(analysis, request, RULE_FILES, SECRET)
    index = index_of(ctx, analysis, seed_paths)
    neighbors = set()
    if index:
        seeds = sorted(seed_paths, key=lambda path: (-seed_paths[path], path))[:8]
        neighbors = set(source_knowledge.related_paths(index["graph"], seeds)) - set(seeds)
    evidence, _ = take_evidence(ctx["snapshot"], ai.planning_order(chunks, neighbors))
    return [item["path"] for item in evidence]


def fallback_variant(scoring, expect):
    """hybrid_tests (scoring "product") or hybrid_aiperf (scoring "ai_perf"), forced onto one retrieval path."""
    def strategy(ctx, request):
        import ai_perf_keyword as ai
        from app import repositories
        from app.config import settings
        settings().source_hybrid_retrieval = True
        repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS = True, True
        ctx = {**ctx, "hybrid": True, "c": None if expect == "keyword" else ctx["c"]}
        vector = None if expect == "keyword_graph" else repositories.EMBED
        if scoring == "product":
            context = repositories.planning_context(ctx["source"], ctx["snapshot"], request, ctx["c"], vector)
            retrieval, evidence = context["retrieval"], context["evidence"]
        else:
            analysis = ctx["snapshot"]["analysis"]
            chunks, seed_paths = ai.score_chunks(analysis, request, repositories.RULE_FILES, repositories.SECRET)
            evidence, retrieval = repositories.hybrid_evidence(
                ctx["snapshot"], [chunk[:5] for chunk in chunks], seed_paths, request,
                index_of(ctx, analysis, seed_paths), ctx["c"], vector)
        if retrieval != expect:  # a silent fallback would mislabel the strategy
            raise RuntimeError("retrieval was " + retrieval)
        return [item["path"] for item in evidence]
    return strategy


def tuned(keyword_weight, graph_weight, rrf_depth):
    """hybrid_tests with KEYWORD_WEIGHT (0 drops the vote), GRAPH_WEIGHT and RRF_DEPTH patched only for the call."""
    def strategy(ctx, request):
        from app import repositories
        from app.config import settings
        settings().source_hybrid_retrieval = True
        names = "KEYWORD_WEIGHT", "GRAPH_WEIGHT", "RRF_DEPTH", "FUSE_KEYWORD", "DEMOTE_TESTS"
        saved = [getattr(repositories, name) for name in names]
        for name, value in zip(names, (keyword_weight, graph_weight, rrf_depth, keyword_weight > 0, True)):
            setattr(repositories, name, value)
        try:
            return hybrid(ctx, request)
        finally:
            for name, value in zip(names, saved):
                setattr(repositories, name, value)
    return strategy


# docs/retrieval-tuning-llm-compare-preregistration.md: tune_kw1_gw0.5_d20 was the product default until 2026-12-07;
# the grid chose tune_kw0.5_gw0.5_d20, now hybrid_tests (KEYWORD_WEIGHT 0.5)
TUNING = {f"tune_kw{kw}_gw{gw}_d{depth}": tuned(kw, gw, depth)
          for kw in (1, 0.5, 0) for gw in (0.5, 1) for depth in (20, 40)}

def llm_vote(weight):
    """hybrid_tests with a stored LLM file pick (KNOWLEDGE_EVAL_LLM_PICKS: JSON {request: [paths]}) passed to the
    product planning_context, which adds it to both fusions with LLM_PICK_WEIGHT (set to weight for the call).
    hybrid() refuses a fallback, so this matches the earlier simulation that appended the pick to every fuse call."""
    def strategy(ctx, request, rerank=None):
        from app import repositories
        from app.config import settings
        settings().source_hybrid_retrieval = True
        picks = json.loads(Path(os.environ["KNOWLEDGE_EVAL_LLM_PICKS"]).read_text(encoding="utf-8"))[request]
        saved = repositories.LLM_PICK_WEIGHT, repositories.DEMOTE_TESTS
        repositories.LLM_PICK_WEIGHT, repositories.DEMOTE_TESTS = weight, True
        try:
            return hybrid(ctx, request, picks, rerank)
        finally:
            repositories.LLM_PICK_WEIGHT, repositories.DEMOTE_TESTS = saved
    return strategy


# docs/retrieval-tuning-llm-compare-preregistration.md section 3
LLM_VOTE = {f"llm_vote_w{weight}": llm_vote(weight) for weight in (0.5, 1, 2)}

# ranking order of the last fuse call; the fifth is the extra ranking (fuse_nb*: pick neighbours, rerank_vote*: the rerank)
RETRIEVERS = ("keyword", "vector", "graph", "llm_pick", "llm_pick_neighbors")
FUSE_CALLS = []  # rankings of each fuse call in the running strategy; run() keeps the last one per case and strategy


def recording(fuse):
    """repositories.fuse that also appends its rankings to FUSE_CALLS."""
    def wrapper(*rankings, weights=None):
        FUSE_CALLS.append(rankings)
        return fuse(*rankings, weights=weights)
    return wrapper


def in_scope(path, analysis_paths):
    return not analysis_paths or any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in analysis_paths)


def fusion(cap=None, decay=None, keep=0, scope=None, neighbors=None):
    """llm_vote_w2 with fusion rules changed only for the call (docs/retrieval-miss-fusion-preregistration.md).

    cap: only the first cap picks vote. decay: the pick at rank r votes with LLM_PICK_WEIGHT * decay**r.
    scope: picks outside the source's analysis_paths vote with LLM_PICK_WEIGHT * scope. neighbors: one-hop graph
    neighbours of the picks (seed weight 1/rank) vote in the last fusion as one more ranking with this weight.
    keep: hybrid_tests' first keep code files take slots inside the final top 10 code files (after the first 10 - keep)."""
    def strategy(ctx, request):
        from app import repositories, source_knowledge
        from app.config import settings
        settings().source_hybrid_retrieval = True
        picks = json.loads(Path(os.environ["KNOWLEDGE_EVAL_LLM_PICKS"]).read_text(encoding="utf-8"))[request][:cap]
        names = "LLM_PICK_WEIGHT", "DEMOTE_TESTS", "FUSE_KEYWORD"
        saved = [getattr(repositories, name) for name in names]
        saved_fuse, saved_expand = repositories.fuse, source_knowledge.expand
        files = ctx["snapshot"]["analysis"]["files"]
        analysis_paths = ctx["source"].get("analysis_paths") or []
        state = {"links": None}

        def expand(graph, seeds, hops=2, links=None):
            state["links"] = links if links is not None else source_knowledge.path_links(graph)
            return saved_expand(graph, seeds, hops, links)

        def fuse(*rankings, weights=None):
            weights = list(weights or [1] * len(rankings))
            final = state["links"] is not None  # hybrid_evidence fuses once before and once after the graph expansion
            if neighbors and final and picks:
                seeds = {path: 1 / (rank + 1) for rank, path in enumerate(picks)}
                reach = saved_expand(None, seeds, hops=1, links=state["links"])
                near = [path for path in sorted(reach, key=lambda path: (-reach[path], path)) if path not in seeds
                        and path in files and path.rsplit("/", 1)[-1].casefold() not in repositories.RULE_FILES]
                rankings, weights = (*rankings, near), [*weights, neighbors]
            FUSE_CALLS.append(rankings)
            scores = {}
            for ranking, weight in zip(rankings, weights):
                for rank, path in enumerate(ranking[:repositories.RRF_DEPTH]):
                    vote = weight
                    if ranking is picks:
                        vote *= decay ** rank if decay else 1
                        vote *= scope if scope is not None and not in_scope(path, analysis_paths) else 1
                    scores[path] = scores.get(path, 0) + vote / (repositories.RRF_K + rank + 1)
            order = sorted(scores, key=lambda path: (-scores[path], path))
            if keep and final:  # count only code files: picks may name rule files, which never take a bundle slot here
                code = [path for path in order if path in files
                        and path.rsplit("/", 1)[-1].casefold() not in repositories.RULE_FILES]
                head = code[:10 - keep]
                slots = [path for path in reserved if path not in head]
                order = head + slots + [path for path in order if path not in head and path not in slots]
            return order

        repositories.LLM_PICK_WEIGHT, repositories.DEMOTE_TESTS, repositories.FUSE_KEYWORD = 2, True, True
        try:
            reserved = []
            if keep:  # hybrid_tests' own order, before the patched fusion is installed
                reserved = [path for path in dict.fromkeys(hybrid(ctx, request))
                            if path.rsplit("/", 1)[-1].casefold() not in repositories.RULE_FILES][:keep]
            del FUSE_CALLS[:]
            repositories.fuse, source_knowledge.expand = fuse, expand
            return hybrid(ctx, request, picks)
        finally:
            repositories.fuse, source_knowledge.expand = saved_fuse, saved_expand
            for name, value in zip(names, saved):
                setattr(repositories, name, value)
    return strategy


# docs/retrieval-miss-fusion-preregistration.md: candidates against llm_vote_w2 (the product default since PR #89)
FUSION = {
    "fuse_cap8": fusion(cap=8), "fuse_cap12": fusion(cap=12),
    "fuse_decay0.9": fusion(decay=0.9), "fuse_decay0.8": fusion(decay=0.8),
    "fuse_keep3": fusion(keep=3), "fuse_keep5": fusion(keep=5),
    "fuse_scope0.25": fusion(scope=0.25),
    "fuse_nb0.5": fusion(neighbors=0.5), "fuse_nb1": fusion(neighbors=1),
    "fuse_cap12_keep3": fusion(cap=12, keep=3), "fuse_decay0.9_keep3": fusion(decay=0.9, keep=3),
    "fuse_cap12_scope0.25": fusion(cap=12, scope=0.25),
    "fuse_cap12_keep3_scope0.25_nb0.5": fusion(cap=12, keep=3, scope=0.25, neighbors=0.5),
    "fuse_decay0.9_keep3_scope0.25_nb0.5": fusion(decay=0.9, keep=3, scope=0.25, neighbors=0.5),
}

RERANKS = {}  # KNOWLEDGE_EVAL_RERANKS path -> parsed file


def rerank(source, mode, weight=None):
    """llm_vote_w2 whose last fusion is reordered by a stored LLM rerank of its top candidates
    (docs/retrieval-content-rerank-preregistration.md). KNOWLEDGE_EVAL_RERANKS: content_rerank.py export,
    {source: {request: {"candidates": [...], "ranking": [...] or null}}}. The live candidates (analysed, non-rule
    paths of the last fusion, first len(candidates)) must equal the stored ones. mode "fill": the reranked candidates
    first, then the rest of the fusion order. mode "vote": the reranked list votes in the last fusion with weight.
    A failed call (ranking null) keeps llm_vote_w2's order, as a product fallback would."""
    def strategy(ctx, request):
        from app import repositories, source_knowledge
        path = os.environ["KNOWLEDGE_EVAL_RERANKS"]
        if path not in RERANKS:
            RERANKS[path] = json.loads(Path(path).read_text(encoding="utf-8"))
        stored = RERANKS[path][source][request]
        saved_fuse, saved_expand = repositories.fuse, source_knowledge.expand
        files = ctx["snapshot"]["analysis"]["files"]
        state = {"final": False}

        def expand(*args, **kwargs):
            state["final"] = True  # hybrid_evidence fuses once before and once after the graph expansion
            return saved_expand(*args, **kwargs)

        def fuse(*rankings, weights=None):
            order = saved_fuse(*rankings, weights=weights)
            if not state["final"] or stored["ranking"] is None:
                return order
            live = [p for p in order if p in files and p.rsplit("/", 1)[-1].casefold() not in repositories.RULE_FILES]
            if live[:len(stored["candidates"])] != stored["candidates"]:
                raise RuntimeError("rerank candidates differ from the live fusion")
            ranking = stored["ranking"]
            if mode == "fill":
                return [*ranking, *(p for p in order if p not in set(ranking))]
            return saved_fuse(*rankings, ranking, weights=[*(weights or [1] * len(rankings)), weight])

        repositories.fuse, source_knowledge.expand = fuse, expand
        try:
            return LLM_VOTE["llm_vote_w2"](ctx, request)
        finally:
            repositories.fuse, source_knowledge.expand = saved_fuse, saved_expand
    return strategy


TWICE_UNION_K = 10  # docs/retrieval-rerank-twice-preregistration.md


def merge_rankings(first, second, rule):
    """Two full rankings of the same candidates as one (docs/retrieval-rerank-twice-preregistration.md); ties keep
    the first order. rrf: RRF_K reciprocal ranks summed; mean: ranks summed; union: the first answer's top
    TWICE_UNION_K, then the second answer's top TWICE_UNION_K not yet taken, then the rest in the first order."""
    from app.repositories import RRF_K
    one, two = {p: i for i, p in enumerate(first)}, {p: i for i, p in enumerate(second)}
    if rule == "union":
        top = list(dict.fromkeys([*first[:TWICE_UNION_K], *second[:TWICE_UNION_K]]))
        return [*top, *(p for p in first if p not in top)]
    if rule == "rrf":
        return sorted(first, key=lambda p: (-(1 / (RRF_K + one[p] + 1) + 1 / (RRF_K + two[p] + 1)), one[p]))
    return sorted(first, key=lambda p: (one[p] + two[p], one[p]))


def product_rerank(source, n=None, second=None, rule=None):
    """llm_vote_w2 through the product content rerank (planning_context's rerank argument, planning_rerank in live
    mode) with the stored model answer in place of the call; measured as rerank("content", "fill") before the product
    took it. The live candidates must equal the stored ones and the product prompt must have the stored size (same
    skeletons). A failed call (no stored text) keeps llm_vote_w2's order, as the product fallback does.
    n: RERANK_CANDIDATES for the call (None keeps the product default). second: another stored answer for the same
    candidates and prompt, merged with the product's ranking by merge_rankings(rule); when one of the two failed the
    other is used alone."""
    def strategy(ctx, request):
        from app import generation, repositories
        from app.config import settings
        path = os.environ["KNOWLEDGE_EVAL_RERANKS"]
        if path not in RERANKS:
            RERANKS[path] = json.loads(Path(path).read_text(encoding="utf-8"))
        stored = RERANKS[path][source][request]

        def completion(system, user, max_tokens, timeout):
            if len(system) + len(user) != stored["prompt_chars"]:
                raise RuntimeError("rerank prompt differs from the measured one")
            if stored["text"] is None:
                raise ValueError("the stored call failed")
            return stored["text"]

        def rerank(snapshot, candidates, finish=None):
            if candidates != stored["candidates"]:
                raise RuntimeError("rerank candidates differ from the live fusion")
            ranking = repositories.planning_rerank(snapshot, request, candidates)
            if second is None:
                return ranking
            other = RERANKS[path][second][request]
            if other["candidates"] != candidates or other["prompt_chars"] != stored["prompt_chars"]:
                raise RuntimeError("second rerank differs from the first")
            if ranking is None or other["ranking"] is None:
                return ranking or other["ranking"]
            return merge_rankings(ranking, other["ranking"], rule)

        config = settings()
        saved = config.ai_mode, config.source_content_rerank, generation.json_completion, repositories.RERANK_CANDIDATES
        config.ai_mode, config.source_content_rerank, generation.json_completion = "live", True, completion
        repositories.RERANK_CANDIDATES = n or saved[3]
        repositories.RERANKS.clear()
        try:
            return LLM_VOTE["llm_vote_w2"](ctx, request, rerank)
        finally:
            config.ai_mode, config.source_content_rerank, generation.json_completion, repositories.RERANK_CANDIDATES = saved
            repositories.RERANKS.clear()
    return strategy


# docs/retrieval-content-rerank-preregistration.md: candidates (all cases) and check-split diagnostics.
# rerank_fill (and its repeat) now run the product rerank with the stored answers.
RERANK = {
    "rerank_fill": product_rerank("content"), "rerank_vote_w2": rerank("content", "vote", 2),
    "rerank_vote_w4": rerank("content", "vote", 4),
    "rerank_path_fill": rerank("path", "fill"), "rerank_fill_repeat": product_rerank("repeat"),
    # docs/retrieval-rerank-top40-preregistration.md: the product rerank with 40 candidates (export --content40)
    "rerank_fill40": product_rerank("content40", 40),
    # docs/retrieval-rerank-twice-preregistration.md: rerank_fill merged with a second answer (export --second)
    **{f"rerank_twice_{rule}": product_rerank("content", second="second", rule=rule) for rule in ("rrf", "mean", "union")},
}

STRATEGIES = {
    "keyword": keyword, "keyword_graph": keyword_graph, "vector_graph": vector_graph,
    # the knowledge search API on the knowledge-v4 snapshot; its related paths should match vector_graph (v3)
    "vector_graph_v4": vector_graph,
    # knowledge-v4 graph (unclustered edge order + Graphify communities); hybrid_tests is the product default
    "hybrid": hybrid_variant(fuse_keyword=True, demote_tests=False),
    "hybrid_tests": hybrid_variant(fuse_keyword=True, demote_tests=True),
    "hybrid_tests_nokw": hybrid_variant(fuse_keyword=False, demote_tests=True),
    "vector": patched_hybrid(vector_only=True, graph=False),
    "hybrid_tests_nograph": patched_hybrid(vector_only=False, graph=False),
    "hybrid_tests_fb_keyword": fallback_variant("product", "keyword"),
    "hybrid_tests_fb_keyword_graph": fallback_variant("product", "keyword_graph"),
    # feat/ai-perf-retrieval keyword scoring (Q33): its planning_context on the v3 graph, then inside hybrid_tests
    "ai_perf_keyword": ai_perf_keyword,
    "hybrid_aiperf": fallback_variant("ai_perf", "hybrid"),
    "hybrid_aiperf_fb_keyword": fallback_variant("ai_perf", "keyword"),
    "hybrid_aiperf_fb_keyword_graph": fallback_variant("ai_perf", "keyword_graph"),
    **TUNING,
    **LLM_VOTE,
    **FUSION,
    **RERANK,
}
# Strategies that read the clustered knowledge-v4 snapshot (analysed with SOURCE_HYBRID_RETRIEVAL on).
HYBRID = {"vector_graph_v4", "hybrid", "hybrid_tests", "hybrid_tests_nokw", "vector", "hybrid_tests_nograph", "hybrid_tests_fb_keyword", "hybrid_tests_fb_keyword_graph",
          "hybrid_aiperf", "hybrid_aiperf_fb_keyword", "hybrid_aiperf_fb_keyword_graph", *TUNING, *LLM_VOTE, *FUSION, *RERANK}


# ---------- isolated setup ----------

EVAL_DB = "studio_knowledge_eval"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
# libpq fills missing connection parameters from these; hostaddr/service would bypass the host check.
PG_TARGET_ENV = ("PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGSERVICE", "PGSERVICEFILE", "PGSYSCONFDIR")
REFUSE = "Use the isolated loopback studio_knowledge_eval database (see compose.yaml)."


def check_target(url):
    """Parse the URL as libpq does and return its (host, port); refuse anything but the loopback eval DB."""
    from psycopg.conninfo import conninfo_to_dict
    try:
        params = conninfo_to_dict(url)
    except Exception:
        raise SystemExit(REFUSE) from None
    port = str(params.get("port", ""))
    if (set(params) - {"user", "password", "host", "port", "dbname"} or params.get("host") not in LOOPBACK
            or params.get("dbname") != EVAL_DB or not port.isdigit()):
        raise SystemExit(REFUSE)
    return params["host"], int(port)


def check_connection(info, target):
    """The server the driver actually reached must be the one check_target accepted."""
    if info.host not in LOOPBACK or info.port != target[1] or info.dbname != EVAL_DB:
        raise SystemExit(REFUSE)


def configure(args):
    target = check_target(args.database_url)
    for name in PG_TARGET_ENV:
        os.environ.pop(name, None)
    os.environ.update(
        APP_ENV="local", AUTH_MODE="mock", AI_MODE="mock", DATABASE_URL=args.database_url,
        LOCAL_REPOSITORY_ROOT=str(args.repos_root), SOURCE_GRAPHIFY_BINARY=str(args.graphify),
        SOURCE_EMBEDDING_URL=args.embedding_url, SOURCE_EMBEDDING_MODEL=args.embedding_model,
    )
    # Settings reads ../.env relative to the working directory; keep the service .env out.
    os.chdir(HERE)
    sys.path[:0] = [str(BACKEND), str(HERE)]
    return target


def checkout(repo, root):
    target = root / repo["id"]
    if not target.exists():
        url = repo["url"]
        if url == "self":
            url = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
                                 check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "clone", "-q", "--no-checkout", url, str(target)], check=True)
    if subprocess.run(["git", "-C", str(target), "cat-file", "-e", repo["commit"] + "^{commit}"]).returncode:
        subprocess.run(["git", "-C", str(target), "fetch", "-q", "origin", repo["commit"]], check=True)


def analyzed(repo, hybrid=False):
    """Register the repo as a local source and run the product analysis once per commit and version."""
    from app import repositories
    from app.config import settings
    from app.db import connect
    settings().source_hybrid_retrieval = hybrid
    with connect() as c:
        c.execute(
            "INSERT INTO studio_sources(id,owner_id,name,description,kind,repository,ref,analysis_paths) "
            "VALUES (gen_random_uuid(),%s,%s,'','local',%s,'HEAD',%s) "
            "ON CONFLICT (owner_id,kind,repository,ref) DO NOTHING",
            (OWNER, repo["id"], repo["id"], repo["analysis_paths"]),
        )
        source = c.execute("SELECT * FROM studio_sources WHERE owner_id=%s AND repository=%s",
                           (OWNER, repo["id"])).fetchone()
        snapshot = repositories.schedule(c, source, repo["commit"], False)
    if snapshot["status"] in {"queued", "running"}:
        repositories.process_analysis(snapshot["id"])
    with connect() as c:
        snapshot = c.execute("SELECT * FROM studio_code_snapshots WHERE id=%s", (snapshot["id"],)).fetchone()
    return source, snapshot


def index_options(c, snapshot, model, version):
    """A reused index must match this run's embedding model and Graphify version; return its stored model."""
    row = c.execute("SELECT embedding_model, graph_version FROM studio_source_knowledge WHERE snapshot_id=%s",
                    (snapshot["id"],)).fetchone()
    if row and (row["embedding_model"], row["graph_version"]) != (model, version):
        raise SystemExit(f"Index of {snapshot['analysis_version']} was built with {row['embedding_model']} / "
                         f"{row['graph_version']}; recreate the evaluation database.")
    return row["embedding_model"] if row else None


def run(args):
    target = configure(args)
    from app import source_knowledge
    from app.db import connect, initialize
    from app import repositories
    from app.repositories import RULE_FILES

    golden = json.loads(args.golden.read_text())
    errors = validate_golden(golden)
    if errors:
        raise SystemExit("\n".join(errors))
    names = args.strategies.split(",") if args.strategies else list(STRATEGIES)
    initialize()
    with connect() as c:
        check_connection(c.info, target)
        c.autocommit = True
        c.execute((BACKEND / "optional/source_knowledge.sql").read_text())

    environment, contexts = {}, {}
    variants = sorted({name in HYBRID for name in names})
    for repo, hybrid_snapshot in ((repo, h) for repo in golden["repos"] for h in variants):
        checkout(repo, args.repos_root)
        source, snapshot = analyzed(repo, hybrid_snapshot)
        analysis = snapshot["analysis"] or {}
        key = repo["id"] + (":hybrid" if hybrid_snapshot else "")
        with connect() as c:
            index_model = index_options(c, snapshot, args.embedding_model, source_knowledge.GRAPHIFY_VERSION)
        environment[key] = {
            "index_embedding_model": index_model,
            "commit": repo["commit"], "status": snapshot["status"], "error": snapshot["error"],
            "analysis_version": snapshot["analysis_version"], "files_analyzed": len(analysis.get("manifest", [])),
            "excluded": analysis.get("excluded"), "knowledge_status": analysis.get("knowledge_status"),
            "knowledge_failure_stage": analysis.get("knowledge_failure_stage"),
            "knowledge_history_count": analysis.get("knowledge_history_count"),
        }
        contexts[key] = {"source": source, "snapshot": snapshot,
                                "manifest": {e["path"] for e in analysis.get("manifest", [])}}

    results = []
    with connect() as c:
        for case in golden["cases"]:
            base = contexts[case["repo"]] if case["repo"] in contexts else contexts[case["repo"] + ":hybrid"]
            row = {"id": case["id"], "repo": case["repo"], "version": case.get("version", 1),
                   "needs_graph": case["needs_graph"],
                   "expected_paths": case["expected_paths"],
                   "unanalyzed": [p for p in case["expected_paths"] if p not in base["manifest"]],
                   "strategies": {}, "retrievers": {}, "errors": {}}
            for name in names:
                ctx = {**contexts[case["repo"] + (":hybrid" if name in HYBRID else "")], "c": c}
                del FUSE_CALLS[:]
                saved_fuse = repositories.fuse
                repositories.fuse = recording(saved_fuse)
                try:
                    ranked = STRATEGIES[name](ctx, case["request"]) if ctx["snapshot"]["status"] == "ready" else []
                except Exception as error:  # record and score as an empty ranking
                    c.rollback()
                    row["errors"][name] = type(error).__name__ + ": " + str(error)[:200]
                    ranked = []
                finally:
                    repositories.fuse = saved_fuse
                if FUSE_CALLS:
                    row["retrievers"][name] = dict(zip(RETRIEVERS, map(list, FUSE_CALLS[-1])))
                row["strategies"][name] = score(ranked, case["expected_paths"])
                row["strategies"][name + ":no_rules"] = score(without_rule_files(ranked, RULE_FILES),
                                                              case["expected_paths"])
            results.append(row)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "graph_version": source_knowledge.GRAPHIFY_VERSION, "embedding_model": args.embedding_model,
        "strategies": names, "repos": environment, "cases": results, "summary": summarize(results),
        "comparisons": compare(results),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"result-{report['generated_at'].replace(':', '')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(environment, ensure_ascii=False, indent=2))
    print(markdown(report["summary"]))
    if report["comparisons"]:
        print(comparisons_markdown(report["comparisons"]))
    print("result:", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--repos-root", type=lambda p: Path(p).resolve(), required=True,
                        help="scratch directory for the pinned clones (not inside this repository)")
    parser.add_argument("--graphify", type=lambda p: Path(p).absolute(), required=True)
    parser.add_argument("--embedding-url", default="http://127.0.0.1:11434")
    parser.add_argument("--embedding-model", default="embeddinggemma")
    parser.add_argument("--golden", type=lambda p: Path(p).resolve(), default=GOLDEN, help="golden file (default golden.json)")
    parser.add_argument("--strategies", default="", help="comma separated; default all")
    parser.add_argument("--out", type=Path, default=OUT)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
