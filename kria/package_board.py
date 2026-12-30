"""Build a KV260 tar for Ubuntu 22.04 / 24.04 (CPython 3.10 / 3.12) on the PC.

    python -m kria.package_board --download
    python -m kria.package_board --model qwen3-0.6b

The default is all exports. Never ship model data without the golden vectors.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import urllib.request

from .tars_backend import EXPORTS

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1] / "opencode-kv260"
REV = "974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f"
# PyPI wheels, manylinux2014. The board only uses local Tokenizer.from_file().
WHEELS = {
    "numpy-2.2.6-cp310-cp310-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": (
        "eb/17/96a3acd228cec142fcb8723bd3cc39c2a474f7dcf0a5d16731980bcafa95",
        "efd28d4e9cd7d7a8d39074a4d44c63eda73401580c5c76acda2ce969e0a38e83"),
    "numpy-2.2.6-cp312-cp312-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": (
        "f8/35/8c80729f1ff76b3921d5c9487c7ac3de9b2a103b1cd05e905b3090513510",
        "f2618db89be1b4e05f7a1a847a9c1c0abd63e63a1607d892dd54668dd92faf87"),
    "tokenizers-0.22.2-cp39-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": (
        "d6/84/7990e799f1309a8b87af6b948f31edaa12a3ed22d11b352eaf4f4b2e5753",
        "2249487018adec45d6e3554c71d46eb39fa8ea67156c640f7513eb26f318cec7"),
}

# Verify the entire package before installing anything, including single-model
# bundles. The original setup.sh assumes data/ exists and ships stale checksums.
SETUP = b"""#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(uname -m)" = aarch64 || { echo "Expected a KV260 (aarch64)"; exit 1; }
sha256sum --strict --quiet -c SHA256SUMS
for sum in SHA256SUMS.data*; do
  (cd "${sum#SHA256SUMS.}" && sha256sum --strict --quiet -c "../$sum")
done
echo "Package checksums OK"
python3 -I - <<'PY'
import sys, zipfile
from pathlib import Path
abi = 'cp%d%d' % sys.version_info[:2]
if abi not in ('cp310', 'cp312'):
    raise SystemExit('Expected Python 3.10 or 3.12')
lib = Path('pylib')
marker = lib / '.kria-abi'
if lib.exists() and (not marker.is_file() or marker.read_text() != abi):
    raise SystemExit('Incompatible pylib. Extract the package in a fresh directory.')
lib.mkdir(exist_ok=True)
marker.write_text(abi)
for entry in Path('SHA256SUMS').read_text().splitlines():
    wheel = entry.split('  ', 1)[1]
    if wheel.startswith('wheels/') and (f'-{abi}-{abi}-' in wheel or '-cp39-abi3-' in wheel):
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(lib)
sys.path.insert(0, str(lib.resolve()))
import numpy, tokenizers
if (numpy.__version__, tokenizers.__version__) != ('2.2.6', '0.22.2') or not all(
        Path(m.__file__).is_relative_to(lib.resolve()) for m in (numpy, tokenizers)):
    raise SystemExit('Unexpected wheel versions in pylib')
