"""Verify reviewed ctr answers, e.g. python kria/check_ctr.py 4 7.

Only accepts the small, single-register Verilog subset used for this demo.
No completion or repair of generated code. Row numbers start at one.
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

LOG = Path(__file__).parent / "evidence" / "measurements.jsonl"
YOSYS = "yowasp-yosys==0.72.0.0.post1310"
HARNESS = """
module verify(input clk, reset, output [7:0] q, output reg [7:0] expected,
              output ok);
    ctr dut(.clk(clk), .reset(reset), .q(q));
    always @(posedge clk) expected <= reset ? 8'd0 : q + 8'd1;
    assign ok = q == expected;
endmodule
"""
# Two steps, arbitrary initial registers. Prove the transition for every
# possible input state (including q=255) and both reset values at the edge.
SCRIPT = """
read_verilog counter.v
hierarchy -check -top verify
proc
flatten
opt_clean
check -assert
sat -seq 2 -set-def-inputs -set-init-def -prove-skip 1 -prove ok 1 -show q,reset,expected -verify
"""


def extract(answer):
    source = answer.strip()
    fence = re.fullmatch(r"```(?:verilog|v|systemverilog)?\s*\n(.*?)\n```", source, re.I | re.S)
    if fence:
        source = fence.group(1)
    if len(source) > 2048 or not re.search(r"\bendmodule\s*$", source):
        raise ValueError("incomplete or unsupported module")
    # Strip ordinary line comments. No preprocessor, system tasks, attributes,
    # external files, loops, generated instances or names outside the exercise.
    source = re.sub(r"//[^\n]*", "", source)
    allowed = set("module ctr input clk reset output reg q always posedge if else begin end endmodule wire".split())
    clean = re.sub(r"\b(?:[1-9]|[12]\d|3[0-2])'[bdh][0-9a-fA-F]+\b", "0", source)
    if not re.fullmatch(r"[a-zA-Z0-9\s,;()@\[\]:?+=<!-]+", clean):
        raise ValueError("unsupported Verilog character or directive")
    if set(re.findall(r"[a-zA-Z]+", clean)) - allowed:
        raise ValueError("unsupported identifier")
    header = (r"module\s+ctr\s*\(\s*input\s+(?:wire\s+)?clk\s*,\s*"
              r"(?:input\s+(?:wire\s+)?)?reset\s*,\s*output\s+reg\s*"
              r"\[\s*7\s*:\s*0\s*\]\s*q\s*\)\s*;")
    match = re.match(header, source)
    if not match or len(re.findall(r"\bmodule\b", source)) != 1:
        raise ValueError("expected module ctr(input clk, reset, output reg [7:0] q)")
    body = source[match.end():].strip()
    if body == "endmodule":
        raise ValueError("empty module, q has no driver")
    event = re.match(r"always\s*@\s*\(\s*posedge\s+clk\s*\)", body)
    if not event or re.search(r"\b(?:clk|always|posedge|reg|wire|input|output|ctr)\b|@", body[event.end():]):
        raise ValueError("expected a single always @(posedge clk) block")
    return source


def check(answer):
    source = extract(answer)
    with tempfile.TemporaryDirectory() as work:
        Path(work, "counter.v").write_text(source + "\n" + HARNESS, encoding="utf-8")
        Path(work, "proof.ys").write_text(SCRIPT, encoding="ascii")
        proc = subprocess.run(["uv", "tool", "run", "--from", YOSYS, "yowasp-yosys",
                               "-s", "proof.ys"], cwd=work, capture_output=True,
                              text=True, timeout=120)
        if proc.returncode or "SAT proof finished - no model found: SUCCESS!" not in proc.stdout:
            raise ValueError((proc.stderr or proc.stdout).strip()[-500:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=int, nargs="+")
    parser.add_argument("--log", type=Path, default=LOG)
    args = parser.parse_args()
    rows = args.log.read_text(encoding="utf-8").splitlines()
    failed = False
    for i in args.rows:
        if not 1 <= i <= len(rows):
            parser.error(f"row {i} outside 1..{len(rows)}")
        record = json.loads(rows[i-1])
        prefix = f"#{i} {record['model']}"
        try:
            check(record["answer"])
        except ValueError as exc:
            print(f"{prefix} FAIL: {exc}")
            failed = True
        else:
            print(f"{prefix} PASS: synchronous reset and increment modulo 256")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
