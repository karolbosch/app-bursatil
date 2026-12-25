"""Simulador de operaciones que tú decides. La app solo registra y calcula el resultado.

Archivo: datos/operaciones_simuladas.csv con columnas fecha,ticker,tipo,importe
  - tipo: compra | venta
  - importe: euros a invertir (compra) o a vender (venta). Vacío en venta = vender todo ese valor.
Precio: cierre del día indicado (o el siguiente día con cierre). Comisión 0,1 % y deslizamiento 0,05 % en contra.
Esto calcula lo que habrías ganado o perdido; no es una recomendación ni una predicción.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

CAPITAL = 6000.0
COMISION = 0.001
DESLIZAMIENTO = 0.0005
COLUMNAS = ["fecha", "ticker", "tipo", "importe"]


@dataclass
class Resultado:
    efectivo: float
    posiciones: dict[str, float] = field(default_factory=dict)  # ticker -> acciones
    registro: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def cargar_operaciones(ruta: Path) -> pd.DataFrame:
    if not ruta.exists():
        return pd.DataFrame(columns=COLUMNAS)
    df = pd.read_csv(ruta, dtype=str).fillna("")
    faltan = set(COLUMNAS) - set(df.columns)
    if faltan:
        raise ValueError(f"Faltan columnas en {ruta}: {sorted(faltan)}")
    df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
    df["tipo"] = df["tipo"].str.strip().str.lower()
    return df.sort_values("fecha").reset_index(drop=True)


def _cierre(serie: pd.Series, fecha: date) -> tuple[float, date] | None:
    s = serie[serie.index.date >= fecha]
    if s.empty:
        return None
    return float(s.iloc[0]), s.index[0].date()


def ejecutar(operaciones: pd.DataFrame, precios: dict[str, pd.Series], hasta: date) -> Resultado:
    r = Resultado(efectivo=CAPITAL)
    for _, op in operaciones.iterrows():
        f, t, tipo = op["fecha"], op["ticker"], op["tipo"]
        if f > hasta:
            r.avisos.append(f"Operación de {t} el {f} es posterior a la fecha de datos: no se cuenta.")
            continue
        serie = precios.get(t)
        cierre = _cierre(serie, f) if serie is not None else None
        if cierre is None:
            r.avisos.append(f"Sin precio para {t} desde el {f}: operación no ejecutada.")
            continue
        precio_cierre, fecha_precio = cierre
        if tipo == "compra":
            importe = float(op["importe"] or 0)
            importe = min(importe, r.efectivo)
            if importe <= 0:
                r.avisos.append(f"Compra de {t} el {f} sin efectivo disponible.")
                continue
            precio = precio_cierre * (1 + DESLIZAMIENTO)
            comision = importe * COMISION
            acciones = (importe - comision) / precio
            r.efectivo -= importe
            r.posiciones[t] = r.posiciones.get(t, 0.0) + acciones
            r.registro.append({"fecha": fecha_precio, "ticker": t, "tipo": "compra",
                               "importe": importe, "precio": precio, "comision": comision})
        elif tipo == "venta":
            tenencia = r.posiciones.get(t, 0.0)
            if tenencia <= 0:
                r.avisos.append(f"Venta de {t} el {f} sin posición.")
                continue
            precio = precio_cierre * (1 - DESLIZAMIENTO)
            importe_op = float(op["importe"]) if op["importe"] else tenencia * precio
            acciones = min(tenencia, importe_op / precio)
            bruto = acciones * precio
            comision = bruto * COMISION
            r.efectivo += bruto - comision
            r.posiciones[t] = tenencia - acciones
            if r.posiciones[t] < 1e-9:
                del r.posiciones[t]
            r.registro.append({"fecha": fecha_precio, "ticker": t, "tipo": "venta",
                               "importe": bruto, "precio": precio, "comision": comision})
        else:
            r.avisos.append(f"Tipo desconocido '{tipo}' en la operación de {t} el {f}.")
    return r


def valor(r: Resultado, precios: dict[str, pd.Series], hasta: date) -> float:
    total = r.efectivo
    for t, acc in r.posiciones.items():
        ultimo = precios[t][precios[t].index.date <= hasta].dropna()
        if not ultimo.empty:
            total += acc * float(ultimo.iloc[-1])
    return total


def comparacion_indice(r: Resultado, indice: pd.Series, hasta: date) -> float | None:
    """Lo que habría valido 6.000 € en el Ibex 35 desde la primera operación."""
    if not r.registro:
        return None
    inicio = min(x["fecha"] for x in r.registro)
    i0 = indice[indice.index.date >= inicio].dropna()
    i1 = indice[indice.index.date <= hasta].dropna()
    if i0.empty or i1.empty:
        return None
    return CAPITAL * float(i1.iloc[-1]) / float(i0.iloc[0])
