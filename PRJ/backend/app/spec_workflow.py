"""IT review decisions belong to exactly one confirmed planning revision."""
import re
from datetime import datetime, timezone
from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from psycopg.types.json import Jsonb
from . import handoff
from .role_reviews import ROLES, read_report

PUBLISH_EVIDENCE = "IT 최종 확정 시 추천 조치를 그대로 반영했습니다."
PUBLISH_QUESTIONS = "## IT 최종 확정 시 추천안으로 정리한 현업 질문"
PUBLISH_ANSWER = "초안 기준을 그대로 따르고 개발 중 IT가 확인합니다."

class Decision(BaseModel):
    generation: int = Field(ge=0)
    execution_generation: int | None = Field(default=None, ge=0)
    operation: Literal["answer", "apply", "merge", "fail", "verify", "publish", "request_change", "keep_policy"]
    index: int = Field(default=0, ge=0)
    related_index: int | None = Field(default=None, ge=0)
    section: str = Field(default="", max_length=200)
    sentence: str = Field(default="", max_length=3000)
    evidence: str = Field(default="", max_length=2000)


def report_for(c, pid, version):
    return c.execute("SELECT id,auto_spec,developer_draft,spec_resolutions,spec_error FROM studio_reviews WHERE project_id=%s AND version=%s AND target_key=%s AND proposal_id IS NULL",
                     (pid, version, f"revision:{version}")).fetchone()


def row_for(c, pid, version, lock=False):
    return c.execute("SELECT * FROM studio_spec_workflows WHERE project_id=%s AND version=%s" +
                     (" FOR UPDATE" if lock else ""), (pid, version)).fetchone()


def prepare(c, pid, version, report_id):
    if row_for(c, pid, version):
        return
    workflow = report_for(c,pid,version)
    if not workflow or (workflow["auto_spec"] and workflow["spec_resolutions"] is None):
        return
    report = read_report(c, report_id)
    if {a["role"] for a in report["agents"] if a["status"] == "completed" and a["result"]} != set(ROLES):
        return
    snapshot = handoff.revision(c, pid, version)
    questions, spec = handoff.assess(snapshot, version)
    initial = workflow["developer_draft"] or []
    spec = render_specification(spec, [dict(entry, applied=True, verified=False) for entry in initial])
    resolutions = {entry["key"]:entry for entry in workflow["spec_resolutions"] or []}
    c.execute("INSERT INTO studio_handoff_reviews(project_id,version,questions,specification) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
              (pid, version, Jsonb(questions), spec))
    items = []
    def add(section, sentence, checks, source, title, runtime=False, rationale="", linked_text="", document_only=False, resolution=None):
        section, sentence, title = [handoff.redact_code(x, snapshot) for x in (section, sentence, title)]
        checks = [handoff.redact_code(x, snapshot) for x in checks]
        origin = {"role": source, "title": title, "rationale":handoff.redact_code(rationale,snapshot), "linked_text":linked_text, "section":section,
                  "recommendation":sentence, "checks":checks}
        if resolution:
            sentence, checks = resolution["sentence"], resolution["checks"]
        for i in items:
            if (section, sentence, checks) == (i["section"], i["sentence"], i["checks"]):
                i["document_only"] &= document_only
                i["runtime"] |= runtime
                i["verified"] = i["verified"] and bool(resolution and document_only and not runtime)
                i["sources"].append(origin)
                return
        items.append(dict(section=section, sentence=sentence, checks=checks, sources=[origin],
                          title=title, document_only=document_only, runtime=runtime, applied=bool(resolution), verified=bool(resolution and document_only and not runtime),
                          basis=resolution["basis"] if resolution else [], evidence="개발자 에이전트가 명세와 검수 절차에 반영함" if resolution else "", change_request=""))
    for action in handoff.screen_actions(c, pid, version):
        add(action["screen"], action["action"], [action["procedure"]], "현업 인계", action["summary"], runtime=True,
            resolution=dict(sentence=action["action"],checks=[action["procedure"]],basis=["현업 인계"]) if workflow["auto_spec"] else None)
    for note in snapshot.get("decision_notes") or []:
        # Approval kept these out of the planning text (handoff.business_plan): IT writes them into the specification.
        answered = note["kind"] == "answer"
        sentence = f"현업 결정: {note['answer']}" if answered else f"확정 후 IT 확인: {note['question']}"
        check = (f"현업 답이 명세와 화면에 반영됐는지 확인: {note['question']}" if answered
                 else "기획 의미 검토의 지적이 해소됐는지 확인")
        add("현업 결정 메모", sentence, [check], "현업 인계", note["question"],
            resolution=dict(sentence=sentence, checks=[check], basis=["현업 인계"]) if workflow["auto_spec"] else None)
    titles = handoff.item_names(snapshot)
    for agent in report["agents"]:
        for n,f in enumerate(agent["result"]["findings"]):
            section = ", ".join(dict.fromkeys(titles[e["target_id"]] for e in f["evidence"] if titles.get(e["target_id"]))) or "구현 기준"
            quotes = [e.get("quote") for e in f["evidence"] if e["target_id"] in titles]
            linked = next((q for q in quotes if q and q in spec), "")
            add(section, f["recommendation"], f["acceptance"], ROLES[agent["role"]][0], f["title"], runtime=f.get("verification_target") == "runtime",
                rationale=f["rationale"], linked_text=linked, resolution=resolutions.get(f"{agent['role']}/{n}"), document_only=f.get("verification_target") == "specification")
    previous = c.execute("SELECT version,items FROM studio_spec_workflows WHERE project_id=%s AND version<%s ORDER BY version DESC LIMIT 1",
                         (pid, version)).fetchone()
    if previous:
        for index,old in enumerate(previous["items"]):
            matching = next((i for i in items if all(i[k] == old[k] for k in ("section","sentence","checks"))), None)
            if not matching:
                matching = dict(old, verified=False, evidence="", change_request="")
                items.append(matching)
            for origin in old["sources"]:
                if origin not in matching["sources"]:
                    matching["sources"].append(origin)
            votes = {}
            for agent in report["agents"]:
                opinions = [v for v in agent["result"].get("impacts", []) if v["index"] == index]
                if len(opinions) == 1:
                    votes[agent["role"]] = opinions[0]["assessment"]
            matching["impacts"] = votes
            matching["previous_version"] = previous["version"]
            unchanged = len(votes) == len(ROLES) and set(votes.values()) == {"unaffected"}
            if old["verified"] and unchanged:
                matching.update(applied=True, verified=True, evidence=old["evidence"])
            elif old["verified"]:
                matching["previous_evidence"] = old["evidence"]
    c.execute("INSERT INTO studio_spec_workflows(project_id,version,items) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
              (pid, version, Jsonb(items)))


