"""Baseline: the schema before migrations existed.

Databases made by create_all() before this point already have some or all of
these tables, so each is created only if it is missing. That lets an old
database be upgraded in place without being stamped by hand.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _missing(table):
    return table not in sa.inspect(op.get_bind()).get_table_names()


def upgrade():
    if _missing("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(255), nullable=False),
            sa.Column("hashed_password", sa.String(255), nullable=False),
            sa.Column("role", sa.String(50), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("last_active", sa.DateTime(timezone=True)),
            sa.Column("is_active", sa.Boolean()),
        )
        op.create_index("ix_users_id", "users", ["id"])
        op.create_index("ix_users_user_id", "users", ["user_id"], unique=True)

    if _missing("memories"):
        op.create_table(
            "memories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(255), nullable=False),
            sa.Column("data_type", sa.String(50), nullable=False),
            sa.Column("content_encrypted", sa.LargeBinary(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("ttl_hours", sa.Integer(), nullable=False),
            sa.Column("policy_tag", sa.String(100), nullable=False),
        )
        op.create_index("ix_memories_id", "memories", ["id"])
        op.create_index("ix_memories_user_id", "memories", ["user_id"])

    if _missing("audit_logs"):
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(255), nullable=False),
            sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("request_type", sa.String(50), nullable=False),
            sa.Column("prompt", sa.Text()),
            sa.Column("response", sa.Text()),
            sa.Column("policy_applied", sa.String(100), nullable=False),
            sa.Column("redactions_made", sa.Text()),
            sa.Column("policy_violations", sa.Text()),
            sa.Column("details", sa.Text()),
            sa.Column("success", sa.Boolean()),
            sa.Column("log_hash", sa.String(64)),
            sa.Column("prev_hash", sa.String(64)),
        )
        op.create_index("ix_audit_logs_id", "audit_logs", ["id"])
        op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])

    if _missing("encryption_key_check"):
        op.create_table(
            "encryption_key_check",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        )


def downgrade():
    raise NotImplementedError("The baseline cannot be downgraded.")
