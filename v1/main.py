"""Versión 1: recoge noticias, predice la sesión siguiente y comprueba resultados.

Comandos:
  python main.py recoger     # guarda noticias nuevas (ejecutar varias veces al día)
  python main.py predecir    # registra la predicción de la próxima sesión (antes de la apertura)
  python main.py evaluar     # compara predicciones pasadas con el cierre real
  python main.py mensual     # resumen de aciertos frente a referencias
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

import core

BASE = Path(__file__).parent
CONFIG = BASE / "config.yaml"
CAMBIOS = BASE / "CAMBIOS.md"


def load_cfg() -> dict:
    with CONFIG.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def fetch_prices(ticker: str) -> pd.Series:
    import yfinance as yf

    raw = yf.download(ticker, period="5y", auto_adjust=True, progress=False)
    close = raw["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = close.dropna()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close.sort_index()


def cmd_recoger(cfg: dict, _args) -> None:
    for nombre, ind in cfg["indices"].items():
        try:
            items = core.fetch_news(ind["noticias_url"])
        except Exception as e:  # red o formato: se registra y se sigue
            print(f"{nombre}: error al leer noticias: {e}")
            continue
        n = core.save_news(nombre, items)
        print(f"{nombre}: {len(items)} en el feed, {n} nuevas guardadas")


def cmd_predecir(cfg: dict, _args) -> None:
    ahora = core.now_utc()
    for nombre, ind in cfg["indices"].items():
        zona = ZoneInfo(ind["zona_horaria"])
        hora_corte = cfg["reglas"]["hora_corte"]
        h, m = map(int, hora_corte.split(":"))
        local_now = datetime.now(zona)
        corte_local = local_now.replace(hour=h, minute=m, second=0, microsecond=0)
        corte_utc = pd.Timestamp(corte_local).tz_convert("UTC")
        # La sesión que se predice es la siguiente a la última fecha de precios disponible
        precios = fetch_prices(ind["ticker"])
        ultimo = precios.index[-1]
        # Se ejecuta antes de la apertura: la sesión objetivo es hoy si es laborable,
        # si no, el siguiente día laborable.
        hoy = pd.Timestamp(local_now.date())
        objetivo = hoy if hoy.weekday() < 5 else core.next_business_day(hoy)
        if objetivo <= ultimo:
            objetivo = core.next_business_day(ultimo)
        ret_ayer = float(precios.pct_change().iloc[-1])
        news = core.load_news(nombre)
        ventana = news[(news["publicado_utc"] <= corte_utc) &
                       (news["publicado_utc"] >= corte_utc - pd.Timedelta(hours=24))]
        titulares = ventana["titular"].tolist()
        res = core.predict(ret_ayer, titulares, cfg)
        explicacion = (
            f"Momentum {res['momentum']:+d} (movimiento de ayer {ret_ayer:+.2%}); "
            f"tono de noticias {res['tono_noticias']:+.2f} con {len(titulares)} titulares"
        )
        row = {
            "id": f"{nombre}-{objetivo.date()}",
            "indice": nombre,
            "version": cfg["version"],
            "creada_utc": ahora.isoformat(),
            "fecha_objetivo": str(objetivo.date()),
            "prevision": res["prevision"],
            "puntuacion": str(res["puntuacion"]),
            "explicacion": explicacion + " | " + " / ".join(
                f"[{d['tono']:+d}] {d['titular']}" for d in res["titulares_usados"][:20]),
            "referencia_repetir_ayer": res["referencia_repetir_ayer"],
            "cierre_previo": f"{float(precios.iloc[-1]):.4f}",
        }
        if core.append_prediction(row):
            print(f"{nombre}: predicción para {objetivo.date()} -> {res['prevision']}")
        else:
            print(f"{nombre}: ya existía predicción para {objetivo.date()}; no se modifica")


def cmd_evaluar(cfg: dict, _args) -> None:
    alterados = core.verify_predictions()
    if alterados:
        sys.exit(f"ATENCIÓN: filas alteradas en predicciones: {alterados}")
    preds = core.load_predictions()
    if preds.empty:
        print("No hay predicciones.")
        return
    evaluadas = set(core.load_outcomes().get("id", pd.Series(dtype=str)).tolist())
    rows = []
    for nombre, ind in cfg["indices"].items():
        precios = fetch_prices(ind["ticker"])
        for _, p in preds[preds["indice"] == nombre].iterrows():
            if p["id"] in evaluadas:
                continue
            # Si la fecha objetivo es festivo sin mercado, se usa la primera sesión posterior.
            fecha_obj = pd.Timestamp(p["fecha_objetivo"])
            posteriores = precios.index[precios.index >= fecha_obj]
            if len(posteriores) == 0:
                continue  # aún no hay cierre de esa sesión
            fecha = posteriores[0]
            prev_close = float(p["cierre_previo"])
            cierre = float(precios.loc[fecha])
            cambio = cierre / prev_close - 1
            real = "sube" if cambio > 0 else "baja" if cambio < 0 else "plano"
            pred = p["prevision"]
            if pred == "neutral":
                acierto = ""
            else:
                acierto = "1" if pred == real else "0"
            rows.append({
                "id": p["id"], "indice": nombre, "fecha_objetivo": p["fecha_objetivo"],
                "prevision": pred, "real": real, "cambio_%": f"{cambio * 100:.3f}",
                "acierto": acierto,
                "referencia_repetir_ayer_acierta": "1" if p["referencia_repetir_ayer"] == real else "0",
                "referencia_siempre_sube_acierta": "1" if real == "sube" else "0",
                "explicacion_del_dia": p["explicacion"],
            })
    if not rows:
        print("Nada nuevo que evaluar.")
        return
    path = core.OUTCOMES
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new_file:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        estado = "ACIERTO" if r["acierto"] == "1" else "FALLO" if r["acierto"] == "0" else "neutral"
        print(f"{r['indice']} {r['fecha_objetivo']}: predijo {r['prevision']}, "
              f"real {r['real']} ({r['cambio_%']}%) -> {estado}")


def cmd_mensual(_cfg: dict, _args) -> None:
    out = core.load_outcomes()
    if out.empty:
        print("Todavía no hay resultados evaluados.")
        return
    for indice, g in out.groupby("indice"):
        scored = g[g["acierto"].isin(["0", "1"])]
        n = len(scored)
        k = int(scored["acierto"].astype(int).sum()) if n else 0
        ref_ayer = int(scored["referencia_repetir_ayer_acierta"].astype(int).sum()) if n else 0
        ref_sube = int(scored["referencia_siempre_sube_acierta"].astype(int).sum()) if n else 0
        print(f"\n{indice}: {n} predicciones de sube/baja")
        if n == 0:
            continue
        print(f"  Aciertos del modelo:       {k}/{n} = {k / n:.1%}")
        print(f"  Referencia repetir ayer:   {ref_ayer}/{n} = {ref_ayer / n:.1%}")
        print(f"  Referencia siempre sube:   {ref_sube}/{n} = {ref_sube / n:.1%}")
        p = core.binomial_p_greater(k, n)
        print(f"  Probabilidad de este resultado por azar: {p:.1%}")
        print("  Con menos de 100 casos, el resultado no es concluyente.")


def cmd_panel(_cfg: dict, _args) -> None:
    import panel

    print(f"Pantalla generada en {panel.build()}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="App bursátil, versión 1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("recoger").set_defaults(func=cmd_recoger)
    sub.add_parser("predecir").set_defaults(func=cmd_predecir)
    sub.add_parser("evaluar").set_defaults(func=cmd_evaluar)
    sub.add_parser("mensual").set_defaults(func=cmd_mensual)
    sub.add_parser("panel").set_defaults(func=cmd_panel)
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    cfg = load_cfg()
    args.func(cfg, args)


if __name__ == "__main__":
    main()
