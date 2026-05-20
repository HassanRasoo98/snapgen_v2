"""Image generation service. Wraps Gemini 3 Pro Image preview model.

Refactored from the reference image_gen.py script: the model call is the same,
but instead of writing files directly the function returns the raw bytes plus
mime type so the caller can decide how to persist them.
"""
from __future__ import annotations

import logging
import mimetypes
from dataclasses import dataclass
from typing import Optional

from google import genai
from google.genai import types

import config
from services import costing

log = logging.getLogger("snapgen.image_gen")


@dataclass
class GeneratedImage:
    data: bytes
    mime_type: str
    extension: str  # includes leading dot, e.g. ".png"
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost: Optional[float] = None
    currency: str = config.PRICE_CURRENCY
    pricing_version: str = config.PRICING_VERSION


VALID_ASPECT_RATIOS = ("16:9", "9:16", "1:1", "4:3", "3:4")


def _build_prompt(prompt: str, aspect_ratio: str) -> str:
    """Append `--ar <ratio>` to the prompt (matches the reference script style)."""
    cleaned = prompt.strip()
    if "--ar" in cleaned:
        return cleaned
    return f"{cleaned} --ar {aspect_ratio}"


def generate_image(prompt: str, aspect_ratio: str = "16:9") -> GeneratedImage:
    """Generate a still image. Raises RuntimeError if the API returns no image."""
    if aspect_ratio not in VALID_ASPECT_RATIOS:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    full_prompt = _build_prompt(prompt, aspect_ratio)

    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=full_prompt)],
        )
    ]
    cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"])

    image_bytes: Optional[bytes] = None
    image_mime: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None

    for chunk in client.models.generate_content_stream(
        model=config.IMAGE_MODEL,
        contents=contents,
        config=cfg,
    ):
        usage = getattr(chunk, "usage_metadata", None)
        if usage is not None:
            input_tokens = getattr(usage, "prompt_token_count", input_tokens)
            output_tokens = getattr(usage, "candidates_token_count", output_tokens)
            total_tokens = getattr(usage, "total_token_count", total_tokens)
        if chunk.parts is None:
            continue
        part = chunk.parts[0]
        if part.inline_data and part.inline_data.data:
            image_bytes = part.inline_data.data
            image_mime = part.inline_data.mime_type
            break
        if getattr(chunk, "text", None):
            log.info("image_gen text chunk: %s", chunk.text)

    if image_bytes is None or image_mime is None:
        raise RuntimeError("Image generation returned no image data")

    extension = mimetypes.guess_extension(image_mime) or ".png"
    usage_cost = costing.image_cost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )
    return GeneratedImage(
        data=image_bytes,
        mime_type=image_mime,
        extension=extension,
        input_tokens=usage_cost.input_tokens,
        output_tokens=usage_cost.output_tokens,
        total_tokens=usage_cost.total_tokens,
        estimated_cost=usage_cost.estimated_cost,
        currency=usage_cost.currency,
        pricing_version=usage_cost.pricing_version,
    )
