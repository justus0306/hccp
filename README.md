# Isarkorb — IoT-Plattform-Demonstrator (ThingsBoard)

Demonstrator für **HM Business School, „Informationssysteme II – IoT-Plattformen"** (Prof. Ertl).

## Die Story

**Isarkorb GmbH** — gegründet **2026** in **München** von drei Freunden: **Mika, Justus und Marco**.
Davor betrieben die drei **„Bavaria Tactical Trading"** — lukrativ, aber moralisch zunehmend fragwürdig.
Irgendwann war Schluss: Sie machten den **Exit**, nahmen das Kapital und wollten etwas **Ruhigeres,
Ehrlicheres** aufbauen — einen hippen, regionalen Frischemarkt. Mit dem Exit-Erlös eröffneten sie auf
einen Schlag **5 Filialen** (München = Flagship, dazu Berlin, Hamburg, Köln, Frankfurt). Die Idee:
Bio-Frische, kurze Wege, wenig Verschwendung, viel Technik.

**So ruhig wurde es dann doch nicht.** Mit fünf Märkten gleichzeitig wurde jede Filiale zur Insel:
Kühltemperaturen landen per Klemmbrett im Ordner, Energiekosten sieht man erst auf der Monatsrechnung,
Kompressor-Defekte kommen ohne Vorwarnung — schon in den ersten Wochen fiel über Nacht ein Kühlraum aus,
die halbe Frischetheke war hin, dazu Auditrisiko nach HACCP. Drei Ex-Unternehmer, fünf Märkte, keine
zentrale Sicht.

**Unsere Lösung (dieser Demonstrator):** Mika, Justus und Marco bauen einen zentralen IoT-Leitstand auf
ThingsBoard. Jede Filiale streamt live Daten; die Plattform rechnet KPIs, alarmiert bei Grenzwerten (inkl.
Tür-vs-Defekt-Plausibilität), benachrichtigt per E-Mail, erzeugt HACCP-Reports und aggregiert alles auf
Ketten-Ebene. Drei Domänen in einer Plattform:

- **HACCP-Kühlketten-Monitoring** — Kühl-/Gefrierzonen-Temperaturen, gesetzlicher Hygiene-Nachweis.
- **Energiemanagement** — Verbrauch, Solarertrag, Autarkie, Lastspitzen, Tageskosten/CO₂.
- **Predictive Maintenance** — Kompressor-Vibration & -Gesundheit, Wartungs-Forecast.

Datengrundlage ist ein **realistischer Python-Emulator**, der pro Filiale ~40 Telemetrie-Werte sendet;
die Plattformlogik (KPIs, Alarme, Aggregation, Reporting, Benachrichtigung) läuft in ThingsBoard.

---

## 1. Was ist im Paket

```
isarkorb-demonstrator/
├── README.md                         ← diese Datei
├── DEMO_ABLAUF.md                    ← minutengenaues 5-Minuten-Demo-Drehbuch
├── emulator/
│   ├── thingsboard_emulator.py       ← Daten-Emulator (--backfill / --demo)
│   └── filialen_config.json          ← base_url + 5 Filialen mit festen Tokens (liegt fertig bei)
└── thingsboard/
    ├── devices_bulk_import.csv       ← 5 Filial-Devices (feste Tokens, passend zur config)
    ├── assets_bulk_import.csv        ← Ketten- + Region-Assets
    ├── ALARM_EMAIL_ANLEITUNG.md      ← E-Mail-Benachrichtigung einrichten (an jochum.justus@hm.edu)
    ├── profiles/                     ← Asset-Profile (Kette/Region/Filiale) + Device-Profile
    ├── calculated-fields/            ← 3 Server-KPIs (Netzbezugs-/Energiekostenquote, Kosten/Kunde)
    ├── alarm-rules/                  ← 4 Alarm-Regeln (+ Zone-Fallbacks)
    ├── rule-chains/                  ← Root/Edge-Chain + optionale E-Mail-Chain
    ├── dashboards/                   ← 4 Dashboards (inkl. Isarkorb Leitstand Premium)
    └── report/                       ← HACCP-PDF-Report
```

> **Kein Setup-Skript nötig:** Die Devices kommen aus `thingsboard/devices_bulk_import.csv` (5 Filialen mit festen
> Tokens), und die passende `emulator/filialen_config.json` liegt **fertig im Paket** (`base_url` = eu.thingsboard.cloud,
> dieselben Tokens + lat/lng/Leiter/Region). Nichts abtippen — CSV importieren (Schritt 3), Emulator starten.

---

## 2. Architektur & Datenfluss

