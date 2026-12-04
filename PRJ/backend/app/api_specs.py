import copy
from datetime import datetime, timezone
import logging
import math
import psycopg
from pathlib import Path
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import ValidationError
from . import api_spec_evidence, stage_evidence
from .api_spec_schema import REMOVAL_REASONS, ApiSpec, ApiSpecError, final_decision, validate_api_spec
from .config import settings
from .db import connect
from .generation import ModelError, structured_completion
from .route_verification import VERIFIER_VERSION, verify_routes
from .route_verification.model import unconfirmed
from .source_api import API_SPEC_SCOPES, require_code_consent, require_project_source

log = logging.getLogger(__name__)
NOT_FOUND = "공유된 기획을 찾을 수 없습니다."
API_SPEC_PROMPT_VERSION = "api_spec.v1"
FORMAT_ERROR = "생성된 명세를 검증하지 못했습니다. 다시 생성해 주세요."
SAVE_ERROR = "생성된 명세를 저장하지 못했습니다. 다시 생성해 주세요."
UNEXPECTED_ERROR = "명세 생성에 실패했습니다. 연결 또는 응답 형식을 확인하고 다시 생성해 주세요."
INPUT_KEYS = ("prd", "requirements", "features", "flow", "screens")
BLOCKED = {
    404: "작성자의 업무 사용 권한을 확인할 수 없어 명세를 만들지 않았습니다.",
    409: "현재 AI 모델에 대한 코드 전송 동의가 없어 명세를 만들 수 없습니다.",
}


def enqueue_on_approval(c, project, version):
    """Store one spec job with the revision. Never calls AI; the worker runs it later."""
    if not project["source_id"]:
        return
    error = None
    try:
        require_project_source(c, project)
        require_code_consent(project)
    except HTTPException as e:
        if e.status_code not in BLOCKED:
            raise
        error = BLOCKED[e.status_code]
    s = settings()
    c.execute(
        "INSERT INTO studio_api_specs(project_id,version,status,error,provider,model,ai_mode,prompt_version) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (project["id"], version, "failed" if error else "queued", error,
         s.llm_provider, s.model, s.ai_mode, API_SPEC_PROMPT_VERSION),
    )


def mock_api_spec(snapshot):
    """Fixed local demo result; a marker in the plan title picks the decision."""
    title = snapshot["prd"]["title"]
    decision = "none" if "[API 변경 없음]" in title else "undetermined" if "[API 판단 불가]" in title else "changes"
    endpoints = []
    if decision == "changes":
        endpoints = [{
            "id": "api-demo-1", "action": "create", "method": "POST", "path": "/demo/items", "current": None,
            "title": "로컬 데모 API", "description": "로컬 데모용 예시입니다.",
            "change_summary": "구현 전 전체 코드에서 기존 API를 확인하세요.",
            "feature_ids": [snapshot["features"][0]["id"]], "auth": "미확인",
            "request_fields": [],
            "responses": [{"status": 200, "description": "성공", "fields": []}],
            "evidence": [],
        }]
    return {
        "summary": "로컬 데모: 실제 AI 분석이 아닌 예시 API 명세입니다.",
        "decision": decision,
        "decision_reason": "로컬 데모 결과입니다. 실제 AI 판단이 아닙니다.",
        "endpoints": endpoints,
        "assumptions": ["로컬 데모 결과입니다."],
        "open_questions": [],
    }


def generate_api_spec(row, snapshot):
    if row["ai_mode"] == "mock":
        return ApiSpec.model_validate(mock_api_spec(snapshot)).model_dump(), {"mode": "mock", "stage": "api_spec"}
    prompt = Path(__file__).resolve().parents[2] / "prompts/api_spec.v1.md"
    if not prompt.exists():
        prompt = Path("/prompts/api_spec.v1.md")
    context = {key: snapshot[key] for key in INPUT_KEYS}
    context["implementation"] = snapshot.get("implementation")
    context["source_context"] = snapshot["source_context"]
    return structured_completion(
        "api_spec", context, row, prompt.read_text(), ApiSpec, row["prompt_version"], max_tokens=16000
    )


