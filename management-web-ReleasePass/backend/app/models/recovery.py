from typing import Literal

from sqlalchemy import BigInteger, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import new_id
from app.models.foundation import Base
from app.security.fields import EncryptedText


class RecoverySecret(Base):
    __tablename__ = "recovery_secrets"
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id"), primary_key=True)
    public_key_hex: Mapped[str] = mapped_column(String(518))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    version: Mapped[int] = mapped_column(default=0)
    provisioned: Mapped[bool] = mapped_column(default=False)


class RecoveryRequest(Base):
    __tablename__ = "pin_recovery_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(EncryptedText("pin_recovery.reason"))
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    operation_id: Mapped[str | None] = mapped_column(ForeignKey("oracle_operations.id"))
    purpose: Mapped[Literal["PIN_RESET", "PIN_UNLOCK"]] = mapped_column(
        String(16), default="PIN_RESET", server_default="PIN_RESET"
    )
