"""Verify the stored Verilog examples with the offline, restricted Yosys harness."""
import hashlib
import json
import os
from pathlib import Path
import re
from .check_ctr import check
from .demo_counter import QUESTION
from .probe import check_activity

ROOT = Path(__file__).parent / "evidence"
LABELS = {"gemma-3-1b-it": "Gemma 3 1B IT", "qwen3.5-0.8b": "Qwen3.5 0.8B",
          "gemma-3-270m-it": "Gemma 3 270M IT", "qwen3-0.6b-code": "Qwen3 Code",
          "bitnet-2b-4t": "BitNet 2B"}


def main():
    os.environ["UV_OFFLINE"] = "1"
    rows = {}
    for file in ("counter-repeat.jsonl", "multi.jsonl", "bitnet-opencode.jsonl"):
        for no, raw in enumerate((ROOT / file).read_bytes().splitlines(), 1):
            row = json.loads(raw)
            if row["prompt"] == QUESTION:
                check_activity(row["model"], row)
                rows[row["model"]] = (row, file, no)
    results = []
    for model, name in LABELS.items():
        if model not in rows:
            continue
        row, file, no = rows[model]
        answer = row["answer"]
        ok, reason = False, ""
        try:
            if row["limit_reached"]:
                raise ValueError("output limit reached")
            check(answer)
            ok = True
        except ValueError as exc:
            reason = str(exc)
        print(name, "PASS" if ok else "NOT VERIFIED", reason)
        visible = re.sub(r"^```(?:verilog|systemverilog|v)?\s*\n|\n```\s*$", "", answer.strip(), flags=re.I)
        results.append(dict(model=model, name=name, ok=ok, reason=reason,
            code=visible, output=row["output_tokens"], file=file, row=no,
            **{k: row[k] for k in ("cycles", "dma_s2mm") if k in row},
            answer_sha256=hashlib.sha256(answer.encode("utf-8")).hexdigest()))
    (ROOT / "verilog.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
