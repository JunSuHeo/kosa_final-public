from collections import Counter
import re
from typing import Literal

from pydantic import Field, model_validator

from .production_plan_labels import rename_decisions
from .schema import DiscussionV1, NativeChange, PreviewInputLabel, Question, StrictModel


MAX_READINESS_QUESTIONS = 40
OTHER_SOURCE_OPTION = "다른 업무에서 쓰는 화면을 참고할게요"
MISSING_SOURCE = "지금 쓰는 업무 화면을 불러오지 못했어요. 잠시 후 다시 시도해 주세요. 계속 같은 문제가 나면 업무 관리자에게 알려 주세요."
PREVIOUS_MISSING_SOURCE = "원본 화면을 확인할 수 없습니다. 업무 연결에서 검증된 원본 준비를 마친 뒤 해당 업무에서 대화를 시작해 주세요."
UNSUPPORTED_CHANGE = "말씀하신 변경을 지금 쓰는 화면에 보여 주려면 화면 준비가 더 필요해요. 업무 관리자에게 알려 주세요."
SCREEN_MISMATCH = "상세 기획의 화면이 확인된 원본과 일치하지 않습니다. 상세 기획을 다시 시도해 주세요."
REPEATED_ANSWER = "답해 주신 내용으로 진행하지 못했어요. 같은 질문을 반복하지 않도록 여기서 멈출게요. 메뉴에 보이는 화면 이름과 바꿀 내용을 적어 다시 요청해 주세요. 계속 같은 문제가 나면 업무 관리자에게 알려 주세요."
SCREEN_QUESTIONS = {"existing": ("target_screen", "지금 쓰는 어느 화면을 바꾸면 될까요?", "말씀하신 화면이 다음 중 어느 것인가요?"),
                    "derived": ("reference_screen", "새 화면은 지금 쓰는 어느 화면을 참고할까요?", "참고할 화면이 다음 중 어느 것인가요?")}
ANSWER = re.compile(r"^(.+)\n답변: (.+)$", re.MULTILINE)
ANSWER_ENDING = re.compile(r"(?:이에요|예요|이요|입니다|에요|요|임)$")
UNDECIDED = {"", "미정", "미정이에요", "아직미정이에요", "아직정하지않았어요", "아직정하지못했어요",
             "아직결정하지못했어요", "결정하지못했어요", "모르겠어요", "아직모르겠어요"}
REFERENCE_REJECTION = re.compile(
    r"^\s*(?:화면\s*)?(?:은|는|을|를|이|가|으로|로)?\s*(?:말고|아닌|아니고|아니라|제외|참고하지|참고\s*안|사용하지|사용\s*안)"
)


class ScreenDecision(StrictModel):
    kind: Literal["existing", "derived"]
    source_screen_id: str = Field(min_length=1, max_length=160)
    reference_quote: str | None = Field(default=None, min_length=1, max_length=300)
    native_changes: list[NativeChange] = Field(default_factory=list, max_length=50)
    preview_inputs: list[PreviewInputLabel] = Field(default_factory=list, max_length=12)
    grid_preview_columns: list[PreviewInputLabel] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def check_kind(self):
        if self.kind == "derived" and (not self.reference_quote or self.native_changes or self.preview_inputs or self.grid_preview_columns):
            raise ValueError("신규 화면은 사용자가 지정한 원본만 참조합니다.")
        if len(self.preview_inputs) != len(set(self.preview_inputs)):
            raise ValueError("시안에 추가할 입력란 이름이 중복되었습니다.")
        if len(self.grid_preview_columns) != len(set(self.grid_preview_columns)):
            raise ValueError("표에 추가할 열 이름이 중복되었습니다.")
        return self


class Readiness(StrictModel):
    production_plan_remark_label: PreviewInputLabel | None = Field(default=None, exclude_if=lambda value: value is None)
    questions: list[Question] = Field(default_factory=list, max_length=MAX_READINESS_QUESTIONS)
    screens: list[ScreenDecision] = Field(default_factory=list, max_length=20)
    source_blocker: str | None = Field(default=None, min_length=1, max_length=300)

    @model_validator(mode="after")
    def check_outcome(self):
        if sum(map(bool, (self.questions, self.screens, self.source_blocker, self.production_plan_remark_label))) != 1:
            raise ValueError("필수 질문, 준비된 화면, 원본 준비 사유 중 하나가 필요합니다.")
        if len({q.key for q in self.questions}) != len(self.questions):
            raise ValueError("질문 key가 중복되었습니다.")
        return self


