#!/usr/bin/env python3
"""Mise en forme de l'historique HA en séries temporelles régulières (heure locale).

Usage : python3 -I scripts/analysis.py data/history_XXX.json
Produit data/timeseries_1min.parquet|csv utilisable pour les analyses et graphiques.
"""
import json, sys
from pathlib import Path
import pandas as pd

TZ = "Europe/Paris"
ZONES = {"salon": "Salon", "ch_amis": "Amis", "ch_mae": "Maé", "bureau": "Lou(bureau)", "ch_parents": "Parents"}


def step_series(points, value):
    idx, vals = [], []
    for p in points:
        idx.append(pd.Timestamp(p["last_changed"]))
        vals.append(value(p))
    s = pd.Series(vals, index=pd.DatetimeIndex(idx)).sort_index()
    return s[~s.index.duplicated(keep="last")]


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def build(path):
    H = json.load(open(path))
    cols = {}
    for z, label in ZONES.items():
        c = H.get(f"climate.{z}", [])
        cols[f"T_{label}"] = step_series(c, lambda p: num(p.get("attributes", {}).get("current_temperature")))
        cols[f"SP_{label}"] = step_series(c, lambda p: num(p.get("attributes", {}).get("temperature")))
        cols[f"act_{label}"] = step_series(c, lambda p: 1.0 if p.get("attributes", {}).get("hvac_action") == "heating" else (0.0 if p["state"] != "unavailable" else float("nan")))
        cols[f"on_{label}"] = step_series(c, lambda p: {"heat": 1.0, "off": 0.0}.get(p["state"], float("nan")))
        d = H.get(f"binary_sensor.{z}_air_demand", [])
        cols[f"dem_{label}"] = step_series(d, lambda p: {"on": 1.0, "off": 0.0}.get(p["state"], float("nan")))
    cols["PAPP_VA"] = step_series(H["sensor.0x00158d000638db56_papp"], lambda p: num(p["state"]))
    cols["IINST_A"] = step_series(H["sensor.0x00158d000638db56_iinst"], lambda p: num(p["state"]))
    cols["Text_meteo"] = step_series(H["sensor.gallargues_le_montueux_temperature"], lambda p: num(p["state"]))
    cols["Text_terrasse"] = step_series(H["sensor.temperature_terrasse_temperature"], lambda p: num(p["state"]))
    qa = {"standard": 0, "power": 1, "silence": 2, "minimum": 3, "maximum": 4}
    cols["qadapt"] = step_series(H["select.airzone_system_q_adapt"], lambda p: qa.get(p["state"], float("nan")))

    start = min(s.index.min() for s in cols.values() if len(s))
    end = max(s.index.max() for s in cols.values() if len(s))
    grid = pd.date_range(start.ceil("min"), end.floor("min"), freq="1min")
    df = pd.DataFrame({k: s.reindex(s.index.union(grid)).ffill().reindex(grid) for k, s in cols.items()})
    # PAPP : moyenne sur la minute plutôt que dernier échantillon
    p = cols["PAPP_VA"]
    df["PAPP_VA"] = p.resample("1min").mean().reindex(grid).interpolate(limit=5)
    df.index = df.index.tz_convert(TZ)
    labels = list(ZONES.values())
    df["n_dem"] = df[[f"dem_{l}" for l in labels]].sum(axis=1, min_count=1)
    df["n_act"] = df[[f"act_{l}" for l in labels]].sum(axis=1, min_count=1)
    return df


if __name__ == "__main__":
    src = Path(sys.argv[1])
    df = build(src)
    out = src.parent / "timeseries_1min.csv"
    df.to_csv(out)
    print(out, df.shape, df.index.min(), df.index.max())
