"use strict";
const el = id => document.getElementById(id);
const fmt = (v, d=2) => v.toLocaleString("es-ES",{minimumFractionDigits:d,maximumFractionDigits:d,useGrouping:"always"});
const models = report.models;
const stack = (n,hybrid) => Array.from({length:n},(_,i) => '<i class="'+(hybrid && (i+1)%4 ? 'r':'')+'" title="Capa '+(i+1)+'"></i>').join("");
el("q3layers").innerHTML=stack(28,false);
el("q35layers").innerHTML=stack(24,true);
for(const [id,n] of [["gemma270layers",18],["gemma1layers",26]]){
 el(id).innerHTML=Array.from({length:n},(_,i)=>'<i class="'+((i+1)%6?"r":"")+'" title="Capa '+(i+1)+'"></i>').join("");
}
function contextBudget(){
 const n=Number(el("reserve").value);
 el("reserveLabel").textContent=fmt(n,0)+(n===1?" token":" tokens");
 for(const [id,total] of [["short",256],["long",1024]]){
   el(id+"Budget").textContent=fmt(total-n,0)+" tokens para la entrada";
   el(id+"Bar").style.width=(100*total/1024)+"%";
   el(id+"Bar").innerHTML=track((total-n)*100/total);
 }
}
el("reserve").oninput=contextBudget;
contextBudget();
document.querySelectorAll("[data-status]").forEach(cell=>{
 if(report.verified?.includes(cell.dataset.status))cell.textContent="Verificado";
});
if(report.comparisons && report.verified.length===4){
 const proof=el("pruebas");
 proof.querySelector("h2").textContent="¿Coinciden los seis perfiles con la referencia?";
 proof.querySelector(".proof strong").textContent=report.comparisons+" de "+report.comparisons;
 proof.querySelector(".proof div:nth-child(2) p").textContent="El controlador leyó ciclos de ejecución, lecturas y escrituras de memoria en los 12 ensayos físicos.";
 proof.querySelector(".source").textContent="Probamos dos secuencias por perfil. La coincidencia numérica verifica el cálculo. La respuesta se comprueba por separado.";
 if(proof.querySelector("aside"))proof.querySelector("aside").textContent+="\nPrueba ampliada en kria/evidence/hardware-20261230T155211Z.log. El ensayo de parada del servicio corresponde al primer paquete de dos Qwen.";
}
if(report.extended?.length){
 el("newResults").innerHTML="<table><thead><tr><th>Perfil de OpenCode</th><th>Entrada / salida</th><th>Ciclos de FPGA</th><th>Decodificación</th><th>Módulo K26</th></tr></thead><tbody>"+
 report.extended.map(r=>"<tr><td>"+r.name+"</td><td>"+r.tokens+" / "+r.output+"</td><td>"+fmt(r.cycles,0)+"</td><td>"+fmt(r.speed)+" tokens/s</td><td>"+fmt(r.watts)+" W</td></tr>").join("")+"</tbody></table>";
 el("newMethod").textContent="Medianas de tres consultas por perfil con los pesos cargados. La velocidad mide los pasos posteriores al primer token. El sensor mide la potencia del módulo K26.";
}
if(report.boundary){
 const t=report.boundary;
 el("longProof").textContent="Prueba en placa con "+fmt(t.tokens,0)+" tokens de entrada. La Kria procesó la entrada en "+fmt(t.prefill)+" s y "+(t.passed?"recuperó la palabra ORANGE del comienzo.":"no recuperó la palabra ORANGE del comienzo.");
}
el("codePrompt").textContent=report.pythonExample.prompt;
el("pythonCode").textContent=report.pythonExample.answer;
el("bitnetRate").textContent=fmt(report.bitnet.speed)+" tokens/s";
el("bitnetTransfers").textContent=fmt(report.bitnet.dma,0)+" transferencias DMA";
el("bitnetIds").textContent=report.bitnet.ids+" de "+report.bitnet.ids;
function chooseRTL(r){
 for(const b of el("rtlModels").children)b.setAttribute("aria-pressed",b.dataset.model===r.model);
 el("rtlCode").textContent=r.code;
 el("rtlCode").scrollTop=0;
 el("rtlVerdict").textContent=r.ok?"Yosys verificó el contador":"El filtro rechazó el código antes de Yosys";
 el("rtlReason").textContent=r.ok?"El reinicio pone la cuenta a cero. Cada pulso suma uno y, después de 255, vuelve a cero.":
    (r.reason.includes("single always")?"Falta el bloque que actualiza la cuenta en el flanco de subida del reloj.":"La respuesta no cumplió los requisitos del ejercicio. El registro conserva el motivo del rechazo.");
 if(!r.ok && r.model==="bitnet-2b-4t"){
   el("rtlReason").textContent="Añadió reset a la lista de eventos. El ejercicio exigía que el contador cambiara solo en el flanco de subida del reloj.";
 }
 const activity=r.dma_s2mm ? fmt(r.dma_s2mm.reduce((a,b)=>a+b,0),0)+" transferencias DMA" : fmt(r.cycles,0)+" ciclos de FPGA";
 el("rtlEvidence").textContent=activity+" · "+r.output+" tokens de salida";
}
for(const r of report.counters){
 const b=document.createElement("button");
 b.textContent=r.name;b.dataset.model=r.model;b.onclick=()=>chooseRTL(r);
 el("rtlModels").append(b);
}
chooseRTL(report.counters[0]);
function dotProduct(){
 const weights=[[2,-3,1,1],[4,2,-1,3],[0,-3,2,1],[1,1,-1,2],[-2,1,3,1]], x=[2,3,1,4], k=Number(el("row").value);
 const rows=(arr,pick)=>arr.map((r,i)=>'<div class="cells '+(i===pick?'on':'')+'">'+r.map(v=>'<span>'+v+'</span>').join("")+'</div>').join("");
 const y=weights.map(r=>[r.reduce((s,v,i)=>s+v*x[i],0)]);
 el("matrix").innerHTML=rows(weights,k);
 el("vector").innerHTML=rows(x.map(v=>[v]),-1);
 el("result").innerHTML=rows(y,k);
 el("dot").textContent=weights[k].map((v,i)=>(i?(v<0?" − ":" + "):(v<0?"−":""))+Math.abs(v)+" × "+x[i]).join("")+" = "+y[k][0];
}
el("row").oninput=dotProduct;
dotProduct();
function track(v,on=true){
 return '<div class="track '+(on?'accent':'')+'"><i style="width:'+v+'%"></i></div>';
}
el("resourceChart").innerHTML=["DSP","LUT","BRAM","FF"].map((k)=>{
 const r=report.resources[k];return '<div><div class="statline"><b>'+k+'</b><span>'+fmt(r.used,0)+' de '+fmt(r.available,0)+'</span><strong>'+fmt(r.percent)+' %</strong></div>'+track(r.percent,k==="DSP")+'</div>';
}).join("");
el("performance").innerHTML="<table><thead><tr><th>Mediana</th>"+models.map(m=>"<th>"+m.name+"</th>").join("")+"</tr></thead><tbody>"+
 [["Entrada","prompt_tokens","tokens",0],["Primer texto","first_text_s","s",2],["Decodificación","decode_tps","tokens/s",2],["Petición completa","request_s","s",2],["Potencia media del módulo","som_mean_w","W",2]].map(([label,key,unit,d])=>'<tr class="'+(key==="decode_tps"?"highlight":"")+'"><td>'+label+'</td>'+models.map(m=>'<td>'+fmt(m[key],d)+' '+unit+'</td>').join("")+'</tr>').join("")+"</tbody></table>";
