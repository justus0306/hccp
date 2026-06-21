"""
Isarkorb IoT-Emulator  (Phase 3 - datenreich, realistisch, DEMO-getaktet)
===================================================================================
Liest die Geraete-Tokens aus 'filialen_config.json' und sendet pro Filiale viele
realistische Werte: Kaelte/HACCP, Energie-Aufschluesselung, Kompressor-Gesundheit,
Batteriespeicher, Tages-KPIs (Kosten/Ersparnis/CO2) und Betriebskennzahlen.

NEU in Phase 3:
  * 7 bisher fehlende Per-Filiale-Keys werden jetzt direkt gesendet
    (Energiebilanz_kW, Umsatz_EUR_heute, Autarkie_Prozent, Gesundheitsindex_Prozent,
     Kaelte_Anteil_Prozent, Watt_pro_Kunde, Tage_bis_Wartung) -> keine leeren Widgets mehr.
  * Tuer-vs-Defekt-Plausibilitaetspruefung: Kuehl_Defekt (0/1) + Kuehl_Diagnose (Text).
  * --demo: GETAKTETE 5-MINUTEN-CHOREOGRAFIE, die JEDEN Alarm der Reihe nach live
    ausloest und sauber wieder loescht (siehe DEMO_TIMELINE unten).
  * Kein 13:00-Freeze mehr: Energie-Basiswerte auf eine feste, schoene Tageszeit,
    die Dynamik kommt aus den Szenario-Rampen (sichtbare Kurven statt flacher Linien).

QUOTA: In ThingsBoard 'Save Timeseries' -> Default TTL = 86400 (1 Tag) setzen.

AUSFUEHREN:
    python thingsboard_emulator.py            # realistischer Dauerbetrieb (30 s Takt)
    python thingsboard_emulator.py --demo     # 5-Minuten-Demo-Choreografie (5 s Takt, loopt)
"""

import time
import json
import math
import random
import os
import sys
import argparse
from datetime import datetime, date, timedelta

# ---------------------------------------------------------------------------
# Grundparameter
# ---------------------------------------------------------------------------
INTERVALL_S = 30          # wird im --demo-Modus auf DEMO_INTERVALL_S reduziert
DEMO_INTERVALL_S = 5      # feiner Takt fuer fluessige Rampen + gefuellte Charts
STROMPREIS = 0.32         # EUR/kWh
CO2_FAKTOR = 0.40         # kg CO2/kWh
UMSATZ_PRO_KUNDE = 15     # EUR/Kunde (Umsatz_EUR_heute wird jetzt direkt gesendet)
DEMO_BASIS_STUNDE = 11    # feste Tageszeit fuer Energie-Basis (gute Solar-/Kundenlast)
VIB_WARN, VIB_CRIT = 4.5, 7.0     # muss zu wartung_kompressor_faellig.json passen
KUEHL_WARN = 7.0                  # muss zu kuehlkette_zu_warm.json passen

CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filialen_config.json")
if not os.path.exists(CFG_PATH):
    raise SystemExit("filialen_config.json fehlt - sie liegt im Paket neben dem Emulator "
                     "(base_url + Filial-Tokens darin pruefen).")
with open(CFG_PATH, encoding="utf-8") as _fh:
    _CFG = json.load(_fh)
BASE_URL = _CFG["base_url"]
FILIALEN = _CFG["filialen"]
# Ketten-Summen werden ins Asset 'Isarkorb GmbH' geschrieben (kein Geraete-Limit).
KUSER = os.environ.get("TB_USERNAME")
KPASS = os.environ.get("TB_PASSWORD")
KETTE_ASSET_NAME = "Isarkorb GmbH"
_JWT = None
_KETTE_ID = None

DEMO = False              # via --demo gesetzt
_T0 = time.time()         # Startzeit fuer die Demo-Choreografie
BACKFILL = False          # via --backfill gesetzt
BACKFILL_END = None       # Bezugszeitpunkt fuer den Vibrations-Trend im Backfill
BACKFILL_DAYS = 7

# vib_basis/drift -> praediktive Wartung (Muenchen altert)
STORE_PARAMS = {
    "Berlin":    {"kunden_rate": 80,  "grundlast_kw": 80,  "solar_kwp": 60, "temp_amplitude": 11, "kassen": 6,  "vib_basis": 1.8, "vib_drift": 0.0020, "komp_basis_a": 6.0},
    "Hamburg":   {"kunden_rate": 110, "grundlast_kw": 95,  "solar_kwp": 70, "temp_amplitude": 9,  "kassen": 8,  "vib_basis": 2.1, "vib_drift": 0.0030, "komp_basis_a": 6.5},
    "Muenchen":  {"kunden_rate": 140, "grundlast_kw": 120, "solar_kwp": 90, "temp_amplitude": 12, "kassen": 10, "vib_basis": 4.0, "vib_drift": 0.0180, "komp_basis_a": 9.5},
    "Koeln":     {"kunden_rate": 50,  "grundlast_kw": 55,  "solar_kwp": 45, "temp_amplitude": 10, "kassen": 4,  "vib_basis": 1.5, "vib_drift": 0.0020, "komp_basis_a": 5.0},
    "Frankfurt": {"kunden_rate": 95,  "grundlast_kw": 85,  "solar_kwp": 75, "temp_amplitude": 11, "kassen": 7,  "vib_basis": 2.4, "vib_drift": 0.0040, "komp_basis_a": 6.8},
}
DEFAULT_P = {"kunden_rate": 80, "grundlast_kw": 80, "solar_kwp": 60, "temp_amplitude": 11, "kassen": 6, "vib_basis": 2.0, "vib_drift": 0.003, "komp_basis_a": 6.0}

