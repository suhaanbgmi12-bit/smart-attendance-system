"""
Authentication & Authorization Service
======================================
Provides:
- Signed HS256 JWT generation and verification
- Firebase ID token verification (when Firebase is configured)
- Strict bcrypt credential verification with brute-force lockout protection
- Role-based access control (RBAC) dependencies for FastAPI routes & WebSockets
"""

import logging
from typing import Dict

import jwt
from fastapi import Depends, HTTPException, Request

from backend.firebase.firebase_init import get_auth, is_firebase_initialized
from backend.services.repository import repo
from backend.utils.security import (
    ADMIN_ID_PATTERN,
    STUDENT_ID_PATTERN,
    TEACHER_ID_PATTERN,
    create_access_token,
    decode_access_token,
    hash_password,
    login_tracker,
    sanitize_user_dict,
    validate_password_strength,
    verify_password,
)

logger = logging.getLogger(__name__)


async def verify_token_string(token: str) -> Dict:
    """
    Verify a raw Bearer token (application JWT or Firebase ID token)
    and return the authoritative sanitized user context.
    """
    cleaned = (token or "").strip()
    if not cleaned:
        raise HTTPException(status_code=401, detail="Authentication token is missing.")

    # Explicitly reject legacy unsigned demo/local tokens
    if cleaned.startswith("demo-") or cleaned.startswith("local-"):
        raise HTTPException(
            status_code=401,
            detail="Unsigned legacy tokens are rejected. Please sign in again.",
        )

    # 1. Verify application HS256 JWT
    try:
        payload = decode_access_token(cleaned)
        uid = str(payload.get("uid") or payload.get("sub") or "")
        role = str(payload.get("role") or "student")

        # Confirm user still exists and is active in authoritative store
        stored = repo.get_user_by_uid(uid, role_hint=role)
        if stored is None:
            raise HTTPException(status_code=401, detail="User account no longer exists.")
        if stored.get("isActive", True) is False:
            raise HTTPException(status_code=403, detail="User account has been deactivated.")

        return {
            "uid": stored.get("uid", uid),
            "email": stored.get("email", payload.get("email", "")),
            "name": stored.get("name", payload.get("name", "")),
            "role": stored.get("role", role),
            "registrationNumber": stored.get(
                "registrationNumber", payload.get("registrationNumber")
            ),
            "department": stored.get("department"),
            "branch": stored.get("branch"),
            "semester": stored.get("semester"),
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    except HTTPException:
        raise
    except jwt.PyJWTError:
        pass

    # 2. Fallback to Firebase ID Token verification when Firebase is initialized
    if is_firebase_initialized():
        try:
            firebase_auth = get_auth()
            decoded = firebase_auth.verify_id_token(cleaned, check_revoked=True)
            uid = decoded["uid"]
            email = decoded.get("email", "")

            stored = repo.get_user_by_uid(uid)
            if stored:
                if stored.get("isActive", True) is False:
                    raise HTTPException(status_code=403, detail="User account has been deactivated.")
                return {
                    "uid": stored.get("uid", uid),
                    "email": stored.get("email", email),
                    "name": stored.get("name", email.split("@")[0]),
                    "role": stored.get("role", "student"),
                    "registrationNumber": stored.get("registrationNumber"),
                    "department": stored.get("department"),
                    "branch": stored.get("branch"),
                    "semester": stored.get("semester"),
                }

            raise HTTPException(
                status_code=403,
                detail="Account is not provisioned in the system directory.",
            )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning(f"Firebase token verification failed: {exc}")

    raise HTTPException(status_code=401, detail="Invalid or expired authentication token.")


async def verify_firebase_token(request: Request) -> Dict:
    """FastAPI dependency extracting and verifying Bearer token from Authorization header."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Authorization header. Expected: Bearer <token>",
        )
    token = auth_header[7:].strip()
    return await verify_token_string(token)


get_current_user = verify_firebase_token


def require_role(*allowed_roles: str):
    """
    FastAPI dependency factory enforcing RBAC.
    - require_role("admin") strictly allows only 'admin'.
    - require_role("teacher") allows 'teacher' or 'admin'.
    - require_role("student", "teacher") allows listed roles or 'admin'.
    """
    allowed = set(allowed_roles)
    if allowed != {"admin"}:
        allowed.add("admin")

    async def role_checker(user: Dict = Depends(verify_firebase_token)) -> Dict:
        if user.get("role") in allowed:
            return user
        raise HTTPException(
            status_code=403,
            detail=f"Access denied. Required role: {', '.join(sorted(allowed_roles))}.",
        )

    return role_checker


async def authenticate_dynamic(
    user_id: str,
    password: str,
    client_ip: str = "unknown",
) -> Dict:
    """
    Authenticate user dynamically by ID and bcrypt-verified password.
    Enforces brute-force lockout and issues a signed HS256 JWT.
    """
    cleaned_id = (user_id or "").strip()
    cleaned_pwd = (password or "").strip()

    if not cleaned_id:
        raise HTTPException(status_code=400, detail="Registration Number / ID is required.")
    if not cleaned_pwd:
        raise HTTPException(status_code=400, detail="Password is required.")

    # Enforce strict ID format before querying
    is_valid_id = (
        (cleaned_id.lower() == "admin" and ADMIN_ID_PATTERN.match(cleaned_id))
        or bool(TEACHER_ID_PATTERN.match(cleaned_id))
        or bool(STUDENT_ID_PATTERN.match(cleaned_id))
    )
    if not is_valid_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid ID format. Student ID must be 7-8 characters, Professor ID must be 5 characters.",
        )

    locked, retry_after = login_tracker.is_locked(cleaned_id, client_ip)
    if locked:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    user = repo.verify_credentials(cleaned_id, cleaned_pwd)
    if not user:
        login_tracker.record_failure(cleaned_id, client_ip)
        raise HTTPException(status_code=401, detail="Invalid ID or Password.")

    login_tracker.record_success(cleaned_id, client_ip)
    token, expires_in = create_access_token(user)
    sanitized = sanitize_user_dict(user) or {}

    return {
        "uid": sanitized.get("uid", cleaned_id),
        "email": sanitized.get("email", ""),
        "name": sanitized.get("name", cleaned_id),
        "role": sanitized["role"],
        "token": token,
        "expiresIn": expires_in,
        "registrationNumber": sanitized.get("registrationNumber", cleaned_id),
        "department": sanitized.get("department"),
        "branch": sanitized.get("branch"),
        "semester": sanitized.get("semester"),
    }


async def login_with_token(id_token: str) -> Dict:
    """Exchange a valid Firebase ID token for a backend-signed JWT session."""
    if not is_firebase_initialized():
        raise HTTPException(
            status_code=503,
            detail="Firebase Auth is not configured on this server.",
        )

    user = await verify_token_string(id_token)
    token, expires_in = create_access_token(user)
    return {
        "uid": user["uid"],
        "email": user.get("email", ""),
        "name": user.get("name", ""),
        "role": user["role"],
        "token": token,
        "expiresIn": expires_in,
        "registrationNumber": user.get("registrationNumber"),
        "department": user.get("department"),
        "branch": user.get("branch"),
        "semester": user.get("semester"),
    }


async def change_user_password(
    current_user: Dict,
    current_password: str,
    new_password: str,
) -> None:
    """Verify current password and update bcrypt hash for the authenticated user."""
    lookup_id = current_user.get("registrationNumber") or current_user["uid"]
    auth_record = repo.get_user_for_auth(lookup_id)
    if not auth_record:
        raise HTTPException(status_code=404, detail="User account not found.")

    if not verify_password(current_password.strip(), auth_record.get("passwordHash", "")):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")

    validated_new = validate_password_strength(new_password)
    if verify_password(validated_new, auth_record.get("passwordHash", "")):
        raise HTTPException(status_code=400, detail="New password must differ from current password.")

    new_hash = hash_password(validated_new)
    repo.update_user_password(
        uid=current_user["uid"],
        reg_no=current_user.get("registrationNumber"),
        role=current_user["role"],
        new_password_hash=new_hash,
    )