MAX_DEPTH = 64
MAX_INT_BITS = 1000


def _text_ok(value):
    """PostgreSQL text and jsonb reject NUL and cannot encode lone surrogates."""
    if "\x00" in value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _jsonb_safe(value, depth=0):
    """True only for plain JSON data that PostgreSQL jsonb can store; never raises."""
    if depth > MAX_DEPTH:
        return False
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, str):
        return _text_ok(value)
    if isinstance(value, int):
        return value.bit_length() <= MAX_INT_BITS
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _text_ok(k) and _jsonb_safe(v, depth + 1) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return all(_jsonb_safe(v, depth + 1) for v in value)
    return False


def _storable_usage(usage):
    """Keep provider usage whole when jsonb can store it; otherwise only its finite numeric token counts."""
    if usage is None or _jsonb_safe(usage):
        return usage
    return _minimal_usage(usage)


def _minimal_usage(usage):
    tokens = usage.get("tokens") if isinstance(usage, dict) else None
    if not isinstance(tokens, dict):
        return {"tokens": {}}
    return {"tokens": {k: v for k, v in tokens.items()
                       if isinstance(k, str) and _text_ok(k) and not isinstance(v, bool)
                       and isinstance(v, (int, float)) and _jsonb_safe(v)}}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _check_pins(row, project, snapshot):
    s = settings()
    if (row["provider"], row["model"], row["ai_mode"]) != (s.llm_provider, s.model, s.ai_mode):
        raise ModelError("모델 설정이 바뀌었습니다. 다시 생성해 주세요.")
    if row["prompt_version"] != API_SPEC_PROMPT_VERSION:
        raise ModelError("명세 프롬프트 버전이 바뀌었습니다. 다시 생성해 주세요.")
    basis = snapshot.get("source_context") or {}
    if not project["code_snapshot_id"] or str(project["code_snapshot_id"]) != basis.get("snapshot_id"):
        raise ModelError("명세의 코드 기준을 확인할 수 없습니다. 다시 생성해 주세요.")


# A worker writes only while the row still holds its own attempt: one whose advisory lock session was lost
# may still be running after another worker started a newer attempt.
ATTEMPT = "AND status='running' AND jsonb_array_length(attempts)=%s AND attempts->-1->>'started_at'=%s"


def _attempt(attempts):
    return len(attempts), attempts[-1]["started_at"]


def _stored_pack(project_id, version, attempt, code, snapshot):
    """Build the evidence pack once and store it; a stored pack is never rebuilt or changed."""
    # Called after the pins are checked; build embeds with no connection open.
    pack = api_spec_evidence.build(connect, code, snapshot)
    if not api_spec_evidence.fixed(pack, code):
        raise RuntimeError("evidence pack does not match the code snapshot")
    with connect() as c:
        stored = c.execute(
            "UPDATE studio_api_specs SET evidence_pack=%s WHERE project_id=%s AND version=%s "
            "AND evidence_pack IS NULL " + ATTEMPT + " RETURNING evidence_pack",
            (Jsonb(pack), project_id, version, *attempt),
        ).fetchone()
    if not stored:
        raise RuntimeError("evidence pack was not stored")
    return stored["evidence_pack"]


REMOVED_EVIDENCE_REASON = "고정 발췌와 맞지 않는 인용이 있어 기존 API 판단을 확인할 수 없습니다."


