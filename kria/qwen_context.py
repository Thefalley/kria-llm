"""Build the Qwen3 0.6B 1024-position profile from the original local checkpoint.

Use openTARS's existing ping-pong residual buffers. Check the original 256
profile's complete reference hashes against the larger image on hardware.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

BASE = Path(__file__).resolve().parents[2]
TARS = BASE / "openTARS"
OLD = TARS / "deploy/kv260/data_qwen3"
OUT = OLD.with_name("data_qwen3_1k")
MODEL = "qwen3-0.6b-1k"


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    sys.path.insert(0, str(TARS))
    os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1")
    from tools import export_kv260 as exporter
    from tars_mini import llm
    base = llm.QwenLowering

    class Compact(base):
        def __init__(self, *args, **kwargs):
            kwargs["keep_layers"] = False
            super().__init__(*args, **kwargs)
            if self.scratch_end >= 256 << 20 or self.end > 1 << 30:
                raise ValueError("GEMM scale or buffer address outside limits")

    llm.QwenLowering = Compact
    try:
        exporter.export(argparse.Namespace(ckpt=str(BASE / "Qwen3-0.6B"), out=str(OUT),
                        T=1024, share_from=str(OLD), wbits=8, mtp=False, noncausal=False,
                        state_dtype="fp32"))
    finally:
        llm.QwenLowering = base
    exporter.selftest(OUT)
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    original = json.loads((OLD / "manifest.json").read_bytes())
    assert manifest["model"] == original["model"] == "Qwen3-0.6B"
    for k in ("vocab", "hidden", "bos_ids", "eos_ids", "chat_prefix", "chat_suffix", "wbits", "state_dtype"):
        if manifest[k] != original[k]:
            raise ValueError(f"Different {k}")
    assert manifest["max_tokens"] == 1024 and manifest["keep_layers"] is False
    manifest["checkpoint"] = manifest["model"]
    manifest["model"] = MODEL
    (OUT / "manifest.json").write_bytes(json.dumps(manifest).encode())
    # No new answers derived from the board. The 1k profile has to reproduce
    # every logit hash from the independent 256-position software reference.
    shutil.copyfile(OLD / "expected.json", OUT / "expected.json")
    print("Ready for hardware comparison with 256-token reference")


if __name__ == "__main__":
    main()
