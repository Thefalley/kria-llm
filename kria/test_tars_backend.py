"""Hardware-free tests of the openTARS adapter."""
import io
import json
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

if __package__:
    from . import tars_backend as tars
else:
    import tars_backend as tars


Q3 = "qwen3-0.6b"
Q35 = "qwen3.5-0.8b"


class BackendTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for model, dirname in tars.EXPORTS.items():
            folder = self.root / dirname
            folder.mkdir()
            (folder / "manifest.json").write_text(json.dumps({"model": model.upper(),
                "max_tokens": 1024 if model == "qwen3-0.6b-1k" else 256}))

        self.board = Mock()
        self.board.manifest_mem.side_effect = lambda d: 2048 if d.name == "data" else 1024
        self.board.pl_loaded.return_value = True
        self.engine = self.board.Qwen.return_value
        self.engine.T = 6
        self.engine.cycles = 30
        self.engine.m = {"eos_ids": [9]}
        self.engine.encode.return_value = [1, 2, 3]
        self.engine.prefill.return_value.argmax.return_value = 4
        self.engine.step.return_value.argmax.return_value = 9
        self.tk = Mock()
        self.tk.from_file.return_value.decode.return_value = "Hola"
        runtime = patch.object(tars, "_runtime", return_value=(self.board, self.tk))
        self.runtime = runtime.start()
        self.addCleanup(runtime.stop)
        self.backend = tars.TarsBackend(self.root)
        self.logs = io.StringIO()
        logs = redirect_stderr(self.logs)
        logs.__enter__()
        self.addCleanup(logs.__exit__, None, None, None)

    def test_validate_before_initialization(self):
        for args in [("unknown", "a", 1), (Q3, "", 1), (Q3, "a", 0), (Q3, "a", True)]:
            with self.assertRaises(ValueError):
                list(self.backend.generate(*args))
        self.runtime.assert_not_called()

    def test_fails_closed_even_when_env_requests_golden(self):
        self.board.pl_loaded.return_value = False
        with patch.dict("os.environ", TARS_BACKEND="golden"):
            with self.assertRaisesRegex(RuntimeError, "overlay unavailable"):
                list(self.backend.generate(Q3, "test", 2))
        self.board.Fpga.assert_not_called()
        self.board.Golden.assert_not_called()

    def test_explicit_golden_and_exact_context_boundary(self):
        self.backend = tars.TarsBackend(self.root, golden=True)
        self.engine.cycles = 0
        self.assertEqual(list(self.backend.generate(Q3, "test", 3)), ["Hola"])
        self.board.pl_loaded.assert_not_called()
        self.board.Fpga.assert_not_called()
        self.board.Golden.assert_called_once_with(mem=2048)
        self.assertEqual(json.loads(self.logs.getvalue())["backend"], "golden")
        with self.assertRaisesRegex(ValueError, "Context limit 6"):
            list(self.backend.generate(Q3, "test", 4))
        self.engine.prefill.assert_called_once_with([1, 2, 3], chunked=True)

    def test_switch_shares_device_and_resets_each_turn(self):
        for name in [Q3, Q3, Q35, Q3]:
            self.assertEqual(list(self.backend.generate(name, "hi", 1)), ["Hola"])
        self.board.Fpga.assert_called_once_with(mem_bytes=2048)
        self.assertEqual([c.args[1].name for c in self.board.Qwen.call_args_list],
                         ["data_qwen3", "data", "data_qwen3"])
        self.assertEqual(self.engine.new_conversation.call_count, 4)
        self.engine.step.assert_not_called()
        self.board.pl_loaded.return_value = False
        with self.assertRaises(RuntimeError):
            list(self.backend.generate(Q3, "hi", 1))

    def test_multi_model_installation(self):
        self.assertEqual(self.backend.models(), [])
        for name, folder in tars.EXPORTS.items():
            for f in ("image.bin", "expected.json", "tokenizer.json"):
                (self.root / folder / f).touch()
            self.assertEqual(list(self.backend.generate(name, "hi", 1)), ["Hola"])
        self.assertEqual(self.backend.models(), list(tars.EXPORTS))
        self.board.Fpga.assert_called_once_with(mem_bytes=2048)
        self.board.Golden.assert_not_called()
        self.assertEqual([c.args[1].name for c in self.board.Qwen.call_args_list], list(tars.EXPORTS.values()))

    def test_failed_switch_invalidates_old_image(self):
        self.board.Qwen.side_effect = [self.engine, IOError("short read"), self.engine]
        list(self.backend.generate(Q3, "hi", 1))
        with self.assertRaises(IOError):
            list(self.backend.generate(Q35, "hi", 1))
        list(self.backend.generate(Q3, "hi", 1))
        self.assertEqual(self.board.Qwen.call_count, 3)
        self.board.Fpga.assert_called_once()

    def test_rejects_mislabeled_export(self):
        (self.root / "data" / "manifest.json").write_text(json.dumps({"model": Q3}))
        with self.assertRaisesRegex(RuntimeError, "Expected"):
            list(self.backend.generate(Q35, "hi", 1))
        self.board.Fpga.assert_not_called()

    def test_stream_and_metrics(self):
        self.tk.from_file.return_value.decode.side_effect = ["a", "a\ufffd", "aí"]
        self.engine.step.return_value.argmax.side_effect = [5, 6]
        self.assertEqual(list(self.backend.generate(Q3, "test", 3)), ["a", "í"])
        self.assertEqual(self.engine.step.call_args_list, [call(4), call(5)])
        metrics = json.loads(self.logs.getvalue())
        self.assertEqual(metrics["backend"], "fpga")
        self.assertEqual(metrics["cycles"], 90)
        self.assertEqual(metrics["output_tokens"], 3)
        self.assertEqual(metrics["decode_steps"], 2)


if __name__ == "__main__":
    unittest.main()
