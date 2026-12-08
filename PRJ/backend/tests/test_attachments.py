import copy
import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
import pytest
import psycopg
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from app import attachments, worker
from app.config import settings
from app.db import connect
from app.planning import validate_evidence
from app.schema import validate_snapshot
from test_source_planning import repos
from test_business_planning import setup_business, job
from test_studio import bundle, approve
from test_accounts import auth_server, create as create_account

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


@pytest.fixture(autouse=True)
def private_files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "attachments_dir", tmp_path / "pdf")


def pdf(text="Notes are optional. Preserve existing records.", pages=1, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(600, 800)
        if text:
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 40 720 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("password")
    out = io.BytesIO(); writer.write(out)
    return out.getvalue()


def upload(client, data=None, name="requirements.pdf", id=None):
    return client.post("/api/attachments", data={"id": str(id or uuid4())}, files={"file": (name, pdf() if data is None else data, "application/pdf")})


def project_with_file(client, repos, file_id):
    _, _, _, body = setup_business(client, repos)
    body.update(id=str(uuid4()), idea="", attachment_ids=[file_id])
    result = client.post("/api/projects", json=body)
    assert result.status_code == 201, result.text
    return result.json()["id"], body


def test_upload_idempotence_private_download_and_delete(client):
    id = str(uuid4()); data = pdf()
    first = upload(client, data, "업무.pdf", id)
    assert first.status_code == 201, first.text
    assert first.json()["page_count"] == 1 and first.json()["analysis"] is None
    assert upload(client, data, "업무.pdf", id).json() == first.json()
    assert upload(client, pdf("different"), "업무.pdf", id).status_code == 409
    path = f"/api/attachments/{id}"
    download = client.get(path + "/content")
    assert download.content == data and "UTF-8''" in download.headers["Content-Disposition"]
    for method, url in [("get", path), ("get", path + "/content"), ("delete", path)]:
        assert getattr(client, method)(url, headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert upload(client, data, "업무.pdf", id).status_code == 201
    assert client.get(path, headers={"Authorization": ""}).status_code == 401
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404
    assert not attachments.path_for(id).exists()


def test_existing_plan_editor_can_attach_without_create_permission(auth_server):
    client, login, _, _ = auth_server
    login()
    assert create_account(client, "pdf-editor", "DEVELOPER").status_code == 201
    with connect() as c:
        previous = c.execute("SELECT permission,enabled FROM studio_role_permissions WHERE role='DEVELOPER' AND permission IN ('plans.create','plans.edit')").fetchall()
        c.execute("UPDATE studio_role_permissions SET enabled=(permission='plans.edit') WHERE role='DEVELOPER' AND permission IN ('plans.create','plans.edit')")
    try:
        login("pdf-editor", "new-password!")
        response = upload(client)
        assert response.status_code == 201, response.text
        id = response.json()["id"]
        with connect() as c:
            c.execute("UPDATE studio_role_permissions SET enabled=false WHERE role='DEVELOPER' AND permission='plans.edit'")
        assert upload(client).status_code == 403
        assert client.delete(f"/api/attachments/{id}").status_code == 403
    finally:
        with connect() as c:
            for row in previous:
                c.execute("UPDATE studio_role_permissions SET enabled=%s WHERE role='DEVELOPER' AND permission=%s", (row["enabled"], row["permission"]))


@pytest.mark.parametrize("data,name,status", [(b"text", "x.pdf", 422), (pdf(), "x.txt", 422), (b"%PDF-broken", "x.pdf", 422),
    (pdf(pages=31), "x.pdf", 422), (pdf(encrypted=True), "x.pdf", 422), (b"%PDF-" + b"x" * attachments.MAX_BYTES, "x.pdf", 413)])
def test_pdf_limits(client, data, name, status):
    assert upload(client, data, name).status_code == status


def test_streaming_body_limit(client):
    prefix = (f'--test\r\nContent-Disposition: form-data; name="id"\r\n\r\n{uuid4()}\r\n'
              '--test\r\nContent-Disposition: form-data; name="file"; filename="x.pdf"\r\nContent-Type: application/pdf\r\n\r\n').encode()
    result = client.post("/api/attachments", content=iter([prefix, b"%PDF-" + b"x" * attachments.MAX_BODY, b"\r\n--test--\r\n"]), headers={"Content-Type": "multipart/form-data; boundary=test"})
    assert result.status_code == 413
    result = client.post("/api/attachments", content=b"", headers={"Content-Length": str(attachments.MAX_BODY + 1)})
    assert result.status_code == 413


def test_file_only_chat_followup_cache_detail_and_approval(client, repos, monkeypatch):
    file = upload(client).json()
    pid, body = project_with_file(client, repos, file["id"])
    assert client.post("/api/projects", json=body).status_code == 201
    other = upload(client).json()
    assert client.post("/api/projects", json={**body, "attachment_ids": [other["id"]]}).status_code == 409
    before = bundle(client, pid)
    assert before["messages"][0]["attachments"][0]["id"] == file["id"]
    assert before["job"]["prompt_version"] == "business.v7"
    worker.process(before["job"]["id"])
    first = bundle(client, pid)
    assert first["job"]["status"] == "completed", first["job"]
    assert [u["stage"] for u in first["job"]["usage"]] == ["documents", "discuss"]
    assert "Notes are optional" in first["messages"][-1]["content"]
    assert first["proposal"] is None and first["project"]["current_version"] == 0
    assert client.delete(f"/api/attachments/{file['id']}").status_code == 409
    def cannot_reread(_):
        raise AssertionError("Completed PDF was reread")
    monkeypatch.setattr(attachments, "path_for", cannot_reread)
    follow = job(client, pid, "discuss", "선택 사항으로 유지해 주세요")
    assert follow["job"]["status"] == "completed", follow["job"]
    assert [u["stage"] for u in follow["job"]["usage"]] == ["discuss"]
    detailed = job(client, pid, "generate")
    assert detailed["job"]["prompt_version"] == "business.v8"
    assert detailed["job"]["status"] == "waiting_review", detailed["job"]
    snapshot = detailed["proposal"]["candidate"]
    assert snapshot["planning"]["version"] == "planning.v2"
    assert snapshot["document_sources"][0]["id"] == file["id"]
    policy = next(p for p in snapshot["planning"]["policies"] if p["origin"] == "user_document")
    assert policy["evidence"][0]["id"] == file["id"] + ":1"
    assert not [i for i in validate_snapshot(snapshot) if i["severity"] == "blocking"]
    tampered = copy.deepcopy(snapshot)
    tampered["document_sources"][0]["analysis"]["summary"] = "changed"
    with connect() as c:
        assert attachments.snapshot_issues(c, pid, tampered)
    with pytest.raises(psycopg.errors.RaiseException), connect() as c:
        c.execute("UPDATE studio_attachments SET analysis=NULL,status='failed' WHERE id=%s", (file["id"],))
    assert approve(client, pid, detailed["proposal"]).status_code == 200
    assert bundle(client, pid)["revision"]["snapshot"]["document_sources"] == snapshot["document_sources"]
    from app.shared_api import public_snapshot
    shared = public_snapshot(snapshot, detailed["project"])
    assert "document_sources" not in shared
    assert all(not p["evidence"] for p in shared["planning"]["policies"])


def test_attachment_binding_limits_cross_owner_and_project(client):
    file = upload(client).json(); other = upload(client).json()
    body = {"id": str(uuid4()), "attachment_ids": [file["id"]]}
    result = client.post("/api/projects", json=body)
    assert result.status_code == 201, result.text
    assert client.post("/api/projects", json={"attachment_ids": [file["id"]]}).status_code == 404
    assert client.post("/api/projects", json={"attachment_ids": [other["id"]]}, headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert client.post("/api/projects", json={"attachment_ids": [other["id"]] * 2}).status_code == 422
    assert client.post("/api/projects", json={"attachment_ids": [str(uuid4()) for _ in range(4)]}).status_code == 422
    assert client.post("/api/projects", json={"idea": ""}).status_code == 422


def test_failed_file_retry_keeps_original_and_reuses_completed_files(client, repos):
    first = upload(client).json(); second = upload(client, pdf("Second policy")).json()
    pid, _ = project_with_file(client, repos, first["id"])
    worker.process(bundle(client, pid)["job"]["id"])
    data = attachments.path_for(second["id"]).read_bytes()
    attachments.path_for(second["id"]).write_bytes(b"corrupt")
    result = job(client, pid, "discuss", "추가 문서도 반영", attachment_ids=[second["id"]])
    assert result["job"]["status"] == "failed"
    assert client.get(f"/api/attachments/{second['id']}").json()["status"] == "failed"
    attachments.path_for(second["id"]).write_bytes(data)
    retried = job(client, pid, "discuss", "추가 문서도 반영")
    assert retried["job"]["status"] == "completed", retried["job"]
    assert sum(u["stage"] == "documents" for u in retried["job"]["usage"]) == 1
    assert len([f for m in retried["messages"] for f in m["attachments"]]) == 2


def test_pdf_checkpoint_restart_preserves_next_stage(client, monkeypatch):
    file = upload(client).json()
    pid = client.post("/api/projects", json={"attachment_ids": [file["id"]]}).json()["id"]
    jid = bundle(client, pid)["job"]["id"]
    original = worker.persist
    interrupted = False
    def interrupt_after_file(id, **values):
        nonlocal interrupted
        if not interrupted and values.get("usage") and values["usage"][-1].get("stage") == "documents":
            interrupted = True
            raise RuntimeError("Synthetic worker restart after file checkpoint")
        return original(id, **values)
    monkeypatch.setattr(worker, "persist", interrupt_after_file)
    worker.process(jid)
    assert bundle(client, pid)["job"]["status"] == "failed"
    assert client.get(f"/api/attachments/{file['id']}").json()["status"] == "ready"
    monkeypatch.setattr(worker, "persist", original)
    def cannot_read(_):
        raise AssertionError("Checkpoint PDF must not be analyzed again")
    monkeypatch.setattr(attachments, "path_for", cannot_read)
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='queued' WHERE id=%s", (jid,))
    worker.process(jid)
    result = bundle(client, pid)
    assert result["job"]["status"] == "awaiting_answers", result["job"]
    assert result["job"]["questions"]


def test_cancelled_analysis_and_replacement_reuse_one_file_result(client, monkeypatch):
    file = upload(client).json()
    pid = client.post("/api/projects", json={"attachment_ids": [file["id"]]}).json()["id"]
    first = bundle(client, pid)["job"]["id"]
    original_path = attachments.path_for(file["id"])
    data = original_path.read_bytes()
    reading, release = Event(), Event()
    reads = []
    class PendingFile:
        def read_bytes(self):
            reads.append(1)
            reading.set()
            assert release.wait(10)
            return data
    monkeypatch.setattr(attachments, "path_for", lambda _: PendingFile())
    with ThreadPoolExecutor(max_workers=2) as pool:
        old = pool.submit(worker.process, first)
        try:
            assert reading.wait(10)
            assert client.post(f"/api/projects/{pid}/jobs/{first}/cancel", json={}).status_code == 200
            second = client.post(f"/api/projects/{pid}/jobs", json={"kind": "discuss", "base_version": 0, "request": "첨부 업무를 정리해 주세요"})
            assert second.status_code == 201, second.text
            replacement = pool.submit(worker.process, second.json()["id"])
        finally:
            release.set()
        old.result(timeout=10)
        replacement.result(timeout=10)
    result = bundle(client, pid)
    assert result["job"]["status"] == "completed", result["job"]
    assert len(reads) == 1


def test_staged_cleanup_removes_expired_file_only(client):
    current = upload(client).json()
    expired_id = str(uuid4())
    data = pdf()
    attachments.path_for(expired_id).write_bytes(data)
    with connect() as c:
        c.execute("INSERT INTO studio_attachments(id,owner_id,filename,size_bytes,page_count,sha256,created_at) SELECT %s,owner_id,filename,size_bytes,page_count,sha256,now()-interval '25 hours' FROM studio_attachments WHERE id=%s", (expired_id, current["id"]))
    attachments.cleanup()
    assert not attachments.path_for(expired_id).exists()
    assert client.get(f"/api/attachments/{expired_id}").status_code == 404
    assert client.get(f"/api/attachments/{current['id']}").status_code == 200


def test_document_evidence_rejects_unknown_pages_quotes_and_uncertain_reading():
    doc = {"id": str(uuid4()), "analysis": {"pages": [{"page": 1, "text": "Optional note", "requirements": [], "visuals": [], "uncertainties": []}]}}
    original = {"id": "policy-doc", "statement": "Note optional", "origin": "user_document", "status": "confirmed", "evidence": [{"kind": "document", "id": doc["id"] + ":1", "quote": "Optional note"}], "replaces": []}
    assert not validate_evidence([copy.deepcopy(original)], [], None, documents=[doc])
    for change in ["page", "quote", "uncertain"]:
        policy = copy.deepcopy(original); source = copy.deepcopy(doc)
        if change == "page": policy["evidence"][0]["id"] = doc["id"] + ":2"
        if change == "quote": policy["evidence"][0]["quote"] = "Made up"
        if change == "uncertain": source["analysis"]["pages"][0]["uncertainties"] = ["Unreadable"]
        removed = validate_evidence([policy], [], None, documents=[source])
        assert removed and policy["status"] == "unresolved" and not policy["evidence"]


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_native_pdf_transport_keeps_model_and_disables_fallback(provider, monkeypatch):
    import json
    from app import generation
    from app.document_schema import DocumentAnalysis
    s = settings()
    monkeypatch.setattr(s, "llm_provider", provider)
    analysis = {"summary": "Synthetic PDF", "pages": [{"page": 1, "text": "Policy", "requirements": [], "visuals": [], "uncertainties": []}]}
    sent = []
    class Response:
        status_code = 200
        def json(self):
            content = json.dumps(analysis)
            return {"id": "synthetic", "status": "completed", "output": [{"content": [{"type": "output_text", "text": content}]}],
                    "choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": {}}
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, headers, json):
            sent.append(json)
            return Response()
    monkeypatch.setattr(generation.httpx, "Client", Client)
    result, _ = generation.structured_completion("documents", {"page_count": 1}, {"provider": provider, "model": s.model, "ai_mode": "mock"},
        "Analyze synthetic PDF", DocumentAnalysis, "document.v1", file=("test.pdf", b"%PDF-test"))
    assert result == analysis and sent[0]["model"] == s.model
    if provider == "openai":
        assert sent[0]["store"] is False
        file = sent[0]["input"][0]["content"][1]
        assert file["type"] == "input_file" and file["detail"] == "high"
        assert file["file_data"].startswith("data:application/pdf;base64,")
    else:
        assert sent[0]["plugins"] == [{"id": "file-parser", "pdf": {"engine": "native"}}]
        assert sent[0]["messages"][1]["content"][1]["type"] == "file"


def test_pdf_revision_is_single_call_preserves_documents_and_enforces_one_use(client, repos, monkeypatch):
    first = upload(client).json()
    pid, _ = project_with_file(client, repos, first["id"])
    worker.process(bundle(client, pid)["job"]["id"])
    initial = job(client, pid, "generate")
    assert approve(client, pid, initial["proposal"]).status_code == 200
    extra = upload(client, pdf("Rename note label to special remarks."), name="change.pdf").json()
    calls = []
    original = worker.generate
    def capture(stage, context, current_job):
        calls.append((stage, copy.deepcopy(context)))
        return original(stage, context, current_job)
    monkeypatch.setattr(worker, "generate", capture)
    revised = job(client, pid, "revise", "문서에 있는 비고 명칭 변경만 반영해 주세요", attachment_ids=[extra["id"]])
    assert revised["job"]["status"] == "waiting_review", revised["job"]
    assert revised["job"]["prompt_version"] == "revision.v2"
    assert [stage for stage, _ in calls] == ["revise"]
    assert {d["id"] for d in calls[0][1]["documents"]} == {first["id"], extra["id"]}
    assert [item["stage"] for item in revised["job"]["usage"]] == ["documents", "revise"]
    candidate = revised["proposal"]["candidate"]
    assert candidate["planning"] == initial["proposal"]["candidate"]["planning"]
    assert {d["id"] for d in candidate["document_sources"]} == {first["id"], extra["id"]}
    staged = upload(client).json()
    blocked = client.post(f"/api/projects/{pid}/jobs", json={"kind":"revise", "base_version":1, "base_proposal_id":revised["proposal"]["id"], "request":"두 번째 변경", "attachment_ids":[staged["id"]]})
    assert blocked.status_code == 409
    with connect() as c:
        assert c.execute("SELECT project_id FROM studio_attachments WHERE id=%s", (staged["id"],)).fetchone()["project_id"] is None
