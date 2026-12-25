"""Pantalla estática de noticias y cambios de precio por empresa. Borrador para revisión.

Está escrita para cualquier persona: frases completas, sin siglas y con una explicación al
principio de cada apartado. No recomienda nada y no ejecuta operaciones.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import pandas as pd

import explicar
import noticias as nt
from impacto import MINIMO_CASOS, VENTANAS

ETIQUETAS = {
    "hecho": "Algo que ha ocurrido",
    "prevision": "Una previsión",
    "opinion": "Una opinión",
    "cotizacion": "Informe del día",
    "sin_clasificar": "Sin clasificar",
}

CSS = """
:root { color-scheme: light dark; --fondo:#f7f7f8; --tarjeta:#ffffff; --texto:#1b1b1f; --suave:#4a4f57;
        --linea:#d9dce1; --acento:#0a5bd3; --aviso:#6b4a00; --aviso-fondo:#fff3cc; }
@media (prefers-color-scheme: dark) { :root { --fondo:#111214; --tarjeta:#1b1d21; --texto:#f2f2f4; --suave:#b7bcc4;
        --linea:#3a3e46; --acento:#9cc2ff; --aviso:#ffe08a; --aviso-fondo:#3a2e10; } }
* { box-sizing: border-box; }
body { margin:0; padding:16px; font:18px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif; background:var(--fondo); color:var(--texto); }
main { max-width:720px; margin:0 auto; }
h1 { font-size:1.6rem; margin:4px 0 8px; line-height:1.25; }
h2 { font-size:1.25rem; margin:0; }
h3 { font-size:1.05rem; margin:20px 0 6px; }
.intro { font-size:1rem; color:var(--suave); margin:0 0 16px; }
.como-leer { background:var(--tarjeta); border:2px solid var(--acento); border-radius:14px; padding:14px 16px; margin:0 0 18px; }
.como-leer h2 { font-size:1.1rem; margin-bottom:6px; }
.como-leer ol { margin:0; padding-left:1.2em; }
.como-leer li { margin:4px 0; }
.aviso { background:var(--aviso-fondo); color:var(--aviso); border-radius:10px; padding:10px 12px; margin:10px 0; font-size:.95rem; }
details { background:var(--tarjeta); border:1px solid var(--linea); border-radius:14px; margin:12px 0; padding:0 14px; }
summary { cursor:pointer; padding:14px 0; list-style:none; display:flex; justify-content:space-between; align-items:center; gap:10px; }
summary::-webkit-details-marker { display:none; }
summary::after { content:"Ver más"; color:var(--acento); font-size:.95rem; white-space:nowrap; }
details[open] summary::after { content:"Ocultar"; }
.bloque { padding:0 0 14px; }
.explica { color:var(--suave); font-size:.95rem; margin:2px 0 8px; }
ul.noticias { list-style:none; padding:0; margin:0; }
ul.noticias li { padding:10px 0; border-top:1px solid var(--linea); }
.meta { font-size:.9rem; color:var(--suave); }
.etiqueta { display:inline-block; font-size:.85rem; border:1px solid var(--linea); border-radius:999px; padding:1px 10px; margin:2px 6px 4px 0; }
.movimiento { border-top:1px solid var(--linea); padding:10px 0 4px; }
a { color:var(--acento); }
ul.frases { padding-left:1.2em; margin:0; }
ul.frases li { margin:6px 0; }
.pocos { color:var(--aviso); }
.sube { color:#13703a; font-weight:600; }
.baja { color:#b42318; font-weight:600; }
@media (prefers-color-scheme: dark) { .sube { color:#6fd392; } .baja { color:#ff8a80; } }
footer { margin-top:24px; font-size:.9rem; color:var(--suave); }
"""


def _e(texto) -> str:
    return html.escape(str(texto))


PATRON_CIFRA = re.compile(r"\b(subió|bajó)( de media)?( un)? (\d+,\d+) %")


def _colorear(texto: str) -> str:
    """Escapa el texto y pinta en verde las subidas y en rojo las bajadas."""
    def pinta(m):
        clase = "sube" if m.group(1) == "subió" else "baja"
        return f"<span class='{clase}'>{m.group(0)}</span>"
    return PATRON_CIFRA.sub(pinta, _e(texto))


def _lista_noticias_html(lista) -> str:
    items = []
    for n in lista:
        titulo = _e(n.titular)
        if n.url:
            titulo = f"<a href='{_e(n.url)}' rel='noopener'>{titulo}</a>"
        items.append(
            f"<li><span class='meta'>{n.fecha.isoformat()} · {_e(n.fuente or 'fuente no indicada')}</span><br>"
            f"<span class='etiqueta'>{_e(ETIQUETAS.get(n.tipo, n.tipo))}</span><br>{titulo}</li>"
        )
    return "<ul class='noticias'>" + "".join(items) + "</ul>"


def _frase_cambio_tras_noticia(k: int, v: pd.Series) -> str:
    dia = "día" if k == 1 else "días"
    n = len(v)
    subidas = int((v > 0).sum())
    texto = (f"{k} {dia} después de una noticia, la acción subió más que el mercado general "
             f"en {subidas} de cada {n} casos.")
    if n < MINIMO_CASOS:
        texto += f" <span class='pocos'>Pocos casos: no sirve para sacar conclusiones.</span>"
    return texto


def bloque_empresa(ticker: str, noticias: list[nt.Noticia], impactos_df: pd.DataFrame,
                   movimientos, recientes_lista, historial: dict) -> str:
    partes = []
    # 1. Noticias recientes
    partes.append("<h3>Lo último que se ha publicado</h3>")
    partes.append("<p class='explica'>Noticias de los últimos 7 días sobre esta empresa.</p>")
    if recientes_lista:
        partes.append(_lista_noticias_html(recientes_lista))
    else:
        partes.append("<p class='meta'>No hay noticias guardadas de los últimos 7 días.</p>")
    # 2. Cambios grandes del precio
    partes.append("<h3>Cambios grandes del precio</h3>")
    partes.append("<p class='explica'>Días en los que la acción subió o bajó 3 % o más. "
                  "Se muestran las noticias de esos días. Que coincidan no prueba que una causara el cambio.</p>")
    if not movimientos:
        partes.append("<p class='meta'>En los últimos dos años no ha habido cambios de 3 % o más en un solo día.</p>")
    for m in movimientos[:15]:
        partes.append("<div class='movimiento'>")
        partes.append(f"<p>{_colorear(explicar.frase_movimiento(m))}</p>")
        if m.noticias:
            partes.append(_lista_noticias_html(m.noticias))
        partes.append("</div>")
    # 3. Qué pasó otras veces
    partes.append("<h3>Qué pasó otras veces</h3>")
    partes.append("<p class='explica'>Lo que ha ocurrido en el pasado con este mismo valor. "
                  "No dice lo que pasará ahora.</p>")
    sub = impactos_df[impactos_df["ticker"] == ticker] if not impactos_df.empty else impactos_df
    if sub.empty:
        partes.append("<p class='meta'>Todavía no hay datos suficientes.</p>")
    else:
        frases = []
        for k in VENTANAS:
            v = pd.to_numeric(sub[f"anormal_{k}"], errors="coerce").dropna()
            if not v.empty:
                frases.append(f"<li>{_frase_cambio_tras_noticia(k, v)}</li>")
        partes.append("<ul class='frases'>" + "".join(frases) + "</ul>")
    if historial:
        partes.append("<h3>Según el tipo de noticia</h3><ul class='frases'>"
                      + "".join(f"<li>{_colorear(explicar.frase_historial(t, h))}</li>" for t, h in historial.items())
                      + "</ul>")
    return "".join(partes)


def generar_html(catalogo: pd.DataFrame, noticias: list[nt.Noticia], impactos_df: pd.DataFrame,
                 generado: str, explicaciones: dict[str, str] | None = None) -> str:
    """`explicaciones` puede traer el bloque ya construido por empresa (ver bloque_empresa)."""
    explicaciones = explicaciones or {}
    bloques = []
    for i, (_, f) in enumerate(catalogo.iterrows()):
        abierto = " open" if i == 0 else ""
        contenido = explicaciones.get(f["ticker"]) or bloque_empresa(
            f["ticker"], noticias, impactos_df, [], [], {})
        bloques.append(
            f"<details{abierto}><summary><h2>{_e(f['nombre'])}</h2></summary>"
            f"<div class='bloque'>{contenido}</div></details>"
        )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Qué está pasando con cada empresa</title><style>{CSS}</style></head>
<body><main>
<h1>Qué está pasando con cada empresa</h1>
<p class='intro'>Información actualizada hasta el {_e(generado)}. Pulsa una empresa para ver sus noticias y sus cambios de precio.</p>
<section class='como-leer'>
<h2>Cómo leer esta página</h2>
<ol>
<li><strong>Es información, no un consejo.</strong> Aquí no se dice si conviene comprar o vender nada.</li>
<li><strong>El mercado general</strong> es el índice de las 35 mayores empresas españolas (el Ibex 35). Sirve para saber si un cambio es propio de la empresa o del conjunto del mercado.</li>
<li><strong>Una noticia cercana a un cambio de precio</strong> solo significa que coinciden en el tiempo. No prueba que una causara el otro.</li>
<li><strong>Pocos casos</strong> significa que hay muy pocos datos para sacar conclusiones.</li>
</ol>
</section>
{''.join(bloques)}
<footer>Borrador para revisar el diseño. No está publicado.</footer>
</main></body></html>
"""


def escribir(ruta: Path, html_texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(html_texto, encoding="utf-8")
