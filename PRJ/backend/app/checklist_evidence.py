"""Provenance for decisions saved through the draft checklist."""
from . import draft_checklist

APPLY_PREFIX = "검토한 업무 기준을 반영해 주세요.\n\n"
APPROVE_PREFIX = "현업 확인본으로 확정하면서 선택한 업무 기준을 반영했어요.\n\n"
REVALIDATE_REQUEST = "확인한 업무 기준을 유지하고 초안을 검증해 주세요."


def _saved_batches(c, job, proposal, messages):
    """Only use answers from this pending draft's lineage and the exact message written for their batch."""
    rows = c.execute("""
        WITH RECURSIVE chain AS (
            SELECT p.id,p.job_id,0 AS depth FROM studio_proposals p WHERE p.id=%s
            UNION ALL
            SELECT base.id,base.job_id,chain.depth+1 FROM chain
            JOIN studio_jobs j ON j.id=chain.job_id
            JOIN studio_proposals base ON base.id=j.base_proposal_id
            WHERE chain.depth<50 AND base.project_id=%s
        )
        SELECT j.partial,j.request,base.candidate,base.issues,base.diff,base.review_answers
        FROM studio_jobs j JOIN studio_proposals base ON base.id=j.base_proposal_id
        WHERE j.project_id=%s AND j.partial ? 'checklist_token' AND j.request LIKE %s AND
              (j.id=%s OR j.id IN (SELECT job_id FROM chain))
        ORDER BY j.created_at DESC,j.id DESC
        """, (proposal["id"], job["project_id"],job["project_id"],APPLY_PREFIX+"%",job["id"])).fetchall()
    user_messages = {str(m["id"]):m["content"] for m in messages if m["role"]=="user"}
    for row in rows:
        mid = str(row["partial"]["history_cutoff"])
        if user_messages.get(mid) != row["request"]:
            continue
        previous = row["review_answers"].get(draft_checklist.PREVIOUS_REVIEW_ANSWERS)
        checklist = row
        while previous is not None:
            if draft_checklist.digest(previous) == row["partial"]["checklist_token"]:
                checklist = {**row, "review_answers": previous}
                break
            previous = previous.get(draft_checklist.PREVIOUS_REVIEW_ANSWERS)
        answers = [answer for answer in draft_checklist.batch(draft_checklist.items(checklist))
                   if f"{answer['question']}\n선택한 답 · {answer['answer']}" in row["request"]]
        yield row, mid, answers


def saved_decisions(c, job, proposal, messages):
    decisions = {}
    for _, mid, answers in _saved_batches(c, job, proposal, messages):
        for answer in answers:
            decisions.setdefault((answer["target"], answer["question"]),
                                 {**answer, "evidence": {"kind": "message", "id": mid, "quote": answer["answer"]}})
    return list(decisions.values())


def saved_answers(c, job, proposal, messages):
    result = {}
    for row, mid, answers in _saved_batches(c, job, proposal, messages):
        policies = {p["id"] for p in (row["candidate"].get("planning") or {}).get("policies",[])}
        for target in policies - result.keys():
            options = {a["answer"] for a in answers if a["target"]==target}
            if len(options)==1:
                result[target] = {"id":mid,"kind":"message","quote":options.pop()}
    return result


def restore(policies, evidence, messages, *, current_message=None):
    originals = {str(m["id"]):m["content"] for m in messages if m["role"]=="user"}
    repaired = set()
    for policy in policies:
        answer = evidence.get(policy["id"])
        if not answer or policy["status"]!="confirmed" or policy["origin"]!="user":
            continue
        if answer["id"] != current_message and policy["evidence"] and any(
            e["kind"]=="message" and e["quote"].strip() and e["quote"] in originals.get(e["id"],"")
            and originals.get(e["id"])!=REVALIDATE_REQUEST for e in policy["evidence"]
        ):
            continue
        policy.update(statement=answer["quote"], evidence=[answer])
        repaired.add(policy["id"])
    return repaired


def provenance_issue(issue, repaired):
    return any(issue["target"] == f"planning.policies[{pid}].evidence" for pid in repaired)
