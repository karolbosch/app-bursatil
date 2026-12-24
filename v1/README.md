# App bursátil, versión 1

Modelo sencillo y explicable que predice si el índice sube, baja o queda neutral en la siguiente sesión, usando **precios recientes y titulares de noticias**. Su objetivo es medir si la predicción acierta más que dos referencias simples. No es una recomendación de compra ni de venta.

## Instalación
```bash
pip install pandas pyyaml yfinance pytest
cd v1
python3 -m pytest -q tests      # pruebas
```

## Uso diario
| Cuándo (hora de Madrid) | Comando | Qué hace |
|---|---|---|
| Cada 2 horas, 7:00 a 22:00 | `python main.py recoger` | Guarda noticias nuevas |
| Días laborables, 08:30 | `python main.py predecir` | Registra la predicción de la sesión (no se puede editar) |
| Días laborables, 09:30 | `python main.py evaluar` | Compara con el cierre real y guarda el resultado |
| Día 1 de cada mes | `python main.py mensual` | Resumen de aciertos frente a referencias |

Puedes programarlos con el Programador de tareas de Windows o con cron en Linux.

## Archivos
- `config.yaml`: parámetros del modelo. **Congelados** entre revisiones.
- `datos/noticias.csv`: archivo de titulares con fecha y enlace.
- `datos/predicciones.csv`: cada predicción con su explicación y su huella digital. Solo se añaden filas.
- `datos/resultados.csv`: resultado de cada predicción evaluada, con las referencias.
- `CAMBIOS.md`: historial de versiones y motivo de cada cambio.

## Cómo se decide
- **Momentum:** si el índice subió más de un 0,3 % ayer, suma +1; si bajó más de un 0,3 %, suma −1.
- **Noticias:** cada titular suma +1 si tiene palabras positivas del léxico, −1 si tiene negativas, y 0 en otro caso. Se toma la media.
- **Puntuación:** 0,5 × momentum + 0,5 × tono. Si supera 0,5, "sube"; si baja de −0,5, "baja"; si no, "neutral".

## Limitaciones que conviene recordar
- **El léxico es tosco.** Una palabra no capta ironía ni contexto. Por eso la versión 1 sirve para medir, no para entender a fondo.
- **Las explicaciones son correlaciones.** "Subió con estos titulares" no significa que los titulares causaran el movimiento.
- **Las noticias de Google News son un feed público.** Su disponibilidad y su formato pueden cambiar.
- **No hay calendario de festivos.** Si el mercado está cerrado, la evaluación usa la primera sesión posterior.
- **Hace falta muestra.** Con menos de 100 predicciones evaluadas, los resultados no son concluyentes.
- **La revisión mensual es la única vía de cambio.** Si se cambia algo fuera de ella, la comparación deja de valer.
