"""One-shot migration: legacy flat storage -> per-user dirs under storage/users/."""
from __future__ import annotations

import logging
import shutil

import config
import mongo_store
from models import Asset, User
from services import storage as storage_service

log = logging.getLogger("snapgen.migrate")


def _primary_admin() -> User | None:
    if config.ADMIN_EMAIL:
        u = mongo_store.user_find_by_email(config.ADMIN_EMAIL.strip().lower())
        if u:
            return u
    for u in mongo_store.user_list_all():
        if u.role == "admin":
            return u
    return None


def migrate_legacy_assets_to_admin() -> int:
    """Assign NULL user_id assets to primary admin and move files into users/<id>/. Returns count moved."""
    admin = _primary_admin()
    if admin is None:
        log.warning("migrate_legacy: no admin user; skip file migration")
        return 0
    storage_service.ensure_user_storage_dirs(admin.id)
    assets = list(mongo_store.assets_coll().find({"user_id": None}))
    n = 0
    for doc in assets:
        asset = Asset.from_doc(doc)
        old_path = storage_service.asset_path(asset)
        mongo_store.assets_coll().update_one({"_id": asset.id}, {"$set": {"user_id": admin.id}})
        asset.user_id = admin.id
        new_path = storage_service.asset_path(asset)
        new_path.parent.mkdir(parents=True, exist_ok=True)
        if old_path.exists() and old_path.resolve() != new_path.resolve():
            try:
                shutil.move(str(old_path), str(new_path))
            except OSError as e:
                log.error("move %s -> %s failed: %s", old_path, new_path, e)
        n += 1
    mongo_store.snapgen_update_null_user_to_admin(admin.id)
    if n:
        log.info("migrate_legacy: assigned %s assets to admin %s", n, admin.id)
    return n
