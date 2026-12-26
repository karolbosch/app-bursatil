"""Página de inicio sencilla para aprender: una pestaña por mercado, simulador y glosario."""
from __future__ import annotations

import html
import json
from datetime import date

import pandas as pd

import noticias as nt
import simulador

GLOSARIO = [
    ("Acción", "Una parte pequeña de una empresa. Si tienes acciones, tienes una parte de esa empresa."),
    ("Cotización o precio", "Lo que cuesta hoy una acción. Cambia durante el día."),
    ("Ibex 35", "El índice con las 35 empresas más grandes de la bolsa española. Sirve para comparar."),
    ("Subida y bajada", "Cuando el precio sube o baja respecto a un día anterior. En esta página, verde sube y rojo baja."),
    ("Cierre", "El precio al final de la sesión de bolsa de ese día."),
    ("Comisión", "Lo que cobra el broker por cada compra o venta. Aquí se aplica un 0,1 %."),
    ("Hecho relevante", "Una comunicación oficial de la empresa a la CNMV, como resultados o un dividendo."),
    ("Dividendo", "Dinero que una empresa reparte entre sus accionistas."),
    ("Rentabilidad", "Cuánto ha ganado o perdido una inversión, en porcentaje."),
    ("Volatilidad", "Cuánto sube y baja el precio. Más volatilidad significa cambios más bruscos."),
]