```
  Emulator (Python, HTTP)                ThingsBoard Cloud (eu.thingsboard.cloud, v4.3)
  ┌────────────────────┐    Telemetrie   ┌──────────────────────────────────────────────┐
  │ 5 Filialen          │ ───────────────►│ Devices (Isarkorb-Sensorhub)                 │
  │ Berlin/Hamburg/      │  /api/v1/<tok>  │   │                                          │
  │ München/Köln/FFM     │   /telemetry    │   ├─► Save Timeseries (Root Rule Chain)      │
  │                      │                 │   ├─► Calculated Fields  → KPI-Keys           │
  │ Ketten-Summen        │ ──JWT(REST)──► │   └─► Alarm Rules 2.0    → Alarme             │
  │ (Aggregat)           │  ASSET-Telem.   │           │                                   │
  └────────────────────┘                  │           └─► Notification → E-Mail (CRITICAL)│
                                          │ Asset-Hierarchie: Kette ▸ Region ▸ Filiale    │
                                          │ Dashboards (Leitstand/Premium/HACCP) + PDF    │
                                          └──────────────────────────────────────────────┘
```

**Plattformkomponenten (für die Diskussion wichtig):** Die Funktionslogik liegt bewusst in
**Calculated Fields + Alarm Rules 2.0** (moderne TB-4.x-Bausteine), **nicht** in Custom-Rule-Chains —
die Root-Chain macht nur Standard-Persistenz. Bitte in der Präsentation so benennen.

---

## 3. Import-Reihenfolge in ThingsBoard

> Menüpfade für TB Cloud 4.3. Reihenfolge einhalten — spätere Schritte referenzieren frühere.