print('numpy', numpy.__version__, 'tokenizers', tokenizers.__version__)
PY
install -d /lib/firmware/xilinx/tars_kv260
install -m 644 firmware/tars_kv260/{tars_kv260.bit.bin,tars_kv260.dtbo,shell.json} /lib/firmware/xilinx/tars_kv260/
echo "Installed TARS firmware. Run the board selftest next."
"""


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wheels(folder, download):
    result = {}
    for name, (prefix, expected) in WHEELS.items():
        path = folder / name
        if not path.exists() and download:
            folder.mkdir(parents=True, exist_ok=True)
            url = f"https://files.pythonhosted.org/packages/{prefix}/{name}"
            with TemporaryDirectory(dir=folder) as temp:
                src = Path(temp) / name
                with urllib.request.urlopen(url, timeout=60) as response, src.open("wb") as file:
                    shutil.copyfileobj(response, file)
                if digest(src) != expected:
                    raise ValueError(f"Bad download: {name}")
                src.replace(path)
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"Missing or invalid {path}. Download the pinned wheel with --download.")
        result[f"wheels/{name}"] = path
    return result


def upstream(repo):
    # Git blobs preserve firmware metadata and Unix LF even on Windows.
    raw = subprocess.check_output(["git", "-C", str(repo), "-c", "core.autocrlf=false",
                                   "archive", "--format=tar", REV + ":deploy/kv260"])
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        items = {f.name: archive.extractfile(f).read() for f in archive
                 if f.isfile() and not f.name.startswith("SHA256SUMS.data")}
    fw = "firmware/tars_kv260/"
    for line in items[fw + "SHA256SUMS"].decode().splitlines():
        expected, name = line.split()
        if hashlib.sha256(items[fw + name]).hexdigest() != expected:
            raise ValueError(f"Firmware checksum mismatch: {name}")
    if b"\r" in items["run.sh"]:
        raise ValueError("Unexpected line endings in openTARS run.sh")
    items["setup.sh"] = SETUP
    items["openTARS.commit"] = (REV + "\n").encode()
    return items


def export_files(folder, model):
    """Reject partial exports, empty checks, and truncated selftest files."""
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if manifest["model"].lower() != model:
        raise ValueError(f"Wrong model in {folder}")
    expected = json.loads((folder / "expected.json").read_bytes())
    if [c["name"] for c in expected] != ["plain", "chat"]:
        raise ValueError(f"Missing plain/chat references in {folder}")
    for c in expected:
        steps = c["steps"]
        if (not c["prompt_ids"] or c["new"] < 1 or len(steps) > manifest["max_tokens"]
                or len(steps) != len(c["prompt_ids"]) + c["new"] - 1
                or [s["token"] for s in steps] != c["prompt_ids"] + c["generated"][:-1]
                or [s["argmax"] for s in steps[-c["new"]:]] != c["generated"]
                or not isinstance(c["output"], str)
                or any(s["pos"] != i or not re.fullmatch("[0-9a-f]{64}", s["sha256"])
                       for i, s in enumerate(steps))):
            raise ValueError(f"Incomplete golden steps in {folder}")
    files = {"image.bin": manifest["image_bytes"],
             "embed_bf16.bin": 2 * manifest["hidden"] * manifest["vocab"],
             "queues.bin": 64 * sum(n for off, n in manifest["queue_index"]),
             "manifest.json": None, "expected.json": None, "tokenizer.json": None,
             "selftest/cases.json": None}
    for n, index in manifest.get("chunks", {}).items():
        files[f"queues_c{int(n)}.bin"] = 64 * sum(k for t, off, k in index)
    cases = json.loads((folder / "selftest/cases.json").read_bytes())
    if len(cases) != 24:
        raise ValueError(f"Expected 24 hardware test cases in {folder}")
    for i, case in enumerate(cases):
        if case["name"] != f"case{i}":
            raise ValueError(f"Unexpected test case in {folder}")
        for suffix in ("in", "out"):
            files[f"selftest/case{i}_{suffix}.bin"] = case["size"]
    for name, size in files.items():
        actual = (folder / name).stat().st_size
        if not actual or (size is not None and actual != size):
            raise ValueError(f"Incomplete {folder / name}")
    return {name: folder / name for name in files}


def checksums(files):
    checks = []
    for name, source in sorted(files.items()):
        checksum = hashlib.sha256(source).hexdigest() if isinstance(source, bytes) else digest(source)
        checks.append(f"{checksum}  {name}\n")
    return "".join(checks).encode()


def add_files(archive, files, prefix=""):
    for name, source in sorted(files.items()):
        info = tarfile.TarInfo("kv260/" + prefix + name)
        info.mode = 0o755 if name.endswith(".sh") else 0o644
        if isinstance(source, bytes):
            info.size = len(source)
            archive.addfile(info, io.BytesIO(source))
        else:
            info.size = source.stat().st_size
            with source.open("rb") as f:
                archive.addfile(info, f)


def contents(repo, cache, models, download=False):
    if not models:
        raise ValueError("Select at least one model")
    exports = {EXPORTS[m]: export_files(repo / "deploy/kv260" / EXPORTS[m], m) for m in models}
    files = upstream(repo)
    files.update(wheels(cache, download))
    for name in ("__init__.py", "worker.py", "tars_backend.py", "verify_board.py"):
        files["kria/" + name] = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
    for folder, data in exports.items():
        files[f"SHA256SUMS.{folder}"] = checksums(data)
    files["SHA256SUMS"] = checksums(files)
    return exports, files


def build(repo, cache, out, models, download=False):
    exports, files = contents(repo, cache, models, download)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        tar = Path(temp) / out.name
        with tarfile.open(tar, "w", copybufsize=1 << 20) as archive:
            for folder, data in exports.items():
                add_files(archive, data, folder + "/")
            add_files(archive, files)
        checksum = digest(tar)
        tar.replace(out)
        out.with_name(out.name + ".sha256").write_bytes(f"{checksum}  {out.name}\n".encode())
    return checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=HERE.parents[1] / "openTARS")
    parser.add_argument("--model", choices=EXPORTS, help="Single export. Default: require all.")
    parser.add_argument("--output", type=Path, default=WORK / "kv260-multi.tar")
    parser.add_argument("--wheels", type=Path, default=WORK / "wheels")
    parser.add_argument("--download", action="store_true", help="Download missing wheels on this PC")
    args = parser.parse_args()
    models = [args.model] if args.model else list(EXPORTS)
    try:
        checksum = build(args.repo, args.wheels, args.output, models, args.download)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Package not built: {exc}\n")
    print(f"{args.output} ({', '.join(models)})\nSHA256 {checksum}")


if __name__ == "__main__":
    main()
