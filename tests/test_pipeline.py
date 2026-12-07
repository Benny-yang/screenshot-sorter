import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from PIL import Image

from sorter.pipeline import (
    SortRequest,
    build_report,
    discard_articles_by_topic,
    move_discarded,
    run_sort,
)
from sorter.result_store import ResultStore
from sorter.selection_store import SelectionStore
from sorter.vision_client import OllamaRequestError, OllamaUnavailableError

BOOK_REPLY = json.dumps(
    {"category": "book", "fields": {"title": "原子習慣"}, "is_confident": True},
    ensure_ascii=False,
)


class ScriptedVisionClient:
    """Returns queued replies; an Exception instance in the queue is raised instead."""

    def __init__(self, replies):
        self._replies = list(replies)
        self.call_count = 0
        self.prompts = []

    def recognize(self, image_bytes: bytes, prompt: str) -> str:
        self.call_count += 1
        self.prompts.append(prompt)
        reply = self._replies.pop(0) if self._replies else BOOK_REPLY
        if isinstance(reply, Exception):
            raise reply
        return reply


class PipelineTestCase(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        root = Path(self._temp_dir.name)
        self.source = root / "shots"
        self.output = root / "out"
        self.source.mkdir()

    def tearDown(self):
        self._temp_dir.cleanup()

    def add_image(self, name: str, color="white") -> Path:
        path = self.source / name
        Image.new("RGB", (300, 600), color).save(path)
        return path

    def sort_with(self, client, limit=None):
        request = SortRequest(
            source_dir=self.source, output_dir=self.output, limit=limit, today=date(2026, 12, 2)
        )
        return run_sort(request, client, report_progress=lambda message: None)

    def stored_records(self):
        return ResultStore(self.output / "results.jsonl").load_all()


class RunSortTest(PipelineTestCase):
    def test_each_image_is_recognised_and_stored(self):
        self.add_image("Screenshot_20240512-1.png", "white")
        self.add_image("Screenshot_20240513-1.png", "black")

        summary = self.sort_with(ScriptedVisionClient([]))

        records = self.stored_records()
        self.assertEqual(summary.recognised, 2)
        self.assertEqual([r.fields for r in records], [{"title": "原子習慣"}] * 2)
        self.assertEqual(records[0].captured_on, "2024-05-12")

    def test_second_run_skips_processed_images(self):
        self.add_image("a.png", "white")
        self.sort_with(ScriptedVisionClient([]))
        self.add_image("b.png", "black")
        client = ScriptedVisionClient([])

        summary = self.sort_with(client)

        self.assertEqual(client.call_count, 1)
        self.assertEqual(summary.already_done, 1)
        self.assertEqual(len(self.stored_records()), 2)

    def test_identical_files_are_recognised_once(self):
        self.add_image("a.png", "white")
        self.add_image("copy-of-a.png", "white")
        client = ScriptedVisionClient([])

        self.sort_with(client)

        self.assertEqual(client.call_count, 1)

    def test_limit_processes_only_first_images(self):
        for index, color in enumerate(["white", "black", "red"]):
            self.add_image(f"{index}.png", color)
        client = ScriptedVisionClient([])

        summary = self.sort_with(client, limit=2)

        self.assertEqual(client.call_count, 2)
        self.assertEqual(summary.remaining, 1)

    def test_invalid_reply_is_retried_once(self):
        self.add_image("a.png")
        client = ScriptedVisionClient(["not json", BOOK_REPLY])

        self.sort_with(client)

        self.assertEqual(client.call_count, 2)
        self.assertEqual(self.stored_records()[0].category, "book")

    def test_two_invalid_replies_fall_back_to_review(self):
        self.add_image("a.png")
        client = ScriptedVisionClient(["not json", '{"category": "nope"}'])

        summary = self.sort_with(client)

        record = self.stored_records()[0]
        self.assertEqual(summary.needs_review, 1)
        self.assertEqual(record.category, "other")
        self.assertFalse(record.is_confident)
        self.assertIn("模型回傳格式錯誤", record.error)

    def test_request_error_is_retried_then_recorded(self):
        self.add_image("a.png")
        failure = OllamaRequestError("timeout")
        client = ScriptedVisionClient([failure, failure])

        self.sort_with(client)

        self.assertIn("timeout", self.stored_records()[0].error)

    def test_unreadable_image_is_recorded_without_calling_model(self):
        (self.source / "broken.png").write_bytes(b"not an image")
        client = ScriptedVisionClient([])

        self.sort_with(client)

        self.assertEqual(client.call_count, 0)
        self.assertIn("無法讀取圖片", self.stored_records()[0].error)

    def test_ollama_unavailable_stops_the_run_and_keeps_earlier_results(self):
        self.add_image("a.png", "white")
        self.add_image("b.png", "black")
        client = ScriptedVisionClient([BOOK_REPLY, OllamaUnavailableError("down")])

        with self.assertRaises(OllamaUnavailableError):
            self.sort_with(client)

        self.assertEqual(len(self.stored_records()), 1)


    def test_prompt_carries_capture_date_and_today(self):
        self.add_image("Screenshot_20170412-1.png")
        client = ScriptedVisionClient([])

        self.sort_with(client)

        self.assertIn("截圖日期：2017-04-12", client.prompts[0])
        self.assertIn("今天日期：2026-12-02", client.prompts[0])

ARTICLE_REPLY = json.dumps(
    {"category": "article", "fields": {"title": "食譜", "source": "", "summary": ""},
     "is_confident": True},
    ensure_ascii=False,
)


class MoveDiscardedTest(PipelineTestCase):
    def selection_store(self):
        return SelectionStore(self.output / "selections.db")

    def discard(self, file_name):
        content_hash = next(r.content_hash for r in self.stored_records() if r.file_name == file_name)
        self.selection_store().set_discarded(content_hash, True)

    def test_only_discarded_screenshots_are_moved_and_records_follow(self):
        keep = self.add_image("keep.png", "white")
        drop = self.add_image("drop.png", "black")
        self.sort_with(ScriptedVisionClient([ARTICLE_REPLY, ARTICLE_REPLY]))
        self.discard("drop.png")

        moved = move_discarded(self.output)

        delete_dir = self.output / "待刪除"
        self.assertEqual(moved, [delete_dir / "drop.png"])
        self.assertTrue(keep.exists())
        self.assertFalse(drop.exists())
        paths = {r.file_name: r.source_path for r in self.stored_records()}
        self.assertEqual(paths["drop.png"], str(delete_dir / "drop.png"))

    def test_nothing_is_moved_without_a_manual_delete(self):
        self.add_image("book.png")
        self.sort_with(ScriptedVisionClient([BOOK_REPLY]))

        self.assertEqual(move_discarded(self.output), [])

    def test_running_twice_does_not_move_again(self):
        self.add_image("drop.png")
        self.sort_with(ScriptedVisionClient([ARTICLE_REPLY]))
        self.discard("drop.png")
        move_discarded(self.output)

        self.assertEqual(move_discarded(self.output), [])

    def test_name_clash_in_delete_folder_gets_suffix(self):
        self.add_image("drop.png")
        self.sort_with(ScriptedVisionClient([ARTICLE_REPLY]))
        self.discard("drop.png")
        (self.output / "待刪除").mkdir(parents=True)
        (self.output / "待刪除" / "drop.png").write_bytes(b"other")

        self.assertEqual(move_discarded(self.output), [self.output / "待刪除" / "drop_1.png"])

    def test_restored_screenshot_stays(self):
        keep = self.add_image("keep.png")
        self.sort_with(ScriptedVisionClient([ARTICLE_REPLY]))
        self.discard("keep.png")
        self.selection_store().set_discarded(self.stored_records()[0].content_hash, False)

        self.assertEqual(move_discarded(self.output), [])
        self.assertTrue(keep.exists())


class BuildReportTest(PipelineTestCase):
    def test_report_writes_html_and_thumbnails(self):
        self.add_image("a.png")
        self.sort_with(ScriptedVisionClient([]))

        report_path = build_report(self.output)

        self.assertEqual(report_path, self.output / "index.html")
        self.assertIn("原子習慣", report_path.read_text(encoding="utf-8"))
        self.assertEqual(len(list((self.output / "thumbs").glob("*.jpg"))), 1)

    def test_report_links_guide_page_only_when_it_exists(self):
        self.add_image("a.png")
        self.sort_with(ScriptedVisionClient([]))

        without_guide = build_report(self.output).read_text(encoding="utf-8")
        (self.output / "books.html").write_text("<html>guide</html>", encoding="utf-8")
        with_guide = build_report(self.output).read_text(encoding="utf-8")

        self.assertIn('"guideFile": null', without_guide)
        self.assertIn('"guideFile": "books.html"', with_guide)

    def test_missing_source_image_does_not_break_report(self):
        image = self.add_image("a.png")
        self.sort_with(ScriptedVisionClient([]))
        image.unlink()

        with self.assertLogs("sorter.pipeline", level="WARNING"):
            report_path = build_report(self.output)

        self.assertTrue(report_path.exists())


class DiscardArticlesByTopicTest(PipelineTestCase):
    def test_stock_and_chat_are_discarded_except_already_discarded(self):
        store = SelectionStore(self.output / "selections.db")
        store.set_discarded("old", True)

        discarded = discard_articles_by_topic(
            self.output, {"s": "stock", "c": "chat", "r": "recipe", "old": "stock"})

        self.assertEqual(discarded, ["c", "s"])
        self.assertEqual(store.discards(), {"c", "s", "old"})


if __name__ == "__main__":
    unittest.main()
