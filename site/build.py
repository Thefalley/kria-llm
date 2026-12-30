"""Build the public site and the matching offline slides. Run from any directory."""
import csv
import hashlib
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
sys.path.insert(0, str(ROOT))
from kria.prepare_deck import FILES, VERSION, build, snapshot

DECK = ROOT / "kria" / "conferencia"
OUT = ROOT / "tmp" / "conference"
REPO = "https://github.com/Thefalley/kria-llm"
CHAPTERS = {
    "demo": "Una pregunta, dos respuestas",
    "sistema": "Qué calculan la CPU y la FPGA",
    "pruebas": "Cómo verificamos la ejecución en la placa",
    "arm": "Rendimiento frente a la CPU",
    "monitor": "Potencia y actividad registradas",
    "verilog": "Qué código pasó la prueba de Yosys",
    "limites": "BitNet y los pesos ternarios",
}
VERSIONS = {
    "1.4": "Dos respuestas de Qwen3 y comprobación en placa",
    "1.3": "Vídeo de OpenCode integrado en la presentación",
    "1.2": "Qué falta para generar una secuencia entera en la FPGA",
    "1.1": "Gemma, contexto y otras placas",
    "1.0": "Primeras mediciones en la KV260",
}
PROFILES = {
    "qwen3-0.6b": "Qwen3 0.6B", "qwen3.5-0.8b": "Qwen3.5 0.8B",
    "qwen3-0.6b-code": "Qwen3 0.6B Code", "qwen3-0.6b-1k": "Qwen3 0.6B · 1K",
    "gemma-3-270m-it": "Gemma 3 270M IT", "gemma-3-1b-it": "Gemma 3 1B IT",
    "bitnet-2b-4t": "BitNet 2B 4T",
}


def table():
    with (FILES / "Mediciones-Kria.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    if {r["perfil"] for r in rows} != set(PROFILES):
        raise ValueError("Check published profiles against the CSV")
    lines = []
    for key, name in PROFILES.items():
        samples = [r for r in rows if r["perfil"] == key]
        def metric(field):
            value = median(Decimal(r[field].replace(",", ".")) for r in samples)
            return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)).replace(".", ",")
        lines.append(f'<tr><th scope="row">{escape(name)}</th><td>{metric("decode_tok_s")}</td>'
                     f'<td>{metric("primer_texto_s")}&nbsp;s</td><td>{metric("media_modulo_W")}&nbsp;W</td></tr>')
    return "\n".join(lines), len(rows)


def source_list(match):
    """Only keep public sources from each presenter note, never the rehearsal text."""
    links = re.findall(r'https://(?:github\.com|huggingface\.co|docs\.amd\.com|youtu\.be)/[\w./#-]+', match[0])
    if "short-prompt.json" in match[0]:
        links += [f"{REPO}/blob/main/docs/opencode/{name}.json" for name in ("video-request", "short-prompt")]
    if not links:
        links = [REPO + "/tree/main/kria/evidence"]
    return "<aside>" + "\n".join(dict.fromkeys(links)) + "</aside>"


def between(text, start, end, substitute=""):
    left = text.index(start)
    return text[:left] + substitute + text[text.index(end, left):]


def slides():
    html = (DECK / "index.html").read_text("utf-8")
    html = re.sub("<aside>.*?</aside>", source_list, html, flags=re.S)
    html = html.replace("Actividad de la Kria en directo", "Actividad registrada en la Kria")
    html = html.replace("Ver el monitor (M)", "Ver la captura (M)")
    html = html.replace("Notas del ponente (N)", "Fuentes (N)").replace(">Notas</button>", ">Fuentes</button>")
    # The download retains local playback and slide navigation, without contacting a server.
    js = (DECK / "deck.js").read_text("utf-8")
    js = between(js, ' if(proof.querySelector("aside"))', "\n}")
    js = js.replace("new URL(part).hostname", 'new URL(part).hostname+" / "+new URL(part).pathname.split("/").pop()')
    live = (DECK / "live.js").read_text("utf-8")
    live = between(live, "  async function poll()", "  function update()")
    live = between(live, '    put("state",', '    put("updated",',
                   '    put("state", "Captura del 30 de diciembre de 2026");\n'
                   '    put("equipment", "Medición guardada en la KV260");\n')
    live = between(live, '    render(file ? "file"', "\n  }")
    live = live.replace('location.protocol === "file:" || Boolean(window.recording)', 'true')
    live = live.replace("Conectando con la Kria…", "Cargando la captura…").replace("ARM · kria-demo", "CPU Arm · servicio de inferencia")
    data = "const report = " + json.dumps(build(), ensure_ascii=True).replace("<", r"\u003c") + ";\n"
    if "fetch(" in live or any(x in (html + js + live + data) for x in ("/live.json", ".cmd", "127.0.0.1", "localhost")):
        raise ValueError("Local-only reference in public deck")
    return html, js, live, data


