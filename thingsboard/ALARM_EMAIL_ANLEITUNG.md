# Alarm-E-Mail bei CRITICAL an `jochum.justus@hm.edu`

Ziel: Bei einem **CRITICAL-Alarm** (Alarm Rules 2.0) automatisch eine E-Mail an
`jochum.justus@hm.edu` senden — zuverlässig, einmal pro Alarm, für die Live-Demo
auf **ThingsBoard Cloud 4.3.x** (`eu.thingsboard.cloud`).

---

## TL;DR / Empfehlung

**Empfohlener Weg: Notification Center** (Notifications → Notification rules,
Trigger-Typ *Alarm*). Begründung:

- Der **Alarm-Trigger feuert garantiert genau einmal pro Alarm-Event** — auch
  bei Alarmen aus eigenständigen **Alarm Rules 2.0** (die nicht in einer Rule
  Chain liegen). Kein Telemetrie-Spam.
- Eingebauter **Severity-Filter** (Alarm severity list → nur `CRITICAL`) und
  **Alarm-Type-Filter**.
- Kein JSON, keine Rule-Chain-Bastelei, sehr demo-stabil.

**Die einzige Hürde:** Das Notification Center sendet E-Mail **nur an
Plattform-User**, nicht an eine beliebige freie Adresse. Lösung: Man legt
`jochum.justus@hm.edu` **einmalig als ThingsBoard-User an** (z. B. als
Customer-User). Dieser User muss sich **nie einloggen** und **kein Passwort
aktivieren** — die E-Mail-Adresse genügt als Notification-Ziel. Damit geht die
Mail zuverlässig an `jochum.justus@hm.edu`, **auch wenn das nicht die
TB-Login-Adresse ist**.

> Wenn man partout **keinen** zusätzlichen User anlegen will, gibt es die
> **Rule-Chain-Alternative** (Abschnitt "Alternative B"). Sie kann an eine
> beliebige freie Adresse senden, ist aber für Alarm Rules 2.0 fummeliger
> (Trigger = generisches Lifecycle-Event, Severity-Filter per Script).

---

## Voraussetzung: Outgoing Mail Server (SMTP)

E-Mail-Versand braucht einen ausgehenden Mailserver.

- **ThingsBoard Cloud stellt standardmäßig einen System-Mailserver bereit**
  (vom TB-Cloud-System-Administrator). Solange unter
  **Settings → Mail server** die Option **"Use system mail server settings"**
  aktiv ist, kannst du sofort Mails versenden — du musst nichts konfigurieren.
- Prüfen: oben rechts **Account/Zahnrad → Settings → Mail server**. Steht dort
  "Use system mail server settings" (Haken gesetzt), ist alles bereit.
- Optional eigener SMTP (z. B. eigene Absenderadresse): Haken entfernen,
  *Mail from* setzen, Provider wählen (SendGrid / Gmail / Office 365 / Custom).
  Für die Demo **nicht nötig** — System-SMTP reicht.

---

## EMPFOHLEN — Weg A: Notification Center

Menü links: **Notification center** (Glocken-Symbol) → Reiter **Recipients**,
**Templates**, **Rules**.

### Schritt 0 (einmalig): Empfänger-User anlegen

Damit `jochum.justus@hm.edu` als Plattform-User existiert.

