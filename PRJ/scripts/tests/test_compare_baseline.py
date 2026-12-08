"""Mock-only tests for compare_baseline.py. No network; run from PRJ/backend (no DB needed)."""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compare_baseline as cb  # noqa: E402


def snapshot():
    return {
        "prd": {"title": "t", "sections": [{"id": "prd-1", "group": "개요", "title": "개요", "content": "내용"}],
                "roles": ["사용자"], "platforms": ["mobile"], "assumptions": []},
        "requirements": [{"id": "req-1", "title": "r", "description": "d", "priority": "P0", "acceptance": ["a"]}],
        "features": [{"id": "feat-1", "requirement_id": "req-1", "title": "f", "description": "d", "actor": "사용자",
                      "preconditions": [], "steps": ["s"], "exceptions": ["e"], "acceptance": ["a"]}],
        "flow": {"nodes": [{"id": "node-1", "type": "start", "title": "s", "section": "x", "feature_ids": [], "x": 0, "y": 0},
                           {"id": "node-2", "type": "screen", "title": "화면", "section": "x", "feature_ids": ["feat-1"], "x": 320, "y": 0},
                           {"id": "node-3", "type": "end", "title": "e", "section": "x", "feature_ids": [], "x": 640, "y": 0}],
                 "edges": [{"id": "edge-1", "source": "node-1", "target": "node-2", "label": ""},
                           {"id": "edge-2", "source": "node-2", "target": "node-3", "label": ""}]},
        "screens": [{"id": "screen-1", "node_id": "node-2", "title": "화면", "device": "mobile", "layout": "form",
                     "blocks": [{"id": "block-1", "type": "button", "label": "저장", "content": "", "target_screen_id": None}]}],
    }


def fake_post(outputs, cost=0.01, status=200):
    calls = []

    def post(body, key, timeout):
        calls.append(body)
        if status >= 400:
            return status, {}
        text = outputs.pop(0)
        return 200, {"choices": [{"finish_reason": "stop", "message": {"content": text}}], "usage": {"cost": cost, "total_tokens": 100}}

    post.calls = calls
    return post


def edited(snap):
    s = copy.deepcopy(snap)
    s["screens"][0]["blocks"][0]["label"] = "저장 · 확인"
    return s


def test_validate_counts_schema_and_reference_errors():
    assert cb.validate(snapshot())[:2] == (0, 0)
    bad = snapshot()
    bad["features"][0]["requirement_id"] = "req-x"
    assert cb.validate(bad)[1] == 1
    bad = snapshot()
    bad["extra"] = 1
    assert cb.validate(bad)[0] >= 1
    assert cb.validate("x")[0] == 1


def collapsed(snap):
    """Revision that kept only the edited block: the failure seen in the Luna events runs."""
    s = edited(snap)
    s["prd"].update(sections=[], roles=[], platforms=[], assumptions=[])
    s["requirements"], s["features"], s["flow"] = [], [], {"nodes": [], "edges": []}
    return s


def test_score_run_checks_revision_candidate_separately():
    before = snapshot()
    edit = {"target": "block-1", "label": "저장 · 확인"}
    result = cb.score_run("reading-1", before, collapsed(before), edit, [], 1)
    assert result["generation_schema_errors"] == 0 and result["generation_blocking_issues"] == 0
    assert result["revision_schema_errors"] == 0 and result["revision_blocking_issues"] >= 1
    assert result["revision_missing"] is False and result["structural_pass"] is False
    assert "schema_errors" not in result and "blocking_issues" not in result
    ok = cb.score_run("reading-1", before, edited(before), edit, [], 1)
    assert ok["revision_blocking_issues"] == 0 and ok["structural_pass"] is True


def test_missing_revision_is_not_a_zero_change_success():
    before = snapshot()
    edit = {"target": "block-1", "label": "저장 · 확인"}
    result = cb.score_run("reading-1", before, None, edit, [], 1)
    assert result["revision_missing"] is True and result["revision_schema_errors"] is None
    assert result["structural_pass"] is False and result["exact_edit"] is False
    group = cb.aggregate("g", [result], 1)
    assert group["revision_missing"] == 1 and group["revised"] == 0 and group["unexpected_changed_keys"] == 0
    assert "수정 결과 없음" in cb.report_markdown({"groups": [group]})


