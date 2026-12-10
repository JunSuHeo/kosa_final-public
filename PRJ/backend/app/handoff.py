"""Revision-bound business documents. Only explicitly selected business fields are rendered."""
from copy import deepcopy
from io import BytesIO
import re
from xml.sax.saxutils import escape
from urllib.parse import quote
from fastapi import HTTPException
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, TableStyle
from .stage_evidence import excerpt_texts, mask


def redact_code(text, snapshot):
    source = snapshot.get("source_context") or {}
    pack = snapshot.get("implementation_evidence") or {}
    evidence = [*source.get("evidence", []), *pack.get("evidence", [])]
    needles = [source.get("repository", ""), source.get("commit_sha", ""),
               *[item["path"] for item in evidence], *excerpt_texts(evidence)]
    return mask(text, needles, ())


def item_names(s):
    planning = s.get("planning") or {}
    names = {item["id"]: item["title"] for item in (
        *s["prd"]["sections"], *s["requirements"], *s["features"], *s["flow"]["nodes"],
        *s["screens"], *planning.get("scenarios", []),
    )}
    names.update((block["id"], block["label"]) for screen in s["screens"] for block in screen["blocks"])
    names.update((policy["id"], policy["statement"]) for policy in planning.get("policies", []))
    return names


def business_plan(s, version, *, show_ids=True, for_pdf=False):
    prd = s["prd"]
    lines = [f"# 기획서 v{version} · {prd['title']}"]
    if for_pdf:
        lines.append("## 1. 기획내용")
    for section in prd["sections"]:
        lines.extend([f"## {section['title']}", section["content"]])
    for title, values in [("사용자 역할", prd["roles"]), ("플랫폼", prd["platforms"]), ("가정", prd["assumptions"])]:
        if values:
            lines.extend([f"## {title}", *values])
    lines.append("### 요구사항" if for_pdf else "## 요구사항")
    for req in (() if for_pdf else s["requirements"]):
        lines.extend(["### " + (f"{req['id']} · " if show_ids else "") + req["title"], req["description"], *req["acceptance"]])
    for f in s["features"]:
        lines.extend(["### " + (f"{f['id']} · " if show_ids else "") + f["title"], f["description"], f"사용자: {f['actor']}"])
        for field, label in [("preconditions", "사전 조건"), *FIELDS.items()]:
            lines.extend(f"- {label}: {item}" for item in f[field])
    if not for_pdf:
        nodes = {node["id"]: node["title"] for node in s["flow"]["nodes"]}
        if nodes:
            lines.extend(["## 업무 흐름", *nodes.values()])
            for edge in s["flow"]["edges"]:
                lines.append(f"{nodes[edge['source']]} → {nodes[edge['target']]} {edge['label']}")
        for screen in s["screens"]:
            lines.extend([f"### 화면 · {screen['title']}", *[b["label"] for b in screen["blocks"]]])
            lines.extend(f"- 새 입력란: {label}" for label in screen.get("preview_inputs") or [])
    for policy in (s.get("planning") or {}).get("policies", []):
        if policy["status"] in ("confirmed", "unresolved"):
            label = "확정" if policy["status"] == "confirmed" else "확인 필요"
            lines.append(f"- 업무 정책 ({label}): {policy['statement']}")
    planning = s.get("planning") or {}
    lines.extend("- 확인 필요: " + gap for gap in planning.get("gaps", []))
    for case in planning.get("scenarios", []):
        lines.append(f"### 검수 시나리오 · {case['title']}")
        for field, label in (("given", "전제"), ("when", "행동"), ("then", "기대 결과")):
            lines.extend(f"- {label}: {item}" for item in case[field])
    notes = s.get("decision_notes") or []
    if notes:
        lines.append("## 현업 결정 메모")
    for note in notes:
        if note["kind"] == "answer":
            lines.extend([f"- IT 반영 필요 · {note['question']}", f"  현업 답: {note['answer']}"])
        else:
            lines.append(f"- IT 확인 필요 · {note['question']}")
    return redact_code("\n\n".join(lines), s)


FIELDS = {"steps": "정상 동작", "acceptance": "성공 조건", "exceptions": "거부·예외 조건"}


def undecided(value):
    return re.search(r"(?:^|[\s:(])(?:미정|미확정|추후\s*협의|확인\s*필요|TBD)(?:입니다|임)?[.)\s]*$", value, re.I) is not None


