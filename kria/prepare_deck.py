"""Refresh the static part of the local conference deck from checked measurements."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import re
from statistics import median
from .probe import check_activity
from .review_bitnet import review as review_bitnet

HERE = Path(__file__).parent
FILES = HERE / "evidence"
VERSION = "1.4"
ADDED = {"gemma-3-270m-it": "Gemma 3 270M IT", "gemma-3-1b-it": "Gemma 3 1B IT",
         "qwen3-0.6b-code": "Qwen3 0.6B Code", "qwen3-0.6b-1k": "Qwen3 0.6B · 1K"}


def additions():
    path = FILES / "multi.jsonl"
    from .review_multi import review
    counts = review(FILES / "hardware-20261230T155211Z.log")
    rows = [json.loads(row) for row in path.read_bytes().splitlines()] if path.is_file() else []
    code, = [r for r in rows if r["trial"] == "python" and r["model"] == "qwen3-0.6b-code"]
    if code["cycles"] != 182798332 or code["backend"] != "fpga":
        raise ValueError("Check the recorded Python example")
    result = dict(pythonExample=dict(prompt=code["prompt"], answer=code["answer"]), extended=[], verified=[m for m in ADDED if counts.get(m)], comparisons=sum(counts.values()))
    for model, label in ADDED.items():
        observed = [r for r in rows if r["model"] == model]
        if not observed:
            continue
        if not counts.get(model) or not all(r["backend"] == "fpga" and r["cycles"] > 0
                and r["answer"].strip() for r in observed):
            raise ValueError(f"Unverified evidence for {model}")
        speeds = [r for r in observed if r["trial"].startswith("speed-")]
        if len(speeds) == 3:
            if (len({(r["prompt"], r["prompt_tokens"], r["answer"], r["output_tokens"]) for r in speeds}) != 1
                    or any(r["output_limit"] != 65 or r["core_hz"] != 93750000
                           or not 0 < r["pl_busy_pct"] <= 100 or r["decode_steps"] <= 0
                           or r["decode_steps"] != r["output_tokens"] - int(r["limit_reached"])
                           for r in speeds)):
                raise ValueError(f"Inconsistent repetitions for {model}")
            result["extended"].append(dict(name=label, speed=median(
                r["decode_steps"]/r["decode_s"] for r in speeds), watts=median(
                r["som_mean_w"] for r in speeds), first=median(r["first_text_s"] for r in speeds),
                tokens=speeds[0]["prompt_tokens"], output=speeds[0]["output_tokens"],
                cycles=median(r["cycles"] for r in speeds)))
        for r in observed:
            if r["trial"] == "context" and r["prompt_tokens"] > 256:
                result["boundary"] = dict(tokens=r["prompt_tokens"], prefill=r["prefill_s"],
                                           passed="ORANGE" in r["answer"].upper())
    return result


def build():
    info = json.loads((FILES / "xsa.json").read_bytes())
    if not info["payload_byteswapped32_matches_firmware"] or info["firmware_sha256"] not in (
            FILES / "board.txt").read_text(encoding="utf-8"):
        raise ValueError("Check board and XSA identity")
    rows = [json.loads(row) for row in (FILES / "benchmark-fpga.jsonl").read_bytes().splitlines()]
    result = {"resources": info["resources"], "models": []}
    for model, tag, name in (("qwen3-0.6b", "qwen3", "Qwen3 0.6B"),
                             ("qwen3.5-0.8b", "qwen35", "Qwen3.5 0.8B")):
        data = [r for r in rows if r["model"] == model and r["output_limit"] == 65]
        if len(data) != 5 or any(r["backend"] != "fpga" or r["core_hz"] != 93750000
                                or r["decode_steps"] != 64 or r["output_tokens"] != 65
                                or not 0 < r["pl_busy_pct"] <= 100 for r in data):
            raise ValueError("Expected five comparable FPGA measurements")
        summary = {k: median(r[k] for r in data) for k in (
            "first_text_s", "decode_tps", "prompt_tokens", "prefill_tps", "request_s", "engine_s",
            "som_mean_w", "pl_s", "pl_busy_pct", "cycles")}
        cpu, = json.loads((FILES / f"arm-{tag}.json").read_bytes())
        if (cpu["backends"] != "CPU" or cpu["n_threads"] != 4 or cpu["n_gpu_layers"] != 0
                or cpu["n_depth"] != summary["prompt_tokens"] or cpu["n_gen"] != 64):
            raise ValueError("Check ARM benchmark flags")
        arm = median(cpu["samples_ts"])
        speed = median(r["decode_steps"] / r["decode_s"] for r in data)
        summary.update(name=name, arm=arm, arm_runs=len(cpu["samples_ts"]),
                       decode_tps=speed, ratio=speed / arm)
        result["models"].append(summary)
    result.update(additions())
    result["bitnet"] = review_bitnet()
    result["counters"] = json.loads((FILES / "verilog.json").read_bytes())
    for example in result["counters"]:
        request = json.loads((FILES / example["file"]).read_bytes().splitlines()[example["row"]-1])
        check_activity(example["model"], request)
        if (request.get("cycles") != example.get("cycles")
                or request.get("dma_s2mm") != example.get("dma_s2mm")
                or hashlib.sha256(request["answer"].encode()).hexdigest() != example["answer_sha256"]
                or example["code"] not in request["answer"]):
            raise ValueError("Check Verilog example against hardware evidence")
    return result


def snapshot(folder, target):
    def text(name):
        return (folder / name).read_text(encoding="utf-8")

    def inline(name, mime):
        return f"data:{mime};base64," + base64.b64encode((folder / name).read_bytes()).decode()

    html = text("index.html")
    for css in ("screen.css", "live.css"):
        html = html.replace(f'<link rel="stylesheet" href="{css}">', "<style>" + text(css) + "</style>")
    html = html.replace("url(public.woff2)", "url(" + inline("public.woff2", "font/woff2") + ")")
    html = html.replace('src="kria-architecture.svg"', 'src="' + inline("kria-architecture.svg", "image/svg+xml") + '"')
    html = html.replace('poster="opencode.jpg"', 'poster="' + inline("opencode.jpg", "image/jpeg") + '"')
    html = html.replace('data-movie="opencode.mp4"', 'src="' + inline("opencode.mp4", "video/mp4") + '"')
    html = html.replace("Actividad de la Kria en directo", "Actividad registrada en la Kria")
    html = html.replace("Ver el monitor (M)", "Ver la captura (M)")
    version = re.search(r"-v([0-9.]+)$", target.stem)
    label = version[1] if version else VERSION
    html = html.replace("FPGA Conference</span>", f"FPGA Conference, versión {label}</span>")
    capture_file = FILES / "monitor-profiles.json"
    if not capture_file.exists():
        capture_file = FILES / "monitor-capture.json"
    capture = json.loads(capture_file.read_bytes())
    for js in ("data.js", "live.js", "deck.js"):
        source = text(js)
        if js == "data.js":
            source += "window.recording = " + json.dumps(capture) + ";"
        html = html.replace(f'<script src="{js}"></script>', "<script>" + source + "</script>")
    html += "\n<!-- Public Sans\n" + text("OFL.txt") + "\n-->\n"
    with target.open("x", encoding="utf-8") as file:
        file.write(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="New portable HTML file with the recorded monitor")
    args = parser.parse_args()
    folder = HERE / "conferencia"
    (folder / "data.js").write_text("const report = " + json.dumps(build(), indent=2).replace("<", r"\u003c") + ";\n", encoding="utf-8")
    if args.snapshot:
        snapshot(folder, args.snapshot)
