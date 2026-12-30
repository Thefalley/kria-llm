# Decodificación en la KV260 con y sin FPGA

**Ensayo del 30 de diciembre de 2026** en una KV260 revB con Ubuntu 24.04.5 y cuatro Cortex-A53. Las dos rutas funcionaron por turnos en la misma placa. La prueba de ARM usó llama.cpp sin descargar capas a un acelerador. El motor de openTARS permaneció disponible, sin consultas durante la medición de CPU.

| Mediana de 64 pasos | Qwen3 0.6B | Qwen3.5 0.8B |
|---|---:|---:|
| ARM con FPGA, 5 repeticiones | 12,59 tokens/s | 7,05 tokens/s |
| Solo ARM, 3 repeticiones | 6,04 tokens/s | 3,06 tokens/s |
| Cociente de medianas | 2,08× | 2,30× |
| Rango con FPGA | 12,57–12,59 | 6,75–7,05 |
| Rango solo ARM | 5,39–8,00 | 3,03–3,91 |

La comparación refleja las dos implementaciones completas de decodificación. En ARM, [llama-bench b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) usó cuatro hilos, GGUF Q8_0 y tokens sintéticos. Con FPGA, [openTARS](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f) usó W8A8 en las proyecciones y una petición real. La longitud inicial fue de 43 o 44 tokens según el modelo. El formato numérico, el contenido de los tokens y el programa cambian entre rutas. El cociente no aísla el efecto del hardware. La dispersión de la CPU aconseja repetir antes de publicar cifras generales.

## Datos medidos con FPGA

Se pidió contar del 1 al 100, limitando la salida a 65 tokens. La preparación de la entrada produce el primer token. Los 64 pasos restantes se cronometran en la placa. Se descarta de las medianas una petición inicial de un token por modelo para cargar sus pesos. Las consultas completas recibieron la misma secuencia en todas las repeticiones. [Mediciones individuales](benchmark-fpga.jsonl)

| Mediana | Qwen3 0.6B | Qwen3.5 0.8B |
|---|---:|---:|
| Primer texto en el puente, incluido SSH | 2,190 s | 4,878 s |
| Duración de las llamadas al motor | 6,595 s | 13,264 s |
| Ciclos del acelerador | 611.275.076 | 1.234.788.236 |
| Tiempo del acelerador a 93,75 MHz | 6,520 s | 13,171 s |
| Tiempo ocupado en las llamadas al motor | 98,86 % | 99,30 % |
| Petición completa en el puente | 7,457 s | 14,151 s |
| Velocidad incluyendo el envío y la preparación | 8,72 tokens/s | 4,59 tokens/s |
| Potencia media del módulo K26 durante la petición | 5,72 W | 5,48 W |

Las medianas se calculan por columna y métrica. Linux devolvió 93.750.000 Hz en `fpga-region:clocking0/set_rate` y 214.285.713 Hz para el bus en `clocking1/set_rate`. Se comprobó la frecuencia antes y después de cada consulta. Los valores nominales del diseño son 100 y 250 MHz. No se modificaron los relojes.

El [controlador](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/deploy/kv260/sw/tars_board.py) lee los registros de ciclos al terminar cada cola. El [núcleo](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/rtl/tm_core.sv) cuenta también las esperas, incluido el acceso a DDR. Para cada petición se calculó `100 × (cycles / core_hz) / (prefill_s + decode_s)`. El ARM sondea los registros en paralelo. Por eso puede aparecer ocupado casi un núcleo durante el cálculo. La suma de los tiempos de CPU y FPGA contaría trabajo simultáneo dos veces. El porcentaje de actividad no representa ni el reparto de operaciones ni el porcentaje de DSP que multiplican en cada ciclo.

El INA260 U14 mide el [raíl del módulo K26](https://docs.amd.com/r/en-US/ds986-kv260-starter-kit/Power-and-Electrical), sin el consumo del portátil o de la placa portadora. Se muestreó cada 200 ms en el benchmark y cada 500 ms en la [captura del monitor](monitor-capture.json). Falta una comparación energética con ARM solo y con GPU.

## Identificación del circuito

El [XSA de Vivado](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/deploy/kv260/firmware/tars_kv260.xsa) contiene el bitstream y los campos de utilización de recursos de síntesis. Tras retirar la cabecera y convertir el orden de los bytes de cada palabra de 32 bits, el SHA-256 coincide con [el firmware de la placa](board.txt). [Resultado detallado](xsa.json)

| Recurso | Usado | Disponible | Ocupación |
|---|---:|---:|---:|
| DSP | 902 | 1.248 | 72,28 % |
| LUT | 105.634 | 117.120 | 90,19 % |
| BRAM | 121 | 144 | 84,03 % |
| FF | 59.231 | 234.240 | 25,29 % |

El ARM realiza tokenización, consulta de embeddings, envío de colas, sondeo y selección del token. TARS-mini procesa los 28 bloques de Qwen3 o los 24 de Qwen3.5, la normalización final y la proyección al vocabulario. El diseño no proporciona una lectura individual de cada DSP en directo. El monitor presenta sensores del módulo e información de cada consulta terminada.

## Reproducción en el PC de la demo

Los ficheros [Qwen3](arm-qwen3.json) y [Qwen3.5](arm-qwen35.json) conservan las muestras originales de CPU. Se usaron [Qwen3 Q8_0 de Qwen](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/blob/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf) y [Qwen3.5 Q8_0 de Unsloth](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/blob/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0/Qwen3.5-0.8B-Q8_0.gguf). Los GGUF y sus sumas están en `../arm-bench` respecto al repositorio. El ejecutable ARM y sus bibliotecas están en `~/arm-bench/llama-bench-a53` en la Kria. El script transfiere un GGUF cada vez al sistema de archivos temporal en RAM y comprueba su SHA-256. El archivo temporal se elimina al cerrar la prueba.

Ejecutar desde la raíz del proyecto con una sola prueba activa. Cerrar el monitor y dejar de enviar consultas durante las mediciones. Los comandos de repetición escriben archivos nuevos.

```powershell
python -m kria.verify_xsa
python -m kria.bench_fpga --report --log kria/evidence/benchmark-fpga.jsonl
python -m kria.bench_fpga --log ../arm-bench/repeticion-fpga.jsonl
python -m kria.bench_arm qwen3 --output ../arm-bench/repeticion-arm3.json
python -m kria.bench_arm qwen35 --output ../arm-bench/repeticion-arm35.json
```

El [proyecto ternario TeLLMe](https://github.com/UCI-CORSA/TeLLMe_FPGA_2026) indica PYNQ, otro bitstream y pesos de 1,58 bits. No se ha cargado en esta placa. Durante el ensayo `python3` de Ubuntu no encontró el paquete `pynq`. Para evaluarlo conviene mantener aparte esta instalación funcional de openTARS.
