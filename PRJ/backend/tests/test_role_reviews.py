from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
from uuid import uuid4
import pytest
from app.db import connect
from app.role_reviews import (
    ROLES,
    AgentResult,
    evidence_items,
    process_review,
    ready_reviews,
    snapshot_hash,
    validate_evidence,
)
from app.generation import strict_schema
from test_studio import approve, generated, bundle


def start(client, pid, proposal, role=None):
    version = proposal["base_version"]
    assert approve(client, pid, proposal, version).status_code == 200
    body = {"version": version + 1}
    if role is not None:
        body["role"] = role
    r = client.post(
        f"/api/projects/{pid}/reviews", json=body
    )
    assert r.status_code == 201, r.text
    return r.json()


def get_review(client, pid, proposal):
    return client.get(
        f"/api/projects/{pid}/reviews?version={proposal['base_version'] + 1}"
    ).json()


def test_five_independent_reviews_are_idempotent_and_do_not_mutate_planning(client):
    pid, before = generated(client)
    prop = before["proposal"]
    assert approve(client, pid, prop).status_code == 200
    before = bundle(client, pid)
    with ThreadPoolExecutor(2) as pool:
        reports = list(pool.map(lambda _: start(client, pid, prop), range(2)))
    assert reports[0]["id"] == reports[1]["id"]
    report = reports[0]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: process_review(report["id"]), range(2)))
    report = get_review(client, pid, prop)
    assert report["status"] == "completed"
    assert report["snapshot_hash"] == snapshot_hash(prop["candidate"])
    assert {a["role"] for a in report["agents"]} == set(ROLES)
    assert all(
        a["status"] == "completed" and a["result"]["findings"] for a in report["agents"]
    )
    after = bundle(client, pid)
    assert after["revision"] == before["revision"]
    assert after["proposal"] == before["proposal"]
    assert after["project"]["current_version"] == 1
    assert approve(client, pid, prop).status_code == 200
    r = client.post(f"/api/projects/{pid}/reviews", json={"version": 1})
    assert r.status_code == 201
    assert r.json()["id"] == report["id"]
    assert r.json()["snapshot_hash"] == report["snapshot_hash"]


def test_review_target_ownership_and_bad_target_boundaries(client):
    pid, result = generated(client)
    prop = result["proposal"]
    path = f"/api/projects/{pid}/reviews"
    for body in [
        {},
        {"version": 0},
        {"version": 99},
        {"version": 1, "proposal_id": prop["id"]},
    ]:
        assert client.post(path, json=body).status_code in (404, 422)
    assert client.post(path, json={"proposal_id": str(uuid4())}).status_code == 404
    other_pid, other = generated(client)
    assert (
        client.post(path, json={"proposal_id": other["proposal"]["id"]}).status_code
        == 404
    )
    report = start(client, pid, prop)
    for method, url, body in [
        ("get", path + f"?proposal_id={prop['id']}", None),
        ("post", path, {"proposal_id": prop["id"]}),
        ("post", path + f"/{report['id']}/retry", {"role": "qa"}),
    ]:
        assert (
            client.request(
                method, url, json=body, headers={"Authorization": "Bearer local:bob"}
            ).status_code
            == 404
        )
        assert (
            client.request(
                method, url, json=body, headers={"Authorization": ""}
            ).status_code
            == 401
        )
    assert (
        client.post(
            f"/api/projects/{other_pid}/reviews/{report['id']}/retry",
            json={"role": "qa"},
        ).status_code
        == 404
    )


def test_partial_failure_retries_only_failed_role_and_retains_completed_results(
    client, monkeypatch
):
    from app import role_reviews as module

    pid, result = generated(client)
    prop = result["proposal"]
    report = start(client, pid, prop)
    original = module.run_agent
    calls = []

    def fake(role, report):
        calls.append(role)
        if role == "security":
            raise ValueError("private-provider-body-secret")
        return original(role, report)

    monkeypatch.setattr(module, "run_agent", fake)
    process_review(report["id"])
    partial = get_review(client, pid, prop)
    assert partial["status"] == "partial"
    assert len(calls) == 5
    failed = next(a for a in partial["agents"] if a["role"] == "security")
    assert failed["status"] == "failed"
    assert "private-provider-body-secret" not in str(partial)
    retry_url = f"/api/projects/{pid}/reviews/{report['id']}/retry"
    assert client.post(retry_url, json={"role": "qa"}).status_code == 409
    assert client.post(retry_url, json={"role": "security"}).status_code == 200
    assert client.post(retry_url, json={"role": "security"}).status_code == 409
    monkeypatch.setattr(module, "run_agent", original)
    process_review(report["id"])
    final = get_review(client, pid, prop)
    assert final["status"] == "completed"
    for agent in partial["agents"]:
        if agent["role"] != "security":
            assert agent == next(
                a for a in final["agents"] if a["role"] == agent["role"]
            )


