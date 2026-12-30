import json
import unittest
from unittest.mock import patch

from .probe import Observation, check_activity


def journal(*messages):
    return "\n".join(json.dumps({"__CURSOR": str(i), "MESSAGE": msg})
                     for i, msg in enumerate(messages))


class ObservationTests(unittest.TestCase):
    def test_require_new_bitnet_dma(self):
        model = "bitnet-2b-4t"
        data = dict(model=model, backend="fpga", dma_s2mm=[14]*4, head="fabric")
        check_activity(model, data)
        for change in (dict(head="arm"), dict(model="qwen3-0.6b"), dict(backend="cpu"),
                       dict(dma_s2mm=[10, 10, 10, 0]), dict(dma_s2mm=[]), dict(dma_s2mm=None, cycles=10)):
            with self.assertRaises(RuntimeError):
                check_activity(model, {**data, **change})

    @patch("kria.probe.subprocess.check_output")
    def test_match_exactly_one_new_record(self, query):
        test = Observation("kria")
        record = {"backend": "fpga", "cycles": 100}
        message = json.dumps(record)
        query.return_value = journal("Waiting", message)
        cursor = test.journal()
        self.assertEqual(cursor, "1")
        for output in (journal(), journal("Waiting"), journal("Waiting", message),
                       journal("Waiting", message, message, message)):
            query.return_value = output
            with self.assertRaises(RuntimeError):
                test.journal(after=cursor)
        query.return_value = journal("Waiting", message, "note", message)
        self.assertEqual(test.journal(after=cursor), record)
