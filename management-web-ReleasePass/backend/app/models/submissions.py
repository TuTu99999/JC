"""Developer confirmations are evidence, never Approver approvals."""

from sqlalchemy import BigInteger, ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.foundation import Base


class DeveloperSubmission(Base):
    __tablename__ = "developer_submissions"
    __table_args__ = (UniqueConstraint("request_id", "revision"),)

    operation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("release_requests.id"), index=True)
    revision: Mapped[int]
    developer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id"))
    key_version: Mapped[int]
    descriptor_hash: Mapped[str] = mapped_column(String(64))
    # Authenticated encrypted descriptor, ticket, authority signature and card signature.
    evidence: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    confirmed_at: Mapped[int] = mapped_column(BigInteger)
