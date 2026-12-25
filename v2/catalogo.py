"""Catálogo de instrumentos: valida, detecta duplicados y completa datos cuando la fuente lo permite.

Regla: si un dato no está verificado, se deja vacío. Nunca se rellena con una estimación.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

COLUMNAS = [
    "nombre", "ticker", "isin", "mercado", "pais", "sector", "divisa", "capitalizacion",
    "tipo", "horario", "liquidez", "disponible_residentes_es", "kid_prips", "fuente",
]
TIPOS = {"accion", "etf", "fondo", "otro"}
REGEX_DIVISA = re.compile(r"^[A-Z]{3}$")
REGEX_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def validar(catalogo: pd.DataFrame) -> list[str]:
    """Devuelve la lista de problemas encontrados. Lista vacía = catálogo correcto."""
    problemas: list[str] = []
    faltan = [c for c in COLUMNAS if c not in catalogo.columns]
    if faltan:
        return [f"Faltan columnas: {faltan}"]

    for i, f in catalogo.iterrows():
        fila = f"fila {i + 2}"  # +2: cabecera y base 1
        if not str(f["ticker"]).strip():
            problemas.append(f"{fila}: ticker vacío")
        if f["tipo"] and f["tipo"] not in TIPOS:
            problemas.append(f"{fila}: tipo '{f['tipo']}' no válido")
        if f["divisa"] and not REGEX_DIVISA.match(str(f["divisa"])):
            problemas.append(f"{fila}: divisa '{f['divisa']}' no tiene formato ISO de 3 letras")
        if f["isin"] and not REGEX_ISIN.match(str(f["isin"])):
            problemas.append(f"{fila}: ISIN '{f['isin']}' no tiene formato válido")

    tickers = catalogo["ticker"].astype(str).str.strip()
    for t in tickers[tickers.duplicated()].unique():
        problemas.append(f"ticker duplicado: {t}")
    isins = catalogo["isin"].fillna("").astype(str)
    for isin in isins[(isins != "") & isins.duplicated()].unique():
        problemas.append(f"ISIN duplicado (mismo instrumento con dos tickers): {isin}")
    return problemas


def posibles_duplicados(catalogo: pd.DataFrame) -> pd.DataFrame:
    """Pares de tickers con el mismo nombre normalizado, para revisar a mano (por ejemplo, clases de acción)."""
    norm = catalogo["nombre"].fillna("").str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True).str.strip()
    grupos = catalogo.assign(_n=norm).groupby("_n")["ticker"].apply(list)
    filas = [{"nombre": n, "tickers": ", ".join(t)} for n, t in grupos.items() if n and len(t) > 1]
    return pd.DataFrame(filas, columns=["nombre", "tickers"])


def enriquecer(ticker: str, info: dict | None = None) -> dict:
    """Completa campos desde Yahoo Finance si hay datos. Los que falten quedan vacíos.

    info permite pasar datos ya obtenidos (y probar sin conexión).
    """
    if info is None:
        try:
            import yfinance as yf

            info = yf.Ticker(ticker).info or {}
        except Exception:
            info = {}
    tipo_yahoo = (info.get("quoteType") or "").upper()
    tipo = {"EQUITY": "accion", "ETF": "etf", "MUTUALFUND": "fondo"}.get(tipo_yahoo, "")
    fuente = "yahoo (sin verificar)" if info else ""
    return {
        "nombre": info.get("longName") or info.get("shortName") or "",
        "ticker": ticker,
        "isin": info.get("isin") or "",
        "mercado": info.get("exchange") or "",
        "pais": info.get("country") or "",
        "sector": info.get("sector") or "",
        "divisa": info.get("currency") or "",
        "capitalizacion": info.get("marketCap") or "",
        "tipo": tipo,
        "horario": "",
        "liquidez": "",
        "disponible_residentes_es": "",
        "kid_prips": "",
        "fuente": fuente,
    }


def cargar(ruta: Path) -> pd.DataFrame:
    return pd.read_csv(ruta, dtype=str).fillna("")


def guardar(catalogo: pd.DataFrame, ruta: Path) -> None:
    catalogo[COLUMNAS].to_csv(ruta, index=False)
