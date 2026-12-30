"""Reproduce the BitNet chat and short performance test on the dedicated KV260."""
import argparse
import json
from pathlib import Path
from statistics import median

from .bench_fpga import PROMPT
from .bitnet_worker import MODEL
from .demo_counter import QUESTION
from .probe import Observation
from .worker import Remote, available


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if available(Remote("kria")) != [MODEL]:
        raise SystemExit("Use Activar-BitNet.cmd first.")
    prompts = [("city", "What is the capital of Spain? Reply with the city name only.", 20),
               ("python", "Write only the Python code for a function add(a, b) that returns their sum.", 52),
               ("verilog", QUESTION, 96)] + [("count", PROMPT, 65)] * 3
    with args.out.open("x", encoding="utf-8") as file:
        rates = []
        for task, prompt, limit in prompts:
            data = Observation("kria").run(MODEL, prompt, limit)
            print(json.dumps(dict(trial=task, **data)), file=file, flush=True)
            print(task, data["prompt_tokens"], data["output_tokens"], data["dma_s2mm"],
                  data["decode_tps"], "tokens/s", flush=True)
            if task == "count":
                rates.append(data["decode_steps"] / data["decode_s"])
        print("Median generation rate (runtime convention)", round(median(rates), 2))


if __name__ == "__main__":
    main()
