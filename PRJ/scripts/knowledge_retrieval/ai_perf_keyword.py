"""Keyword scoring of feat/ai-perf-retrieval (commit c52744d, app/retrieval.py DEFAULT), copied for evaluation only.

DEFAULT there is Options(split_identifiers=True, drop_zero=True, idf=True, rule_bonus=3) with the 16-line grid,
path weight 4 and three excerpts per file: identifier splitting drops stopwords and adds camel/snake parts
(weight 0.5), singulars and Korean stems; IDF weights terms by excerpt frequency; when no term hits any excerpt,
code keywords (var, let, ...) are scored again. The product does not import this module.
"""
import math
from pathlib import PurePosixPath
import re

WORD = re.compile(r"[\w]+")
HANGUL = re.compile(r"[가-힣]")
PARTICLES = tuple(sorted((
    "에서는", "으로는", "에서", "으로", "에게", "까지", "부터", "에는", "에도", "입니다", "하는",
    "를", "을", "은", "는", "이", "가", "의", "에", "와", "과", "도", "로", "만",
), key=len, reverse=True))
STOPWORDS = frozenset((
    "the", "and", "for", "with", "how", "are", "is", "in", "of", "to", "on", "at", "by", "it", "an",
    "do", "does", "where", "what", "which", "who", "when", "can", "this", "that", "from", "per", "be",
    "self", "none", "true", "false", "return", "import", "def", "class", "const", "let", "var", "not",
))
CODE_KEYWORDS = frozenset(("var", "let", "const", "return", "def", "class", "import"))
PATH_WEIGHT = 4
RULE_BONUS = 3
NEIGHBOR_BOOST = 2


def identifier_parts(token):
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", token)
    return [part.casefold() for part in spaced.split("_") if len(part) >= 3]


def strip_particle(token):
    for particle in PARTICLES:
        if token.endswith(particle) and len(token) - len(particle) >= 2:
            return token[:-len(particle)]
    return token


def query_terms(request):
    terms = {}
    for word in WORD.findall(request):
        folded = word.casefold()
        if len(word) < 2 or folded in STOPWORDS:
            continue
        terms.setdefault(folded, 1.0)
        if HANGUL.search(word):
            stem = strip_particle(word)
            if stem != word:
                terms.setdefault(stem, 1.0)
            continue
        parts = identifier_parts(word)
        if len(parts) > 1 or (parts and parts[0] != folded):
            for part in parts:
                if part not in STOPWORDS:
                    terms.setdefault(part, 0.5)
        if len(folded) >= 5 and folded.endswith("s") and not folded.endswith("ss"):
            terms.setdefault(folded[:-1], 1.0)
    return terms


def score_chunks(analysis, request, rule_files, secret):
    """Return (chunks, seed_paths); chunks are (path, offset, quote, digest, score, first_rule_excerpt)."""
    blocks = []
    for entry in analysis["manifest"]:
        path = entry["path"]
        lines = analysis["files"][path].split("\n")
        rule = PurePosixPath(path.lower()).name in rule_files
        for offset in range(0, len(lines), 16):
            quote = "\n".join(lines[offset:offset + 16])
            if not quote.strip() or len(quote.encode()) > 3000 or secret.search(quote):
                continue
            blocks.append((path, offset, quote, entry["sha256"], quote.casefold(), path.casefold(), rule and offset == 0))
    total = len(blocks) or 1

    def weight(term, base):
        return base * math.log(1 + total / (1 + sum(term in block[4] for block in blocks)))

    weights = {term: weight(term, base) for term, base in query_terms(request).items()}
    chunks, seed_paths = _score(blocks, weights)
    if not seed_paths:
        extra = {word.casefold() for word in WORD.findall(request) if word.casefold() in CODE_KEYWORDS} - set(weights)
        if extra:
            weights.update({term: weight(term, 1.0) for term in extra})
            chunks, seed_paths = _score(blocks, weights)
    return chunks, seed_paths


def _score(blocks, weights):
    chunks, seed_paths = [], {}
    for path, offset, quote, digest, lower, plower, first in blocks:
        path_score = sum(w for t, w in weights.items() if t in plower)
        score = path_score * PATH_WEIGHT + sum(w for t, w in weights.items() if t in lower)
        if score:
            seed_paths[path] = max(score, seed_paths.get(path, 0))
        chunks.append((path, offset, quote, digest, score, first))
    return chunks, seed_paths


def planning_order(chunks, neighbors=frozenset()):
    """feat/ai-perf-retrieval planning_context order: rule +3, graph neighbours +2, zero scores dropped."""
    ranked = [(-(score + (RULE_BONUS if first else 0) + (NEIGHBOR_BOOST if path in neighbors else 0)),
               offset, path, quote, digest) for path, offset, quote, digest, score, first in chunks]
    return [(path, offset, quote, digest) for score, offset, path, quote, digest in sorted(ranked) if score < 0]
