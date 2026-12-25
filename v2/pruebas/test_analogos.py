from datetime import date

import pandas as pd

import analogos
import noticias as nt


def _serie(valores, inicio):
    idx = pd.bdate_range(inicio, periods=len(valores))
    return pd.Series(valores, index=idx, dtype=float)


def test_palabras_ignora_vacias_tildes_y_cortas():
    p = analogos.palabras("El Banco compra acciones de Santander, ¡más potencial!")
    assert "compra" in p and "acciones" in p and "banco" not in p and "potencial" not in p


def test_busca_analogo_con_palabras_comunes_y_mide_cambio():
    serie = _serie([100.0] * 21 + [110.0] * 99, "2025-01-01")
    indice = _serie([100.0] * 120, "2025-01-01")
    pasada = nt.Noticia("X.MC", date(2025, 1, 29), "Botín compra acciones tras la caída", "F", "u", "hecho")
    actual = nt.Noticia("X.MC", date(2025, 6, 2), "Botín compra más acciones del banco", "F", "u", "hecho")
    A = analogos.buscar_analogos(actual, [pasada, actual], {"X.MC": serie}, indice)
    assert len(A) == 1 and A[0].noticia is pasada
    assert A[0].cambios[1] is not None and A[0].cambios[1] > 0


def test_no_compara_con_noticias_de_menos_de_30_dias():
    serie = _serie([100.0] * 120, "2025-01-01")
    indice = _serie([100.0] * 120, "2025-01-01")
    reciente = nt.Noticia("X.MC", date(2025, 3, 10), "Botín compra acciones", "F", "u", "hecho")
    actual = nt.Noticia("X.MC", date(2025, 3, 20), "Botín compra acciones", "F", "u", "hecho")
    assert analogos.buscar_analogos(actual, [reciente], {"X.MC": serie}, indice) == []
