# CAN-Bus-Logging: aktueller Stand

**Herkunft:** ausgelagert aus dem "Kurzüberblick"-Abschnitt von [`docs/logs/can-bus-status.md`](../logs/can-bus-status.md) (Reorg 18.09.2026, Inhalt unveraendert uebernommen). Ab jetzt hier direkt in-place aktualisieren, wenn sich der Stand aendert - das Logbuch bleibt das chronologische Protokoll mit den Herleitungen.

## Kurzüberblick: aktueller Stand (2026-09-30)

**Status 2026-11-30 — Dash 2 (`dash2_gui.py`): skaliert mit der Fenstergröße, seit 30.11. abends auf dem Pi (`71afe44`).**
Bei 1920×1080 pixelgleich zu Dash 1 (lokal geprüft), sonst wächst oder schrumpft alles mit gleichen Proportionen und
scharfer Schrift (16:9 mittig, Ränder in Hintergrundfarbe). Testmodus (Checkliste) entfernt. Dash 1 bleibt
unverändert als Rückfall: `echo 1 > /home/pi/canlogs/dash_version` + Neustart. Logbuch: „Dash 2: skaliert mit der
Fenstergröße…“ (30.11.). Plugins dürfen sich ohne Knopf selbst zeigen (`BUTTON`/`wants_screen`, SETUP.md).

**Status 2026-11-04 — Tankanzeige im Dash aus dem Kraftstoffzähler (seit 04.11. auf dem Pi; Init-0 des Gebers nach Zündung an wird seit 04.11. verworfen, Tankstopp 04.11. offline nachgespielt: Volltanken nach 3 s).**
Die KRAFTSTOFF-Kachel zeigt 100 % = 45 l nach dem Volltanken und 0 % = 9,5 l Rest, dazwischen linear. `can_backend.py`
zählt ab dem Volltanken `FuelConsumption_Counter` (0x420, 4710/l) herunter. Der Tankgeber erkennt nur noch Tankstopps
(gesättigt bei niedrigem Stand → 45 l) und Fahrten ohne Pi (Abweichung > 4 l → Geberwert). Der Stand liegt in
`/home/pi/canlogs/fuel_state.json`. Bisher stand nach dem Tanken ~2,3 l lang 90 %, weil der Geber sättigt.
Logbuch: „Tankanzeige aus dem Kraftstoffzähler…“ (04.11.). Seit 04.11. abends führt das Backend ein Tankbuch
(`canlogs/fuel_ledger.jsonl`, Liter je Log bei Start/Ende, Tankstopps); die Vcan-Simulation startet damit beim echten
Stand des Logs. Der Geber gleicht nur noch bei Zündung an ab (Median der ersten 3 s), in Fahrt nie: getankt wird
immer mit Zündung aus (Schwelle 5 l). Zweiter Anker: Sinkt der Geber nach dem Volltanken erstmals knapp aus der
Sättigung, gilt 42,6 l; das korrigiert die Füllstreuung von ±1 l. Logbuch: „Tankbuch…“, „Geber-Abgleich nur bei
Zündung an“, „Sättigungsende als zweiter Anker“ (04.11.).

**Status 2026-10-31 — Drehzahlbalken glimmt nach (Nutzerwunsch).** Fällt die Drehzahl (v. a. beim Hochschalten),
springen die Segmente auf 50 % Helligkeit (Sprung bleibt sichtbar) und blenden in 0,6 s auf die Ruhefarbe aus
(`RPM_GLOW_START`/`RPM_GLOW_S` in `dash_gui.py`). Gilt für jeden Drehzahlabfall, nicht nur fürs Hochschalten.
Auf dem Pi, **noch nicht während einer Fahrt gesehen**. Logbuch 31.10.

**Status 2026-10-31 — Momentanverbrauch im Dash (Nutzerwunsch).** KRAFTSTOFF-Kachel zeigt rechts neben dem
Füllstand den Verbrauch in gleicher Schriftgröße, die Einheit (`l/100km` bzw. `l/h`) klein mittig darunter. Darunter über dem gelben Tankbalken ein hellgelber Verbrauchsbalken 4,0–25 l/100km (im Stand leer). `can_backend.py` rechnet ihn aus 0x420 Byte2 (Kraftstoff, 4710 Schritte/l) und Byte1
(Weg, 0,1992 m/Schritt) über 1 s, dahinter seit 24.11. gleitender Mittelwert τ 0,6 s (`CONSUMPTION_EMA_TAU_S`, sprang sonst), also ohne den zu hohen `VehicleSpeed`; unter 4 km/h stattdessen `x,xl/h`
(beides Nutzerwunsch), Anzeige gedeckelt bei 99,9. Seit 31.10. auf dem Pi, **noch nicht live während einer Fahrt gesehen**. Logbuch 31.10.

**Status 2026-10-31 — Dekodierte Logs jetzt als Parquet.** `can_log_parser.py` schreibt `<log>_decoded.parquet`
(Spalten t/can_id/message/signal/value/value_text; Enum-Namen wie KeyState "ON" in `value_text`, `value` dann NaN)
statt `_decoded.csv` - ~20x kleiner, Dekodieren+Schreiben ~7x schneller. Seit 31.10. auch alle Altlogs (CSV geloescht;
nur die zwei Logs ohne Rohlog vom 20.09. haben noch eine CSV).
Lesen fürs Reverse Engineering: `can_log_parser.read_decoded(log_path, signals=[...])` (liest beide Formate) oder
`duckdb.sql("FROM 'data/can/<log>_decoded.parquet'")`; `pd.read_parquet` geht nicht (kein pyarrow). Details:
[`../logs/projekt-stand.md`](../logs/projekt-stand.md) "Nachtrag 31.10.".

**Status 2026-09-27 — Dash (`dash_gui.py`/`can_backend.py`) überarbeitet, im Repo, noch nicht auf dem Pi.**
Details im Logbuch ("Dash-Überarbeitung…"), Deploy-Schritte in [`pi-runtime-state.md`](pi-runtime-state.md).
Ein Backend-Ausfall wird erkannt (rote Meldung statt eingefrorenem Drive-Screen). Wert-Zeitstempel und REC-Timer
laufen monoton, NTP-Sprünge während der Fahrt verwerfen also nicht mehr TPMS/Öl und lassen den Timer nicht springen.
VMAX beginnt je Fahrt bei 0, Backend und Dash starten nach einem Absturz über `respawn.sh` neu. Der Drive-Screen
rendert nur noch, wenn er sichtbar ist, Drehzahlbalken und LEDs ohne Canvas-Neuaufbau. Ein Test prüft jedes vom
Dash gelesene Signal gegen Backend-Filter und DBC.


**Status 2026-09-30 — Byte-Sweep sauber neu, Werkzeuge bereinigt.** A/B über 50 Logs mit gleicher DBC: Die Zeitbasis-Korrektur ändert die gefundenen Kandidaten gegen OBD kaum (r_med +0,003), sie wirkt vor allem auf Skalen. Zwei Init-Artefakte in `can_byte_search.py` behoben: fast konstante Kandidaten (ein Init-Frame, z.B. `0x596`) und die Startphase der Anker (DSC_Status-Lampentest korrelierte mit sechs IDs). Die bereinigte Liste umfasst 58 statt 105 Paare. Offene, mäßige Kandidaten stehen in [`can-open-fields.md`](can-open-fields.md) Teil B: `0x20A` B2-3 (FuelCut/Lambda), `0x4FA` B2-3 (Last), `0x200` B6-7 (Last/MAP), `0x21F` B4-5 (MAP). `can_bitsearch.py` hat neue Hinweise (Auflösung/Layout/MSB). Werkzeug-Stand, Schwellen und Testfälle mit bekannter Lösung stehen im Skill `.claude/skills/mx5-can-reverse-engineering/SKILL.md`. **Offen:** Das Ranking in `can_bitsearch` rundet R² auf 2 Stellen, die „Entscheidung“ ist dadurch oft eine Teilspanne oder das falsche Layout. Die Skala von `SteeringRate_Abs_maybe` liegt nach zwei Ankern eher bei ~0,48 als bei 0,5 deg/s/LSB, die Einheit der EPS-Referenz ist unbestätigt. `0x3D0` B6-7 gegen den Bremsdruck (r −0,68) ist nur in 1 Log gesehen. `can_anchor_sweep` hält OBD-Anker per Sample-and-hold, seine Skalen also nicht übernehmen. Logbuch: Abschnitte 29.09. und 30.09.

**Status 2026-09-29 — Resampling-Fehler in den Sweep-Werkzeugen behoben, OBD-Skalen nachgerechnet.** `can_byte_search._resample` und `can_find_native_counterpart.py` hatten dünne OBD-Referenzen linear interpoliert, was R² und Skala drückte. Nachrechnung (`scripts/can_obd_scale_recheck.py`, alle 50 Logs): Kupplung ist exakt `% = 0,5·raw` (bisher 0,4665·raw+0,56, +7,2 %), Bremsdruck +2,4 %, `ActualEnginePercentTorque` +2,6 %, `BattSensor_Voltage_maybe` passt besser zu 0,002 V/LSB. Spannungen, Tank und Lenkrate sind bestätigt (±1,5 %). Bremsdruck, Moment und Batteriesensor sind in die DBC übernommen und die `*_decoded.csv` umgerechnet. Datalake neu aufgebaut, `braking_model.py` neu gerechnet, auf dem Pi deployt (PR #39, in `main`). Logbuch: "Resampling in den Sweep-Werkzeugen korrigiert…".

**Status 2026-09-28 — acht No-RTC-Versätze per `data/can_clock_offsets.json` korrigiert.** Die Handy-IMU-Zuordnung (`can_phone_imu_sweep.py`) lieferte die wahre Startzeit von `14_163711`, `14_173057`, `17_084511`, `17_131635`, `17_133436`, `18_093544`, `18_162411` und `18_165510` (−26 s bis +5,1 h). `log_start_epoch()` nimmt dafür Dateiname + Versatz, ohne umzubenennen. Nach dem Neubau passt CAN-Speed zur Handy-Speed auf ≤ 1,1 s, alle acht Logs haben jetzt dlg-GPS. `DLG_GPS_EXCLUDE` ist auf `18_170350`/`26_154000` geschrumpft. Kurvenanalyse nicht betroffen. `18_170350`/`_171150` sind vermutlich auch falsch datiert, es gibt aber keinen Anker. Logbuch: "No-RTC-Versätze aus der Handy-Zuordnung…".

**Status 2026-09-27 abends — sechster No-RTC-Fall per GPX korrigiert.** `candump-2026-09-27_144352`/`_150720` → `_163940`/`_170308` (+6948 s gegen `20260927-163740.gpx`, RMSE 1,6/3,5 km/h; NTP-Logs desselben Tages liefern ±0 s als Gegenprobe). Die Pipeline nimmt GPX jetzt als Zeitanker, ordnet Tracks nach Zeitüberlappung zu (ein Track kann mehrere Logs abdecken) und übernimmt keine `.log.gz.tmp` vom Pi mehr. GPX-Download aus dem Drive seit 01.10. automatisch (rclone, nach `data/can/`), spät eintreffende GPX werden leeren Zuordnungen nachträglich zugeordnet. CAN-Logs ohne GPX bekommen jetzt das GPS der überlappenden dlg (18 Logs, alle auf ≤ 2 s geprüft; 5 per `DLG_GPS_EXCLUDE` ausgeschlossen, darunter `14_163711`, das 68 s falsch datiert ist); seit 28.09. korrigiert, siehe oben). Logbuch: "Pipeline-Absturz an `.log.gz.tmp`…".

**Status 2026-09-26 abends — Fahrtag mit Fahrzeugtests ausgewertet, fünfter No-RTC-Fall
korrigiert, Dongle-Konflikt gefunden.** Herleitung im Logbuch ("Fahrtag 26.09.…").

