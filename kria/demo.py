"""Start a private OpenCode process and its localhost-only Kria endpoint."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading

from .api import API, MODELS, PROFILE
from .tars_backend import TarsBackend
from .worker import available, line, receive


class Tunnel:
    """Local end of an SSH -L 127.0.0.1:PORT:/run/kria-opencode.sock session."""
    def __init__(self, port):
        if not 1 <= port <= 65535:
            raise ValueError("Invalid SSH tunnel port")
        self.port = port

    def generate(self, model, prompt, max_tokens):
        yield from self.exchange(line(model=model, prompt=prompt, limit=max_tokens))

    def exchange(self, request):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as conn:
            conn.settimeout(180)
            conn.sendall(request)
            with conn.makefile("rb") as reader:
                yield from receive(reader)

BASE = Path(__file__).resolve().parents[2]
HOME = BASE / "opencode-kv260"
EXE = HOME / "node_modules/opencode-ai/bin" / ("opencode.exe" if os.name == "nt" else "opencode")


def launch(args, key, *, golden=False, output=96, port=None, prompt=None, models=None, session_dir=None):
    """Keep the user's OpenCode profile, credentials and chat history separate."""
    if not EXE.is_file():
        raise SystemExit("Install opencode-ai@1.19.6 under ../opencode-kv260 first.")
    folder = session_dir or HOME / ("reference" if golden else "console")
    folder.mkdir(exist_ok=True)
    config = json.loads(json.dumps(PROFILE))
    if models is not None:
        if not models:
            raise RuntimeError("No installed models.")
        provider = config["provider"]["kria"]
        provider["models"] = {name: provider["models"][name] for name in models}
        config["model"] = "kria/" + next(iter(models))
    if port is not None:
        config["provider"]["kria"]["options"]["baseURL"] = f"http://127.0.0.1:{port}/v1"
    for model in config["provider"]["kria"]["models"].values():
        model["limit"]["output"] = output
        if golden:
            model["name"] = "PC reference | " + model["name"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPENCODE_")}
    for kind in ("CACHE", "CONFIG", "STATE", "DATA"):
        env[f"XDG_{kind}_HOME"] = str(folder / kind.lower())
    env.update(OPENCODE_CONFIG_CONTENT=json.dumps(config), KRIA_API_KEY=key, OPENCODE_DISABLE_MODELS_FETCH="true",
               OPENCODE_DISABLE_AUTOUPDATE="true", OPENCODE_DISABLE_DEFAULT_PLUGINS="true",
               OPENCODE_DISABLE_CLAUDE_CODE="true", OPENCODE_DISABLE_PROJECT_CONFIG="true",
               NO_PROXY="127.0.0.1,localhost", HTTPS_PROXY="http://127.0.0.1:1",
               HTTP_PROXY="http://127.0.0.1:1")
    # OpenCode run quotes arguments containing spaces. Pipe the actual prompt
    # so the CLI and the interactive editor send identical text to the model.
    data = prompt.encode("utf-8") if prompt is not None else None
    return subprocess.run([str(EXE), "--pure", *args], input=data, cwd=folder, env=env).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--ssh", help="Board SSH alias or user@host with key authentication")
    source.add_argument("--tunnel", type=int, help="Local port of an active SSH tunnel to the board socket")
    source.add_argument("--golden", action="store_true", help="Explicit slow PC reference, no FPGA")
    parser.add_argument("--serial", help="Dedicated UART for the bare-metal K1 firmware")
    parser.add_argument("--models", action="store_true", help="List configured models and exit")
    parser.add_argument("--ask", help="Run a single prompt instead of the interactive interface")
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--output", type=int, default=96, choices=range(1, 97), metavar="1..96")
    args = parser.parse_args()
    key = secrets.token_hex(24)
    if not (args.ssh or args.serial or args.golden or args.tunnel):
        if args.models:
            return launch(["models"], key)
        if args.ask:
            parser.error("Choose --ssh, --tunnel, --serial or --golden before sending a prompt.")
        print("CATALOG ONLY | /models | no hardware connected", flush=True)
    if args.golden and args.serial:
        parser.error("Keep hardware and PC reference sessions separate.")
    backends = {}
    if args.ssh or args.tunnel:
        from .worker import Remote
        client = Remote(args.ssh) if args.ssh else Tunnel(args.tunnel)
        backends.update(dict.fromkeys(available(client), client))
    if args.golden:
        print("PC REFERENCE ONLY | openTARS Golden | no FPGA", flush=True)
        client = TarsBackend(BASE / "openTARS/deploy/kv260", golden=True)
        backends.update(dict.fromkeys(client.models(), client))
        if not backends:
            parser.error("No PC reference exports available.")
    if args.serial:
        from .llama_uart import LlamaUART
        backends["llama2-7b"] = LlamaUART(args.serial)
    if args.models:
        return launch(["models"], key, models=backends, golden=args.golden)
    model = args.model or next(iter(backends), "qwen3-0.6b")
    if backends and model not in backends:
        parser.error(f"{model} has no configured connection")
    argv = ["-m", "kria/" + model]
    if args.ask:
        argv = ["run", *argv]
    with API(backends, key, port=0) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            return launch(argv, key, golden=args.golden, output=args.output, port=server.server_port,
                          prompt=args.ask, models=backends or None)
        finally:
            server.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