1. **Ketten-Asset per CSV anlegen (einmal importieren).** `thingsboard/assets_bulk_import.csv` über
   *Entities → Assets → Import* einspielen (Spalten `name,type,label`) → legt **3 Assets** an: `Isarkorb GmbH`
   (Typ „Kette") + `Region Süd` + `Region Nord`. Das Ketten-Asset ist nötig, damit die Premium-Kopfzeile
   (Ketten-Summen) Werte zeigt.
   > ⚠️ **TB-Cloud-Free-Tier erlaubt nur 5 Assets.** Deshalb sind die **Filialen KEINE Assets, sondern die 5 Devices**
   > (Isarkorb-Sensorhub). Die Asset-Profile `profiles/*.json` nur importieren, wenn du sprechende Beschreibungen willst.

   *Optional (sichtbare Hierarchie Kette ▸ Region ▸ Filiale):* im Hierarchie-Editor die 2 Regionen unter die Kette und
   die 5 Filial-Devices unter die Regionen hängen (München/Frankfurt → Süd; Berlin/Hamburg/Köln → Nord).
2. **Device-Profil** (`profiles/device_isarkorb-sensorhub.json`) → *Profiles → Device profiles → Import*.
3. **Filialen-Devices per CSV** (`thingsboard/devices_bulk_import.csv`) → *Entities → Devices → Import device*.
   **Wichtig beim Spalten-Mapping:** `accessToken` als Spaltentyp **„Access token"** wählen (NICHT als Attribut!),
   damit die festen Tokens greifen — exakt dieselben stehen in `emulator/filialen_config.json`. Die Gerätenamen
   (`Isarkorb-Muenchen` …) enthalten die Filiale, sodass sie in Alarm-Mails auftaucht.
4. **Calculated Fields** (`calculated-fields/*.json`) → je Device/Profil als Calculated Field anlegen/importieren.
5. **Alarm Rules** (`alarm-rules/`): `kuehlkette_zu_warm.json`, `gefrierkette_zu_warm.json`,
   `wartung_kompressor_faellig.json`, `kuehlung_defekt.json` → *Alarm rules → Import* und **Geltungsbereich
   (Filiale-Devices) zuweisen**. *Falls TB die OR-über-zwei-Zonen-Datei beim Speichern beschneidet, nutzt die
   `*_zone1.json`/`*_zone2.json`-Fallbacks (zwei Regeln pro Zone, garantiert kompatibel).*
6. **Dashboards** (`dashboards/*.json`) → *Dashboards → Import*. Entity-Aliase lösen sich über den Filter
   automatisch auf; der Isarkorb Leitstand Premium braucht zusätzlich das gefüllte Ketten-Asset (Schritt 1 + Emulator-JWT).
7. **HACCP-Report** (`report/haccp_wochenbericht.json`) → *Reports → Import* (bzw. Report-Konfiguration).
8. **E-Mail-Benachrichtigung** → siehe **`thingsboard/ALARM_EMAIL_ANLEITUNG.md`** (empfohlen: Notification Center,
   Empfänger `jochum.justus@hm.edu` als Dummy-User; Alternative: Rule-Chain-Vorlage `rule-chains/alarm_email_benachrichtigung.json`).
9. **Ketten-Aggregat aktivieren:** `export TB_USERNAME=…` / `export TB_PASSWORD=…` setzen (sonst bleibt die
   Premium-Kopfzeile leer). Dann Emulator starten.

```bash
pip install requests
cd emulator
python thingsboard_emulator.py --backfill 7   # 1) EINMALIG: 1 Woche Historie -> Dashboards gefüllt (kein Asset/Login nötig)
python thingsboard_emulator.py --demo         # 2) LIVE: 5-Min-Choreografie löst alle Alarme nacheinander aus
python thingsboard_emulator.py                # (optional) realistischer Dauerbetrieb
```

---

## 4. Live-Demo (5 Minuten)

**Vorbereitung:** einmal `--backfill 7` laufen lassen (schreibt 1 Woche Verläufe → keine leeren Charts;
München-Kompressor steht danach knapp unter der Wartungsschwelle). Dann `--demo` für die Live-Alarme.

Vollständiges, minutengenaues Drehbuch in **`DEMO_ABLAUF.md`**. Kurz: `--demo` fährt eine
300-Sekunden-Choreografie, die **alle Alarme nacheinander** live auslöst und sauber löscht:

| t (s)     | Filiale   | Szenario                       | Alarm(e) |
|-----------|-----------|--------------------------------|----------|
| 20–75     | Hamburg   | Kühlzone 4→9,5 °C, **Tür zu**  | Kühlkette zu warm (W→C) **+ Kühlung Defekt** |
| 85–135    | Köln      | Kühlzone 4→8 °C, **Tür offen** | Kühlkette zu warm (W) → **kein** Defekt (Plausibilität!) |
| 145–200   | Frankfurt | Gefrierzone −19→−11 °C         | Gefrierkette zu warm (W→C) |
| 210–285   | München   | Vibration 4→7,5 mm/s           | Wartung Kompressor (W→C), Gesundheit fällt |

Bei jedem **CRITICAL** geht zusätzlich die **E-Mail an `jochum.justus@hm.edu`** raus (sofern Schritt 8 eingerichtet).

---

## 5. Was an der Implementierung verbessert wurde

Damit der Demonstrator vollständig **vorführbar** ist (Bewertungs-Schwerpunkt = Kriterium 3):

- 🔴 **Toter Alarm gefixt:** Tippfehler `Kpmpressor_Vibration_mm_s` → `Kompressor_Vibration_mm_s` (Wartungsalarm feuert jetzt).
- **Clear-Rules** in allen Alarmen → Alarme löschen sich selbst, kein dauerhaftes Rot.
- **Beide Zonen** überwacht (vorher nur Zone 1).
- **7 fehlende Per-Filiale-Keys** ergänzt (`Energiebilanz_kW`, `Umsatz_EUR_heute`, `Autarkie_Prozent`,
  `Gesundheitsindex_Prozent`, `Kaelte_Anteil_Prozent`, `Watt_pro_Kunde`, `Tage_bis_Wartung`) → keine leeren Widgets mehr.
- **Tür-vs-Defekt-Plausibilitätsprüfung** (`Kuehl_Defekt`/`Kuehl_Diagnose`) — Abschnitt-5-Bonus.
- **E-Mail-Benachrichtigung** bei CRITICAL — Abschnitt-5-Bonus.
- **Demo-Choreografie** + 13:00-Freeze entfernt (Charts zeigen jetzt Bewegung).

## 6. Mapping auf die Bewertungskriterien

- **Kriterium 3 (Schwerpunkt – Umfang/Komplexität/Funktionslogik):** Asset-Hierarchie, ~40 Telemetrie-Keys,
  Calculated-Field-KPIs, 4 Alarmtypen mit Hysterese + Plausibilität, Aggregation Device→Asset, 4 Dashboards,
  PDF-Report, E-Mail-Benachrichtigung. **Klar erfüllt bis übererfüllt.**
- **Abschnitt 5 (kreative Erweiterungen):** Plausibilitätsprüfung (Tür-vs-Defekt), Predictive-Maintenance-Forecast,
  automatisches HACCP-Reporting, E-Mail-Benachrichtigung — alle vier ausdrücklich belohnte Kategorien abgedeckt.

## 7. Bekannte Limitationen / nächste Schritte (Kriterium 4 – ehrlich)

- `dashboards/isarkorb_leitstand.json`: Karte nutzt eine **veraltete Map-FQN** (Premium/Berlin nutzen die neue) →
  auf `system.map` vereinheitlichen; Entities-Tabelle blendet die **Filial-Spalten** aus (`displayEntityName` aktivieren).
- `dashboards/berlin_-_filial-dashboard.json`: an eine **feste Device-UUID** gebunden → nach Re-Import leer; auf
  parametrisierten Alias umstellen.
- `report/haccp_wochenbericht.json`: Alarm-Zeitfenster **24 h** trotz „Wochenbericht" → auf 7 Tage stellen.
- Alarme `propagate:false` → Alarme bleiben auf Geräteebene; für standortübergreifende Aggregation
  `propagateToOwner:true`. (Betrifft auch den Filial-Namen in der E-Mail — siehe Anleitung.)
- Calc-Field-Dezimalstellen vereinheitlichen (Netzbezugsquote 0 → 1).

> Diese Punkte sind bewusst dokumentiert und eignen sich gut als „nächste Schritte"-Folie.