class ReadinessDiscussion(DiscussionV1):
    readiness: Readiness


def decided(value):
    return "".join(value.split()).rstrip(".!?") not in UNDECIDED


def discussion_readiness(c, job, discussion_versions):
    discussion = c.execute(
        "SELECT created_at,partial->'discussion' AS discussion FROM studio_jobs "
        "WHERE project_id=%s AND base_version=%s AND kind='discuss' AND status='completed' "
        "AND prompt_version=ANY(%s) AND created_at<=%s ORDER BY created_at DESC,id DESC LIMIT 1",
        (job["project_id"], job["base_version"], sorted(discussion_versions), job["created_at"]),
    ).fetchone()
    if not discussion:
        return [], None
    result = discussion["discussion"] or {}
    blocker = result.get("source_blocker")
    if blocker and blocker not in {MISSING_SOURCE, PREVIOUS_MISSING_SOURCE, UNSUPPORTED_CHANGE}:
        return [], blocker
    questions = result.get("questions", [])
    if not questions:
        return [], None
    earlier = c.execute(
        "SELECT partial->'decisions' AS decisions FROM studio_jobs WHERE project_id=%s AND base_version=%s "
        "AND kind='generate' AND prompt_version=%s AND created_at BETWEEN %s AND %s AND id<>%s "
        "AND partial ? 'decisions'",
        (job["project_id"], job["base_version"], job["prompt_version"], discussion["created_at"], job["created_at"], job["id"]),
    ).fetchall()
    answered = {key.partition(":")[2] for row in earlier for decision in row["decisions"]
                for key, value in decision["answers"].items() if decided(value)}
    answered_titles = {question_title(question["title"]) for row in earlier for decision in row["decisions"]
                       for question in decision.get("questions", [])
                       if decided(decision["answers"].get(question["key"], ""))}
    return [question for question in questions if question["key"] not in answered
            and question_title(question["title"]) not in answered_titles], None


def remaining_questions(decision, suggested):
    unanswered = {
        question["key"].partition(":")[2]: {**question, "key": question["key"].partition(":")[2]}
        for question in decision["questions"] if not decided(decision["answers"].get(question["key"], ""))
    }
    for question in suggested:
        unanswered.setdefault(question["key"], question)
    return list(unanswered.values())[:MAX_READINESS_QUESTIONS]


def reference_options(sources, all_screens=None):
    counts = Counter(screen["title"] for screen in (all_screens if all_screens is not None else sources))
    options = [screen["title"] for screen in sources if counts[screen["title"]] == 1][:4]
    if not options:
        options.append("화면 이름을 잘 모르겠어요")
    if len(options) < 2:
        options.append(OTHER_SOURCE_OPTION)
    return options


def resolve_reference(quote, sources):
    key = " ".join(quote.casefold().split())
    matches = [screen["id"] for screen in sources if key in {
        " ".join(value.casefold().split()) for value in
        (screen["id"], screen["path"], screen["title"], f"{screen['title']} ({screen['path']})",
         f"{screen['title']} ({screen['path']}) [{screen['id']}]")
    }]
    return matches[0] if len(matches) == 1 else None


def has_reference_quote(quote, messages):
    if not any(quote in message for message in messages):
        return False
    expression = re.compile(re.escape(quote), flags=re.IGNORECASE)
    for message in reversed(messages):
        occurrences = list(expression.finditer(message))
        if occurrences:
            return not REFERENCE_REJECTION.match(message[occurrences[-1].end():])
    return False


def question_title(title):
    return re.sub(r"[\s.?!]", "", title.casefold())


def screen_text(value):
    text = re.sub(r"[\s'\"‘’“”.,!?~]", "", value.casefold()).removeprefix("답변:")
    return ANSWER_ENDING.sub("", text).replace("화면", "")


def resolve_screen(text, screens):
    """Exact title/path/ID first, then the one longest title contained in the normalized answer."""
    if exact := resolve_reference(text, screens):
        return exact
    answer = screen_text(text)
    matches = [(len(title), screen["id"]) for screen in screens
               if len(title := screen_text(screen["title"])) >= 2 and title in answer]
    longest = {screen_id for size, screen_id in matches if size == max(matches)[0]} if matches else set()
    return longest.pop() if len(longest) == 1 else None


