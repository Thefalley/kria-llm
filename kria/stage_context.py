"""Send just the changed queues and RoPE table to a staged dual-Qwen bundle.

Rebuild the 1k image from the existing 256-position image on the KV260.
All bytes must match the independent PC export before hardware verification.
"""
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

from .control import SSH
from .package_board import digest, export_files
from .qwen_context import OLD, OUT, MODEL
from .stage import DEST

REBUILD = """
import hashlib, json, os, sys
from pathlib import Path
root = Path.cwd()
old, new = root/'data_qwen3', root/'data_qwen3_1k'
old_m, new_m = [json.loads((d/'manifest.json').read_bytes()) for d in (old,new)]
def read_part(src, dest, length):
    while length:
        b = src.read(min(length, 1 << 20))
        if not b:
            raise IOError("Truncated input")
        dest.write(b)
        length -= len(b)
for name in ('embed_bf16.bin','tokenizer.json'):
    os.link(old/name, new/name)
with (new/'image.bin').open('xb') as out, (old/'image.bin').open('rb') as src:
    out.seek(new_m['state_end'])
    src.seek(old_m['state_end'])
    read_part(src, out, old_m['rope_off'] - old_m['state_end'])
    assert out.tell() == new_m['rope_off']
    out.write((new/'rope.delta').read_bytes())
    src.seek(old_m['rope_off'] + old_m['rope_ld']*old_m['max_tokens'])
    read_part(src, out, new_m['image_bytes'] - out.tell())
    out.flush()
    os.fsync(out.fileno())
with (new/'image.bin').open('rb') as f:
    if hashlib.file_digest(f, 'sha256').hexdigest() != sys.argv[1]:
        raise IOError("1k image differs from PC export")
(new/'rope.delta').unlink()
print('Context image verified against PC export')
"""


def main():
    src, dst = [json.loads((d / "manifest.json").read_bytes()) for d in (OLD, OUT)]
    if src["rope_off"] - src["state_end"] != dst["rope_off"] - dst["state_end"]:
        raise ValueError("Incompatible locations")
    for filename in ("embed_bf16.bin", "tokenizer.json"):
        if digest(OLD / filename) != digest(OUT / filename):
            raise ValueError("Mismatched " + filename)
    files = export_files(OUT, MODEL)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "context.tar.gz"
        with tarfile.open(path, "w:gz", compresslevel=2) as archive:
            for name, file in files.items():
                if name not in ("image.bin", "tokenizer.json", "embed_bf16.bin"):
                    archive.add(file, arcname=OUT.name + "/" + name)
            with (OUT / "image.bin").open("rb") as f:
                f.seek(dst["rope_off"])
                payload = f.read(dst["max_tokens"] * dst["rope_ld"])
            entry = tarfile.TarInfo(OUT.name + "/rope.delta")
            entry.size = len(payload)
            archive.addfile(entry, io.BytesIO(payload))
        print(f"Sending {path.stat().st_size} bytes", flush=True)
        subprocess.run(SSH + [f"cd {DEST} && test ! -e .verified && test ! -e {OUT.name}"], check=True)
        subprocess.run(["scp", "-q", "-l", "64000", "-o", "BatchMode=yes", str(path),
                        f"kria:{DEST}/context.tar.gz"], check=True)
        cmd = f"cd {DEST} && test ! -e .verified && test ! -e {OUT.name} && tar xzf context.tar.gz"
        subprocess.run(SSH + [cmd + " && python3 -c " + shlex.quote(REBUILD) + " " + digest(OUT / "image.bin")], check=True)


if __name__ == "__main__":
    main()
