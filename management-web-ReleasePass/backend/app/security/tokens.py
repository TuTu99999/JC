from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from re import fullmatch
from time import time
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError, ErrorCode
from app.models.accounts import LoginSession, User
from app.security.policy import Action, require_system_capability

bearer = HTTPBearer(auto_error=False)
Database = Annotated[Session, Depends(get_session)]


def token_hash(token: str) -> bytes:
    return sha256(token.encode()).digest()


def auth_invalid() -> ApiError:
    return ApiError(401, ErrorCode.AUTH_INVALID, "Invalid credentials or expired session.")


@dataclass(frozen=True)
class Identity:
    user: User
    session: LoginSession


def authenticate(
    db: Database,
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Identity:
    if credentials is None:
        raise auth_invalid()
    identity = identity_for_token(db, credentials.credentials)
    if identity.user.card_activation_required and not identity.user.is_admin:
        path = request.url.path
        allowed = (
            (
                path in {"/me", "/auth/logout", "/auth/session", "/me/cards", "/oracle/me"}
                and request.method in {"GET", "POST"}
            )
            or (path == "/oracle/pin-recovery-requests" and request.method == "GET")
            or (
                fullmatch(
                    r"/oracle/cards/[^/]+/(?:pin-recovery-requests|recovery-capability)", path
                )
                and request.method in {"GET", "POST"}
            )
            or (
                fullmatch(r"/oracle/pin-recovery-requests/[^/]+/open", path)
                and request.method == "POST"
            )
            or (
                fullmatch(r"/oracle/pin-resets/[^/]+(?:/(?:ticket|complete|replay-ticket))?", path)
                and request.method in {"GET", "POST"}
            )
            or (path == "/notifications" and request.method == "GET")
            or (fullmatch(r"/notifications/[^/]+/read", path) and request.method == "POST")
            or (fullmatch(r"/(?:oracle/)?cards/[^/]+", path) and request.method == "GET")
            or (
                fullmatch(r"/oracle/cards/[^/]+/pin-state-challenges(?:/[^/]+/complete)?", path)
                and request.method == "POST"
            )
            # Self-enrollment: the user writes their own profile and PIN onto a new card.
            or (
                fullmatch(
                    r"/cards/enrollments|/oracle/cards/enrollments/[^/]+/(?:prepare|profile|complete)",
                    path,
                )
                and request.method == "POST"
            )
        )
        if not allowed:
            raise ApiError(
                403, ErrorCode.PIN_ACTIVATION_REQUIRED, "Change the initial card PIN first."
            )
    return identity


def identity_for_token(db: Session, token: str) -> Identity:
    row = db.execute(
        select(User, LoginSession)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > int(time()),
            User.active.is_(True),
            User.archived_at.is_(None),
        )
    ).one_or_none()
    if row is None:
        raise auth_invalid()
    return Identity(row[0], row[1])


Authenticated = Annotated[Identity, Depends(authenticate)]


def system_admin(action: Action) -> Callable[[Identity], User]:
    def authorize(identity: Authenticated) -> User:
        require_system_capability(identity.user, action)
        return identity.user

    return authorize


def card_enroller(identity: Authenticated) -> User:
    # A new Developer/Approver issues their own first card; each enrollment
    # endpoint still checks Enrollment.admin_id == caller (the opener).
    if identity.user.is_admin:
        require_system_capability(identity.user, Action.ADMIN_CARDS)
    return identity.user


CardEnroller = Annotated[User, Depends(card_enroller)]
ManageUsers = Annotated[User, Depends(system_admin(Action.ADMIN_USERS))]
ManageProjects = Annotated[User, Depends(system_admin(Action.ADMIN_PROJECTS))]
ManageEnvironments = Annotated[User, Depends(system_admin(Action.ADMIN_ENVIRONMENTS))]
ManageCards = Annotated[User, Depends(system_admin(Action.ADMIN_CARDS))]
ManageQuota = Annotated[User, Depends(system_admin(Action.ADMIN_QUOTA))]
ManageReleaseControl = Annotated[User, Depends(system_admin(Action.ADMIN_RELEASE_CONTROL))]
ReadAudit = Annotated[User, Depends(system_admin(Action.ADMIN_AUDIT))]
EmergencyRevoke = Annotated[User, Depends(system_admin(Action.ADMIN_EMERGENCY_REVOKE))]
MarkUnknown = Annotated[User, Depends(system_admin(Action.ADMIN_MARK_UNKNOWN))]
