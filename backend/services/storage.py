"""Filesystem + quota service (per-user layout under storage/users/<id>/)."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import config
import mongo_store
from models import Asset

if TYPE_CHECKING:
    from models import User

log = logging.getLogger("snapgen.storage")

ESTIMATED_IMAGE_BYTES = 5 * 1024 * 1024
ESTIMATED_VIDEO_BYTES = 30 * 1024 * 1024


class QuotaExceeded(Exception):
    def __init__(self, used: int, limit: int, attempted: int, scope: str = "user"):
        self.used = used
        self.limit = limit
        self.attempted = attempted
        self.scope = scope
        super().__init__(
            f"Quota exceeded ({scope}): used={used} attempted={attempted} limit={limit}"
        )


@dataclass
class StorageStats:
    used_bytes: int
    total_bytes: int
    percent: float
    soft_warned: bool
    hard_warned: bool


def effective_user_quota_bytes(user: "User") -> int:
    if user.storage_quota_bytes is not None:
        return int(user.storage_quota_bytes)
    return int(config.PER_USER_STORAGE_BYTES)


def used_bytes_disk() -> int:
    """Recursive size of STORAGE_DIR (all files)."""
    if not config.STORAGE_DIR.exists():
        return 0
    total = 0
    for path in config.STORAGE_DIR.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def used_bytes_user(user_id: str) -> int:
    return mongo_store.asset_sum_bytes_user(user_id)


def stats_for_user(user: "User") -> StorageStats:
    used = used_bytes_user(user.id)
    total = effective_user_quota_bytes(user)
    pct = (used / total * 100) if total > 0 else 0.0
    return StorageStats(
        used_bytes=used,
        total_bytes=total,
        percent=round(pct, 2),
        soft_warned=pct >= config.SOFT_WARN_PERCENT,
        hard_warned=pct >= config.HARD_WARN_PERCENT,
    )


def check_quota(user: "User", additional_bytes: int) -> None:
    ulim = effective_user_quota_bytes(user)
    used_u = used_bytes_user(user.id)
    if used_u + additional_bytes > ulim:
        raise QuotaExceeded(used=used_u, limit=ulim, attempted=additional_bytes, scope="user")
    used_g = used_bytes_disk()
    if used_g + additional_bytes > config.MAX_STORAGE_BYTES:
        raise QuotaExceeded(
            used=used_g,
            limit=config.MAX_STORAGE_BYTES,
            attempted=additional_bytes,
            scope="global",
        )


def estimate_bytes(kind: str) -> int:
    if kind == "image":
        return ESTIMATED_IMAGE_BYTES
    if kind == "video":
        return ESTIMATED_VIDEO_BYTES
    return 0


def _legacy_dir_for(kind: str, source: str) -> Path:
    if source == "uploaded":
        return config.UPLOADS_DIR
    if kind == "image":
        return config.IMAGES_DIR
    if kind == "video":
        return config.VIDEOS_DIR
    raise ValueError(f"unknown kind/source combo: {kind}/{source}")


def _user_dir(user_id: str, kind: str, source: str) -> Path:
    if source == "uploaded":
        sub = "uploads"
    elif kind == "image":
        sub = "images"
    elif kind == "video":
        sub = "videos"
    else:
        raise ValueError(f"unknown kind/source combo: {kind}/{source}")
    return config.USERS_DIR / user_id / sub


def ensure_user_storage_dirs(user_id: str) -> None:
    base = config.USERS_DIR / user_id
    for sub in ("images", "videos", "uploads"):
        (base / sub).mkdir(parents=True, exist_ok=True)


def asset_path(asset: Asset) -> Path:
    if asset.user_id:
        return _user_dir(asset.user_id, asset.kind, asset.source) / asset.filename
    return _legacy_dir_for(asset.kind, asset.source) / asset.filename


def save_bytes(
    *,
    user_id: str,
    kind: str,
    source: str,
    data: bytes,
    extension: str,
    mime_type: str,
    prompt: Optional[str] = None,
    model: Optional[str] = None,
    settings: Optional[dict] = None,
    user: Optional["User"] = None,
) -> Asset:
    u = user if user is not None else mongo_store.user_find_by_id(user_id)
    if u is None:
        raise ValueError("user not found for save_bytes")
    check_quota(u, len(data))
    ensure_user_storage_dirs(user_id)

    import uuid

    aid = str(uuid.uuid4())
    asset = Asset(
        id=aid,
        user_id=user_id,
        kind=kind,
        source=source,
        filename="",
        mime_type=mime_type,
        size_bytes=len(data),
        prompt=prompt,
        model=model,
        settings_json=json.dumps(settings) if settings else None,
    )
    target_dir = _user_dir(user_id, kind, source)
    target_dir.mkdir(parents=True, exist_ok=True)
    if not extension.startswith("."):
        extension = "." + extension
    asset.filename = f"{asset.id}{extension}"
    target = target_dir / asset.filename
    target.write_bytes(data)

    mongo_store.asset_insert(asset)
    return asset


def adopt_existing_file(
    *,
    user_id: str,
    kind: str,
    source: str,
    existing_path: Path,
    mime_type: str,
    prompt: Optional[str] = None,
    model: Optional[str] = None,
    settings: Optional[dict] = None,
    user: Optional["User"] = None,
) -> Asset:
    u = user if user is not None else mongo_store.user_find_by_id(user_id)
    if u is None:
        raise ValueError("user not found for adopt_existing_file")
    sz = existing_path.stat().st_size
    check_quota(u, sz)
    ensure_user_storage_dirs(user_id)

    import uuid

    aid = str(uuid.uuid4())
    target_dir = _user_dir(user_id, kind, source)
    target_dir.mkdir(parents=True, exist_ok=True)
    asset = Asset(
        id=aid,
        user_id=user_id,
        kind=kind,
        source=source,
        filename="",
        mime_type=mime_type,
        size_bytes=sz,
        prompt=prompt,
        model=model,
        settings_json=json.dumps(settings) if settings else None,
    )
    extension = existing_path.suffix or ".bin"
    asset.filename = f"{asset.id}{extension}"
    final_path = target_dir / asset.filename
    existing_path.replace(final_path)

    mongo_store.asset_insert(asset)
    return asset


def list_assets(
    *,
    user_id: str,
    kind: Optional[str] = None,
    source: Optional[str] = None,
) -> list[Asset]:
    return mongo_store.asset_list_user(user_id, kind=kind, source=source)


def delete_asset(asset_id: str, user_id: Optional[str] = None) -> bool:
    asset = mongo_store.asset_get(asset_id)
    if asset is None:
        return False
    if user_id is not None and asset.user_id != user_id:
        return False
    path = asset_path(asset)
    try:
        if path.exists():
            path.unlink()
    except OSError as e:
        log.warning("Failed to remove file %s: %s", path, e)
    return mongo_store.asset_delete(asset_id)
