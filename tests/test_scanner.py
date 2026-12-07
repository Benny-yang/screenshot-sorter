import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from sorter.scanner import infer_capture_date, scan_images


class ScanImagesTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp_dir.name)

    def tearDown(self):
        self._temp_dir.cleanup()

    def _write(self, relative_path: str, content: bytes = b"img") -> Path:
        path = self.folder / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_lists_supported_images_recursively_in_name_order(self):
        self._write("b.png")
        self._write("sub/a.JPG")
        self._write("c.webp")

        names = [image.path.name for image in scan_images(self.folder)]

        self.assertEqual(names, ["b.png", "c.webp", "a.JPG"])

    def test_skips_hidden_and_unsupported_files(self):
        self._write("notes.txt")
        self._write(".hidden.png")
        self._write("keep.jpeg")

        names = [image.path.name for image in scan_images(self.folder)]

        self.assertEqual(names, ["keep.jpeg"])

    def test_identical_content_has_identical_hash(self):
        self._write("one.png", b"same")
        self._write("two.png", b"same")
        self._write("three.png", b"different")

        hashes = [image.content_hash for image in scan_images(self.folder)]

        self.assertEqual(hashes[0], hashes[2])
        self.assertNotEqual(hashes[0], hashes[1])

    def test_missing_folder_raises(self):
        with self.assertRaises(FileNotFoundError):
            scan_images(self.folder / "nope")


class InferCaptureDateTest(unittest.TestCase):
    def test_reads_date_from_android_screenshot_name(self):
        path = Path("Screenshot_20240512-213001_Instagram.jpg")

        self.assertEqual(infer_capture_date(path, modified_timestamp=0), date(2024, 5, 12))

    def test_reads_date_with_separators(self):
        path = Path("Screenshot_2023-11-03-08-15-00.png")

        self.assertEqual(infer_capture_date(path, modified_timestamp=0), date(2023, 11, 3))

    def test_falls_back_to_modified_time(self):
        timestamp = datetime(2025, 1, 2, 12, 0).timestamp()

        result = infer_capture_date(Path("IMG_0001.png"), modified_timestamp=timestamp)

        self.assertEqual(result, date(2025, 1, 2))

    def test_invalid_date_in_name_falls_back(self):
        timestamp = datetime(2025, 1, 2, 12, 0).timestamp()

        result = infer_capture_date(Path("Screenshot_20241399.png"), modified_timestamp=timestamp)

        self.assertEqual(result, date(2025, 1, 2))


if __name__ == "__main__":
    unittest.main()
