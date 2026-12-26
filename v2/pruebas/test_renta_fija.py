from datetime import date

import renta_fija as rf


def test_precio_letra_coincide_con_fila_del_boe():
    # Letra a 3 meses publicada en el BOE del 21/12/2026: tipo 2,726 %, 84 días, precio 99,368
    l = rf.Letra(date(2026, 12, 9), 3, 2.726, 84)
    assert round(l.precio(), 3) == 99.368


def test_valor_al_vencimiento_sin_comision():
    l = rf.Letra(date(2026, 12, 9), 3, 2.726, 84)
    r = rf.valor_al_vencimiento(l, 5000)
    assert r["coste_total"] == 5000
    assert 5000 < r["cobro_vencimiento"] < 5050
    assert r["beneficio_bruto"] > 0


def test_cuenta_remunerada_intereses_simples():
    r = rf.cuenta_remunerada(10000, 2.0, 365)
    assert r["intereses"] == 200.0
    assert r["saldo_final"] == 10200.0
