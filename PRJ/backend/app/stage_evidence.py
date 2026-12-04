"""Evidence packs for the implementation plan and role reviews, built like the API spec pack.

The revision's source_context.evidence never changes. The implementation pack is written once into the revision
snapshot as implementation_evidence; a role review pack is stored once on its studio_reviews row, next to the
hashed snapshot. Both use api_spec_evidence.build (same retriever, limits, fallbacks) and its fixed-excerpt check."""

from . import api_spec_evidence
from .api_spec_evidence import QUERY_CHARS, fixed, matches, merge
from .config import settings

IMPLEMENTATION_VERSION = "implementation_pack.v1"
REVIEW_VERSION = "review_pack.v1"


def enabled(scope, review=False):
    """Built only with the stage's flag (IMPLEMENTATION_EVIDENCE_PACK, or REVIEW_EVIDENCE_PACK for reviews) on and a
    code-transfer consent that covers these stages."""
    from .source_api import CONSENT_SCOPE
    s = settings()
    return (s.review_evidence_pack if review else s.implementation_evidence_pack) and scope == CONSENT_SCOPE


def base(snapshot):
    """The plan's base evidence followed by its implementation pack, when it has one."""
    return merge(snapshot["source_context"], snapshot.get("implementation_evidence"))


def with_implementation(snapshot):
    """A copy whose source_context lists the implementation pack after the base evidence (API spec input)."""
    return {**snapshot, "source_context": base(snapshot)} if snapshot.get("implementation_evidence") else snapshot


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


def review_pack(connect, code, snapshot):
    """Excludes the base and implementation evidence the reviewers already receive."""
    return _build(connect, code, {**snapshot, "source_context": base(snapshot)}, list(review_queries(snapshot)),
                  REVIEW_VERSION)


def usable(pack, source_context, code):
    """The stored pack belongs to the plan's code snapshot, is unchanged, and still matches the pinned code."""
    return matches(pack, source_context) and fixed(pack, code)
