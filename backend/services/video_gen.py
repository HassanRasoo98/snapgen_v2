"""Video generation service. Wraps the Veo 3.1 preview model.

Refactored from the reference video_gen.py script. Supports both:
  - text-to-video: image_path is None
  - image-to-video: image_path points to a local file (jpg/png)

The 10-second polling loop runs inside this function; callers should run it
in a background task.
"""
from __future__ import annotations

import base64
import logging
import mimetypes
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types

import config
from services import costing

log = logging.getLogger("snapgen.video_gen")


@dataclass
class GeneratedVideo:
    path: Path
    mime_type: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost: Optional[float] = None
    currency: str = config.PRICE_CURRENCY
    pricing_version: str = config.PRICING_VERSION


VALID_ASPECT_RATIOS = ("16:9", "9:16")
VALID_DURATIONS = (4, 6, 8)
_POLL_INTERVAL_SECONDS = 10
_MAX_POLL_SECONDS = 15 * 60


def _op_field_to_dict(value: object) -> object:
    """Best-effort conversion for SDK objects into loggable data."""
    if value is None:
        return None
    for attr in ("model_dump", "to_dict"):
        fn = getattr(value, attr, None)
        if callable(fn):
            try:
                return fn()
            except Exception:
                pass
    return value


def _summarize_operation_issue(operation: object) -> str:
    error = _op_field_to_dict(getattr(operation, "error", None))
    metadata = _op_field_to_dict(getattr(operation, "metadata", None))
    result = _op_field_to_dict(getattr(operation, "result", None))
    parts: list[str] = []
    if error is not None:
        parts.append(f"error={error!r}")
    if metadata is not None:
        parts.append(f"metadata={metadata!r}")
    if result is not None:
        parts.append(f"result={result!r}")
    if not parts:
        return "operation completed without error metadata or result payload"
    return "; ".join(parts)


def _client() -> genai.Client:
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    return genai.Client(
        http_options={"api_version": "v1beta"},
        api_key=config.GEMINI_API_KEY,
    )


def _read_image_for_api(image_path: Path) -> tuple[str, str]:
    mime = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"
    encoded = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    return encoded, mime


def image_file_as_data_url(image_path: Path) -> str:
    """Encode a local image as a ``data:<mime>;base64,...`` URL for JSON APIs."""
    b64, mime = _read_image_for_api(image_path)
    return f"data:{mime};base64,{b64}"


def generate_video(
    prompt: str,
    duration: int = 8,
    aspect_ratio: str = "16:9",
    image_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> GeneratedVideo:
    """Generate a video. Returns the path to the saved mp4."""
    if duration not in VALID_DURATIONS:
        raise ValueError(f"Unsupported duration: {duration}")
    if aspect_ratio not in VALID_ASPECT_RATIOS:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")

    client = _client()
    video_config = types.GenerateVideosConfig(
        aspect_ratio=aspect_ratio,
        number_of_videos=1,
        duration_seconds=duration,
        resolution=config.VIDEO_RESOLUTION,
    )

    if image_path is not None:
        image_bytes_b64, image_mime = _read_image_for_api(image_path)
        source = types.GenerateVideosSource(
            prompt=prompt,
            image=types.Image(image_bytes=image_bytes_b64, mime_type=image_mime),
        )
    else:
        source = types.GenerateVideosSource(prompt=prompt)

    operation = client.models.generate_videos(
        model=config.VIDEO_MODEL,
        source=source,
        config=video_config,
    )

    waited = 0
    while not operation.done:
        if waited >= _MAX_POLL_SECONDS:
            raise RuntimeError("Video generation timed out")
        log.info("video_gen waiting... elapsed=%ss", waited)
        time.sleep(_POLL_INTERVAL_SECONDS)
        waited += _POLL_INTERVAL_SECONDS
        operation = client.operations.get(operation)

    op_error = getattr(operation, "error", None)
    if op_error is not None:
        detail = _summarize_operation_issue(operation)
        log.error("video_gen operation failed: %s", detail)
        raise RuntimeError(f"Video generation operation failed: {detail}")

    result = operation.result
    generated_videos = getattr(result, "generated_videos", None) if result is not None else None
    if not generated_videos:
        detail = _summarize_operation_issue(operation)
        log.error("video_gen no videos in operation result: %s", detail)
        raise RuntimeError(f"Video generation returned no videos: {detail}")

    usage = getattr(result, "usage_metadata", None)
    input_tokens = getattr(usage, "prompt_token_count", None) if usage is not None else None
    output_tokens = getattr(usage, "candidates_token_count", None) if usage is not None else None
    total_tokens = getattr(usage, "total_token_count", None) if usage is not None else None

    generated = generated_videos[0]
    target = output_path or (config.VIDEOS_DIR / "output.mp4")
    target.parent.mkdir(parents=True, exist_ok=True)

    client.files.download(file=generated.video)
    generated.video.save(str(target))
    log.info("video_gen saved to %s", target)
    usage_cost = costing.video_cost(
        duration_seconds=duration,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )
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
