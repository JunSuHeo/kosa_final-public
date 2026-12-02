import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from app import prepare_embedding
from app.config import settings

MODEL = "fixture-model:latest"


@pytest.fixture
def ollama(monkeypatch):
    state = {"digest": None, "pulls": 0, "pull_error": None, "embed_status": 200,
             "pulled": prepare_embedding.MODEL_DIGEST}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self):
            models = [{"name": MODEL, "digest": state["digest"]}] if state["digest"] else []
            self.reply(200, json.dumps({"models": models}))

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/api/pull":
                state["pulls"] += 1
                if state["pull_error"]:
                    return self.reply(200, json.dumps({"error": state["pull_error"]}) + "\n")
                state["digest"] = state["pulled"]
                return self.reply(200, '{"status":"pulling"}\n{"status":"success"}\n')
            self.reply(state["embed_status"], json.dumps({"embeddings": [[0.1, 0.2]]}))

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings(), "source_embedding_url", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(settings(), "source_embedding_model", MODEL)
    yield state
    server.shutdown()
    server.server_close()


def test_missing_model_is_downloaded_once(ollama):
    prepare_embedding.prepare()
    prepare_embedding.prepare()
    assert ollama["pulls"] == 1


@pytest.mark.parametrize(("change", "message"), [
    ({"digest": "other"}, "버전과 다릅니다"),
    ({"pulled": "other"}, "버전과 다릅니다"),
    ({"pull_error": "disk full"}, "disk full"),
    ({"digest": prepare_embedding.MODEL_DIGEST, "embed_status": 500}, "임베딩을 만들지 못했습니다"),
])
def test_unusable_model_stops_startup(ollama, change, message):
    ollama.update(change)
    with pytest.raises(SystemExit, match=message):
        prepare_embedding.prepare()


def test_unreachable_server_explains_how_to_fix_it(ollama, monkeypatch):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:1")
    with pytest.raises(SystemExit, match="SOURCE_EMBEDDING_URL"):
        prepare_embedding.prepare()
