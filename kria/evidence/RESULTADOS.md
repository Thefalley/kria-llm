# Dos Qwen en una Kria KV260 física

**Ampliación del ensayo**. El [benchmark de 64 pasos](BENCHMARK.md) compara ARM y FPGA, identifica los DSP del diseño y detalla la medición del tiempo de ejecución. Las cifras de esta página corresponden a consultas cortas.

**30 de diciembre de 2026 · OpenCode 1.19.6 en Windows · KV260 revB con Ubuntu 24.04.5, Python 3.12.3 y kernel 6.8.0-1047-xilinx**

Qwen3 0.6B y Qwen3.5 0.8B en INT8 generaron texto desde OpenCode. La conexión fue Ethernet directa por SSH. La placa conservó Ubuntu y se programó la lógica de la FPGA con el bitstream de [openTARS](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f). Para esta prueba no hizo falta instalar Vivado.

El PC ejecuta OpenCode y el adaptador local. En el K26, el ARM prepara los tokens y los embeddings y selecciona la salida. La lógica programable de la FPGA ejecuta las capas, la normalización final y la proyección al vocabulario. El proceso de la placa comparte el búfer entre modelos y recarga pesos al cambiar. [Guía de uso](../README.md)

## Evidencia desde el selector

Se abrió `Probar-Kria.cmd`, se eligió el primer modelo en `/models` y se cambió al segundo mediante `/new` y `/models`. Las dos respuestas se extrajeron de las sesiones interactivas de OpenCode. El diario de la placa confirmó el modelo y los ciclos correspondientes.

| Modelo | Pregunta | Respuesta literal | Ciclos de FPGA |
|---|---|---|---:|
| Qwen3.5 0.8B | What is 17 plus 26? Give only the number. | `43` | 349.797.343 |
| Qwen3 0.6B | What is 23 plus 14? Give only the number. | `23 + 14 = 37` | 176.665.264 |

[Conversaciones de OpenCode](interactive.json) · [Diario del motor, líneas 28 y 29](worker.jsonl). Qwen3 acertó la suma y añadió la operación pese a la instrucción de devolver solo el número.

## Qué se comprobó

- **Cálculo en hardware**. El [estado leído de la placa](board.txt) indica `operating` y el dispositivo `a0000000.tars_mini`. El [registro de los cuatro autotests](hardware-20261230T145207Z.log) coincide con su SHA-256 en la placa. Los 24 casos de memoria y estado pasaron en cada ejecución, incluidos los errores inyectados. Por modelo hubo 20 comparaciones de logits con entrada agrupada y 43 token a token. Las 126 coincidieron bit a bit con los vectores de referencia. Se comprobaron ocho lecturas de actividad con ciclos, lecturas y escrituras positivos.
- **Identidad del firmware**. El registro de versión mostró `0x30500` en los cuatro casos. El [proyecto documenta la diferencia con el RTL](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/docs/vlx_decide_2b/TODO.md). El revisor permite ese valor con el SHA-256 exacto del bitstream distribuido, comprobado en la KV260.
- **Generación independiente del autotest**. Las [25 consultas](measurements.jsonl) pasaron por OpenCode. Se cruzaron sus métricas con las primeras 25 líneas del [diario](worker.jsonl). El paso Qwen3 → Qwen3.5 → Qwen3 está en las filas 1, 5 y 8. Qwen3 reprodujo «The capital of France is Paris.» al volver. Ambos modelos respondieron Madrid y Lisboa a otras preguntas.
- **Prueba negativa**. Tras la fila 10 se detuvo el motor con SSH activo. OpenCode recibió `Lost connection to Kria` y terminó con código 1 al preguntar «Which country is Rome in?». Tras reactivar el motor, la misma pregunta recibió «Rome is in Italy.» con 116.447.074 ciclos en la fila 11. Se puede repetir con `python -m kria.control test-stop` y una nueva consulta.
- **Aislamiento**. Desde la fila 11 el motor usó `PrivateNetwork=yes`. Se comprobó dentro del proceso que solo existía la interfaz local `lo`, sin rutas IPv4 ni salida IPv6 por defecto. El enlace al socket Unix siguió operativo por SSH. El PC mantuvo acceso a Internet. Falta repetir con la salida exterior del PC desconectada y con un segundo arranque en frío.