# Illustrativer Vibrations-Tagesanstieg fuer den Wartungs-Forecast (mm/s pro Tag)
VIB_TAGESANSTIEG = {"Muenchen": 0.40}

# --- Zustand ---
kunden_gesamt = {s: 0.0 for s in FILIALEN}
transaktionen = {s: 0.0 for s in FILIALEN}
solar_rekord = {s: 0.0 for s in FILIALEN}
stromzaehler = {s: round(random.uniform(50000, 200000), 1) for s in FILIALEN}
komp_lz_h = {s: round(random.uniform(8000, 16000), 1) for s in FILIALEN}
vib_offset = {s: 0.0 for s in FILIALEN}
bewoelkung = {s: random.uniform(20, 60) for s in FILIALEN}
netzbezug_kwh_heute = {s: 0.0 for s in FILIALEN}
solar_eigen_kwh_heute = {s: 0.0 for s in FILIALEN}
batterie_soc = {s: random.uniform(40, 70) for s in FILIALEN}
lastspitze = {s: 0.0 for s in FILIALEN}
abfall_kg = {s: round(random.uniform(2, 8), 1) for s in FILIALEN}
im_markt = {s: 0.0 for s in FILIALEN}   # echte Live-Belegung (Ankuenfte minus Abgaenge)
aktueller_tag = date.today()


# ===========================================================================
# 5-MINUTEN-DEMO-CHOREOGRAFIE
# ---------------------------------------------------------------------------
# Jede Phase fuehrt EINE Filiale ueber einen Schwellwert, haelt den Zustand und
# faehrt ihn zum Phasenende sauber zurueck (-> Alarm clear). Die Choreografie
# loopt alle DEMO_DAUER_S, falls der Vortrag laenger dauert.
#
# t (s)     Filiale     Szenario                         ausgeloeste(r) Alarm(e)
# 20-75     Hamburg     Kuehlzone 4->9.5C, TUER ZU        Kuehlkette zu warm (W->C) + Kuehlung Defekt
# 85-135    Koeln       Kuehlzone 4->8C, TUER OFFEN       Kuehlkette zu warm (W)  -> KEIN Defekt (Plausibilitaet!)
# 145-200   Frankfurt   Gefrierzone -19->-11C             Gefrierkette zu warm (W->C)
# 210-285   Muenchen    Kompressor-Vibration 4->7.5       Wartung Kompressor (W->C), Gesundheit faellt
# ===========================================================================
DEMO_DAUER_S = 300

def _ramp(t, t0, t1, v_start, v_peak, rise_frac=0.4, fall_frac=0.18):
    """Rampe v_start->v_peak (Anstieg), Halten, dann zurueck zu v_start am Phasenende.
    Liefert None ausserhalb [t0,t1] -> dann gilt der normale Physikwert (= Alarm geloescht)."""
    if t < t0 or t > t1:
        return None
    span = t1 - t0
    rise, fall_start = span * rise_frac, t1 - span * fall_frac
    if t < t0 + rise:
        return v_start + (t - t0) / rise * (v_peak - v_start)
    if t < fall_start:
        return v_peak
    return v_peak + (t - fall_start) / (t1 - fall_start) * (v_start - v_peak)


def demo_override(stadt, elapsed):
    """Liefert ein dict mit erzwungenen Telemetrie-Werten fuer diese Filiale zu
    diesem Zeitpunkt (oder {} = normal). Steuert die getaktete Alarm-Demo."""
    if not DEMO:
        return {}
    t = elapsed % DEMO_DAUER_S
    ov = {}
    if stadt == "Hamburg":
        v = _ramp(t, 20, 75, 4.0, 9.5)        # Defekt: Tuer ZU, Kuehlung faellt aus
        if v is not None:
            ov["Kuehlzone_1_Temp"] = round(v, 1)
            ov["Kuehl_Tuer_offen_s"] = 2.0     # Tuer zu -> spaeter Kuehl_Defekt=1
    elif stadt == "Koeln":
        v = _ramp(t, 85, 135, 4.0, 8.0)        # Tuer OFFEN: Erwaermung erwartet -> kein Defekt
        if v is not None:
            ov["Kuehlzone_1_Temp"] = round(v, 1)
            ov["Kuehl_Tuer_offen_s"] = 240.0   # Tuer lange offen -> Plausibilitaet
    elif stadt == "Frankfurt":
        v = _ramp(t, 145, 200, -19.0, -11.0)   # Gefrierkette zu warm
        if v is not None:
            ov["Gefrierzone_1_Temp"] = round(v, 1)
    elif stadt == "Muenchen":
        v = _ramp(t, 210, 285, 4.0, 7.5)       # Kompressor-Verschleiss -> Wartung
        if v is not None:
            ov["Kompressor_Vibration_mm_s"] = round(v, 2)
    return ov


