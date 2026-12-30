"""Synthetic log fixtures only. No FPGA results are recorded by these tests."""
import unittest

from kria.review_log import FIRMWARE_SHA256, review


def fixture():
    lines = []
    for arg, model in (("qwen3", "Qwen3-0.6B"), ("qwen3.5", "Qwen3.5-0.8B")):
        for flag in ("", " --per-token"):
            lines.extend([f"bash run.sh {arg} selftest{flag}", "bitstream loaded",
                          "TARS-mini: {'version': 262144}", "1. hardware path"])
            lines.extend(f"  case{i:<3} status ok  (True, OK, op 8) memory ok  50 cycles"
                         for i in range(24))
            lines.extend(["   PASS", f"2. {model} (logits vs the golden model, bit for bit)"])
            for name, count, n in (("plain", 12, 5), ("chat", 31, 20)):
                if not flag:
                    lines.append(f"  {name} prompt ({n} tokens, chunked prefill): -> 1 bit-exact")
                for pos in range(0 if flag else n, count):
                    lines.append(f"  {name} pos {pos:3d}: token 123: -> 2 bit-exact")
                lines.extend([f"  {name}: {count} positions in 1.0 s; expected output 'text'",
                              "  last step: rd_beats 12, wr_beats 9, cycles 77, rd_latency 1.0"])
            lines.extend(["   PASS", "ALL PASS"])
    lines.append("Verified 2 model(s), two hardware runs each. Log: example")
    return "\n".join(lines)


class CoverageTests(unittest.TestCase):
    def test_complete(self):
        review(fixture())

    def test_release_register_requires_installed_digest(self):
        observed = fixture().replace("262144", "197888")
        with self.assertRaises(ValueError):
            review(observed)
        with self.assertRaises(ValueError):
            review(observed, "0" * 64)
        review(observed, FIRMWARE_SHA256)
        with self.assertRaises(ValueError):
            review(observed.replace("197888", "262144", 1), FIRMWARE_SHA256)

    def test_incomplete_or_wrong_device(self):
        for old, new in (("cycles 77", "cycles 0"), ("wr_beats 9", "wr_beats 0"),
                         ("262144", "0"), ("case23", "case22"), ("ALL PASS", "FAILED"),
                         ("bit-exact", "MISMATCH"), ("chat pos  30", "chat pos  29"),
                         ("Qwen3.5-0.8B", "Qwen3-0.6B"), ("Verified 2", "Verified 1")):
            with self.subTest(field=old), self.assertRaises(ValueError):
                review(fixture().replace(old, new, 1))
