"""Pruebas de la fase 3: motores de señal."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import motores  # noqa: E402


def _precios(tendencia: float, n: int = 300, ruido: float = 0.005, seed: int = 0, volumen: float = 2e6):
    rng = np.random.default_rng(seed)
    cierre = 100 * np.exp(np.cumsum(tendencia + rng.normal(0, ruido, n)))
    dias = pd.bdate_range("2025-01-01", periods=n)
    return pd.DataFrame({
        "cierre": cierre,
        "maximo": cierre * 1.01,
        "minimo": cierre * 0.99,
        "volumen": np.full(n, volumen),
    }, index=dias)


def test_lineal_limites_y_recorte():
    assert motores.lineal(0, 0, 100) == 0
    assert motores.lineal(100, 0, 100) == 100
    assert motores.lineal(150, 0, 100) == 100
    assert motores.lineal(-50, 0, 100) == 0


def test_lineal_funciona_con_umbrales_invertidos():
    # menos es mejor: PER 10 es bueno (100), PER 40 malo (0)
    assert motores.lineal(10, 40, 10) == 100
    assert motores.lineal(40, 40, 10) == 0


def test_tendencia_alcista_puntua_mas_que_bajista_en_corto_y_medio():
    subida = _precios(0.002, seed=1)
    bajada = _precios(-0.002, seed=1)
    indice = pd.Series(np.linspace(100, 110, len(subida)), index=subida.index)
    assert motores.corto_plazo(subida).puntuacion > motores.corto_plazo(bajada).puntuacion
    assert motores.medio_plazo(subida, indice).puntuacion > motores.medio_plazo(bajada, indice).puntuacion


def test_mismo_dato_mismo_resultado():
    p = _precios(0.001, seed=3)
    a = motores.corto_plazo(p)
    b = motores.corto_plazo(p)
    assert a.puntuacion == b.puntuacion and a.señal == b.señal


def test_largo_plazo_sin_fundamentales_da_datos_insuficientes():
    r = motores.largo_plazo(_precios(0.001, seed=4), fundamentales=None)
    assert r.señal == "DATOS INSUFICIENTES"
    assert r.cobertura < motores.COBERTURA_MINIMA


def test_largo_plazo_con_fundamentales_buenos_puntua_alto():
    f = {"pe": 12, "roe": 0.22, "deuda_ebitda": 0.8, "margen_neto": 0.18, "fcf_yield": 0.07}
    r = motores.largo_plazo(_precios(0.0005, seed=5, ruido=0.002), fundamentales=f)
    assert r.puntuacion > 60


def test_datos_antiguos_dan_datos_insuficientes():
    p = _precios(0.001, seed=6)
    hoy = p.index[-1] + pd.Timedelta(days=60)  # datos de hace 60 días
    r = motores.corto_plazo(p, hoy=hoy)
    assert r.calidad < motores.CALIDAD_MINIMA
    assert r.señal == "DATOS INSUFICIENTES"


def test_liquidez_insuficiente_da_datos_insuficientes():
    p = _precios(0.001, seed=7, volumen=10.0)  # volumen minúsculo
    assert motores.corto_plazo(p).señal == "DATOS INSUFICIENTES"


@pytest.mark.parametrize("puntos,esperada", [
    (80, "COMPRAR"), (60, "MANTENER"), (40, "ESPERAR"), (10, "REDUCIR"),
])
def test_umbrales_de_señal(puntos, esperada):
    assert motores._señal(puntos, 1.0, 100.0) == esperada


def test_señal_con_cobertura_baja_es_datos_insuficientes():
    assert motores._señal(90, 0.2, 100.0) == "DATOS INSUFICIENTES"
