"""Allow independently revocable grants on the same agent in SQLite."""
from alembic import op
import sqlalchemy as sa

revision = "combined_briefing"
down_revision = "gmail"


def _rebuild(*primary_key):
    op.create_table(
        "new_agent_grants",
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("connections.id"), nullable=False),
        sa.Column("version", sa.Uuid(), nullable=False),
        sa.Column("actions", sa.JSON(), nullable=False),
        sa.Column("resources", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint(*primary_key),
    )
    columns = "agent_id, connection_id, version, actions, resources"
    op.execute(f"INSERT INTO new_agent_grants ({columns}) SELECT {columns} FROM agent_grants")
    op.drop_table("agent_grants")
    op.rename_table("new_agent_grants", "agent_grants")
    op.create_index("ix_agent_grants_connection_id", "agent_grants", ["connection_id"])


def upgrade():
    _rebuild("agent_id", "connection_id")


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM agent_grants GROUP BY agent_id HAVING COUNT(*) > 1")):
        raise RuntimeError("Revoke the second grant on each paired agent before downgrading.")
    _rebuild("agent_id")