1. **Customers** → einen Customer öffnen (oder neu anlegen, z. B. "Demo
   Empfänger").
2. Reiter **Users** → **+ (Add user)**.
3. **Email:** `jochum.justus@hm.edu`
4. **First name:** `Justus`  ·  **Last name:** `Jochum` (frei wählbar — wird in
   `${recipientFirstName}` etc. genutzt).
5. Speichern. Im Dialog **"Display activation link"**: Link einfach schließen —
   **eine Aktivierung/Login ist für E-Mail-Notifications nicht erforderlich.**
   Die Adresse ist jetzt als Notification-Ziel verwendbar.

### Schritt 1: Recipient (Notification Target) anlegen

**Notification center → Recipients → + Add recipients group**

- **Name:** `Filialleitung Demo`
- **Type:** `Platform users`
- **Filter by:** wähle so, dass nur dein User getroffen wird, am robustesten:
  - **User filter:** `Customer users` → **Customer:** den Customer aus
    Schritt 0 ("Demo Empfänger") wählen.
  - (Alternativ **User filter:** `Tenant administrators`, falls
    `jochum.justus@hm.edu` als Tenant-Admin angelegt wurde.)
- Speichern.

### Schritt 2: Template anlegen

**Notification center → Templates → + Add notification template**

Reiter **Setup:**
- **Name:** `CRITICAL Alarm E-Mail`
- **Notification type:** `Alarm`
- **Delivery methods:** Haken bei **Email** (Web optional dazu).

Reiter **Email** (Compose):
- **Subject:**
  ```
  [CRITICAL] ${alarmType} – Filiale ${alarmOriginatorName}
  ```
- **Message (Body):**
  ```
  Es liegt ein kritischer Alarm vor.

  Alarm-Typ:   ${alarmType}
  Schweregrad: ${alarmSeverity:upperCase}
  Filiale/Gerät: ${alarmOriginatorName}
  Status/Aktion: ${action}

  Bitte umgehend prüfen.
  ```

> Verfügbare Variablen (verifiziert): `${alarmType}`, `${alarmSeverity}`,
> `${alarmStatus}`, `${alarmOriginatorName}`, `${alarmOriginatorEntityType}`,
> `${alarmOriginatorLabel}`, `${action}`, sowie `${recipientFirstName}` /
> `${recipientEmail}`. Suffixe `:upperCase` / `:lowerCase` / `:capitalize`
> sind möglich (z. B. `${alarmSeverity:upperCase}`).
>
> **Hinweis "Filiale":** Da die Alarm Rules mit `propagate:false` auf
> Device-Ebene laufen, ist der Originator das Gerät selbst.
> `${alarmOriginatorName}` = Gerätename. Enthält der Gerätename die Filiale
> (z. B. `Filiale-Muenchen-Kuehltheke`), passt das direkt. Andernfalls die
> Filiale in den Gerätenamen aufnehmen oder `${alarmOriginatorLabel}` nutzen.

- Speichern.

### Schritt 3: Notification Rule anlegen

**Notification center → Rules → + Add rule**

**Basic settings:**
- **Name:** `CRITICAL → Mail an Jochum`
- **Trigger:** `Alarm`
- **Template:** `CRITICAL Alarm E-Mail` (aus Schritt 2)

**Alarm trigger settings (Filter):**
- **Alarm type list:** *Any type* — oder explizit die 4 Typen eintragen:
  `Kuehlkette zu warm`, `Gefrierkette zu warm`, `Wartung Kompressor faellig`,
  `Kuehlung Defekt (Tuer zu)`.
- **Alarm severity list:** **nur `Critical`** auswählen → so wird WARNING
  ignoriert.
- **Notify on:** **`Created`** anhaken (für Demo nur "Created" = eine Mail pro
  neuem Alarm). Optional zusätzlich "Severity changed", wenn ein Alarm von
  WARNING auf CRITICAL hochgestuft werden soll.

**Escalation chain / Recipients:**
- **First recipient group / Stage 1:** `Filialleitung Demo` (aus Schritt 1).
- Keine weiteren Stufen / Delays nötig.
- **Stop escalation when alarm becomes:** optional `Cleared`/`Acknowledged`.

- Speichern.

### Schritt 4: Test (Live-Demo)

1. Telemetrie so einspielen, dass eine CRITICAL-Bedingung erfüllt ist
   (z. B. `Kuehlzone_1_Temp` > 9 → Alarm **Kuehlkette zu warm / CRITICAL**;
   oder `Kuehl_Defekt` > 0 → **Kuehlung Defekt (Tuer zu) / CRITICAL**).
2. Alarm erscheint unter **Alarms**.
3. Posteingang `jochum.justus@hm.edu` prüfen — Betreff
   `[CRITICAL] Kuehlkette zu warm – Filiale ...`.

> **Demo-Tipp:** Absender ist die System-Adresse von TB Cloud — sie kann im
> Spam landen. Vorher einmal testen und ggf. als "kein Spam" markieren.

---

## Alternative B: Rule Chain (an beliebige freie Adresse, ohne User-Anlage)

Nutzen, wenn man **keinen** TB-User anlegen will. Kann direkt an
`jochum.justus@hm.edu` senden (freies `to`-Feld), nutzt System-SMTP.

**Wichtige Ehrlichkeit zu Alarm Rules 2.0:** Eigenständige Alarm Rules liegen
**nicht** in einer Rule Chain. Es gibt daher **keine "Alarm Created"-Relation**,
an die man andocken kann (die existiert nur stromabwärts von einem
*Create Alarm*- oder *Device Profile*-Node). Was passiert: Beim Anlegen/Ändern
eines Alarms wird ein **Lifecycle-Event (`ENTITY_CREATED` / `ENTITY_UPDATED`)
mit dem Alarm-Objekt an die Root Rule Chain des Originators** geschickt. Darauf
hängt man den E-Mail-Zweig — mit einem Script-Filter, der auf
`msg.severity == "CRITICAL"` und Neu-Anlage prüft. Das feuert **einmal pro
Alarm-Event** (nicht pro Telemetrie-Sample).

Eine fertige, importierbare Rule Chain liegt unter:
`thingsboard/rule-chains/alarm_email_benachrichtigung.json`

### Aufbau der Chain (4 Nodes)

1. **Message Type Switch** (Eingang) → Ausgang **"Entity Created"** und
   **"Entity Updated"** weiter zu …
2. **Filter (Script, TBEL):** lässt nur kritische, neue Alarme durch:
   ```javascript
   // nur Alarm-Objekte mit Severity CRITICAL
   return msg.severity === 'CRITICAL' && msg.type != null;
   ```
3. **To Email** (`TbMsgToEmailNode`): baut die SEND_EMAIL-Nachricht
   - **From:** (leer/Default) · **To:** `jochum.justus@hm.edu`
   - **Subject:** `[CRITICAL] ${alarmType} – ${originatorName}`
   - **Body:** Alarm-Typ / Severity / Filiale (Plain text)
4. **Send Email** (`TbSendEmailNode`): **Use system SMTP settings = true**

### Einbinden in TB

1. **Rule chains → Import rule chain** → Datei
   `alarm_email_benachrichtigung.json` wählen → Import.
2. Variante 1 (eigene Chain): Die importierte Chain als **Root** setzen ist
   **nicht** sinnvoll, weil deine bestehende `root_rule_chain.json` dann
   verloren ginge. Stattdessen:
3. Variante 2 (empfohlen): Öffne deine **bestehende Root Rule Chain**, füge die
   3 Nodes (Script-Filter → To Email → Send Email) hinzu und verbinde den
   **Message Type Switch**-Ausgang **"Entity Created"** (und optional
   **"Entity Updated"**) mit dem Script-Filter. Die importierte JSON dient dabei
   als **Vorlage zum Abschauen der exakten Feldwerte**.

> **Warum trotzdem Weg A empfohlen ist:** Bei Alarm Rules 2.0 ist der
> Lifecycle-Event-Pfad weniger offensichtlich/dokumentiert als der native
> Alarm-Trigger des Notification Centers, und der Severity-Filter muss per
> Script gemacht werden. Für eine **zuverlässige Live-Demo** ist Weg A robuster.

---

## Quellen

- Notification Center (Cloud): https://thingsboard.io/docs/paas/user-guide/notifications/
- Notification Center (CE): https://thingsboard.io/docs/user-guide/notifications/
- Notification rule triggers (Alarm-Trigger, Severity-Filter): https://thingsboard.io/docs/reference/notification-system/rule-triggers/
- Notification template parameters (Variablen): https://thingsboard.io/docs/reference/notification-system/template-parameters/
- Send Email on Alarm (Rezept): https://thingsboard.io/docs/pe/recipes/send-email-alarm/
- Mail server configuration (Cloud, System-SMTP): https://thingsboard.io/docs/paas/user-guide/ui/mail-settings/
- Alarm Rules 2.0 (TB 4.3 Blog): https://thingsboard.io/blog/thingsboard-4-3-alarm-rules-2-0-enhanced-calculated-fields-api-keys-and-more/
- Alarms & Rule-Engine-Integration (Lifecycle-Events): https://thingsboard.io/docs/user-guide/alarms/ , https://hackmd.io/@tb/H1ENtSSGn
- To Email Node: https://thingsboard.io/docs/user-guide/rule-engine-2-0/nodes/transformation/to-email/
- Send Email Node: https://thingsboard.io/docs/user-guide/rule-engine-2-0/nodes/external/send-email/
- Send Alarm Email to Customer (Rule-Chain-Tutorial): https://thingsboard.io/docs/user-guide/rule-engine-2-0/tutorials/send-email-to-customer/
