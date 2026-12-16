"""Unique audit_logs.prev_hash, so concurrent appends cannot fork the chain.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    forks = op.get_bind().execute(sa.text(
        "SELECT prev_hash, COUNT(*) FROM audit_logs WHERE prev_hash IS NOT NULL "
        "GROUP BY prev_hash HAVING COUNT(*) > 1")).fetchall()
    if forks:
        raise RuntimeError(
            f"The audit log is forked: {len(forks)} entries share a predecessor "
            f"(e.g. prev_hash {forks[0][0]!r}), from concurrent writes before this fix. "
            "Export the audit log (GET /audit/export) to keep it, then clear audit_logs "
            "and start again.")
    op.create_index("ix_audit_logs_prev_hash", "audit_logs", ["prev_hash"], unique=True)


def downgrade():
    op.drop_index("ix_audit_logs_prev_hash", table_name="audit_logs")