def render_specification(base, items):
    lines = base.splitlines()
    for item in items:
        if not item["applied"]:
            continue
        section = item["section"]
        heading = next((n for n,line in enumerate(lines) if line.startswith("## ") and
                        (line[3:] == section or line.endswith(" · " + section))), None)
        if heading is None:
            lines.extend(["", "## " + section])
            end = len(lines)
        else:
            end = next((n for n in range(heading + 1,len(lines)) if lines[n].startswith("## ")), len(lines))
        content = ["", item["sentence"], *["- 검증 기준: " + check for check in item["checks"]]]
        if item["verified"]:
            content.append("- 검증 결과: " + item["evidence"])
        lines[end:end] = content + [""]
    return "\n".join(lines)


def state(c, pid, version, start=False):
    snapshot = handoff.revision(c, pid, version)
    report = report_for(c, pid, version)
    roles = {} if not report else {a["role"]: a["status"] for a in c.execute(
        "SELECT role,status FROM studio_review_agents WHERE review_id=%s", (report["id"],)).fetchall()}
    if report and (start or (set(roles) == set(ROLES) and set(roles.values()) == {"completed"})):
        prepare(c, pid, version, report["id"])
    row = row_for(c, pid, version)
    modern = report["auto_spec"] if report else not handoff.result(c,pid,version)
    if start and report and report["spec_error"]:
        c.execute("UPDATE studio_reviews SET status='queued',spec_error=NULL WHERE id=%s AND spec_error IS NOT NULL", (report["id"],))
    from .shared_api import masked_title
    if modern:
        project = c.execute("SELECT idea FROM studio_projects WHERE id=%s",(pid,)).fetchone()
        snapshot["prd"]["title"] = masked_title(project, snapshot["prd"]["title"])
    base = dict(auto_spec=modern, plan=handoff.business_plan(snapshot,version,show_ids=False) if modern else "",
                item_names={key: handoff.redact_code(name, snapshot) for key, name in handoff.item_names(snapshot).items()},
                draft_changes=(report["developer_draft"] or []) if report else [], spec_error=report["spec_error"] if report else None,roles=roles, report_id=report["id"] if report else None, ready=False, questions={},
                screen_actions=handoff.screen_actions(c, pid, version))
    if not row:
        return dict(base, status="not_started")
    draft = handoff.result(c, pid, version)
    published = row["published_at"] is not None
    # Publishing closes the remaining questions with their recommendation (decide, PUBLISH_QUESTIONS).
    questions = {} if published else dict(draft["questions"])
    for n,item in enumerate(row["items"]):
        if item["change_request"]:
            questions[f"change:{n}"] = item["change_request"]
    execution = c.execute("SELECT generation,results FROM studio_spec_executions WHERE project_id=%s AND version=%s",
                          (pid, version)).fetchone()
    results = execution["results"] if execution else {}
    runtime_checks = []
    for index, item in enumerate(row["items"]):
        if item["runtime"]:
            result = results.get(str(index), {})
            runtime_checks.append(dict(index=index, title=item["title"], checks=item["checks"],
                status=result.get("status", "passed" if item["verified"] else "pending"),
                evidence=result.get("evidence", item["evidence"] if item["verified"] else ""),
                recorded_at=result.get("recorded_at")))
    return {**base, "status":"completed" if published else "blocked" if questions else "draft",
            "ready":published, "questions":questions, "specification":row["final_specification"] or render_specification(draft["specification"], row["items"]),
            "items":row["items"], "generation":row["generation"], "runtime_checks":runtime_checks,
            "execution_generation":execution["generation"] if execution else 0}


