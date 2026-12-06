"""Explicit synthetic fixtures for the local mock generation path only."""
import copy


def result(stage, ctx):
    if stage == "semantic_review":
        return {"issues": [], "conflicts": []}
    if stage in {"policy_extract", "policy_check"}:
        policies = copy.deepcopy(ctx.get("policies", []))
        if stage == "policy_extract":
            for message in ctx["messages"]:
                if message["role"] != "user":
                    continue
                key = "policy-message-" + str(message["id"])
                if any(p["id"] == key for p in policies):
                    continue
                policies.append({"id": key, "statement": message["content"][:2000], "status": "confirmed", "origin": "user",
                                 "evidence": [{"kind": "message", "id": str(message["id"]), "quote": message["content"][:1000]}], "replaces": []})
        for doc in ctx.get("documents", []):
            for page in doc["analysis"]["pages"]:
                key = f"policy-document-{doc['id']}-{page['page']}"
                if page["text"] and not any(p["id"] == key for p in policies):
                    policies.append({"id": key, "statement": page["text"][:2000], "status": "unresolved" if page["uncertainties"] else "confirmed",
                                     "origin": "user_document", "evidence": [{"kind": "document", "id": f"{doc['id']}:{page['page']}", "quote": page["text"][:1000]}], "replaces": []})
        return {"policies": policies, "conflicts": [], "gaps": []}
    candidate = ctx["candidate"]
    policies = [p["id"] for p in ctx["planning_policies"] if p["status"] == "confirmed"]
    screens = candidate["screens"]
    fields, inputs, actions = [], [], []
    for screen in screens:
        for block in screen["blocks"]:
            if block["type"] == "input":
                key = "field-" + block["id"]
                fields.append({"id": key, "label": block["label"], "type": "text", "initial": "", "options": [], "required": True, "minimum": None, "maximum": None})
                inputs.append({"block_id": block["id"], "field_id": key})
            if block["type"] in {"button", "navigation"}:
                actions.append({"id": "action-" + block["id"], "block_id": block["id"], "kind": "navigate" if block["target_screen_id"] else "message",
                                "policy_ids": policies, "status": "ready", "reason": "", "guards": [], "enabled_when": {"mode": "all", "conditions": []},
                                "table_id": None, "key_field_id": None, "assignments": [], "target_screen_id": block["target_screen_id"], "message": "모의 동작을 확인했습니다."})
    return {"traces": [{"policy_id": p, "requirement_ids": [r["id"] for r in candidate["requirements"]],
                         "feature_ids": [f["id"] for f in candidate["features"]], "screen_ids": [s["id"] for s in screens]} for p in policies],
            "simulation": {"fields": fields, "inputs": inputs, "tables": [], "actions": actions},
            "scenarios": [{"id": "case-" + f["id"], "title": f["title"] + " 확인", "policy_ids": policies, "feature_ids": [f["id"]],
                           "given": f["preconditions"] or ["가상 데이터가 준비되어 있습니다."], "when": f["steps"][:3] or ["시안에서 동작합니다."],
                           "then": f["acceptance"] or ["결과 안내를 확인합니다."], "start_screen_id": screens[0]["id"], "initial": [], "tables": [],
                           "steps": [], "expected": {"mode": "all", "conditions": []}, "expected_screen_id": None, "expected_message": "모의 동작을 확인했습니다."} for f in candidate["features"]]}
