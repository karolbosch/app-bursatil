"""Pruebas de explicar.py: movimientos con noticias asociadas y el historial por tipo."""
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import explicar  # noqa: E402
import impacto  # noqa: E402
from noticias import Noticia  # noqa: E402


def _serie(valores, inicio="2026-12-01"):
    idx = pd.bdate_range(inicio, periods=len(valores))
    return pd.Series(valores, index=idx, dtype=float)


def _n(fecha, tipo="hecho", titular="t", ticker="SAN.MC"):
    return Noticia(ticker, fecha, titular, "f", "u", tipo)


def test_detecta_solo_movimientos_de_al_menos_3_por_ciento():
    s = _serie([100, 105, 105, 105 * 1.02, 105 * 1.02 * 1.02])  # +5 % el 2 dic, +2 % el 4 dic
    idx = _serie([100] * 5)
    movs = explicar.movimientos_grandes(s, idx, [])
    assert [m.fecha for m in movs] == [date(2026, 12, 2)]
    assert movs[0].rendimiento == pytest.approx(0.05)


def test_asocia_noticia_del_dia_y_de_la_sesion_anterior():
    s = _serie([100, 100, 110, 110, 110])  # subida el 3 dic (jueves)
    idx = _serie([100] * 5)
    noticias = [_n(date(2026, 12, 2), titular="previa"), _n(date(2026, 12, 3), titular="mismo día")]
    movs = explicar.movimientos_grandes(s, idx, noticias)
    titulares = {n.titular for n in movs[0].noticias}
    assert titulares == {"previa", "mismo día"}


def test_nunca_asocia_una_noticia_posterior_al_movimiento():
    s = _serie([100, 100, 110, 110, 110])  # subida el 3 dic
    idx = _serie([100] * 5)
    despues = [_n(date(2026, 12, 4), titular="posterior"), _n(date(2026, 12, 10), titular="muy posterior")]
    movs = explicar.movimientos_grandes(s, idx, despues)
    assert movs[0].noticias == ()


def test_no_usa_noticias_de_cotizacion_como_causa():
    s = _serie([100, 100, 110, 110, 110])
    idx = _serie([100] * 5)
    movs = explicar.movimientos_grandes(s, idx, [_n(date(2026, 12, 3), tipo="cotizacion", titular="Ibex hoy")])
    assert movs[0].noticias == ()


def test_rendimiento_del_indice_en_la_misma_sesion():
    s = _serie([100, 100, 110, 110, 110])
    idx = _serie([100, 100, 102, 102, 102])  # el índice sube +2 % ese día
    movs = explicar.movimientos_grandes(s, idx, [])
    assert movs[0].rendimiento_indice == pytest.approx(0.02)


def test_frase_no_afirma_causa():
    s = _serie([100, 100, 110, 110, 110])
    movs = explicar.movimientos_grandes(s, _serie([100] * 5), [_n(date(2026, 12, 3))])
    frase = explicar.frase_movimiento(movs[0])
    assert "causó" not in frase and "provocó" not in frase
    assert "subió" in frase and "%" in frase


def test_historial_marca_pocos_casos():
    df = pd.DataFrame({"ticker": ["SAN.MC"] * 3, "fecha": [date(2026, 12, 1)] * 3, "tipo": ["hecho"] * 3,
                       "anormal_1": [0.01, 0.02, -0.01], "anormal_3": [None] * 3, "anormal_5": [None] * 3})
    h = explicar.historial_por_tipo(df, "SAN.MC")
    assert h["hecho"]["casos"] == 3 and h["hecho"]["aviso"] is True
    assert "Pocos casos" in explicar.frase_historial("hecho", h["hecho"])


def test_historial_vacio_no_falla():
    assert explicar.historial_por_tipo(pd.DataFrame(), "SAN.MC") == {}


def test_recientes_solo_ultimos_dias_y_del_valor():
    noticias = [_n(date(2026, 12, 24)), _n(date(2026, 12, 10)), _n(date(2026, 12, 23), ticker="IBE.MC")]
    r = explicar.recientes(noticias, "SAN.MC", date(2026, 12, 24))
    assert [n.fecha for n in r] == [date(2026, 12, 24)]
