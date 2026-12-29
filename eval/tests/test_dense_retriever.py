"""The dense reference retriever against a stub endpoint, then offline from its cache."""
import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "retrievers"))

import dense  # noqa: E402

MODEL = "stub-qwen3-embedding"


class Stub(BaseHTTPRequestHandler):
    inputs = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Stub.inputs += body["input"]
        data = [{"index": i, "embedding": [1.0 + text.count(c) for c in "aeiourst"]}
                for i, text in enumerate(body["input"])]
        reply = json.dumps({"model": body["model"], "data": data[::-1]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


class DenseRetrieverTest(unittest.TestCase):
    def setUp(self):
        Stub.inputs = []
        self.server = HTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_dense(self, out, *arguments, port=None):
        with contextlib.redirect_stdout(io.StringIO()):
            dense.main(["--cache", str(self.folder / "cache.json"), "--out", str(self.folder / out),
                        "--base-url", f"http://127.0.0.1:{port or self.server.server_port}/v1", *arguments])

    def test_cached_run_is_identical_and_needs_no_endpoint(self):
        self.run_dense("first", "--model", MODEL)
        asked = [text for text in Stub.inputs if text.startswith(dense.QWEN3_QUERY)]
        self.assertEqual((len(Stub.inputs), len(asked)), (88, 44))
        self.run_dense("second", port=9)  # Nothing listens on the discard port.
        self.assertEqual(len(Stub.inputs), 88)
        for name in ("dense.selected.json", "dense.corpus.json", "hybrid-bm25.selected.json", "summary.json"):
            self.assertEqual((self.folder / "first" / name).read_bytes(), (self.folder / "second" / name).read_bytes())
        run = json.loads((self.folder / "first/hybrid-bm25.corpus.json").read_text())
        self.assertEqual((run["run_metadata"]["model"], run["run_metadata"]["dimensions"]), (MODEL, 8))

    def test_a_cache_is_never_shared_between_models(self):
        self.run_dense("first", "--model", MODEL)
        with self.assertRaisesRegex(SystemExit, "another model"):
            self.run_dense("second", "--model", "other")

    def test_heldout_split_and_remote_hosts_are_refused(self):
        with self.assertRaisesRegex(SystemExit, "held out"):
            self.run_dense("out", "--model", MODEL, "--split", "test")
        with self.assertRaisesRegex(SystemExit, "local endpoint"):
            dense.request_vectors("https://api.example.com/v1", MODEL, ["text"])
        self.assertEqual(Stub.inputs, [])

    def test_fusion_rewards_agreement(self):
        a, b, c = ({"document_id": "d", "page": page} for page in (1, 2, 3))
        self.assertEqual([item["page"] for item in dense.fuse([a, b], [b, c])], [2, 1, 3])


if __name__ == "__main__":
    unittest.main()
