"""Engine and session factory."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker

from ffproj.config import get_settings


def normalize_db_url(url: str) -> str:
    """Hosts like Railway hand out `postgres://` / `postgresql://` URLs; we use psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@lru_cache
def get_engine(url: str | None = None) -> Engine:
    return create_engine(normalize_db_url(url or get_settings().database_url), pool_pre_ping=True)


def get_sessionmaker(url: str | None = None) -> sessionmaker:
    return sessionmaker(bind=get_engine(url))
