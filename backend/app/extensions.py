"""Shared Flask extensions and database session lifecycle."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from flask import Flask, g
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

jwt = JWTManager()
limiter = Limiter(key_func=get_remote_address)


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all database models."""


def init_db_engine(database_url: str) -> tuple[Engine, sessionmaker[Session]]:
    """Create a SQLAlchemy engine and session factory for PostgreSQL or SQLite."""
    kwargs: dict[str, Any] = {"future": True, "pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
    engine = create_engine(database_url, **kwargs)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    return engine, session_factory


def get_db() -> Session:
    """Return the request-scoped SQLAlchemy session."""
    if "db_session" not in g:
        raise RuntimeError("Database session not initialized on request context.")
    return g.db_session


@contextmanager
def session_scope(app: Flask) -> Generator[Session, None, None]:
    """Context manager for CLI scripts and background jobs."""
    factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