def test_fabricated_evidence_is_removed_and_superseded_review_is_not_reused(
    client, monkeypatch, caplog
):
    from app import role_reviews as module

    pid, result = generated(client)
    prop = result["proposal"]
    report = start(client, pid, prop)
    original = module.run_agent

    def bad(role, report):
        result, usage = original(role, report)
        finding = result["findings"][0]
        finding["evidence"][0]["quote"] = "원문에는 존재하지 않는 근거"
        finding["evidence"].append({"target_id": "absent", "quote": "없는 항목의 인용"})
        finding["rationale"] += " 원문에는 존재하지 않는 근거"
        return result, usage

    monkeypatch.setattr(module, "run_agent", bad)
    caplog.set_level("WARNING", logger="app.role_reviews")
    process_review(report["id"])
    done = get_review(client, pid, prop)
    assert done["status"] == "completed"
    for agent in done["agents"]:
        finding = agent["result"]["findings"][0]
        assert finding["evidence"] == [] and finding["severity"] == "suggestion"
        assert agent["result"]["evidence_removed"] == [
            {"finding": 0, "target_id": prop["candidate"]["prd"]["sections"][0]["id"], "reason": "quote_mismatch"},
            {"finding": 0, "target_id": None, "reason": "unknown_evidence"},
        ]
    assert "원문에는 존재하지 않는 근거" not in str(done) and "없는 항목의 인용" not in str(done)
    assert caplog.text.count("role_review_evidence_removed") == len(ROLES)
    assert "quote_mismatch=1 unknown_evidence=1" in caplog.text
    candidate = copy.deepcopy(prop["candidate"])
    candidate["prd"]["sections"][0]["content"] += " 새 결정"
    new = client.post(
        f"/api/projects/{pid}/proposals",
        json={"base_version": 1, "snapshot": candidate},
    ).json()
    assert approve(client, pid, new, 1).status_code == 200
    assert get_review(client, pid, new) is None
    assert (
        client.post(
            f"/api/projects/{pid}/reviews", json={"proposal_id": prop["id"]}
        ).status_code
        == 409
    )
    assert start(client, pid, new)["snapshot_hash"] != report["snapshot_hash"]


def test_review_restart_skips_completed_roles(client, monkeypatch):
    from app import role_reviews as module

    pid, result = generated(client)
    report = start(client, pid, result["proposal"])
    process_review(report["id"])
    with connect() as c:
        c.execute(
            "UPDATE studio_reviews SET status='running' WHERE id=%s", (report["id"],)
        )
        c.execute(
            "UPDATE studio_review_agents SET status='running',result=NULL WHERE review_id=%s AND role='qa'",
            (report["id"],),
        )
    original = module.run_agent
    seen = []

    def record(role, report):
        seen.append(role)
        return original(role, report)

    monkeypatch.setattr(module, "run_agent", record)
    process_review(report["id"])
    assert seen == ["qa"]
    assert get_review(client, pid, result["proposal"])["status"] == "completed"


