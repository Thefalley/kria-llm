# Modelos de lenguaje en PYNQ-Z2

**Revisión del 30 de diciembre de 2026.** Todas las velocidades y pruebas en placa proceden de los autores. No hemos ejecutado estos modelos en una PYNQ-Z2. Los cuatro proyectos identifican expresamente la Z2. Sus diseños de FPGA no se pueden cargar en la Kria KV260.

Para una primera prueba de generación elegiría **TinyStories 15M** por su tamaño y porque dispone de un diseño listo para cargar. Para ensayar OpenCode elegiría **Qwen2.5-Coder**. Para comprobar cuánto cálculo puede asumir la lógica programable (PL), **SmolLM2** ofrece la prueba más detallada.

| Proyecto | Qué calcula la PL | Resultado publicado por el autor | Qué falta preparar |
|---|---|---|---|
| [JonathE0 · TinyStories 15M y 110M][jon] | Productos matriz-vector INT8. El ARM hace atención, normalización y muestreo. | 50,7 y 7,9 tokens/s con dos hilos ARM. Solo ARM da 18,5 y 3,2 respectivamente. | En PYNQ 3.1.1, convertir los pesos y compilar el programa C. Incluye `matvec.bit` y `.hwh`. |
| [JonathE0 · Qwen2.5-Coder-0.5B-Instruct][jon] | Productos matriz-vector con capas de 4 bits y salida de 8 bits. | 3,7 tokens/s de generación frente a 2,0 solo ARM. Prueba de 128 tokens con selección voraz. | En PYNQ 3.1.1, preparar `.qwb`, compilar el programa C y aumentar a 320 MiB la reserva de memoria contigua (CMA). Incluye `qwen.bit` y `.hwh`. |
| [Adeeb-ali · SmolLM2-135M-Instruct][adeeb] | En v2.2 la red completa devuelve los 40 mejores candidatos por token. El ARM tokeniza y elige el primero. | [Cero diferencias en 61 posiciones][tinylog]. Entre 12,55 y 9,68 tokens/s en pruebas de ocho pasos iniciadas en las posiciones 16 y 1000. | En PYNQ 2.5, generar pesos INT8 de 172 MB y copiar el tokenizador. Incluye `tinychat_v2.bit` y `.hwh`. |
| [GaussianDoge · Stories260K][gauss] | Cinco capas INT8 y caché de claves y valores. El ARM elige el token y envía el texto por UART. | El autor describe una prueba con «Once upon» y contexto de 512 posiciones. Sin velocidad publicada en la guía. | Usar el XSA con bitstream incluido y compilar la aplicación ARM con Vitis 2025.1. Arranca mediante JTAG, sin Linux. |
| [beihaixingchen · TinyLLMStory-zh][bei] | Procesamiento inicial y bucle de generación en PL para un modelo chino de cuentos de 1,45 millones de parámetros. | 203,66 tokens/s al dividir 128 tokens generados entre la mediana de 0,62850 s por petición, con 20 tokens de entrada. Cinco ejecuciones exactas frente a la referencia Q6. | Pesos y tokenizador incluidos. El flujo publicado requiere generar el bitstream con Vivado y Vivado HLS 2018.2 para PYNQ 2.5. |

Las cifras no son comparables entre filas. Cambian el modelo, la precisión, el trabajo del ARM y el intervalo cronometrado. En particular, el [ensayo de SmolLM2][tinytest] a posición 1000 mide ocho pasos sintéticos y no procesa una petición real de mil tokens.

## Cómo reproducir y verificar cada opción

### JonathE0

Se comprobaron las cabeceras de ambos [bitstreams y la disponibilidad de sus ficheros de descripción][overlays]. El proyecto no incluye pesos convertidos.

- **TinyStories**. Obtener [stories15M.bin y stories110M.bin][stories] y el [tokenizador de llama2.c][token]. Convertir con [bin2q80.py][bin2q]. Los pesos INT8 ocupan aproximadamente 17 y 116 MB. La reserva de 128 MiB predeterminada basta según el autor, con poco margen en 110M. Usar `FPGA_CHECK=1` para repetir cada producto en CPU y comparar.
- **Qwen Coder**. Partir del [GGUF FP16 oficial][qgguf] y del [tokenizador de Qwen][qtok]. El [script de calibración][calib] necesita `models/data/wikitext-2-raw/wiki.train.raw`. Generar la matriz de importancia, cuantizar con llama.cpp y validar el fichero de 390 MiB con `tools/qwb_check.py`. El [programa C][qcode] utiliza unos 263 MB de pesos en CMA. La salida se restringe a 65.536 tokens del vocabulario, lo que puede afectar a identificadores y a otros idiomas. Contexto predeterminado de 1024 tokens.
- El autor declara una diferencia absoluta máxima de 0,00024 en 9216 productos de Qwen frente al ARM. Para OpenCode aún haría falta adaptar la interfaz de consola a una API de chat y validar el límite conjunto de entrada y salida.

