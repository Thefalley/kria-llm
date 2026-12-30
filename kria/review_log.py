"""Read a dual-Qwen verify_board log on the PC. No access to the board."""
import argparse
import re
from pathlib import Path


FIRMWARE_SHA256 = "82915d78669f33bb2a9deb63f53f0d333c1309a707c2882a2b0ad886351985ed"


def review(text, firmware_sha256=None):
    """Check the format and coverage of the pinned openTARS v4.0 firmware."""
    parts = re.split(r"^bash run\.sh (qwen3(?:\.5)? selftest(?: --per-token)?)$", text, flags=re.M)
    modes = [name + " selftest" + suffix for name in ("qwen3", "qwen3.5")
             for suffix in ("", " --per-token")]
    if parts[1::2] != modes or "Verified 2 model(s), two hardware runs each." not in parts[-1]:
        raise ValueError("Se necesita el registro completo del paquete de dos modelos.")
    version_seen = None
    for mode, block in zip(modes, parts[2::2]):
        def require(condition, reason):
            if not condition:
                raise ValueError(f"{mode} / {reason}")

        model = "Qwen3.5-0.8B" if mode.startswith("qwen3.5") else "Qwen3-0.6B"
        lines = [s.strip() for s in block.splitlines()]
        versions = re.findall(r"^TARS-mini: .*'version': (\d+)\b", block, re.M)
        require("bitstream loaded" in lines and len(versions) == 1, "sin versión de TARS")
        version = int(versions[0])
        # openTARS docs/vlx_decide_2b/TODO.md records 0x30500 on the published
        # v4.0 binary, despite 0x40000 in the RTL. Verify the installed bytes.
        if version == 0x30500:
            require(firmware_sha256 == FIRMWARE_SHA256, "0x30500 requiere el SHA-256 del firmware instalado")
        else:
            require(version == 0x40000, "versión de firmware desconocida")
        require(version_seen in (None, version), "la versión cambió durante la prueba")
        version_seen = version
        require(f"2. {model} (logits vs the golden model, bit for bit)" in lines, "modelo inesperado")
        require(lines.count("ALL PASS") == 1 and lines.count("PASS") == 2 and
                not re.search(r"\b(?:MISMATCH|BAD|FAIL|FAILED)\b", block), "error de autotest")
        cases = re.findall(r"^ *case(\d+) +status ok .*memory ok +\d+ cycles *$", block, re.M)
        require(cases == [str(i) for i in range(24)], "faltan casos de memoria o estado")
        for name, length, prompt in (("plain", 12, 5), ("chat", 31, 20)):
            checks = [line for line in lines if line.startswith(name + " ") and "bit-exact" in line]
            start = 0
            if not mode.endswith("--per-token"):
                require(checks and checks[0].startswith(f"{name} prompt ({prompt} tokens, chunked prefill):"),
                        f"prefill incompleto en {name}")
                checks = checks[1:]
                start = prompt
            positions = [f"{name} pos {i:3d}: token " for i in range(start, length)]
            require(len(checks) == len(positions) and all(line.startswith(prefix)
                    for line, prefix in zip(checks, positions)), f"posiciones incompletas en {name}")
            summaries = [i for i, line in enumerate(lines) if line.startswith(f"{name}: {length} positions ")]
            require(len(summaries) == 1 and summaries[0] + 1 < len(lines), f"sin resumen de {name}")
            counters = lines[summaries[0] + 1]
            require(counters.startswith("last step: ") and all(
                re.search(rf"\b{k} +[1-9]\d*(?:,|$)", counters) for k in ("cycles", "rd_beats", "wr_beats")
            ), f"sin actividad del acelerador en {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--firmware-sha256", help="SHA-256 read back from the board's installed .bit.bin")
    args = parser.parse_args()
    try:
        review(args.log.read_text(encoding="utf-8"), args.firmware_sha256)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"REVISAR / {exc}\n")
    print("Registro completo. Dos Qwen, cuatro autotests, 126 comparaciones y ocho lecturas de contadores.")