def test_role_schema_is_strict_and_only_unbacked_evidence_is_removed(client):
    schema = strict_schema(AgentResult)
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["Finding"]["additionalProperties"] is False
    _, result = generated(client)
    items = evidence_items(result["proposal"]["candidate"])
    target, item = next(iter(items.items()))
    quote = next(v for k, v in item.items() if k != "id" and isinstance(v, str) and v)[:20]
    output = {"summary": "요약", "reviewed_checks": [], "findings": [
        {"title": "t", "rationale": "r", "recommendation": "p", "acceptance": [], "evidence": [
            {"target_id": target, "quote": quote}, {"target_id": "absent", "quote": "abc"}, {"target_id": "a\x00b", "quote": "abc"}]},
        {"title": "t", "rationale": "r", "recommendation": "p", "acceptance": [], "evidence": [
            {"target_id": target, "quote": "  "}]},
    ]}
    removed = [
        {"finding": 0, "target_id": None, "reason": "unknown_evidence"},
        {"finding": 0, "target_id": None, "reason": "unknown_evidence"},
        {"finding": 1, "target_id": target, "reason": "quote_mismatch"},
    ]
    assert validate_evidence(output, items) == removed and output["evidence_removed"] == removed
    assert [f["evidence"] for f in output["findings"]] == [[{"target_id": target, "quote": quote}], []]
    clean = {"findings": [{"evidence": [{"target_id": target, "quote": quote}]}]}
    assert validate_evidence(clean, items) == [] and "evidence_removed" not in clean


@pytest.mark.parametrize(("setting", "other"), [
    ("llm_provider", "openai"), ("llm_model", "another-model"),
])
def test_review_runs_with_current_settings_when_pinned_values_differ(client, monkeypatch, setting, other):
    from app import role_reviews
    from app.config import settings

    pid, result = generated(client)
    report = start(client, pid, result["proposal"])
    seen = []
    original = role_reviews.run_agent

    def record(role, report):
        seen.append((report["provider"], report["model"]))
        return original(role, report)

    with monkeypatch.context() as changed:
        changed.setattr(settings(), setting, other)
        changed.setattr(role_reviews, "run_agent", record)
        with connect() as c:
            assert [str(row["id"]) for row in ready_reviews(c)] == [report["id"]]
        process_review(report["id"])
        current = (settings().llm_provider, settings().model)
    assert seen and set(seen) == {current}
    final = get_review(client, pid, result["proposal"])
    assert final["status"] == "completed"
    assert all(len(a["attempts"]) == 1 for a in final["agents"])


def test_live_roles_use_distinct_calls_and_prompts_with_same_snapshot(
    client, monkeypatch
):
    from app import role_reviews as module
    from app.config import settings

    _, result = generated(client)
    s = settings()
    report = {
        "provider": s.llm_provider,
        "model": s.model,
        "ai_mode": "mock",
        "snapshot": result["proposal"]["candidate"],
    }
    valid, _ = module.run_agent("developer", report)
    report["ai_mode"] = "live"
    calls = []

    def capture(stage, context, pinned, system, schema, prompt_version, **kwargs):
        calls.append((stage, copy.deepcopy(context), system))
        assert pinned["ai_mode"] == "live"
        assert prompt_version == module.REVIEW_PROMPT_VERSION
        return valid, {}

    monkeypatch.setattr(module, "structured_completion", capture)
    for role in ROLES:
        module.run_agent(role, report)
    assert {c[0] for c in calls} == {"review_" + r for r in ROLES}
    assert len({c[2] for c in calls}) == 5
    assert all(c[1] == calls[0][1] for c in calls)
    assert all("findings" not in c[1] for c in calls)
    root = Path(module.__file__).resolve().parents[2] / "prompts"
    common = (root / "review.v3.md").read_text(encoding="utf-8")
    for stage, _, system in calls:
        role = stage.removeprefix("review_")
        assert system.startswith(common)
        used = "v2" if role == "security" else "v1"
        assert (root / f"review.{role}.{used}.md").read_text(encoding="utf-8") in system
        assert ("review.security.v1.md" in system) is False
        for other in set(ROLES) - {role}:
            other_used = "v2" if other == "security" else "v1"
            assert (root / f"review.{other}.{other_used}.md").read_text(encoding="utf-8") not in system
    security_system = next(s for st, _, s in calls if st == "review_security")
    assert (root / "review.security.v1.md").read_text(encoding="utf-8") not in security_system
    assert "[A01 접근 제어 실패]" in security_system and "마스킹" in security_system


