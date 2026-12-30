"""Start the dedicated KV260 after boot, or test a controlled service outage."""
import argparse
import getpass
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "kria"]
PRECHECK = """
set -eu
grep -aq xlnx,zynqmp-sk-kv260 /proc/device-tree/compatible
cd /home/ubuntu/kv260
if test -f /home/ubuntu/kv260-multi/.verified; then cd /home/ubuntu/kv260-multi; fi
test -r kria/worker.py
"""
START = """
test ! -e /run/kria-opencode.sock
test "$(cat /sys/class/fpga_manager/fpga0/state)" = operating
test -e /sys/bus/platform/devices/a0000000.tars_mini
systemd-run --unit=kria-demo --collect --property=KillSignal=SIGINT \
  --property=PrivateNetwork=yes --working-directory="$PWD" \
  --setenv=SUDO_UID=$(id -u ubuntu) /usr/bin/python3 -u -m kria.worker
for i in $(seq 1 50); do
    test -S /run/kria-opencode.sock && break
    sleep .2
done
systemctl is-active kria-demo
test -S /run/kria-opencode.sock
pid=$(systemctl show -p MainPID --value kria-demo)
systemctl show -p PrivateNetwork kria-demo
nsenter -t "$pid" -n ip -br link
test -z "$(nsenter -t "$pid" -n ip route)"
test -z "$(nsenter -t "$pid" -n ip -6 route show default)"
echo 'No IPv4 routes or default IPv6 route in worker.'
"""
STOP = """
systemctl is-active --quiet kria-demo
test -S /run/kria-opencode.sock
systemctl kill --signal=SIGINT kria-demo.service
for i in $(seq 1 50); do
    if ! systemctl is-active --quiet kria-demo && test ! -e /run/kria-opencode.sock; then
        echo 'Worker stopped. SSH connection still active.'
        exit 0
    fi
    sleep .2
done
exit 1
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["boot", "start", "test-stop", "activate"],
                        help="boot reprograms and verifies the FPGA. start requires a tested overlay.")
    args = parser.parse_args()
    subprocess.run(SSH + [PRECHECK + "hostname"], check=True)
    password = getpass.getpass("sudo en la Kria (entrada oculta): ")

    def admin(script):
        # SSH uses the PC key. Only sudo reads the password on stdin.
        command = "sudo -k -S -p '' bash -c " + shlex.quote(PRECHECK + script)
        subprocess.run(SSH + [command], input=(password + "\n").encode(), check=True)

    if args.action == "boot":
        admin("""
test ! -e /run/kria-opencode.sock
checks="$PWD/firmware/tars_kv260/SHA256SUMS"
(cd /lib/firmware/xilinx/tars_kv260 && sha256sum -c "$checks")
python3 -u -m kria.verify_board
""" + START)
    elif args.action == "activate":
        # Switch only from the original service. Keep the known good profile on failure.
        admin("""
test "$PWD" = /home/ubuntu/kv260
test "$(systemctl show -p WorkingDirectory --value kria-demo)" = "$PWD"
cd /home/ubuntu/kv260-multi
sha256sum --strict --quiet -c SHA256SUMS
checks="$PWD/firmware/tars_kv260/SHA256SUMS"
(cd /lib/firmware/xilinx/tars_kv260 && sha256sum -c "$checks")
""" + STOP)
        try:
            admin("""
cd /home/ubuntu/kv260-multi
python3 -u -m kria.verify_board --reuse-pl
""" + START + "\ntouch .verified\n")
        except BaseException:
            admin("cd /home/ubuntu/kv260\n" + START)
            raise
    elif args.action == "start":
        admin(START)
    else:
        admin(STOP)
        try:
            question = "Which country is Rome in?"
            print("OpenCode / qwen3-0.6b /", question, flush=True)
            result = subprocess.run([sys.executable, "-m", "kria.demo", "--ssh", "kria",
                                     "--ask", question], cwd=ROOT, timeout=60, capture_output=True)
            output = (result.stdout + result.stderr).decode("utf-8", "replace")
            print(output, "Exit code", result.returncode, flush=True)
            if not result.returncode or "Lost connection to Kria" not in output:
                raise RuntimeError("Review failed request. Expected an explicit transport error.")
        finally:
            admin(START)


if __name__ == "__main__":
    main()