### Adeeb-ali

Fijar [SmolLM2-135M-Instruct][smol] a la revisión indicada por el autor. Seguir la preparación A2 o Docker de [TinyChat-Z2][adeeb]. Comparar la suma de `tinychat_INT8.bin` antes de usar el [diseño v2][tinyhw]. El [programa Python][tinycode] emplea `Xlnk` de PYNQ 2.5 y reserva además 12,3 MB para la caché. Su máximo es 1024 posiciones. Antes de admitir peticiones externas, validar la longitud de entrada y añadir un tiempo máximo de espera de la PL.

La comprobación de referencia es [test_v2.py][tinytest]. Compara identificadores y valores de los 40 mejores candidatos en cada posición. Exigir 61 posiciones y cero diferencias en `results/test_v2.json`. El archivo publicado contiene también respuestas de chat.

### GaussianDoge

Los [dos bancos de pesos INT8][banks] están en el repositorio. Se comprobó que el índice de [accelerator_wrapper.xsa][xsa] contiene `accelerator_wrapper.bit`, los ficheros de descripción y `ps7_init.tcl`. Crear la plataforma en Vitis a partir del XSA y compilar [la aplicación ARM][arm]. Validar por UART a 115200 baudios que el texto comienza por «Once upon a time». Una coincidencia de ese prefijo solo acredita una prueba básica.

### beihaixingchen

Usar los [pesos Q6W y su manifiesto][q6], el [tokenizador SentencePiece][sp] y el [generador de referencia PyTorch][golden]. El fichero QAT del paso 25.000 es el predeterminado. La variante anterior al ajuste corresponde al paso 23.900. El [script de construcción][build] genera el diseño. Para reproducir la medición se necesitan las proyecciones W1 y W3 en paralelo. Comparar los 128 identificadores generados y los 128 máximos de logits en cada repetición.

## Sumas SHA-256

Las primeras cuatro sumas proceden de los metadatos de los modelos en Hugging Face enlazados arriba. La quinta es la referencia de la imagen INT8 publicada por Adeeb-ali. Los modelos grandes no se descargaron ni se convirtieron durante esta revisión.

```text
cd590644d963867a2b6e5a1107f51fad663c41d79c149fbecbbb1f95fa81f49a  stories15M.bin
515267168726a1ed1317a64a408492e6af3b67c1f71c5bd98c01d9d721803a24  stories110M.bin
bb69b303c65113199b19c72f9c75bca449200b6cdf807e0f7d8822f669c02e64  qwen2.5-coder-0.5b-instruct-fp16.gguf
5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c  model.safetensors
6a75f65fd42d925d3cdba99d2f4d3cd17bd55b8e9501b8073476508698178f7f  tinychat_INT8.bin
```

Estas cuatro sumas se calcularon sobre los bytes publicados en GitHub. Las dos de Q6W coinciden con las indicadas por el autor. En los bancos de texto `.mem`, una conversión de saltos de línea altera la suma.

```text
2b39170ac7a0c67574a75e775ccc8e48ca204f9f1aedfadf81eb57796342cf98  weights_b_main.mem
e7cb8deab62039f3ed3761db46b63439fa26209e88708a9d2b5e8a178bea5a75  weights_b_tail.mem
ddeaa72c5923f2c445a7543cf53dc13dffc674f53f49f822c0653ef6735c4c90  tinyllamas_zh_story_q6w_qat_lr1e6.bin
4edc130ef84cbb4450667a3e74ad5f8403608b3f90247256c006ec3604c7a0bf  tinyllamas_zh_story_q6w.bin
```