@pytest.mark.parametrize("source", [False, True])
@pytest.mark.parametrize("legacy", [False, True])
def test_live_review_uses_pinned_common_and_role_versions(client, monkeypatch, source, legacy):
    from app import role_reviews as module

    _, result = generated(client)
    snapshot = copy.deepcopy(result["proposal"]["candidate"])
    if source:
        snapshot["source_context"] = {"snapshot_id": str(uuid4()), "evidence": []}
    from app.config import settings
    s = settings()
    version = module.review_prompt_version(snapshot, legacy=legacy)
    report = {"provider": s.llm_provider, "model": s.model, "ai_mode": "mock",
              "prompt_version": version, "snapshot": snapshot}
    valid, _ = module.run_agent("qa", report)
    monkeypatch.setattr(s, "ai_mode", "live")
    report["ai_mode"] = "live"
    calls = []

    def capture(stage, context, pinned, system, schema, prompt_version, **kwargs):
        calls.append((context, system, prompt_version))
        return valid, {}

    monkeypatch.setattr(module, "structured_completion", capture)
    module.run_agent("qa", report)
    context, system, sent_version = calls[0]
    root = Path(module.__file__).resolve().parents[2] / "prompts"
    assert sent_version == version
    if legacy:
        common = (root / "review.v1.md").read_text(encoding="utf-8")
        expected = common + "\n담당 역할: QA\n집중 검토 기준: " + "; ".join(ROLES["qa"][1])
        assert system.startswith(expected)
        assert "# QA 검토 지침" not in system
    else:
        expected = (root / "review.v3.md").read_text(encoding="utf-8") + "\n\n" + (
            root / "review.qa.v1.md").read_text(encoding="utf-8")
        assert version.endswith("+roles.v3")
        assert system.startswith(expected)
    if source:
        assert "기준 커밋에서 검증된 정적 발췌" in system
        assert "evidence" not in context["snapshot"]["source_context"]
    else:
        assert system == expected


@pytest.mark.parametrize("source", [False, True])
def test_roles_v1_review_keeps_v1_security_file(client, monkeypatch, source):
    from app import role_reviews as module
    from app.config import settings

    _, result = generated(client)
    snapshot = copy.deepcopy(result["proposal"]["candidate"])
    if source:
        snapshot["source_context"] = {"snapshot_id": str(uuid4()), "evidence": []}
    s = settings()
    old = module.review_prompt_version(snapshot).replace("+roles.v3", "+roles.v1")
    assert old in module.LEGACY_ROLES_VERSIONS
    report = {"provider": s.llm_provider, "model": s.model, "ai_mode": "mock", "prompt_version": old, "snapshot": snapshot}
    valid, _ = module.run_agent("security", report)
    monkeypatch.setattr(s, "ai_mode", "live")
    report["ai_mode"] = "live"
    calls = []

    def capture(stage, context, pinned, system, schema, prompt_version, **kwargs):
        calls.append((system, prompt_version))
        return valid, {}

    monkeypatch.setattr(module, "structured_completion", capture)
    module.run_agent("security", report)
    root = Path(module.__file__).resolve().parents[2] / "prompts"
    system, sent = calls[0]
    assert sent == old
    assert (root / "review.security.v1.md").read_text(encoding="utf-8") in system
    assert (root / "review.security.v2.md").read_text(encoding="utf-8") not in system
    assert system.startswith((root / "review.v2.md").read_text(encoding="utf-8"))


@pytest.mark.parametrize("source", [False, True])
def test_roles_v2_review_keeps_v2_common_file(client, monkeypatch, source):
    from app import role_reviews as module
    from app.config import settings

    _, result = generated(client)
    snapshot = copy.deepcopy(result["proposal"]["candidate"])
    if source:
        snapshot["source_context"] = {"snapshot_id": str(uuid4()), "evidence": []}
    s = settings()
    old = module.review_prompt_version(snapshot).replace("+roles.v3", "+roles.v2")
    assert module.pinned_version_allowed(old, snapshot)
    report = {"provider": s.llm_provider, "model": s.model, "ai_mode": "mock", "prompt_version": old, "snapshot": snapshot}
    valid, _ = module.run_agent("security", report)
    monkeypatch.setattr(s, "ai_mode", "live")
    report["ai_mode"] = "live"
    calls = []

    def capture(stage, context, pinned, system, schema, prompt_version, **kwargs):
        calls.append((system, prompt_version))
        return valid, {}

    monkeypatch.setattr(module, "structured_completion", capture)
    module.run_agent("security", report)
    root = Path(module.__file__).resolve().parents[2] / "prompts"
    system, sent = calls[0]
    assert sent == old
    assert system.startswith((root / "review.v2.md").read_text(encoding="utf-8") + "\n\n")
    assert "verification_target)" not in system
    assert (root / "review.security.v2.md").read_text(encoding="utf-8") in system


