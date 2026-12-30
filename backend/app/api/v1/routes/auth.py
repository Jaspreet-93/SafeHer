import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cookies import clear_auth_cookies, extract_refresh_token_with_csrf, set_auth_cookies
from app.core.database import get_db
from app.core.errors import UnauthorizedException
from app.core.security import get_current_active_user
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PhoneOtpConfirmRequest,
    PhoneOtpRequest,
    RefreshTokenRequest,
    RegisterRequest,
    SessionResponse,
    TokenConfirmRequest,
    TokenResponse,
)
from app.services.auth_hardening_service import AuthHardeningService
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Registers a new user account, profile, and initial DPDPA consent record."""
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await AuthService.register(db, req, ip_address=ip, user_agent=ua)
    set_auth_cookies(response, tokens.refresh_token)
    return tokens


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticates credentials, guards against brute force, and returns rotating tokens."""
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await AuthService.login(db, req, ip_address=ip, user_agent=ua)
    set_auth_cookies(response, tokens.refresh_token)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    request: Request,
    response: Response,
    req: RefreshTokenRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Rotates refresh token (JSON body or httpOnly cookie with CSRF check). Detects reuse."""
    raw_token = extract_refresh_token_with_csrf(request, req.refresh_token if req else None)
    if not raw_token:
        raise UnauthorizedException("Refresh token missing.")
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await AuthService.refresh_tokens(
        db,
        raw_refresh_token=raw_token,
        device_name=req.device_name if req else None,
        ip_address=ip,
        user_agent=ua,
    )
    set_auth_cookies(response, tokens.refresh_token)
    return tokens


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    response: Response,
    req: RefreshTokenRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revokes the specified refresh token session and clears auth/CSRF cookies."""
    raw_token = extract_refresh_token_with_csrf(request, req.refresh_token if req else None)
    if raw_token:
        await AuthService.logout(db, raw_refresh_token=raw_token)
    clear_auth_cookies(response)
    return {"status": "logged_out", "message": "Session revoked successfully"}


@router.post("/sessions/revoke-all", status_code=status.HTTP_200_OK)
async def revoke_all_sessions(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Nuclear option: Revokes all active sessions for the authenticated user across all devices."""
    await AuthService.revoke_all_sessions(db, user_id=current_user.id)
    return {"status": "all_revoked", "message": "All active sessions have been terminated"}


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[SessionResponse]:
    """Lists active, non-revoked sessions for the authenticated user."""
    sessions = await AuthHardeningService.list_active_sessions(db, current_user.id)
    return [SessionResponse.model_validate(s) for s in sessions]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
async def revoke_single_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revokes a single owned session (returns 404 if not owned by caller)."""
    await AuthHardeningService.revoke_session(db, current_user.id, session_id)
    return {"status": "revoked", "session_id": str(session_id)}


@router.post("/verify-email/request", status_code=status.HTTP_202_ACCEPTED)
async def request_email_verification(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Sends a 30-minute single-use email verification link via transactional EmailService."""
    return await AuthHardeningService.request_email_verification(db, current_user)


@router.post("/verify-email/confirm", status_code=status.HTTP_200_OK)
async def confirm_email_verification(
    req: TokenConfirmRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Marks email verified using a valid single-use hashed token."""
    user = await AuthHardeningService.confirm_email_verification(db, req.token)
    return {"status": "verified", "email": user.email}


@router.post("/verify-phone/request", status_code=status.HTTP_202_ACCEPTED)
async def request_phone_otp(
    req: PhoneOtpRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Sends a 6-digit CSPRNG OTP valid for 10 minutes via configured SMS provider."""
    return await AuthHardeningService.request_phone_otp(db, current_user, req.phone_number)


@router.post("/verify-phone/confirm", status_code=status.HTTP_200_OK)
async def confirm_phone_otp(
    req: PhoneOtpConfirmRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Verifies the 6-digit phone OTP (max 5 attempts before invalidation)."""
    user = await AuthHardeningService.confirm_phone_otp(db, current_user, req.otp_code)
    return {"status": "phone_verified", "phone_number": user.phone_number or ""}


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(
    req: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Requests a 15-minute password reset link (non-enumerating generic response)."""
    return await AuthHardeningService.request_password_reset(db, req.email)


@router.post("/password-reset/confirm", status_code=status.HTTP_200_OK)
async def confirm_password_reset(
    req: PasswordResetConfirmRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Resets password with valid token, clears lockouts, and revokes all active sessions."""
    await AuthHardeningService.confirm_password_reset(db, req.token, req.new_password)
    return {
        "status": "password_reset",
        "message": "Password updated. All active sessions have been revoked.",
    }
