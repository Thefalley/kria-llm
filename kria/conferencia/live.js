(() => {
  "use strict";
  let visible = false, running = false, timer, request, view, last, lastResponse, observer;
  const file = location.protocol === "file:" || Boolean(window.recording);
  const digits = new Intl.NumberFormat("es-ES", {useGrouping: "always"});
  const decimals = new Intl.NumberFormat("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const clock = new Intl.DateTimeFormat("es-ES", {hour: "2-digit", minute: "2-digit", second: "2-digit"});
  const now = () => Date.now() / 1000;
  const time = stamp => clock.format(stamp * 1000);
  const names = {"qwen3-0.6b": "Qwen3 0.6B", "qwen3.5-0.8b": "Qwen3.5 0.8B",
    "gemma-3-270m-it": "Gemma 3 270M IT", "gemma-3-1b-it": "Gemma 3 1B IT",
    "qwen3-0.6b-code": "Qwen3 0.6B Code", "qwen3-0.6b-1k": "Qwen3 0.6B · 1K",
    "bitnet-2b-4t": "BitNet 2B 4T"};
  const get = name => view.querySelector(".lv-" + name);
  const put = (name, value) => {
    if (get(name).textContent !== value) get(name).textContent = value;
  };

  function mount() {
    view = document.getElementById("live");
    view.innerHTML = `
      <style>
        @media (max-width: 760px) {
          #live .lv-rows .lv-row span:nth-child(4)::before { content: "Actividad FPGA" }
        }
      </style>
      <div class="lv-strip">
        <div class="lv-state" role="status">Conectando con la Kria…</div>
        <div class="lv-equipment"></div>
        <div class="lv-updated"></div>
      </div>
      <div class="lv-board">
        <div class="lv-sensor">
          <div class="lv-title">
            <div>Potencia del módulo K26 <span class="lv-samples"></span></div>
            <strong class="lv-watts">— W</strong>
          </div>
          <svg class="lv-plot" role="img" aria-label="Potencia del módulo en vatios durante los últimos 60 segundos"></svg>
        </div>
        <div class="lv-arm">
          <div class="lv-title">ARM · kria-demo<strong class="lv-load">— %</strong></div>
          <div class="lv-meter"><div class="lv-level"></div></div>
          <div class="lv-note">100 % por núcleo, incluida la espera activa</div>
          <div class="lv-frequencies">
            <div>Núcleo FPGA <span class="lv-core">— MHz</span></div>
            <div>Bus AXI <span class="lv-bus">— MHz</span></div>
          </div>
        </div>
      </div>
      <div class="lv-history">
        <div class="lv-caption">Últimas inferencias
          <span class="lv-note">El registro se publica al terminar cada respuesta.</span>
        </div>
        <div class="lv-row lv-labels">
          <span>Hora local</span><span>Modelo</span><span>Tokens de entrada / salida</span>
          <span>Actividad FPGA</span><span>Tokens/s</span>
        </div>
        <div class="lv-rows"></div>
      </div>`;
    observer = new ResizeObserver(() => draw(last, view.dataset.state === "live"));
    observer.observe(get("plot"));
  }

  function draw(data, online) {
    const graph = get("plot");
    const {width: w, height: h} = graph.getBoundingClientRect();
    if (w < 100 || h < 50) return;
    const end = file && window.recording ? window.recording.samples.at(-1).t : now();
    const samples = (data?.samples || []).filter(s => s.t > end - 60 && Number.isFinite(s.w));
    put("samples", samples.length ? samples.length + " muestras · 60 s" : "");
    if (!samples.length) {
      graph.innerHTML = `<text x="50%" y="52%" text-anchor="middle">${online ?
        "Esperando al sensor INA260" : "Sin muestras recientes"}</text>`;
      return;
    }

    const size = parseFloat(getComputedStyle(graph).fontSize);
    const left = size * 3.2, right = w - size * .5, top = size * .7, bottom = h - size * 1.8;
    const powers = samples.map(s => s.w);
    const low = Math.max(0, Math.floor(Math.min(...powers) - .2));
    const high = Math.max(low + 2, Math.ceil(Math.max(...powers) + .2));
    const x = t => Math.min(right, right - (end - t) * (right - left) / 60);
    const y = value => bottom - (bottom - top) * (value - low) / (high - low);
    let markup = "";
    for (const value of [low, (low + high) / 2, high]) {
      markup += `<path class="lv-grid" d="M${left} ${y(value)}H${right}"/>
        <text x="${left - size * .65}" y="${y(value)}" text-anchor="end" dominant-baseline="middle">
          ${value.toLocaleString("es-ES")}
        </text>`;
    }
    for (const ago of [60, 45, 30, 15, 0]) {
      const pos = x(end - ago);
      markup += `<path class="lv-grid" d="M${pos} ${top}V${bottom}"/>
        <text x="${pos}" y="${h - 2}" text-anchor="${ago === 0 ? "end" : "middle"}">${ago ? "−" + ago + " s" : file ? "Fin" : "Ahora"}</text>`;
    }
    let path = "";
    samples.forEach((s, i) => {
      const gap = !i || s.t - samples[i - 1].t > 1.25;
      path += (gap ? "M" : "L") + x(s.t).toFixed(1) + " " + y(s.w).toFixed(1);
    });
    const point = samples.at(-1);
    graph.innerHTML = markup + `<path class="lv-trace" d="${path}"/>
      <circle cx="${x(point.t)}" cy="${y(point.w)}" r="3.5" fill="currentColor"/>`;
  }

  function activity(entry) {
    if (entry.model === "bitnet-2b-4t") {
      const counts = entry.dma_s2mm;
      if (!Array.isArray(counts) || counts.length !== 4 ||
          !counts.every(n => Number.isInteger(n) && n > 0 && n <= 0xFFFFFFFF)) return "—";
      return digits.format(counts.reduce((sum, n) => sum + n, 0)) + " transf. DMA";
    }
    return Number.isFinite(entry.cycles) && entry.cycles > 0 ? digits.format(entry.cycles) + " ciclos" : "—";
  }

  function history(entries) {
    if (!entries.length) {
      put("rows", "Sin inferencias registradas");
      return;
    }
    const newest = entries.at(-1);
    if (newest.t === lastResponse && get("rows").childElementCount === Math.min(4, entries.length)) return;
    lastResponse = newest.t;
    const rows = entries.slice(-4).reverse().map(entry => {
      const row = document.createElement("div");
      row.className = "lv-row";
      const tokens = entry.prompt_tokens + " / " + entry.output_tokens;
      const rate = entry.decode_s > 0 && entry.decode_steps > 0 ?
        decimals.format(entry.decode_steps / entry.decode_s) : "—";
      for (const value of [time(entry.t), names[entry.model] || entry.model, tokens, activity(entry), rate]) {
        const cell = document.createElement("span");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    });
    get("rows").replaceChildren(...rows);
  }

  function render(status) {
    const latest = last?.samples.at(-1);
    const online = status === "live" || status === "captured";
    view.dataset.state = status;
    put("state", {live: "En directo", wait: "Conectando con la Kria…",
      lost: "Sin conexión · Reintentando", stale: "Datos anteriores · Reconectando",
      captured: "Captura del 30 de diciembre de 2026", file: "Sin conexión al monitor"}[status]);
    const design = last?.accelerator === "bitnet" ? "FPGA · BitNet" :
      last?.accelerator === "tars" ? "FPGA · TARS-mini" : "FPGA programada";
    put("equipment", status === "captured" ? "Medición guardada en la KV260" :
      file ? "Abre Presentar-Kria.cmd para conectar con la KV260" :
      online ? (last.programmed ? design : "FPGA sin confirmar") + " · " +
        (last.active ? "Servicio activo" : "Servicio detenido") : "");
    put("updated", latest ? "Última muestra · " + time(latest.t) : "");
    put("watts", (online && latest ? decimals.format(latest.w) : "—") + " W");
    const cpu = online ? latest?.cpu : null;
    put("load", (Number.isFinite(cpu) ? cpu.toLocaleString("es-ES", {maximumFractionDigits: 1}) : "—") + " %");
    get("level").style.width = Math.min(100, Math.max(0, cpu || 0)) + "%";
    const frequency = hz => (online && last.programmed && hz ? decimals.format(hz / 1e6) : "—") + " MHz";
    put("core", frequency(last?.core_hz));
    put("bus", frequency(last?.bus_hz));
    draw(last, online);
    history(last?.history || []);
  }

  async function poll() {
    const current = new AbortController();
    request = current;
    const timeout = setTimeout(() => current.abort(), 2500);
    let status = "lost";
    try {
      const reply = await fetch("/live.json", {cache: "no-store", signal: current.signal});
      if (!reply.ok) throw new Error();
      const data = await reply.json();
      if (request !== current) return;
      if (!Array.isArray(data.samples) || !Array.isArray(data.history)) throw new Error();
      if (data.samples.length || data.history.length) last = data;
      const sample = data.samples.at(-1);
      if (data.online && sample && Math.abs(now() - sample.t) < 4) status = "live";
    } catch {
      // Preserve the last measurements with a disconnected label until the next successful poll.
    } finally {
      clearTimeout(timeout);
    }
    if (request !== current) return;
    render(status === "lost" && last ? "stale" : status);
    timer = setTimeout(poll, 500);
  }

  function update() {
    const on = visible && !document.hidden;
    if (on === running) return;
    running = on;
    if (!on) {
      clearTimeout(timer);
      request?.abort();
      request = null;
      observer?.disconnect();
      return;
    }
    if (!view) mount();
    observer.observe(get("plot"));
    if(file && window.recording){
      last=window.recording;
      render("captured");
      return;
    }
    render(file ? "file" : "wait");
    if (!file) poll();
  }
  window.monitorRun = shown => { visible = Boolean(shown); update(); };
  document.addEventListener("visibilitychange", update);
})();
