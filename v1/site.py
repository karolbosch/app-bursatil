"""Genera la app para el móvil: docs/index.html con cuatro pestañas.

Pestañas: Información, Previsión frente a real, Histórico y Simulador.
Se regenera en la nube tras cada ejecución. Los precios del simulador
se guardan dentro de la página; no hace falta conexión a Yahoo en el móvil.
"""
from __future__ import annotations

import html
import json
from datetime import timedelta
from pathlib import Path

import pandas as pd

import core
import main
import panel

BASE = Path(__file__).parent
DOCS = BASE / "docs"

# Activos que el simulador puede usar. Para añadir uno, pon aquí su ticker.
ACTIVOS = {
    "MSCI World (ETF SWDA)": "SWDA.L",
    "IBEX 35": "^IBEX",
    "S&P 500": "^GSPC",
}
# Nombre del índice en las predicciones -> nombre en ACTIVOS
MAPA_PREDICCION = {"IBEX35": "IBEX 35", "SP500": "S&P 500"}

CSS_EXTRA = """
.tabs{display:flex;gap:6px;margin:10px 0;flex-wrap:wrap}
.tabs button{flex:1;min-width:0;padding:10px 6px;border:1px solid #d6dae1;border-radius:10px;background:#fff;font-size:.85rem;cursor:pointer}
.tabs button[aria-pressed=true]{background:#1d2330;color:#fff;border-color:#1d2330}
.pestana{display:none}.pestana.activa{display:block}
label{display:block;font-size:.9rem;margin:8px 0 4px;color:#444}
input,select{width:100%;box-sizing:border-box;padding:10px;font-size:1rem;border:1px solid #cfd4dc;border-radius:8px;background:#fff}
.res td{font-size:.92rem}
.pequeno{font-size:.8rem;color:#666}
"""


