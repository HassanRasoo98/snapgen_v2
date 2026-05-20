"""Assets API: list, upload, delete, stream, download."""
from __future__ import annotations

import json
import logging
import mimetypes
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

import mongo_store
from models import Asset, User
from services import audit as audit_service
from services import auth as auth_service
from services import storage as storage_service

router = APIRouter()
log = logging.getLogger("snapgen.api.assets")

ALLOWED_UPLOAD_MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


def _serialize(asset: Asset) -> dict:
    settings = {}
    if asset.settings_json:
        try:
            settings = json.loads(asset.settings_json)
        except json.JSONDecodeError:
            settings = {}
    usage = settings.get("usage", {}) if isinstance(settings, dict) else {}
    return {
        "id": asset.id,
        "kind": asset.kind,
        "source": asset.source,
        "filename": asset.filename,
        "mime_type": asset.mime_type,
        "size_bytes": asset.size_bytes,
        "prompt": asset.prompt,
        "model": asset.model,
        "created_at": asset.created_at.isoformat() if asset.created_at else None,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "estimated_cost": usage.get("estimated_cost"),
        "currency": usage.get("currency"),
        "pricing_version": usage.get("pricing_version"),
        "url": f"/api/assets/{asset.id}/file",
        "download_url": f"/api/assets/{asset.id}/download",
    }


@router.get("/assets")
def list_assets(
    user: User = Depends(auth_service.require_user),
    type: str = Query("all", pattern="^(all|image|video)$"),
    source: str = Query("all", pattern="^(all|generated|uploaded)$"),
) -> dict:
    kind = None if type == "all" else type
    src = None if source == "all" else source
    assets = storage_service.list_assets(user_id=user.id, kind=kind, source=src)
    return {"items": [_serialize(a) for a in assets]}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_asset(
    request: Request,
    user: User = Depends(auth_service.require_user),
    file: UploadFile = File(...),
) -> dict:
    if file.content_type not in ALLOWED_UPLOAD_MIMES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file.content_type}. Allowed: {sorted(ALLOWED_UPLOAD_MIMES)}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")

    extension = mimetypes.guess_extension(file.content_type) or ".bin"

    try:
        asset = storage_service.save_bytes(
            user_id=user.id,
            kind="image",
            source="uploaded",
            data=data,
            extension=extension,
            mime_type=file.content_type,
            prompt=None,
            model=None,
            settings={"original_filename": file.filename},
            user=user,
        )
    except storage_service.QuotaExceeded as e:
        raise HTTPException(
            status_code=413,
            detail={
                "message": (
                    "Global storage limit reached."
                    if e.scope == "global"
                    else "Storage full. Delete some content or ask an admin to raise your quota."
                ),
                "used_bytes": e.used,
                "limit_bytes": e.limit,
                "attempted_bytes": e.attempted,
                "scope": e.scope,
            },
        ) from e

    audit_service.log_action(
        "upload",
        user_id=user.id,
        target_kind="asset",
        target_id=asset.id,
        metadata={"size_bytes": asset.size_bytes},
        request=request,
    )
    return _serialize(asset)


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(
    asset_id: str,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> Response:
    ok = storage_service.delete_asset(asset_id, user_id=user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="Asset not found")
    audit_service.log_action(
        "delete_asset",
        user_id=user.id,
        target_kind="asset",
        target_id=asset_id,
        request=request,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _resolve_asset(asset_id: str, user: User):
    asset = mongo_store.asset_get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=404, detail="Asset not found")
    path = storage_service.asset_path(asset)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Asset file missing on disk")
    return asset, path


@router.get("/assets/{asset_id}/file")
def stream_asset(
    asset_id: str,
    user: User = Depends(auth_service.require_user),
):
    asset, path = _resolve_asset(asset_id, user)
    return FileResponse(path=str(path), media_type=asset.mime_type)


@router.get("/assets/{asset_id}/download")
def download_asset(
    asset_id: str,
    user: User = Depends(auth_service.require_user),
):
    asset, path = _resolve_asset(asset_id, user)
    return FileResponse(
        path=str(path),
        media_type=asset.mime_type,
        filename=asset.filename,
    )
