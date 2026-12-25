"""Página de inicio sencilla para aprender: simulador, cambios de la semana y glosario."""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import pandas as pd

import noticias as nt
import simulador

GLOSARIO = [
    ("Acción", "Una parte pequeña de una empresa. Si tienes acciones, tienes una parte de esa empresa."),
    ("Cotización o precio", "Lo que cuesta hoy una acción. Cambia durante el día."),
    ("Ibex 35", "El índice con las 35 empresas más grandes de la bolsa española. Sirve para comparar."),
    ("Subida y bajada", "Cuando el precio sube o baja respecto a un día anterior. En esta página, verde sube y rojo baja."),
    ("Cierre", "El precio al final de la sesión de bolsa de ese día."),
    ("Comisión", "Lo que cobra el broker por cada compra o venta. Aquí se aplica un 0,1 %."),
    ("Hecho relevante", "Una comunicación oficial de la empresa a la CNMV, como resultados o un dividendo."),
    ("Dividendo", "Dinero que una empresa reparte entre sus accionistas."),
    ("Rentabilidad", "Cuánto ha ganado o perdido una inversión, en porcentaje."),
    ("Volatilidad", "Cuánto sube y baja el precio. Más volatilidad significa cambios más bruscos."),
]


def _cambio_semana(serie: pd.Series, hasta: date) -> float | None:
    s = serie[serie.index.date <= hasta].dropna()
    if len(s) < 6:
        return None
    return float(s.iloc[-1] / s.iloc[-6] - 1)


def _clase(x: float | None) -> str:
    if x is None:
        return ""
    return "sube" if x > 0 else "baja"


def _pct(x: float) -> str:
    return f"{abs(x) * 100:.1f}".replace(".", ",") + " %"


def generar(catalogo: pd.DataFrame, noticias: list[nt.Noticia], precios: dict[str, pd.Series],
            indice: pd.Series, ops: pd.DataFrame, hasta: date, capital=simulador.CAPITAL,
            detalles: dict[str, str] | None = None,
            conclusiones: dict[str, str] | None = None) -> str:
    detalles = detalles or {}
    conclusiones = conclusiones or {}
    r = simulador.ejecutar(ops, precios, hasta)
    valor = simulador.valor(r, precios, hasta)
    ganancia = valor - capital
    ref = simulador.comparacion_indice(r, indice, hasta)
    if not r.registro:
        resumen_sim = ("<p>Todavía no tienes operaciones. Añade una compra en el archivo "
                       "<code>datos/operaciones_simuladas.csv</code> para empezar.</p>")
    else:
        resumen_sim = (
            f"<p>Valor actual: <strong>{valor:,.2f} €</strong> (empezaste con {capital:,.0f} €).</p>"
            f"<p class='{_clase(ganancia)}'>Ganancia o pérdida: {ganancia:+,.2f} €.</p>"
            + (f"<p>Si hubieras puesto los {capital:,.0f} € en el Ibex 35 desde la primera operación, "
               f"tendrías {ref:,.2f} €.</p>" if ref else "")
        )
        filas = "".join(
            f"<tr><td>{x['fecha']}</td><td>{html.escape(x['ticker'])}</td><td>{x['tipo']}</td>"
            f"<td>{x['importe']:,.2f} €</td></tr>" for x in r.registro)
        resumen_sim += ("<table><thead><tr><th>Fecha</th><th>Empresa</th><th>Operación</th><th>Importe</th></tr>"
                        f"</thead><tbody>{filas}</tbody></table>")
    avisos = "".join(f"<li>{html.escape(a)}</li>" for a in r.avisos)
    if avisos:
        resumen_sim += f"<p><strong>Avisos:</strong></p><ul>{avisos}</ul>"

    filas_sube, filas_baja, sin_datos = [], [], []
    for _, f in catalogo.iterrows():
        t = f["ticker"]
        cambio = _cambio_semana(precios[t], hasta) if t in precios else None
        n = len([x for x in noticias if x.ticker == t and 0 <= (hasta - x.fecha).days <= 7])
        enlace = f"<td><a href='#{t.replace('.', '-')}'>{html.escape(f['nombre'])}</a></td>"
        if cambio is None:
            sin_datos.append(f"<tr>{enlace}<td>sin datos</td><td>{n}</td></tr>")
            continue
        celda = f"<span class='{_clase(cambio)}'>{'+' if cambio > 0 else '−'}{_pct(cambio)}</span>"
        fila = (cambio, f"<tr>{enlace}<td>{celda}</td><td>{n}</td></tr>")
        (filas_sube if cambio > 0 else filas_baja).append(fila)
    filas_sube.sort(key=lambda x: -x[0])
    filas_baja.sort(key=lambda x: x[0])
    cabecera = "<thead><tr><th>Empresa</th><th>Cambio en la semana</th><th>Noticias</th></tr></thead>"
    tabla_sube = "<table>" + cabecera + "<tbody>" + "".join(x[1] for x in filas_sube) + "</tbody></table>"
    tabla_baja = "<table>" + cabecera + "<tbody>" + "".join(x[1] for x in filas_baja) + "</tbody></table>"
    tabla_sin = ("<table>" + cabecera + "<tbody>" + "".join(sin_datos) + "</tbody></table>") if sin_datos else ""

    bloques = "".join(
        f"<details id='{f['ticker'].replace('.', '-')}'><summary><strong>{html.escape(f['nombre'])}</strong></summary>"
        f"<div class='bloque'>{conclusiones.get(f['ticker'], '')}{detalles.get(f['ticker'], '<p>Sin datos.</p>')}</div></details>"
        for _, f in catalogo.iterrows())
    glosario = "".join(f"<li><strong>{html.escape(a)}:</strong> {html.escape(b)}</li>" for a, b in GLOSARIO)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Aprender bolsa paso a paso</title>
