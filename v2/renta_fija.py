"""Cálculos de renta fija sencilla: Letras del Tesoro y cuenta remunerada de referencia.

Convención de las Letras del Tesoro: base actual/360 y precio = 100 / (1 + tipo × días / 360).
Comprobado con una fila publicada en el BOE (resolución de 21/12/2026, letras a 3 meses):
tipo marginal 2,726 %, 84 días, precio 99,368.

Son cálculos de lo que habría pasado con un tipo ya fijado, no predicciones.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

BASE_LETRAS = 360
BASE_CUENTA = 365
COMISION_COMPRA = 0.0  # se fijará al verificar la tarifa vigente del Tesoro


@dataclass(frozen=True)
class Letra:
    fecha_subasta: date
    plazo_meses: int
    tipo_marginal: float  # en %, p. ej. 2.726
    dias: int

    def precio(self) -> float:
        """Precio por cada 100 de nominal, con base actual/360."""
        return 100 / (1 + self.tipo_marginal / 100 * self.dias / BASE_LETRAS)


def valor_al_vencimiento(letra: Letra, inversion: float, comision: float = COMISION_COMPRA) -> dict:
    """Cuánto se recibe al vencimiento si se invierte `inversion` euros en esa subasta."""
    coste = inversion * (1 + comision)
    nominal = inversion / letra.precio() * 100
    cobro = nominal  # al vencimiento se cobra el nominal, a 100
    beneficio = cobro - coste
    return {
        "invertido": round(inversion, 2),
        "coste_total": round(coste, 2),
        "cobro_vencimiento": round(cobro, 2),
        "beneficio_bruto": round(beneficio, 2),
        "rentabilidad_pct": round(beneficio / coste * 100, 3),
    }


def cuenta_remunerada(saldo: float, tasa_anual_pct: float, dias: int) -> dict:
    """Intereses simples con base actual/365 y sin comisiones. Tipo fijo durante el periodo."""
    interes = saldo * tasa_anual_pct / 100 * dias / BASE_CUENTA
    return {
        "saldo": round(saldo, 2),
        "intereses": round(interes, 2),
        "saldo_final": round(saldo + interes, 2),
        "rentabilidad_pct": round(interes / saldo * 100, 3) if saldo else 0.0,
    }
