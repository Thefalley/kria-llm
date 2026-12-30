"""K1 serial transport for the patched bare-metal KV260 Llama 2 SDK.

Build instructions in llama_uart.patch. Use a dedicated UART1 (115200 8N1).
Never send prompt data until the firmware has echoed this request's identifier.
"""
from __future__ import annotations

import codecs
import re
import secrets
import threading
from typing import Iterator


class LlamaUART:
    def __init__(self, port: str):
        self.port = port
        self._lock = threading.Lock()

    def generate(self, model: str, prompt: str, max_tokens: int) -> Iterator[str]:
        if model != "llama2-7b":
            raise ValueError("The KV260 UART accepts llama2-7b only")
        if not isinstance(prompt, str) or not prompt.strip() or "\0" in prompt:
            raise ValueError("A non-empty text prompt without NUL is required")
        data = prompt.encode("utf-8")
        if len(data) > 512:
            raise ValueError("Llama UART input exceeds 512 UTF-8 bytes")
        if type(max_tokens) is not int or not 1 <= max_tokens <= 960:
            raise ValueError("Llama UART max_tokens must be in 1..960")
        if not self.port:
            raise RuntimeError("No Llama UART configured")
        try:
            import serial
        except ImportError as exc:
            raise RuntimeError("Install pyserial for the Llama UART") from exc

        with self._lock:
            try:
                with serial.Serial(self.port, 115200, timeout=5, write_timeout=5) as uart:
                    yield from self._exchange(uart, data, max_tokens)
            except (OSError, serial.SerialException) as exc:
                raise RuntimeError(f"Llama UART {self.port}: {exc}") from exc

    @staticmethod
    def _exchange(uart, data: bytes, limit: int) -> Iterator[str]:
        tag = b"K1 " + secrets.token_hex(4).encode("ascii") + b" "

        def receive() -> bytes:
            line = uart.read_until(b"\n", size=2048)
            if not line.endswith(b"\n") or not line.startswith(tag):
                raise RuntimeError("Llama UART timeout or unexpected reply. Check K1 firmware and port.")
            return line[len(tag):].rstrip(b"\r\n")

        uart.reset_input_buffer()
        uart.write(tag + f"{limit} {len(data)}\n".encode("ascii"))
        if receive() != b"READY":
            raise RuntimeError("Llama K1 firmware not ready")
        uart.write(data.hex().encode("ascii") + b"\n")
        uart.timeout = 45  # first token includes the prompt, up to 64 PL steps
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        for index in range(limit + 1):
            payload = receive()
            uart.timeout = 10
            if payload == b"END":
                tail = decoder.decode(b"", final=True)
                if tail:
                    yield tail
                return
            if payload == b"ERROR PREFILL":
                raise ValueError("Llama input exceeds 64 tokens including the [INST] template")
            if payload.startswith(b"ERROR "):
                raise RuntimeError(f"Llama firmware: {payload[6:].decode('ascii', 'replace')}")
            if index == limit or not re.fullmatch(rb"TOKEN (?:[0-9a-f]{2})*", payload):
                raise RuntimeError("Invalid Llama UART token or response longer than requested")
            text = decoder.decode(bytes.fromhex(payload[6:].decode("ascii")))
            if text:
                yield text
