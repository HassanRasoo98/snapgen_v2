"""Auth: signup, login, logout, me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from models import User
from services import audit as audit_service
from services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupBody(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)


class LoginBody(BaseModel):
    email: str
    password: str


def _set_session_cookie(response: Response, token: str) -> None:
    from config import COOKIE_NAME, SECURE_COOKIES, SESSION_TTL_DAYS

    max_age = 86400 * SESSION_TTL_DAYS
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    from config import COOKIE_NAME, SECURE_COOKIES

    response.delete_cookie(key=COOKIE_NAME, path="/", secure=SECURE_COOKIES)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(
    body: SignupBody,
    request: Request,
    response: Response,
) -> dict:
    try:
        user = auth_service.signup(
            email=body.email,
            password=body.password,
            full_name=body.full_name,
        )
    except auth_service.EmailTakenError:
        raise HTTPException(status_code=409, detail="Email already registered") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    sess = auth_service.create_session(user=user, request=request)
    audit_service.log_action("signup", user_id=user.id, request=request)
    _set_session_cookie(response, sess.id)
    return {"id": user.id, "status": user.status}


@router.post("/login")
def login(
    body: LoginBody,
    request: Request,
    response: Response,
) -> dict:
    try:
        sess, user = auth_service.login_user(
            email=body.email, password=body.password, request=request
        )
    except ValueError as code:
        audit_service.log_action(
            "login_failed",
            metadata={"email": body.email.strip().lower(), "reason": str(code)},
            request=request,
        )
        if str(code) == "invalid_credentials":
            raise HTTPException(status_code=401, detail="Invalid email or password") from None
        if str(code) == "pending":
            raise HTTPException(status_code=403, detail="Account pending approval") from None
        if str(code) == "rejected":
            raise HTTPException(status_code=403, detail="Account was rejected") from None
        if str(code) == "suspended":
            raise HTTPException(status_code=403, detail="Account suspended") from None
        raise HTTPException(status_code=403, detail="Cannot log in") from None

    audit_service.log_action("login", user_id=user.id, request=request)
    _set_session_cookie(response, sess.id)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    row=Depends(auth_service.require_auth_session_row),
) -> dict:
    uid = row.user_id
    auth_service.delete_session(row.id)
    audit_service.log_action("logout", user_id=uid, request=request)
    _clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(auth_service.require_session_user)) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "storage_quota_bytes": user.storage_quota_bytes,
    }