## Rendimiento después de cargar los pesos

Se repitió cinco veces «What is the capital of France?» con límite de 12 tokens de salida, usando las filas 12–16 y 19–23. Se indican medianas y entre paréntesis los rangos. Las respuestas tienen distinta longitud. Los resultados describen esta pregunta corta.

| Medida | Qwen3 0.6B | Qwen3.5 0.8B |
|---|---:|---:|
| Tokens de entrada / salida | 26 / 7 | 27 / 2 |
| Primer texto en el puente, s | 1,569 (1,556–1,573) | 3,392 (3,387–3,398) |
| Petición completa en el puente, s | 2,148 (2,137–2,157) | 3,740 (3,731–3,740) |
| Pasos de decodificación por segundo | 13,78 (13,75–13,78) | 7,11 (7,10–7,11) |
| Ciclos por petición | 130.033.503 | 278.454.484 |
| Potencia media del módulo K26 durante la petición, W | 5,084 (5,033–5,256) | 5,001 (4,828–5,046) |

El tiempo del puente incluye SSH y excluye el arranque de la interfaz. El primer texto de la primera consulta de Qwen3 tardó 35,644 s, con carga de pesos. En el cambio de la fila 5, Qwen3.5 tardó 8,324 s. La caché de la SD influye. La velocidad se calculó como `decode_steps / decode_s`. Excluye la preparación de la entrada, que produce el primer token, e incluye la detección de fin. Las medidas del [sensor INA260 del módulo](https://docs.amd.com/r/en-US/ds986-kv260-starter-kit/Power-and-Electrical) se tomaron aproximadamente a 5 Hz. No incluyen la placa portadora ni el PC. No se ha medido una GPU para comparar consumo o velocidad.

## Ejercicio de Verilog reproducible

Las primeras propuestas fallaron. El módulo de la fila 4 estaba vacío y la respuesta 7 quedó truncada. Las variantes 9 y 10 tampoco se podían usar directamente. En la fila 18 se facilitó a Qwen3.5 la cabecera, el flanco de reloj y el caso de reset, dejando el incremento por completar. La petición exacta se conserva en [el lanzador](../demo_counter.py).

La respuesta incluyó `else q <= q + 1;`. El [comprobador de Yosys SAT](../check_ctr.py) verificó la transición para cualquier valor anterior de 8 bits y ambos valores de reset, incluido el paso de 255 a 0. La [repetición desde Demo-Verilog.cmd](counter-repeat.jsonl) generó el mismo código y volvió a pasar. La generación se hizo en la Kria y la comprobación formal en el PC. El circuito generado no se cargó en la placa.

## Revisión local de las evidencias

Desde la raíz del proyecto, con la herramienta de Yosys ya en la caché de uv, ejecutar en PowerShell

```powershell
$fw = ((Get-Content kria/evidence/board.txt | Select-String 'tars_kv260.bit.bin').Line -split ' ')[0]
python -m kria.review_log kria/evidence/hardware-20261230T145207Z.log --firmware-sha256 $fw
$env:UV_OFFLINE = "1"
python kria/check_ctr.py 18
python kria/check_ctr.py 1 --log kria/evidence/counter-repeat.jsonl
```

**Límites de la demo**. Chat de un turno con `/new`, 256 tokens totales y hasta 96 de salida. Los resultados corresponden a estas dos exportaciones y a este firmware. Llama 2 7B figura en el catálogo, pero falta preparar sus pesos, compilar el firmware independiente con Vitis y probarlo por UART. La instalación actual usa Ubuntu. El servicio es temporal y se inicia de nuevo tras reiniciar la placa.
