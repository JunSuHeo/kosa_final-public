"""Evidence packs for the implementation plan and role reviews, built like the API spec pack.

The revision's source_context.evidence never changes. The implementation pack is written once into the revision
snapshot as implementation_evidence; a role review pack is stored once on its studio_reviews row, next to the
hashed snapshot. Both use api_spec_evidence.build (same retriever, limits, fallbacks) and its fixed-excerpt check."""

import re
from pydantic import ValidationError
from . import api_spec_evidence
from .api_spec_evidence import QUERY_CHARS, fixed, matches, merge
from .api_spec_schema import MASK, MASK_MIN_QUOTE, STRUCTURAL
from .config import settings
from .schema import EvidencePack

IMPLEMENTATION_VERSION = "implementation_pack.v1"
REVIEW_VERSION = "review_pack.v1"
DAMAGED = "구현 계획의 추가 코드 근거가 손상되어 사용할 수 없습니다. 관리자에게 문의해 주세요."


class DamagedPack(RuntimeError):
    """A stored implementation pack that is not a well-formed implementation_pack.v1 (never merged or sent)."""


def allowed(scope):
    """The code-transfer consent covers sending these stages' excerpts (checked again right before each use)."""
    from .source_api import CONSENT_SCOPE
    return scope == CONSENT_SCOPE


def enabled(scope, review=False):
    """Built only with the stage's flag (IMPLEMENTATION_EVIDENCE_PACK, or REVIEW_EVIDENCE_PACK for reviews) on and a
    code-transfer consent that covers these stages."""
    s = settings()
    return (s.review_evidence_pack if review else s.implementation_evidence_pack) and allowed(scope)


def implementation(snapshot):
    """The snapshot's implementation pack, checked for shape and version before any use; DamagedPack otherwise."""
    pack = snapshot.get("implementation_evidence")
    if pack is not None and not well_formed(pack, IMPLEMENTATION_VERSION):
        raise DamagedPack(DAMAGED)
    return pack


def base(snapshot, scope):
    """The plan's base evidence followed by its implementation pack, when it has one and the scope covers it."""
    return merge(snapshot["source_context"], implementation(snapshot) if allowed(scope) else None)


def with_implementation(snapshot, scope):
    """A copy whose source_context lists the implementation pack after the base evidence (API spec input)."""
    return {**snapshot, "source_context": base(snapshot, scope)} if snapshot.get("implementation_evidence") else snapshot


def review_queries(snapshot):
    """What the reviewers read: each feature (with its flow nodes and requirement) and each implementation task."""
    yield from api_spec_evidence.queries(snapshot)
    for task in (snapshot.get("implementation") or {}).get("tasks", []):
        yield "\n".join([task["implementation"], *task["existing_targets"], *task["proposed_targets"]])[:QUERY_CHARS]


def _build(connect, code, plan, texts, version):
    # Embeds with no connection open (api_spec_evidence.build); the caller holds no transaction either.
    pack = api_spec_evidence.build(connect, code, plan, texts, version)
    if not fixed(pack, code):
        raise RuntimeError("evidence pack does not match the code snapshot")
    return pack


def implementation_pack(connect, code, draft, basis):
    """draft holds the requirements, features and flow generated before the implementation stage."""
    plan = {**draft, "source_context": basis}
    return _build(connect, code, plan, list(api_spec_evidence.queries(plan)), IMPLEMENTATION_VERSION)


def review_pack(connect, code, snapshot, scope):
    """Excludes the base and implementation evidence the reviewers already receive."""
    return _build(connect, code, {**snapshot, "source_context": base(snapshot, scope)}, list(review_queries(snapshot)),
                  REVIEW_VERSION)


def well_formed(pack, version):
    """A stored pack of the expected shape and version; anything else (a damaged or foreign value) is never used."""
    try:
        EvidencePack.model_validate(pack)
    except ValidationError:
        return False
    return pack["version"] == version


def usable(pack, source_context, code, version=REVIEW_VERSION):
    """The stored pack is well formed, belongs to the plan's code snapshot, is unchanged, and still matches the
    pinned code."""
    return well_formed(pack, version) and matches(pack, source_context) and fixed(pack, code)


def excerpt_texts(items):
    """What to mask of verified excerpts: each excerpt whole and each of its lines."""
    for item in items:
        yield item["quote"]
        yield from item["quote"].splitlines()


def mask(value, needles, skip=STRUCTURAL):
    """Replace each needle in free text with MASK in place, ignoring differences in whitespace, longest first.

    Needles shorter than MASK_MIN_QUOTE (after collapsing whitespace) stay, as for removed API spec evidence: they
    would mask ordinary words."""
    parts = sorted({" ".join(n.split()) for n in needles if len(" ".join(n.split())) >= MASK_MIN_QUOTE},
                   key=len, reverse=True)
    if not parts:
        return value
    pattern = re.compile("|".join(r"\s+".join(map(re.escape, part.split(" "))) for part in parts))

    def walk(item):
        if isinstance(item, str):
            return pattern.sub(MASK, item)
        if isinstance(item, list):
            item[:] = [walk(x) for x in item]
        elif isinstance(item, dict):
            for key in item:
                if key not in skip:
                    item[key] = walk(item[key])
        return item
    return walk(value)
