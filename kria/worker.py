"""KV260-only worker. A local Unix socket separates /dev/mem from SSH and HTTP."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from .tars_backend import EXPORTS, TarsBackend

SOCKET = "/run/kria-opencode.sock"


def line(**fields):
    return (json.dumps(fields) + "\n").encode("ascii")


def respond(backend, data):
    try:
        req = json.loads(data)
        if req == {"action": "models"}:
            for model in backend.models():
                yield line(text=model)
            yield line(done=True)
            return
        if not isinstance(req, dict) or type(req.get("limit")) is not int or not 1 <= req["limit"] <= 96:
            raise ValueError("Invalid request")
        for text in backend.generate(req.get("model"), req.get("prompt"), req["limit"]):
            yield line(text=text)
        yield line(done=True)
    except Exception as exc:
        yield line(error=str(exc) or type(exc).__name__, invalid=isinstance(exc, ValueError))


def receive(reader):
    for raw in reader:
        try:
            msg = json.loads(raw)
        except ValueError as exc:
            raise RuntimeError("Unexpected output on the Kria SSH channel") from exc
        if "error" in msg:
            raise (ValueError if msg["invalid"] else RuntimeError)(msg["error"])
        if msg.get("done") is True:
            return
        yield msg["text"]
    raise RuntimeError("Lost connection to Kria. Check SSH and the board worker.")


def available(client):
    """Ask the live worker which exports exist. The original bundle predates discovery."""
    try:
        names = list(client.exchange(line(action="models")))
    except ValueError as exc:
        if str(exc) != "Invalid request":
            raise
        names = ["qwen3-0.6b", "qwen3.5-0.8b"]
    models = [m for m in (*EXPORTS, "bitnet-2b-4t") if m in names]
    if not models:
        raise RuntimeError("No compatible models on the Kria worker.")
    return models


class Remote:
    """PC side. SSH never receives user-supplied prompt text as a command."""
    def __init__(self, host):
        if not host or host.startswith("-") or any(c.isspace() for c in host):
            raise ValueError("Expected an SSH alias or user@host")
        self.command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
                        "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2",
                        host, "cd ~/kv260 && python3 -m kria.worker --client"]

    def generate(self, model, prompt, max_tokens):
        yield from self.exchange(line(model=model, prompt=prompt, limit=max_tokens))

    def exchange(self, request):
        with subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                proc.stdin.write(request)
                proc.stdin.close()
                yield from receive(proc.stdout)
                if proc.wait(timeout=5):
                    raise RuntimeError("SSH exited with an error")
            finally:
                if proc.poll() is None:
                    proc.terminate()


def relay():
    # Unprivileged on the board. The socket admits only the user who ran sudo.
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(180)
        conn.connect(SOCKET)
        data = sys.stdin.buffer.readline(65537)
        if not data.endswith(b"\n") or len(data) > 65536:
            raise ValueError("Oversized or incomplete input")
        conn.sendall(data)
        with conn.makefile("rb") as reader:
            for raw in reader:
                sys.stdout.buffer.write(raw)
                sys.stdout.buffer.flush()


def serve():
    if not hasattr(os, "geteuid") or os.geteuid() != 0 or "SUDO_UID" not in os.environ:
        raise SystemExit("On the KV260 run sudo python3 -m kria.worker after the hardware selftest.")
    root = Path(__file__).resolve().parents[1]
    device = TarsBackend(root)
    with socket.socket(socket.AF_UNIX) as server:
        os.umask(0o177)
        server.bind(SOCKET)  # fail if another instance is active
        try:
            os.chown(SOCKET, int(os.environ["SUDO_UID"]), -1)
            server.listen(1)
            print(f"Waiting on {SOCKET}. FPGA checked on each request.", flush=True)
            while True:
                conn, _ = server.accept()
                with conn, contextlib.suppress(ConnectionError, TimeoutError):
                    conn.settimeout(10)
                    with conn.makefile("rb") as reader:
                        data = reader.readline(65537)
                        if data.endswith(b"\n") and len(data) <= 65536:
                            for raw in respond(device, data):
                                conn.sendall(raw)
        finally:
            os.unlink(SOCKET)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", action="store_true")
    if parser.parse_args().client:
        relay()
    else:
        serve()
