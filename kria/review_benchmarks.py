"""Cross-check each CSV row against the original JSONL run and its board activity."""
import csv
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from statistics import median

from .probe import check_activity

DATA = Path(__file__).parent / "evidence"
FILES = ("benchmark-fpga.jsonl", "multi.jsonl", "bitnet-opencode.jsonl")
FIELDS = {
    "tokens_entrada": "prompt_tokens", "tokens_salida": "output_tokens",
    "prefill_s": "prefill_s", "decode_s": "decode_s", "peticion_s": "request_s",
    "primer_texto_s": "first_text_s", "media_modulo_W": "som_mean_w",
    "muestras": "som_samples", "ciclos_PL": "cycles"
}


def round2(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def review(folder=DATA):
    records = {}
    groups = defaultdict(list)
    for name in FILES:
        for index, line in enumerate((folder / name).read_bytes().splitlines(), 1):
            row = json.loads(line)
            if (row.get("trial", "").startswith("speed-") or row.get("trial") == "count"
                    or (name == FILES[0] and row["output_limit"] == 65)):
                records[name, index] = row
    if len(records) != 25 or len({r["prompt"] for r in records.values()}) != 1:
        raise ValueError("Check the 25 counting requests")
    with (folder / "Mediciones-Kria.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter=";"):
            key = row["registro"], int(row["linea"])
            r = records.pop(key)
            check_activity(r["model"], r)
            if r["model"] != row["perfil"] or r["output_limit"] != 65:
                raise ValueError(f"{key} profile or cap mismatch")
            for column, field in FIELDS.items():
                actual = float(row[column].replace(",", ".")) if row[column] else None
                if actual != r.get(field):
                    raise ValueError(f"{key} mismatch in {column}")
            if int(row["transferencias_DMA"] or 0) != sum(r.get("dma_s2mm", [])):
                raise ValueError(f"{key} DMA mismatch")
            rate = r["decode_steps"] / r["decode_s"]
            if round2(rate) != Decimal(row["decode_tok_s"].replace(",", ".")):
                raise ValueError(f"{key} decode rate mismatch")
            energy = r["request_s"] * r["som_mean_w"]
            if abs(energy - float(row["energia_estimada_modulo_J"].replace(",", "."))) > 1e-6:
                raise ValueError(f"{key} energy mismatch")
            groups[r["model"]].append((rate, r["first_text_s"], r["som_mean_w"]))
    if records or len(groups) != 7:
        raise ValueError("Missing benchmark rows")
    return dict(groups)


if __name__ == "__main__":
    print(f"{'Profile':22} {'Runs':>4} {'tok/s':>7} {'first s':>7} {'K26 W':>7}")
    for profile, rows in review().items():
        values = (round2(median(col)) for col in zip(*rows))
        print(f"{profile:22} {len(rows):4d}", *(f"{value:7}" for value in values))
