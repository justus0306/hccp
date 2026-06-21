"""
ThingsBoard Setup-Skript  (Phase 0 + 1, robust fuer Free-Plan / Cloud)
======================================================================
Liefert zuverlaessig:
  - 5 Geraete (Berlin, Hamburg, Muenchen, Koeln, Frankfurt) + deren Tokens
  - flache Standort-Hierarchie:  Kette -> Region -> Geraet  (nur 4 Assets,
    passt in das Free-Plan-Asset-Limit von 5)
  - schreibt alle Tokens nach 'filialen_config.json' (der Emulator liest das)

Best-Effort (stuerzt NICHT ab, wenn das Free-Plan-Limit/PE-Modell blockt):
  - pro Filiale ein Customer
  - Zuordnung Geraet -> Customer

Mandantenfaehigkeit/Filialleiter-Logins machen wir danach separat (auf Cloud
laeuft das ueber Entity Groups; das richten wir gezielt im UI ein).

IDEMPOTENT: mehrfaches Ausfuehren erzeugt keine Duplikate.

AUSFUEHREN (lokal):
    pip install requests
    $env:TB_USERNAME="deine@email.de"
    $env:TB_PASSWORD="deinpasswort"
    python tb_setup.py
"""

import os
import sys
import json
import requests

BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")

if not USERNAME or not PASSWORD:
    sys.exit(
        "Fehler: Bitte zuerst TB_USERNAME und TB_PASSWORD als Umgebungsvariablen setzen.\n"
        '  PowerShell:  $env:TB_USERNAME="deine@email.de"; $env:TB_PASSWORD="deinpasswort"'
    )

ROOT_ASSET  = "Supermarkt-Kette GmbH"
DEVICE_TYPE = "Supermarkt-Sensorhub"

FILIALEN = {
    "Berlin":    {"region": "Region Nord", "lat": 52.5200, "lng": 13.4050, "leiter": "Max Mustermann"},
    "Hamburg":   {"region": "Region Nord", "lat": 53.5511, "lng": 9.9937,  "leiter": "Anja Schmidt"},
    "Muenchen":  {"region": "Region Sued", "lat": 48.1351, "lng": 11.5820, "leiter": "Hans Mueller"},
    "Koeln":     {"region": "Region West", "lat": 50.9375, "lng": 6.9603,  "leiter": "Sabine Fischer"},
    "Frankfurt": {"region": "Region West", "lat": 50.1109, "lng": 8.6821,  "leiter": "Thomas Weber"},
}

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    token = r.json()["token"]
    session.headers.update({"X-Authorization": f"Bearer {token}",
                            "Content-Type": "application/json"})
    print("Login erfolgreich.")


