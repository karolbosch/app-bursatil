"""Impacto de las noticias en el precio, frente al índice de referencia.

Regla sin anticipación: la base es el cierre de la última sesión en o antes del día de la noticia.
El rendimiento k sesiones después es cierre[base + k] / cierre[base] - 1.
Si la noticia sale después del cierre, parte de su efecto cae en la sesión siguiente, que sí cuenta.
El rendimiento anormal resta el del índice en la misma ventana.

Esto mide asociación, no causa: otras noticias o el mercado pueden explicar el movimiento.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from noticias import Noticia

VENTANAS = (1, 3, 5)
MINIMO_CASOS = 30
DIAS_MAX_DESFASE = 4  # si el dato más cercano está más lejos, no vale


def _sin_zona(serie: pd.Series) -> pd.Series:
    if serie.index.tz is not None:
        serie = serie.copy()
        serie.index = serie.index.tz_localize(None)
    return serie.sort_index()


def _base(serie: pd.Series, fecha: date) -> int | None:
    pos = int(serie.index.searchsorted(pd.Timestamp(fecha), side="right")) - 1
    if pos < 0:
        return None
    if (pd.Timestamp(fecha) - serie.index[pos]).days > DIAS_MAX_DESFASE:
        return None
    return pos


def rendimiento(serie: pd.Series, fecha: date, sesiones: int) -> float | None:
    serie = _sin_zona(serie)
    b = _base(serie, fecha)
    if b is None or b + sesiones >= len(serie):
        return None
    return float(serie.iloc[b + sesiones] / serie.iloc[b] - 1)


EXCLUIDOS = ("cotizacion",)  # informes diarios de cotización: no son noticias que expliquen un movimiento


def impactos(noticias: list[Noticia], precios: dict[str, pd.Series], indice: pd.Series) -> pd.DataFrame:
    filas = []
    for n in noticias:
        if n.tipo in EXCLUIDOS:
            continue
        serie = precios.get(n.ticker)
        if serie is None:
            continue
        fila = {"ticker": n.ticker, "fecha": n.fecha, "tipo": n.tipo}
        for k in VENTANAS:
            r = rendimiento(serie, n.fecha, k)
            ri = rendimiento(indice, n.fecha, k)
            fila[f"anormal_{k}"] = (r - ri) if (r is not None and ri is not None) else np.nan
        filas.append(fila)
    columnas = ["ticker", "fecha", "tipo"] + [f"anormal_{k}" for k in VENTANAS]
    return pd.DataFrame(filas, columns=columnas)


def resumen(df: pd.DataFrame, por: str = "tipo") -> pd.DataFrame:
    """Para cada grupo y ventana: casos, media, mediana y % de veces que el valor subió frente al índice."""
    filas = []
    if df.empty:
        return pd.DataFrame(columns=[por, "sesiones", "casos", "media_anormal", "mediana_anormal", "pct_subidas", "aviso"])
    for grupo, sub in df.groupby(por):
        for k in VENTANAS:
            v = pd.to_numeric(sub[f"anormal_{k}"], errors="coerce").dropna()
            if v.empty:
                continue
            filas.append({
                por: grupo,
                "sesiones": k,
                "casos": len(v),
                "media_anormal": v.mean(),
                "mediana_anormal": v.median(),
                "pct_subidas": (v > 0).mean(),
                "aviso": "" if len(v) >= MINIMO_CASOS else f"pocos casos (<{MINIMO_CASOS})",
            })
    return pd.DataFrame(filas)
