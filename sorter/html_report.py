"""Render sorted records into a single self-contained HTML page."""

import json
from urllib.parse import quote
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sorter.categories import (
    CATEGORIES,
    CATEGORY_BY_CODE,
    NAMED_CATEGORY_CODES,
    Category,
    normalise_name,
)
from sorter.article_topics import DISCARDED_TOPIC_CODES, TOPIC_BY_CODE, TOPICS
from sorter.result_store import SortedRecord

_TEMPLATE_PATH = Path(__file__).with_name("report_template.html")
_DATA_PLACEHOLDER = "__SORTER_DATA__"
_BOOKSTORE_SEARCH_URL = "https://search.books.com.tw/search/query/key/{keyword}/cat/all"
BOOK_CATEGORY_CODE = "book"


def bookstore_search_url(title: str) -> str:
    """博客來 search page for a title; a search avoids guessing a specific product page."""
    return _BOOKSTORE_SEARCH_URL.format(keyword=quote(title.strip(), safe=""))


def _store_url(category_code: str, name: str) -> str:
    return bookstore_search_url(name) if category_code == BOOK_CATEGORY_CODE and name.strip() else ""


@dataclass(frozen=True)
class ReportExtras:
    """Optional additions to the report.

    guide_file_name: hand-written books/music guide page shown as extra tabs.
    article_topics: content hash → sub-topic code for 文章／知識 screenshots.
    """

    guide_file_name: str | None = None
    article_topics: dict[str, str] = field(default_factory=dict)


def render_report(
    records: list[SortedRecord], thumbnail_dir_name: str, extras: ReportExtras = ReportExtras()
) -> str:
    items = [_to_item(record, thumbnail_dir_name) for record in records]
    for item in items:
        topic = TOPIC_BY_CODE.get(extras.article_topics.get(item["hash"], ""))
        item["topic"] = topic.code if topic else ""
    payload = {
        "categories": _category_summaries(records),
        "items": items,
        "lists": build_name_lists(records),
        "guideFile": extras.guide_file_name,
        # Discarded topics get no chip: those screenshots live under 已刪除.
        "topics": [
            {"code": topic.code, "label": topic.label}
            for topic in TOPICS
            if topic.code not in DISCARDED_TOPIC_CODES
        ],
    }
    template = _TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace(_DATA_PLACEHOLDER, _to_safe_json(payload))


def _category_summaries(records: list[SortedRecord]) -> list[dict]:
    counts = Counter(record.category for record in records)
    return [
        {"code": category.code, "label": category.label, "count": counts[category.code]}
        for category in CATEGORIES
    ]


def _to_item(record: SortedRecord, thumbnail_dir_name: str) -> dict:
    category = CATEGORY_BY_CODE[record.category]
    return {
        "hash": record.content_hash,
        "fileName": record.file_name,
        "capturedOn": record.captured_on,
        "category": category.code,
        "categoryLabel": category.label,
        "fields": [[spec.label, record.fields.get(spec.key, "")] for spec in category.fields],
        "needsReview": bool(record.error) or not record.is_confident,
        "error": record.error,
        "isDeletable": record.is_deletable,
        "deleteReason": record.delete_reason,
        "thumbnail": f"{thumbnail_dir_name}/{record.content_hash}.jpg",
        "original": Path(record.source_path).as_uri(),
        "storeUrl": _store_url(category.code, record.fields.get(category.fields[0].key, "")),
    }


def build_name_lists(records: list[SortedRecord]) -> list[dict]:
    """One list per named category; each name appears once with every screenshot that shows it."""
    return [_name_list(CATEGORY_BY_CODE[code], records) for code in NAMED_CATEGORY_CODES]


def _name_list(category: Category, records: list[SortedRecord]) -> dict:
    name_key = category.fields[0].key
    detail_keys = [spec.key for spec in category.fields[1:]]
    entries: dict[str, dict] = {}
    for record in records:
        name = record.fields.get(name_key, "").strip()
        if record.category != category.code or not name:
            continue
        key = normalise_name(name)
        entry = entries.setdefault(key, {"key": key, "name": name, "detail": "", "hashes": [],
                                         "storeUrl": _store_url(category.code, name)})
        entry["hashes"].append(record.content_hash)
        if not entry["detail"]:
            entry["detail"] = "／".join(
                value for key in detail_keys if (value := record.fields.get(key, "").strip())
            )
    return {
        "code": category.code,
        "label": category.label,
        "entries": sorted(entries.values(), key=lambda entry: entry["name"]),
    }


def _to_safe_json(payload: dict) -> str:
    """JSON that cannot close the surrounding <script> element."""
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
