"""In-process job registry + background runners for generation tasks.

State lives in a thread-safe dict; snapshots persist to MongoDB ``snapgen`` collection.
"""
from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import config
import mongo_store
from models import User
from services import image_gen, prompt_refinement, runpod_wan_i2v, storage, video_gen

log = logging.getLogger("snapgen.jobs")

_lock = threading.Lock()
_jobs: dict[str, "JobState"] = {}


@dataclass
class JobState:
    id: str
    kind: str  # "image" | "video"
    user_id: str
    status: str = "pending"  # pending | running | done | failed
    asset_id: Optional[str] = None
    error: Optional[str] = None
    prompt: Optional[str] = None
    model: Optional[str] = None
    settings: Optional[dict[str, Any]] = None
    evaluation: Optional[dict[str, Any]] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost: Optional[float] = None
    currency: str = config.PRICE_CURRENCY
    pricing_version: str = config.PRICING_VERSION
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: Optional[datetime] = None
    # Optional project linkage (null for standalone single-clip jobs)
    project_id: Optional[str] = None
    scene_seq: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "user_id": self.user_id,
            "status": self.status,
            "asset_id": self.asset_id,
            "error": self.error,
            "prompt": self.prompt,
            "model": self.model,
            "settings": self.settings,
            "evaluation": self.evaluation,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost": self.estimated_cost,
            "currency": self.currency,
            "pricing_version": self.pricing_version,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


def _job_to_snapgen_doc(job: JobState) -> dict[str, Any]:
    st = job.settings or {}
    src = st.get("source_image_asset_id")
    return {
        "_id": job.id,
        "user_id": job.user_id,
        "kind": job.kind,
        "status": job.status,
        "prompt": job.prompt,
        "model": job.model,
        "settings": st,
        "asset_id": job.asset_id,
        "error": job.error,
        "input_tokens": job.input_tokens,
        "output_tokens": job.output_tokens,
        "total_tokens": job.total_tokens,
        "estimated_cost": job.estimated_cost,
        "currency": job.currency,
        "pricing_version": job.pricing_version,
        "evaluation": job.evaluation,
        "source_image_asset_id": src,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "project_id": job.project_id,
        "scene_seq": job.scene_seq,
    }


def _persist_snapgen(job: JobState) -> None:
    try:
        mongo_store.snapgen_upsert_job(_job_to_snapgen_doc(job))
    except Exception as e:
        log.warning("Failed to persist job %s to MongoDB: %s", job.id, e)


def _create_job(kind: str, user_id: str, prompt: str, settings: Optional[dict]) -> JobState:
    job = JobState(
        id=str(uuid.uuid4()),
        kind=kind,
        user_id=user_id,
        prompt=prompt,
        settings=settings or {},
    )
    with _lock:
        _jobs[job.id] = job
    return job


def get_job(job_id: str) -> Optional[JobState]:
    with _lock:
        return _jobs.get(job_id)


def _set(job_id: str, **fields) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return
        for k, v in fields.items():
            setattr(job, k, v)


def _persist_final(job: JobState) -> None:
    _persist_snapgen(job)


def start_image_job(user: User, prompt: str, aspect_ratio: str) -> JobState:
    u = mongo_store.user_find_by_id(user.id)
    if u is None:
        raise ValueError("user not found")
    storage.check_quota(u, storage.estimate_bytes("image"))
    settings = {"aspect_ratio": aspect_ratio}
    job = _create_job("image", user.id, prompt, settings)
    job.model = config.IMAGE_MODEL
    _persist_snapgen(job)
    thread = threading.Thread(
        target=_run_image_job,
        args=(job.id, user.id, prompt, aspect_ratio),
        daemon=True,
    )
    thread.start()
    return job


