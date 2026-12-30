"""Local slide server. One read-only SSH sampler shared by all live views."""
import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import inspect
import json
import mimetypes
from pathlib import Path
import shlex
import shutil
import subprocess
import threading
import time
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent / "conferencia"
IDLE, STALE = 90, 4


def measurement(item, *, from_worker=False):
    """Keep the same allow-list on the board and before publishing a snapshot."""
    import math

    try:
        model = item["model"]
        if from_worker and (item["backend"] != "fpga"
                            or (model == "bitnet-2b-4t" and item["head"] != "fabric")):
            return None
        fields = ("prompt_tokens", "output_tokens", "prefill_s", "decode_steps", "decode_s")
        numbers = {k: item[k] for k in fields}
        if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0
                   for v in numbers.values()) or not item["output_tokens"]:
            return None
        if model == "bitnet-2b-4t":
            counts = item["dma_s2mm"]
            if (not isinstance(counts, list) or len(counts) != 4
                    or not all(type(n) is int and 0 < n <= 0xFFFFFFFF for n in counts)):
                return None
            numbers["dma_s2mm"] = counts
        elif model in ("qwen3-0.6b", "qwen3.5-0.8b", "gemma-3-270m-it", "gemma-3-1b-it",
                       "qwen3-0.6b-code", "qwen3-0.6b-1k"):
            if type(item["cycles"]) is not int or item["cycles"] <= 0:
                return None
            numbers["cycles"] = item["cycles"]
        else:
            return None
        return dict(model=model, **numbers)
    except (KeyError, TypeError, OverflowError):
        return None


def accelerator(registry, read):
    """The two overlays share the FPGA manager, but expose different clocks."""
    from pathlib import Path

    def rate(path):
        value = read(path)
        return int(value) if value.isdecimal() else 0

    operating = read(Path("/sys/class/fpga_manager/fpga0/state")) == "operating"
    firmware = read(Path("/proc/device-tree/fpga-region/firmware-name")).rstrip("\0")
    if firmware.rsplit("/", 1)[-1] == "kv260-bitnet.bit.bin":
        # pl0_ref is in debugfs (often restricted). The unprivileged xlnx,fclk
        # node is under the AMBA bus for BitNet, not under fpga-region.
        summary = read(Path("/sys/kernel/debug/clk/clk_summary"))
        core = next((int(v) for row in summary.splitlines() if row.split()[:1] == ["pl0_ref"]
                     for v in row.split()[1:] if v.isdecimal() and len(v) >= 8), None)
        if core is None:
            clocks = list(registry.glob("*clocking0"))
            core = rate(clocks[0] / "set_rate") if len(clocks) == 1 else 0
        ok = (operating and min(abs(core - hz) for hz in (187_500_000, 200_000_000)) <= 1000
              and not any(registry.glob("*tars_mini*")))
        return dict(programmed=ok, core_hz=core, bus_hz=0, accelerator="bitnet" if ok else None)
    ok = operating and (registry / "a0000000.tars_mini").exists()
    return dict(programmed=ok, core_hz=rate(registry / "fpga-region:clocking0/set_rate"),
                bus_hz=rate(registry / "fpga-region:clocking1/set_rate"), accelerator="tars" if ok else None)


def board_sampler():
    """Runs on the board via python3 -c. Only allow-listed numbers and model IDs leave it."""
    from collections import deque
    import json
    from pathlib import Path
    import select
    import subprocess
    import sys
    import threading
    import time

    registry = Path("/sys/bus/platform/devices")
    group = Path("/sys/fs/cgroup/system.slice/kria-demo.service")
    sensor = next(p.parent / "power1_input" for p in Path("/sys/class/hwmon").glob("*/name")
                  if p.read_text().strip() == "ina260_u14")
    history = deque(maxlen=8)

    def read(path):
        try:
            return path.read_text().strip()
        except (OSError, UnicodeError):
            return ""

    def follow(stream):
        for line in stream:
            try:
                record = json.loads(line)
                entry = measurement(json.loads(record["MESSAGE"]), from_worker=True)
                if entry:
                    history.append(dict(t=int(record["__REALTIME_TIMESTAMP"]) / 1e6, **entry))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue

    journal = subprocess.Popen(
        ["journalctl", "--no-pager", "-b", "-f", "-u", "kria-demo", "-n", "8",
         "-o", "json", "--output-fields=MESSAGE", "--grep", "^.*backend.*fpga"],
        stdout=subprocess.PIPE)
    threading.Thread(target=follow, args=(journal.stdout,), daemon=True).start()
    previous = None
    due = time.monotonic()
    try:
        while journal.poll() is None:
            now = time.monotonic()
            active = "populated 1" in read(group / "cgroup.events") and Path("/run/kria-opencode.sock").is_socket()
            usage = next((int(row.split()[1]) for row in read(group / "cpu.stat").splitlines()
                          if row.startswith("usage_usec ")), None) if active else None
            cpu = None
            if previous and usage is not None and usage >= previous[1] and now > previous[0]:
                cpu = round((usage - previous[1]) / (now - previous[0]) / 10000, 2)
            previous = (now, usage) if usage is not None else None
            print(json.dumps(dict(t=time.time(), w=int(sensor.read_text()) / 1e6, cpu=cpu,
                                  active=active, history=list(history), **accelerator(registry, read))), flush=True)
            due += .5
            if select.select([sys.stdin], [], [], max(0, due - time.monotonic()))[0]:
                break
    finally:
        journal.terminate()
        journal.wait()


