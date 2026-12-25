from __future__ import annotations

WISH_TEXT = "我想在阳台养一盆茉莉，每天能有30分钟，以前没养过"
PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000100e221bc330000000049454e44ae426082"
)


def _upload(client, auth, data=PNG_1X1, filename="leaf.png", mime="image/png"):
    return client.post("/api/v1/assets", files={"file": (filename, data, mime)}, headers=auth)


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


def _start_attempt(client, auth, plan_item_id) -> dict:
    response = client.post("/api/v1/attempts", json={"plan_item_id": plan_item_id}, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_then_download_returns_same_bytes(client, auth):
    uploaded = _upload(client, auth)
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["asset_id"]
    assert body["url"] == f"/api/v1/assets/{body['asset_id']}/file"
    assert body["mime_type"] == "image/png"
    assert body["size_bytes"] == len(PNG_1X1)

    fetched = client.get(body["url"], headers=auth)
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == "image/png"
    assert fetched.content == PNG_1X1


def test_upload_accepts_jpeg_and_webp_by_content(client, auth):
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    webp = b"RIFF" + (32).to_bytes(4, "little") + b"WEBP" + b"\x00" * 32
    for data, mime in ((jpeg, "image/jpeg"), (webp, "image/webp")):
        response = _upload(client, auth, data=data, filename="photo.bin", mime="application/octet-stream")
        assert response.status_code == 201, response.text
        assert response.json()["mime_type"] == mime


def test_upload_rejects_non_image_and_empty_file(client, auth):
    fake = _upload(client, auth, data=b"not an image at all", filename="leaf.png", mime="image/png")
    assert fake.status_code == 422
    assert fake.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

    empty = _upload(client, auth, data=b"", filename="empty.png")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "EMPTY_FILE"


def test_upload_rejects_file_over_limit(client, auth):
    too_big = PNG_1X1 + b"\x00" * (5 * 1024 * 1024)
    response = _upload(client, auth, data=too_big)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_upload_and_file_require_token(client):
    upload = client.post(
        "/api/v1/assets", files={"file": ("leaf.png", PNG_1X1, "image/png")}
    )
    assert upload.status_code == 401
    assert upload.json()["error"]["code"] == "TOKEN_REQUIRED"

    anonymous = client.post("/api/v1/users/anonymous").json()
    headers = {"Authorization": f"Bearer {anonymous['access_token']}"}
    asset = _upload(client, headers).json()
    assert client.get(asset["url"]).status_code == 401


def test_complete_with_photo_exposes_image_url_in_work_and_list(client, auth):
    plan = _make_plan(client, auth, "G-08")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    asset = _upload(client, auth).json()

    done = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete",
        json={"self_rating": "JUST_RIGHT", "note": "新叶子", "image_asset_id": asset["asset_id"]},
        headers=auth,
    )
    assert done.status_code == 200, done.text
    work = done.json()["work"]
    assert work["image_asset_id"] == asset["asset_id"]
    assert work["image_url"] == f"/api/v1/assets/{asset['asset_id']}/file"
    assert work["note"] == "新叶子"

    replayed = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=auth
    ).json()
    assert replayed["work"]["image_url"] == work["image_url"]

    works = client.get("/api/v1/works", headers=auth).json()["items"]
    assert works[0]["image_url"] == work["image_url"]

    photo = client.get(work["image_url"], headers=auth)
    assert photo.status_code == 200
    assert photo.content == PNG_1X1


def test_work_without_photo_has_null_image_url(client, auth):
    plan = _make_plan(client, auth, "G-08")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    done = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete", json={}, headers=auth
    ).json()
    assert done["work"]["image_asset_id"] is None
    assert done["work"]["image_url"] is None


def test_other_user_cannot_read_or_attach_photo(client, auth):
    plan = _make_plan(client, auth, "G-08")
    current = _current(client, auth, plan["plan_id"])
    attempt = _start_attempt(client, auth, current["plan_item_id"])
    asset = _upload(client, auth).json()

    other = client.post("/api/v1/users/anonymous").json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    hidden = client.get(asset["url"], headers=other_headers)
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "ASSET_NOT_FOUND"

    stolen = client.post(
        f"/api/v1/attempts/{attempt['attempt_id']}/complete",
        json={"image_asset_id": asset["asset_id"]},
        headers=other_headers,
    )
    assert stolen.status_code == 404

    own_attempt = _start_attempt(
        client, other_headers, _make_plan(client, other_headers, "G-08")["current_plan_item_id"]
    )
    bad = client.post(
        f"/api/v1/attempts/{own_attempt['attempt_id']}/complete",
        json={"image_asset_id": asset["asset_id"]},
        headers=other_headers,
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "ASSET_NOT_FOUND"

    missing = client.get("/api/v1/assets/no-such-asset/file", headers=auth)
    assert missing.status_code == 404
