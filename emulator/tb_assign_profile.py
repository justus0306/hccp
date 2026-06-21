"""
ThingsBoard: alle 5 Geraete dem Device Profile 'Supermarkt-Sensorhub' zuweisen
=============================================================================
Zeigt zuerst das aktuelle Profil jedes Geraets an und stellt es dann sicher
auf 'Supermarkt-Sensorhub' um (dort haengt die Alarm-Regel).

AUSFUEHREN (lokal):
    $env:TB_USERNAME="deine@email.de"
    $env:TB_PASSWORD="deinpasswort"
    python tb_assign_profile.py
"""

import os
import sys
import json
import requests

BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")
PROFIL_NAME = os.environ.get("TB_PROFIL", "Supermarkt-Sensorhub")

if not USERNAME or not PASSWORD:
    sys.exit('Bitte TB_USERNAME und TB_PASSWORD als Umgebungsvariablen setzen.')

CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filialen_config.json")
if not os.path.exists(CFG_PATH):
    sys.exit("filialen_config.json fehlt - bitte zuerst tb_setup.py ausfuehren.")
with open(CFG_PATH, encoding="utf-8") as fh:
    FILIALEN = json.load(fh)["filialen"]

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    tok = r.json()["token"]
    session.headers.update({"X-Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    print("Login erfolgreich.")


def find_profile_id(name):
    r = session.get(f"{BASE_URL}/api/deviceProfiles",
                    params={"pageSize": 200, "page": 0}, timeout=20)
    r.raise_for_status()
    for p in r.json().get("data", []):
        if p.get("name") == name:
            return p["id"]["id"]
    return None


def get_device(device_id):
    r = session.get(f"{BASE_URL}/api/device/{device_id}", timeout=20)
    r.raise_for_status()
    return r.json()


def save_device(dev):
    r = session.post(f"{BASE_URL}/api/device", json=dev, timeout=20)
    r.raise_for_status()
    return r.json()


def main():
    print("=== Geraete-Profil zuweisen ===")
    login()
    pid = find_profile_id(PROFIL_NAME)
    if not pid:
        sys.exit(f"Profil '{PROFIL_NAME}' nicht gefunden.")
    print(f"Ziel-Profil '{PROFIL_NAME}': {pid}\n")

    for stadt, fcfg in FILIALEN.items():
        dev = get_device(fcfg["device_id"])
        cur = dev.get("deviceProfileId", {}).get("id")
        if cur == pid:
            print(f"  {stadt:10s}: bereits auf '{PROFIL_NAME}' - ok")
            continue
        dev["deviceProfileId"] = {"entityType": "DEVICE_PROFILE", "id": pid}
        try:
            save_device(dev)
            print(f"  {stadt:10s}: umgestellt auf '{PROFIL_NAME}'")
        except requests.HTTPError as e:
            print(f"  {stadt:10s}: FEHLER {e} -> {e.response.text[:160] if e.response else ''}")

    print("\n=== Fertig ===")
    print("Jetzt ~30s warten und unter Muenchen -> 'Alarms' nach dem Warning schauen.")


if __name__ == "__main__":
    main()
