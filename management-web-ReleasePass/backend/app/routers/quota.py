from time import time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import BigInteger, ColumnElement, String, and_, case, func, or_, select
from sqlalchemy.orm import aliased

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.approvals import Challenge
from app.models.cards import CardStatus, Profile
from app.models.quota import GrantStatus, QuotaControl, QuotaGrant, QuotaTransaction
from app.models.releases import ReleaseRequest
from app.routers.deployments import settings_for
from app.routers.inventory import Key, body_hash, check_version, json_response
from app.schemas.quota import (
    BalanceReceipt,
    CancelGrant,
    ClaimInput,
    ConfirmReconciliation,
    GrantInput,
    GrantListItem,
    GrantListPage,
    GrantReceipt,
    GrantView,
    LedgerFilters,
    Page,
    QuotaView,
    ReconciliationView,
    TicketView,
    TransactionPublic,
    TransactionView,
)
from app.security.policy import is_approver, require_grant_claim, require_project_read
from app.security.tokens import Authenticated, Database, ManageQuota
from app.services.accounts import audit
from app.services.cards import get_card
from app.services.quota import (
    CLAIMING,
    accept_ticket,
    apply_spend,
    assert_grant_open,
    grant_view,
    issue_ticket,
    own_quota_card,
    quota_view,
    require_operational,
)

router = APIRouter()


def grant_or_404(db: Database, grant_id: str) -> QuotaGrant:
    grant = db.get(QuotaGrant, grant_id)
    if grant is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Grant not found.")
    return grant


@router.get("/me/quota")
def me_quota(db: Database, identity: Authenticated) -> QuotaView:
    return quota_view(db, own_quota_card(db, identity.user.id))


@router.get("/cards/{card_id}/quota")
def card_quota(db: Database, identity: Authenticated, card_id: str) -> QuotaView:
    return quota_view(db, get_card(db, identity.user, card_id))


def effective_grant_state(now: int) -> ColumnElement[str]:
    return case(
        (
            and_(
                QuotaGrant.status == GrantStatus.PENDING_ACCEPTANCE,
                QuotaGrant.claim_expires_at <= now,
            ),
            GrantStatus.EXPIRED.value,
        ),
        (
            and_(
                QuotaGrant.status == GrantStatus.CLAIMING,
                QuotaGrant.ticket["expires_at"].astext.cast(BigInteger) <= now,
            ),
            GrantStatus.PENDING_RECONCILIATION.value,
        ),
        else_=QuotaGrant.status.cast(String),
    )


