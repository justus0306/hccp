"""
ThingsBoard: Gesundheitsindex zu Zwei-Signal-Index erweitern
============================================================
Aendert das vorhandene Calculated Field 'Gesundheitsindex' auf ALLEN Filialen so,
dass es Vibration UND Kompressor-Strom kombiniert (beide steigen bei Verschleiss):

  Gesundheit % = ((7 - vib)/5.5 * 0.6 + (14 - strom)/8 * 0.4) * 100

  vib   = Kompressor_Vibration_mm_s   (gesund ~1.5 -> 7 kritisch)
  strom = Kompressor_Strom_A          (gesund ~6   -> 14 kritisch)

Bestehendes Feld wird aktualisiert (gleiche ID -> kein Duplikat).

AUSFUEHREN (lokal):
    $env:TB_USERNAME="..."; $env:TB_PASSWORD="..."
    python tb_health_v2.py
"""

import os
import sys
import json
import requests

BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")
if not USERNAME or not PASSWORD:
    sys.exit("Bitte TB_USERNAME und TB_PASSWORD setzen.")

EXPR = "((7 - vib) / 5.5 * 0.6 + (14 - strom) / 8 * 0.4) * 100"

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "filialen_config.json"), encoding="utf-8") as fh:
    FILIALEN = json.load(fh)["filialen"]

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    session.headers.update({"X-Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"})


def list_cfs(device_id):
    r = session.get(f"{BASE_URL}/api/DEVICE/{device_id}/calculatedFields?pageSize=1000&page=0", timeout=20)
    if r.status_code == 200 and r.text:
        data = r.json()
        items = data.get("data", data) if isinstance(data, dict) else data
        return [c for c in items if (c.get("entityId") or {}).get("id") == device_id]
    return []


def main():
    print("=== Gesundheitsindex -> Zwei-Signal-Index ===")
    login()
    for stadt, fc in FILIALEN.items():
        cfs = list_cfs(fc["device_id"])
        gi = next((c for c in cfs if c.get("name") == "Gesundheitsindex"), None)
        if not gi:
            print(f"  {stadt:10s}: kein 'Gesundheitsindex' gefunden - uebersprungen")
            continue
        cfg = gi["configuration"]
        args = cfg.get("arguments", {})
        # 'strom'-Argument aus dem vorhandenen 'vib'-Argument klonen
        vib_arg = args.get("vib") or next(iter(args.values()))
        strom_arg = json.loads(json.dumps(vib_arg).replace("Kompressor_Vibration_mm_s", "Kompressor_Strom_A"))
        args["vib"] = json.loads(json.dumps(vib_arg).replace("Kompressor_Strom_A", "Kompressor_Vibration_mm_s"))
        args["strom"] = strom_arg
        cfg["arguments"] = args
        cfg["expression"] = EXPR
        try:
            r = session.post(f"{BASE_URL}/api/calculatedField", json=gi, timeout=20)
            r.raise_for_status()
            print(f"  {stadt:10s}: Gesundheitsindex aktualisiert (Vibration + Strom)")
        except requests.HTTPError as e:
            print(f"  {stadt:10s}: FEHLER {e} -> {e.response.text[:200] if e.response else ''}")
    print("\nFertig. Pruefe ein Geraet -> Latest telemetry: Gesundheitsindex_Prozent rechnet jetzt mit beiden Signalen.")


if __name__ == "__main__":
    main()
