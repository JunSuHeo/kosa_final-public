"""Confirm individual nonblocking items in a smoke-test fixture."""

def confirm_items(path, proposal, put):
    if not proposal:
        return
    token = proposal["review_token"]
    for item in proposal["review_items"]:
        if item["blocking"] or item["status"] == "confirmed":
            continue
        item_path = f"{path}/proposals/{proposal['id']}/review/items/{item['id']}"
        token = put(item_path, {"action": "confirm", "token": token})["token"]
