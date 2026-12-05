import logging
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from textwrap import indent
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


Reason = Literal["no_question", "too_many", "irrelevant", "repeated", "unclear", "missing", "other"]
REASON_LABELS = {
    "no_question": "질문이 필요했는데 없었어요",
    "too_many": "질문이 너무 많았어요",
    "irrelevant": "질문이 기획과 맞지 않았어요",
    "repeated": "이미 답한 내용을 다시 물었어요",
    "unclear": "질문이나 선택지가 이해하기 어려웠어요",
    "missing": "꼭 필요한 질문이 빠졌어요",
    "other": "기타",
}
FILENAME = "question-feedback.md"
INAPPROPRIATE_HEADING = "\n## 부적합 사례\n"
EMPTY_DOCUMENT = "# 첫 기획 초안 질문 피드백\n\n## 적합 사례\n" + INAPPROPRIATE_HEADING
CASE_HEADING = re.compile(r"^### 초안 ([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\n", re.MULTILINE)
log = logging.getLogger(__name__)


class QuestionFeedbackInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["appropriate", "inappropriate"]
    reasons: list[Reason] = Field(default_factory=list, max_length=6)
    other: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check_reasons(self):
        self.other = self.other.strip()
        if len(set(self.reasons)) != len(self.reasons):
            raise ValueError("같은 사유를 중복 선택할 수 없습니다.")
        if (self.result == "inappropriate") != bool(self.reasons):
            raise ValueError("개선이 필요한 경우에만 사유를 선택해 주세요.")
        if ("other" in self.reasons) != bool(self.other):
            raise ValueError("기타를 선택한 경우에 사유를 입력해 주세요.")
        return self


def is_first_draft(c, proposal, job):
    if not proposal or not job or (
        proposal["status"] != "pending"
        or proposal["job_id"] != job["id"]
        or job["kind"] != "generate"
        or job["base_version"] != 0
        or job["status"] != "waiting_review"
    ):
        return False
    candidate = proposal["candidate"]
    if not all((candidate["prd"]["sections"], candidate["requirements"], candidate["features"],
                candidate["flow"]["nodes"], candidate["screens"])):
        return False
    return not c.execute(
        "SELECT 1 FROM studio_proposals p JOIN studio_jobs j ON j.id=p.job_id "
        "WHERE p.project_id=%s AND p.id<>%s AND j.kind='generate' LIMIT 1",
        (proposal["project_id"], proposal["id"]),
    ).fetchone()


def question_cards(c, job):
    discussions = c.execute(
        "SELECT partial #> '{discussion,questions}' AS questions FROM studio_jobs "
        "WHERE project_id=%s AND kind='discuss' AND status='completed' ORDER BY created_at,id",
        (job["project_id"],),
    ).fetchall()
    clarification_rounds = job["partial"].get("decisions", [])
    generation_questions = (
        [question for round_ in clarification_rounds for question in round_["questions"]]
        if clarification_rounds else job["questions"]
    )
    return [question for turn in discussions for question in turn["questions"] or []] + generation_questions


def case_heading(proposal_id):
    return f"### 초안 {proposal_id}"


def read_feedback(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return EMPTY_DOCUMENT


def reference_cases(c, path, project, job):
    try:
        document = read_feedback(path)
    except (OSError, UnicodeError):
        log.warning("Question feedback examples could not be read")
        return {}

    appropriate, separator, inappropriate = document.partition(INAPPROPRIATE_HEADING)
    if not separator:
        return {}
    sections = {"appropriate": appropriate, "inappropriate": inappropriate}
    matches = {label: list(CASE_HEADING.finditer(section)) for label, section in sections.items()}
    ids = [UUID(match[1]) for entries in matches.values() for match in entries]
    if not ids:
        return {}

    allowed = {
        str(row["id"]) for row in c.execute(
            "SELECT p.id FROM studio_proposals p JOIN studio_projects project ON project.id=p.project_id "
            "JOIN studio_jobs j ON j.id=p.job_id AND j.project_id=project.id "
            "WHERE p.id=ANY(%s) AND project.owner_id=%s AND project.source_id IS NOT DISTINCT FROM %s "
            "AND j.provider=%s AND j.model=%s AND j.ai_mode=%s",
            (ids, project["owner_id"], project["source_id"], job["provider"], job["model"], job["ai_mode"]),
        ).fetchall()
    }
    examples = {}
    for label, section in sections.items():
        recent = []
        end = len(section)
        for match in reversed(matches[label]):
            if match[1] in allowed:
                body = section[match.end():end].strip("\n")
                if len(body) > 2000:
                    body = body[:1000] + "\n…\n" + body[-997:]
                recent.append(body)
                if len(recent) == 2:
                    break
            end = match.start()
        if recent:
            examples[label] = recent
    return examples


def write_feedback(path: Path, document, proposal_id, feedback, prompts, questions):
    appropriate = feedback.result == "appropriate"
    parts = [
        case_heading(proposal_id),
        "적합 여부: " + ("적합" if appropriate else "부적합"),
        f"AI 추가 질문: {'있음' if questions else '없음'} ({len(questions)}개)",
    ]
    if feedback.reasons:
        parts.append("부적합 사유: " + ", ".join(REASON_LABELS[reason] for reason in feedback.reasons))
    if feedback.other:
        parts.append("기타 사유\n\n" + indent(feedback.other, "    "))
    parts.append("**사용자 입력**")
    parts.extend(indent(prompt, "    ") for prompt in prompts)
    if questions:
        parts.append("**AI 질문과 선택지**")
        for question in questions:
            lines = [question["title"]]
            if question.get("description"):
                lines.append(question["description"])
            parts.append(indent("\n".join([*lines, *question["options"]]), "    "))
    entry = "\n\n".join(parts) + "\n"

    suitable, separator, unsuitable = document.partition(INAPPROPRIATE_HEADING)
    if not separator:
        raise OSError("Missing question feedback section")
    if appropriate:
        updated = suitable.rstrip("\n") + "\n\n" + entry + separator + unsuitable
    else:
        updated = document.rstrip("\n") + "\n\n" + entry

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output = NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False)
    temporary_path = Path(output.name)
    try:
        with output:
            output.write(updated)
            output.flush()
            os.fsync(output.fileno())
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
