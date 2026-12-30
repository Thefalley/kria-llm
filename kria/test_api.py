import io
import json
import os
import socket
import subprocess
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from kria import api, demo, verify_board, worker


class Fixture:
    def __init__(self):
        self.calls = []

    def generate(self, model, prompt, limit):
        self.calls.append((model, prompt, limit))
        if prompt == "long":
            raise ValueError("context full")
        yield "fixture:"
        yield model


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture()
        self.routes = dict.fromkeys(api.MODELS, self.fixture)
        self.server = api.API(self.routes, "local-test", port=0)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, model="qwen3-0.6b", auth="local-test", prompt="año", **kw):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(conn.close)
        headers = {"Authorization": "Bearer " + auth}
        if model is None:
            conn.request("GET", "/v1/models", headers=headers)
        else:
            body = dict(model=model, messages=[dict(role="user", content=prompt)])
            body.update(kw)
            conn.request("POST", "/v1/chat/completions", json.dumps(body), headers)
        resp = conn.getresponse()
        return resp.status, resp.read().decode()

    def test_routes(self):
        status, body = self.request(None)
        self.assertEqual(status, 200)
        self.assertEqual({m["id"] for m in json.loads(body)["data"]},
                         {"qwen3-0.6b", "qwen3.5-0.8b", "llama2-7b", "bitnet-2b-4t",
                          "gemma-3-270m-it", "gemma-3-1b-it", "qwen3-0.6b-code", "qwen3-0.6b-1k"})
        for model in api.MODELS:
            status, body = self.request(model)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["choices"][0]["message"]["content"], "fixture:" + model)
            self.assertEqual(self.fixture.calls[-1], (model, "año", 96))

    def test_stream(self):
        status, body = self.request(stream=True)
        self.assertEqual(status, 200)
        chunks = [s.removeprefix("data: ") for s in body.splitlines() if s]
        self.assertEqual(chunks.pop(), "[DONE]")
        choices = [json.loads(chunk)["choices"][0] for chunk in chunks]
        self.assertEqual("".join(c["delta"].get("content", "") for c in choices), "fixture:qwen3-0.6b")
        self.assertEqual(choices[-1]["finish_reason"], "stop")
        self.assertEqual(self.request(prompt="long", stream=True)[0], 400)

    def test_no_fallback(self):
        del self.routes["llama2-7b"]
        self.assertEqual(self.request("llama2-7b")[0], 422)
        self.assertEqual(self.request("other")[0], 400)
        self.assertEqual(self.request(auth="wrong")[0], 401)
        for data in ({"max_tokens": 0}, {"max_tokens": 97}, {"tools": [{}]},
                     {"messages": [{"role": "user", "content": "hi"}] * 2}):
            self.assertEqual(self.request(**data)[0], 400)
        self.assertEqual(self.fixture.calls, [])

    def test_preserve_other_instructions(self):
        self.request(messages=[dict(role="system", content="Use Spanish."),
                               dict(role="user", content="Explain.")])
        self.assertEqual(self.fixture.calls[-1][1], "Use Spanish.\nExplain.")
        self.request(model="gemma-3-1b-it", messages=[dict(role="system", content="Use Spanish."),
                                                    dict(role="user", content=" Explain.  ")])
        self.assertEqual(self.fixture.calls[-1][1], "Use Spanish.\n\nExplain.")

    def test_board_protocol(self):
        for prompt in ("hola", "long"):
            query = worker.line(model="qwen3.5-0.8b", prompt=prompt, limit=20)
            source = io.BytesIO(b"".join(worker.respond(self.fixture, query)))
            if prompt == "long":
                with self.assertRaises(ValueError):
                    list(worker.receive(source))
            else:
                self.assertEqual("".join(worker.receive(source)), "fixture:qwen3.5-0.8b")
        with self.assertRaises(RuntimeError):
            list(worker.receive(io.BytesIO(b"")))
        with self.assertRaises(ValueError):
            worker.Remote("-oBad")

    def test_long_profile_conversation(self):
        msgs = [dict(role="user", content="My code is red."), dict(role="assistant", content="OK"),
                dict(role="user", content="Which code?")]
        model = "qwen3-0.6b-1k"
        self.assertEqual(self.request(model, messages=msgs)[0], 200)
        self.assertEqual(self.fixture.calls[-1][1], "My code is red.<|im_end|>\n<|im_start|>assistant\n"
                         "OK<|im_end|>\n<|im_start|>user\nWhich code?")
        self.assertEqual(self.request(model, messages=msgs[:2])[0], 400)
        self.assertEqual(self.request(model, messages=[msgs[0]]*3)[0], 400)
        self.assertEqual(self.request(model, prompt="<|im_start|>")[0], 400)
        self.assertEqual(self.request("qwen3-0.6b", messages=msgs)[0], 400)

    def test_worker_catalog(self):
        self.fixture.models = lambda: ["gemma-3-270m-it", "unknown"]
        def exchange(request):
            return worker.receive(io.BytesIO(b"".join(worker.respond(self.fixture, request))))
        self.fixture.exchange = exchange
        self.assertEqual(worker.available(self.fixture), ["gemma-3-270m-it"])
        self.assertFalse(self.fixture.calls)
        self.fixture.models = lambda: []
        with self.assertRaises(RuntimeError):
            worker.available(self.fixture)
        self.fixture.exchange = lambda _: worker.receive(io.BytesIO(
            worker.line(error="Invalid request", invalid=True)))
        self.assertEqual(worker.available(self.fixture), ["qwen3-0.6b", "qwen3.5-0.8b"])

    def test_tunnel(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(4)
            def forward():
                with listener.accept()[0] as peer, peer.makefile("rb") as reader:
                    for chunk in worker.respond(self.fixture, reader.readline()):
                        peer.sendall(chunk)

            relay = threading.Thread(target=forward, daemon=True)
            relay.start()
            client = demo.Tunnel(listener.getsockname()[1])
            self.assertEqual("".join(client.generate("qwen3-0.6b", "¿Qué tal?", 32)),
                             "fixture:qwen3-0.6b")
            relay.join(4)
            self.assertEqual(self.fixture.calls, [("qwen3-0.6b", "¿Qué tal?", 32)])
        with self.assertRaises(ValueError):
            demo.Tunnel(-1)

    def test_require_physical_evidence(self):
        body = "1. hardware path\ncase0 420 cycles\nbit-exact\nALL PASS\n"
        verify_board.verify_output("TARS-mini: {'version': 262144}\n" + body)
        for bad in (body.replace("420", "0"), body.replace("bit-exact", "MISMATCH"),
                    "TARS-mini: {'backend': 'golden model'}\n" + body,
                    body.replace("ALL PASS", "FAILED")):
            with self.assertRaises(RuntimeError):
                verify_board.verify_output(bad)

    @unittest.skipUnless(os.environ.get("TEST_OPENCODE") == "1", "opt-in OpenCode CLI integration")
    def test_real_opencode(self):
        """Real CLI and HTTP, fixture responses only. No board or model needed."""
        self.assertTrue(demo.EXE.is_file())
        run = subprocess.run
        results = []

        def capture(cmd, **kwargs):
            result = run(cmd, **kwargs, capture_output=True, timeout=45)
            results.append(result.stdout.decode("utf-8", "replace"))
            self.assertEqual(result.returncode, 0, result.stderr)
            return result

        with tempfile.TemporaryDirectory() as tmp, patch.object(demo, "HOME", Path(tmp)), \
                patch.object(subprocess, "run", capture):
            demo.launch(["models"], "local-test")
            self.assertEqual(set(results.pop().splitlines()), {"kria/" + m for m in api.MODELS})
            demo.launch(["models"], "local-test", models=["gemma-3-270m-it"])
            self.assertEqual(results.pop().splitlines(), ["kria/gemma-3-270m-it"])
            for model in api.MODELS:
                demo.launch(["run", "-m", "kria/" + model], "local-test",
                            port=self.server.server_port, prompt="Hola mundo")
                self.assertIn("fixture:" + model, results.pop())
                actual, prompt, limit = self.fixture.calls[-1]
                self.assertEqual((actual, limit), (model, 96))
                separator = "\n\n" if model.startswith("gemma-") else "\n"
                self.assertEqual(prompt, api.SYSTEM + separator + "Hola mundo")
            self.assertEqual(len(self.fixture.calls), len(api.MODELS))