def test_studio_collapsed_revision_fails_structure(tmp_path):
    before = snapshot()
    record = {"case": "events-1", "edit": {"target": "block-1", "label": "저장 · 확인"},
              "generation": {"proposal": {"candidate": before}}, "revision": {"proposal": {"candidate": collapsed(before)}}}
    studio = tmp_path / "studio"
    studio.mkdir()
    (studio / "events-1.json").write_text(json.dumps(record))
    g = cb.build_summary(tmp_path / "out", studio)["groups"][0]
    assert g["structural_pass"] == 0 and g["generation_blocking_issues"] == 0 and g["revision_blocking_issues"] >= 1
    assert g["unexpected_changed_keys"] > 0


def test_validate_does_not_hide_non_validation_errors(monkeypatch):
    def broken(snapshot):
        raise RuntimeError("db unavailable")

    monkeypatch.setattr(cb, "validate_snapshot", broken)
    try:
        cb.validate(snapshot())
    except RuntimeError:
        pass
    else:
        raise AssertionError("environment error was counted as a schema error")


def test_scope_violation_ignores_exclusion_statements():
    s = snapshot()
    s["prd"]["sections"][0]["content"] = "결제는 제외한다"
    assert cb.scope_violations("reading-1", s) == []
    s["features"][0]["title"] = "결제 기능"
    assert [h["keyword"] for h in cb.scope_violations("rooms", s)] == ["결제"]


def test_edit_check_detects_exact_and_extra_changes():
    before = snapshot()
    edit = {"target": "block-1", "label": "저장 · 확인"}
    assert cb.edit_check(before, edited(before), edit) == (True, [])
    extra = edited(before)
    extra["features"][0]["title"] = "바뀜"
    exact, diff = cb.edit_check(before, extra, edit)
    assert exact is False and diff == ["feature:feat-1"]
    assert cb.edit_check(before, None, edit) == (False, [])
    assert cb.edit_check(before, None, None) == (None, [])


def test_baseline_run_counts_failures_and_never_retries(tmp_path):
    good = json.dumps(snapshot())
    post = fake_post([good, "```json\n" + json.dumps(edited(snapshot())) + "\n```"])
    cb.run_baseline(tmp_path, "m1", "vendor/x", {"reading": "idea"}, 1, 5, "k", post)
    assert len(post.calls) == 2 and post.calls[0]["model"] == "vendor/x"
    record = json.loads((tmp_path / "baseline-m1" / "reading-1.json").read_text())
    result = cb.score_baseline_record(record)
    assert result["structural_pass"] and result["calls"] == 2 and result["cost_usd"] == 0.02

    failing = fake_post([], status=500)
    cb.run_baseline(tmp_path, "m2", "vendor/y", {"reading": "idea"}, 1, 5, "k", failing)
    assert len(failing.calls) == 1  # failed generation: no edit call, no retry
    cb.run_baseline(tmp_path, "m2", "vendor/y", {"reading": "idea"}, 1, 5, "k", failing)
    assert len(failing.calls) == 1  # finished failure is not redone
    bad = cb.score_baseline_record(json.loads((tmp_path / "baseline-m2" / "reading-1.json").read_text()))
    assert not bad["generated"] and not bad["structural_pass"] and bad["unreported_cost_calls"] == 1


def test_non_json_output_is_failure(tmp_path):
    post = fake_post(["not json"])
    cb.run_baseline(tmp_path, "m", "v/x", {"rooms": "i"}, 1, 5, "k", post)
    record = json.loads((tmp_path / "baseline-m" / "rooms-1.json").read_text())
    assert record["generation"]["ok"] is False and record["finished"]


def test_budget_guard_stops_before_next_call(tmp_path):
    post = fake_post([json.dumps(snapshot()), json.dumps(edited(snapshot()))] * 3, cost=0.6)
    try:
        cb.run_baseline(tmp_path, "m", "v/x", {"reading": "i", "rooms": "i"}, 1, 1.0, "k", post)
    except cb.BudgetReached:
        pass
    else:
        raise AssertionError("budget guard did not fire")
    assert len(post.calls) == 2  # 0.6 -> 1.2 >= cap before third call


