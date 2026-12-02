"""
Security Utilities & ASGI Middleware
====================================
Provides:
- bcrypt password hashing and constant-time verification
- Signed JWT (HS256) creation and verification
- Strict ID / path / CSV / filename sanitization helpers
- Thread-safe sliding-window rate limiting & login lockout protection
- Pure ASGI middleware for security headers, request IDs, and rate limiting
"""

import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Tuple

import bcrypt
import jwt
from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.config import settings

logger = logging.getLogger(__name__)

# Strict identifier patterns (blocks path traversal, null bytes, whitespace)
STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{7,8}$")
TEACHER_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{5}$")
ADMIN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
SUBJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,24}$")
SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9_.-]")

SENSITIVE_USER_FIELDS = {"password", "passwordHash", "hashedPassword"}


# ── Password Hashing (bcrypt) ────────────────────────────────

def is_bcrypt_hash(value: Optional[str]) -> bool:
    """Return True if value looks like a valid bcrypt hash string."""
    if not value or not isinstance(value, str):
        return False
    return value.startswith(("$2a$", "$2b$", "$2y$")) and len(value) >= 59


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a random salt."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    encoded = plain_password.encode("utf-8")
    if len(encoded) > 72:
        raise ValueError("Password must be 72 bytes or fewer.")
    hashed = bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash (constant-time)."""
    if not plain_password or not stored_hash:
        return False
    encoded = plain_password.encode("utf-8")
    if len(encoded) > 72:
        return False
    if is_bcrypt_hash(stored_hash):
        try:
            return bcrypt.checkpw(encoded, stored_hash.encode("utf-8"))
        except ValueError:
            return False
    return False


def validate_password_strength(password: str, min_length: Optional[int] = None) -> str:
    """Validate password requirements for newly created or updated credentials."""
    min_len = min_length if min_length is not None else settings.MIN_PASSWORD_LENGTH
    pwd = (password or "").strip()
    if len(pwd) < min_len:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be at least {min_len} characters long.",
        )
    if len(pwd.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=400,
            detail="Password must not exceed 72 bytes.",
        )
    return pwd


# ── JWT Tokens ───────────────────────────────────────────────

def create_access_token(
    user_data: Dict[str, Any],
    expires_minutes: Optional[int] = None,
) -> Tuple[str, int]:
    """
    Create a signed HS256 JWT for an authenticated user.

    Returns:
        Tuple of (encoded_jwt, expires_in_seconds).
    """
    ttl_minutes = expires_minutes or settings.JWT_EXPIRATION_MINUTES
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=ttl_minutes)

    payload = {
        "sub": str(user_data.get("uid", "")),
        "uid": str(user_data.get("uid", "")),
        "role": str(user_data.get("role", "student")),
        "registrationNumber": user_data.get("registrationNumber"),
        "email": user_data.get("email", ""),
        "name": user_data.get("name", ""),
        "iss": settings.JWT_ISSUER,
        "token_type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }

    token = jwt.encode(
        payload,
        settings.resolved_jwt_secret,
        algorithm=settings.JWT_ALGORITHM,
    )
    return token, int(ttl_minutes * 60)


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decode and validate an application JWT.
    Raises jwt.PyJWTError on signature, expiry, or claim failure.
    """
    payload = jwt.decode(
        token,
        settings.resolved_jwt_secret,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        options={"require": ["exp", "iat", "sub", "role", "iss"]},
    )
    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


# ── Input, Path & CSV Sanitization ───────────────────────────

def validate_registration_number(reg_no: str, role: str = "student") -> str:
    """Validate student (7-8 alphanumeric) or teacher (5 alphanumeric) ID."""
    cleaned = (reg_no or "").strip()
    if role == "student":
        if not STUDENT_ID_PATTERN.match(cleaned):
            raise HTTPException(
                status_code=400,
                detail="Student Registration Number must be 7 or 8 alphanumeric characters.",
            )
    elif role == "teacher":
        if not TEACHER_ID_PATTERN.match(cleaned):
            raise HTTPException(
                status_code=400,
                detail="Professor ID must be exactly 5 alphanumeric characters.",
            )
    elif role == "admin":
        if not ADMIN_ID_PATTERN.match(cleaned):
            raise HTTPException(
                status_code=400,
                detail="Invalid administrator ID format.",
            )
    return cleaned


def validate_subject_id(subject_id: str) -> str:
    """Validate subject identifier against strict alphanumeric/underscore/dash rules."""
    cleaned = (subject_id or "").strip().upper()
    if not SUBJECT_ID_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Subject ID must be 2-24 characters using only letters, numbers, '-' or '_'.",
        )
    return cleaned


def safe_resolve_under(base_dir: Path, child_name: str) -> Path:
    """Resolve child path under base_dir and guarantee no directory traversal."""
    if not child_name or any(sep in child_name for sep in ("/", "\\", "..")):
        raise HTTPException(status_code=400, detail="Invalid identifier path.")
    resolved_base = base_dir.resolve()
    target = (resolved_base / child_name).resolve()
    if not target.is_relative_to(resolved_base):
        raise HTTPException(status_code=400, detail="Invalid target path.")
    return target


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize CSV formula injection (=, +, -, @, tab, CR) when exporting."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def sanitize_filename_part(value: str) -> str:
    """Sanitize strings used in Content-Disposition filenames."""
    cleaned = SAFE_FILENAME_PATTERN.sub("_", (value or "").strip())
    return cleaned[:64] or "all"


