from __future__ import annotations

from pathlib import Path

from app.config import get_settings

WISH_TEXT = "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"
PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000100e221bc330000000049454e44ae426082"
)


def _other_auth(client) -> dict:
    response = client.post("/api/v1/users/anonymous")
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _upload(client, auth) -> str:
    response = client.post(
        "/api/v1/assets", files={"file": ("leaf.png", PNG_1X1, "image/png")}, headers=auth
    )
    assert response.status_code == 201, response.text
    return response.json()["asset_id"]


def _make_plan(client, auth, start_code="G-01") -> dict:
    wish = client.post("/api/v1/wishes", json={"content": WISH_TEXT}, headers=auth)
    assert wish.status_code == 201
    wish_id = wish.json()["wish_id"]
    recs = client.get(f"/api/v1/wishes/{wish_id}/recommendations", headers=auth)
    assert recs.status_code == 200
    tasks = {item["code"]: item["task_id"] for item in recs.json()["candidates"]}
    plan = client.post(
        "/api/v1/plans",
        json={"wish_id": wish_id, "start_task_id": tasks[start_code]},
        headers=auth,
    )
    assert plan.status_code == 201, plan.text
    return plan.json()


def _current(client, auth, plan_id) -> dict:
    response = client.get(f"/api/v1/plans/{plan_id}/current-task", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _complete_current(client, auth, **payload) -> dict:
    current = _current(client, auth, payload.pop("plan_id"))
    attempt = client.post(
        "/api/v1/attempts", json={"plan_item_id": current["plan_item_id"]}, headers=auth
    )
    assert attempt.status_code == 201, attempt.text
    done = client.post(
        f"/api/v1/attempts/{attempt.json()['attempt_id']}/complete", json=payload, headers=auth
    )
    assert done.status_code == 200, done.text
    return done.json()


def test_plan_list_is_empty_for_new_user(client, auth):
    response = client.get("/api/v1/plans", headers=auth)
    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_plan_list_shows_progress_and_current_task(client, auth):
    plan = _make_plan(client, auth, "G-01")
    listed = client.get("/api/v1/plans", headers=auth)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    summary = items[0]
    assert summary["plan_id"] == plan["plan_id"]
    assert summary["wish_id"] == plan["wish_id"]
    assert summary["status"] == "ACTIVE"
    assert summary["total_items"] == 6
    assert summary["completed_items"] == 0
    assert summary["current_plan_item_id"] == plan["current_plan_item_id"]
    assert summary["current_task_title"] == "认识你的植物：说出它的名字"
    assert summary["created_at"].endswith("Z")
    assert summary["completed_at"] is None

    _complete_current(client, auth, plan_id=plan["plan_id"])
    listed = client.get("/api/v1/plans", headers=auth).json()["items"]
    assert listed[0]["completed_items"] == 1
    assert listed[0]["current_plan_item_id"] != plan["current_plan_item_id"]


def test_plan_list_is_scoped_to_owner(client, auth):
    plan = _make_plan(client, auth, "G-01")
    other = _other_auth(client)
    assert client.get("/api/v1/plans", headers=other).json() == {"items": []}

    current_other = client.get(f"/api/v1/plans/{plan['plan_id']}/current-task", headers=other)
    assert current_other.status_code == 404
    assert current_other.json()["error"]["code"] == "PLAN_NOT_FOUND"


def test_plan_list_requires_token(client):
    response = client.get("/api/v1/plans")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_REQUIRED"


def test_works_patch_note_and_image(client, auth):
    plan = _make_plan(client, auth, "G-01")
    completed = _complete_current(client, auth, plan_id=plan["plan_id"])
    work = completed["work"]
    assert work["note"] is None and work["image_url"] is None

    noted = client.patch(f"/api/v1/works/{work['work_id']}", json={"note": "  今天学会了看叶子  "}, headers=auth)
    assert noted.status_code == 200, noted.text
    assert noted.json()["note"] == "今天学会了看叶子"
    assert noted.json()["image_url"] is None

    asset_id = _upload(client, auth)
    pictured = client.patch(f"/api/v1/works/{work['work_id']}", json={"image_asset_id": asset_id}, headers=auth)
    assert pictured.status_code == 200, pictured.text
    assert pictured.json()["image_asset_id"] == asset_id
    assert pictured.json()["image_url"] == f"/api/v1/assets/{asset_id}/file"
    assert pictured.json()["note"] == "今天学会了看叶子"

    listed = client.get("/api/v1/works", headers=auth).json()["items"]
    assert [item["work_id"] for item in listed] == [work["work_id"]]
    assert listed[0]["image_asset_id"] == asset_id

    cleared = client.patch(f"/api/v1/works/{work['work_id']}", json={"note": "   "}, headers=auth)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["note"] is None
    assert cleared.json()["image_asset_id"] == asset_id


def test_works_patch_rejects_bad_input(client, auth):
    plan = _make_plan(client, auth, "G-01")
    completed = _complete_current(client, auth, plan_id=plan["plan_id"])
    work_id = completed["work"]["work_id"]

    missing = client.patch("/api/v1/works/does-not-exist", json={"note": "好"}, headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "WORK_NOT_FOUND"

    other = _other_auth(client)
    foreign = client.patch(f"/api/v1/works/{work_id}", json={"note": "别人的"}, headers=other)
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "WORK_NOT_FOUND"

    too_long = client.patch(f"/api/v1/works/{work_id}", json={"note": "字" * 301}, headers=auth)
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_asset = client.patch(f"/api/v1/works/{work_id}", json={"image_asset_id": "nope"}, headers=auth)
    assert bad_asset.status_code == 422
    assert bad_asset.json()["error"]["code"] == "ASSET_NOT_FOUND"

    foreign_asset = _upload(client, other)
    stolen = client.patch(
        f"/api/v1/works/{work_id}", json={"image_asset_id": foreign_asset}, headers=auth
    )
    assert stolen.status_code == 422
    assert stolen.json()["error"]["code"] == "ASSET_NOT_FOUND"

    unchanged = client.get("/api/v1/works", headers=auth).json()["items"][0]
    assert unchanged["note"] is None
    assert unchanged["image_asset_id"] is None


def test_asr_reports_not_configured_without_storing_audio(client, auth):
    settings = get_settings()
    before = {p.name for p in Path(settings.upload_dir).glob("*")} if Path(settings.upload_dir).exists() else set()

    no_file = client.post("/api/v1/asr/transcriptions", headers=auth)
    assert no_file.status_code == 503
    assert no_file.json()["error"]["code"] == "ASR_NOT_CONFIGURED"

    with_audio = client.post(
        "/api/v1/asr/transcriptions",
        files={"file": ("wish.m4a", b"fake-audio-bytes", "audio/mp4")},
        headers=auth,
    )
    assert with_audio.status_code == 503
    assert with_audio.json()["error"]["code"] == "ASR_NOT_CONFIGURED"

    after = {p.name for p in Path(settings.upload_dir).glob("*")} if Path(settings.upload_dir).exists() else set()
    assert after == before

    unauthenticated = client.post("/api/v1/asr/transcriptions")
    assert unauthenticated.status_code == 401