SIM_JS = """
const CAP = 6000, COM = 0.001, DES = 0.0005, KEY = 'bolsa-sim-v1';
function leerOps(){ try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch(e){ return []; } }
function guardarOps(o){ localStorage.setItem(KEY, JSON.stringify(o)); }
function precioEn(t, fecha){
  const s = DATOS.precios[t] || []; let p = null;
  for (const [f, c] of s) { if (f <= fecha) p = c; else break; }
  return p;
}
function ultimo(t){ const s = DATOS.precios[t] || []; return s.length ? s[s.length-1][1] : null; }
function estado(ops){
  let efectivo = CAP; const pos = {}; const errores = [];
  for (const o of ops) {
    const p = precioEn(o.t, o.f);
    if (p == null) { errores.push('Sin precio para ' + o.t + ' el ' + o.f); continue; }
    if (o.tipo === 'compra') {
      const coste = o.n * p * (1 + DES) * (1 + COM);
      if (coste > efectivo + 1e-9) { errores.push('Sin efectivo para comprar ' + o.n + ' de ' + o.t + ' el ' + o.f); continue; }
      efectivo -= coste; pos[o.t] = (pos[o.t] || 0) + o.n;
    } else {
      const tenencia = pos[o.t] || 0;
      if (o.n > tenencia + 1e-9) { errores.push('No tienes tantas acciones de ' + o.t + ' el ' + o.f); continue; }
      efectivo += o.n * p * (1 - DES) * (1 - COM); pos[o.t] = tenencia - o.n;
      if (pos[o.t] < 1e-9) delete pos[o.t];
    }
  }
  return { efectivo, pos, errores };
}
function eur(x){ return x.toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
function nombreDe(t){ const e = DATOS.empresas.find(x => x.t === t); return e ? e.n : t; }
function vistaPrevia(){
  const t = document.getElementById('sim-empresa').value, tipo = document.getElementById('sim-tipo').value;
  const f = document.getElementById('sim-fecha').value, n = parseFloat(document.getElementById('sim-n').value);
  const out = document.getElementById('sim-previa');
  const p = precioEn(t, f);
  if (!f || !n || n <= 0 || p == null) { out.textContent = 'Elige fecha y número de acciones.'; return; }
  if (tipo === 'compra') {
    const coste = n * p * (1 + DES) * (1 + COM);
    out.textContent = 'Comprar ' + n + ' acciones de ' + nombreDe(t) + ' el ' + f + ' costaría unos ' + eur(coste) + ' (precio de cierre ' + eur(p) + ', con deslizamiento y comisión).';
  } else {
    const ingreso = n * p * (1 - DES) * (1 - COM);
    out.textContent = 'Vender ' + n + ' acciones de ' + nombreDe(t) + ' el ' + f + ' daría unos ' + eur(ingreso) + ' (precio de cierre ' + eur(p) + ', con deslizamiento y comisión).';
  }
}
function registrar(){
  const t = document.getElementById('sim-empresa').value, tipo = document.getElementById('sim-tipo').value;
  const f = document.getElementById('sim-fecha').value, n = parseFloat(document.getElementById('sim-n').value);
  if (!f || !n || n <= 0) { alert('Indica fecha y número de acciones.'); return; }
  const ops = leerOps(); ops.push({ t, tipo, f, n });
  const r = estado(ops);
  if (r.errores.length) { alert(r.errores[0]); return; }
  guardarOps(ops); pintar();
}
function borrar(){ if (confirm('¿Borrar todas las operaciones simuladas?')) { guardarOps([]); pintar(); } }
function pintar(){
  const ops = leerOps(); const r = estado(ops);
  let valor = r.efectivo; const filas = [];
  for (const t in r.pos) { const u = ultimo(t) || 0; valor += r.pos[t] * u; filas.push('<tr><td>' + nombreDe(t) + '</td><td>' + r.pos[t].toFixed(2).replace('.', ',') + '</td><td>' + eur(r.pos[t] * u) + '</td></tr>'); }
  const ganancia = valor - CAP;
  let txt = '<p>Valor actual de la cartera simulada: <strong>' + eur(valor) + '</strong> (empezaste con ' + eur(CAP) + ').</p>';
  txt += '<p class="' + (ganancia >= 0 ? 'sube' : 'baja') + '">Ganancia o pérdida: ' + (ganancia >= 0 ? '+' : '−') + eur(Math.abs(ganancia)) + '</p>';
  txt += '<p>Efectivo sin invertir: ' + eur(r.efectivo) + '</p>';
  if (filas.length) txt += '<table><thead><tr><th>Empresa</th><th>Acciones</th><th>Valor (último cierre)</th></tr></thead><tbody>' + filas.join('') + '</tbody></table>';
  if (r.errores.length) txt += '<p><strong>Avisos:</strong></p><ul>' + r.errores.map(e => '<li>' + e + '</li>').join('') + '</ul>';
  if (ops.length) txt += '<h3>Operaciones</h3><ul>' + ops.map(o => '<li>' + o.f + ': ' + (o.tipo === 'compra' ? 'compra' : 'venta') + ' de ' + o.n + ' de ' + nombreDe(o.t) + '</li>').join('') + '</ul>';
  document.getElementById('sim-resumen').innerHTML = txt;
  vistaPrevia();
}
document.addEventListener('DOMContentLoaded', function(){
  const sel = document.getElementById('sim-empresa');
  DATOS.empresas.forEach(e => { const o = document.createElement('option'); o.value = e.t; o.textContent = e.n; sel.appendChild(o); });
  document.getElementById('sim-fecha').value = DATOS.hasta;
  ['sim-empresa','sim-tipo','sim-fecha','sim-n'].forEach(id => document.getElementById(id).addEventListener('input', vistaPrevia));
  document.getElementById('sim-registrar').addEventListener('click', registrar);
  document.getElementById('sim-borrar').addEventListener('click', borrar);
  pintar();
});
"""


def _cambio_semana(serie: pd.Series, hasta: date) -> float | None:
    s = serie[serie.index.date <= hasta].dropna()
    if len(s) < 6:
        return None
    return float(s.iloc[-1] / s.iloc[-6] - 1)


def _clase(x: float | None) -> str:
    if x is None:
        return ""
    return "sube" if x > 0 else "baja"


def _pct(x: float) -> str:
    return f"{abs(x) * 100:.1f}".replace(".", ",") + " %"


