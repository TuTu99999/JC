from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.models.quota import GrantStatus, TransactionStatus, TransactionType
from app.schemas.accounts import Input
from app.schemas.cards import SignedCounter
from app.schemas.inventory import Digest, ExpectedVersion, View
from app.schemas.releases import Reason

Decimal = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,19})$")]
CardState = Literal["SYNCED", "PENDING_RECONCILIATION"]
UINT64_MAX = (1 << 64) - 1


class QuotaView(View):
    card_id: str
    balance: Decimal
    as_of: int
    pending_transactions: int
    sync_status: CardState


class ReconciliationView(View):
    reconciliation_required: bool
    version: int


class ConfirmReconciliation(ExpectedVersion):
    reason: Reason


class GrantInput(Input):
    amount: Decimal
    reason: Reason
    claim_expires_at: int

    @field_validator("amount")
    @classmethod
    def positive_uint64(cls, value: str) -> str:
        if not 1 <= int(value) <= UINT64_MAX:
            raise ValueError("Amount must be a positive uint64")
        return value


class CancelGrant(ExpectedVersion):
    reason: Reason


class GrantView(View):
    id: str
    card_id: str
    owner_id: str
    granted_by: str
    amount: Decimal
    reason: str
    claim_expires_at: int
    created_at: int
    accepted_at: int | None
    status: GrantStatus
    version: int
    operation_id: str | None


class GrantListItem(GrantView):
    owner_username: str
    owner_display_name: str
    granted_by_username: str


class GrantListPage(View):
    items: list[GrantListItem]
    total: int
    limit: int
    offset: int


class ClaimInput(Input):
    card_id: str


class GrantTicket(View):
    domain: Literal["releasepass.quota.grant-ticket.v1"]
    grant_id: str
    operation_id: str
    card_id: str
    owner_id: str
    key_version: int
    amount: Decimal
    balance_before: Decimal
    counter_before: Decimal
    nonce: str
    issued_at: int
    expires_at: int


class TicketView(View):
    ticket: GrantTicket
    ticket_hash: Digest
    ticket_signature_hex: str
    ticket_public_key_hex: str


class BalanceReceipt(SignedCounter):
    operation_id: str
    balance_before: Decimal
    balance_after: Decimal

    @field_validator("balance_before", "balance_after")
    @classmethod
    def uint64_balance(cls, value: str) -> str:
        if int(value) > UINT64_MAX:
            raise ValueError("Balance exceeds uint64")
        return value


class GrantReceipt(BalanceReceipt):
    card_id: str


class TransactionPublic(View):
    transaction_id: str
    type: TransactionType
    card_id: str
    owner_id: str
    granted_by: str | None
    project_id: str | None
    request_id: str | None
    revision: int | None
    decision: Literal["RELEASE", "ROLLBACK"] | None
    delta: str
    grant_id: str | None
    operation_id: str
    key_version: int
    sign_counter: Decimal
    created_at: int
    status: TransactionStatus
    descriptor_hash: Digest
    signature_hex: str


class TransactionView(TransactionPublic):
    balance_before: Decimal
    balance_after: Decimal


class Page[T](View):
    items: list[T]
    next_cursor: str | None


class LedgerFilters(View):
    card_id: str | None = None
    type: TransactionType | None = None
    status: TransactionStatus | None = None
    from_time: int | None = Field(default=None, alias="from")
    to: int | None = None
    cursor: str | None = None
    limit: int = Field(default=50, ge=1, le=100)