def test_unknown_cost_reserved_in_budget(tmp_path):
    folder = tmp_path / "baseline-m"
    folder.mkdir()
    (folder / "a.json").write_text(json.dumps({"calls": [{"usage": {}}, {"usage": {"cost": 0.1}}]}))
    assert cb.spent(tmp_path) == 0.1 + cb.UNKNOWN_COST_RESERVE_USD


def test_studio_scoring_and_summary_include_missing_runs(tmp_path):
    before = snapshot()
    record = {"case": "reading-1", "edit": {"target": "block-1", "label": "저장 · 확인"}, "elapsed_seconds": 5,
              "generation": {"proposal": {"candidate": before}, "job": {"usage": [{"tokens": {"cost": 0.02, "total_tokens": 10}}]}},
              "revision": {"proposal": {"candidate": edited(before)}, "job": {"usage": []}}}
    studio = tmp_path / "studio"
    studio.mkdir()
    (studio / "reading-1.json").write_text(json.dumps(record))
    summary = cb.build_summary(tmp_path / "out", studio)
    g = summary["groups"][0]
    assert g["structural_pass"] == 1 and g["expected_runs"] == 6 and g["missing_or_unfinished_runs"] == 5
    assert "studio" in cb.report_markdown(summary)


def blind_fixture(tmp_path, after="edited"):
    before = snapshot()
    before["flow"]["edges"][0]["label"] = "시작함"
    studio = tmp_path / "studio"
    studio.mkdir()
    revision = {"proposal": {"candidate": edited(before)}} if after == "edited" else {"proposal": None}
    (studio / "reading-1.json").write_text(json.dumps({"case": "reading-1", "idea": "독서 모임 앱 아이디어", "edit": {"target": "block-1", "label": "저장 · 확인"},
        "generation": {"proposal": {"candidate": before}}, "revision": revision}))
    out = tmp_path / "out"
    cb.run_baseline(out, "m1", "vendor/secret-model", {"reading": "독서 모임 앱 아이디어"}, 1, 5, "k", fake_post([json.dumps(before), json.dumps(edited(before))]))
    return out, studio


def test_blind_sheet_hides_sources_and_maps_separately(tmp_path):
    out, studio = blind_fixture(tmp_path)
    mapping, sheet, review = cb.blind_sheet(out, studio, seed=1)
    assert set(mapping["reading-1"]) == {"A", "B"} and set(mapping["reading-1"].values()) == {"studio", "baseline-m1"}
    assert "secret-model" not in sheet and "studio" not in sheet.lower() and "baseline" not in sheet
    assert "block-1" not in sheet and "block_id" not in sheet
    assert "reading-1" in review
    assert cb.blind_sheet(out, studio, seed=1)[0] == mapping  # seeded and reproducible


def test_blind_sheet_shows_idea_before_after_edges_and_conditions(tmp_path):
    out, studio = blind_fixture(tmp_path)
    sheet = cb.blind_sheet(out, studio, seed=1)[1]
    assert sheet.count("독서 모임 앱 아이디어") == 1  # once per run
    assert sheet.count("수정 전 (생성 결과)") == 2 and sheet.count("수정 후") >= 2
    assert "버튼 '저장'의 label만 '저장 · 확인'로 변경. 그 외 모든 항목은 유지." in sheet
    assert "s → 화면 (시작함)" in sheet and "화면 → e" in sheet
    assert "검수 조건" in sheet and "예외" in sheet
    assert "[button] 저장" in sheet
    assert "[button] 저장 · 확인" in sheet  # edited label only in the after view


def test_blind_sheet_failed_revision_is_not_replaced_by_before(tmp_path):
    out, studio = blind_fixture(tmp_path, after="failed")
    sheet = cb.blind_sheet(out, studio, seed=1)[1]
    assert "(수정 결과 없음: 실패)" in sheet
    assert sheet.count("[button] 저장 · 확인") == 1  # only the baseline candidate has an after view


