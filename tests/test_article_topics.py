import json
import tempfile
import unittest
from pathlib import Path

from sorter.article_topics import (
    FALLBACK_TOPIC_CODE,
    InvalidTopicResponse,
    TopicStore,
    build_topic_prompt,
    build_topic_schema,
    classify_articles,
    hashes_to_discard,
    parse_topic_response,
)
from sorter.result_store import SortedRecord
from sorter.vision_client import OllamaRequestError


def make_record(content_hash, category="article", title="紅燒肉的做法", **overrides):
    values = dict(
        content_hash=content_hash, file_name=f"{content_hash}.png", source_path=f"/s/{content_hash}.png",
        captured_on="2024-01-01", category=category,
        fields={"title": title, "source": "愛料理", "summary": "三層肉醬油燉煮一小時"},
        is_confident=True, error="",
    )
    values.update(overrides)
    return SortedRecord(**values)


class ScriptedTextClient:
    """Returns queued replies; an Exception instance in the queue is raised instead."""

    def __init__(self, replies):
        self._replies = list(replies)
        self.prompts = []

    def complete_json(self, prompt, schema):
        self.prompts.append(prompt)
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def topic_reply(code):
    return json.dumps({"topic": code})


class PromptAndParseTest(unittest.TestCase):
    def test_prompt_contains_article_text_and_choices(self):
        prompt = build_topic_prompt(make_record("h1"))

        self.assertIn("紅燒肉的做法", prompt)
        self.assertIn("三層肉醬油燉煮一小時", prompt)
        self.assertIn("recipe：食譜／料理", prompt)

    def test_schema_restricts_topic_to_known_codes(self):
        self.assertIn("stock", build_topic_schema()["properties"]["topic"]["enum"])

    def test_parse_valid_topic(self):
        self.assertEqual(parse_topic_response(topic_reply("finance")), "finance")

    def test_parse_rejects_unknown_topic_and_non_json(self):
        for raw in (topic_reply("cooking"), "not json", "[]"):
            with self.subTest(raw=raw), self.assertRaises(InvalidTopicResponse):
                parse_topic_response(raw)


class HashesToDiscardTest(unittest.TestCase):
    def test_stock_and_chat_are_discarded_unless_user_kept_them(self):
        topics = {"s": "stock", "c": "chat", "r": "recipe", "kept": "stock"}

        self.assertEqual(hashes_to_discard(topics, kept_by_user={"kept"}), ["c", "s"])


class TopicStoreTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self._temp_dir.name) / "topics.jsonl"

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_later_line_wins_and_bad_lines_are_skipped(self):
        store = TopicStore(self.path)
        store.append("h1", "recipe")
        store.append("h1", "health")
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write('{"hash": "h2", "topic": "nope"}\n{broken\n')

        with self.assertLogs("sorter.article_topics", level="WARNING"):
            topics = store.load_all()

        self.assertEqual(topics, {"h1": "health"})

    def test_missing_file_is_empty(self):
        self.assertEqual(TopicStore(self.path).load_all(), {})


class ClassifyArticlesTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.store = TopicStore(Path(self._temp_dir.name) / "topics.jsonl")

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_only_unclassified_articles_are_sent(self):
        self.store.append("done", "news")
        records = [make_record("done"), make_record("new"), make_record("book", category="book")]
        client = ScriptedTextClient([topic_reply("recipe")])

        summary = classify_articles(records, client, self.store, report_progress=lambda line: None)

        self.assertEqual(len(client.prompts), 1)
        self.assertEqual(self.store.load_all(), {"done": "news", "new": "recipe"})
        self.assertEqual((summary.classified, summary.fallback, summary.already_done), (1, 0, 1))
        self.assertEqual(summary.new_topics, {"new": "recipe"})

    def test_failures_fall_back_to_misc_and_are_counted(self):
        records = [make_record("h1"), make_record("h2")]
        client = ScriptedTextClient([OllamaRequestError("timeout"), "garbage"])

        with self.assertLogs("sorter.article_topics", level="WARNING"):
            summary = classify_articles(records, client, self.store, report_progress=lambda line: None)

        self.assertEqual(self.store.load_all(), {"h1": FALLBACK_TOPIC_CODE, "h2": FALLBACK_TOPIC_CODE})
        self.assertEqual(summary.fallback, 2)


if __name__ == "__main__":
    unittest.main()
