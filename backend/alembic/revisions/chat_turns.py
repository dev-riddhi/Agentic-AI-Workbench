"""Keep a revision and an active chat turn alongside the existing message history."""
from alembic import op
import sqlalchemy as sa

revision = "chat_turns"
down_revision = "run_recovery"


def upgrade():
    op.add_column("conversations", sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("active_turn_id", sa.Uuid(), nullable=True))
    op.create_index("ix_conversations_active_turn_id", "conversations", ["active_turn_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM conversations WHERE active_turn_id IS NOT NULL LIMIT 1")):
        raise RuntimeError("Finish or recover active chat turns before downgrading.")
    op.drop_index("ix_conversations_active_turn_id", table_name="conversations")
    op.drop_column("conversations", "active_turn_id")
    op.drop_column("conversations", "revision")
