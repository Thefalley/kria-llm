"""Regression tests using the observed KV260 traces. No hardware needed."""
import json
from pathlib import Path
import tempfile
import unittest

from .review_multi import review
from .verify_board import verify_coverage


FILES = Path(__file__).parent / "evidence"
TRACE = FILES / "hardware-20261230T155211Z.log"


class HardwareEvidence(unittest.TestCase):
    def test_trace_and_references(self):
        counts = review(TRACE)
        self.assertEqual(len(counts), 6)
        self.assertEqual(sum(counts.values()), 374)
        self.assertEqual(counts["gemma-3-270m-it"], 61)
        self.assertEqual(counts["gemma-3-1b-it"], 61)
        self.assertEqual(counts["qwen3-0.6b-1k"], 63)

    def test_incomplete_or_wrong_checks(self):
        text = TRACE.read_text(encoding="utf-8")
        block = text.split("/usr/bin/python3 -u sw/selftest.py --data data_gemma3")[1]
        ref = json.loads((FILES / "references/data_gemma3/expected.json").read_bytes())
        def check(data):
            verify_coverage(data, ref, "gemma-3-1b-it", False)
        check(block)
        for old, new in (("gemma-3-1b-it", "qwen3-0.6b"), ("bit-exact", "MISMATCH"),
                         ("rd_beats", "inactive"), ("wr_beats", "none"), ("memory ok", "error"),
                         ("status ok", "status BAD"), ("ALL PASS", "FAILED")):
            with self.subTest(field=old), self.assertRaises(RuntimeError):
                check(block.replace(old, new, 1))

    def test_corrupt_log(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            trace = folder / TRACE.name
            trace.write_bytes(TRACE.read_bytes()[:-16])
            catalog = "perfiles-kv260.json"
            (folder / catalog).write_bytes((FILES / catalog).read_bytes())
            with self.assertRaisesRegex(ValueError, "digest"):
                review(trace)
