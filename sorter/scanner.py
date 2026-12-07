"""Find screenshot files and identify them by content."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

SUPPORTED_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_HASH_CHUNK_BYTES = 1024 * 1024
_DATE_IN_NAME = re.compile(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})")


@dataclass(frozen=True)
class ImageFile:
    path: Path
    content_hash: str
    captured_on: date


def scan_images(folder: Path) -> list[ImageFile]:
    if not folder.is_dir():
        raise FileNotFoundError(f"截圖資料夾不存在：{folder}")
    image_paths = sorted(
        (path for path in folder.rglob("*") if _is_supported_image(path, folder)),
        key=lambda path: path.relative_to(folder).as_posix(),
    )
    return [
        ImageFile(
            path=path,
            content_hash=hash_file(path),
            captured_on=infer_capture_date(path, path.stat().st_mtime),
        )
        for path in image_paths
    ]


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def infer_capture_date(path: Path, modified_timestamp: float) -> date:
    """Android screenshot names carry the capture date; file times change when copied."""
    match = _DATE_IN_NAME.search(path.name)
    if match:
        year, month, day = (int(part) for part in match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            pass  # digits looked like a date but are not one; use the file time instead
    return datetime.fromtimestamp(modified_timestamp).date()


def _is_supported_image(path: Path, root: Path) -> bool:
    relative_parts = path.relative_to(root).parts
    is_hidden = any(part.startswith(".") for part in relative_parts)
    return path.is_file() and not is_hidden and path.suffix.lower() in SUPPORTED_SUFFIXES
