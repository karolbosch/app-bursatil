"""Pruebas de la fase 2: catálogo, validación y duplicados."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import catalogo  # noqa: E402


def _fila(**kw):
    base = {c: "" for c in catalogo.COLUMNAS}
    base.update(kw)
    return base


def _cat(*filas):
    return pd.DataFrame(list(filas), columns=catalogo.COLUMNAS)


def test_catalogo_correcto_no_da_problemas():
    cat = _cat(_fila(nombre="Iberdrola", ticker="IBE.MC", tipo="accion", divisa="EUR"))
    assert catalogo.validar(cat) == []


def test_ticker_duplicado_se_detecta():
    cat = _cat(_fila(nombre="A", ticker="X"), _fila(nombre="B", ticker="X"))
    assert any("duplicado" in p for p in catalogo.validar(cat))


def test_divisa_invalida_se_detecta():
    cat = _cat(_fila(nombre="A", ticker="X", divisa="euro"))
    assert any("divisa" in p for p in catalogo.validar(cat))


def test_tipo_invalido_se_detecta():
    cat = _cat(_fila(nombre="A", ticker="X", tipo="cripto"))
    assert any("tipo" in p for p in catalogo.validar(cat))


def test_isin_con_formato_incorrecto_se_detecta():
    cat = _cat(_fila(nombre="A", ticker="X", isin="123"))
    assert any("ISIN" in p for p in catalogo.validar(cat))


def test_isin_duplicado_entre_tickers_se_detecta():
    isin = "ES0144580Y14"
    cat = _cat(_fila(nombre="A", ticker="X", isin=isin), _fila(nombre="A", ticker="Y", isin=isin))
    assert any("ISIN duplicado" in p for p in catalogo.validar(cat))


def test_isin_vacio_no_cuenta_como_duplicado():
    cat = _cat(_fila(nombre="A", ticker="X", isin=""), _fila(nombre="B", ticker="Y", isin=""))
    assert catalogo.validar(cat) == []


def test_columnas_que_faltan():
    assert catalogo.validar(pd.DataFrame({"ticker": ["X"]}))[0].startswith("Faltan columnas")


def test_posibles_duplicados_por_nombre():
    cat = _cat(_fila(nombre="Empresa SA", ticker="E1"), _fila(nombre="Empresa S.A.", ticker="E2"))
    dup = catalogo.posibles_duplicados(cat)
    assert len(dup) == 1 and "E1" in dup.iloc[0]["tickers"] and "E2" in dup.iloc[0]["tickers"]


def test_enriquecer_sin_datos_deja_campos_vacios():
    f = catalogo.enriquecer("X", info={})
    assert f["isin"] == "" and f["sector"] == "" and f["fuente"] == ""


def test_enriquecer_con_datos_rellena_lo_disponible():
    info = {"longName": "Apple Inc.", "currency": "USD", "quoteType": "EQUITY", "sector": "Technology"}
    f = catalogo.enriquecer("AAPL", info=info)
    assert f["nombre"] == "Apple Inc." and f["tipo"] == "accion" and f["isin"] == ""
    assert "sin verificar" in f["fuente"]
