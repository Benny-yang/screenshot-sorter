import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sorter import cli
from sorter.vision_client import OllamaUnavailableError


class CliTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self._temp_dir.name)

    def tearDown(self):
        self._temp_dir.cleanup()

    def test_report_only_builds_page_without_model(self):
        output = self.root / "out"
        stdout = io.StringIO()

        with mock.patch.object(cli, "OllamaVisionClient") as client_class:
            with contextlib.redirect_stdout(stdout):
                exit_code = cli.main([str(self.root), "--out", str(output), "--report-only"])

        self.assertEqual(exit_code, 0)
        client_class.assert_not_called()
        self.assertTrue((output / "index.html").exists())

    def test_ollama_unavailable_exits_with_error_message(self):
        stderr = io.StringIO()
        with mock.patch.object(cli, "OllamaVisionClient") as client_class:
            client_class.return_value.check_ready.side_effect = OllamaUnavailableError("連不到")
            with contextlib.redirect_stderr(stderr):
                exit_code = cli.main([str(self.root), "--out", str(self.root / "out")])

        self.assertEqual(exit_code, 1)
        self.assertIn("連不到", stderr.getvalue())

    def test_move_discarded_runs_without_model(self):
        output = self.root / "out"
        with mock.patch.object(cli, "OllamaVisionClient") as client_class, \
                mock.patch.object(cli, "move_discarded", return_value=[]) as mover:
            with contextlib.redirect_stdout(io.StringIO()):
                exit_code = cli.main([str(self.root), "--out", str(output), "--move-deletable"])

        self.assertEqual(exit_code, 0)
        mover.assert_called_once_with(output)
        client_class.assert_not_called()

    def test_sorting_requires_source_folder(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["--out", str(self.root / "out")])

    def test_serve_builds_report_and_starts_server_without_source(self):
        output = self.root / "out"
        with mock.patch.object(cli, "create_server") as create_server:
            create_server.return_value.serve_forever.side_effect = KeyboardInterrupt
            with contextlib.redirect_stdout(io.StringIO()):
                exit_code = cli.main(["--out", str(output), "--serve", "--port", "9999"])

        self.assertEqual(exit_code, 0)
        create_server.assert_called_once_with(output, 9999, "results.jsonl")
        create_server.return_value.server_close.assert_called_once()
        self.assertTrue((output / "index.html").exists())

    def test_limit_must_be_positive(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main([str(self.root), "--out", "x", "--limit", "0"])


if __name__ == "__main__":
    unittest.main()
