"""Resumen de lo que se publica ahora y de noticias parecidas del pasado.

Parecido = palabras de contenido compartidas en el titular (sin acentos, sin palabras vacías).
Esto encuentra coincidencias de vocabulario, no de significado: revisa siempre los titulares.
Lo que la acción hizo después es asociación histórica, no causa, y no predice el futuro.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

import html as _html

import pandas as pd

import explicar
import impacto
from noticias import Noticia

VACIAS = set("""
a al con de del el en es esta este la las le les lo los no o para por que se sin su sus
un una unos unas y e ante como mas pero sobre tras hasta desde entre cuando ya muy
ser son era fue han hay ha tiene tienen hoy ayer tras nuevo nueva sus tu tus mi
the of and to in for on with its after says new
banco bolsa potencial ibex euros millones grupo empresa mercado
""".split())
MIN_PALABRAS_COMUNES = 2
MIN_PARECIDO = 0.25
MAX_ANALOGOS = 3
DIAS_RECIENTES = 7


def palabras(titular: str) -> set[str]:
    t = unicodedata.normalize("NFKD", titular.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) >= 4 and w not in VACIAS}


@dataclass(frozen=True)
class Analogo:
    noticia: Noticia
    parecido: float
    comunes: tuple[str, ...]
    cambios: dict[int, float | None]  # sesiones -> rendimiento anormal


def _cambios(serie: pd.Series, indice: pd.Series, fecha: date) -> dict[int, float | None]:
    salida = {}
    for k in impacto.VENTANAS:
        r = impacto.rendimiento(serie, fecha, k)
        ri = impacto.rendimiento(indice, fecha, k)
        salida[k] = (r - ri) if (r is not None and ri is not None) else None
    return salida


def buscar_analogos(actual: Noticia, historico: list[Noticia], precios: dict[str, pd.Series],
                    indice: pd.Series, separacion_dias: int = 30) -> list[Analogo]:
    """Noticias de la misma empresa, anteriores en más de N días, con vocabulario parecido."""
    base = palabras(actual.titular)
    if len(base) < MIN_PALABRAS_COMUNES:
        return []
    serie = precios.get(actual.ticker)
    if serie is None:
        return []
    candidatos = []
    for n in historico:
        if n.ticker != actual.ticker or n.tipo in impacto.EXCLUIDOS:
            continue
        if (actual.fecha - n.fecha).days < separacion_dias:
            continue
        comunes = base & palabras(n.titular)
        if len(comunes) < MIN_PALABRAS_COMUNES:
            continue
        parecido = len(comunes) / len(base | palabras(n.titular))
        if parecido < MIN_PARECIDO:
            continue
        candidatos.append((parecido, n, tuple(sorted(comunes))))
    candidatos.sort(key=lambda c: (-c[0], -c[1].fecha.toordinal()))
    return [Analogo(n, p, c, _cambios(serie, indice, n.fecha)) for p, n, c in candidatos[:MAX_ANALOGOS]]


def media_cambios(analogos: list[Analogo]) -> dict[int, tuple[int, float | None]]:
    """Por ventana: cuántos casos con dato y la mediana del rendimiento anormal."""
    salida = {}
    for k in impacto.VENTANAS:
        v = [a.cambios[k] for a in analogos if a.cambios[k] is not None]
        salida[k] = (len(v), float(pd.Series(v).median()) if v else None)
    return salida


def _frase_analogo(a: Analogo) -> str:
    partes = []
    for k in impacto.VENTANAS:
        v = a.cambios[k]
        if v is None:
            continue
        verbo = "subió" if v > 0 else "bajó"
        partes.append(f"{k} {'sesión' if k == 1 else 'sesiones'}: {verbo} un {explicar.pct(abs(v) * 100)} %")
    return "; ".join(partes) if partes else "sin datos de precio suficientes"


def bloque_resumen(ticker: str, noticias_empresa: list[Noticia], historico: list[Noticia],
                   precios: dict[str, pd.Series], indice: pd.Series, hasta: date) -> str:
    recientes = [n for n in noticias_empresa if 0 <= (hasta - n.fecha).days <= DIAS_RECIENTES
                 and n.tipo not in impacto.EXCLUIDOS]
    if not recientes:
        return "<p>No hay noticias nuevas de esta empresa en los últimos siete días.</p>"
    partes = [f"<p><strong>{len(recientes)}</strong> noticia(s) en los últimos siete días.</p>"]
    vistos = set()
    for n in sorted(recientes, key=lambda x: x.fecha, reverse=True):
        if (n.fecha, n.titular) in vistos:
            continue
        vistos.add((n.fecha, n.titular))
        partes.append(f"<div class='card'><p><strong>{_html.escape(n.titular)}</strong><br>"
                      f"<small>{n.fecha.day}/{n.fecha.month}/{n.fecha.year} · {_html.escape(n.fuente)}</small></p>")
        A = buscar_analogos(n, historico, precios, indice)
        if not A:
            partes.append("<p>No hay noticias anteriores con palabras parecidas, así que no hay nada que comparar.</p></div>")
            continue
        partes.append(f"<p>Noticias parecidas anteriores ({len(A)}), y lo que hizo la acción después frente al Ibex:</p><ul>")
        for a in A:
            partes.append(f"<li>{a.noticia.fecha.day}/{a.noticia.fecha.month}/{a.noticia.fecha.year}: "
                          f"<em>{_html.escape(a.noticia.titular)}</em><br>{_frase_analogo(a)}</li>")
        partes.append("</ul>")
        med = media_cambios(A)
        resumen = [f"{k} {'sesión' if k == 1 else 'sesiones'}: {'subió' if med[k][1] > 0 else 'bajó'} "
                   f"de mediana un {explicar.pct(abs(med[k][1]) * 100)} %"
                   for k in impacto.VENTANAS if med[k][1] is not None]
        if resumen:
            pocos = "" if max(med[k][0] for k in impacto.VENTANAS) >= 3 else " <span class='pocos'>Pocos casos: no se puede sacar conclusión.</span>"
            partes.append(f"<p>Mediana de esas noticias ({'; '.join(resumen)}).{pocos}</p>")
        partes.append("</div>")
    return "".join(partes)


def generar_resumen_html(catalogo, noticias_todas: list[Noticia], precios: dict[str, pd.Series],
                         indice: pd.Series, hasta: date) -> str:
    import pantalla
    bloques = []
    for i, (_, f) in enumerate(catalogo.iterrows()):
        t = f["ticker"]
        contenido = bloque_resumen(t, [n for n in noticias_todas if n.ticker == t], noticias_todas,
                                   precios, indice, hasta)
        abierto = " open" if i == 0 else ""
        bloques.append(f"<details{abierto}><summary><h2>{pantalla._e(f['nombre'])}</h2></summary>"
                       f"<div class='bloque'>{contenido}</div></details>")
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Resumen: qué pasa y qué pasó antes</title><style>{pantalla.CSS}</style></head>
<body><main>
<h1>Resumen: qué pasa y qué pasó antes</h1>
<p class='intro'>Datos hasta el {pantalla._e(hasta.isoformat())}. Para cada noticia reciente se buscan noticias parecidas del pasado y lo que hizo la acción después, frente al Ibex 35.</p>
<section class='como-leer'><h2>Cómo leer esto</h2><ol>
<li><strong>Es información, no un consejo.</strong> No dice si conviene comprar o vender, ni qué pasará.</li>
<li><strong>Noticias parecidas</strong> se buscan por palabras del titular. Puede haber coincidencias que no tengan nada que ver: lee los titulares.</li>
<li><strong>Lo que pasó después</strong> es lo que ocurrió en esas fechas. No prueba que la noticia lo causara.</li>
<li><strong>Pocos casos</strong> significa que hay muy pocos datos para concluir algo.</li>
</ol></section>
{''.join(bloques)}
<footer>Borrador para revisar. No está publicado.</footer>
</main></body></html>
"""
