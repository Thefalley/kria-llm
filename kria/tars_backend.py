"""Single-owner openTARS adapter. Pass the trusted deploy/kv260 directory.

The board must have been programmed and tested separately. Do not start run.sh,
reload the PL or use another TARS client while the worker is alive. The upstream
driver maps /dev/mem and retains hugepages until process exit.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import threading
from pathlib import Path
from time import perf_counter
from typing import Iterator


EXPORTS = {
    "qwen3-0.6b": "data_qwen3", "qwen3.5-0.8b": "data",
    "gemma-3-270m-it": "data_gemma270", "gemma-3-1b-it": "data_gemma3",
    "qwen3-0.6b-code": "data_qwen3code",
    "qwen3-0.6b-1k": "data_qwen3_1k",
}


def _runtime(root: Path):
    path = root / "sw" / "tars_board.py"
    spec = importlib.util.spec_from_file_location("tars_board", path)
    if not spec or not spec.loader:
        raise ImportError(f"Missing openTARS runtime at {path}")
    board = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(board)  # adds the board's bundled pylib to sys.path
    from tokenizers import Tokenizer

    return board, Tokenizer


class TarsBackend:
    """Keep a single device allocation and swap the image on model changes."""

    def __init__(self, root: Path, *, golden: bool = False):
        if not isinstance(golden, bool):
            raise TypeError("golden must be a boolean")
        self.root = Path(root).resolve()
        self.golden = golden
        self._lock = threading.Lock()
        self._board = self._device = self._current = None

    def models(self):
        return [model for model, folder in EXPORTS.items()
                if all((self.root / folder / name).is_file()
                       for name in ("manifest.json", "expected.json", "image.bin", "tokenizer.json"))]

    def _check_pl(self):
        if not self.golden and not self._board.pl_loaded():
            raise RuntimeError("TARS-mini overlay unavailable. Stop the worker and run the board selftest.")

    def _select(self, model: str):
        data = self.root / EXPORTS[model]
        if self._board is None:
            self._board, self._tokenizer = _runtime(self.root)
        self._check_pl()
        if self._current and self._current[0] == model:
            return self._current[1:]
        manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
        if str(manifest.get("model")).lower() != model:
            raise RuntimeError(f"Expected {model} in {data}, found {manifest.get('model')}")
        if model == "qwen3-0.6b-1k" and manifest.get("max_tokens") != 1024:
            raise RuntimeError("The extended Qwen3 profile needs the 1024-position image")

        # Loading a new image can overwrite memory before failing. Invalidate
        # the previous model before any write, even on a failed switch.
        self._current = None
        tokenizer = self._tokenizer.from_file(str(data / "tokenizer.json"))
        board = self._board
        if self._device is None:
            # manifest_mem returns the 1 GiB default for a missing export.
            size = max(board.manifest_mem(self.root / d) for d in EXPORTS.values())
            self._device = board.Golden(mem=size) if self.golden else board.Fpga(mem_bytes=size)
        engine = board.Qwen(self._device, data, log=lambda *a, **k: None)
        self._current = model, engine, tokenizer
        return engine, tokenizer

    def generate(self, model: str, prompt: str, max_tokens: int) -> Iterator[str]:
        """One independent user turn. Consume the stream or close it on disconnect."""
        if not isinstance(model, str) or model not in EXPORTS:
            raise ValueError(f"Unsupported TARS model: {model}")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("A non-empty prompt is required")
        if type(max_tokens) is not int or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        with self._lock:
            engine, tokenizer = self._select(model)
            engine.new_conversation()
            ids = engine.encode(tokenizer, prompt, chat=True)
            if len(ids) + max_tokens > engine.T:
                raise ValueError(f"Context limit {engine.T}: {len(ids)} prompt tokens including "
                                 f"chat template + {max_tokens} requested tokens")

            start = perf_counter()
            logits = engine.prefill(ids, chunked=True)
            prefill_s = perf_counter() - start
            cycles, decode_s, steps = int(engine.cycles), 0.0, 0
            out, shown = [], ""
            for i in range(max_tokens):
                if i:
                    self._check_pl()
                    start = perf_counter()
                    logits = engine.step(out[-1])
                    decode_s += perf_counter() - start
                    cycles += int(engine.cycles)
                    steps += 1
                token = int(logits.argmax())
                if token in engine.m["eos_ids"]:
                    break
                out.append(token)
                text = tokenizer.decode(out)
                # Byte-level BPE can split a UTF-8 character across tokens.
                if not text.endswith("\ufffd") and len(text) > len(shown):
                    delta, shown = text[len(shown):], text
                    yield delta

            metrics = dict(backend="golden" if self.golden else "fpga", model=model,
                           prompt_tokens=len(ids), output_tokens=len(out), cycles=cycles,
                           prefill_s=round(prefill_s, 6), decode_steps=steps,
                           decode_s=round(decode_s, 6))
            print(json.dumps(metrics), file=sys.stderr, flush=True)