def demo_banner():
    print("=" * 78)
    print("  DEMO-MODUS: getaktete 5-Minuten-Choreografie (loopt alle 5 Min)")
    print("  t=20-75s  Hamburg   -> Kuehlkette zu warm (W->C) + Kuehlung DEFEKT (Tuer zu)")
    print("  t=85-135s Koeln     -> Kuehlkette warm, aber Tuer OFFEN -> KEIN Defekt (Plausi)")
    print("  t=145-200 Frankfurt -> Gefrierkette zu warm (W->C)")
    print("  t=210-285 Muenchen  -> Wartung Kompressor faellig (W->C), Gesundheit faellt")
    print("  dazwischen: alles gruen, Alarme loeschen sich selbst (clearRule)")
    print("=" * 78)


# ===========================================================================
# Physik / Datenmodell  (unveraendert uebernommen)
# ===========================================================================
def effektive_zeit():
    """Basiszeit fuer die Tagesmodelle. Im Demo-Modus eine feste, 'schoene'
    Tageszeit (gute Solar-/Kundenlast); die Dynamik kommt aus den Szenario-Rampen.
    Im Normalbetrieb die echte Uhrzeit (Charts zeigen echten Tagesverlauf)."""
    j = datetime.now()
    return j.replace(hour=DEMO_BASIS_STUNDE) if DEMO else j


def sonnenstand(lat, j):
    n = j.timetuple().tm_yday
    dekl = 23.45 * math.sin(math.radians(360.0 / 365.0 * (n - 81)))
    h = j.hour + j.minute / 60.0
    lr, dr, hr = math.radians(lat), math.radians(dekl), math.radians(15.0 * (h - 12.0))
    sh = math.sin(lr) * math.sin(dr) + math.cos(lr) * math.cos(dr) * math.cos(hr)
    return round(math.degrees(math.asin(max(-1.0, min(1.0, sh)))), 1)


def jahreszeit(j):
    m = j.month
    if m in (3, 4, 5):
        return "Fruehling"
    if m in (6, 7, 8):
        return "Sommer"
    if m in (9, 10, 11):
        return "Herbst"
    return "Winter"


def wetter(b):
    return "Sonnig" if b < 20 else "Leicht bewoelkt" if b < 50 else "Bewoelkt" if b < 80 else "Bedeckt"


def aussentemp(amp, j, b):
    n = j.timetuple().tm_yday
    jahr = 10.0 + amp * math.cos(math.radians(360.0 / 365.0 * (n - 196)))
    h = j.hour + j.minute / 60.0
    return round(jahr + 5.0 * math.sin(math.radians(360.0 / 24.0 * (h - 9))) - (b / 100.0) * 2.0 + random.uniform(-1, 1), 1)


def stromverbrauch(grund, j, at):
    h = j.hour + j.minute / 60.0
    if 7 <= h < 21:
        betrieb = grund * random.uniform(0.30, 0.50)
    elif int(h) in (6, 21):
        betrieb = grund * 0.15
    else:
        betrieb = 0.0
    klima = max(0.0, at - 18.0) * (grund * 0.02)
    return round(max(0.0, grund + betrieb + klima + random.uniform(-0.06, 0.06) * grund), 1)


def solarertrag(kwp, s, b):
    if s <= 0:
        return 0.0
    return round(max(0.0, kwp * math.sin(math.radians(s)) * (1.0 - 0.6 * (b / 100.0))), 1)


def neue_kunden(rate, j):
    h = j.hour
    if 6 <= h < 11:
        zf = 0.4 + 0.1 * (h - 6)
    elif 11 <= h < 14:
        zf = 0.9 + 0.15 * (h - 11)
    elif 14 <= h < 18:
        zf = 0.8
    elif 18 <= h < 21:
        zf = 1.0 + 0.1 * (h - 18)
    elif 21 <= h < 22:
        zf = 0.5
    else:
        zf = 0.0
    return max(0.0, rate * zf * (INTERVALL_S / 3600.0) * random.uniform(0.5, 1.8))


