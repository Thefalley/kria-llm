"""Recheck the recorded BitNet hardware evidence, offline and without weights."""
import hashlib
import json
from pathlib import Path
import re
from statistics import median
from .probe import check_activity

FILES = Path(__file__).parent / "evidence"


def review():
    ref = json.loads((FILES / "bitnet-reference.json").read_bytes())
    digest = hashlib.sha256(json.dumps(ref, sort_keys=True).encode()).hexdigest()
    if digest != "46442310838e53e30b422e9ccf7d1120d2814d8d299736a61d4a979a8c0dd77f":
        raise ValueError("Check IDs against MerlijnW70/bitnet-kv260 a1dcfed selftest/expected_ids.json")
    expected = {r["id"]: r for r in ref}
    ids = json.loads((FILES / "bitnet-ids.json").read_bytes())
    if ids["head"] != "fabric" or len(ids["runs"]) != 6:
        raise ValueError("Expected six hardware runs")
    for r in ids["runs"]:
        case = expected.pop(r["id"])
        if any(case[k] != r[k] for k in ("prompt_ids", "gen_ids")):
            raise ValueError("ID mismatch " + r["id"])
        if not re.search(r" dma_s2mm=[1-9]\d*(?:,[1-9]\d*){3}$", r["stats"]):
            raise ValueError("Missing BitNet transfers")
    stages = (FILES / "bitnet-stages.log").read_text(encoding="utf-8")
    positions = re.split(r"^position \d+ \(token \d+\):\n", stages, flags=re.M)
    if (len(positions) != 9 or "8 positions, 30 of 30 layers" not in positions[0]
            or "stage check: every integer stage exact, every float stage above its cosine floor" not in stages):
        raise ValueError("Missing stage check")
    for text in positions[1:]:
        if (len(re.findall(r"int\d+\s+differ\s+0 exact$", text, re.M)) != 13
                or not re.search(r"top-1\s+argmax (\d+), reference \1  same", text)):
            raise ValueError("Integer stage or top-1 mismatch")
    requests = [json.loads(r) for r in (FILES / "bitnet-opencode.jsonl").read_bytes().splitlines()]
    for r in requests:
        check_activity("bitnet-2b-4t", r)
    warm = [r for r in requests if r["trial"] == "count"]
    if len(warm) != 3 or any((r["prompt_tokens"], r["output_tokens"], r["decode_steps"]) !=
                             (35, 65, 65) for r in warm):
        raise ValueError("Wrong count workload")
    return dict(ids=sum(len(r["gen_ids"]) for r in ref),
                speed=round(median(r["decode_steps"]/r["decode_s"] for r in warm), 2),
                dma=median(sum(r["dma_s2mm"]) for r in warm))


if __name__ == "__main__":
    print(review())
