"""Conclusión en lenguaje sencillo para una empresa, a partir de sus datos de la última semana.

Describe lo que pasó y qué noticias aparecen esos días. No dice si conviene comprar o vender,
ni atribuye una causa: las noticias y el movimiento pueden coincidir sin que una cause el otro.
"""
from __future__ import annotations

import html
from datetime import date

import pandas as pd

import noticias as nt

UMBRAL_DIA = 0.02  # 2 % en una sesión
TIPOS_UTILES = ("hecho", "prevision", "opinion")
ETIQUETA = {"hecho": "hecho", "prevision": "previsión", "opinion": "opinión"}


def _pct(x: float) -> str:
    return f"{abs(x) * 100:.1f}".replace(".", ",") + " %"


def _rend(serie: pd.Series, hasta: date, dias: int) -> float | None:
    s = serie[serie.index.date <= hasta].dropna()
    if len(s) <= dias:
        return None
    return float(s.iloc[-1] / s.iloc[-1 - dias] - 1)


def _verbo(x: float) -> str:
    return "sube" if x > 0 else "baja"


def conclusion(nombre: str, ticker: str, noticias_empresa: list[nt.Noticia], serie: pd.Series,
               indice: pd.Series, hasta: date, nombre_indice: str = "Ibex 35") -> str:
    semana = _rend(serie, hasta, 5)
    semana_i = _rend(indice, hasta, 5)
    if semana is None:
        return "<p>No hay datos de precio suficientes para una conclusión.</p>"
    partes = [f"<p><strong>Conclusión de la semana:</strong> {html.escape(nombre)} {_verbo(semana)} un "
              f"{_pct(semana)} en la última semana"
              + (f", mientras el {html.escape(nombre_indice)} {_verbo(semana_i)} un {_pct(semana_i)}." if semana_i is not None else ".")
              + "</p>"]

    s = serie[serie.index.date <= hasta].dropna()
    cambios = s.pct_change().dropna()
    cambios = cambios[cambios.index.date >= date.fromordinal(hasta.toordinal() - 7)]
    grandes = cambios[cambios.abs() >= UMBRAL_DIA]
    if grandes.empty:
        partes.append("<p>No hubo ninguna sesión con una variación de 2 % o más. El cambio fue gradual.</p>")
    for ts, v in grandes.sort_values(key=lambda x: x.abs(), ascending=False).head(3).items():
        d = ts.date()
        cerca = [n for n in noticias_empresa if n.fecha in (d, date.fromordinal(d.toordinal() - 1))
                 and n.tipo in TIPOS_UTILES]
        frase = (f"<p>El {d.day}/{d.month} {_verbo(v)} un {_pct(v)}. ")
        hechos = [n for n in cerca if n.tipo == "hecho"]
        if hechos:
            frase += (f"Posible explicación, según el titular: «{html.escape(hechos[0].titular)}» (hecho). "
                      "Es una hipótesis: el titular no demuestra que sea la causa.")
        elif cerca:
            frase += ("No hay ningún hecho ese día, solo opiniones o previsiones: «"
                      + html.escape(cerca[0].titular) + "» (" + ETIQUETA[cerca[0].tipo] + "). "
                      "Ninguna explica el movimiento con datos nuevos.")
        else:
            frase += "No aparece ninguna noticia de tipo hecho, previsión u opinión; los datos no explican ese movimiento."
        partes.append(frase + "</p>")
    partes.append("<p><small>Las noticias y los movimientos coinciden en el tiempo. Los datos no demuestran que una causara el otro.</small></p>")
    return "".join(partes)
