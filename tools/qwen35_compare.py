"""Compare generated files with openTARS's published KV260 manifest."""
import hashlib
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2] / "openTARS/deploy/kv260"
bad = []
for line in (root / "SHA256SUMS.data").read_text().splitlines():
    expected, name = line.split()
    path = root / "data" / name
    if not path.is_file():
        print("PENDING", name)
        bad.append(name)
        continue
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    status = "OK"
    if actual != expected:
        if name.endswith(".json") and hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == expected:
            status = "NEEDS_LF"
        else:
            status = "DIFF"
        bad.append(name)
    print(status, name, actual)
sys.exit(int(bool(bad)))
