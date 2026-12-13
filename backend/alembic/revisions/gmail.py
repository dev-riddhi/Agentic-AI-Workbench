"""Optional encrypted OAuth credentials for user-owned connections."""
from alembic import op
import sqlalchemy as sa

revision = "gmail"
down_revision = "local_notes"


def upgrade():
    op.add_column("connections", sa.Column("encrypted_credentials", sa.Text(), nullable=True))


def downgrade():
    raise RuntimeError("Disconnect Google accounts and restore the pre-upgrade backup.")
