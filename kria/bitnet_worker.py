"""Exclusive KV260 BitNet worker for the socket used by kria.worker --client.

Run after installing and testing the BitNet firmware and packed weights. Stop
the TARS worker first. This module never loads firmware or starts a CPU model.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import queue
import signal
import socket
import subprocess
import sys
import threading

from .worker import SOCKET, respond

MODEL = "bitnet-2b-4t"
DEFAULT_DIR = Path("/home/ubuntu/bitnet-kv260")
CONTEXT = 1024
MAX_NEW = 96
VOCAB = 128256


def _check_pl():
    """The FPGA manager also reports 'operating' for other, incompatible IP."""
    state = Path("/sys/class/fpga_manager/fpga0/state").read_text().strip()
    if state != "operating" or any(Path("/sys/bus/platform/devices").glob("*tars_mini*")):
        raise RuntimeError("Stop TARS and load the BitNet overlay before starting this worker")
    firmware = Path("/proc/device-tree").glob("*/firmware-name")
    if not any(f.read_bytes().rstrip(b"\0").split(b"/")[-1] == b"kv260-bitnet.bit.bin"
               for f in firmware):
        raise RuntimeError("No kv260-bitnet.bit.bin in the active device tree")
    clocks = Path("/sys/kernel/debug/clk/clk_summary").read_text().splitlines()
    rate = next((int(v) for row in clocks if row.split()[:1] == ["pl0_ref"]
                 for v in row.split()[1:] if v.isdigit() and len(v) >= 8), 0)
    if abs(rate - 187_500_000) > 1000:
        raise RuntimeError(f"Expected local pl0_ref at 187.5 MHz, found {rate} Hz")
    for i, size in enumerate((545259520, 8388608, 83886080)):
        dev = Path(f"/dev/udmabuf{i}")
        info = Path("/sys/class/u-dma-buf") / dev.name
        if not dev.is_char_device() or int((info / "size").read_text()) < size:
            raise RuntimeError(f"Missing or undersized {dev}, need {size} bytes")
        if int((info / "phys_addr").read_text().strip(), 0) + size > 1 << 32:
            raise RuntimeError(f"{dev} exceeds the 32-bit DMA address range")
    return rate


def _load_chat(root):
    """Expect the upstream checkfiles.py and board selftest to have run already."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    stream = manifest["stream_format"]
    if (manifest["model"] != "microsoft/bitnet-b1.58-2B-4T" or manifest["partial"]
            or manifest["layers_packed"] != 30 or stream["name"] != "base3"
            or stream["file"] != "model3.bin" or manifest["geometry"]["vocab_size"] != VOCAB):
        raise RuntimeError("Expected the complete base3 BitNet 2B 4T export")
    head = json.loads((root / "head_t.json").read_text(encoding="utf-8"))
    if head["snapshot"] != manifest["revision"] or head["encoding"] != "base3":
        raise RuntimeError("BitNet fabric head does not match the model")
    sizes = {name: manifest["files"][name]["bytes"] for name in
             ("embed_bf16.bin", "head_i8.bin", "head_scale.bin", "norms.bin", "tokenizer.json")}
    sizes.update({"model3.bin": 417546240, "head3_t.bin": 65667072, "head_t_scale.bin": 513024})
    for name, size in sizes.items():
        if (root / name).stat().st_size != size:
            raise RuntimeError(f"Wrong size for {name}, expected {size} bytes")
    source = root / "runtime" / "bitnet_chat.py"
    if not source.is_file():
        source = root / "bitnet_chat.py"
    spec = importlib.util.spec_from_file_location("bitnet_chat", source)
    chat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(chat)
    return chat, chat.Tok(str(root / "tokenizer.json"))


def _pump(stdout, lines):
    try:
        for line in stdout:
            lines.put(line.rstrip("\n"))
    finally:
        lines.put(None)


def _dma_counts(line):
    """Only our instrumented runtime reports per-request S2MM completions."""
    numbers = line.rpartition(" dma_s2mm=")
    parts = numbers[2].split(",")
    if not numbers[1] or len(parts) != 4 or not all(n.isdecimal() and int(n) > 0 for n in parts):
        raise RuntimeError("Missing positive DMA S2MM completions for all four BitNet engines")
    return numbers[0], list(map(int, parts))


