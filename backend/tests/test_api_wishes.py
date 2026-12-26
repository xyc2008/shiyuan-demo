from __future__ import annotations


def test_health(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["features"] == {"asr": False, "llm": False, "admin": True}


def test_token_required_when_demo_mode_off(client):
    response = client.get("/api/v1/works")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_REQUIRED"

    response = client.get("/api/v1/works", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_full_wish_is_structured(client, auth):
    response = client.post(
        "/api/v1/wishes",
        json={"content": "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"},
        headers=auth,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "STRUCTURED"
    assert body["goal"] == "学会养好茉莉"
    assert body["interest"] == "gardening"
    assert body["experience"] == "beginner"
    assert body["constraints"] == {"has_balcony": True, "daily_minutes": 30}
    assert body["clarification"] is None
    assert body["last_error_code"] is None


def test_missing_fields_trigger_single_clarification(client, auth):
    created = client.post("/api/v1/wishes", json={"content": "我想养花"}, headers=auth)
    assert created.status_code == 201
    wish = created.json()
    assert wish["status"] == "NEEDS_CLARIFICATION"
    clarification = wish["clarification"]
    assert clarification["field_name"] == "experience"
    assert [option["value"] for option in clarification["options"]] == [
        "beginner",
        "intermediate",
        "advanced",
    ]

    blocked = client.get(f"/api/v1/wishes/{wish['wish_id']}/recommendations", headers=auth)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CLARIFICATION_REQUIRED"

    answered = client.post(
        f"/api/v1/wishes/{wish['wish_id']}/clarifications",
        json={"selected_value": "beginner"},
        headers=auth,
    )
    assert answered.status_code == 200
    answered_body = answered.json()
    assert answered_body["status"] == "STRUCTURED"
    assert answered_body["experience"] == "beginner"
    assert answered_body["clarification"] is None

    again = client.post(
        f"/api/v1/wishes/{wish['wish_id']}/clarifications",
        json={"selected_value": "advanced"},
        headers=auth,
    )
    assert again.status_code == 200
    assert again.json()["experience"] == "beginner"


def test_clarification_can_be_skipped(client, auth):
    created = client.post("/api/v1/wishes", json={"content": "我想养花"}, headers=auth).json()
    skipped = client.post(
        f"/api/v1/wishes/{created['wish_id']}/clarifications",
        json={"skipped": True},
        headers=auth,
    )
    assert skipped.status_code == 200
    body = skipped.json()
    assert body["status"] == "STRUCTURED"
    assert body["experience"] is None


def test_invalid_clarification_option(client, auth):
    created = client.post("/api/v1/wishes", json={"content": "我想养花"}, headers=auth).json()
    bad = client.post(
        f"/api/v1/wishes/{created['wish_id']}/clarifications",
        json={"selected_value": "expert"},
        headers=auth,
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "INVALID_OPTION"


def test_three_starting_candidates(client, auth):
    wish = client.post(
        "/api/v1/wishes",
        json={"content": "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"},
        headers=auth,
    ).json()
    response = client.get(f"/api/v1/wishes/{wish['wish_id']}/recommendations", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["fallback"] is False
    assert body["content_request_id"] is None
    assert [item["code"] for item in body["candidates"]] == ["G-01", "G-06", "G-08"]
    assert all(item["difficulty"] <= 2 for item in body["candidates"])
    assert all(item["reason"] for item in body["candidates"])


def test_out_of_scope_wish_falls_back(client, auth):
    wish = client.post("/api/v1/wishes", json={"content": "我想学书法"}, headers=auth).json()
    assert wish["status"] == "NEEDS_CLARIFICATION"
    wish = client.post(
        f"/api/v1/wishes/{wish['wish_id']}/clarifications",
        json={"selected_value": "beginner"},
        headers=auth,
    ).json()
    assert wish["interest"] == "calligraphy"

    response = client.get(f"/api/v1/wishes/{wish['wish_id']}/recommendations", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["fallback"] is True
    assert body["content_request_id"]
    assert len(body["candidates"]) == 3
    assert all(item["code"].startswith("G-") for item in body["candidates"])

    same_again = client.get(f"/api/v1/wishes/{wish['wish_id']}/recommendations", headers=auth).json()
    assert same_again["content_request_id"] == body["content_request_id"]

    from app.db import SessionLocal
    from app.models import Task

    with SessionLocal() as db:
        other_id = db.query(Task).filter(Task.code == "G-02").one().id
    mismatch = client.post(
        "/api/v1/plans",
        json={"wish_id": wish["wish_id"], "start_task_id": other_id},
        headers=auth,
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "TASK_NOT_IN_WISH"

    started = client.post(
        "/api/v1/plans",
        json={"wish_id": wish["wish_id"], "start_task_id": body["candidates"][0]["task_id"]},
        headers=auth,
    )
    assert started.status_code == 201, started.text
    assert started.json()["start_task_id"] == body["candidates"][0]["task_id"]
    assert started.json()["total_items"] == 6

    current = client.get(
        f"/api/v1/plans/{started.json()['plan_id']}/current-task", headers=auth
    ).json()
    assert current["task"]["code"] == body["candidates"][0]["code"]


def test_no_option_filters_balcony(client, auth):
    wish = client.post(
        "/api/v1/wishes",
        json={"content": "我想养花，以前没养过"},
        headers=auth,
    )
    body = wish.json()
    if body["status"] == "NEEDS_CLARIFICATION":
        body = client.post(
            f"/api/v1/wishes/{body['wish_id']}/clarifications",
            json={"selected_value": "unknown"},
            headers=auth,
        ).json()
    assert body["constraints"]["has_balcony"] is None
    assert body["constraints"]["daily_minutes"] is None

    response = client.get(f"/api/v1/wishes/{body['wish_id']}/recommendations", headers=auth)
    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [item["code"] for item in candidates] == ["G-01", "G-06", "G-08"]


def test_client_request_id_is_idempotent(client, auth):
    payload = {
        "content": "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过",
        "client_request_id": "req-0001",
    }
    first = client.post("/api/v1/wishes", json=payload, headers=auth).json()
    second = client.post("/api/v1/wishes", json=payload, headers=auth).json()
    assert first["wish_id"] == second["wish_id"]

    other_user = client.post("/api/v1/users/anonymous").json()
    third = client.post(
        "/api/v1/wishes",
        json=payload,
        headers={"Authorization": f"Bearer {other_user['access_token']}"},
    ).json()
    assert third["wish_id"] != first["wish_id"]


def test_validation_error_shape(client, auth):
    empty = client.post("/api/v1/wishes", json={"content": ""}, headers=auth)
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    too_long = client.post("/api/v1/wishes", json={"content": "花" * 501}, headers=auth)
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "VALIDATION_ERROR"

    blank = client.post("/api/v1/wishes", json={"content": "   "}, headers=auth)
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "VALIDATION_ERROR"

    trimmed = client.post("/api/v1/wishes", json={"content": "  我想养花  "}, headers=auth)
    assert trimmed.status_code == 201
    assert trimmed.json()["raw_text"] == "我想养花"


def test_clarification_text_matches_interest(client, auth):
    gardening = client.post("/api/v1/wishes", json={"content": "我想养花"}, headers=auth).json()
    assert gardening["clarification"]["question_text"] == "您以前养过花吗？"
    assert [option["label"] for option in gardening["clarification"]["options"]] == [
        "没养过",
        "养过几盆",
        "养得挺好",
    ]

    calligraphy = client.post("/api/v1/wishes", json={"content": "我想学书法"}, headers=auth).json()
    clarification = calligraphy["clarification"]
    assert clarification["field_name"] == "experience"
    assert "养花" not in clarification["question_text"]
    assert clarification["question_text"] == "您以前做过类似的事吗？"
    assert [option["value"] for option in clarification["options"]] == [
        "beginner",
        "intermediate",
        "advanced",
    ]
    assert [option["label"] for option in clarification["options"]] == [
        "没做过",
        "做过几次",
        "做得挺熟",
    ]

    answered = client.post(
        f"/api/v1/wishes/{calligraphy['wish_id']}/clarifications",
        json={"selected_value": "beginner"},
        headers=auth,
    )
    assert answered.status_code == 200
    assert answered.json()["status"] == "STRUCTURED"
    assert answered.json()["experience"] == "beginner"


def test_other_user_cannot_read_wish(client, auth):
    wish = client.post("/api/v1/wishes", json={"content": "我想养花"}, headers=auth).json()
    other = client.post("/api/v1/users/anonymous").json()
    response = client.get(
        f"/api/v1/wishes/{wish['wish_id']}/recommendations",
        headers={"Authorization": f"Bearer {other['access_token']}"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WISH_NOT_FOUND"
