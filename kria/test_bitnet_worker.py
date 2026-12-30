"""Hardware-free tests of BitNet's native and kria.worker line protocols."""
import contextlib
import io
import json
from pathlib import Path
import types
import unittest
from unittest.mock import Mock, patch

from . import bitnet_worker as bitnet
from .worker import line, receive, respond


READY = """BitNet b1.58 on the KV260: 30 layers, hidden 2560
  /dev/udmabuf0 phys 0x0010000000 size 545259520: model3.bin 417546240 bytes
  /dev/udmabuf2 phys 0x0030000000 size 83886080: head3_t.bin 65667072 bytes
  KV cache float32, context 1024: 157 MB; 4 threads
  setup 3.11 s
"""
ANSWER = """7
8
128009
done 3 314.3
prompt 4 tokens 168.2 ms (23.78 tok/s), generated 3 146.1 ms (20.53 tok/s) dma_s2mm=10,12,16,11
"""


class BitNetTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stderr = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.check = self.stack.enter_context(patch.object(bitnet, "_check_pl", return_value=200000000))
        self.popen = self.stack.enter_context(patch.object(bitnet.subprocess, "Popen"))
        self.proc = self.popen.return_value
        self.proc.stdin = io.StringIO()
        self.proc.poll.return_value = None
        self.chat = types.SimpleNamespace(
            EOS=(128001, 128009),
            chat_text=Mock(return_value="User: café<|eot_id|>Assistant: "),
            parse_stats=lambda s: dict(prompt_tokens=int(s.split()[1]), prompt_ms=168.2,
                                       gen_tokens=int(s.split()[8]), gen_ms=146.1),
        )
        self.tok = Mock()
        self.tok.encode.return_value = [1, 2, 3, 4]
        self.tok.decode.side_effect = lambda ids: "caf\ufffd" if len(ids) == 1 else "café"
        self.stack.enter_context(patch.object(bitnet, "_load_chat", return_value=(self.chat, self.tok)))

    def start(self, output=ANSWER, banner=READY, dtype="f32"):
        self.proc.stdout = io.StringIO(banner + output)
        engine = bitnet.BitNetBackend(Path("board"), cache_dtype=dtype)
        self.addCleanup(engine.close)
        return engine

    def metrics(self):
        return [json.loads(row) for row in self.stderr.getvalue().splitlines()
                if row.startswith('{"backend":')]

    def test_worker_requests_share_model_but_not_token_history(self):
        engine = self.start(ANSWER * 2)
        self.assertEqual(list(receive(respond(engine, line(action="models")))), [bitnet.MODEL])
        for n in (12, 96):
            data = line(model=bitnet.MODEL, prompt="café", limit=n)
            self.assertEqual(list(receive(respond(engine, data))), ["café"])
        self.chat.chat_text.assert_called_with([{"role": "user", "content": "café"}])
        self.tok.encode.assert_called_with("User: café<|eot_id|>Assistant: ")
        self.assertEqual(self.proc.stdin.getvalue(), "!12 1 2 3 4\n!96 1 2 3 4\n")
        self.popen.assert_called_once()
        command = self.popen.call_args.args[0]
        for flag, value in (("--head", "fabric"), ("--cache-dtype", "f32"), ("--context", "1024")):
            self.assertEqual(command[command.index(flag) + 1], value)
        self.assertNotIn("café", command)
        self.assertEqual(len(self.metrics()), 2)
        self.assertEqual(self.metrics()[0], {
            "backend": "fpga", "model": "bitnet-2b-4t", "dma_s2mm": [10, 12, 16, 11],
            "head": "fabric", "prompt_tokens": 4, "output_tokens": 2, "prefill_s": 0.1682,
            "decode_steps": 3, "decode_s": 0.1461, "eos": True, "cache_dtype": "f32",
        })

    def test_fabric_attention_and_limit(self):
        ready = READY.replace("float32", "int8 blocks, attention in the fabric")
        end = ANSWER.replace("128009\n", "").replace("done 3", "done 2").replace("generated 3", "generated 2")
        engine = self.start(end, banner=ready, dtype="fab")
        self.assertEqual(list(engine.generate(bitnet.MODEL, "ok", 2)), ["café"])
        self.assertFalse(self.metrics()[0]["eos"])
        self.assertEqual(self.metrics()[0]["cache_dtype"], "fab")

    def test_invalid_input_never_reaches_native_runtime(self):
        engine = self.start()
        for args in (("bad", "a", 9), (bitnet.MODEL, "", 3), (bitnet.MODEL, "hi", True),
                     (bitnet.MODEL, "hi", 97), (bitnet.MODEL, 3, 2)):
            with self.assertRaises(ValueError):
                list(engine.generate(*args))
        self.tok.encode.return_value = [1] * 929
        with self.assertRaisesRegex(ValueError, "1024"):
            list(engine.generate(bitnet.MODEL, "a", 96))
        self.assertEqual(self.proc.stdin.getvalue(), "")
        self.assertEqual(self.metrics(), [])

    def test_missing_pl_at_launch_or_before_generation(self):
        self.check.side_effect = RuntimeError("PL unloaded")
        with self.assertRaisesRegex(RuntimeError, "unloaded"):
            self.start()
        self.popen.assert_not_called()
        self.check.side_effect = None
        engine = self.start()
        self.check.side_effect = RuntimeError("PL unloaded")
        with self.assertRaisesRegex(RuntimeError, "unloaded"):
            list(engine.generate(bitnet.MODEL, "a", 4))
        self.assertEqual(self.proc.stdin.getvalue(), "")

    def test_banner_rejects_arm_head_and_wrong_attention(self):
        for ready in (READY.replace("head3_t.bin", "arm"), READY.replace("float32", "bf16"), ""):
            with self.assertRaises(RuntimeError):
                self.start(output="", banner=ready)
        self.assertEqual(self.metrics(), [])

    def test_missing_counters_or_truncated_response_cannot_report_success(self):
        for bad in (ANSWER.partition(" dma_s2mm")[0] + "\n", ANSWER.replace("10,12", "10,0"),
                    ANSWER.replace("10,12", "12"), ANSWER.replace("prompt 4", "prompt 3"),
                    ANSWER.replace("done 3", "done 4"), "7\n", "128256\n", "128009\n7\n"):
            with self.subTest(bad=bad):
                self.proc.stdin = io.StringIO()
                engine = self.start(bad)
                with self.assertRaises(RuntimeError):
                    list(receive(respond(engine, line(model=bitnet.MODEL, prompt="a", limit=3))))
                self.assertTrue(self.proc.stdin.closed)
        self.assertEqual(self.metrics(), [])


class PreflightTests(unittest.TestCase):
    def test_pl_identity_clock_and_buffers(self):
        files = {"state": "operating", "clk_summary": " pl0_ref 1 1 0 187499999 0\n",
                 "size": "545259520", "phys_addr": "0x10000000"}
        overlay = Mock()
        overlay.read_bytes.return_value = b"kv260-bitnet.bit.bin\0"
        with patch.object(Path, "read_text", lambda p: files[p.name]), \
                patch.object(Path, "glob", lambda p, g: iter([] if "tars" in g else [overlay])), \
                patch.object(Path, "is_char_device", return_value=True):
            self.assertEqual(bitnet._check_pl(), 187499999)
            for key, wrong in (("state", "unknown"), ("clk_summary", " pl0_ref 1 0 99999999"),
                               ("size", "1024"), ("phys_addr", "0x100000000")):
                with patch.dict(files, {key: wrong}), self.assertRaises(RuntimeError):
                    bitnet._check_pl()
            overlay.read_bytes.return_value = b"tars.bit.bin\0"
            with self.assertRaises(RuntimeError):
                bitnet._check_pl()


if __name__ == "__main__":
    unittest.main()
