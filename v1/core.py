"""Núcleo de la versión 1: noticias, reglas de predicción y registros.

Todo es determinista y explicable. No se usa IA generativa en esta versión.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "datos"
NEWS_ARCHIVE = DATA / "noticias.csv"
PREDICTIONS = DATA / "predicciones.csv"   # solo se añaden filas; nunca se editan
OUTCOMES = DATA / "resultados.csv"        # una fila por predicción evaluada


# ---------- Noticias ----------

def parse_rss(xml_bytes: bytes) -> list[dict]:
    """Extrae título, fecha de publicación (UTC) y enlace de un RSS."""
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        if not title or not pub:
            continue
        published = parsedate_to_datetime(pub).astimezone(timezone.utc)
        items.append({"titular": title, "publicado_utc": published.isoformat(), "enlace": link})
    return items


def fetch_news(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "app-bursatil-v1/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return parse_rss(r.read())


def save_news(indice: str, items: list[dict]) -> int:
    """Añade noticias nuevas al archivo, sin duplicados (por enlace y titular)."""
    DATA.mkdir(parents=True, exist_ok=True)
    seen = set()
    if NEWS_ARCHIVE.exists():
        with NEWS_ARCHIVE.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                seen.add((row["enlace"], row["titular"]))
    new_file = not NEWS_ARCHIVE.exists()
    added = 0
    with NEWS_ARCHIVE.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["indice", "titular", "publicado_utc", "enlace"])
        for it in items:
            key = (it["enlace"], it["titular"])
            if key in seen:
                continue
            seen.add(key)
            w.writerow([indice, it["titular"], it["publicado_utc"], it["enlace"]])
            added += 1
    return added


def load_news(indice: str) -> pd.DataFrame:
    if not NEWS_ARCHIVE.exists():
        return pd.DataFrame(columns=["indice", "titular", "publicado_utc", "enlace"])
    df = pd.read_csv(NEWS_ARCHIVE)
    df = df[df["indice"] == indice].copy()
    df["publicado_utc"] = pd.to_datetime(df["publicado_utc"], utc=True)
    return df


# ---------- Reglas ----------

def tone_of_headline(titular: str, positivas: list[str], negativas: list[str]) -> int:
    """Tono de un titular: +1, 0 o -1. Coincidencias en palabra completa, sin mayúsculas."""
    t = titular.lower()
    pos = sum(1 for w in positivas if re.search(rf"\b{re.escape(w)}\b", t))
    neg = sum(1 for w in negativas if re.search(rf"\b{re.escape(w)}\b", t))
    if pos > neg:
        return 1
    if neg > pos:
        return -1
    return 0


def news_score(titulares: list[str], lexico: dict) -> tuple[float, list[dict]]:
    """Tono medio de los titulares, acotado a [-1, 1], con el detalle por titular."""
    detalle = []
    for t in titulares:
        detalle.append({"titular": t, "tono": tone_of_headline(t, lexico["positivas"], lexico["negativas"])})
    if not detalle:
        return 0.0, detalle
    media = sum(d["tono"] for d in detalle) / len(detalle)
    return max(-1.0, min(1.0, media)), detalle


def momentum_of(last_return: float, banda: float) -> int:
    if last_return > banda:
        return 1
    if last_return < -banda:
        return -1
    return 0


def predict(last_return: float, titulares: list[str], cfg: dict) -> dict:
    r = cfg["reglas"]
    mom = momentum_of(last_return, r["banda_momentum"])
    tono, detalle = news_score(titulares, cfg["lexico"])
    puntuacion = r["w_momentum"] * mom + r["w_noticias"] * tono
    if puntuacion >= r["umbral_decision"]:
        prevision = "sube"
    elif puntuacion <= -r["umbral_decision"]:
        prevision = "baja"
    else:
        prevision = "neutral"
    return {
        "prevision": prevision,
        "puntuacion": round(puntuacion, 3),
        "momentum": mom,
        "tono_noticias": round(tono, 3),
        "titulares_usados": detalle,
        "referencia_repetir_ayer": "sube" if last_return > 0 else "baja",
    }


# ---------- Registros ----------

PRED_COLS = ["id", "indice", "version", "creada_utc", "fecha_objetivo", "prevision",
             "puntuacion", "explicacion", "referencia_repetir_ayer", "cierre_previo",
             "huella"]


def _fingerprint(row: dict) -> str:
    base = json.dumps({k: row[k] for k in PRED_COLS if k != "huella"}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def append_prediction(row: dict) -> bool:
    """Añade una predicción. Devuelve False si ya existe una para ese índice y fecha objetivo."""
    DATA.mkdir(parents=True, exist_ok=True)
    existing = load_predictions()
    if not existing.empty and (
        (existing["indice"] == row["indice"]) & (existing["fecha_objetivo"] == row["fecha_objetivo"])
    ).any():
        return False
    row["huella"] = _fingerprint(row)
    new_file = not PREDICTIONS.exists()
    with PREDICTIONS.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=PRED_COLS)
        if new_file:
            w.writeheader()
        w.writerow(row)
    return True


def load_predictions() -> pd.DataFrame:
    if not PREDICTIONS.exists():
        return pd.DataFrame(columns=PRED_COLS)
    return pd.read_csv(PREDICTIONS, dtype=str)


def verify_predictions() -> list[str]:
    """Comprueba que ninguna fila de predicciones ha sido alterada."""
    bad = []
    df = load_predictions()
    for _, r in df.iterrows():
        row = {k: ("" if pd.isna(v) else v) for k, v in r.items()}
        if _fingerprint(row) != row["huella"]:
            bad.append(row["id"])
    return bad


def load_outcomes() -> pd.DataFrame:
    if not OUTCOMES.exists():
        return pd.DataFrame()
    return pd.read_csv(OUTCOMES, dtype=str)


def binomial_p_greater(k: int, n: int, p: float = 0.5) -> float:
    """Probabilidad de acertar al menos k de n por azar (una cola)."""
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def next_business_day(d: pd.Timestamp) -> pd.Timestamp:
    """Siguiente día laborable (lunes a viernes). Los festivos bursátiles no están incluidos."""
    nd = d + pd.Timedelta(days=1)
    while nd.weekday() >= 5:
        nd += pd.Timedelta(days=1)
    return nd


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
