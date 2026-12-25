"""Pruebas de la fase 5: noticias por empresa, impacto y asistente."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asistente  # noqa: E402
import impacto  # noqa: E402
import noticias as nt  # noqa: E402

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<item>
  <title>Analistas prevén que Santander subirá en 2027 - Expansión</title>
  <link>https://news.google.com/rss/articles/1</link>
  <pubDate>Mon, 21 Dec 2026 23:30:00 GMT</pubDate>
  <source url="https://expansion.com">Expansión</source>
</item>
<item>
  <title>Banco Santander anuncia un dividendo - Cinco Días</title>
  <link>https://news.google.com/rss/articles/2</link>
  <pubDate>Tue, 22 Dec 2026 09:00:00 GMT</pubDate>
  <source url="https://cincodias.com">Cinco Días</source>
</item>
<item>
  <title>Titular sin fecha</title>
  <link>https://x</link>
</item>
</channel></rss>""".encode("utf-8")


def _serie(valores, inicio="2026-12-01"):
    idx = pd.bdate_range(inicio, periods=len(valores))
    return pd.Series(valores, index=idx, dtype=float)


# ---------- noticias ----------

@pytest.mark.parametrize("titular,esperado", [
    ("Analistas prevén que Santander subirá", "prevision"),
    ("Iberdrola anuncia beneficios récord", "hecho"),
    ("Un experto opina que Apple está sobrevalorada", "opinion"),
    ("Inditex abre una tienda nueva en Madrid", "sin_clasificar"),
    ("Analistas prevén y el CEO dimite", "prevision"),  # gana la categoría de mayor prioridad
])
def test_clasificar(titular, esperado):
    assert nt.clasificar(titular) == esperado


def test_parsear_rss_separa_fuente_y_convierte_fecha_a_madrid():
    res = nt.parsear_rss(RSS, "SAN.MC")
    assert len(res) == 2  # el item sin fecha se descarta
    primera = res[0]
    assert primera.titular == "Analistas prevén que Santander subirá en 2027"
    assert primera.fuente == "Expansión"
    # 21 dic 23:30 UTC = 22 dic en Madrid
    assert primera.fecha == date(2026, 12, 22)
    assert primera.tipo == "prevision"
    assert res[1].tipo == "hecho"


def test_fusionar_no_repite_titulares():
    a = nt.parsear_rss(RSS, "SAN.MC")
    b = nt.parsear_rss(RSS, "SAN.MC")
    assert len(nt.fusionar(a, b)) == 2


def test_guardar_y_cargar_ida_y_vuelta(tmp_path):
    datos = nt.parsear_rss(RSS, "SAN.MC")
    ruta = tmp_path / "noticias.csv"
    nt.guardar(ruta, datos)
    assert nt.cargar(ruta) == datos


def test_descargar_reintenta_con_429(monkeypatch):
    import urllib.error
    llamadas = {"n": 0}

    def falso(url):
        llamadas["n"] += 1
        if llamadas["n"] == 1:
            raise urllib.error.HTTPError(url, 429, "Too Many", None, None)
        return RSS

    monkeypatch.setattr(nt, "_abrir", falso)
    monkeypatch.setattr(nt.time, "sleep", lambda s: None)
    res = nt.descargar("SAN.MC", "Banco Santander", pausa=0)
    assert llamadas["n"] == 2 and len(res) == 2


# ---------- impacto ----------

def test_rendimiento_usa_el_cierre_del_dia_de_la_noticia():
    s = _serie([100, 110, 121, 100, 90, 95, 99])  # martes 1 dic 2026, días hábiles consecutivos
    d = date(2026, 12, 1)
    assert impacto.rendimiento(s, d, 1) == pytest.approx(0.10)   # 110 / 100
    assert impacto.rendimiento(s, d, 3) == pytest.approx(0.0)    # 100 / 100 (jue 3 dic)
    assert impacto.rendimiento(s, d, 4) == pytest.approx(-0.10)  # 90 / 100 (vie 4 dic)


def test_noticia_en_fin_de_semana_usa_el_viernes_anterior():
    s = _serie([100, 110, 121, 100, 90, 95, 99])
    sabado = date(2026, 12, 5)  # base: viernes 4 (100); una sesión después: lunes 7 (90)
    assert impacto.rendimiento(s, sabado, 1) == pytest.approx(90 / 100 - 1)


def test_sin_datos_suficientes_devuelve_none():
    s = _serie([100, 101, 102])
    assert impacto.rendimiento(s, date(2026, 12, 1), 5) is None


def test_no_mira_datos_posteriores_a_la_base():
    # Cambiar precios anteriores a la noticia no altera el rendimiento de hoy en adelante
    s1 = _serie([100, 100, 100, 110, 120, 130, 140, 150, 160])
    s2 = s1.copy()
    s2.iloc[0:2] = [50, 60]
    d = pd.bdate_range("2026-12-01", periods=9)[3].date()
    assert impacto.rendimiento(s1, d, 2) == pytest.approx(impacto.rendimiento(s2, d, 2))


def test_anormal_resta_el_indice():
    s = _serie([100, 110, 110, 110, 110, 110, 110])
    idx = _serie([100, 105, 105, 105, 105, 105, 105])
    n = nt.Noticia("SAN.MC", date(2026, 12, 1), "t", "f", "u", "hecho")
    df = impacto.impactos([n], {"SAN.MC": s}, idx)
    assert df.loc[0, "anormal_1"] == pytest.approx(0.10 - 0.05)


