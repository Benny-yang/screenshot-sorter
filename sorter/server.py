"""Local web server: serves the report and saves which screenshots the user deleted."""

import json
import mimetypes
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sorter.result_store import ResultStore
from sorter.selection_store import DATABASE_FILE_NAME, InvalidSelection, SelectionStore

DISCARDS_PATH = "/api/discards"
ORIGINAL_PREFIX = "/original/"
MAX_BODY_BYTES = 10_000


class ReportRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, selection_store: SelectionStore, results: ResultStore, **kwargs):
        self._selection_store = selection_store
        self._results = results
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self.path == DISCARDS_PATH:
            self._send_json(HTTPStatus.OK, sorted(self._selection_store.discards()))
        elif self.path.startswith(ORIGINAL_PREFIX):
            self._send_original(self.path.removeprefix(ORIGINAL_PREFIX))
        else:
            super().do_GET()

    def do_PUT(self):
        routes = {
            DISCARDS_PATH: self._save_discard,
        }
        save = routes.get(self.path)
        if save is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "找不到這個網址"})
            return
        try:
            response = save(self._read_json_body())
        except InvalidSelection as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self._send_json(HTTPStatus.OK, response)

    def _save_discard(self, payload: dict) -> dict:
        content_hash = payload.get("hash")
        if self._find_record(content_hash) is None:
            raise InvalidSelection("找不到這張截圖")
        self._selection_store.set_discarded(content_hash, payload.get("discarded"))
        return {"hash": content_hash, "discarded": payload.get("discarded")}

    def _find_record(self, content_hash: object):
        return next((r for r in self._results.load_all() if r.content_hash == content_hash), None)

    def log_message(self, format, *args):
        pass  # one line per thumbnail request would drown the terminal

    def _send_original(self, content_hash: str) -> None:
        record = self._find_record(content_hash)
        source = Path(record.source_path) if record else None
        if source is None or not source.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "原圖不存在"})
            return
        data = source.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(source.name)[0] or "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY_BYTES:
            raise InvalidSelection("請求內容長度不正確")
        try:
            payload = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as error:
            raise InvalidSelection("請求內容不是 JSON") from error
        if not isinstance(payload, dict):
            raise InvalidSelection("請求內容必須是物件")
        return payload

    def _send_json(self, status: HTTPStatus, payload) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def create_server(output_dir: Path, port: int, results_file_name: str) -> ThreadingHTTPServer:
    """Bound to 127.0.0.1 only, so nothing outside this Mac can reach it."""
    handler = partial(
        ReportRequestHandler,
        directory=str(output_dir),
        selection_store=SelectionStore(output_dir / DATABASE_FILE_NAME),
        results=ResultStore(output_dir / results_file_name),
    )
    return ThreadingHTTPServer(("127.0.0.1", port), handler)
