"""Gráfico de precio en SVG, con marcas en las fechas de las noticias relevantes.

Dibuja la evolución de los últimos dos años (cierre diario). Cada marca es una sesión con
una noticia relevante o un movimiento grande. Verde = subida, rojo = bajada, gris = noticia sin movimiento.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

ANCHO, ALTO, MARGEN = 720, 260, 44


def _sin_zona(s: pd.Series) -> pd.Series:
    if s.index.tz is not None:
        s = s.copy()
        s.index = s.index.tz_localize(None)
    return s.sort_index()


def svg_precio(serie: pd.Series, marcas: list[tuple[date, float | None, str]], hasta: date,
               anos: int = 2) -> str:
    """marcas: (fecha, rendimiento de esa sesión o None, texto corto para el tooltip)."""
    s = _sin_zona(serie)
    inicio = pd.Timestamp(hasta) - pd.DateOffset(years=anos)
    s = s[(s.index >= inicio) & (s.index <= pd.Timestamp(hasta))].dropna()
    if len(s) < 2:
        return "<p>Sin datos de precio suficientes para el gráfico.</p>"
    vmin, vmax = float(s.min()), float(s.max())
    rango = (vmax - vmin) or 1.0
    n = len(s) - 1

    def xy(i, v):
        x = MARGEN + (ANCHO - 2 * MARGEN) * i / n
        y = ALTO - MARGEN + 10 - (ALTO - 2 * MARGEN - 10) * (v - vmin) / rango
        return x, y

    puntos = " ".join(f"{x:.1f},{y:.1f}" for x, y in (xy(i, v) for i, v in enumerate(s.values)))
    pos = {ts.date(): i for i, ts in enumerate(s.index)}
    circulos = []
    for f, rend, texto in marcas:
        # Última sesión en o antes de la fecha de la noticia
        candidatos = [d for d in pos if d <= f]
        if not candidatos:
            continue
        i = pos[max(candidatos)]
        x, y = xy(i, float(s.iloc[i]))
        color = "#9aa0a6" if rend is None else ("#13703a" if rend > 0 else "#b42318")
        circulos.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='5' fill='{color}'>"
                        f"<title>{texto}</title></circle>")
    eje = (f"<text x='{MARGEN}' y='{ALTO - 6}' font-size='11' fill='currentColor'>{s.index[0].strftime('%d/%m/%Y')}</text>"
           f"<text x='{ANCHO - MARGEN}' y='{ALTO - 6}' font-size='11' text-anchor='end' fill='currentColor'>"
           f"{s.index[-1].strftime('%d/%m/%Y')}</text>"
           f"<text x='4' y='16' font-size='11' fill='currentColor'>{vmax:.2f}</text>"
           f"<text x='4' y='{ALTO - MARGEN + 8}' font-size='11' fill='currentColor'>{vmin:.2f}</text>")
    return (f"<svg viewBox='0 0 {ANCHO} {ALTO}' role='img' aria-label='Evolución del precio' "
            f"style='width:100%;height:auto'>"
            f"<polyline points='{puntos}' fill='none' stroke='#3b6fb6' stroke-width='1.6'/>"
            f"{''.join(circulos)}{eje}</svg>"
            f"<p><small>Puntos: verde = día de subida con noticia; rojo = día de bajada con noticia; "
            f"gris = noticia sin movimiento grande.</small></p>")
