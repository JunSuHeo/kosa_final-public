"""Opt-in live evaluation using synthetic Korean text and scanned PDFs only.

Run from backend with the current provider/model credentials in the environment:
uv run --with reportlab --with pillow python ../scripts/evaluate_pdf_planning.py \
  --confirm-live --font ../../output/playwright/noto-sans-kr.ttf --output ../.research/pdf-evaluation.json
No database or application user data is read or written. Timings exclude API/queue/network-to-app latency.

A real PDF instead (--pdf PATH, 1~30 pages like the product upload): page coverage is checked as in attachments.py, the
follow-up/policy messages are generic, and the report keeps only timings, counts, usage and the file hash, never the
analysis, policies or replies (the PDF content stays out of the report):
uv run --frozen python ../scripts/evaluate_pdf_planning.py --confirm-live --pdf /abs/path.pdf --output ../.research/pdf-real.json
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def synthetic(font_path):
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas
    pdfmetrics.registerFont(TTFont("Korean", font_path))
    lines = ["생산계획 비고 선택 업무", "비고 직접 입력을 목록 선택으로 변경합니다.",
             "비고 선택은 선택 사항입니다.", "비고 항목은 등록·수정·삭제할 수 있습니다.",
             "삭제한 항목도 기존 생산계획의 비고 기록은 보존합니다."]
    out = io.BytesIO(); canvas = Canvas(out, pagesize=(600, 800))
    canvas.setFont("Korean", 14)
    for index, line in enumerate(lines):
        canvas.drawString(35, 750 - index * 35, line)
    canvas.showPage(); canvas.save()
    text_pdf = out.getvalue()
    image = Image.new("RGB", (1200, 1600), "white"); draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(font_path, 27)
    for index, line in enumerate(lines):
        draw.text((60, 70 + index * 65), line, font=font, fill="black")
    draw.text((60, 480), "표: 항목 | 선택 여부", font=font, fill="black")
    draw.rectangle((50, 535, 1120, 700), outline="black", width=3)
    draw.line((600, 535, 600, 700), fill="black", width=3)
    draw.text((80, 565), "긴급 생산", font=font, fill="black")
    draw.text((630, 565), "선택 사항", font=font, fill="black")
    draw.text((60, 800), "흐름: 생산계획 등록 → 비고 선택 → 저장", font=font, fill="black")
    scan = io.BytesIO(); image.save(scan, "PDF", resolution=144)
    return [("text.pdf", text_pdf), ("scan-table-flow.pdf", scan.getvalue())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-live", action="store_true", required=True)
    parser.add_argument("--font")
    parser.add_argument("--pdf", type=Path, help="real PDF to analyze instead of the synthetic pair")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    from app.config import settings
    from app.attachments import document_prompt
    from app.document_schema import DocumentAnalysis
    from app.generation import generate, structured_completion
    from app.planning import validate_evidence
    s = settings()
    if s.ai_mode != "live":
        raise SystemExit("AI_MODE=live is required. No mock fallback is allowed.")
    job = {"provider": s.llm_provider, "model": s.model, "ai_mode": "live", "prompt_version": "business.v5", "partial": {}}
    if args.pdf:
        return real_pdf(args, s, job)
    if not args.font:
        raise SystemExit("--font is required for the synthetic PDFs")
    results = []
    for name, data in synthetic(args.font):
        started = time.monotonic()
        analysis, usage = structured_completion("documents", {"filename": name, "page_count": 1}, job,
            document_prompt(), DocumentAnalysis, "document.v1", max_tokens=32000, file=(name, data))
        analysis_seconds = time.monotonic() - started
        assert [p["page"] for p in analysis["pages"]] == [1]
        document = {"id": str(uuid4()), "filename": name, "sha256": hashlib.sha256(data).hexdigest(),
                    "provider": s.llm_provider, "model": s.model, "ai_mode": "live", "prompt_version": "document.v1", "analysis": analysis}
        context = {"idea": "생산계획 비고 변경", "request": "첨부 PDF의 업무를 기획해 주세요.", "documents": [document], "snapshot": {}, "history": [], "conversation_brief": None}
        discussion, discussion_usage = generate("discuss", context, job)
        first_seconds = time.monotonic() - started
        follow, _ = generate("discuss", {**context, "conversation_brief": discussion["brief"], "request": "비고 선택은 선택 사항으로 유지해 주세요."}, job)
        detail_job = {**job, "prompt_version": "business.v6", "partial": {"pipeline_version": "planning.v2"}}
        policies, _ = generate("policy_extract", {"policies": [], "documents": [document], "messages": [{"id": "1", "role": "user", "content": "비고 선택은 선택 사항입니다."}]}, detail_job)
        validation_error = None
        try:
            removed = validate_evidence(policies["policies"], [{"id": "1", "role": "user", "content": "비고 선택은 선택 사항입니다."}], None, documents=[document])
        except RuntimeError as exc:
            validation_error = str(exc)
            removed = []
        combined = json.dumps(analysis, ensure_ascii=False)
        results.append({"file": name, "analysis_seconds": round(analysis_seconds, 3), "first_draft_model_seconds": round(first_seconds, 3),
                        "first_draft_calls": 2, "first_draft_questions": len(discussion["questions"]), "followup_questions": len(follow["questions"]),
                        "followup_analysis_calls": 0, "mentions_optional": "선택" in combined, "mentions_preservation": "보존" in combined,
                        "uncertainties": [p["uncertainties"] for p in analysis["pages"]], "removed_evidence": removed,
                        "confirmed_document_policies": sum(p["status"] == "confirmed" and p["origin"] == "user_document" for p in policies["policies"]),
                        "validation_error": validation_error, "policies": policies, "analysis": analysis, "reply": discussion["reply"], "followup_reply": follow["reply"],
                        "usage": [usage, discussion_usage]})
        print(json.dumps({key: value for key, value in results[-1].items() if key not in {"analysis", "policies", "reply", "followup_reply", "usage"}}, ensure_ascii=False), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"provider": s.llm_provider, "model": s.model, "mode": "live", "timing_scope": "direct model calls; excludes service API and queue", "cases": results}, ensure_ascii=False, indent=2) + "\n")
    assert all(r["first_draft_questions"] == r["followup_questions"] == 0 and r["mentions_optional"] and r["mentions_preservation"] and r["confirmed_document_policies"] and not r["removed_evidence"] and not r["validation_error"] for r in results), "Inspect synthetic model quality in the report"


def real_pdf(args, s, job):
    import io
    from pypdf import PdfReader
    from app.attachments import document_prompt
    from app.document_schema import DocumentAnalysis
    from app.generation import generate, structured_completion
    from app.planning import validate_evidence
    data = args.pdf.read_bytes()
    pages = len(PdfReader(io.BytesIO(data), strict=True).pages)
    if not 1 <= pages <= 30:
        raise SystemExit(f"product accepts 1~30 pages, got {pages}")
    name = "document.pdf"  # the real filename is not sent or recorded
    started = time.monotonic()
    analysis, usage = structured_completion("documents", {"filename": name, "page_count": pages}, job,
        document_prompt(), DocumentAnalysis, "document.v1", max_tokens=32000, file=(name, data))
    analysis_seconds = time.monotonic() - started
    analysis = DocumentAnalysis.model_validate(analysis).model_dump()
    covered = sorted(p["page"] for p in analysis["pages"]) == list(range(1, pages + 1))
    document = {"id": str(uuid4()), "filename": name, "sha256": hashlib.sha256(data).hexdigest(),
                "provider": s.llm_provider, "model": s.model, "ai_mode": "live", "prompt_version": "document.v1", "analysis": analysis}
    context = {"idea": "첨부 PDF 업무", "request": "첨부 PDF의 업무를 기획해 주세요.", "documents": [document], "snapshot": {}, "history": [], "conversation_brief": None}
    t = time.monotonic()
    discussion, discussion_usage = generate("discuss", context, job)
    discuss_seconds = time.monotonic() - t
    messages = [{"id": "1", "role": "user", "content": "첨부 PDF의 업무 규칙을 기준으로 기획해 주세요."}]
    detail_job = {**job, "prompt_version": "business.v6", "partial": {"pipeline_version": "planning.v2"}}
    t = time.monotonic()
    policies, policy_usage = generate("policy_extract", {"policies": [], "documents": [document], "messages": messages}, detail_job)
    policy_seconds = time.monotonic() - t
    evidence_total = sum(len(p.get("evidence") or []) for p in policies["policies"])
    document_evidence = sum(e.get("kind") == "document" for p in policies["policies"] for e in p.get("evidence") or [])
    validation_error = None
    try:
        removed = validate_evidence(policies["policies"], messages, None, documents=[document])
    except RuntimeError as exc:
        validation_error = str(exc)
        removed = []
    items = policies["policies"]
    report = {"provider": s.llm_provider, "model": s.model, "mode": "live",
              "timing_scope": "direct model calls; excludes service API, upload and queue",
              "pdf": {"sha256": document["sha256"], "bytes": len(data), "pages": pages},
              "analysis_seconds": round(analysis_seconds, 3), "pages_covered": covered,
              "analysis_pages": len(analysis["pages"]),
              "pages_with_uncertainties": sum(bool(p.get("uncertainties")) for p in analysis["pages"]),
              "discuss_seconds": round(discuss_seconds, 3), "first_draft_questions": len(discussion["questions"]),
              "policy_extract_seconds": round(policy_seconds, 3), "policies": len(items),
              "document_policies": sum(p.get("origin") == "user_document" for p in items),
              "confirmed_document_policies": sum(p.get("status") == "confirmed" and p.get("origin") == "user_document" for p in items),
              "evidence_total": evidence_total, "document_evidence": document_evidence,
              "policies_with_dropped_evidence": len(removed),
              "dropped_evidence": sum(len(r["evidence"]) for r in removed),
              "dropped_reasons": {k: sum(e["reason"] == k for r in removed for e in r["evidence"])
                                  for k in {e["reason"] for r in removed for e in r["evidence"]}},
              "downgraded_policies": sum(bool(r.get("downgraded")) for r in removed), "validation_error": validation_error,
              "usage": [usage, discussion_usage, policy_usage]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "usage"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
