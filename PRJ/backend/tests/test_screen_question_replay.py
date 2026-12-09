"""Replays the 2026-12-09 ux1209 persona runs (P1, P3, P4, P6) through readiness checks without a model call.

The fixture holds the user messages, candidate screens and model readiness output each check saw. A call that only
answers a screen question the replayed check no longer asked is dropped with its message, as the user would not
have sent it.
"""
import json
from pathlib import Path

import pytest
from app import business_readiness

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "ux1209_screen_questions.json").read_text())
SCREEN_TITLES = {"지금 쓰는 어느 화면을 바꾸면 될까요?", "새 화면은 지금 쓰는 어느 화면을 참고할까요?",
                 "말씀하신 화면이 다음 중 어느 것인가요?", "참고할 화면이 다음 중 어느 것인가요?"}


def replay(check, persona):
    data = FIXTURE["personas"][persona]
    catalog = {screen["id"]: screen for screen in FIXTURE["catalog"]}
    contents = {message["id"]: message["content"] for message in data["messages"]}
    dropped, asked, outputs, generated = set(), [], [], False
    for call in data["calls"]:
        trigger = contents.get(call["trigger_message_id"], "")
        answered = trigger.partition("\n답변: ")[0] if "\n답변: " in trigger else None
        if (call["kind"] == "generate" and generated) or (answered in SCREEN_TITLES and answered not in asked):
            dropped.add(call["trigger_message_id"])
            continue
        if call["ai"] is None:
            asked, blocker = [], False
        else:
            sources = [{**catalog[screen_id], "elements": []} for screen_id in call["source_ids"]]
            context = {"native_ui": {"screens": sources, "reference_screens": FIXTURE["catalog"]},
                       "messages": [{"role": "user", "content": contents[message_id]}
                                    for message_id in call["message_ids"] if message_id not in dropped],
                       "decisions": []}
            result = check(json.loads(json.dumps(call["ai"])), context)
            asked, blocker = [question["title"] for question in result["questions"]], bool(result["source_blocker"])
        generated = call["kind"] == "generate" and not asked and not blocker
        outputs.append((call["call"], asked, blocker))
    return outputs


def screen_questions(outputs):
    return sum(title in SCREEN_TITLES for _, asked, _ in outputs for title in asked)


def recorded(persona):
    return [(call["call"], call["recorded"]["questions"], call["recorded"]["source_blocker"])
            for call in FIXTURE["personas"][persona]["calls"]]


@pytest.mark.parametrize(("persona", "before", "after"), [("P1", 4, 1), ("P3", 1, 1), ("P4", 2, 1), ("P6", 3, 1)])
def test_recorded_screen_question_repeats_stop_after_the_answer_resolves(persona, before, after):
    assert screen_questions(recorded(persona)) == before
    outputs = replay(business_readiness.check, persona)
    assert screen_questions(outputs) == after
    assert all(len(set(asked)) == len(asked) for _, asked, _ in outputs)


def test_resolved_answer_is_kept_when_the_model_picks_another_screen():
    calls = {call["call"]: call for call in FIXTURE["personas"]["P1"]["calls"]}
    call = calls["generate-round-0"]
    catalog = {screen["id"]: screen for screen in FIXTURE["catalog"]}
    contents = {message["id"]: message["content"] for message in FIXTURE["personas"]["P1"]["messages"]}
    context = {"native_ui": {"screens": [{**catalog[i], "elements": []} for i in call["source_ids"]],
                             "reference_screens": FIXTURE["catalog"]},
               "messages": [{"role": "user", "content": contents[i]} for i in call["message_ids"]]}
    result = business_readiness.check(json.loads(json.dumps(call["ai"])), context)
    assert result["questions"] == [] and result["source_blocker"] is None
    assert result["screens"][0]["source_screen_id"] == next(
        screen["id"] for screen in FIXTURE["catalog"] if screen["title"] == "작업지시 등록")


def screen(screen_id, title):
    return {"id": screen_id, "title": title, "path": f"/{screen_id}", "elements": []}


def test_unresolved_screen_answer_is_asked_again_once_then_narrowed_then_stopped():
    sources = [screen("order", "작업지시 등록"), screen("ship", "출하지시 등록"), screen("plan", "생산계획")]
    decision = {"kind": "existing", "source_screen_id": "missing", "native_changes": [], "preview_inputs": ["메모"],
                "grid_preview_columns": [], "reference_quote": None}
    model = {"questions": [], "screens": [decision], "source_blocker": None}
    messages = [{"role": "user", "content": "등록 화면에 메모 칸을 넣어 주세요."}]

    def ask():
        return business_readiness.check(json.loads(json.dumps(model)),
                                        {"native_ui": {"screens": sources}, "messages": messages})

    title = "지금 쓰는 어느 화면을 바꾸면 될까요?"
    assert ask()["questions"][0]["title"] == title
    messages.append({"role": "user", "content": f"{title}\n답변: 지시 넣는 데요"})
    assert ask()["questions"][0]["title"] == title
    messages.append({"role": "user", "content": f"{title}\n답변: 지시 등록하는 곳이요"})
    narrowed = ask()["questions"][0]
    assert narrowed["title"] == "말씀하신 화면이 다음 중 어느 것인가요?"
    assert narrowed["options"] == ["작업지시 등록", "출하지시 등록"]
    messages.append({"role": "user", "content": f"{narrowed['title']}\n답변: 모르겠는데 지시 관련"})
    assert ask() == {"questions": [], "screens": [], "source_blocker": business_readiness.REPEATED_ANSWER}
    messages.append({"role": "user", "content": f"{narrowed['title']}\n답변: 작업지시 등록 화면이에요."})
    assert ask()["screens"][0]["source_screen_id"] == "order"


def test_model_question_answered_twice_is_not_asked_again():
    sources = [screen("order", "작업지시 등록")]
    question = {"key": "remark_rule", "title": "특이사항은 꼭 적어야 하나요?", "description": None,
                "options": ["필수", "선택"]}
    messages = [{"role": "user", "content": "특이사항 칸을 추가해 주세요."}]
    for answer in ("필수", "필수요"):
        result = business_readiness.check({"questions": [question], "screens": [], "source_blocker": None},
                                          {"native_ui": {"screens": sources}, "messages": messages})
        assert result["questions"] == [question]
        messages.append({"role": "user", "content": f"특이사항은 꼭 적어야 하나요 ?\n답변: {answer}"})
    result = business_readiness.check({"questions": [question], "screens": [], "source_blocker": None},
                                      {"native_ui": {"screens": sources}, "messages": messages})
    assert result["source_blocker"] == business_readiness.REPEATED_ANSWER


def test_answer_normalization_needs_one_longest_title():
    screens = [screen("order", "작업지시 등록"), screen("ship", "출하지시 등록"), screen("a", "등록"), screen("b", "등록")]
    resolve = business_readiness.resolve_screen
    assert resolve("답변: ‘작업지시 등록’ 화면이요.", screens) == "order"
    assert resolve("아까 작업지시 등록 화면이라고 했는데요. 그 화면 그대로 참고하세요.", screens) == "order"
    assert resolve("등록이요", screens) is None
    assert resolve("출하지시 등록 말고 작업지시 등록", screens) is None