const peak=Math.ceil(Math.max(...models.flatMap(m=>[m.arm,m.decode_tps]))/5)*5;
el("cpuChart").innerHTML=models.map(m=>'<div><h3>'+m.name+'</h3>'+[["ARM con FPGA",m.decode_tps],["Solo ARM",m.arm]].map(([label,val],i)=>'<div class="statline">'+label+'<strong>'+fmt(val)+' tokens/s</strong></div>'+track(100*val/peak,!i)).join("")+'<small>Medianas de 5 y '+m.arm_runs+' pruebas de 64 pasos. Relación de velocidades de '+fmt(m.ratio)+'×.</small></div>').join("");
el("occupancy").innerHTML=models.map(m=>'<div><h3>'+m.name+'</h3><strong>'+fmt(m.pl_busy_pct)+' %</strong>'+track(m.pl_busy_pct)+'<small>'+fmt(m.pl_s,3)+' s de actividad en '+fmt(m.engine_s,3)+' s de motor</small><small>'+fmt(m.cycles,0)+' ciclos de FPGA por petición</small></div>').join("");
const all=[...document.querySelectorAll("main>section")];
const brief=["portada","video","demo","familias","sistema","contexto","pruebas","rendimiento","nuevos","monitor","codigo","verilog","limites"];
let quick=location.search.includes("breve"), sequence, index;
const dlg=el("fly");
const movie=el("toma");
// Both the local monitor and the public host may serve whole files without byte ranges.
// Portable snapshots already carry the full MP4 as a data URL.
if(movie.dataset.movie){
 const src=movie.dataset.movie;
 if(location.protocol==="file:") movie.src=src;
 else fetch(src).then(response=>{
  if(!response.ok)throw new Error("Vídeo no disponible");
  return response.blob();
 }).then(data=>{movie.src=URL.createObjectURL(data);})
   .catch(()=>{movie.src=src;});
}
function show(i){
 index=Math.min(sequence.length-1,Math.max(0,i));
 const chosen=sequence[index];
 if(chosen.id!=="video" && !movie.paused)movie.pause();
 all.forEach(s=>{
  s.classList.toggle("active",s===chosen);
  const heading=s.querySelector("h1,h2");
  const tag=s===chosen?"H1":"H2";
  if(heading.tagName!==tag){
   const replacement=document.createElement(tag);
   replacement.replaceChildren(...heading.childNodes);
   heading.replaceWith(replacement);
  }
 });
 el("current").textContent=chosen.dataset.title;
 el("prev").disabled=index===0;el("next").disabled=index===sequence.length-1;
 el("count").textContent=(index+1)+" / "+sequence.length;
 el("goLive").setAttribute("aria-pressed",chosen.id==="monitor");
 document.title=chosen.dataset.title+" · Kria KV260";
 if(dlg.open)dlg.close();
 const target=(quick?"?breve":"?tecnica")+"#"+chosen.id;
 if(location.protocol==="file:") history.replaceState(null,"","#"+chosen.id);
 else history.replaceState(null,"",target);
 window.monitorRun?.(chosen.id==="monitor");
 window.scrollTo(0,0);
}
function mode(short){
 quick=short;
 sequence=all.filter(s=>!quick||brief.includes(s.id));
 el("quick").setAttribute("aria-pressed",quick);
 el("full").setAttribute("aria-pressed",!quick);
 show(sequence.findIndex(s=>"#"+s.id===location.hash));
}
function notes(){
 const chosen=sequence[index],content=el("dialogText");
 const title=document.createElement("h3");title.textContent=chosen.dataset.title;
 content.replaceChildren(title);
 for(const line of chosen.querySelector("aside").textContent.trim().split("\n")){
  const p=document.createElement("p");
  for(const part of line.split(/(https:\/\/[^\s]+)/g)){
   if(part.startsWith("https://")){
    const a=document.createElement("a");a.href=part;a.target="_blank";a.rel="noopener noreferrer";a.textContent=new URL(part).hostname;p.append(a);
   }else p.append(part);
  }
  content.append(p);
 }
 dlg.showModal();
}
function menu(){
 const target=el("dialogText");target.innerHTML="<h3>Índice</h3>";
 sequence.forEach((s,i)=>{const b=document.createElement("button");b.textContent=(i+1)+". "+s.dataset.title;b.onclick=()=>show(i);target.append(b)});
 dlg.showModal();
}
el("quick").onclick=()=>mode(true);el("full").onclick=()=>mode(false);
el("tocBtn").onclick=menu;el("notesBtn").onclick=notes;
el("prev").onclick=()=>show(index-1);el("next").onclick=()=>show(index+1);
el("goLive").onclick=()=>show(sequence.findIndex(s=>s.id==="monitor"));
el("fs").onclick=async()=>{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()};
document.addEventListener("keydown",e=>{
 if(e.ctrlKey||e.altKey||e.metaKey||dlg.open||e.target.matches("input,video"))return;
 if(e.key===" "&&e.target.tagName==="BUTTON")return;
 const actions={arrowright:"next",pagedown:"next"," ":"next",arrowleft:"prev",pageup:"prev",n:"notesBtn",m:"goLive",i:"tocBtn",f:"fs"};
 const key=e.key.toLowerCase();
 if(key in actions){e.preventDefault();el(actions[key]).click()}
 if(e.key==="Home"){e.preventDefault();show(0)}
 if(e.key==="End"){e.preventDefault();show(sequence.length-1)}
});
mode(quick);