def screen_answers(messages, decisions, kind):
    """Decided answers to the screen question of this kind, oldest first: (asked again or narrowed, answer)."""
    key, title, narrowed = SCREEN_QUESTIONS[kind]
    titles = {title} | {question["title"] for decision in decisions for question in decision.get("questions", [])
                        if question["key"].partition(":")[2] == key}
    return [(asked == narrowed, answer.strip()) for message in messages for asked, answer in ANSWER.findall(message)
            if (asked in titles or asked == narrowed) and decided(answer)]


def unrepeated(questions, messages, decisions, confirmed):
    """Drop a question already answered twice (same key or title) and the screen question its answer settled."""
    titles = Counter(question_title(title) for message in messages
                     for title, answer in ANSWER.findall(message) if decided(answer))
    keys = Counter(question["key"].partition(":")[2] for decision in decisions for question in decision.get("questions", [])
                   if decided(decision["answers"].get(question["key"], "")))
    settled = {SCREEN_QUESTIONS[kind][0] for kind, screen_id in confirmed.items() if screen_id}
    return [question for question in questions if titles[question_title(question["title"])] < 2
            and keys[question["key"]] < 2 and question["key"] not in settled]


def screen_question(kind, answers, sources, references):
    key, title, narrowed = SCREEN_QUESTIONS[kind]
    if any(was_narrowed for was_narrowed, _ in answers):
        return Readiness(source_blocker=REPEATED_ANSWER).model_dump()
    if len(answers) < 2:
        return Readiness(questions=[Question(
            key=key, title=title,
            description="화면 이름이 기억나지 않으면 어느 메뉴에서 여는지, 무엇을 하는 화면인지 알려 주세요.",
            options=reference_options(sources.values(), references),
        )]).model_dump()
    words = {word for _, answer in answers for word in map(screen_text, answer.split()) if len(word) >= 2}
    counts = Counter(screen["title"] for screen in references)
    options = [screen["title"] for screen in sources.values() if counts[screen["title"]] == 1
               and any(word in screen_text(screen["title"]) for word in words)][:4]
    if not options:
        return Readiness(source_blocker=REPEATED_ANSWER).model_dump()
    return Readiness(questions=[Question(
        key=key, title=narrowed, description="답해 주신 내용과 비슷한 화면이에요. 맞는 화면이 없으면 화면에서 하는 일을 적어 주세요.",
        options=options if len(options) >= 2 else [*options, OTHER_SOURCE_OPTION],
    )]).model_dump()


def merge_existing(screens):
    """Join split decisions for one existing screen; a name repeated in a joined list fails validation as before."""
    merged = {}
    for decision in screens:
        if decision["kind"] != "existing":
            merged[id(decision)] = decision
        elif (first := merged.get(decision["source_screen_id"])) is None:
            merged[decision["source_screen_id"]] = decision
        else:
            merged[decision["source_screen_id"]] = ScreenDecision.model_validate({
                **first, **{key: first[key] + decision[key] for key in ("native_changes", "preview_inputs", "grid_preview_columns")},
            }).model_dump()
    return list(merged.values())


