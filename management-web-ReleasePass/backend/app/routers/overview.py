"""Small, read-only system summary for the administrator dashboard."""

from time import time

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_, select

from app.models.accounts import Membership, Project, User
from app.models.cards import Card, CardKey, CardStatus, Enrollment, Profile
from app.models.foundation import AuditEvent
from app.models.recovery import RecoveryRequest
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest
from app.security.tokens import Database, ReadAudit

router = APIRouter(tags=["Administration"])
WARNING_DAYS = 14
LIST_LIMIT = 5
# Per-APDU and read-receipt events stay in the full audit log but drown the dashboard.
ROUTINE_ACTIONS = (
    "auth.login",
    "auth.logout",
    "notification.read",
    "oracle.operation.grant",
    "oracle.auth.challenge",
    "oracle.auth.complete",
    "oracle.pin.challenge",
    "oracle.pin.proof",
    "oracle.session.end",
    "oracle.decision.ticket",
    "oracle.receipt.record",
)


class OverviewActivity(BaseModel):
    id: int
    action: str
    actor: str
    actor_username: str
    entity_type: str
    entity_id: str
    created_at: int


class OverviewRecovery(BaseModel):
    id: str
    card_id: str
    owner_username: str
    created_at: int


class OverviewAccounts(BaseModel):
    count: int
    usernames: list[str]


class OverviewSelfIssued(BaseModel):
    card_id: str
    owner_username: str
    display_name: str | None
    employee_code: str | None
    has_photo: bool
    issued_at: int


class OverviewDeployments(BaseModel):
    project_id: str
    project_name: str
    unknown: int
    started: int


class AdminOverview(BaseModel):
    pending_unlock: int = 0
    unlock_requests: list[OverviewRecovery] = []
    users: int
    active_users: int
    projects: int
    active_cards: int
    warning_cards: int
    pin_warnings: int
    key_warnings: int
    pending_recovery: int
    recovery_requests: list[OverviewRecovery]
    without_role: OverviewAccounts
    without_card: OverviewAccounts
    self_issued: list[OverviewSelfIssued]
    deployments: list[OverviewDeployments]
    warning_before: int
    checked_at: int
    recent_activity: list[OverviewActivity]


@router.get("/admin/overview", response_model=AdminOverview)
def overview(db: Database, admin: ReadAudit) -> AdminOverview:
    current = int(time())
    before = current + WARNING_DAYS * 86400
    counts = db.execute(
        select(func.count(User.id), func.count(User.id).filter(User.active.is_(True))).where(
            User.archived_at.is_(None)
        )
    ).one()
    active = Card.status == CardStatus.ACTIVE
    pin = Card.pin_expires_at <= before
    key = or_(CardKey.expires_at <= before, CardKey.card_id.is_(None))
    cards = db.execute(
        select(
            func.count(Card.id).filter(active),
            func.count(Card.id).filter(active & or_(pin, key)),
            func.count(Card.id).filter(active & pin),
            func.count(Card.id).filter(active & key),
        ).outerjoin(
            CardKey, (CardKey.card_id == Card.id) & (CardKey.key_version == Card.key_version)
        )
    ).one()

    # A locked card is only visible to the backend once its owner asks for recovery:
    # PIN attempts stay on the card.
    pending = (RecoveryRequest.status == "PENDING") & (RecoveryRequest.expires_at > current)
    recoveries = db.execute(
        select(RecoveryRequest, User.username)
        .join(User, User.id == RecoveryRequest.owner_id)
        .where(pending)
        .order_by(RecoveryRequest.created_at)
    ).all()

    people = User.active.is_(True) & User.archived_at.is_(None) & User.is_admin.is_(False)
    members = select(Membership.user_id)

    def accounts(condition: ColumnElement[bool]) -> OverviewAccounts:
        names = db.scalars(
            select(User.username).where(people, condition).order_by(User.username)
        ).all()
        return OverviewAccounts(count=len(names), usernames=list(names[:LIST_LIMIT]))

    self_issued = db.execute(
        select(Enrollment, User.username, Profile)
        .join(Card, (Card.id == Enrollment.card_id) & active)
        .join(User, User.id == Enrollment.user_id)
        .outerjoin(Profile, Profile.user_id == Enrollment.user_id)
        .where(
            Enrollment.completed_at >= current - WARNING_DAYS * 86400,
        )
        .order_by(Enrollment.completed_at.desc())
        .limit(LIST_LIMIT + 1)
    ).all()

    unknown = Deployment.status == DeploymentStatus.UNKNOWN
    started = Deployment.status == DeploymentStatus.STARTED
    deployments = db.execute(
        select(
            Project.id,
            Project.name,
            func.count(Deployment.id).filter(unknown),
            func.count(Deployment.id).filter(started),
        )
        .join(ReleaseRequest, ReleaseRequest.project_id == Project.id)
        .join(Deployment, Deployment.request_id == ReleaseRequest.id)
        .where(or_(unknown, started))
        .group_by(Project.id, Project.name)
        .order_by(Project.name)
    ).all()

    events = db.execute(
        select(AuditEvent, func.coalesce(User.username, AuditEvent.actor))
        .outerjoin(User, User.id == AuditEvent.actor)
        .where(AuditEvent.action.not_in(ROUTINE_ACTIONS))
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(LIST_LIMIT)
    ).all()
    return AdminOverview(
        users=counts[0],
        active_users=counts[1],
        projects=db.scalar(select(func.count(Project.id))) or 0,
        active_cards=cards[0],
        warning_cards=cards[1],
        pin_warnings=cards[2],
        key_warnings=cards[3],
        pending_recovery=sum(row.purpose == "PIN_RESET" for row, _ in recoveries),
        pending_unlock=sum(row.purpose == "PIN_UNLOCK" for row, _ in recoveries),
        unlock_requests=[
            OverviewRecovery(
                id=row.id, card_id=row.card_id, owner_username=name, created_at=row.created_at
            )
            for row, name in recoveries
            if row.purpose == "PIN_UNLOCK"
        ][:LIST_LIMIT],
        recovery_requests=[
            OverviewRecovery(
                id=row.id, card_id=row.card_id, owner_username=name, created_at=row.created_at
            )
            for row, name in recoveries
            if row.purpose == "PIN_RESET"
        ][:LIST_LIMIT],
        without_role=accounts(User.id.not_in(members)),
        without_card=accounts(
            User.id.in_(members) & User.id.not_in(select(Card.owner_id).where(active))
        ),
        self_issued=[
            OverviewSelfIssued(
                card_id=row.card_id,
                owner_username=name,
                display_name=profile.display_name if profile else None,
                employee_code=profile.employee_code if profile else None,
                has_photo=bool(profile and profile.photo),
                issued_at=row.completed_at or 0,
            )
            for row, name, profile in self_issued[:LIST_LIMIT]
        ],
        deployments=[
            OverviewDeployments(
                project_id=pid, project_name=name, unknown=unknown_count, started=started_count
            )
            for pid, name, unknown_count, started_count in deployments
        ],
        warning_before=before,
        checked_at=current,
        recent_activity=[
            OverviewActivity(
                id=event.id,
                action=event.action,
                actor=event.actor,
                actor_username=username,
                entity_type=event.entity_type,
                entity_id=event.entity_id,
                created_at=event.created_at,
            )
            for event, username in events
        ],
    )
