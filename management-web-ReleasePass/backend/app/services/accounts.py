from secrets import token_urlsafe
from time import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError, ErrorCode, FieldError
from app.models.accounts import LoginAttempt, LoginSession, User
from app.schemas.accounts import Credentials, LoginResult, PasswordChange
from app.security.tokens import Identity, auth_invalid, token_hash
from app.services.audit import record_audit

passwords = PasswordHasher()
dummy_hash = passwords.hash(token_urlsafe(32))
LOGIN_WINDOW = 900
LOGIN_LIMIT = 5


def audit(
    db: Session,
    request: Request,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str,
    project_id: str | None = None,
    payload: dict[str, object] | None = None,
) -> None:
    settings: Settings = request.app.state.settings
    record_audit(
        db,
        settings.audit_key_bytes,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        project_id=project_id,
        correlation_id=request.state.correlation_id,
        payload=payload or {},
    )


def check_login_attempt(db: Session, request: Request, username: str) -> LoginAttempt:
    now = int(time())
    ip = request.client.host if request.client else "unknown"
    key = (username, ip)
    db.execute(
        insert(LoginAttempt)
        .values(username=username, ip_address=ip, failures=0, window_started_at=now)
        .on_conflict_do_nothing()
    )
    attempt = db.get_one(LoginAttempt, key, with_for_update=True)
    now = int(time())
    if now >= attempt.window_started_at + LOGIN_WINDOW:
        attempt.window_started_at = now
        attempt.failures = 0
    if attempt.failures >= LOGIN_LIMIT:
        raise ApiError(
            429,
            ErrorCode.LOGIN_RATE_LIMITED,
            "Too many login attempts.",
            headers={"Retry-After": str(attempt.window_started_at + LOGIN_WINDOW - now)},
        )
    return attempt


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return passwords.verify(password_hash, password)
    except VerificationError:
        return False


def login(db: Session, request: Request, body: Credentials) -> LoginResult:
    attempt = check_login_attempt(db, request, body.username)
    user = db.scalar(select(User).where(User.username == body.username).with_for_update())
    valid = verify_password(
        user.password_hash if user else dummy_hash, body.password.get_secret_value()
    )
    if user is None or not user.active or user.archived_at is not None or not valid:
        attempt.failures += 1
        audit(db, request, "anonymous", "auth.login_failed", "user", user.id if user else "unknown")
        db.commit()
        raise auth_invalid()
    db.delete(attempt)
    settings: Settings = request.app.state.settings
    token = token_urlsafe(32)
    session = LoginSession(
        user_id=user.id,
        token_hash=token_hash(token),
        expires_at=int(time()) + settings.token_ttl_seconds,
    )
    db.add(session)
    db.flush()
    audit(db, request, user.id, "auth.login", "session", session.id)
    db.commit()
    return LoginResult(token=token, expires_at=session.expires_at)


def change_password(
    db: Session, request: Request, identity: Identity, body: PasswordChange
) -> None:
    user, session = identity.user, identity.session
    attempt = check_login_attempt(db, request, user.username)
    db.refresh(user, with_for_update=True)
    db.refresh(session)
    if not user.active or session.revoked_at is not None or session.expires_at <= int(time()):
        raise auth_invalid()

    current = body.current_password.get_secret_value()
    new = body.new_password.get_secret_value()
    if not verify_password(user.password_hash, current):
        attempt.failures += 1
        audit(db, request, user.id, "auth.change_password_failed", "user", user.id)
        # Persist the rate-limit failure even though the mutation raises an HTTP error.
        db.commit()
        raise ApiError(400, ErrorCode.PASSWORD_INVALID, "Current password is incorrect.")
    if current == new:
        message = "New password must differ from current password."
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            message,
            field_errors=[FieldError(field="new_password", message=message)],
        )

    db.delete(attempt)
    user.password_hash = passwords.hash(new)
    db.execute(
        update(LoginSession)
        .where(
            LoginSession.user_id == user.id,
            LoginSession.id != session.id,
            LoginSession.revoked_at.is_(None),
        )
        .values(revoked_at=int(time()))
    )
    audit(db, request, user.id, "auth.change_password", "user", user.id)
