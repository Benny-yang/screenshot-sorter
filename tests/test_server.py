import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from sorter.result_store import ResultStore, SortedRecord
from sorter.server import create_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.output = Path(self._temp_dir.name) / "out"
        self.output.mkdir()
        (self.output / "index.html").write_text("<html>report</html>", encoding="utf-8")
        self.original = Path(self._temp_dir.name) / "shot.png"
        self.original.write_bytes(b"png-bytes")
        ResultStore(self.output / "results.jsonl").append(
            SortedRecord(
                content_hash="h1", file_name="shot.png", source_path=str(self.original),
                captured_on="2024-01-01", category="book", fields={"title": "原子習慣"},
                is_confident=True, error="",
            )
        )
        self.server = create_server(self.output, port=0, results_file_name="results.jsonl")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._temp_dir.cleanup()

    def request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base_url + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_serves_report_page(self):
        status, body = self.request("GET", "/index.html")

        self.assertEqual((status, body), (200, b"<html>report</html>"))

    def test_put_then_get_selection(self):
        status, _ = self.request("PUT", "/api/selections",
                                 {"category": "book", "name": "原子習慣", "selected": True})
        _, body = self.request("GET", "/api/selections")

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body),
                         [{"category": "book", "name_key": "原子習慣", "name": "原子習慣"}])

    def test_unselect_removes_selection(self):
        self.request("PUT", "/api/selections", {"category": "book", "name": "x", "selected": True})
        self.request("PUT", "/api/selections", {"category": "book", "name": "x", "selected": False})

        _, body = self.request("GET", "/api/selections")

        self.assertEqual(json.loads(body), [])

    def test_invalid_selection_returns_400_with_message(self):
        status, body = self.request("PUT", "/api/selections",
                                    {"category": "other", "name": "x", "selected": True})

        self.assertEqual(status, 400)
        self.assertIn("不支援的分類", json.loads(body)["error"])

    def test_non_json_body_returns_400(self):
        request = urllib.request.Request(self.base_url + "/api/selections", data=b"oops", method="PUT")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request)
        caught.exception.close()

        self.assertEqual(caught.exception.code, 400)

    def test_put_then_get_deletion_choice(self):
        status, _ = self.request("PUT", "/api/deletions", {"hash": "h1", "deletable": False})
        _, body = self.request("GET", "/api/deletions")

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"h1": False})

    def test_deletion_choice_for_unknown_screenshot_returns_400(self):
        status, body = self.request("PUT", "/api/deletions", {"hash": "nope", "deletable": True})

        self.assertEqual(status, 400)
        self.assertIn("找不到這張截圖", json.loads(body)["error"])

    def test_non_boolean_deletion_choice_returns_400(self):
        status, _ = self.request("PUT", "/api/deletions", {"hash": "h1", "deletable": "yes"})

        self.assertEqual(status, 400)

    def test_put_then_get_list_exclusion(self):
        status, _ = self.request("PUT", "/api/list-exclusions", {"hashes": ["h1"], "excluded": True})
        _, body = self.request("GET", "/api/list-exclusions")

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), ["h1"])

    def test_list_exclusion_for_unknown_screenshot_returns_400(self):
        status, body = self.request("PUT", "/api/list-exclusions", {"hashes": ["nope"], "excluded": True})

        self.assertEqual(status, 400)
        self.assertIn("找不到這張截圖", json.loads(body)["error"])

    def test_discard_then_get(self):
        status, _ = self.request("PUT", "/api/discards", {"hash": "h1", "discarded": True})
        _, discards = self.request("GET", "/api/discards")
        _, choices = self.request("GET", "/api/deletions")

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(discards), ["h1"])
        self.assertEqual(json.loads(choices), {"h1": True})

    def test_discard_unknown_screenshot_returns_400(self):
        status, _ = self.request("PUT", "/api/discards", {"hash": "nope", "discarded": True})

        self.assertEqual(status, 400)

    def test_put_to_unknown_path_returns_404(self):
        status, _ = self.request("PUT", "/api/other", {"x": 1})

        self.assertEqual(status, 404)

    def test_original_image_is_served_by_hash(self):
        status, body = self.request("GET", "/original/h1")

        self.assertEqual((status, body), (200, b"png-bytes"))

    def test_missing_original_returns_404(self):
        self.original.unlink()

        status, _ = self.request("GET", "/original/h1")

        self.assertEqual(status, 404)

    def test_unknown_hash_returns_404(self):
        status, _ = self.request("GET", "/original/nope")

        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
