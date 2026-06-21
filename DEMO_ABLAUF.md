# 5-Minuten-Demo-Drehbuch — Isarkorb IoT-Demonstrator

**Ziel:** In 5 Minuten alle Alarme + alle Kernfunktionen live zeigen. Der Emulator
(`thingsboard_emulator.py --demo`) fährt eine getaktete 300-Sekunden-Choreografie,
die jeden Alarm nacheinander auslöst und wieder sauber löscht. Die Choreografie
**loopt alle 5 Minuten** — ihr könnt also beliebig oft proben.

---

## Pre-Flight-Checkliste (vor dem Vortrag, einmalig)

- [ ] **4 Alarm-Regeln importiert/aktualisiert** in ThingsBoard (Rule Engine → Alarm Rules):
  `kuehlkette_zu_warm.json`, `gefrierkette_zu_warm.json`, `wartung_kompressor_faellig.json` (Typo-Fix!), `kuehlung_defekt.json` (neu).
  → jeder Regel die **Filiale-Devices** (bzw. das Device-Profil) als Geltungsbereich zuweisen, sonst feuert nichts.
- [ ] **Ketten-Aggregat aktiv:** `export TB_USERNAME=…` und `export TB_PASSWORD=…` gesetzt **und** Asset
  `Isarkorb GmbH` existiert. Sonst bleibt die Premium-Kopfzeile (Umsatz/Kosten/CO₂/Kunden gesamt) leer.
- [ ] **Historie laden (einmalig, ~1 Min, KEIN Asset/Login nötig):** `python thingsboard_emulator.py --backfill 7`
  → schreibt 1 Woche realistische Verläufe in alle Filial-Devices (Temperatur-/Energie-/Vibrationskurven gefüllt,
  München-Kompressor steht danach knapp unter der Wartungsschwelle 4,5).
- [ ] **Dashboard-Zeitfenster:** Übersichts-/Verlaufs-Dashboards auf **„letzte 24 Stunden"** (zeigt die Backfill-Historie).
  Für den Live-Alarm-Moment ist die **rot werdende Alarm-Tabelle** das Signal; optional einen Temperatur-Chart auf
  **„letzte 15 Min"** zoomen, um die Rampe live zu sehen.
- [ ] **Live-Skript starten** (kurz vor dem Vortrag): `python thingsboard_emulator.py --demo`. So timen, dass ihr
  **bei `t=0s`** eines frischen Zyklus beginnt (Terminal zeigt `t=  0s`).

> **Optional, +1 Wow:** Ein kleines Karten-Widget für `Kuehl_Diagnose` (Markdown/Value-Card) aufs Filial-Dashboard —
> dann steht beim Tür-offen-Szenario wörtlich „Tür offen – erwartete Erwärmung" statt nur einer roten Temperatur.

---

## Rollen (Team)
- **A — Erzähler/Use-Case** · **B — ThingsBoard-Klicks** · **C — Technik/Datenfluss** · **D — Alarm-Ansage**

---

## Minutengenaues Drehbuch (synchron zur Emulator-Uhr `t`)

### Min 0:00–0:20 · Big Picture & Leitstand *(A + C, B klickt)*
- A: Use-Case in 2 Sätzen. C zeigt **Hierarchie Kette→Region→Filiale** + Datenfluss-Diagramm
  („Simulator → Device → Calc Fields/Alarm Rules → Asset-Aggregat → Dashboard").
- B öffnet **Premium-Leitstand**: KPI-Kopfzeile (Umsatz/Kosten/CO₂/Kunden gesamt), Autarkie- & Gesundheits-Gauge,
  Filialen-Ranking, Energiemix, Karte. *(Dank Warm-up gefüllt.)*

### Min 0:20–1:15 · 🔴 Kühlkette-Defekt Hamburg *(D + B)*
- Emulator fährt **Hamburg** Kühlzone 4 → 9,5 °C, **Tür zu**.
- Live: **„Kuehlkette zu warm"** springt WARNING → **CRITICAL**, zusätzlich **„Kuehlung Defekt (Tür zu)"**.
- D: „Tür ist zu, Temperatur steigt trotzdem → **echter Defekt**." B zeigt die rot werdende Alarmtabelle.

### Min 1:25–2:15 · 🟡 Plausibilität Köln (der „Aha") *(D + B)*
- Emulator fährt **Köln** Kühlzone 4 → 8 °C, aber **Tür 240 s offen**.
- Live: nur **WARNING „Kuehlkette zu warm"**, **KEIN** Defekt-Alarm. `Kuehl_Diagnose` = „Tür offen – erwartete Erwärmung".
- D: „Gleiche Temperatur wie eben — aber das System weiß: **Tür offen ≠ Defekt**. Das ist die Plausibilitätsprüfung."
  *(Das ist euer stärkster inhaltlicher Moment — Abschnitt 5 belohnt genau das.)*

### Min 2:25–3:20 · 🔴 Gefrierkette Frankfurt *(D + B)*
- Emulator fährt **Frankfurt** Gefrierzone −19 → −11 °C → **„Gefrierkette zu warm"** WARNING → CRITICAL.
- C: kurz die **Calculated Fields** (Energiekostenquote, Kosten/Kunde) an einer Filiale zeigen — „rechnet ThingsBoard serverseitig".

### Min 3:30–4:45 · 🟠 Predictive Maintenance München *(C + D)*
- Emulator fährt **München** Kompressor-Vibration 4 → 7,5 mm/s → **„Wartung Kompressor faellig"** WARNING → CRITICAL.
- B zeigt den **Kompressor-Trend** (Vibration + `Gesundheitsindex_Prozent` fällt) und **`Tage_bis_Wartung`** sinkt.
- C: „Nicht nur Schwellwert — ein **Forecast** sagt, wann gewartet werden muss."

### Min 4:45–5:00 · Reset, HACCP-Report & Ausblick *(A + B)*
- Alle Werte zurück im grünen Bereich → Alarme **clearen sich selbst** (saubere Tabelle vor Publikum).
- B zeigt das generierte **HACCP-PDF** (Temperaturen + Alarmhistorie = automatischer Hygiene-Nachweis).
- A: Ausblick (Zone-2-Ausbau, automatischer Report-Versand, Skalierung).

---

## Fallback (kein Live-Emulator möglich)
Vorab einen Zyklus mitschneiden (Screenshots/kurzes Bildschirmvideo der Alarmtabelle + Charts) und die Sequenz
erzählen. Einen aktiven CRITICAL-Alarm „eingefroren" zeigen, dann das geklärte Protokoll.

## Was im Hintergrund läuft (für Rückfragen in der Diskussion)
- **Datenfluss:** HTTP `POST /api/v1/<token>/telemetry` je Filiale; Ketten-Summen per JWT auf das **Asset**.
- **Funktionslogik:** liegt in **Calculated Fields** + **Alarm Rules 2.0** (nicht in der Default-Rule-Chain — ehrlich so sagen).
- **Plausibilität:** Emulator setzt `Kuehl_Defekt` nur bei *warm UND Tür zu*; offene Tür wird als erwartete Erwärmung erkannt.
