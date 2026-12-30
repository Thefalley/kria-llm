"""Exercise the additional FPGA profiles through OpenCode, with hardware evidence.

Use a Python environment with tokenizers for the boundary test. An interrupted
run can resume from the same JSONL. The file records all text sent to the board.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .api import SYSTEM
from .bench_fpga import measure
from .demo_counter import QUESTION
from .probe import Observation
from .qwen_context import OUT, MODEL
from .worker import Remote, available

PROFILES = (MODEL, "gemma-3-270m-it", "gemma-3-1b-it", "qwen3-0.6b-code")
SHORT = "What is the capital of Spain? Reply with the city name only."


def context_prompt(n):
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(OUT / "tokenizer.json"))
    m = json.loads((OUT / "manifest.json").read_bytes())
    start = "The project codename is ORANGE.\nHere is a test document:\n"
    body = ("Every FPGA has programmable logic and memory. "
            "Our board uses a local Ethernet connection. ") * 80
    end = "\nEnd of document.\nWhat is the project codename given at the beginning? Reply with the codename only."
    def count(s):
        return len(tok.encode(m["chat_prefix"] + SYSTEM + "\n" + s + m["chat_suffix"],
                              add_special_tokens=False).ids)
    ids = tok.encode(body, add_special_tokens=False).ids
    limit = n - count(start + end)
    for i in range(limit - 8, limit + 9):
        for tail in ("", " OK.", " Test complete."):
            query = start + tok.decode(ids[:i]) + tail + end
            if count(query) == n:
                return query
    raise ValueError(f"Unable to build {n}-token input")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--model", choices=PROFILES)
    parser.add_argument("--runs", default=3, type=int, choices=range(1, 6))
    args = parser.parse_args()
    models = [args.model] if args.model else PROFILES
    installed = available(Remote("kria"))
    if not set(models).issubset(installed):
        raise SystemExit(f"Unexpected catalog: {installed}")
    done = set()
    if args.log.exists():
        for raw in args.log.read_bytes().splitlines():
            row = json.loads(raw)
            done.add((row["model"], row["trial"]))
    with args.log.open("a", encoding="utf-8") as log:
        def save(tag, get):
            if (model, tag) in done:
                return
            print(model, tag, flush=True)
            result = get()
            print(json.dumps(dict(trial=tag, **result)), file=log, flush=True)
            print(result["prompt_tokens"], result["output_tokens"], result["decode_tps"],
                  result["cycles"], repr(result["answer"][:75]), flush=True)
        for model in models:
            def ask(text, limit):
                return Observation("kria").run(model, text, limit)
            save("city", lambda: ask(SHORT, 20))
            for i in range(args.runs):
                save(f"speed-{i + 1}", lambda: measure("kria", model, 65, require_length=False))
            if model == MODEL:
                save("context", lambda: ask(context_prompt(1008), 16))
                if (model, "recall") not in done:
                    with TemporaryDirectory() as tmp:
                        def turn(question, resume=False):
                            return Observation("kria").run(model, question, 28,
                                session_dir=Path(tmp), resume=resume)
                        first = turn("Remember the word TURQUOISE. Just answer OK.")
                        if (model, "remember") not in done:
                            save("remember", lambda: first)
                        save("recall", lambda: turn("Which word did I ask you to remember? One word.", True))
            else:
                save("counter", lambda: ask(QUESTION, 96))
            if model == "qwen3-0.6b-code":
                save("python", lambda: ask("Write a Python function add(a, b) that returns their sum. Code only.", 60))


if __name__ == "__main__":
    main()
