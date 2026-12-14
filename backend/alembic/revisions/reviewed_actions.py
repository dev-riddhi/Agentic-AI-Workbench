"""Versioned local draft templates and the owner review queue."""
from alembic import op
import sqlalchemy as sa

revision = "reviewed_actions"
down_revision = "workspace_pages"


def upgrade():
    op.create_table(
        "workflow_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("agent_id", "version"),
    )
    op.create_table(
        "action_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("claim", sa.String(64), unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("receipt", sa.String(256)),
    )
    op.create_index("ix_review_queue", "action_requests", ["owner_id", "status", "created_at", "id"])
    op.create_index("ix_review_history", "action_requests", ["owner_id", "created_at", "id"])


def downgrade():
    op.execute("DELETE FROM connections WHERE provider = 'calendar_edit'")
    op.drop_table("action_requests")
    op.drop_table("workflow_versions")
