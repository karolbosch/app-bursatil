"""Indicadores técnicos calculados con fórmulas verificables (sin IA generativa).

Cada función recibe series de pandas y devuelve series o tablas con el mismo índice temporal.
Los primeros valores pueden ser NaN hasta completar la ventana del indicador.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """Índice de fuerza relativa de Wilder (0 a 100)."""
    cambio = s.diff()
    subida = cambio.clip(lower=0)
    bajada = -cambio.clip(upper=0)
    media_subida = subida.ewm(alpha=1 / n, adjust=False).mean()
    media_bajada = bajada.ewm(alpha=1 / n, adjust=False).mean()
    # Sin bajadas, rs es infinito y el RSI vale 100; sin subidas, rs vale 0 y el RSI vale 0.
    rs = media_subida / media_bajada
    return 100 - 100 / (1 + rs)


def macd(s: pd.Series, rapida: int = 12, lenta: int = 26, senal: int = 9) -> pd.DataFrame:
    linea = ema(s, rapida) - ema(s, lenta)
    linea_senal = ema(linea, senal)
    return pd.DataFrame({"macd": linea, "senal": linea_senal, "histograma": linea - linea_senal})


def atr(maximo: pd.Series, minimo: pd.Series, cierre: pd.Series, n: int = 14) -> pd.Series:
    """Rango verdadero medio de Wilder."""
    cierre_ant = cierre.shift()
    rango = pd.concat(
        [maximo - minimo, (maximo - cierre_ant).abs(), (minimo - cierre_ant).abs()], axis=1
    ).max(axis=1)
    return rango.ewm(alpha=1 / n, adjust=False).mean()


def adx(maximo: pd.Series, minimo: pd.Series, cierre: pd.Series, n: int = 14) -> pd.Series:
    """Índice direccional medio de Wilder (fuerza de la tendencia, no su dirección)."""
    sube = maximo.diff()
    baja = -minimo.diff()
    mas = pd.Series(np.where((sube > baja) & (sube > 0), sube, 0.0), index=cierre.index)
    menos = pd.Series(np.where((baja > sube) & (baja > 0), baja, 0.0), index=cierre.index)
    tr = atr(maximo, minimo, cierre, n)
    di_mas = 100 * mas.ewm(alpha=1 / n, adjust=False).mean() / tr
    di_menos = 100 * menos.ewm(alpha=1 / n, adjust=False).mean() / tr
    dx = 100 * (di_mas - di_menos).abs() / (di_mas + di_menos).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean()


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    media = sma(s, n)
    desviacion = s.rolling(n).std()
    return pd.DataFrame({"media": media, "superior": media + k * desviacion, "inferior": media - k * desviacion})


def estocastico(maximo: pd.Series, minimo: pd.Series, cierre: pd.Series, n: int = 14, d: int = 3) -> pd.DataFrame:
    minimo_n = minimo.rolling(n).min()
    maximo_n = maximo.rolling(n).max()
    k = 100 * (cierre - minimo_n) / (maximo_n - minimo_n).replace(0, np.nan)
    return pd.DataFrame({"%K": k, "%D": k.rolling(d).mean()})


def obv(cierre: pd.Series, volumen: pd.Series) -> pd.Series:
    """Volumen en balance: suma el volumen con signo según suba o baje el cierre."""
    direccion = np.sign(cierre.diff()).fillna(0)
    return (direccion * volumen).cumsum()


def roc(s: pd.Series, n: int = 12) -> pd.Series:
    """Cambio porcentual frente a n sesiones antes."""
    return 100 * (s / s.shift(n) - 1)


def vwap_acumulado(maximo: pd.Series, minimo: pd.Series, cierre: pd.Series, volumen: pd.Series) -> pd.Series:
    """VWAP acumulado desde el inicio de la serie. Con datos diarios es orientativo: el VWAP real es intradía."""
    precio_tipico = (maximo + minimo + cierre) / 3
    return (precio_tipico * volumen).cumsum() / volumen.cumsum()


def rendimientos(s: pd.Series) -> pd.Series:
    return s.pct_change().dropna()


def volatilidad_anual(s: pd.Series, dias: int = 252) -> float:
    return float(rendimientos(s).std() * np.sqrt(dias))
