"""
ThingsBoard: zusaetzliche Calculated Fields auf BERLIN anlegen (Test)
====================================================================
Klont die Struktur des vorhandenen 'Autarkie'-Felds (Simple) und legt damit
neue Simple-Felder an. Danach mit tb_replicate_cf.py auf alle Filialen verteilen.

Neue Felder:
  Gesundheitsindex_Prozent = (7 - vib) * 18.18
  Tage_bis_Wartung         = (7 - vib) / 0.03
  Watt_pro_Kunde           = verbrauch * 1000 / kunden
  Kaelte_Anteil_Prozent    = kaelte / verbrauch * 100

AUSFUEHREN (lokal):
    $env:TB_USERNAME="..."; $env:TB_PASSWORD="..."
    python tb_more_cf.py
"""

import os
import sys
import json
import copy
import requests

BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")
if not USERNAME or not PASSWORD:
    sys.exit("Bitte TB_USERNAME und TB_PASSWORD setzen.")

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "filialen_config.json"), encoding="utf-8") as fh:
    FILIALEN = json.load(fh)["filialen"]
BERLIN_ID = FILIALEN["Berlin"]["device_id"]

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    session.headers.update({"X-Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"})


def list_cfs(device_id):
    for path in (f"/api/DEVICE/{device_id}/calculatedFields?pageSize=1000&page=0",
                 f"/api/calculatedFields?entityType=DEVICE&entityId={device_id}&pageSize=1000&page=0"):
        r = session.get(f"{BASE_URL}{path}", timeout=20)
        if r.status_code == 200 and r.text:
            data = r.json()
            items = data.get("data", data) if isinstance(data, dict) else data
            return [c for c in items if (c.get("entityId") or {}).get("id") == device_id]
    return []


def find_field(obj, field):
    if isinstance(obj, dict):
        if field in obj and not isinstance(obj[field], (dict, list)):
            return obj[field]
        for v in obj.values():
            r = find_field(v, field)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_field(v, field)
            if r is not None:
                return r
    return None


def set_field(obj, field, val):
    if isinstance(obj, dict):
        if field in obj:
            obj[field] = val
        for v in obj.values():
            set_field(v, field, val)
    elif isinstance(obj, list):
        for v in obj:
            set_field(v, field, val)


NEW = [
    {"name": "Gesundheitsindex", "out": "Gesundheitsindex_Prozent", "expr": "(7 - vib) * 18.18",
     "args": [("vib", "Kompressor_Vibration_mm_s", 0)], "dec": 0},
    {"name": "Tage bis Wartung", "out": "Tage_bis_Wartung", "expr": "(7 - vib) / 0.03",
     "args": [("vib", "Kompressor_Vibration_mm_s", 0)], "dec": 0},
    {"name": "Watt pro Kunde", "out": "Watt_pro_Kunde", "expr": "verbrauch * 1000 / kunden",
     "args": [("verbrauch", "Stromverbrauch_kW", 0), ("kunden", "Kunden_aktuell", 1)], "dec": 0},
    {"name": "Kaelte-Anteil", "out": "Kaelte_Anteil_Prozent", "expr": "kaelte / verbrauch * 100",
     "args": [("kaelte", "Kaelte_Last_kW", 0), ("verbrauch", "Stromverbrauch_kW", 1)], "dec": 0},
    {"name": "Kosten pro Kunde", "out": "Kosten_pro_Kunde_EUR", "expr": "kosten / kunden",
     "args": [("kosten", "Kosten_EUR_heute", 0), ("kunden", "Kunden_aktuell", 1)], "dec": 3},
    {"name": "Energiekostenquote", "out": "Energiekostenquote_Prozent", "expr": "kosten / umsatz * 100",
     "args": [("kosten", "Kosten_EUR_heute", 0), ("umsatz", "Umsatz_EUR_heute", 1)], "dec": 1},
    {"name": "Netzbezugsquote", "out": "Netzbezugsquote_Prozent", "expr": "netz / verbrauch * 100",
     "args": [("netz", "Netzbezug_kW", 0), ("verbrauch", "Stromverbrauch_kW", 1)], "dec": 0},
]


def main():
    print("=== Zusaetzliche Calculated Fields (Berlin) ===")
    login()
    cfs = list_cfs(BERLIN_ID)
    template = next((c for c in cfs if c.get("name") == "Autarkie"), None) or next((c for c in cfs if (c.get("type") == "SIMPLE")), None)
    if not template:
        sys.exit("Kein 'Autarkie'/Simple-Feld als Vorlage gefunden - bitte zuerst Autarkie anlegen.")

    print("--- Vorlagen-JSON (Autarkie) ---")
    print(json.dumps(template, indent=2, ensure_ascii=False)[:1500])
    print("--- Ende Vorlage ---\n")

    cfg = template["configuration"]
    proto_arg = next(iter(cfg["arguments"].values()))
    proto_key = find_field(proto_arg, "key")
    tmpl_expr = find_field(cfg, "expression")
    tmpl_out = find_field(cfg.get("output", {}), "name") or "Autarkie_Prozent"
    print(f"Vorlage erkannt: proto_key={proto_key}, expr={tmpl_expr}, output={tmpl_out}\n")

    vorhandene = {c.get("name") for c in cfs}
    for spec in NEW:
        if spec["name"] in vorhandene:
            print(f"  '{spec['name']}' existiert bereits - uebersprungen.")
            continue
        cf = copy.deepcopy(template)
        for k in ("id", "createdTime", "version", "externalId"):
            cf.pop(k, None)
        cf["name"] = spec["name"]
        cf["entityId"] = {"entityType": "DEVICE", "id": BERLIN_ID}
        c = cf["configuration"]
        # Argumente neu aufbauen (Prototyp klonen, Key ersetzen)
        c["arguments"] = {}
        for (argname, key, default) in spec["args"]:
            a = json.loads(json.dumps(proto_arg).replace(proto_key, key)) if proto_key else copy.deepcopy(proto_arg)
            set_field(a, "defaultValue", str(default))
            c["arguments"][argname] = a
        # Expression ersetzen
        if tmpl_expr:
            cf = json.loads(json.dumps(cf).replace(tmpl_expr, spec["expr"]))
        else:
            cf["configuration"]["expression"] = spec["expr"]
        # Output-Key + Dezimalstellen
        cf = json.loads(json.dumps(cf).replace(tmpl_out, spec["out"]))
        set_field(cf["configuration"].get("output", {}), "decimalsByDefault", spec["dec"])
        set_field(cf["configuration"].get("output", {}), "decimals", spec["dec"])
        try:
            r = session.post(f"{BASE_URL}/api/calculatedField", json=cf, timeout=20)
            r.raise_for_status()
            print(f"  '{spec['name']}' angelegt -> {spec['out']}")
        except requests.HTTPError as e:
            print(f"  '{spec['name']}' FEHLER: {e} -> {e.response.text[:200] if e.response else ''}")

    print("\nFertig. Pruefe Berlin -> Latest telemetry auf die neuen Keys.")
    print("Danach: python tb_replicate_cf.py  (verteilt alle Felder auf die anderen 4 Filialen)")


if __name__ == "__main__":
    main()
