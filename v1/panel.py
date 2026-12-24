"""Genera la pantalla para el móvil: docs/index.html (instalable como app en Android).

Se regenera tras cada ejecución automática. Solo muestra datos ya registrados.
"""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import core

BASE = Path(__file__).parent
DOCS = BASE / "docs"

CSS = """
body{font-family:system-ui,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}
main{max-width:560px;margin:0 auto;padding:14px}
h1{font-size:1.3rem;margin:.2rem 0 .6rem}
h2{font-size:1.05rem;margin:0 0 .4rem}
.card{background:#fff;border-radius:12px;padding:14px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.big{font-size:1.6rem;font-weight:700}
.sube{color:#0a7d3b}.baja{color:#b3261e}.neutral{color:#666}
.aviso{background:#fff4e5;border-radius:10px;padding:10px;font-size:.9rem}
small,.muted{color:#666;font-size:.85rem}
ul{padding-left:1.1rem;margin:.3rem 0}li{margin:.2rem 0;font-size:.92rem}
table{width:100%;border-collapse:collapse;font-size:.92rem}td,th{padding:4px;text-align:left;border-bottom:1px solid #eee}
"""


def _esc(x) -> str:
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def _stats(df: pd.DataFrame) -> dict:
    scored = df[df["acierto"].isin(["0", "1"])] if not df.empty else df
    n = len(scored)
    if n == 0:
        return {"n": 0}
    k = int(scored["acierto"].astype(int).sum())
    ayer = int(scored["referencia_repetir_ayer_acierta"].astype(int).sum())
    sube = int(scored["referencia_siempre_sube_acierta"].astype(int).sum())
    return {"n": n, "k": k, "ayer": ayer, "sube": sube,
            "p": core.binomial_p_greater(k, n)}


def _block_index(nombre: str, preds: pd.DataFrame, outs: pd.DataFrame) -> str:
    p = preds[preds["indice"] == nombre]
    o = outs[outs["indice"] == nombre] if not outs.empty else outs
    parts = [f"<section class='card'><h2>{_esc(nombre)}</h2>"]
    if p.empty:
        parts.append("<p class='muted'>Sin predicciones todavía.</p></section>")
        return "".join(parts)
    ult = p.iloc[-1]
    prev = _esc(ult["prevision"])
    parts.append(
        f"<p>Predicción para <b>{_esc(ult['fecha_objetivo'])}</b></p>"
        f"<p class='big {prev}'>{prev.upper()}</p>"
        f"<small>Registrada antes de la apertura. Versión {_esc(ult['version'])}.</small>"
    )
    expl = _esc(ult["explicacion"]).split(" | ")
    if len(expl) > 1:
        items = "".join(f"<li>{x}</li>" for x in expl[1].split(" / ")[:8])
        parts.append(f"<p><small>{expl[0]}</small></p><p class='muted'>Titulares usados:</p><ul>{items}</ul>")
    if not o.empty:
        last = o.iloc[-1]
        estado = {"1": "Acierto", "0": "Fallo", "": "Neutral (no cuenta)"}.get(_esc(last["acierto"]), "")
        parts.append(
            f"<p><b>Última sesión evaluada ({_esc(last['fecha_objetivo'])}):</b> "
            f"predijo <b>{_esc(last['prevision'])}</b>, el real fue <b>{_esc(last['real'])}</b> "
            f"({_esc(last['cambio_%'])} %). <b>{estado}</b></p>"
        )
    s = _stats(o)
    if s["n"]:
        parts.append(
            "<table><tr><th>Comparación</th><th>Aciertos</th></tr>"
            f"<tr><td>Modelo</td><td>{s['k']}/{s['n']} ({s['k'] / s['n']:.0%})</td></tr>"
            f"<tr><td>Repetir lo de ayer</td><td>{s['ayer']}/{s['n']} ({s['ayer'] / s['n']:.0%})</td></tr>"
            f"<tr><td>Siempre sube</td><td>{s['sube']}/{s['n']} ({s['sube'] / s['n']:.0%})</td></tr>"
            "</table>"
            f"<small>Probabilidad de este resultado por azar: {s['p']:.0%}. "
            + ("Muestra insuficiente para conclusiones." if s["n"] < 100 else "") + "</small>"
        )
    parts.append("</section>")
    return "".join(parts)


def build(out_dir: Path = DOCS) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    preds = core.load_predictions()
    outs = core.load_outcomes()
    alterados = core.verify_predictions()
    cuerpo = []
    if alterados:
        cuerpo.append(f"<div class='aviso'>Atención: filas de predicciones alteradas: {_esc(alterados)}</div>")
    if preds.empty:
        cuerpo.append("<p class='card'>Todavía no hay predicciones registradas.</p>")
    for nombre in ["IBEX35", "SP500"]:
        cuerpo.append(_block_index(nombre, preds, outs))
    cuerpo.append(
        "<section class='card'><h2>Qué significa esto</h2><ul>"
        "<li>Es un experimento para medir si el modelo acierta más que las referencias simples.</li>"
        "<li>Sube o baja: movimiento esperado del índice en la siguiente sesión.</li>"
        "<li>Las explicaciones muestran coincidencias, no causas.</li>"
        "<li>No es una recomendación de compra ni de venta.</li>"
        "</ul></section>"
    )
    actualizado = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    doc = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#1d2330">
<link rel="manifest" href="manifest.json">
<title>Bolsa: predicciones</title><style>{CSS}</style></head>
<body><main>
<h1>Predicciones de bolsa</h1>
<small>Actualizado: {actualizado}</small>
{''.join(cuerpo)}
</main>
<script>if('serviceWorker' in navigator){{navigator.serviceWorker.register('sw.js');}}</script>
</body></html>"""
    (out_dir / "index.html").write_text(doc, encoding="utf-8")
    manifest = {"name": "Predicciones de bolsa", "short_name": "Bolsa", "start_url": "./index.html",
                "display": "standalone", "background_color": "#f6f7f9", "theme_color": "#1d2330",
                "lang": "es"}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    sw = ("self.addEventListener('install',e=>self.skipWaiting());"
          "self.addEventListener('fetch',e=>{e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));});")
    (out_dir / "sw.js").write_text(sw, encoding="utf-8")
    return out_dir / "index.html"
