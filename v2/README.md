# App bursátil · v2

Plataforma personal de análisis e inversión, construida por fases a partir de la especificación original.
Uso personal. No es asesoramiento financiero: la app muestra datos, cálculos e histórico, y no recomienda comprar ni vender.

## Estado de las fases

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Cartera, riesgo e indicadores técnicos | Hecha y revisada |
| 2 | Catálogo de instrumentos y universo | Universo parcial: 35 valores del Ibex 35 con ticker verificado. Faltan ISIN, sector y un segundo índice para llegar a 50 |
| 3 | Motores de corto, medio y largo plazo | Hecha; revisión de diseño pendiente |
| 4 | Backtesting sin anticipación y paper trading | Hecha y revisada |
| 5 | Noticias por empresa, impacto y asistente | Hecha; interfaz en borrador |
| 6 | Servidor IONOS, base de datos y alertas | Pendiente |

## Módulos

- `tecnico.py`, `riesgo.py`: indicadores y métricas de riesgo.
- `cartera.py`, `informe.py`: posiciones, efectivo, rentabilidad y XIRR.
- `catalogo.py`: validación del catálogo de instrumentos.
- `motores.py`: puntuaciones de corto, medio y largo plazo.
- `backtest.py`: simulación sin anticipación (decisión al cierre de t, ejecución al cierre de t+1) y simulador paper.
- `noticias.py`: descarga de Google News por empresa, clasificación (hecho, previsión, opinión, cotización) y correcciones manuales.
- `impacto.py`: rendimiento tras cada noticia a 1, 3 y 5 sesiones, frente al índice de su mercado.
- `explicar.py`: movimientos de 3 % o más con noticias publicadas antes o el mismo día (nunca posteriores), noticias de los últimos 7 días e historial por tipo. Solo muestra coincidencias; no atribuye causas ni predice dirección.
- `asistente.py`: consultas sobre noticias e impacto. No ejecuta operaciones.
- `pantalla.py`: genera la pantalla estática de noticias e impacto (borrador, sin publicar).

## Pruebas

```bash
cd v2
python3 -m pytest -q pruebas
```

Hay 92 pruebas. La de descarga usa un RSS de muestra; la descarga real se ha comprobado aparte.

## Datos

- `datos/catalogo.csv`: los 35 valores del Ibex 35. Cada ticker tiene cotización real comprobada. ISIN, sector, capitalización, KID y disponibilidad para residentes en España están pendientes.
- `datos/noticias_empresas.csv`: titulares descargados, con fuente y enlace.
- `datos/tipos_manuales.csv`: correcciones a mano del tipo de una noticia. Tienen prioridad sobre las reglas.
- `datos/cartera_prueba.csv`: cartera ficticia, solo para probar los cálculos.

## Limitaciones conocidas

- Los precios vienen de Yahoo Finance de forma gratuita: pueden tener huecos o ajustes que no son los del mercado.
- La clasificación de noticias es por palabras clave y puede equivocarse.
- Con pocas noticias por valor, las estadísticas de impacto no son concluyentes. La app lo indica.
- Las cifras de backtesting pasadas no garantizan resultados futuros.
