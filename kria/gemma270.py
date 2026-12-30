"""Export the public Gemma 3 270M IT checkpoint using openTARS's Gemma 3 backend.

Use the same Python environment as for Gemma 3 1B. Only the model dimensions
and layer configuration change here. No hardware files are modified.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import urllib.request

BASE = Path(__file__).resolve().parents[2]
TARS = BASE / "openTARS"
OUT = TARS / "deploy/kv260/data_gemma270"
CKPT = BASE / "more-models/gemma270/gemma-3-270m-it"
SOURCE = "https://huggingface.co/unsloth/gemma-3-270m-it/resolve/23cf460f6bb16954176b3ddcc8d4f250501458a9/"
DIGESTS = {
    "model.safetensors": "700b710a9a99c295ed546647aa81cacf9f81f4c573ea2be613a0e2517a44afab",
    "tokenizer.json": "4667f2089529e8e7657cfb6d1c19910ae71ff5f28aa7ab2ff2763330affad795",
}


def fetch():
    CKPT.mkdir(exist_ok=True, parents=True)
    for name in ("config.json", "generation_config.json", "chat_template.jinja", "tokenizer_config.json",
                 "added_tokens.json", "special_tokens_map.json", *DIGESTS):
        target = CKPT / name
        if not target.is_file():
            tmp = target.with_suffix(target.suffix + ".part")
            with urllib.request.urlopen(SOURCE + name, timeout=100) as response, tmp.open("wb") as file:
                shutil.copyfileobj(response, file, 1 << 20)
            if name in DIGESTS and digest(tmp) != DIGESTS[name]:
                raise ValueError(f"Incorrect SHA-256 for {name}")
            tmp.rename(target)
        print(name, target.stat().st_size, flush=True)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def export():
    for name, expected in DIGESTS.items():
        if digest(CKPT / name) != expected:
            raise ValueError(f"Incorrect SHA-256 for {name}")
    cfg = json.loads((CKPT / "config.json").read_bytes())
    layers = (["sliding_attention"] * 5 + ["full_attention"]) * 3
    if cfg["num_hidden_layers"] != 18 or cfg["layer_types"] != layers or cfg["sliding_window"] != 512:
        raise ValueError("Unexpected Gemma 3 270M attention layout")
    sys.path.insert(0, str(TARS))
    os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1")
    from tools import export_kv260 as exporter
    from tars_mini import qwen_ref as Q
    # The upstream function checks the actual checkpoint against these values
    # and preserves the 1B architecture's RoPE, RMS, KV and activation settings.
    Q.CFG_G3_1B = dict(Q.CFG_G3_1B, hidden_size=640, intermediate_size=2048)
    Q.LAYERS_G3_1B = layers
    if (OUT / "manifest.json").exists():
        raise FileExistsError(f"Export already exists at {OUT}")
    sys.argv = ["export_kv260.py", "--ckpt", str(CKPT), "--T", "256", "--out", str(OUT)]
    return exporter.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--fetch-only", action="store_true")
    args = parser.parse_args()
    if args.download or args.fetch_only:
        fetch()
    if not args.fetch_only:
        raise SystemExit(export())
