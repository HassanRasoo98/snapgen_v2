"""User generation history and activity."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

import mongo_store
from models import Asset, User
from services import auth as auth_service

router = APIRouter(prefix="/history", tags=["history"])


def _parse_dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _job_doc_to_summary(j: dict[str, Any], asset: Optional[Asset]) -> dict:
    settings = j.get("settings") or {}
    if not isinstance(settings, dict):
        settings = {}
    out = {
        "id": j["_id"],
        "kind": j.get("kind"),
        "status": j.get("status"),
        "asset_id": j.get("asset_id"),
        "error": j.get("error"),
        "prompt": j.get("prompt"),
        "model": j.get("model"),
        "settings": settings,
        "evaluation": j.get("evaluation"),
        "input_tokens": j.get("input_tokens"),
        "output_tokens": j.get("output_tokens"),
        "total_tokens": j.get("total_tokens"),
        "estimated_cost": j.get("estimated_cost"),
        "currency": j.get("currency"),
        "pricing_version": j.get("pricing_version"),
        "started_at": j["started_at"].isoformat() if j.get("started_at") else None,
        "finished_at": j["finished_at"].isoformat() if j.get("finished_at") else None,
        "asset": None,
    }
    if asset:
        out["asset"] = {
            "id": asset.id,
            "kind": asset.kind,
            "mime_type": asset.mime_type,
            "size_bytes": asset.size_bytes,
            "url": f"/api/assets/{asset.id}/file",
            "download_url": f"/api/assets/{asset.id}/download",
        }
    return out


@router.get("/jobs")
def list_jobs(
    user: User = Depends(auth_service.require_user),
    kind: str = Query("all", pattern="^(all|image|video)$"),
    status_filter: str = Query("all", alias="status", pattern="^(all|pending|running|done|failed)$"),
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    rows = mongo_store.snapgen_list_user(
        user.id,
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
        items.append(_job_doc_to_summary(j, asset))
    return {"items": items, "offset": offset, "limit": limit}


@router.get("/jobs/{job_id}")
def get_job_detail(
    job_id: str,
    user: User = Depends(auth_service.require_user),
) -> dict:
    j = mongo_store.snapgen_find(job_id)
    if j is None or j.get("user_id") != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    aid = j.get("asset_id")
    asset = mongo_store.asset_get(aid) if aid else None
    return _job_doc_to_summary(j, asset)


@router.get("/activity")
def list_activity(
    user: User = Depends(auth_service.require_user),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
) -> dict:
    rows = mongo_store.audit_coll().find({"user_id": user.id}).sort("created_at", -1).skip(offset).limit(limit)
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
                "action": a["action"],
                "target_kind": a.get("target_kind"),
                "target_id": a.get("target_id"),
                "metadata": meta,
                "ip": a.get("ip"),
                "created_at": a["created_at"].isoformat() if a.get("created_at") else None,
            }
        )
    return {"items": items}
