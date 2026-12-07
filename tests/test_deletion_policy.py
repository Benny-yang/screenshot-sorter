import unittest

from sorter.deletion_policy import hashes_kept_by_list, should_delete
from sorter.result_store import SortedRecord
from sorter.selection_store import Selection


def make_record(content_hash="h1", category="book", fields=None, is_deletable=True):
    return SortedRecord(
        content_hash=content_hash, file_name=f"{content_hash}.png", source_path=f"/x/{content_hash}.png",
        captured_on="2024-01-01", category=category, fields=fields or {"title": "原子 習慣"},
        is_confident=True, error="", is_deletable=is_deletable,
    )


class HashesKeptByListTest(unittest.TestCase):
    def test_screenshots_of_checked_name_are_kept(self):
        records = [make_record("h1"), make_record("h2", fields={"title": "沙丘"})]

        kept = hashes_kept_by_list(records, [Selection("book", "原子習慣", "原子習慣")], set())

        self.assertEqual(kept, {"h1"})

    def test_screenshot_taken_out_of_list_is_not_kept(self):
        records = [make_record("h1"), make_record("h2")]

        kept = hashes_kept_by_list(records, [Selection("book", "原子習慣", "原子習慣")], {"h2"})

        self.assertEqual(kept, {"h1"})

    def test_same_name_in_other_category_is_not_kept(self):
        records = [make_record("h1", category="video", fields={"title": "原子習慣"})]

        self.assertEqual(hashes_kept_by_list(records, [Selection("book", "原子習慣", "原子習慣")], set()), set())

    def test_unnamed_categories_are_never_kept_by_list(self):
        records = [make_record("h1", category="other", fields={"description": "原子習慣"})]

        self.assertEqual(hashes_kept_by_list(records, [Selection("book", "", "")], set()), set())


class ShouldDeleteTest(unittest.TestCase):
    def test_follows_ai_verdict_without_user_input(self):
        self.assertTrue(should_delete(make_record(is_deletable=True), {}, set()))
        self.assertFalse(should_delete(make_record(is_deletable=False), {}, set()))

    def test_list_keep_overrides_ai(self):
        self.assertFalse(should_delete(make_record(is_deletable=True), {}, {"h1"}))

    def test_own_choice_overrides_everything(self):
        self.assertTrue(should_delete(make_record(is_deletable=False), {"h1": True}, {"h1"}))
        self.assertFalse(should_delete(make_record(is_deletable=True), {"h1": False}, set()))


if __name__ == "__main__":
    unittest.main()
