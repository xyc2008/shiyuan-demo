from __future__ import annotations

WISH_TEXT = "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"


def _make_wish(client, auth, text=WISH_TEXT) -> str:
    response = client.post("/api/v1/wishes", json={"content": text}, headers=auth)
    assert response.status_code == 201
    return response.json()["wish_id"]


def _candidates(client, auth, wish_id) -> dict[str, str]:
    response = client.get(f"/api/v1/wishes/{wish_id}/recommendations", headers=auth)
    assert response.status_code == 200
    return {item["code"]: item["task_id"] for item in response.json()["candidates"]}


def _make_plan(client, auth, start_code="G-01") -> dict:
    wish_id = _make_wish(client, auth)
    tasks = _candidates(client, auth, wish_id)
    response = client.post(
        "/api/v1/plans",
        json={"wish_id": wish_id, "start_task_id": tasks[start_code]},
        headers=auth,
    )
    assert response.status_code == 201, response.text
    return response.json()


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


def test_happy_path_runs_through_all_six_tasks(client, auth):
    plan = _make_plan(client, auth, "G-01")
    assert plan["total_items"] == 6
    assert plan["status"] == "ACTIVE"
    assert plan["current_plan_item_id"]

    current = _current(client, auth, plan["plan_id"])
    assert current["task"]["code"] == "G-01"
    assert current["position"] == 1
    assert current["item_status"] == "AVAILABLE"
    assert current["total_items"] == 6
    assert current["completed_items"] == 0
    card = current["task"]
    assert card["variant_no"] == 1
    assert card["title"] == "认识你的植物：说出它的名字"
    assert card["action_text"]
    assert card["criteria_text"]
    assert card["explanation_text"]
    assert isinstance(card["materials"], list) and card["materials"]
    assert card["example_image_url"] is None and card["audio_url"] is None

    first_attempt = _start_attempt(client, auth, current["plan_item_id"])
    assert first_attempt["status"] == "IN_PROGRESS"
    assert first_attempt["attempt_no"] == 1
    assert first_attempt["task_id"] == card["task_id"]
    repeated = _start_attempt(client, auth, current["plan_item_id"])
    assert repeated["attempt_id"] == first_attempt["attempt_id"]
    assert repeated["attempt_no"] == 1

    done = _complete(
        client, auth, first_attempt["attempt_id"], self_rating="JUST_RIGHT", note="问清楚了，是茉莉"
    )
    assert done["plan_status"] == "ACTIVE"
    assert done["work"]["title"] == "认识你的植物：说出它的名字"
    assert done["work"]["note"] == "问清楚了，是茉莉"
    assert done["work"]["image_asset_id"] is None
    assert done["next"]["task"]["code"] == "G-02"
    assert done["next"]["position"] == 2
    assert done["next"]["completed_items"] == 1

    replayed = _complete(client, auth, first_attempt["attempt_id"])
    assert replayed["work"]["work_id"] == done["work"]["work_id"]
    assert replayed["learning_record_id"] == done["learning_record_id"]
    assert replayed["next"]["task"]["code"] == "G-02"

    order = ["G-01"]
    next_task = done["next"]
    while next_task is not None:
        order.append(next_task["task"]["code"])
        attempt = _start_attempt(client, auth, next_task["plan_item_id"])
        result = _complete(client, auth, attempt["attempt_id"], self_rating="JUST_RIGHT")
        next_task = result["next"]
        if next_task is None:
            assert result["plan_status"] == "COMPLETED"

    assert order == ["G-01", "G-02", "G-03", "G-04", "G-05", "G-10"]

    finished = client.get(f"/api/v1/plans/{plan['plan_id']}/current-task", headers=auth)
    assert finished.status_code == 409
    assert finished.json()["error"]["code"] == "PLAN_COMPLETED"

    works = client.get("/api/v1/works", headers=auth)
    assert works.status_code == 200
    items = works.json()["items"]
    assert len(items) == 6
    assert len({item["task_id"] for item in items}) == 6
    assert {item["title"] for item in items} == {
        "认识你的植物：说出它的名字",
        "摸一摸盆土：判断干还是湿",
        "掂一掂花盆：用重量再判断一次",
        "浇一次水：沿着盆边慢慢浇",
        "判断有没有浇透：看盆底是否出水",
        "分辨黄叶：是老了还是病了",
    }
    assert all(item["work_id"] for item in items)


def test_second_plan_for_same_wish_is_reused(client, auth):
    wish_id = _make_wish(client, auth)
    tasks = _candidates(client, auth, wish_id)
    first = client.post(
        "/api/v1/plans", json={"wish_id": wish_id, "start_task_id": tasks["G-08"]}, headers=auth
    ).json()
    assert first["total_items"] == 2
    second = client.post(
        "/api/v1/plans", json={"wish_id": wish_id, "start_task_id": tasks["G-01"]}, headers=auth
    ).json()
    assert second["plan_id"] == first["plan_id"]
    assert second["total_items"] == 2
    assert _current(client, auth, first["plan_id"])["task"]["code"] == "G-08"