def test_worker_resumes_roles_v1_review(client):
    from app import role_reviews as module

    pid, result = generated(client)
    report = start(client, pid, result["proposal"])
    old = module.review_prompt_version(result["proposal"]["candidate"]).replace("+roles.v3", "+roles.v1")
    with connect() as c:
        c.execute("UPDATE studio_reviews SET prompt_version=%s WHERE id=%s", (old, report["id"]))
    process_review(report["id"])
    final = get_review(client, pid, result["proposal"])
    assert final["prompt_version"] == old
    assert final["status"] == "completed"


@pytest.mark.parametrize("version", ["review.v1", "review.unsupported.v1"])
def test_worker_preserves_legacy_version_and_rejects_unknown_versions(client, version):
    pid, result = generated(client)
    report = start(client, pid, result["proposal"])
    with connect() as c:
        c.execute("UPDATE studio_reviews SET prompt_version=%s WHERE id=%s", (version, report["id"]))
    process_review(report["id"])
    final = get_review(client, pid, result["proposal"])
    assert final["prompt_version"] == version
    assert final["status"] == ("completed" if version == "review.v1" else "failed")
    if version != "review.v1":
        assert all(a["result"] is None and "프롬프트 버전" in a["error"] for a in final["agents"])


def test_missing_role_prompt_fails_before_model_call(client, monkeypatch):
    from app import role_reviews as module

    _, result = generated(client)
    from app.config import settings
    s = settings()
    snapshot = result["proposal"]["candidate"]
    report = {"provider": s.llm_provider, "model": s.model, "ai_mode": "live",
              "prompt_version": module.review_prompt_version(snapshot), "snapshot": snapshot}
    monkeypatch.setattr(s, "ai_mode", "live")
    original = Path.read_text

    def missing(path, *args, **kwargs):
        if path.name == "review.security.v2.md":
            raise FileNotFoundError("private-deployment-path")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", missing)
    monkeypatch.setattr(module, "structured_completion", lambda *args, **kwargs: pytest.fail("must not call model"))
    with pytest.raises(module.ReviewError, match="검토 지침 파일을 읽을 수 없습니다") as exc:
        module.run_agent("security", report)
    assert "private-deployment-path" not in str(exc.value)


@pytest.mark.parametrize("role", list(ROLES))
def test_selected_review_calls_only_requested_role_and_preserves_planning(client, monkeypatch, role):
    from app import role_reviews as module

    pid, before = generated(client)
    proposal = before["proposal"]
    assert approve(client, pid, proposal).status_code == 200
    before = bundle(client, pid)
    calls = []
    original = module.run_agent

    def capture(selected, report):
        calls.append(selected)
        return original(selected, report)

    monkeypatch.setattr(module, "run_agent", capture)
    report = start(client, pid, proposal, role)
    assert [a["role"] for a in report["agents"]] == [role]
    process_review(report["id"])
    final = get_review(client, pid, proposal)
    assert final["status"] == "completed" and calls == [role]
    assert start(client, pid, proposal, role) == final
    process_review(report["id"])
    assert calls == [role]
    after = bundle(client, pid)
    assert after["proposal"] == before["proposal"] and after["revision"] == before["revision"]
    assert after["project"]["current_version"] == 1


def test_selected_then_other_role_then_all_adds_only_missing_roles(client, monkeypatch):
    from app import role_reviews as module

    pid, before = generated(client)
    proposal = before["proposal"]
    calls = []
    original = module.run_agent

    def capture(role, report):
        calls.append(role)
        return original(role, report)

    monkeypatch.setattr(module, "run_agent", capture)
    first = start(client, pid, proposal, "developer")
    process_review(first["id"])
    first = get_review(client, pid, proposal)
    second = start(client, pid, proposal, "qa")
    assert second["id"] == first["id"] and second["status"] == "queued"
    assert {a["role"] for a in second["agents"]} == {"developer", "qa"}
    process_review(second["id"])
    second = get_review(client, pid, proposal)
    assert second["status"] == "completed" and calls == ["developer", "qa"]
    with ThreadPoolExecutor(2) as pool:
        added = list(pool.map(lambda _: start(client, pid, proposal), range(2)))
    assert added[0]["id"] == added[1]["id"] == first["id"]
    assert len(added[0]["agents"]) == len(ROLES)
    process_review(first["id"])
    final = get_review(client, pid, proposal)
    assert final["status"] == "completed" and sorted(calls) == sorted(ROLES)
    for completed in second["agents"]:
        assert completed == next(a for a in final["agents"] if a["role"] == completed["role"])
    for key in ("id", "snapshot_hash", "provider", "model", "ai_mode", "prompt_version", "created_at"):
        assert final[key] == first[key]


