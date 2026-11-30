#!/usr/bin/env python3
"""Export (lecture seule) de l'historique Home Assistant utile au diagnostic PAC.

Usage : python3 -I scripts/fetch_history.py [debut_iso] [fin_iso]
Lit HA_URL / HA_TOKEN dans .env. Écrit data/history_<debut>_<fin>.json et data/logbook_*.json
"""
import json, os, sys, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for line in (ROOT / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())
TOKEN = os.environ["HA_TOKEN"]


def pick_url():
    """Adresse locale si joignable, sinon adresse externe HTTPS (HA_URL_EXT, ex. Nabu Casa)."""
    for key in ("HA_URL", "HA_URL_EXT"):
        url = os.environ.get(key, "").strip().rstrip("/")
        if not url or (key == "HA_URL_EXT" and not url.startswith("https://")):
            continue
        try:
            req = urllib.request.Request(url + "/api/", headers={"Authorization": "Bearer " + TOKEN})
            urllib.request.urlopen(req, timeout=4)
            return url
        except Exception:
            continue
    raise SystemExit("Home Assistant injoignable (ni HA_URL ni HA_URL_EXT en HTTPS)")


URL = pick_url()

ENTITIES = [
    # zones Airzone (bureau = zone 3 « Ch. Lou » côté API)
    "climate.salon", "climate.ch_amis", "climate.ch_mae", "climate.bureau", "climate.ch_parents",
    "binary_sensor.salon_air_demand", "binary_sensor.ch_amis_air_demand", "binary_sensor.ch_mae_air_demand",
    "binary_sensor.bureau_air_demand", "binary_sensor.ch_parents_air_demand",
    "binary_sensor.system_1_problem", "binary_sensor.salon_problem",
    "select.airzone_system_q_adapt", "select.airzone_salon_mode",
    "switch.airzone_salon", "switch.airzone_bureau", "switch.airzone_chambre_damis",
    "switch.airzone_chambre_mae", "switch.airzone_chambre_parentale",
    # électricité (Linky, maison entière)
    "sensor.0x00158d000638db56_papp", "sensor.0x00158d000638db56_iinst", "sensor.zlinky_hchp", "sensor.zlinky_hchc",
    # extérieur
    "sensor.gallargues_le_montueux_temperature", "sensor.temperature_terrasse_temperature",
    "sensor.temperature_terrasse_humidity",
    # contexte
    "automation.chauffage",
]


def get(path):
    req = urllib.request.Request(URL + path, headers={"Authorization": "Bearer " + TOKEN})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def main():
    start = sys.argv[1] if len(sys.argv) > 1 else "2026-11-19T00:00:00+01:00"
    end = sys.argv[2] if len(sys.argv) > 2 else "2026-11-30T00:00:00+01:00"
    q = urllib.parse.urlencode({"filter_entity_id": ",".join(ENTITIES), "end_time": end})
    hist = get(f"/api/history/period/{urllib.parse.quote(start)}?{q}")
    out = {h[0]["entity_id"]: h for h in hist if h}
    tag = f"{start[:10]}_{end[:10]}"
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / f"history_{tag}.json").write_text(json.dumps(out, ensure_ascii=False))
    lb = get(f"/api/logbook/{urllib.parse.quote(start)}?" + urllib.parse.urlencode({"end_time": end}))
    (ROOT / "data" / f"logbook_{tag}.json").write_text(json.dumps(lb, ensure_ascii=False))
    for e in ENTITIES:
        print(f"{e:50s} {len(out.get(e, [])):6d} points")
    print("logbook:", len(lb), "entrées")


if __name__ == "__main__":
    main()
