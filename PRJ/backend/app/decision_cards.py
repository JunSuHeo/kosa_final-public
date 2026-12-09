"""Recognize common decisions that can be offered even when the model is unavailable."""
import re


DATE_FIELD = r"(?P<field>[\w ]{1,45}?(?:예정일|일자|날짜|기한))"
DATE_INPUT = re.compile(rf"^{DATE_FIELD}(?:\s*(?:입력값|입력란|입력 필드|입력))?(?:의|은|는|이|가)?\s*")
DISPLAY = re.compile(r"목록.*상세|상세.*목록")
PHASE = re.compile(r"임시\s*저장|등록|수정|승인\s*요청|승인|취소")
DISPLAY_PHASE = re.compile(r"(등록|수정)\s*화면")
DATE_RANGE = re.compile(r"날짜\s*(?:범위|유효성)|유효성")
EXISTING_DATE = re.compile(r"기존\s*(?:생산\s*)?계획.{0,35}(?:날짜값|날짜|값).{0,15}(?:없|비어|빈)")
EXISTING_FIELD = re.compile(rf"기존\s+{DATE_FIELD}(?:이|가|을|를|은|는)\s*(?:있|없|비어)")
COMPOUND_DATE = re.compile(r"기존\s*(?:생산\s*)?계획.{0,35}(?:날짜값|날짜|값).{0,15}처리")
UNDECIDED = re.compile(r"미정|미확정|정해지지|확인\s*필요|결정\s*필요")


def assumption_text(question):
    if question.startswith("초안 가정:"):
        return question.removeprefix("초안 가정:").strip()
    return ""


def existing_date_gap(target, question):
    return target in {"planning", "prd"} and bool(EXISTING_DATE.search(question) and UNDECIDED.search(question))


