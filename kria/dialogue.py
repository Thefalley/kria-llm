"""Two independent, two-turn OpenCode sessions. Compare the follow-ups on the FPGA."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .probe import Observation
from .qwen_context import MODEL


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path)
    args = parser.parse_args()
    passed = True
    with args.log.open("x", encoding="utf-8") as log:
        for name in ("ALPHA", "BRAVO"):
            with TemporaryDirectory() as work:
                questions = [
                    f"The FPGA board is named {name}. Its clock is 50 MHz. What is the clock frequency?",
                    "What is the name of the board? Reply only with the name.",
                ]
                for i, question in enumerate(questions):
                    row = Observation("kria").run(MODEL, question, 28, session_dir=Path(work),
                                                  resume=bool(i))
                    ok = name in row["answer"].upper() if i else "50" in row["answer"]
                    print(json.dumps(dict(**row, session=name, turn=i + 1, match=ok)), file=log, flush=True)
                    print(name, i + 1, row["cycles"], row["prompt_tokens"], repr(row["answer"]), ok, flush=True)
                    passed &= ok
    if not passed:
        raise SystemExit("Some answers did not contain the expected value. Check the log.")


if __name__ == "__main__":
    main()
