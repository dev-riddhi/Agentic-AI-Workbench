"""Stable session identifiers, authenticator enrollment and security activity."""
from alembic import op
import sqlalchemy as sa

revision = "account_security"
down_revision = "team_spaces"


def upgrade():
    op.add_column("refresh_tokens", sa.Column("family_id", sa.Uuid()))
    op.add_column("refresh_tokens", sa.Column("client", sa.String(32)))
    op.execute("UPDATE refresh_tokens SET family_id = id")
    op.create_index("ix_session_family", "refresh_tokens", ["user_id", "family_id"])
    op.create_table("authenticators",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("secret", sa.LargeBinary(), nullable=False),
        sa.Column("pending_family", sa.Uuid()),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("last_step", sa.BigInteger(), nullable=False),
        sa.Column("recovery", sa.JSON(), nullable=False))
    op.create_table("security_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("client", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_security_events", "security_events", ["user_id", "id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM authenticators WHERE pending_family IS NULL")):
        raise RuntimeError("Disable enrolled authenticators before downgrading.")
    op.drop_table("security_events")
    op.drop_table("authenticators")
    op.drop_index("ix_session_family", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "client")
    op.drop_column("refresh_tokens", "family_id")
