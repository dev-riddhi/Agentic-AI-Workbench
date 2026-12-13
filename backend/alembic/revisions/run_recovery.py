"""Keep an owner review timestamp on interrupted actions."""
from alembic import op
import sqlalchemy as sa

revision = "run_recovery"
down_revision = "run_history"


def upgrade():
    op.add_column("agent_actions", sa.Column("reviewed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_action_review", "agent_actions", ["status", "reviewed_at", "agent_id"])


def downgrade():
    if op.get_bind().scalar(sa.text(
        "SELECT 1 FROM agent_actions WHERE status = 'interrupted' AND reviewed_at IS NULL LIMIT 1"
    )):
        raise RuntimeError("Review outstanding interruptions before downgrading.")
    op.drop_index("ix_action_review", table_name="agent_actions")
    op.drop_column("agent_actions", "reviewed_at")