class BitNetBackend:
    """One resident bitnet_kria process. Each input line starts a fresh KV cache."""

    def __init__(self, root=DEFAULT_DIR, *, cache_dtype="f32", exe=None):
        if cache_dtype not in ("f32", "fab"):
            raise ValueError("Expected cache dtype f32 or fab")
        root = Path(root).resolve()
        self.cache_dtype = cache_dtype
        self.chat, self.tok = _load_chat(root)
        rate = _check_pl()
        command = [str(exe or root / "bitnet_kria"), "--dir", str(root),
                   "--context", str(CONTEXT), "--max-new", str(MAX_NEW),
                   "--head", "fabric", "--threads", "4", "--cache-dtype", cache_dtype,
                   "--gen-batch", "1", "--attn-ports", "2"]
        self.lines = queue.Queue()
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, encoding="utf-8", bufsize=1)
        try:
            threading.Thread(target=_pump, args=(self.proc.stdout, self.lines), daemon=True).start()
            banner = []
            while True:
                line = self._read(150)
                print(line, file=sys.stderr, flush=True)
                banner.append(line)
                if line.startswith("  setup "):
                    break
            mode = "float32" if cache_dtype == "f32" else "int8 blocks, attention in the fabric"
            if not (any("BitNet b1.58 on the KV260: 30 layers" in s for s in banner)
                    and any("/dev/udmabuf0 " in s and "model3.bin " in s for s in banner)
                    and any("/dev/udmabuf2 " in s and "head3_t.bin " in s for s in banner)
                    and any(f"KV cache {mode}, context {CONTEXT}:" in s for s in banner)):
                raise RuntimeError("BitNet runtime did not confirm the requested FPGA configuration")
            print(f"bitnet_ready model={MODEL} head=fabric cache_dtype={cache_dtype} "
                  f"context={CONTEXT} pl0_ref_hz={rate}", file=sys.stderr, flush=True)
        except BaseException:
            self.close()
            raise

    def _read(self, timeout=15):
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty as exc:
            raise RuntimeError("Timed out waiting for bitnet_kria") from exc
        if line is None:
            raise RuntimeError(f"bitnet_kria stopped unexpectedly (exit {self.proc.poll()})")
        return line

    def close(self):
        with contextlib.suppress(BrokenPipeError):
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()

    def models(self):
        if self.proc.poll() is not None:
            raise RuntimeError("BitNet runtime stopped. Check the board and restart the worker.")
        _check_pl()
        return [MODEL]

    def generate(self, model, prompt, max_tokens):
        if model != MODEL:
            raise ValueError(f"Expected {MODEL}")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("A non-empty prompt is required")
        if type(max_tokens) is not int or not 1 <= max_tokens <= MAX_NEW:
            raise ValueError(f"Expected a token limit from 1 to {MAX_NEW}")
        ids = self.tok.encode(self.chat.chat_text([dict(role="user", content=prompt)]))
        if len(ids) + max_tokens > CONTEXT:
            raise ValueError(f"Context limit {CONTEXT}: {len(ids)} prompt tokens including "
                             f"chat template + {max_tokens} requested tokens")
        if not ids or not all(0 <= t < VOCAB for t in ids):
            raise RuntimeError("Invalid BitNet tokenizer output")
        self.models()
        # Never pass free text to the native runtime. !N limits this request.
        completed = False
        try:
            self.proc.stdin.write(f"!{max_tokens} " + " ".join(map(str, ids)) + "\n")
            self.proc.stdin.flush()
            tokens, shown, eos = [], "", False
            while True:
                line = self._read(150 if not tokens and not eos else 15)
                if line.startswith("done "):
                    break
                if eos or len(tokens) == max_tokens or not line.isdecimal() or int(line) >= VOCAB:
                    raise RuntimeError("Unexpected token from bitnet_kria")
                token = int(line)
                if token in self.chat.EOS:
                    eos = True
                    continue
                tokens.append(token)
                text = self.tok.decode(tokens)
                if not text.endswith("\ufffd") and text != shown:
                    if not text.startswith(shown):
                        raise RuntimeError("Inconsistent BitNet token decoding")
                    yield text[len(shown):]
                    shown = text
            count = len(tokens) + int(eos)
            summary, dma = _dma_counts(self._read())
            stats = self.chat.parse_stats(summary)
            if (not stats or line.split()[1:2] != [str(count)]
                    or stats["prompt_tokens"] != len(ids) or stats["gen_tokens"] != count
                    or (not eos and count != max_tokens)):
                raise RuntimeError("Incomplete or inconsistent bitnet_kria response")
            completed = True
            # C counts EOS and times the last forward, unlike openTARS decode_steps.
            metrics = dict(backend="fpga", model=MODEL, dma_s2mm=dma, head="fabric",
                           prompt_tokens=len(ids), output_tokens=len(tokens),
                           prefill_s=stats["prompt_ms"] / 1000, decode_steps=count,
                           decode_s=stats["gen_ms"] / 1000, eos=eos, cache_dtype=self.cache_dtype)
            print(json.dumps(metrics), file=sys.stderr, flush=True)
        finally:
            if not completed:
                self.close()  # Never reuse a partially consumed generation.


def serve(root, cache_dtype, exe):
    if not hasattr(os, "geteuid") or os.geteuid() != 0 or "SUDO_UID" not in os.environ:
        raise SystemExit("Run under sudo on the KV260 after the BitNet board selftest.")
    with socket.socket(socket.AF_UNIX) as server:
        os.umask(0o177)
        server.bind(SOCKET)  # Acquire exclusive ownership before starting the C runtime.
        try:
            os.chown(SOCKET, int(os.environ["SUDO_UID"]), -1)
            with contextlib.closing(BitNetBackend(root, cache_dtype=cache_dtype, exe=exe)) as device:
                server.listen(1)
                while device.proc.poll() is None:
                    conn, _ = server.accept()
                    with conn, contextlib.suppress(ConnectionError, TimeoutError):
                        conn.settimeout(10)
                        with conn.makefile("rb") as reader:
                            data = reader.readline(65537)
                        if data.endswith(b"\n") and len(data) <= 65536:
                            # Finish consuming hardware output if the client disconnects.
                            for raw in respond(device, data):
                                with contextlib.suppress(ConnectionError, TimeoutError):
                                    conn.sendall(raw)
                raise RuntimeError("BitNet runtime stopped")
        finally:
            os.unlink(SOCKET)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--cache-dtype", choices=("f32", "fab"), default="f32")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    serve(args.dir, args.cache_dtype, args.exe)
