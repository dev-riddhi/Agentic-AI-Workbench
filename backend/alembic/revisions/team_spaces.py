"""Create separate team identities, agent definitions, permissions and audit history."""
from alembic import op
import sqlalchemy as sa

revision = "team_spaces"
down_revision = "account_codes"


def key():
    return sa.Column("id", sa.Uuid(), primary_key=True)


def team():
    return sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), nullable=False)


def upgrade():
    op.create_table("teams", key(), sa.Column("name", sa.String(100), nullable=False))
    op.create_table(
        "team_members", key(), team(),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), index=True, nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("invited_by", sa.Uuid()), sa.Column("expires_at", sa.DateTime()),
        sa.Column("stamp", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("team_id", "user_id"),
        sa.CheckConstraint("role IN ('pending','member','admin','owner')"),
    )
    op.create_index("ix_team_owner", "team_members", ["team_id"], unique=True, sqlite_where=sa.text("role = 'owner'"))
    op.create_table(
        "shared_agents", key(), team(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("instructions", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
    )
    op.create_index("ix_shared_agents_team_id", "shared_agents", ["team_id"])
    op.create_table(
        "shared_permissions",
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("shared_agents.id"), primary_key=True),
        sa.Column("membership_id", sa.Uuid(), sa.ForeignKey("team_members.id"), primary_key=True, index=True),
        sa.Column("access", sa.String(8), nullable=False),
        sa.CheckConstraint("access IN ('view','run','edit')"),
    )
    op.create_table(
        "team_events", sa.Column("id", sa.Integer(), primary_key=True), team(),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False), sa.Column("actor", sa.String(100), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False), sa.Column("target", sa.String(100), nullable=False),
        sa.Column("member_id", sa.Uuid()), sa.Column("revision", sa.Integer()),
    )
    op.create_index("ix_team_activity", "team_events", ["team_id", "id"])


def downgrade():
    for name in ("team_events", "shared_permissions", "shared_agents", "team_members", "teams"):
        op.drop_table(name)
