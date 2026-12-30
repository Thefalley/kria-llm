"""Time a fixed-length OpenCode workload, recording PL clocks and worker CPU separately."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import time

from .probe import Observation
from .tars_backend import EXPORTS


PROMPT = "Write the numbers from 1 to 100 in order, separated by commas. Do not skip any numbers."
SNAPSHOT = """set -eu
systemctl is-active --quiet kria-demo
test -e /sys/bus/platform/devices/a0000000.tars_mini
cat /sys/bus/platform/devices/fpga-region:clocking0/set_rate
cat /sys/bus/platform/devices/fpga-region:clocking1/set_rate
systemctl show kria-demo --value -p MainPID
systemctl show kria-demo --value -p CPUUsageNSec
"""


def snapshot(ssh):
    clock, bus, pid, cpu = map(int, subprocess.check_output(ssh + [SNAPSHOT], timeout=25).split())
    return clock, bus, pid, cpu


def measure(host, model, n, *, require_length=True):
    obs = Observation(host)
    clock, bus, pid, before = snapshot(obs.ssh)
    result = obs.run(model, PROMPT, n)
    hz, fabric, current, after = snapshot(obs.ssh)
    if (clock, bus, pid) != (hz, fabric, current) or not clock or not pid or after < before:
        raise RuntimeError("Worker or clocks changed during benchmark")
    if require_length and (result["output_tokens"] != n or result["decode_steps"] != n - 1):
        raise RuntimeError("Generated length does not match the benchmark")
    pl = result["cycles"] / clock
    measured = result["prefill_s"] + result["decode_s"]
    if pl > measured * 1.001:
        raise RuntimeError("Inconsistent PL cycles, clock and observed time")
    result.update(core_hz=clock, bus_hz=bus, worker_cpu_s=(after-before)/1e9,
                  pl_s=round(pl, 6), engine_s=round(measured, 6),
                  pl_busy_pct=round(100 * pl / measured, 3),
                  prefill_tps=round(result["prompt_tokens"] / result["prefill_s"], 3),
                  bridge_tps=round(result["output_tokens"] / result["request_s"], 3))
    return result


def summarize(rows):
    for model in EXPORTS:
        group = [r for r in rows if r["model"] == model and r["output_limit"] == 65]
        if not group:
            continue
        if len({(r["prompt"], r["prompt_tokens"], r["answer"], r["core_hz"])
                for r in group}) != 1:
            raise RuntimeError("Results changed between repetitions")
        print(model, len(group), "runs. Min, median, max")
        for field in ("cycles", "pl_s", "engine_s", "pl_busy_pct", "prefill_s", "prefill_tps",
                      "decode_s", "decode_tps", "first_text_s", "request_s", "bridge_tps",
                      "worker_cpu_s", "som_mean_w"):
            values = [r[field] for r in group if r[field] is not None]
            if values:
                print(field, min(values), statistics.median(values), max(values))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh", default="kria")
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--model", choices=EXPORTS)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        return summarize([json.loads(s) for s in args.log.read_text(encoding="utf-8").splitlines()])
    if not 1 <= args.runs <= 20:
        parser.error("Use 1..20 repetitions")
    rows = []
    with args.log.open("x", encoding="utf-8") as log:
        for model in ([args.model] if args.model else EXPORTS):
            for n in [1] + [65] * args.runs:
                result = measure(args.ssh, model, n)
                rows.append(result)
                print(json.dumps(result), file=log, flush=True)
                print(model, n, result["cycles"], result["pl_busy_pct"], flush=True)
                time.sleep(.2)
    summarize(rows)


if __name__ == "__main__":
    main()
