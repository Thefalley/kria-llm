# Reproducing the KV260 experiments

## Start with the records

Clone [kria-llm](https://github.com/Thefalley/kria-llm) and run the [evidence checks](README.md#verify-the-evidence-on-a-pc) in the repository root. Those checks review stored measurements. They do not measure a new request. For a live run use your own supported KV260 and keep this repository separate from the external accelerator sources.

## Host and network

The development machine ran Windows with Python 3.11 or later, Node.js, npm, Git, OpenSSH and uv. Use a folder with room for several gigabytes of checkpoint and export data. Arrange the directories as siblings. Leave weights and the OpenCode installation outside Git.

```text
workspace/
  kria-llm/         this checkout
  openTARS/         external accelerator source
  opencode-kv260/   private CLI installation, caches and packages
  Qwen3-0.6B/       local checkpoint
  Qwen3.5-0.8B/     optional second checkpoint
```

Configure your own `kria` alias in the user SSH config. Set `HostName` to your board address and `User` to your board account. The optional lab control scripts assume the standard `ubuntu` account and named directories on a dedicated board. Verify the SSH host key against the board, then confirm that `ssh -o BatchMode=yes kria hostname` works using your own key. Keep local Ethernet connected for offline operation.

From the root of this checkout in PowerShell, install the pinned client and test it using fixture responses.

```powershell
npm.cmd install --prefix ../opencode-kv260 --save-exact opencode-ai@1.19.6
npm.cmd install --prefix ../opencode-kv260/console/config/opencode --save-exact --ignore-scripts @opencode-ai/plugin@1.19.6
$env:TEST_OPENCODE = "1"
python -m unittest discover -s kria -t .
```

## Prepare one Qwen profile

This is a reconstruction guide for the lab setup. A complete installation on a second clean SD card has yet to be verified. For the first attempt use the same KV260 revB platform, Ubuntu 24.04 with the Xilinx kernel, xmutil and the board's system Python 3.12. The packager also carries Python 3.10 wheels. Check the [upstream requirements](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/deploy/kv260) and obtain the [Qwen checkpoint](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) under its own terms.

```powershell
git clone https://github.com/cruxopen-labs/openTARS.git ../openTARS
git -C ../openTARS checkout --detach 974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f
# Windows export only. Linux users can skip the patch.
git -C ../openTARS apply ../kria-llm/tools/openTARS-windows.patch
python -m kria.verify_xsa
```

Use an isolated Python environment with the dependencies of openTARS. The Windows export environment included NumPy 2.4.6, safetensors 0.8.0, PyTorch 2.16.0 CPU, Transformers 5.19.0 and tokenizers 0.23.3. The board wheels are pinned separately. Place the full checkpoint in `../Qwen3-0.6B` before running the exporter.

```powershell
Push-Location ../openTARS
python tools/export_kv260.py --ckpt ../Qwen3-0.6B --T 256 --out deploy/kv260/data_qwen3
Pop-Location
python -m kria.package_board --model qwen3-0.6b --download --output ../opencode-kv260/qwen3-lab.tar
scp ../opencode-kv260/qwen3-lab.tar ../opencode-kv260/qwen3-lab.tar.sha256 kria:
ssh kria
```

On a dedicated board, inspect the package and ensure that no other process is using the programmable logic. The setup installs firmware, and the self-test reconfigures the FPGA and changes huge page reservations. The host relay expects ~/kv260. Start with that path unused to avoid overwriting an earlier installation. Stop if the checksum or the self-test fails.

```sh
cd ~
sha256sum -c qwen3-lab.tar.sha256 &&
  test ! -e "$HOME/kv260" &&
  tar xf qwen3-lab.tar &&
  cd "$HOME/kv260" && sudo bash setup.sh &&
  sudo python3 -m kria.verify_board &&
  sudo python3 -m kria.worker
```

Keep the foreground worker running. In another terminal on the PC use `python -m kria.demo --ssh kria --model qwen3-0.6b --ask "What is the capital of Portugal?"`. Watch the worker terminal for hardware counters. To open the selector use `python -m kria.demo --ssh kria` and enter `/models`. Stop the foreground worker with Ctrl+C before reprogramming the board.

The automated monitor and `kria.probe` expect the dedicated `kria-demo` systemd service, which is a separate lab configuration. See the [Spanish operating notes](kria/README.md) for the service and [BitNet setup notes](KRIA-FPGA.md#cómo-se-adaptó-bitnet) for the second accelerator. Changing to that design requires its own kernel driver, firmware and model files. Start with one profile before attempting the six-profile package.

## Check generated Verilog

Install uv and populate its cache once while connected. The verification script runs the pinned tool offline and rebuilds `kria/evidence/verilog.json` from the stored answers.

```sh
uv tool run --from yowasp-yosys==0.72.0.0.post1310 yowasp-yosys -V
python -m kria.counter_report
```

The input filter only accepts the restricted counter exercise. Yosys checks the synchronous reset and increment transition for every 8-bit starting value, including wraparound. Three stored outputs pass. The other two are rejected before the formal proof. This check is limited to the specified counter, and does not establish general HDL generation accuracy.
