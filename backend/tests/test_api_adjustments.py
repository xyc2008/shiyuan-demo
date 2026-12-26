from __future__ import annotations

WISH_TEXT = "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"


def _make_plan(client, auth, start_code="G-01") -> dict:
    wish = client.post("/api/v1/wishes", json={"content": WISH_TEXT}, headers=auth)
    assert wish.status_code == 201
    wish_id = wish.json()["wish_id"]
    candidates = client.get(f"/api/v1/wishes/{wish_id}/recommendations", headers=auth).json()
    tasks = {item["code"]: item["task_id"] for item in candidates["candidates"]}
    plan = client.post(
        "/api/v1/plans", json={"wish_id": wish_id, "start_task_id": tasks[start_code]}, headers=auth
    )
    assert plan.status_code == 201, plan.text
    return plan.json()


def _current(client, auth, plan_id) -> dict:
    response = client.get(f"/api/v1/plans/{plan_id}/current-task", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _start_attempt(client, auth, plan_item_id) -> dict:
    response = client.post("/api/v1/attempts", json={"plan_item_id": plan_item_id}, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def _complete(client, auth, attempt_id, **payload) -> dict:
    response = client.post(f"/api/v1/attempts/{attempt_id}/complete", json=payload, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _too_hard(client, auth, attempt_id) -> dict:
    response = client.post(
        f"/api/v1/attempts/{attempt_id}/feedback", json={"self_rating": "TOO_HARD"}, headers=auth
    )
    assert response.status_code == 200, response.text
    suggestion = response.json()["suggestion"]
    assert suggestion is not None
    return suggestion


def _decide(client, auth, adjustment_id, decision):
    return client.post(
        f"/api/v1/difficulty-decisions/{adjustment_id}", json={"decision": decision}, headers=auth
    )


def _adjustments(client, auth, plan_id=None) -> dict:
    params = {"plan_id": plan_id} if plan_id else None
    response = client.get("/api/v1/difficulty-adjustments", params=params, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _undo(client, auth, adjustment_id):
    return client.post(f"/api/v1/difficulty-adjustments/{adjustment_id}/undo", headers=auth)


def _entry(client, auth, adjustment_id, plan_id=None) -> dict:
    items = _adjustments(client, auth, plan_id)["items"]
    return next(item for item in items if item["adjustment_id"] == adjustment_id)


def _advance_to_g03(client, auth) -> tuple[dict, dict]:
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    for _ in range(2):
        attempt = _start_attempt(client, auth, current["plan_item_id"])
        current = _complete(client, auth, attempt["attempt_id"])["next"]
    assert current["task"]["code"] == "G-03"
    return plan, current


def test_suggestion_payload_shows_current_and_smaller_step(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])

    assert suggestion["from_action_text"] == current["task"]["action_text"]
    assert suggestion["from_explanation_text"] == current["task"]["explanation_text"]
    assert suggestion["to_task_id"] is None
    assert suggestion["to_action_text"] is None
    assert suggestion["variant_after"] == 1
    assert suggestion["variant_explanation_after"]
    assert suggestion["variant_explanation_after"] != current["task"]["explanation_text"]

    accepted = _decide(client, auth, suggestion["adjustment_id"], "ACCEPT").json()
    assert accepted["applied"] is True
    assert accepted["current_task"]["explanation_text"] == suggestion["variant_explanation_after"]


def test_suggestion_payload_for_easier_task_shows_target_action(client, auth):
    plan, current = _advance_to_g03(client, auth)
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])

    assert suggestion["from_task_title"] == current["task"]["title"]
    assert suggestion["to_task_title"] == "摸一摸盆土：判断干还是湿"
    assert suggestion["from_action_text"] == current["task"]["action_text"]
    assert suggestion["to_action_text"]
    assert suggestion["to_action_text"] != suggestion["from_action_text"]
    assert suggestion["variant_after"] is None
    assert suggestion["variant_explanation_after"] is None

    accepted = _decide(client, auth, suggestion["adjustment_id"], "ACCEPT").json()
    assert accepted["current_task"]["action_text"] == suggestion["to_action_text"]


def test_accept_variant_then_undo_restores_previous_explanation(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])
    accepted = _decide(client, auth, suggestion["adjustment_id"], "ACCEPT").json()
    assert accepted["current_task"]["variant_no"] == 2

    listed = _adjustments(client, auth, plan["plan_id"])
    entry = _entry(client, auth, suggestion["adjustment_id"], plan["plan_id"])
    assert listed["total"] == len(listed["items"]) >= 1
    assert entry["plan_id"] == plan["plan_id"]
    assert entry["plan_item_id"] == current["plan_item_id"]
    assert entry["trigger_type"] == "SELF_TOO_HARD"
    assert entry["from_task_title"] == current["task"]["title"]
    assert entry["variant_before"] == 0
    assert entry["variant_after"] == 1
    assert entry["decision"] == "ACCEPT"
    assert entry["can_undo"] is True
    assert entry["undo_block_reason"] is None
    assert entry["decided_at"].endswith("Z")
    assert entry["reverted_at"] is None

    undone = _undo(client, auth, suggestion["adjustment_id"])
    assert undone.status_code == 200, undone.text
    body = undone.json()
    assert body["adjustment_id"] == suggestion["adjustment_id"]
    assert body["reverted_at"].endswith("Z")
    assert body["current_task"]["variant_no"] == 1
    assert body["current_task"]["explanation_text"] == current["task"]["explanation_text"]
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 1

    after = _entry(client, auth, suggestion["adjustment_id"], plan["plan_id"])
    assert after["decision"] == "ACCEPT"
    assert after["reverted_at"] is not None
    assert after["can_undo"] is False
    assert after["undo_block_reason"]

    again = _undo(client, auth, suggestion["adjustment_id"])
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ADJUSTMENT_NOT_REVERTIBLE"
    assert _current(client, auth, plan["plan_id"])["item_status"] == "AVAILABLE"