<style>
body{{font-family:system-ui,sans-serif;line-height:1.5;margin:0}}
main{{max-width:760px;margin:0 auto;padding:16px}}
section{{margin:20px 0;padding:12px 16px;border:1px solid #d0d7de;border-radius:10px}}
.pestanas{{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}}
.pestanas button{{padding:8px 12px;border:1px solid #9aa0a6;border-radius:8px;background:none;color:inherit;font-size:15px;cursor:pointer}}
.pestanas button.activa{{background:#3b6fb6;color:#fff;border-color:#3b6fb6}}
.panel{{display:none}} .panel.activo{{display:block}}
table{{width:100%;border-collapse:collapse;font-size:15px}}
th,td{{text-align:left;padding:6px;border-bottom:1px solid #e5e7eb}}
.sube{{color:#13703a;font-weight:600}} .baja{{color:#b42318;font-weight:600}}
@media (prefers-color-scheme: dark){{.sube{{color:#6fd392}} .baja{{color:#ff8a80}}}}
</style></head>
<body><main>
<h1>Aprender bolsa paso a paso</h1>
<p>Datos hasta el {hasta.isoformat()}. Es información para aprender, no un consejo de compra ni de venta.</p>
<nav class='pestanas' role='tablist'>
<button role='tab' class='activa' data-tab='t-inicio'>Inicio</button>
<button role='tab' data-tab='t-empresas'>Empresas</button>
<button role='tab' data-tab='t-simulador'>Mi simulador</button>
<button role='tab' data-tab='t-glosario'>Palabras básicas</button>
</nav>
<div class='panel activo' id='t-inicio'>
<section><h2>Esta semana</h2>
<p>Qué se ha movido en las últimas cinco sesiones. Solo describe el movimiento, no dice si es bueno o malo.</p>
<h3>Han subido ({len(filas_sube)})</h3>
{tabla_sube}
<h3>Han bajado ({len(filas_baja)})</h3>
{tabla_baja}
{('<h3>Sin datos</h3>' + tabla_sin) if sin_datos else ''}
</section></div>
<div class='panel' id='t-empresas'>
<section><h2>Detalle por empresa</h2>
<p>Pulsa una empresa para ver su gráfico, sus noticias recientes y lo que pasó antes en casos parecidos.</p>
{bloques}</section></div>
<div class='panel' id='t-simulador'>
<section><h2>Mi simulador</h2>
<p>Dinero simulado, sin riesgo real. Tú decides cada compra y cada venta en el archivo <code>datos/operaciones_simuladas.csv</code>, y aquí ves qué habría pasado con tu inversión.</p>
{resumen_sim}</section></div>
<div class='panel' id='t-glosario'>
<section><h2>Palabras básicas</h2><ul>{glosario}</ul></section></div>
</main>
<script>
function mostrar(id){{document.querySelectorAll('.panel').forEach(function(p){{p.classList.toggle('activo',p.id===id);}});document.querySelectorAll('.pestanas button').forEach(function(b){{b.classList.toggle('activa',b.dataset.tab===id);}});}}
document.querySelectorAll('.pestanas button').forEach(function(b){{b.addEventListener('click',function(){{mostrar(b.dataset.tab);window.scrollTo(0,0);}});}});
function abrirDestino(){{var d=location.hash&&document.querySelector(location.hash);if(d&&d.tagName==='DETAILS'){{mostrar('t-empresas');d.open=true;d.scrollIntoView();}}}}
window.addEventListener('hashchange',abrirDestino);abrirDestino();
</script></body></html>
"""
