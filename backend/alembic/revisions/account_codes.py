"""Local setup, member invitations and password recovery."""
from alembic import op
import sqlalchemy as sa

revision = "account_codes"
down_revision = "reviewed_actions"


def upgrade():
    op.create_table(
        "account_codes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("principal", sa.Uuid()),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("purpose", "email"),
    )


def downgrade():
    op.drop_table("account_codes")