def check(result, context):
    native_context = context.get("native_ui") or {}
    sources = {screen["id"]: screen for screen in native_context.get("screens", []) if not screen.get("source_only")}
    if not sources:
        return Readiness(source_blocker=MISSING_SOURCE).model_dump()
    result = Readiness.model_validate(result).model_dump()
    messages = [message["content"] for message in context.get("messages", []) if message["role"] == "user"]
    if messages and any(line.strip() in {OTHER_SOURCE_OPTION, f"답변: {OTHER_SOURCE_OPTION}"} for line in messages[-1].splitlines()):
        return Readiness(source_blocker=MISSING_SOURCE).model_dump()
    if label := result.pop("production_plan_remark_label", None):
        decisions = rename_decisions(sources.values(), label)
        if not decisions:
            return Readiness(source_blocker=UNSUPPORTED_CHANGE).model_dump()
        result = Readiness(screens=decisions).model_dump()
    result["screens"] = merge_existing(result["screens"])
    references = native_context.get("reference_screens", list(sources.values()))
    decisions = context.get("decisions", [])
    answers = {kind: screen_answers(messages, decisions, kind) for kind in SCREEN_QUESTIONS}
    pool = list({screen["id"]: screen for screen in [*references, *sources.values()]}.values())
    confirmed = {kind: next((screen_id for _, answer in reversed(items)
                             if (screen_id := resolve_screen(answer, pool)) in sources), None)
                 for kind, items in answers.items()}
    if result["questions"]:
        result["questions"] = unrepeated(result["questions"], messages, decisions, confirmed)
        if not result["questions"]:
            return Readiness(source_blocker=REPEATED_ANSWER).model_dump()
    for decision in result["screens"]:
        kind = decision["kind"]
        derived = kind == "derived"
        source = sources.get(decision["source_screen_id"])
        quote = decision["reference_quote"]
        if not source or (derived and source["id"] != confirmed[kind] and (
                resolve_screen(quote, references) != source["id"] or not has_reference_quote(quote, messages))):
            # The screen the user's answer resolved to replaces an invalid choice when it is the only one of its kind.
            if not confirmed[kind] or sum(item["kind"] == kind for item in result["screens"]) != 1:
                return screen_question(kind, answers[kind], sources, references)
            decision["source_screen_id"] = confirmed[kind]
            source = sources[confirmed[kind]]
        changes = decision["native_changes"]
        elements = {element["id"]: element for element in source["elements"]}
        selects = {change["element_id"] for change in changes if change["operation"] == "control" and change["control"] == "select"}
        seen = set()
        for change in changes:
            element = elements.get(change["element_id"])
            operation = change["operation"]
            key = (change["element_id"], operation)
            if (not element or operation not in element["operations"] or key in seen
                    or (operation == "label" and not (change["label"] or "").strip())
                    or (operation == "control" and change["control"] not in {"text", "select"})
                    or (operation == "options" and (change["element_id"] not in selects or not change["options"]
                                                    or any(not option.strip() or len(option) > 120 for option in change["options"])))
                    or (operation == "required" and change["required"] is None)):
                return Readiness(source_blocker=UNSUPPORTED_CHANGE).model_dump()
            seen.add(key)
    return result


def verify_screens(screens, decisions):
    def signature(kind, source, changes, inputs):
        return kind, source, tuple(sorted(change.model_dump_json() for change in map(NativeChange.model_validate, changes))), tuple(inputs)

    expected = Counter(
        (signature(item["kind"], item["source_screen_id"], item["native_changes"], item.get("preview_inputs", [])),
         frozenset(item.get("grid_preview_columns", []))) for item in decisions
    )
    actual = Counter()
    for screen in screens:
        reference = screen.get("reference_screen_ids") or []
        source = screen.get("source_screen_id")
        changes = screen.get("native_changes") or []
        grid_id = screen.get("grid_preview_block_id")
        if (reference and (len(reference) != 1 or source or changes or grid_id)) or not (reference or source):
            raise RuntimeError(SCREEN_MISMATCH)
        shape = signature("derived" if reference else "existing", reference[0] if reference else source,
                          changes, screen.get("preview_inputs") or [])
        grid_columns = frozenset()
        if grid_id:
            table = next((block for block in screen["blocks"] if block["id"] == grid_id and block["type"] == "table"), None)
            matches = [columns for decision_shape, columns in expected if decision_shape == shape and columns
                       and table and all(table["columns"].count(column) == 1 for column in columns)]
            if len(matches) != 1:
                raise RuntimeError(SCREEN_MISMATCH)
            grid_columns = matches[0]
        actual[shape, grid_columns] += 1
    if actual != expected:
        raise RuntimeError(SCREEN_MISMATCH)