def decide(c, pid, version, actor, decision):
    row = row_for(c, pid, version)
    if row and not row["published_at"]:
        row = row_for(c, pid, version, lock=True)
    if not row or row["generation"] != decision.generation:
        raise HTTPException(409, "검토 상태가 변경되었습니다. 최신 목록을 확인해 주세요.")
    latest = c.execute("SELECT version FROM studio_revisions WHERE project_id=%s ORDER BY version DESC LIMIT 1", (pid,)).fetchone()
    if latest["version"] != version:
        raise HTTPException(409, "새로 확정된 기획서에서 검토해 주세요.")
    items = row["items"]
    if row["published_at"]:
        if (decision.operation not in {"verify", "fail"} or decision.index >= len(items)
                or not items[decision.index]["runtime"]):
            raise HTTPException(409, "발행한 개발명세는 변경할 수 없습니다. 개발 후 실행 검수만 기록할 수 있습니다.")
        item = items[decision.index]
        if ((decision.section and decision.section.strip() != item["section"])
                or (decision.sentence and decision.sentence.strip() != item["sentence"])):
            raise HTTPException(409, "발행한 명세 문장은 변경할 수 없습니다.")
        evidence = handoff.redact_code(decision.evidence.strip(), handoff.revision(c, pid, version))
        if not evidence:
            raise HTTPException(422, "실행 검수 결과를 입력해 주세요.")
        c.execute("INSERT INTO studio_spec_executions(project_id,version) VALUES (%s,%s) ON CONFLICT DO NOTHING", (pid, version))
        execution = c.execute("SELECT generation,results FROM studio_spec_executions WHERE project_id=%s AND version=%s FOR UPDATE",
                              (pid, version)).fetchone()
        if execution["generation"] != decision.execution_generation:
            raise HTTPException(409, "실행 검수 상태가 변경되었습니다. 최신 결과를 확인해 주세요.")
        results = execution["results"]
        results[str(decision.index)] = dict(status="passed" if decision.operation == "verify" else "failed", evidence=evidence,
                                            recorded_by=actor, recorded_at=datetime.now(timezone.utc).isoformat())
        c.execute("UPDATE studio_spec_executions SET results=%s,generation=generation+1 WHERE project_id=%s AND version=%s",
                  (Jsonb(results), pid, version))
        return state(c, pid, version)
    if decision.operation == "publish":
        if any(i["change_request"] for i in items):
            raise HTTPException(409, "업무 기준 변경 요청을 먼저 확인해 주세요.")
        # 2026-12-11 JS: IT final confirmation takes each remaining action's recommendation (its current sentence and
        # checks) as the developer's answer does; runtime checks still wait for after development.
        for i in items:
            if not i["applied"] or (not i["runtime"] and not i["verified"]):
                i.update(applied=True, verified=not i["runtime"], evidence=PUBLISH_EVIDENCE if not i["runtime"] else "")
        draft = handoff.result(c,pid,version)
        final = render_specification(draft["specification"], items)
        # 2026-12-11 JS: remaining business questions no longer block; each keeps the confirmed plan's wording.
        if draft["questions"]:
            final += "\n\n" + PUBLISH_QUESTIONS + "\n" + "\n".join(f"- {q}\n  - 추천안: {PUBLISH_ANSWER}" for q in draft["questions"].values())
        final += "\n\n## 설계 검토와 개발 후 실행 검수\n개발 전 설계 검토를 완료한 명세입니다. 실제 실행 검수는 개발 후 별도로 기록합니다. 명세 발행은 실행 검수의 통과를 뜻하지 않습니다."
        c.execute("UPDATE studio_spec_workflows SET items=%s,published_by=%s,final_specification=%s,published_at=now(),generation=generation+1 WHERE project_id=%s AND version=%s",
                  (Jsonb(items),actor,final,pid,version))
    else:
        if decision.index >= len(items):
            raise HTTPException(422, "조치 항목을 선택해 주세요.")
        item = items[decision.index]
        snapshot = handoff.revision(c,pid,version)
        evidence = handoff.redact_code(decision.evidence.strip(), snapshot)
        if not evidence and decision.operation not in ("apply","answer"):
            raise HTTPException(422, "판단 근거를 입력해 주세요.")
        if decision.operation == "answer":
            report = c.execute("SELECT provider,model,ai_mode,auto_spec FROM studio_reviews WHERE project_id=%s AND target_key=%s",
                               (pid,f"revision:{version}")).fetchone()
            if not report or not report["auto_spec"] or not decision.sentence.strip() or item["change_request"]:
                raise HTTPException(422,"확정할 개발 기준을 입력해 주세요.")
            from .generation import use_current_model
            from .developer_spec import apply_answer
            try:
                answer = apply_answer(use_current_model(report), item, decision.sentence.strip(), handoff.business_plan(snapshot,version))
            except Exception as exc:
                raise HTTPException(503,"답을 명세에 반영하지 못했습니다. 다시 저장해 주세요.") from exc
            item["answer"] = handoff.redact_code(decision.sentence.strip(),snapshot)
            if answer.business_question.strip():
                item.update(change_request=handoff.redact_code(answer.business_question,snapshot), verified=False)
            else:
                item.update(sentence=handoff.redact_code(answer.sentence,snapshot),
                            checks=[handoff.redact_code(v,snapshot) for v in answer.checks],
                            applied=True,verified=not item["runtime"],
                            evidence="개발자가 결정한 기준을 반영했습니다." if not item["runtime"] else "")
        elif decision.operation == "merge":
            other = decision.related_index
            if other is None or other >= len(items) or other == decision.index or item["change_request"] or items[other]["change_request"]:
                raise HTTPException(422, "같은 조치로 해결할 항목 두 건을 선택해 주세요.")
            linked = items.pop(other)
            item["sources"] += linked["sources"]
            item["checks"] = list(dict.fromkeys(item["checks"] + linked["checks"]))
            item.update(document_only=item["document_only"] and linked["document_only"], runtime=item["runtime"] or linked["runtime"], verified=False, applied=False, evidence="", merge_reason=evidence)
        elif decision.operation == "fail":
            item.update(verified=False, evidence=evidence)
        elif decision.operation == "request_change":
            item.update(change_request=evidence, verified=False)
        elif decision.operation == "keep_policy":
            if not item["change_request"]:
                raise HTTPException(409, "대기 중인 변경 요청이 없습니다.")
            item.update(change_request="", planner_decision=evidence)
        else:
            if item["change_request"] or not decision.section.strip() or not decision.sentence.strip():
                raise HTTPException(409, "업무 기준과 명세 문장을 먼저 확인해 주세요.")
            if decision.operation == "verify" and (not item["applied"] or
                (item["section"], item["sentence"]) != (decision.section.strip(),decision.sentence.strip())):
                raise HTTPException(409, "수정한 명세 문장을 먼저 반영해 주세요.")
            item.update(section=handoff.redact_code(decision.section.strip(),snapshot),
                        sentence=handoff.redact_code(decision.sentence.strip(),snapshot), applied=True, verified=decision.operation == "verify", evidence=evidence)
            if decision.operation == "apply" and item["document_only"] and not item["runtime"]:
                # Only literal document-presence criteria can be proven by the document renderer.
                required = [re.fullmatch(r'명세서에 [“"](.+?)[”"] 문장이 있다[.]?', check) for check in item["checks"]]
                if required and all(m and m[1] in item["sentence"] for m in required):
                    item.update(verified=True, evidence="시스템이 반영한 명세 문장에서 필수 문구를 모두 확인했습니다.")
        c.execute("UPDATE studio_spec_workflows SET items=%s,generation=generation+1 WHERE project_id=%s AND version=%s",
                  (Jsonb(items),pid,version))
    return state(c,pid,version)