def test_cannot_add_roles_while_review_is_active_and_invalid_role_is_rejected(client):
    pid, before = generated(client)
    proposal = before["proposal"]
    report = start(client, pid, proposal, "qa")
    path = f"/api/projects/{pid}/reviews"
    assert start(client, pid, proposal, "qa")["id"] == report["id"]
    for body in ({"version": 1}, {"version": 1, "role": "security"}):
        assert client.post(path, json=body).status_code == 409
    for role in ("admin", "", ["qa", "ux"]):
        assert client.post(path, json={"proposal_id": proposal["id"], "role": role}).status_code == 422
    assert client.post(path, json={"proposal_id": proposal["id"], "role": "security"},
                       headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert [a["role"] for a in get_review(client, pid, proposal)["agents"]] == ["qa"]


def test_selected_revision_review_reuses_same_revision(client):
    pid, before = generated(client)
    proposal = before["proposal"]
    first = start(client, pid, proposal, "qa")
    process_review(first["id"])
    assert approve(client, pid, proposal).status_code == 200
    response = client.post(f"/api/projects/{pid}/reviews", json={"version": 1, "role": "planner"})
    assert response.status_code == 201
    revision = response.json()
    assert revision["id"] == first["id"] and revision["snapshot_hash"] == first["snapshot_hash"]
    assert {a["role"] for a in revision["agents"]} == {"qa", "planner"}
    process_review(revision["id"])
    final = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    assert final["status"] == "completed" and len(final["agents"]) == 2


def test_all_after_selected_failure_preserves_failure_until_explicit_retry(client, monkeypatch):
    from app import role_reviews as module

    pid, before = generated(client)
    proposal = before["proposal"]
    original = module.run_agent
    calls = []

    def fail_security(role, report):
        calls.append(role)
        if role == "security":
            raise module.ModelError("연결 실패")
        return original(role, report)

    monkeypatch.setattr(module, "run_agent", fail_security)
    report = start(client, pid, proposal, "security")
    process_review(report["id"])
    assert get_review(client, pid, proposal)["status"] == "failed"
    start(client, pid, proposal)
    process_review(report["id"])
    partial = get_review(client, pid, proposal)
    assert partial["status"] == "partial" and calls.count("security") == 1
    assert start(client, pid, proposal) == partial
    assert client.post(f"/api/projects/{pid}/reviews/{report['id']}/retry", json={"role": "security"}).status_code == 200
    monkeypatch.setattr(module, "run_agent", original)
    process_review(report["id"])
    final = get_review(client, pid, proposal)
    assert final["status"] == "completed"
    for completed in (a for a in partial["agents"] if a["status"] == "completed"):
        assert completed == next(a for a in final["agents"] if a["role"] == completed["role"])


def test_replaced_selected_review_keeps_requested_role_scope(client):
    from app.role_reviews import PACK_MISMATCH

    pid, before = generated(client)
    proposal = before["proposal"]
    report = start(client, pid, proposal, "qa")
    with connect() as c:
        c.execute("UPDATE studio_reviews SET status='failed' WHERE id=%s", (report["id"],))
        c.execute("UPDATE studio_review_agents SET status='failed',error=%s WHERE review_id=%s",
                  (PACK_MISMATCH, report["id"]))
    path = f"/api/projects/{pid}/reviews/{report['id']}/retry"
    replacement = client.post(path, json={"role": "qa"})
    assert replacement.status_code == 200
    current = replacement.json()
    assert current["id"] != report["id"] and [a["role"] for a in current["agents"]] == ["qa"]
    assert client.post(path, json={"role": "qa"}).json()["id"] == current["id"]
