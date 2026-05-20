"""Video prompt coaching: rewrite vague or VO-heavy prompts into motion-first descriptions."""
from __future__ import annotations

import json
import logging
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Optional

from google import genai
from google.genai import types

import config

# Gemini inline image limit for coach (bytes); larger files are skipped with a note.
_MAX_COACH_IMAGE_BYTES = 4 * 1024 * 1024

log = logging.getLogger("snapgen.prompt_refinement")

VideoProvider = Literal["veo", "runpod_wan_i2v"]
VideoMode = Literal["text", "image"]


@dataclass
class VideoPromptRefinement:
    refined_prompt: str
    issues: list[str]
    score: int = 0
    voiceover_note: Optional[str] = None
    suggested_negative_prompt: Optional[str] = None


@dataclass
class ImagePromptEvaluation:
    refined_prompt: str
    issues: list[str]
    score: int = 0


def _coerce_score(value: Any) -> int:
    """0–100 for gating; missing or invalid → 0 (fail closed)."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, min(100, value))
    if isinstance(value, float) and not isinstance(value, bool):
        return max(0, min(100, int(round(value))))
    if isinstance(value, str):
        s = value.strip()
        if s.isdigit():
            return max(0, min(100, int(s)))
        try:
            return max(0, min(100, int(round(float(s)))))
        except ValueError:
            return 0
    return 0


_SYSTEM = """You are a video generation prompt coach for SnapGen.

You may receive a reference image (first part) plus settings and a draft prompt. When an image is provided, you MUST look at it and judge whether the draft describes plausible motion *from that frame* (not an unrelated scene). Penalize heavy mismatch (e.g. prompt describes a beach but the frame is a dense charity poster).

Your job is to analyze the draft and return a single JSON object (no markdown fences, no prose outside JSON) with exactly these keys:
- "score" (integer 0–100): Suitability for video generation given provider, mode, duration_seconds, aspect_ratio, and optional output resolution. Rubric: (1) Visible motion / camera / lighting / on-screen change — not VO/marketing copy alone. (2) Image-to-video: motion relative to the reference still; penalize static-poster + VO-only expectations. (3) Text-to-video: concrete evolving scene. (4) **Duration fit**: the described beats must be realistic for duration_seconds (e.g. many scene changes or long narrative arcs in 4–5s score lower; a few clear beats matching the clip length score higher). (5) **Aspect ratio**: brief composition sanity for landscape vs portrait. (6) Penalize tiny legible text, price grids, or brand dumps the model cannot render. Use the full range; weak marketing/VO dumps often below 40; strong motion-first prompts 75+.
- "refined_prompt" (string): A concise prompt optimized for the chosen model. Focus on visible motion, camera, lighting, pacing, and what changes on screen within duration_seconds. Do not paste pricing tables or long marketing copy into the video prompt.
- "issues" (array of strings): Short problems (include duration fit, image–prompt mismatch, or settings mismatch when relevant).
- "voiceover_note" (string or null): If the user wants narration, remind that VO is separate from pixel motion unless they attach audio; otherwise null.
- "suggested_negative_prompt" (string or null): Only for runpod_wan_i2v — optional negative prompt for artifacts. For veo, always null.

