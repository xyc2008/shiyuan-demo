from __future__ import annotations

HEADERS = {"X-Admin-Token": "test-admin-token"}


def _payload(code: str = "ADM-001", **overrides) -> dict:
    body = {
        "code": code,
        "title": "测试任务",
        "interest": "gardening",
        "skill_point": "judge_watering",
        "action_text": "看看土干不干",
        "criteria_text": "土面发白",
        "difficulty": 1,
        "min_minutes": 10,
    }
    body.update(overrides)
    return body


def _create(client, code: str = "ADM-001", **overrides) -> dict:
    response = client.post("/api/v1/admin/tasks", json=_payload(code, **overrides), headers=HEADERS)
    assert response.status_code == 201, response.text
    return response.json()


def _seed_task_id(client, code: str = "G-01") -> str:
    response = client.get(f"/api/v1/admin/tasks?q={code}&limit=200", headers=HEADERS)
    assert response.status_code == 200
    for item in response.json()["items"]:
        if item["code"] == code:
            return item["id"]
    raise AssertionError(f"seed task {code} not found")


def test_admin_requires_token(client):
    missing = client.get("/api/v1/admin/tasks")
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "ADMIN_FORBIDDEN"

    wrong = client.get("/api/v1/admin/tasks", headers={"X-Admin-Token": "wrong"})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "ADMIN_FORBIDDEN"

    bearer = client.get("/api/v1/admin/tasks", headers={"Authorization": "Bearer test-admin-token"})
    assert bearer.status_code == 200