def assess(snapshot, version):
    questions = {}
    lines = [f"# 개발명세서 v{version}", "내부 구현은 사내에서 접근이 허용된 자료를 기준으로 결정합니다."]
    if not snapshot["features"]:
        questions["features"] = "개발 대상 기능을 기획서에 추가해 주세요."
    for f in snapshot["features"]:
        lines.extend([f"## {f['id']} · {f['title']}", f"요구사항 {f['requirement_id']} · 사용자 {f['actor']}", f["description"]])
        for key, label in [("preconditions", "사전 조건"), *FIELDS.items()]:
            items = [v.strip() for v in f[key] if v.strip()]
            if key in FIELDS and (not items or any(undecided(item) for item in items)):
                questions[f"{key}:{f['id']}"] = f"{f['title']}의 {label}은 무엇인가요?"
            if items:
                lines.extend([f"### {label}", *["- " + v for v in items]])
    planning = snapshot.get("planning") or {}
    for i, gap in enumerate(planning.get("gaps", [])):
        questions[f"gap:{i}"] = gap
    for p in planning.get("policies", []):
        if p["status"] == "confirmed":
            lines.append(f"- 확정 업무 규칙 {p['id']}: {p['statement']}")
        elif p["status"] == "unresolved":
            questions[f"policy:{p['id']}"] = f"다음 업무 규칙을 확정해 주세요. {p['statement']}"
    for screen in snapshot["screens"]:
        inputs = screen.get("preview_inputs") or []
        if inputs:
            lines.append(f"## 화면 변경 · {screen['title']}")
            lines.extend(f"- 새 입력란: {label}" for label in inputs)
    return {k: redact_code(q, snapshot) for k, q in questions.items()}, redact_code("\n\n".join(lines), snapshot)


def revision(c, pid, version):
    row = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s AND version>0", (pid, version)).fetchone()
    if not row:
        raise HTTPException(404, "확정 기획서를 찾을 수 없습니다.")
    return row["snapshot"]


def result(c, pid, version):
    return c.execute("SELECT questions,specification FROM studio_handoff_reviews WHERE project_id=%s AND version=%s", (pid, version)).fetchone()


def screen_actions(c, pid, version):
    row = c.execute("SELECT screen_actions FROM studio_revisions WHERE project_id=%s AND version=%s",
                    (pid, version)).fetchone()
    return (row["screen_actions"] or []) if row else []


def action_notes(actions, detailed=False):
    if not actions:
        return ""
    lines = ["", "## 화면 시안 후속 조치"]
    for action in actions:
        kind = "IT 수정 필요" if action["kind"] == "fix" else "IT 확인 필요"
        lines.append(f"- {action['screen']} · {kind}: {action['summary']}")
        if detailed:
            lines.extend(["  조치: " + action["action"], "  확인 방법: " + action["procedure"]])
    return "\n".join(lines)


def status(c, pid, version, start=False):
    from .spec_workflow import state
    return state(c, pid, version, start)


def pdf(snapshot, version, actions, images=None):
    if "NanumGothic" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NanumGothic", "NanumGothic.ttf"))
    out = BytesIO()
    styles = [ParagraphStyle(str(size), fontName="NanumGothic", fontSize=size, leading=size*1.55,
                             wordWrap="CJK", spaceAfter=6, keepWithNext=size > 10) for size in (10, 17, 14, 12)]
    story = []

    def cell(value, level=0):
        return Paragraph("<br/>".join(escape(line) for line in value.split("\n")), styles[level])

    def table(headers, rows, widths):
        values = [[cell(redact_code(value, snapshot)) for value in row] for row in [headers, *rows]]
        return LongTable(values, colWidths=widths, repeatRows=1, splitInRow=1, hAlign="LEFT",
                         style=TableStyle([
                             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef9")),
                             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fc")]),
                             ("VALIGN", (0, 0), (-1, -1), "TOP"),
                         ]))

    def picture(data, max_height=340):
        drawing = Image(BytesIO(data))
        scale = min(439 / drawing.imageWidth, max_height / drawing.imageHeight)
        drawing.drawWidth = drawing.imageWidth * scale
        drawing.drawHeight = drawing.imageHeight * scale
        return drawing

    content = business_plan(snapshot, version, for_pdf=True)
    for line in content.splitlines():
        if line.strip():
            heading, _, rest = line.partition(" ")
            level = ("#", "##", "###").index(heading)+1 if heading in ("#", "##", "###") else 0
            story.append(cell(rest if level else line, level))
            if line == "### 요구사항":
                rows = [[r["title"], r["description"], "\n".join(r["acceptance"])] for r in snapshot["requirements"]]
                story.append(table(["항목", "동작", "완료 기준"], rows, [105, 180, 154])
                             if rows else cell("등록된 요구사항이 없습니다."))

    story.append(cell("2. 업무흐름", 2))
    flow = snapshot["flow"]
    names = {node["id"]: node["title"] for node in flow["nodes"]}
    routes = [[names[e["source"]], e["label"], names[e["target"]]] for e in flow["edges"]
              if e["source"] in names and e["target"] in names]
    if images and images.get("flow"):
        story.append(picture(images["flow"]))
    if routes:
        story.append(table(["출발 단계", "분기 조건", "다음 단계"], routes, [164, 111, 164]))
    else:
        story.extend(cell(redact_code(name, snapshot)) for name in names.values())
        if not names:
            story.append(cell("등록된 업무흐름이 없습니다."))

    screen_heading = cell("3. 화면시안", 2)
    if images is None or not snapshot["screens"]:
        story.append(screen_heading)
    for index, screen in enumerate(snapshot["screens"]):
        title = cell(redact_code(screen["title"], snapshot), 3)
        if images is None:
            story.append(title)
            story.extend(cell(redact_code(block["label"], snapshot)) for block in screen["blocks"])
            continue
        comparison = [screen_heading, title] if index == 0 else [title]
        for side, label in (("before", "변경 전"), ("after", "변경 후")):
            key = f"screen-{index}-{side}"
            visual = picture(images[key], max_height=290) if key in images else cell("이전 화면이 없습니다.")
            comparison.extend([cell(label), visual])
        story.append(KeepTogether(comparison))
    if not snapshot["screens"]:
        story.append(cell("등록된 화면시안이 없습니다."))
    for line in redact_code(action_notes(actions), snapshot).splitlines():
        if line.strip():
            story.append(cell(line.removeprefix("## "), 3 if line.startswith("## ") else 0))
    SimpleDocTemplate(out, pagesize=A4, title="확정 기획서").build(story)
    return out.getvalue()


