"""Multi-scene marketing video planner.

Takes a user brief (text + optional infographic/reference images) and calls Gemini
to produce a validated shot list (list of Scene dicts) plus a style anchor.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from google import genai
from google.genai import types

import config

log = logging.getLogger("snapgen.planner")

VALID_PROVIDERS = {"veo", "runpod_wan_i2v"}
VALID_DURATIONS: dict[str, tuple[int, ...]] = {
    "veo": (4, 6, 8),
    "runpod_wan_i2v": (5, 10, 15),
}
MIN_SCENES = 2
MAX_SCENES = 10
MAX_TOTAL_SECONDS = 60
MIN_TOTAL_SECONDS = 8

_MAX_IMAGE_BYTES = 4 * 1024 * 1024


@dataclass
class PlannerResult:
    style_anchor: str
    extracted: Optional[dict[str, Any]]
    scenes: list[dict[str, Any]]


_SYSTEM = """You are a marketing video director assistant for SnapGen. Given a user brief
(and optional infographic/reference images), you produce a multi-scene shot list for a
video ad. You MUST output ONLY a single valid JSON object — no markdown fences, no prose.

The JSON schema is:
{
  "style_anchor": "short phrase capturing brand palette + tone for all keyframe prompts",
  "extracted": null | {
    "claims": ["list", "of", "short", "facts"],
    "numbers": [{"label": "Users", "value": "10M+"}],
    "brand_colors": ["#hex1", "#hex2"],
    "wordmark_description": "text or null"
  },
  "scenes": [
    {
      "seq": 1,
      "role": "intro",
      "provider": "veo",
      "duration_seconds": 4,
      "visual_brief": "what the camera sees",
      "motion_brief": "how it moves / changes",
      "on_screen_text": "Title text or null",
      "source_image_hint": "generate"
    }
  ]
}

Rules:
- First scene MUST have role="intro".
- Last scene MAY have role="outro" (optional).
- All other scenes have role="content".
- sum(scene.duration_seconds) MUST equal target_duration_seconds exactly.
- scene.duration_seconds must be from the valid set for scene.provider:
    veo: 4, 6, or 8 seconds
    runpod_wan_i2v: 5, 10, or 15 seconds
- Number of scenes: between 2 and 10 inclusive.
- source_image_hint is either "generate" or "use_uploaded:<asset_id>".
- style_anchor is a short phrase (≤120 chars) capturing visual style: palette, lighting, tone.
- If an infographic is present: extract claims, numbers, brand_colors, wordmark_description
  into "extracted". Distribute claims/numbers across scene on_screen_text fields.
