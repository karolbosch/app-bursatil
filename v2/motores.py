"""Motores de corto, medio y largo plazo: puntuaciones de 0 a 100 y señal con motivos.

Todo es determinista: mismos datos, mismo resultado. Ninguna parte usa IA generativa.
Cada componente se convierte en 0-100 con una función lineal entre dos umbrales
(definidos en UMBRALES). Un componente sin datos no cuenta, y eso se refleja en la cobertura.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import tecnico
import riesgo

SEÑALES = ["COMPRAR", "MANTENER", "ESPERAR", "REDUCIR", "DATOS INSUFICIENTES"]
COBERTURA_MINIMA = 0.5   # fracción de componentes que deben tener datos
CALIDAD_MINIMA = 60      # puntuación mínima de calidad de datos

# Umbrales: valor que da 0 y valor que da 100 (pueden estar invertidos si menos es mejor)
UMBRALES = {
    "rsi": (25, 75),                 # impulso
    "macd_atr": (-0.5, 0.5),         # histograma MACD relativo al ATR
    "precio_sma20_pct": (-5, 5),
    "roc10_pct": (-10, 10),
    "precio_sma50_pct": (-10, 10),
    "sma50_sma200_pct": (-10, 10),
    "roc63_pct": (-20, 20),
    "fuerza_relativa_pct": (-15, 15),
    "pe": (40, 10),                  # menos es mejor
    "roe": (0.0, 0.25),
    "deuda_ebitda": (4.0, 0.5),      # menos es mejor
    "margen_neto": (0.0, 0.20),
    "fcf_yield": (0.0, 0.08),
    "volatilidad": (0.45, 0.15),     # menos es mejor
    "max_drawdown": (-0.60, -0.10),
    "liquidez_eur": (1e5, 1e7),
}


def lineal(x: float, bajo: float, alto: float) -> float:
    """0 en `bajo`, 100 en `alto`, recortado entre 0 y 100. Funciona también con alto < bajo."""
    if x is None or not np.isfinite(x):
        return np.nan
    return float(np.clip((x - bajo) / (alto - bajo) * 100, 0, 100))


@dataclass
class Resultado:
    horizonte: str
    señal: str
    puntuacion: float | None
    cobertura: float
    calidad: float
    componentes: dict[str, float] = field(default_factory=dict)
    motivos: list[str] = field(default_factory=list)
    invalidacion: float | None = None


def _calidad(precios: pd.DataFrame, hoy: pd.Timestamp) -> float:
    """100 si los datos llegan hasta hace pocos días y no tienen huecos; baja si no."""
    ultimo = precios.index[-1]
    retraso = (hoy - ultimo).days
    huecos = precios["cierre"].isna().mean()
    puntos = 100.0
    if retraso > 4:
        puntos -= min(60, (retraso - 4) * 5)
    puntos -= min(40, huecos * 400)
    return float(max(0.0, puntos))


def _señal(puntuacion: float | None, cobertura: float, calidad: float) -> str:
    if puntuacion is None or cobertura < COBERTURA_MINIMA or calidad < CALIDAD_MINIMA:
        return "DATOS INSUFICIENTES"
    if puntuacion >= 70:
        return "COMPRAR"
    if puntuacion >= 50:
        return "MANTENER"
    if puntuacion >= 30:
        return "ESPERAR"
    return "REDUCIR"


def _media(valores: dict[str, float]) -> tuple[float | None, float]:
    validos = {k: v for k, v in valores.items() if np.isfinite(v)}
    cobertura = len(validos) / len(valores) if valores else 0.0
    if not validos:
        return None, cobertura
    return float(np.mean(list(validos.values()))), cobertura


def corto_plazo(precios: pd.DataFrame, hoy: pd.Timestamp | None = None) -> Resultado:
    """precios: columnas cierre, maximo, minimo, volumen (diarias, ordenadas por fecha)."""
    hoy = hoy or precios.index[-1]
    c, h, l, v = precios["cierre"], precios["maximo"], precios["minimo"], precios["volumen"]
    atr = tecnico.atr(h, l, c, 14).iloc[-1]
    macd = tecnico.macd(c).iloc[-1]
    sma20 = tecnico.sma(c, 20).iloc[-1]
    comp = {
        "impulso_rsi": lineal(tecnico.rsi(c, 14).iloc[-1], *UMBRALES["rsi"]),
        "macd": lineal(macd["histograma"] / atr if atr else np.nan, *UMBRALES["macd_atr"]),
        "precio_vs_sma20": lineal((c.iloc[-1] / sma20 - 1) * 100 if sma20 else np.nan, *UMBRALES["precio_sma20_pct"]),
        "roc10": lineal(tecnico.roc(c, 10).iloc[-1], *UMBRALES["roc10_pct"]),
    }
    punt, cob = _media(comp)
    calidad = _calidad(precios, hoy)
    # Liquidez: volumen medio en euros de las últimas 20 sesiones
    liquidez = (c * v).rolling(20).mean().iloc[-1]
    if np.isfinite(liquidez) and liquidez < UMBRALES["liquidez_eur"][0]:
        return Resultado(
            horizonte="corto", señal="DATOS INSUFICIENTES", puntuacion=None, cobertura=cob,
            calidad=calidad, componentes=comp, motivos=["Liquidez insuficiente para operar a corto plazo"],
        )
    motivos = []
    if sma20 and np.isfinite(sma20):
        motivos.append(f"RSI {tecnico.rsi(c, 14).iloc[-1]:.0f}")
        motivos.append(f"MACD histograma {macd['histograma']:.3f}")
        motivos.append(f"Precio frente a media de 20 sesiones: {(c.iloc[-1] / sma20 - 1) * 100:+.1f} %")
    return Resultado(
        horizonte="corto", señal=_señal(punt, cob, calidad), puntuacion=punt, cobertura=cob,
        calidad=calidad, componentes=comp, motivos=motivos,
        invalidacion=float(c.iloc[-1] - 2 * atr) if np.isfinite(atr) else None,
    )


def medio_plazo(precios: pd.DataFrame, indice: pd.Series, hoy: pd.Timestamp | None = None) -> Resultado:
    """Tendencia y fuerza frente a un índice de referencia (serie de cierres alineada)."""
    hoy = hoy or precios.index[-1]
    c = precios["cierre"]
    sma50 = tecnico.sma(c, 50).iloc[-1]
    sma200 = tecnico.sma(c, 200).iloc[-1]
    relativa = (c / indice.reindex(c.index).ffill()).dropna()
    comp = {
        "precio_vs_sma50": lineal((c.iloc[-1] / sma50 - 1) * 100 if sma50 else np.nan, *UMBRALES["precio_sma50_pct"]),
        "sma50_vs_sma200": lineal((sma50 / sma200 - 1) * 100 if sma200 else np.nan, *UMBRALES["sma50_sma200_pct"]),
        "roc63": lineal(tecnico.roc(c, 63).iloc[-1], *UMBRALES["roc63_pct"]),
        "fuerza_relativa": lineal(tecnico.roc(relativa, 126).iloc[-1] if len(relativa) > 126 else np.nan, *UMBRALES["fuerza_relativa_pct"]),
    }
    punt, cob = _media(comp)
    return Resultado(
        horizonte="medio", señal=_señal(punt, cob, _calidad(precios, hoy)), puntuacion=punt,
        cobertura=cob, calidad=_calidad(precios, hoy), componentes=comp,
        motivos=[f"Media de 50 sesiones: {'por encima' if sma50 and c.iloc[-1] > sma50 else 'por debajo'}"] if sma50 else [],
        invalidacion=float(sma50) if sma50 else None,
    )


def largo_plazo(precios: pd.DataFrame, fundamentales: dict | None = None, hoy: pd.Timestamp | None = None) -> Resultado:
    """Calidad, valoración y riesgo. Sin fundamentales (fundamentales=None), la señal es DATOS INSUFICIENTES."""
    hoy = hoy or precios.index[-1]
    c = precios["cierre"]
    f = fundamentales or {}
    rend = c.pct_change().dropna()
    comp = {
        "valoracion_pe": lineal(f.get("pe", np.nan), *UMBRALES["pe"]),
        "calidad_roe": lineal(f.get("roe", np.nan), *UMBRALES["roe"]),
        "endeudamiento": lineal(f.get("deuda_ebitda", np.nan), *UMBRALES["deuda_ebitda"]),
        "margen": lineal(f.get("margen_neto", np.nan), *UMBRALES["margen_neto"]),
        "flujo_caja": lineal(f.get("fcf_yield", np.nan), *UMBRALES["fcf_yield"]),
        "volatilidad": lineal(riesgo.DIAS_ANIO ** 0.5 * rend.tail(252).std() if len(rend) >= 60 else np.nan, *UMBRALES["volatilidad"]),
        "caida_maxima": lineal(riesgo.max_drawdown(c.tail(756)) if len(c) >= 60 else np.nan, *UMBRALES["max_drawdown"]),
    }
    punt, cob = _media(comp)
    calidad = _calidad(precios, hoy)
    motivos = [] if fundamentales else ["No hay datos fundamentales: el motor de largo plazo no puede dar señal."]
    return Resultado(
        horizonte="largo", señal=_señal(punt, cob, calidad), puntuacion=punt, cobertura=cob,
        calidad=calidad, componentes=comp, motivos=motivos,
    )