def test_admin_not_configured(client, monkeypatch):
    from app.api import admin as admin_api
    from app.config import Settings

    monkeypatch.setattr(admin_api, "get_settings", lambda: Settings(admin_token=""))
    response = client.get("/api/v1/admin/stats", headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ADMIN_NOT_CONFIGURED"


def test_admin_task_lifecycle(client):
    task = _create(client, "ADM-L01")
    assert task["status"] == "DRAFT"
    assert task["content_version"] == 1
    assert task["variant_count"] == 1
    assert task["requires_balcony"] is False
    assert task["materials"] == []
    tid = task["id"]

    patched = client.patch(f"/api/v1/admin/tasks/{tid}", json={"title": "改个名字"}, headers=HEADERS)
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "改个名字"
    assert patched.json()["content_version"] == 2

    same = client.patch(f"/api/v1/admin/tasks/{tid}", json={}, headers=HEADERS)
    assert same.status_code == 200
    assert same.json()["content_version"] == 2

    empty = client.patch(f"/api/v1/admin/tasks/{tid}", json={"title": None}, headers=HEADERS)
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "INVALID_FIELD"

    self_ref = client.patch(
        f"/api/v1/admin/tasks/{tid}", json={"easier_task_id": tid}, headers=HEADERS
    )
    assert self_ref.status_code == 422
    assert self_ref.json()["error"]["code"] == "INVALID_FIELD"

    submitted = client.post(f"/api/v1/admin/tasks/{tid}/submit", headers=HEADERS)
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "IN_REVIEW"
    assert submitted.json()["submitted_at"]

    again = client.post(f"/api/v1/admin/tasks/{tid}/submit", headers=HEADERS)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    reviewed = client.post(
        f"/api/v1/admin/tasks/{tid}/review", json={"decision": "APPROVE"}, headers=HEADERS
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "APPROVED"
    assert reviewed.json()["reviewed_at"]
    assert reviewed.json()["review_note"] is None

    review_again = client.post(
        f"/api/v1/admin/tasks/{tid}/review", json={"decision": "APPROVE"}, headers=HEADERS
    )
    assert review_again.status_code == 409

    archived = client.post(f"/api/v1/admin/tasks/{tid}/archive", headers=HEADERS)
    assert archived.status_code == 200
    assert archived.json()["status"] == "ARCHIVED"

    after_archive = client.post(f"/api/v1/admin/tasks/{tid}/submit", headers=HEADERS)
    assert after_archive.status_code == 409


def test_admin_task_validation_and_references(client):
    seed_id = _seed_task_id(client)
    other = _create(
        client,
        "ADM-V01",
        easier_task_id=seed_id,
        requires_balcony=True,
        materials=["喷壶", "清水"],
        variants=[
            {"variant_no": 1, "is_primary": False, "explanation_text": "先摸一摸土"},
            {"variant_no": 2, "is_primary": False, "explanation_text": "手指插进土里两指节"},
        ],
    )
    assert other["requires_balcony"] is True
    assert other["materials"] == ["喷壶", "清水"]
    assert other["easier_task_id"] == seed_id
    assert other["variant_count"] == 2

    replaced = client.patch(
        f"/api/v1/admin/tasks/{other['id']}",
        json={"variants": [{"variant_no": 1, "is_primary": True, "explanation_text": "换个说法"}]},
        headers=HEADERS,
    )
    assert replaced.status_code == 200
    assert replaced.json()["variant_count"] == 1

    duplicate_variant = client.patch(
        f"/api/v1/admin/tasks/{other['id']}",
        json={
            "variants": [
                {"variant_no": 1, "is_primary": True, "explanation_text": "一"},
                {"variant_no": 1, "is_primary": False, "explanation_text": "二"},
            ]
        },
        headers=HEADERS,
    )
    assert duplicate_variant.status_code == 422
    assert duplicate_variant.json()["error"]["code"] == "INVALID_FIELD"

    duplicate_code = client.post("/api/v1/admin/tasks", json=_payload("ADM-V01"), headers=HEADERS)
    assert duplicate_code.status_code == 409
    assert duplicate_code.json()["error"]["code"] == "TASK_CODE_EXISTS"

    bad_interest = client.post(
        "/api/v1/admin/tasks", json=_payload("ADM-V02", interest="knitting"), headers=HEADERS
    )
    assert bad_interest.status_code == 422
    assert bad_interest.json()["error"]["code"] == "INVALID_FIELD"

    bad_skill = client.post(
        "/api/v1/admin/tasks", json=_payload("ADM-V03", skill_point="fly"), headers=HEADERS
    )
    assert bad_skill.status_code == 422
    assert bad_skill.json()["error"]["code"] == "INVALID_FIELD"

    missing_ref = client.post(
        "/api/v1/admin/tasks", json=_payload("ADM-V04", easier_task_id="nope"), headers=HEADERS
    )
    assert missing_ref.status_code == 422
    assert missing_ref.json()["error"]["code"] == "TASK_REF_NOT_FOUND"

    missing_task = client.patch(
        "/api/v1/admin/tasks/does-not-exist", json={"title": "无"}, headers=HEADERS
    )
    assert missing_task.status_code == 404
    assert missing_task.json()["error"]["code"] == "TASK_NOT_FOUND"

    patch_missing_ref = client.patch(
        f"/api/v1/admin/tasks/{other['id']}",
        json={"easier_task_id": "nope"},
        headers=HEADERS,
    )
    assert patch_missing_ref.status_code == 422
    assert patch_missing_ref.json()["error"]["code"] == "TASK_REF_NOT_FOUND"

    cleared = client.patch(
        f"/api/v1/admin/tasks/{other['id']}", json={"easier_task_id": None}, headers=HEADERS
    )
    assert cleared.status_code == 200
    assert cleared.json()["easier_task_id"] is None


def test_admin_reject_and_resubmit(client):
    task = _create(client, "ADM-R01")
    tid = task["id"]

    submitted = client.post(f"/api/v1/admin/tasks/{tid}/submit", headers=HEADERS)
    assert submitted.status_code == 200

    rejected = client.post(
        f"/api/v1/admin/tasks/{tid}/review",
        json={"decision": "REJECT", "note": "  缺材料  "},
        headers=HEADERS,
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["review_note"] == "缺材料"

    resubmitted = client.post(f"/api/v1/admin/tasks/{tid}/submit", headers=HEADERS)
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "IN_REVIEW"
    assert resubmitted.json()["review_note"] is None


def test_admin_task_list_filters(client):
    _create(client, "ADM-Q01", title="筛选专用任务")

    draft = client.get("/api/v1/admin/tasks?status=DRAFT&q=ADM-Q", headers=HEADERS)
    assert draft.status_code == 200
    assert draft.json()["total"] == 1
    assert draft.json()["items"][0]["code"] == "ADM-Q01"

    approved = client.get("/api/v1/admin/tasks?status=APPROVED&q=ADM-Q", headers=HEADERS)
    assert approved.status_code == 200
    assert approved.json()["items"] == []
    assert approved.json()["total"] == 0


def test_admin_content_requests_queue(client, auth):
    wish = client.post("/api/v1/wishes", json={"content": "我想学书法"}, headers=auth)
    assert wish.status_code == 201
    wish_id = wish.json()["wish_id"]
    if wish.json()["status"] == "NEEDS_CLARIFICATION":
        answered = client.post(
            f"/api/v1/wishes/{wish_id}/clarifications",
            json={"selected_value": "beginner"},
            headers=auth,
        )
        assert answered.status_code == 200
    recs = client.get(f"/api/v1/wishes/{wish_id}/recommendations", headers=auth)
    assert recs.status_code == 200
    request_id = recs.json()["content_request_id"]
    assert request_id

    listing = client.get("/api/v1/admin/content-requests", headers=HEADERS)
    assert listing.status_code == 200
    item = next(row for row in listing.json()["items"] if row["id"] == request_id)
    assert item["status"] == "OPEN"
    assert item["interest"] == "calligraphy"
    assert item["reason"] == "OUT_OF_SCOPE"
    assert item["goal_snapshot"]

    updated = client.patch(
        f"/api/v1/admin/content-requests/{request_id}",
        json={"status": "IN_REVIEW"},
        headers=HEADERS,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "IN_REVIEW"

    closed = client.get("/api/v1/admin/content-requests?status=CLOSED", headers=HEADERS)
    assert request_id not in [row["id"] for row in closed.json()["items"]]

    open_only = client.get("/api/v1/admin/content-requests?status=OPEN", headers=HEADERS)
    assert request_id not in [row["id"] for row in open_only.json()["items"]]

    missing = client.patch(
        "/api/v1/admin/content-requests/does-not-exist",
        json={"status": "OPEN"},
        headers=HEADERS,
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CONTENT_REQUEST_NOT_FOUND"

    bad_status = client.patch(
        f"/api/v1/admin/content-requests/{request_id}",
        json={"status": "BOGUS"},
        headers=HEADERS,
    )
    assert bad_status.status_code == 422


def test_admin_stats_shape(client):
    response = client.get("/api/v1/admin/stats", headers=HEADERS)
    assert response.status_code == 200
    body = response.json()
    for key in (
        "tasks",
        "content_requests",
        "wishes",
        "users",
        "plans",
        "works",
        "attempts",
        "learning_records",
    ):
        assert key in body
    assert isinstance(body["tasks"], dict)
    assert isinstance(body["content_requests"], dict)
    assert sum(body["tasks"].values()) >= 30
    for key in ("total", "by_status", "by_interest", "by_error_code"):
        assert key in body["wishes"]
    assert body["users"] >= 1


def test_admin_page_served(client):
    page = client.get("/admin/")
    assert page.status_code == 200
    assert "拾愿" in page.text
    assert "X-Admin-Token" in page.text
    assert "内容缺口" in page.text

    demo = client.get("/demo/")
    assert demo.status_code == 200
    assert "拾愿" in demo.text
