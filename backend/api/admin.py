"""Admin-only APIs."""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

import mongo_store
import config
from models import User
from services import audit as audit_service
from services import auth as auth_service
from services import storage as storage_service

router = APIRouter(prefix="/admin", tags=["admin"])
log = logging.getLogger("snapgen.api.admin")


def _parse_dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


class PatchUserBody(BaseModel):
    role: Optional[Literal["user", "admin"]] = None
    storage_quota_bytes: Optional[int] = Field(None, ge=1)


@router.get("/users")
def list_users(
    admin: User = Depends(auth_service.require_admin),
    status_filter: str = Query("all", alias="status", pattern="^(all|pending|approved|rejected|suspended)$"),
    q: str = Query(""),
) -> dict:
    rows = mongo_store.user_list_for_admin(status_filter=status_filter, q=q)
    items = [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "status": u.status,
            "storage_quota_bytes": u.storage_quota_bytes,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "approved_at": u.approved_at.isoformat() if u.approved_at else None,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in rows
    ]
    pending = [x for x in items if x["status"] == "pending"]
    rest = [x for x in items if x["status"] != "pending"]
    return {"items": pending + rest}


@router.get("/users/{user_id}")
def get_user(
    user_id: str,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = mongo_store.user_find_by_id(user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    used = storage_service.used_bytes_user(u.id)
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "status": u.status,
        "storage_quota_bytes": u.storage_quota_bytes,
        "effective_quota_bytes": storage_service.effective_user_quota_bytes(u),
        "used_bytes": used,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "approved_at": u.approved_at.isoformat() if u.approved_at else None,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


def _set_user_status(
    request: Request,
    admin: User,
    user_id: str,
    new_status: str,
    action: str,
) -> User:
    u = mongo_store.user_find_by_id(user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    if u.id == admin.id and new_status in ("rejected", "suspended"):
        raise HTTPException(status_code=400, detail="Cannot change own account this way")
    fields: dict[str, Any] = {"status": new_status}
    if new_status == "approved":
        fields["approved_at"] = datetime.now(timezone.utc)
        fields["approved_by_id"] = admin.id
    u2 = mongo_store.user_replace_fields(user_id, fields)
    if u2 is None:
        raise HTTPException(status_code=404, detail="User not found")
    audit_service.log_action(
        action,
        user_id=admin.id,
        target_kind="user",
        target_id=user_id,
        metadata={"new_status": new_status},
        request=request,
    )
    return u2


@router.post("/users/{user_id}/approve", status_code=status.HTTP_200_OK)
def approve_user(
    user_id: str,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = _set_user_status(request, admin, user_id, "approved", "approve_user")
    return {"id": u.id, "status": u.status}


@router.post("/users/{user_id}/reject", status_code=status.HTTP_200_OK)
def reject_user(
    user_id: str,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = _set_user_status(request, admin, user_id, "rejected", "reject_user")
    return {"id": u.id, "status": u.status}


@router.post("/users/{user_id}/suspend", status_code=status.HTTP_200_OK)
def suspend_user(
    user_id: str,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = _set_user_status(request, admin, user_id, "suspended", "suspend_user")
    return {"id": u.id, "status": u.status}


@router.post("/users/{user_id}/reinstate", status_code=status.HTTP_200_OK)
def reinstate_user(
    user_id: str,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = _set_user_status(request, admin, user_id, "approved", "reinstate_user")
    return {"id": u.id, "status": u.status}


@router.patch("/users/{user_id}", status_code=status.HTTP_200_OK)
def patch_user(
    user_id: str,
    body: PatchUserBody,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    u = mongo_store.user_find_by_id(user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    fields: dict[str, Any] = {}
    if body.role is not None:
        if u.id == admin.id and body.role != "admin":
            raise HTTPException(status_code=400, detail="Cannot demote yourself")
        fields["role"] = body.role
    if body.storage_quota_bytes is not None:
        fields["storage_quota_bytes"] = body.storage_quota_bytes
    if fields:
        u = mongo_store.user_replace_fields(user_id, fields) or u
    audit_service.log_action(
        "update_user",
        user_id=admin.id,
        target_kind="user",
        target_id=user_id,
        metadata=body.model_dump(exclude_unset=True),
        request=request,
    )
    return {"id": u.id, "role": u.role, "storage_quota_bytes": u.storage_quota_bytes}


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: str,
    request: Request,
    admin: User = Depends(auth_service.require_admin),
) -> Response:
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    u = mongo_store.user_find_by_id(user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    for asset in mongo_store.assets_find_by_user(user_id):
        path = storage_service.asset_path(asset)
        try:
            if path.exists():
                path.unlink()
        except OSError as e:
            log.warning("unlink asset file %s: %s", path, e)
        mongo_store.asset_delete(asset.id)
    mongo_store.snapgen_delete_by_user(user_id)
    mongo_store.sessions_delete_by_user(user_id)
    mongo_store.audit_delete_by_user(user_id)
    mongo_store.user_delete(user_id)
    audit_service.log_action(
        "delete_user",
        user_id=admin.id,
        target_kind="user",
        target_id=user_id,
        request=request,
    )
    user_dir = config.USERS_DIR / user_id
    if user_dir.is_dir():
        try:
            shutil.rmtree(user_dir, ignore_errors=True)
        except OSError as e:
            log.warning("rmtree %s: %s", user_dir, e)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/jobs")
def admin_list_jobs(
    admin: User = Depends(auth_service.require_admin),
    user_id: Optional[str] = Query(None),
    kind: str = Query("all", pattern="^(all|image|video)$"),
    status_filter: str = Query("all", alias="status", pattern="^(all|pending|running|done|failed)$"),
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    rows = mongo_store.snapgen_list_admin(
        user_id=user_id,
        kind=kind,
        status_filter=status_filter,
        t0=_parse_dt(from_),
        t1=_parse_dt(to),
        offset=offset,
        limit=limit,
    )
    items = []
    for j in rows:
        aid = j.get("asset_id")
        asset = mongo_store.asset_get(aid) if aid else None
        started = j.get("started_at")
        finished = j.get("finished_at")
        items.append(
            {
                "id": j["_id"],
                "user_id": j.get("user_id"),
                "kind": j.get("kind"),
                "status": j.get("status"),
                "asset_id": aid,
                "error": j.get("error"),
                "prompt": j.get("prompt"),
                "model": j.get("model"),
                "estimated_cost": j.get("estimated_cost"),
                "currency": j.get("currency"),
                "started_at": started.isoformat() if started else None,
                "finished_at": finished.isoformat() if finished else None,
                "has_asset": asset is not None,
            }
        )
    return {"items": items}


def _asset_summary(asset_id: str) -> Optional[dict[str, Any]]:
    a = mongo_store.asset_get(asset_id)
    if not a:
        return None
    return {
        "id": a.id,
        "kind": a.kind,
        "mime_type": a.mime_type,
        "size_bytes": a.size_bytes,
        "url": f"/api/assets/{a.id}/file",
        "download_url": f"/api/assets/{a.id}/download",
    }


@router.get("/generations/{job_id}")
def admin_generation_detail(
    job_id: str,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    j = mongo_store.snapgen_find(job_id)
    if j is None:
        raise HTTPException(status_code=404, detail="Job not found")
    owner = mongo_store.user_find_by_id(j.get("user_id") or "")
    settings = j.get("settings") or {}
    if not isinstance(settings, dict):
        settings = {}
    src_id = j.get("source_image_asset_id") or settings.get("source_image_asset_id")
    out_asset_id = j.get("asset_id")
    return {
        "id": j["_id"],
        "user_id": j.get("user_id"),
        "user_email": owner.email if owner else None,
        "user_full_name": owner.full_name if owner else None,
        "kind": j.get("kind"),
        "status": j.get("status"),
        "prompt": j.get("prompt"),
        "model": j.get("model"),
        "settings": settings,
        "evaluation": j.get("evaluation"),
        "error": j.get("error"),
        "input_tokens": j.get("input_tokens"),
        "output_tokens": j.get("output_tokens"),
        "total_tokens": j.get("total_tokens"),
        "estimated_cost": j.get("estimated_cost"),
        "currency": j.get("currency"),
        "pricing_version": j.get("pricing_version"),
        "started_at": j["started_at"].isoformat() if j.get("started_at") else None,
        "finished_at": j["finished_at"].isoformat() if j.get("finished_at") else None,
        "output_asset": _asset_summary(out_asset_id) if out_asset_id else None,
        "source_image_asset": _asset_summary(src_id) if src_id else None,
    }


@router.get("/assets")
def admin_list_assets(
    admin: User = Depends(auth_service.require_admin),
    user_id: Optional[str] = Query(None),
    type: str = Query("all", pattern="^(all|image|video)$"),
    source: str = Query("all", pattern="^(all|generated|uploaded)$"),
) -> dict:
    kind = None if type == "all" else type
    src = None if source == "all" else source
    rows = mongo_store.asset_list_admin(user_id=user_id, kind=kind, source=src, limit=500)
    items = [
        {
            "id": a.id,
            "user_id": a.user_id,
            "kind": a.kind,
            "source": a.source,
            "size_bytes": a.size_bytes,
            "prompt": a.prompt,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]
    return {"items": items}


@router.get("/activity")
def admin_activity(
    admin: User = Depends(auth_service.require_admin),
    user_id: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
) -> dict:
    rows = mongo_store.audit_list_admin(
        user_id=user_id,
        action=action,
        t0=_parse_dt(from_),
        t1=_parse_dt(to),
        offset=offset,
        limit=limit,
    )
    items = []
    for a in rows:
        meta = None
        mj = a.get("metadata_json")
        if mj:
            try:
                meta = json.loads(mj)
            except json.JSONDecodeError:
                meta = {}
        items.append(
            {
                "id": a["_id"],
                "user_id": a.get("user_id"),
                "action": a["action"],
                "target_kind": a.get("target_kind"),
                "target_id": a.get("target_id"),
                "metadata": meta,
                "ip": a.get("ip"),
                "created_at": a["created_at"].isoformat() if a.get("created_at") else None,
            }
        )
    return {"items": items}


@router.get("/stats/overview")
def stats_overview(
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    now = datetime.now(timezone.utc)
    users = mongo_store.user_list_all()
    by_status: dict[str, int] = {}
    for u in users:
        by_status[u.status] = by_status.get(u.status, 0) + 1
    total_storage = storage_service.used_bytes_disk()
    allocated = sum(storage_service.effective_user_quota_bytes(u) for u in users)
    jobs_total = mongo_store.snapgen_count_total()
    jobs_by_kind: dict[str, int] = {
        "image": mongo_store.snapgen_count_by_kind("image"),
        "video": mongo_store.snapgen_count_by_kind("video"),
    }
    return {
        "users_total": len(users),
        "users_by_status": by_status,
        "storage_used_bytes_disk": total_storage,
        "storage_allocated_bytes_users": allocated,
        "storage_global_limit_bytes": config.MAX_STORAGE_BYTES,
        "jobs_total": int(jobs_total),
        "jobs_by_kind": jobs_by_kind,
        "estimated_cost_total": mongo_store.snapgen_cost_since(None),
        "estimated_cost_24h": mongo_store.snapgen_cost_since(now - timedelta(hours=24)),
        "estimated_cost_7d": mongo_store.snapgen_cost_since(now - timedelta(days=7)),
        "estimated_cost_30d": mongo_store.snapgen_cost_since(now - timedelta(days=30)),
        "currency": config.PRICE_CURRENCY,
    }


@router.get("/projects")
def list_admin_projects(
    admin: User = Depends(auth_service.require_admin),
    user_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
) -> dict:
    """List all projects across users."""
    docs = mongo_store.project_list_admin(
        user_id=user_id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )
    items = []
    for d in docs:
        scenes = d.get("scenes") or []
        brief = d.get("brief") or {}
        items.append({
            "id": d["_id"],
            "user_id": d.get("user_id"),
            "status": d.get("status"),
            "mode": d.get("mode"),
            "prompt": brief.get("prompt", ""),
            "target_duration_seconds": brief.get("target_duration_seconds"),
            "aspect_ratio": brief.get("aspect_ratio"),
            "scene_count": len(scenes),
            "estimated_cost": d.get("estimated_cost"),
            "actual_cost": d.get("actual_cost"),
            "currency": d.get("currency", "USD"),
            "created_at": d["created_at"].isoformat() if d.get("created_at") else None,
            "approved_at": d["approved_at"].isoformat() if d.get("approved_at") else None,
            "finished_at": d["finished_at"].isoformat() if d.get("finished_at") else None,
        })
    return {"items": items, "offset": offset, "limit": limit}


@router.get("/projects/{project_id}")
def get_admin_project(
    project_id: str,
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    """Get full project detail (all scenes, costs, evaluations)."""
    from models import Project
    p = mongo_store.project_find(project_id)
    if p is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Project not found")
    scenes_out = []
    for s in (p.scenes or []):
        sd = s.to_doc()
        if sd.get("keyframe_asset_id"):
            asset = mongo_store.asset_get(sd["keyframe_asset_id"])
            if asset:
                sd["keyframe_url"] = f"/api/assets/{asset.id}/file"
        if sd.get("clip_asset_id"):
            asset = mongo_store.asset_get(sd["clip_asset_id"])
            if asset:
                sd["clip_url"] = f"/api/assets/{asset.id}/file"
        scenes_out.append(sd)
    return {
        "id": p.id,
        "user_id": p.user_id,
        "status": p.status,
        "mode": p.mode,
        "brief": {
            "prompt": p.prompt,
            "target_duration_seconds": p.target_duration_seconds,
            "aspect_ratio": p.aspect_ratio,
            "preferred_provider": p.preferred_provider,
            "style_anchor": p.style_anchor,
            "infographic_asset_id": p.infographic_asset_id,
            "reference_asset_ids": p.reference_asset_ids or [],
        },
        "extracted": p.extracted,
        "scenes": scenes_out,
        "final_asset_id": p.final_asset_id,
        "final_url": f"/api/assets/{p.final_asset_id}/file" if p.final_asset_id else None,
        "estimated_cost": p.estimated_cost,
        "actual_cost": p.actual_cost,
        "currency": p.currency,
        "pricing_version": p.pricing_version,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "approved_at": p.approved_at.isoformat() if p.approved_at else None,
        "finished_at": p.finished_at.isoformat() if p.finished_at else None,
    }


@router.get("/stats/users")
def stats_users(
    admin: User = Depends(auth_service.require_admin),
) -> dict:
    users = mongo_store.user_list_all()
    items = []
    for u in users:
        used = storage_service.used_bytes_user(u.id)
        gen_count = mongo_store.snapgen_count_user(u.id)
        cost_sum = mongo_store.snapgen_cost_sum_user(u.id)
        items.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "status": u.status,
                "used_bytes": used,
                "effective_quota_bytes": storage_service.effective_user_quota_bytes(u),
                "generations_count": int(gen_count),
                "estimated_cost_total": float(cost_sum),
            }
        )
    return {"items": items}
