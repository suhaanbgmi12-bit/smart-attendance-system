"""
Smart Attendance System — Backend Configuration
=================================================
Centralized configuration using Pydantic Settings.
Supports local development, Docker, and serverless AWS Lambda environments.
"""

import os
import secrets
from pathlib import Path
from typing import List
from pydantic import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root directory (parent of backend/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent

# Detect AWS Lambda execution environment
IS_LAMBDA = bool(
    os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("AWS_EXECUTION_ENV")
)
_DEFAULT_TMP_ROOT = Path("/tmp/smart_attendance") if IS_LAMBDA else PROJECT_ROOT


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    _dev_jwt_secret: str = PrivateAttr(default="")

    # ── Application & Environment ────────────────────────────
    APP_NAME: str = "Smart Attendance System"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = "production" if IS_LAMBDA else "development"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    IS_LAMBDA: bool = IS_LAMBDA

    # ── Security & JWT Authentication ────────────────────────
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MINUTES: int = 480
    JWT_ISSUER: str = "smart-attendance"
    MIN_PASSWORD_LENGTH: int = 6

    # ── Rate Limiting & Brute-Force Protection ───────────────
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_API_MAX: int = 180
    RATE_LIMIT_FRAME_MAX: int = 600
    RATE_LIMIT_LOGIN_MAX: int = 10
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    LOGIN_LOCKOUT_THRESHOLD: int = 5
    LOGIN_LOCKOUT_SECONDS: int = 300

    # ── Storage & Firebase / AWS S3 ──────────────────────────
    # 'auto' = firestore in production, firestore-with-local-fallback only if explicitly 'local'
    STORAGE_BACKEND: str = "auto"
    FIREBASE_CREDENTIALS_PATH: str = str(PROJECT_ROOT / "serviceAccountKey.json")
    FIREBASE_CREDENTIALS_JSON: str = ""
    FIREBASE_STORAGE_BUCKET: str = "smart-attendance-system-fd24c.firebasestorage.app"
    S3_BUCKET_NAME: str = ""
    LOCAL_DB_PATH: str = str(
        (_DEFAULT_TMP_ROOT / "logs" / "attendance_db.json")
        if IS_LAMBDA
        else (PROJECT_ROOT / "logs" / "attendance_db.json")
    )
    AUTO_SEED_DEFAULTS: bool = not IS_LAMBDA

    # ── Camera ───────────────────────────────────────────────
    # 'browser' = frames come from browser getUserMedia via HTTP/WebSocket (cloud-safe)
    # 'server'  = open physical webcam on the server (local only, not for Lambda/cloud)
    CAMERA_MODE: str = "browser"
    CAMERA_SOURCE: int = 0

    # ── Face Recognition & Cold-Start Behavior ───────────────
    DATASET_DIR: str = str(
        (_DEFAULT_TMP_ROOT / "dataset") if IS_LAMBDA else (PROJECT_ROOT / "dataset")
    )
    EMBEDDINGS_DIR: str = str(
        (_DEFAULT_TMP_ROOT / "embeddings")
        if IS_LAMBDA
        else (PROJECT_ROOT / "embeddings")
    )
    BUNDLED_EMBEDDINGS_DIR: str = str(PROJECT_ROOT / "embeddings")
    SIMILARITY_THRESHOLD: float = 0.42
    INSIGHTFACE_MODEL: str = "buffalo_sc"
    DET_SIZE: int = 640
    DET_THRESH: float = 0.4
    PRELOAD_AI_ON_STARTUP: bool = not IS_LAMBDA
    EMBEDDING_CACHE_TTL_SECONDS: int = 30
    MAX_UPLOAD_FILE_SIZE_MB: int = 5
    MAX_UPLOAD_FILES: int = 10

    # ── Frontend Static Files ────────────────────────────────
    FRONTEND_DIST_DIR: str = str(PROJECT_ROOT / "frontend" / "dist")

    # ── Attendance Session ───────────────────────────────────
    SESSION_DURATION_MINUTES: int = 5
    MAX_SESSION_DURATION_MINUTES: int = 180
    ENFORCE_SUBJECT_TEACHER_OWNERSHIP: bool = True

    # ── Logging ──────────────────────────────────────────────
    LOG_DIR: str = str(
        (_DEFAULT_TMP_ROOT / "logs") if IS_LAMBDA else (PROJECT_ROOT / "logs")
    )
    LOG_LEVEL: str = "INFO"
    ENABLE_FILE_LOGGING: bool = not IS_LAMBDA

    # ── CORS ─────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    CORS_ORIGIN_REGEX: str = ""

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def camera_source_parsed(self) -> int:
        return int(self.CAMERA_SOURCE)

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]
        # Never allow wildcard '*' when allow_credentials=True
        return [o for o in origins if o != "*"]

    @property
    def resolved_jwt_secret(self) -> str:
        """
        Return the configured JWT secret.
        In production, requires an explicit strong JWT_SECRET_KEY (>=32 chars).
        In development/test, generates a process-consistent dev key if omitted.
        """
        secret = (self.JWT_SECRET_KEY or "").strip()
        if self.is_production:
            if len(secret) < 32 or secret in {"changeme", "secret", "dev-secret"}:
                raise RuntimeError(
                    "JWT_SECRET_KEY must be set to a strong secret (>=32 characters) in production."
                )
            return secret
        if not secret:
            # Generate an ephemeral secret cached per Settings instance for local dev/tests
            if not self._dev_jwt_secret:
                self._dev_jwt_secret = secrets.token_urlsafe(48)
            return self._dev_jwt_secret
        return secret

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
