"""MongoDB persistence for users, sessions, assets, audit, generation jobs, and projects."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo import DESCENDING, ReturnDocument
from pymongo.database import Database

import config
from models import Asset, AuthSession, Project, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _db() -> Database:
    from mongo_client import get_db

    return get_db()


def users_coll():
    return _db()[config.MONGODB_USERS_COLLECTION]


def sessions_coll():
    return _db()[config.MONGODB_AUTH_SESSIONS_COLLECTION]


def assets_coll():
    return _db()[config.MONGODB_ASSETS_COLLECTION]


def audit_coll():
    return _db()[config.MONGODB_AUDIT_LOGS_COLLECTION]


def snapgen_coll():
    return _db()[config.MONGODB_SNAPGEN_COLLECTION]


# --- Users ---


def user_find_by_id(user_id: str) -> Optional[User]:
    doc = users_coll().find_one({"_id": user_id})
    return User.from_doc(doc) if doc else None


def user_find_by_email(email: str) -> Optional[User]:
    doc = users_coll().find_one({"email": email})
    return User.from_doc(doc) if doc else None


def user_insert(user: User) -> None:
    users_coll().insert_one(user.to_insert_doc())


def user_update_login(user_id: str) -> None:
    users_coll().update_one({"_id": user_id}, {"$set": {"last_login_at": _now()}})


def user_replace_fields(user_id: str, fields: dict[str, Any]) -> Optional[User]:
    doc = users_coll().find_one_and_update(
        {"_id": user_id},
        {"$set": fields},
        return_document=ReturnDocument.AFTER,
    )
    return User.from_doc(doc) if doc else None


def user_list_for_admin(
    *,
    status_filter: str,
    q: str,
) -> list[User]:
    filt: dict[str, Any] = {}
    if status_filter != "all":
        filt["status"] = status_filter
    if q.strip():
        pat = re.escape(q.strip().lower())
        filt["$or"] = [
            {"email": {"$regex": pat, "$options": "i"}},
            {"full_name": {"$regex": pat, "$options": "i"}},
        ]
    cur = users_coll().find(filt).sort("created_at", -1)
    return [User.from_doc(d) for d in cur]


def user_list_all() -> list[User]:
    cur = users_coll().find({}).sort("created_at", -1)
    return [User.from_doc(d) for d in cur]


def user_delete(user_id: str) -> bool:
    return users_coll().delete_one({"_id": user_id}).deleted_count > 0


# --- Sessions ---


def session_get(token: str) -> Optional[AuthSession]:
    doc = sessions_coll().find_one({"_id": token})
    return AuthSession.from_doc(doc) if doc else None


def session_insert(row: AuthSession) -> None:
    sessions_coll().insert_one(row.to_insert_doc())


def session_touch(token: str) -> None:
    sessions_coll().update_one({"_id": token}, {"$set": {"last_seen_at": _now()}})


def session_delete(token: str) -> None:
    sessions_coll().delete_one({"_id": token})


def session_delete_expired(token: str) -> None:
    sessions_coll().delete_one({"_id": token})


def sessions_delete_by_user(user_id: str) -> None:
    sessions_coll().delete_many({"user_id": user_id})


# --- Assets ---


def asset_get(asset_id: str) -> Optional[Asset]:
    doc = assets_coll().find_one({"_id": asset_id})
    return Asset.from_doc(doc) if doc else None


def asset_insert(asset: Asset) -> None:
    assets_coll().insert_one(asset.to_insert_doc())


def asset_sum_bytes_user(user_id: str) -> int:
    pipeline = [
        {"$match": {"user_id": user_id}},
        {"$group": {"_id": None, "t": {"$sum": "$size_bytes"}}},
    ]
    cur = list(assets_coll().aggregate(pipeline))
    if not cur:
        return 0
    return int(cur[0].get("t") or 0)


def asset_list_user(
    user_id: str,
    *,
    kind: Optional[str] = None,
    source: Optional[str] = None,
) -> list[Asset]:
    filt: dict[str, Any] = {"user_id": user_id}
    if kind and kind != "all":
        filt["kind"] = kind
    if source and source != "all":
        filt["source"] = source
    cur = assets_coll().find(filt).sort("created_at", -1)
    return [Asset.from_doc(d) for d in cur]


def asset_list_admin(
    *,
    user_id: Optional[str],
    kind: Optional[str],
    source: Optional[str],
    limit: int,
) -> list[Asset]:
    filt: dict[str, Any] = {}
    if user_id:
        filt["user_id"] = user_id
    if kind and kind != "all":
        filt["kind"] = kind
    if source and source != "all":
        filt["source"] = source
    cur = assets_coll().find(filt).sort("created_at", -1).limit(limit)
    return [Asset.from_doc(d) for d in cur]


def assets_find_by_user(user_id: str) -> list[Asset]:
    cur = assets_coll().find({"user_id": user_id})
    return [Asset.from_doc(d) for d in cur]


def asset_delete(asset_id: str) -> bool:
    return assets_coll().delete_one({"_id": asset_id}).deleted_count > 0


# --- Audit ---


def audit_insert(
    *,
    user_id: Optional[str],
    action: str,
    target_kind: Optional[str] = None,
    target_id: Optional[str] = None,
    metadata_json: Optional[str] = None,
    ip: Optional[str] = None,
) -> None:
    doc = {
        "_id": str(uuid.uuid4()),
        "user_id": user_id,
        "action": action,
        "target_kind": target_kind,
        "target_id": target_id,
        "metadata_json": metadata_json,
        "ip": ip,
        "created_at": _now(),
    }
    audit_coll().insert_one(doc)


def audit_list_admin(
    *,
    user_id: Optional[str],
    action: Optional[str],
    t0: Optional[datetime],
    t1: Optional[datetime],
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    filt: dict[str, Any] = {}
    if user_id:
        filt["user_id"] = user_id
    if action:
        filt["action"] = action
    if t0 or t1:
        r: dict[str, Any] = {}
        if t0:
            r["$gte"] = t0
        if t1:
            r["$lte"] = t1
        filt["created_at"] = r
    cur = audit_coll().find(filt).sort("created_at", -1).skip(offset).limit(limit)
    return list(cur)


def audit_delete_by_user(user_id: str) -> None:
    audit_coll().delete_many({"user_id": user_id})


# --- Snapgen generation jobs ---


def snapgen_upsert_job(doc: dict[str, Any]) -> None:
    _id = doc["_id"]
    snapgen_coll().replace_one({"_id": _id}, doc, upsert=True)


def snapgen_find(job_id: str) -> Optional[dict[str, Any]]:
    return snapgen_coll().find_one({"_id": job_id})


def snapgen_list_user(
    user_id: str,
    *,
    kind: str,
    status_filter: str,
    t0: Optional[datetime],
    t1: Optional[datetime],
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    filt: dict[str, Any] = {"user_id": user_id}
    if kind != "all":
        filt["kind"] = kind
    if status_filter != "all":
        filt["status"] = status_filter
    if t0 or t1:
        r: dict[str, Any] = {}
        if t0:
            r["$gte"] = t0
        if t1:
            r["$lte"] = t1
        filt["started_at"] = r
    cur = snapgen_coll().find(filt).sort("started_at", -1).skip(offset).limit(limit)
    return list(cur)


def snapgen_list_admin(
    *,
    user_id: Optional[str],
    kind: str,
    status_filter: str,
    t0: Optional[datetime],
    t1: Optional[datetime],
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    filt: dict[str, Any] = {}
    if user_id:
        filt["user_id"] = user_id
    if kind != "all":
        filt["kind"] = kind
    if status_filter != "all":
        filt["status"] = status_filter
    if t0 or t1:
        r: dict[str, Any] = {}
        if t0:
            r["$gte"] = t0
        if t1:
            r["$lte"] = t1
        filt["started_at"] = r
    cur = snapgen_coll().find(filt).sort("started_at", -1).skip(offset).limit(limit)
    return list(cur)


def snapgen_count_total() -> int:
    return int(snapgen_coll().count_documents({}))


def snapgen_count_by_kind(kind: str) -> int:
    return int(snapgen_coll().count_documents({"kind": kind}))


def snapgen_cost_sum_user(user_id: str) -> float:
    pipeline = [
        {"$match": {"user_id": user_id, "status": "done", "estimated_cost": {"$ne": None}}},
        {"$group": {"_id": None, "t": {"$sum": "$estimated_cost"}}},
    ]
    cur = list(snapgen_coll().aggregate(pipeline))
    if not cur:
        return 0.0
    return float(cur[0].get("t") or 0.0)


def snapgen_count_user(user_id: str) -> int:
    return int(snapgen_coll().count_documents({"user_id": user_id}))


def snapgen_cost_since(since: Optional[datetime]) -> float:
    match: dict[str, Any] = {"status": "done", "estimated_cost": {"$ne": None}}
    if since:
        match["finished_at"] = {"$gte": since}
    pipeline = [
        {"$match": match},
        {"$group": {"_id": None, "t": {"$sum": "$estimated_cost"}}},
    ]
    cur = list(snapgen_coll().aggregate(pipeline))
    if not cur:
        return 0.0
    return float(cur[0].get("t") or 0.0)


def snapgen_delete_by_user(user_id: str) -> None:
    snapgen_coll().delete_many({"user_id": user_id})


def snapgen_update_null_user_to_admin(admin_id: str) -> int:
    r = snapgen_coll().update_many(
        {"user_id": None},
        {"$set": {"user_id": admin_id}},
    )
    return int(r.modified_count)


# --- Projects ---


def projects_coll():
    return _db()[config.MONGODB_PROJECTS_COLLECTION]


def project_insert(project: Project) -> None:
    projects_coll().insert_one(project.to_insert_doc())


def project_find(project_id: str) -> Optional[Project]:
    doc = projects_coll().find_one({"_id": project_id})
    return Project.from_doc(doc) if doc else None


def project_patch(project_id: str, fields: dict[str, Any]) -> Optional[Project]:
    doc = projects_coll().find_one_and_update(
        {"_id": project_id},
        {"$set": fields},
        return_document=ReturnDocument.AFTER,
    )
    return Project.from_doc(doc) if doc else None


def project_list_for_user(
    user_id: str,
    *,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Project]:
    filt: dict[str, Any] = {"user_id": user_id}
    if status_filter:
        filt["status"] = status_filter
    cur = (
        projects_coll()
        .find(filt)
        .sort("created_at", DESCENDING)
        .skip(offset)
        .limit(limit)
    )
    return [Project.from_doc(d) for d in cur]


def project_list_admin(
    *,
    user_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    filt: dict[str, Any] = {}
    if user_id:
        filt["user_id"] = user_id
    if status_filter:
        filt["status"] = status_filter
    cur = (
        projects_coll()
        .find(filt)
        .sort("created_at", DESCENDING)
        .skip(offset)
        .limit(limit)
    )
    return list(cur)


def project_delete(project_id: str) -> bool:
    return projects_coll().delete_one({"_id": project_id}).deleted_count > 0


def project_update_scene(project_id: str, seq: int, scene_fields: dict[str, Any]) -> bool:
    """Update a single scene in the scenes array by seq index."""
    set_fields = {f"scenes.{seq - 1}.{k}": v for k, v in scene_fields.items()}
    r = projects_coll().update_one({"_id": project_id}, {"$set": set_fields})
    return r.modified_count > 0
