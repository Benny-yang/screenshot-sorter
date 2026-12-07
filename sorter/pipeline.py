"""Orchestrate scanning, recognition, storage, and report generation."""

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from PIL import UnidentifiedImageError

from sorter.article_topics import TOPICS_FILE_NAME, TopicStore, hashes_to_discard
from sorter.categories import build_prompt
from sorter.deletion_policy import hashes_kept_by_list, should_delete
from sorter.html_report import ReportExtras, render_report
from sorter.image_tools import make_thumbnail, prepare_for_model
from sorter.result_parser import (
    InvalidModelResponse,
    Recognition,
    fallback_recognition,
    parse_model_response,
)
from sorter.result_store import ResultStore, SortedRecord
from sorter.scanner import ImageFile, scan_images
from sorter.selection_store import DATABASE_FILE_NAME, SelectionStore
from sorter.vision_client import OllamaRequestError, VisionClient

logger = logging.getLogger(__name__)

RESULTS_FILE_NAME = "results.jsonl"
REPORT_FILE_NAME = "index.html"
GUIDE_FILE_NAME = "books.html"
THUMBNAIL_DIR_NAME = "thumbs"
MODEL_INPUT_LONG_EDGE = 1280
DELETE_DIR_NAME = "待刪除"
THUMBNAIL_WIDTH = 360
_RECOGNITION_ATTEMPTS = 2


@dataclass(frozen=True)
class SortRequest:
    source_dir: Path
    output_dir: Path
    limit: int | None = None
    today: date = field(default_factory=date.today)


@dataclass(frozen=True)
class SortSummary:
    recognised: int
    needs_review: int
    already_done: int
    remaining: int


def run_sort(
    request: SortRequest, client: VisionClient, report_progress: Callable[[str], None]
) -> SortSummary:
    store = ResultStore(request.output_dir / RESULTS_FILE_NAME)
    processed = store.processed_hashes()
    pending = _unique_by_hash(
        image for image in scan_images(request.source_dir) if image.content_hash not in processed
    )
    batch = pending[: request.limit] if request.limit is not None else pending

    needs_review = 0
    for position, image in enumerate(batch, start=1):
        record = recognise_image(image, client, request.today)
        store.append(record)
        if record.error or not record.is_confident:
            needs_review += 1
        report_progress(f"[{position}/{len(batch)}] {image.path.name} → {_describe(record)}")

    return SortSummary(
        recognised=len(batch),
        needs_review=needs_review,
        already_done=len(processed),
        remaining=len(pending) - len(batch),
    )


def recognise_image(image: ImageFile, client: VisionClient, today: date) -> SortedRecord:
    try:
        image_bytes = prepare_for_model(image.path, MODEL_INPUT_LONG_EDGE)
    except (OSError, UnidentifiedImageError) as error:
        recognition = fallback_recognition(f"無法讀取圖片：{error}")
    else:
        prompt = build_prompt(captured_on=image.captured_on, today=today)
        recognition = _recognise_with_retry(client, image_bytes, prompt)
    return SortedRecord(
        content_hash=image.content_hash,
        file_name=image.path.name,
        source_path=str(image.path.resolve()),
        captured_on=image.captured_on.isoformat(),
        category=recognition.category,
        fields=recognition.fields,
        is_confident=recognition.is_confident,
        error=recognition.error,
        is_deletable=recognition.is_deletable,
        delete_reason=recognition.delete_reason,
    )


def build_report(output_dir: Path) -> Path:
    records = ResultStore(output_dir / RESULTS_FILE_NAME).load_all()
    thumbnail_dir = output_dir / THUMBNAIL_DIR_NAME
    for record in records:
        _make_thumbnail_if_possible(record, thumbnail_dir)
    report_path = output_dir / REPORT_FILE_NAME
    output_dir.mkdir(parents=True, exist_ok=True)
    extras = ReportExtras(
        guide_file_name=GUIDE_FILE_NAME if (output_dir / GUIDE_FILE_NAME).is_file() else None,
        article_topics=TopicStore(output_dir / TOPICS_FILE_NAME).load_all(),
    )
    report_path.write_text(render_report(records, THUMBNAIL_DIR_NAME, extras), encoding="utf-8")
    return report_path


def discard_articles_by_topic(output_dir: Path, topics: dict[str, str]) -> list[str]:
    """Record the user's 刪除 for stock and chat articles, unless the user chose to keep one."""
    selections = SelectionStore(output_dir / DATABASE_FILE_NAME)
    kept_by_user = {h for h, is_deletable in selections.deletion_choices().items() if not is_deletable}
    already_discarded = selections.discards()
    targets = [h for h in hashes_to_discard(topics, kept_by_user) if h not in already_discarded]
    for content_hash in targets:
        selections.set_discarded(content_hash, True)
    return targets


def move_deletable(output_dir: Path) -> list[Path]:
    """Move screenshots marked for deletion into <output>/待刪除 for a final manual check.

    The user's checks on the report page (saved in selections.db) win over the automatic verdict.
    """
    store = ResultStore(output_dir / RESULTS_FILE_NAME)
    records = store.load_all()
    selections = SelectionStore(output_dir / DATABASE_FILE_NAME)
    choices = selections.deletion_choices()
    kept_hashes = hashes_kept_by_list(records, selections.list_all(), selections.list_exclusions())
    delete_dir = output_dir / DELETE_DIR_NAME
    moved: list[Path] = []
    for record in records:
        source = Path(record.source_path)
        is_doomed = should_delete(record, choices, kept_hashes)
        if not is_doomed or not source.exists() or source.parent == delete_dir:
            continue
        delete_dir.mkdir(parents=True, exist_ok=True)
        destination = _free_destination(delete_dir / source.name)
        shutil.move(source, destination)
        store.append(replace(record, source_path=str(destination)))
        moved.append(destination)
    return moved


def _free_destination(candidate: Path) -> Path:
    counter = 1
    destination = candidate
    while destination.exists():
        destination = candidate.with_stem(f"{candidate.stem}_{counter}")
        counter += 1
    return destination


def _recognise_with_retry(client: VisionClient, image_bytes: bytes, prompt: str) -> Recognition:
    last_problem = ""
    for _ in range(_RECOGNITION_ATTEMPTS):
        try:
            return parse_model_response(client.recognize(image_bytes, prompt))
        except InvalidModelResponse as error:
            last_problem = f"模型回傳格式錯誤：{error}"
        except OllamaRequestError as error:
            last_problem = f"模型請求失敗：{error}"
    return fallback_recognition(last_problem)


def _make_thumbnail_if_possible(record: SortedRecord, thumbnail_dir: Path) -> None:
    destination = thumbnail_dir / f"{record.content_hash}.jpg"
    try:
        make_thumbnail(Path(record.source_path), destination, THUMBNAIL_WIDTH)
    except (OSError, UnidentifiedImageError) as error:
        logger.warning("無法產生縮圖 %s：%s", record.file_name, error)


def _unique_by_hash(images) -> list[ImageFile]:
    unique: dict[str, ImageFile] = {}
    for image in images:
        unique.setdefault(image.content_hash, image)
    return list(unique.values())


def _describe(record: SortedRecord) -> str:
    if record.error:
        return f"待確認（{record.error}）"
    if record.is_deletable:
        return f"可刪除（{record.delete_reason}）"
    main_value = next((value for value in record.fields.values() if value), "")
    confidence = "" if record.is_confident else "，不確定"
    return f"{record.category}：{main_value}{confidence}"
