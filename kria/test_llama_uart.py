"""K1 protocol checks. Does not require pyserial, Vitis or a physical UART."""
import sys
import unittest
from unittest.mock import MagicMock, patch

if __package__:
    from .llama_uart import LlamaUART
else:
    from llama_uart import LlamaUART


class LlamaUARTTest(unittest.TestCase):
    def setUp(self):
        serial = MagicMock(SerialException=OSError)
        modules = patch.dict(sys.modules, serial=serial)
        modules.start()
        self.addCleanup(modules.stop)
        self.open = serial.Serial
        self.uart = serial.Serial.return_value.__enter__.return_value
        self.backend = LlamaUART("testport")
        self.sent = []

        def write(buf):
            self.sent.append(buf)
            return len(buf)

        self.uart.write.side_effect = write

    def script(self, *messages):
        replies = iter(messages)

        def receive(delim, size):
            self.assertEqual(delim, b"\n")
            msg = next(replies)
            if isinstance(msg, bytes):
                return msg  # unframed bytes, e.g. timeout or old firmware
            tag = self.sent[0].split()[1]
            return b"K1 " + tag + b" " + msg.encode() + b"\r\n"

        self.uart.read_until.side_effect = receive

    def test_multiline_utf8_and_token_boundaries(self):
        self.script("READY", "TOKEN c3", "TOKEN b10a", "TOKEN 4f4b", "END")
        stream = self.backend.generate("llama2-7b", "é\nx", 3)
        self.assertEqual(next(stream), "ñ\n")
        self.assertEqual(list(stream), ["OK"])
        self.open.assert_called_once_with("testport", 115200, timeout=5, write_timeout=5)
        self.assertRegex(self.sent[0], rb"^K1 [0-9a-f]{8} 3 4\n$")
        self.assertEqual(self.sent[1], b"c3a90a78\n")

    def test_invalid_requests_never_touch_port(self):
        for args in [("qwen3-0.6b", "x", 1), ("llama2-7b", " ", 1),
                     ("llama2-7b", "é" * 257, 1), ("llama2-7b", "x\0", 2),
                     ("llama2-7b", "x", 0), ("llama2-7b", "x", 961)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                list(self.backend.generate(*args))
        self.open.assert_not_called()

    def test_wrong_device_or_silent_port_never_gets_prompt(self):
        for reply in [b"User Prompt:\n", b"K1 stale READY\n", b"", b"READY"]:
            self.sent.clear()
            self.script(reply)
            with self.subTest(reply=reply), self.assertRaises(RuntimeError):
                list(self.backend.generate("llama2-7b", "private", 1))
            self.assertEqual(len(self.sent), 1)

    def test_invalid_frame_timeout_and_overlong_generation(self):
        for replies in [("TOKEN zz",), ("TOKEN 41", "TOKEN 42"), ("ERROR TOKEN",),
                        ("ERROR TIMEOUT",), (b"",), (b"K1 wrong END\n",)]:
            self.sent.clear()
            self.script("READY", *replies)
            with self.subTest(replies=replies), self.assertRaises(RuntimeError):
                list(self.backend.generate("llama2-7b", "x", 1))

    def test_prefill_limit(self):
        self.script("READY", "ERROR PREFILL")
        with self.assertRaisesRegex(ValueError, "64 tokens"):
            list(self.backend.generate("llama2-7b", "x" * 512, 1))

    def test_unavailable_port(self):
        self.open.side_effect = OSError("unavailable")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            list(self.backend.generate("llama2-7b", "x", 1))


if __name__ == "__main__":
    unittest.main()