def home(html, js, offline):
    ids = re.findall('<section id="([^"]+)"', html)
    brief = json.loads(re.search(r"const brief=(\[.*?\]);", js)[1])
    assert len(set(ids)) == len(ids) and set(brief).issubset(ids)
    assert next(iter(VERSIONS)) == VERSION
    chapters = "".join(f'<a href="/slides/?tecnica#{k}"><b>{ids.index(k)+1:02d}</b>{escape(v)}'
                       f'<i aria-hidden="true">→</i></a>' for k, v in CHAPTERS.items())
    releases = []
    for version, label in VERSIONS.items():
        active = version == VERSION
        href = "/slides/?tecnica#portada" if active else f"{REPO}/blob/main/Kria-KV260-v{version}.html"
        releases.append(f'<a href="{href}"><b>v{version}</b>{escape(label)}<i aria-hidden="true">{"→" if active else "↗"}</i></a>')
    rows, trials = table()
    variables = dict(version=VERSION, total=len(ids), brief=len(brief), chapters=chapters, rows=rows,
                     trials=trials, releases="".join(releases), size=f"{len(offline)/1000000:.1f}".replace(".", ","))
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(variables[m[1]]), (SITE / "index.html").read_text("utf-8"))


def generate():
    html, js, live, data = slides()
    assets = {name: (SITE / name).read_bytes() for name in ("site.css", "chip.svg", "404.html")}
    assets["kria.jpg"] = (ROOT / "docs" / "opencode" / "video-thumbnail.jpg").read_bytes()
    assets["Mediciones-Kria.csv"] = (FILES / "Mediciones-Kria.csv").read_bytes()
    name = f"Kria-KV260-v{VERSION}.html"
    with TemporaryDirectory() as work:
        source = Path(work) / "slides"
        source.mkdir()
        for filename in ("screen.css", "live.css", "public.woff2", "OFL.txt", "opencode.jpg",
                         "opencode.mp4", "kria-architecture.svg"):
            content = (DECK / filename).read_bytes()
            (source / filename).write_bytes(content)
            assets["slides/" + filename] = content
        for filename, text in [("index.html", html), ("deck.js", js), ("live.js", live), ("data.js", data)]:
            (source / filename).write_bytes(text.encode())
        target = Path(work) / name
        snapshot(source, target)
        assets[name] = target.read_bytes()

    recording = json.loads((FILES / "monitor-profiles.json").read_bytes())
    data += "window.recording = " + json.dumps(recording).replace("<", r"\u003c") + ";\n"
    html = html.replace("<strong>Kria K26</strong>", '<a href="/" class="home" aria-label="Volver a la página de la charla">← <strong>Inicio</strong></a>')
    html = html.replace("FPGA Conference</span>", f"FPGA Conference · v{VERSION}</span>")
    html = html.replace('href="data:,"', 'href="/chip.svg"')
    assets["slides/screen.css"] += b"\n.home{color:inherit;text-decoration:none;font-size:17px}.home:hover{color:var(--hi)}\n"
    for filename, text in [("index.html", html), ("deck.js", js), ("live.js", live), ("data.js", data)]:
        assets["slides/" + filename] = text.encode()
    assets["index.html"] = home(html, js, assets[name]).encode()
    return assets


if __name__ == "__main__":
    manifest = {}
    for key, data in generate().items():
        target = OUT / key
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)
        digest = hashlib.sha256(data + target.suffix.encode()).hexdigest()[:32]
        manifest["/" + key] = {"size": len(data), "hash": digest}
    (OUT.parent / "conference-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"v{VERSION} | {len(manifest)} assets | {OUT}")
