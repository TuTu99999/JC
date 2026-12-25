"""Durable read-only multi-agent investigations, isolated from release authorization."""

from alembic import op

from app.models.diagnostics import (
    DiagnosticAgentRun,
    DiagnosticCase,
    DiagnosticCollectionTask,
    DiagnosticEvidence,
    DiagnosticToolCall,
)

revision = "0023"
down_revision = "0022"


def upgrade():
    for model in (
        DiagnosticCase,
        DiagnosticAgentRun,
        DiagnosticEvidence,
        DiagnosticToolCall,
        DiagnosticCollectionTask,
    ):
        model.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Diagnostic evidence must not be removed implicitly")
