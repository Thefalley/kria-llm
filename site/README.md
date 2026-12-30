# Web de la charla sobre la Kria KV260

La dirección permanente es [fpga-conference.txokofoto.com](https://fpga-conference.txokofoto.com/). Allí se puede abrir la [charla técnica](https://fpga-conference.txokofoto.com/slides/?tecnica#portada), la [demo breve](https://fpga-conference.txokofoto.com/slides/?breve#portada) y el [historial](https://fpga-conference.txokofoto.com/#archivo). Para compartir una diapositiva, navega hasta ella y copia la dirección.

## Actualizar el contenido

- Edita las diapositivas en [kria/conferencia/index.html](../kria/conferencia/index.html). Conserva los identificadores de los temas para que sigan funcionando los enlaces compartidos.
- En [deck.js](../kria/conferencia/deck.js), la lista `brief` selecciona las diapositivas de la demo breve. El orden lo determina el HTML. Los estilos están en [screen.css](../kria/conferencia/screen.css).
- Para la portada usa [index.html](index.html), [site.css](site.css) y los enlaces de `CHAPTERS` en [build.py](build.py).
- El generador calcula las medianas de cada perfil a partir de [Mediciones-Kria.csv](../kria/evidence/Mediciones-Kria.csv) y comprueba los datos de las diapositivas mediante [prepare_deck.py](../kria/prepare_deck.py). El vídeo de OpenCode y la captura del monitor corresponden a sesiones distintas.
- Para una nueva versión cambia `VERSION` en [prepare_deck.py](../kria/prepare_deck.py) y añade una línea al principio de `VERSIONS` con los cambios más relevantes. Guarda una copia de la versión publicada en la raíz del repositorio y conserva las anteriores.

## Revisar en el PC

Desde la raíz del repositorio, con Python 3.10 o posterior, ejecuta

```powershell
python -B site/build.py
python -B site/test_publication.py
python -B site/publish.py
python -m http.server 8280 --bind 127.0.0.1 --directory tmp/conference
```

Abre [la vista previa](http://127.0.0.1:8280/) en Edge. Comprueba los dos recorridos, el salto a mitad del vídeo, las fuentes y la gráfica con **M**. Para ensayar sin conexión, abre el HTML descargado y repite la prueba con la red desactivada. Detén el servidor con Ctrl+C.

El generador escribe la web en `tmp/conference` y la lista de archivos en `tmp/conference-manifest.json`. La versión pública muestra las fuentes en lugar de las notas del ponente. El monitor solo lee la captura guardada. Para usar la placa en directo, abre [Presentar-Kria.cmd](../Presentar-Kria.cmd) en el PC conectado a la KV260.

## Publicar una revisión

La web utiliza los archivos estáticos del Worker `fpga-conference-txokofoto`. El subdominio ya está asociado. El repositorio conserva el código, las mediciones y las versiones portátiles. La publicación en Cloudflare es un paso independiente de Git.

El comando `python -B site/publish.py` valida la lista, las rutas, los tamaños y las huellas de los archivos sin conexión. Para publicar desde una sesión con `CLOUDFLARE_ACCOUNT_ID` y `CLOUDFLARE_API_TOKEN` configurados en el entorno, ejecuta

```powershell
python -B site/publish.py --deploy
```

El script comprueba la asociación del dominio, carga los archivos del manifiesto y actualiza únicamente el Worker de la charla. También se puede publicar el mismo manifiesto con el conector de Cloudflare y su sesión autorizada. Mantén las credenciales fuera del repositorio y de la carpeta de publicación.

Después de publicar, comprueba los enlaces públicos y compara la descarga con el HTML generado. Para recuperar una edición anterior, vuelve a desplegar su versión desde el historial del Worker o genera el sitio desde la revisión correspondiente de Git.
