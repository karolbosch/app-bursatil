"""Asistente de consultas sobre noticias e impacto histórico.

No ejecuta operaciones ni recomienda valores. Responde con datos guardados y avisa de sus límites.
"""
from __future__ import annotations

import re

import pandas as pd

import noticias as nt
from impacto import MINIMO_CASOS, VENTANAS

RECHAZO = (
    "No puedo decirte qué comprar, vender ni cuándo hacerlo: eso sería asesoramiento personal "
    "de inversión. Sí puedo mostrarte qué pasó en el pasado tras noticias concretas. "
    "Para decidir, consulta a un asesor financiero autorizado."
)
PATRON_RECOMENDACION = re.compile(
    r"\b(comprar|compro|vender|vendo|invertir|invierto|recomend\w*|recomiend\w*|mejores?|debo|conviene)\b"
)
PATRON_IMPACTO = re.compile(r"\b(impacto|reaccion\w*|subio|subido|bajo|bajado|tras|despues|cayo|sube|baja)\b")


def _buscar_empresa(texto: str, catalogo: pd.DataFrame) -> tuple[str, str] | None:
    for _, f in catalogo.iterrows():
        claves = {f["ticker"].lower(), nt.normalizar(f["nombre"])}
        claves |= {nt.normalizar(p) for p in f["nombre"].split() if len(p) > 3}
        for c in claves:
            if re.search(rf"\b{re.escape(c)}\b", texto):
                return f["ticker"], f["nombre"]
    return None


def _lista_noticias(ticker: str, nombre: str, noticias: list[nt.Noticia]) -> str:
    propias = sorted((n for n in noticias if n.ticker == ticker), key=lambda n: n.fecha, reverse=True)
    if not propias:
        return f"No tengo noticias guardadas de {nombre}."
    lineas = [f"Últimas noticias de {nombre} (fecha · tipo · fuente):"]
    for n in propias[:5]:
        lineas.append(f"- {n.fecha.isoformat()} · {n.tipo} · {n.fuente or 'sin fuente'}: {n.titular}")
    lineas.append("El tipo es una clasificación automática por palabras clave; puede equivocarse.")
    return "\n".join(lineas)


def _impacto_empresa(ticker: str, nombre: str, impactos_df: pd.DataFrame | None) -> str:
    if impactos_df is None or impactos_df.empty:
        return f"Todavía no hay datos de impacto para {nombre}."
    sub = impactos_df[impactos_df["ticker"] == ticker]
    if sub.empty:
        return f"No hay noticias de {nombre} con precio disponible para medir su impacto."
    lineas = [f"Movimiento medio de {nombre} frente al índice tras sus noticias ({len(sub)} noticias):"]
    for k in VENTANAS:
        v = pd.to_numeric(sub[f"anormal_{k}"], errors="coerce").dropna()
        if v.empty:
            lineas.append(f"- {k} sesiones: sin datos suficientes.")
            continue
        aviso = "" if len(v) >= MINIMO_CASOS else f" (pocos casos, menos de {MINIMO_CASOS})"
        lineas.append(f"- {k} sesiones: {v.mean():+.2%} de media, {int((v > 0).sum())} de {len(v)} veces por encima del índice{aviso}.")
    lineas.append("Esto muestra asociación en el pasado, no causa. No predice lo que pasará.")
    return "\n".join(lineas)


def responder(pregunta: str, catalogo: pd.DataFrame, noticias: list[nt.Noticia],
              impactos_df: pd.DataFrame | None = None) -> str:
    texto = nt.normalizar(pregunta)
    if PATRON_RECOMENDACION.search(texto):
        return RECHAZO
    empresa = _buscar_empresa(texto, catalogo)
    if empresa is None:
        nombres = ", ".join(catalogo["nombre"])
        return f"No reconozco la empresa. Puedo hablar de estas: {nombres}; por ejemplo, «noticias de Santander»."
    ticker, nombre = empresa
    if PATRON_IMPACTO.search(texto):
        return _impacto_empresa(ticker, nombre, impactos_df)
    return _lista_noticias(ticker, nombre, noticias)
