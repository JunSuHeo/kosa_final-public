"""Check the Ollama server used by `make up` and download the team's embedding model if it is missing."""
import json

import httpx

from .config import settings
from .source_knowledge import KnowledgeError, embed

# Every machine sharing a DB must use the same weights, or stored vectors and questions stop matching.
MODEL_DIGEST = "85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1"


def installed(client, model):
    response = client.get("/api/tags")
    response.raise_for_status()
    return next((item["digest"] for item in response.json()["models"] if item["name"] == model), None)


def prepare():
    url, model = settings().source_embedding_url, settings().source_embedding_model
    with httpx.Client(base_url=url, timeout=10, trust_env=False) as client:
        try:
            digest = installed(client, model)
        except (httpx.HTTPError, ValueError, KeyError):
            raise SystemExit(
                f"Ollama에 연결할 수 없습니다: {url}\n"
                "Ollama를 설치하고 실행한 뒤 make up을 다시 실행해 주세요. 주소가 다르면 PRJ/.env의 "
                "SOURCE_EMBEDDING_URL을 설정하세요.\nWindows WSL 설정: PRJ/rules/infra.md의 'Ollama 준비'"
            ) from None
        if digest is None:
            print(f"임베딩 모델을 내려받습니다: {model}", flush=True)
            try:
                with client.stream("POST", "/api/pull", json={"model": model}, timeout=300) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if line and (error := json.loads(line).get("error")):
                            raise SystemExit(f"임베딩 모델을 내려받지 못했습니다: {error}")
                digest = installed(client, model)
            except (httpx.HTTPError, ValueError, KeyError):
                raise SystemExit("임베딩 모델을 내려받지 못했습니다. 네트워크와 디스크 공간을 확인해 주세요.") from None
    if digest != MODEL_DIGEST:
        raise SystemExit(f"{model} 모델이 팀에서 사용하는 버전과 다릅니다. 팀 기준 모델을 확인해 주세요.")
    try:
        embed(model, ["ping"], timeout=120)  # The first call also loads the model.
    except (httpx.HTTPError, KnowledgeError, ValueError, KeyError):
        raise SystemExit("Ollama가 임베딩을 만들지 못했습니다. Ollama를 업데이트하거나 다시 설치해 주세요.") from None
    print(f"임베딩 준비 완료: {model}")


if __name__ == "__main__":
    prepare()
