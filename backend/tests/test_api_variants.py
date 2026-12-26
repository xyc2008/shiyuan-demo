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


def _next_variant(client, auth, plan_id):
    return client.post(f"/api/v1/plans/{plan_id}/current-task/next-variant", headers=auth)


def test_next_variant_cycles_until_no_more(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    first_explanation = current["task"]["explanation_text"]
    assert current["task"]["variant_no"] == 1

    second = _next_variant(client, auth, plan["plan_id"])
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["changed"] is True
    assert body["current_task"]["plan_id"] == plan["plan_id"]
    assert body["current_task"]["plan_item_id"] == current["plan_item_id"]
    assert body["current_task"]["position"] == current["position"]
    assert body["current_task"]["task"]["task_id"] == current["task"]["task_id"]
    assert body["current_task"]["task"]["variant_no"] == 2
    assert body["current_task"]["task"]["explanation_text"] != first_explanation
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 2

    third = _next_variant(client, auth, plan["plan_id"]).json()
    assert third["changed"] is True
    assert third["current_task"]["task"]["variant_no"] == 3
    assert third["current_task"]["task"]["explanation_text"] != body["current_task"]["task"]["explanation_text"]

    last = _next_variant(client, auth, plan["plan_id"])
    assert last.status_code == 200
    assert last.json()["changed"] is False
    assert last.json()["current_task"]["task"]["variant_no"] == 3
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 3


def test_next_variant_reports_unchanged_when_task_has_single_explanation(client, auth):
    plan = _make_plan(client, auth, "G-06")
    current = _current(client, auth, plan["plan_id"])
    assert current["task"]["variant_no"] == 1

    response = _next_variant(client, auth, plan["plan_id"]).json()
    assert response["changed"] is False
    assert response["current_task"]["task"]["variant_no"] == 1
    assert response["current_task"]["task"]["explanation_text"] == current["task"]["explanation_text"]


def test_next_variant_keeps_running_attempt(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = client.post(
        "/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=auth
    )
    assert attempt.status_code == 201
    attempt_id = attempt.json()["attempt_id"]

    switched = _next_variant(client, auth, plan["plan_id"]).json()
    assert switched["changed"] is True
    assert switched["current_task"]["item_status"] == "IN_PROGRESS"

    reused = client.post(
        "/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=auth
    ).json()
    assert reused["attempt_id"] == attempt_id

    done = client.post(f"/api/v1/attempts/{attempt_id}/complete", json={}, headers=auth)
    assert done.status_code == 200, done.text
    assert done.json()["work"]["title"] == current["task"]["title"]
    assert done.json()["next"]["task"]["code"] == "G-02"


def test_next_variant_errors(client, auth):
    plan = _make_plan(client, auth, "G-01")
    missing = _next_variant(client, auth, "no-such-plan")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "PLAN_NOT_FOUND"

    other = client.post("/api/v1/users/anonymous").json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    hidden = client.post(
        f"/api/v1/plans/{plan['plan_id']}/current-task/next-variant", headers=other_headers
    )
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "PLAN_NOT_FOUND"
    assert _current(client, auth, plan["plan_id"])["task"]["variant_no"] == 1


def test_next_variant_after_plan_completed(client, auth):
    plan = _make_plan(client, auth, "G-06")
    current = _current(client, auth, plan["plan_id"])
    while current is not None:
        attempt = client.post(
            "/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=auth
        ).json()
        done = client.post(f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=auth)
        assert done.status_code == 200
        current = done.json()["next"]

    response = _next_variant(client, auth, plan["plan_id"])
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_COMPLETED"
