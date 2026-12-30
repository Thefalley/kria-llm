# OpenCode en la Kria KV260

[Estado del proyecto, reparto entre FPGA y ARM, objetivos y publicación](../KRIA-FPGA.md)

## Comprobación rápida de la FPGA

Abrir [Verificar-FPGA.cmd](../Verificar-FPGA.cmd) para enviar una pregunta nueva mediante OpenCode. El programa comprueba en el diario de la KV260 los ciclos de TARS-mini o las transferencias DMA de los cuatro motores de BitNet. Reservar la placa para la consulta. Este comando falla si falta el registro de hardware. Para ver los perfiles del diseño activo, abrir [Probar-Kria.cmd](../Probar-Kria.cmd) y escribir `/models`. La conexión local por Ethernet debe seguir activa aunque se desconecte Internet.

[Resultados de los seis perfiles](evidence/MODELOS.md) · [Registro físico de las 12 pruebas](evidence/hardware-20261230T155211Z.log) · [Pruebas reales de OpenCode](evidence/multi.jsonl) · [Comprobaciones Verilog](evidence/verilog.json)

## Presentación en Edge

La [web de la charla](https://fpga-conference.txokofoto.com/) ofrece las [22 diapositivas](https://fpga-conference.txokofoto.com/slides/?tecnica#portada) y la [versión breve](https://fpga-conference.txokofoto.com/slides/?breve#portada). Ambas muestran una captura del monitor y enlaces a las fuentes. La web y la descarga funcionan con la placa apagada. Para actualizar el contenido, consulta la [guía de publicación](../site/README.md).

Abrir [Presentar-Kria.cmd](../Presentar-Kria.cmd) en este PC para iniciar la presentación con conexión a la KV260. El servidor escucha en [127.0.0.1:8276](http://127.0.0.1:8276/). El monitor abre una sesión SSH de lectura y deja de muestrear tras 90 segundos sin consultas. La web recibe métricas de Linux y del servicio. No recibe las preguntas ni las respuestas de texto.

La demo breve incluye el vídeo, dos respuestas de Qwen3, la arquitectura, la validación del cálculo, el rendimiento, el monitor y el ejemplo Verilog. Usar las flechas para navegar, **I** para el índice, **F** para pantalla completa, **M** para el monitor y **N** para las fuentes. La presentación local con conexión a la KV260 también muestra las notas del ponente en pantalla. Abrirlas solo durante el ensayo si se está proyectando.

La [versión portátil 1.4](../Kria-KV260-v1.4.html#video) incorpora el vídeo y el monitor grabado dentro del HTML. La segunda diapositiva reproduce la sesión sin Internet. La tercera compara dos [consultas reales](../docs/opencode/) y muestra cómo una instrucción de formato cambió la respuesta. Los enlaces a YouTube y GitHub requieren conexión. Se conserva la [versión 1.3](../Kria-KV260-v1.3.html).

La [versión 1.2](../Kria-KV260-v1.2.html) añade los ensayos de BitNet y el plan de generación autónoma. La [copia portátil 1.1](../Kria-KV260-v1.1.html) conserva las 20 diapositivas. La [versión inicial 1.0](../Kria-KV260-v1.0.html) sigue disponible. Cada copia tiene las fuentes, el diagrama de arquitectura y los datos integrados. Puede abrirse sin servidor ni conexión a la red. Muestra una captura de 60 segundos en lugar de consultar la placa. Los archivos editables están en [conferencia](conferencia/). El [informe del benchmark](evidence/BENCHMARK.md) detalla las condiciones de la comparación. Tras hacer cambios, `python -m kria.prepare_deck --snapshot Kria-KV260-v1.4.html` genera una nueva copia sin sobrescribir la anterior.

## Dos diseños de FPGA en la misma microSD

Para iniciar la versión ternaria, usar [Activar-BitNet.cmd](../Activar-BitNet.cmd). Para recuperar Qwen y Gemma, usar [Volver-OpenTARS.cmd](../Volver-OpenTARS.cmd). El cambio sustituye la configuración de la FPGA y exige que no haya consultas en curso. Cada lanzador pide sudo y abre OpenCode al terminar. Mientras BitNet esté cargado, [Probar-Kria.cmd](../Probar-Kria.cmd) mostrará solo ese perfil. El montaje, las pruebas y las limitaciones se detallan en [el informe](../KRIA-FPGA.md#bitnet-de-microsoft).

## Uso en este equipo con openTARS activo

[Resultados de la prueba física](evidence/RESULTADOS.md) · [Registro de hardware](evidence/hardware-20261230T145207Z.log) · [Preguntas, respuestas y ciclos](evidence/measurements.jsonl)

1. Conectar por Ethernet y configurar el [alias SSH de la placa](../SETUP.md). Comprobar la identidad del equipo con `ssh kria hostname`. Conservar esta conexión durante la demo sin Internet.
2. Con el servicio activo, hacer doble clic en [Probar-Kria.cmd](../Probar-Kria.cmd). En OpenCode, escribir `/models`, elegir un perfil de Qwen o Gemma y preguntar «¿Cuál es la capital de Portugal?». Usar `/new` al cambiar de modelo. Qwen3 1K admite sucesivos turnos de texto. En los otros perfiles usar `/new` para cada pregunta. La primera carga desde la SD puede superar un minuto. Llama 2 requiere otra preparación de la placa.
3. Abrir [Ver-Kria.cmd](../Ver-Kria.cmd) para ver los contadores del motor. El equivalente en PowerShell es `ssh kria journalctl -fu kria-demo -o cat`. Ctrl+C cierra la vista del registro.
4. Para generar y verificar un contador de 8 bits, usar [Demo-Verilog.cmd](../Demo-Verilog.cmd) sin otras consultas simultáneas. Envía una petición guiada por OpenCode a Qwen3.5, guarda la salida en `../opencode-kv260/counter.jsonl` y comprueba la transición en el PC mediante Yosys SAT. También se puede elegir Gemma con `.\Demo-Verilog.cmd --model gemma-3-1b-it` o el ajuste de programación con `.\Demo-Verilog.cmd --model qwen3-0.6b-code`. Usa la herramienta ya almacenada en la caché local de uv. En otro PC, preparar la caché con Internet mediante `python kria/check_ctr.py 18`. La prueba acepta un subconjunto pequeño de Verilog y nunca programa en la placa el circuito generado.

El servicio es temporal. Tras reiniciar Ubuntu, con la placa dedicada a esta demo, abrir [Iniciar-Kria.cmd](../Iniciar-Kria.cmd) **una vez**. La comprobación y el arranque pueden llevar varios minutos. SSH usa la clave de este PC. La contraseña solicitada corresponde a sudo y se introduce sin eco. Este paso descarga el diseño activo, programa la FPGA y verifica los perfiles del paquete activo. El control selecciona `~/kv260-multi` cuando existe su marca `.verified`. El paquete inicial de dos Qwen se conserva en `~/kv260`. El servicio se ejecuta en una red privada sin salida al exterior y atiende un socket Unix.

Para controlar el servicio desde la raíz del proyecto en PowerShell, elegir el comando que corresponda.

```powershell
# Tras reiniciar la placa. Equivale a Iniciar-Kria.cmd
python -m kria.control boot
# Ver estado sin modificarlo
ssh kria "systemctl is-active kria-demo && systemctl show -p PrivateNetwork kria-demo"
# Parada voluntaria
ssh -t kria sudo systemctl stop kria-demo
# Solo tras parar el servicio si la FPGA sigue programada y verificada
python -m kria.control start
# Solo para ensayar el fallo y la recuperación con el servicio activo
python -m kria.control test-stop
```

Para registrar una consulta de prueba desde el PC, dejar abierta una sola sesión de prueba y ejecutar `python -m kria.probe` desde la raíz del proyecto. El comando usa el alias SSH `kria`, envía la pregunta por OpenCode, exige una nueva línea de métricas del servicio y guarda el prompt, la respuesta y las mediciones en `../opencode-kv260/measurements.jsonl`. No usar datos privados en esta prueba.

El campo `first_text_s` mide desde el envío del puente local hasta el primer texto recibido por este, incluido el arranque SSH y, si procede, la carga de pesos. `decode_tps` mide solo los pasos de decodificación posteriores al primer token, incluido el paso que detecta el final. El sensor INA260 mide [el raíl de alimentación del módulo K26](https://docs.amd.com/r/en-US/ds986-kv260-starter-kit/Power-and-Electrical), sin incluir el portátil ni el resto de la placa portadora. Se muestrea aproximadamente cada 200 ms durante la petición.

## Perfiles de FPGA y contexto

El servicio de la placa abre el acelerador TARS-mini y carga un perfil a la vez. La lógica programable calcula las capas y la proyección al vocabulario. El ARM convierte texto en tokens, busca los vectores de entrada, entrega las instrucciones y elige el token con mayor puntuación. El servicio devuelve un error si falta la FPGA. El comando de referencia `--golden` solo se usa explícitamente para depuración en el PC.

```powershell
# Perfiles que reconoce el servicio activo
.\Probar-Kria.cmd --models
# Preguntas independientes y conversación con historial
.\Probar-Kria.cmd --model gemma-3-270m-it --ask "What is the capital of Spain?"
.\Probar-Kria.cmd --model qwen3-0.6b-1k
# Prueba de Verilog y comprobación Yosys, con un modelo seleccionado
.\Demo-Verilog.cmd --model qwen3-0.6b-code
```

El paquete ampliado conserva Qwen3 y Qwen3.5 de la primera versión. Añade Gemma 3 270M IT, Gemma 3 1B IT, un ajuste de Qwen3 para código y un segundo perfil de Qwen3 con 1.024 posiciones. Los dos perfiles de Qwen3 base comparten pesos. El de 1.024 posiciones alterna dos búferes para guardar las salidas de las capas. Para reservar 96 tokens de respuesta, la plantilla, el historial y la pregunta deben caber en 928. Al exceder el límite, iniciar una conversación nueva.

El cambio de perfil lee la microSD y puede superar un minuto. Para observar los contadores, usar [Ver-Kria.cmd](../Ver-Kria.cmd). El menú de OpenCode se genera al abrir la sesión, por lo que hay que abrir una consola nueva después de actualizar el servicio.

Ver [la selección de otros modelos KV260](evidence/OTROS-MODELOS.md), [los proyectos PYNQ-Z2](evidence/PYNQ-Z2.md) y [los equipos de mayor capacidad](evidence/FPGA-MAYOR.md). Los bitstreams de PYNQ-Z2 son exclusivos del Zynq-7020. No cargarlos en la Kria.

## Preparación inicial

Para el primer ensayo completo, seguir el [plan de pruebas](../PLAN_KV260.md#plan-de-pruebas) y rellenar la [ficha de resultados](ENSAYO.md). El plan separa la instalación, la validación del registro y la puesta en marcha del servicio.

## Probar el selector en este PC

Desde PowerShell, en la raíz del proyecto, ejecutar `.\Kria.cmd` y escribir `/models`. Sin argumentos muestra el catálogo y devuelve un error al preguntar. Para la demo con placa se usa `.\Kria.cmd --ssh ubuntu@IP_DE_LA_KRIA`. Sustituir ese destino por el usuario y la dirección reales.

El lanzador usa OpenCode CLI 1.19.6 en `..\opencode-kv260`, con configuración, historial y caché separados. No modifica la configuración habitual de Ollama. Solo habilita el proveedor Kria. La interfaz HTTP escucha en un puerto aleatorio de localhost y usa una clave efímera. Se ha desactivado la actualización automática y se bloquean las solicitudes HTTP y HTTPS externas que respetan la configuración de proxy del proceso. La demostración definitiva requiere desconectar la salida a Internet y mantener la red local con la placa.

### Acceso por contraseña en una sola sesión

Si Ubuntu ya tiene instalado el paquete y el autotest físico ha pasado, se puede mantener una única sesión SSH con un túnel local al socket del servicio. No hace falta registrar una clave permanente en la placa. En una terminal PowerShell, con el usuario y la dirección reales, ejecutar

```powershell
ssh -tt -o ExitOnForwardFailure=yes -L 127.0.0.1:19826:/run/kria-opencode.sock ubuntu@IP_DE_LA_KRIA "cd ~/kv260 && sudo python3 -u -m kria.worker"
```

Comprobar la identidad del servidor antes de autenticarse. Si ya hay una sesión con el puerto 19826 abierto y el servicio en marcha, reutilizarla sin iniciar otra. En una segunda terminal del portátil

```powershell
.\Kria.cmd --tunnel 19826 --model qwen3-0.6b --ask "What is the capital of France?" --output 12
.\Kria.cmd --tunnel 19826
```

Usar este modo en un PC de confianza. Mientras siga abierto el túnel, otros procesos del mismo portátil pueden enviar consultas al servicio. Al terminar, salir de OpenCode y pulsar Ctrl+C en la terminal SSH. Tras apagar y encender la placa, repetir el autotest antes de abrir el servicio.

**Alcance**. Chat de texto. Qwen3 1K procesa el historial completo en cada turno. En los demás perfiles usar `/new` antes de otra pregunta. Se desactivan herramientas, generación automática de títulos y compactación. El adaptador omite el bloque de metadatos de entorno conocido de OpenCode y conserva la instrucción del agente. Rechaza adjuntos, herramientas y peticiones demasiado largas. Qwen3 1K dispone de 1.024 tokens en total. Los otros perfiles de TARS disponen de 256 tokens entre plantilla, entrada y respuesta. El perfil reserva hasta 96 para la salida. Se puede reducir esa reserva con `--output 48`. Generar código no implica que pueda editar o ejecutar archivos.

## Cómo reproducir el ensayo original con dos Qwen

La KV260 revB probada informa Ubuntu 24.04.5, Python 3.12.3 y kernel 6.8.0-1047-xilinx. Se verificaron la carga de la PL y el acceso a memoria. Si xmutil falla, revisar la salida de `xmutil listapps`, el servicio dfx-mgr y el registro del kernel. Los siguientes pasos son para una instalación nueva. En esta placa el paquete ya está instalado.

1. Arrancar la KV260 con la SD ya verificada. Conectarla a una red local. Comprobar la identidad de la placa y preparar acceso SSH con clave. El lanzador utiliza `BatchMode=yes`. Usar la misma cuenta para todas las operaciones en la placa.
2. Desde este PC, reemplazar el destino y transferir el paquete de ambos Qwen. El archivo `kv260.tar` ocupa 2.703.687.680 bytes. Reservar 6 GB libres en la placa para conservar el tar y la copia extraída.

   ```powershell
   $kria = "ubuntu@IP_DE_LA_KRIA"
   ssh -o BatchMode=yes $kria "uname -m && python3 --version"
   ssh -t $kria sudo xmutil listapps
   scp ..\opencode-kv260\kv260.tar ..\opencode-kv260\kv260.tar.sha256 "${kria}:"
   ssh $kria
   ```

3. En la placa, trabajar en una carpeta nueva. El tar contiene el directorio `kv260`. La instalación copia firmware en `/lib/firmware/xilinx/tars_kv260`. El autotest descarga el diseño activo, programa la PL y cambia la reserva de páginas grandes. Ejecutarlo en una placa dedicada, con otros clientes de la FPGA cerrados.

   ```bash
   cd ~
   sha256sum -c kv260.tar.sha256 && test ! -e kv260 && tar xf kv260.tar &&
     cd kv260 && sudo bash setup.sh &&
     sudo python3 -m kria.verify_board &&
     sudo python3 -m kria.worker
   ```

   El verificador exige los dos `ALL PASS` por modelo, coincidencias bit a bit y ciclos de hardware no nulos. Guarda `hardware-*.log`. El proceso posterior conserva el acelerador en exclusiva y sirve solo un socket Unix para esa cuenta. Dejar esta consola abierta. No ejecutar `run.sh` ni reprogramar la PL hasta detener el proceso con Ctrl+C.
4. En otra consola de PowerShell, abrir la interfaz. Si se usa otra ventana, definir de nuevo el destino.

   ```powershell
   .\Kria.cmd --ssh ubuntu@IP_DE_LA_KRIA
   ```

   Elegir **Kria — Qwen3 0.6B** y probar `What is the capital of France?`. Después de `/new`, se puede reproducir la primera petición de Verilog que falló con ambos modelos. Para el contador validado, usar la [petición guiada](demo_counter.py) con Qwen3.5.

   > Write a Verilog module named ctr. Input clk, reset. Output reg [7:0] q. Reset synchronously to zero, else increment. Code only.

   La petición de Verilog ocupa 53 tokens en Qwen3 y 54 en Qwen3.5 con las plantillas exportadas y el agente Kria. Caben los 96 tokens de respuesta. Revisar y simular el código antes de usarlo. Mostrar en la consola de la placa los campos `backend=fpga`, `model`, `prompt_tokens`, `output_tokens`, `cycles`, `prefill_s`, `decode_steps` y `decode_s`. La velocidad de decodificación se obtiene dividiendo los dos últimos valores cuando hay pasos. El primer token sale del prefill. Los contadores son del acelerador y los tiempos son del programa en la placa.

5. Hacer una pregunta imprevista sin Internet. Detener el proceso de la placa y comprobar que la siguiente petición falla sin respuesta de un modelo alternativo. Repetir tras apagar y encender. No presentar cifras propias antes de estas pruebas.

## Segundo Qwen y Llama 2

El paquete conjunto **kv260.tar** incluye las dos exportaciones y sus referencias. Se verificaron 144 archivos contra sus sumas internas. Su SHA-256 en el ensayo del 30 de diciembre es `6af0f5459e9e86a27ae7e8491834b00390a2118cf8747255aed85bac6963d737`. Cuando ambos modelos hayan superado sus pruebas, cambiar con `/new` y `/models`. El proceso recarga la imagen de pesos en el mismo búfer de 1 GiB. Comprobar el nombre del modelo y los ciclos en la consola de la placa al pasar de Qwen3 a Qwen3.5 y al regresar.

Para crear `../opencode-kv260/kv260-multi.tar` con las seis exportaciones actuales, ejecutar `python -m kria.package_board`. Esta operación conserva los paquetes anteriores. Añadir `--download` si faltan las ruedas ARM en el PC. Como respaldo, `kv260-qwen3.tar` solo contiene Qwen3 y dispone de su propio `.sha256`. Extraer siempre en un destino limpio.

**Llama 2 exige otra configuración de hardware**. El [diseño externo llama-fpga](https://github.com/adamgallas/llama-fpga/tree/bdd90206675594ab6b710a32d5319c68a58d9c36) usa Vitis bare-metal en lugar de Ubuntu. Se necesitan `llama0.bin`, `llama1.bin` y `tkz.bin`, y adaptar el SDK al protocolo experimental [K1](llama_uart.py) (solo se incluye el cliente del PC) en una copia separada de `bdd9020`. Respetar la sección del linker a 0x36000, A53 de 64 bits, xilffs y UART1 a 115200. La adaptación y el protocolo requieren validación física. El SDK original no entiende K1. Tras ver `Llama2 K1 ready`, liberar el puerto del monitor serie y abrir `.\Kria.cmd --serial COM5` con el puerto correcto. El límite es de 512 bytes UTF-8 y 64 tokens incluyendo la plantilla. Con dos placas independientes se pueden pasar a la vez `--ssh` y `--serial`. Con una sola, cambiar el arranque.

## Ensayo en software y reproducibilidad

El modo `.\Kria.cmd --golden --ask "What is the capital of France?" --output 12` ejecuta la referencia de openTARS en el PC. Puede tardar varios minutos. Se identifica como PC y registra cero ciclos de FPGA. No existe conmutación automática a este modo.

- [openTARS](https://github.com/cruxopen-labs/openTARS/tree/974f5aac94c1e85b42a1da3a18dca2bc16d1ef7f) en `../openTARS`. Para exportar en Windows se retrasó el import de fcntl hasta la compilación RTL. El paquete usa los archivos de placa originales de Git, con saltos LF, más el instalador local y el proceso de inferencia.
- [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) y [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17) en carpetas hermanas. Exportación de Qwen3 con `tools/export_kv260.py`. Qwen3.5 usa `tools/qwen35_export.py` para convertir los pesos por bloques. Las sumas del transporte corresponden a estas exportaciones, no a las antiguas del repositorio.
- El perfil es específico de la CLI 1.19.6. Para preparar otro PC Windows, instalar Node, Python y uv, y ejecutar los comandos siguientes antes del ensayo sin red. Los tests de integración hacen pasar respuestas de prueba por la CLI y la API reales, sin usar la placa.

```powershell
npm.cmd install --prefix ../opencode-kv260 --save-exact opencode-ai@1.19.6
npm.cmd install --prefix ../opencode-kv260/console/config/opencode --save-exact --ignore-scripts @opencode-ai/plugin@1.19.6
uv venv --python 3.11 ../opencode-kv260/host
uv pip install --python ../opencode-kv260/host/Scripts/python.exe pyserial==3.5
.\Kria.cmd --models
$env:TEST_OPENCODE = "1"
python -m unittest discover -s kria -t .
```
