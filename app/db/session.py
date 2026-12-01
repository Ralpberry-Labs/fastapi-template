"""Engine and session factory. Sync SQLAlchemy: FastAPI runs sync dependencies in a thread pool."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # SQLite connections are used from FastAPI's worker threads.
        return create_engine(url, connect_args={"check_same_thread": False})
    # pool_pre_ping drops dead connections (e.g. after a database restart) before use.
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


class Database:
    def __init__(self, url: str) -> None:
        self.engine = make_engine(url)
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

    def session(self) -> Iterator[Session]:
        with self.session_factory() as session:
            yield session