def _datos_js(mercados: list[dict], hasta: date) -> str:
    desde = pd.Timestamp(hasta) - pd.DateOffset(years=2)
    salida = {"hasta": hasta.isoformat(), "empresas": [], "precios": {}}
    vistos = set()
    for m in mercados:
        for _, f in m["catalogo"].iterrows():
            t = f["ticker"]
            if t not in vistos:
                vistos.add(t)
                salida["empresas"].append({"t": t, "n": f["nombre"], "m": m["id"]})
            serie = m["precios"].get(t)
            if serie is None:
                salida["precios"][t] = []
                continue
            s2 = serie[(serie.index >= desde) & (serie.index <= pd.Timestamp(hasta))].dropna()
            salida["precios"][t] = [[ts.date().isoformat(), round(float(v), 4)] for ts, v in s2.items()]
    return json.dumps(salida, ensure_ascii=False)


def _panel_mercado(m: dict, noticias: list[nt.Noticia], hasta: date,
                   detalles: dict[str, str], conclusiones: dict[str, str]) -> str:
    filas_sube, filas_baja, sin_datos = [], [], []
    for _, f in m["catalogo"].iterrows():
        t = f["ticker"]
        cambio = _cambio_semana(m["precios"][t], hasta) if t in m["precios"] else None
        n = len([x for x in noticias if x.ticker == t and 0 <= (hasta - x.fecha).days <= 7])
        enlace = f"<td><a href='#{m['id']}-{t.replace('.', '-')}'>{html.escape(f['nombre'])}</a></td>"
        if cambio is None:
            sin_datos.append(f"<tr>{enlace}<td>sin datos</td><td>{n}</td></tr>")
            continue
        celda = f"<span class='{_clase(cambio)}'>{'+' if cambio > 0 else '−'}{_pct(cambio)}</span>"
        fila = (cambio, f"<tr>{enlace}<td>{celda}</td><td>{n}</td></tr>")
        (filas_sube if cambio > 0 else filas_baja).append(fila)
    filas_sube.sort(key=lambda x: -x[0])
    filas_baja.sort(key=lambda x: x[0])
    cab = "<thead><tr><th>Empresa</th><th>Cambio en la semana</th><th>Noticias</th></tr></thead>"
    tabla = lambda filas: "<table>" + cab + "<tbody>" + "".join(x[1] for x in filas) + "</tbody></table>"
    tabla_sin = ("<table>" + cab + "<tbody>" + "".join(sin_datos) + "</tbody></table>") if sin_datos else ""
    bloques = "".join(
        f"<details id='{m['id']}-{f['ticker'].replace('.', '-')}'><summary><strong>{html.escape(f['nombre'])}</strong></summary>"
        f"<div class='bloque'>{conclusiones.get(f"{m['id']}|{f['ticker']}", '')}{detalles.get(f"{m['id']}|{f['ticker']}", '<p>Sin datos.</p>')}</div></details>"
        for _, f in m["catalogo"].iterrows())
    return f"""<div class='panel' id='{m['id']}'>
<section><h2>Esta semana en {html.escape(m['nombre'])}</h2>
<p>Qué se ha movido en las últimas cinco sesiones. Solo describe el movimiento, no dice si es bueno o malo.</p>
<h3>Han subido ({len(filas_sube)})</h3>{tabla(filas_sube)}
<h3>Han bajado ({len(filas_baja)})</h3>{tabla(filas_baja)}
{('<h3>Sin datos</h3>' + tabla_sin) if sin_datos else ''}
</section>
<section><h2>Detalle por empresa</h2>
<p>Pulsa una empresa para ver su gráfico, sus noticias recientes y lo que pasó antes en casos parecidos.</p>
{bloques}</section></div>"""


