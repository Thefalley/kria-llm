const report = {
  "resources": {
    "DSP": {
      "used": 902,
      "available": 1248,
      "percent": 72.28
    },
    "LUT": {
      "used": 105634,
      "available": 117120,
      "percent": 90.19
    },
    "FF": {
      "used": 59231,
      "available": 234240,
      "percent": 25.29
    },
    "BRAM": {
      "used": 121,
      "available": 144,
      "percent": 84.03
    }
  },
  "models": [
    {
      "first_text_s": 2.19,
      "decode_tps": 12.58820100052595,
      "prompt_tokens": 43,
      "prefill_tps": 28.462,
      "request_s": 7.457,
      "engine_s": 6.595193,
      "som_mean_w": 5.721,
      "pl_s": 6.520267,
      "pl_busy_pct": 98.864,
      "cycles": 611275076,
      "name": "Qwen3 0.6B",
      "arm": 6.04457,
      "arm_runs": 3,
      "ratio": 2.082563524043224
    },
    {
      "first_text_s": 4.878,
      "decode_tps": 7.051970155180807,
      "prompt_tokens": 44,
      "prefill_tps": 10.505,
      "request_s": 14.151,
      "engine_s": 13.263824,
      "som_mean_w": 5.475,
      "pl_s": 13.171075,
      "pl_busy_pct": 99.301,
      "cycles": 1234788236,
      "name": "Qwen3.5 0.8B",
      "arm": 3.06484,
      "arm_runs": 3,
      "ratio": 2.3009260369809867
    }
  ],
  "pythonExample": {
    "prompt": "Write a Python function add(a, b) that returns their sum. Code only.",
    "answer": "def add(a, b):\n    return a + b"
  },
  "extended": [
    {
      "name": "Gemma 3 270M IT",
      "speed": 30.26677132243595,
      "watts": 5.105,
      "first": 1.338,
      "tokens": 39,
      "output": 30,
      "cycles": 144004705
    },
    {
      "name": "Gemma 3 1B IT",
      "speed": 9.69642170222804,
      "watts": 6.235,
      "first": 2.423,
      "tokens": 39,
      "output": 65,
      "cycles": 772294981
    },
    {
      "name": "Qwen3 0.6B Code",
      "speed": 12.584871686418033,
      "watts": 5.704,
      "first": 2.241,
      "tokens": 43,
      "output": 65,
      "cycles": 611251944
    },
    {
      "name": "Qwen3 0.6B \u00b7 1K",
      "speed": 12.58506471377925,
      "watts": 5.575,
      "first": 2.23,
      "tokens": 43,
      "output": 65,
      "cycles": 611292112
    }
  ],
  "verified": [
    "gemma-3-270m-it",
    "gemma-3-1b-it",
    "qwen3-0.6b-code",
    "qwen3-0.6b-1k"
  ],
  "comparisons": 374,
  "boundary": {
    "tokens": 1008,
    "prefill": 99.740048,
    "passed": true
  },
  "bitnet": {
    "ids": 97,
    "speed": 15.06,
    "dma": 45432
  },
  "counters": [
    {
      "model": "gemma-3-1b-it",
      "name": "Gemma 3 1B IT",
      "ok": true,
      "reason": "",
      "code": "module ctr(input clk, input reset, output reg [7:0] q);\n\n  always @(posedge clk) begin\n    if (reset) q \u003c= 0; else q \u003c= q + 1;\n  end\n\nendmodule",
      "output": 61,
      "file": "multi.jsonl",
      "row": 17,
      "cycles": 945037635,
      "answer_sha256": "4f73c248272fe9b12f8c904d6315f279552c723305ec6c1f3ef3886c7d8733e7"
    },
    {
      "model": "qwen3.5-0.8b",
      "name": "Qwen3.5 0.8B",
      "ok": true,
      "reason": "",
      "code": "module ctr(input clk, input reset, output reg [7:0] q);\nalways @(posedge clk)\nif (reset)\n    q \u003c= 0;\nelse\n    q \u003c= q + 1;\nendmodule",
      "output": 50,
      "file": "counter-repeat.jsonl",
      "row": 1,
      "cycles": 1485095155,
      "answer_sha256": "a6bc3add5c053a4f42bdb5cb3a9e71be694cd97c2ff6fe856fb7a786257789ad"
    },
    {
      "model": "gemma-3-270m-it",
      "name": "Gemma 3 270M IT",
      "ok": false,
      "reason": "expected a single always @(posedge clk) block",
      "code": "module ctr(input clk, input reset, output reg [7:0] q);\n  // Clock signal\n  q = 1;\n  // Reset signal\n  reset = 0;\n  // Output signal\n  output = 1;\nendmodule",
      "output": 65,
      "file": "multi.jsonl",
      "row": 12,
      "cycles": 330517501,
      "answer_sha256": "caf95ea0bd5cee612998f4225e6ed00c95b30aba762a545e127137acb2b4814d"
    },
    {
      "model": "qwen3-0.6b-code",
      "name": "Qwen3 Code",
      "ok": true,
      "reason": "",
      "code": "module ctr(input clk, input reset, output reg [7:0] q); always @(posedge clk) begin if (reset) q \u003c= 0; else q \u003c= q + 1; end endmodule",
      "output": 44,
      "file": "multi.jsonl",
      "row": 22,
      "cycles": 658632756,
      "answer_sha256": "fc3ef0659972924984a4ca8d78948add07ff3804d868c73ba46bd6b7478daf06"
    },
    {
      "model": "bitnet-2b-4t",
      "name": "BitNet 2B",
      "ok": false,
      "reason": "unsupported identifier",
      "code": "module ctr(input clk, input reset, output reg [7:0] q);\n    always @(posedge clk or reset) begin\n        if (reset) q \u003c= 0;\n        else begin\n            q \u003c= q + 1;\n        end\n    end\nendmodule",
      "output": 64,
      "file": "bitnet-opencode.jsonl",
      "row": 3,
      "dma_s2mm": [
        12790,
        12790,
        12790,
        12790
      ],
      "answer_sha256": "8fca21ae81d7284da78b49de7e5a8911d0a1e744085692da598816c09bcf114e"
    }
  ]
};