def pdf_document(snapshot, version, actions, previous, *, runtime=None, code_snapshot_id=None):
    from .pdf_capture import capture

    body = pdf(snapshot, version, actions, capture(snapshot, previous, runtime=runtime, code_snapshot_id=code_snapshot_id))
    return Response(body, media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote("기획서.pdf")})


def document(c, pid, version, fmt, snapshot):
    if fmt in ("handoff", "spec"):
        row = result(c, pid, version)
        from .spec_workflow import row_for
        workflow = row_for(c, pid, version)
        if not row or not workflow or not workflow["published_at"]:
            raise HTTPException(409, "해당 버전의 IT상세검토를 완료해 주세요.")
        specification = workflow["final_specification"]
        if fmt == "spec":
            body, name = specification + "\n", "개발명세.md"
        else:
            actions = screen_actions(c, pid, version)
            body = business_plan(snapshot, version) + "\n\n" + specification + action_notes(actions, detailed=True) + "\n"
            name = f"개발인계-v{version}.md"
        media = "text/markdown"
    else:
        body = pdf(snapshot, version, screen_actions(c, pid, version))
        name, media = "기획서.pdf", "application/pdf"
    return Response(body, media_type=media, headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)})


def apply_answers(c, pid, snapshot, questions, answers):
    from pydantic import ValidationError
    from .schema import Snapshot

    candidate = deepcopy(snapshot)
    features = {f["id"]: f for f in candidate["features"]}
    planning = candidate.get("planning") or {}
    policies = {p["id"]: p for p in planning.get("policies", [])}
    for key, prompt in questions.items():
        answer = answers[key].strip()
        if not answer or len(answer) > 2000:
            raise HTTPException(422, "각 보완 답변을 1~2000자로 입력해 주세요.")
        if undecided(answer):
            raise HTTPException(422, "미정인 답변은 확정할 수 없습니다. 적용할 업무 기준을 입력해 주세요.")
        field, _, ref = key.partition(":")
        if field in FIELDS:
            features[ref][field] = [v for v in features[ref][field] if v.strip() and not undecided(v)] + [answer]
        elif field == "policy":
            message = c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s) RETURNING id",
                                (pid, answer)).fetchone()
            policies[ref].update(statement=answer, status="confirmed", origin="user",
                                 evidence=[{"kind": "message", "id": str(message["id"]), "quote": answer}])
        elif field in ("gap", "change"):
            sections = candidate["prd"]["sections"]
            if not sections:
                raise HTTPException(422, "기획서에 업무 내용 항목을 먼저 추가해 주세요.")
            sections[-1]["content"] += f"\n\n{prompt}\n{answer}"
        else:
            raise HTTPException(422, "기획서에서 개발 대상 기능을 먼저 추가해 주세요.")
    if planning:
        planning["gaps"] = []
    try:
        Snapshot.model_validate(candidate)
    except ValidationError:
        raise HTTPException(422, "답변이 기획서 항목의 허용 길이를 초과했습니다.") from None
    return candidate