def generar_multi(mercados: list[dict], hasta: date, detalles: dict[str, str] | None = None,
                  conclusiones: dict[str, str] | None = None) -> str:
    """mercados: [{"id","nombre","catalogo","precios","indice","noticias"}]. Una pestaña por mercado."""
    detalles = detalles or {}
    conclusiones = conclusiones or {}
    datos_js = _datos_js(mercados, hasta)
    botones = "".join(f"<button role='tab' data-tab='{m['id']}'>{html.escape(m['nombre'])}</button>" for m in mercados)
    paneles = "".join(_panel_mercado(m, m["noticias"], hasta, detalles, conclusiones) for m in mercados)
    opciones_tipo = "<option value='compra'>Comprar</option><option value='venta'>Vender</option>"
    glosario = "".join(f"<li><strong>{html.escape(a)}:</strong> {html.escape(b)}</li>" for a, b in GLOSARIO)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Aprender bolsa paso a paso</title>
<style>
body{{font-family:system-ui,sans-serif;line-height:1.5;margin:0}}
main{{max-width:760px;margin:0 auto;padding:16px}}
section{{margin:20px 0;padding:12px 16px;border:1px solid #d0d7de;border-radius:10px}}
table{{width:100%;border-collapse:collapse;font-size:15px}}
th,td{{text-align:left;padding:6px;border-bottom:1px solid #e5e7eb}}
.sube{{color:#13703a;font-weight:600}} .baja{{color:#b42318;font-weight:600}}
@media (prefers-color-scheme: dark){{.sube{{color:#6fd392}} .baja{{color:#ff8a80}}}}
.pestanas{{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}}
.pestanas button{{padding:8px 12px;border:1px solid #9aa0a6;border-radius:8px;background:none;color:inherit;font-size:15px;cursor:pointer}}
.pestanas button.activa{{background:#3b6fb6;color:#fff;border-color:#3b6fb6}}
.panel{{display:none}} .panel.activo{{display:block}}
.formulario{{display:grid;gap:10px;margin:12px 0}} .formulario label{{display:grid;gap:4px}}
.formulario select,.formulario input{{font-size:16px;padding:8px}}
.boton{{padding:10px 14px;border:0;border-radius:8px;background:#3b6fb6;color:#fff;font-size:16px}}
.boton.secundario{{background:#6b7280}}
</style></head>
<body><main>
<h1>Aprender bolsa paso a paso</h1>
<p>Datos hasta el {hasta.isoformat()}. Es información para aprender, no un consejo de compra ni de venta.</p>
<nav class='pestanas' role='tablist'>{botones}
<button role='tab' data-tab='t-simulador'>Mi simulador</button>
<button role='tab' data-tab='t-renta'>Renta fija y cuentas</button>
<button role='tab' data-tab='t-glosario'>Palabras básicas</button>
</nav>
{paneles}
<div class='panel' id='t-simulador'>
<section><h2>Mi simulador</h2>
<p>Dinero simulado, sin riesgo real. Tú decides cada compra y cada venta. Las operaciones se guardan en este dispositivo.</p>
<p><small>Los precios son de cierre, no en tiempo real. El precio actual puede ser distinto.</small></p>
<div class='formulario'>
<label>Empresa <select id='sim-empresa'></select></label>
<label>Operación <select id='sim-tipo'>{opciones_tipo}</select></label>
<label>Fecha <input type='date' id='sim-fecha'></label>
<label>Número de acciones <input type='number' id='sim-n' min='0' step='0.01' value='1'></label>
<p id='sim-previa'></p>
<button id='sim-registrar' class='boton'>Registrar operación</button>
<button id='sim-borrar' class='boton secundario'>Borrar todo</button>
</div>
<div id='sim-resumen'></div></section></div>
<div class='panel' id='t-renta'>
<section><h2>Renta fija y cuentas</h2>
<p>Calcula lo que habría dado una inversión con un tipo ya fijado. Escribe el tipo que aparece en el resultado oficial de la subasta o en tu cuenta. No predice el tipo futuro.</p>
<h3>Letras del Tesoro</h3>
<div class='formulario'>
<label>Importe a invertir (€) <input type='number' id='rf-l-importe' min='0' step='100' value='5000'></label>
<label>Tipo marginal de la subasta (%) <input type='number' id='rf-l-tipo' min='0' step='0.001' value='2.726'></label>
<label>Días hasta el vencimiento <input type='number' id='rf-l-dias' min='1' step='1' value='84'></label>
<label>Comisión (%) <input type='number' id='rf-l-com' min='0' step='0.01' value='0'></label>
<button id='rf-l-calc' class='boton'>Calcular letra</button>
</div>
<div id='rf-l-res'></div>
<h3>Cuenta remunerada</h3>
<div class='formulario'>
<label>Saldo (€) <input type='number' id='rf-c-saldo' min='0' step='100' value='10000'></label>
<label>Tipo anual de la cuenta (%) <input type='number' id='rf-c-tasa' min='0' step='0.01' value='2'></label>
<label>Días <input type='number' id='rf-c-dias' min='1' step='1' value='365'></label>
<button id='rf-c-calc' class='boton'>Calcular cuenta</button>
</div>
<div id='rf-c-res'></div>
<p><small>Letras: base actual/360. Cuenta: intereses simples, base actual/365, sin comisiones. Son cálculos de ejemplo con los tipos que escribas.</small></p>
</section></div>
<div class='panel' id='t-glosario'>
<section><h2>Palabras básicas</h2><ul>{glosario}</ul></section></div>
</main>
<script>const DATOS = {datos_js};
{SIM_JS}
function mostrar(id){{document.querySelectorAll('.panel').forEach(function(p){{p.classList.toggle('activo',p.id===id);}});document.querySelectorAll('.pestanas button').forEach(function(b){{b.classList.toggle('activa',b.dataset.tab===id);}});}}
document.querySelectorAll('.pestanas button').forEach(function(b){{b.addEventListener('click',function(){{mostrar(b.dataset.tab);window.scrollTo(0,0);}});}});
function abrirDestino(){{var d=location.hash&&document.querySelector(location.hash);if(d&&d.tagName==='DETAILS'){{var panel=d.closest('.panel');if(panel)mostrar(panel.id);d.open=true;d.scrollIntoView();}}}}
window.addEventListener('hashchange',abrirDestino);abrirDestino();
function eur(x){{return x.toLocaleString('es-ES',{{minimumFractionDigits:2,maximumFractionDigits:2}})+' €';}}
function num(id){{return parseFloat(document.getElementById(id).value)||0;}}
function calcLetra(importe,tipo,dias,com){{var precio=100/(1+tipo/100*dias/360);var coste=importe*(1+com/100);var cobro=importe/precio*100;var b=cobro-coste;return {{precio:precio,coste:coste,cobro:cobro,beneficio:b,rent:coste?b/coste*100:0}};}}
function calcCuenta(saldo,tasa,dias){{var i=saldo*tasa/100*dias/365;return {{intereses:i,final:saldo+i,rent:saldo?i/saldo*100:0}};}}
document.getElementById('rf-l-calc').addEventListener('click',function(){{var r=calcLetra(num('rf-l-importe'),num('rf-l-tipo'),num('rf-l-dias'),num('rf-l-com'));document.getElementById('rf-l-res').innerHTML="<p>Precio por cada 100 €: "+r.precio.toFixed(3).replace('.',',')+"</p><p>Coste total: "+eur(r.coste)+"</p><p>Cobro al vencimiento: "+eur(r.cobro)+"</p><p>Beneficio bruto: "+eur(r.beneficio)+" ("+r.rent.toFixed(2).replace('.',',')+" %)</p>";}});
document.getElementById('rf-c-calc').addEventListener('click',function(){{var r=calcCuenta(num('rf-c-saldo'),num('rf-c-tasa'),num('rf-c-dias'));document.getElementById('rf-c-res').innerHTML="<p>Intereses: "+eur(r.intereses)+"</p><p>Saldo final: "+eur(r.final)+"</p><p>Rentabilidad del periodo: "+r.rent.toFixed(2).replace('.',',')+" %</p>";}});
if(!location.hash)mostrar('{mercados[0]['id']}');
</script></body></html>
"""
