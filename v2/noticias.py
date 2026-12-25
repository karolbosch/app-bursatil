"""Noticias por empresa: descarga desde Google News RSS, clasificación y registro sin duplicados.

La clasificación usa palabras clave sobre el titular. Es orientativa: un titular puede mezclar
hecho y opinión, y el sistema no lo distingue. Por eso el tipo queda guardado junto a la noticia
y se puede corregir a mano en el CSV.
"""
from __future__ import annotations

import csv
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, replace
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
TIPOS = ("hecho", "prevision", "opinion", "cotizacion", "sin_clasificar")
COLUMNAS = ["ticker", "fecha", "titular", "fuente", "url", "tipo"]

# Orden de prioridad: si un titular encaja en varias categorías, gana la primera.
# Patrones sobre el texto normalizado (sin tildes, minúsculas). \b marca inicio de palabra.
PATRONES = {
    "cotizacion": [r"\bhoy\b", r"\bibex 35\b", r"\bsesion", r"\bencadena\b", r"\bcae un\b",
                   r"\bdesplom", r"\bpeor jornada"],
    "prevision": [r"\bprev", r"\bestim", r"\bpronostic", r"\bproyect", r"\bobjetivo", r"\bpotencial\b",
                  r"\bpuede (seguir )?subir", r"\bve un\b", r"\bsitu(an|a)\b", r"\bprobabilidad",
                  r"\balcanzar", r"\besper", r"\bpodria", r"\bpodrian", r"\bdispararse", r"\brecuperar hasta"],
    "opinion": [r"\bmerece la pena\b", r"\bopina", r"\brecomend", r"\bcreemos\b", r"\bcree que", r"\banalistas?\b", r"\bconfian\b",
                r"\bconvence", r"\boportunidad de", r"\bbuen momento", r"\bencumbra", r"\bzona clave",
                r"\bpeligro", r"\bnecesario pero", r"\bdeberia", r"\bdeberian", r"\binfravalorad", r"\bsobrevalorad"],
    "hecho": [r"\bcompr", r"\bvend[eo]\b", r"\binvierte", r"\binvierten\b", r"\bfirma", r"\blanz", r"\boferta",
              r"\bopa\b", r"\bcanje", r"\banuncia", r"\bpublica", r"\bdimit", r"\bdestituy", r"\bbeneficio",
              r"\bperdidas\b", r"\bresultados", r"\bgana\b", r"\bcondenan", r"\bmulta", r"\bsancion", r"\bdemanda",
              r"\badquier", r"\brefuerza", r"\brebaja", r"\brenueva", r"\bllevara", r"\baprovech",
              r"\bcoloca\b", r"\bsuma\b"],
}


@dataclass(frozen=True)
class Noticia:
    ticker: str
    fecha: date
    titular: str
    fuente: str
    url: str
    tipo: str


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y con espacios simples. Sirve para comparar textos."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes.lower()).strip()


def clasificar(titular: str) -> str:
    t = normalizar(titular)
    for tipo in ("cotizacion", "prevision", "opinion", "hecho"):
        if any(re.search(p, t) for p in PATRONES[tipo]):
            return tipo
    return "sin_clasificar"


def cargar_manuales(ruta: Path) -> dict[str, str]:
    """Correcciones a mano: titular -> tipo. Tienen prioridad sobre las reglas."""
    if not ruta.exists():
        return {}
    with ruta.open(encoding="utf-8", newline="") as f:
        return {normalizar(r["titular"]): r["tipo"] for r in csv.DictReader(f) if r.get("tipo") in TIPOS}


def tipo_final(titular: str, manuales: dict[str, str]) -> str:
    return manuales.get(normalizar(titular)) or clasificar(titular)


def parsear_rss(xml_bytes: bytes, ticker: str) -> list[Noticia]:
    raiz = ET.fromstring(xml_bytes)
    salida = []
    for item in raiz.iter("item"):
        titulo = (item.findtext("title") or "").strip()
        url = (item.findtext("link") or "").strip()
        fecha_txt = (item.findtext("pubDate") or "").strip()
        fuente_el = item.find("source")
        fuente = (fuente_el.text or "").strip() if fuente_el is not None else ""
        # Google News añade " - Fuente" al final del titular
        if fuente and titulo.endswith(" - " + fuente):
            titulo = titulo[: -len(" - " + fuente)]
        elif not fuente and " - " in titulo:
            titulo, fuente = titulo.rsplit(" - ", 1)
        if not titulo or not fecha_txt:
            continue
        fecha = parsedate_to_datetime(fecha_txt).astimezone(MADRID).date()
        salida.append(Noticia(ticker, fecha, titulo.strip(), fuente.strip(), url, clasificar(titulo)))
    return salida


def url_busqueda(nombre: str) -> str:
    q = urllib.parse.quote(f"{nombre} bolsa")
    return f"https://news.google.com/rss/search?q={q}&hl=es&gl=ES&ceid=ES:es"


def _abrir(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def descargar(ticker: str, nombre: str, reintentos: int = 3, pausa: float = 5.0) -> list[Noticia]:
    for intento in range(reintentos):
        try:
            return parsear_rss(_abrir(url_busqueda(nombre)), ticker)
        except urllib.error.HTTPError as e:
            if e.code != 429 or intento == reintentos - 1:
                raise
            time.sleep(pausa * (intento + 1))
    return []


def _clave(n: Noticia) -> tuple[str, str]:
    return (n.ticker, normalizar(n.titular))


def fusionar(existentes: list[Noticia], nuevas: list[Noticia]) -> list[Noticia]:
    """Añade las nuevas sin repetir titulares ya guardados para el mismo valor."""
    vistos = {_clave(n) for n in existentes}
    salida = list(existentes)
    for n in nuevas:
        if _clave(n) not in vistos:
            vistos.add(_clave(n))
            salida.append(n)
    return sorted(salida, key=lambda n: (n.ticker, n.fecha))


def cargar(ruta: Path) -> list[Noticia]:
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8", newline="") as f:
        return [
            Noticia(r["ticker"], date.fromisoformat(r["fecha"]), r["titular"], r["fuente"], r["url"], r["tipo"])
            for r in csv.DictReader(f)
        ]


def guardar(ruta: Path, noticias: list[Noticia]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        for n in noticias:
            fila = asdict(n)
            fila["fecha"] = n.fecha.isoformat()
            w.writerow(fila)


def main(catalogo_csv: Path, ruta_noticias: Path, ruta_manuales: Path, pausa: float = 2.0) -> None:
    import pandas as pd

    catalogo = pd.read_csv(catalogo_csv, dtype=str).fillna("")
    nuevas: list[Noticia] = []
    for _, fila in catalogo.iterrows():
        try:
            nuevas += descargar(fila["ticker"], fila["nombre"])
        except Exception as e:  # una empresa que falla no para a las demás
            print(f"{fila['ticker']}: {e}", file=sys.stderr)
        time.sleep(pausa)
    manuales = cargar_manuales(ruta_manuales)
    todas = fusionar(cargar(ruta_noticias), nuevas)
    todas = [replace(n, tipo=tipo_final(n.titular, manuales)) for n in todas]
    guardar(ruta_noticias, todas)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