def test_plan_rejects_bad_start_task(client, auth):
    from app.db import SessionLocal
    from app.models import Task

    wish_id = _make_wish(client, auth)
    missing = client.post(
        "/api/v1/plans", json={"wish_id": wish_id, "start_task_id": "no-such-task"}, headers=auth
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "TASK_NOT_FOUND"

    with SessionLocal() as db:
        dependent_id = db.query(Task).filter(Task.code == "G-02").one().id
    not_start = client.post(
        "/api/v1/plans", json={"wish_id": wish_id, "start_task_id": dependent_id}, headers=auth
    )
    assert not_start.status_code == 422
    assert not_start.json()["error"]["code"] == "TASK_NOT_START"


def test_plan_requires_structured_wish(client, auth):
    wish_id = _make_wish(client, auth, "我想养花")
    blocked = client.post(
        "/api/v1/plans",
        json={"wish_id": wish_id, "start_task_id": "whatever"},
        headers=auth,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CLARIFICATION_REQUIRED"


def test_feedback_creates_pending_suggestion_and_accept_switches_variant(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])

    feedback = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"self_rating": "TOO_HARD"},
        headers=auth,
    )
    assert feedback.status_code == 200
    body = feedback.json()
    suggestion = body["suggestion"]
    assert suggestion["trigger_type"] == "SELF_TOO_HARD"
    assert suggestion["score"] == 2
    assert suggestion["from_task_id"] == current["task"]["task_id"]
    assert suggestion["from_difficulty"] == 1
    assert suggestion["to_task_id"] is None
    assert suggestion["variant_after"] == 1
    assert "换一种讲法" in suggestion["message"]

    still_same = _current(client, auth, plan["plan_id"])
    assert still_same["task"]["variant_no"] == 1

    accepted = client.post(
        f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
        json={"decision": "ACCEPT"},
        headers=auth,
    )
    assert accepted.status_code == 200
    decision = accepted.json()
    assert decision["decision"] == "ACCEPT"
    assert decision["applied"] is True
    assert decision["current_task"]["code"] == "G-01"
    assert decision["current_task"]["variant_no"] == 2
    assert decision["current_task"]["explanation_text"] != current["task"]["explanation_text"]

    repeated = client.post(
        f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
        json={"decision": "DECLINE"},
        headers=auth,
    ).json()
    assert repeated["decision"] == "ACCEPT"
    assert repeated["applied"] is False
    assert repeated["current_task"]["variant_no"] == 2

    assert _current(client, auth, plan["plan_id"])["item_status"] == "AVAILABLE"
    stale = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=auth
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "ATTEMPT_NOT_ACTIVE"

    retry = _start_attempt(client, auth, current["plan_item_id"])
    assert retry["attempt_no"] == 2
    done = _complete(client, auth, retry["attempt_id"])
    assert done["next"]["task"]["code"] == "G-02"


def test_decline_suggestion_keeps_same_task(client, auth):
    plan = _make_plan(client, auth, "G-06")
    assert plan["total_items"] == 2
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])

    suggestion = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"self_rating": "TOO_HARD"},
        headers=auth,
    ).json()["suggestion"]
    assert suggestion["to_task_id"] is None
    assert suggestion["variant_after"] is None
    assert "先歇一歇" in suggestion["message"]

    declined = client.post(
        f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
        json={"decision": "DECLINE"},
        headers=auth,
    ).json()
    assert declined["decision"] == "DECLINE"
    assert declined["applied"] is False
    assert declined["current_task"]["code"] == "G-06"
    assert declined["current_task"]["variant_no"] == 1


def test_accept_suggestion_switches_to_easier_task(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    for _ in range(2):
        attempt = _start_attempt(client, auth, current["plan_item_id"])
        current = _complete(client, auth, attempt["attempt_id"])["next"]
    assert current["task"]["code"] == "G-03"
    assert current["position"] == 3

    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"self_rating": "TOO_HARD"},
        headers=auth,
    ).json()["suggestion"]
    assert suggestion["to_task_title"] == "摸一摸盆土：判断干还是湿"
    assert suggestion["to_difficulty"] == 1
    assert suggestion["variant_after"] is None
    assert "更简单" in suggestion["message"]

    accepted = client.post(
        f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
        json={"decision": "ACCEPT"},
        headers=auth,
    ).json()
    assert accepted["applied"] is True
    assert accepted["current_task"]["code"] == "G-02"
    assert accepted["current_task"]["difficulty"] == 1
    assert accepted["current_task"]["variant_no"] == 1

    swapped = _current(client, auth, plan["plan_id"])
    assert swapped["task"]["code"] == "G-02"
    assert swapped["position"] == 3
    assert swapped["item_status"] == "AVAILABLE"

    stale = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=auth
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "ATTEMPT_STALE"

    new_attempt = _start_attempt(client, auth, swapped["plan_item_id"])
    assert new_attempt["attempt_id"] != attempt["attempt_id"]
    assert new_attempt["attempt_no"] == 2
    assert new_attempt["task_id"] == swapped["task"]["task_id"]
    finished = _complete(client, auth, new_attempt["attempt_id"], self_rating="JUST_RIGHT")
    assert finished["work"]["title"] == "摸一摸盆土：判断干还是湿"
    assert finished["next"]["position"] == 4


