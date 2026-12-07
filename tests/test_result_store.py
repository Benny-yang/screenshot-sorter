import tempfile
import unittest
from pathlib import Path

from sorter.result_store import ResultStore, SortedRecord


def make_record(content_hash="h1", category="book", fields=None, **overrides):
    values = dict(
        content_hash=content_hash,
        file_name=f"{content_hash}.png",
        source_path=f"/shots/{content_hash}.png",
        captured_on="2024-05-12",
        category=category,
        fields=fields if fields is not None else {"title": "原子習慣"},
        is_confident=True,
        error="",
    )
    values.update(overrides)
    return SortedRecord(**values)


class ResultStoreTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self._temp_dir.name) / "out" / "results.jsonl"

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_empty_store_has_no_records(self):
        store = ResultStore(self.path)

        self.assertEqual(store.load_all(), [])
        self.assertEqual(store.processed_hashes(), set())

    def test_appended_records_are_read_back_in_order(self):
        store = ResultStore(self.path)
        first, second = make_record("h1"), make_record("h2", category="music")

        store.append(first)
        store.append(second)

        self.assertEqual(ResultStore(self.path).load_all(), [first, second])
        self.assertEqual(store.processed_hashes(), {"h1", "h2"})

    def test_later_record_for_same_hash_wins(self):
        store = ResultStore(self.path)
        store.append(make_record("h1", fields={"title": "舊"}))
        store.append(make_record("h1", fields={"title": "新"}))

        records = store.load_all()

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].fields, {"title": "新"})

    def test_record_with_removed_category_is_skipped_so_it_is_redone(self):
        store = ResultStore(self.path)
        store.append(make_record("h1", category="video_code", fields={"code": "X"}))
        store.append(make_record("h2"))

        with self.assertLogs("sorter.result_store", level="WARNING"):
            records = store.load_all()

        self.assertEqual([r.content_hash for r in records], ["h2"])
        self.assertEqual(store.processed_hashes(), {"h2"})

    def test_old_lines_with_delete_verdict_still_load(self):
        self.path.parent.mkdir(parents=True)
        line = ('{"content_hash": "h1", "file_name": "a.png", "source_path": "/a.png", "captured_on": "2024-01-01", '
                '"category": "book", "fields": {"title": "x"}, "is_confident": true, "error": "", '
                '"is_deletable": true, "delete_reason": "已記到清單"}')
        self.path.write_text(line + "\n", encoding="utf-8")

        self.assertEqual([r.content_hash for r in ResultStore(self.path).load_all()], ["h1"])

    def test_truncated_last_line_from_crash_is_ignored(self):
        store = ResultStore(self.path)
        store.append(make_record("h1"))
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write('{"content_hash": "h2", "file_na')

        with self.assertLogs("sorter.result_store", level="WARNING"):
            records = store.load_all()

        self.assertEqual([record.content_hash for record in records], ["h1"])

    def test_chinese_text_is_stored_readably(self):
        store = ResultStore(self.path)

        store.append(make_record("h1"))

        self.assertIn("原子習慣", self.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
