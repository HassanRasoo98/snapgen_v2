"""Project API: multi-scene marketing video pipeline.

POST /api/projects            — create project + run planner → returns planned project
GET  /api/projects            — list user's projects
GET  /api/projects/{id}       — get project (used for polling)
POST /api/projects/{id}/approve — kick off the runner
POST /api/projects/{id}/scenes/{seq} — patch a scene (Manual mode)
POST /api/projects/{id}/scenes/{seq}/regenerate — rerun keyframe or clip stage
POST /api/projects/{id}/stitch — re-run stitcher
DELETE /api/projects/{id}     — delete project + assets
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

import config
import mongo_store
from models import Project, Scene, User
from services import audit as audit_service
from services import auth as auth_service
from services import costing, planner, storage as storage_service
from services.planner import MAX_TOTAL_SECONDS, MIN_TOTAL_SECONDS

router = APIRouter(prefix="/projects", tags=["projects"])
log = logging.getLogger("snapgen.api.projects")

_SCENE_EDITABLE_STATUSES = {"pending", "keyframe_done"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _project_to_dict(p: Project) -> dict[str, Any]:
    scenes = [s.to_doc() for s in (p.scenes or [])]
    # Attach asset URLs to scene keyframes / clips
    for s in scenes:
        if s.get("keyframe_asset_id"):
            asset = mongo_store.asset_get(s["keyframe_asset_id"])
            if asset:
                s["keyframe_url"] = f"/api/assets/{asset.id}/file"
        if s.get("clip_asset_id"):
            asset = mongo_store.asset_get(s["clip_asset_id"])
            if asset:
                s["clip_url"] = f"/api/assets/{asset.id}/file"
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
        "scenes": scenes,
        "final_asset_id": p.final_asset_id,
        "final_url": (
            f"/api/assets/{p.final_asset_id}/file" if p.final_asset_id else None
        ),
        "estimated_cost": p.estimated_cost,
        "actual_cost": p.actual_cost,
        "currency": p.currency,
        "pricing_version": p.pricing_version,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "approved_at": p.approved_at.isoformat() if p.approved_at else None,
        "finished_at": p.finished_at.isoformat() if p.finished_at else None,
    }


# ─── Request models ───────────────────────────────────────────────────────────


class CreateProjectRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    target_duration_seconds: int = Field(ge=MIN_TOTAL_SECONDS, le=MAX_TOTAL_SECONDS, default=30)
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    mode: Literal["auto", "manual"] = "auto"
    preferred_provider: Literal["veo", "runpod_wan_i2v"] = "veo"
    infographic_asset_id: Optional[str] = None
    reference_asset_ids: Optional[list[str]] = Field(default=None, max_length=5)


class PatchSceneRequest(BaseModel):
    visual_brief: Optional[str] = Field(default=None, max_length=1000)
    motion_brief: Optional[str] = Field(default=None, max_length=1000)
    on_screen_text: Optional[str] = Field(default=None, max_length=500)
    duration_seconds: Optional[int] = None
    provider: Optional[Literal["veo", "runpod_wan_i2v"]] = None
    source_image_hint: Optional[str] = None


class StitchRequest(BaseModel):
    transition: Literal["cut"] = "cut"


# ─── Helpers ──────────────────────────────────────────────────────────────────


def _resolve_asset_path(asset_id: str, user_id: str, kind: str = "image") -> Path:
    asset = mongo_store.asset_get(asset_id)
    if asset is None or asset.kind != kind or asset.user_id != user_id:
        raise HTTPException(
            status_code=400,
            detail=f"Asset {asset_id!r} not found or not owned by user",
        )
    path = storage_service.asset_path(asset)
    if not path.exists():
        raise HTTPException(status_code=410, detail=f"Asset file missing on disk")
    return path


def _get_project_or_404(project_id: str, user_id: str) -> Project:
    p = mongo_store.project_find(project_id)
    if p is None or p.user_id != user_id:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


# ─── Endpoints ────────────────────────────────────────────────────────────────


@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(
    req: CreateProjectRequest,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Create a project: run planner and return shot list + estimate."""
    if not config.GEMINI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not set",
        )

    # Resolve infographic path
    infographic_path: Optional[Path] = None
    if req.infographic_asset_id:
        infographic_path = _resolve_asset_path(req.infographic_asset_id, user.id)

    # Resolve reference image paths
    reference_paths: list[Path] = []
    for ref_id in (req.reference_asset_ids or []):
        reference_paths.append(_resolve_asset_path(ref_id, user.id))

    known_asset_ids = {req.infographic_asset_id} if req.infographic_asset_id else set()
    known_asset_ids |= set(req.reference_asset_ids or [])

    # Run the planner
    try:
        plan_result = planner.plan(
            prompt=req.prompt,
            target_duration_seconds=req.target_duration_seconds,
            aspect_ratio=req.aspect_ratio,
            preferred_provider=req.preferred_provider,
            mode=req.mode,
            infographic_path=infographic_path,
            reference_paths=reference_paths or None,
            known_asset_ids=known_asset_ids,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e

    # Compute cost estimate
    estimate = costing.project_estimate(plan_result.scenes)

    # Build Scene objects
    scenes = [
        Scene(
            seq=int(s["seq"]),
            role=s.get("role", "content"),
            provider=s.get("provider", req.preferred_provider),
            duration_seconds=int(s.get("duration_seconds", 4)),
            visual_brief=s.get("visual_brief", ""),
            motion_brief=s.get("motion_brief", ""),
            on_screen_text=s.get("on_screen_text"),
            source_image_hint=s.get("source_image_hint", "generate"),
        )
        for s in plan_result.scenes
    ]

    project = Project(
        id=str(uuid.uuid4()),
        user_id=user.id,
        status="planned",
        mode=req.mode,
        prompt=req.prompt,
        target_duration_seconds=req.target_duration_seconds,
        aspect_ratio=req.aspect_ratio,
        preferred_provider=req.preferred_provider,
        style_anchor=plan_result.style_anchor,
        infographic_asset_id=req.infographic_asset_id,
        reference_asset_ids=req.reference_asset_ids or [],
        extracted=plan_result.extracted,
        scenes=scenes,
        estimated_cost=estimate.estimated_cost,
        currency=estimate.currency,
        pricing_version=estimate.pricing_version,
        created_at=_now(),
    )
    mongo_store.project_insert(project)

    audit_service.log_action(
        "create_project",
        user_id=user.id,
        target_kind="project",
        target_id=project.id,
        metadata={
            "duration": req.target_duration_seconds,
            "scene_count": len(scenes),
            "mode": req.mode,
        },
        request=request,
    )
    return _project_to_dict(project)


@router.get("")
def list_projects(
    user: User = Depends(auth_service.require_user),
    status_filter: Optional[str] = Query(None, alias="status"),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    projects = mongo_store.project_list_for_user(
        user.id, status_filter=status_filter, offset=offset, limit=limit
    )
    return {"items": [_project_to_dict(p) for p in projects], "offset": offset, "limit": limit}


@router.get("/{project_id}")
def get_project(
    project_id: str,
    user: User = Depends(auth_service.require_user),
) -> dict:
    return _project_to_dict(_get_project_or_404(project_id, user.id))


@router.post("/{project_id}/approve", status_code=status.HTTP_202_ACCEPTED)
def approve_project(
    project_id: str,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Approve the planned project; kick off the pipeline runner."""
    p = _get_project_or_404(project_id, user.id)
    if p.status not in ("planned",):
        raise HTTPException(
            status_code=409,
            detail=f"Project cannot be approved from status '{p.status}'",
        )

    # Pre-flight quota check: estimate total storage
    n_scenes = len(p.scenes or [])
    total_estimate = (
        storage_service.estimate_bytes("image") * n_scenes
        + storage_service.estimate_bytes("video") * n_scenes
    )
    u = mongo_store.user_find_by_id(user.id)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        storage_service.check_quota(u, total_estimate)
    except storage_service.QuotaExceeded as e:
        msg = (
            "Storage full (global limit)."
            if e.scope == "global"
            else "Storage full for your account."
        )
        raise HTTPException(
            status_code=413,
            detail={"message": msg, "used_bytes": e.used, "limit_bytes": e.limit},
        ) from e

    updated = mongo_store.project_patch(
        project_id,
        {"status": "approved", "approved_at": _now()},
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Start the pipeline runner in a background thread
    from services import project_runner
    project_runner.start(project_id)

    audit_service.log_action(
        "approve_project",
        user_id=user.id,
        target_kind="project",
        target_id=project_id,
        request=request,
    )
    return _project_to_dict(updated)


@router.post("/{project_id}/scenes/{seq}")
def patch_scene(
    project_id: str,
    seq: int,
    req: PatchSceneRequest,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Patch a scene in Manual mode (before clip generation starts)."""
    p = _get_project_or_404(project_id, user.id)
    if p.mode != "manual":
        raise HTTPException(status_code=403, detail="Scene patching is only allowed in Manual mode")

    scenes = p.scenes or []
    matching = [s for s in scenes if s.seq == seq]
    if not matching:
        raise HTTPException(status_code=404, detail=f"Scene {seq} not found")

    scene = matching[0]
    if scene.status not in _SCENE_EDITABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot edit scene {seq} in status '{scene.status}'",
        )

    fields: dict[str, Any] = {}
    if req.visual_brief is not None:
        fields["visual_brief"] = req.visual_brief
    if req.motion_brief is not None:
        fields["motion_brief"] = req.motion_brief
    if req.on_screen_text is not None:
        fields["on_screen_text"] = req.on_screen_text
    if req.provider is not None:
        fields["provider"] = req.provider
    if req.duration_seconds is not None:
        from services.planner import VALID_DURATIONS
        provider = req.provider or scene.provider
        if req.duration_seconds not in VALID_DURATIONS.get(provider, ()):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid duration {req.duration_seconds}s for provider '{provider}'",
            )
        fields["duration_seconds"] = req.duration_seconds
    if req.source_image_hint is not None:
        fields["source_image_hint"] = req.source_image_hint
        fields["user_locked"] = True

    if not fields:
        return _project_to_dict(p)

    mongo_store.project_update_scene(project_id, seq, fields)
    updated = mongo_store.project_find(project_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return _project_to_dict(updated)


@router.post("/{project_id}/scenes/{seq}/regenerate", status_code=status.HTTP_202_ACCEPTED)
def regenerate_scene(
    project_id: str,
    seq: int,
    stage: Literal["keyframe", "clip"] = Query("keyframe"),
    request: Request = None,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Rerun keyframe or clip generation for a single scene."""
    p = _get_project_or_404(project_id, user.id)
    scenes = p.scenes or []
    matching = [s for s in scenes if s.seq == seq]
    if not matching:
        raise HTTPException(status_code=404, detail=f"Scene {seq} not found")

    scene = matching[0]

    if stage == "keyframe":
        # Reset keyframe + downstream
        mongo_store.project_update_scene(
            project_id,
            seq,
            {
                "status": "pending",
                "keyframe_asset_id": None,
                "clip_job_id": None,
                "clip_asset_id": None,
                "keyframe_attempts": 0,
                "clip_attempts": 0,
                "error": None,
            },
        )
    elif stage == "clip":
        if scene.keyframe_asset_id is None and not (
            scene.role == "intro" and scene.provider == "veo"
        ):
            raise HTTPException(
                status_code=409,
                detail="Cannot regenerate clip without a keyframe (run keyframe stage first)",
            )
        mongo_store.project_update_scene(
            project_id,
            seq,
            {
                "status": "keyframe_done",
                "clip_job_id": None,
                "clip_asset_id": None,
                "clip_attempts": 0,
                "error": None,
            },
        )

    from services import project_runner
    project_runner.regen_scene(project_id, seq, stage=stage)

    updated = mongo_store.project_find(project_id)
    return _project_to_dict(updated)


@router.post("/{project_id}/approve-keyframes", status_code=status.HTTP_202_ACCEPTED)
def approve_keyframes(
    project_id: str,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Manual-mode gate: approve keyframes and start clip generation."""
    p = _get_project_or_404(project_id, user.id)
    if p.status != "keyframes_done":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot approve keyframes from status '{p.status}'",
        )

    from services import project_runner
    project_runner.continue_from_clips(project_id)

    audit_service.log_action(
        "approve_keyframes",
        user_id=user.id,
        target_kind="project",
        target_id=project_id,
        request=request,
    )

    updated = mongo_store.project_find(project_id)
    return _project_to_dict(updated)


@router.post("/{project_id}/stitch", status_code=status.HTTP_202_ACCEPTED)
def restitch_project(
    project_id: str,
    req: StitchRequest = StitchRequest(),
    request: Request = None,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Re-run stitcher with current scene clips."""
    p = _get_project_or_404(project_id, user.id)

    scenes = p.scenes or []
    ready = [s for s in scenes if s.status in ("ready",) and s.clip_asset_id]
    skipped = [s for s in scenes if s.status == "skipped"]
    active_scenes = [s for s in scenes if s.status not in ("skipped",)]

    if len(ready) < len(active_scenes):
        raise HTTPException(
            status_code=409,
            detail="Not all active scenes are ready for stitching",
        )

    mongo_store.project_patch(project_id, {"status": "stitching"})

    from services import project_runner
    project_runner.restitch(project_id)

    updated = mongo_store.project_find(project_id)
    return _project_to_dict(updated)


@router.post("/{project_id}/scenes/{seq}/skip", status_code=status.HTTP_200_OK)
def skip_scene(
    project_id: str,
    seq: int,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    """Skip a failed scene so stitching can proceed without it."""
    p = _get_project_or_404(project_id, user.id)
    scenes = p.scenes or []
    matching = [s for s in scenes if s.seq == seq]
    if not matching:
        raise HTTPException(status_code=404, detail=f"Scene {seq} not found")

    from services import project_runner
    project_runner.skip_scene(project_id, seq)

    updated = mongo_store.project_find(project_id)
    return _project_to_dict(updated)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_project(
    project_id: str,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> Response:
    """Delete project and all associated assets."""
    p = _get_project_or_404(project_id, user.id)

    # Delete all scene assets
    for scene in p.scenes or []:
        if scene.keyframe_asset_id:
            storage_service.delete_asset(scene.keyframe_asset_id, user_id=user.id)
        if scene.clip_asset_id:
            storage_service.delete_asset(scene.clip_asset_id, user_id=user.id)

    # Delete final stitched video
    if p.final_asset_id:
        storage_service.delete_asset(p.final_asset_id, user_id=user.id)

    mongo_store.project_delete(project_id)

    audit_service.log_action(
        "delete_project",
        user_id=user.id,
        target_kind="project",
        target_id=project_id,
        request=request,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
