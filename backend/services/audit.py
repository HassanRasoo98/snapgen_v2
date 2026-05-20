"""Audit logging for user and admin actions."""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

from fastapi import Request

import mongo_store

log = logging.getLogger("snapgen.audit")


def _client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    if request.client:
        return request.client.host
    return None


def log_action(
    action: str,
    *,
    user_id: Optional[str] = None,
    target_kind: Optional[str] = None,
    target_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    request: Optional[Request] = None,
) -> None:
    try:
        mongo_store.audit_insert(
            user_id=user_id,
            action=action,
            target_kind=target_kind,
            target_id=target_id,
            metadata_json=json.dumps(metadata) if metadata else None,
            ip=_client_ip(request),
        )
    except Exception as e:
        log.warning("audit insert failed: %s", e)
