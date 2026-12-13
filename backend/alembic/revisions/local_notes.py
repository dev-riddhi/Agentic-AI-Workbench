"""User-owned connections and revocable, file-scoped agent permissions."""

from alembic import op
import sqlalchemy as sa

revision = "local_notes"
down_revision = "access_schedule"


def upgrade():
    op.create_table(
        "connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("alias", sa.String(64), nullable=False),
        sa.Column("binding", sa.String(64), nullable=False),
        sa.UniqueConstraint("owner_id", "provider", "alias"),
    )
    op.create_table(
        "agent_grants",
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id"), primary_key=True),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("connections.id"), nullable=False),
        sa.Column("version", sa.Uuid(), nullable=False),
        sa.Column("actions", sa.JSON(), nullable=False),
        sa.Column("resources", sa.JSON(), nullable=False),
    )
    op.create_index("ix_agent_grants_connection_id", "agent_grants", ["connection_id"])


def downgrade():
    op.drop_table("agent_grants")
    op.drop_table("connections")
