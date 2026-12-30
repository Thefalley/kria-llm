# Otros modelos para la Kria KV260

**30 de diciembre de 2026.** Ya hemos probado [seis perfiles de openTARS](MODELOS.md) y [BitNet de Microsoft](../../KRIA-FPGA.md#bitnet-de-microsoft) en la KV260 revB. Las velocidades de los candidatos pendientes proceden de sus autores.

El circuito de BitNet y openTARS funcionan por turnos en la misma microSD. Con openTARS, Gemma 4 es un candidato pendiente de una prueba de memoria.

## Con la SD actual y el mismo diseño de FPGA

El [registro de nuestra placa](hardware-20261230T145207Z.log) indica 4096 MiB direccionables y versión `0x30500`. Esa cifra es la capacidad de direccionamiento. La RAM disponible para el modelo depende de Ubuntu y de cuántas páginas grandes pueda reservar. Probar cada exportación con el servicio de Qwen detenido y sin sobrescribir sus datos.

| Candidato | Evidencia y siguiente prueba |
|---|---|
| [Gemma 4 E2B-it](https://huggingface.co/google/gemma-4-E2B-it) | Pesos públicos. El [exportador de openTARS](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/tools/export_kv260.py) admite W8A8. La imagen para 512 posiciones ocupa 1,9 GiB y las tablas de embeddings añaden unos 5,1 GiB en disco, mapeadas bajo demanda. Comprobar espacio, memoria y `run.sh gemma4 selftest`. El autor no publica velocidad en placa. [W4A16 queda fuera del bitstream distribuido](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/docs/gemma4_w4). |
| [VLX-Decide 1.0 2B](https://huggingface.co/omlab/VLX-Decide-1.0-2B) | [Pruebas del autor en KV260](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/docs/v4_1.md). Decide entre opciones a partir de JSON. La FPGA ejecuta 24 capas y el ARM lee la decisión. Exportar con `--noncausal --T 320`, reservar 1458 MiB y probar `run.sh vlx2b selftest`. Requiere una interfaz de decisión propia. |

El [adaptador actual](../tars_backend.py) incluye Qwen3, Qwen3.5, Gemma 3 y el ajuste de Qwen3 para código. El exportador fija las dimensiones de Qwen3 y Qwen3.5. Cambiar solo el nombre del checkpoint no habilita Qwen3 1.7B, Qwen3.5 2B ni Llama.

## Con otro diseño o arranque

| Candidato | Evidencia de los autores | Requisitos en nuestra KV260 |
|---|---|---|
| [Microsoft BitNet b1.58 2B4T](https://github.com/MerlijnW70/bitnet-kv260) | [Pesos empaquetados](https://huggingface.co/merlijn70w/bitnet-kv260-weights) y cuatro motores ternarios. | [Medición propia](bitnet-opencode.jsonl) de 15,06 tokens/s en tres repeticiones. Ubuntu 24.04.5, 800 MiB de CMA y 187,5 MHz. Usar Activar-BitNet.cmd. |
| [Torch2RISCV v3.1](https://github.com/jonathansong/Torch2RISCV-accelerator/releases/tag/v3.1-kv260) | [Motor en placa](https://github.com/jonathansong/Torch2RISCV-accelerator/blob/v3.1-kv260/docs/results_v3.1.md) con SmolLM2-135M a 36 tokens/s y Granite 3.1 1B-A400M a 12,9. Estas cifras excluyen la interfaz de chat. | Publica bitstream y runtime. Requiere compilar cada modelo con IREE. El ensayo usa Ubuntu 22.04, PYNQ 3.0.1 y 1536 MiB reservados para `u-dma-buf`. Probaría en otra SD hasta validar esos requisitos en 24.04. |
| [Qwen2.5 0.5B Instruct](https://github.com/WWWYYUCHEN/fpga2026-40999-LLM-Accelerator-for-Qwen2.5-0.5B-on-FPGA/tree/main/legacy_100mhz_closed) | La versión de 100 MHz informa 22 de 22 tokens correctos en siete peticiones. [Carpeta de despliegue](https://github.com/WWWYYUCHEN/fpga2026-40999-LLM-Accelerator-for-Qwen2.5-0.5B-on-FPGA/tree/main/legacy_100mhz_closed/board/deployment) con firmware y pesos mediante Git LFS. | Arranque independiente sin Ubuntu. Usar otra SD FAT32, UART 115200 8N1 y `/selftest`. Para OpenCode hace falta adaptar el protocolo serie. |
