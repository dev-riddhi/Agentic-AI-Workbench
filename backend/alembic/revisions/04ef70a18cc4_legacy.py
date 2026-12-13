"""Compatibility marker for installations with the original local revision."""

revision = "04ef70a18cc4"
down_revision = None


def upgrade():
    pass


def downgrade():
    raise RuntimeError("Restore a database backup to return to a legacy installation.")
