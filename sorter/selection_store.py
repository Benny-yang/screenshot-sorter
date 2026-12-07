"""Persist which list entries the user chose to keep, in SQLite through SQLAlchemy."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from sorter.categories import CATEGORY_BY_CODE, NAMED_CATEGORY_CODES, normalise_name

DATABASE_FILE_NAME = "selections.db"
MAX_NAME_LENGTH = 500
MAX_HASH_LENGTH = 64
MAX_HASHES_PER_REQUEST = 1000


class InvalidSelection(ValueError):
    """The request names an unknown category, an unusable name or screenshot, or a non-boolean choice."""


class _Base(DeclarativeBase):
    pass


class _SelectionRow(_Base):
    __tablename__ = "selections"
    __table_args__ = (UniqueConstraint("category", "name_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(32))
    name_key: Mapped[str] = mapped_column(String(MAX_NAME_LENGTH))
    name: Mapped[str] = mapped_column(String(MAX_NAME_LENGTH))
    selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _DeletionChoiceRow(_Base):
    """The user's own keep/delete decision for one screenshot, overriding the automatic verdict."""

    __tablename__ = "deletion_choices"

    content_hash: Mapped[str] = mapped_column(String(MAX_HASH_LENGTH), primary_key=True)
    is_deletable: Mapped[bool] = mapped_column(Boolean)
    chosen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _ListExclusionRow(_Base):
    """A screenshot the user took out of the name lists (e.g. an ad mistaken for a product)."""

    __tablename__ = "list_exclusions"

    content_hash: Mapped[str] = mapped_column(String(MAX_HASH_LENGTH), primary_key=True)
    excluded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _DiscardRow(_Base):
    """A screenshot the user deleted from the report page: hidden there and always moved out."""

    __tablename__ = "discards"

    content_hash: Mapped[str] = mapped_column(String(MAX_HASH_LENGTH), primary_key=True)
    discarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class Selection:
    category: str
    name_key: str
    name: str


class SelectionStore:
    def __init__(self, database_path: Path):
        database_path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite:///{database_path}")
        _Base.metadata.create_all(engine)
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    def list_all(self) -> list[Selection]:
        with self._sessions() as session:
            rows = session.scalars(select(_SelectionRow).order_by(_SelectionRow.id))
            return [Selection(row.category, row.name_key, row.name) for row in rows]

    def set_selected(self, category: str, name: str, is_selected: bool) -> Selection:
        selection = _validated(category, name)
        with self._sessions.begin() as session:
            row = _find_row(session, selection)
            if is_selected and row is None:
                session.add(
                    _SelectionRow(
                        category=selection.category,
                        name_key=selection.name_key,
                        name=selection.name,
                        selected_at=datetime.now(UTC),
                    )
                )
            elif not is_selected and row is not None:
                session.delete(row)
        return selection

    def deletion_choices(self) -> dict[str, bool]:
        with self._sessions() as session:
            rows = session.scalars(select(_DeletionChoiceRow))
            return {row.content_hash: row.is_deletable for row in rows}

    def set_deletion_choice(self, content_hash: str, is_deletable: bool) -> None:
        _validate_deletion_choice(content_hash, is_deletable)
        with self._sessions.begin() as session:
            row = session.get(_DeletionChoiceRow, content_hash)
            if row is None:
                row = _DeletionChoiceRow(content_hash=content_hash)
                session.add(row)
            row.is_deletable = is_deletable
            row.chosen_at = datetime.now(UTC)

    def discards(self) -> set[str]:
        with self._sessions() as session:
            return set(session.scalars(select(_DiscardRow.content_hash)))

    def set_discarded(self, content_hash: str, is_discarded: bool) -> None:
        """Discarding also records a delete choice; restoring hands the decision back to the defaults."""
        _validate_hash(content_hash)
        if not isinstance(is_discarded, bool):
            raise InvalidSelection("刪除選擇必須是 true 或 false")
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            discard = session.get(_DiscardRow, content_hash)
            choice = session.get(_DeletionChoiceRow, content_hash)
            if is_discarded:
                if discard is None:
                    session.add(_DiscardRow(content_hash=content_hash, discarded_at=now))
                if choice is None:
                    session.add(_DeletionChoiceRow(content_hash=content_hash, is_deletable=True, chosen_at=now))
                else:
                    choice.is_deletable, choice.chosen_at = True, now
            else:
                if discard is not None:
                    session.delete(discard)
                if choice is not None:
                    session.delete(choice)

    def list_exclusions(self) -> set[str]:
        with self._sessions() as session:
            return set(session.scalars(select(_ListExclusionRow.content_hash)))

    def set_list_exclusion(self, content_hashes: list[str], is_excluded: bool) -> None:
        _validate_list_exclusion(content_hashes, is_excluded)
        with self._sessions.begin() as session:
            for content_hash in set(content_hashes):
                row = session.get(_ListExclusionRow, content_hash)
                if is_excluded and row is None:
                    session.add(_ListExclusionRow(content_hash=content_hash, excluded_at=datetime.now(UTC)))
                elif not is_excluded and row is not None:
                    session.delete(row)


def _validate_list_exclusion(content_hashes: object, is_excluded: object) -> None:
    if not isinstance(content_hashes, list) or not 0 < len(content_hashes) <= MAX_HASHES_PER_REQUEST:
        raise InvalidSelection(f"截圖清單必須有 1～{MAX_HASHES_PER_REQUEST} 筆")
    for content_hash in content_hashes:
        _validate_hash(content_hash)
    if not isinstance(is_excluded, bool):
        raise InvalidSelection("移除選擇必須是 true 或 false")


def _validate_hash(content_hash: object) -> None:
    if not isinstance(content_hash, str) or not 0 < len(content_hash) <= MAX_HASH_LENGTH:
        raise InvalidSelection("截圖編號不正確")


def _validate_deletion_choice(content_hash: object, is_deletable: object) -> None:
    _validate_hash(content_hash)
    if not isinstance(is_deletable, bool):
        raise InvalidSelection("刪除選擇必須是 true 或 false")


def _find_row(session: Session, selection: Selection) -> _SelectionRow | None:
    return session.scalars(
        select(_SelectionRow).where(
            _SelectionRow.category == selection.category,
            _SelectionRow.name_key == selection.name_key,
        )
    ).first()


def _validated(category: object, name: object) -> Selection:
    if category not in NAMED_CATEGORY_CODES:
        raise InvalidSelection(f"不支援的分類：{category!r}")
    if not isinstance(name, str) or not name.strip():
        raise InvalidSelection("名稱不能是空的")
    clean_name = name.strip()
    if len(clean_name) > MAX_NAME_LENGTH:
        raise InvalidSelection(f"名稱超過 {MAX_NAME_LENGTH} 字")
    return Selection(CATEGORY_BY_CODE[category].code, normalise_name(clean_name), clean_name)
