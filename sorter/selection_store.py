"""Persist the screenshots the user deleted on the report page, in SQLite through SQLAlchemy."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_FILE_NAME = "selections.db"
MAX_HASH_LENGTH = 64


class InvalidSelection(ValueError):
    """The request names an unusable screenshot or carries a non-boolean choice."""


class _Base(DeclarativeBase):
    pass


class _DiscardRow(_Base):
    """A screenshot the user deleted from the report page: hidden there and always moved out."""

    __tablename__ = "discards"

    content_hash: Mapped[str] = mapped_column(String(MAX_HASH_LENGTH), primary_key=True)
    discarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SelectionStore:
    def __init__(self, database_path: Path):
        database_path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite:///{database_path}")
        _Base.metadata.create_all(engine)
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    def discards(self) -> set[str]:
        with self._sessions() as session:
            return set(session.scalars(select(_DiscardRow.content_hash)))

    def set_discarded(self, content_hash: str, is_discarded: bool) -> None:
        _validate_hash(content_hash)
        if not isinstance(is_discarded, bool):
            raise InvalidSelection("刪除選擇必須是 true 或 false")
        with self._sessions.begin() as session:
            row = session.get(_DiscardRow, content_hash)
            if is_discarded and row is None:
                session.add(_DiscardRow(content_hash=content_hash, discarded_at=datetime.now(UTC)))
            elif not is_discarded and row is not None:
                session.delete(row)


def _validate_hash(content_hash: object) -> None:
    if not isinstance(content_hash, str) or not 0 < len(content_hash) <= MAX_HASH_LENGTH:
        raise InvalidSelection("截圖編號不正確")
