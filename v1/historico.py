"""Descarga titulares de los últimos seis meses, por semanas, para estudiar los movimientos.

Solo guarda titulares en datos/noticias.csv (mismo formato que recoger).
No cambia predicciones ni el modelo: es material para estudiar, no una prueba del modelo.
Es idempotente: las semanas ya descargadas se marcan y no se repiten.
"""
from __future__ import annotations

import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import core
import yaml

BASE = Path(__file__).parent
CONFIG = BASE / "config.yaml"
MARCA = core.DATA / "historico_semanas.txt"
MESES = 6


def _semanas(hoy: date, meses: int):
    inicio = hoy - timedelta(days=round(meses * 30.4))
    cursor = inicio
    while cursor < hoy:
        fin = min(cursor + timedelta(days=7), hoy)
        yield cursor, fin
        cursor = fin


def _url_con_fechas(url_base: str, desde: date, hasta: date) -> str:
    """Añade after:/before: a la consulta de Google News."""
    partes = urllib.parse.urlsplit(url_base)
    params = urllib.parse.parse_qs(partes.query, keep_blank_values=True)
    q = params.get("q", [""])[0]
    q = f"{q} after:{desde.isoformat()} before:{hasta.isoformat()}"
    params["q"] = [q]
    return urllib.parse.urlunsplit(partes._replace(query=urllib.parse.urlencode(params, doseq=True, quote_via=urllib.parse.quote)))


def _marcadas() -> set[str]:
    if not MARCA.exists():
        return set()
    return set(MARCA.read_text(encoding="utf-8").split())


def _marcar(clave: str) -> None:
    MARCA.parent.mkdir(parents=True, exist_ok=True)
    with MARCA.open("a", encoding="utf-8") as f:
        f.write(clave + "\n")


def descargar(cfg: dict, hoy: date | None = None) -> int:
    hoy = hoy or date.today()
    hechas = _marcadas()
    total = 0
    for nombre, datos in cfg["indices"].items():
        for desde, hasta in _semanas(hoy, MESES):
            clave = f"{nombre}|{desde.isoformat()}"
            if clave in hechas:
                continue
            url = _url_con_fechas(datos["noticias_url"], desde, hasta)
            try:
                items = core.fetch_news(url)
            except Exception as e:  # red o límite: se reintenta en la siguiente ejecución
                print(f"  {clave}: sin respuesta ({e}); se reintenta después")
                continue
            total += core.save_news(nombre, items)
            _marcar(clave)
            time.sleep(1)  # no saturar el servicio
    return total


def main() -> None:
    with CONFIG.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    nuevos = descargar(cfg)
    print(f"Titulares históricos nuevos guardados: {nuevos}")


if __name__ == "__main__":
    main()
