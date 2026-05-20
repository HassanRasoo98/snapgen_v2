"""Usage/cost helpers for generation calls."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import config


@dataclass
class UsageCost:
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost: Optional[float] = None
    currency: str = config.PRICE_CURRENCY
    pricing_version: str = config.PRICING_VERSION

    def to_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost": self.estimated_cost,
            "currency": self.currency,
            "pricing_version": self.pricing_version,
        }


def _normalize_totals(input_tokens: Optional[int], output_tokens: Optional[int], total_tokens: Optional[int]) -> Optional[int]:
    if total_tokens is not None:
        return total_tokens
    if input_tokens is None and output_tokens is None:
        return None
    return (input_tokens or 0) + (output_tokens or 0)


def image_cost(input_tokens: Optional[int], output_tokens: Optional[int], total_tokens: Optional[int]) -> UsageCost:
    total = _normalize_totals(input_tokens, output_tokens, total_tokens)
    token_cost = None
    if (
        (input_tokens is not None or output_tokens is not None)
        and (config.IMAGE_INPUT_COST_PER_1M_TOKENS or config.IMAGE_OUTPUT_COST_PER_1M_TOKENS)
    ):
        token_cost = (
            ((input_tokens or 0) / 1_000_000.0) * config.IMAGE_INPUT_COST_PER_1M_TOKENS
            + ((output_tokens or 0) / 1_000_000.0) * config.IMAGE_OUTPUT_COST_PER_1M_TOKENS
        )

    per_image_price = (
        config.IMAGE_COST_PER_IMAGE_4K
        if config.IMAGE_DEFAULT_RESOLUTION_TIER.upper() == "4K"
        else config.IMAGE_COST_PER_IMAGE_1K_2K
    )
    per_image_cost = per_image_price if per_image_price > 0 else None

    mode = config.IMAGE_COST_MODE.lower()
    if mode == "token":
        cost = token_cost
    elif mode == "per_image":
        cost = per_image_cost
    else:
        # auto: prefer token cost when usage metadata exists, otherwise use per-image.
        cost = token_cost if token_cost is not None else per_image_cost

    return UsageCost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total,
        estimated_cost=round(cost, 6) if cost is not None else None,
    )


# RunPod WAN 2.6 i2v — fixed USD per completed request (by output size + duration).
_RUNPOD_WAN_I2V_USD: dict[str, dict[int, float]] = {
    "720p": {5: 0.50, 10: 1.00, 15: 1.50},
    "1080p": {5: 0.75, 10: 1.50, 15: 2.25},
}


def runpod_wan_i2v_video_cost(*, size: str, duration_seconds: int) -> UsageCost:
    """Estimated cost for one WAN i2v RunPod job (no token usage)."""
    tier = _RUNPOD_WAN_I2V_USD.get(size)
    if tier is None:
        raise ValueError(f"Unsupported RunPod WAN video size for pricing: {size!r}")
    amount = tier.get(duration_seconds)
    if amount is None:
        raise ValueError(
            f"No RunPod WAN price for size={size!r} duration={duration_seconds}s "
            f"(expected one of {sorted(tier.keys())})"
        )
    return UsageCost(
        input_tokens=None,
        output_tokens=None,
        total_tokens=None,
        estimated_cost=round(amount, 4),
        currency=config.PRICE_CURRENCY,
        pricing_version="runpod-wan-i2v-fixed",
    )


_PLANNER_FLAT_COST = 0.01  # Gemini planner tokens are ~<$0.01; surface as flat add-on


def project_estimate(scenes: list[dict]) -> UsageCost:
    """Estimate total cost for a multi-scene project before generation starts."""
    total = 0.0
    for s in scenes:
        provider = s.get("provider", "veo")
        duration = int(s.get("duration_seconds", 4))
        role = s.get("role", "content")
        source_hint = s.get("source_image_hint", "generate")

        if provider == "veo":
            c = video_cost(
                duration_seconds=duration,
                input_tokens=None,
                output_tokens=None,
                total_tokens=None,
            )
        else:
            size = s.get("runpod_video_size", "720p")
            try:
                c = runpod_wan_i2v_video_cost(size=size, duration_seconds=duration)
            except ValueError:
                c = UsageCost(estimated_cost=None)

        total += c.estimated_cost or 0.0

        # Keyframe cost: skip for Veo intro (text-to-video) and use_uploaded scenes
        is_veo_intro = role == "intro" and provider == "veo"
        is_uploaded = source_hint.startswith("use_uploaded")
        if not is_veo_intro and not is_uploaded:
            img = image_cost(input_tokens=None, output_tokens=None, total_tokens=None)
            total += img.estimated_cost or 0.0

    total += _PLANNER_FLAT_COST
    return UsageCost(
        estimated_cost=round(total, 4),
        currency=config.PRICE_CURRENCY,
        pricing_version=config.PRICING_VERSION,
    )


def video_cost(
    *,
    duration_seconds: int,
    input_tokens: Optional[int],
    output_tokens: Optional[int],
    total_tokens: Optional[int],
) -> UsageCost:
    total = _normalize_totals(input_tokens, output_tokens, total_tokens)
    token_cost = (
        ((input_tokens or 0) / 1_000_000.0) * config.VIDEO_INPUT_COST_PER_1M_TOKENS
        + ((output_tokens or 0) / 1_000_000.0) * config.VIDEO_OUTPUT_COST_PER_1M_TOKENS
    )
    duration_cost = duration_seconds * config.VIDEO_COST_PER_SECOND
    cost = token_cost + duration_cost + config.VIDEO_COST_PER_VIDEO
    # If no pricing configured at all, expose null instead of 0.0.
    has_pricing = any(
        (
            config.VIDEO_INPUT_COST_PER_1M_TOKENS,
            config.VIDEO_OUTPUT_COST_PER_1M_TOKENS,
            config.VIDEO_COST_PER_SECOND,
            config.VIDEO_COST_PER_VIDEO,
        )
    )
    return UsageCost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total,
        estimated_cost=round(cost, 6) if has_pricing else None,
    )
