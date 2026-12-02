"""
Authentication Routes
======================
Handles:
- Dynamic credential login (ID + Password -> signed HS256 JWT)
- Firebase ID token exchange -> signed HS256 JWT
- Current user profile inspection (/me)
- Authenticated password change (/change-password)
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.config import settings
from backend.models.schemas import (
    ChangePasswordRequest,
    DynamicLoginRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    UserProfile,
)
from backend.services.auth_service import (
    authenticate_dynamic,
    change_user_password,
    login_with_token,
    verify_firebase_token,
)
from backend.utils.security import extract_client_ip

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login-dynamic", response_model=LoginResponse)
async def login_dynamic(body: DynamicLoginRequest, request: Request):
    """Authenticate dynamically using Registration Number / ID and Password."""
    client_ip = extract_client_ip(dict(request.headers.raw), request.client)
    try:
        result = await authenticate_dynamic(body.id, body.password, client_ip=client_ip)
        return LoginResponse(**result)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected dynamic login error: {exc}")
        detail = str(exc) if settings.DEBUG else "Authentication service error."
        raise HTTPException(status_code=500, detail=detail)


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest):
    """Exchange a valid Firebase ID token for a backend JWT session."""
    try:
        result = await login_with_token(body.id_token)
        return LoginResponse(**result)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Firebase login error: {exc}")
        detail = str(exc) if settings.DEBUG else "Login verification failed."
        raise HTTPException(status_code=500, detail=detail)


@router.get("/me", response_model=UserProfile)
async def get_me(user=Depends(verify_firebase_token)):
    """Return the authenticated user's current profile and role."""
    return UserProfile(**user)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    user=Depends(verify_firebase_token),
):
    """Allow an authenticated user to change their own password."""
    await change_user_password(user, body.current_password, body.new_password)
    return MessageResponse(message="Password updated successfully.")
