# Local LLM inference on the Kria KV260

**[Talk and measurements](https://fpga-conference.txokofoto.com/)** · [22 slides in Spanish](https://fpga-conference.txokofoto.com/slides/?tecnica#portada) · [13-slide demo](https://fpga-conference.txokofoto.com/slides/?breve#portada) · [Update the website](site/README.md)

**[▶ Watch the 52-second OpenCode demo on YouTube](https://youtu.be/W5XRXRKuuD4)** · [Jump to the response](https://youtu.be/W5XRXRKuuD4?t=16) · [See the PS and PL on the KV260](https://youtu.be/W5XRXRKuuD4?t=26)

<a href="https://youtu.be/W5XRXRKuuD4"><img src="docs/opencode/video-thumbnail.jpg" width="640" alt="Watch Qwen3 0.6B running on the Kria KV260 in OpenCode. The thumbnail illustrates the laptop and board setup."></a>

In the video, Qwen3 0.6B answers **255**. The first word appears **2.7 s** after Enter and OpenCode reports **3.9 s** for the turn. The [request log and 337 power samples](docs/opencode/video-request.json) tie the trace to **232,264,072 FPGA cycles**. The terminal replay uses scripted keystrokes and preserves the response timing. The thumbnail is an illustration. The Llama 2 entry in it was not tested in this demo.

## What this project does

Run a text model from OpenCode over a local Ethernet connection, then check whether the FPGA took part in the response. This project connects two existing FPGA accelerators to the same client and records hardware activity, latency and module power for each request.

**[Hardware measurements](kria/evidence/Mediciones-Kria.csv) · [Setup](SETUP.md) · [Informe técnico en español](KRIA-FPGA.md) · [Spanish slides with offline video](Kria-KV260-v1.4.html)**

## Select the FPGA model in OpenCode

With the [board worker and host client](SETUP.md) running, type `/models`, highlight **Kria — Qwen3 0.6B** and press **Enter**. In the captured session, the dot marks the previous selection, Gemma 3 1B IT. The orange bar shows the next selection. The connected board reported six profiles with openTARS loaded.

<img src="docs/opencode/models.png" width="660" alt="OpenCode model picker with Kria — Qwen3 0.6B highlighted among six KV260 profiles">

The screenshots show a separate run of the same question about an unsigned 8-bit register. OpenCode displayed **255** in **4.8 s**. The [board record for this earlier request](docs/opencode/format-hint.json) shows **232,293,049 FPGA cycles**, including prefill and generation.

![OpenCode displays the question, Qwen3's answer of 255 and its elapsed time](docs/opencode/answer.png)

The images are cropped terminal frames rendered from an OpenCode 1.19.6 session. In [a separate run without the formatting instruction](docs/opencode/short-prompt.json), the same model answered 127. Hardware counters show where computation happened. The answer still needs an independent check.

## What runs on the FPGA?

![Request path from OpenCode to the KV260 and the division of work between Arm and the two FPGA designs](kria/conferencia/kria-architecture.svg)

The KV260 has a K26 system-on-module with four Cortex-A53 cores and 4 GB of shared DDR4. One FPGA design is active at a time. Arm runs the generation loop in both. The OpenCode bridge supports text chat and streaming. It disables agent tools and rejects missing hardware in board mode.

- **[openTARS / TARS-mini](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f)** runs transformer layers and vocabulary scoring in the programmable logic. The linear projections use 8-bit weights and activations. Six profiles share the design. The 1K profile reuses Qwen3 weights with a different memory layout.
- **[bitnet-kv260](https://github.com/MerlijnW70/bitnet-kv260/tree/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b)** accelerates [Microsoft BitNet b1.58 2B4T](https://huggingface.co/microsoft/bitnet-b1.58-2B-4T). Four ternary engines perform projections and produce a shortlist. In the measured configuration Arm handles attention and rescores 256 candidates.

## Measurements from one KV260 revB

Medians from 25 warm OpenCode requests on 30 December 2026. All profiles received the same counting task. Each generated up to 65 tokens. First text includes the local SSH bridge. The INA260 readings cover the K26 module only.

| OpenCode profile | Total context | Runs | Decode (tokens/s) | First text (s) | K26 (W) |
|---|---:|---:|---:|---:|---:|
| Qwen3 0.6B | 256 | 5 | 12.59 | 2.19 | 5.72 |
| Qwen3.5 0.8B | 256 | 5 | 7.05 | 4.88 | 5.48 |
| Qwen3 0.6B · 1K | 1,024 | 3 | 12.59 | 2.23 | 5.58 |
| Gemma 3 270M IT | 256 | 3 | 30.27 | 1.34 | 5.11 |
| Gemma 3 1B IT | 256 | 3 | 9.70 | 2.42 | 6.24 |
| Qwen3 0.6B Code | 256 | 3 | 12.58 | 2.24 | 5.70 |
| BitNet 2B 4T | 1,024 | 3 | 15.06 | 2.02 | 5.68 |

Gemma 270M stopped at 30 output tokens. openTARS produces the first token during prefill and timed 64 decode steps for a capped answer. BitNet timed 65 steps. Tokenizers, model sizes and output quality vary. The table describes this workload, so use the [individual runs](kria/evidence/Mediciones-Kria.csv) before drawing comparisons. The [Arm baseline](kria/evidence/BENCHMARK.md) also uses a different runtime and quantization.

## Verify the evidence on a PC

Use Python 3.11 or later from the repository root. The following commands need only the standard library and the included recordings. They leave the board untouched.

```sh
python -m kria.review_multi kria/evidence/hardware-20261230T155211Z.log
python -m kria.review_bitnet
python -m kria.review_benchmarks
python -m unittest discover -s kria -t .
```

1. **Check the hardware records.** The openTARS log covers two runs per profile and 374 bit-exact comparisons against exported references. The BitNet check compares 97 generated token IDs over six prompts and checks DMA activity on all four engines.
2. **Trace an individual answer.** In [the Qwen3 Code run](kria/evidence/multi.jsonl#L22), the accelerator recorded 658,632,756 cycles. In [the BitNet run](kria/evidence/bitnet-opencode.jsonl#L3), four engines completed 51,160 DMA output transfers. These counters establish activity. They cannot establish that the generated answer is correct.
3. **Check the answer independently.** We supplied the module header, clock edge and part of the reset logic for a guided Verilog exercise. Three of five stored answers passed a formal check on the PC. The input filter rejected two, including a BitNet response with an extra reset event. [Outputs and source lines](kria/evidence/verilog.json) · [Exact prompt](kria/demo_counter.py) · [Optional Yosys check](SETUP.md#check-generated-verilog). The generated counter was never programmed onto the board.

## Try it on hardware

Follow [the setup guide](SETUP.md) to prepare the board and the pinned OpenCode client. With the worker running, start `.\Kria.cmd --ssh kria` and enter `/models`. The available profiles follow the active bitstream. For a live measurement, run `python -m kria.probe` against the dedicated lab service. [Detailed lab commands](kria/README.md) · [Test plan](PLAN_KV260.md).

The recorded trials used a local connection and an isolated board worker. A full cold start with the laptop disconnected from the internet is still a separate [rehearsal](kria/ENSAYO.md). The Llama 2 UART client is experimental and has no measured entry. The portable HTML contains recorded telemetry. Download the file and open it locally to view it.

## Credits and scope

[Pablo Mendoza Eguiguren](https://www.pablomendozacv.com/) · [GitHub](https://github.com/Thefalley) · [LinkedIn](https://www.linkedin.com/in/pablo-mendoza-eguiguren)

My work here covers the OpenCode bridge, packaging, instrumentation, board tests, analysis and teaching material. The accelerator designs belong to cruxopen-labs and MerlijnW70. [Sources, notices and data provenance](SOURCES.md) describe what is included and which components must be obtained separately.