def date_groups(rows, snapshot):
    def category(text):
        if DISPLAY.search(text) and "표시" in text:
            return "display"
        if "필수" in text and (DATE_RANGE.search(text) or "선택 입력" in text):
            return "input"
        return None

    all_policies = (snapshot.get("planning") or {}).get("policies", [])
    unresolved = {policy["id"] for policy in all_policies if policy["status"] == "unresolved"}
    fields = {match["field"] for policy in all_policies if (match := DATE_INPUT.match(policy["statement"]))}
    existing = {}
    for index, row in enumerate(rows):
        if not existing_date_gap(row["target"], row["question"]):
            continue
        named = {name for name in fields if name in row["question"]}
        if not named and (match := EXISTING_FIELD.search(row["question"])):
            named = {match["field"]}
        if len(named) == 1:
            existing.setdefault(next(iter(named)), []).append(index)
    policies = {}
    for index, row in enumerate(rows):
        if row["target"] not in unresolved:
            continue
        text = row["question"]
        field = DATE_INPUT.match(text)
        kind = category(text)
        if field and kind:
            key = (field["field"], kind)
            phases = DISPLAY_PHASE if kind == "display" else PHASE
            scope_text = re.sub(r"수정\s*시\s*처리(?:\s*방식)?", "", text) if kind == "input" else text
            policies.setdefault(key, []).append((index, tuple(dict.fromkeys(phases.findall(scope_text)))))

    decisions = []
    for (field, kind), anchors in policies.items():
        for phase in dict.fromkeys(phase for _, phase in anchors):
            members = [index for index, step in anchors if step == phase]
            assumptions = []
            for index, row in enumerate(rows):
                text = assumption_text(row["question"])
                if (row["target"] not in {"planning", "prd"} or category(text) != kind
                        or existing_date_gap(row["target"], text)):
                    continue
                named = {name for name, topic in policies if topic == kind and name in text}
                candidates = named or {name for name, topic in policies if topic == kind}
                phases = DISPLAY_PHASE if kind == "display" else PHASE
                scope = tuple(dict.fromkeys(phases.findall(text)))
                if candidates == {field} and (scope == phase or (len(anchors) == 1 and (not scope or not phase))):
                    members.append(index)
                    if text not in assumptions:
                        assumptions.append(text)
            if kind == "input":
                compound = any(COMPOUND_DATE.search(rows[i]["question"]) for i in members)
                question = f"{field} 입력 기준"
                if phase:
                    question += f" ({', '.join(phase)})"
                parts = [
                    part("required", "날짜를 꼭 입력해야 하나요?", ("꼭 입력해야 해요", f"{field}은(는) 필수 입력입니다."),
                         ("비워 둬도 돼요", f"{field}은(는) 선택 입력입니다.")),
                    part("validation", "입력할 수 있는 날짜에 제한이 있나요?", ("달력에 있는 날짜면 돼요", f"{field}은(는) 유효한 날짜를 추가 제한 없이 허용합니다."),
                         ("날짜에 제한이 있어요", f"{field} 추가 날짜 제한", True)),
                ]
                if compound:
                    question = f"새 계획을 등록할 때 {field} 입력이 꼭 필요한가요?"
                    assumptions = ["현재 초안은 날짜를 입력해 저장하도록 되어 있어요. 필수 입력 여부와 날짜 제한은 정하지 않았어요."]
                    parts = [
                        part("required", "새 계획에 날짜를 꼭 적어야 하나요?",
                             ("꼭 입력해야 해요", f"새 계획을 등록할 때 {field} 입력은 필수입니다."),
                             ("비워 둬도 돼요", f"새 계획을 등록할 때 {field} 입력은 선택입니다.")),
                        part("validation", "어떤 날짜를 입력할 수 있나요?",
                             ("달력에 있는 날짜면 돼요", f"{field}은(는) 달력에 있는 날짜면 허용합니다."),
                             ("입력할 수 있는 날짜에 제한이 있어요", f"{field}에 적용할 날짜 제한", True)),
                    ]
            else:
                question = f"{field} 표시 범위"
                screens = "·".join(phase or tuple(dict.fromkeys(DISPLAY_PHASE.findall(" ".join(assumptions))))) or "입력"
                if phase:
                    question += f" ({screens} 화면)"
                parts = [part("display", "표시할 화면",
                    (f"{screens} 화면만", f"{field}은(는) {screens} 화면에만 표시합니다."),
                    (f"{screens}+목록", f"{field}은(는) {screens} 화면과 목록 화면에 표시합니다."),
                    (f"{screens}+상세", f"{field}은(는) {screens} 화면과 상세 화면에 표시합니다."),
                    (f"{screens}+목록+상세", f"{field}은(는) {screens} 화면, 목록 화면과 상세 화면에 표시합니다."),
                )]
            decisions.append({"members": members, "question": question, "options": [],
                              "requires_answer": True, "assumption": "\n".join(assumptions), "parts": parts})
    for field, members in existing.items():
        decisions.append({
            "members": members, "question": f"{field}이 없는 기존 계획을 수정할 때도 날짜를 입력해야 하나요?",
            "requires_answer": True, "options": [],
            "assumption": "기존 날짜가 있으면 화면에 보여 줘요. 날짜를 바꾸면 새 날짜를 저장해요.",
            "parts": [part("missing", "기존 계획에 날짜가 없을 때",
                           ("날짜를 비워 둔 채 저장할 수 있어요", f"{field}이 없는 기존 계획을 수정할 때 날짜를 비워 둔 채 저장할 수 있습니다."),
                           ("날짜를 입력해야 저장할 수 있어요", f"{field}이 없는 기존 계획을 수정할 때 날짜를 입력해야 저장할 수 있습니다."))],
        })
    return decisions


def part(id, prompt, *options):
    return {"id": id, "prompt": prompt, "options": [
        {"label": label, "answer": answer, **({"requires_detail": True} if detail else {})}
        for label, answer, *detail in options
    ]}
