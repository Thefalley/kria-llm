"""Local tests without SSH or board access."""
import ast
import json
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from . import monitor


class MonitorTest(unittest.TestCase):
    def test_accelerator_identification(self):
        state = "/sys/class/fpga_manager/fpga0/state"
        firmware = "/proc/device-tree/fpga-region/firmware-name"
        summary = "/sys/kernel/debug/clk/clk_summary"
        files = {state: "operating", firmware: "xilinx/kv260-bitnet/kv260-bitnet.bit.bin\0",
                 summary: "pl1_ref 0 0 0 99999999\n pl0_ref 1 1 0 199999999 0\n"}
        with TemporaryDirectory() as folder:
            registry = Path(folder)

            def identify():
                return monitor.accelerator(registry, lambda p: files.get(p.as_posix(), ""))

            self.assertEqual(identify(), dict(programmed=True, accelerator="bitnet",
                                              core_hz=199999999, bus_hz=0))
            for name, bad in ((state, "unknown"), (firmware, "other-kv260-bitnet.bit.bin\0"),
                              (summary, "pl0_ref 1 0 99999999"), (summary, "")):
                with self.subTest(name=name, bad=bad), patch.dict(files, {name: bad}):
                    self.assertFalse(identify()["programmed"])
            files[firmware] = "kv260-bitnet.bit.bin"
            files[summary] = ""  # debugfs is often unavailable over the read-only SSH account.
            clk = registry / "amba-clocking0"
            clk.mkdir()
            files[(clk / "set_rate").as_posix()] = "200000000"
            self.assertEqual(identify()["accelerator"], "bitnet")
            files[(clk / "set_rate").as_posix()] = "187499999"
            self.assertEqual(identify()["accelerator"], "bitnet")
            (registry / "a0000000.tars_mini").mkdir()
            self.assertFalse(identify()["programmed"])
            files[firmware] = "tars_kv260.bit.bin\0"
            files[(registry / "fpga-region:clocking0/set_rate").as_posix()] = "93750000"
            files[(registry / "fpga-region:clocking1/set_rate").as_posix()] = "214285713"
            self.assertEqual(identify(), dict(programmed=True, accelerator="tars",
                                              core_hz=93750000, bus_hz=214285713))

    def test_mixed_counters_and_privacy(self):
        common = dict(prompt_tokens=4, output_tokens=2, prefill_s=.1682, decode_steps=3,
                      decode_s=.1461, prompt="hidden", response="hidden", t=12)
        tars = dict(common, model="qwen3-0.6b", cycles=42, dma_s2mm=[5]*4)
        bitnet = dict(common, model="bitnet-2b-4t", dma_s2mm=[10, 12, 16, 11], cycles=555)
        worker = dict(bitnet, backend="fpga", head="fabric", eos=True, cache_dtype="f32")
        for bad in (dict(backend="cpu"), dict(head="arm"), dict(head=None)):
            self.assertIsNone(monitor.measurement(dict(worker, **bad), from_worker=True))
        clean = monitor.measurement(worker, from_worker=True)
        self.assertEqual(set(clean), {"model", "dma_s2mm", "prompt_tokens", "output_tokens",
                                      "prefill_s", "decode_steps", "decode_s"})
        for bad in (None, [], [2]*3, [1]*5, [0, 1, 2, 3], [1, -2, 3, 4], [3, 4, 5, True],
                    [1, 2.0, 3, 4], [1, 2, "3", 4], [1, 2, 3, 1 << 32], "1234"):
            with self.subTest(counts=bad):
                self.assertIsNone(monitor.measurement(dict(bitnet, dma_s2mm=bad)))
        for bad in (dict(model="hidden"), dict(prefill_s=float("nan")), dict(output_tokens=0),
                    dict(decode_s=-1), dict(prompt_tokens=True), dict(decode_steps="hidden")):
            self.assertIsNone(monitor.measurement(dict(bitnet, **bad)))
        state = monitor.Monitor()
        state.stop.set()
        raw = dict(history=[tars, dict(bitnet, dma_s2mm=[]), bitnet], active=True,
                   accelerator="bitnet", programmed=True, cpu=247, core_hz=200000000,
                   bus_hz=0, w=6.2, t=15)
        state._read([json.dumps(raw)])
        data = state.snapshot()
        self.assertEqual(data["accelerator"], "bitnet")
        previous, current = data["history"]
        self.assertNotIn("hidden", json.dumps(data))
        self.assertNotIn("dma_s2mm", previous)
        self.assertEqual(previous["cycles"], 42)
        self.assertNotIn("cycles", current)
        self.assertEqual(sum(current["dma_s2mm"]), 49)

    def test_remote_code_includes_helpers(self):
        with patch.object(monitor.subprocess, "Popen") as popen:
            monitor.connect()
        command = shlex.split(popen.call_args.args[0][-1])
        self.assertEqual(command[:3], ["python3", "-u", "-c"])
        source, call = command[3].rsplit("\n", 1)
        self.assertEqual(call, "board_sampler()")
        names = {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}
        self.assertEqual(names, {"board_sampler", "accelerator", "measurement"})

    def test_bounds_and_staleness(self):
        state = monitor.Monitor()
        state.stop.set()  # Never start SSH.
        history = [dict(t=i, model="qwen3-0.6b", prompt_tokens=4, output_tokens=2,
                        prefill_s=.2, decode_steps=1, decode_s=.1, cycles=42, prompt="hidden")
                   for i in range(10)]
        raw = dict(history=history, active=True, programmed=True, cpu=8.5,
                   core_hz=93750000, bus_hz=214285713)
        with patch.object(monitor.time, "monotonic", return_value=100), \
                patch.object(monitor.time, "time", return_value=900):
            state._read(["invalid", *(json.dumps(dict(raw, t=915+i/2, w=i)) for i in range(130))])
            data = state.snapshot()
        self.assertTrue(data["online"])
        self.assertEqual(len(data["history"]), 8)
        self.assertEqual(len(data["samples"]), 120)
        self.assertEqual(data["samples"][-1], dict(t=964.5, w=129, cpu=8.5))
        self.assertNotIn("hidden", json.dumps(data))
        with patch.object(monitor.time, "monotonic", return_value=105):
            data = state.snapshot()
        self.assertFalse(data["online"] or data["active"] or data["programmed"])
        with patch.object(monitor.time, "monotonic", return_value=161):
            self.assertEqual(state.snapshot()["samples"], [])

    def test_static_and_live(self):
        with TemporaryDirectory() as folder, patch.object(monitor, "ROOT", Path(folder).resolve()), \
                monitor.ThreadingHTTPServer(("127.0.0.1", 0), monitor.Slides) as server:
            (monitor.ROOT / "index.html").write_bytes(b"slides")
            (monitor.ROOT / "assets").mkdir()
            (monitor.ROOT / "assets/main.css").write_bytes(b"body{}")
            server.monitor = monitor.Monitor()
            server.monitor.stop.set()
            base = f"http://127.0.0.1:{server.server_port}"
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                for path, want in (("/", b"slides"), ("/assets/main.css?v=1", b"body{}")):
                    with urlopen(base + path, timeout=3) as reply:
                        self.assertEqual(reply.read(), want)
                with urlopen(base + "/live.json", timeout=3) as reply:
                    self.assertFalse(json.load(reply)["online"])
                for path in ("/%2e%2e/file", "/%5c%5cserver/file", "/C:/file"):
                    with self.assertRaises(HTTPError) as err:
                        urlopen(base + path, timeout=3)
                    self.assertEqual(err.exception.code, 404)
                    err.exception.close()
            finally:
                server.shutdown()
                thread.join()