def test_blind_sheet_marks_generation_failure(tmp_path):
    studio = tmp_path / "studio"
    studio.mkdir()
    (studio / "reading-1.json").write_text(json.dumps({"case": "reading-1", "idea": "아이디어", "edit": None,
        "generation": {"proposal": None}, "revision": None}))
    sheet = cb.blind_sheet(tmp_path / "out", studio, seed=1)[1]
    assert "(생성 결과 없음: 실패)" in sheet and "(수정 결과 없음: 실패)" in sheet and "(수정 요청 없음: 생성 결과에서 수정할 버튼을 찾지 못해 수정 단계를 진행하지 않음)" in sheet


def run_blind_main(monkeypatch, tmp_path, *extra):
    out, studio = blind_fixture(tmp_path)
    monkeypatch.setattr(cb, "OUT", out)
    monkeypatch.setattr(cb, "STUDIO_DIR", studio)
    cb.main(["blind-sheet", "--seed", "1", *extra])
    return out


def test_blind_sheet_main_writes_sheet_and_private_files_separately(monkeypatch, tmp_path):
    private = tmp_path / "private"
    out = run_blind_main(monkeypatch, tmp_path, "--private-dir", str(private))
    assert (out / "blind-sheet" / "blind-sheet.md").exists()
    assert sorted(p.name for p in (out / "blind-sheet").iterdir()) == ["blind-sheet.md"]
    assert sorted(p.name for p in private.iterdir()) == ["blind-mapping.json", "studio-review-sheet.md"]
    custom = tmp_path / "custom"
    cb.main(["blind-sheet", "--seed", "1", "--sheet-dir", str(custom), "--private-dir", str(private)])
    assert [p.name for p in custom.iterdir()] == ["blind-sheet.md"]


def test_blind_sheet_main_rejects_overlapping_directories(monkeypatch, tmp_path):
    out, studio = blind_fixture(tmp_path)
    monkeypatch.setattr(cb, "OUT", out)
    monkeypatch.setattr(cb, "STUDIO_DIR", studio)
    sheet = tmp_path / "sheet"
    for private in (sheet, sheet / "inner", tmp_path):
        try:
            cb.main(["blind-sheet", "--seed", "1", "--sheet-dir", str(sheet), "--private-dir", str(private)])
        except SystemExit:
            pass
        else:
            raise AssertionError(f"overlapping {private} was accepted")
    assert not sheet.exists() or not any(sheet.iterdir())
    try:
        cb.main(["blind-sheet", "--seed", "1"])
    except SystemExit:
        pass
    else:
        raise AssertionError("--private-dir is required")


def test_plan_estimate_and_model_parsing():
    assert cb.estimate(3, 2, 5)["max_calls_total"] == 3 * 3 * 2 * 2
    assert cb.parse_models(["a-b=x/y"], None) == {"a-b": "x/y"}
    assert cb.parse_models(None, "a=x/y,b=z/w") == {"a": "x/y", "b": "z/w"}


def test_render_hides_prd_title_that_names_the_source():
    s = snapshot()
    s["prd"]["title"] = "Luna 평가 · reading-1"
    text = cb.render(s)
    assert "Luna" not in text and "- 섹션: 개요" in text


def test_blind_sheet_scores_five_criteria(tmp_path):
    before = snapshot()
    studio = tmp_path / "studio"
    studio.mkdir()
    (studio / "reading-1.json").write_text(json.dumps({"case": "reading-1", "idea": "i", "edit": {"target": "block-1", "label": "저장 · 확인"},
        "generation": {"proposal": {"candidate": before}}, "revision": {"proposal": {"candidate": edited(before)}}}))
    sheet = cb.blind_sheet(tmp_path / "out", studio, seed=1)[1]
    header = "| 후보 | 요청 반영 1~5 | 요청 외 변경 없음 1~5 | 일관성 1~5 | 사용 가능성 1~5 | 구체성 1~5 | 근거와 사유 |"
    assert header in sheet and "| A | | | | | | |" in sheet
    for item in ("| 요청 반영 |", "| 요청 외 변경 없음 |", "| 일관성 |", "| 사용 가능성 |", "| 구체성 |"):
        assert item in sheet
