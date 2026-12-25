"""Medidas de riesgo sobre rendimientos diarios (fracciones, no porcentajes).

Las pérdidas se devuelven en positivo cuando se expresan como riesgo (VaR, Expected Shortfall),
y en negativo cuando son caídas (drawdown).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DIAS_ANIO = 252


def max_drawdown(precios: pd.Series) -> float:
    """Mayor caída desde un máximo previo. Devuelve un valor negativo, p. ej. -0,35."""
    pico = precios.cummax()
    return float((precios / pico - 1).min())


def var_historico(rend: pd.Series, nivel: float = 0.95) -> float:
    """Pérdida que no se supera en el nivel indicado, según el histórico. Positivo."""
    return float(-np.percentile(rend.dropna(), (1 - nivel) * 100))


def expected_shortfall(rend: pd.Series, nivel: float = 0.95) -> float:
    """Pérdida media en los peores días del nivel indicado. Positivo."""
    r = rend.dropna()
    corte = np.percentile(r, (1 - nivel) * 100)
    return float(-r[r <= corte].mean())


def sharpe(rend: pd.Series, tasa_libre_anual: float = 0.0) -> float:
    exceso = rend.dropna() - tasa_libre_anual / DIAS_ANIO
    return float(exceso.mean() / exceso.std() * np.sqrt(DIAS_ANIO))


def sortino(rend: pd.Series, tasa_libre_anual: float = 0.0) -> float:
    exceso = rend.dropna() - tasa_libre_anual / DIAS_ANIO
    bajadas = exceso[exceso < 0]
    desviacion_bajista = np.sqrt((bajadas ** 2).mean())
    return float(exceso.mean() / desviacion_bajista * np.sqrt(DIAS_ANIO))


def beta(rend: pd.Series, rend_mercado: pd.Series) -> float:
    """Sensibilidad frente al mercado: cuánto se mueve el activo por cada 1 % del mercado."""
    datos = pd.concat([rend, rend_mercado], axis=1, keys=["activo", "mercado"]).dropna()
    varianza = datos["mercado"].var()
    return float(datos["activo"].cov(datos["mercado"]) / varianza)


def correlaciones(rend_por_activo: pd.DataFrame) -> pd.DataFrame:
    return rend_por_activo.corr()


def concentracion(valores: pd.Series) -> pd.Series:
    """Peso de cada posición sobre el total de la cartera."""
    return valores / valores.sum()