- If no infographic: set extracted=null.
- Keep visual_brief and motion_brief concrete and cinematic (≤200 chars each).
- Do not include markdown, comments, or any text outside the JSON object.
"""


def _response_text(response: object) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text
    candidates = getattr(response, "candidates", None) or []
    parts_out: list[str] = []
    for c in candidates:
        content = getattr(c, "content", None)
        parts = getattr(content, "parts", None) if content is not None else None
        if not parts:
            continue
        for p in parts:
            t = getattr(p, "text", None)
            if t:
                parts_out.append(t)
    return "".join(parts_out).strip()


def _strip_json_fences(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```\s*$", "", s)
    return s.strip()


def _load_image_part(path: Path) -> Optional[types.Part]:
    try:
        if not path.is_file():
            return None
        sz = path.stat().st_size
        if sz > _MAX_IMAGE_BYTES:
            log.warning("planner: image %s too large (%s bytes), skipping", path, sz)
            return None
        mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
        data = path.read_bytes()
        return types.Part.from_bytes(data=data, mime_type=mime)
    except OSError as e:
        log.warning("planner: could not read image %s: %s", path, e)
        return None


def _validate_and_repair(
    data: dict[str, Any],
    *,
    target_duration_seconds: int,
    preferred_provider: str,
    known_asset_ids: set[str],
) -> dict[str, Any]:
    """Validate planner JSON; attempt minor repairs; raise ValueError on unrecoverable issues."""
    scenes = data.get("scenes")
    if not isinstance(scenes, list):
        raise ValueError("planner returned no 'scenes' list")
    if not (MIN_SCENES <= len(scenes) <= MAX_SCENES):
        raise ValueError(
            f"planner returned {len(scenes)} scenes; expected {MIN_SCENES}–{MAX_SCENES}"
        )

    # Validate each scene
    for i, s in enumerate(scenes):
        provider = s.get("provider", preferred_provider)
        if provider not in VALID_PROVIDERS:
            log.warning("planner: scene %s invalid provider %r, using preferred", i + 1, provider)
            provider = preferred_provider
            s["provider"] = provider
        valid_durs = VALID_DURATIONS[provider]
        dur = s.get("duration_seconds")
        if dur not in valid_durs:
            # snap to nearest valid duration
            nearest = min(valid_durs, key=lambda d: abs(d - (dur or 0)))
            log.warning(
                "planner: scene %s duration %s invalid for %s, snapping to %s",
                i + 1, dur, provider, nearest,
            )
            s["duration_seconds"] = nearest

        # Validate source_image_hint
        hint = s.get("source_image_hint", "generate")
        if hint != "generate" and not hint.startswith("use_uploaded:"):
            s["source_image_hint"] = "generate"
        elif hint.startswith("use_uploaded:"):
            aid = hint[len("use_uploaded:"):]
            if aid not in known_asset_ids:
                log.warning("planner: scene %s references unknown asset %r, resetting", i + 1, aid)
                s["source_image_hint"] = "generate"

        # Ensure seq
        s["seq"] = i + 1
        # Ensure role
        if s.get("role") not in ("intro", "content", "outro"):
            s["role"] = "intro" if i == 0 else "content"

    # Enforce first-scene intro rule
    if scenes[0].get("role") != "intro":
        scenes[0]["role"] = "intro"

    # Enforce total duration
    total = sum(int(s.get("duration_seconds", 0)) for s in scenes)
    if total != target_duration_seconds:
        diff = target_duration_seconds - total
        last = scenes[-1]
        provider = last.get("provider", preferred_provider)
        valid_durs = VALID_DURATIONS[provider]
        new_dur = last.get("duration_seconds", 0) + diff
        if new_dur in valid_durs:
            last["duration_seconds"] = new_dur
            log.info("planner: adjusted last scene duration to %ss to match target", new_dur)
        else:
            raise ValueError(
                f"planner scene durations sum to {total}s, target is {target_duration_seconds}s; "
                f"cannot auto-repair (adjustment to {new_dur}s not valid for provider {provider})"
            )

    data["scenes"] = scenes
    return data


def plan(
    *,
    prompt: str,
    target_duration_seconds: int,
    aspect_ratio: str,
    preferred_provider: str,
    mode: str,
    infographic_path: Optional[Path] = None,
    reference_paths: Optional[list[Path]] = None,
    known_asset_ids: Optional[set[str]] = None,
) -> PlannerResult:
    """Call Gemini to produce a validated multi-scene shot list.

    Raises ValueError on validation failure, RuntimeError on API failure.
    """
    if not (MIN_TOTAL_SECONDS <= target_duration_seconds <= MAX_TOTAL_SECONDS):
        raise ValueError(
            f"target_duration_seconds must be {MIN_TOTAL_SECONDS}–{MAX_TOTAL_SECONDS}"
        )
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(
        http_options={"api_version": "v1beta"},
        api_key=config.GEMINI_API_KEY,
    )

    parts: list[types.Part] = []
    has_infographic = False

    if infographic_path:
        part = _load_image_part(infographic_path)
        if part:
            parts.append(part)
            has_infographic = True

    ref_paths = reference_paths or []
    for rp in ref_paths:
        part = _load_image_part(rp)
        if part:
            parts.append(part)

    ctx_lines = [
        "User brief for a multi-scene marketing video:",
        f"- prompt: {prompt.strip()}",
        f"- target_duration_seconds: {target_duration_seconds}",
        f"- aspect_ratio: {aspect_ratio}",
        f"- preferred_provider: {preferred_provider} (veo durations: 4/6/8s; runpod_wan_i2v durations: 5/10/15s)",
        f"- mode: {mode}",
    ]
    if has_infographic:
        ctx_lines.append(
            "- infographic: attached as first image — extract claims, numbers, brand_colors, wordmark_description"
        )
    else:
        ctx_lines.append("- infographic: none (set extracted=null)")
    if ref_paths:
        ctx_lines.append(
            f"- {len(ref_paths)} reference image(s) attached for visual context"
        )
    ctx_lines.append(
        "\nProduce the JSON shot list according to the schema. "
        "Duration MUST sum to exactly target_duration_seconds."
    )
    parts.append(types.Part.from_text(text="\n".join(ctx_lines)))

    base_cfg: dict[str, Any] = {
        "system_instruction": _SYSTEM,
        "temperature": 0.4,
    }
    try:
        cfg = types.GenerateContentConfig(
            **base_cfg,
            response_mime_type="application/json",
        )
    except TypeError:
        cfg = types.GenerateContentConfig(**base_cfg)

    try:
        response = client.models.generate_content(
            model=config.PROMPT_REFINEMENT_MODEL,
            contents=[types.Content(role="user", parts=parts)],
            config=cfg,
        )
    except Exception as e:
        if getattr(cfg, "response_mime_type", None) == "application/json":
            log.warning("planner retry without JSON mime: %s", e)
            cfg_plain = types.GenerateContentConfig(**base_cfg)
            try:
                response = client.models.generate_content(
                    model=config.PROMPT_REFINEMENT_MODEL,
                    contents=[types.Content(role="user", parts=parts)],
                    config=cfg_plain,
                )
            except Exception as e2:
                log.exception("planner API call failed")
                raise RuntimeError(f"Planner API call failed: {e2}") from e2
        else:
            log.exception("planner API call failed")
            raise RuntimeError(f"Planner API call failed: {e}") from e

    raw = _response_text(response)
    if not raw:
        raise RuntimeError("Planner returned empty response")

    try:
        data: Any = json.loads(_strip_json_fences(raw))
    except json.JSONDecodeError as e:
        log.warning("planner JSON parse failed: %s | raw=%s", e, raw[:500])
        raise ValueError(f"Planner returned invalid JSON: {e}") from e

    if not isinstance(data, dict):
        raise ValueError("Planner response is not a JSON object")

    validated = _validate_and_repair(
        data,
        target_duration_seconds=target_duration_seconds,
        preferred_provider=preferred_provider,
        known_asset_ids=known_asset_ids or set(),
    )

    style_anchor = str(validated.get("style_anchor") or "").strip()
    if not style_anchor:
        style_anchor = "clean modern marketing, soft lighting, professional product photography"

    return PlannerResult(
        style_anchor=style_anchor,
        extracted=validated.get("extracted"),
        scenes=validated["scenes"],
    )
