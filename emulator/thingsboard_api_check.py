"""
ThingsBoard API - Diagnose-Skript
=================================
Loggt sich in deine ThingsBoard-Cloud ein und listet fuer jedes Geraet
auf, welche Telemetrie-Keys vorhanden sind und mit welchem aktuellen Wert.

So findest du sofort heraus, ob z.B. 'Kosten_EUR_heute',
'Ersparnis_EUR_heute', 'CO2_Einsparung_kg_heute' und 'Umsatz_EUR_heute'
auf den Geraeten ankommen.

AUSFUEHREN (lokal auf deinem Rechner):
    pip install requests
    python thingsboard_api_check.py
"""

import os
import sys

import requests

# --- ZUGANGSDATEN AUS UMGEBUNGSVARIABLEN ---
# Das Passwort wird NICHT in dieser Datei gespeichert.
# Setze vor dem Ausfuehren die Variablen TB_USERNAME und TB_PASSWORD (siehe unten).
BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")

if not USERNAME or not PASSWORD:
    sys.exit(
        "Fehler: Bitte zuerst die Umgebungsvariablen TB_USERNAME und TB_PASSWORD setzen.\n"
        "  Windows (PowerShell): $env:TB_USERNAME=\"deine@email.de\"; $env:TB_PASSWORD=\"deinpasswort\"\n"
        "  macOS/Linux:          export TB_USERNAME=\"deine@email.de\" TB_PASSWORD=\"deinpasswort\""
    )

# Optional: nur diese Keys hervorheben (leer lassen = alle anzeigen)
INTERESSANTE_KEYS = [
    "Kosten_EUR_heute",
    "Ersparnis_EUR_heute",
    "CO2_Einsparung_kg_heute",
    "Umsatz_EUR_heute",
    "Verbrauch_kWh_heute",
    "Solar_kWh_heute",
]


def login():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"username": USERNAME, "password": PASSWORD}, timeout=15)
    r.raise_for_status()
    return r.json()["token"]


def headers(token):
    return {"X-Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def get_devices(token):
    devices = []
    page = 0
    while True:
        r = requests.get(f"{BASE_URL}/api/tenant/devices",
                         params={"pageSize": 100, "page": page},
                         headers=headers(token), timeout=15)
        r.raise_for_status()
        data = r.json()
        devices.extend(data.get("data", []))
        if not data.get("hasNext"):
            break
        page += 1
    return devices


def get_latest(token, device_id):
    r = requests.get(
        f"{BASE_URL}/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries",
        headers=headers(token), timeout=15)
    r.raise_for_status()
    # Format: {"Key": [{"ts":..., "value":...}], ...}
    out = {}
    for key, vals in r.json().items():
        if vals:
            out[key] = vals[0].get("value")
    return out


def main():
    print("Login bei ThingsBoard ...")
    token = login()
    devices = get_devices(token)
    print(f"{len(devices)} Geraet(e) gefunden.\n")

    for dev in devices:
        name = dev.get("name")
        dev_id = dev["id"]["id"]
        print("=" * 60)
        print(f"GERAET: {name}  (id={dev_id})")
        print("=" * 60)
        latest = get_latest(token, dev_id)
        if not latest:
            print("  (keine Telemetrie vorhanden)\n")
            continue

        # Erst die interessanten Keys, klar markiert
        if INTERESSANTE_KEYS:
            print("  -- Gesuchte Keys --")
            for k in INTERESSANTE_KEYS:
                if k in latest:
                    print(f"    [OK]     {k:28s} = {latest[k]}")
                else:
                    print(f"    [FEHLT]  {k}")
            print("  -- Alle vorhandenen Keys --")
        for k in sorted(latest):
            print(f"    {k:28s} = {latest[k]}")
        print()


if __name__ == "__main__":
    main()
