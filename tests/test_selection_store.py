import tempfile
import unittest
from pathlib import Path

from sorter.selection_store import InvalidSelection, SelectionStore


class DiscardTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self._temp_dir.name) / "out" / "selections.db"
        self.store = SelectionStore(self.database_path)

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_new_store_has_no_discards(self):
        self.assertEqual(self.store.discards(), set())

    def test_discard_survives_reopen(self):
        self.store.set_discarded("h1", True)

        self.assertEqual(SelectionStore(self.database_path).discards(), {"h1"})

    def test_discarding_twice_keeps_one_row(self):
        self.store.set_discarded("h1", True)
        self.store.set_discarded("h1", True)

        self.assertEqual(self.store.discards(), {"h1"})

    def test_restore_removes_discard(self):
        self.store.set_discarded("h1", True)

        self.store.set_discarded("h1", False)

        self.assertEqual(self.store.discards(), set())

    def test_restoring_unknown_screenshot_is_harmless(self):
        self.store.set_discarded("h1", False)

        self.assertEqual(self.store.discards(), set())

    def test_invalid_discard_is_rejected(self):
        for bad_hash, bad_flag in (("", True), (None, True), ("x" * 65, True), ("h1", "yes"), ("h1", None)):
            with self.assertRaises(InvalidSelection):
                self.store.set_discarded(bad_hash, bad_flag)


if __name__ == "__main__":
    unittest.main()
