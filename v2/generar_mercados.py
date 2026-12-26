"""Genera pantalla/inicio.html con una pestaña por mercado.

Descarga 2 años de cierres con yfinance (cierres diarios, no tiempo real).
Uso: python3 generar_mercados.py
"""
from __future__ import annotations

import time
from datetime import date
from pathlib import Path

import pandas as pd
import yfinance as yf

import analogos
import catalogo as cat
import conclusion
import inicio
import noticias as nt

RAIZ = Path(__file__).parent
DATOS = RAIZ / "datos"
SALIDA = RAIZ / "pantalla" / "inicio.html"

MERCADOS = [
    dict(id="ibex", nombre="Ibex 35", catalogo="catalogo.csv", noticias="noticias_empresas.csv",
         indice="^IBEX", nombre_indice="Ibex 35"),
    dict(id="euro50", nombre="Euro Stoxx 50", catalogo="catalogo_euro50.csv", noticias="noticias_euro50.csv",
         indice="^STOXX50E", nombre_indice="Euro Stoxx 50"),
    dict(id="fondos", nombre="ETF y cripto", catalogo="catalogo_fondos_cripto.csv", noticias=None,
         indice="^GSPC", nombre_indice="S&P 500"),
]


def serie(ticker: str, intentos: int = 3) -> pd.Series | None:
    for i in range(intentos):
        try:
            df = yf.download(ticker, period="2y", auto_adjust=True, progress=False)
            if not df.empty:
                c = df["Close"]
                return c.iloc[:, 0] if isinstance(c, pd.DataFrame) else c
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    return None


def main() -> None:
    hasta = date.today()
    mercados = []
    for m in MERCADOS:
        cata = cat.cargar(DATOS / m["catalogo"])
        noti = nt.cargar(DATOS / m["noticias"]) if m["noticias"] else []
        indice = serie(m["indice"])
        if indice is None:
            raise SystemExit(f"Sin datos del índice {m['indice']}")
        precios = {}
        for _, f in cata.iterrows():
            s = serie(f["ticker"])
            if s is not None:
                precios[f["ticker"]] = s
            time.sleep(0.3)
        mercados.append({**m, "catalogo": cata, "precios": precios, "noticias": noti, "indice_serie": indice})
        print(m["nombre"], "precios:", len(precios), "de", len(cata))

    detalles, conclusiones = {}, {}
    for m in mercados:
        for _, f in m["catalogo"].iterrows():
            t = f["ticker"]
            clave = f"{m['id']}|{t}"
            if t not in m["precios"]:
                continue
            propias = [n for n in m["noticias"] if n.ticker == t]
            conclusiones[clave] = conclusion.conclusion(
                f["nombre"], t, propias, m["precios"][t], m["indice_serie"], hasta, m["nombre_indice"])
            detalles[clave] = analogos.bloque_empresa_resumen(
                f, m["noticias"], m["precios"], m["indice_serie"], hasta, m["nombre_indice"])

    SALIDA.write_text(inicio.generar_multi(mercados, hasta, detalles, conclusiones), encoding="utf-8")
    print("Escrito", SALIDA, SALIDA.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
