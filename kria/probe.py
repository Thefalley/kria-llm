"""Measure a real OpenCode request on a KV260 running the kria-demo unit.

Run on the PC, with no other requests in flight. Uses key-based SSH and the
worker's systemd journal. The board sampler observes only the K26 SOM rail.
"""
import argparse
import json
import secrets
import shlex
import statistics
import subprocess
import threading
import time
from pathlib import Path

from .api import API
from .demo import HOME, launch
from .tars_backend import EXPORTS
from .worker import Remote, available

SAMPLER = """
import select, sys
from pathlib import Path
sensor = next(p.parent / 'power1_input' for p in Path('/sys/class/hwmon').glob('*/name')
              if p.read_text().strip() == 'ina260_u14')
while True:
    print(sensor.read_text().strip(), flush=True)
    if select.select([sys.stdin], [], [], .2)[0]:
        break
"""


def check_activity(model, metrics):
    if metrics.get("model") != model or metrics.get("backend") != "fpga":
        raise RuntimeError("Unexpected model or backend")
    if model == "bitnet-2b-4t":
        counts = metrics.get("dma_s2mm")
        if (metrics.get("head") != "fabric" or not isinstance(counts, list) or len(counts) != 4
                or not all(type(n) is int and n > 0 for n in counts)):
            raise RuntimeError("Missing new DMA activity on one or more BitNet engines")
    elif metrics.get("cycles", 0) <= 0:
        raise RuntimeError("Missing new FPGA counters for this request")


class Observation:
    def __init__(self, host):
        self.board = Remote(host)
        self.ssh = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", host]
        self.samples = []
        self.answer = ""
        self.start = self.first = self.end = None

    def generate(self, model, prompt, max_tokens):
        if self.start is not None:
            raise RuntimeError("Unexpected second request")
        self.start = time.perf_counter()
        for text in self.board.generate(model, prompt, max_tokens):
            if self.first is None:
                self.first = time.perf_counter()
            self.answer += text
            yield text
        self.end = time.perf_counter()

    def measure(self, stream):
        for value in stream:
            if value.strip().isdigit():
                self.samples.append((time.perf_counter(), int(value) / 1e6))

    def journal(self, after=None):
        output = subprocess.check_output(
            self.ssh + ["journalctl -u kria-demo -b --no-pager -n 16 -o json"],
            timeout=30, text=True, encoding="utf-8")
        entries = [json.loads(row) for row in output.splitlines() if row.startswith("{")]
        if not entries:
            raise RuntimeError("Cannot read the kria-demo journal")
        if after is None:
            return entries[-1]["__CURSOR"]
        cursors = [entry["__CURSOR"] for entry in entries]
        if after not in cursors:
            raise RuntimeError("Journal changed too quickly. Run one request at a time.")
        new = entries[cursors.index(after) + 1:]
        records = [json.loads(e["MESSAGE"]) for e in new
                   if e.get("MESSAGE", "").startswith('{"backend":')]
        if len(records) != 1:
            raise RuntimeError("Expected exactly one new measurement in kria-demo")
        return records[0]

    def run(self, model, question, limit, *, session_dir=None, resume=False):
        if resume and session_dir is None:
            raise ValueError("A separate session directory is required to continue a trial")
        before = self.journal()
        key = secrets.token_hex(24)
        with API({model: self}, key, port=0) as api, subprocess.Popen(
            self.ssh + ["python3 -u -c " + shlex.quote(SAMPLER)],
            stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True
        ) as sampler:
            monitor = threading.Thread(target=self.measure, args=(sampler.stdout,), daemon=True)
            monitor.start()
            threading.Thread(target=api.serve_forever, daemon=True).start()
            try:
                argv = ["run", "-m", "kria/" + model]
                if resume:
                    argv.append("--continue")
                rc = launch(argv, key, port=api.server_port, output=limit, prompt=question,
                            session_dir=session_dir, models=[model])
            finally:
                api.shutdown()
                sampler.stdin.close()
                monitor.join(3)
                if sampler.poll() is None:
                    sampler.terminate()
        if rc or not self.answer.strip() or self.end is None:
            raise RuntimeError("No complete response from OpenCode")
        metrics = self.journal(after=before)
        check_activity(model, metrics)
        samples = [v for t, v in self.samples if self.start <= t <= self.end]
        metrics.update(prompt=question, answer=self.answer, output_limit=limit,
            limit_reached=metrics["output_tokens"] >= limit, timestamp_utc=time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), first_text_s=round(self.first - self.start, 3),
            request_s=round(self.end - self.start, 3), som_samples=len(samples),
            som_mean_w=round(statistics.mean(samples), 3) if samples else None,
            decode_tps=round(metrics["decode_steps"] / metrics["decode_s"], 2)
            if metrics["decode_s"] else None)
        return metrics


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ssh", default="kria")
    ap.add_argument("--model", default="qwen3-0.6b", choices=[*EXPORTS, "bitnet-2b-4t", "auto"])
    ap.add_argument("--ask", default="What is the capital of France?")
    ap.add_argument("--output", type=int, default=12, choices=range(1, 97), metavar="1..96")
    ap.add_argument("--log", type=Path, default=HOME / "measurements.jsonl")
    args = ap.parse_args()
    if args.model == "auto":
        names = available(Remote(args.ssh))
        args.model = "qwen3-0.6b-1k" if "qwen3-0.6b-1k" in names else names[0]
    result = Observation(args.ssh).run(args.model, args.ask, args.output)
    print(json.dumps(result, indent=2))
    with args.log.open("a", encoding="utf-8") as file:
        print(json.dumps(result), file=file)
