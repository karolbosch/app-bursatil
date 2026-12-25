"""Pruebas de la fase 1: cálculos con resultados conocidos de antemano."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cartera  # noqa: E402
import riesgo  # noqa: E402
import tecnico  # noqa: E402


# ---------- técnico ----------

def test_rsi_sube_siempre_da_100():
    s = pd.Series(np.arange(1, 40, dtype=float))
    assert tecnico.rsi(s, 14).iloc[-1] == pytest.approx(100.0)


def test_rsi_baja_siempre_da_0():
    s = pd.Series(np.arange(40, 1, -1, dtype=float))
    assert tecnico.rsi(s, 14).iloc[-1] == pytest.approx(0.0)


def test_macd_serie_constante_es_cero():
    s = pd.Series([10.0] * 60)
    m = tecnico.macd(s)
    assert m["macd"].iloc[-1] == pytest.approx(0.0)
    assert m["histograma"].iloc[-1] == pytest.approx(0.0)


def test_sma_media_simple():
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert tecnico.sma(s, 2).iloc[-1] == pytest.approx(3.5)


def test_bollinger_banda_contiene_la_media():
    s = pd.Series(np.sin(np.linspace(0, 6, 80)) + 10)
    b = tecnico.bollinger(s, 20, 2)
    assert (b["superior"].dropna() >= b["media"].dropna()).all()
    assert (b["inferior"].dropna() <= b["media"].dropna()).all()


def test_roc_cambio_de_12_sesiones():
    s = pd.Series(np.arange(1, 20, dtype=float))  # 1,2,...,19
    # en la posición 12 (valor 13) frente a la posición 0 (valor 1): +1200 %
    assert tecnico.roc(s, 12).iloc[12] == pytest.approx(1200.0)


def test_obv_suma_volumen_con_signo():
    c = pd.Series([10.0, 11.0, 10.0, 10.0])
    v = pd.Series([100.0, 200.0, 50.0, 70.0])
    # el primer día no tiene variación previa (0); luego sube (+200), baja (-50), igual (0) => 150
    assert tecnico.obv(c, v).iloc[-1] == pytest.approx(150.0)


def test_atr_rango_constante():
    h = pd.Series([12.0] * 30)
    l = pd.Series([10.0] * 30)
    c = pd.Series([11.0] * 30)
    assert tecnico.atr(h, l, c, 14).iloc[-1] == pytest.approx(2.0)


# ---------- riesgo ----------

def test_max_drawdown():
    precios = pd.Series([1.0, 2.0, 1.0, 3.0])
    assert riesgo.max_drawdown(precios) == pytest.approx(-0.5)


def test_var_y_es_con_pocos_datos():
    r = pd.Series([-0.10, -0.05, 0.0, 0.02, 0.03])
    var = riesgo.var_historico(r, 0.8)
    es = riesgo.expected_shortfall(r, 0.8)
    assert var > 0 and es >= var


def test_sharpe_con_media_cero_es_cero():
    r = pd.Series([0.01, -0.01] * 50)
    assert riesgo.sharpe(r) == pytest.approx(0.0, abs=1e-9)


def test_beta_de_activo_igual_al_mercado_es_uno():
    rm = pd.Series(np.random.default_rng(0).normal(0, 0.01, 300))
    assert riesgo.beta(rm, rm) == pytest.approx(1.0)


def test_concentracion_suma_uno():
    v = pd.Series({"A": 300.0, "B": 100.0})
    assert riesgo.concentracion(v).sum() == pytest.approx(1.0)


# ---------- cartera ----------

def _mov(filas):
    return pd.DataFrame(filas, columns=cartera.COLUMNAS)


def test_coste_medio_y_resultado_realizado():
    mov = _mov([
        ["2026-01-01", "compra", "X", 10, 10.0, 0.0, 0.0, "EUR"],
        ["2026-02-01", "compra", "X", 10, 20.0, 0.0, 0.0, "EUR"],
        ["2026-03-01", "venta", "X", 10, 18.0, 0.0, 0.0, "EUR"],
    ])
    p = cartera.posiciones(mov)["X"]
    assert p.participaciones == pytest.approx(10)
    assert p.coste_medio == pytest.approx(15.0)
    # vendo 10 a 18 con coste medio 15 => +30
    assert p.resultado_realizado == pytest.approx(30.0)


def test_comision_entra_en_coste_y_resta_en_venta():
    mov = _mov([
        ["2026-01-01", "compra", "X", 10, 10.0, 5.0, 0.0, "EUR"],  # coste 105
        ["2026-02-01", "venta", "X", 10, 12.0, 5.0, 0.0, "EUR"],   # ingreso 120-5=115
    ])
    p = cartera.posiciones(mov)["X"]
    assert p.resultado_realizado == pytest.approx(10.0)


def test_venta_sin_participaciones_da_error():
    mov = _mov([["2026-01-01", "venta", "X", 1, 10.0, 0.0, 0.0, "EUR"]])
    with pytest.raises(ValueError):
        cartera.posiciones(mov)


def test_dividendos_se_acumulan():
    mov = _mov([
        ["2026-01-01", "compra", "X", 10, 10.0, 0.0, 0.0, "EUR"],
        ["2026-06-01", "dividendo", "X", 0, 0.0, 0.0, 12.5, "EUR"],
    ])
    assert cartera.posiciones(mov)["X"].dividendos == pytest.approx(12.5)


def test_valor_actual_y_no_realizado():
    mov = _mov([["2026-01-01", "compra", "X", 10, 10.0, 0.0, 0.0, "EUR"]])
    tabla = cartera.valor_actual(cartera.posiciones(mov), {"X": 12.0})
    assert tabla.iloc[0]["valor"] == pytest.approx(120.0)
    assert tabla.iloc[0]["resultado_no_realizado"] == pytest.approx(20.0)


def test_xirr_un_ano_duplica_al_10_por_ciento():
    flujos = [(date(2025, 1, 1), -100.0), (date(2026, 1, 1), 110.0)]
    assert cartera.xirr(flujos) == pytest.approx(0.10, abs=1e-4)


def test_xirr_sin_cambio_de_signo_da_error():
    with pytest.raises(ValueError):
        cartera.xirr([(date(2025, 1, 1), -100.0), (date(2026, 1, 1), -50.0)])


def test_twr_sin_aportaciones_es_la_rentabilidad_simple():
    valores = pd.Series([100.0, 110.0, 121.0], index=pd.date_range("2026-01-01", periods=3))
    flujos = pd.Series([0.0, 0.0, 0.0], index=valores.index)
    assert cartera.twr(valores, flujos) == pytest.approx(0.21)


def test_twr_ignora_aportaciones():
    # día 2: sube 10 % y además se aportan 100 al cierre
    valores = pd.Series([100.0, 210.0, 231.0], index=pd.date_range("2026-01-01", periods=3))
    flujos = pd.Series([0.0, 100.0, 0.0], index=valores.index)
    # rendimientos: (210-100)/100-1 = 0,10 ; (231-0)/210-1 = 0,10 => 1,1*1,1-1 = 0,21
    assert cartera.twr(valores, flujos) == pytest.approx(0.21)


# ---------- informe ----------

import informe  # noqa: E402


def test_informe_con_datos_sinteticos():
    mov = pd.DataFrame([
        ["2026-01-01", "aportacion", "", 0, 0.0, 0.0, 1000.0, "EUR"],
        ["2026-01-02", "compra", "X", 10, 50.0, 0.0, 0.0, "EUR"],
    ], columns=cartera.COLUMNAS)
    dias = pd.bdate_range("2026-01-01", periods=60)
    precios = {"X": pd.Series(np.linspace(50, 60, len(dias)), index=dias)}
    texto = informe.informe(mov, precios)
    assert "Valor de las posiciones" in texto and "Efectivo sin invertir" in texto
    assert "XIRR" in texto or "no calculable" in texto


def test_informe_sin_posiciones():
    mov = pd.DataFrame([["2026-01-01", "aportacion", "", 0, 0.0, 0.0, 1000.0, "EUR"]], columns=cartera.COLUMNAS)
    assert "No hay posiciones abiertas" in informe.informe(mov, {})


def test_efectivo_cuadra_con_aportaciones_compras_y_dividendos():
    mov = _mov([
        ["2026-01-01", "aportacion", "", 0, 0.0, 0.0, 1000.0, "EUR"],
        ["2026-01-02", "compra", "X", 10, 50.0, 2.0, 0.0, "EUR"],   # sale 502
        ["2026-02-01", "dividendo", "X", 0, 0.0, 0.0, 10.0, "EUR"],  # entra 10
    ])
    assert cartera.efectivo(mov) == pytest.approx(1000 - 502 + 10)