def kuehl_temp():
    # Im Demo-/Backfill-Modus KEINE Zufalls-Ausreisser -> nur die Choreografie loest Alarme aus.
    if DEMO or BACKFILL:
        return round(random.uniform(2.5, 4.5), 1)
    return round(random.uniform(5.5, 9.0), 1) if random.random() < 0.04 else round(random.uniform(2.0, 5.0), 1)


def gefrier_temp():
    if DEMO or BACKFILL:
        return round(random.uniform(-21.0, -18.5), 1)
    return round(random.uniform(-15.5, -12.0), 1) if random.random() < 0.03 else round(random.uniform(-22.0, -18.0), 1)


def tageswechsel():
    global aktueller_tag
    heute = date.today()
    if heute != aktueller_tag:
        aktueller_tag = heute
        for s in FILIALEN:
            kunden_gesamt[s] = 0.0
            transaktionen[s] = 0.0
            netzbezug_kwh_heute[s] = 0.0
            solar_eigen_kwh_heute[s] = 0.0
            lastspitze[s] = 0.0
            abfall_kg[s] = round(random.uniform(2, 8), 1)
        print(f"\n=== Neuer Tag ({heute}) - Tageszaehler zurueckgesetzt ===\n")


# --- HTTP mit wiederverwendeter Session + einfachem Retry ---
import requests
_SESSION = requests.Session()


def post(base, path, payload):
    """Ein POST mit kurzem Retry. Gibt den HTTP-Statuscode zurueck (oder None)."""
    for versuch in (1, 2):
        try:
            return _SESSION.post(f"{base}{path}", json=payload, timeout=10).status_code
        except requests.RequestException as e:
            if versuch == 2:
                raise
            time.sleep(0.5)


def wartungs_forecast(stadt, vib):
    """Illustrativer linearer Forecast: bei aktuellem Trend in N Tagen Schwelle 7 erreicht."""
    anstieg = VIB_TAGESANSTIEG.get(stadt, 0.03)
    if vib >= VIB_CRIT:
        return 0
    return max(0, min(999, round((VIB_CRIT - vib) / anstieg)))