1. **Zeitkorrektur:** die sechs am 26.09. geholten Logs `candump-2026-09-19_235203`…`-20_020042`
   waren die heutigen Fahrten (Pi ohne NTP, Anker vom 19.09.). Per KnockRetard 97,5-100 % bitgenau
   gegen die dlg-Dateien neu datiert: `candump-2026-09-26_120029/120235/130440/135855/142216`,
   `_154000` nur geschätzt (±1,5 min, kein externer Anker); zwei Abendfahrten ohne dlg als
   `_180459`/`_184447` (geschätzt, bis ~2 min zu früh). Lokal und auf dem Pi umbenannt,
   Datalake neu gebaut.
2. **Dongle-Konflikt:** die schnelle Pollgruppe von `tpms_poller.py` (seit 19.09., ~170
   Anfragen/s auf 0x7E0) verdrängt den Handy-Dongle auf demselben Header: 19-29 % seiner Anfragen
   sehen zuerst unsere Antwort, 5-18 % bleiben unbeantwortet, die App fiel von ~19 auf 0
   Anfragen/s (dlg 142514 ohne jeden OBD-Kanal). Fix: Drosselung auf 5 Runden/s, solange fremde
   Anfragen auf 0x7DF/0x7E0 zu sehen sind - **am 26.09. um 18:57 auf den Pi deployt**, Wirkung an der nächsten Fahrt prüfen.
3. **Neue Signale aus den Tests:** `DriverSeatbelt_Buckled` (0x340 Bit 27), Beifahrer-Belegungscode
   (0x340 Byte3-High-Nibble, `PassengerSeatEmpty_maybe`/`PassengerSeatPending_maybe`),
   `EmergencyStopSignal_maybe` (0x09A Bit 61), `AvgFuelConsumption` (0x4F3 Byte4-5, Bordcomputer).
   `HighDecel_maybe` an zwei Vollbremsungen bestätigt.
4. **Kalibrierungen:** Kraftstoffzähler 0x420 Byte2 **absolut 4710 Schritte je Liter** (seit 27.12., Nutzerentscheid nach sechs Intervallen in Folge im Minus, Kette K+L+M; 28.11.–27.12. 4913; davor 4985 seit 26.10. lückenlose
   Voll-bis-Voll-Kette 16.09.→26.10., 5 Tankstopps, 144,45 l getankt, Rest je Intervall ≤ 1,0 l; zuvor 4834/l aus 16.→26.09.; der Bordcomputer rechnet mit 5025/l und zeigt 4 % zu wenig),
   Tankgeber `Fuel_Tank` → Liter ≈ 3,0 + 1,10 · roh (voll = 45 l laut Mazda), Wegzähler 0x420 Byte1 =
   0,1992 m/Schritt (gegen ODO statt VehicleSpeed).
   `VehicleSpeed` liegt ~3 % über GPS.
5. **TPMS vorne geklärt:** Tire1 = vorne links, Tire2 = vorne rechts (Nutzer füllte VR mit weniger
   Druck). Beifahrermasse 75 kg ist gewogen. Tankbeleg 34,4 l, siehe Logbuch.
6. **Blaue Shiftlights** waren echte ECU-Eingriffe (Drosselklappe schließt bei vollem Pedal,
   7121-7417/min, 0,2-0,8 s vor dem Schalten).
7. **Offene Fragen geklärt (spätabends):**
   - **Rückwärtsgang-Test C2** bestätigt `ReverseGear`. Die Quelle ist der
     PCM-Rückfahrschalter 0x165 Bit 24/25; `MT_Gear_Actual`=7 ist nur ein Initwert, 0x21D ist
     nicht beteiligt.
   - **Langer Limiter-Aufenthalt:** eine Momentrampe auf ~0, gehalten bis zum Gaswegnehmen.
     Kein Drehzahlregler und kein Kraftstoff-Cut; der Auslöser bleibt offen.
   - **27.09., 4. Gang:** zwei Eingriffe bei 7237/7233/min, erst nach ~1,55 s über 7000; ein
     Kontrollzug (7129/min, 0,68 s über 7000) ohne Eingriff. Damit ist ein reiner Zeitgeber
     widerlegt. Die beste Beschreibung sind jetzt gangabhängige Schwellen (Gang 2 ~7260-7410,
     Gang 3 ~7150-7190, Gang 4 ~7235). Die Momentuntergrenze beim Halten liegt bei 20-30 %
     statt 6,6 %. Logbuch "Soft-Limiter im 4. Gang".
   - `EmergencyStopSignal_maybe` und der Beifahrer-Belegungscode sind über alle Logs bestätigt,
     die `HighDecel_maybe`-Schwelle liegt bei ~0,6 g.
   - **Ganganzeige im Dash** zeigt jetzt R (0x09F Bit 0, neues `ReverseGear_IC`), N (Leerlaufschalter,
     ohne Flackern beim Schalten) und den 1. Gang im Stand zuverlässig; deployt 21:01, Live-Prüfung offen.
     Die Beifahrer-Leuchte hat kein eigenes CAN-Bit (Nutzerbeobachtung, Bit 30 ist keine Leuchte).
   - C9: gemessenes Lambda folgt dem Soll ohne Versatz.
   - **`VehicleSpeed` liest 2,9 % zu hoch** (70 dlg-Logs, GPS/VS = 0,971). Das betrifft
     absolute Werte des Fahrleistungsmodells, siehe `status/performance-model.md`.

