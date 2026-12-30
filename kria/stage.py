"""Prepare the small files for a staged expansion of a verified dual-Qwen bundle.

Run on the PC after copying the new export directories. The two original
data folders may be hard-linked and are never modified. The new bundle is
checked by verify_board on the KV260 before it becomes the default.
"""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .control import SSH
from .package_board import contents, EXPORTS, HERE, WORK

DEST = "/home/ubuntu/kv260-multi"


def stage(repo, wheels):
    exports, files = contents(repo, wheels, EXPORTS)
    guard = f"""set -eu
cd {DEST}
test ! -e .verified
test "$(systemctl show -p WorkingDirectory --value kria-demo)" = /home/ubuntu/kv260
sha256sum --strict --quiet -c SHA256SUMS
"""
    # Reject missing large files before replacing the stage's checksums.
    for folder, items in exports.items():
        guard += f'test "$(stat -c %s {folder}/image.bin)" = {items["image.bin"].stat().st_size}\n'
    subprocess.run(SSH + [guard], check=True)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, value in files.items():
            if name.startswith(("kria/", "SHA256SUMS")):
                target = root / name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(value)
        for folder, data in exports.items():
            if folder not in ("data", "data_qwen3"):
                (root / folder).mkdir()
                (root / folder / "expected.json").write_bytes(data["expected.json"].read_bytes())
        subprocess.run(["scp", "-rq", "-o", "BatchMode=yes", *map(str, root.iterdir()),
                        f"kria:{DEST}/"], check=True)
    subprocess.run(SSH + [f"cd {DEST} && sync && sha256sum --strict --quiet -c SHA256SUMS"], check=True)
    print("Staged. Run python -m kria.control activate for full checks and hardware tests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=HERE.parents[1] / "openTARS")
    parser.add_argument("--wheels", type=Path, default=WORK / "wheels")
    args = parser.parse_args()
    stage(args.repo, args.wheels)
