"""Append-only JSON Lines store so an interrupted run can resume."""

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from sorter.categories import CATEGORY_BY_CODE

logger = logging.getLogger(__name__)

# Keys written by older versions (the automatic delete verdict was removed); ignored when read.
_RETIRED_KEYS = ("is_deletable", "delete_reason")


@dataclass(frozen=True)
class SortedRecord:
    content_hash: str
    file_name: str
    source_path: str
    captured_on: str
    category: str
    fields: dict[str, str]
    is_confident: bool
    error: str


class ResultStore:
    def __init__(self, path: Path):
        self._path = path

    def append(self, record: SortedRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(asdict(record), ensure_ascii=False)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()

    def load_all(self) -> list[SortedRecord]:
        """Records in first-seen order; a later line for the same image replaces the earlier one."""
        if not self._path.exists():
            return []
        records_by_hash: dict[str, SortedRecord] = {}
        with self._path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                record = self._parse_line(line, line_number)
                if record is not None:
                    records_by_hash[record.content_hash] = record
        return list(records_by_hash.values())

    def processed_hashes(self) -> set[str]:
        return {record.content_hash for record in self.load_all()}

    def _parse_line(self, line: str, line_number: int) -> SortedRecord | None:
        if not line.strip():
            return None
        try:
            values = json.loads(line)
            for key in _RETIRED_KEYS:
                values.pop(key, None)
            record = SortedRecord(**values)
        except (json.JSONDecodeError, TypeError) as error:
            # A run killed mid-write leaves a partial last line; that image is simply redone.
            logger.warning("略過 %s 第 %d 行（無法解析：%s）", self._path, line_number, error)
            return None
        if record.category not in CATEGORY_BY_CODE:
            # The category was removed from the tool; the next run classifies the image again.
            logger.warning("略過 %s 第 %d 行（分類 %r 已不存在，下次執行會重新辨識）",
                           self._path, line_number, record.category)
            return None
        return record
