"""Backtesting sin sesgo de anticipación y simulador de paper trading.

Reglas del motor:
- La decisión se toma con el cierre del día t, usando solo datos hasta t.
- La operación se ejecuta al cierre del día t+1, con deslizamiento y comisión.
- Solo posiciones largas: 100 % invertido o 0 %. Sin apalancamiento ni ventas en corto.
- DATOS INSUFICIENTES no cambia la posición actual: no se compra sin datos fiables.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

import riesgo

DENTRO = {"COMPRAR", "MANTENER"}
FUERA = {"ESPERAR", "REDUCIR"}


@dataclass
class Costes:
    comision: float = 0.001       # 0,1 % por operación
    deslizamiento: float = 0.0005  # 0,05 % en contra en cada operación


@dataclass
class Resultado:
    equidad: pd.Series
    operaciones: list[dict] = field(default_factory=list)
    costes_totales: float = 0.0


Estrategia = Callable[[pd.DataFrame, pd.Series], str]


def señal_a_posicion(señal: str, posicion_actual: int) -> int:
    if señal in DENTRO:
        return 1
    if señal in FUERA:
        return 0
    return posicion_actual  # DATOS INSUFICIENTES: no cambiar


def backtest(precios: pd.DataFrame, indice: pd.Series, estrategia: Estrategia,
             capital: float = 6000.0, costes: Costes | None = None, inicio: int = 260) -> Resultado:
    """Simula la estrategia. `precios` tiene columna 'cierre' y las demás que use la estrategia.

    Orden en cada día t:
      1. Se ejecuta la decisión tomada al cierre de t-1, al cierre de t.
      2. Se decide con los datos hasta t, para ejecutar mañana.
    """
    costes = costes or Costes()
    cierre = precios["cierre"].to_numpy()
    fechas = precios.index
    efectivo = capital
    acciones = 0.0
    posicion = 0
    pendiente: int | None = None
    precio_compra = None
    equidad: list[float] = []
    ops: list[dict] = []
    coste_total = 0.0

    for t in range(len(precios)):
        # 1. Ejecutar la decisión de ayer al cierre de hoy
        if pendiente is not None and t > inicio:
            if pendiente == 1 and posicion == 0:
                precio_ej = cierre[t] * (1 + costes.deslizamiento)
                comision = efectivo * costes.comision
                acciones = (efectivo - comision) / precio_ej
                efectivo = 0.0
                precio_compra = precio_ej
                posicion = 1
                coste_total += comision
                ops.append({"fecha": fechas[t], "tipo": "compra", "precio": precio_ej, "comision": comision})
            elif pendiente == 0 and posicion == 1:
                precio_ej = cierre[t] * (1 - costes.deslizamiento)
                importe = acciones * precio_ej
                comision = importe * costes.comision
                pnl = (precio_ej - precio_compra) * acciones - comision
                efectivo = importe - comision
                acciones = 0.0
                posicion = 0
                coste_total += comision
                ops.append({"fecha": fechas[t], "tipo": "venta", "precio": precio_ej, "comision": comision, "resultado": pnl})
            pendiente = None

        # 2. Decidir con datos hasta hoy (la estrategia no ve el futuro)
        if t >= inicio:
            objetivo = señal_a_posicion(estrategia(precios.iloc[: t + 1], indice.iloc[: t + 1]), posicion)
            pendiente = objetivo if objetivo != posicion else None
            equidad.append(efectivo + acciones * cierre[t])

    serie = pd.Series(equidad, index=fechas[inicio:])
    return Resultado(equidad=serie, operaciones=ops, costes_totales=coste_total)


def buy_and_hold(precios: pd.DataFrame, capital: float = 6000.0, costes: Costes | None = None, inicio: int = 260) -> pd.Series:
    costes = costes or Costes()
    # Misma regla que la estrategia: la orden se ejecuta al cierre del día siguiente a la decisión
    cierre = precios["cierre"].iloc[inicio + 1:]
    precio_ej = cierre.iloc[0] * (1 + costes.deslizamiento)
    comision = capital * costes.comision
    acciones = (capital - comision) / precio_ej
    # Partir del capital (como la estrategia), para que los costes de entrada cuenten en ambos
    base = pd.Series([capital], index=[precios.index[inicio]])
    return pd.concat([base, acciones * cierre])


def metricas(res: Resultado, bh: pd.Series | None = None) -> dict:
    eq = res.equidad
    rend = eq.pct_change().dropna()
    años = len(eq) / 252
    total = eq.iloc[-1] / eq.iloc[0] - 1
    ventas = [o for o in res.operaciones if o["tipo"] == "venta"]
    pnl = np.array([o["resultado"] for o in ventas]) if ventas else np.array([])
    ganancias = pnl[pnl > 0].sum() if len(pnl) else 0.0
    perdidas = -pnl[pnl < 0].sum() if len(pnl) else 0.0
    # Tiempo bajo el agua: días seguidos sin superar el máximo anterior (más largo)
    bajo_agua = (eq < eq.cummax()).astype(int)
    racha, mayor = 0, 0
    for v in bajo_agua:
        racha = racha + 1 if v else 0
        mayor = max(mayor, racha)
    out = {
        "rentabilidad_total": float(total),
        "rentabilidad_anual": float((1 + total) ** (1 / años) - 1) if años > 0 and total > -1 else np.nan,
        "maxima_caida": riesgo.max_drawdown(eq),
        "sharpe": riesgo.sharpe(rend) if len(rend) > 2 else np.nan,
        "operaciones_cerradas": len(ventas),
        "porcentaje_acierto": float((pnl > 0).mean()) if len(pnl) else np.nan,
        "beneficio_medio": float(pnl[pnl > 0].mean()) if (pnl > 0).any() else np.nan,
        "perdida_media": float(pnl[pnl < 0].mean()) if (pnl < 0).any() else np.nan,
        "profit_factor": float(ganancias / perdidas) if perdidas > 0 else np.nan,
        "dias_bajo_agua_max": int(mayor),
        "costes_totales": float(res.costes_totales),
    }
    if bh is not None:
        out["rentabilidad_comprar_y_mantener"] = float(bh.iloc[-1] / bh.iloc[0] - 1)
    return out


def por_años(res: Resultado, bh: pd.Series) -> pd.DataFrame:
    """Rentabilidad de cada año natural, estrategia frente a comprar y mantener (sin ajuste por datos futuros)."""
    eq = res.equidad.groupby(res.equidad.index.year)
    bh_a = bh.groupby(bh.index.year)
    filas = []
    for año in eq.groups:
        e = eq.get_group(año)
        b = bh_a.get_group(año)
        filas.append({
            "año": año,
            "estrategia": e.iloc[-1] / e.iloc[0] - 1,
            "comprar_y_mantener": b.iloc[-1] / b.iloc[0] - 1,
        })
    return pd.DataFrame(filas)


# ---------- paper trading ----------

class PaperCartera:
    """Cartera virtual separada de la real. Se guarda en JSON y avanza un día cada vez."""

    def __init__(self, capital: float = 6000.0, costes: Costes | None = None):
        self.costes = costes or Costes()
        self.efectivo = capital
        self.acciones = 0.0
        self.posicion = 0
        self.precio_compra: float | None = None
        self.ultima_fecha: str | None = None
        self.pendiente: int | None = None
        self.operaciones: list[dict] = []

    def paso(self, fecha: str, cierre_hoy: float, señal_hoy: str) -> None:
        """Ejecuta la decisión del día anterior al cierre de hoy y registra la señal de hoy para mañana."""
        if self.pendiente is not None and self.pendiente != self.posicion:
            self._ejecutar(fecha, cierre_hoy, self.pendiente)
        self.pendiente = None
        objetivo = señal_a_posicion(señal_hoy, self.posicion)
        if objetivo != self.posicion:
            self.pendiente = objetivo
        self.ultima_fecha = fecha

    def _ejecutar(self, fecha: str, cierre: float, objetivo: int) -> None:
        if objetivo == 1:
            precio = cierre * (1 + self.costes.deslizamiento)
            comision = self.efectivo * self.costes.comision
            self.acciones = (self.efectivo - comision) / precio
            self.efectivo = 0.0
            self.precio_compra = precio
            self.posicion = 1
            self.operaciones.append({"fecha": fecha, "tipo": "compra", "precio": precio, "comision": comision})
        else:
            precio = cierre * (1 - self.costes.deslizamiento)
            importe = self.acciones * precio
            comision = importe * self.costes.comision
            pnl = (precio - self.precio_compra) * self.acciones - comision
            self.efectivo = importe - comision
            self.acciones = 0.0
            self.posicion = 0
            self.operaciones.append({"fecha": fecha, "tipo": "venta", "precio": precio, "comision": comision, "resultado": pnl})

    def valor(self, cierre: float) -> float:
        return self.efectivo + self.acciones * cierre

    def guardar(self, ruta: Path) -> None:
        datos = dict(self.__dict__)
        datos["costes"] = asdict(self.costes)
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "PaperCartera":
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        costes = Costes(**datos.pop("costes"))
        p = cls()
        p.costes = costes
        for k, v in datos.items():
            setattr(p, k, v)
        return p