Rules:
- You MUST always output a valid integer "score" between 0 and 100.
- Keep "refined_prompt" under 800 characters when possible.
- For image-to-video (i2v), describe motion *relative to the supplied still frame* (ken burns, parallax, subtle environmental motion, light flicker, depth). Do not assume new scenes or characters not in the frame.
- For text-to-video, describe a coherent scene and how it evolves over time.
- Be direct and practical; no moralizing."""


def _strip_json_fences(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```\s*$", "", s)
    return s.strip()


def _parse_refinement_json(raw: str, fallback_prompt: str) -> VideoPromptRefinement:
    try:
        data: Any = json.loads(_strip_json_fences(raw))
    except json.JSONDecodeError as e:
        log.warning("prompt_refinement JSON parse failed: %s", e)
        return VideoPromptRefinement(
            refined_prompt=fallback_prompt.strip()[:2000],
            issues=["The coach returned invalid JSON; try again or edit the prompt manually."],
            score=0,
            voiceover_note=None,
            suggested_negative_prompt=None,
        )
    if not isinstance(data, dict):
        return VideoPromptRefinement(
            refined_prompt=fallback_prompt.strip()[:2000],
            issues=["Unexpected response shape from the coach."],
            score=0,
        )
    refined = data.get("refined_prompt")
    if not isinstance(refined, str) or not refined.strip():
        refined = fallback_prompt.strip()
    issues_raw = data.get("issues")
    issues: list[str] = []
    if isinstance(issues_raw, list):
        issues = [str(x) for x in issues_raw if str(x).strip()]
    elif isinstance(issues_raw, str) and issues_raw.strip():
        issues = [issues_raw.strip()]
    vn = data.get("voiceover_note")
    voiceover_note = vn.strip() if isinstance(vn, str) and vn.strip() else None
    sn = data.get("suggested_negative_prompt")
    suggested_negative = sn.strip() if isinstance(sn, str) and sn.strip() else None
    score = _coerce_score(data.get("score"))
    return VideoPromptRefinement(
        refined_prompt=refined.strip()[:4000],
        issues=issues,
        score=score,
        voiceover_note=voiceover_note,
        suggested_negative_prompt=suggested_negative,
    )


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


def _user_parts_for_coach(
    *,
    cleaned: str,
    video_provider: VideoProvider,
    mode: VideoMode,
    duration_seconds: int,
    aspect_ratio: str,
    has_audio_url: bool,
    runpod_video_size: Optional[str],
    image_path: Optional[Path],
) -> list[types.Part]:
    extra_lines: list[str] = []
    if video_provider == "runpod_wan_i2v" and runpod_video_size:
        extra_lines.append(f"- runpod_output_resolution: {runpod_video_size}")
    extra = ("\n" + "\n".join(extra_lines)) if extra_lines else ""

    ctx = (
        f"Context for coaching:\n"
        f"- video_provider: {video_provider}\n"
        f"- mode: {mode} (image means image-to-video with a reference still; text means text-to-video)\n"
        f"- duration_seconds: {duration_seconds}\n"
        f"- aspect_ratio: {aspect_ratio}\n"
        f"- user_will_attach_audio_url: {has_audio_url}"
        f"{extra}\n\n"
        f"User draft prompt:\n{cleaned}\n"
    )

    parts: list[types.Part] = []
    if image_path is not None:
        try:
            if image_path.is_file():
                sz = image_path.stat().st_size
                if sz > _MAX_COACH_IMAGE_BYTES:
                    log.warning(
                        "prompt_refinement image too large for coach (%s bytes), skipping inline",
                        sz,
                    )
                else:
                    mime = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"
                    data = image_path.read_bytes()
                    parts.append(types.Part.from_bytes(data=data, mime_type=mime))
                    ctx = (
                        "The first attachment is the user's selected reference frame "
                        "for image-to-video (when mode is image) or optional context.\n\n" + ctx
                    )
        except OSError as e:
            log.warning("prompt_refinement could not read image %s: %s", image_path, e)

    parts.append(types.Part.from_text(text=ctx))
    return parts


def refine_video_prompt(
    prompt: str,
    *,
    video_provider: VideoProvider,
    mode: VideoMode,
    duration_seconds: int,
    aspect_ratio: str,
    has_audio_url: bool = False,
    runpod_video_size: Optional[str] = None,
    image_path: Optional[Path] = None,
) -> VideoPromptRefinement:
    """Call Gemini to refine and score a video prompt. Raises RuntimeError on API failure."""
    cleaned = prompt.strip()
    if not cleaned:
        raise ValueError("prompt is empty")
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(
        http_options={"api_version": "v1beta"},
        api_key=config.GEMINI_API_KEY,
    )

    user_parts = _user_parts_for_coach(
        cleaned=cleaned,
        video_provider=video_provider,
        mode=mode,
        duration_seconds=duration_seconds,
        aspect_ratio=aspect_ratio,
        has_audio_url=has_audio_url,
        runpod_video_size=runpod_video_size,
        image_path=image_path,
    )

    base_cfg = dict(
        system_instruction=_SYSTEM,
        temperature=0.35,
    )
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
            contents=[
                types.Content(
                    role="user",
                    parts=user_parts,
                )
            ],
            config=cfg,
        )
    except Exception as e:
        if getattr(cfg, "response_mime_type", None) == "application/json":
            log.warning("prompt_refinement retry without JSON mime: %s", e)
            cfg_plain = types.GenerateContentConfig(**base_cfg)
            try:
                response = client.models.generate_content(
                    model=config.PROMPT_REFINEMENT_MODEL,
                    contents=[
                        types.Content(
                            role="user",
                            parts=user_parts,
                        )
                    ],
                    config=cfg_plain,
                )
            except Exception as e2:
                log.exception("prompt_refinement API call failed")
                raise RuntimeError(f"Prompt refinement failed: {e2}") from e2
        else:
            log.exception("prompt_refinement API call failed")
            raise RuntimeError(f"Prompt refinement failed: {e}") from e

    raw = _response_text(response)
    if not raw:
        log.warning("prompt_refinement empty response")
        return VideoPromptRefinement(
            refined_prompt=cleaned[:2000],
            issues=["The coach returned an empty response; try again."],
            score=0,
        )

    result = _parse_refinement_json(raw, cleaned)
    if video_provider == "veo":
        result = VideoPromptRefinement(
            refined_prompt=result.refined_prompt,
            issues=result.issues,
            score=result.score,
            voiceover_note=result.voiceover_note,
            suggested_negative_prompt=None,
        )
    return result


_IMAGE_EVAL_SYSTEM = """You evaluate text prompts for AI image generation (Gemini / Imagen-style).

