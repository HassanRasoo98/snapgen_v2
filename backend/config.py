"""Runtime configuration loaded from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")

# RunPod serverless (WAN 2.6 image-to-video). Optional; required only when using that provider.
RUNPOD_API_KEY: str = os.environ.get("RUNPOD_API_KEY", "").strip()
RUNPOD_WAN_I2V_ENDPOINT_ID: str = os.environ.get(
    "RUNPOD_WAN_I2V_ENDPOINT_ID", "wan-2-6-i2v"
).strip()
RUNPOD_WAN_VIDEO_MODEL: str = "wan-2-6-i2v"
RUNPOD_MAX_SOURCE_IMAGE_BYTES: int = _int_env(
    "RUNPOD_MAX_SOURCE_IMAGE_BYTES", 12 * 1024 * 1024
)

DEFAULT_STORAGE_BYTES = 5 * 1024 * 1024 * 1024
MAX_STORAGE_BYTES: int = _int_env("MAX_STORAGE_BYTES", DEFAULT_STORAGE_BYTES)

STORAGE_DIR: Path = Path(os.environ.get("STORAGE_DIR", "./storage")).resolve()

IMAGES_DIR: Path = STORAGE_DIR / "images"
VIDEOS_DIR: Path = STORAGE_DIR / "videos"
UPLOADS_DIR: Path = STORAGE_DIR / "uploads"

MONGODB_URI: str = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DB_NAME: str = os.environ.get("MONGODB_DB_NAME", "snapgen_app").strip()
MONGODB_SNAPGEN_COLLECTION: str = "snapgen"
MONGODB_USERS_COLLECTION: str = "users"
MONGODB_AUTH_SESSIONS_COLLECTION: str = "auth_sessions"
MONGODB_ASSETS_COLLECTION: str = "assets"
MONGODB_AUDIT_LOGS_COLLECTION: str = "audit_logs"
MONGODB_PROJECTS_COLLECTION: str = "projects"

# Image prompt evaluation (stored on job for admin dashboard). 0 = always pass unless Gemini fails.
IMAGE_PROMPT_MIN_SCORE: int = max(0, min(100, _int_env("IMAGE_PROMPT_MIN_SCORE", 0)))

IMAGE_MODEL = "gemini-3-pro-image-preview"
# Text-only coach for video prompts (Gemini); override via PROMPT_REFINEMENT_MODEL.
PROMPT_REFINEMENT_MODEL: str = os.environ.get(
    "PROMPT_REFINEMENT_MODEL", "gemini-2.0-flash"
).strip()
# Video prompt quality gate: when true, Gemini scores the draft before /generate/video
# starts a job and rejects scores below VIDEO_PROMPT_MIN_SCORE. Default off: all scores allowed.
VIDEO_PROMPT_QUALITY_GATE: bool = _bool_env("VIDEO_PROMPT_QUALITY_GATE", False)
VIDEO_PROMPT_MIN_SCORE: int = max(0, min(100, _int_env("VIDEO_PROMPT_MIN_SCORE", 50)))
VIDEO_MODEL = "veo-3.1-generate-preview"
VIDEO_RESOLUTION = "720p"

# Pricing config: defaults to 0 so users can choose their own rates.
IMAGE_INPUT_COST_PER_1M_TOKENS = _float_env("IMAGE_INPUT_COST_PER_1M_TOKENS", 0.0)
IMAGE_OUTPUT_COST_PER_1M_TOKENS = _float_env("IMAGE_OUTPUT_COST_PER_1M_TOKENS", 0.0)
IMAGE_COST_PER_IMAGE_1K_2K = _float_env("IMAGE_COST_PER_IMAGE_1K_2K", 0.0)
IMAGE_COST_PER_IMAGE_4K = _float_env("IMAGE_COST_PER_IMAGE_4K", 0.0)
IMAGE_COST_MODE = os.environ.get("IMAGE_COST_MODE", "auto")
IMAGE_DEFAULT_RESOLUTION_TIER = os.environ.get("IMAGE_DEFAULT_RESOLUTION_TIER", "1K_2K")
VIDEO_INPUT_COST_PER_1M_TOKENS = _float_env("VIDEO_INPUT_COST_PER_1M_TOKENS", 0.0)
VIDEO_OUTPUT_COST_PER_1M_TOKENS = _float_env("VIDEO_OUTPUT_COST_PER_1M_TOKENS", 0.0)
VIDEO_COST_PER_SECOND = _float_env("VIDEO_COST_PER_SECOND", 0.0)
VIDEO_COST_PER_VIDEO = _float_env("VIDEO_COST_PER_VIDEO", 0.0)
PRICE_CURRENCY = os.environ.get("PRICE_CURRENCY", "USD")
PRICING_VERSION = os.environ.get("PRICING_VERSION", "default")

SOFT_WARN_PERCENT = 80
HARD_WARN_PERCENT = 95

# Auth / multi-user
ADMIN_EMAIL: str = os.environ.get("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "")
PER_USER_STORAGE_BYTES: int = _int_env("PER_USER_STORAGE_BYTES", DEFAULT_STORAGE_BYTES)
SESSION_TTL_DAYS: int = _int_env("SESSION_TTL_DAYS", 30)
SECURE_COOKIES: bool = os.environ.get("SECURE_COOKIES", "false").lower() in ("1", "true", "yes")
SESSION_SECRET: str = os.environ.get("SESSION_SECRET", "")
COOKIE_NAME: str = "snapgen_session"

USERS_DIR: Path = STORAGE_DIR / "users"


def ensure_dirs() -> None:
    """Create storage directories if missing. Safe to call repeatedly."""
    for d in (STORAGE_DIR, IMAGES_DIR, VIDEOS_DIR, UPLOADS_DIR, USERS_DIR):
        d.mkdir(parents=True, exist_ok=True)
