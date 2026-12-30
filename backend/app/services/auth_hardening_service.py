import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundException, UnauthorizedException, ValidationException
from app.core.security import hash_password, hash_token, verify_password
from app.integrations.base import BaseEmailProvider, BaseSmsProvider
from app.integrations.mock.sms import mock_sms_provider
from app.integrations.sms.dlt_provider import DLTSmsProvider
from app.models.auth_token import VerificationToken
from app.models.organization import AuditLog
from app.models.session import AuthSession
from app.models.user import User, UserProfile
from app.services.email_service import EmailService, build_frontend_link

EMAIL_VERIFY_TTL_MINUTES = 30
PHONE_OTP_TTL_MINUTES = 10
PASSWORD_RESET_TTL_MINUTES = 15
MAX_OTP_ATTEMPTS = 5


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_sms_provider() -> BaseSmsProvider:
    if settings.SMS_PROVIDER.lower() == "mock":
        return mock_sms_provider
    return DLTSmsProvider()


class AuthHardeningService:
    """
    Email verification, phone OTP verification, password reset (non-enumerating),
    individual session management, and explicit DPDPA hard-erasure workflows.
    """

    @staticmethod
    async def _invalidate_open_tokens(
        db: AsyncSession, user_id: uuid.UUID, purpose: str, now: datetime
    ) -> None:
        res = await db.execute(
            select(VerificationToken).where(
                VerificationToken.user_id == user_id,
                VerificationToken.purpose == purpose,
                VerificationToken.consumed_at.is_(None),
            )
        )
        for tok in res.scalars().all():
            tok.consumed_at = now

    @staticmethod
    async def request_email_verification(
        db: AsyncSession,
        user: User,
        *,
        email_provider: BaseEmailProvider | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        if user.is_verified:
            return {"status": "already_verified", "is_mock": settings.EMAIL_PROVIDER.lower() == "mock"}

        await AuthHardeningService._invalidate_open_tokens(db, user.id, "email_verify", ts)
        raw_token = secrets.token_urlsafe(32)
        db.add(
            VerificationToken(
                user_id=user.id,
                purpose="email_verify",
                token_hash=hash_token(raw_token),
                target=user.email,
                expires_at=ts + timedelta(minutes=EMAIL_VERIFY_TTL_MINUTES),
                created_at=ts,
            )
        )
        await db.commit()

        prof_res = await db.execute(
            select(UserProfile.preferred_language).where(UserProfile.user_id == user.id)
        )
        lang = prof_res.scalar_one_or_none() or "en"
        verify_url = build_frontend_link("/verify-email", {"token": raw_token})

        log = await EmailService.send_templated_email(
            db,
            to_email=user.email,
            template_key="auth_verification",
            context={"action_url": verify_url, "expires_in": f"{EMAIL_VERIFY_TTL_MINUTES} minutes"},
            idempotency_key=f"email-verify-{user.id}-{int(ts.timestamp())}-{secrets.token_hex(4)}",
            language=lang,
            related_entity_type="user",
            related_entity_id=str(user.id),
            provider=email_provider,
            now=ts,
        )
        return {
            "status": log.status,
            "message": "Verification email dispatched if provider accepted it.",
            "is_mock": settings.EMAIL_PROVIDER.lower() == "mock",
        }

    @staticmethod
    async def confirm_email_verification(
        db: AsyncSession, raw_token: str, now: datetime | None = None
    ) -> User:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        tok_hash = hash_token(raw_token.strip())
        res = await db.execute(
            select(VerificationToken).where(
                VerificationToken.token_hash == tok_hash,
                VerificationToken.purpose == "email_verify",
            )
        )
        record = res.scalar_one_or_none()
        if not record or record.consumed_at is not None:
            raise ValidationException("Invalid or already-used verification token.")
        exp = _ensure_utc(record.expires_at)
        if exp and exp < ts:
            raise ValidationException("Verification token has expired.")

        user_res = await db.execute(select(User).where(User.id == record.user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise NotFoundException("User not found.")

        record.consumed_at = ts
        user.is_verified = True
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def request_phone_otp(
        db: AsyncSession,
        user: User,
        phone_number: str | None = None,
        *,
        sms_provider: BaseSmsProvider | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        target_phone = (phone_number or user.phone_number or "").strip()
        if not target_phone:
            raise ValidationException("Phone number is required to send verification OTP.")

        await AuthHardeningService._invalidate_open_tokens(db, user.id, "phone_otp", ts)
        otp = f"{secrets.randbelow(1_000_000):06d}"
        db.add(
            VerificationToken(
                user_id=user.id,
                purpose="phone_otp",
                token_hash=hash_token(otp),
                target=target_phone,
                expires_at=ts + timedelta(minutes=PHONE_OTP_TTL_MINUTES),
                created_at=ts,
            )
        )
        if user.phone_number != target_phone:
            user.phone_number = target_phone
            user.phone_verified = False
        await db.commit()

        provider = sms_provider or _get_sms_provider()
        sms_res = await provider.send_sms(
            to_phone=target_phone,
            message=f"SafeHer verification OTP: {otp}. Valid for {PHONE_OTP_TTL_MINUTES} minutes. Do not share this code.",
        )
        return {
            "status": sms_res.status,
            "success": sms_res.success,
            "provider": sms_res.provider,
            "is_mock": settings.SMS_PROVIDER.lower() == "mock",
            "error_message": sms_res.error_message,
        }

    @staticmethod
    async def confirm_phone_otp(
        db: AsyncSession, user: User, otp_code: str, now: datetime | None = None
    ) -> User:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(VerificationToken)
            .where(
                VerificationToken.user_id == user.id,
                VerificationToken.purpose == "phone_otp",
                VerificationToken.consumed_at.is_(None),
            )
            .order_by(VerificationToken.created_at.desc())
        )
        record = res.scalars().first()
        if not record:
            raise ValidationException("No active phone OTP found. Please request a new code.")

        exp = _ensure_utc(record.expires_at)
        if exp and exp < ts:
            record.consumed_at = ts
            await db.commit()
            raise ValidationException("OTP has expired. Please request a new code.")

        if record.attempts >= MAX_OTP_ATTEMPTS:
            record.consumed_at = ts
            await db.commit()
            raise ValidationException("Too many invalid OTP attempts. Please request a new code.")

        provided_hash = hash_token(otp_code.strip())
        if not hmac.compare_digest(record.token_hash, provided_hash):
            record.attempts += 1
            if record.attempts >= MAX_OTP_ATTEMPTS:
                record.consumed_at = ts
            await db.commit()
            remaining = max(0, MAX_OTP_ATTEMPTS - record.attempts)
            raise ValidationException(f"Invalid OTP code. {remaining} attempt(s) remaining.")

        record.consumed_at = ts
        user.phone_verified = True
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def request_password_reset(
        db: AsyncSession,
        email: str,
        *,
        email_provider: BaseEmailProvider | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Always returns a generic message to prevent account enumeration."""
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        normalized = email.strip().lower()
        res = await db.execute(select(User).where(User.email == normalized))
        user = res.scalar_one_or_none()

        if user and user.is_active:
            await AuthHardeningService._invalidate_open_tokens(db, user.id, "password_reset", ts)
            raw_token = secrets.token_urlsafe(32)
            db.add(
                VerificationToken(
                    user_id=user.id,
                    purpose="password_reset",
                    token_hash=hash_token(raw_token),
                    target=user.email,
                    expires_at=ts + timedelta(minutes=PASSWORD_RESET_TTL_MINUTES),
                    created_at=ts,
                )
            )
            await db.commit()

            prof_res = await db.execute(
                select(UserProfile.preferred_language).where(UserProfile.user_id == user.id)
            )
            lang = prof_res.scalar_one_or_none() or "en"
            reset_url = build_frontend_link("/reset-password", {"token": raw_token})

            await EmailService.send_templated_email(
                db,
                to_email=user.email,
                template_key="password_reset",
                context={"action_url": reset_url, "expires_in": f"{PASSWORD_RESET_TTL_MINUTES} minutes"},
                idempotency_key=f"pwd-reset-{user.id}-{int(ts.timestamp())}-{secrets.token_hex(4)}",
                language=lang,
                related_entity_type="user",
                related_entity_id=str(user.id),
                provider=email_provider,
                now=ts,
            )

        return {
            "status": "accepted",
            "message": "If an account exists for that email, a password reset link has been sent.",
            "is_mock": settings.EMAIL_PROVIDER.lower() == "mock",
        }

    @staticmethod
    async def confirm_password_reset(
        db: AsyncSession,
        raw_token: str,
        new_password: str,
        now: datetime | None = None,
    ) -> None:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        tok_hash = hash_token(raw_token.strip())
        res = await db.execute(
            select(VerificationToken).where(
                VerificationToken.token_hash == tok_hash,
                VerificationToken.purpose == "password_reset",
            )
        )
        record = res.scalar_one_or_none()
        if not record or record.consumed_at is not None:
            raise ValidationException("Invalid or already-used password reset link.")
        exp = _ensure_utc(record.expires_at)
        if exp and exp < ts:
            raise ValidationException("Password reset link has expired.")

        user_res = await db.execute(select(User).where(User.id == record.user_id))
        user = user_res.scalar_one_or_none()
        if not user or not user.is_active:
            raise ValidationException("Unable to reset password for this account.")

        user.hashed_password = hash_password(new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        record.consumed_at = ts

        # Security guarantee: revoke all active sessions on password reset
        sess_res = await db.execute(
            select(AuthSession).where(
                AuthSession.user_id == user.id,
                AuthSession.is_revoked.is_(False),
            )
        )
        for s in sess_res.scalars().all():
            s.is_revoked = True

        await db.commit()

    @staticmethod
    async def list_active_sessions(
        db: AsyncSession, user_id: uuid.UUID, now: datetime | None = None
    ) -> list[AuthSession]:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.is_revoked.is_(False),
                AuthSession.expires_at > ts,
            )
            .order_by(AuthSession.created_at.desc())
        )
        return list(res.scalars().all())

    @staticmethod
    async def revoke_session(
        db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID
    ) -> None:
        res = await db.execute(
            select(AuthSession).where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
            )
        )
        sess = res.scalar_one_or_none()
        if not sess:
            raise NotFoundException("Session not found.")
        sess.is_revoked = True
        await db.commit()

    @staticmethod
    async def permanently_erase_user(
        db: AsyncSession,
        user: User,
        *,
        password: str,
        actor_id: uuid.UUID | None = None,
        reason: str = "User-requested hard erasure (DPDPA 2023)",
    ) -> str:
        if not verify_password(password, user.hashed_password):
            raise UnauthorizedException("Password confirmation is incorrect.")

        erased_ref = str(user.id)
        await db.delete(user)
        # Write anonymized audit trail (zero email/phone/name PII)
        db.add(
            AuditLog(
                actor_id=actor_id,
                action="user_hard_erased",
                target_type="user",
                target_id=erased_ref,
                reason=reason,
            )
        )
        await db.commit()
        return erased_ref

    @staticmethod
    async def purge_deactivated_users(
        db: AsyncSession,
        *,
        retention_days: int = 30,
        actor_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> dict[str, int]:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        cutoff = ts - timedelta(days=max(0, retention_days))
        res = await db.execute(
            select(User).where(
                User.is_active.is_(False),
                User.deletion_requested_at.is_not(None),
                User.deletion_requested_at <= cutoff,
            )
        )
        users_to_purge = list(res.scalars().all())
        for u in users_to_purge:
            erased_ref = str(u.id)
            await db.delete(u)
            db.add(
                AuditLog(
                    actor_id=actor_id,
                    action="user_retention_purged",
                    target_type="user",
                    target_id=erased_ref,
                    reason=f"Purged after {retention_days}-day deactivation grace window",
                )
            )
        await db.commit()
        return {"purged": len(users_to_purge)}
