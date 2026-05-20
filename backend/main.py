"""SnapGen FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

import config
from api import admin as admin_router
from api import assets as assets_router
from api import auth as auth_router
from api import generate as generate_router
from api import history as history_router
from api import jobs as jobs_router
from api import projects as projects_router
from api import storage as storage_router
from mongo_client import ensure_indexes
from services import auth as auth_service
from services.migrate_legacy import migrate_legacy_assets_to_admin

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("snapgen")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    ensure_indexes()
    auth_service.seed_admin_if_needed()
    migrate_legacy_assets_to_admin()
    log.info(
        "SnapGen ready. storage=%s max_bytes=%s per_user=%s",
        config.STORAGE_DIR,
        config.MAX_STORAGE_BYTES,
        config.PER_USER_STORAGE_BYTES,
    )
    yield


class TouchSessionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        token = request.cookies.get(config.COOKIE_NAME)
        path = request.url.path
        if not token or not path.startswith("/api"):
            return response
        if path.startswith("/api/auth/login") or path.startswith("/api/auth/signup"):
            return response
        try:
            row = auth_service.get_session_by_token(token)
            if row:
                auth_service.touch_session(row)
        except Exception:
            log.debug("session touch skipped", exc_info=True)
        return response


app = FastAPI(title="SnapGen", version="0.2.0", lifespan=lifespan)

app.add_middleware(TouchSessionMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router, prefix="/api")
app.include_router(storage_router.router, prefix="/api")
app.include_router(assets_router.router, prefix="/api")
app.include_router(generate_router.router, prefix="/api")
app.include_router(jobs_router.router, prefix="/api")
app.include_router(history_router.router, prefix="/api")
app.include_router(projects_router.router, prefix="/api")
app.include_router(admin_router.router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


_STATIC_DIR = Path(__file__).parent / "static"
if _STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")
