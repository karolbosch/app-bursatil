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
DIAS_HISTORIAL = 365  # las comparaciones usan solo el último año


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
                   precios: dict[str, pd.Series], indice: pd.Series, hasta: date,
                   nombre_indice: str = "Ibex 35") -> str:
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
        partes.append(f"<p>Noticias parecidas anteriores ({len(A)}), y lo que hizo la acción después frente al {_html.escape(nombre_indice)}:</p><ul>")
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


def historial_relevante(recientes_con_analogos: list[list[Analogo]], nombre_indice: str = "Ibex 35") -> str:
    """Cuántas veces subió o bajó la acción tras noticias parecidas, por ventana. Solo historia."""
    filas = []
    for k in impacto.VENTANAS:
        v = [a.cambios[k] for grupo in recientes_con_analogos for a in grupo if a.cambios[k] is not None]
        if not v:
            continue
        subidas = sum(1 for x in v if x > 0)
        bajadas = len(v) - subidas
        aviso = "" if len(v) >= impacto.MINIMO_CASOS else " <span class='pocos'>Pocos casos: no es fiable.</span>"
        filas.append(f"<li>A {k} {'sesión' if k == 1 else 'sesiones'}: subió en {subidas} y bajó en {bajadas} "
                     f"de {len(v)} casos ({explicar.pct(100 * subidas / len(v))} % de subidas).{aviso}</li>")
    if not filas:
        return "<p>No hay suficientes noticias parecidas en el historial para calcular nada.</p>"
    return ("<p><strong>Lo que pasó en el pasado con noticias parecidas</strong> "
            f"(frente al {_html.escape(nombre_indice)}; no predice lo que pasará):</p><ul>" + "".join(filas) + "</ul>")


def marcas_grafico(noticias_empresa: list[Noticia], serie: pd.Series, anos: int = 2,
                   hasta: date | None = None) -> list[tuple[date, float | None, str]]:
    salida = []
    for n in noticias_empresa:
        if n.tipo in impacto.EXCLUIDOS:
            continue
        if hasta is not None and (hasta - n.fecha).days > anos * 366:
            continue
        r1 = impacto.rendimiento(serie, n.fecha, 1)
        texto = f"{n.fecha.day}/{n.fecha.month}/{n.fecha.year}: {n.titular}"
        salida.append((n.fecha, r1, texto))
    return salida


def bloque_empresa_resumen(f, noticias_todas: list[Noticia], precios: dict[str, pd.Series],
                           indice: pd.Series, hasta: date, nombre_indice: str = "Ibex 35") -> str:
    import grafico
    import pantalla
    t = f["ticker"]
    serie = precios[t]
    propias = [n for n in noticias_todas if n.ticker == t]
    # El historial de comparación se limita al último año
    del_ultimo_ano = [n for n in propias if 0 <= (hasta - n.fecha).days <= DIAS_HISTORIAL]
    grafico_html = grafico.svg_precio(serie, marcas_grafico(propias, serie, 2, hasta), hasta)
    recientes = [n for n in propias if 0 <= (hasta - n.fecha).days <= DIAS_RECIENTES
                 and n.tipo not in impacto.EXCLUIDOS]
    grupos = [buscar_analogos(n, del_ultimo_ano, precios, indice) for n in recientes]
    return ("<h3>Gráfico de dos años</h3>" + grafico_html +
            "<h3>Lo relevante ahora</h3>" + bloque_resumen(t, propias, del_ultimo_ano, precios, indice, hasta, nombre_indice) +
            "<h3>Historial del último año ante noticias parecidas</h3>" + historial_relevante(grupos, nombre_indice))


def linea_resumen(f, noticias_todas: list[Noticia], precios: dict[str, pd.Series],
                   indice: pd.Series, hasta: date) -> str:
    """Una línea por empresa para el resumen de arriba."""
    t = f["ticker"]
    propias = [n for n in noticias_todas if n.ticker == t]
    del_ultimo_ano = [n for n in propias if 0 <= (hasta - n.fecha).days <= DIAS_HISTORIAL]
    recientes = [n for n in propias if 0 <= (hasta - n.fecha).days <= DIAS_RECIENTES
                 and n.tipo not in impacto.EXCLUIDOS]
    grupos = [buscar_analogos(n, del_ultimo_ano, precios, indice) for n in recientes]
    partes = []
    for k in impacto.VENTANAS:
        v = [a.cambios[k] for g in grupos for a in g if a.cambios[k] is not None]
        if v:
            subidas = sum(1 for x in v if x > 0)
            partes.append(f"a {k} {'sesión' if k == 1 else 'sesiones'}: subió en {subidas} de {len(v)} casos")
    hist = "; ".join(partes) if partes else "sin noticias parecidas en el último año"
    return (f"<tr><td><a href='#{t.replace('.', '-')}'>{_html_esc(f['nombre'])}</a></td>"
            f"<td>{len(recientes)}</td><td>{hist}</td></tr>")


def _html_esc(x) -> str:
    import html as _h
    return _h.escape(str(x))


def generar_resumen_html(catalogo, noticias_todas: list[Noticia], precios: dict[str, pd.Series],
                         indice: pd.Series, hasta: date) -> str:
    import pantalla
    filas = "".join(linea_resumen(f, noticias_todas, precios, indice, hasta) for _, f in catalogo.iterrows())
    bloques = []
    for _, f in catalogo.iterrows():
        contenido = bloque_empresa_resumen(f, noticias_todas, precios, indice, hasta)
        bloques.append(f"<details id='{f['ticker'].replace('.', '-')}'><summary><h2>{pantalla._e(f['nombre'])}</h2>"
                       f"</summary><div class='bloque'>{contenido}</div></details>")
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Qué pasa con cada empresa y qué pasó antes</title><style>{pantalla.CSS}</style></head>
<body><main>
<h1>Qué pasa con cada empresa y qué pasó antes</h1>
<p class='intro'>Datos hasta el {pantalla._e(hasta.isoformat())}.</p>
<section class='resumen'><h2>Resumen</h2>
<table><thead><tr><th>Empresa</th><th>Noticias últimos 7 días</th><th>Historial del último año ante noticias parecidas</th></tr></thead>
<tbody>{filas}</tbody></table>
<p><small>Pulsa el nombre de la empresa para ver su gráfico y el detalle. El historial es lo que pasó antes, no una predicción.</small></p>
</section>
<section class='como-leer'><h2>Cómo leer esto</h2><ol>
<li><strong>Es información, no un consejo.</strong> No dice si conviene comprar o vender, ni qué pasará.</li>
<li><strong>Noticias parecidas</strong> se buscan por palabras del titular. Puede haber coincidencias sin relación: lee los titulares.</li>
<li><strong>Lo que pasó después</strong> es historia. Que haya ocurrido antes no prueba que vuelva a ocurrir ni que una noticia lo cause.</li>
<li><strong>Pocos casos</strong> significa que hay muy pocos datos para concluir algo.</li>
</ol></section>
<h2>Detalle por empresa</h2>
{''.join(bloques)}
<footer>Borrador para revisar. No está publicado.</footer>
</main></body></html>
"""