def _verified(spec, source_context, files, removed=None):
    """removed: validate_api_spec's {reason: {endpoint id: removed evidence IDs}}; those endpoints stay unconfirmed."""
    removed = {reason: names for reason, names in (removed or {}).items() if names}
    try:
        checks = verify_routes(spec, source_context, files)
    except Exception as exc:
        log.warning("api_spec_verifier_failed type=%s", type(exc).__name__)
        checks = {
            item["id"]: {"status": "unconfirmed", "reason": "verifier_error", "declarations": [],
                         "any_method": False, "config_prefix_excluded": False}
            for item in spec["endpoints"] if item["action"] in ("reuse", "modify")
        }
    for reason in REMOVAL_REASONS:  # an endpoint with both reasons reports unknown_evidence
        for name in removed.get(reason, {}):
            checks[name] = unconfirmed(reason)
    decision = final_decision(spec, checks)
    affected = {name for names in removed.values() for name in names}
    if affected and all(item["id"] in affected for item in spec["endpoints"]):
        # Every endpoint is an existing API judged only on citations the fixed excerpts do not back.
        decision = {"decision": "undetermined", "reason": REMOVED_EVIDENCE_REASON}
    result = {"spec": spec, "verification": {"version": VERIFIER_VERSION, **decision, "endpoints": checks}}
    for reason, names in removed.items():
        result[reason] = [{"endpoint_id": name, "evidence_ids": ids} for name, ids in names.items()]
    return result


def _process(project_id, version, lock):
    # The attempt is recorded on the connection holding the advisory lock, in a short transaction: a worker whose
    # lock session is gone cannot register one. No transaction stays open during AI or verification.
    with lock.transaction():
        c = lock
        row = c.execute(
            "SELECT * FROM studio_api_specs WHERE project_id=%s AND version=%s AND status IN ('queued','running') FOR UPDATE",
            (project_id, version),
        ).fetchone()
        if not row:
            return
        project = c.execute("SELECT code_snapshot_id, code_consent_scope FROM studio_projects WHERE id=%s",
                            (project_id,)).fetchone()
        snapshot = c.execute(
            "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s", (project_id, version)
        ).fetchone()["snapshot"]
        attempts = row["attempts"]
        if attempts and attempts[-1]["status"] == "running":
            attempts[-1].update(status="interrupted", error="worker 재시작. 공급자 응답 기록 없음.", finished_at=_now())
        attempts.append({
            "status": "running", "provider": row["provider"], "model": row["model"], "ai_mode": row["ai_mode"],
            "prompt_version": row["prompt_version"], "usage": None, "error": None, "started_at": _now(),
        })
        c.execute(
            "UPDATE studio_api_specs SET status='running',error=NULL,attempts=%s,updated_at=now() WHERE project_id=%s AND version=%s",
            (Jsonb(attempts), project_id, version),
        )
    usage, result, error = None, None, None
    attempt = _attempt(attempts)
    try:
        snapshot = stage_evidence.with_implementation(snapshot, project["code_consent_scope"])
        _check_pins(row, project, snapshot)
        with connect() as c:
            code = c.execute(
                "SELECT id, analysis FROM studio_code_snapshots WHERE id=%s", (project["code_snapshot_id"],)
            ).fetchone()
        stage_evidence.implementation(snapshot, code)  # its excerpts against the pinned code before the model sees them
        pack, retrieval = row["evidence_pack"], None
        if project["code_consent_scope"] not in API_SPEC_SCOPES:
            # Consented before API spec excerpts were in scope: base evidence only, even with a stored pack.
            if pack is not None or settings().api_spec_evidence_pack:
                retrieval = "consent_scope"
            pack = None
        elif pack is None and settings().api_spec_evidence_pack:
            pack = _stored_pack(project_id, version, attempt, code, snapshot)
        if pack is not None and not (api_spec_evidence.matches(pack, snapshot["source_context"])
                                     and api_spec_evidence.fixed(pack, code)):
            raise ModelError("명세의 코드 기준을 확인할 수 없습니다. 다시 생성해 주세요.")
        # Base evidence plus the pack for the model input, evidence checks and route checks alike.
        snapshot = {**snapshot, "source_context": api_spec_evidence.merge(snapshot["source_context"], pack)}
        output, raw_usage = generate_api_spec(row, snapshot)
        usage = _storable_usage(raw_usage)
        if not _jsonb_safe(output):
            raise ApiSpecError("AI output cannot be stored")
        spec = ApiSpec.model_validate(output).model_dump()
        removed = validate_api_spec(spec, snapshot)
        result = _verified(spec, snapshot["source_context"], code["analysis"]["files"], removed)
        if any(removed.values()):
            # Counts only, never IDs or quotes: lets operators see how often removal replaces a failed spec.
            log.warning("api_spec_evidence_removed project=%s version=%s %s", project_id, version,
                        " ".join(f"{reason}={sum(map(len, names.values()))}" for reason, names in removed.items()))
        if pack is not None or retrieval:
            result["retrieval"] = pack["retrieval"] if pack is not None else retrieval
    except Exception as exc:
        # Never log prompts, AI output, code or exception text.
        log.warning("api_spec_failed project=%s version=%s type=%s", project_id, version, type(exc).__name__)
        if isinstance(exc, ModelError):
            error = str(exc)[:500] if _jsonb_safe(str(exc)) else UNEXPECTED_ERROR
            usage = _storable_usage(exc.usage) if exc.usage is not None else usage
        elif isinstance(exc, (ApiSpecError, ValidationError)):
            error = FORMAT_ERROR
        elif isinstance(exc, stage_evidence.DamagedPack):
            error = str(exc)
        else:
            error = UNEXPECTED_ERROR
    status = "completed" if result is not None else "failed"
    if result is not None and not _jsonb_safe(result):
        result, status, error = None, "failed", SAVE_ERROR
    attempts[-1].update(status=status, usage=usage, error=error, finished_at=_now())
    try:
        _save(project_id, version, attempt, status, result, error, attempts)
    except psycopg.DataError:
        # Deterministic: this output can never be stored. Fail it instead of regenerating forever.
        log.warning("api_spec_save_failed project=%s version=%s type=DataError", project_id, version)
        # Rebuild the attempt from pinned row values and timestamps only; never reuse the usage that just failed.
        keep = {k: attempts[-1][k] for k in ("provider", "model", "ai_mode", "prompt_version", "started_at")}
        keep.update(status="failed", error=SAVE_ERROR, finished_at=_now())
        try:
            _save(project_id, version, attempt, "failed", None, SAVE_ERROR,
                  [*attempts[:-1], {**keep, "usage": _minimal_usage(usage)}])
        except psycopg.DataError:
            _save(project_id, version, attempt, "failed", None, SAVE_ERROR, [*attempts[:-1], {**keep, "usage": None}])


