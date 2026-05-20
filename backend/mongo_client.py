"""MongoDB client singleton and index setup."""
from __future__ import annotations

import logging
from typing import Optional

from pymongo import DESCENDING, MongoClient
from pymongo.database import Database

import config

log = logging.getLogger("snapgen.mongo")

_client: Optional[MongoClient] = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        if not config.MONGODB_URI:
            raise RuntimeError("MONGODB_URI is not set")
        _client = MongoClient(config.MONGODB_URI)
    return _client


def get_db() -> Database:
    return get_client()[config.MONGODB_DB_NAME]


def ensure_indexes() -> None:
    db = get_db()
    db[config.MONGODB_USERS_COLLECTION].create_index("email", unique=True)
    db[config.MONGODB_AUTH_SESSIONS_COLLECTION].create_index("expires_at")
    db[config.MONGODB_AUTH_SESSIONS_COLLECTION].create_index("user_id")
    db[config.MONGODB_ASSETS_COLLECTION].create_index("user_id")
    db[config.MONGODB_ASSETS_COLLECTION].create_index("created_at")
    db[config.MONGODB_AUDIT_LOGS_COLLECTION].create_index("created_at")
    db[config.MONGODB_AUDIT_LOGS_COLLECTION].create_index("user_id")
    snap = db[config.MONGODB_SNAPGEN_COLLECTION]
    snap.create_index([("started_at", DESCENDING)])
    snap.create_index("user_id")
    snap.create_index("kind")
    snap.create_index("status")
    snap.create_index("project_id")
    projects = db[config.MONGODB_PROJECTS_COLLECTION]
    projects.create_index("user_id")
    projects.create_index([("created_at", DESCENDING)])
    projects.create_index("status")
    log.info("MongoDB indexes ensured (db=%s)", config.MONGODB_DB_NAME)
