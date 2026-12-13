"""Introduce private records, administrator grants and durable UTC scheduling."""

import json

from alembic import op
import sqlalchemy as sa

revision = "access_schedule"
down_revision = "workbench_v1"


def upgrade():
    # Existing addresses and shared files are not proof of identity.
    op.add_column("users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    for table in ("documents", "notifications"):
        op.add_column(table, sa.Column("owner_id", sa.Uuid(), nullable=True))
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])
    op.add_column("agents", sa.Column("next_run_at", sa.DateTime(), nullable=True))
    op.create_index("ix_agents_next_run_at", "agents", ["next_run_at"])
    op.create_table(
        "schedule_claims",
        sa.Column("agent_id", sa.Uuid(), primary_key=True),
        sa.Column("scheduled_for", sa.DateTime(), primary_key=True),
        sa.Column("execution_id", sa.Uuid(), nullable=False, unique=True),
    )
    # Require a fresh administrator decision before sending requests to a hosted provider.
    connection = op.get_bind()
    settings = connection.exec_driver_sql("SELECT data FROM settings WHERE key = 'general'").scalar()
    if settings:
        data = json.loads(settings)
        data["is_testing"] = False
        connection.exec_driver_sql("UPDATE settings SET data = ? WHERE key = 'general'", (json.dumps(data),))
    # Invalidate old sessions before any operator is elevated by the local seed.
    op.execute("UPDATE refresh_tokens SET revoked = 1")


def downgrade():
    raise RuntimeError("Restore a backup. Downgrading would discard ownership and schedule history.")