def connect():
    code = "\n".join(inspect.getsource(f) for f in (measurement, accelerator, board_sampler)) + "\nboard_sampler()"
    return subprocess.Popen(
        ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
         "-o", "ServerAliveInterval=4", "-o", "ServerAliveCountMax=2",
         "kria", "python3 -u -c " + shlex.quote(code)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.samples = deque(maxlen=120)
        self.history = []
        self.status = {}
        self.seen = self.last = float("-inf")

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            self.seen = now
            if not self.stop.is_set() and (self.thread is None or not self.thread.is_alive()):
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()
            online = now - self.last < STALE
            status = self.status if online else dict(active=False, programmed=False, core_hz=0, bus_hz=0)
            return dict(online=online, **status, history=self.history,
                        samples=[s for when, s in self.samples if now - when < 60])

    def _read(self, stream):
        offset = None
        for line in stream:
            try:
                row = json.loads(line)
                # Align the K26's RTC to the PC once per connection, preserving event intervals.
                if offset is None:
                    offset = time.time() - row["t"]
                sample = dict(t=row["t"] + offset, w=row["w"], cpu=row["cpu"])
                history = [dict(values, t=entry["t"] + offset) for entry in row["history"][-8:]
                           if (values := measurement(entry))]
                status = {k: row[k] for k in ("active", "programmed", "core_hz", "bus_hz")}
                if row.get("accelerator") in ("bitnet", "tars") and status["programmed"]:
                    status["accelerator"] = row["accelerator"]
            except (TypeError, KeyError, ValueError):
                continue
            with self.lock:
                self.last = time.monotonic()
                self.samples.append((self.last, sample))
                self.history = history
                self.status = status

    def _run(self):
        while not self.stop.is_set():
            with self.lock:
                if time.monotonic() - self.seen >= IDLE:
                    self.thread = None
                    return
            try:
                process = connect()
            except OSError:
                self.stop.wait(3)
                continue
            started = time.monotonic()
            reader = threading.Thread(target=self._read, args=(process.stdout,), daemon=True)
            reader.start()
            while process.poll() is None and not self.stop.wait(.5):
                now = time.monotonic()
                if now - self.seen >= IDLE or now - max(started, self.last) > 10:
                    break
            process.stdin.close()  # EOF stops the remote sampler and its journal follower.
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            reader.join()
            process.stdout.close()
            with self.lock:
                self.last = float("-inf")
            self.stop.wait(2)

    def close(self):
        self.stop.set()
        thread = self.thread
        if thread:
            thread.join(timeout=4)


class Slides(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Do not log request URLs.

    def do_GET(self):
        try:
            if self.headers.get("Host", "").partition(":")[0].lower() not in ("localhost", "127.0.0.1"):
                return self.send_error(403)
            path = unquote(urlsplit(self.path).path, errors="strict")
            if path == "/live.json":
                body = json.dumps(self.server.monitor.snapshot(), allow_nan=False).encode()
                self.headers_for("application/json", len(body))
                self.wfile.write(body)
                return
            if any(c in path for c in ("\\", ":", "\x00")) or ".." in path.split("/"):
                return self.send_error(404)
            name = (ROOT / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if not name.is_relative_to(ROOT) or not name.is_file():
                return self.send_error(404)
            with name.open("rb") as source:
                self.headers_for(mimetypes.guess_type(name)[0] or "application/octet-stream",
                                 name.stat().st_size)
                shutil.copyfileobj(source, self.wfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except (ValueError, OSError):
            self.send_error(404)

    def headers_for(self, mime, size):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8276)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Slides) as server:
        server.monitor = Monitor()
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.monitor.close()


if __name__ == "__main__":
    main()
