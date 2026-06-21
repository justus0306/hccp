"""
ThingsBoard: Critical-Alarmstufen ergaenzen (Device Profile 'Supermarkt-Sensorhub')
==================================================================================
Fuegt zu den vorhandenen WARNING-Alarmregeln je eine CRITICAL-Stufe hinzu:
  - Wartung Kompressor : Kompressor_Vibration_mm_s > 7
  - Kuehlkette zu warm : Kuehlzone_1_Temp        > 9
  - Gefrierkette zu warm: Gefrierzone_1_Temp     > -12

Sicher: die bestehende WARNING-Regel bleibt unveraendert; es wird nur eine
CRITICAL-Stufe ERGAENZT. Bei ungueltiger Struktur wird NICHT gespeichert.

AUSFUEHREN (lokal):
    $env:TB_USERNAME="..."; $env:TB_PASSWORD="..."
    python tb_critical_alarms.py
"""

import os
import sys
import json
import copy
import requests

BASE_URL = os.environ.get("TB_BASE_URL", "https://eu.thingsboard.cloud")
USERNAME = os.environ.get("TB_USERNAME")
PASSWORD = os.environ.get("TB_PASSWORD")
PROFIL = os.environ.get("TB_PROFIL", "Supermarkt-Sensorhub")
if not USERNAME or not PASSWORD:
    sys.exit("Bitte TB_USERNAME und TB_PASSWORD setzen.")

# alarmType-Stichwort -> (Warning-Schwelle, Critical-Schwelle)
RULES = [
    ("kompressor", 4.5, 7.0),
    ("wartung", 4.5, 7.0),
    ("kuehl", 7.0, 9.0),
    ("gefrier", -15.0, -12.0),
]

session = requests.Session()


def login():
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"username": USERNAME, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    session.headers.update({"X-Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"})


def replace_threshold(obj, old, new):
    """Ersetzt im Bedingungs-Teilbaum numerische Werte (auch als String) == old durch new."""
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)) and float(v) == float(old):
                obj[k] = new
            elif isinstance(v, str):
                try:
                    if float(v) == float(old):
                        obj[k] = str(new)
                except ValueError:
                    pass
            else:
                replace_threshold(v, old, new)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)) and float(v) == float(old):
                obj[i] = new
            else:
                replace_threshold(v, old, new)


def crit_for(alarm_type):
    t = (alarm_type or "").lower()
    for kw, warn, crit in RULES:
        if kw in t:
            return warn, crit
    return None


def main():
    print("=== Critical-Alarmstufen ergaenzen ===")
    login()
    # Profil finden
    r = session.get(f"{BASE_URL}/api/deviceProfiles", params={"pageSize": 200, "page": 0}, timeout=20)
    r.raise_for_status()
    pid = next((p["id"]["id"] for p in r.json().get("data", []) if p.get("name") == PROFIL), None)
    if not pid:
        sys.exit(f"Device Profile '{PROFIL}' nicht gefunden.")
    profile = session.get(f"{BASE_URL}/api/deviceProfile/{pid}", timeout=20).json()
    alarms = (profile.get("profileData") or {}).get("alarms") or []
    print(f"Profil '{PROFIL}': {len(alarms)} Alarm-Regel(n).")

    changed = 0
    for al in alarms:
        atype = al.get("alarmType") or al.get("id") or ""
        mapping = crit_for(atype)
        cr = al.get("createRules") or {}
        if not mapping:
            print(f"  '{atype}': kein Mapping - uebersprungen")
            continue
        warn, crit = mapping
        if "CRITICAL" in cr:
            print(f"  '{atype}': CRITICAL existiert bereits - uebersprungen")
            continue
        if "WARNING" not in cr:
            print(f"  '{atype}': keine WARNING-Regel zum Klonen - uebersprungen")
            continue
        new_rule = copy.deepcopy(cr["WARNING"])
        target = new_rule.get("condition", new_rule)
        replace_threshold(target, warn, crit)
        cr["CRITICAL"] = new_rule
        al["createRules"] = cr
        changed += 1
        print(f"  '{atype}': CRITICAL ergaenzt ({warn} -> {crit})")

    if changed == 0:
        print("\nNichts zu aendern.")
        return
    try:
        rr = session.post(f"{BASE_URL}/api/deviceProfile", json=profile, timeout=20)
        rr.raise_for_status()
        print(f"\nProfil gespeichert. {changed} Critical-Stufe(n) ergaenzt. WARNING bleibt unveraendert.")
    except requests.HTTPError as e:
        print(f"\nFEHLER beim Speichern: {e} -> {e.response.text[:300] if e.response else ''}")
        print("Profil wurde NICHT geaendert. Schick mir die Meldung, dann passe ich an.")


if __name__ == "__main__":
    main()