def test_two_help_requests_trigger_help_threshold(client, auth):
    plan = _make_plan(client, auth, "G-08")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    first = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"used_help": True},
        headers=auth,
    )
    assert first.status_code == 200
    assert first.json()["suggestion"] is None

    second = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"used_help": True},
        headers=auth,
    )
    assert second.status_code == 200
    suggestion = second.json()["suggestion"]
    assert suggestion["trigger_type"] == "HELP_THRESHOLD"
    assert suggestion["score"] == 2


def test_timestamps_are_utc_iso(client, auth):
    plan = _make_plan(client, auth, "G-08")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    assert attempt["started_at"].endswith("Z")
    done = _complete(client, auth, attempt["attempt_id"], note="拍了一张新叶的照片")
    assert done["work"]["completed_at"].endswith("Z")
    assert done["work"]["note"] == "拍了一张新叶的照片"


def test_two_abandons_trigger_streak_suggestion(client, auth):
    plan = _make_plan(client, auth, "G-06")
    current = _current(client, auth, plan["plan_id"])

    first_attempt = _start_attempt(client, auth, current["plan_item_id"])
    first = client.post(f"/api/v1/attempts/{first_attempt['attempt_id']}/abandon", headers=auth)
    assert first.status_code == 200
    assert first.json()["consecutive_incomplete_count"] == 1
    assert first.json()["suggestion"] is None

    second_attempt = _start_attempt(client, auth, current["plan_item_id"])
    assert second_attempt["attempt_no"] == 2
    second = client.post(f"/api/v1/attempts/{second_attempt['attempt_id']}/abandon", headers=auth)
    body = second.json()
    assert body["consecutive_incomplete_count"] == 2
    suggestion = body["suggestion"]
    assert suggestion["trigger_type"] == "INCOMPLETE_STREAK"
    assert suggestion["score"] == 2

    dismissed = client.post(
        f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
        json={"decision": "DISMISS"},
        headers=auth,
    ).json()
    assert dismissed["decision"] == "DISMISS"
    assert dismissed["applied"] is False
    assert _current(client, auth, plan["plan_id"])["task"]["code"] == "G-06"
    assert _current(client, auth, plan["plan_id"])["item_status"] == "AVAILABLE"


def test_attempt_state_guards(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    _complete(client, auth, attempt["attempt_id"])

    completed_again = client.post(
        "/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=auth
    )
    assert completed_again.status_code == 409
    assert completed_again.json()["error"]["code"] == "TASK_ALREADY_COMPLETED"

    missing = client.post("/api/v1/attempts", json={"plan_item_id": "nope"}, headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "PLAN_ITEM_NOT_FOUND"

    feedback_on_finished = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"self_rating": "TOO_HARD"},
        headers=auth,
    )
    assert feedback_on_finished.status_code == 409
    assert feedback_on_finished.json()["error"]["code"] == "ATTEMPT_NOT_ACTIVE"

    abandon_finished = client.post(f"/api/v1/attempts/{attempt['attempt_id']}/abandon", headers=auth)
    assert abandon_finished.status_code == 409


def test_locked_item_cannot_start(client, auth):
    from app.db import SessionLocal
    from app.models import PlanItem

    plan = _make_plan(client, auth, "G-01")
    with SessionLocal() as db:
        locked = (
            db.query(PlanItem)
            .filter(PlanItem.plan_id == plan["plan_id"], PlanItem.status == "LOCKED")
            .order_by(PlanItem.position)
            .first()
        )
        locked_id = locked.id
    response = client.post("/api/v1/attempts", json={"plan_item_id": locked_id}, headers=auth)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TASK_LOCKED"


def test_cross_user_access_is_hidden(client, auth):
    plan = _make_plan(client, auth, "G-01")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    suggestion = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/feedback",
        json={"self_rating": "TOO_HARD"},
        headers=auth,
    ).json()["suggestion"]

    other = client.post("/api/v1/users/anonymous").json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    for response in (
        client.get(f"/api/v1/plans/{plan['plan_id']}/current-task", headers=other_headers),
        client.post("/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=other_headers),
        client.post(f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=other_headers),
        client.post(
            f"/api/v1/difficulty-decisions/{suggestion['adjustment_id']}",
            json={"decision": "ACCEPT"},
            headers=other_headers,
        ),
    ):
        assert response.status_code == 404

    assert client.get("/api/v1/works", headers=other_headers).json()["items"] == []
