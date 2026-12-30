"""Export the Qwen3.5 text checkpoint with file-backed FP32 weights on Windows.

Run with ../qwen35_venv/Scripts/python.exe -X utf8 -u tools/qwen35_export.py
The official checkpoint is pinned at 2fc06364715b967f1860aea9cf38778875588b17.
The source checkout remains unmodified. The exporter, W8A8 quantizer and
golden machine are openTARS's own routines.
"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from safetensors import safe_open

HERE = Path(__file__).resolve().parents[2]
ROOT = HERE / "openTARS"
DATA = ROOT / "deploy/kv260/data"
CKPT = HERE / "Qwen3.5-0.8B"
sys.path.insert(0, str(ROOT))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"
from tools import export_kv260 as exporter
from tars_mini import qwen_ref as Q


def load_weights(path, cfg, *, embed, ple_embed):
    """Same BF16 to FP32 conversion as Q.load_weights, chunked to a mapped file."""
    assert embed and not ple_embed and Path(path) == CKPT
    torch = Q._torch()
    shapes = {n: tuple(p.shape) for n, p in Q._meta_model(cfg).state_dict().items()}
    total = sum(int(np.prod(shape)) for shape in shapes.values())
    with tempfile.TemporaryFile(dir=HERE, prefix="qwen35_weights_") as tmp:
        weights = np.memmap(tmp, dtype=np.float32, mode="w+", shape=(total,))
        offset, result = 0, {}
        for shard in sorted(CKPT.glob("*.safetensors")):
            with safe_open(str(shard), framework="pt") as st:
                for key in st.keys():
                    if not key.startswith(Q.CKPT_PREFIX):
                        continue
                    name = key[len(Q.CKPT_PREFIX):]
                    if name not in shapes:
                        continue
                    tensor = st.get_tensor(key)
                    if tuple(tensor.shape) != shapes[name] or name in result:
                        raise ValueError(f"Incorrect or duplicate tensor {key}")
                    end = offset + tensor.numel()
                    arr = np.asarray(weights[offset:end]).reshape(shapes[name])
                    for start in range(0, len(tensor), 2048):
                        arr[start:start + 2048] = tensor[start:start + 2048].to(torch.float32).numpy()
                    result[name] = arr
                    offset = end
        if result.keys() != shapes.keys():
            raise ValueError(f"Missing tensors {shapes.keys() - result.keys()}")
        print("Loaded", len(result), "tensor files/keys in temporary mapping")
        return result


if __name__ == "__main__":
    Q.load_weights = load_weights
    sys.argv = ["export_kv260.py", "--ckpt", str(CKPT), "--out", str(DATA), *sys.argv[1:]]
    sys.exit(exporter.main())
