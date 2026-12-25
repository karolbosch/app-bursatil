"""Pruebas de la fase 4: backtesting sin anticipación y paper trading."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import backtest as bt  # noqa: E402

N = 400
INICIO = 260


def _datos(tendencia=0.001, seed=0, n=N):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(tendencia + rng.normal(0, 0.01, n)))
    dias = pd.bdate_range("2024-01-01", periods=n)
    precios = pd.DataFrame({"cierre": c, "maximo": c * 1.01, "minimo": c * 0.99, "volumen": 1e6}, index=dias)
    return precios, precios["cierre"].copy()


def _siempre(señal):
    return lambda p, i: señal


def test_la_estrategia_solo_ve_datos_hasta_hoy():
    precios, indice = _datos()
    vistos = []

    def espia(p, i):
        vistos.append((len(p), p.index[-1], precios.index.get_loc(p.index[-1])))
        return "MANTENER"

    bt.backtest(precios, indice, espia, inicio=INICIO)
    for longitud, fecha, pos in vistos:
        assert longitud == pos + 1  # nunca ve filas posteriores a la fecha de decisión


def test_la_orden_se_ejecuta_al_cierre_del_dia_siguiente():
    precios, indice = _datos()
    decision = {"n": 0}

    def una_vez(p, i):
        decision["n"] += 1
        return "COMPRAR" if decision["n"] == 1 else "MANTENER"

    res = bt.backtest(precios, indice, una_vez, inicio=INICIO)
    compra = res.operaciones[0]
    assert compra["tipo"] == "compra"
    assert compra["fecha"] == precios.index[INICIO + 1]


def test_datos_insuficientes_no_cambia_la_posicion():
    precios, indice = _datos()
    secuencia = iter(["COMPRAR"] + ["DATOS INSUFICIENTES"] * 1000)
    res = bt.backtest(precios, indice, lambda p, i: next(secuencia), inicio=INICIO)
    assert [o["tipo"] for o in res.operaciones] == ["compra"]  # nunca vende por no tener datos


def test_sin_costes_rinde_mas_que_con_costes():
    precios, indice = _datos(seed=1)
    sin = bt.backtest(precios, indice, _siempre("COMPRAR"), costes=bt.Costes(0, 0), inicio=INICIO)
    con = bt.backtest(precios, indice, _siempre("COMPRAR"), costes=bt.Costes(0.001, 0.0005), inicio=INICIO)
    assert sin.equidad.iloc[-1] > con.equidad.iloc[-1]
    assert con.costes_totales > 0


def test_comprar_siempre_se_parece_a_comprar_y_mantener_sin_costes():
    precios, indice = _datos(tendencia=0.002, seed=2)
    res = bt.backtest(precios, indice, _siempre("COMPRAR"), costes=bt.Costes(0, 0), inicio=INICIO)
    bh = bt.buy_and_hold(precios, costes=bt.Costes(0, 0), inicio=INICIO)
    capital = 6000.0
    assert res.equidad.iloc[-1] / capital == pytest.approx(bh.iloc[-1] / capital, rel=0.001)


def test_metricas_profit_factor_y_acierto():
    ops = [
        {"tipo": "venta", "resultado": 100.0},
        {"tipo": "venta", "resultado": -50.0},
        {"tipo": "venta", "resultado": 50.0},
    ]
    eq = pd.Series([6000.0, 6100.0, 6050.0, 6100.0], index=pd.bdate_range("2026-01-01", periods=4))
    m = bt.metricas(bt.Resultado(equidad=eq, operaciones=ops, costes_totales=3.0))
    assert m["profit_factor"] == pytest.approx(3.0)  # 150 / 50
    assert m["porcentaje_acierto"] == pytest.approx(2 / 3)
    assert m["operaciones_cerradas"] == 3


def test_por_años_devuelve_una_fila_por_año():
    precios, indice = _datos(n=700, seed=3)
    res = bt.backtest(precios, indice, _siempre("MANTENER"), inicio=INICIO)
    bh = bt.buy_and_hold(precios, inicio=INICIO)
    tabla = bt.por_años(res, bh)
    assert len(tabla) >= 2 and {"año", "estrategia", "comprar_y_mantener"} <= set(tabla.columns)


def test_paper_cartera_avanza_y_se_puede_guardar(tmp_path):
    precios, _ = _datos(seed=4, n=30)
    p = bt.PaperCartera(capital=1000.0)
    señales = ["COMPRAR"] * 5 + ["REDUCIR"] * 5 + ["COMPRAR"] * 20
    for fecha, cierre, s in zip(precios.index, precios["cierre"], señales):
        p.paso(str(fecha.date()), float(cierre), s)
    ruta = tmp_path / "paper.json"
    p.guardar(ruta)
    q = bt.PaperCartera.cargar(ruta)
    assert q.valor(100.0) == pytest.approx(p.valor(100.0))
    assert len(q.operaciones) == len(p.operaciones) >= 2


def test_paper_cartera_no_toca_la_cartera_real(tmp_path):
    p = bt.PaperCartera(capital=6000.0)
    assert p.valor(100.0) == pytest.approx(6000.0)
    assert p.operaciones == []


def test_comprar_y_mantener_empieza_desde_el_capital_como_la_estrategia():
    precios, _ = _datos(seed=5)
    bh = bt.buy_and_hold(precios, costes=bt.Costes(0.001, 0.0005), inicio=INICIO)
    assert bh.iloc[0] == pytest.approx(6000.0)
    assert bh.index[0] == precios.index[INICIO]
