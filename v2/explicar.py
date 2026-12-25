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


def pct(x: float) -> str:
    """Porcentaje en español: 3,07 %. El signo lo pone la frase, no el número."""
    return f"{abs(x) * 100:.2f}".replace(".", ",") + " %"


def _fecha_larga(d: date) -> str:
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{d.day} de {meses[d.month - 1]}"


def frase_movimiento(m: Movimiento) -> str:
    verbo = "subió" if m.rendimiento > 0 else "bajó"
    txt = f"El {_fecha_larga(m.fecha)} la acción {verbo} un {pct(m.rendimiento)}."
    if m.rendimiento_indice is not None:
        verbo_i = "subió" if m.rendimiento_indice > 0 else "bajó"
        txt += f" Ese día el mercado general {verbo_i} un {pct(m.rendimiento_indice)}."
    if not m.noticias:
        return txt + " No tengo noticias guardadas de esos días."
    return txt + " Estas noticias son de esos días:"


def frase_historial(tipo: str, h: dict) -> str:
    verbo = "subió" if h["mediana"] > 0 else "bajó"
    base = (f"Noticias de tipo «{ETIQUETA.get(tipo, tipo)}»: {h['casos']} veces. "
            f"Al día siguiente, la acción {verbo} de media un {pct(h['mediana'])} "
            f"frente al mercado general.")
    if h["aviso"]:
        base += f" Pocos casos: no saques conclusiones (hacen falta {MINIMO_CASOS})."
    return base