[jon]: https://github.com/JonathE0/pynq-z2-llm/tree/7fb045faf65a8df8afd6a7daba68b15a9cda874f
[overlays]: https://github.com/JonathE0/pynq-z2-llm/tree/7fb045faf65a8df8afd6a7daba68b15a9cda874f/overlay
[stories]: https://huggingface.co/karpathy/tinyllamas/tree/0bd21da7698eaf29a0d7de3992de8a46ef624add
[token]: https://github.com/karpathy/llama2.c/blob/350e04fe35433e6d2941dce5a1f53308f87058eb/tokenizer.bin
[bin2q]: https://github.com/JonathE0/pynq-z2-llm/blob/7fb045faf65a8df8afd6a7daba68b15a9cda874f/tools/bin2q80.py
[qgguf]: https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/tree/ebb2015119c907b064c512bf053e945850b5875f
[qtok]: https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct/blob/ea3f2471cf1b1f0db85067f1ef93848e38e88c25/tokenizer.json
[calib]: https://github.com/JonathE0/pynq-z2-llm/blob/7fb045faf65a8df8afd6a7daba68b15a9cda874f/tools/qwen_calib_data.py
[qcode]: https://github.com/JonathE0/pynq-z2-llm/blob/7fb045faf65a8df8afd6a7daba68b15a9cda874f/qwen/qwen.c
[adeeb]: https://github.com/Adeeb-ali/LLm_on_fpga/tree/8e2dcf63fe1ea51b0f30cfe6442bcd0543a883a2
[smol]: https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac
[tinyhw]: https://github.com/Adeeb-ali/LLm_on_fpga/tree/8e2dcf63fe1ea51b0f30cfe6442bcd0543a883a2/jupyter/optimised_tinyllm/hw
[tinytest]: https://github.com/Adeeb-ali/LLm_on_fpga/blob/8e2dcf63fe1ea51b0f30cfe6442bcd0543a883a2/jupyter/optimised_tinyllm/test_v2.py
[tinycode]: https://github.com/Adeeb-ali/LLm_on_fpga/blob/8e2dcf63fe1ea51b0f30cfe6442bcd0543a883a2/jupyter/optimised_tinyllm/src/tinychat2.py
[tinylog]: https://github.com/Adeeb-ali/LLm_on_fpga/blob/8e2dcf63fe1ea51b0f30cfe6442bcd0543a883a2/jupyter/optimised_tinyllm/results/test_v2.json
[gauss]: https://github.com/GaussianDoge/llama2_accelerator/tree/8d135bceb05e2eb3c44f241fbca437e21de36cbc
[banks]: https://github.com/GaussianDoge/llama2_accelerator/tree/8d135bceb05e2eb3c44f241fbca437e21de36cbc/mem
[xsa]: https://github.com/GaussianDoge/llama2_accelerator/blob/8d135bceb05e2eb3c44f241fbca437e21de36cbc/accelerator_wrapper.xsa
[arm]: https://github.com/GaussianDoge/llama2_accelerator/tree/8d135bceb05e2eb3c44f241fbca437e21de36cbc/baremetal
[bei]: https://github.com/beihaixingchen/tinyllm-pynq-z2/tree/f86869b98f44c53b16a177d99992e1512cd15811
[q6]: https://github.com/beihaixingchen/tinyllm-pynq-z2/tree/f86869b98f44c53b16a177d99992e1512cd15811/quantization/artifacts
[sp]: https://github.com/beihaixingchen/tinyllm-pynq-z2/blob/f86869b98f44c53b16a177d99992e1512cd15811/tok4096.model
[golden]: https://github.com/beihaixingchen/tinyllm-pynq-z2/blob/f86869b98f44c53b16a177d99992e1512cd15811/scripts/prepare_e2e.py
[build]: https://github.com/beihaixingchen/tinyllm-pynq-z2/blob/f86869b98f44c53b16a177d99992e1512cd15811/scripts/build_autonomous_overlay.tcl

## Kits locales sin validación en placa

La PYNQ-Z2 usa un Zynq-7020. Cada una de estas dos propuestas tiene su propio diseño programable. Ninguna se ofrece en el menú de la Kria.

- Qwen2.5-Coder se preparó en el laboratorio con bitstream, HWH, código y pesos externos. La conversión Q4_0 carece de la calibración del autor. Falta comparar la salida del kernel programable con los vectores locales y confirmar actividad real de la PL.
- SmolLM2 sigue en fase experimental. Los pesos exportados difieren del SHA-256 publicado. La prueba de referencia local solo reproduce 59 de 61 primeros candidatos del autor. Verificar por separado el archivo local y la referencia de publicación. No presentar este resultado como verificación en FPGA.