def _save(project_id, version, attempt, status, result, error, attempts):
    with connect() as c:
        c.execute(
            "UPDATE studio_api_specs SET status=%s,result=%s,error=%s,attempts=%s,updated_at=now() "
            "WHERE project_id=%s AND version=%s " + ATTEMPT,
            (status, Jsonb(result) if result is not None else None, error, Jsonb(attempts), project_id, version, *attempt),
        )


def process_api_spec(project_id, version):
    with connect() as lock:
        lock.autocommit = True
        key = f"{project_id}:{version}"
        if not lock.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,4)) AS acquired", (key,)).fetchone()["acquired"]:
            return
        try:
            _process(project_id, version, lock)
        finally:
            lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,4))", (key,))


def _consent_block(project):
    try:
        require_code_consent(project)
    except HTTPException:
        return BLOCKED[409]
    return None


def _public_result(result, source_context, pack=None, code=None):
    """Copy of a stored result for developers: no quotes, evidence reduced to fixed-excerpt locations.

    Pack locations are used only when the pack still matches the plan and the pinned code snapshot."""
    if (pack is not None and code is not None and api_spec_evidence.matches(pack, source_context)
            and api_spec_evidence.fixed(pack, code)):
        source_context = api_spec_evidence.merge(source_context, pack)
    located = {item["id"]: item for item in (source_context or {}).get("evidence", [])}
    public = copy.deepcopy(result)
    # Excerpt text stays out of this view: cited quotes and the verified excerpts (whole or by line) copied into the
    # spec's free-text fields or the verification reason are masked, whitespace-insensitively (stage_evidence.mask).
    needles = [*(cited.get("quote") or "" for endpoint in public["spec"]["endpoints"] for cited in endpoint["evidence"]),
               *stage_evidence.excerpt_texts(located.values())]
    stage_evidence.mask(public["spec"], needles, stage_evidence.SPEC_TEXT)
    if isinstance(public["verification"].get("reason"), str):
        public["verification"]["reason"] = stage_evidence.mask(public["verification"]["reason"], needles, ())
    for endpoint in public["spec"]["endpoints"]:
        endpoint["evidence"] = [
            {key: located[cited["evidence_id"]][key] for key in ("path", "start_line", "end_line")}
            | {"evidence_id": cited["evidence_id"]}
            for cited in endpoint["evidence"] if cited["evidence_id"] in located
        ]
    for reason in REMOVAL_REASONS:
        if reason in public:
            # Removed citations are not evidence: developers see only which endpoints lost how many.
            public[reason] = [{"endpoint_id": item["endpoint_id"], "count": len(item["evidence_ids"])}
                              for item in public[reason]]
    return public