def test_resumen_avisa_de_pocos_casos():
    df = pd.DataFrame({"tipo": ["hecho"] * 3, "ticker": ["A"] * 3, "fecha": [date(2026, 1, 1)] * 3,
                       "anormal_1": [0.01, -0.02, 0.03], "anormal_3": [np.nan] * 3, "anormal_5": [np.nan] * 3})
    r = impacto.resumen(df)
    fila = r.iloc[0]
    assert fila["casos"] == 3 and fila["aviso"].startswith("pocos casos")
    assert fila["pct_subidas"] == pytest.approx(2 / 3)


def test_resumen_vacio_no_falla():
    r = impacto.resumen(pd.DataFrame(columns=["tipo", "anormal_1", "anormal_3", "anormal_5"]))
    assert r.empty


# ---------- asistente ----------

CATALOGO = pd.DataFrame({
    "ticker": ["SAN.MC", "IBE.MC", "AAPL"],
    "nombre": ["Banco Santander", "Iberdrola", "Apple Inc."],
})


def _noticias():
    return nt.parsear_rss(RSS, "SAN.MC")


@pytest.mark.parametrize("pregunta", [
    "¿Qué acción compro ahora?",
    "¿Cuál es la mejor empresa para invertir?",
    "Recomiéndame un valor",
])
def test_asistente_no_recomienda(pregunta):
    assert asistente.responder(pregunta, CATALOGO, _noticias()) == asistente.RECHAZO


def test_asistente_lista_noticias_de_una_empresa():
    texto = asistente.responder("noticias de Santander", CATALOGO, _noticias())
    assert "Banco Santander" in texto and "Analistas prevén" in texto
    assert "clasificación automática" in texto


def test_asistente_sin_noticias_lo_dice():
    texto = asistente.responder("noticias de Iberdrola", CATALOGO, _noticias())
    assert "No tengo noticias" in texto


def test_asistente_impacto_sin_datos_lo_dice():
    texto = asistente.responder("qué pasó con Santander tras sus noticias", CATALOGO, _noticias(), None)
    assert "Todavía no hay datos" in texto


def test_asistente_impacto_con_datos_no_habla_de_causa():
    df = pd.DataFrame({"ticker": ["SAN.MC"], "fecha": [date(2026, 12, 22)], "tipo": ["hecho"],
                       "anormal_1": [0.02], "anormal_3": [0.01], "anormal_5": [-0.01]})
    texto = asistente.responder("impacto de las noticias de Santander", CATALOGO, _noticias(), df)
    assert "+2.00%" in texto and "no causa" in texto


def test_asistente_empresa_desconocida():
    assert "No reconozco" in asistente.responder("noticias de Tesla", CATALOGO, _noticias())


# ---------- correcciones de la revisión ----------

def test_titulares_reales_casi_todos_clasificados():
    titulares = (Path(__file__).parent / "titulares_reales_santander.txt").read_text(encoding="utf-8").splitlines()
    tipos = [nt.clasificar(t) for t in titulares if t.strip()]
    sin = tipos.count("sin_clasificar") / len(tipos)
    assert sin <= 0.05, f"{sin:.0%} sin clasificar"
    assert "cotizacion" in tipos and "prevision" in tipos and "hecho" in tipos


@pytest.mark.parametrize("titular,esperado", [
    ("Acciones de Santander hoy: suben un 1,74% hasta 10,43 euros", "cotizacion"),
    ("Ana Botín compra 200.000 acciones de Santander", "hecho"),
    ("¿Es buen momento para comprar Santander?", "opinion"),
    ("Santander: puede subir hasta un 27%", "prevision"),
])
def test_clasificar_casos_reales(titular, esperado):
    assert nt.clasificar(titular) == esperado


def test_correccion_manual_tiene_prioridad(tmp_path):
    ruta = tmp_path / "manuales.csv"
    ruta.write_text('titular,tipo\n"Ana Botín compra acciones de Santander",opinion\n', encoding="utf-8")
    manuales = nt.cargar_manuales(ruta)
    assert nt.tipo_final("Ana Botín compra acciones de Santander", manuales) == "opinion"
    assert nt.tipo_final("Iberdrola anuncia beneficios", manuales) == "hecho"


def test_manuales_ignora_tipos_invalidos(tmp_path):
    ruta = tmp_path / "manuales.csv"
    ruta.write_text('titular,tipo\n"Algo",inventado\n', encoding="utf-8")
    assert nt.cargar_manuales(ruta) == {}


def test_impacto_excluye_cotizaciones():
    s = _serie([100, 110, 121, 130, 140, 150, 160])
    idx = _serie([100] * 7)
    d = date(2026, 12, 1)
    n_cot = nt.Noticia("SAN.MC", d, "Ibex hoy", "f", "u", "cotizacion")
    n_hec = nt.Noticia("SAN.MC", d, "Compra", "f", "u", "hecho")
    df = impacto.impactos([n_cot, n_hec], {"SAN.MC": s}, idx)
    assert list(df["tipo"]) == ["hecho"]


def test_pantalla_escapa_html_y_lleva_el_aviso():
    import pantalla
    malo = nt.Noticia("SAN.MC", date(2026, 12, 22), "<script>alert(1)</script>", "F&F", "https://ej.com/?a=1&b=2", "hecho")
    cat = pd.DataFrame({"ticker": ["SAN.MC"], "nombre": ["Banco Santander"]})
    df = impacto.impactos([malo], {"SAN.MC": _serie([100] * 400, "2026-01-01")}, _serie([100] * 400, "2026-01-01"))
    bloque = pantalla.bloque_empresa("SAN.MC", [malo], df, [], [malo], {})
    html = pantalla.generar_html(cat, [malo], df, "2026-12-25", explicaciones={"SAN.MC": bloque})
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    assert "Es información, no un consejo" in html and "Cómo leer esta página" in html
    assert "<details open>" in html and "Banco Santander" in html

