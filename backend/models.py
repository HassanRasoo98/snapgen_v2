"""Domain types (MongoDB-backed; not ORM tables)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(v: Any) -> Optional[datetime]:
    if v is None:
        return None
    if isinstance(v, datetime):
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v
    return None


def _scene_from_doc(d: dict[str, Any]) -> "Scene":
    return Scene(
        seq=int(d["seq"]),
        role=d.get("role", "content"),
        provider=d.get("provider", "veo"),
        duration_seconds=int(d.get("duration_seconds", 4)),
        visual_brief=d.get("visual_brief", ""),
        motion_brief=d.get("motion_brief", ""),
        on_screen_text=d.get("on_screen_text"),
        source_image_hint=d.get("source_image_hint", "generate"),
        keyframe_asset_id=d.get("keyframe_asset_id"),
        clip_job_id=d.get("clip_job_id"),
        clip_asset_id=d.get("clip_asset_id"),
        status=d.get("status", "pending"),
        keyframe_attempts=int(d.get("keyframe_attempts", 0)),
        clip_attempts=int(d.get("clip_attempts", 0)),
        error=d.get("error"),
        user_locked=bool(d.get("user_locked", False)),
    )


@dataclass
class User:
    id: str
    email: str
    password_hash: str
    full_name: str
    role: str = "user"
    status: str = "pending"
    storage_quota_bytes: Optional[int] = None
    created_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    approved_by_id: Optional[str] = None
    last_login_at: Optional[datetime] = None

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> User:
        return cls(
            id=d["_id"],
            email=d["email"],
            password_hash=d["password_hash"],
            full_name=d["full_name"],
            role=d.get("role", "user"),
            status=d.get("status", "pending"),
            storage_quota_bytes=d.get("storage_quota_bytes"),
            created_at=_dt(d.get("created_at")),
            approved_at=_dt(d.get("approved_at")),
            approved_by_id=d.get("approved_by_id"),
            last_login_at=_dt(d.get("last_login_at")),
        )

    def to_insert_doc(self) -> dict[str, Any]:
        now = _now()
        return {
            "_id": self.id,
            "email": self.email,
            "password_hash": self.password_hash,
            "full_name": self.full_name,
            "role": self.role,
            "status": self.status,
            "storage_quota_bytes": self.storage_quota_bytes,
            "created_at": self.created_at or now,
            "approved_at": self.approved_at,
            "approved_by_id": self.approved_by_id,
            "last_login_at": self.last_login_at,
        }


@dataclass
class AuthSession:
    id: str
    user_id: str
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime
    user_agent: Optional[str] = None
    ip: Optional[str] = None

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> AuthSession:
        return cls(
            id=d["_id"],
            user_id=d["user_id"],
            created_at=_dt(d["created_at"]) or _now(),
            expires_at=_dt(d["expires_at"]) or _now(),
            last_seen_at=_dt(d["last_seen_at"]) or _now(),
            user_agent=d.get("user_agent"),
            ip=d.get("ip"),
        )

    def to_insert_doc(self) -> dict[str, Any]:
        return {
            "_id": self.id,
            "user_id": self.user_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "last_seen_at": self.last_seen_at,
            "user_agent": self.user_agent,
            "ip": self.ip,
        }


@dataclass
class AuditLog:
    id: str
    user_id: Optional[str]
    action: str
    target_kind: Optional[str]
    target_id: Optional[str]
    metadata_json: Optional[str]
    ip: Optional[str]
    created_at: datetime

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> AuditLog:
        return cls(
            id=d["_id"],
            user_id=d.get("user_id"),
            action=d["action"],
            target_kind=d.get("target_kind"),
            target_id=d.get("target_id"),
            metadata_json=d.get("metadata_json"),
            ip=d.get("ip"),
            created_at=_dt(d["created_at"]) or _now(),
        )


@dataclass
class Asset:
    id: str
    user_id: Optional[str]
    kind: str
    source: str
    filename: str
    mime_type: str
    size_bytes: int
    prompt: Optional[str] = None
    model: Optional[str] = None
    settings_json: Optional[str] = None
    created_at: Optional[datetime] = None

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> Asset:
        return cls(
            id=d["_id"],
            user_id=d.get("user_id"),
            kind=d["kind"],
            source=d["source"],
            filename=d["filename"],
            mime_type=d["mime_type"],
            size_bytes=int(d["size_bytes"]),
            prompt=d.get("prompt"),
            model=d.get("model"),
            settings_json=d.get("settings_json"),
            created_at=_dt(d.get("created_at")),
        )

    def to_insert_doc(self) -> dict[str, Any]:
        return {
            "_id": self.id,
            "user_id": self.user_id,
            "kind": self.kind,
            "source": self.source,
            "filename": self.filename,
            "mime_type": self.mime_type,
            "size_bytes": self.size_bytes,
            "prompt": self.prompt,
            "model": self.model,
            "settings_json": self.settings_json,
            "created_at": self.created_at or _now(),
        }


@dataclass
class Scene:
    seq: int
    role: str = "content"          # intro | content | outro
    provider: str = "veo"          # veo | runpod_wan_i2v
    duration_seconds: int = 4
    visual_brief: str = ""
    motion_brief: str = ""
    on_screen_text: Optional[str] = None
    source_image_hint: str = "generate"  # "generate" | "use_uploaded:<asset_id>"
    keyframe_asset_id: Optional[str] = None
    clip_job_id: Optional[str] = None
    clip_asset_id: Optional[str] = None
    status: str = "pending"        # pending | keyframe_running | keyframe_done | clip_running | ready | failed | skipped
    keyframe_attempts: int = 0
    clip_attempts: int = 0
    error: Optional[str] = None
    user_locked: bool = False

    def to_doc(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "role": self.role,
            "provider": self.provider,
            "duration_seconds": self.duration_seconds,
            "visual_brief": self.visual_brief,
            "motion_brief": self.motion_brief,
            "on_screen_text": self.on_screen_text,
            "source_image_hint": self.source_image_hint,
            "keyframe_asset_id": self.keyframe_asset_id,
            "clip_job_id": self.clip_job_id,
            "clip_asset_id": self.clip_asset_id,
            "status": self.status,
            "keyframe_attempts": self.keyframe_attempts,
            "clip_attempts": self.clip_attempts,
            "error": self.error,
            "user_locked": self.user_locked,
        }

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> "Scene":
        return _scene_from_doc(d)


@dataclass
class Project:
    id: str
    user_id: str
    status: str = "drafting"  # drafting|planned|approved|keyframes|keyframes_done|clips|clips_done|stitching|done|failed
    mode: str = "auto"         # auto | manual
    prompt: str = ""
    target_duration_seconds: int = 30
    aspect_ratio: str = "16:9"
    preferred_provider: str = "veo"
    style_anchor: str = ""
    infographic_asset_id: Optional[str] = None
    reference_asset_ids: Optional[list[str]] = None
    extracted: Optional[dict[str, Any]] = None
    scenes: Optional[list[Scene]] = None
    final_asset_id: Optional[str] = None
    estimated_cost: Optional[float] = None
    actual_cost: Optional[float] = None
    currency: str = "USD"
    pricing_version: str = "default"
    created_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> "Project":
        raw_scenes = d.get("scenes") or []
        scenes = [_scene_from_doc(s) for s in raw_scenes]
        brief = d.get("brief") or {}
        return cls(
            id=d["_id"],
            user_id=d["user_id"],
            status=d.get("status", "drafting"),
            mode=d.get("mode", "auto"),
            prompt=brief.get("prompt", d.get("prompt", "")),
            target_duration_seconds=int(
                brief.get("target_duration_seconds", d.get("target_duration_seconds", 30))
            ),
            aspect_ratio=brief.get("aspect_ratio", d.get("aspect_ratio", "16:9")),
            preferred_provider=brief.get(
                "preferred_provider", d.get("preferred_provider", "veo")
            ),
            style_anchor=brief.get("style_anchor", d.get("style_anchor", "")),
            infographic_asset_id=brief.get("infographic_asset_id"),
            reference_asset_ids=brief.get("reference_asset_ids", []),
            extracted=d.get("extracted"),
            scenes=scenes,
            final_asset_id=d.get("final_asset_id"),
            estimated_cost=d.get("estimated_cost"),
            actual_cost=d.get("actual_cost"),
            currency=d.get("currency", "USD"),
            pricing_version=d.get("pricing_version", "default"),
            created_at=_dt(d.get("created_at")),
            approved_at=_dt(d.get("approved_at")),
            finished_at=_dt(d.get("finished_at")),
        )

    def to_insert_doc(self) -> dict[str, Any]:
        now = _now()
        scenes_docs = [s.to_doc() for s in (self.scenes or [])]
        return {
            "_id": self.id,
            "user_id": self.user_id,
            "status": self.status,
            "mode": self.mode,
            "brief": {
                "prompt": self.prompt,
                "target_duration_seconds": self.target_duration_seconds,
                "aspect_ratio": self.aspect_ratio,
                "preferred_provider": self.preferred_provider,
                "style_anchor": self.style_anchor,
                "infographic_asset_id": self.infographic_asset_id,
                "reference_asset_ids": self.reference_asset_ids or [],
            },
            "extracted": self.extracted,
            "scenes": scenes_docs,
            "final_asset_id": self.final_asset_id,
            "estimated_cost": self.estimated_cost,
            "actual_cost": self.actual_cost,
            "currency": self.currency,
            "pricing_version": self.pricing_version,
            "created_at": self.created_at or now,
            "approved_at": self.approved_at,
            "finished_at": self.finished_at,
        }
