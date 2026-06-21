"""
ThingsBoard: Aggregat-Geraet 'Kette Gesamt' anlegen
===================================================
Legt ein zusaetzliches Geraet an, das die Ketten-Summen aufnimmt, und ergaenzt
seinen Token in filialen_config.json (Schluessel 'aggregat'). Der Emulator
sendet die Summen dann automatisch dorthin.

AUSFUEHREN (lokal):
    $env:TB_USERNAME="..."; $env:TB_PASSWORD="..."
    python tb_add_aggregate.py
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

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "filialen_config.json")
with open(CFG_PATH, encoding="utf-8") as fh:
    CFG = json.load(fh)

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    session.headers.update({"X-Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"})


def main():
    print("=== Aggregat-Geraet anlegen ===")
    login()
    name = "Kette Gesamt"

    def all_matches():
        r = session.get(f"{BASE_URL}/api/tenant/devices",
                        params={"pageSize": 200, "page": 0, "textSearch": name}, timeout=20)
        if r.status_code == 200 and r.text:
            return [d for d in r.json().get("data", []) if d.get("name") == name]
        return []

    # Diagnose: alle Geraete auflisten
    allr = session.get(f"{BASE_URL}/api/tenant/devices", params={"pageSize": 200, "page": 0}, timeout=20)
    names = [d.get("name") for d in allr.json().get("data", [])] if allr.status_code == 200 else []
    print(f"  Vorhandene Geraete ({len(names)}): {names}")

    matches = all_matches()
    if not matches:
        cr = session.post(f"{BASE_URL}/api/device", json={"name": name, "type": "Aggregat"}, timeout=20)
        print(f"  POST /api/device -> HTTP {cr.status_code}: {cr.text[:250]}")
        matches = all_matches()
    else:
        print(f"  '{name}' gefunden ({len(matches)} Stueck).")
    if not matches:
        sys.exit("Konnte Aggregat-Geraet nicht ermitteln - bitte sag mir Bescheid.")
    dev = matches[0]
    # Duplikate aufraeumen (eines behalten)
    for extra in matches[1:]:
        try:
            session.delete(f"{BASE_URL}/api/device/{extra['id']['id']}", timeout=20)
            print(f"  Duplikat entfernt: {extra['id']['id']}")
        except Exception:
            pass
    dev_id = dev["id"]["id"]
    creds = session.get(f"{BASE_URL}/api/device/{dev_id}/credentials", timeout=20).json()
    token = creds.get("credentialsId")

    CFG["aggregat"] = {"device_id": dev_id, "token": token, "name": name}
    with open(CFG_PATH, "w", encoding="utf-8") as fh:
        json.dump(CFG, fh, indent=2, ensure_ascii=False)
    print(f"  Token: {token}")
    print(f"  In filialen_config.json gespeichert (Schluessel 'aggregat').")
    print("\nNaechster Schritt: Emulator neu starten - er sendet die Ketten-Summen automatisch.")


if __name__ == "__main__":
    main()