Return a single JSON object (no markdown fences, no prose outside JSON) with exactly these keys:
- "score" (integer 0–100): Clarity, visual specificity, composition hints, and feasibility for a single still image. Penalize vague marketing copy, illegible tiny text demands, or contradictory instructions.
- "refined_prompt" (string): A concise prompt optimized for image generation (under 1200 characters).
- "issues" (array of strings): Short problems with the draft if any.

You MUST always output valid JSON with integer "score" between 0 and 100."""


def _parse_image_eval_json(raw: str, fallback_prompt: str) -> ImagePromptEvaluation:
    try:
        data: Any = json.loads(_strip_json_fences(raw))
    except json.JSONDecodeError as e:
        log.warning("image prompt eval JSON parse failed: %s", e)
        return ImagePromptEvaluation(
            refined_prompt=fallback_prompt.strip()[:2000],
            issues=["The evaluator returned invalid JSON."],
            score=0,
        )
    if not isinstance(data, dict):
        return ImagePromptEvaluation(
            refined_prompt=fallback_prompt.strip()[:2000],
            issues=["Unexpected response shape from the evaluator."],
            score=0,
        )
    refined = data.get("refined_prompt")
    if not isinstance(refined, str) or not refined.strip():
        refined = fallback_prompt.strip()
    issues_raw = data.get("issues")
    issues: list[str] = []
    if isinstance(issues_raw, list):
        issues = [str(x) for x in issues_raw if str(x).strip()]
    elif isinstance(issues_raw, str) and issues_raw.strip():
        issues = [issues_raw.strip()]
    score = _coerce_score(data.get("score"))
    return ImagePromptEvaluation(
        refined_prompt=refined.strip()[:4000],
        issues=issues,
        score=score,
    )


def evaluate_image_prompt(prompt: str, *, aspect_ratio: str) -> ImagePromptEvaluation:
    """Gemini JSON evaluation for image jobs (stored for admin dashboard)."""
    cleaned = prompt.strip()
    if not cleaned:
        return ImagePromptEvaluation(refined_prompt="", issues=["empty prompt"], score=0)
    if not config.GEMINI_API_KEY:
        return ImagePromptEvaluation(
            refined_prompt=cleaned,
            issues=["GEMINI_API_KEY not set; evaluation skipped."],
            score=0,
        )
    client = genai.Client(
        http_options={"api_version": "v1beta"},
        api_key=config.GEMINI_API_KEY,
    )
    ctx = (
        f"Context:\n- aspect_ratio: {aspect_ratio}\n\n"
        f"User prompt for a single generated image:\n{cleaned}\n"
    )
    parts = [types.Part.from_text(text=ctx)]
    base_cfg = dict(
        system_instruction=_IMAGE_EVAL_SYSTEM,
        temperature=0.35,
    )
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
        log.warning("image prompt eval API failed: %s", e)
        return ImagePromptEvaluation(
            refined_prompt=cleaned[:2000],
            issues=[f"Evaluation API error: {e!s}"],
            score=0,
        )
    raw = _response_text(response)
    if not raw:
        return ImagePromptEvaluation(
            refined_prompt=cleaned[:2000],
            issues=["Empty evaluator response."],
            score=0,
        )
    return _parse_image_eval_json(raw, cleaned)