**Status 2026-09-26 — Tempomat-Anzeige in der GASPEDAL-Kachel des Dash (Nutzerwunsch),
Trigger belegt, deployt (26.09. abends).** Details im Logbuch ("Tempomat-Anzeige in der
Gaspedal-Kachel…" und "Tempomat-Zustand gefunden…").

1. **`dash_gui.py`:** regelt der Tempomat und ist das Pedal losgelassen (`APP` ≤ 2 %), zeigt die
   Kachel die Drosselklappe `ETC_ACT` in **grüner Schrift** statt `APP`; Tempomat aus oder Fahrer
   gibt Gas → wieder `APP` in Normalfarbe (`_gas_card_source`).
2. **Trigger:** `0x165` `CC_Mode_Related` (357) **== 149** = Tempomat regelt bzw. übersteuert;
   141 = aus/bereit, 302 = Bremse/Stand. Belegt an `candump-2026-09-26_184447` (Tempomat bei
   ~52 und ~42 km/h) und `2026-09-19_163755` (bis 187 km/h). `CC_SetSpeed` bleibt dagegen nach dem
   Abbrechen gespeichert. Das opendbc-Bit `0x21F` Byte2 Bit0 existiert beim ND nicht (immer 0).
   Kein Backend-Zweig nötig: `0x165` liegt per DBC im Snapshot.
   **Seit 26.09. nachts** nutzt der Dash bevorzugt `0x0FD` Bit 61 (`CruiseActive_Inv`, 0 = regelt, 50 Hz)
   und fällt auf `0x165 == 149` zurück, wenn das Signal fehlt (`_cruise_active`). Noch nicht auf dem Pi.
3. **Geklärt (26.09. nachts, Logbuch "Tempomat-Tests…"):** 149 kommt nur nach SET (60/60 Starts
   mit dem SET-Puls auf `0x09D` Byte0 Bit5); der Hauptschalter allein ergibt 141. Es gibt
   außerdem ein 50-Hz-Flag `0x0FD` Bit 61 (0 = regelt, `CruiseActive_Inv`, deckungsgleich mit 149)
   und die Tastenpulse `CRU_CON_SW1` (SET/CANCEL/RES). Enden: Bremse, CANCEL-Taste oder Kupplung.

<details>
<summary>Vorheriger Stand (2026-09-26, Offline-Ausbeute)</summary>

**Status 2026-09-26 — Offline-Ausbeute: rund 30 neue bzw. korrigierte Signale allein aus den
vorhandenen Logs.** Vollständige Liste mit Formeln, Belegen und Fahrzeugtests:
[`status/can-open-fields.md`](can-open-fields.md). Herleitung im Logbuch ("Offline-Ausbeute…").

1. **Traktionskontrolle gefunden:** 0x211 Bit 40 (`TCS_Active_maybe`), die angeforderte
   Momentgrenze 0x211 Byte2-3 und die blinkende DSC-Leuchte (0x415 Byte0). `ABS_Active` bleibt
   dabei 0 - ein Traktionseingriff hat also ein eigenes Bit. Die am 15.09. verworfene Stelle war
   doch ein Eingriff (0,26 s); der alte Rarity-Scan konnte so kurze Flags nicht sehen.
2. **Rückwärtsgang gelöst:** 0x445 Bit 7 (`ReverseGear`), physikalisch bestätigt über das
   umgekehrte Gierraten-Vorzeichen (99,7 %). `MT_Gear_Actual` zeigt beim Rückwärtsfahren 0.
3. **Kraftstoff- und Wegzähler:** 0x420 Byte2 (~7 Schritte/g, r bis 0,999) und Byte1
   (0,209 m/Schritt, r=1,000). Im Datalake jetzt `FuelRate_CAN` in g/s.
4. **Außentemperatur war falsch dekodiert** (konstant 25,8 °C) - jetzt Byte7 von 0x420,
   vorläufig kalibriert. Außerdem: Bordnetz-, BCM-, Batteriesensor- und i-ELOOP-Kondensatorspannung,
   Batterie- und RCM-Temperatur, Kaltlauf-Leuchte (Schwelle exakt 55 °C), i-stop-Zustände
   (97 Stopps), Bremsschalter, Tür offen, starke Verzögerung, Kamera-Tempolimit, Spurkrümmung und
   Querversatz in der Spur, **Fahrbahnsteigung** (0x49C, r bis 0,96) und **Service-Restdistanz**
   (0x3D1, ersetzt das Müll-Signal `Mileage`).
5. **Neue Werkzeuge:** `can_offline_lab.py` (gecachte Frames), `can_rare_bits.py`,
   `can_natural_events.py`, `can_anchor_sweep.py`, `can_field_inspect.py`, `can_open_fields.py`.
6. **Datalake:** 19 neue Kanäle, `SCHEMA_VERSION` 5 (Init-/Ungültig-Werte gefiltert, `FuelRate_CAN` über 2-s-Fenster).

</details>

<details>
<summary>Vorheriger Stand (2026-09-20, Nachmittag)</summary>

**Status 2026-09-20 Nachmittag — ECU-Soft-Limiter-Zone an 2 weiteren Logs bestätigt (5
Eingriffe insgesamt), Klopfen UND Radschlupf/DSC als Auslöser ausgeschlossen, Live-Erkennung
im Renncockpit deployt (Shiftlights blitzen blau).** Details im Logbuch unten ("ECU-Soft-
Limiter…").

1. **5 von 7 Volllast-Zügen in den letzten beiden Logs vom 19.09. (163857 nachmittags,
   233619 abends) sind echte ECU-Eingriffe** (Drosselklappe/`ETC_ACT` schließt trotz
   `APP`=100%): 7273/7281/7439/7429/7307 U/min, in Gang 2 und 3. Die anderen 2 Züge
   (7215/7297 U/min) sind saubere, fahrerinitiierte Schaltvorgänge ohne ECU-Eingriff — `APP`
   fällt dort selbst, bevor die Drehzahl ihren Peak erreicht.
2. **`KnockRetard_CAN` springt bei keinem der 5 Eingriffe an** — Werte bleiben im üblichen
   Nahe-Null-Band (bzw. Datenlücke bei 2 der 5 Events), während echte Ausreißer im selben Log
   (bis −3,5) zu völlig anderen Zeitpunkten auftreten. Klopfen scheidet damit erneut als
   Auslöser aus (deckt sich mit dem Befund an Log `150438`).
3. **Radschlupf/Traktionskontrolle ebenfalls ausgeschlossen:** max. Spread zwischen den 4
   `WheelSpeed_CAN`-Kanälen bei allen 5 Events ≤2,3 km/h — klar unter dem dokumentierten
   Rauschboden von 4,5 km/h (selbst bei unbeschleunigter Geradeausfahrt). `ABS_Active_CAN`
   und `DSC_Status_CAN` durchgehend 0. **Der tatsächliche Auslöser des Soft-Limiters bleibt
   offen** — weder Klopfen noch Traktionsverlust erklären ihn.
4. **Live-Erkennung im Dash implementiert:** `dash_gui.py` prüft jetzt RPM>7000 & `APP`≥99%
   & `ETC_ACT`<90 (alle drei bereits live vorhanden, kein zusätzliches Polling nötig — siehe
   `status/pi-runtime-state.md` zur `tpms_poller.py`-Kette, die `ETC_ACT` liefert) und lässt
   die Shiftlight-Reihe bei Treffer mit 8 Hz komplett blau blinken statt der normalen
   RPM-Zonenfarbe. Deployt und auf dem Pi neu gestartet, `dash_gui.py`+`test_dash_gui.py`
   md5-identisch zum Repo (siehe `status/pi-runtime-state.md`).

</details>

<details>
<summary>Vorheriger Stand (2026-09-20, Vormittag)</summary>

**Status 2026-09-20 — KnockRetard-PID gefunden (DID 0x03EC, Mode 0x22, herstellerspezifisch),
jetzt live gepollt und rückwirkend aus jedem CAN-Log dekodierbar.** Details im Logbuch unten
("KnockingRetard-PID gefunden…").

1. **`KnockRetard` = DID `0x03EC`** (PCM, 0x7E0/0x7E8), Formel `signed_int16(raw)/512` —
   per Korrelation gegen ein Y-Splitter-Log identifiziert (73% der App-Werte bitgenau,
   R²=0,958). Keine SAE-J1979-Standard-PID, wie die gestrige Websuche schon vermuten ließ.
2. `scripts/tpms_poller.py` pollt die DID jetzt in derselben schnellen, intervallfreien
   Gruppe wie Lambda+Drosselklappe — deployt auf den Pi (Dienst lief beim Deploy nicht).
3. `scripts/can_log_parser.py`/`build_datalake.py` dekodieren die DID jetzt generisch aus
   JEDEM CAN-Log (neuer Kanal `KnockRetard_CAN`) — `SCHEMA_VERSION` hochgezählt, voller
   Re-Ingest aller Logs angestoßen.
4. ~~Vorzeichen/physikalische Bedeutung weiterhin ungeklärt~~ – **zweite unabhängige
   Bestätigung erhalten** (siehe Punkt 5): 81% bitgenau statt 73%, r=0,997. Vorzeichen selbst
   (Werte überwiegend ≤0) bleibt weiterhin ungeklärt.
5. **Vierter No-RTC-Fall gefunden+behoben:** `candump-2026-09-19_165600` war tatsächlich der
   fehlende Y-Splitter-Log für den Abendtest (`2026-09-19 233619`) — Dateiname UND
   Frame-Zeitstempel gleichermassen falsch (kein Widerspruch, den `log_start_epoch()` fangen
   könnte), nur per externem Abgleich gegen das dlg auffindbar. Umbenannt auf
   `candump-2026-09-19_233436` (wahre Startzeit 23:34:36), Datalake neu gebaut. **Bonus:**
   der dritte WOT-Zug an diesem Tag lässt sich jetzt mit echtem RPM/APP/Gear statt
   Speed-Modell prüfen — bestätigt die 7150-7300-U/min-Limiterzone aus Punkt weiter unten
   ("ECU-Soft-Limiter") als reales Fahrerschaltverhalten knapp an der Grenze, kein
   Widerspruch. Siehe Logbuch "Viertes No-RTC-Vorkommnis…".

</details>

<details>
<summary>Vorheriger Stand (2026-09-19)</summary>

**Status 2026-09-19 — ECU-Soft-Limiter im 3. Gang gefunden (vor dem nominellen Redline),
`tpms_poller.py` um Drosselklappen-PID + schnelle Poll-Gruppe erweitert, KnockingRetard-PID
weiterhin unbekannt.** Details im Logbuch unten ("Drosselklappen-PID ergänzt…" und "ECU
begrenzt im 3. Gang…").

1. **Drosselklappenstellung (Mode-1-PID 0x11) neu in `tpms_poller.py`**, zusammen mit Lambda
   (0x44) in einer neuen schnellen Poll-Gruppe (`OBD1_FAST_PIDS`) ohne Intervall-Gate — Takt
   nur noch durch die ECU-Antwortzeit begrenzt. Batteriespannung bleibt bewusst langsam
   (10s-Takt wie Öl). Deployt auf den Pi, aber der Dienst lief beim Deploy nicht (kein
   CAN-Adapter dran) — aktiv erst beim nächsten Start.
2. **ECU-Eingriff im 3. Gang gefunden:** Log `2026-09-19 150438`, Volllast-Zug 77→137,5 km/h.
   Ab modellierter (nicht gemessener — kein Drehzahlkanal in diesem Log) Drehzahl von
   ~7100-7150 U/min schließt die ECU selbst die Drosselklappe (`ETC_ACT` bricht von 86° auf
   ~11° ein, Drehmoment 91%→0%) — spürbar vor dem nominellen 7500er-Redline.
3. **Klopfen als Auslöser nicht belegbar:** `TimingAdvance` steigt bis zum Cut sauber
   monoton, keine Klopf-typische Einbruch-Signatur davor. Ein echter Klopf-Kanal
   (`KnockingRetard`) fehlt in diesem Log komplett.
4. **`KnockingRetard`-PID weiterhin unbekannt** — keine SAE-J1979-Standard-PID, herstellerspezifisch
   (siehe "Bekannte offene Punkte" unten). Nutzer pollt sie jetzt selbst per Handy-App parallel
   zu einer Wiederholung des Drehzahl-Max-Tests; Auswertung ab 2026-09-20.

</details>

<details>
<summary>Vorheriger Stand (2026-09-16)</summary>

**Status 2026-09-16 — Renncockpit-Ansicht für den Pi gebaut, ein echter Zuverlässigkeits-
und ein echter Performance-Bug gefunden und gefixt.** Details im Logbuch unten
("Renncockpit-Ansicht implementiert…" bis "…TPMS zurück in die Ribbon + Performance-
Untersuchung"), volle Design-Historie inkl. Mockup-Vergleich im Chat-Verlauf der Nacht.

1. **Renncockpit-Ansicht (`DriveDashPanel`)** ersetzt den Status-/Testmodus-Screen auf dem
   Touchdisplay automatisch, sobald `EngineRPM > 300` bei laufendem Logging — RPM-Rundinstrument
   (Skala bis 8, Redline 7000–7400 bestätigt), Gas/Bremse/Kupplung als vertikale Balken,
   Lenkwinkel- und G-Kreis-Box, TPMS als 2×2-Raster neben Öl/Kühlwasser/Tank. Über mehrere
   Runden nach Nutzer-Feedback iteriert (Web-Mockup als Vorlage, dann eine handgezeichnete
   Korrektur-Skizze umgesetzt).
2. **Zuverlässigkeitsbug gefunden und gefixt:** ein angeschnittenes Ecken-Design (Chamfer) ließ
   auf dem Pi (Wayland/labwc) wiederholt und unvorhersehbar Panels leer — lokal auf X11 nie
   reproduzierbar, zwei Techniken probiert, beide fragil. Zurückgebaut auf einfache,
   nicht überlappende `tk.Frame`-Panels (`make_panel()`) — seither stabil.
3. **Performance-Bug mit echtem Profiling gefunden (`py-spy`, nicht geraten):**
   `StatusGui.update_state()` blendete beim Screen-Wechsel alte Panels nicht zuverlässig aus,
   die liefen mit eigenem 300ms-Timer unsichtbar weiter mit. Gefixt — Refresh-Kadenz spürbar
   verbessert, Median trifft jetzt die 300ms-Vorgabe exakt.
4. **Offen, noch nicht bei echter Fahrt verifiziert:** ein Rest an Latenz-Ausreißern (bis ~1s)
   blieb auch nach dem Fix — Verdacht auf ein Artefakt der Test-Simulation (`vcan0` kennt anders
   als der echte 500kbit-Bus keine Bandbreitenbremse), nicht bewiesen. Bei der nächsten echten
   Fahrt gezielt auf Ruckeln achten.

Diagnose-Instrumentierung (`MX5_PERF_DEBUG=1`, No-Op im Normalbetrieb) bleibt dauerhaft im Code.

</details>

<details>
<summary>Vorheriger Stand (2026-09-15)</summary>

**Status 2026-09-15 — drei Kernpunkte gelöst.** Details jeweils im Logbuch unten,
Gesamtplan in [`can-deep-search-plan.md`](../plans/can-deep-search-plan.md).

1. **ABS-Eingriffsindikator gefunden** (`ABS_Active`, 0x211 Bit 42) — das seit Wochen
   offene Kernziel. Möglich wurde es durch die Heimfahrt vom 15.09., das erste Log mit
   echten Regeleingriffen.
2. **Motoröltemperatur erschlossen** (DID 0x1310) — wird nicht gebroadcastet und vom Handy
   nur sporadisch abgefragt; seit 15.09. pollt der Pi sie selbst alle 10 s. Formel dreifach
   unabhängig bestätigt. Vom Nutzer ausdrücklich als wichtiger Kanal markiert.
3. **Der verworfene UDS-Verkehr** — `obd_from_can.py` las nur 1 von 4 Headern und keine
   ISO-TP-Multiframes. Behoben: sieben zusätzliche echte Messkanäle aus jedem Y-Kabel-Log.

Dabei wurden **drei früher als abgeschlossen geführte Befunde widerlegt** (0x86-Lenkwinkel
ist linear statt nichtlinear; OBD-Fusion liest nichts nativ mit; DID 0x1310 ist die
Öltemperatur, nicht der Kilometerstand) und ein Root-Cause-Bug gefunden, durch den in
**jedem** früheren Sweep beide Beschleunigungsanker stillschweigend fehlten.

Neue Werkzeuge: `can_opendbc_crosscheck.py`, `can_field_segmentation.py` (READ,
referenzfrei), `can_event_bit_diff.py`, `can_find_native_counterpart.py`, `uds_did_sweep.py`.

</details>

<details>
<summary>Vorheriger Stand (2026-09-14)</summary>


**Status:** Vollautomatisches CAN-Logging läuft produktiv seit 2026-09-11 (KeyState-getriggert,
ein Log pro Fahrt, kein manueller Schritt nötig). Die DBC-Dekodierung deckt praktisch alle
bekannten Signale fehlerfrei ab (mehrere stille Decode-Fehler gefunden und behoben, siehe unten).
Kupplung, Tankfüllstand und Bremsdruck sind gegen echte OBD-Referenzwerte kalibriert. Erste
CAN-Kanäle (Drehzahl, Speed, Gas, Bremse, Lenkwinkel, Kupplung, Radgeschwindigkeiten) sind ins
bestehende Fahrleistungsmodell integriert und über mehrere Modelle (Beschleunigung, Bremsen, Vmax)
validiert. TPMS ist jetzt live am Fahrzeug bestätigt (siehe unten). Ein zweiter, bisher
unentdeckter Fall des Pi-Uhr-ohne-RTC-Bugs wurde gefunden und behoben (zwei CAN-Logs waren
~2:43-2:45h falsch datiert). Das Touchdisplay-GUI hatte einen >2s-Gauge-Lag, der auf zwei
konkrete Ursachen zurückgeführt und gefixt wurde (noch nicht live verifiziert). **Größter Sprung
heute:** OBD-Werte lassen sich jetzt direkt aus jedem CAN-Log dekodieren (kein Handy/`.dlg`
mehr nötig, framegenau statt zeitversatz-geschätzt) — darauf aufbauend ein wiederverwendbares
Byte-Sweep-Tool gebaut, das 3 neue CAN-Signale gefunden und die `SteeringAngle_related`-
"schwaches Signal"-Frage als Messmethoden-Artefakt aufgelöst hat (siehe Logbuch, Abschnitt
"CAN-Byte-Search-Projekt").

</details>

**Offline-Ausbeute 2026-09-26:** die neuen Signale (TCS, Rückwärtsgang, Spannungen,
Kraftstoff-/Wegzähler, i-stop, Kamera u. a.) stehen gesammelt in
[`status/can-open-fields.md`](can-open-fields.md) Teil A; die Liste unten ist noch der Stand davor.

### Hardware & Infrastruktur
- **Adapter:** DSD TECH SH-C31A (CANable 2.0) am OBD-Port, nur HS-CAN (`can0`), 500 kbit,
  R120=OFF (kein Busende, Adapter hängt nur als Stich am Bus).
- **Pi:** Hostname **`car`** (umbenannt 2026-09-13, vorher `ras8` – der Name kollidierte im
  mDNS mit einem anderen Gerät im Netz). Erreichbar unter `pi@192.168.0.247` bzw. `car.local`,
  passwortloses SSH + sudo, Debian 12 Bookworm.
  - Root-Dateisystem läuft schreibgeschützt mit RAM-Overlay (`overlayroot`, `recurse=0`) – nur
    `/home/pi/canlogs` (USB-Stick, seit 10.10. SanDisk Ultra Flair 128 GB an USB 3) ist persistent. Systemänderungen dauerhaft per
    `overlayroot-chroot` (siehe `scripts/pi-config/SETUP.md`).
  - `can-logger.service` (systemd, root, device-bound an `can0`) startet `session_logger.py`,
    das per `KeyState` (0x050) automatisch pro Fahrt ein `candump -l -r 16 MiB`-Log startet/stoppt.
    Gepackt wird seit 10.10. getrennt davon per `canlogs-pack.timer`, nur wenn kein candump läuft.
  - 10"-Touchdisplay: `dash_gui.py` (Kivy) + `can_backend.py` (seit 16.09., `status_gui.py` ist nur noch
    Fallback). Seit 30.11. läuft Nachfolger `dash2_gui.py` (skalierbar), Dash 1 bleibt als Rückfall. Was wann läuft: [`pi-runtime-state.md`](pi-runtime-state.md).
- **DBC:** `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc` ist die primäre, laufend gepflegte
  Datei (alle Fixes/Funde). `_HSCAN.dbc` bleibt bewusst unverändertes Upstream-Original
  (`berumiya/CAN_DBC_6thGenMazda`, CC-BY-4.0).

### Dekodierbare CAN-Datenpunkte
Alle gesicherten (nicht `_maybe`/`_related`) Signale aus der DBC, nach Funktion gruppiert.
✓ = bereits eigener Kanal im Datalake (`data/datalake.duckdb`), ⚠ = trotz unmarkierter
DBC-Definition durch eigene Analyse als fehlerhaft/unplausibel identifiziert – nicht blind
vertrauen, Details im Logbuch unten.

- **Antrieb/Motor:** EngineRPM✓ (rpm), APP_Accelerator_Pedal_Position✓ (%, Gaspedal),
  CoolantTemp✓ (°C), IAT_Sensor_No1✓ (°C), MAP_Manifold_absolute_pressure_sensor (kPa,
  Saugrohrdruck), VS1_Vaccum_Sensor_1 (kPa), MT_Gear_Actual✓ (0-6, Gang aus Drehzahl/v; 0 auch
  im Rückwärtsgang, 7 = Initwert ~2 s nach Zündung EIN), MT_Gear_Position/MT_Gear_Select/MT_Gear_Recommend (weitere
  Getriebe-Rohsignale), Clutch_Pedal_Position_raw✓ (0-199 roh, **kalibriert:**
  `CPP_PER_MZ% = 0,5·raw` (29.09. nachgerechnet, R²=1,000; die alte Formel 0,4665·raw+0,56 war ein Resampling-Artefakt), sein Duplikat `Clutch_Pedal_Position_related_2`@0x166
  2026-09-14 über alle 4 Logs mit OBD-Traffic bestätigt, r=0,999), Fuel_Tank✓ (roh 0x09E,
  **kalibriert:** `FLI% ≈ 2,486·raw-0,02`), `ActualEnginePercentTorque`✓ (0x167 Byte4, bis
  2026-09-15 `EngineLoad_or_Torque_pct_maybe`; ersetzte seinerzeit die Fehlannahme
  "MassAirFlowRate", 2026-09-14 cross-log bestätigt, 2026-09-15 per Übertragungstest gegen
  den Standard-PID 0x62 endgültig bestätigt und neu kalibriert – Details unten),
  EngineLoad_related_maybe (0x200,
  ebenfalls 2026-09-14 cross-log bestätigt, gleiche Last-Domäne, kein reines Duplikat),
  **`EngineTorque_related_maybe` (0x200 Bit 32-47, NEU 2026-09-20)** – über 4 Logs gegen
  `ActualEnginePercentTorque` bestätigt (r=0,62-0,82, Steigung 2,4-3,8/%-Punkt), aber nicht
  linear genug für eine Formel – Rohwert-Durchreichung wie `EngineRPM_related_3_maybe`, siehe
  Logbuch "Cluster-C-Kandidaten gegen den bekannten Fahrtverlauf geraten + validiert".
  **`FuelCut`✓ (0x0FD Byte5 Bit1, NEU 2026-09-15)** – Schubabschaltung; bei Soll-Lambda>1,9
  zu 99% gesetzt, außerhalb des Schubbetriebs zu 0,4%. Relevant fürs Schleppmoment, und zwar
  mit voller Botschaftsrate statt 1-2 Hz OBD-Polling.
  **`ActualEnginePercentTorque` (0x167 Byte4, 2026-09-15 von `_maybe` hochgestuft)** –
  Übertragungstest gegen den Standard-PID 0x62 über zwei Fahrten: R²=0,962. Kalibrierung neu
  gefittet `3,0242·raw−177,849` (RMSE 4,07 %p, auf beiden Fahrten besser als die alte Formel).
  EngineRPM_related_3_maybe (0x42B, **neu 2026-09-14**, Byte1-2, bisher komplett leere
  Botschaft – korreliert mit EngineRPM aber nur R²=0,44, kein reines Duplikat des
  bekannten "Drehzahl×2"-Signals auf 0x130, Rohwert-Durchreichung ohne Formel).
  **`IgnitionTick_related` (0x4FE, NEU 2026-09-21)** – gefunden bei der Suche nach einem
  Zeitstempel fürs No-RTC-Problem: extrem präziser 3,33Hz-System-Tick seit Zündung EIN
  (Periode über 3 Logs auf 0,000025 Variationskoeffizient identisch), springt aber bei
  jeder Zündung auf 0 zurück – kein Kalenderzeitstempel, siehe Logbuch.
- **Fahrdynamik (IMU, RCM):** Longitudinal_Acc_Raw✓ (G), Lateral_Acc_Raw✓ (G), YawRate_Raw✓
  (deg/s) – **2026-09-13: Vorzeichen korrigiert** (DBC nutzt SAE-Konvention +=links, Datalake
  jetzt durchgängig +=Rechtskurve wie der Rest des Projekts, siehe docs/logs/projekt-stand.md
  "Kurvenmodell, erster Baustein"). Beide Kanäle per Y-Splitter-Log (gleichzeitiges CAN+OBD,
  candump-2026-09-12_211833/2026-09-12 211851.dlg) quantitativ gegen das validierte
  OBD-Lenkwinkelmodell bestätigt: Lateral_Acc_Raw r=0,91/slope=1,05, YawRate_Raw
  r=0,95/slope=0,78 (Modell flacht bei schnellen Lenkumkehrungen ab, bekannter Caveat,
  siehe mx5_steering_angle-Memory), beide RCM-Signale intern konsistent (r=0,965). ⚠
  Longi_Acc_Corr/Lateral_Acc_Corr_maybe (HS_ABS, 0x78/0x79) – nachweislich fehlerhaft
  skaliert, RCM-Werte oben nutzen statt dieser. **YawRate_Corr (0x79) 2026-09-14 REPARIERT** –
  war keine echte Fehlmessung wie seine Geschwister, sondern eine nie überprüfte Formel aus
  der ursprünglichen Community-DBC; per Regression gegen YawRate_Raw neu kalibriert
  (`(0,133,-68,1)`, R²=0,89-0,92, cross-log r=0,94-1,00). **YawRate_related (0x78, neu
  2026-09-14):** Byte2-3, eigenständiges ABS-Modul-Gierratensignal, `≈0,0011·raw` deg/s,
  R²=0,91-0,96, über 5/5 Logs bestätigt – interessanter Ansatzpunkt für einen künftigen
  ABS/DSC-Eingriffsindikator (noch nicht gefunden). **AmbientTemp✓ (2026-09-15 GELÖST)** –
  war derselbe Bug-Typ wie BrakePressure (unsigned statt signed, plus falsche Skala/Offset);
  neue Formel `(0,0025, +32)` signed liefert plausible 3,8-25,9°C über 3 Logs (siehe Logbuch,
  Abschnitt "gitgc/mx5-miata-nd2-obd-can").
- **Bremse/ABS:** **`ABS_Active`✓ (0x211 HS_ABS Bit42, NEU 2026-09-15)** – der
  ABS-Eingriffsindikator, siehe Logbuch. Die Botschaft 0x211 war bis dahin komplett leer.
  BrakePressure✓ (bar) – Vorzeichen- UND Offsetfehler der Community-DBC
  gefunden und behoben (2026-09-12, jetzt `(0,0012413, +32,7986)`, R²=0,986 gegen
  echten OBD-Referenzkanal), kein Rollover-Sonderfall mehr nötig. BBP_Brake_Booster_Pressure_2/
  BARO_Barometric_pressure (kPa), WheelSpeed_1-4✓ (km/h, Sentinel 0xFFFF gefiltert),
  DSC_Status (nur System an/aus, kein Regelungseingriff), VehicleSpeed✓ (km/h).
- **Lenkung:** Steering_Wheel_Absolute_Angle✓ (deg) – Nullpunkt per GPS bestätigt (0,0°
  Median-Offset), Lock-to-Lock-Range ±490° bestätigt. **`SteeringRate_Abs_maybe`/`SteeringRate_Dir_maybe`
  (0x082 Byte5-7, NEU 2026-09-26):** Betrag (12 Bit, `44|12@1+`, 0,5 deg/s je LSB, nicht kalibriert)
  und Vorzeichen (Byte7 Bit0) der Lenkgeschwindigkeit; r=0,988-0,998 gegen die Ableitung des
  Winkels in allen 28 Logs, siehe Logbuch "Byte-Sweep-Neulauf…". `SteeringAngle_EPAS` (0x86, EPAS, früher
  `SteeringAngle_related`) – **2026-09-15 endgültig gelöst, die 09-14-Erklärung war falsch.**
  Das oberste Bit ist ein Gültigkeits-/Init-Flag (eigenes Signal `SteeringAngle_EPAS_Invalid`),
  kein Teil des Zahlenwerts; es ist nur in 0,0-0,5% der Frames gesetzt (Block am Logstart,
  Rohwert konstant 16000 = 0°) und drückte den Pearson von 1,00 auf 0,50. Nach Abtrennen ist
  das Signal **perfekt linear**: `0,1·raw − 1600` deg, R²=0,9997-0,99995, RMSE 0,65-0,94°
  über 6 Logs. Die frühere "stark nichtlinear"-Diagnose und die daraus gebaute
  Isotonic-Regression (`scripts/can_steering_angle_0x86.py`, R²=0,90, RMSE=10,5°) sind damit
  **obsolet**, ebenso die am 09-15 verworfene externe lineare Formel – sie war richtig. `SteeringAngle_EPAS_Coarse` (0x86, Bits 26|11) – **2026-09-15 korrigiert:** das frühere
  `SteeringAngle_related_3` saß auf den falschen Bits (Byte4-5). Der echte zweite Kanal liegt
  auf 26|11 und ist nach Verwerfen der Invalid-Frames ebenfalls perfekt linear
  (`1,6·raw − 1600`, R²=0,9997-0,9999, RMSE 0,72-1,07° über 5 Logs) – eine grob aufgelöste
  Zweitübertragung desselben Winkels, keine eigene Größe. Byte4-5 war Teil des Kanals (2026-09-26 aufgelöst: 15-Bit-Erweiterung, `SteeringAngle_EPAS_Abs_maybe`, nullpunktstabil, siehe Logbuch "0x086 Byte4-5 aufgelöst…").
  **`SteeringTorque_maybe` (0x240 Byte0, neu 2026-09-15)** – vermutlich das EPAS-Lenkmoment:
  Median exakt 0 im Stand und geradeaus, r gegen den Lenkwinkel nur 0,23-0,52 über das ganze
  Log aber 0,78-0,86 gefiltert auf >40 km/h (bei Parkiergeschwindigkeit dominiert der
  Reifenscrub), Streuung im Stand doppelt so hoch, und es läuft dem Winkel voraus.
  Einschränkung: nach Herausrechnen des Winkels bleiben nur r=0,14 gegen die
  Querbeschleunigung – keine unabhängige Querkraftmessung. Keine physikalische Einheit
  kalibrierbar, es gibt im Fahrzeug keinen Referenz-Momentenkanal.
  **`SteeringWheelSpeed_related` (0x082 Bit 49, NEU 2026-09-20; 2026-09-26 in der DBC durch das feinere `SteeringRate_Abs_maybe` + Vorzeichen `SteeringRate_Dir_maybe` ersetzt, dieselbe Größe, r=0,99 zwischen beiden)** – Lenkraddrehrate direkt
  neben `Steering_Wheel_Absolute_Angle` in derselben SSU-Botschaft, gegen `STEER_SPD_EPS`
  (EPS-Modul-DID) über 4 Logs bestätigt (r=0,98-0,995, `≈2,0·raw`) – Rohwert-Durchreichung,
  physikalische Einheit offen (auch die Referenz-DID selbst ist unkalibriert).
- **Zündung/Fahrzustand:** KeyState✓/KeyStateInv (OFF/ACC/ON/START), StarterInterLockSW
  (Anlasssperren-Schalter), Parking_Brake (springt bei Zündung ACC/OFF fest auf "Applied",
  nur bei Motor ON aussagekräftig), CC_SetSpeed (km/h, Tempomat-Soll).
- **Karosserie/Komfort:** DoorLeft/DoorRight (Labels im Original-DBC vertauscht, hier
  korrigiert), Trunk, Turn/TURN_SW (Blinker), HAZ_SW (Warnblinker),
  Headlight/LIGHT/PanelLight/F_FOG_RELAY/R_FOG_LAMP (Lichtfunktionen, LIGHT-Bit-Overlap-Bug
  2026-09-12 behoben), FrontWiper/RearWiper/Washer/WIP_F_INT (Wischer, noch nicht inhaltlich
  verifiziert), ROOM_FUSE (Innenraumlicht-Sicherung).
- **Fahrerassistenz:** BSM_Left/BSM_Right/BSM_Status/BSM_Warning (Toter-Winkel-Warner),
  LDWS_Status1/LDWS_Status2/LDWS_ON_Switch (Spurhalteassistent), SCBS_SBS_Status
  (Notbremsassistent), DSC_OFF_Switch/iStop_OFF_Switch (Deaktivierungsschalter),
  RoofGraphicStatus (Verdeckstatus).
- **Sonstiges:** `C001_ODO` (0x40A, exakter Gesamtkilometerstand, gegen Kombiinstrument
  bestätigt), **`DistanceToService_related`✓ (0x3D1, NEU 2026-09-21)** – Restkilometer bis
  nächster Service, exakt gegen `C001_ODO` kalibriert (R²=1,000000 über alle 34 Logs,
  `raw = 173764 − ODO_km`) – kein Kalenderdatum, siehe "Bekannte offene Punkte" unten. Das
  alte `Mileage`-Signal an derselben Stelle war Müllwerte und wurde entfernt (kollidierte
  außerdem mit dem neuen Fund, siehe Logbuch). `Date` (0x3D1) bleibt unklar/vermutlich
  bedeutungslos. Am 26.09. von der Offline-Ausbeute ein drittes Mal unabhängig gefunden (dort
  zunächst `Service_DistanceRemaining_maybe`, beim Merge vereinheitlicht). `C0xx_VIN_*` (Fahrgestellnummer, byte-order-Fehler behoben),
  HUD_Height/HUD_Height_Moving/HUD_Bright (Head-Up-Display),
  Key_hold/Key_notfound/Key_Batt/Key_fob/IC_Buzz/INFO_SW/CRU_CON_SW1 (Schlüssel/Bedienelemente),
  SpeedUnit/StopVehicle (Anzeigeeinstellungen).
- **GPS (begleitender Track, nicht CAN selbst):** Breite✓/Länge✓ (deg), Höhe✓ (m),
  GPS-Geschwindigkeit✓ (km/h).
- **Berechnete Ersatzgrößen (kein eigenes CAN-Byte, aber validiert):** echter Luftmassenstrom
  `MAF(g/s) ≈ 0,00019·(RPM·MAP) - 8,08` (R²=0,945); Drosselklappenstellung nur als Schätzung
  aus Pedal+Drehzahl (R²≈0,89), kein Broadcast-Signal gefunden.
- **Motoröltemperatur (DID 0x1310, NEU 2026-09-15):** `OilTemp_CAN`✓ (°C),
  Formel `((A·256)+B)/100−40`. Wird **nicht** gebroadcastet (Broadcast-Suche negativ) und der
  Standard-PID 0x5C wird vom Fahrzeug nicht unterstützt – deshalb pollt `tpms_poller.py` sie
  seit 15.09. selbst alle 10 s. Formel dreifach unabhängig bestätigt (Kaltstart Öl = Kühlwasser
  = Ansaugluft auf 0,3 °C; Warmlauf-Nachlauf bis 39 °C; warm 1,8 °C über dem Kühlwasser).
- **OBD-Kanäle direkt aus dem CAN-Log (neu 2026-09-14, 2026-09-15 stark erweitert):**
  Seit 15.09. werden **alle vier** UDS-Header dekodiert (vorher nur 0x7E0/0x7E8) und
  ISO-TP-Multiframes zusammengesetzt. Dadurch zusätzlich verfügbar: `MassAirFlow_CAN`✓ (g/s),
  `LambdaCommanded_CAN`✓ (SOLL-Lambda, kein Sondenmesswert!), `TimingAdvance_CAN`✓ (°),
  `EnginePercentTorque_CAN`✓ (%), sowie STEER_ANGL_EPS/STEER_SPD_EPS vom EPS-Modul (0x730).
  **`KnockRetard_CAN`✓ (°, NEU 2026-09-20):** DID `0x03EC` (PCM, herstellerspezifisch, keine
  SAE-Standard-PID), `signed_int16(raw)/512`, per Korrelation gegen ein Y-Splitter-Log
  identifiziert (73% bitgenau, R²=0,958) — Vorzeichen/Bedeutung noch nicht unabhängig
  bestätigt, siehe "Bekannte offene Punkte".
  Die gemessenen Sondenwerte liefert PID 0x34 – unterstützt, aber noch nicht abgefragt. wann immer das Y-Splitter-Kabel
  genutzt wird, sind die Handy-OBD-Requests/-Antworten (`0x7E0`/`0x7E8`) selbst im CAN-Log
  enthalten – `scripts/obd_from_can.py` dekodiert sie direkt daraus, ganz ohne `.dlg`-Datei
  und ohne die bisherige Zeitversatz-Schätzung zwischen zwei unabhängig getakteten Dateien.
  6 Mode-22-DIDs über 4 unabhängige Logs identisch zugeordnet (`scripts/map_obd_dids.py`):
  `AFR_MZ`, `BFP_PRE_MZ`, `ETC_ACT`, `CPP_PER_MZ`, `FLI` (alle mit klarer Formel, R²=0,99+),
  plus `TM_GEST` (vermutlich eine Bitmask, kein linearer Kanal). Das Y-Kabel ist inzwischen
  offenbar Standard bei jeder Fahrt, nicht mehr nur eine einmalige Kalibrierfahrt – 3 von 4
  Logs mit OBD-Traffic stammen vom 14.09.
- **TPMS (Reifendruck/-temperatur, 2026-09-13, live bestätigt 2026-09-14):** einziges Signal
  in diesem Projekt, das NICHT periodisch gebroadcastet wird – wird per aktivem UDS-Request
  (`scripts/tpms_poller.py`, Header 0x720, Mode 0x22, Poll-Intervall bewusst 120s) abgefragt,
  Antwort auf `0x728` (BO_ 1832, DBC-Multiplex nach PID). Läuft automatisch als zweiter
  Kindprozess in `session_logger.py` bei jeder Fahrt mit; Kollision mit dem Handy-OBD-Adapter
  am Y-Kabel geprüft und für unkritisch befunden (gilt für TPMS/Öl; die schnelle PCM-Gruppe seit
  19.09. war es NICHT, siehe Stand 2026-09-26 abends) (Handy sendet selbst durchgehend ~16-17
  Requests/s auf anderen Headern; eigene Zusatzlast nur ~0,005% der Busauslastung, siehe
  Logbuch). Werte erscheinen zusätzlich in vier GUI-Bildschirmecken (`TpmsCornersPanel` in
  `status_gui.py`). Tire3=Hinten Links, Tire4=Hinten Rechts bestätigt; **Tire1=Vorne Links, Tire2=Vorne Rechts seit 26.09. bestätigt** (Nutzer füllte VR mit weniger Druck, normierte Differenz Tire1−Tire2 0,027 → 0,085 bar); vorher: Tire1/Tire2=Vorderachse,
  Reihenfolge weiterhin offen (im GUI mit "*" markiert). Temperatur-PIDs (0x2A0A-0D) nur vom
  Nutzer per OBD getestet, noch nicht per CAN bestätigt. **Erste echte Auswertung
  (2026-09-14, `scripts/tpms_log_decode.py`, 2 Fahrten):** physikalisch plausibel (Druck
  steigt mit Temperatur, ideales Gasgesetz), Werte jetzt auch im Datalake
  (`TirePressure_CAN_Tire1-4`, `TireTemp_CAN_Tire1-4`, vorher in der DBC dekodiert aber nie
  in `CAN_SIGNAL_MAP` nachgetragen). **Auffällig, dem Nutzer noch nicht bestätigt:** Tire4
  (hinten rechts) liegt in beiden Fahrten durchgängig ~0,15-0,2 bar über den anderen drei
  Reifen.

- **Beifahrer-Gurtschloss (2026-09-20, bestätigt):** `0x340`/`HS_RCM` Byte3 Bit2
  (`PassengerSeatbelt_Buckled`) – 1 wenn der Beifahrergurt eingesteckt ist, 0 sonst. An 2
  unabhängigen Freitagslogs (18.09.) gegen exakte Nutzer-Zeitangaben verifiziert (Ein-/
  Aussteigen, An-/Abschnallen). Ist der Gurtschloss-Schalter, **keine** Gewichts-/
  Sitzbelegungserkennung – Details und offener Testfahrt-Punkt siehe Logbuch-Eintrag
  2026-09-20 und "Bekannte offene Punkte".

Aktuell im Datalake sind nur die ✓-markierten, durchgehend numerischen Telemetriekanäle
integriert (siehe `CAN_SIGNAL_MAP` in `scripts/build_datalake.py`) – Schalter/Status-Signale
sind genauso dekodierbar, aber bisher nicht übernommen (bei Bedarf leicht ergänzbar).

### Neue Analyse-Tools (2026-09-14, portiert aus CSS-Electronics/can-bus-reverse-engineering-skills)
Nach Durchsicht des CSS-Electronics-Artikels/-Repos zwei reine, hardwareunabhängige
Analysebausteine übernommen (Plan + Details siehe `mx5_can_bus_logging.md`), plus eigener
Workflow-Skill **`.claude/skills/mx5-can-reverse-engineering/SKILL.md`** (Schritt-für-
Schritt-Anleitung für künftige Reverse-Engineering-Sessions + Blueprint für eine mögliche
künftige Live-Referenz-Erfassung über SocketCAN, falls je ein Signal ganz ohne
OBD/CAN-Referenz gesucht werden muss):
- **`scripts/can_re_toolkit.py`** – agnostische Sentinel-/Ausreißer-Erkennung
  (`detect_extreme_outliers`, Median±MAD/Gap/Teleport, wert-/vorzeichenunabhängig),
  referenzfreie Plausibilität (`plausibility`), und bias-gated (nicht R²-gated)
  Scale/Offset-Nachkorrektur (`propose_round_calibration`, `propose_anchor_calibration`
  für Ruhezustand-Refits). Selbsttest: `python scripts/can_re_toolkit.py`.
- **`scripts/can_bitsearch.py`** – exhaustive Sub-Byte-Feldsuche (Startbit×Länge×
  Endianness×Sign) für eine einzelne CAN-ID gegen eine Referenz (OBD-DID oder anderes
  DBC-Signal), mit Parsimonie-Regel gegen Over-Wide-Reads (genau der TM_GEST-Dual-Column-
  Bug-Typ). Schließt die Lücke, dass `can_byte_search.py` nur ganze Bytes/Byte-Paare
  scannt. **Bekannte Grenze:** ohne Resolution-Refinement (bewusst nicht portiert, braucht
  Live-Sweep-Daten) kann bei glatten Signalen eine kürzere, kaum schlechter fittende
  Teilspanne gewinnen – das Tool druckt dann einen `[Auflösungshinweis]` mit dem
  längeren Alternativkandidaten. Selbsttest: `python scripts/can_bitsearch.py --demo`.
- **Sanity-Check der neuen Funktionen gegen bestehende Kalibrierungen:** BrakePressure-
  Offset (32,7986→33,0) und YawRate_Corr-Offset (-68,1→-68,0) könnten mit <0,5% bzw.
  <0,1% Bias aufgerundet werden (beide "auto"-sicher, niedrige Priorität, nicht
  angewendet). BrakePressure zeigt einen 15,3%-"Ausreißer"-Cluster bei mittlerer
  Konfidenz über einen breiten Wertebereich (33-114 bar) – sieht nach echten
  Bremsereignissen aus (bimodales Signal: meist ~0, selten hoch), nicht nach Sentinels;
  bei "medium confidence" bewusst nicht automatisch verworfen. Fuel_Tank/
  Clutch_Pedal_Position_raw ließen sich nicht sinnvoll prüfen – ihre DBC-Signal-Definition
  trägt noch die alte/rohe Skala (0,2 bzw. 1), die tatsächlich genutzten Formeln
  (`FLI%`, `CPP_PER_MZ%`) leben nur außerhalb der DBC.

### Bekannte offene Punkte
- **Datenlücken im candump seit 02.10.2026 (Stand 10.10. abends):** bis ~100 s je Fahrt in 0,1–4-s-Lücken
  im ~5-s-Takt. **Ursache belegt:** Der USB-Stick hängt beim Schreiben bis ~2–4 s, und der Default-Socket-Puffer
  von candump reicht nur ~0,1 s. Das Backend sah im selben Zeitraum keine Lücken, und zu Hause auf vcan0
  ließ es sich reproduzieren: 4,5 % Verlust mit Default-Puffer, 0 mit `-r 16 MiB` (~13 s Puffer). Der Fix ist
  deployt, und **seit 10.10. spätabends steckt ein schneller Stick** (SanDisk USB 3, `write()` max. 0,02 s statt
  bis 3 s). Nach der nächsten Fahrt Lücken je Log und `ifstats` prüfen. Ereignisse mit Lücke verwirft
  `shift_time_analysis`. Herleitung: `logs/can-bus-status.md` „Datenlücken im candump seit 02.10.2026“ und
  „Pi-Infrastruktur: Lücken zu Hause reproduziert…“.
- **Kein Datums-/Uhrzeitkanal fürs No-RTC-Problem gefunden (2026-09-21):** systematisch
  gesucht (bekanntes `Date`/`Mileage`-Signal, alle 41 UDS-Sub-Felder von `Central_Config_Index`,
  plus ein gezielter Cluster-B-Rückblick über alle 34 Logs auf "pro Log konstant, zwischen Logs
  unterschiedlich"-Felder) — nichts gefunden, das ein echtes Kalenderdatum trägt. Einziger echter
  Treffer war `DistanceToService_related` (Distanz-, nicht Zeit-basiert, siehe oben). Ein
  Fahrzeug-Kalenderkanal existiert vermutlich nur per aktiver UDS-Anfrage ans Kombiinstrument
  (wie `OilTemp`/`KnockRetard`, ebenfalls nicht gebroadcastet) — dafür fehlt noch ein gezielter
  DID-Sweep gegen das IC-Modul. Details: Logbuch, Abschnitt "Suche nach einem Datum/Uhrzeit-Kanal
  fürs No-RTC-Problem".
  **Zweite, ratenunabhängige Suche (2026-09-21):** über 600 unbekannte Felder systematisch auf
  Zähler-Verhalten geprüft (jede Taktrate, nicht nur 1Hz/pro-Frame) — bestes Ergebnis
  `IgnitionTick_related` (0x4FE, NEU in DBC), ein extrem präziser 3,33Hz-Tick (Periode über
  3 unabhängige Logs auf 0,000025 Variationskoeffizient identisch!), der aber bei jeder
  Zündung auf 0 zurückspringt — kein persistenter Zeitstempel. `C000_TOTAL_TIME` (0x40A,
  bereits bekannt) läuft zwar ohne Reset über alle 9 Tage durch, ist aber nachweislich
  kumulierte Betriebszeit (pausiert bei Motor aus), keine Wanduhr. Kein Kandidat gefunden,
  der das No-RTC-Problem löst. Details: Logbuch, Abschnitt "Zweite, systematische Suche nach
  einem Zaehler/Timestamp fuers No-RTC-Problem".
- **Vollständiges Feld-Clustering (2026-09-20):** alle 151 DBC-Botschaften über 32 Rohlogs in
  bekannt/statisch-unbelegt/dynamisch-unbelegt sortiert (`scripts/can_field_segmentation.py`,
  READ-Algorithmus). Ergebnis:
  [`data/can/can_field_clustering_2026-09-20.md`](../../data/can/can_field_clustering_2026-09-20.md)
  (74 Botschaften mit dynamischen unbelegten Feldern, davon 36 komplett unbekannt — Arbeitsliste
  für künftige `can_bitsearch.py`/`can_re_toolkit.py`-Sessions). Details/Cross-Referenzen zu den
  Punkten unten im Logbuch, Abschnitt "Vollständiges Feld-Clustering über alle Rohlogs".
  **Folgesession (2026-09-20, "…gegen den bekannten Fahrtverlauf geraten + validiert"):**
  Anker-Satz in `can_byte_search.py` erweitert (neue Signale + 5 Ereignis-Proxys wie
  `PROXY_limiter_active`), `--correlate`-Batch-Lauf über alle 32 Logs ergab 119 Kandidaten mit
  `hit_logs≥2 & r≥0,6`. Bestätigt und in die DBC übernommen: `EngineTorque_related_maybe`
  (0x200) und `SteeringWheelSpeed_related` (0x082, sehr sauber: r=0,98-0,995 über 4 Logs).
  Dabei einen echten **Bit-Indizierungs-Bug in `can_opendbc_crosscheck.py::signal_bit_indices()`**
  gefunden und behoben (falsche "covered"-Zuordnung für nicht byte-ausgerichtete Sub-Byte-
  Signale, betrifft praktisch jedes Flag/kleine Enum der DBC) — der vermeintliche `0x0FD` Bit
  20-Fund war dadurch in Wahrheit nur `MT_Gear_Actual` selbst, kein Falschpositiv der
  Korrelationsmethode. Details/Regressionstests siehe Logbuch. `--correlate` mit dem Fix erneut
  über alle Logs gelaufen — Rest der priorisierten Liste (u.a. `0x4F7`/`0x415` gegen
  `DSC_Status`) noch nicht einzeln geprüft.
- **NACHTRAG 2026-09-26 (Offline-Ausbeute):** ein Broadcast-Signal für die EINGESPRITZTE MENGE gibt
  es doch: `FuelConsumption_Counter` = 0x420 Byte2, umlaufender Zähler, ~7 Schritte/g, Rate
  r=0,99-0,999 gegen MAF/Lambda (Datalake `FuelRate_CAN`, siehe `status/can-open-fields.md`). Er
  wurde bisher übersehen, weil alle Sweeps monotone Reihen verwarfen. Die MID-Anzeige selbst
  (l/100km) ist damit nicht gefunden, lässt sich aber aus Zähler und Wegzähler (0x420 Byte1)
  berechnen. Der folgende Stand vom 20.09. ist insoweit überholt:
- **Momentanverbrauch (l/100km, Kombiinstrument-MID) – noch kein CAN-Signal gefunden, aber
  ein neuer, sauberer Kanal + ein vielversprechender Zusatzkandidat dabei entdeckt
  (2026-09-20, Auto bis 22.09. nicht verfügbar, daher Log-only-Kreativrunde):** weder
  Standard-OBD-PID `0x5E` noch Mode-22-DIDs noch mehrere HS-CAN-Byte-Sweeps (gepollter UND
  dichter nativer MAF-Proxy aus RPM×MAP, referenzfreie Feld-Segmentierung über alle 101
  Botschaften, Schubabschaltungs-Diskriminator-Test) liefern einen eigenständigen
  Verbrauchs-Kandidaten. **Entscheidender neuer Hebel:** Nutzer bestätigt, die
  MID-Anzeige aktualisiert nur alle paar hundert Meter (distanz-, nicht zeitgetaktet) – ein
  eigens gebauter Distanz-Sprung-Detektor (Wertänderung gegen zurückgelegte Strecke statt
  Zeit) fand darüber `0x977` (`HS_CMU_MMmonth`) Byte5-6: fällt exakt mit -4,000 Rohwert-Counts
  pro Odometer-km (r=-0,9999, 3/3 Logs) – **derselbe Kanal, den die parallele No-RTC-Uhr-Suche
  (siehe oben) unabhängig über eine Ganz-Log-Regression gegen `C001_ODO` fand** (zwei
  unabhängige Methoden, identisches Ergebnis) und der deshalb unter dem dort vergebenen Namen
  `DistanceToService_related` vereinheitlicht in der DBC steht, fahrverhaltensunabhängig
  (vermutlich Wartungsintervall, nicht Verbrauch) – löst nebenbei das alte "Mileage liefert
  nur Müllwerte"-Rätsel (war ein Dual-Column-Mix mit dem benachbarten Byte4). Das ebenfalls in
  `0x977` liegende Byte3-4 zeigt die bisher stärkste (aber noch instabile, R²=0,33-0,71)
  Korrelation mit RPM/MAF aller bisherigen Verbrauchskandidaten – nicht übernommen, aber
  vielversprechendster offener Faden. **Nächster belastbarer Schritt weiterhin:** aktiver
  UDS-DID-Sweep am stehenden Fahrzeug (`uds_did_sweep.py`) nach einer echten Einspritzzeit-DID
  – siehe Logbuch "Suche nach dem Momentanverbrauch…" und "Kreativ-Runde ohne Testfahrt".
- **Verbrauch aus MAF/Lambda berechnet und validiert (2026-09-20):** `fuel_g_s =
  MAF/(Lambda·14,7)` (FuelCut als Nullstellen-Override) liefert für Einzelfahrten
  plausible 5,8-8,6 l/100km. Über den längsten durchgehenden Y-Splitter-Abschnitt
  (10 Logs, 188 km) stimmt die Hochrechnung (7,0-7,1 l/100km) mit der Tankanzeige
  (0x9E Byte5, kalibriert an einem echten Tankvorgang: 150 Rohwert-Einheiten ≙ ~36 l
  Nutzerangabe → 0,24 l/Einheit) auf 7,53 l/100km überein (~6-7% Abweichung, für zwei
  unabhängige Methoden sehr gut). Löst nebenbei den alten "Fuel_Tank-Rohwert 0-21 zu
  niedrig"-Verdacht (war der bereits DBC-skalierte statt der rohe Wert). `fuel_g_s`
  ist jetzt eine einsatzbereite Rechengröße für Y-Splitter-Logs. Details: Logbuch
  "Kraftstofffluss aus MAF/Lambda berechnet…".
- ~~**`KnockingRetard`-PID unbekannt**~~ – **GELÖST 2026-09-20**: DID `0x03EC` (Mode 0x22,
  PCM-Header 0x7E0/0x7E8), Formel `signed_int16(raw)/512`, per Korrelation gegen ein
  Y-Splitter-Log identifiziert (73% der App-Werte bitgenau, R²=0,958) — siehe Logbuch
  "KnockingRetard-PID gefunden…". Läuft jetzt in `tpms_poller.py`s schneller Poll-Gruppe und
  wird generisch aus jedem CAN-Log dekodiert (`KnockRetard_CAN`). Zweite unabhängige
  Bestätigung am 2026-09-20 dazugekommen (81% bitgenau, r=0,997 — siehe Logbuch "Viertes
  No-RTC-Vorkommnis…"). **Vorzeichen 2026-09-25 per Indizien geklärt:** negativ = Zündrücknahme
  (Anteil <-1° steigt mit Drehmoment von 0 % auf 28 %, Sägezahn-Signatur bei stationärer
  Hochlast) — `TimingAdvance` (PID 0x0E) zeigt die Rücknahme aber nicht, siehe Logbuch
  "KnockRetard-Vorzeichen…".
- **ECU-Soft-Limiter im 2./3. Gang (2026-09-19/20):** schließt die Drosselklappe trotz
  `APP`=100% schon deutlich vor dem nominellen 7500er-Redline. **2026-09-20 Nachmittag an
  5 Eingriffen über beide letzten Logs vom 19.09. bestätigt** (7273/7281/7439/7429/7307
  U/min, Gang 2+3 — siehe Logbuch "ECU-Soft-Limiter…"), plus 2 klar unterschiedene
  fahrerinitiierte Schaltvorgänge ohne Eingriff (7215/7297 U/min) als Negativkontrolle.
  **Klopfen ausgeschlossen** (`KnockRetard_CAN` bleibt bei allen 5 Events im Nahe-Null-Band).
  **Radschlupf/DSC-Traktionseingriff ebenfalls ausgeschlossen** (Radgeschwindigkeits-Spread
  ≤2,3 km/h, unter dem 4,5-km/h-Rauschboden; `ABS_Active_CAN`/`DSC_Status_CAN` durchgehend 0).
  **Mechanik seit 26.09. spätabends klar** (langer Aufenthalt im 2. Gang, 2,5 s): das Moment
  (0x167) läuft in 0,5-0,8 s (2. Gang) bzw. 0,9-1,4 s (3. Gang) auf ~0 und bleibt dort bis zum
  Gaswegnehmen, auch als die Drehzahl 280/min unter das Maximum fällt. Das ist kein Drehzahlregler
  und kein Kraftstoff-Cut (`FuelCut` 0, Lambda 0,85). Beginn im 2. Gang 7184-7366/min (n=8),
  im 3. Gang ~7155/min. Das Moment zeigt den Eingriff ~0,25 s vor der Drosselklappen-PID
  (Logbuch "Offene Fragen vom Fahrtag 26.09. geklärt").
  **Über alle Logs vermessen (08.11., `ecu_limiter_events.py`):** 32 Eingriffe in 68 Vollgaszügen über 6900/min,
  Beginn (Median) Gang 1 7303 (n=3), Gang 2 7377 (7200-7409, n=11), Gang 3 7146 (7127-7158, n=12), Gang 4 7194
  (7183-7211, n=6); Gang 3/4 verlieren ~0,44 %/min ab Beginn, Gang 2 fällt fast sofort auf ~30 %. Steckt seitdem in
  der Rundensimulation (Logbuch "Limiter-Schwellen über alle Logs").
  **Der tatsächliche Auslöser bleibt offen (2026-09-26: Ereignis-Bitdiff, Anstiegs- und Zeitgeber-Hypothese offline geprüft, ohne Erfolg — Logbuch "Soft-Limiter offline…"; neue gezielte Vollgaszüge in Gang 3-4 bis in die Begrenzung nötig)** — auffällig ist die Gangabhängigkeit der
  Cut-Schwelle (Gang 2 ~7350-7440 U/min, Gang 3 ~7200-7310 U/min), die gegen einen simplen
  festen RPM-Trigger spricht. **Live-Erkennung jetzt im Dash implementiert** (`dash_gui.py`:
  RPM>7000 & `APP`≥99% & `ETC_ACT`<90 → Shiftlights blinken blau, 8 Hz), deployt auf dem Pi.
  Frühere Einzelbefunde (Log `150438`/`163857`, dritter Zug bei 7269 U/min ohne Eingriff)
  weiterhin gültig, siehe Logbuch "ECU begrenzt im 3. Gang…" und "Viertes
  No-RTC-Vorkommnis…".
- **Sweep-Neulauf 2026-09-26 (alle 28 Logs, korrigierte Anker):** offene Kandidaten `0x20A` (22 Logs);
  `0x086` Byte4-5 ist als zweite Winkelspur aufgelöst; `0x4DB` HS_DCDC ist als i-ELOOP-Rekuperationszustand
  geklärt (siehe Logbuch "0x4DB…"). Tabelle im Logbuch "Byte-Sweep-Neulauf…". Der alte Konsolidierungsstand vom 14.09. ist überholt.
- ~~Reverse-Gang (`MT_Gear_Actual=7`) registriert bisher nur bei stabiler, nicht rutschender
  Kupplung~~ – **GELÖST 2026-09-26:** das Rückwärtsgang-Signal ist 0x445 Bit 7 (`ReverseGear`);
  `MT_Gear_Actual` zeigt bei Rückwärtsfahrt 0. Siehe `status/can-open-fields.md`. Fahrzeugtest C2
  am 26.09. bestätigt; Quelle ist der PCM-Rückfahrschalter 0x165 Bit 24/25 (~0,5 s vor 0x445).
- **Echte Beifahrersitz-Belegung (Gewichtssensor) noch nicht gefunden**, nur das
  Gurtschloss-Bit (siehe oben) – unterscheidet nicht zwischen "leer" und "sitzt, aber nicht
  angeschnallt". Braucht eine gezielte Testfahrt (Beifahrer sitzt kurz unangeschnallt bis zur
  Gurtwarnung, Zeit notieren) und erneute Bit-Suche über `0x340` (und ggf. weitere leere
  Botschaften) für dieses Zeitfenster. Vom Nutzer für später vorgemerkt (2026-09-20).
- ~~**ABS/DSC-Eingriffsindikator nicht gefunden**~~ – **GELÖST 2026-09-15**:
  `ABS_Active` = 0x211 (HS_ABS) Bit 42. Über ein 35-Minuten-Log zu 0,052 % gesetzt, in genau
  den zwei Phasen mit echter ABS-Modulation; Negativkontrolle 0,000 % in der Hinfahrt
  desselben Tages. Siehe Logbuch, Abschnitt "ABS-EINGRIFFSINDIKATOR GEFUNDEN". Es fehlte
  beides gleichzeitig: ein echtes Ereignis (in allen früheren Logs blieb die Radspreizung
  beim Bremsen unter 2,2 km/h) **und** das richtige Vergleichsfenster (Regelphase gegen den
  Rest DERSELBEN Bremsung, nicht gegen den Rest des Logs).
  **2026-09-26 geklärt:** ein reiner Traktionseingriff setzt NICHT `ABS_Active`, sondern
  0x211 Bit 40 (`TCS_Active_maybe`) plus Momentanforderung (Byte2-3) und DSC-Leuchte (0x415).
  Der damals folgende Absatz ("erster Kandidat verworfen") ist überholt: die Stelle t=726 s war
  ein 0,26-s-Eingriff. Frühere Einschätzung: **Erster Kandidat 2026-09-15 geprüft
  und verworfen** (Vollgas-Pull mit echtem Hinterradschlupf, Heimfahrt t=708–745 s): es gab
  dort gar keinen Eingriff – weder `ABS_Active`, noch Bremsdruck, noch ein Momenteneinbruch,
  und ein Rarity-Scan über alle 105 IDs × 64 Bits findet kein Ereignisbit. Siehe Logbuch,
  letzter Abschnitt. Nebenbefund: `DSC_Status` (0x415 Bit 4) ist als Zustandsbeleg unbrauchbar
  (dauerhaft "Off" bei nie gedrücktem `DSC_OFF_Switch`).
- AFR/Lambda, CommandEquivalenceRatio, TimingAdvance, ETC_ACT (echte Drosselklappenstellung):
  bestätigt nicht periodisch auf HS-CAN broadcastet (nur Mode-22-Polling) – seit 2026-09-14
  aber direkt aus dem CAN-Log dekodierbar, ohne Handy/`.dlg` (siehe oben). **2026-09-14,
  gezielter `can_bitsearch.py`-Lauf (3 Logs) gegen AFR_MZ/ETC_ACT als Referenz:** bestätigt
  dies nochmal deutlich rigoroser. Bester AFR_MZ-Kandidat (`0x0FD` Byte 5) fittet zwar über
  alle 3 Logs auf dieselbe Bitlage, aber R² fällt 0,86→0,66→0,63 UND der Rohwert nimmt nur
  3 diskrete Werte {0,1,2} an – kein analoges Lambda-Signal, eher ein Status-Flag (z.B.
  Closed-Loop/Warmlauf-Zustand), das nur zufällig mit dem AFR-Trend mitläuft.
  **NACHTRAG 2026-09-15: dieses Status-Flag ist jetzt identifiziert** – es ist die
  **Schubabschaltung** (`FuelCut`, 0x0FD Byte5 Bit1). Die Einschätzung von damals war also
  richtig, nur die Bedeutung fehlte. Beleg: bei Soll-Lambda > 1,9 (Kraftstoff abgeschaltet)
  ist das Bit zu 99,4 % bzw. 98,8 % gesetzt, außerhalb von Schubbetrieb nur zu 0,4 %. Zweiter
  Kandidat `0x20A` fittet R² 0,76→0,48→0,49, UND die Gewinner-Bitlage wechselt sogar
  zwischen den Logs (39|10 vs. 29|11) – klares Zeichen für Zufallskorrelation statt echter
  Kodierung. ETC_ACT-bester Kandidat `0x200`: R² 0,52→0,29→0,29, Gewinner ebenfalls
  instabil zwischen zwei nahezu gleich schlecht fittenden Bitlagen (7|16 vs. 39|16). Beide
  weit unter der Bestätigungsschwelle (alle bisher bestätigten Signale: R²>0,9, stabile
  Bitlage über Logs hinweg) – keine der beiden Referenzen hat ein natives CAN-Gegenstück,
  mit ziemlicher Sicherheit.
- **Drei neue, bisher unbenannte Mode-22-DIDs** (2026-09-14, beim OBD-Überblick aufgefallen):
  nur ~20 Treffer in einem einzigen Log (`candump-2026-09-12_211833`), in den drei
  09-14-Logs gar nicht vorhanden – zu wenig Daten für eine belastbare Namens-/CAN-Zuordnung.
  `DA86` (vermutlich 2. Lambda-nahe DID, schwacher/unsicherer `.dlg`-Match auf AFR_MZ,
  r=0,70 bei 112s Lag), `F40C` (Match auf "TotalCO2" sieht nach Zufallstreffer aus, −102s
  Lag), `4028` (Wert über die ganze Session konstant 88 – vermutlich einmalige Konfig-/
  Capability-Abfrage, kein echter Messwert). Bei Gelegenheit mit einem längeren,
  OBD-Traffic-reichen Log erneut prüfen.
- Wischer-Test (Testplan-Punkt) strukturell dekodierbar seit dem LIGHT-Bit-Fix, aber inhaltlich
  noch nicht ausgewertet.
- ~~TPMS-Vorderachsen-Zuordnung~~ – erledigt 26.09.: Tire1 = vorne links, Tire2 = vorne rechts.
- Pi-GUI-Gauge-Lag-Fix (2026-09-14) deployt, aber noch nicht bei einer echten Fahrt live
  verifiziert.
- ~~`SteeringAngle_related_3` braucht eine nichtlineare Umrechnung~~ – **erledigt/verworfen
  2026-09-15:** das Signal saß auf den falschen Bits. Der echte Kanal (26|11) ist linear
  (`SteeringAngle_EPAS_Coarse`); Byte4-5 ist seit 2026-09-26 aufgelöst (`SteeringAngle_EPAS_Abs_maybe`, 15 Bit, nullpunktstabile zweite Winkelspur), die frühere Einstufung als
  nichtlinearer Lenkwinkel ist nicht belegt.
- Bei jedem CAN-only-Log ohne GPS-/OBD-Zeitanker: Datum mit Vorsicht behandeln – der
  Pi hat keine RTC, ohne NTP während der ganzen Session bleibt die Uhr durchgehend falsch,
  OHNE einen erkennbaren Sprung im Log zu zeigen (**2026-09-15 zum dritten Mal** aufgetreten,
  siehe Logbuch). Seit 2026-09-15 korrigiert `log_start_epoch()` in
  `build_datalake.py` das selbst: weichen Dateiname und Frame-Zeitstempel um >60s ab,
  gewinnt der Dateiname. Vorher war ein umbenanntes Log im Datalake **weiterhin falsch
  datiert** – die beiden 09-14-Logs standen dort einen Tag lang unter dem alten
  13.09.-Zeitstempel.
  **Seit 2026-09-26** versucht `run_daily_pipeline.py` (`fix_can_log_clocks()`) bei neuen
  Logs mit Marker `korrigiert` den Offset selbst: VehicleSpeed gegen dlg-GPS-Speed, Boot-Gruppen
  gemeinsam, bei eindeutigem Treffer Umbenennung lokal + Pi (±1 s genau), sonst Warnung. Am
  Fahrtag hätte das 3 von 6 Logs automatisch korrigiert; kurze dlg (<300 GPS-Punkte) reichen
  nicht. Siehe Logbuch "Automatische Uhrkorrektur in der Pipeline".
  **Seit 2026-09-27** korrigiert `fix_clock_jump()` (vor dem Dekodieren) zusätzlich einen **Uhrsprung mitten im Log**
  (NTP-Sync während der Fahrt): Lücke > 5 s = Sprung, Teil davor + Name werden nachgezogen, Marker
  `ntp_sprung_korrigiert`, Original bleibt als `.log.gz`. Am Bestand validiert (einziger Fall `candump-2026-09-11_201950`,
  schließt korrigiert auf 1 ms an `_150619` an). Siehe Logbuch "Sprungkorrektur".
  **Seit 2026-09-28** gibt es für nachträglich gefundene Versätze `data/can_clock_offsets.json` (`{can_name: s}`, Dateiname + Versatz, ohne Umbenennen auf Pi/lokal). Siehe Logbuch "No-RTC-Versätze aus der Handy-Zuordnung…". DS3231-RTC seit 28.09. eingebaut und aktiv (Logbuch "RTC DS3231 eingerichtet"); Logs ab dann mit Marker `rtc`, ältere bleiben No-RTC-verdächtig.

### Nächste Schritte
- **Zuerst: Dongle-Drosselung (deployt 26.09. 18:57)** bei der nächsten Fahrt prüfen: die
   OBD-Rate im dlg prüfen (Ziel wieder ~39 Werte/s). Siehe `status/pi-runtime-state.md`.
0. **Fahrzeugtest-Programm aus [`status/can-open-fields.md`](can-open-fields.md) Teil C**
   (Stand-Test mit Multimeter/Verbrauchern, Rückwärtsgang, Bordcomputer, Traktionseingriff auf
   rutschiger Fläche, Vollbremsung, Tempomat, Zusatz-PIDs 0x3C/0x34/0x2F) - löst die meisten
   `_maybe`-Skalen der Offline-Ausbeute vom 26.09.
1. Standtests wiederholen: Zündung durchgehend auf ON/Motor an (nicht nur ACC), Start-Tap
   direkt bei der Handlung drücken; fehlende Punkte (Blinker/Licht/Wischer, Tür links) ergänzen.
2. Fahrmanöver aus Testplan-Abschnitt C: mehrere Vollbremsungen (Rollover-Test), Schaltvorgänge
   in verschiedenen Drehzahlbereichen, Kurven beidseitig.
3. ~~Vorderachsen-Zuordnung TPMS~~ – erledigt 26.09. (Tire1 VL, Tire2 VR).
4. Sobald weitere CAN-Logs mit begleitendem GPS-Track vorliegen: Paar in `CAN_GPS_PAIRS`
   (`scripts/build_datalake.py`) ergänzen und neu bauen.
5. Perspektivisch: verifizierte CAN-Signale weiter ins Fahrleistungsmodell einspeisen, für die
   Querdynamik/Kurvenmodell-Erweiterung (RCM-Signale bereits gegen das OBD-Lenkwinkelmodell
   validiert, Kurvenauswertung läuft inzwischen automatisch für jedes CAN-Log – siehe
   docs/logs/projekt-stand.md, 220 Kurven aus 7 Fahrten).
6. Pi-GUI-Lag-Fix bei der nächsten Fahrt live prüfen (soll den >2s-Gauge-Lag behoben haben).
7. **Gezielte Testfahrt** – der ABS-Teil hat sich am 2026-09-15 von selbst erledigt (die
   Heimfahrt enthielt zwei echte Eingriffe, Indikator gefunden). Offen bleiben: Rückwärtsgang
   mit vollständig durchgetretener statt rutschender Kupplung, und ein **reiner DSC-/
   Traktionseingriff ohne Bremsung** – nur damit lässt sich klären, ob `ABS_Active` auch
   dafür gesetzt wird oder ob es ein zweites Flag gibt.
8. ~~Nichtlineare Umrechnung für `SteeringAngle_related_3`~~ – entfällt (2026-09-15, siehe oben:
   falsche Bitlage; der echte Kanal ist linear).
9. Den CAN-Byte-Sweep (`scripts/can_byte_search.py`) bei künftigen neuen Logs erneut laufen
   lassen. **Wichtig (2026-09-15):** alle früheren Sweeps liefen mit unvollständigem Ankersatz –
   beide Beschleunigungsanker und `PROXY_high_lat_g` fehlten wegen vertauschter CAN-IDs
   stillschweigend. Jetzt 29 statt 19 Anker; ein Wiederholungslauf über die bestehenden Logs
   lohnt sich unabhängig von neuen Fahrten.
10. **Die Heimfahrt vom 15.09. ab t=1880 s als Referenzdatensatz nutzen** – sie ist mit ±1,0 g
    quer, −0,98 g längs und zwei ABS-Eingriffen das mit Abstand dynamischste Material im
    Bestand. Naheliegend: Bremsmodell gegen die Verzögerung *während* der Regelung prüfen
    (das ist die tatsächliche Haftgrenze), und den Grip-Schätzer gegen die ±1,0-g-Kurven.
11. **Mode-1-Bestandsaufnahme mit laufendem Motor wiederholen** (`RUN_PROBE` ist scharf, der
    Auslöser wartet jetzt auf Drehzahl > 400). Der erste Lauf fiel bei stehendem Motor an;
    die statischen Ergebnisse gelten, die gemessenen Lambdawerte (PID 0x34) fehlen noch.
12. **Der 0x0FD-Byte4-5-Fund zeigt, dass sich ein zweiter Blick lohnt:** dasselbe Byte war
    am 2026-09-14 schon als "Status-Flag" aufgefallen und mangels Deutung liegengeblieben.
    Die übrigen damals verworfenen Kandidaten (`0x20A`, `0x200`) sind unter demselben
    Gesichtspunkt nochmal anzusehen – nicht als analoge Messwerte, sondern als Zustandsbits.
13. ~~KnockRetard-PID identifizieren~~ – **erledigt 2026-09-20**, siehe oben (DID 0x03EC).
14. ~~KnockRetard-Formel an einem zweiten Log bestätigen~~ – **erledigt 2026-09-20** (81%
    bitgenau, r=0,997). **2026-09-25 per Indizien geklärt** (negativ = Zündrücknahme, siehe Logbuch
    "KnockRetard-Vorzeichen…"); ein direkter Nachweis über einen Winkel nach Korrektur fehlt noch.
15. **Bei jedem CAN-only-Log ohne begleitendes dlg/GPS: Dateiname NICHT blind vertrauen, wenn
    kein Widerspruch zu den Frame-Zeitstempeln vorliegt** — der 2026-09-20 gefundene Fall
    (`candump-2026-09-19_165600`→`_233436`) zeigt, dass Dateiname und Frame-Zeitstempel auch
    GEMEINSAM falsch sein können (beide unter derselben nie synchronisierten Uhr entstanden).
    `log_start_epoch()` kann das strukturell nicht erkennen — nur ein externer Abgleich
    (dlg/GPS) deckt es auf. Bei Verdacht (z.B. Nutzer erinnert sich an einen Stromausfall/
    Neustart) aktiv per Kreuzkorrelation gegenprüfen, nicht auf die automatische Erkennung
    verlassen.

## Zusätzliche Notizen (Claude-Memory)
Ergänzend zu diesem Dokument gepflegt, überlebt Kontext-Resets:
- `mx5_can_bus_logging.md` — laufendes Erkenntnis-Log (Bugfixes, Byte-Suchen, offene Fragen wie Reverse-Gang, das komplette 2026-09-14-CAN-Byte-Search-Projekt in voller Detailtiefe)
- `mx5_nd3_obdii_repo_reference.md` — externe Referenz (ND3-Repo), Parallele zu Gear_CAN/MT_Gear_Recommend
- `mx5_datalake_can_channels.md` — aktueller Stand von `CAN_SIGNAL_MAP` in `build_datalake.py`, DuckDB-Viewer-Setup
- `mx5_tpms.md` — TPMS-Historie (Aufbau, Live-Test, Vorderachsen-Frage)
- `mx5_pi_status_gui_lag_fix.md` — Diagnose/Fix des Touchdisplay-Gauge-Lags
- `feedback_background_wait_loops.md` — Session-Mechanik-Lehre (nicht CAN-Projekt-Inhalt): Warteschleifen brauchen eine konkrete PID, kein Namensmuster
- `mx5_knock_retard_pid.md` — KnockingRetard-PID-Recherche (negativ), Nutzer-Plan für den nächsten Log

## Hardware
- **USB-CAN-Adapter:** DSD TECH SH-C31A, basierend auf CANable 2.0 (STM32, candleLight-Firmware)
  - USB-ID im Work Mode: `1d50:606f` (OpenMoko/Geschwister Schneider)
  - USB-ID im DFU-Bootloader: `0483:df11`
  - Schalter: **BOOT = OFF** (Work Mode), **R120 = OFF** (Adapter hängt nur als Stich am OBD-Port, kein Busende – R120=ON würde die Terminierung verfälschen)
- **Verkabelung:** selbst zusammengelötet, Cat5e-Patchkabel (grün, Adern orange/blau/gelb/weiß) zwischen Adapter und OBD-Stecker, ca. 30 cm lang (Verdrillung bei dieser kurzen Länge unkritisch)
- **OBD2-Pinbelegung (relevant):** Pin 6 = CAN_H, Pin 14 = CAN_L, Pin 4/5 = GND, Pin 16 = +12V
- Angeschlossen an einen Raspberry Pi, der die Logs schreibt; Übertragung per `scp`/`rsync` auf den Rechner
