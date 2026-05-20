"""Password auth, sessions, admin seeding."""
from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from email_validator import EmailNotValidError, validate_email
from fastapi import Cookie, Depends, HTTPException, Request, status
from passlib.context import CryptContext

import config
import mongo_store
from models import AuthSession, User

log = logging.getLogger("snapgen.auth")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class EmailTakenError(Exception):
    pass


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    try:
        v = validate_email(email, check_deliverability=False)
        return v.normalized.lower()
    except EmailNotValidError as e:
        raise ValueError(str(e)) from e


def signup(*, email: str, password: str, full_name: str) -> User:
    em = normalize_email(email)
    existing = mongo_store.user_find_by_email(em)
    if existing:
        raise EmailTakenError()
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    fn = full_name.strip()
    if not fn:
        raise ValueError("Full name is required")
    user = User(
        id=str(uuid.uuid4()),
        email=em,
        password_hash=hash_password(password),
        full_name=fn,
        role="user",
        status="pending",
    )
    mongo_store.user_insert(user)
    return user


def seed_admin_if_needed() -> Optional[User]:
    """Create env-configured admin if missing. Returns the admin user or None."""
    if not config.ADMIN_EMAIL or not config.ADMIN_PASSWORD:
        log.warning("ADMIN_EMAIL/ADMIN_PASSWORD not set; skipping admin seed")
        return None
    em = normalize_email(config.ADMIN_EMAIL)
    u = mongo_store.user_find_by_email(em)
    if u:
        return u
    admin = User(
        id=str(uuid.uuid4()),
        email=em,
        password_hash=hash_password(config.ADMIN_PASSWORD),
        full_name="Administrator",
        role="admin",
        status="approved",
        approved_at=datetime.now(timezone.utc),
    )
    mongo_store.user_insert(admin)
    log.info("Seeded admin user %s", em)
    return admin


def create_session(
    *,
    user: User,
    request: Optional[Request] = None,
) -> AuthSession:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=config.SESSION_TTL_DAYS)
    ua = request.headers.get("user-agent") if request else None
    ip = request.client.host if request and request.client else None
    row = AuthSession(
        id=secrets.token_urlsafe(32),
        user_id=user.id,
        created_at=now,
        expires_at=expires,
        last_seen_at=now,
        user_agent=ua[:512] if ua else None,
        ip=ip,
    )
    mongo_store.session_insert(row)
    return row


def touch_session(row: AuthSession) -> None:
    mongo_store.session_touch(row.id)


def delete_session(session_id: str) -> None:
    mongo_store.session_delete(session_id)


def _expires_aware(expires_at: datetime) -> datetime:
    if expires_at.tzinfo is None:
        return expires_at.replace(tzinfo=timezone.utc)
    return expires_at


def get_session_by_token(token: Optional[str]) -> Optional[AuthSession]:
    if not token:
        return None
    row = mongo_store.session_get(token)
    if row is None:
        return None
    if _expires_aware(row.expires_at) < datetime.now(timezone.utc):
        mongo_store.session_delete_expired(token)
        return None
    return row


def login_user(
    *,
    email: str,
    password: str,
    request: Optional[Request] = None,
) -> tuple[AuthSession, User]:
    em = normalize_email(email)
    user = mongo_store.user_find_by_email(em)
    if user is None or not verify_password(password, user.password_hash):
        raise ValueError("invalid_credentials")
    if user.status == "pending":
        raise ValueError("pending")
    if user.status == "rejected":
        raise ValueError("rejected")
    if user.status == "suspended":
        raise ValueError("suspended")
    if user.status != "approved":
        raise ValueError("invalid_status")
    mongo_store.user_update_login(user.id)
    user = mongo_store.user_find_by_id(user.id) or user
    sess = create_session(user=user, request=request)
    return sess, user


def get_user_optional(
    snapgen_session: Annotated[Optional[str], Cookie()] = None,
) -> Optional[User]:
    row = get_session_by_token(snapgen_session)
    if row is None:
        return None
    return mongo_store.user_find_by_id(row.user_id)


def require_session_user(
    snapgen_session: Annotated[Optional[str], Cookie()] = None,
) -> User:
    """Valid session cookie; user may be pending (for /auth/me)."""
    row = get_session_by_token(snapgen_session)
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    u = mongo_store.user_find_by_id(row.user_id)
    if u is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return u


def require_user(
    snapgen_session: Annotated[Optional[str], Cookie()] = None,
) -> User:
    row = get_session_by_token(snapgen_session)
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    u = mongo_store.user_find_by_id(row.user_id)
    if u is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    if u.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": u.status, "message": "Account not approved or inactive"},
        )
    return u


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user


def get_auth_session_row(
    snapgen_session: Annotated[Optional[str], Cookie()] = None,
) -> Optional[AuthSession]:
    return get_session_by_token(snapgen_session)


def require_auth_session_row(
    snapgen_session: Annotated[Optional[str], Cookie()] = None,
) -> AuthSession:
    row = get_session_by_token(snapgen_session)
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return row
