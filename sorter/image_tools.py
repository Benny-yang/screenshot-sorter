"""Image resizing for the model input and for report thumbnails."""

import io
from pathlib import Path

from PIL import Image, ImageOps

_JPEG_QUALITY = 90


def prepare_for_model(source: Path, max_long_edge: int) -> bytes:
    """JPEG bytes no larger than max_long_edge on the long side; raises OSError for unreadable files."""
    with Image.open(source) as image:
        resized = _to_rgb(ImageOps.exif_transpose(image))
        resized.thumbnail((max_long_edge, max_long_edge))
        buffer = io.BytesIO()
        resized.save(buffer, format="JPEG", quality=_JPEG_QUALITY)
        return buffer.getvalue()


def make_thumbnail(source: Path, destination: Path, width: int) -> None:
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        rgb_image = _to_rgb(ImageOps.exif_transpose(image))
        height = round(rgb_image.height * width / rgb_image.width)
        rgb_image.resize((width, height)).save(destination, format="JPEG", quality=80)


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode == "RGB":
        return image.copy()
    if image.mode in ("RGBA", "LA", "P"):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")
