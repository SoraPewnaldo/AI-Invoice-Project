"""Database engine, session factory, and initialization utilities."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite or PostgreSQL."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if database_url.startswith("sqlite:///") and not database_url.startswith("sqlite:///:memory:"):
            db_path = Path(database_url.removeprefix("sqlite:///"))
            db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(database_url, connect_args=connect_args, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a bound SQLAlchemy session factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def init_db(engine: Engine) -> None:
    """Create database tables if they do not yet exist."""
    # Import models so metadata is populated before create_all
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield a database session and guarantee closure."""
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
