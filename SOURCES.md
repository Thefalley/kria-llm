# Sources and data provenance

The experiments use two independently developed accelerators. Use the pinned revisions below when comparing results. This repository distributes the integration and its measurements. To build a board image, obtain the applicable firmware, model weights and development tools from the original providers under their respective terms.

| Component | Origin and use |
|---|---|
| TARS-mini | [cruxopen-labs/openTARS at 974f5aa](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f). Hardware and reference software. The [Windows patch](tools/openTARS-windows.patch) defers the fcntl import until the RTL simulator is built. [Apache 2.0](third-party/openTARS-LICENSE.txt). |
| BitNet accelerator | [MerlijnW70/bitnet-kv260 at a1dcfed](https://github.com/MerlijnW70/bitnet-kv260/tree/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b). The [ID reference](kria/evidence/bitnet-reference.json) contains the six test cases used for comparison. The [build adapter](kria/build_bitnet.py) instruments a local checkout. [License](third-party/bitnet-kv260-LICENSE.txt) and [upstream notices](third-party/bitnet-kv260-NOTICE.txt). |
| Microsoft model | [microsoft/bitnet-b1.58-2B-4T](https://huggingface.co/microsoft/bitnet-b1.58-2B-4T). Microsoft supplied the model. The KV260 implementation is by MerlijnW70. |
| Qwen and Gemma checkpoints | See the [profile table](kria/evidence/MODELOS.md) for per-model links and [export metadata](kria/evidence/perfiles-kv260.json) for file hashes. |
| Host | [OpenCode](https://github.com/anomalyco/opencode) CLI 1.19.6, Python, OpenSSH. The optional proof uses [Yosys](https://github.com/YosysHQ/yosys) via YoWASP. |
| Other experiments | [adamgallas/llama-fpga](https://github.com/adamgallas/llama-fpga/tree/bdd90206675594ab6b710a32d5319c68a58d9c36) is the external reference for a separate bare-metal Llama 2 experiment. This repository includes only the experimental host protocol. |
| Slides | [Public Sans](https://github.com/uswds/public-sans) under the [SIL Open Font License](kria/conferencia/OFL.txt). The public editions use an original architecture diagram on the opening slide. |

## Reading the evidence

- The [board identity record](kria/evidence/board.txt) and [XSA report](kria/evidence/xsa.json) bind the openTARS bitstream to the reported Vivado resource counts. These resource counts apply to that design only.
- Each [CSV row](kria/evidence/Mediciones-Kria.csv) refers to a JSONL filename and a one-based line number. The file uses semicolon separators and decimal commas. Module energy is an estimate from mean sampled power times elapsed request time. It includes idle module draw during the request.
- Published logs omit the original host label, temporary model filenames and absolute output paths. Digests for edited logs refer to the distributed LF files. Prompts, answers, cycles, token IDs, timestamps, firmware hashes and measurements are unchanged.
- The [test plan](PLAN_KV260.md) and [lab notebook](KRIA-FPGA.md) describe successive experiments, including attempted or planned work. The seven measured profiles and the board-specific evidence in the README define the scope of the published results.
- The portable slides replay stored samples. The live monitor needs a configured SSH connection. No account information, SSH configuration, board images, model weights or personal conference application files are needed to review these results.

## Reference this project

Pablo Mendoza Eguiguren, *Local LLM inference on the Kria KV260*, 2026. [Repository](https://github.com/Thefalley/kria-llm). For a specific experiment, cite the commit and the JSONL line as well.
