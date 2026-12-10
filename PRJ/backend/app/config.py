from pathlib import Path
from functools import lru_cache
import re

from cryptography.fernet import Fernet
from urllib.parse import urlsplit
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env", extra="ignore", hide_input_in_errors=True
    )
    app_env: str = "local"
    database_url: str = "postgresql://studio:studio@localhost:54331/studio"
    auth_mode: str = "mock"
    ai_mode: str = "mock"
    llm_provider: str = "openrouter"
    llm_model: str = ""
    openrouter_model: str = "openai/gpt-6.1-sol"
    openai_model: str = "gpt-6.1-sol"
    openrouter_api_key: str = ""
    openai_api_key: str = ""
    llm_api_key: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    auto_migrate: bool | None = None
    migration_database_url: str = ""
    supabase_jwt_audience: str = "authenticated"
    llm_timeout_seconds: int = 240
    local_repository_root: str = ""
    source_graphify_binary: str = ""
    source_embedding_url: str = ""
    source_embedding_model: str = ""
    source_hybrid_retrieval: bool = True
    source_llm_pick: bool = True
    source_content_rerank: bool = True
    api_spec_evidence_pack: bool = True
    implementation_evidence_pack: bool = True
    review_evidence_pack: bool = True
    draft_prefetch: bool = True
    github_local_token: str = ""
    github_user_tokens: dict[str, str] = {}
    github_app_client_id: str = ""
    github_app_client_secret: str = ""
    github_app_callback_url: str = ""
    github_app_slug: str = ""
    github_token_encryption_key: str = ""
    local_screen_previews: dict[str, dict[str, str]] = {}
    native_ui_work_dir: str = "/var/lib/studio/ui-work"
    ui_adapter_work_dir: str = "/var/lib/studio/ui-adapters"
    native_ui_url: str = ""
    native_ui_dir: str = ""
    ui_runtime_url: str = ""
    ui_runtime_dir: str = ""
    question_feedback_dir: Path = Path("../.research/question-feedback")
    attachments_dir: Path = Path("../.local/attachments")

    @model_validator(mode="after")
    def valid_modes(self):
        knowledge = (self.source_graphify_binary, self.source_embedding_url, self.source_embedding_model)
        if any(knowledge):
            endpoint = urlsplit(self.source_embedding_url)
            if (not all(knowledge) or not Path(self.source_graphify_binary).is_absolute()
                    or endpoint.scheme not in {"http", "https"} or not endpoint.hostname
                    or endpoint.username is not None or endpoint.password is not None
                    or endpoint.path not in {"", "/"} or endpoint.query or endpoint.fragment):
                raise ValueError("저장소 지식 인덱스에는 Graphify 절대 경로와 임베딩 서버·모델을 지정해 주세요.")
        if self.auth_mode not in {"mock", "supabase"} or self.ai_mode not in {
            "mock",
            "live",
        }:
            raise ValueError("AUTH_MODE / AI_MODE 값이 올바르지 않습니다.")
        if self.app_env != "local" and (
            self.auth_mode == "mock" or self.ai_mode == "mock"
        ):
            raise ValueError("mock 모드는 APP_ENV=local에서만 사용할 수 있습니다.")
        for previews in self.local_screen_previews.values():
            for url in previews.values():
                parsed = urlsplit(url)
                if (self.app_env != "local" or parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}
                        or parsed.username is not None or parsed.password is not None or not parsed.port):
                    raise ValueError("화면 미리보기에는 로컬 HTTP 주소가 필요합니다.")
        if self.native_ui_url or self.native_ui_dir:
            native = urlsplit(self.native_ui_url)
            if (not self.native_ui_dir or not Path(self.native_ui_dir).is_absolute() or native.scheme not in {"http", "https"}
                    or not native.hostname or native.username is not None or native.password is not None or native.query or native.fragment):
                raise ValueError("원본 UI 런타임 주소와 번들 절대 경로를 함께 설정해 주세요.")
        if self.ui_runtime_url or self.ui_runtime_dir:
            runtime = urlsplit(self.ui_runtime_url)
            if (not self.ui_runtime_dir or not Path(self.ui_runtime_dir).is_absolute()
                    or runtime.scheme not in {"http", "https"} or not runtime.hostname
                    or runtime.username is not None or runtime.password is not None
                    or runtime.query or runtime.fragment):
                raise ValueError("UI 런타임에는 공개 HTTP(S) 주소와 번들 디렉터리 절대 경로가 필요합니다.")
        if self.llm_provider not in {"openai", "openrouter"}:
            raise ValueError("지원하지 않는 LLM_PROVIDER입니다.")
        if self.ai_mode == "live" and not self.api_key:
            raise ValueError("live 모드에는 공급자의 서버 API 키가 필요합니다.")
        if self.auth_mode == "supabase" and not self.supabase_url:
            raise ValueError("Supabase URL이 필요합니다.")
        github_app = (
            self.github_app_client_id, self.github_app_client_secret, self.github_app_callback_url,
            self.github_app_slug, self.github_token_encryption_key,
        )
        if any(github_app):
            if not all(github_app):
                raise ValueError("GitHub App 연결 설정을 모두 지정해 주세요.")
            callback = urlsplit(self.github_app_callback_url)
            local_http = (self.app_env == "local" and callback.scheme == "http"
                          and callback.hostname in {"localhost", "127.0.0.1"})
            if ((callback.scheme != "https" and not local_http) or not callback.hostname
                    or callback.username is not None or callback.path != "/github/callback"
                    or callback.query or callback.fragment
                    or not re.fullmatch(r"[a-z0-9-]+", self.github_app_slug)):
                raise ValueError("GitHub App 콜백 주소 또는 앱 이름이 올바르지 않습니다.")
            try:
                Fernet(self.github_token_encryption_key)
            except ValueError:
                raise ValueError("GitHub 토큰 암호화 키가 올바르지 않습니다.") from None
        return self

    @property
    def should_migrate(self):
        return self.auto_migrate if self.auto_migrate is not None else self.auth_mode == 'mock'

    @property
    def local_repository_root_resolved(self):
        return Path(self.local_repository_root).resolve()

    @property
    def model(self):
        return self.llm_model or (
            self.openrouter_model
            if self.llm_provider == "openrouter"
            else self.openai_model
        )

    @property
    def api_key(self):
        return self.llm_api_key or (
            self.openrouter_api_key
            if self.llm_provider == "openrouter"
            else self.openai_api_key
        )


@lru_cache
def settings():
    return Settings()