def _spec_view(version, row, project, snapshot, code=None):
    status = row["status"] if row else "missing"
    blocked = _consent_block(project) if status in ("missing", "failed") else None
    return {
        "version": version,
        "status": status,
        "result": _public_result(row["result"], snapshot.get("source_context"), row["evidence_pack"], code)
        if status == "completed" else None,
        "error": row["error"] if status == "failed" else None,
        "updated_at": row["updated_at"] if row else None,
        "can_generate": status in ("missing", "failed") and blocked is None,
        "blocked_reason": blocked,
    }


def _revision_snapshot(c, project, version):
    revision = c.execute(
        "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s AND version>0", (project["id"], version)
    ).fetchone()
    if not revision:
        raise HTTPException(404, NOT_FOUND)
    # The implementation plan's pack counts as base evidence: its tasks cite those IDs.
    try:
        return stage_evidence.with_implementation(revision["snapshot"], project.get("code_consent_scope"))
    except stage_evidence.DamagedPack as exc:
        raise HTTPException(409, str(exc))


def read_api_spec(c, project, version):
    """Stored state only. Never creates or changes a row."""
    snapshot = _revision_snapshot(c, project, version)
    row = c.execute("SELECT * FROM studio_api_specs WHERE project_id=%s AND version=%s", (project["id"], version)).fetchone()
    code = None
    if (row and row["status"] == "completed" and row["evidence_pack"] is not None
            and project.get("code_consent_scope") in API_SPEC_SCOPES):
        code = c.execute(
            "SELECT id, jsonb_build_object('manifest', analysis->'manifest', 'files', analysis->'files') AS analysis "
            "FROM studio_code_snapshots WHERE id=%s", (project["code_snapshot_id"],)
        ).fetchone()
    return _spec_view(version, row, project, snapshot, code)


def request_api_spec(c, project, version):
    """Explicit developer request. The caller already holds the project and source locks."""
    snapshot = _revision_snapshot(c, project, version)
    row = c.execute(
        "SELECT * FROM studio_api_specs WHERE project_id=%s AND version=%s FOR UPDATE", (project["id"], version)
    ).fetchone()
    if row and row["status"] in ("queued", "running"):
        return _spec_view(version, row, project, snapshot)
    if row and row["status"] == "completed":
        raise HTTPException(409, "이미 생성된 명세입니다.")
    if _consent_block(project):
        raise HTTPException(409, BLOCKED[409])
    s = settings()
    pins = (s.llm_provider, s.model, s.ai_mode, API_SPEC_PROMPT_VERSION)
    if row:
        row = c.execute(
            "UPDATE studio_api_specs SET status='queued',result=NULL,error=NULL,provider=%s,model=%s,ai_mode=%s,"
            "prompt_version=%s,updated_at=now() WHERE project_id=%s AND version=%s RETURNING *",
            (*pins, project["id"], version),
        ).fetchone()
    else:
        row = c.execute(
            "INSERT INTO studio_api_specs(project_id,version,status,provider,model,ai_mode,prompt_version) "
            "VALUES (%s,%s,'queued',%s,%s,%s,%s) RETURNING *",
            (project["id"], version, *pins),
        ).fetchone()
    return _spec_view(version, row, project, snapshot)