def test_undo_returns_item_to_previous_task_and_closes_new_attempt(client, auth):
    plan, current = _advance_to_g03(client, auth)
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])
    _decide(client, auth, suggestion["adjustment_id"], "ACCEPT")

    swapped = _current(client, auth, plan["plan_id"])
    assert swapped["task"]["code"] == "G-02"
    new_attempt = _start_attempt(client, auth, swapped["plan_item_id"])
    assert new_attempt["task_id"] == swapped["task"]["task_id"]

    undone = _undo(client, auth, suggestion["adjustment_id"])
    assert undone.status_code == 200, undone.text
    assert undone.json()["current_task"]["code"] == "G-03"
    assert undone.json()["current_task"]["variant_no"] == 1

    restored = _current(client, auth, plan["plan_id"])
    assert restored["task"]["code"] == "G-03"
    assert restored["task"]["task_id"] == current["task"]["task_id"]
    assert restored["position"] == current["position"]
    assert restored["item_status"] == "AVAILABLE"

    stale = client.post(f"/api/v1/attempts/{new_attempt['attempt_id']}/complete", json={}, headers=auth)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "ATTEMPT_STALE"
    assert "任务已经换了" in stale.json()["error"]["message"]

    retry = _start_attempt(client, auth, restored["plan_item_id"])
    assert retry["task_id"] == current["task"]["task_id"]
    assert retry["attempt_no"] == new_attempt["attempt_no"] + 1


def test_pending_or_declined_adjustment_cannot_be_undone(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])

    pending = _undo(client, auth, suggestion["adjustment_id"])
    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "ADJUSTMENT_NOT_REVERTIBLE"
    assert "还没有处理" in pending.json()["error"]["message"]
    assert _entry(client, auth, suggestion["adjustment_id"], plan["plan_id"])["can_undo"] is False

    declined = _decide(client, auth, suggestion["adjustment_id"], "DECLINE")
    assert declined.status_code == 200
    refused = _undo(client, auth, suggestion["adjustment_id"])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "ADJUSTMENT_NOT_REVERTIBLE"
    assert "没有采纳" in refused.json()["error"]["message"]
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 1


def test_undo_rejected_after_task_completed(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])
    _decide(client, auth, suggestion["adjustment_id"], "ACCEPT")

    done = _complete(client, auth, _start_attempt(client, auth, current["plan_item_id"])["attempt_id"])
    assert done["next"]["task"]["code"] == "G-02"

    refused = _undo(client, auth, suggestion["adjustment_id"])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "ADJUSTMENT_NOT_REVERTIBLE"
    assert "已经完成了" in refused.json()["error"]["message"]
    entry = _entry(client, auth, suggestion["adjustment_id"], plan["plan_id"])
    assert entry["can_undo"] is False
    assert entry["reverted_at"] is None


def test_undo_rejected_after_state_moved_on(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = _too_hard(client, auth, attempt["attempt_id"])
    _decide(client, auth, suggestion["adjustment_id"], "ACCEPT")

    switched = client.post(
        f"/api/v1/plans/{plan['plan_id']}/current-task/next-variant", headers=auth
    ).json()
    assert switched["current_task"]["task"]["variant_no"] == 3

    refused = _undo(client, auth, suggestion["adjustment_id"])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "ADJUSTMENT_NOT_REVERTIBLE"
    assert "换过讲法" in refused.json()["error"]["message"]
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 3


def test_adjustment_list_orders_and_isolates_users(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    first_attempt = _start_attempt(client, auth, current["plan_item_id"])
    first = _too_hard(client, auth, first_attempt["attempt_id"])
    _decide(client, auth, first["adjustment_id"], "ACCEPT")

    second_attempt = _start_attempt(client, auth, current["plan_item_id"])
    second = _too_hard(client, auth, second_attempt["attempt_id"])
    _decide(client, auth, second["adjustment_id"], "DECLINE")

    listing = _adjustments(client, auth, plan["plan_id"])
    assert listing["total"] == 2
    ids = [item["adjustment_id"] for item in listing["items"]]
    assert ids == [second["adjustment_id"], first["adjustment_id"]]
    assert listing["items"][0]["decision"] == "DECLINE"
    assert listing["items"][1]["can_undo"] is True
    assert _adjustments(client, auth, "no-such-plan") == {"items": [], "total": 0}

    other = client.post("/api/v1/users/anonymous").json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    other_list = client.get("/api/v1/difficulty-adjustments", headers=other_headers).json()
    assert other_list == {"items": [], "total": 0}
    hidden = client.post(
        f"/api/v1/difficulty-adjustments/{first['adjustment_id']}/undo", headers=other_headers
    )
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "ADJUSTMENT_NOT_FOUND"
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 2

    missing = _undo(client, auth, "no-such-adjustment")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "ADJUSTMENT_NOT_FOUND"
