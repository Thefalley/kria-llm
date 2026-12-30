# FPGA Conference · Un LLM local en la Kria KV260

[Presentación en directo en Edge](Presentar-Kria.cmd) · [Versión 1.0 portátil](Kria-KV260-v1.0.html) · [Comparación ARM y FPGA](kria/evidence/BENCHMARK.md)

**Objetivo de la demo** — Con la salida a Internet desconectada, abrir OpenCode, escribir `/models`, elegir Kria y hacer una pregunta nueva. Mostrar la respuesta y los ciclos de la lógica programable (PL). El portátil sirve de terminal. El modelo y la inferencia residen en la KV260 Vision AI Starter Kit.

**Primera sesión completada el 30 de diciembre de 2026** · [Resultados de la KV260 física](kria/evidence/RESULTADOS.md). Qwen3 y Qwen3.5 han respondido a través de OpenCode. Se ha probado el cambio de modelo y el regreso a Qwen3. Para repetirlo en este equipo, abrir `Probar-Kria.cmd` y `Ver-Kria.cmd`. Tras un reinicio de la placa usar antes `Iniciar-Kria.cmd`.

[Plan de pruebas paso a paso](#plan-de-pruebas) · [Guía de instalación y comandos](kria/README.md) · [Ficha para cada ensayo](kria/ENSAYO.md)

| Preparación | Estado de partida |
|---|---|
| Dos microSD de Ubuntu | El registro de grabación confirma la misma imagen verificada en ambas y el estado LISTA. Reservar la segunda como respaldo. |
| Paquete de los dos Qwen | SHA-256 comprobado en el PC. Paquete y dependencias disponibles sin Internet. |
| OpenCode en el portátil | Selector y consultas reales por SSH. Error explícito con el motor detenido. |
| KV260 física | Cuatro autotests completos, 126 comparaciones exactas, generación y mediciones. Motor aislado de Internet. Pendiente el ensayo con salida exterior desconectada en el PC y un segundo arranque en frío. |

## Alcance del selector

| Nombre en OpenCode | ID | Conexión física | Estado de preparación |
|---|---|---|---|
| Kria — Qwen3 0.6B | `kria/qwen3-0.6b` | Ethernet local, SSH | INT8 de 662 MiB, 24 casos y 43 pasos de referencia |
| Kria — Qwen3.5 0.8B | `kria/qwen3.5-0.8b` | Mismo firmware, otra imagen de pesos | INT8 de 887 MiB, 24 casos y 43 pasos de referencia |
| Kria — Llama 2 7B | `kria/llama2-7b` | UART con firmware K1 | Puente y parche del SDK. Pendientes Vitis, pesos y arranque independiente |

Con una placa, priorizar el cambio entre los dos Qwen. Llama exige otro arranque. Para cambiar entre los tres sin reiniciar se necesitan dos placas preparadas o portar Llama a un acelerador compatible con Linux. La aparición de los tres en el selector solo confirma el catálogo.

## Registro del ensayo en el PC · 30 de diciembre de 2026

Se abrió el selector real de OpenCode 1.19.6 y se comprobaron los tres nombres. Sin la placa, la opción Llama devolvió un error y no se redirigió a otro modelo. Pasaron 25 pruebas locales. Las pruebas de enrutamiento utilizaron respuestas simuladas.

La prueba de generación usó la referencia numérica de openTARS con los pesos INT8 reales de Qwen3. En una primera prueba, el modelo repitió «One word.» y detectamos que la CLI añadía comillas. Se corrigió el envío por entrada estándar y se ensayó otra pregunta.

```powershell
.\Kria.cmd --golden --ask "What is the capital of France?" --output 12
```

OpenCode devolvió «The capital of France is Paris.» con 26 tokens de entrada, 7 de salida y 0 ciclos del acelerador. Se repitió por SSH con la KV260, con los mismos tokens de entrada y salida y 130.069.603 ciclos en la primera solicitud.

## Opciones

| Ruta | Ventaja | Coste o límite |
|---|---|---|
| [openTARS](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f) con [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) INT8 | Primera elección. Bitstream incluido, Ubuntu 22.04 y referencia numérica. El autor publica 0,07 s/token en contexto corto. | Contexto inicial de 256 tokens entre plantilla, entrada y salida. Capacidad limitada para programar. |
| openTARS con Qwen3.5-0.8B | Mismo firmware, otra exportación. Comparar calidad con los mismos ejemplos. | El autor publica 0,13 s/token. No asumir que resuelve el límite de contexto. |
| [llama-fpga](https://github.com/adamgallas/llama-fpga) con Llama 2 7B AWQ | Se consulta por separado en el repositorio de su autor. El autor publica unos 5 tokens/s y hasta 1024 tokens. | Aplicación bare-metal en Vitis, pesos en dos bancos de 4.024.909.824 bytes en total y tokenizador. Requiere otra preparación de arranque y un puente serie para OpenCode. |

Las cifras publicadas orientan la elección. La charla debe distinguirlas de las mediciones propias.

## Plan de pruebas

Reservar una primera sesión de laboratorio de 60–90 minutos y un ensayo posterior de 30 minutos. Son estimaciones de agenda. El primer arranque y la compatibilidad de Ubuntu pueden requerir una sesión adicional. Guardar una [ficha](kria/ENSAYO.md) por arranque.

### 1 · Arranque y red local

Con la placa apagada, insertar una SD y conectar ventilador, Ethernet y alimentación. En este equipo se usa el enlace Ethernet directo con IP fija y alias `kria`. Para la prueba sin Internet, mantener la conexión Ethernet y aislar la salida al exterior. Si se usa otra red, comprobar la IP con `hostname -I` y verificar SSH con clave.

En PowerShell, desde la raíz de este proyecto, definir el destino real.

```powershell
$kria = "kria"
ssh -o BatchMode=yes $kria "uname -m && python3 --version && getconf PAGESIZE && df -h ~ && free -h"
ssh -t $kria sudo xmutil listapps
```

**Avanzar si** SSH funciona sin contraseña, hay al menos 6 GB libres, se informa aarch64, página de 4096 bytes, Python 3.10 o 3.12 y responde xmutil. La placa ensayada informa Ubuntu 24.04.5. Si falla el arranque, conservar el mensaje de consola antes de cambiar de SD.

### 2 · Comprobar el acelerador sin OpenCode

Seguir los pasos 2 y 3 de la [guía](kria/README.md) para copiar y extraer `kv260.tar`. En este ensayo ejecutar la instalación, la verificación y el servicio **por separado**. Desde `~/kv260` en la placa, con otros clientes de la FPGA cerrados, ejecutar lo siguiente. El autotest reemplaza el diseño activo y modifica la reserva de páginas grandes.

```bash
sudo bash setup.sh &&
  (cd /lib/firmware/xilinx/tars_kv260 && sha256sum -c "$HOME/kv260/firmware/tars_kv260/SHA256SUMS") &&
  sudo python3 -m kria.verify_board
```

Conservar el nombre exacto de `hardware-*.log`. El paquete doble debe terminar con `Verified 2 model(s), two hardware runs each`. Copiar ese registro al PC y revisar su contenido. Sustituir el nombre de ejemplo por el que se acaba de generar.

```powershell
$log = "hardware-AAAAMMDDTHHMMSSZ.log"
scp "${kria}:kv260/$log" .
if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el registro" }
$firmware = (ssh $kria "sha256sum /lib/firmware/xilinx/tars_kv260/tars_kv260.bit.bin").Split(' ')[0]
python -m kria.review_log $log --firmware-sha256 $firmware
```

La KV260 ensayada devuelve `0x30500` en el registro VERSION del binario distribuido como v4.0. El [registro de pruebas de openTARS](https://github.com/cruxopen-labs/openTARS/blob/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f/docs/vlx_decide_2b/TODO.md) recoge el mismo caso. Para aceptar esa versión, el revisor exige que la suma leída en la placa coincida con el binario publicado y que la versión sea idéntica en las cuatro ejecuciones.

**Avanzar si** hay cuatro ejecuciones completas, 24 casos de memoria y estado correctos por ejecución, 20 comparaciones de logits con entrada agrupada y 43 token a token por modelo. El revisor del PC también exige ciclos, lecturas y escrituras positivos en el último paso de cada uno de los ocho prompts de prueba. La línea `expected output` viene de la referencia almacenada. La prueba de texto nuevo se hace en la fase siguiente.

Si falla, anotar el primer error. Revisar `xmutil listapps`, `cat /sys/class/fpga_manager/fpga0/state`, `grep Huge /proc/meminfo` y `sudo dmesg | tail -50`. Si solo falla Qwen3.5, ensayar Qwen3 con el paquete individual en un directorio limpio. El revisor doble no aplica a ese respaldo. Conservar por separado sus dos autotests y no dar por aprobado el cambio de modelo.

### 3 · Primera respuesta y cambio de modelo

En una terminal SSH dejar abierto el servicio y guardar sus métricas. Mientras esté en marcha, no usar `run.sh` ni reprogramar la placa.

```bash
cd ~/kv260
sudo python3 -u -m kria.worker 2>&1 | tee "worker-$(date -u +%Y%m%dT%H%M%SZ).log"
```

Desde PowerShell, abrir primero una petición reproducible y después la interfaz.

```powershell
.\Kria.cmd --ssh $kria --model qwen3-0.6b --ask "What is the capital of France?" --output 12
.\Kria.cmd --ssh $kria
```

| Prueba | Acción con OpenCode | Evidencia para aceptar |
|---|---|---|
| A1 | Qwen3, pregunta de Francia | Comparar con «The capital of France is Paris.» del PC. Comprobar 26 tokens de entrada y 7 de salida con el mismo perfil. |
| B | `/new`, `/models`, Qwen3.5, misma pregunta | El registro cambia a `qwen3.5-0.8b`. Ambos modelos pueden dar la misma respuesta. |
| A2 | Volver a Qwen3 con `/new` y `/models` | El registro vuelve a `qwen3-0.6b` y se reproduce la respuesta de A1. |
| Pregunta inédita | Pedir al público dos números pequeños y solicitar su suma en inglés | Anotar la pregunta y contrastar el resultado. Evaluar por separado exactitud de la respuesta y actividad de la FPGA. |
| Verilog | Con el servicio de systemd activo, usar `Demo-Verilog.cmd` y la petición guiada de Qwen3.5 | Comprobar el resultado formal de reset síncrono, incremento y desbordamiento de 255 a 0. Conservar también los intentos fallidos. |

Para cada turno exigir una línea nueva con el modelo correcto, `backend=fpga`, `cycles > 0` y salida no vacía. Enviar una sola petición cada vez y anotar el orden. Usar `/new` entre preguntas. ARM realiza la tokenización, la consulta de embeddings y la selección del token. La PL ejecuta las capas, la normalización final y la proyección al vocabulario.

### 4 · Demostrar independencia de Internet y recuperación

Cerrar OpenCode. Desconectar la salida a Internet del portátil y de la placa, mantener Ethernet local y comprobar que SSH sigue funcionando. Abrir OpenCode de nuevo con `--ssh` y repetir A1, B y A2. Parar el servicio con Ctrl+C en la terminal de la placa, mantener SSH operativo y enviar una pregunta nueva. **Debe aparecer un error sin respuesta alternativa.** Arrancar el servicio de nuevo y comprobar que vuelve a responder.

Cerrar el servicio, apagar Ubuntu de forma ordenada y encender la placa desde cero. Repetir las fases 2 y 3 sin reinstalar el paquete y sin Internet. Guardar ambos registros. Nunca usar `--golden` como respaldo presentado en directo como si fuera la placa.

### 5 · Decidir qué se enseña

- **Dos Qwen en directo** si pasan los autotests y el cambio A1 → B → A2 en ambos arranques, además de la prueba sin servicio.
- **Un Qwen en directo** si solo ese modelo supera sus dos autotests, las consultas nuevas, la prueba sin servicio y la repetición en frío.
- **Grabación identificada** si falla la repetibilidad. Si aún no hay una ejecución física válida, mostrar únicamente el ensayo de software y declarar su alcance.
- **Llama 2 en una sesión aparte** tras compilar el SDK K1 con Vitis, verificar pesos y linker y ensayar el puerto serie. Exigir respuesta nueva y error al retirar la conexión. Esta ruta necesita su propia validación numérica antes de atribuirle equivalencia bit a bit.

## Guion propuesto de 10 minutos

- **0–2 min**. Mostrar placa, alimentación y conexión local. Explicar el reparto ARM/PL y por qué importan el ancho de banda y la cuantización.
- **2–4 min**. Mostrar el resultado de referencia, el autotest físico y los contadores.
- **4–7 min**. Generar texto con una pregunta del público y pedir una función corta. Usar la consola si OpenCode aún no ha superado la prueba.
- **7–9 min**. Comparar tiempo al primer token, tokens/s de generación y potencia media en la entrada de la placa si hay medidor. Repetir cinco veces con la misma entrada y longitud, informar mediana y rango. Para una comparación ARM o GPU documentar modelo, precisión, contexto y consumo del sistema completo.
- **9–10 min**. Enseñar límites y reproducibilidad. Llevar vídeo propio del ensayo y logs como respaldo, identificados como grabación.

**Mensaje defendible** — Para esta carga concreta podemos generar texto sin GPU dedicada. Cualquier afirmación de ahorro o ventaja de velocidad requiere mediciones comparables.
