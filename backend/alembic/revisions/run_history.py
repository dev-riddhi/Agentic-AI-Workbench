"""Keep execution facts with the saved action. Earlier runs have no snapshot."""
from alembic import op
import sqlalchemy as sa

revision = "run_history"
down_revision = "combined_briefing"


def upgrade():
    op.add_column("agent_actions", sa.Column("run_context", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("agent_actions", "run_context")
