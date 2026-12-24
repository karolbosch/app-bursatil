"""Pruebas de la versión 1 con datos sintéticos (sin red)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core  # noqa: E402

LEX = {"positivas": ["sube", "récord", "recorte de tipos"],
       "negativas": ["cae", "caída", "sube los tipos"]}

RSS = """<?xml version="1.0"?><rss><channel>
<item><title>El Ibex sube con fuerza</title><link>https://x/1</link>
<pubDate>Wed, 23 Dec 2026 09:15:00 GMT</pubDate></item>
<item><title>Caída de bancos en Madrid</title><link>https://x/2</link>
<pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>""".encode("utf-8")


def test_parse_rss_gives_utc_dates():
    items = core.parse_rss(RSS)
    assert len(items) == 2
    assert items[0]["publicado_utc"].startswith("2026-12-23T09:15:00")


def test_headline_tone_whole_words_only():
    assert core.tone_of_headline("El Ibex sube con fuerza", LEX["positivas"], LEX["negativas"]) == 1
    assert core.tone_of_headline("Caída de bancos", LEX["positivas"], LEX["negativas"]) == -1
    # "subestima" no debe contar como "sube"
    assert core.tone_of_headline("El mercado subestima el riesgo", LEX["positivas"], LEX["negativas"]) == 0


def test_momentum_band():
    assert core.momentum_of(0.001, 0.003) == 0
    assert core.momentum_of(0.01, 0.003) == 1
    assert core.momentum_of(-0.01, 0.003) == -1


def test_prediction_rule_and_neutral_zone():
    cfg = {"reglas": {"w_momentum": 0.5, "w_noticias": 0.5, "umbral_decision": 0.5,
                      "banda_momentum": 0.003}, "lexico": LEX}
    up = core.predict(0.01, ["El Ibex sube", "Récord de beneficios"], cfg)
    assert up["prevision"] == "sube"
    down = core.predict(-0.01, ["Caída fuerte", "Caída de bancos"], cfg)
    assert down["prevision"] == "baja"
    flat = core.predict(0.0, [], cfg)
    assert flat["prevision"] == "neutral"


def test_binomial_p_value():
    # Con 10 aciertos de 10 la probabilidad por azar es 1/1024
    assert core.binomial_p_greater(10, 10) == pytest.approx(1 / 1024)
    assert core.binomial_p_greater(0, 10) == pytest.approx(1.0)


def test_next_business_day_skips_weekend():
    friday = pd.Timestamp("2026-12-25")  # viernes
    assert core.next_business_day(friday) == pd.Timestamp("2026-12-28")


def test_predictions_are_append_only_and_verified(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DATA", tmp_path)
    monkeypatch.setattr(core, "PREDICTIONS", tmp_path / "p.csv")
    row = {"id": "X-1", "indice": "X", "version": "1.0", "creada_utc": "t",
           "fecha_objetivo": "2027-01-02", "prevision": "sube", "puntuacion": "0.5",
           "explicacion": "e", "referencia_repetir_ayer": "baja", "cierre_previo": "10.0000"}
    assert core.append_prediction(dict(row)) is True
    # no se puede registrar dos veces la misma sesión
    assert core.append_prediction(dict(row)) is False
    assert core.verify_predictions() == []
    # cualquier edición manual se detecta
    text = (tmp_path / "p.csv").read_text(encoding="utf-8").replace("sube", "baja")
    (tmp_path / "p.csv").write_text(text, encoding="utf-8")
    assert core.verify_predictions() == ["X-1"]
