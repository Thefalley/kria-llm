"""Exclusive FPGA applications on the demo KV260. Run from the PC with SSH."""
import argparse
import getpass
import shlex
import subprocess

from .control import SSH, START

COMMON = r"""
set -euo pipefail
grep -aq xlnx,zynqmp-sk-kv260 /proc/device-tree/compatible
exec 9>/run/kria-switch.lock
flock -n 9
t=/home/ubuntu/kv260-multi
b=/home/ubuntu/bitnet-kv260
test -f "$t/.verified"
test -r "$t/kria/worker.py"
test -r "$b/kria/bitnet_worker.py"
(cd /lib/firmware/xilinx/tars_kv260 && sha256sum --quiet -c "$t/firmware/tars_kv260/SHA256SUMS")
active=$(systemctl show -p WorkingDirectory --value kria-demo 2>/dev/null || :)
worker_sockets() {
    local pid
    pid=$(systemctl show -p MainPID --value kria-demo)
    test "$pid" -gt 1 || return 1
    # PrivateNetwork gives even UNIX sockets their own namespace in ss.
    nsenter -t "$pid" -n ss "$@"
}
stop_demo() {
    if systemctl is-active --quiet kria-demo; then
        case "$active" in "$b"|"$t") ;; *) echo "Unexpected worker $active"; exit 1 ;; esac
        if worker_sockets -xH state established | grep -F /run/kria-opencode.sock; then
            echo 'Finish the pending OpenCode request first.'
            exit 1
        fi
        systemctl stop kria-demo
    fi
    test ! -e /run/kria-opencode.sock
    ! pgrep -x bitnet_kria || exit 1
}
clear_hugepages() {
    awk '/HugePages_Total/ { n=$2 } /HugePages_Free/ { f=$2 } /HugePages_Rsvd/ { r=$2 }
         END {exit (n!=f || r!=0)}' /proc/meminfo
    echo 0 > /proc/sys/vm/nr_hugepages
    test "$(cat /proc/sys/vm/nr_hugepages)" = 0
}
"""

TARS = r"""
cd "$t"
stop_demo
if test -f /run/kria-owns-udmabuf; then
    if test -d /sys/module/u_dma_buf; then rmmod u_dma_buf; fi
    unlink /run/kria-owns-udmabuf
fi
clear_hugepages
unset TARS_BACKEND
bash run.sh qwen3 quick --per-token | tail -10
""" + START

BITNET = r"""
cd "$b"
if [ "$active" = "$b" ] && systemctl is-active --quiet kria-demo; then
    echo "BitNet already active"
    exit 0
fi
test ! -e /sys/module/u_dma_buf
sha256sum --strict -c build.sha256
sha256sum --strict --quiet -c worker.sha256
sha256sum --strict -c bitnet-weights.sha256
test "$(modinfo -F vermagic udmabuf/u-dma-buf.ko | cut -d' ' -f1)" = "$(uname -r)"
fw=/lib/firmware/xilinx/kv260-bitnet
if [ ! -e "$fw" ]; then
    install -d -m 755 "$fw"
    install -m 644 firmware/{kv260-bitnet.bit.bin,kv260-bitnet.dtbo,shell.json} "$fw/"
fi
for f in kv260-bitnet.bit.bin kv260-bitnet.dtbo shell.json; do cmp "firmware/$f" "$fw/$f"; done
stop_demo
clear_hugepages
# On this dedicated board the weight integrity scan fills most of CMA with
# clean SD page cache. Reclaim it once before asking for a 520 MiB region.
sync
echo 1 > /proc/sys/vm/drop_caches
echo 1 > /proc/sys/vm/compact_memory
grep Cma /proc/meminfo
insmod "$b/udmabuf/u-dma-buf.ko" udmabuf0=545259520 udmabuf1=8388608 udmabuf2=83886080 dma_mask_bit=32
touch /run/kria-owns-udmabuf
udevadm settle
for n in 0 1 2; do
    test -c /dev/udmabuf$n
    cat /sys/class/u-dma-buf/udmabuf$n/{phys_addr,size}
done
grep Cma /proc/meminfo
xmutil unloadapp || test -z "$(ls -A /sys/kernel/config/device-tree/overlays)"
xmutil loadapp kv260-bitnet
sleep 1
test -d /sys/kernel/config/device-tree/overlays/kv260-bitnet_image_1
export PYTHONPATH=$b:$t/pylib
python3 -c 'from kria.bitnet_worker import _check_pl; print("BitNet pl0_ref:", _check_pl())'
./doctor.sh --clock
mkdir -p results-local
if [ -f refdump/stages.bin ]; then
    ./bitnet_kria --dir "$b" --stage-check "$b/refdump/stages.bin" --head fabric \
        > results-local/stages.log 2>&1
    tail -6 results-local/stages.log
    grep -q 'stage check: every integer stage exact' results-local/stages.log
fi
python3 -u selftest/check_ids.py --dir "$b" --head fabric --out results-local/ids.json
systemd-run --unit=kria-demo --collect --property=KillMode=mixed --property=PrivateNetwork=yes \
    --working-directory="$b" --setenv=PYTHONPATH="$PYTHONPATH" --setenv=SUDO_UID=$(id -u ubuntu) \
    /usr/bin/python3 -u -m kria.bitnet_worker --dir "$b" --cache-dtype f32
for n in $(seq 1 240); do
    systemctl is-active --quiet kria-demo || break
    if worker_sockets -xlH | grep -F /run/kria-opencode.sock; then break; fi
    sleep .5
done
worker_sockets -xlH | grep -F /run/kria-opencode.sock
systemctl is-active kria-demo
pid=$(systemctl show -p MainPID --value kria-demo)
systemctl show -p PrivateNetwork kria-demo
test -z "$(nsenter -t "$pid" -n ip route)"
test -z "$(nsenter -t "$pid" -n ip -6 route show default)"
"""


def switch(mode, password):
    def run(script):
        subprocess.run(SSH + ["sudo -k -S -p '' bash -c " + shlex.quote(COMMON + script)],
                       input=(password + "\n").encode(), check=True)
    if mode == "tars":
        run(TARS)
        return
    try:
        run(BITNET)
    except subprocess.CalledProcessError:
        print("Error en el cambio a BitNet. Comprobando el servicio de openTARS.", flush=True)
        run('if [ "$active" = "$t" ] && systemctl is-active --quiet kria-demo; then exit 0; fi\n' + TARS)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["bitnet", "tars"])
    args = parser.parse_args()
    switch(args.mode, getpass.getpass("sudo en la Kria (entrada oculta): "))
    print("Abre una sesión nueva de Probar-Kria.cmd para actualizar /models.")


if __name__ == "__main__":
    main()
