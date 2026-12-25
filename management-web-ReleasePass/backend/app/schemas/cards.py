from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.models.cards import CardStatus
from app.schemas.accounts import Input
from app.schemas.inventory import Digest, View

Days = Annotated[int, Field(strict=True, ge=1, le=365)]
KeyVersion = Annotated[int, Field(ge=1)]
Signature = Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){8,80}$")]
ExpiryStatus = Literal["VALID", "EXPIRING", "EXPIRED"]


class KeyPolicy(Input):
    key_validity_days: Days


class PinPolicy(Input):
    pin_validity_days: Days


class EnrollmentInput(KeyPolicy, PinPolicy):
    user_id: str


class EnrollmentView(View):
    id: str
    user_id: str
    card_id: str = Field(description="System serial RP-YYYYA-0001; legacy UUIDs remain valid.")
    nonce: str
    expires_at: int


class EnrollmentProof(Input):
    public_key_hex: Annotated[str, StringConstraints(pattern=r"^04[a-fA-F0-9]{128}$")]
    proof_signature_hex: Signature


class SignedCounter(Input):
    key_version: KeyVersion
    sign_counter: Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,19})$")]
    signature_hex: Signature

    @field_validator("sign_counter")
    @classmethod
    def uint64(cls, value: str) -> str:
        if int(value) >= 2**64:
            raise ValueError("Counter exceeds uint64")
        return value


class ReceiptInput(SignedCounter):
    descriptor_hash: Digest


class ArchiveInput(Input):
    receipts: list[ReceiptInput] = Field(min_length=1, max_length=32)


class RevocationSync(Input):
    expected_version: Annotated[int, Field(ge=1)]
    key_version: KeyVersion
    signature_hex: Signature


class CardView(View):
    id: str = Field(description="Immutable card serial; existing cards may retain a UUID.")
    owner_id: str
    status: CardStatus
    version: int
    revoked_at: int | None
    revoked_reason: str | None
    revocation_synced_to_card_at: int | None
    key_version: int
    fingerprint: Digest
    key_validity_days: int
    pin_validity_days: int
    key_status: ExpiryStatus
    pin_status: ExpiryStatus
    key_expires_at: int
    pin_expires_at: int
    pin_changed_at: int
    last_sign_counter: str


class CardRegistryItem(CardView):
    owner_username: str
    owner_display_name: str


class CardKeyView(View):
    card_id: str
    key_version: int
    public_key_hex: str
    fingerprint: Digest
    valid_from: int
    expires_at: int


class ProfileView(View):
    display_name: str
    employee_code: str
    email: str | None
    department: str | None
    card_id: str | None
    profile_version: int
    synced_at: int | None
    job_title: str | None = None
    photo_sha256: Digest | None = None
    photo_content_type: Literal["image/jpeg", "image/png"] | None = None
    card_status: CardStatus | None = None


class ReceiptView(View):
    id: str
    card_id: str
    key_version: int
    descriptor_hash: Digest
    sign_counter: str
    signature_hex: str
    archived_at: int


class ReceiptPage(BaseModel):
    items: list[ReceiptView]
    offset: int
    limit: int
    total: int