def sanitize_user_dict(user: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return a shallow copy of user dict with password hashes removed."""
    if user is None:
        return None
    return {k: v for k, v in user.items() if k not in SENSITIVE_USER_FIELDS}


# ── Rate Limiting & Brute-Force Protection ───────────────────

class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self):
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        """
        Check and record a request.

        Returns:
            (allowed: bool, retry_after_seconds: int)
        """
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= max_requests:
                retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
                return False, retry_after

            dq.append(now)

            # Opportunistic cleanup of stale empty keys
            if len(self._buckets) > 5000:
                stale = [k for k, v in self._buckets.items() if not v]
                for k in stale[:1000]:
                    del self._buckets[k]

            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class LoginAttemptTracker:
    """Tracks consecutive failed login attempts to defend against brute-force attacks."""

    def __init__(self):
        self._failures: Dict[str, Tuple[int, float]] = {}
        self._lock = threading.Lock()

    def _key(self, user_id: str, client_ip: str) -> str:
        return f"{client_ip}:{user_id.lower().strip()}"

    def is_locked(self, user_id: str, client_ip: str) -> Tuple[bool, int]:
        key = self._key(user_id, client_ip)
        now = time.monotonic()
        with self._lock:
            entry = self._failures.get(key)
            if not entry:
                return False, 0
            count, locked_until = entry
            if locked_until > now:
                return True, max(1, int(locked_until - now))
            if locked_until > 0 and locked_until <= now:
                del self._failures[key]
            return False, 0

    def record_failure(self, user_id: str, client_ip: str) -> None:
        key = self._key(user_id, client_ip)
        now = time.monotonic()
        with self._lock:
            count, _ = self._failures.get(key, (0, 0.0))
            count += 1
            locked_until = (
                now + settings.LOGIN_LOCKOUT_SECONDS
                if count >= settings.LOGIN_LOCKOUT_THRESHOLD
                else 0.0
            )
            self._failures[key] = (count, locked_until)

    def record_success(self, user_id: str, client_ip: str) -> None:
        key = self._key(user_id, client_ip)
        with self._lock:
            self._failures.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


rate_limiter = SlidingWindowRateLimiter()
login_tracker = LoginAttemptTracker()


def extract_client_ip(headers: Dict[bytes, bytes], client: Optional[Tuple[str, int]]) -> str:
    """Extract real client IP safely behind API Gateway / reverse proxy."""
    xff = headers.get(b"x-forwarded-for", b"").decode("latin-1").strip()
    if xff:
        return xff.split(",")[0].strip()
    if client and client[0]:
        return client[0]
    return "unknown"


class SecurityHeadersAndRateLimitMiddleware:
    """
    Pure ASGI middleware (WebSocket & StreamingResponse safe):
    - Attaches X-Request-ID and security response headers
    - Applies sliding-window rate limits to /api/* and stricter limits to /api/auth/*
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        headers_dict = dict(scope.get("headers", []))
        request_id = (
            headers_dict.get(b"x-request-id", b"").decode("latin-1").strip()
            or uuid.uuid4().hex[:12]
        )

        # Skip rate limiting for OPTIONS preflight & health check
        if settings.RATE_LIMIT_ENABLED and method != "OPTIONS" and path.startswith("/api/") and path != "/api/health":
            client_ip = extract_client_ip(headers_dict, scope.get("client"))
            if path.startswith("/api/auth/login"):
                allowed, retry_after = rate_limiter.check(
                    f"login:{client_ip}",
                    settings.RATE_LIMIT_LOGIN_MAX,
                    settings.RATE_LIMIT_WINDOW_SECONDS,
                )
            elif path.startswith("/api/attendance/recognize-frame"):
                allowed, retry_after = rate_limiter.check(
                    f"frame:{client_ip}",
                    settings.RATE_LIMIT_FRAME_MAX,
                    settings.RATE_LIMIT_WINDOW_SECONDS,
                )
            else:
                allowed, retry_after = rate_limiter.check(
                    f"api:{client_ip}",
                    settings.RATE_LIMIT_API_MAX,
                    settings.RATE_LIMIT_WINDOW_SECONDS,
                )

            if not allowed:
                resp = JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Too many requests. Please slow down and try again shortly.",
                        "retryAfter": retry_after,
                        "success": False,
                    },
                    headers={
                        "Retry-After": str(retry_after),
                        "X-Request-ID": request_id,
                    },
                )
                await resp(scope, receive, send)
                return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                extra = [
                    (b"x-request-id", request_id.encode("latin-1")),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(self), microphone=()"),
                ]
                if path.startswith("/api/auth/"):
                    extra.append((b"cache-control", b"no-store"))
                if settings.is_production:
                    extra.append(
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                    )

                existing_keys = {k.lower() for k, _ in raw_headers}
                for k, v in extra:
                    if k not in existing_keys:
                        raw_headers.append((k, v))
                message = {**message, "headers": raw_headers}

            await send(message)

        await self.app(scope, receive, send_with_security_headers)

