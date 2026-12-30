# Cinco modelos y seis perfiles en la FPGA de la KV260

**30 de diciembre de 2026.** La KV260 revB ha completado dos ensayos físicos por perfil. En las 374 comparaciones, las puntuaciones de todo el vocabulario coincidieron bit a bit con las referencias del PC. Se comprobaron los ciclos del núcleo, el tráfico de lectura y escritura y 24 programas de prueba en cada ejecución. El [registro de hardware](hardware-20261230T155211Z.log) y el [inventario de imágenes, referencias y huellas SHA-256](perfiles-kv260.json) permiten revisar los resultados.

| Perfil de OpenCode | Familia y procedencia | Contexto total | Imagen DDR | Comparaciones |
|---|---|---:|---:|---:|
| Qwen3 0.6B | [Alibaba](https://huggingface.co/Qwen/Qwen3-0.6B) | 256 | 663 MiB | 63/63 |
| Qwen3.5 0.8B | [Alibaba](https://huggingface.co/Qwen/Qwen3.5-0.8B) | 256 | 887 MiB | 63/63 |
| Gemma 3 270M IT | [Google DeepMind](https://huggingface.co/google/gemma-3-270m-it) | 256 | 286 MiB | 61/61 |
| Gemma 3 1B IT | [Google DeepMind](https://huggingface.co/google/gemma-3-1b-it) | 256 | 1.008 MiB | 61/61 |
| Qwen3 0.6B Code | [Ajuste de bknyaz sobre Qwen3](https://huggingface.co/bknyaz/Qwen3-0.6B-Code/tree/37268427b4a461c5c742b63ca9cb5b44dced7c61) | 256 | 663 MiB | 63/63 |
| Qwen3 0.6B · 1K | Mismo checkpoint de Alibaba, otra distribución de memoria | 1.024 | 817 MiB | 63/63 |

## Qué calcula el hardware

El [diseño TARS-mini](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/deploy/kv260) calcula las capas, la normalización final y la proyección al vocabulario. Los productos lineales usan pesos y activaciones INT8 (W8A8). El ARM tokeniza, consulta los embeddings BF16, envía las colas de instrucciones y selecciona el token de puntuación máxima. El programa de la placa abre el controlador de FPGA en exclusiva. Si la lógica programable no está disponible, falla la solicitud. El modo de referencia del PC es explícito y separado.

- En la síntesis, el acelerador ocupa [902 de los 1.248 DSP](xsa.json). El diseño funciona a 93,75 MHz. Los tiempos de 100 MHz impresos por el autotest de openTARS son estimaciones. En las mediciones de OpenCode se usan el reloj real y tiempos observados.
- Cada perfil supera 20 comparaciones con entrada agrupada y 41 o 43 comprobaciones token a token. Las dos secuencias de referencia cubren texto y chat. La exactitud numérica se refiere a esas posiciones de prueba, sin garantía sobre la calidad de las respuestas.
- El servicio temporal `kria-demo` usa un entorno de red privado sin salida a Internet y un socket Unix. El PC accede por Ethernet y SSH. Queda por ensayar el arranque en frío de esta ampliación y la desconexión física de Internet del portátil.

## Prueba de contexto

El [exportador del perfil 1K](../qwen_context.py) reutiliza dos búferes para las salidas sucesivas de las capas. Conserva los pesos, el formato de los estados y las referencias cortas de Qwen3. Al configurar 96 tokens de respuesta quedan hasta 928 para la entrada completa, incluida la plantilla. Cada turno se procesa de nuevo.

En una [consulta desde OpenCode](multi.jsonl) de 1.008 tokens de entrada con 16 reservados para responder, el modelo recuperó `ORANGE` del comienzo, generó dos tokens de texto y terminó. El procesamiento de entrada duró 99,74 s. El núcleo registró 9.344.100.572 ciclos en la petición. La prueba ocupa el presupuesto de 1.024, sin generar las 16 posiciones de salida. En otro ensayo de dos turnos contestó `OK.` en vez de recordar `TURQUOISE`. El tamaño de la ventana y la precisión del recuerdo se comprueban por separado.

En [dos sesiones nuevas](dialogue.jsonl), el modelo contestó primero la frecuencia de reloj y luego recordó el nombre de la placa, ALPHA o BRAVO, sin que figurara en la segunda pregunta. El [control del límite](context-limit.json) rechazó la misma entrada de 1.008 cuando se solicitaron 17 tokens adicionales.

## Rendimiento observado en OpenCode

Aplicamos el mismo enunciado de contar hasta 100 y un tope de 65 tokens. Las cifras son medianas de tres repeticiones por perfil con los pesos cargados. El tiempo al primer texto empieza en el puente HTTP local e incluye SSH. Los ciclos abarcan la entrada y la generación. La potencia corresponde al módulo K26, sin el portátil ni la placa portadora.

| Perfil | Entrada / salida | Decodificación (tokens/s) | Primer texto | Ciclos de FPGA | Potencia |
|---|---:|---:|---:|---:|---:|
| Gemma 3 270M IT | 39 / 30 | 30,27 | 1,34 s | 144.004.705 | 5,11 W |
| Gemma 3 1B IT | 39 / 65 | 9,70 | 2,42 s | 772.294.981 | 6,24 W |
| Qwen3 0.6B Code | 43 / 65 | 12,58 | 2,24 s | 611.251.944 | 5,70 W |
| Qwen3 0.6B · 1K | 43 / 65 | 12,59 | 2,23 s | 611.292.112 | 5,58 W |

La decodificación cuenta los pasos posteriores al primer token, incluido el que detecta el final si lo hay. Gemma 270M terminó en el número 10, con 30 tokens y 30 pasos. Los otros perfiles alcanzaron el límite y ejecutaron 64 pasos. Qwen3 Code produjo un programa de Python. Las respuestas y longitudes difieren. Estos resultados describen la velocidad durante cada tarea. Los [dos Qwen iniciales](BENCHMARK.md) tienen aparte una comparación de cinco repeticiones con ARM.

Las cuatro primeras consultas tras iniciar o cambiar de modelo tardaron entre 22,85 y 55,94 s hasta el primer texto. Todas identificaron Madrid. En una [consulta independiente](verify-live.jsonl), Qwen3 1K respondió erróneamente «Veneto» al preguntar por la capital de Italia. El cómputo en FPGA está verificado en ambos casos.

## Código y prueba funcional

- [Registro de Verilog](verilog.json). Con la misma petición guiada, Gemma 3 1B IT, Qwen3 Code y Qwen3.5 generaron contadores que pasaron la comprobación de Yosys. Gemma 270M omitió el bloque de reloj obligatorio. La prueba formal verifica la transición en un ciclo para todos los valores de 8 bits. El contador no se programó en la placa.
- [Consulta de Python](multi.jsonl). Qwen3 Code devolvió una función de dos líneas que suma sus argumentos. Recibió 36 tokens, produjo 11 y consumió 182.798.332 ciclos. El puente recibió la respuesta en 2,76 s con el modelo cargado. La prueba evalúa la generación del texto, sin ejecutar el programa.
- Para reproducir las comprobaciones guardadas, usar `python -m kria.counter_report` con Yosys disponible en la caché local de uv. Para generar de nuevo el contador en la FPGA, usar `.\Demo-Verilog.cmd --model gemma-3-1b-it` o `.\Demo-Verilog.cmd --model qwen3-0.6b-code`.

## Cómo verificarlo

Desde la raíz del proyecto en PowerShell, con la placa conectada y sin otras consultas, ejecutar

```powershell
.\Probar-Kria.cmd --models
python -m kria.probe --model gemma-3-270m-it --ask "What is the capital of Italy?" --output 20
python -m kria.review_multi kria/evidence/hardware-20261230T155211Z.log
```

El segundo comando usa OpenCode real y exige una línea nueva del servicio con el modelo solicitado, `backend=fpga` y ciclos positivos. El tercero revisa el ensayo guardado con las referencias de esta carpeta, sin volver a programar la placa. Para repetir la serie ampliada en un archivo nuevo, usar `../qwen35_venv/Scripts/python.exe -X utf8 -m kria.trials --log ../more-models/repeticion.jsonl`. El ensayo del perfil 1K necesita el tokenizador de la exportación en el PC.

## Procedencia de los pesos

- Gemma 3 [270M IT](https://huggingface.co/unsloth/gemma-3-270m-it/tree/23cf460f6bb16954176b3ddcc8d4f250501458a9) y [1B IT](https://huggingface.co/unsloth/gemma-3-1b-it/tree/5b11413a10db4e486ef16a20101fd028f8f2499c) proceden de las copias públicas de Unsloth. Comparamos los SHA-256 de los pesos con los de Google. El tokenizador 270M marca como especiales dos delimitadores de imagen de forma distinta. El perfil admite solo texto. En 1B también coinciden los pesos exportados y la referencia de 41 posiciones de openTARS. Se aplican las condiciones de Gemma.
- [Gemma 270M](../gemma270.py) adapta la arquitectura de 1B a 18 capas de 640 componentes y una red intermedia de 2.048. Los ensayos emplearon el mismo firmware que los Qwen. No hizo falta instalar Vivado.
- Los perfiles comparten un búfer de trabajo de 1 GiB. La columna de imagen DDR excluye las tablas BF16 y los archivos de instrucciones que se mapean por separado. La ampliación se instaló en `~/kv260-multi`. La instalación anterior sigue en `~/kv260` con los datos originales de Qwen compartidos por enlaces físicos. No sobrescribir esos archivos.
- [PYNQ-Z2](PYNQ-Z2.md), [los modelos ternarios y otras alternativas en KV260](OTROS-MODELOS.md) y [las tarjetas de mayor capacidad](FPGA-MAYOR.md) quedan fuera de estas mediciones y del servicio actual.
