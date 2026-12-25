"""Qué noticias coincidieron con grandes movimientos, y qué dice el historial de cada tipo de noticia.

Límites deliberados:
- Un movimiento y una noticia cercana en el tiempo solo son una coincidencia. No se prueba que una causara al otro.
- Solo se miran noticias publicadas antes del movimiento o el mismo día. Una noticia posterior no puede explicarlo.
- No se dice hacia dónde irá el precio. El historial describe el pasado y no predice el futuro.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

import impacto
from noticias import Noticia

UMBRAL_MOVIMIENTO = 0.03  # 3 % en una sesión
DIAS_PREVIOS = 1          # noticias del día del movimiento o de la sesión anterior
DIAS_RECIENTES = 7        # ventana de "noticias actuales"
MINIMO_CASOS = impacto.MINIMO_CASOS

ETIQUETA = {
    "hecho": "hecho",
    "prevision": "previsión",
    "opinion": "opinión",
    "cotizacion": "cotización",
    "sin_clasificar": "sin clasificar",
}


@dataclass(frozen=True)
class Movimiento:
    fecha: date
    rendimiento: float
    rendimiento_indice: float | None
    noticias: tuple[Noticia, ...]


def _sin_zona(s: pd.Series) -> pd.Series:
    if s.index.tz is not None:
        s = s.copy()
        s.index = s.index.tz_localize(None)
    return s.sort_index()


def movimientos_grandes(serie: pd.Series, indice: pd.Series, noticias: list[Noticia],
                        umbral: float = UMBRAL_MOVIMIENTO) -> list[Movimiento]:
    """Sesiones con variación de al menos `umbral`, con las noticias previas o del mismo día."""
    s = _sin_zona(serie)
    ind = _sin_zona(indice)
    r = s.pct_change().dropna()
    grandes = r[r.abs() >= umbral]
    salida = []
    for ts, rend in grandes.items():
        d = ts.date()
        # Fecha de la sesión anterior: la noticia debe ser de esa sesión o de esta
        previas = s.index[s.index < ts]
        inicio = previas[-1].date() if len(previas) else d
        asociadas = tuple(sorted(
            (n for n in noticias if inicio <= n.fecha <= d and n.tipo != "cotizacion"),
            key=lambda n: n.fecha, reverse=True,
        ))
        rind = None
        if ts in ind.index:
            pos = ind.index.get_loc(ts)
            if pos > 0:
                rind = float(ind.iloc[pos] / ind.iloc[pos - 1] - 1)
        salida.append(Movimiento(d, float(rend), rind, asociadas))
    return sorted(salida, key=lambda m: m.fecha, reverse=True)


def historial_por_tipo(df_impactos: pd.DataFrame, ticker: str) -> dict[str, dict]:
    """Para cada tipo de noticia de este valor: casos y mediana del movimiento a 1 sesión frente al índice."""
    sub = df_impactos[df_impactos["ticker"] == ticker] if not df_impactos.empty else df_impactos
    salida: dict[str, dict] = {}
    for tipo, g in sub.groupby("tipo") if not sub.empty else []:
        v = pd.to_numeric(g["anormal_1"], errors="coerce").dropna()
        if v.empty:
            continue
        salida[tipo] = {"casos": len(v), "mediana": float(v.median()), "aviso": len(v) < MINIMO_CASOS}
    return salida


def recientes(noticias: list[Noticia], ticker: str, hasta: date, dias: int = DIAS_RECIENTES) -> list[Noticia]:
    desde = pd.Timestamp(hasta) - pd.Timedelta(days=dias)
    return sorted(
        (n for n in noticias if n.ticker == ticker and pd.Timestamp(n.fecha) >= desde and n.tipo != "cotizacion"),
        key=lambda n: n.fecha, reverse=True,
    )


def frase_movimiento(m: Movimiento) -> str:
    sentido = "subida" if m.rendimiento > 0 else "bajada"
    txt = f"{sentido} de {m.rendimiento:+.2%} el {m.fecha.isoformat()}"
    if m.rendimiento_indice is not None:
        txt += f" (el índice {m.rendimiento_indice:+.2%})"
    if not m.noticias:
        return txt + ". No hay noticias guardadas de ese día ni de la sesión anterior."
    return txt + ". Noticias de esos días:"


def frase_historial(tipo: str, h: dict) -> str:
    base = f"{ETIQUETA.get(tipo, tipo)}: {h['casos']} casos, mediana {h['mediana']:+.2%} frente al índice a 1 sesión"
    if h["aviso"]:
        base += f" (pocos casos, menos de {MINIMO_CASOS})"
    return base + ". Es el pasado; no predice el movimiento siguiente."
