"""Reproduce the live KV260 Verilog exercise and check its result on the PC."""
import argparse
import json
import os
import subprocess

from .check_ctr import check
from .demo import HOME
from .probe import Observation
from .tars_backend import EXPORTS

QUESTION = (
    "Write only Verilog code, no comments. Make a synchronous 8-bit counter "
    "that counts up by 1. Use this exact header: module ctr(input clk, input "
    "reset, output reg [7:0] q); Use a single always @(posedge clk) with if "
    "(reset) q <= 0; else ...; Close with endmodule."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5-0.8b", choices=[*EXPORTS, "bitnet-2b-4t"])
    args = parser.parse_args()
    precision = "b1.58" if args.model == "bitnet-2b-4t" else "INT8"
    print(f"OpenCode + Kria KV260 / {args.model} {precision}\n", QUESTION, sep="", flush=True)
    record = Observation("kria").run(args.model, QUESTION, 96)
    path = HOME / "counter.jsonl"
    with path.open("a", encoding="utf-8") as file:
        print(json.dumps(record), file=file)
    activity = (f"{sum(record['dma_s2mm']):,} transferencias DMA" if "dma_s2mm" in record
                else f"{record['cycles']:,} ciclos")
    print(f"\nFPGA   {activity}   {record['output_tokens']} tokens de salida")
    print(f"Registro   {path}")
    if record["limit_reached"]:
        raise SystemExit("Se alcanzó el límite de salida. Revisa el código.")
    os.environ["UV_OFFLINE"] = "1"
    print("Comprobación formal con Yosys en este PC", flush=True)
    try:
        check(record["answer"])
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"No se pudo validar el contador. {exc}") from exc
    print("PASS   Reset síncrono a cero e incremento de 8 bits, incluido 255 → 0.")


if __name__ == "__main__":
    main()