def grant_list(
    db: Database,
    status: GrantStatus | None,
    *,
    owner_id: str | None = None,
    card_id: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[GrantListItem], int]:
    creator = aliased(User)
    state = effective_grant_state(int(time()))
    statement = (
        select(
            QuotaGrant,
            User.username,
            Profile.display_name,
            creator.username,
            state,
        )
        .join(User, User.id == QuotaGrant.owner_id)
        .outerjoin(Profile, Profile.user_id == User.id)
        .join(creator, creator.id == QuotaGrant.granted_by)
    )
    if owner_id is not None:
        statement = statement.where(QuotaGrant.owner_id == owner_id)
    if card_id is not None:
        statement = statement.where(QuotaGrant.card_id == card_id)
    if status is not None:
        statement = statement.where(state == status.value)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) if limit else 0
    rows = db.execute(
        statement.order_by(QuotaGrant.created_at.desc(), QuotaGrant.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [
        GrantListItem(
            **GrantView.model_validate(grant).model_dump(exclude={"status"}),
            status=GrantStatus(effective_status),
            owner_username=username,
            owner_display_name=display_name or username,
            granted_by_username=creator_username,
        )
        for grant, username, display_name, creator_username, effective_status in rows
    ]
    return items, total or 0


@router.get("/quota-grants")
def admin_grants(
    db: Database,
    admin: ManageQuota,
    status: GrantStatus | None = None,
    card_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GrantListPage:
    items, total = grant_list(db, status, card_id=card_id, limit=limit, offset=offset)
    return GrantListPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/me/quota-grants")
def me_grants(
    db: Database,
    identity: Authenticated,
    status: GrantStatus | None = None,
) -> list[GrantListItem]:
    items, _ = grant_list(db, status, owner_id=identity.user.id)
    return items


@router.post("/cards/{card_id}/quota-grants", response_model=GrantView)
def create_grant(
    db: Database,
    admin: ManageQuota,
    key: Key,
    request: Request,
    card_id: str,
    body: GrantInput,
) -> Response:
    card = get_card(db, admin, card_id)

    def operation() -> Response:
        db.refresh(card, with_for_update=True)
        owner = db.get(User, card.owner_id, with_for_update=True)
        if owner is None or not is_approver(db, owner):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Quota requires an active Approver.")
        require_operational(db, card)
        if card.status != CardStatus.ACTIVE:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card is not active.")
        now = int(time())
        if body.claim_expires_at <= now:
            raise ApiError(409, ErrorCode.GRANT_EXPIRED, "Grant expiry must be in the future.")
        grant = QuotaGrant(
            card_id=card.id,
            owner_id=card.owner_id,
            granted_by=admin.id,
            amount=body.amount,
            reason=body.reason,
            claim_expires_at=body.claim_expires_at,
            created_at=now,
            status=GrantStatus.PENDING_ACCEPTANCE,
        )
        db.add(grant)
        db.flush()
        audit(
            db,
            request,
            admin.id,
            "quota.grant.create",
            "quota_grant",
            grant.id,
            payload={"card_id": card.id, "amount": body.amount},
        )
        return json_response(grant_view(grant))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.get("/cards/{card_id}/quota-grants")
def list_grants(
    db: Database,
    identity: Authenticated,
    card_id: str,
    status: GrantStatus | None = None,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Page[GrantView]:
    get_card(db, identity.user, card_id)
    query = select(QuotaGrant).where(QuotaGrant.card_id == card_id)
    if status is not None:
        query = query.where(effective_grant_state(int(time())) == status.value)
    if cursor is not None:
        previous = db.scalar(query.where(QuotaGrant.id == str(cursor)))
        if previous is None:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid grant cursor.")
        query = query.where(
            or_(
                QuotaGrant.created_at < previous.created_at,
                and_(QuotaGrant.created_at == previous.created_at, QuotaGrant.id < previous.id),
            )
        )
    rows = list(
        db.scalars(
            query.order_by(QuotaGrant.created_at.desc(), QuotaGrant.id.desc()).limit(limit + 1)
        )
    )
    return Page[GrantView](
        items=[grant_view(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.post("/quota-grants/{grant_id}/cancel", response_model=GrantView)
def cancel_grant(
    db: Database,
    admin: ManageQuota,
    key: Key,
    request: Request,
    grant_id: str,
    body: CancelGrant,
) -> Response:
    grant = grant_or_404(db, grant_id)
    card = get_card(db, admin, grant.card_id)

    def operation() -> Response:
        db.refresh(card, with_for_update=True)
        db.refresh(grant, with_for_update=True)
        assert_grant_open(grant)
        check_version(grant.version, body.expected_version)
        if grant.status != GrantStatus.PENDING_ACCEPTANCE:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Grant acceptance has already started.")
        grant.status = GrantStatus.CANCELLED
        grant.version += 1
        grant.cancellation_reason = body.reason
        audit(
            db,
            request,
            admin.id,
            "quota.grant.cancel",
            "quota_grant",
            grant.id,
            payload={"reason": body.reason},
        )
        return json_response(grant_view(grant))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.post("/quota-grants/{grant_id}/claim", response_model=TicketView)
def claim_grant(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    grant_id: str,
    body: ClaimInput,
) -> Response:
    grant = grant_or_404(db, grant_id)
    card = get_card(db, identity.user, grant.card_id, owner_only=True)
    require_grant_claim(db, identity.user, grant, card, body.card_id)

    def operation() -> Response:
        db.refresh(identity.user, with_for_update=True)
        db.refresh(card, with_for_update=True)
        db.refresh(grant, with_for_update=True)
        require_grant_claim(db, identity.user, grant, card, body.card_id)
        if card.status != CardStatus.ACTIVE and grant.status not in CLAIMING:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card is not active.")
        result = issue_ticket(db, settings_for(request), grant, card)
        audit(
            db,
            request,
            identity.user.id,
            "quota.grant.claim",
            "quota_grant",
            grant.id,
            payload={"operation_id": grant.operation_id},
        )
        return json_response(result)

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/quota-grants/{grant_id}/complete", response_model=TransactionView)
def complete_grant(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    grant_id: str,
    body: GrantReceipt,
) -> Response:
    grant = grant_or_404(db, grant_id)
    card = get_card(db, identity.user, grant.card_id, owner_only=True)
    require_grant_claim(db, identity.user, grant, card, body.card_id)

    def operation() -> Response:
        db.refresh(identity.user, with_for_update=True)
        db.refresh(card, with_for_update=True)
        db.refresh(grant, with_for_update=True)
        require_grant_claim(db, identity.user, grant, card, body.card_id)
        row = accept_ticket(db, settings_for(request), grant, card, body)
        audit(
            db,
            request,
            identity.user.id,
            "quota.grant.accept",
            "quota_grant",
            grant.id,
            payload={"operation_id": row.operation_id},
        )
        return json_response(TransactionView.model_validate(row))

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


def ledger_rows(
    db: Database,
    filters: LedgerFilters,
    *,
    owner_id: str | None = None,
    card_id: str | None = None,
    project_id: str | None = None,
) -> tuple[list[QuotaTransaction], str | None]:
    query = select(QuotaTransaction)
    for column, value in (
        (QuotaTransaction.owner_id, owner_id),
        (QuotaTransaction.card_id, card_id),
        (QuotaTransaction.project_id, project_id),
        (QuotaTransaction.card_id, filters.card_id),
        (QuotaTransaction.type, filters.type),
        (QuotaTransaction.status, filters.status),
    ):
        if value is not None:
            query = query.where(column == value)
    if filters.from_time is not None:
        query = query.where(QuotaTransaction.created_at >= filters.from_time)
    if filters.to is not None:
        query = query.where(QuotaTransaction.created_at <= filters.to)
    if filters.cursor is not None:
        previous = db.scalar(query.where(QuotaTransaction.transaction_id == filters.cursor))
        if previous is None:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid ledger cursor.")
        query = query.where(
            or_(
                QuotaTransaction.created_at < previous.created_at,
                and_(
                    QuotaTransaction.created_at == previous.created_at,
                    QuotaTransaction.transaction_id < previous.transaction_id,
                ),
            )
        )
    rows = list(
        db.scalars(
            query.order_by(
                QuotaTransaction.created_at.desc(),
                QuotaTransaction.transaction_id.desc(),
            ).limit(filters.limit + 1)
        )
    )
    cursor = rows[filters.limit - 1].transaction_id if len(rows) > filters.limit else None
    return rows[: filters.limit], cursor


@router.get("/me/quota-transactions")
def owner_ledger(
    db: Database,
    identity: Authenticated,
    filters: Annotated[LedgerFilters, Query()],
) -> Page[TransactionView]:
    rows, cursor = ledger_rows(db, filters, owner_id=identity.user.id)
    return Page[TransactionView](
        items=[TransactionView.model_validate(row) for row in rows],
        next_cursor=cursor,
    )


@router.get("/cards/{card_id}/quota-transactions")
def card_ledger(
    db: Database,
    identity: Authenticated,
    card_id: str,
    filters: Annotated[LedgerFilters, Query()],
) -> Page[TransactionView]:
    get_card(db, identity.user, card_id)
    rows, cursor = ledger_rows(db, filters, card_id=card_id)
    return Page[TransactionView](
        items=[TransactionView.model_validate(row) for row in rows],
        next_cursor=cursor,
    )


@router.get("/projects/{project_id}/quota-transactions")
def project_ledger(
    db: Database,
    identity: Authenticated,
    project_id: str,
    filters: Annotated[LedgerFilters, Query()],
) -> Page[TransactionPublic]:
    require_project_read(db, identity.user, project_id)
    rows, cursor = ledger_rows(db, filters, project_id=project_id)
    return Page[TransactionPublic](
        items=[TransactionPublic.model_validate(row) for row in rows],
        next_cursor=cursor,
    )


@router.post("/signing-challenges/{challenge_id}/quota-reconcile", response_model=TransactionView)
def reconcile_spend(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    challenge_id: str,
    body: BalanceReceipt,
) -> Response:
    challenge = db.get(Challenge, challenge_id)
    if challenge is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Signing challenge not found.")
    card = get_card(db, identity.user, challenge.card_id, owner_only=True)
    release = db.get_one(ReleaseRequest, challenge.request_id)

    def operation() -> Response:
        db.refresh(challenge, with_for_update=True)
        db.refresh(card, with_for_update=True)
        row = db.scalar(
            select(QuotaTransaction).where(
                QuotaTransaction.operation_id == challenge.id,
            )
        )
        if row is None:
            row = apply_spend(db, card, challenge, release, body, reconciliation=True)
            challenge.invalidated_at = int(time())
            challenge.accepted_counter = body.sign_counter
            card.version += 1
            audit(
                db,
                request,
                identity.user.id,
                "quota.spend.reconcile",
                "quota_transaction",
                row.transaction_id,
                release.project_id,
            )
        elif (
            row.signature_hex != body.signature_hex.lower()
            or row.sign_counter != body.sign_counter
            or row.operation_id != body.operation_id
            or row.balance_before != body.balance_before
            or row.balance_after != body.balance_after
        ):
            raise ApiError(409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Spend receipt differs.")
        return json_response(TransactionView.model_validate(row))

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.get("/quota-reconciliation")
def reconciliation_status(db: Database, admin: ManageQuota) -> ReconciliationView:
    return ReconciliationView.model_validate(db.get_one(QuotaControl, 1))


@router.post("/quota-reconciliation/confirm", response_model=ReconciliationView)
def confirm_reconciliation(
    db: Database,
    admin: ManageQuota,
    key: Key,
    request: Request,
    body: ConfirmReconciliation,
) -> Response:
    def operation() -> Response:
        state = db.get_one(QuotaControl, 1, with_for_update=True)
        check_version(state.version, body.expected_version)
        if not state.reconciliation_required:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Reconciliation is not pending.")
        state.reconciliation_required = False
        state.version += 1
        audit(
            db,
            request,
            admin.id,
            "quota.reconciliation.confirm",
            "quota_control",
            "1",
            payload={"reason": body.reason, "version": state.version},
        )
        return json_response(ReconciliationView.model_validate(state))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)
