"""Multi-scene project pipeline runner.

Orchestrates four stages per project:
  1. Keyframes  — parallel image generation (ThreadPoolExecutor, max 4)
  2. Clips      — bounded video generation (ThreadPoolExecutor, max 2)
  3. Stitch     — ffmpeg concat into final asset

Per-scene retry budgets: keyframe_attempts and clip_attempts up to MAX_ATTEMPTS (2).
State is persisted to MongoDB after every transition; in-process dict is NOT maintained
(the runner re-reads from Mongo as needed so restarts are safe after the initial kick-off).
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import config
import mongo_store
from models import Project, Scene
from services import image_gen, storage as storage_service
from services import costing, stitcher

log = logging.getLogger("snapgen.project_runner")

MAX_ATTEMPTS = 2
KEYFRAME_WORKERS = 4
CLIP_WORKERS = 2

_BACKOFF_BASE = 5   # seconds; exponential: attempt 2 waits ~10s


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ─── Per-scene helpers ────────────────────────────────────────────────────────


def _set_status(project_id: str, status: str) -> None:
    mongo_store.project_patch(project_id, {"status": status})
    log.info("project %s -> %s", project_id, status)


def _set_scene(project_id: str, seq: int, fields: dict[str, Any]) -> None:
    mongo_store.project_update_scene(project_id, seq, fields)


def _set_scene_error(project_id: str, seq: int, error: str) -> None:
    _set_scene(project_id, seq, {"status": "failed", "error": error})
    log.warning("project %s scene %s failed: %s", project_id, seq, error)


def _build_keyframe_prompt(project: Project, scene: Scene) -> str:
    text_note = (
        f" Reserve clear negative space for on-screen text: \"{scene.on_screen_text}\"."
        if scene.on_screen_text else ""
    )
    return f"{scene.visual_brief}{text_note}. Style: {project.style_anchor}."


def _get_keyframe_path(scene: Scene) -> Optional[Path]:
    if not scene.keyframe_asset_id:
        return None
    asset = mongo_store.asset_get(scene.keyframe_asset_id)
    if asset is None:
        return None
    path = storage_service.asset_path(asset)
    return path if path.exists() else None


# ─── Stage 2: Keyframes ───────────────────────────────────────────────────────


def _run_one_keyframe(project_id: str, seq: int) -> bool:
    """Generate (or adopt) one scene's keyframe. Returns True on success."""
    p = mongo_store.project_find(project_id)
    if p is None:
        return False
    scenes = p.scenes or []
    matching = [s for s in scenes if s.seq == seq]
    if not matching:
        return False
    scene = matching[0]

    # Veo text-to-video intro: skip keyframe
    if scene.role == "intro" and scene.provider == "veo":
        _set_scene(project_id, seq, {"status": "keyframe_done", "keyframe_asset_id": None})
        log.info("project %s scene %s: veo intro, skipping keyframe", project_id, seq)
        return True

    # Adopt uploaded reference
    if scene.source_image_hint.startswith("use_uploaded:"):
        asset_id = scene.source_image_hint[len("use_uploaded:"):]
        asset = mongo_store.asset_get(asset_id)
        if asset and asset.user_id == p.user_id and asset.kind == "image":
            _set_scene(
                project_id, seq,
                {"status": "keyframe_done", "keyframe_asset_id": asset_id},
            )
            log.info("project %s scene %s: adopted uploaded asset %s", project_id, seq, asset_id)
            return True
        else:
            log.warning(
                "project %s scene %s: use_uploaded asset %r invalid, falling back to generate",
                project_id, seq, asset_id,
            )

    # Generate keyframe via image_gen
    for attempt in range(1, MAX_ATTEMPTS + 1):
        _set_scene(
            project_id, seq,
            {"status": "keyframe_running", "keyframe_attempts": attempt, "error": None},
        )
        try:
            prompt = _build_keyframe_prompt(p, scene)
            result = image_gen.generate_image(prompt=prompt, aspect_ratio=p.aspect_ratio)
            u = mongo_store.user_find_by_id(p.user_id)
            if u is None:
                raise RuntimeError("user not found")
            asset = storage_service.save_bytes(
                user_id=p.user_id,
                kind="image",
                source="generated",
                data=result.data,
                extension=result.extension,
                mime_type=result.mime_type,
                prompt=prompt,
                model=config.IMAGE_MODEL,
                settings={"project_id": project_id, "scene_seq": seq},
                user=u,
            )
            _set_scene(
                project_id, seq,
                {"status": "keyframe_done", "keyframe_asset_id": asset.id, "error": None},
            )
            log.info("project %s scene %s: keyframe asset %s", project_id, seq, asset.id)
            return True
        except Exception as e:
            log.warning(
                "project %s scene %s: keyframe attempt %s failed: %s",
                project_id, seq, attempt, e,
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(_BACKOFF_BASE * attempt)
            else:
                _set_scene_error(project_id, seq, str(e))
                return False
    return False


def _run_keyframes(project_id: str) -> bool:
    """Run keyframe stage for all scenes. Returns True if all succeeded."""
    p = mongo_store.project_find(project_id)
    if p is None:
        return False

    _set_status(project_id, "keyframes")
    seqs = [s.seq for s in (p.scenes or [])]

    with ThreadPoolExecutor(max_workers=KEYFRAME_WORKERS) as pool:
        futures = {pool.submit(_run_one_keyframe, project_id, seq): seq for seq in seqs}
        results = {}
        for fut in as_completed(futures):
            seq = futures[fut]
            try:
                results[seq] = fut.result()
            except Exception as e:
                log.exception("keyframe future raised for scene %s", seq)
                results[seq] = False

    all_ok = all(results.values())
    _set_status(project_id, "keyframes_done")
    log.info("project %s: keyframes done, all_ok=%s", project_id, all_ok)
    return all_ok


# ─── Stage 3: Clips ───────────────────────────────────────────────────────────


def _run_one_clip(project_id: str, seq: int) -> bool:
    """Generate one scene's video clip. Returns True on success."""
    from services import jobs as jobs_service
    from models import User

    p = mongo_store.project_find(project_id)
    if p is None:
        return False
    scenes = p.scenes or []
    matching = [s for s in scenes if s.seq == seq]
    if not matching:
        return False
    scene = matching[0]

    # Build video prompt from motion_brief + style_anchor
    video_prompt = (
        f"{scene.motion_brief}. Style: {p.style_anchor}."
        if scene.motion_brief
        else f"{scene.visual_brief}. Style: {p.style_anchor}."
    )

    # Resolve keyframe image path
    image_path: Optional[Path] = None
    image_asset_id: Optional[str] = None
    if scene.keyframe_asset_id:
        image_path = _get_keyframe_path(scene)
        image_asset_id = scene.keyframe_asset_id

    provider = scene.provider

    u = mongo_store.user_find_by_id(p.user_id)
    if u is None:
        _set_scene_error(project_id, seq, "user not found")
        return False

    for attempt in range(1, MAX_ATTEMPTS + 1):
        _set_scene(
            project_id, seq,
            {"status": "clip_running", "clip_attempts": attempt, "error": None},
        )
        try:
            # Use jobs.start_video_job but wait for completion inside the thread
            # by polling the snapgen collection (not the in-process dict).
            job = jobs_service.start_video_job(
                u,
                prompt=video_prompt,
                duration=scene.duration_seconds,
                aspect_ratio=p.aspect_ratio,
                image_path=image_path,
                image_asset_id=image_asset_id,
                video_provider=provider,
                runpod_video_size="720p",
                project_id=project_id,
                scene_seq=seq,
            )

            _set_scene(project_id, seq, {"clip_job_id": job.id})

            # Poll the persisted snapgen doc until done/failed
            poll_interval = 15
            max_wait = 20 * 60  # 20 minutes
            waited = 0
            while waited < max_wait:
                time.sleep(poll_interval)
                waited += poll_interval
                doc = mongo_store.snapgen_find(job.id)
                if doc is None:
                    continue
                job_status = doc.get("status", "pending")
                if job_status == "done":
                    asset_id = doc.get("asset_id")
                    _set_scene(
                        project_id, seq,
                        {"status": "ready", "clip_asset_id": asset_id, "error": None},
                    )
                    log.info(
                        "project %s scene %s: clip done, asset %s",
                        project_id, seq, asset_id,
                    )
                    return True
                elif job_status == "failed":
                    raise RuntimeError(doc.get("error") or "clip job failed")

            raise RuntimeError("clip job timed out")

        except Exception as e:
            log.warning(
                "project %s scene %s: clip attempt %s failed: %s",
                project_id, seq, attempt, e,
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(_BACKOFF_BASE * attempt)
            else:
                _set_scene_error(project_id, seq, str(e))
                return False
    return False


def _run_clips(project_id: str) -> bool:
    """Run clip stage for all non-skipped, non-failed scenes. Returns True if all succeeded."""
    p = mongo_store.project_find(project_id)
    if p is None:
        return False

    _set_status(project_id, "clips")
    # Only run clips for scenes that have a keyframe or are veo intro
    active_seqs = [
        s.seq
        for s in (p.scenes or [])
        if s.status not in ("failed", "skipped")
    ]

    with ThreadPoolExecutor(max_workers=CLIP_WORKERS) as pool:
        futures = {pool.submit(_run_one_clip, project_id, seq): seq for seq in active_seqs}
        results = {}
        for fut in as_completed(futures):
            seq = futures[fut]
            try:
                results[seq] = fut.result()
            except Exception as e:
                log.exception("clip future raised for scene %s", seq)
                results[seq] = False

    all_ok = all(results.values())
    _set_status(project_id, "clips_done")
    log.info("project %s: clips done, all_ok=%s", project_id, all_ok)
    return all_ok


# ─── Stage 4: Stitch ─────────────────────────────────────────────────────────


def _run_stitch(project_id: str) -> bool:
    """Stitch all ready scene clips into the final asset. Returns True on success."""
    p = mongo_store.project_find(project_id)
    if p is None:
        return False

    _set_status(project_id, "stitching")

    scenes_sorted = sorted(
        [s for s in (p.scenes or []) if s.status in ("ready", "skipped")],
        key=lambda s: s.seq,
    )
    ready_scenes = [s for s in scenes_sorted if s.status == "ready" and s.clip_asset_id]

    if not ready_scenes:
        log.error("project %s: no ready scenes to stitch", project_id)
        mongo_store.project_patch(project_id, {"status": "failed"})
        return False

    scene_paths: list[Path] = []
    for scene in ready_scenes:
        asset = mongo_store.asset_get(scene.clip_asset_id)
        if asset is None:
            log.error("project %s: clip asset %s not found", project_id, scene.clip_asset_id)
            mongo_store.project_patch(project_id, {"status": "failed"})
            return False
        path = storage_service.asset_path(asset)
        if not path.exists():
            log.error("project %s: clip file missing %s", project_id, path)
            mongo_store.project_patch(project_id, {"status": "failed"})
            return False
        scene_paths.append(path)

    out_tmp = config.STORAGE_DIR / "tmp" / f"stitch_{project_id}_{uuid.uuid4().hex}.mp4"
    out_tmp.parent.mkdir(parents=True, exist_ok=True)

    try:
        stitcher.stitch(scene_paths, out_tmp, transition="cut")
    except Exception as e:
        log.exception("project %s: stitch failed", project_id)
        mongo_store.project_patch(project_id, {"status": "failed"})
        return False

    try:
        u = mongo_store.user_find_by_id(p.user_id)
        if u is None:
            raise RuntimeError("user not found")
        asset = storage_service.adopt_existing_file(
            user_id=p.user_id,
            kind="video",
            source="generated",
            existing_path=out_tmp,
            mime_type="video/mp4",
            prompt=p.prompt,
            model="snapgen-stitched",
            settings={
                "project_id": project_id,
                "scene_count": len(ready_scenes),
            },
            user=u,
        )
    except Exception as e:
        log.exception("project %s: failed to adopt stitched file", project_id)
        mongo_store.project_patch(project_id, {"status": "failed"})
        return False

    mongo_store.project_patch(
        project_id,
        {
            "status": "done",
            "final_asset_id": asset.id,
            "finished_at": _now(),
        },
    )
    log.info("project %s: done, final_asset %s", project_id, asset.id)
    return True


# ─── Main orchestrator ────────────────────────────────────────────────────────


def _run_project(project_id: str) -> None:
    """Full pipeline: Keyframes → (gate) → Clips → (gate) → Stitch."""
    p = mongo_store.project_find(project_id)
    if p is None:
        log.error("project_runner: project %s not found", project_id)
        return

    mode = p.mode
    log.info("project_runner: starting project %s (mode=%s)", project_id, mode)

    try:
        # Stage 2: Keyframes
        _run_keyframes(project_id)

        # Reload and check for Manual gate
        p = mongo_store.project_find(project_id)
        if p is None:
            return

        if mode == "manual":
            log.info("project %s: Manual mode, paused after keyframes", project_id)
            return  # Frontend must call /approve or similar to continue

        # Check for scene failures
        failed = [s for s in (p.scenes or []) if s.status == "failed"]
        if failed and mode == "auto":
            log.info(
                "project %s: %s scene(s) failed keyframes, surfacing recovery",
                project_id, len(failed),
            )
            # Mark project as keyframes_done so UI can show recovery prompt
            # but don't abort — continue to clip stage for non-failed scenes
            pass

        # Stage 3: Clips
        _run_clips(project_id)

        # Reload
        p = mongo_store.project_find(project_id)
        if p is None:
            return

        if mode == "manual":
            log.info("project %s: Manual mode, paused after clips", project_id)
            return

        failed_clips = [s for s in (p.scenes or []) if s.status == "failed"]
        if failed_clips:
            log.warning(
                "project %s: %s scene(s) failed clips — skipping stitch",
                project_id, len(failed_clips),
            )
            mongo_store.project_patch(project_id, {"status": "clips_done"})
            return

        # Stage 4: Stitch
        _run_stitch(project_id)

    except Exception:
        log.exception("project_runner: unhandled error for project %s", project_id)
        mongo_store.project_patch(project_id, {"status": "failed"})


def _run_manual_clips(project_id: str) -> None:
    """Continue from clips stage (called when manual mode approves keyframes)."""
    _run_clips(project_id)
    p = mongo_store.project_find(project_id)
    if p is None:
        return
    failed = [s for s in (p.scenes or []) if s.status == "failed"]
    if failed:
        log.warning("project %s: %s clips failed", project_id, len(failed))
        return
    _run_stitch(project_id)


# ─── Public API ───────────────────────────────────────────────────────────────


def start(project_id: str) -> None:
    """Start the full pipeline in a daemon thread."""
    t = threading.Thread(
        target=_run_project,
        args=(project_id,),
        daemon=True,
        name=f"project-{project_id[:8]}",
    )
    t.start()
    log.info("project_runner: started thread for project %s", project_id)


def continue_from_clips(project_id: str) -> None:
    """Continue a Manual-mode project from the clips stage."""
    t = threading.Thread(
        target=_run_manual_clips,
        args=(project_id,),
        daemon=True,
        name=f"project-clips-{project_id[:8]}",
    )
    t.start()


def regen_scene(project_id: str, seq: int, stage: str = "keyframe") -> None:
    """Regenerate a single scene's keyframe or clip in a daemon thread."""
    def _work():
        if stage == "keyframe":
            ok = _run_one_keyframe(project_id, seq)
            if ok:
                # If project is in auto mode, continue to clip
                p = mongo_store.project_find(project_id)
                if p and p.mode == "auto":
                    _run_one_clip(project_id, seq)
        elif stage == "clip":
            _run_one_clip(project_id, seq)

    t = threading.Thread(
        target=_work,
        daemon=True,
        name=f"project-regen-{project_id[:8]}-{seq}",
    )
    t.start()


def restitch(project_id: str) -> None:
    """Re-run the stitch stage in a daemon thread."""
    t = threading.Thread(
        target=_run_stitch,
        args=(project_id,),
        daemon=True,
        name=f"project-stitch-{project_id[:8]}",
    )
    t.start()


def skip_scene(project_id: str, seq: int) -> None:
    """Mark a scene as skipped so the runner can proceed past it."""
    mongo_store.project_update_scene(
        project_id, seq, {"status": "skipped", "error": None}
    )
    log.info("project %s: scene %s skipped by user", project_id, seq)
