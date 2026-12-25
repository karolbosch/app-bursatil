"""Informe de cartera: une el registro de movimientos con precios y muestra rentabilidad y riesgo.

Uso (con datos reales):
    python3 informe.py datos/cartera.csv
Los precios se descargan de Yahoo Finance, que da datos diarios y retrasados (prototipo).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import cartera
import riesgo
import tecnico


def informe(movimientos: pd.DataFrame, precios: dict[str, pd.Series]) -> str:
    """Devuelve el informe en texto. precios: serie de cierres diarios por activo."""
    mov = cartera.validar(movimientos)
    pos = cartera.posiciones(mov)
    precio_hoy = {a: float(s.dropna().iloc[-1]) for a, s in precios.items() if not s.dropna().empty}
    tabla = cartera.valor_actual(pos, precio_hoy)
    caja = cartera.efectivo(mov)
    lineas = ["INFORME DE CARTERA", ""]

    total_posiciones = float(tabla["valor"].sum()) if not tabla.empty else 0.0
    lineas.append(f"Valor de las posiciones: {total_posiciones:,.2f} €".replace(",", " "))
    lineas.append(f"Efectivo sin invertir: {caja:,.2f} €".replace(",", " "))
    lineas.append(f"Patrimonio total: {total_posiciones + caja:,.2f} €".replace(",", " "))
    lineas.append("")

    if tabla.empty:
        lineas.append("No hay posiciones abiertas.")
    else:
        total = total_posiciones
        tabla["peso"] = tabla["valor"] / total
        lineas.append("Posiciones:")
        lineas.append(f"{'Activo':<12}{'Partic.':>10}{'Coste med.':>12}{'Precio':>10}{'Valor':>12}{'Peso':>8}{'No realizado':>15}")
        for _, f in tabla.iterrows():
            lineas.append(
                f"{f['activo']:<12}{f['participaciones']:>10.2f}{f['coste_medio']:>12.2f}"
                f"{f['precio']:>10.2f}{f['valor']:>12.2f}{f['peso']:>8.1%}{f['resultado_no_realizado']:>15.2f}"
            )
        lineas.append("")

        # Riesgo por activo y de la cartera (sobre los días comunes)
        rend = pd.concat({a: precios[a] for a in tabla["activo"] if a in precios}, axis=1).pct_change().dropna()
        if len(rend) > 20:
            pesos = tabla.set_index("activo")["peso"].reindex(rend.columns).fillna(0.0)
            rend_cartera = rend.mul(pesos, axis=1).sum(axis=1)
            lineas.append("Riesgo (histórico, de los últimos días disponibles):")
            lineas.append(f"  Volatilidad anual: {rend_cartera.std() * np.sqrt(252):.1%}")
            lineas.append(f"  VaR 95 % diario: {riesgo.var_historico(rend_cartera):.2%}")
            lineas.append(f"  Pérdida media en el peor 5 % diario: {riesgo.expected_shortfall(rend_cartera):.2%}")
            serie_cartera = (1 + rend_cartera).cumprod()
            lineas.append(f"  Máxima caída: {riesgo.max_drawdown(serie_cartera):.1%}")
            if len(rend.columns) > 1:
                lineas.append("  Correlación entre activos:")
                lineas.append(riesgo.correlaciones(rend).round(2).to_string())
            lineas.append("")

    realizado = sum(p.resultado_realizado for p in pos.values())
    dividendos = sum(p.dividendos for p in pos.values())
    lineas.append(f"Resultado realizado: {realizado:,.2f} €".replace(",", " "))
    lineas.append(f"Dividendos cobrados: {dividendos:,.2f} €".replace(",", " "))

    # Flujos para XIRR: aportaciones como negativo, retiradas como positivo, patrimonio final como positivo.
    # Los dividendos ya están en el efectivo, así que no se cuentan aparte (evita contarlos dos veces).
    flujos = []
    for _, m in mov.iterrows():
        if m["tipo"] == "aportacion":
            flujos.append((m["fecha"].date(), -abs(m["importe"])))
        elif m["tipo"] == "retirada":
            flujos.append((m["fecha"].date(), abs(m["importe"])))
    if flujos:
        flujos.append((pd.Timestamp.today().date(), total_posiciones + caja))
        try:
            lineas.append(f"Rentabilidad anualizada (XIRR): {cartera.xirr(sorted(flujos)):.2%}")
        except ValueError as e:
            lineas.append(f"Rentabilidad anualizada: no calculable ({e})")
    return "\n".join(lineas)


def cargar_movimientos(ruta: Path) -> pd.DataFrame:
    return pd.read_csv(ruta, dtype={"activo": str, "divisa": str, "tipo": str})


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Uso: python3 informe.py ruta/cartera.csv")
        return 1
    mov = cargar_movimientos(Path(argv[1]))
    import yfinance as yf

    activos = sorted(set(mov.loc[mov["tipo"].isin(["compra", "venta"]), "activo"]))
    precios = {}
    for a in activos:
        datos = yf.download(a, period="2y", auto_adjust=True, progress=False)
        if not datos.empty:
            cierre = datos["Close"]
            precios[a] = cierre.iloc[:, 0] if isinstance(cierre, pd.DataFrame) else cierre
    print(informe(mov, precios))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
