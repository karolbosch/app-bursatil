"""Pantalla estática de noticias e impacto por empresa. Borrador para revisión de diseño.

Genera un HTML sin JavaScript: cada empresa es un bloque plegable con sus últimas noticias
y su impacto histórico. No recomienda nada y no ejecuta operaciones.
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

import explicar
import impacto
import noticias as nt
from impacto import MINIMO_CASOS, VENTANAS

ETIQUETAS = {
    "hecho": "Hecho",
    "prevision": "Previsión",
    "opinion": "Opinión",
    "cotizacion": "Cotización",
    "sin_clasificar": "Sin clasificar",
}

CSS = """
:root { color-scheme: light dark; --fondo:#fafafa; --texto:#1b1b1f; --suave:#5f6368; --linea:#dadce0;
        --acento:#0b57d0; --aviso:#8a5a00; --aviso-fondo:#fff4d6; }
@media (prefers-color-scheme: dark) { :root { --fondo:#121214; --texto:#e8e8ea; --suave:#a0a4ab;
        --linea:#33363d; --acento:#8ab4f8; --aviso:#ffd27a; --aviso-fondo:#3a2e10; } }
* { box-sizing: border-box; }
body { margin:0; padding:16px; font:16px/1.45 system-ui,-apple-system,sans-serif; background:var(--fondo); color:var(--texto); }
h1 { font-size:1.35rem; margin:0 0 4px; }
h2 { font-size:1.1rem; margin:0; }
.aviso-general { background:var(--aviso-fondo); color:var(--aviso); border-radius:10px; padding:12px; margin:12px 0 16px; font-size:.92rem; }
details { border:1px solid var(--linea); border-radius:12px; margin:10px 0; padding:0 12px; background:transparent; }
summary { cursor:pointer; padding:12px 0; list-style:none; display:flex; justify-content:space-between; align-items:center; }
summary::-webkit-details-marker { display:none; }
summary::after { content:"＋"; color:var(--suave); }
details[open] summary::after { content:"−"; }
.bloque { padding:0 0 12px; }
h3 { font-size:.95rem; margin:12px 0 6px; color:var(--suave); font-weight:600; }
ul.noticias { list-style:none; padding:0; margin:0; }
ul.noticias li { padding:8px 0; border-top:1px solid var(--linea); }
.meta { font-size:.82rem; color:var(--suave); }
.etiqueta { display:inline-block; font-size:.75rem; border:1px solid var(--linea); border-radius:999px; padding:0 8px; margin-right:4px; }
a { color:var(--acento); }
table { width:100%; border-collapse:collapse; font-size:.9rem; }
.tabla { overflow-x:auto; -webkit-overflow-scrolling:touch; }
th, td { text-align:left; padding:6px 4px; border-top:1px solid var(--linea); }
th { color:var(--suave); font-weight:600; }
.pocos { color:var(--aviso); font-size:.8rem; }
footer { margin-top:20px; font-size:.82rem; color:var(--suave); }
"""


def _e(texto) -> str:
    return html.escape(str(texto))


def _bloque_noticias(ticker: str, noticias: list[nt.Noticia]) -> str:
    propias = sorted((n for n in noticias if n.ticker == ticker), key=lambda n: n.fecha, reverse=True)[:10]
    if not propias:
        return "<p class='meta'>No hay noticias guardadas para este valor.</p>"
    items = []
    for n in propias:
        titulo = _e(n.titular)
        if n.url:
            titulo = f"<a href='{_e(n.url)}' rel='noopener'>{titulo}</a>"
        etiqueta = ETIQUETAS.get(n.tipo, n.tipo)
        items.append(
            f"<li><span class='meta'>{n.fecha.isoformat()} · {_e(n.fuente or 'sin fuente')}</span><br>"
            f"<span class='etiqueta'>{_e(etiqueta)}</span>{titulo}</li>"
        )
    return "<ul class='noticias'>" + "".join(items) + "</ul>"


def _bloque_impacto(ticker: str, impactos_df: pd.DataFrame) -> str:
    sub = impactos_df[impactos_df["ticker"] == ticker] if not impactos_df.empty else impactos_df
    if sub.empty:
        return "<p class='meta'>Todavía no hay noticias con precio para medir su impacto.</p>"
    filas = []
    for k in VENTANAS:
        v = pd.to_numeric(sub[f"anormal_{k}"], errors="coerce").dropna()
        if v.empty:
            filas.append(f"<tr><td>{k}</td><td colspan='3' class='meta'>sin datos suficientes</td></tr>")
            continue
        aviso = "" if len(v) >= MINIMO_CASOS else f"<br><span class='pocos'>pocos casos (&lt;{MINIMO_CASOS})</span>"
        filas.append(
            f"<tr><td>{k}</td><td>{len(v)}</td><td>{v.mean():+.2%}</td>"
            f"<td>{int((v > 0).sum())} de {len(v)}{aviso}</td></tr>"
        )
    return (
        "<div class='tabla'><table><tr><th>Sesiones</th><th>Casos</th><th>Media frente al índice</th><th>Veces por encima</th></tr>"
        + "".join(filas) + "</table></div>"
        + "<p class='meta'>Asociación en el pasado, no causa ni predicción.</p>"
    )


def _lista_noticias_html(noticias_lista) -> str:
    items = []
    for n in noticias_lista:
        titulo = _e(n.titular)
        if n.url:
            titulo = f"<a href='{_e(n.url)}' rel='noopener'>{titulo}</a>"
        items.append(
            f"<li><span class='meta'>{n.fecha.isoformat()} · {_e(n.fuente or 'sin fuente')}</span><br>"
            f"<span class='etiqueta'>{_e(ETIQUETAS.get(n.tipo, n.tipo))}</span>{titulo}</li>"
        )
    return "<ul class='noticias'>" + "".join(items) + "</ul>"


def bloque_explicacion(movimientos, recientes_lista, historial: dict) -> str:
    """Movimientos grandes con noticias asociadas, noticias recientes e historial por tipo."""
    partes = ["<h3>Movimientos grandes y noticias asociadas</h3>"]
    if not movimientos:
        partes.append("<p class='meta'>No hay sesiones con variación de 3 % o más en los últimos dos años.</p>")
    for m in movimientos[:15]:
        frase = explicar.frase_movimiento(m)
        partes.append(f"<p><strong>{_e(frase)}</strong></p>")
        if m.noticias:
            partes.append(_lista_noticias_html(m.noticias))
    partes.append("<h3>Noticias de los últimos 7 días</h3>")
    if recientes_lista:
        partes.append(_lista_noticias_html(recientes_lista))
    else:
        partes.append("<p class='meta'>No hay noticias guardadas de los últimos 7 días.</p>")
    partes.append("<h3>Qué dice el historial de cada tipo en este valor</h3>")
    if historial:
        partes.append("<ul class='historial'>" + "".join(
            f"<li>{_e(explicar.frase_historial(tipo, h))}</li>" for tipo, h in historial.items()) + "</ul>")
    else:
        partes.append("<p class='meta'>Sin historial suficiente.</p>")
    partes.append(
        "<p class='meta'>Una noticia cercana a un movimiento solo es una coincidencia: "
        "no demuestra que la causara. Esta pantalla no dice hacia dónde irá el precio.</p>"
    )
    return "".join(partes)


def generar_html(catalogo: pd.DataFrame, noticias: list[nt.Noticia], impactos_df: pd.DataFrame,
                 generado: str, explicaciones: dict[str, str] | None = None) -> str:
    explicaciones = explicaciones or {}
    bloques = []
    for i, (_, f) in enumerate(catalogo.iterrows()):
        abierto = " open" if i == 0 else ""
        bloques.append(
            f"<details{abierto}><summary><h2>{_e(f['nombre'])}</h2><span class='meta'>{_e(f['ticker'])}</span></summary>"
            f"<div class='bloque'><h3>Últimas noticias</h3>{_bloque_noticias(f['ticker'], noticias)}"
            f"<h3>Impacto pasado</h3>{_bloque_impacto(f['ticker'], impactos_df)}"
            f"{explicaciones.get(f['ticker'], '')}</div></details>"
        )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Noticias e impacto por empresa</title><style>{CSS}</style></head>
<body>
<h1>Noticias e impacto por empresa</h1>
<p class='meta'>Datos hasta {_e(generado)}.</p>
<div class='aviso-general'>
Esto es información, no recomendación. Las etiquetas son automáticas y pueden equivocarse.
El impacto mide lo que pasó en el pasado frente al índice; no predice el futuro ni prueba una causa.
Esta pantalla no compra ni vende nada y no dice hacia dónde irá el precio.
</div>
{''.join(bloques)}
<footer>Borrador para revisión de diseño. No publicado.</footer>
</body></html>
"""


def escribir(ruta: Path, html_texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(html_texto, encoding="utf-8")
