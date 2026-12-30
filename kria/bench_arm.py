"""Time CPU-only synthetic token generation on the KV260 via key-based SSH.

Run on the PC with the checked A53 runtime already in ~/arm-bench on the board.
Use one model per invocation, after the FPGA measurements finish.

    python -m kria.bench_arm qwen3 --output arm-qwen3-repeat.json
    python -m kria.bench_arm qwen35 --output arm-qwen35-repeat.json

The PC needs ../arm-bench/GGUF.sources.json and its GGUF files. Runtime b13368
uses -lm mmap. Its generation test uses synthetic token IDs, after preloading
the requested context depth. The timed interval excludes that initial prompt.
"""
import argparse
import json
import shlex
import subprocess
from pathlib import Path

MODELS = {"qwen3": ("Qwen3-0.6B-Q8_0.gguf", 43), "qwen35": ("Qwen3.5-0.8B-Q8_0.gguf", 44)}
EVIDENCE = Path(__file__).resolve().parent / "evidence"
ASSETS = EVIDENCE.parents[2] / "arm-bench"

REMOTE = """
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path
expected, size, depth, reps, tokens = sys.argv[1:]
size = int(size)
def report(s):
    print(s, file=sys.stderr, flush=True)

mem = int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines()
               if s.startswith('MemAvailable:'))) * 1024
if mem < size + 960 * 2**20 or shutil.disk_usage('/dev/shm').free < size + 128 * 2**20:
    raise SystemExit("Insufficient RAM or tmpfs space")
subprocess.run(["sha256sum", "--strict", "--quiet", "-c", "SHA256SUMS"], check=True)
with tempfile.NamedTemporaryFile(dir='/dev/shm', prefix='arm-bench-', suffix='.gguf') as f:
    h = hashlib.sha256()
    while chunk := sys.stdin.buffer.read(1024 * 1024):
        h.update(chunk)
        f.write(chunk)
    if f.tell() != size or h.hexdigest() != expected:
        raise SystemExit("Incorrect model size or SHA-256")
    f.flush()
    report("GGUF SHA256 OK " + expected)
    cmd = ["./llama-bench", "-m", f.name, "-ngl", "0", "-lm", "mmap",
           "-t", "4", "-p", "0", "-n", tokens, "-d", depth, "-r", reps,
           "-o", "json", "--progress"]
    report(" ".join(cmd))
    subprocess.run(cmd, check=True, env=dict(os.environ, LD_LIBRARY_PATH=os.getcwd()))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--reps", type=int, default=3, choices=range(1, 6))
    parser.add_argument("--tokens", type=int, default=64, choices=range(1, 65), metavar="N")
    parser.add_argument("--output", type=Path, help="New file for a repeat measurement")
    args = parser.parse_args()
    path = args.output or EVIDENCE / ("arm-" + args.model + ".json")
    if path.exists():
        parser.error(f"{path} already exists. Choose a fresh file with --output.")
    name, depth = MODELS[args.model]
    source = next(s for s in json.loads((ASSETS / "GGUF.sources.json").read_bytes()) if s["name"] == name)
    cmd = shlex.join(["python3", "-I", "-c", REMOTE, source["sha256"],
                      str(source["size"]), str(depth), str(args.reps), str(args.tokens)])
    with (ASSETS / name).open("rb") as weights:
        output = subprocess.check_output(
            ["ssh", "-T", "-o", "BatchMode=yes", "kria", "cd ~/arm-bench/llama-bench-a53 && " + cmd],
            stdin=weights)
    result, = json.loads(output)
    if (result["n_gen"] != args.tokens or result["n_depth"] != depth or result["n_gpu_layers"] != 0
            or result["n_prompt"] != 0 or result["backends"] != "CPU" or result["n_threads"] != 4
            or result["load_mode"] != "mmap" or len(result["samples_ts"]) != args.reps):
        raise RuntimeError("Unexpected test settings")
    with path.open("xb") as destination:
        destination.write(output)
    print(path, result["avg_ts"], "tokens/s")


if __name__ == "__main__":
    main()
