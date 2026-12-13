"""Engine / session management."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from brainfeeder import config

_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def init_engine(url: str | None = None, **engine_kwargs) -> Engine:
    global _engine, _factory
    if _engine is not None:
        _engine.dispose()
    _engine = create_engine(url or config.database_url(), pool_pre_ping=True, **engine_kwargs)
    _factory = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def current() -> tuple[Engine | None, sessionmaker[Session] | None]:
    return _engine, _factory


def restore(state: tuple[Engine | None, sessionmaker[Session] | None]) -> None:
    """Put back an engine saved with current() (used by tests around guest mode)."""
    global _engine, _factory
    _engine, _factory = state


def engine() -> Engine:
    if _engine is None:
        init_engine()
    assert _engine is not None
    return _engine


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope: commit on success, rollback on error."""
    if _factory is None:
        init_engine()
    assert _factory is not None
    session = _factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_connection() -> tuple[bool, str]:
    try:
        with engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, ""
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI as text
        return False, str(exc).splitlines()[0] if str(exc) else type(exc).__name__
