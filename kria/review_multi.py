"""Verify the multi-profile hardware log against each exported software reference."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from .review_log import FIRMWARE_SHA256
from .tars_backend import EXPORTS
from .verify_board import verify_coverage


def review(path, exports=None):
    text = path.read_text(encoding="utf-8")
    catalog = json.loads((path.parent / "perfiles-kv260.json").read_bytes())
    # Permit different line endings on a new Windows checkout.
    if hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest() != catalog["log_sha256"]:
        raise ValueError("Hardware log digest mismatch")
    if exports is None:
        exports = path.parent / "references"
    commands = list(re.finditer(r"^/usr/bin/python3 -u sw/selftest\.py --data (\w+)( --per-token)?$", text, re.M))
    expected = [(folder, flag) for folder in EXPORTS.values() for flag in (None, " --per-token")]
    if [m.groups() for m in commands] != expected or not text.splitlines()[-1].startswith(
            f"Verified {len(EXPORTS)} model(s), two hardware runs each. Log:"):
        raise ValueError("Incomplete activation log")
    if FIRMWARE_SHA256 not in (path.parent / "board.txt").read_text(encoding="utf-8"):
        raise ValueError("Check the installed firmware")
    count = {}
    for i, match in enumerate(commands):
        end = commands[i+1].start() if i + 1 < len(commands) else text.rindex("Verified ")
        block = text[match.end():end]
        if re.findall(r"^TARS-mini: .*'version': (\d+)\b", block, re.M) != ["197888"]:
            raise ValueError("Unexpected device version")
        model = list(EXPORTS)[i//2]
        raw = (exports / match.group(1) / "expected.json").read_bytes()
        expected_digest = catalog["profiles"][model]["sha256"]["expected.json"]
        if not any(hashlib.sha256(blob).hexdigest() == expected_digest for blob in
                   (raw, raw.replace(b"\r\n", b"\n"), raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))):
            raise ValueError("Reference digest mismatch")
        reference = json.loads(raw)
        verify_coverage(block, reference, model, bool(match.group(2)))
        count[model] = count.get(model, 0) + block.count("bit-exact")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--exports", type=Path)
    args = parser.parse_args()
    checks = review(args.log, args.exports)
    print(checks, "Total", sum(checks.values()))
