#!/usr/bin/env python3
"""Relevé en LECTURE SEULE de l'Airzone : API REST (/hvac) + Modbus TCP FC03.

- Une seule connexion TCP Modbus, lectures groupées (25 regs système, 14 par zone).
- Aucune fonction d'écriture n'est implémentée dans ce fichier.
- Sortie : JSON horodaté dans ./snapshots/ + affichage texte.
"""
import json, socket, struct, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

IP = "192.168.1.32"
UNIT = 1
ZONES = [1, 2, 3, 4, 6]
OUT = Path(__file__).resolve().parent.parent / "data" / "snapshots"


def recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connexion fermée")
        buf += chunk
    return buf


def read_holding(s, tid, address, count):
    """Modbus FC03 (Read Holding Registers) - lecture seule."""
    req = struct.pack(">HHHBBHH", tid, 0, 6, UNIT, 3, address, count)
    s.sendall(req)
    hdr = recv_exact(s, 7)
    rtid, proto, length, unit = struct.unpack(">HHHB", hdr)
    pdu = recv_exact(s, length - 1)
    if rtid != tid:
        raise ValueError(f"transaction id {rtid} != {tid}")
    if pdu[0] & 0x80:
        raise ValueError(f"exception Modbus code {pdu[1]}")
    nbytes = pdu[1]
    return list(struct.unpack(f">{nbytes // 2}H", pdu[2:2 + nbytes]))


def modbus_dump():
    res = {}
    with socket.create_connection((IP, 502), timeout=3) as s:
        tid = 1
        for zone in [0] + ZONES:
            n = 25 if zone == 0 else 14
            try:
                res[zone] = read_holding(s, tid, zone * 256, n)
            except Exception as e:
                res[zone] = f"ERREUR: {e}"
            tid += 1
            time.sleep(0.1)
    return res


def rest_dump():
    req = urllib.request.Request(
        f"http://{IP}:3000/api/v1/hvac",
        data=json.dumps({"systemID": 1, "zoneID": 0}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


def main():
    ts = datetime.now(timezone.utc).astimezone()
    rest = rest_dump()
    mb = modbus_dump()
    snap = {"timestamp": ts.isoformat(), "rest": rest,
            "modbus": {str(k): v for k, v in mb.items()}}
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"snap_{ts:%Y%m%d_%H%M%S}.json"
    f.write_text(json.dumps(snap, indent=1, ensure_ascii=False))

    print(f"# {ts:%Y-%m-%d %H:%M:%S}  -> {f}")
    print("\n## REST")
    for z in rest.get("data", []):
        print(f"z{z.get('zoneID')} {z.get('name','?'):12s} T={z.get('roomTemp')} "
              f"SP={z.get('setpoint')} air={z.get('air_demand')} heat={z.get('heat_demand')} "
              f"mode={z.get('mode')} speed={z.get('speed')} HR={z.get('humidity')} err={z.get('errors')}")
    print("\n## Modbus")
    for zone, regs in mb.items():
        if isinstance(regs, str):
            print(f"zone {zone}: {regs}")
            continue
        print(f"zone {zone}: " + " ".join(f"R{i:02d}={v:04X}" for i, v in enumerate(regs)))


if __name__ == "__main__":
    sys.exit(main())
