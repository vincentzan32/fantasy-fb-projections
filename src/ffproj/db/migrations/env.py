"""Alembic environment: DB URL comes from app settings (.env), schema from our ORM models."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from ffproj.config import get_settings
from ffproj.db.models import Base
from ffproj.db.session import normalize_db_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Allow `-x db_url=...` override (used by tests to migrate the test database).
db_url = context.get_x_argument(as_dictionary=True).get("db_url") or get_settings().database_url
config.set_main_option("sqlalchemy.url", normalize_db_url(db_url))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=config.get_main_option("sqlalchemy.url"),
                      target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}),
                                     prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
