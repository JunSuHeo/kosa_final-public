from fastapi import HTTPException
from .config import settings
from .source_api import model_consent, require_code_consent, require_project_source

API_SPEC_PROMPT_VERSION = "api_spec.v1"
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
    consent = model_consent() or {}
    c.execute(
        "INSERT INTO studio_api_specs(project_id,version,status,error,provider,model,ai_mode,prompt_version) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (project_id,version) DO NOTHING",
        (project["id"], version, "failed" if error else "queued", error,
         consent.get("provider"), consent.get("model"), settings().ai_mode, API_SPEC_PROMPT_VERSION),
    )
