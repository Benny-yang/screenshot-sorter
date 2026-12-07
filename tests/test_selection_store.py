import tempfile
import unittest
from pathlib import Path

from sorter.selection_store import InvalidSelection, Selection, SelectionStore


class SelectionStoreTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self._temp_dir.name) / "out" / "selections.db"
        self.store = SelectionStore(self.database_path)

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_new_store_is_empty(self):
        self.assertEqual(self.store.list_all(), [])

    def test_selected_entry_is_listed_and_survives_reopen(self):
        self.store.set_selected("book", " 原子 習慣 ", True)

        reopened = SelectionStore(self.database_path)

        self.assertEqual(reopened.list_all(), [Selection("book", "原子習慣", "原子 習慣")])

    def test_selecting_twice_keeps_one_row(self):
        self.store.set_selected("book", "原子習慣", True)
        self.store.set_selected("book", "原子 習慣", True)

        self.assertEqual(len(self.store.list_all()), 1)

    def test_unselect_removes_entry(self):
        self.store.set_selected("music", "晴天", True)

        self.store.set_selected("music", "晴天", False)

        self.assertEqual(self.store.list_all(), [])

    def test_unselecting_unknown_entry_is_harmless(self):
        self.store.set_selected("music", "晴天", False)

        self.assertEqual(self.store.list_all(), [])

    def test_same_name_in_different_categories_is_separate(self):
        self.store.set_selected("book", "沙丘", True)
        self.store.set_selected("video", "沙丘", True)

        self.assertEqual([s.category for s in self.store.list_all()], ["book", "video"])

    def test_unknown_category_is_rejected(self):
        with self.assertRaises(InvalidSelection):
            self.store.set_selected("other", "x", True)

    def test_blank_or_non_string_name_is_rejected(self):
        for bad_name in ("", "   ", None, 123):
            with self.assertRaises(InvalidSelection):
                self.store.set_selected("book", bad_name, True)

    def test_overlong_name_is_rejected(self):
        with self.assertRaises(InvalidSelection):
            self.store.set_selected("book", "字" * 501, True)


class DeletionChoiceTest(SelectionStoreTest):
    def test_no_choices_at_first(self):
        self.assertEqual(self.store.deletion_choices(), {})

    def test_choice_is_saved_and_can_be_changed(self):
        self.store.set_deletion_choice("h1", True)
        self.store.set_deletion_choice("h1", False)

        self.assertEqual(SelectionStore(self.database_path).deletion_choices(), {"h1": False})

    def test_invalid_hash_or_choice_is_rejected(self):
        for bad_hash, bad_choice in (("", True), (None, True), ("x" * 65, True), ("h1", "yes"), ("h1", None)):
            with self.assertRaises(InvalidSelection):
                self.store.set_deletion_choice(bad_hash, bad_choice)


class ListExclusionTest(SelectionStoreTest):
    def test_no_exclusions_at_first(self):
        self.assertEqual(self.store.list_exclusions(), set())

    def test_exclude_then_restore(self):
        self.store.set_list_exclusion(["h1", "h2", "h1"], True)
        self.assertEqual(SelectionStore(self.database_path).list_exclusions(), {"h1", "h2"})

        self.store.set_list_exclusion(["h1"], False)

        self.assertEqual(self.store.list_exclusions(), {"h2"})

    def test_invalid_request_is_rejected(self):
        for bad_hashes, bad_flag in (([], True), ("h1", True), ([""], True), (["h1"], "yes"), (["x"] * 1001, True)):
            with self.assertRaises(InvalidSelection):
                self.store.set_list_exclusion(bad_hashes, bad_flag)


class DiscardTest(SelectionStoreTest):
    def test_discard_hides_and_marks_for_deletion(self):
        self.store.set_deletion_choice("h1", False)

        self.store.set_discarded("h1", True)

        reopened = SelectionStore(self.database_path)
        self.assertEqual(reopened.discards(), {"h1"})
        self.assertEqual(reopened.deletion_choices(), {"h1": True})

    def test_restore_returns_decision_to_defaults(self):
        self.store.set_discarded("h1", True)

        self.store.set_discarded("h1", False)

        self.assertEqual(self.store.discards(), set())
        self.assertEqual(self.store.deletion_choices(), {})

    def test_invalid_discard_is_rejected(self):
        for bad_hash, bad_flag in (("", True), (None, True), ("h1", "yes")):
            with self.assertRaises(InvalidSelection):
                self.store.set_discarded(bad_hash, bad_flag)


if __name__ == "__main__":
    unittest.main()
