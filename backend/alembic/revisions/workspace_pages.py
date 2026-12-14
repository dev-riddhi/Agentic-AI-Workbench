"""Cover per-agent history and ordered document and output pages."""
from alembic import op

revision = "workspace_pages"
down_revision = "chat_turns"

INDEXES = (
    ("ix_action_history", "agent_actions",
     ["agent_id", "created_at", "id", "status", "execution_time_seconds", "tool_calls_count"]),
    ("ix_document_page", "documents", ["owner_id", "created_at", "id"]),
    ("ix_agent_document_lookup", "agent_documents", ["document_id", "agent_id"]),
    ("ix_output_page", "agent_outputs", ["agent_id", "created_at", "id"]),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
