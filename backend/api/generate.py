"""Generation API: image + video. Returns a job id; clients poll /api/jobs/{id}."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

import config
import mongo_store
from models import User
from services import audit as audit_service
from services import auth as auth_service
from services import jobs, prompt_refinement, runpod_wan_i2v, storage, video_gen

router = APIRouter()


class GenerateImageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    aspect_ratio: Literal["16:9", "9:16", "1:1", "4:3", "3:4"] = "16:9"


class GenerateVideoRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    duration: int = 8
    mode: Literal["text", "image"] = "text"
    image_asset_id: Optional[str] = None
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    video_provider: Literal["veo", "runpod_wan_i2v"] = "veo"
    negative_prompt: Optional[str] = Field(default=None, max_length=4000)
    audio: Optional[str] = Field(default=None, max_length=2048)
    runpod_video_size: Literal["720p", "1080p"] = "720p"


class RefineVideoPromptRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    duration: int = 8
    mode: Literal["text", "image"] = "text"
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    video_provider: Literal["veo", "runpod_wan_i2v"] = "veo"
    has_audio_url: bool = False
    image_asset_id: Optional[str] = None
    runpod_video_size: Optional[Literal["720p", "1080p"]] = None


class RefineVideoPromptResponse(BaseModel):
    refined_prompt: str
    issues: list[str]
    score: int = Field(ge=0, le=100)
    min_score: int = Field(ge=0, le=100)
    passed: bool
    voiceover_note: Optional[str] = None
    suggested_negative_prompt: Optional[str] = None


def _coach_image_path(user: User, image_asset_id: Optional[str]) -> Optional[Path]:
    """Resolve a user-owned image file for multimodal prompt coaching, or None."""
    if not (image_asset_id or "").strip():
        return None
    aid = image_asset_id.strip()
    asset = mongo_store.asset_get(aid)
    if asset is None or asset.kind != "image" or asset.user_id != user.id:
        raise HTTPException(status_code=400, detail="Image asset not found for coaching")
    path = storage.asset_path(asset)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Image asset file is missing on disk")
    return path


def _quota_error(e: storage.QuotaExceeded) -> HTTPException:
    msg = (
        "Storage full (global limit). Delete content or raise MAX_STORAGE_BYTES."
        if e.scope == "global"
        else "Storage full for your account. Delete content or ask an admin to raise your quota."
    )
    return HTTPException(
        status_code=413,
        detail={
            "message": msg,
            "used_bytes": e.used,
            "limit_bytes": e.limit,
            "attempted_bytes": e.attempted,
            "scope": e.scope,
        },
    )


@router.post("/generate/image", status_code=status.HTTP_202_ACCEPTED)
def generate_image_endpoint(
    req: GenerateImageRequest,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    from services import image_gen

    if req.aspect_ratio not in image_gen.VALID_ASPECT_RATIOS:
        raise HTTPException(status_code=400, detail="Invalid aspect ratio")
    try:
        job = jobs.start_image_job(user, prompt=req.prompt, aspect_ratio=req.aspect_ratio)
    except storage.QuotaExceeded as e:
        raise _quota_error(e) from e
    audit_service.log_action(
        "generate_image",
        user_id=user.id,
        target_kind="job",
        target_id=job.id,
        metadata={"prompt_len": len(req.prompt), "aspect_ratio": req.aspect_ratio},
        request=request,
    )
    return {"job_id": job.id, "status": job.status, "kind": job.kind}


@router.post("/generate/video", status_code=status.HTTP_202_ACCEPTED)
def generate_video_endpoint(
    req: GenerateVideoRequest,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> dict:
    audio_s = (req.audio or "").strip() or None

    if req.video_provider == "veo":
        if req.duration not in video_gen.VALID_DURATIONS:
            raise HTTPException(status_code=400, detail="Invalid duration for Veo (use 4, 6, or 8)")
    else:
        if req.duration not in runpod_wan_i2v.VALID_DURATIONS:
            raise HTTPException(
                status_code=400,
                detail="Invalid duration for RunPod WAN (use 5, 10, or 15)",
            )
        if not config.RUNPOD_API_KEY:
            raise HTTPException(
                status_code=503,
                detail="RunPod WAN is not configured (set RUNPOD_API_KEY)",
            )
        if req.mode != "image" or not req.image_asset_id:
            raise HTTPException(
                status_code=400,
                detail="RunPod WAN i2v requires mode='image' and a starting image (image_asset_id)",
            )
        if req.runpod_video_size not in runpod_wan_i2v.VALID_SIZES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid runpod_video_size (use {', '.join(runpod_wan_i2v.VALID_SIZES)})",
            )
        if audio_s:
            parsed = urlparse(audio_s)
            if parsed.scheme != "https":
                raise HTTPException(
                    status_code=400,
                    detail="Audio URL must use https://",
                )
            if not parsed.netloc:
                raise HTTPException(status_code=400, detail="Invalid audio URL")
    if req.aspect_ratio not in video_gen.VALID_ASPECT_RATIOS:
        raise HTTPException(status_code=400, detail="Invalid aspect ratio")

    image_path = None
    if req.mode == "image":
        if not req.image_asset_id:
            raise HTTPException(
                status_code=400, detail="image_asset_id is required when mode='image'"
            )
        asset = mongo_store.asset_get(req.image_asset_id)
        if asset is None or asset.kind != "image" or asset.user_id != user.id:
            raise HTTPException(status_code=400, detail="Image asset not found")
        image_path = storage.asset_path(asset)
        if not image_path.exists():
            raise HTTPException(status_code=410, detail="Image asset file is missing on disk")

    neg = (req.negative_prompt or "").strip() or None

    video_eval: Optional[dict[str, Any]] = None
    if config.VIDEO_PROMPT_QUALITY_GATE:
        if not config.GEMINI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Video prompt quality check requires GEMINI_API_KEY",
            )
        try:
            quality = prompt_refinement.refine_video_prompt(
                req.prompt,
                video_provider=req.video_provider,
                mode=req.mode,
                duration_seconds=req.duration,
                aspect_ratio=req.aspect_ratio,
                has_audio_url=bool(audio_s),
                runpod_video_size=req.runpod_video_size
                if req.video_provider == "runpod_wan_i2v"
                else None,
                image_path=image_path,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except RuntimeError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(e),
            ) from e
        if quality.score < config.VIDEO_PROMPT_MIN_SCORE:
            audit_service.log_action(
                "generate_video_prompt_rejected",
                user_id=user.id,
                target_kind="user",
                target_id=user.id,
                metadata={
                    "prompt_len": len(req.prompt),
                    "score": quality.score,
                    "video_provider": req.video_provider,
                    "mode": req.mode,
                },
                request=request,
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": (
                        "Prompt quality score is below the minimum required. "
                        "Use Improve prompt or rewrite with clear motion and on-screen action."
                    ),
                    "score": quality.score,
                    "threshold": config.VIDEO_PROMPT_MIN_SCORE,
                    "issues": quality.issues,
                    "refined_prompt": quality.refined_prompt,
                },
            )
        video_eval = {
            "type": "video",
            "score": quality.score,
            "min_score": config.VIDEO_PROMPT_MIN_SCORE,
            "passed": quality.score >= config.VIDEO_PROMPT_MIN_SCORE,
            "issues": quality.issues,
            "refined_prompt": quality.refined_prompt,
            "voiceover_note": quality.voiceover_note,
            "suggested_negative_prompt": quality.suggested_negative_prompt,
        }
    else:
        video_eval = {
            "skipped": True,
            "reason": "VIDEO_PROMPT_QUALITY_GATE=false",
            "type": "video",
        }

    try:
        job = jobs.start_video_job(
            user,
            prompt=req.prompt,
            duration=req.duration,
            aspect_ratio=req.aspect_ratio,
            image_path=image_path,
            image_asset_id=req.image_asset_id if req.mode == "image" else None,
            video_provider=req.video_provider,
            runpod_negative_prompt=neg if req.video_provider == "runpod_wan_i2v" else None,
            runpod_audio_url=audio_s if req.video_provider == "runpod_wan_i2v" else None,
            runpod_video_size=req.runpod_video_size,
            evaluation=video_eval,
        )
    except storage.QuotaExceeded as e:
        raise _quota_error(e) from e

    audit_service.log_action(
        "generate_video",
        user_id=user.id,
        target_kind="job",
        target_id=job.id,
        metadata={
            "prompt_len": len(req.prompt),
            "duration": req.duration,
            "mode": req.mode,
            "video_provider": req.video_provider,
        },
        request=request,
    )
    return {"job_id": job.id, "status": job.status, "kind": job.kind}


@router.post("/generate/video/refine-prompt", response_model=RefineVideoPromptResponse)
def refine_video_prompt_endpoint(
    req: RefineVideoPromptRequest,
    request: Request,
    user: User = Depends(auth_service.require_user),
) -> RefineVideoPromptResponse:
    if not config.GEMINI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prompt refinement requires GEMINI_API_KEY",
        )
    if req.video_provider == "veo":
        if req.duration not in video_gen.VALID_DURATIONS:
            raise HTTPException(status_code=400, detail="Invalid duration for Veo (use 4, 6, or 8)")
    else:
        if req.duration not in runpod_wan_i2v.VALID_DURATIONS:
            raise HTTPException(
                status_code=400,
                detail="Invalid duration for RunPod WAN (use 5, 10, or 15)",
            )
    if req.aspect_ratio not in video_gen.VALID_ASPECT_RATIOS:
        raise HTTPException(status_code=400, detail="Invalid aspect ratio")

    coach_image: Optional[Path] = None
    if (req.image_asset_id or "").strip():
        coach_image = _coach_image_path(user, req.image_asset_id)
    runpod_sz = (
        (req.runpod_video_size or "720p")
        if req.video_provider == "runpod_wan_i2v"
        else None
    )

    try:
        out = prompt_refinement.refine_video_prompt(
            req.prompt,
            video_provider=req.video_provider,
            mode=req.mode,
            duration_seconds=req.duration,
            aspect_ratio=req.aspect_ratio,
            has_audio_url=req.has_audio_url,
            runpod_video_size=runpod_sz,
            image_path=coach_image,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e

    audit_service.log_action(
        "refine_video_prompt",
        user_id=user.id,
        target_kind="user",
        target_id=user.id,
        metadata={
            "prompt_len": len(req.prompt),
            "video_provider": req.video_provider,
            "mode": req.mode,
            "score": out.score,
            "coach_image": bool(coach_image),
        },
        request=request,
    )
    return RefineVideoPromptResponse(
        refined_prompt=out.refined_prompt,
        issues=out.issues,
        score=out.score,
        min_score=config.VIDEO_PROMPT_MIN_SCORE,
        passed=out.score >= config.VIDEO_PROMPT_MIN_SCORE,
        voiceover_note=out.voiceover_note,
        suggested_negative_prompt=out.suggested_negative_prompt,
    )