def api_get(path, **params):
    r = session.get(f"{BASE_URL}{path}", params=params, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json() if r.text else None


def api_post(path, body=None):
    r = session.post(f"{BASE_URL}{path}", json=body, timeout=20)
    r.raise_for_status()
    return r.json() if r.text else None


# --- Geraete (Kern, muss klappen) ---
def get_or_create_device(name):
    existing = api_get("/api/tenant/devices", deviceName=name)
    if existing and existing.get("id"):
        print(f"  Geraet '{name}' existiert bereits.")
        return existing
    dev = api_post("/api/device", {"name": name, "type": DEVICE_TYPE})
    print(f"  Geraet '{name}' angelegt.")
    return dev


def get_device_token(device_id):
    creds = api_get(f"/api/device/{device_id}/credentials")
    return creds.get("credentialsId") if creds else None


def set_attributes(entity, scope, attrs):
    try:
        et = entity["id"]["entityType"]
        eid = entity["id"]["id"]
        api_post(f"/api/plugins/telemetry/{et}/{eid}/attributes/{scope}", attrs)
    except requests.RequestException as e:
        print(f"    (Attribute uebersprungen: {e})")


# --- Assets / Hierarchie (Best-Effort) ---
def get_or_create_asset(name, asset_type):
    existing = api_get("/api/tenant/assets", assetName=name)
    if existing and existing.get("id"):
        return existing
    try:
        asset = api_post("/api/asset", {"name": name, "type": asset_type})
        print(f"  Asset '{name}' ({asset_type}) angelegt.")
        return asset
    except requests.HTTPError as e:
        print(f"  (Asset '{name}' uebersprungen, evtl. Free-Plan-Limit: {e})")
        return None


def ensure_relation(from_entity, to_entity):
    if not from_entity or not to_entity:
        return
    try:
        body = {
            "from": {"entityType": from_entity["id"]["entityType"], "id": from_entity["id"]["id"]},
            "to":   {"entityType": to_entity["id"]["entityType"],   "id": to_entity["id"]["id"]},
            "type": "Contains",
            "typeGroup": "COMMON",
        }
        api_post("/api/relation", body)
    except requests.RequestException as e:
        print(f"    (Relation uebersprungen: {e})")


# --- Customers (Best-Effort) ---
def get_or_create_customer(title):
    try:
        page = api_get("/api/customers", pageSize=200, page=0, textSearch=title)
        if page and page.get("data"):
            for c in page["data"]:
                if c.get("title") == title:
                    return c
        cust = api_post("/api/customer", {"title": title})
        print(f"  Customer '{title}' angelegt.")
        return cust
    except requests.RequestException as e:
        print(f"  (Customer '{title}' uebersprungen: {e})")
        return None


def assign_device_to_customer(customer, device_id):
    if not customer:
        return
    try:
        api_post(f"/api/customer/{customer['id']['id']}/device/{device_id}", None)
        print("    Geraet dem Customer zugeordnet.")
    except requests.RequestException as e:
        print(f"    (Zuordnung Geraet->Customer uebersprungen: {e})")


def main():
    print("=== ThingsBoard Setup: Supermarkt-Demo (Phase 0 + 1) ===")
    print(f"Server: {BASE_URL}\n")
    login()

    config = {"base_url": BASE_URL, "filialen": {}}

    # 1) Hierarchie-Wurzel + Regionen (Best-Effort)
    print("[1] Standort-Hierarchie (Kette -> Region -> Geraet) ...")
    kette = get_or_create_asset(ROOT_ASSET, "Kette")
    regionen = {}
    for f in FILIALEN.values():
        regionen.setdefault(f["region"], None)
    for region_name in regionen:
        region_asset = get_or_create_asset(region_name, "Region")
        regionen[region_name] = region_asset
        ensure_relation(kette, region_asset)

    # 2) Pro Filiale: Geraet + Token (Kern), dann Hierarchie + Customer (Best-Effort)
    print("\n[2] Geraete + Tokens ...")
    for stadt, cfg in FILIALEN.items():
        print(f"\n- {stadt}")
        dev = get_or_create_device(stadt)
        dev_id = dev["id"]["id"]
        token = get_device_token(dev_id)
        print(f"  Token: {token}")

        set_attributes(dev, "SERVER_SCOPE", {
            "latitude": cfg["lat"], "longitude": cfg["lng"],
            "filialleiter": cfg["leiter"], "region": cfg["region"],
        })
        ensure_relation(regionen.get(cfg["region"]), dev)

        cust = get_or_create_customer(f"Filiale {stadt}")
        assign_device_to_customer(cust, dev_id)

        config["filialen"][stadt] = {
            "device_id": dev_id, "token": token,
            "lat": cfg["lat"], "lng": cfg["lng"],
            "leiter": cfg["leiter"], "region": cfg["region"],
        }

    # 3) Config schreiben (immer)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filialen_config.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)

    print("\n=== Fertig ===")
    print(f"Config gespeichert: {out_path}")
    print("Geraete-Tokens:")
    for stadt, d in config["filialen"].items():
        print(f"  {stadt:10s} -> {d['token']}")
    print("\nNaechster Schritt: erweiterten Emulator starten (liest filialen_config.json).")


if __name__ == "__main__":
    main()