def compute_telemetry(stadt, fc, j, elapsed):
    """Berechnet die komplette Telemetrie EINER Filiale (OHNE Senden).
    Rueckgabe: (telemetry, metrik, attrs). Genutzt von sync() (live) und backfill()."""
    p = STORE_PARAMS.get(stadt, DEFAULT_P)
    dt_h = INTERVALL_S / 3600.0
    h = j.hour

    sonne = sonnenstand(fc["lat"], j)
    bewoelkung[stadt] = max(0.0, min(100.0, bewoelkung[stadt] + random.uniform(-8, 8)))
    b = bewoelkung[stadt]
    at = aussentemp(p["temp_amplitude"], j, b)

    # Energie
    verbrauch = stromverbrauch(p["grundlast_kw"], j, at)
    solar = solarertrag(p["solar_kwp"], sonne, b)
    stromzaehler[stadt] = round(stromzaehler[stadt] + verbrauch * dt_h, 2)
    if solar > solar_rekord[stadt]:
        solar_rekord[stadt] = solar
    eigen = min(solar, verbrauch)
    netzbezug = max(0.0, verbrauch - solar)
    einspeisung = max(0.0, solar - verbrauch)
    netzbezug_kwh_heute[stadt] += netzbezug * dt_h
    solar_eigen_kwh_heute[stadt] += eigen * dt_h
    lastspitze[stadt] = max(lastspitze[stadt], netzbezug)
    # Aufschluesselung (summiert ~ verbrauch)
    kaelte = round(verbrauch * random.uniform(0.42, 0.48), 1)
    hvac = round(verbrauch * random.uniform(0.15, 0.22), 1)
    licht = round(verbrauch * (random.uniform(0.12, 0.18) if 7 <= h < 21 else 0.05), 1)
    sonstige = round(max(0.0, verbrauch - kaelte - hvac - licht), 1)   # Rest (Backshop, IT, Stecklasten)
    # Batterie
    batterie_soc[stadt] = max(10.0, min(100.0, batterie_soc[stadt] + (random.uniform(1, 3) if einspeisung > 0 else -random.uniform(0.5, 2))))

    # Kompressor-Gesundheit (Vibration). Im Demo-Modus liefert die Choreografie den Wert.
    komp_lz_h[stadt] = round(komp_lz_h[stadt] + dt_h, 2)
    if DEMO:
        vib = round(p["vib_basis"] + random.uniform(-0.1, 0.1), 2)
    elif BACKFILL:
        # Muenchen altert ueber die Woche sichtbar (2.0 -> 4.2, knapp unter WARNING 4.5)
        if stadt == "Muenchen":
            days_ago = max(0.0, (BACKFILL_END - j).total_seconds() / 86400.0)
            vib = round(4.2 - (days_ago / max(1, BACKFILL_DAYS)) * 2.2 + random.uniform(-0.1, 0.1), 2)
        else:
            vib = round(p["vib_basis"] + random.uniform(-0.15, 0.15), 2)
    elif stadt == "Muenchen":
        real = datetime.now()
        hod = real.hour + real.minute / 60.0
        vib = round(2.0 + hod * 0.22 + random.uniform(-0.1, 0.1), 2)
    else:
        vib_offset[stadt] += p["vib_drift"]
        vib = round(p["vib_basis"] + vib_offset[stadt] + random.uniform(-0.15, 0.15), 2)

    # Kaelte / HACCP roh
    kuehl1, kuehl2 = kuehl_temp(), kuehl_temp()
    gefr1, gefr2 = gefrier_temp(), gefrier_temp()
    tuer_offen_s = round(random.uniform(0, 8) if random.random() < 0.8 else random.uniform(20, 90), 1)

    # Geschaeft
    ankuenfte = neue_kunden(p["kunden_rate"], j)
    kunden_gesamt[stadt] += ankuenfte
    transaktionen[stadt] += ankuenfte * random.uniform(0.55, 0.8)
    abgaenge = im_markt[stadt] * (INTERVALL_S / (25 * 60))
    im_markt[stadt] = max(0.0, im_markt[stadt] + ankuenfte - abgaenge)
    kassen = p["kassen"] if 9 <= h < 20 else max(1, p["kassen"] // 3)
    warteschlange = max(0, int(random.uniform(0, p["kunden_rate"] / max(1, kassen) / 6)))
    co2_ppm = round(420 + (kunden_gesamt[stadt] % 200) * 2 + random.uniform(-30, 30))
    abfall_kg[stadt] = round(abfall_kg[stadt] + random.uniform(0, 0.05), 1)

    # Tages-KPIs
    kosten_heute = round(netzbezug_kwh_heute[stadt] * STROMPREIS, 2)
    ersparnis_heute = round(solar_eigen_kwh_heute[stadt] * STROMPREIS, 2)
    co2_heute = round(solar_eigen_kwh_heute[stadt] * CO2_FAKTOR, 2)
    _eigen = solar_eigen_kwh_heute[stadt]
    _netz = netzbezug_kwh_heute[stadt]
    autarkie_heute = round(_eigen / (_eigen + _netz) * 100, 1) if (_eigen + _netz) > 0 else 0.0

    telemetry = {
        # Kaelte / HACCP
        "Kuehlzone_1_Temp": kuehl1, "Kuehlzone_2_Temp": kuehl2,
        "Gefrierzone_1_Temp": gefr1, "Gefrierzone_2_Temp": gefr2,
        "Luftfeuchtigkeit": round(random.uniform(40, 60), 1),
        "Kuehl_Tuer_offen_s": tuer_offen_s,
        # Energie roh + Aufschluesselung
        "Stromverbrauch_kW": verbrauch, "Solarertrag_kW": solar, "Solar_Rekord_kW": round(solar_rekord[stadt], 1),
        "Stromzaehler_kWh": stromzaehler[stadt],
        "Kaelte_Last_kW": kaelte, "HVAC_Last_kW": hvac, "Beleuchtung_kW": licht, "Sonstige_kW": sonstige,
        "Netzbezug_kW": round(netzbezug, 1), "Netzeinspeisung_kW": round(einspeisung, 1),
        "Energiebilanz_kW": round(solar - verbrauch, 1),
        "Lastspitze_kW": round(lastspitze[stadt], 1), "Batterie_SoC_Prozent": round(batterie_soc[stadt]),
        # Kompressor-Gesundheit
        "Kompressor_Vibration_mm_s": vib, "Kompressor_Strom_A": 0.0,   # Strom unten gesetzt (haengt an vib)
        "Kompressor_Druck_bar": 0.0, "Kompressor_Laufzeit_h": komp_lz_h[stadt], "Abtau_aktiv": 1 if random.random() < 0.05 else 0,
        # Tages-KPIs
        "Kosten_EUR_heute": kosten_heute, "Ersparnis_EUR_heute": ersparnis_heute,
        "CO2_Einsparung_kg_heute": co2_heute,
        "Netzbezug_kWh_heute": round(netzbezug_kwh_heute[stadt], 2),
        "Autarkie_heute_Prozent": autarkie_heute,
        "Umsatz_EUR_heute": round(int(kunden_gesamt[stadt]) * UMSATZ_PRO_KUNDE, 2),
        # Geschaeft
        "Kunden_aktuell": int(kunden_gesamt[stadt]), "Kunden_im_Markt": int(im_markt[stadt]),
        "Transaktionen_heute": int(transaktionen[stadt]),
        "Kassen_aktiv": kassen, "Warteschlange_Laenge": warteschlange,
        "Abfall_kg_heute": abfall_kg[stadt], "CO2_ppm": co2_ppm,
        # Umwelt
        "Aussentemperatur_C": at, "Sonnenstand_Grad": sonne, "Bewoelkung_Prozent": round(b),
    }

    # --- Demo-Choreografie: erzwungene Werte ueberschreiben die Physik ---
    telemetry.update(demo_override(stadt, elapsed))

    # --- Abgeleitete Werte (NACH evtl. Override, damit Szenarien durchschlagen) ---
    vib = telemetry["Kompressor_Vibration_mm_s"]
    verbrauch = telemetry["Stromverbrauch_kW"]
    kaelte = telemetry["Kaelte_Last_kW"]
    komp_strom = round(p["komp_basis_a"] + vib * 0.6 + random.uniform(-0.4, 0.4), 1)
    telemetry["Kompressor_Strom_A"] = komp_strom
    telemetry["Kompressor_Druck_bar"] = round(4.2 + (vib - 2.0) * 0.25 + random.uniform(-0.2, 0.2), 2)

    # Gesundheitsindex (gleiche Zwei-Signal-Formel wie der Filial-CF; jetzt direkt gesendet)
    health = max(0.0, min(100.0, ((7 - vib) / 5.5 * 0.6 + (14 - komp_strom) / 8 * 0.4) * 100))
    telemetry["Gesundheitsindex_Prozent"] = round(health, 1)
    telemetry["Tage_bis_Wartung"] = wartungs_forecast(stadt, vib)

    # Energie-/Geschaefts-Quoten (bisher als 'fehlende' Keys leer)
    telemetry["Autarkie_Prozent"] = round(min(100.0, eigen / verbrauch * 100), 1) if verbrauch > 0 else 0.0
    telemetry["Kaelte_Anteil_Prozent"] = round(kaelte / verbrauch * 100, 1) if verbrauch > 0 else 0.0
    telemetry["Watt_pro_Kunde"] = round(verbrauch * 1000 / max(1, int(im_markt[stadt])), 0)

    # Tuer-vs-Defekt-Plausibilitaetspruefung
    kuehl_max = max(telemetry["Kuehlzone_1_Temp"], telemetry["Kuehlzone_2_Temp"])
    if kuehl_max > KUEHL_WARN:
        if telemetry["Kuehl_Tuer_offen_s"] > 60:
            telemetry["Kuehl_Defekt"] = 0
            telemetry["Kuehl_Diagnose"] = "Tuer offen - erwartete Erwaermung (kein Defekt)"
        else:
            telemetry["Kuehl_Defekt"] = 1
            telemetry["Kuehl_Diagnose"] = "DEFEKT - Tuer zu, Kuehlung pruefen!"
    else:
        telemetry["Kuehl_Defekt"] = 0
        telemetry["Kuehl_Diagnose"] = "OK"

    # --- Attribute (Stammdaten der Filiale) ---
    attrs = {"latitude": fc["lat"], "longitude": fc["lng"],
             "filialleiter": fc.get("leiter", ""), "region": fc.get("region", ""),
             "Wetter": wetter(b), "Jahreszeit": jahreszeit(j)}

    metrik = {"umsatz": telemetry["Umsatz_EUR_heute"], "kosten": kosten_heute,
              "ersparnis": ersparnis_heute, "co2": co2_heute, "verbrauch": verbrauch,
              "solar": telemetry["Solarertrag_kW"], "kunden": int(kunden_gesamt[stadt]), "health": health,
              "eigen_kwh": _eigen, "netz_kwh": _netz, "abfall": abfall_kg[stadt],
              "im_markt": int(im_markt[stadt])}
    return telemetry, metrik, attrs


def sync(stadt, fc, j, elapsed):
    """Berechnet + sendet die Telemetrie EINER Filiale mit AKTUELLEM Zeitstempel."""
    base = f"{BASE_URL}/api/v1/{fc['token']}"
    telemetry, metrik, attrs = compute_telemetry(stadt, fc, j, elapsed)
    try:
        post(base, "/attributes", attrs)
    except Exception as e:
        print(f"  ! Attribut-Fehler {stadt}: {e}")
    try:
        code = post(base, "/telemetry", telemetry)
        flag = "OK" if code == 200 else f"HTTP {code} !!"
        diag = telemetry["Kuehl_Diagnose"]
        diag_s = "" if diag == "OK" else f" | {diag}"
        print(f"{stadt:10s} | Verbr {telemetry['Stromverbrauch_kW']:6.1f}kW (Kaelte {telemetry['Kaelte_Last_kW']:5.1f}) | "
              f"Solar {telemetry['Solarertrag_kW']:5.1f} | "
              f"Kuehl {telemetry['Kuehlzone_1_Temp']:4.1f} Gefr {telemetry['Gefrierzone_1_Temp']:5.1f} | "
              f"Vib {telemetry['Kompressor_Vibration_mm_s']:4.2f} Gesund {telemetry['Gesundheitsindex_Prozent']:4.0f}% | "
              f"Kunden {metrik['kunden']:4d} | {flag}{diag_s}")
    except Exception as e:
        print(f"  ! Telemetrie-Fehler {stadt}: {e}")
    return metrik


def jwt_init():
    """Login + Asset-ID der Kette ermitteln (fuer die Ketten-Summen)."""
    global _JWT, _KETTE_ID
    if not KUSER or not KPASS:
        print("(Hinweis: TB_USERNAME/TB_PASSWORD nicht gesetzt - Ketten-Summen werden NICHT gesendet,")
        print(" die Premium-Kopfzeile (Umsatz/Kosten/CO2/Kunden gesamt) bleibt dann leer!)")
        return
    try:
        r = _SESSION.post(f"{BASE_URL}/api/auth/login", json={"username": KUSER, "password": KPASS}, timeout=15)
        r.raise_for_status()
        _JWT = r.json()["token"]
        a = _SESSION.get(f"{BASE_URL}/api/tenant/assets", params={"assetName": KETTE_ASSET_NAME},
                         headers={"X-Authorization": f"Bearer {_JWT}"}, timeout=15)
        if a.status_code == 200 and a.text and a.json().get("id"):
            _KETTE_ID = a.json()["id"]["id"]
            print(f"(Ketten-Summen aktiv -> Asset '{KETTE_ASSET_NAME}')")
        else:
            print(f"(Asset '{KETTE_ASSET_NAME}' nicht gefunden - Ketten-Summen aus. "
                  f"Asset einmal per thingsboard/assets_bulk_import.csv anlegen.)")
    except Exception as e:
        print(f"(Ketten-Login fehlgeschlagen: {e})")


def sende_aggregat(metriken):
    global _JWT
    if not _JWT or not _KETTE_ID:
        return
    a = {"umsatz": 0.0, "kosten": 0.0, "ersparnis": 0.0, "co2": 0.0, "verbrauch": 0.0,
         "solar": 0.0, "kunden": 0, "health_min": 999.0,
         "eigen": 0.0, "netz": 0.0, "abfall": 0.0, "im_markt": 0}
    for m in metriken:
        a["umsatz"] += m["umsatz"]; a["kosten"] += m["kosten"]; a["ersparnis"] += m["ersparnis"]
        a["co2"] += m["co2"]; a["verbrauch"] += m["verbrauch"]; a["solar"] += m["solar"]
        a["kunden"] += m["kunden"]; a["health_min"] = min(a["health_min"], m["health"])
        a["eigen"] += m["eigen_kwh"]; a["netz"] += m["netz_kwh"]
        a["abfall"] += m["abfall"]; a["im_markt"] += m["im_markt"]
    aut = round(a["solar"] / a["verbrauch"] * 100, 1) if a["verbrauch"] > 0 else 0
    aut_heute = round(a["eigen"] / (a["eigen"] + a["netz"]) * 100, 1) if (a["eigen"] + a["netz"]) > 0 else 0
    payload = {
        "Umsatz_EUR_gesamt": round(a["umsatz"], 2), "Kosten_EUR_gesamt": round(a["kosten"], 2),
        "Ersparnis_EUR_gesamt": round(a["ersparnis"], 2), "CO2_Einsparung_kg_gesamt": round(a["co2"], 2),
        "Stromverbrauch_gesamt_kW": round(a["verbrauch"], 1), "Solarertrag_gesamt_kW": round(a["solar"], 1),
        "Autarkie_Durchschnitt": min(100.0, aut), "Autarkie_heute_Prozent": aut_heute, "Kunden_gesamt": a["kunden"],
        "Kunden_im_Markt_gesamt": int(a["im_markt"]), "Abfall_kg_gesamt": round(a["abfall"], 1),
        "Min_Gesundheit_Prozent": round(a["health_min"]), "Anzahl_Filialen": len(FILIALEN),
    }
    try:
        url = f"{BASE_URL}/api/plugins/telemetry/ASSET/{_KETTE_ID}/timeseries/ANY"
        r = _SESSION.post(url, json=payload, headers={"X-Authorization": f"Bearer {_JWT}"}, timeout=15)
        if r.status_code == 401:  # Token abgelaufen -> neu einloggen
            jwt_init()
            return
        flag = "OK" if r.status_code == 200 else f"HTTP {r.status_code}"
        print(f"{'Kette Gesamt':10s} | Umsatz {a['umsatz']:8.0f}EUR | Kosten {a['kosten']:7.2f} | "
              f"CO2 {a['co2']:6.1f}kg | Autarkie-Oe {min(100.0, aut):4.1f}% | schlechteste Gesundheit {round(a['health_min'])}% | {flag}")
    except Exception as e:
        print(f"  ! Aggregat-Fehler: {e}")


def backfill(days):
    """Schreibt 'days' Tage realistische Historie mit echten Zeitstempeln (pro Geraet),
    damit die Dashboards beim Demo-Start volle Kurven zeigen. Loest KEINE Alarme aus."""
    global INTERVALL_S, BACKFILL, BACKFILL_END, BACKFILL_DAYS
    STEP_MIN = 30                      # 30-Min-Raster -> ~8% des Free-Tier-Datenpunkt-Limits (1M) pro 7-Tage-Lauf
    INTERVALL_S = STEP_MIN * 60        # Akkumulation pro Schritt (kWh, Kunden ...)
    BACKFILL = True
    BACKFILL_DAYS = days
    end = datetime.now()
    BACKFILL_END = end
    start = end - timedelta(days=days)
    step = timedelta(minutes=STEP_MIN)
    n = int((end - start).total_seconds() // (STEP_MIN * 60))
    print(f"=== Backfill: {days} Tage Historie, {STEP_MIN}-Min-Raster (~{n} Punkte/Filiale) ===")

    for s in FILIALEN:                  # sauberer Start der Tageszaehler
        kunden_gesamt[s] = 0.0; transaktionen[s] = 0.0; netzbezug_kwh_heute[s] = 0.0
        solar_eigen_kwh_heute[s] = 0.0; lastspitze[s] = 0.0; im_markt[s] = 0.0

    buffers = {s: [] for s in FILIALEN}
    j = start
    cur_day = j.date()
    while j <= end:
        if j.date() != cur_day:         # Mitternacht -> Tageszaehler zuruecksetzen
            cur_day = j.date()
            for s in FILIALEN:
                kunden_gesamt[s] = 0.0; transaktionen[s] = 0.0; netzbezug_kwh_heute[s] = 0.0
                solar_eigen_kwh_heute[s] = 0.0; lastspitze[s] = 0.0
        ts = int(j.timestamp() * 1000)
        for stadt, fc in FILIALEN.items():
            tel, _, _ = compute_telemetry(stadt, fc, j, 0)
            buffers[stadt].append({"ts": ts, "values": dict(tel)})
        j += step

    for stadt, fc in FILIALEN.items():
        base = f"{BASE_URL}/api/v1/{fc['token']}"
        try:
            post(base, "/attributes", {"latitude": fc["lat"], "longitude": fc["lng"],
                                       "filialleiter": fc.get("leiter", ""), "region": fc.get("region", "")})
        except Exception as e:
            print(f"  ! Attribut-Fehler {stadt}: {e}")
        readings = buffers[stadt]
        sent = 0
        for i in range(0, len(readings), 200):     # in Bloecken senden
            chunk = readings[i:i + 200]
            try:
                if post(base, "/telemetry", chunk) == 200:
                    sent += len(chunk)
            except Exception as e:
                print(f"  ! Backfill-Fehler {stadt}: {e}")
                break
        print(f"  {stadt:10s}: {sent}/{len(readings)} Punkte gesendet")
    print("=== Backfill fertig. Jetzt 'python thingsboard_emulator.py --demo' fuer die Live-Alarme. ===")


def main():
    global DEMO, INTERVALL_S
    ap = argparse.ArgumentParser(description="Isarkorb IoT-Emulator")
    ap.add_argument("--demo", action="store_true",
                    help="Getaktete 5-Minuten-Demo-Choreografie (loest alle Alarme nacheinander aus).")
    ap.add_argument("--backfill", type=int, metavar="TAGE", default=0,
                    help="Schreibt TAGE Tage realistische Historie (mit Zeitstempeln) und beendet sich dann.")
    args = ap.parse_args()
    if args.backfill > 0:
        backfill(args.backfill)
        return
    DEMO = args.demo
    if DEMO:
        INTERVALL_S = DEMO_INTERVALL_S

    print("=== Isarkorb IoT-Emulator (Phase 3) ===")
    print(f"Server: {BASE_URL} | {len(FILIALEN)} Filialen | Intervall {INTERVALL_S}s")
    print("Tipp: 'Save Timeseries' -> Default TTL = 86400 (1 Tag).")
    if DEMO:
        demo_banner()
    else:
        print("(Normalbetrieb. Fuer die getaktete Alarm-Demo: python thingsboard_emulator.py --demo)\n")
    jwt_init()
    try:
        while True:
            tageswechsel()
            j = effektive_zeit()
            elapsed = time.time() - _T0
            metriken = []
            for stadt, fc in FILIALEN.items():
                m = sync(stadt, fc, j, elapsed)
                if m:
                    metriken.append(m)
            sende_aggregat(metriken)
            if DEMO:
                print(f"--- t={int(elapsed % DEMO_DAUER_S):3d}s / {DEMO_DAUER_S}s " + "-" * 95)
            else:
                print("-" * 120)
            time.sleep(INTERVALL_S)
    except KeyboardInterrupt:
        print("\n=== Beendet ===")


if __name__ == "__main__":
    main()
