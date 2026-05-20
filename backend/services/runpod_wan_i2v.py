"""RunPod serverless WAN 2.6 image-to-video (i2v) integration."""
from __future__ import annotations

import base64
import json
import logging
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import config
from services import costing
from services.video_gen import GeneratedVideo, image_file_as_data_url

log = logging.getLogger("snapgen.runpod_wan_i2v")

RUNPOD_API_BASE = "https://api.runpod.ai/v2"
VALID_DURATIONS = (5, 10, 15)
VALID_SIZES = ("720p", "1080p")
_POLL_INTERVAL_SECONDS = 5
_MAX_POLL_SECONDS = 20 * 60


def _headers() -> dict[str, str]:
    if not config.RUNPOD_API_KEY:
        raise RuntimeError("RUNPOD_API_KEY is not set")
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.RUNPOD_API_KEY}",
    }


def _request_json(method: str, url: str, body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    data: Optional[bytes] = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=_headers(), method=method)
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"RunPod HTTP {e.code}: {err_body or e.reason}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"RunPod request failed: {e.reason}") from e
    try:
        parsed: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"RunPod returned non-JSON: {raw[:500]!r}") from e
    return parsed


def _video_payload_to_bytes(value: str) -> bytes:
    s = value.strip()
    if s.startswith("data:"):
        try:
            comma = s.index(",")
        except ValueError as e:
            raise RuntimeError("Invalid data URL for video (missing comma)") from e
        b64 = s[comma + 1 :].strip()
        return base64.b64decode(b64, validate=False)
    vreq = urllib.request.Request(s, headers={"User-Agent": "snapgen/1.0"})
    host = urlparse(s).netloc.lower()
    if host.endswith("runpod.ai") and config.RUNPOD_API_KEY:
        vreq.add_header("Authorization", f"Bearer {config.RUNPOD_API_KEY}")
    try:
        with urllib.request.urlopen(vreq, timeout=600) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Failed to download video: HTTP {e.code} {err}") from e


def _extract_video_bytes(output: Any) -> bytes:
    if output is None:
        raise RuntimeError("RunPod completed without output")
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except json.JSONDecodeError:
            return _video_payload_to_bytes(output)
    if isinstance(output, list):
        if not output:
            raise RuntimeError("RunPod output is an empty list")
        return _extract_video_bytes(output[0])
    if not isinstance(output, dict):
        raise RuntimeError(f"Unexpected RunPod output type: {type(output).__name__}")

    for key in ("video", "output_video", "video_url", "url", "result"):
        val = output.get(key)
        if isinstance(val, str) and val.strip():
            return _video_payload_to_bytes(val)

    nested = output.get("output")
    if isinstance(nested, dict):
        return _extract_video_bytes(nested)

    raise RuntimeError(f"RunPod output has no recognizable video field: {output!r}")


def generate_video_wan_i2v(
    prompt: str,
    *,
    image_path: Path,
    duration: int = 15,
    output_path: Optional[Path] = None,
    negative_prompt: str = "",
    audio: Optional[str] = None,
    size: str = "720p",
    shot_type: str = "single",
    seed: int = -1,
    enable_prompt_expansion: bool = False,
    enable_safety_checker: bool = True,
) -> GeneratedVideo:
    """Submit a WAN i2v job to RunPod, poll until complete, save MP4 locally."""
    if duration not in VALID_DURATIONS:
        raise ValueError(f"Unsupported RunPod WAN duration: {duration}")
    if size not in VALID_SIZES:
        raise ValueError(f"Unsupported RunPod WAN size: {size} (use {VALID_SIZES})")
    if not image_path.is_file():
        raise FileNotFoundError(f"Image not found: {image_path}")
    sz = image_path.stat().st_size
    if sz > config.RUNPOD_MAX_SOURCE_IMAGE_BYTES:
        raise ValueError(
            f"Source image too large for RunPod ({sz} bytes); "
            f"max {config.RUNPOD_MAX_SOURCE_IMAGE_BYTES} bytes (RUNPOD_MAX_SOURCE_IMAGE_BYTES)"
        )

    image_data_url = image_file_as_data_url(image_path)
    endpoint = config.RUNPOD_WAN_I2V_ENDPOINT_ID
    run_url = f"{RUNPOD_API_BASE}/{endpoint}/run"
    inp: dict[str, Any] = {
        "prompt": prompt,
        "image": image_data_url,
        "negative_prompt": negative_prompt or "",
        "size": size,
        "duration": duration,
        "shot_type": shot_type,
        "seed": seed,
        "enable_prompt_expansion": enable_prompt_expansion,
        "enable_safety_checker": enable_safety_checker,
    }
    if audio and audio.strip():
        inp["audio"] = audio.strip()
    payload = {"input": inp}
    log.info("runpod_wan_i2v submitting job endpoint=%s duration=%s", endpoint, duration)
    start = _request_json("POST", run_url, payload)
    job_id = start.get("id")
    if not job_id:
        raise RuntimeError(f"RunPod /run did not return id: {start!r}")

    status_url = f"{RUNPOD_API_BASE}/{endpoint}/status/{job_id}"
    waited = 0
    while waited < _MAX_POLL_SECONDS:
        st = _request_json("GET", status_url)
        job_status = (st.get("status") or "").upper()
        log.info("runpod_wan_i2v job=%s status=%s elapsed=%ss", job_id, job_status, waited)
        if job_status == "COMPLETED":
            out = st.get("output")
            video_bytes = _extract_video_bytes(out)
            target = output_path or (config.VIDEOS_DIR / f"runpod_{job_id}.mp4")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(video_bytes)
            log.info("runpod_wan_i2v saved %s (%s bytes)", target, len(video_bytes))
            usage_cost = costing.runpod_wan_i2v_video_cost(size=size, duration_seconds=duration)
            return GeneratedVideo(
                path=target,
                mime_type="video/mp4",
                input_tokens=usage_cost.input_tokens,
                output_tokens=usage_cost.output_tokens,
                total_tokens=usage_cost.total_tokens,
                estimated_cost=usage_cost.estimated_cost,
                currency=usage_cost.currency,
                pricing_version=usage_cost.pricing_version,
            )
        if job_status in ("FAILED", "CANCELLED", "TIMED_OUT", "ERROR"):
            err = st.get("error")
            msg = err if isinstance(err, str) else json.dumps(err) if err is not None else job_status
            raise RuntimeError(f"RunPod job {job_status}: {msg}")
        time.sleep(_POLL_INTERVAL_SECONDS)
        waited += _POLL_INTERVAL_SECONDS

    raise RuntimeError("RunPod WAN i2v job timed out waiting for completion")
