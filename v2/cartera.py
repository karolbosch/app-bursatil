"""Registro y cálculo de cartera: posiciones con coste medio, resultados, TWR y XIRR.

Formato del registro (CSV, una fila por movimiento):
    fecha, tipo, activo, participaciones, precio, comision, importe, divisa
Tipos admitidos:
    compra, venta      -> usan participaciones, precio y comision
    dividendo          -> usa importe (ya neto, en la divisa indicada)
    aportacion, retirada -> usan importe (dinero que entra o sale de la cartera)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

COLUMNAS = ["fecha", "tipo", "activo", "participaciones", "precio", "comision", "importe", "divisa"]
TIPOS = {"compra", "venta", "dividendo", "aportacion", "retirada"}


@dataclass
class Posicion:
    activo: str
    participaciones: float = 0.0
    coste_total: float = 0.0
    resultado_realizado: float = 0.0
    dividendos: float = 0.0

    @property
    def coste_medio(self) -> float:
        return self.coste_total / self.participaciones if self.participaciones else 0.0


def validar(movimientos: pd.DataFrame) -> pd.DataFrame:
    faltan = set(COLUMNAS) - set(movimientos.columns)
    if faltan:
        raise ValueError(f"Faltan columnas: {sorted(faltan)}")
    mov = movimientos.copy()
    mov["fecha"] = pd.to_datetime(mov["fecha"])
    desconocidos = set(mov["tipo"]) - TIPOS
    if desconocidos:
        raise ValueError(f"Tipos no válidos: {sorted(desconocidos)}")
    for col in ["participaciones", "precio", "comision", "importe"]:
        mov[col] = pd.to_numeric(mov[col], errors="coerce").fillna(0.0)
    return mov.sort_values("fecha", kind="stable").reset_index(drop=True)


def posiciones(movimientos: pd.DataFrame) -> dict[str, Posicion]:
    """Calcula posiciones con el método de coste medio, en orden cronológico."""
    mov = validar(movimientos)
    pos: dict[str, Posicion] = {}
    for _, m in mov.iterrows():
        if m["tipo"] in ("aportacion", "retirada"):
            continue  # son flujos de la cartera, no de un activo
        p = pos.setdefault(m["activo"], Posicion(m["activo"]))
        if m["tipo"] == "compra":
            p.coste_total += m["participaciones"] * m["precio"] + m["comision"]
            p.participaciones += m["participaciones"]
        elif m["tipo"] == "venta":
            if m["participaciones"] > p.participaciones + 1e-9:
                raise ValueError(f"Venta de {m['participaciones']} de {p.activo} sin participaciones suficientes")
            media = p.coste_medio
            p.resultado_realizado += m["participaciones"] * m["precio"] - m["comision"] - m["participaciones"] * media
            p.coste_total -= m["participaciones"] * media
            p.participaciones -= m["participaciones"]
        elif m["tipo"] == "dividendo":
            p.dividendos += m["importe"]
    return pos


def efectivo(movimientos: pd.DataFrame) -> float:
    """Dinero que queda en caja: aportaciones y dividendos, menos compras, retiradas y comisiones."""
    caja = 0.0
    for _, m in validar(movimientos).iterrows():
        if m["tipo"] == "aportacion":
            caja += m["importe"]
        elif m["tipo"] == "retirada":
            caja -= m["importe"]
        elif m["tipo"] == "dividendo":
            caja += m["importe"]
        elif m["tipo"] == "compra":
            caja -= m["participaciones"] * m["precio"] + m["comision"]
        elif m["tipo"] == "venta":
            caja += m["participaciones"] * m["precio"] - m["comision"]
    return caja


def valor_actual(pos: dict[str, Posicion], precios: dict[str, float]) -> pd.DataFrame:
    """Tabla de posiciones abiertas a precios actuales, con resultado no realizado."""
    filas = []
    for activo, p in pos.items():
        if p.participaciones <= 1e-9:
            continue
        precio = precios.get(activo)
        if precio is None:
            raise ValueError(f"Falta el precio de {activo}")
        valor = p.participaciones * precio
        filas.append({
            "activo": activo,
            "participaciones": p.participaciones,
            "coste_medio": p.coste_medio,
            "precio": precio,
            "valor": valor,
            "resultado_no_realizado": valor - p.coste_total,
        })
    return pd.DataFrame(filas)


def xirr(flujos: list[tuple[date, float]], lo: float = -0.99, hi: float = 10.0) -> float:
    """Tasa anual que iguala a cero el valor actual de los flujos (negativo = dinero invertido).

    Usa bisección, que converge siempre si hay un cambio de signo entre lo y hi.
    """
    d0 = flujos[0][0]

    def vpn(tasa: float) -> float:
        return sum(cf / (1 + tasa) ** ((d - d0).days / 365.0) for d, cf in flujos)

    f_lo, f_hi = vpn(lo), vpn(hi)
    if f_lo * f_hi > 0:
        raise ValueError("No hay cambio de signo: no se puede calcular la TIR")
    for _ in range(200):
        medio = (lo + hi) / 2
        f_medio = vpn(medio)
        if abs(f_medio) < 1e-10:
            break
        if f_lo * f_medio < 0:
            hi, f_hi = medio, f_medio
        else:
            lo, f_lo = medio, f_medio
    return (lo + hi) / 2


def twr(valores: pd.Series, flujos: pd.Series) -> float:
    """Rentabilidad ponderada por el tiempo, sin el efecto de las aportaciones.

    valores: valor de la cartera al cierre de cada día.
    flujos: dinero que entra (+) o sale (-) cada día, al cierre.
    Cada día: rendimiento = (valor de hoy - flujo de hoy) / valor de ayer - 1.
    """
    v = valores.astype(float)
    f = flujos.reindex(v.index).fillna(0.0).astype(float)
    previo = v.shift(1)
    rend = (v - f) / previo - 1
    rend = rend.dropna()
    return float((1 + rend).prod() - 1)
