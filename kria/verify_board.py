"""On a dedicated KV260, verify every bundled export and save a hardware log."""
import argparse
import datetime
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

from .tars_backend import EXPORTS
from .worker import SOCKET

ROOT = Path(__file__).resolve().parents[1]


def verify_output(output):
    cycles = [int(n) for n in re.findall(r"\b(\d+) cycles\b", output)]
    if "golden model" in output.lower().split("1. hardware path")[0]:
        raise RuntimeError("The software reference is not a hardware test")
    if not output.rstrip().endswith("ALL PASS") or "bit-exact" not in output or not any(cycles):
        raise RuntimeError("Missing ALL PASS, bit-exact results or nonzero hardware cycles")


def verify_coverage(output, expected, model, per_token):
    """Require every reference position and both hardware counter samples."""
    verify_output(output)
    if f"2. {model} (logits vs the golden model, bit for bit)" not in output.lower():
        raise RuntimeError(f"Incorrect hardware model ID for {model}")
    cases = re.findall(r"^ *case(\d+) +status ok .*memory ok +\d+ cycles *$", output, re.M)
    if cases != [str(i) for i in range(24)]:
        raise RuntimeError("Missing or failed hardware cases")
    if [c["name"] for c in expected] != ["plain", "chat"]:
        raise RuntimeError("Missing test prompts")
    wanted = []
    for case in expected:
        name, prompt = case["name"], len(case["prompt_ids"])
        for i, step in enumerate(case["steps"]):
            if not per_token and i < prompt - 1:
                continue
            desc = (f"prompt ({prompt} tokens, chunked prefill)" if not per_token and i == prompt - 1
                    else f"pos {i:3d}: token {step['token']:6d}")
            wanted.append(f"{name} {desc}: -> {step['argmax']:6d} bit-exact")
    actual = [line.strip().split("bit-exact")[0] + "bit-exact" for line in output.splitlines()
              if "bit-exact" in line]
    counters = [line for line in output.splitlines() if line.strip().startswith("last step:")]
    if not wanted or wanted != actual or len(counters) != 2 or not all(
            re.search(rf"\b{k} +[1-9]\d*(?:,|$)", line)
            for line in counters for k in ("cycles", "rd_beats", "wr_beats")):
        raise RuntimeError("Incomplete bit-exact comparisons or missing memory activity")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-pl", action="store_true", help="Keep a known working TARS overlay")
    args = parser.parse_args()
    if platform.machine() != "aarch64" or os.geteuid() != 0:
        raise SystemExit("Use sudo python3 -m kria.verify_board on the KV260.")
    if Path(SOCKET).exists():
        raise SystemExit("Stop the Kria worker before reloading the bitstream.")
    if not shutil.which("xmutil") or os.sysconf("SC_PAGE_SIZE") != 4096:
        raise SystemExit("Expected xmutil and a kernel with 4 KiB pages.")
    installed = [(m, d) for m, d in EXPORTS.items() if (ROOT / ("SHA256SUMS." + d)).is_file()]
    if not installed:
        raise SystemExit("No packaged models found")
    subprocess.run(["sha256sum", "--strict", "--quiet", "-c", "SHA256SUMS"], cwd=ROOT, check=True)
    env = os.environ.copy()
    env.pop("TARS_BACKEND", None)
    env["PYTHONUNBUFFERED"] = "1"
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = ROOT / f"hardware-{ts}.log"
    with path.open("x", encoding="utf-8") as log:
        def record(text):
            print(text, flush=True)
            print(text, file=log, flush=True)

        record(f"{ts} {platform.platform()} openTARS {(ROOT / 'openTARS.commit').read_text().strip()}")
        loaded = args.reuse_pl
        for model, folder in installed:
            subprocess.run(["sha256sum", "--strict", "--quiet", "-c", "../SHA256SUMS." + folder],
                           cwd=ROOT / folder, check=True)
            expected = json.loads((ROOT / folder / "expected.json").read_bytes())
            for extra in ([], ["--per-token"]):
                if loaded:
                    if (Path("/sys/class/fpga_manager/fpga0/state").read_text().strip() != "operating"
                            or not Path("/sys/bus/platform/devices/a0000000.tars_mini").exists()):
                        raise SystemExit("TARS overlay unavailable")
                    cmd = [sys.executable, "-u", "sw/selftest.py"]
                else:
                    cmd = ["bash", "run.sh", "selftest"]
                cmd.extend(["--data", folder, *extra])
                record(" ".join(cmd))
                lines = []
                with subprocess.Popen(cmd, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT) as proc:
                    for line in proc.stdout:
                        record(line.rstrip())
                        lines.append(line)
                    if proc.wait():
                        raise SystemExit(f"Hardware test failed. See {path}")
                verify_coverage("".join(lines), expected, model, bool(extra))
                loaded = True
        record(f"Verified {len(installed)} model(s), two hardware runs each. Log: {path}")


if __name__ == "__main__":
    main()