def _run_image_job(job_id: str, user_id: str, prompt: str, aspect_ratio: str) -> None:
    _set(job_id, status="running")
    try:
        ev = prompt_refinement.evaluate_image_prompt(prompt, aspect_ratio=aspect_ratio)
        eval_dict: dict[str, Any] = {
            "type": "image",
            "score": ev.score,
            "min_score": config.IMAGE_PROMPT_MIN_SCORE,
            "passed": ev.score >= config.IMAGE_PROMPT_MIN_SCORE,
            "issues": ev.issues,
            "refined_prompt": ev.refined_prompt,
        }
        _set(job_id, evaluation=eval_dict)
        job_partial = get_job(job_id)
        if job_partial:
            _persist_snapgen(job_partial)

        result = image_gen.generate_image(prompt=prompt, aspect_ratio=aspect_ratio)
        u = mongo_store.user_find_by_id(user_id)
        if u is None:
            raise RuntimeError("user not found")
        asset = storage.save_bytes(
            user_id=user_id,
            kind="image",
            source="generated",
            data=result.data,
            extension=result.extension,
            mime_type=result.mime_type,
            prompt=prompt,
            model=config.IMAGE_MODEL,
            settings={
                "aspect_ratio": aspect_ratio,
                "usage": {
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "total_tokens": result.total_tokens,
                    "estimated_cost": result.estimated_cost,
                    "currency": result.currency,
                    "pricing_version": result.pricing_version,
                },
            },
            user=u,
        )
        asset_id = asset.id
        usage = {
            "aspect_ratio": aspect_ratio,
            "usage": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_tokens": result.total_tokens,
                "estimated_cost": result.estimated_cost,
                "currency": result.currency,
                "pricing_version": result.pricing_version,
            },
        }
        _set(
            job_id,
            status="done",
            asset_id=asset_id,
            model=config.IMAGE_MODEL,
            settings=usage,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            total_tokens=result.total_tokens,
            estimated_cost=result.estimated_cost,
            currency=result.currency,
            pricing_version=result.pricing_version,
            finished_at=datetime.now(timezone.utc),
        )
        log.info("image job %s -> asset %s", job_id, asset_id)
    except Exception as e:
        log.exception("image job %s failed", job_id)
        _set(
            job_id,
            status="failed",
            error=str(e),
            model=config.IMAGE_MODEL,
            finished_at=datetime.now(timezone.utc),
        )
    finally:
        job = get_job(job_id)
        if job:
            _persist_final(job)


def start_video_job(
    user: User,
    prompt: str,
    duration: int,
    aspect_ratio: str,
    image_path: Optional[Path],
    image_asset_id: Optional[str],
    video_provider: str = "veo",
    runpod_negative_prompt: Optional[str] = None,
    runpod_audio_url: Optional[str] = None,
    runpod_video_size: str = "720p",
    evaluation: Optional[dict[str, Any]] = None,
    project_id: Optional[str] = None,
    scene_seq: Optional[int] = None,
) -> JobState:
    u = mongo_store.user_find_by_id(user.id)
    if u is None:
        raise ValueError("user not found")
    storage.check_quota(u, storage.estimate_bytes("video"))
    model_id = (
        config.RUNPOD_WAN_VIDEO_MODEL
        if video_provider == "runpod_wan_i2v"
        else config.VIDEO_MODEL
    )
    resolution = (
        runpod_video_size
        if video_provider == "runpod_wan_i2v"
        else config.VIDEO_RESOLUTION
    )
    settings: dict[str, object] = {
        "duration_seconds": duration,
        "aspect_ratio": aspect_ratio,
        "resolution": resolution,
        "mode": "image" if image_asset_id else "text",
        "source_image_asset_id": image_asset_id,
        "video_provider": video_provider,
    }
    if video_provider == "runpod_wan_i2v":
        settings["runpod_video_size"] = runpod_video_size
        if runpod_negative_prompt:
            settings["negative_prompt"] = runpod_negative_prompt
        if runpod_audio_url:
            settings["audio"] = runpod_audio_url
    job = _create_job("video", user.id, prompt, settings)
    job.model = model_id
    job.evaluation = evaluation
    job.project_id = project_id
    job.scene_seq = scene_seq
    _persist_snapgen(job)
    thread = threading.Thread(
        target=_run_video_job,
        args=(
            job.id,
            user.id,
            prompt,
            duration,
            aspect_ratio,
            image_path,
            image_asset_id,
            video_provider,
            runpod_negative_prompt,
            runpod_audio_url,
            runpod_video_size,
        ),
        daemon=True,
    )
    thread.start()
    return job


