# Ficha de ensayo · Kria KV260

Duplicar por arranque. Dejar en blanco las mediciones pendientes. Consultar el [plan](../PLAN_KV260.md#plan-de-pruebas) para los comandos.

| Dato | Registro |
|---|---|
| Fecha, operador, identificación de placa y SD | |
| Arranque inicial o repetición en frío | |
| Ubuntu, kernel, Python, tamaño de página y espacio libre | |
| Red local, método de aislamiento de Internet y prueba SSH | |
| Versión de OpenCode, SHA-256 del paquete y firmware instalado | |
| Log hardware, log del servicio y vídeo o captura | |

## Verificación numérica

| Modelo | Modo | Casos OK de 24 | Comparaciones exactas | Ciclos y tráfico en ambos prompts | Resultado |
|---|---|---|---|---|---|
| Qwen3 | Agrupado | | /20 | | |
| Qwen3 | Token a token | | /43 | | |
| Qwen3.5 | Agrupado | | /20 | | |
| Qwen3.5 | Token a token | | /43 | | |

## Consultas con Internet desconectado

Una fila por turno. Indicar el número de línea del registro del servicio. Guardar la respuesta completa o una captura con la pregunta.

| Turno | Modelo registrado | Línea | Tokens entrada/salida | Ciclos PL | Respuesta o error | ¿Pasa? |
|---|---|---|---|---|---|---|
| A1 · Francia | | | | | | |
| B · Francia | | | | | | |
| A2 · Francia | | | | | | |
| Pregunta inédita | | | | | | |
| Contador Verilog | | | | | | |
| Servicio detenido, SSH activo | | | | | | |
| Servicio recuperado | | | | | | |

## Rendimiento opcional

Una copia de la tabla por modelo. Mantener el prompt y el límite de salida. Registrar aparte la primera petición tras cargar pesos. Para las cinco restantes, medir con `python -m kria.probe` desde el envío hasta que el puente local recibe el primer texto. El dato `prefill_s` cubre solo la preparación en la placa. Calcular pasos/s como `decode_steps / decode_s` si hay pasos y tiempo positivo. Puede incluir la detección de fin. Registrar la potencia media del módulo K26 durante la petición si hay muestras del sensor.

| Repetición | Primer texto (s) | Pasos | Decodificación (s) | Pasos/s | Potencia media K26 (W) |
|---|---|---|---|---|---|
| Carga inicial | | | | | |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |
| Mediana y rango de 1–5 | | | | | |

## Decisión

- [ ] Se conservaron los registros y se revisó el primer fallo, si hubo alguno.
- [ ] Se contrastó el resultado con una segunda ejecución tras apagar y encender.
- [ ] El alcance anunciado coincide con las pruebas superadas.

**Mostrar en la conferencia** — Ambos Qwen / solo un Qwen / grabación / referencia de software.

**Primer fallo, corrección y siguiente prueba** —