def _esc(x) -> str:
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def precios_2_anios() -> dict:
    """Cierres diarios de los últimos dos años, por activo."""
    limite = pd.Timestamp.today().normalize() - pd.DateOffset(years=2)
    datos = {}
    for nombre, ticker in ACTIVOS.items():
        serie = main.fetch_prices(ticker)
        serie = serie[serie.index >= limite]
        datos[nombre] = [[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in serie.items()]
    return datos


def precios_24h() -> dict:
    """Precios cada 15 minutos de las últimas 24 horas de datos disponibles, por activo.

    Yahoo da los datos con retraso y el mercado está cerrado de noche y en festivos,
    así que la ventana termina en el último dato disponible, no en la hora actual.
    """
    import yfinance as yf

    datos = {}
    for nombre, ticker in ACTIVOS.items():
        try:
            df = yf.download(ticker, period="5d", interval="15m", auto_adjust=True, progress=False)
        except Exception:
            datos[nombre] = []
            continue
        if df is None or df.empty:
            datos[nombre] = []
            continue
        cierre = df["Close"]
        if isinstance(cierre, pd.DataFrame):
            cierre = cierre.iloc[:, 0]
        cierre = cierre.dropna()
        idx = cierre.index
        idx = idx.tz_localize("UTC") if idx.tz is None else idx
        idx = idx.tz_convert("Europe/Madrid")
        cierre.index = idx
        if cierre.empty:
            datos[nombre] = []
            continue
        corte = cierre.index[-1] - pd.Timedelta(hours=24)
        cierre = cierre[cierre.index >= corte]
        datos[nombre] = [[t.strftime("%Y-%m-%d %H:%M"), round(float(v), 4)] for t, v in cierre.items()]
    return datos


def predicciones_para_simulador() -> list[dict]:
    p = core.load_predictions()
    if p.empty:
        return []
    out = []
    for _, r in p.iterrows():
        nombre = MAPA_PREDICCION.get(r["indice"])
        if nombre:
            out.append({"activo": nombre, "fecha": str(r["fecha_objetivo"]), "prevision": str(r["prevision"])})
    return out


def grafico_svg(serie: list[list], titulo: str) -> str:
    """Gráfico de línea de los últimos 365 días, dibujado en SVG (sin librerías)."""
    if len(serie) < 2:
        return "<p class='muted'>Sin datos suficientes todavía.</p>"
    limite = (pd.Timestamp(serie[-1][0]) - timedelta(days=365)).strftime("%Y-%m-%d")
    pts = [(f, v) for f, v in serie if f >= limite]
    if len(pts) < 2:
        return "<p class='muted'>Sin datos suficientes todavía.</p>"
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    rango = (hi - lo) or 1
    w, h = 520, 160
    coords = []
    for i, (_, v) in enumerate(pts):
        x = i * w / (len(pts) - 1)
        y = h - (v - lo) / rango * (h - 10) - 5
        coords.append(f"{x:.1f},{y:.1f}")
    cambio = (vals[-1] / vals[0] - 1) * 100
    clase = "sube" if cambio >= 0 else "baja"
    return (
        f"<h2>{_esc(titulo)}</h2>"
        f"<p class='{clase}'>Último año: {cambio:+.1f} %</p>"
        f"<svg viewBox='0 0 {w} {h}' width='100%' role='img' "
        f"aria-label='Evolución de {_esc(titulo)} en el último año'>"
        f"<polyline fill='none' stroke='#1d2330' stroke-width='2' points='{' '.join(coords)}'/></svg>"
        f"<p class='pequeno'>{pts[0][0]} a {pts[-1][0]}</p>"
    )


def pestana_informacion(preds: pd.DataFrame, outs: pd.DataFrame) -> str:
    bloques = "".join(panel._block_index(n, preds, outs) for n in ("IBEX35", "SP500"))
    return (
        bloques
        + "<section class='card'><h2>Qué significa esto</h2><ul>"
        "<li>Es un experimento para medir si el modelo acierta más que las referencias simples.</li>"
        "<li>Sube o baja: movimiento esperado del índice en la siguiente sesión.</li>"
        "<li>Las explicaciones muestran coincidencias, no causas.</li>"
        "<li>No es una recomendación de compra ni de venta.</li></ul></section>"
    )


def pestana_previsiones(preds: pd.DataFrame, outs: pd.DataFrame) -> str:
    if preds.empty:
        return "<section class='card'><p>Todavía no hay predicciones registradas.</p></section>"
    cruzado = preds.merge(outs[["id", "real", "acierto"]], on="id", how="left") if not outs.empty else preds.assign(real="", acierto="")
    cruzado = cruzado.sort_values("fecha_objetivo", ascending=False).head(60)
    filas = []
    for _, r in cruzado.iterrows():
        acierto = r.get("acierto")
        marca = "Acierto" if str(acierto) == "1" else "Fallo" if str(acierto) == "0" else "Pendiente"
        filas.append(
            f"<tr><td>{_esc(r['fecha_objetivo'])}</td><td>{_esc(r['indice'])}</td>"
            f"<td>{_esc(r['prevision'])}</td><td>{_esc(r.get('real', ''))}</td><td>{marca}</td></tr>"
        )
    s = panel._stats(outs) if not outs.empty else {"n": 0}
    if s.get("n", 0):
        resumen = (
            f"<p>Aciertos: <b>{s['k']}</b> de {s['n']}. Repetir lo de ayer: {s['ayer']}. "
            f"Siempre sube: {s['sube']}. Probabilidad de azar: {s['p']:.0%}.</p>"
            "<p class='pequeno'>Con menos de 100 casos el resultado no es concluyente.</p>"
        )
    else:
        resumen = "<p class='pequeno'>Todavía no hay sesiones evaluadas.</p>"
    return (
        f"<section class='card'><h2>Resumen</h2>{resumen}</section>"
        "<section class='card'><table><tr><th>Fecha</th><th>Índice</th><th>Previsión</th>"
        "<th>Real</th><th></th></tr>" + "".join(filas) + "</table></section>"
    )


MAPA_NOTICIAS = {"IBEX 35": "IBEX35", "S&P 500": "SP500"}


def estudio_movimientos(precios: dict, umbral: float = 1.0, max_dias: int = 40) -> str:
    """Días con subida o bajada de al menos `umbral` %, con los titulares de ese día y el anterior.

    Muestra coincidencias de prensa, no causas. No cambia ninguna predicción.
    """
    secciones = []
    for activo, serie in precios.items():
        indice = MAPA_NOTICIAS.get(activo)
        if not indice or len(serie) < 3:
            continue
        noticias = core.load_news(indice)
        if not noticias.empty:
            noticias = noticias.assign(dia=pd.to_datetime(noticias["publicado_utc"], utc=True).dt.tz_convert(None).dt.strftime("%Y-%m-%d"))
        filas = []
        for i in range(1, len(serie)):
            fecha, cierre = serie[i]
            cambio = (cierre / serie[i - 1][1] - 1) * 100
            if abs(cambio) < umbral:
                continue
            anterior = serie[i - 1][0]
            if not noticias.empty:
                titulares = noticias[noticias["dia"].isin([fecha, anterior])]["titular"].tolist()[:4]
            else:
                titulares = []
            lista = "".join(f"<li>{_esc(t)}</li>" for t in titulares) or "<li class='muted'>Sin titulares guardados este día.</li>"
            clase = "sube" if cambio > 0 else "baja"
            filas.append((fecha, f"<div style='margin:10px 0'><b class='{clase}'>{fecha}: {cambio:+.1f} %</b><ul>{lista}</ul></div>"))
        filas = filas[-max_dias:][::-1]
        cuerpo = "".join(h for _, h in filas) or "<p class='muted'>Sin días con movimientos de ese tamaño.</p>"
        secciones.append(f"<h2>{_esc(activo)}</h2>{cuerpo}")
    if not secciones:
        return ""
    return (
        "<section class='card'><h2>Días con movimientos</h2>"
        "<p class='pequeno'>Titulares publicados ese día o el anterior. Son coincidencias de prensa, no causas.</p>"
        + "".join(secciones) + "</section>"
    )


def probabilidades_factores(precios: dict, lexico: dict, meses: int = 6) -> str:
    """Probabilidad de subida o bajada en la sesión siguiente, según factores pasados.

    Factores: subida o bajada de la sesión anterior, y tono de los titulares del día.
    Son coincidencias históricas, no causas. Con pocos casos, el resultado no es fiable.
    """
    filas_html = []
    for activo, serie in precios.items():
        indice = MAPA_NOTICIAS.get(activo)
        if not indice or len(serie) < 40:
            continue
        limite = (pd.Timestamp(serie[-1][0]) - pd.DateOffset(months=meses)).strftime("%Y-%m-%d")
        serie = [s for s in serie if s[0] >= limite]
        noticias = core.load_news(indice)
        if not noticias.empty:
            noticias = noticias.assign(dia=pd.to_datetime(noticias["publicado_utc"], utc=True).dt.tz_convert(None).dt.strftime("%Y-%m-%d"))
        grupos = {"Subió la sesión anterior": [], "Bajó la sesión anterior": [],
                  "Titulares positivos ese día": [], "Titulares negativos ese día": []}
        for i in range(1, len(serie) - 1):
            ayer_ret = serie[i][1] / serie[i - 1][1] - 1
            manana_sube = serie[i + 1][1] > serie[i][1]
            if ayer_ret > 0.003:
                grupos["Subió la sesión anterior"].append(manana_sube)
            elif ayer_ret < -0.003:
                grupos["Bajó la sesión anterior"].append(manana_sube)
            if not noticias.empty:
                fecha = serie[i][0]
                titulares = noticias[noticias["dia"].isin([fecha])]["titular"].tolist()
                if titulares:
                    tono, _ = core.news_score(titulares, lexico)
                    if tono > 0.2:
                        grupos["Titulares positivos ese día"].append(manana_sube)
                    elif tono < -0.2:
                        grupos["Titulares negativos ese día"].append(manana_sube)
        filas = []
        for nombre, casos in grupos.items():
            n = len(casos)
            if n == 0:
                filas.append(f"<tr><td>{_esc(nombre)}</td><td>0</td><td class='muted'>sin casos</td></tr>")
                continue
            subidas = sum(casos)
            p = subidas / n
            aviso = "" if n >= 30 else " <span class='pequeno'>(pocos casos)</span>"
            filas.append(
                f"<tr><td>{_esc(nombre)}</td><td>{n}</td>"
                f"<td>Sube {p:.0%} · Baja {1 - p:.0%}{aviso}</td></tr>"
            )
        filas_html.append(
            f"<h2>{_esc(activo)}</h2><table><tr><th>Caso</th><th>Sesiones</th><th>Siguiente sesión</th></tr>"
            + "".join(filas) + "</table>"
        )
    if not filas_html:
        return ""
    return (
        "<section class='card'><h2>Qué acompañó a las subidas y bajadas</h2>"
        "<p class='pequeno'>Frecuencias de los últimos seis meses. Son coincidencias, no causas. "
        "Con menos de 30 casos no sacamos conclusiones.</p>"
        + "".join(filas_html) + "</section>"
    )


def pestana_historico(precios: dict, noticias: int, lexico: dict | None = None) -> str:
    bloques = "".join(f"<section class='card'>{grafico_svg(precios[n], n)}</section>" for n in precios)
    return (
        bloques
        + (probabilidades_factores(precios, lexico) if lexico else "")
        + estudio_movimientos(precios)
        + f"<section class='card'><p>Titulares guardados: <b>{noticias}</b>. "
        "El histórico crece con cada recogida diaria.</p></section>"
    )


def pestana_24h(datos_js24: str) -> str:
    """Botones para elegir activo y gráfico de las últimas 24 horas, dibujado en el móvil."""
    botones = "".join(
        f"<button type='button' data-activo='{_esc(n)}' aria-pressed='{'true' if i == 0 else 'false'}'>{_esc(n)}</button>"
        for i, n in enumerate(ACTIVOS)
    )
    return f"""
<section class='card'>
<p class='pequeno'>Elige un activo. Muestra los últimos datos de 15 minutos de las últimas 24 horas. Yahoo los da con retraso y la app se actualiza cada dos horas.</p>
<nav class='tabs' role='group' aria-label='Activo'>{botones}</nav>
</section>
<section class='card' aria-live='polite'>
<div id='grafico24'></div>
</section>
<script>
const D24={datos_js24};
function dibujar24(nombre){{
  const s=D24[nombre]||[];
  const cont=document.getElementById('grafico24');
  if(s.length<2){{cont.innerHTML="<p class='muted'>No hay datos de las últimas 24 horas para este activo.</p>";return}}
  const vals=s.map(p=>p[1]);
  const lo=Math.min(...vals),hi=Math.max(...vals),rango=(hi-lo)||1;
  const w=520,h=200;
  const pts=s.map((p,i)=>{{const x=i*w/(s.length-1);const y=h-(p[1]-lo)/rango*(h-10)-5;return x.toFixed(1)+','+y.toFixed(1)}}).join(' ');
  const cambio=(vals[vals.length-1]/vals[0]-1)*100;
  const clase=cambio>=0?'sube':'baja';
  cont.innerHTML=
    `<h2>${{nombre}}</h2>`+
    `<p class='${{clase}}'>Últimas 24 horas: ${{cambio>=0?'+':''}}${{cambio.toFixed(2)}} %</p>`+
    `<svg viewBox='0 0 ${{w}} ${{h}}' width='100%' role='img' aria-label='Evolución de ${{nombre}} en las últimas 24 horas'>`+
    `<polyline fill='none' stroke='#1d2330' stroke-width='2' points='${{pts}}'/></svg>`+
    `<p class='pequeno'>De ${{s[0][0]}} a ${{s[s.length-1][0]}} (hora de Madrid)</p>`;
}}
document.querySelectorAll('[data-activo]').forEach(b=>b.addEventListener('click',()=>{{
  document.querySelectorAll('[data-activo]').forEach(x=>x.setAttribute('aria-pressed',x===b?'true':'false'));
  dibujar24(b.dataset.activo);
}}));
dibujar24(document.querySelector('[data-activo]').dataset.activo);
</script>"""


def pestana_simulador(datos_js: str) -> str:
    opciones = "".join(f"<option>{_esc(n)}</option>" for n in ACTIVOS)
    return f"""
<section class='card'>
<p class='pequeno'>Simulación con datos pasados. No es una recomendación ni tiene en cuenta impuestos ni comisiones.</p>
<label for='activo'>Activo</label>
<select id='activo'>{opciones}</select>
<label for='inicial'>Capital inicial (€)</label>
<input id='inicial' type='number' inputmode='decimal' value='6000' min='0'>
<label for='mensual'>Aportación mensual (€)</label>
<input id='mensual' type='number' inputmode='decimal' value='500' min='0'>
</section>
<section class='card res' aria-live='polite'>
<h2>Último año</h2>
<table id='tabla'></table>
<p class='pequeno' id='nota'></p>
</section>
<script>
const DATOS={datos_js};
const ANIO=(()=>{{const d=new Date();d.setFullYear(d.getFullYear()-1);return d.toISOString().slice(0,10)}})();
function primerDiaMes(serie){{const meses={{}};serie.forEach(([f,v])=>{{const m=f.slice(0,7);if(!(m in meses))meses[m]=[f,v]}});return Object.values(meses)}}
function euros(x){{return Math.round(x).toLocaleString('es-ES')+' €'}}
function simular(){{
  const activo=document.getElementById('activo').value;
  const inicial=Math.max(0,parseFloat(document.getElementById('inicial').value)||0);
  const mensual=Math.max(0,parseFloat(document.getElementById('mensual').value)||0);
  const serie=(DATOS.precios[activo]||[]).filter(([f])=>f>=ANIO);
  if(serie.length<2){{document.getElementById('tabla').innerHTML='';document.getElementById('nota').textContent='Sin datos de precios para este activo.';return}}
  const compras=primerDiaMes(serie);
  const preds=DATOS.predicciones.filter(p=>p.activo===activo).sort((a,b)=>a.fecha<b.fecha?-1:1);
  function previsionHasta(fecha){{let r=null;for(const p of preds){{if(p.fecha<=fecha)r=p.prevision}}return r}}
  function correr(usarModelo){{
    let unidades=0,aportado=0;
    compras.forEach(([f,v],i)=>{{
      const aporte=(i===0?inicial:mensual);
      if(usarModelo){{const p=previsionHasta(f);if(p==='baja'&&i>0)return}}
      unidades+=aporte/v;aportado+=aporte;
    }});
    const ultimo=serie[serie.length-1][1];
    const valor=unidades*ultimo;
    return {{aportado,valor,ganancia:aportado?(valor/aportado-1)*100:0}};
  }}
  const siempre=correr(false),conModelo=correr(true);
  const tieneModelo=preds.length>0;
  document.getElementById('tabla').innerHTML=
    "<tr><th></th><th>Comprar cada mes</th><th>Con el modelo</th></tr>"+
    `<tr><td>Aportado</td><td>${{euros(siempre.aportado)}}</td><td>${{euros(conModelo.aportado)}}</td></tr>`+
    `<tr><td>Valor final</td><td>${{euros(siempre.valor)}}</td><td>${{euros(conModelo.valor)}}</td></tr>`+
    `<tr><td>Rentabilidad</td><td>${{siempre.ganancia.toFixed(1)}} %</td><td>${{conModelo.ganancia.toFixed(1)}} %</td></tr>`;
  document.getElementById('nota').textContent=tieneModelo
    ?'"Con el modelo" salta una compra cuando la última predicción registrada era "baja". Hasta tener historial de predicciones, ambas columnas coinciden.'
    :'Todavía no hay predicciones registradas para este activo, así que ambas columnas coinciden.';
}}
document.getElementById('activo').addEventListener('change',simular);
document.getElementById('inicial').addEventListener('input',simular);
document.getElementById('mensual').addEventListener('input',simular);
simular();
</script>"""


def build(out_dir: Path = DOCS) -> Path:
    preds = core.load_predictions()
    outs = core.load_outcomes()
    precios = precios_2_anios()
    precios24 = precios_24h()
    noticias = len(core.load_news("IBEX35")) + len(core.load_news("SP500"))
    datos_js = json.dumps({"precios": precios, "predicciones": predicciones_para_simulador()}, ensure_ascii=False)

    pestanas = [
        ("info", "Información", pestana_informacion(preds, outs)),
        ("prev", "Previsión frente a real", pestana_previsiones(preds, outs)),
        ("hist", "Histórico", pestana_historico({k: precios[k] for k in precios}, noticias, main.load_cfg()["lexico"])),
        ("h24", "Últimas 24 h", pestana_24h(json.dumps(precios24, ensure_ascii=False))),
        ("sim", "Simulador", pestana_simulador(datos_js)),
    ]
    botones = "".join(
        f"<button type='button' data-tab='{k}' aria-pressed='{'true' if i == 0 else 'false'}'>{_esc(t)}</button>"
        for i, (k, t, _) in enumerate(pestanas)
    )
    secciones = "".join(
        f"<div class='pestana{' activa' if i == 0 else ''}' id='{k}'>{c}</div>"
        for i, (k, _, c) in enumerate(pestanas)
    )
    actualizado = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
    pagina = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#1d2330">
<link rel="manifest" href="manifest.json">
<title>Bolsa</title><style>{panel.CSS}{CSS_EXTRA}</style></head>
<body><main>
<h1>Bolsa</h1>
<small>Actualizado: {actualizado}</small>
<nav class='tabs' role='group' aria-label='Secciones'>{botones}</nav>
{secciones}
</main>
<script>
document.querySelectorAll('.tabs button').forEach(b=>b.addEventListener('click',()=>{{
  document.querySelectorAll('.tabs button').forEach(x=>x.setAttribute('aria-pressed',x===b?'true':'false'));
  document.querySelectorAll('.pestana').forEach(p=>p.classList.toggle('activa',p.id===b.dataset.tab));
}}));
if('serviceWorker' in navigator){{navigator.serviceWorker.register('sw.js');}}
</script>
</body></html>"""
    out_dir.mkdir(parents=True, exist_ok=True)
    panel.build(out_dir)  # escribe manifest.json y sw.js; el index se sustituye abajo
    (out_dir / "index.html").write_text(pagina, encoding="utf-8")
    return out_dir / "index.html"


if __name__ == "__main__":
    print(build())
