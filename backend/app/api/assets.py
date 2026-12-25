from __future__ import annotations

import hashlib
import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..errors import ApiError
from ..models import Asset, User
from ..schemas import AssetUploadResponse

router = APIRouter(prefix="/api/v1/assets", tags=["assets"])

_MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
)


def _sniff_image(data: bytes) -> tuple[str, str] | None:
    for magic, mime, ext in _MAGIC:
        if data.startswith(magic):
            return mime, ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


@router.post("", response_model=AssetUploadResponse, status_code=201)
async def upload_asset(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    data = await file.read(settings.max_upload_bytes + 1)
    if not data:
        raise ApiError(422, "EMPTY_FILE", "这个文件是空的，请换一张照片")
    if len(data) > settings.max_upload_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "照片太大了，请换一张小一点的")
    sniffed = _sniff_image(data)
    if sniffed is None:
        raise ApiError(422, "UNSUPPORTED_MEDIA_TYPE", "目前只能放照片（JPG、PNG 或 WebP）")
    mime_type, ext = sniffed

    storage_key = f"{uuid.uuid4().hex}{ext}"
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    (settings.upload_dir / storage_key).write_bytes(data)

    asset = Asset(
        kind="IMAGE",
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        owner_user_id=user.id,
    )
    db.add(asset)
    db.commit()
    return {
        "asset_id": asset.id,
        "url": f"/api/v1/assets/{asset.id}/file",
        "mime_type": mime_type,
        "size_bytes": len(data),
    }


@router.get("/{asset_id}/file")
def get_asset_file(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    asset = db.get(Asset, asset_id)
    if asset is None or (asset.owner_user_id is not None and asset.owner_user_id != user.id):
        raise ApiError(404, "ASSET_NOT_FOUND", "没有找到这个素材")
    path = get_settings().upload_dir / asset.storage_key
    if not path.is_file():
        raise ApiError(404, "ASSET_NOT_FOUND", "没有找到这个素材")
    return FileResponse(
        path,
        media_type=asset.mime_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )
