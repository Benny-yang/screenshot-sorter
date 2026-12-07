import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from sorter.image_tools import make_thumbnail, prepare_for_model


def write_png(path: Path, size=(1080, 2400), mode="RGB") -> Path:
    Image.new(mode, size, "white").save(path)
    return path


class PrepareForModelTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp_dir.name)

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_long_edge_is_limited_and_output_is_jpeg(self):
        source = write_png(self.folder / "tall.png")

        prepared = Image.open(io.BytesIO(prepare_for_model(source, max_long_edge=1600)))

        self.assertEqual(prepared.format, "JPEG")
        self.assertEqual(max(prepared.size), 1600)
        self.assertEqual(prepared.size, (720, 1600))

    def test_small_image_is_not_enlarged(self):
        source = write_png(self.folder / "small.png", size=(400, 300))

        prepared = Image.open(io.BytesIO(prepare_for_model(source, max_long_edge=1600)))

        self.assertEqual(prepared.size, (400, 300))

    def test_transparent_png_is_converted(self):
        source = write_png(self.folder / "alpha.png", size=(100, 100), mode="RGBA")

        prepared = Image.open(io.BytesIO(prepare_for_model(source, max_long_edge=1600)))

        self.assertEqual(prepared.mode, "RGB")

    def test_non_image_file_raises(self):
        source = self.folder / "broken.png"
        source.write_bytes(b"not an image")

        with self.assertRaises(OSError):
            prepare_for_model(source, max_long_edge=1600)


class MakeThumbnailTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp_dir.name)

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_creates_thumbnail_with_requested_width(self):
        source = write_png(self.folder / "tall.png")
        destination = self.folder / "thumbs" / "abc.jpg"

        make_thumbnail(source, destination, width=360)

        with Image.open(destination) as thumbnail:
            self.assertEqual(thumbnail.size[0], 360)

    def test_existing_thumbnail_is_kept(self):
        source = write_png(self.folder / "tall.png")
        destination = self.folder / "abc.jpg"
        destination.write_bytes(b"existing")

        make_thumbnail(source, destination, width=360)

        self.assertEqual(destination.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
