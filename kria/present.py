"""Launch the local conference deck in Edge and reuse the Kria monitor."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8276/"
HTTP = build_opener(ProxyHandler({}))


def ready():
    try:
        with HTTP.open(URL, timeout=1.5) as r:
            return b"FPGA Conference" in r.read(4096)
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", action="store_true")
    parser.add_argument("--monitor", action="store_true")
    parser.add_argument("--serve-only", action="store_true")
    args = parser.parse_args()
    if not ready():
        proc = subprocess.Popen([sys.executable, "-m", "kria.monitor"], cwd=ROOT,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(35):
            if proc.poll() is not None:
                raise SystemExit("No se pudo iniciar el monitor. Comprueba el puerto local 8276.")
            if ready():
                break
            time.sleep(.15)
        else:
            raise SystemExit("El servidor local no responde.")
    target = URL + ("?breve" if args.brief else "?tecnica") + ("#monitor" if args.monitor else "#portada")
    print(target)
    if not args.serve_only:
        for directory in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            exe = Path(os.environ.get(directory, "")) / "Microsoft/Edge/Application/msedge.exe"
            if exe.is_file():
                subprocess.Popen([str(exe), target])
                return
        raise SystemExit("Abre el enlace local en Edge.")


if __name__ == "__main__":
    main()
