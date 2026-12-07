import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from sorter.vision_client import OllamaRequestError, OllamaUnavailableError, OllamaVisionClient


class FakeOllamaHandler(BaseHTTPRequestHandler):
    installed_models = ["qwen3-vl:8b-instruct"]
    chat_status = 200
    chat_reply = '{"category": "book", "fields": {"title": "x"}, "is_confident": true}'
    received_bodies: list = []

    def do_GET(self):
        if self.path == "/api/tags":
            self._send_json(200, {"models": [{"name": name} for name in self.installed_models]})
        else:
            self._send_json(404, {})

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(length))
        FakeOllamaHandler.received_bodies.append(body)
        if self.chat_status != 200:
            self._send_json(self.chat_status, {"error": "model crashed"})
            return
        self._send_json(200, {"message": {"role": "assistant", "content": self.chat_reply}})

    def _send_json(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class OllamaVisionClientTest(unittest.TestCase):
    def setUp(self):
        FakeOllamaHandler.installed_models = ["qwen3-vl:8b-instruct"]
        FakeOllamaHandler.chat_status = 200
        FakeOllamaHandler.received_bodies = []
        self.server = HTTPServer(("127.0.0.1", 0), FakeOllamaHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = OllamaVisionClient(base_url=f"http://127.0.0.1:{self.server.server_port}")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_check_ready_passes_when_model_installed(self):
        self.client.check_ready()

    def test_check_ready_fails_when_model_missing(self):
        FakeOllamaHandler.installed_models = ["llama3:8b"]

        with self.assertRaisesRegex(OllamaUnavailableError, "ollama pull qwen3-vl:8b-instruct"):
            self.client.check_ready()

    def test_check_ready_fails_when_server_down(self):
        client = OllamaVisionClient(base_url="http://127.0.0.1:9")

        with self.assertRaises(OllamaUnavailableError):
            client.check_ready()

    def test_recognize_sends_image_schema_and_returns_content(self):
        reply = self.client.recognize(b"jpeg-bytes", "請辨識")

        self.assertEqual(reply, FakeOllamaHandler.chat_reply)
        body = FakeOllamaHandler.received_bodies[0]
        self.assertEqual(body["model"], "qwen3-vl:8b-instruct")
        self.assertFalse(body["stream"])
        self.assertIn("anyOf", body["format"])
        self.assertEqual(body["messages"][0]["content"], "請辨識")
        image = body["messages"][0]["images"][0]
        self.assertEqual(base64.b64decode(image), b"jpeg-bytes")

    def test_recognize_raises_on_server_error(self):
        FakeOllamaHandler.chat_status = 500

        with self.assertRaisesRegex(OllamaRequestError, "500"):
            self.client.recognize(b"jpeg-bytes", "請辨識")


if __name__ == "__main__":
    unittest.main()
