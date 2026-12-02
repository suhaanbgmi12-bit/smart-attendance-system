"""
Firebase Admin SDK Initialization
===================================
Initializes Firebase Admin SDK from:
1. FIREBASE_CREDENTIALS_JSON (raw JSON or base64-encoded service account JSON — recommended for AWS Lambda)
2. FIREBASE_CREDENTIALS_PATH (local/mounted serviceAccountKey.json)
"""

import base64
import json
import logging
from pathlib import Path

import firebase_admin
from firebase_admin import auth, credentials, firestore

from backend.config import settings

logger = logging.getLogger(__name__)

_app = None
_db = None


def _load_credentials() -> credentials.Certificate:
    """Resolve Firebase service account certificate from JSON env var or file path."""
    raw_json = (settings.FIREBASE_CREDENTIALS_JSON or "").strip()
    if raw_json:
        try:
            if not raw_json.startswith("{"):
                raw_json = base64.b64decode(raw_json).decode("utf-8")
            return credentials.Certificate(json.loads(raw_json))
        except Exception as exc:
            raise ValueError(f"Invalid FIREBASE_CREDENTIALS_JSON payload: {exc}") from exc

    cred_path = Path(settings.FIREBASE_CREDENTIALS_PATH)
    if not cred_path.is_file():
        raise FileNotFoundError(
            f"Firebase credentials file not found (or is a directory): {cred_path}. "
            "Set FIREBASE_CREDENTIALS_JSON (recommended for Lambda) or provide a valid serviceAccountKey.json file."
        )
    return credentials.Certificate(str(cred_path))


def initialize_firebase() -> bool:
    """Initialize Firebase Admin SDK once per process."""
    global _app, _db

    if _app is not None and _db is not None:
        return True

    if firebase_admin._apps:
        _app = firebase_admin.get_app()
        _db = firestore.client(_app)
        return True

    cred = _load_credentials()
    options = {}
    if settings.FIREBASE_STORAGE_BUCKET:
        options["storageBucket"] = settings.FIREBASE_STORAGE_BUCKET

    _app = firebase_admin.initialize_app(cred, options)
    _db = firestore.client(_app)
    logger.info(f"Firebase Admin SDK initialized (project={_app.project_id})")
    return True


def is_firebase_initialized() -> bool:
    """Return True if Firestore client is initialized and ready."""
    return _app is not None and _db is not None


def get_firestore():
    """Get the Firestore client instance."""
    if _db is None:
        raise RuntimeError("Firebase not initialized. Call initialize_firebase() first.")
    return _db


def get_auth():
    """Get the Firebase Auth module."""
    if _app is None:
        raise RuntimeError("Firebase not initialized. Call initialize_firebase() first.")
    return auth
