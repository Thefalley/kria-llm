# LLM locales en la Kria KV260 desde OpenCode

**Informe de laboratorio y borrador para GitHub · 30 de diciembre de 2026**

Queremos que el público elija un modelo en `/models`, escriba una pregunta y vea en la placa qué cálculo ha producido la respuesta. El portátil ejecuta OpenCode. La Kria KV260 Vision AI Starter Kit revB ejecuta la inferencia con su FPGA y sus cuatro Cortex-A53. El servicio rechaza las consultas si falta el acelerador. No hay un modelo de CPU de respaldo.

**Resultado** · Seis modelos con aceleración física, siete perfiles y dos diseños alternativos. El menú de OpenCode muestra los seis perfiles de Qwen y Gemma con openTARS o un perfil de Microsoft BitNet con el circuito ternario.

**Objetivo pendiente** · Conseguir que la lógica programable reciba los tokens de entrada y genere la secuencia completa sin cálculos del modelo en el ARM. Hoy seguimos usando el procesador. La sección [Siguiente diseño](#siguiente-diseño) define cómo demostrar el cambio.

[Web de la charla](https://fpga-conference.txokofoto.com/) · [Vídeo de OpenCode en la KV260](https://youtu.be/W5XRXRKuuD4) · [Presentación portátil 1.4](Kria-KV260-v1.4.html) · [Guía de operación](kria/README.md) · [Candidatos para la KV260](kria/evidence/OTROS-MODELOS.md)

## Arquitectura

```mermaid
flowchart LR
    subgraph PC[Portátil]
        O[OpenCode] --> API[API local]
    end
    subgraph K[Kria K26]
        A[Ubuntu en ARM] -->|Instrucciones| P[FPGA]
        P -->|Resultados| A
        P <--> D[(DDR4)]
        A <--> D
    end
    API <-->|SSH por Ethernet| A
```

La placa arranca Ubuntu 24.04.5, kernel `6.8.0-1047-xilinx`, con 4 GB de DDR4. Un único servicio temporal, `kria-demo`, controla el hardware y atiende un socket Unix. Su red privada carece de ruta de salida. El portátil mantiene la conexión Ethernet directa. Queda por repetir el ensayo de principio a fin tras apagar la placa y desconectar físicamente el acceso a Internet del portátil.

| Operación | openTARS con Qwen y Gemma | BitNet con caché F32 |
|---|---|---|
| Plantilla, tokenización y lectura del vector inicial | ARM | ARM |
| Proyecciones lineales de atención y red de cada capa | FPGA, W8A8 | Cuatro motores ternarios en FPGA |
| Atención, RoPE y normalizaciones | FPGA | ARM en este modo, con operaciones auxiliares de la red de avance en FPGA |
| Proyección de salida | FPGA sobre todo el vocabulario | FPGA propone candidatos y ARM recalcula las puntuaciones de la selección |
| Selección del siguiente token y bucle de generación | ARM | ARM |
| Interfaz y envío del texto | OpenCode en PC, puente SSH | El mismo puente |

Un modelo tiene que registrar actividad nueva del acelerador durante una pregunta para entrar en la demo. Cada diseño ocupa la FPGA completa. El cambio entre ambos sustituye la configuración de la lógica programable. Los cambios de perfil dentro de openTARS reutilizan el circuito.

## Seis perfiles de openTARS

Son cinco juegos de pesos. Qwen3 base tiene dos distribuciones de memoria. El contexto incluye la plantilla, el historial cuando se admite y la respuesta reservada. En OpenCode reservamos como máximo 96 tokens de salida.

| Perfil | Origen | Contexto | Decodificación en caliente | Comparaciones exactas |
|---|---|---:|---:|---:|
| Qwen3 0.6B | Alibaba | 256 | 12,59 tokens/s | 63/63 |
| Qwen3 0.6B · 1K | Alibaba | 1.024 | 12,59 tokens/s | 63/63 |
| Qwen3.5 0.8B | Alibaba | 256 | 7,05 tokens/s | 63/63 |
| Qwen3 0.6B Code | bknyaz, sobre Qwen3 | 256 | 12,58 tokens/s | 63/63 |
| Gemma 3 270M IT | Google DeepMind | 256 | 30,27 tokens/s | 61/61 |
| Gemma 3 1B IT | Google DeepMind | 256 | 9,70 tokens/s | 61/61 |

Las 374 comparaciones cubren dos secuencias por perfil en dos modos de ejecución. La FPGA reprodujo bit a bit las puntuaciones de la referencia cuantizada en las posiciones ensayadas. La velocidad es la mediana de cinco ejecuciones para Qwen3 y Qwen3.5 con 256 posiciones y de tres para los otros cuatro perfiles. Gemma 270M terminó en el número 10 y generó 30 tokens. Los demás llegaron al límite de 65. Las cifras de decodificación excluyen la preparación de la entrada.

- El [XSA de openTARS](kria/evidence/xsa.json) identifica la pieza `xck26-sfvc784-2LV-c` y 902 de 1.248 DSP en síntesis. Medimos 93,75 MHz en el núcleo y 214,29 MHz en el bus. La ocupación de recursos y los ciclos de una petición miden cosas diferentes.
- Con el modelo cargado, Qwen3 Code generó una suma en Python en 2,76 s. Al cambiar los pesos desde la SD observamos entre 22,85 y 55,94 s hasta el primer texto. Conviene cargar el modelo antes de salir al escenario.
- Con 1.008 tokens de entrada y 16 reservados, Qwen3 1K recuperó la palabra `ORANGE` del comienzo del texto. Procesar la entrada llevó 99,74 s. El mismo caso con 17 reservados se rechazó. El modelo también falló otra prueba de memoria.
- [Registro de hardware](kria/evidence/hardware-20261230T155211Z.log) · [Perfiles y referencias](kria/evidence/MODELOS.md) · [Método de medición](kria/evidence/BENCHMARK.md) · [Consultas reales](kria/evidence/multi.jsonl)

## BitNet de Microsoft

El [modelo BitNet b1.58 2B4T](https://huggingface.co/microsoft/bitnet-b1.58-2B-4T/tree/04c3b9ad9361b824064a1f25ea60a8be9599b127) procede de Microsoft. El [proyecto oficial](https://github.com/microsoft/BitNet) publica motores de CPU y GPU. La adaptación para la KV260 corresponde a [MerlijnW70](https://github.com/MerlijnW70/bitnet-kv260/tree/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b). Los valores de los pesos de las matrices ternarias son −1, 0 y +1. Esto permite restar, omitir o sumar la activación.

### Medición en nuestra KV260

| Prueba | Resultado | Evidencia |
|---|---|---|
| Integridad | 10 archivos verificados en la placa. Los datos se contrastaron con el modelo original de Microsoft | [Huellas de los pesos](kria/evidence/bitnet-weights.sha256) |
| Hardware | 30 capas, 4 motores, reloj real de 187.499.999 Hz y salida ternaria en FPGA con selección de 256 candidatos | [Huellas del diseño y del ejecutable](kria/evidence/bitnet-build.sha256) |
| Comparación por etapas | 104/104 comparaciones enteras exactas en 8 posiciones. Las etapas flotantes superaron los umbrales de similitud y coincidieron los 8 tokens ganadores | [Registro completo](kria/evidence/bitnet-stages.log) |
| Generación determinista | 6/6 entradas y 97/97 identificadores de salida iguales a la [referencia del proyecto](https://github.com/MerlijnW70/bitnet-kv260/blob/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b/selftest/expected_ids.json) | [Salida de la Kria](kria/evidence/bitnet-ids.json) |
| OpenCode | 1.024 posiciones configuradas, hasta 96 tokens de salida. Usar `/new` para cada pregunta | [Seis peticiones reales](kria/evidence/bitnet-opencode.jsonl) |

Con el modelo cargado se pidió contar del 1 al 100 con un límite de 65 tokens. Las tres respuestas llegaron al número 22 antes del límite. Las tasas fueron 14,54, 15,06 y 15,07 tokens/s. La **mediana fue 15,06 tokens/s**, con 2,02 s hasta el primer texto, 6,40 s de petición completa y 5,68 W en el módulo K26. Las tres peticiones registraron 11.358 transferencias de salida por motor, 45.432 en total por petición.

El programa C de BitNet cuenta los tokens generados y mide el tramo de generación según su propio bucle. Con una respuesta que termina de forma natural incluye el token de fin. En el ensayo de 65 tokens hizo 65 pasos, frente a los 64 cronometrados con openTARS. El contador de DMA suma las transferencias de resultados de los cuatro motores tras comprobar sus registros de fin e inactividad. Es una unidad distinta de los ciclos de TARS. No se puede deducir una aceleración frente a otro modelo ni convertir las transferencias directamente en ciclos.

**Tres preguntas desde OpenCode**

- La capital de España produjo `Madrid` en 2,02 s con 4.656 transferencias.
- Para una suma, el modelo generó este código en 3,32 s con 13.984 transferencias.

```python
def add(a, b):
    return a + b
```

- Para el contador de Verilog registramos 51.160 transferencias. El modelo escribió `always @(posedge clk or reset)`. El enunciado exigía `always @(posedge clk)` con reset síncrono. El filtro rechazó el módulo antes de Yosys.

### Cómo se adaptó BitNet

El [diseño del autor](https://github.com/MerlijnW70/bitnet-kv260/blob/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b/ENVIRONMENT.md) usa un circuito de 200 MHz y declara 168 DSP. El fichero de referencia de tokens procede de un diseño anterior de 250 MHz. Aquí el reloj solicitado de 200 MHz se redondeó a 187,5 MHz. Ajustamos el árbol de dispositivos a esa frecuencia y comprobamos el reloj real antes de acceder al acelerador. Conservamos el bitstream publicado.

En Ubuntu instalamos GCC, Make y las cabeceras de desarrollo de C. Compilamos [u-dma-buf](https://github.com/ikwzm/udmabuf/tree/0c45271c2331a002baedb9253dcfda9155802dad) para el kernel activo. El módulo externo se carga temporalmente y Linux indica que carece de firma. La política de firmas no se modificó. Una actualización del kernel exige recompilarlo. El primer intento de reserva falló por falta de un bloque contiguo. Tras liberar las páginas grandes de TARS, sincronizar, descartar caché limpia de ficheros y compactar la memoria, Linux asignó 520 + 8 + 80 MiB dentro de los 800 MiB de CMA. Se mantuvo la configuración de arranque existente.

El [adaptador de compilación](kria/build_bitnet.py) añade contadores al código C. El [servicio](kria/bitnet_worker.py) exige la identidad del circuito, la frecuencia, los tres búferes y `--head fabric`. El [control de cambio](kria/switch.py) valida los ficheros y ejecuta las comparaciones antes de ofrecer el modelo. El chequeo propio sustituye al diagnóstico general del autor que exige 1.000 MiB de CMA. Solo se ejecutó el apartado de reloj de ese diagnóstico. El ensayo por etapas usa el contexto predeterminado del programa, 2.048 posiciones, con ocho posiciones probadas. El perfil de OpenCode y las seis comparaciones de generación usan 1.024.

## Ensayo en el equipo preparado

Usar PowerShell desde esta carpeta. El alias SSH `kria` necesita una clave propia de quien realiza el ensayo. La contraseña de administración se introduce de forma interactiva en la operación de cambio. El perfil aislado de OpenCode 1.19.6 proporciona chat de texto con herramientas desactivadas.

```powershell
ssh kria hostname
.\Probar-Kria.cmd --models
.\Verificar-FPGA.cmd
.\Probar-Kria.cmd
```

En OpenCode, abrir `/models` y usar `/new` para cada ejercicio, salvo en el perfil Qwen3 1K con historial. Abrir [Ver-Kria.cmd](Ver-Kria.cmd) para ver las mediciones del servicio. Cambiar de diseño solo con la placa dedicada a la demo y sin consultas en curso. Abrir una sesión nueva tras el cambio.

| Acción | Lanzador en Windows |
|---|---|
| Usar el modelo que ya está cargado | [Probar-Kria.cmd](Probar-Kria.cmd) |
| Comprobar una respuesta y sus contadores | [Verificar-FPGA.cmd](Verificar-FPGA.cmd) |
| Cambiar al diseño de Microsoft BitNet y abrir OpenCode | [Activar-BitNet.cmd](Activar-BitNet.cmd) |
| Volver a los seis perfiles Qwen y Gemma | [Volver-OpenTARS.cmd](Volver-OpenTARS.cmd) |
| Cargar y verificar openTARS después de arrancar la Kria | [Iniciar-Kria.cmd](Iniciar-Kria.cmd) |
| Abrir las diapositivas en Edge con monitor en directo | [Presentar-Kria.cmd](Presentar-Kria.cmd) |

El cambio de diseño puede durar varios minutos. Los datos están en `~/kv260-multi` y `~/bitnet-kv260`. La conexión SSH reutiliza el cliente de `~/kv260`. Se puede ejecutar `python -m kria.bitnet_trials --out ensayo-nuevo.jsonl` con BitNet activo para registrar seis consultas. El fichero debe ser nuevo y guarda los textos completos.

**Ejercicio de conferencia** · Pedir un contador síncrono de 8 bits con reset. El [enunciado](kria/demo_counter.py) fija la interfaz para poder verificar la salida. Ejecutar `.\Demo-Verilog.cmd --model qwen3-0.6b-code` con openTARS activo. Yosys comprueba en el PC el reset, el incremento y el paso de 255 a 0. El circuito del contador se verifica sin programarlo en la placa.

Qwen3 Code, Gemma 3 1B IT y Qwen3.5 pasaron la [prueba de Verilog](kria/evidence/verilog.json). Gemma 270M omitió el flanco de reloj y BitNet añadió un evento de reset. Es un ejemplo de por qué conviene enseñar la comprobación funcional junto a los contadores de inferencia.

## Siguiente diseño

La ruta más corta hacia inferencia íntegra en la FPGA parte de [TARS-mini](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f). Ya ejecuta todas las capas y la proyección final. Empezaría con Qwen3 0.6B, 256 posiciones y selección determinista.

| Hito propuesto | Qué añadir al hardware | Cómo decidir si está terminado |
|---|---|---|
| 1. Selección de token | Reducción de máximo con índice sobre las puntuaciones del vocabulario | Mismos índices que la referencia, incluidos empates. El ARM deja de leer el vector completo |
| 2. Entrada de la capa inicial | Direccionamiento de la tabla de embeddings BF16 en DDR desde el ID | Igualdad de vectores para tokens normales y especiales, sin copia por token desde ARM |
| 3. Generación autónoma | Secuenciador que actualice posición y caché, realimente el token y detenga la secuencia por fin o límite | Una sola orden de inicio. La FPGA emite la secuencia sin decisiones del ARM entre tokens |
| 4. Prueba pública | Contadores de tokens, lecturas, escrituras, ciclos y trazas del bus de control | Repetir las referencias y revisar que el ARM solo prepara y recoge la petición. Medir velocidad, consumo y temporización tras implementación |

Ese objetivo cubre el cálculo desde IDs de entrada hasta IDs de salida. Si queremos que la FPGA reciba y devuelva texto, también falta trasladar el tokenizador y el decodificador. Eliminar el ARM incluso para arrancar y comunicar requiere otro diseño del sistema. Los tres alcances deben describirse por separado.

### Vivado

Para modificar TARS-mini elegiría **Vivado ML Standard 2025.2**, la versión que figura en el XSA. [AMD incluye los Kria SOM en Standard](https://docs.amd.com/r/2025.2-English/ug973-vivado-release-notes-install-license/Supported-Devices). Para reconstruir el acelerador ternario partiría de [Vivado 2026.1, según su autor](https://github.com/MerlijnW70/bitnet-kv260/blob/a1dcfed6deb55f15e4188a9f48ee01ba4f62f43b/ENVIRONMENT.md). Ambos diseños publicados se pueden cargar en la Kria sin Vivado.

Para un entorno compatible con ambas versiones, Ubuntu 22.04.5 x86-64 o Windows 11 24H2. Windows 10 Home queda fuera de las listas de [2025.2](https://docs.amd.com/r/2025.2-English/ug973-vivado-release-notes-install-license/Supported-Operating-Systems) y [2026.1](https://docs.amd.com/r/2026.1-English/ug973-vivado-release-notes-install-license/Supported-Operating-Systems). [Vivado 2026.1 requiere un archivo de licencia](https://docs.amd.com/r/2026.1-English/ug973-vivado-release-notes-install-license/Supported-Devices-and-Features).

## Auditoría sin la placa

En un entorno Python 3.11 o posterior con los ficheros de evidencia, ejecutar desde la raíz del proyecto los comandos siguientes. Los dos primeros revisan registros ya guardados. La prueba de Yosys requiere una copia local de la herramienta de verificación preparada con uv.

```powershell
python -m kria.review_multi kria/evidence/hardware-20261230T155211Z.log
python -m kria.review_bitnet
python -m kria.counter_report
python -m unittest discover -s kria -t .
```

[Referencia de BitNet](kria/evidence/bitnet-reference.json) contiene solo identificadores de los seis casos publicados por MerlijnW70. [Código de la prueba de OpenCode](kria/bitnet_trials.py) y [comprobación de las mediciones](kria/review_bitnet.py). Las capturas de la versión portátil muestran actividad registrada, mientras que [el monitor local](http://127.0.0.1:8276/?tecnica#monitor) consulta la placa.

## Preparación de la publicación

La guía describe el equipo de laboratorio ya configurado. Antes de anunciar que cualquiera puede reproducirlo desde una SD limpia, quedan estos pasos.

- [ ] Crear un repositorio limpio con la integración propia y su licencia. Conservar atribuciones, revisiones y enlaces de los proyectos originales. Revisar la licencia de cada modelo y recurso gráfico.
- [ ] Fijar dependencias del PC, tokenizadores, herramientas de exportación, configuración de Ubuntu y compilación del controlador. Incorporar los scripts auxiliares que hoy viven fuera de la carpeta. Documentar la creación del alias SSH con datos ficticios.
- [ ] Publicar instrucciones para descargar y comprobar los pesos desde sus fuentes. Excluir pesos, archivos de la SD, claves, rutas personales, historial de OpenCode, entornos locales y carpetas generadas por Vivado.
- [ ] Seleccionar únicamente preguntas de prueba y registros revisados. Incluir pruebas automatizadas, versiones, huellas de los diseños y un ejemplo con fallo real. Repetir desde un clon limpio en otra tarjeta.
- [ ] Ensayar el arranque en frío, la pérdida de conexión con la placa y la demo sin Internet. Grabar la pantalla y el monitor de la misma pregunta. Identificar las capturas guardadas como tales.

Fuera de los resultados de esta placa quedan Llama 2 7B, TeLLMe y las propuestas para [PYNQ-Z2](kria/evidence/PYNQ-Z2.md) y [Alveo](kria/evidence/FPGA-MAYOR.md). Cada una necesita su propia prueba física.
