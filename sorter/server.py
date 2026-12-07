"""Local web server: serves the report and saves which list entries the user keeps."""

import json
import mimetypes
from dataclasses import asdict
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sorter.result_store import ResultStore
from sorter.selection_store import DATABASE_FILE_NAME, InvalidSelection, SelectionStore

SELECTIONS_PATH = "/api/selections"
DELETIONS_PATH = "/api/deletions"
LIST_EXCLUSIONS_PATH = "/api/list-exclusions"
DISCARDS_PATH = "/api/discards"
ORIGINAL_PREFIX = "/original/"
MAX_BODY_BYTES = 10_000


class ReportRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, selection_store: SelectionStore, results: ResultStore, **kwargs):
        self._selection_store = selection_store
        self._results = results
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self.path == SELECTIONS_PATH:
            self._send_json(HTTPStatus.OK, [asdict(s) for s in self._selection_store.list_all()])
        elif self.path == DELETIONS_PATH:
            self._send_json(HTTPStatus.OK, self._selection_store.deletion_choices())
        elif self.path == LIST_EXCLUSIONS_PATH:
            self._send_json(HTTPStatus.OK, sorted(self._selection_store.list_exclusions()))
        elif self.path == DISCARDS_PATH:
            self._send_json(HTTPStatus.OK, sorted(self._selection_store.discards()))
        elif self.path.startswith(ORIGINAL_PREFIX):
            self._send_original(self.path.removeprefix(ORIGINAL_PREFIX))
        else:
            super().do_GET()

    def do_PUT(self):
        routes = {
            SELECTIONS_PATH: self._save_selection,
            DELETIONS_PATH: self._save_deletion_choice,
            LIST_EXCLUSIONS_PATH: self._save_list_exclusion,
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

    def _save_selection(self, payload: dict) -> dict:
        selection = self._selection_store.set_selected(
            payload.get("category"), payload.get("name"), payload.get("selected") is True
        )
        return asdict(selection)

    def _save_deletion_choice(self, payload: dict) -> dict:
        content_hash = payload.get("hash")
        if self._find_record(content_hash) is None:
            raise InvalidSelection("找不到這張截圖")
        self._selection_store.set_deletion_choice(content_hash, payload.get("deletable"))
        return {"hash": content_hash, "deletable": payload.get("deletable")}

    def _save_discard(self, payload: dict) -> dict:
        content_hash = payload.get("hash")
        if self._find_record(content_hash) is None:
            raise InvalidSelection("找不到這張截圖")
        self._selection_store.set_discarded(content_hash, payload.get("discarded"))
        return {"hash": content_hash, "discarded": payload.get("discarded")}

    def _save_list_exclusion(self, payload: dict) -> dict:
        content_hashes = payload.get("hashes")
        if isinstance(content_hashes, list):
            known = {record.content_hash for record in self._results.load_all()}
            if any(content_hash not in known for content_hash in content_hashes):
                raise InvalidSelection("找不到這張截圖")
        self._selection_store.set_list_exclusion(content_hashes, payload.get("excluded"))
        return {"hashes": content_hashes, "excluded": payload.get("excluded")}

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
