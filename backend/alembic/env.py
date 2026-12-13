"""Use the application connection during startup or an Alembic CLI connection."""

from alembic import context
from sqlalchemy import engine_from_config, pool

from database.models import Base


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


config = context.config
if context.is_offline_mode():
    raise RuntimeError("Workbench migrations inspect existing tables. Use an online upgrade.")
if "connection" in config.attributes:
    migrate(config.attributes["connection"])
else:
    engine = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        migrate(connection)