def _run_video_job(
    job_id: str,
    user_id: str,
    prompt: str,
    duration: int,
    aspect_ratio: str,
    image_path: Optional[Path],
    image_asset_id: Optional[str],
    video_provider: str,
    runpod_negative_prompt: Optional[str],
    runpod_audio_url: Optional[str],
    runpod_video_size: str,
) -> None:
    model_id = (
        config.RUNPOD_WAN_VIDEO_MODEL
        if video_provider == "runpod_wan_i2v"
        else config.VIDEO_MODEL
    )
    _set(job_id, status="running")
    job_now = get_job(job_id)
    if job_now:
        _persist_snapgen(job_now)
    try:
        tmp_output = config.VIDEOS_DIR / f"_tmp_{job_id}.mp4"
        tmp_output.parent.mkdir(parents=True, exist_ok=True)
        if video_provider == "runpod_wan_i2v":
            if image_path is None:
                raise RuntimeError("RunPod WAN i2v requires image_path")
            result = runpod_wan_i2v.generate_video_wan_i2v(
                prompt,
                image_path=image_path,
                duration=duration,
                output_path=tmp_output,
                negative_prompt=runpod_negative_prompt or "",
                audio=runpod_audio_url,
                size=runpod_video_size,
            )
        else:
            result = video_gen.generate_video(
                prompt=prompt,
                duration=duration,
                aspect_ratio=aspect_ratio,
                image_path=image_path,
                output_path=tmp_output,
            )
        resolution = (
            runpod_video_size
            if video_provider == "runpod_wan_i2v"
            else config.VIDEO_RESOLUTION
        )
        settings = {
            "duration_seconds": duration,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "mode": "image" if image_asset_id else "text",
            "source_image_asset_id": image_asset_id,
            "video_provider": video_provider,
            "usage": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_tokens": result.total_tokens,
                "estimated_cost": result.estimated_cost,
                "currency": result.currency,
                "pricing_version": result.pricing_version,
            },
        }
        if video_provider == "runpod_wan_i2v":
            settings["runpod_video_size"] = runpod_video_size
            if runpod_negative_prompt:
                settings["negative_prompt"] = runpod_negative_prompt
            if runpod_audio_url:
                settings["audio"] = runpod_audio_url
        u = mongo_store.user_find_by_id(user_id)
        if u is None:
            raise RuntimeError("user not found")
        asset = storage.adopt_existing_file(
            user_id=user_id,
            kind="video",
            source="generated",
            existing_path=result.path,
            mime_type=result.mime_type,
            prompt=prompt,
            model=model_id,
            settings=settings,
            user=u,
        )
        asset_id = asset.id
        _set(
            job_id,
            status="done",
            asset_id=asset_id,
            model=model_id,
            settings=settings,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            total_tokens=result.total_tokens,
            estimated_cost=result.estimated_cost,
            currency=result.currency,
            pricing_version=result.pricing_version,
            finished_at=datetime.now(timezone.utc),
        )
        log.info("video job %s -> asset %s", job_id, asset_id)
    except Exception as e:
        log.exception("video job %s failed", job_id)
        _set(
            job_id,
            status="failed",
            error=str(e),
            model=model_id,
            finished_at=datetime.now(timezone.utc),
        )
    finally:
        job = get_job(job_id)
        if job:
            _persist_final(job)