def mock_readiness(context):
    sources = [screen for screen in (context.get("native_ui") or {}).get("screens", []) if not screen.get("source_only")]
    if not sources:
        return Readiness(source_blocker=MISSING_SOURCE).model_dump()
    messages = [message["content"] for message in context["messages"] if message["role"] == "user"]
    text = "\n".join(messages)
    latest = next((message for message in reversed(messages) if "비고" in message), "")
    if ("생산계획" in latest and "비고" in latest and "생산특이사항" in latest
            and any(word in latest for word in ("모든", "전체", "모두", "전부"))):
        return Readiness(production_plan_remark_label="생산특이사항").model_dump()
    candidates = [(screen, quote) for screen in sources for quote in
                  (f"{screen['title']} ({screen['path']}) [{screen['id']}]",
                   f"{screen['title']} ({screen['path']})", screen["path"], screen["id"], screen["title"])
                  if quote in text and resolve_reference(quote, sources) == screen["id"]]
    targets = {screen["id"] for screen, _ in candidates}
    derived = any(word in text for word in ("신규 화면", "새 화면", "새 대시보드"))
    if len(targets) != 1 and (derived or len(sources) > 1):
        return Readiness(questions=[Question(
            key="reference_screen" if derived else "target_screen",
            title="새 화면은 지금 쓰는 어느 화면을 참고할까요?" if derived else "지금 쓰는 어느 화면을 바꾸면 될까요?",
            description="화면 이름이 기억나지 않으면 어느 메뉴에서 여는지, 무엇을 하는 화면인지 알려 주세요.",
            options=reference_options(sources),
        )]).model_dump()
    if text.startswith("업무를 개선하고 싶어요.") and len(set(messages)) == 1:
        return Readiness(questions=[Question(
            key="visible_outcome", title="화면에서 어떤 변화가 필요하신가요?",
            options=["필요한 내용을 조회해요", "표시되는 항목 이름을 바꿔요"],
        )]).model_dump()
    source = candidates[0][0] if candidates else sources[0]
    if derived:
        quote = candidates[0][1]
        return Readiness(screens=[ScreenDecision(kind="derived", source_screen_id=source["id"],
                                                 reference_quote=quote)]).model_dump()
    changes = []
    grid = re.search(
        r"(?:[\"“‘']([^\"”’']+)[\"”’']|(?:화면|표)에\s+([^\n]+?))\s*(?:열|컬럼)(?:을|를)?\s*추가",
        text,
    )
    if grid:
        return Readiness(screens=[ScreenDecision(kind="existing", source_screen_id=source["id"],
                                                 grid_preview_columns=[grid[1] or grid[2]])]).model_dump()
    if "열 삭제" in text or "열을 삭제" in text:
        return Readiness(source_blocker=UNSUPPORTED_CHANGE).model_dump()
    inputs = []
    if re.search(r"(?:입력란|입력 칸).{0,20}(?:추가|만들)", text):
        named = re.search(r"[\"“‘']([^\"”’']+)[\"”’']\s*입력", text)
        answer = re.search(r"새 입력란에 어떤 이름을 붙일까요\?\s*\n답변: ([^\n]+)", text)
        picked = answer or named
        if not picked:
            return Readiness(questions=[Question(
                key="input_label", title="새 입력란에 어떤 이름을 붙일까요?",
                options=["작업 메모", "변경 사유"],
            )]).model_dump()
        inputs = [picked[1]]
    if "특이사항" in text:
        element = next((element for element in source["elements"]
                        if element["label"] == "비고" and "label" in element["operations"]), None)
        if not element:
            return Readiness(source_blocker=UNSUPPORTED_CHANGE).model_dump()
        changes.append(NativeChange(element_id=element["id"], operation="label", label="특이사항"))
    return Readiness(screens=[ScreenDecision(kind="existing", source_screen_id=source["id"],
                                             native_changes=changes, preview_inputs=inputs)]).model_dump()


def mock_bind_screens(result, decisions):
    result.pop("native_ui", None)
    result["screens"] = result["screens"][:len(decisions)]
    retained = {screen["id"] for screen in result["screens"]}
    for screen, decision in zip(result["screens"], decisions, strict=True):
        derived = decision["kind"] == "derived"
        screen["source_screen_id"] = None if derived else decision["source_screen_id"]
        screen["reference_screen_ids"] = [decision["source_screen_id"]] if derived else []
        screen["native_changes"] = decision["native_changes"]
        screen["preview_inputs"] = decision["preview_inputs"]
        screen.pop("grid_preview_block_id", None)
        for block in screen["blocks"]:
            block.pop("source_element_id", None)
            if block.get("target_screen_id") not in retained:
                block["target_screen_id"] = None
        if columns := decision["grid_preview_columns"]:
            block = screen["blocks"][0]
            block.update(type="table", columns=["품목", *columns], rows=[])
            screen["grid_preview_block_id"] = block["id"]
    return result
