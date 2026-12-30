"""Build a pinned KV260 BitNet checkout as ubuntu. No boot changes or driver install."""
import hashlib
import os
from pathlib import Path
import platform
import subprocess


ROOT = Path("/home/ubuntu/bitnet-kv260")
FIRMWARE = "edbe237fe3d84ff46a9d7bbb257e3d6df545ffc6f2cb5f0c7f1e97e5a69b9f88"


def instrument(src):
    """Count complete DMA transfers back from each engine, after checking DONE and IDLE."""
    for anchor, replacement in (
        ("static double CHUNK_WORK_MS;", "static unsigned s2mm_done[E];\nstatic double CHUNK_WORK_MS;"),
        ("while (getline(&line, &cap, stdin) > 0) {",
         "while (getline(&line, &cap, stdin) > 0) {\n            memset(s2mm_done, 0, sizeof s2mm_done);"),
        ("if (STATUS_DONE(s) == neurons && (s & STATUS_IDLE)) return 0;",
         "if (STATUS_DONE(s) == neurons && (s & STATUS_IDLE)) { s2mm_done[i]++; return 0; }"),
        (r"generated %d %.1f ms (%.2f tok/s)\n",
         r"generated %d %.1f ms (%.2f tok/s) dma_s2mm=%u,%u,%u,%u\n"),
        ("made, t_gen, made > 0 ? made / (t_gen / 1e3) : 0.0);",
         "made, t_gen, made > 0 ? made / (t_gen / 1e3) : 0.0,\n"
         "                   s2mm_done[0], s2mm_done[1], s2mm_done[2], s2mm_done[3]);"),
    ):
        if src.count(anchor) != 1:
            raise RuntimeError(f"Unexpected BitNet runtime source at {anchor}")
        src = src.replace(anchor, replacement)
    return src


def main():
    if platform.machine() != "aarch64" or os.geteuid() == 0:
        raise SystemExit("Compile as ubuntu on the KV260.")
    os.chdir(ROOT)
    if hashlib.sha256(Path("firmware/kv260-bitnet.bit.bin").read_bytes()).hexdigest() != FIRMWARE:
        raise SystemExit("Unknown bitstream.")
    src = Path("runtime/bitnet_kria.c")
    Path("instrumented.c").write_text(instrument(src.read_text()))
    subprocess.run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c11", "-march=armv8-a+crc",
                    "-ffp-contract=off", "-Iruntime", "-o", "bitnet_kria", "instrumented.c",
                    "-lm", "-lpthread"], check=True)
    subprocess.run(["make", "-j2"], cwd="udmabuf", check=True, env=dict(os.environ, PWD=str(ROOT / "udmabuf")))
    # Normalize the helper's shebang on archives created with core.autocrlf.
    doctor = Path("doctor.sh")
    doctor.write_text(doctor.read_text())
    overlay = Path("firmware/kv260-bitnet.dtso")
    backup = overlay.with_suffix(".upstream")
    original = (backup if backup.is_file() else overlay).read_text()
    if original.count("assigned-clock-rates = <200000000>") != 1:
        raise RuntimeError("Unexpected original clock declaration. Use a fresh checkout.")
    if not backup.is_file():
        backup.write_text(original)
    overlay.write_text(original.replace("<200000000>", "<187500000>"))
    subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", "kv260-bitnet.dtbo",
                    "kv260-bitnet.dtso"], cwd="firmware", check=True)
    with open("build.sha256", "wb") as out:
        subprocess.run(["sha256sum", "firmware/kv260-bitnet.bit.bin", "firmware/kv260-bitnet.dtbo",
                        "firmware/shell.json", "udmabuf/u-dma-buf.ko", "bitnet_kria"], stdout=out, check=True)


if __name__ == "__main__":
    main()
