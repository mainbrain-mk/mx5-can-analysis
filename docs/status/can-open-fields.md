# CAN: neu identifizierte und noch offene Werte, mit Fahrzeugtest-Strategien

**Stand 2026-09-26 nachts** (Fahrzeugtests C2, C3, C7, C8, C9, C12 und Teile von C1/C10 vom 26.09. eingearbeitet, Einmal-Befunde gegen alle Logs geprüft, siehe Teil A2 und Logbuch "Fahrtag 26.09." / "Offene Fragen vom Fahrtag 26.09. geklärt"). In-place pflegen. Herleitungen stehen im Logbuch
[`logs/can-bus-status.md`](../logs/can-bus-status.md) (Abschnitt "Offline-Ausbeute…") und
in den `CM_`-Kommentaren der DBC (`data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc`). Plan und
Methoden: [`plans/can-offline-ausbeute-plan.md`](../plans/can-offline-ausbeute-plan.md).

Zweck: jeder variierende Wert auf dem Bus soll hier stehen, entweder zugeordnet (Teil A) oder
mit beobachtetem Verhalten und einem konkreten Test, der ihn am Auto klärt (Teil B). Teil C
bündelt die Tests zu einem Programm für den nächsten Fahrzeugtermin.

**Fortschritt:** im Referenzlog `candump-2026-09-18_093544` variieren 1977 Bits; ohne DBC-Signal
waren es vor dem 26.09. **1311**, jetzt **1124**. Über alle Logs sind noch 221 Felder offen,
die in mindestens der Hälfte der Logs variieren (`scripts/can_open_fields.py`,
`results/can_open_fields.csv`): 32 Messwert-Felder (419 Bit), 42 Zustandsfelder, 128 Flags,
10 Zähler, 9 Prüfsummen/Rauschen. **Nachgerechnet 22.11.** (DBC 242 Signale, davon 161 ohne
`_maybe`/`_related`/`_raw`; IDs < 0x700 mit ≥ 50 Frames, Stichprobe 23 Logs): Referenzlog 1864 variierende Bits,
909 zugeordnet (49 %), 422 sicher (23 %); über alle Logs in ≥ 50 % variierend 1935 Bits, 47 % zugeordnet. Der Großteil der verbliebenen Messwert-Bits sitzt in
Kamera- (0x242-0x246) und Infotainment-Botschaften (0x3D2, 0x4FE) sowie in Zählern und
Prüfsummen.

## A. Neu identifiziert (26.09., nur vorhandene Logs)

"bestätigt" = physikalisch eindeutig belegt; `_maybe` = Deutung oder Skala offen.
Spalte "Test" verweist auf Teil C.

| Signal (DBC) | ID, Bits | Formel | Beleg (kurz) | Status | Test |
|---|---|---|---|---|---|
| `TCS_Active_maybe` | 0x211 Bit 40 | Flag | 6 Episoden in 5 Logs, alle am Kurvenausgang mit Hinterachsschlupf; Motormoment fällt bei konstantem Pedal | _maybe | C6 |
| `TCS_TorqueRequest_maybe` | 0x211 23\|16 BE | raw − 32768 (Einheit offen) | nur im Eingriff ≠ 0xFFFE, folgt dem Moment (r=0,77) | _maybe | C6 |
| `TCS_RequestActive_maybe` | 0x211 Bit 53 | Flag | deckungsgleich mit der Anforderung | _maybe | C6 |
| `HighDecel_maybe` | 0x211 Bit 43 | Flag | 16 Episoden in 6 Logs, Einschalten bei 0,46–0,84 g (Median 0,60 g; die höheren Werte bei steilem Bremsanstieg, Flag läuft nach), unabhängig von v (17–211 km/h) und Druck; 26.09. beide Vollbremsungen gesetzt, -0,55 g nicht | an 2 Testbremsungen bestätigt, Schwelle ~0,55–0,6 g | C7 erledigt |
| `DSC_Indicator_maybe` | 0x415 2\|2 | 3 = blinkt, 1 = Lampentest | 6 = Eingriff, 114 = Lampentest 2,5 s, 98 = Abstellen | _maybe | C1, C6 |
| `ReverseGear` | 0x445 Bit 7 | Flag | Gierrate/Lenkwinkel-Vorzeichen umgekehrt in 99,7 % (n=1195); Test C2 26.09.: 3× im Stand eingelegt, 3 Episoden. Quelle ist der PCM-Rückfahrschalter 0x165 Bit 24+25 (0,56 s früher, kein eigenes Signal wegen Überlappung mit `CC_Mode_Related2`), gespiegelt in 0x09F Bit 0 und 0x477 Bit 17 - alle 42 Episoden 1:1 | **bestätigt** | C2 erledigt |
| `ColdEngine_Indicator` | 0x4F7 5\|2 | 3 = kalt | schaltet in 21/21 Fällen exakt bei 55,0 °C Kühlwasser ab | bestätigt (Schwelle), Leuchte offen | C1 |
| `BrakeSwitch_PCM` (+`_Inv`, `_2`) | 0x167 Bit 19/18/16 | Flag | P=1,000 bei > 2 bar, 0,018 sonst | **bestätigt** | – |
| `BrakeLamp` | 0x43E Bit 53 | Flag | P=1,000 bei > 2 bar | **bestätigt** | – |
| `AnyDoorOpen` | 0x43E Bit 30 | Flag | P=1,000 bei Tür offen, 0,0002 sonst | **bestätigt** | – |
| `DCDC_Voltage` | 0x08A 19\|10 | 0,02 V/LSB | r=0,9986 gegen PID 0x42, Bitmuster passt | **bestätigt** | C1 |
| `DCDC_Voltage_2_maybe` | 0x08A 25\|10 | 0,02 V/LSB | Kopie von `DCDC_Voltage` | _maybe | – |
| `iELOOP_CapVoltage_maybe` (+`_2`) | 0x08A 13\|10, 53\|10 | 0,04 V/LSB (angenommen) | 13,8–24,6 V; steigt in Rekuperation, fällt sonst | _maybe (Skala) | C1 |
| `DCDC_Active_maybe` | 0x08A Bit 6 | Flag | = Motor läuft | _maybe | – |
| `BCM_SupplyVoltage` | 0x43F 19\|10 | 0,016 V/LSB | r=0,998, konstant 0,68 V unter PCM/DCDC | **bestätigt** | C1 |
| `BattSensor_Voltage_maybe` | 0x45A 45\|13 | 0,002 V/LSB − 0,1 V (seit 29.09., vorher 1/512; gegen PID 0x42 R²=0,997) | r=0,966, bricht beim Anlassen auf 9,65 V ein | _maybe | C1 |
| `BattSensor_Temp_maybe` | 0x45A Byte3 | raw − 40 °C | Kaltstarts r=0,966; in der Fahrt fast konstant | _maybe | C1 |
| `FuelConsumption_Counter` | 0x420 Byte2 (8 Bit) | **4710 Schritte je echtem Liter** (0,212 ml; seit 27.12. nach Nutzerentscheid, weil auch mit 4913 die Intervalle K, L und M je 1,3–1,6 l im Minus lagen, Kette K+L+M 105,3 l, sechs Intervalle in Folge im Minus; erste Prüfung 27.→30.12.: 43,45 l getankt, Zähler +0,5 l, Kette K–N ≈ 4726/l, passt; 28.11.–27.12. 4913 nach Nutzerentscheid, weil die Intervalle G, I und J bei 4985 je 1,5–2,4 l unter der getankten Menge lagen, Kette 16.09.→04.11. 4919/l; vorher 4985 aus seit 26.10. lückenlose Voll-bis-Voll-Kette 16.09.→26.10., 5 Tankstopps, 144,45 l; zuerst 4834/l aus 16.→26.09.: 34,4 l getankt gegen 33,09 l Bordcomputer; der Bordcomputer selbst rechnet mit 5025 Schritten/l, zeigt also 4 % zu wenig) | Rate r=0,99–0,999 gegen Luftmasse/Lambda; Anzeige folgt dem Zähler auf 2,6 ml (zwei Logs 5024/5026) | **bestätigt** | C3 erledigt, absolut kalibriert |
| `Travel_distance_related` | 0x420 Byte1 | **0,1992 m/Schritt** (26.09. gegen ODO-Inkremente, 5 Logs; die 0,209 kamen aus dem ~5 % zu hohen VehicleSpeed) | r=1,000 gegen integrierte Geschwindigkeit | **bestätigt** | – |
| `AmbientTemp` (korrigiert) | 0x420 Byte7 | **raw/4 °C** (0,25 °C/LSB, Offset 0; DBC seit 26.09. nachts) | alte Formel war konstant 25,8 °C. Sechs Morgenstarts gegen Open-Meteo (15 min): RMSE 0,5 K; Garagenstart 09-14 (raw 103 = 25,8 °C bei 24-28 °C Garage); Anzeige 20 °C bei raw 73-81 (Anzeige träge). Die frühere Formel 0,35·raw − 6,3 lag bei 103 mit 29,7 °C zu hoch | Skala belegt an drei unabhängigen Ankern, _Zweitpunkt < 10 °C wünschenswert_ | C1 |
| `RCM_Temperature_maybe` | 0x075 Byte6 | raw − 103 °C | Kaltstarts r=0,980, steigt 10–24 K je Fahrt | _maybe | C1 |
| `EngineRunning` (+`_2`, `_3`) | 0x0FD Bit 0/6, 0x09F Bit 16 | Flag | P=1,000 / 0,03 über 97 i-stop-Stopps | **bestätigt** | – |
| `iStop_StopRequest` (+`_PCM`) | 0x130 Bit 30, 0x167 Bit 22 | Flag | 0,85 s vor jedem der 97 Stopps | **bestätigt** | – |
| `iStop_EngineStopped` (+`_2`), `iStop_Stopping_A/B` | 0x130 Bit 19/0/10, 0x050 Bit 20 | Flag | nur im automatischen Stopp | **bestätigt** | – |
| `iStop_Ready_maybe` | 0x130 Bit 20 | Flag | vor jedem Stopp gesetzt, in Warmlaufphase 0 | _maybe | C5 |
| `TSR_SpeedLimit` | 0x35F 4\|7 | km/h | Werte 30…120, passend zur gefahrenen v; 0 = kein Limit | **bestätigt** | – |
| `LaneCurvature_maybe` | 0x242 Byte3 | 0,3·(raw−127) 1/km | r=0,94–0,97 gegen Gierrate/v bei > 60 km/h | _maybe (Skala) | – |
| `LaneOffset_Line1/2_maybe` | 0x242 3\|10, 9\|10 | raw − 686, ≈1 cm/LSB | Sägezahn bei 233 Spurwechseln, Sprung 335 ≈ Spurbreite. Test 26.09. (B96, `…120235`, 12:18–12:22): Ausschläge +71…+81 und −71…−97 nur in diesem 3,5-min-Fenster, erwartet ±80 für „Rad auf der Linie“ (3,35 m Spur, 1,73 m Fahrzeug) - Skala 1 cm/LSB passt; Reihenfolge links/rechts nicht eindeutig (siehe Logbuch); Spitzen bis −175/+233 teils mit Gas/Bremse zusammen (Nickartefakt vermutet), teils ohne Auslöser | _maybe (Skala plausibel) | C10 teils erledigt |
| `CAM581_Curvature2_raw_maybe`, `CAM581_LineDiff_raw_maybe` | 0x245 Byte4, Byte0 | roh | r=0,88 gegen Spurkrümmung bzw. Versatzdifferenz | _maybe | C10 |
| `RoadIncline_maybe` | 0x49C 63\|7 | (raw − 32) % | r=0,82–0,96 gegen abgeleitete Steigung in 16/19 Logs, ~1 % je Stufe, + = bergauf | _maybe (Skala) | C13 |
| `DistanceToService_related` | 0x3D1 47\|14 | km | zählt 0,95/km (integrierte v) bzw. exakt 1/km (Kilometerstand) herunter, über alle Logs lückenlos (4008 → 3437 km); parallel am 20./21.09. zweimal unabhängig gefunden (`raw = 173764 − ODO`), beim Merge vereinheitlicht | **bestätigt** | C11 |
| `CruiseActive_Inv` | 0x0FD Bit 61 (Byte7 Bit5), 50 Hz | 0 = Tempomat regelt | deckt `CC_Mode_Related == 149` ab: 356.029 Frames beide, 61 abweichend (0,02 %); 55/55 Segmente innerhalb 0,5 s | **bestätigt** | C8 erledigt |
| `CRU_CON_SW1` Byte0 (Lenkradtasten) | 0x09D Byte0 Bit5 / Bit0 / Bit3, Byte2 spiegelt invertiert | Pulse 0,1–0,2 s | Bit5 = SET/- (60/60 Tempomat-Starts), Bit0 = CANCEL (26/60 Enden), Bit3 = RES/+ (Soll +1 je Druck). Übrige Enden: Bremse 17, Kupplung 17 - alle 60 erklärt. `CruiseMainSwitch_maybe` = Byte1 Bit5 (nur 5 Ereignisse) | **bestätigt** (Hauptschalter _maybe) | C8 erledigt |
| `BatteryVoltage_OBD` (PID 0x42) | Diagnose | /1000 V | Standard-PID, pollt `tpms_poller.py` seit 16.09. | bestätigt | – |

**Korrigierte Fehldeutungen:** `AmbientTemp` (war konstant 25,8 °C), `DSC_Status` (ist eine
Kontrollleuchte, die nur beim Lampentest leuchtet; 0 = DSC aktiv), `Reverse_Flag_maybe` (0x9F,
in keinem Log je gesetzt, tot), `MT_Gear_Actual` zeigt beim Rückwärtsfahren 0 statt 7 (die 7 ist ein Initwert in den ersten ~2 s nach Zündung EIN, 28 Logs), `Reverse_Flag_maybe` (0x09F Bit 7) sitzt falsch, das echte Bit ist 0x09F Bit 0,
`Mileage` (0x3D1 39|22, lieferte Müllwerte) ist in Wahrheit die 14-Bit-Service-Restdistanz plus ein fremdes Byte - ersetzt,
`EngineState_raw_maybe` (0x20A) auf 6 Bit gekürzt (die unteren 2 Bit gehören zu `PCM_20A_Ramp_raw_maybe`).

## A2. Aus den Fahrzeugtests vom 26.09. (neu)

| Signal | Ort | Formel/Einheit | Beleg | Status |
|---|---|---|---|---|
| `AvgFuelConsumption` | 0x4F3 Byte4-5 BE | 0,01 l/100km, Update 60 s, 0xFFFE nach Reset | Reset beim Tanken 14:23:17 (candump-2026-09-26_142216), Verlauf 40,38 → 6,31, deckt sich mit Zähler/Weg auf 2,6 ml | **bestätigt** (C3) |
| `DriverSeatbelt_Buckled` | 0x340 Bit 27 | Flag | Einstecken 12:11:21 vor Fahrertür zu 12:11:23 (Nutzer-Reihenfolge), ab/an beim Tankstopp | **bestätigt** (C12) |
| `PassengerSeatEmpty_maybe` / `PassengerSeatPending_maybe` | 0x340 Bit 28 / Bit 30 (Byte3-High-Nibble: 0xB leer, 0x6 besetzt + Klassifizierung, 0x2 bestätigt) | Flags | Beifahrer setzt sich 12:11:33 (1 s nach Tür zu), Gurt 12:11:40, Bestätigung (+ Bit 16) genau 60 s später; Zustand "besetzt, nicht angeschnallt" damit gesehen | über alle 42 Logs konsistent: Bit 28 = leer; 0x6 → 0x2 in allen 14 vollständigen Fällen nach exakt 60,0 s; Bit 30 = Klassifizierung läuft (60 s), Bit 31 = leer bestätigt, Bit 29 bei leerem Sitz = Gurt offen (0xB) / gesteckt (0x9). Keine Leuchten-Bits: die Beifahrer-Leuchte geht laut Nutzer beim Hinsetzen an und beim Anschnallen aus, das bildet das Kombiinstrument aus Bit 28 = 0 und Gurt-Bit 26 = 0 | Belegung **bestätigt** (C12 erledigt) |
| `EmergencyStopSignal_maybe` | 0x09A Bit 61 | Flag | Notbremssignal (Warnblinker 0,3-s-Takt) nach der zweiten Vollbremsung 12:16:17-12:16:19; nicht bei der ersten (Ende bei 24 km/h) | alle Logs: 5 Episoden (3 am 15.09., 1 am 26.09., 1 am 21.12. 150241 bei 106 km/h, -0,85 g, ABS), jede exakt deckungsgleich mit dem automatischen Schnellblinken, beim manuellen Warnblinker nie. Auslösebedingung offen (11 andere HighDecel-Episoden bis -0,95 g ohne) | **bestätigt** (Name historisch), C7 erledigt |

**Kilometerstand auf 0,1 km (09.12.):** `C001_ODO_Tenths` = 0x40A Seite C001 Byte6 High-Nibble (Zehntel-km), bitgleich mit Mode-01 PID 0xA6 (99,1–100 %). Ein eigener Trip-Zähler wird weiter nicht gesendet (Feldsuche 09.12. gegen 0xA6, inkl. Überlauf und Multiplex-Seiten). Der Trip lässt sich aber aus Kilometerstand minus Stand beim Reset rechnen. Resets von `AvgFuelConsumption` (0x4F3 = 0xFFFE) fallen in allen 8 Fällen seit Oktober auf das Tanken. Laut Nutzer (09.12.) setzt derselbe Reset den Trip auf 0, also **Trip = ODO auf 0,1 km − Stand beim letzten 0x4F3-Reset**. Der Abgleich mit dem Display steht noch aus. 0x40A/C001 Byte7 = Außentemperatur, ganze °C, Offset −40 (`C001_AmbientTemp`, 255 = kein Wert), damit auch unter 0 °C richtig. `AmbientTemp` auf 0x420 ist seit 09.12. **signed** (vorher lief es unter 0 °C auf ~60 °C über). Die 14 betroffenen Logs sind neu dekodiert, der Datalake ist neu gebaut. Bereich −32…+31,75 °C; ob über 32 °C korrekt dekodiert wird, ist erst im Sommer prüfbar (dann gegen `C001_AmbientTemp`).

Trip-Kilometerstand und Restreichweite: auf dem HS-CAN nicht gefunden (Suche über alle Felder, 26.09.;
für die Reichweite gezielt nach einem Feld 33 km → mehrere 100 km beim Tanken - nur Zufallstreffer).

**Tankinhalt in Litern (26.09.):** `Fuel_Tank` (0x09E) gegen die über den Tank 16.→26.09. verbrauchten
Liter (Bordcomputer × 1,04): Liter ≈ 3,0 + 1,10 · roh (66 Stützpunkte, Rest 0,5 roh), voll = 45 l (Mazda),
Sättigung bei roh 36,2 (erste ~2,3 l nach dem Tanken), Anzeige 0 (roh ~4,6) bei ~8 l. Der Sockel von
~3 l fehlte in der bisherigen Formel FLI % = 2,486 · roh.

## A3. PCM-Bits: Absender, Zähler, Prüfsummen (22.11.)

Projekt „PCM-Bits vollständig zuordnen“: [`plans/pcm-bits-plan.md`](../plans/pcm-bits-plan.md), Register
[`plans/pcm-bits-hypotheses.json`](../plans/pcm-bits-hypotheses.json), Herleitung im Logbuch „PCM-Bits vollständig
zuordnen: Start (2026-11-22)“. Alle Regeln bitgenau über alle Frames aller 139 Logs geprüft (Holdout).

| Was | Ort | Regel | Status |
|---|---|---|---|
| Absender PCM | 0x0FD, 0x0FE, 0x130, 0x165, 0x166, 0x167, 0x200, 0x202, 0x20A, 0x21F, 0x420, 0x42B, 0x4D1, 0x4D4–0x4D7, 0x4D9, 0x4DA, 0x4DC, 0x4F0, 0x4FA, 0x4FE | gleicher Quarz (Taktdrift ≤ 5 ppm, feste Frequenzverhältnisse); 0x040 nie auf dem Bus | **bestätigt** (vorher 0x4D4/0x4D9/0x4FE als IC/CMU vermutet) |
| `PCM_0FE_Counter`/`_Checksum` | 0x0FE 51\|4, 63\|8 | Zähler 0–15; B7 = 6 + Σ B0..B6 (B0..B5 stets konstant) | **bestätigt** |
| `PCM_200_Counter`/`_Checksum` | 0x200 51\|3, 63\|8 | Zähler 0–7; B7 = 0xFF − (B0+B1+B6) | **bestätigt** |
| `PCM_202_Checksum` | 0x202 63\|8 | B7 = 0x93 − [Bytes(Drehzahl 13 Bit) + B2 + B3 + Bytes(Pedal 10 Bit)] | **bestätigt** |
| `PCM_21F_Counter`/`_Checksum` | 0x21F 51\|4, 63\|8 | Zähler 0–15; B7 = 0x7E − Σ B0..B6 | **bestätigt** |
| `PCM_0FD_Counter`, `PCM_167_Counter` | 0x0FD 23\|4, 0x167 31\|3 | Zähler im Rechentakt | **bestätigt** |
| `PCM_4FA_Page`/`_PageValue` | 0x4FA 55\|3, 52\|7 | Seite 1..7, je Seite konstant 63/39/60/48/62/58/117; B7 Bit5..3, 1..0 = 0 | **bestätigt** (war „Prüfsumme/Rauschen“) |
| `EngineRunOrIstop_4FA` | 0x4FA Bit 58 | 1 = Motor läuft oder i-stop-Stopp, ~4 s nach Abstellen bei Zündung EIN 0 | **bestätigt** |
| `HighLoad_4FA` | 0x4FA Bit 30 | 1 = absolute Last (Mode-01 PID 0x43) ≥ ~50 % (W ≥ 128), hängt an der Last, nicht am Pedal; Schwelle/Hysterese 120–128 offen | **bestätigt** 09.12. (H-B-05) |
| `ShiftUp_Recommend` / `ShiftDown_Recommend` | 0x0FD Bit 3 / Bit 4 | 1 = Hoch- bzw. Rückschaltempfehlung aktiv (`MT_Gear_Recommend` > bzw. < `MT_Gear_Actual`); nach Zündung EIN einige Sekunden beide 1 (Initwert) | **bestätigt** 11.12. (H-B-12, ersetzt H-B-10 `ShiftRecommendActive`) |
| `MT_Gear_Recommend` | 0x0FD 13\|3 | empfohlener Gang, 0 = keine Empfehlung, 7 = Initwert; bitgleich mit Mode-01 PID 0x65 | **bestätigt** 11.12. (H-B-12) |
| `MT_Gear_PCM` | 0x165 39\|3 | Gangnummer 0..6 wie DID 0x1985; im Rückwärtsgang 6 zusammen mit Bit 24 = 1 | **bestätigt** 11.12. (H-B-11) |

Alle Zähler laufen mit Schritt 0/1/2 (Rechentakt rutscht gegen den Sendeplan, 0 und 2 paarweise); 0x167 und 0x200
teilen denselben Takt. Nebenbefund 0x202: Drehzahl intern 13 Bit, Pedal 10 Bit. **Bilanz 22.11.:** offene PCM-Bits (Felder in ≥ 10 % der
Logs) 326 → 278; größte Reste 0x4DA 48, 0x4FE 48, 0x4D4 34, 0x42B 32, 0x21F 27, 0x20A 20.

**Hypothesen aus der Kandidatensuche (24.11., Register H-B-*, Holdout ab Stufe 2 offen):** 0x165 Byte6-7 =
Ist-Übersetzung ×1000 (Mode-01 A4; Byte6 = `MT_Gear_Position` ist nur das High-Byte); 0x130 Byte7 =
round(CPP_PER_MZ-Wort·200/65536) bitgleich (0,5 %/LSB); 0x166 Byte0 ≈ 0,4 %/LSB (DBC-Skala 1,25 falsch), nicht bitgleich.
**Stand 11.12.:** H-B-12 löst H-B-10 ab: 0x0FD Bit3 = hochschalten, Bit4 = runterschalten, `MT_Gear_Recommend` (13\|3) = empfohlener Gang, bitgleich mit Mode-01 PID 0x65. H-B-11 nach 3/3 Holdout-Tagen. Beide vom Nutzer bestätigt, DBC nachgeführt.
**Stand 10.12.:** H-B-10 (0x0FD Bit3 = Schaltempfehlung aktiv, siehe Tabelle) nach 3/3 Holdout-Tagen (08./09./10.12., jeweils mit Kaltstart) vom Nutzer bestätigt, DBC `ShiftRecommendActive` (Klasse 2, 1 Bit); löst H-B-07 ab. H-B-11 Holdout-Tag 2/3.
**Stand 09.12.:** H-B-05 (0x4FA Bit30, siehe Tabelle) und H-P0-02 (Mode-01 PID 0xA6 = Kilometerstand in 0,1 km, nur Diagnose, kein Broadcast) bestätigt. 0x0FD Bit3 neu gedeutet als „Schaltempfehlung aktiv“ (H-B-10, 1/3); 0x165 Byte4 Bits 7..5 zeigt im Rückwärtsgang 6 (H-B-11, löst H-B-09 ab).
**Stand 30.11.:** H-B-02/H-B-03/H-B-06 je 2 von 3 Holdout-Tagen inkl. Kaltstart erfüllt; neu Kandidat H-B-09: 0x165 Byte4
Bits 7..5 = Gangnummer 0..6 (DID 0x1985), nicht identisch mit `MT_Gear_Actual`.
**Stand 01.12.:** H-B-06 (0x130 Byte5-6 = Drehzahl/2) Verhältnisteil 3/3 Holdout-Tage erfüllt, F40C-Vergleich in einem
Log knapp unter 90 % (Zeitabgleich bei schnellem Drehzahlwechsel), vom Nutzer am 01.12. als bestätigt gewertet, DBC-Skala `EngineRPM_related_2` jetzt 2,0 rpm/LSB (erste bestätigte Klasse-1-Zuordnung der Kampagne, 16 Bits). H-B-02/03 ohne Anker heute.
**Stand 03.12.:** H-B-03 (0x130 Byte7 = round(CPP_PER_MZ-Wort·200/65536), bitgleich, % = raw/2) und H-B-02
(0x166 Byte0 = Kupplungspedal 0,4 %/LSB, r ≥ 0,993, nicht bitgleich) nach 3/3 Holdout-Tagen inkl. Kaltstart vom Nutzer
bestätigt (16 Bits, Klasse 1). DBC: `Clutch_Pedal_Position_related_2` Skala 1,25 → **0,4 %**; `Clutch_Pedal_Position_raw`
bleibt Rohwert (Dash/Datalake), Bereich 0..200. H-B-09 Holdout-Tag 1/3.
**Stand 07.12.:** H-B-01 (0x165 Byte6-7 = Ist-Übersetzung ×1000 wie Mode-01 A4, 97,2–99,2 % bitgleich) nach 3/3
Holdout-Tagen inkl. Kaltstart vom Nutzer bestätigt (16 Bits, Klasse 1). `MT_Gear_Position` ist das High-Byte, Byte7 das
Low-Byte; DBC nur Kommentar, kein eigenes 16-Bit-Signal (Überlappung). H-B-05 2/3, H-P0-02 2/3; H-B-07 (0x0FD Bit3 =
F465 Bit6) verletzt, ersetzt durch Kandidat H-B-10 (Bit3 = Schaltempfehlung aktiv, F465-Nibble ≠ 0).

## B. Offene Werte mit beobachtetem Verhalten

Nur Felder, die in vielen Logs variieren. Zähler (Schrittweite konstant) und Prüfsummen
(Bits kippen zufällig) sind nicht einzeln aufgeführt, `results/can_open_fields.csv` listet sie.

### Motorsteuerung (PCM)
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| 0x200 Byte4-5 (raw−32768) | Last-Domäne, r 0,72–0,94 gegen Pedal/Moment; gleiche Kodierung wie `TCS_TorqueRequest_maybe`, mit ihr r=0,84 | Fahrerwunsch- bzw. indiziertes Moment | C6 (Nm-Bezug über die TCS-Anforderung), C3 |
| `PCM_TorqueLoss_raw_maybe` 0x200 Byte2-3 (raw−32768) | meist −40…+10, im Mittel −19…−26; in der Rekuperation −30…−36, bei kaltem Motor bis −49; keine Korrelation mit Pedal/Moment | Verlust-/Nebenaggregate-Lastmoment (gleiche Einheit wie Byte4-5) | C1: im Leerlauf Klima/Heckscheibenheizung schalten |
| `PCM_20A_Ramp_raw_maybe` 0x20A 1\|8 | steigt stufenweise bei Volllast und im Schub, fällt bei Teillast; bisheriges `EngineState_raw_maybe` überdeckte zwei seiner Bits (jetzt 7\|6) | Adaption/Integrator | C9 |
| 0x20A Byte2-3 | analog, vermutlich signed (Byte2 signed r 0,59 gegen Soll-Lambda, unsigned 0,31). Bereinigter Byte-Sweep 30.09. (r ≥ 0,6, 50 Logs): **FuelCut 15 Logs r_med 0,71**, Soll-Lambda 7 Logs 0,69, Stillstand 6 Logs 0,67. Unter der 0,8-Schwelle von `can_anchor_sweep` | Gemisch-/Schubzustand, Lambda-Regelgröße? | C9 (Zusatz-PIDs) |
| 0x4DA Byte0/1/2/4 | Start bei 50, sinken in Schubphasen, steigen unter Last langsam | Katalysator-Modell (Temperatur/O₂-Speicher) | C9: PID 0x3C (Kat-Temperatur) mitloggen |
| 0x4DA Byte3 Bit 6 | 1,4 % der Zeit, im Schub, nicht deckungsgleich mit FuelCut | Kat-Spül-/Diagnosezustand | C9 |
| 0x42B B4-6 ≈ 0x4FA B0-2 | Duplikat, Zustandsbytes, wechseln bei Anfahren/Halt | Lastzuordnung/Leerlaufregelung | C1 (Verbraucher schalten) |
| 0x4FA Byte1 | 34–40, r=−0,71 gegen Ansaugluft | Temperatur-Kompensation | C9 |
| 0x4FA Byte2-3 | Bereinigter Byte-Sweep 30.09.: Moment 11 Logs r_med 0,65, Drosselklappe 6, ETC 4, Luftmasse 3 (0,74). `can_field_inspect` zeigt als stärkste Rangkorrelation Strecke/Zeit/Öltemperatur (0,73), Lastanteil also vorhanden, Trendanteil auch | Last-/Warmlaufadaption? | – |
| 0x200 Byte6 Bit0 und Bit7..4 | Rest von Byte6 neben dem Zähler (Byte6 Bit3..1) und der Prüfsumme (Byte7), beide seit 22.11. geklärt (Teil A3); die frühere Korrelation von „Byte6-7“ mit Last kam aus der Prüfsumme über Byte0-1 | offen | – |
| 0x21F Byte4-5 | Bereinigter Byte-Sweep 30.09.: MAP 6 Logs r_med 0,70 (in opendbc heißt 0x21F CRZ_EVENTS) | Saugrohr-/Lastgröße? | – |
| 0x42B Byte0 | ändert selten, schwach mit Gang/Schub (0x165 Byte7 seit 07.12. geklärt: Low-Byte der Ist-Übersetzung, H-B-01) | unbekannt | – |
| 0x42B Byte1 (`EngineRPM_related_3_maybe`) | 0 bei Motor aus, Leerlauf ~110, Fahrt meist ~170, max. 190; nicht die Drehzahl | Kopie von PCM-DID 0xD993 Byte0 (H-B-14, **bestätigt 22.12.**, Nutzer-Ja), physikalische Größe offen | Holdout an 3 Tagen erfüllt (19./21./22.12., 12/12 Logs, 2 Kaltstarts, 95,6–99,1 %); DBC-Kommentar ergänzt, Name bleibt bis zur Deutung von D993 |
| 0x45A Bit 15 | Zustandsbit, an Motorbetrieb gekoppelt (0x202 Bit 63 gehört seit 22.11. zur Prüfsumme `PCM_202_Checksum`) | unbekannt | – |
| 0x09D Bits 17/20/22 | **geklärt (26.09.)**: Lenkrad-Tempomattasten `CRU_CON_SW1`, Byte2 ist die invertierte Kopie von Byte0 (Teil A) | - | C8 erledigt |
| 0x0FD Bit 4 | 41 Episoden in 22 Logs, ~2 s, oft Leerlauf-nah | unbekannt | – |

### Spannungswandler / i-ELOOP / Batteriesensor
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| `DCDC_Field45_raw_maybe` 0x08A 45\|8 | 0 bei Motor aus, bis 255 im Betrieb, in Rekuperation niedriger | Wandlerstrom oder Tastverhältnis | C1 Stromzange + Verbraucher |
| `DCDC_State_maybe` Wert 11 | selten, mit Byte4 = 248 | Start-/Sonderzustand | C1 |
| `BattSensor_Current_raw_maybe` 0x45A 3\|12 | ~3665 Motor aus, ~3730 lädt, ~2900 beim Anlassen | Batteriestrom, Nullpunkt ~3690 | C1 Stromzange |
| `BattSensor_Byte4_maybe` | 55–76, Kaltstart r=0,98 gegen IAT, steigt je Fahrt | zweite Temperatur oder SOC | C1, Ladegerät |
| `BattSensor_Byte7_maybe` | 134–158, sinkt langsam je Fahrt | SOH? Ladezustand ist es nicht (der liegt auf **0x42B Byte 2 ×0,5 %**, 22.11.); am 12.09. 154–158 bei Ladezustand 88 % laut PCM-DID 0x4028 (22.11.) | Ladegerät |
| **`0x42B` Byte 2** | 149–198, steigt bei 14,4 V, steht bei 13,1 V | **Batterie-Ladezustand, raw×0,5 %** (Anker 88 % via DID 0x4028, 22.11.); 254 = ungültig | 0x4028 mitpollen |
| 0x4DF Byte0, Byte5 (DCDC, ~1,6 Hz) | beide steigen je Fahrt (z. B. 64→70, 25→37), beim Kaltstart eng an der Ansauglufttemperatur (r=0,980 bzw. 0,994), aber Steigung 1,44 bzw. 2,24 K/Schritt - keine Standard-Temperaturkodierung | Wandler- bzw. Kondensatortemperatur oder temperaturabhängige Grenzwerte | C1: Infrarot-Thermometer an Kondensator/Wandler nach Standzeit und nach Fahrt |
| 0x4DF Byte2-4, Byte6 | wenige Werte, wechseln zyklisch (Byte6 6/134) | Multiplex-Seiten | – |

### Frontkamera (FSC)
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| 0x244 Bytes 0-2 | seltene Episoden bei Konstantfahrt ~83 km/h | Abstand/Objekt vorn (opendbc `CAM_DISTANCE`) | C10: hinter einem Fahrzeug mit wechselndem Abstand |
| 0x246 (24 Bit + 12 Bit) | viel Variation, nur schwach mit v | Objekt- oder Linienmodell | C10 |
| 0x35F übrige Bits (`FORWARD_COLLISION`, `STOP_SIGN` laut opendbc) | selten | Warnungen | C10 |
| 0x35F Byte5 (opendbc `FORWARD_COLLISION`) | Werte 01 sehr häufig (tausende Frames je Fahrt), dazu 34/38/5C/84/94/98/9C … | **keine** Kollisionswarnung (21.12.): 150241 an 392 s Autobahn bis 200 km/h ohne Bremsung gesetzt. Bit0 vermutlich **Fahrzeug voraus erkannt** (Nutzer: 200 km/h im Windschatten eines BMW, Stadtautobahn Kolonne); das Ausgehen an zwei Tempolimit-Wechseln (1020,3 s, 2061,4 s) kann Zufall sein. Kein Einfluss auf Verzögerung je bar (21.12., 156 harte Bremsungen) | Abstand zu einem Vordermann bewusst ändern und Bit0 beobachten (C10) |

### Kombiinstrument / Infotainment (IC, CMU)
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| 0x4D4 Bytes 0-5 | ab Zündung 0, erscheinen nach Minuten, Byte0 steigt auf der Autobahn, Byte1 wächst bei Stau. **Nicht die i-stop-Uhr (26.09.):** während 66 automatischer Stopps ≥ 20 s (bis 123 s, 17.09.) bleiben alle sechs Bytes konstant; alle korrelieren nur mit Fahrzeit/Strecke (r 0,4–0,8), nicht mit Stillstand oder i-stop-Dauer. Byte1 springt teils 1–3 s nach Stopp-Ende um ±1-4 | Fahrbewertung (i-DM) bzw. Eco-Monitor; die Uhr rechnet das CMU vermutlich selbst aus `iStop_EngineStopped` | C4: Anzeigen fotografieren |
| 0x4D9 Byte7 | meist 0, in 0,8 % der Zeit 1-21 (2544 Einsätze); Einsatz bei doppeltem Ruck (0,21 gegen 0,11 g/s) und höherer Längsbeschleunigung als zufällige Zeitpunkte; in allen ABS-, TCS- und Starkbrems-Ereignissen gesetzt | Fahrstil-Bewertung von G-Wechseln (i-DM-artig) | C4: Anzeige beobachten, bewusst ruckartig/sanft fahren |
| 0x3D2 | Multiplex (Byte0 = Seite 80–82/104–107), 16-Bit-Wertepaare | Verbrauchshistorie oder Navigation | C4 |
| 0x3D0/0x3D1, 0x4F2 Byte2 | seltene Zustandswechsel | HUD/CMU-Einstellungen | – |
| 0x21D (Absender Frontkamera) | 50 Hz, meist `7f3fff000000ffff` (ungültig); seltene Episoden meist bei stehendem Motor, Byte0-2 ein Wert dreifach kodiert (B1 = B0−0x40, B2 = 4·B1+3) | **nicht** Rückwärtsgang (C2: während der Routine konstant) - Kamera-Zustand? | – |
| 0x4FE | 10 Hz: Byte0-1 = `IgnitionTick_related` (11-Bit-Tick, 0,300 s, ab Zündung, Parallelsitzung 21.09.) - hier zunächst als Tabellenadresse gedeutet; Byte2-7 sechs Werte je Adresse (oft identisch, z. B. 50/90/100/127/190). opendbc `MILAGE_MAYBE` passt nicht | Verlaufsdaten (Verbrauchs-/Eco-Historie) von IC/CMU | C4 (Eco-Anzeige mit Zeitstempel fotografieren) |
| 0x45B (Multiplex, Byte0 = Seite 1-5) | nur Seite 1 Byte2 (0-255, z. B. 61 → 243 über eine Fahrt) und Seite 2 Byte3/4 (147-255 bzw. 161-255) variieren; Korrelationen wechseln das Vorzeichen zwischen Logs | Bordcomputer-/Wartungswerte? | C3, C11 |
| 0x09B Bit 2 | ~10-s-Episoden alle 50–100 s (11–29 % der Zeit), v. a. im Stand; im Leerlauf sinkt dabei `BattSensor_Current_raw_maybe` in 6/6 Logs um ~100 Schritte (mehr Entladung) und die Spannung leicht | großer el. Verbraucher, vermutlich Kühlerlüfter | C1: Lüfter hören/sehen, Zeit notieren |

### Karosserie / Insassen
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| 0x340 Bits 26/28/29/31, 0x344 Bits 6/7, 0x09F Bit 40 | je Log konstant, zwei Log-Gruppen zu 14; Wechsel im Stand bei offener Tür (093544: 763,7 s) | **weitgehend geklärt durch die Parallelsitzung vom 20.09.:** 0x340 Bit 26 = `PassengerSeatbelt_Buckled`, Bit 16 + Byte3-High-Nibble = `PassengerSeatOccupied_maybe` (Beifahrer aussteigen bei 763,66 s - deckungsgleich). 0x344 Bits 6/7 und 0x09F Bit 40 laufen mit und sind vermutlich Echos (Airbag-Abschaltanzeige) | C12 (Zustand "besetzt, nicht angeschnallt") |

### Fahrwerk / sonstige
| Feld | Verhalten | Hypothese | Test |
|---|---|---|---|
| `SteeringTorque_related` (0x240 Byte1), `SteeringTorque_maybe` | Betrag 0–59 bzw. Moment ohne Einheit | Servounterstützung | – |
| 0x086 22\|12, 41\|12 | ändern jeden Frame, fast Gleichverteilung | Prüfsummen/Zähler | – |
| 0x082 Byte4 | ändert in 87 % der Frames | Prüfsumme? | – |

## B2. Gesucht und nicht vorhanden (Negativbefunde)

- **Vertikalbeschleunigung, Wank-/Nickrate und -winkel (28.09.):** auf HS-CAN nicht gesendet, weder in freien
  Bits noch unter bestehendem DBC-Namen. 25 CAN+Handy-Paare, Positivkontrolle Gierrate r = 0,95. Auch keine
  Stellungsrampe der Leuchtweitenregulierung beim Nachtstart. Nur noch per UDS am LWR-Steuergeraet oder MS-CAN.
  Siehe `logs/can-bus-status.md` (28.09.).

## C. Fahrzeugtest-Programm (nächster Termin, nach Nutzen sortiert)

**Erledigt am 26.09.:** C8 (Tempomat: 60 Segmente, alle mit SET gestartet, Ende per Bremse 17 / CANCEL 26 / Kupplung 17, siehe `CruiseActive_Inv`, `CRU_CON_SW1`), C10 teilweise (Linien-Test B96, Kamera-Abstand blieb stumm), C2 (Rückwärtsgang im Stand, siehe `ReverseGear`), C3 (Bordcomputer, über den Durchschnittsverbrauch; Foto der Anzeige fehlt
noch), C7 (zwei Vollbremsungen mit ABS und Notbremssignal), C12 (Ein-/Anschnallen Fahrer und
Beifahrer), dazu Starts aus dem Stand mit TCS-Eingriffen (Teil von C6, aber auf trockener Straße)
und ECU-Limiter-Eingriffe mit blauen Shiftlights. C9 (Zusatz-PIDs) lief mit (alle 10 s,
beantwortet): Kat-Temperatur 25-780 °C, gemessenes Lambda, Tankfüllstand PID 0x2F = 90,6 % nach dem
Tanken gegen 90 % aus `Fuel_Tank` - jetzt im Datalake (`CatalystTemp_CAN`, `LambdaMeasured_CAN`,
`FuelLevel_CAN`). Auswertung (spätabends): gemessenes Lambda trifft die Volllast-Anfettung auf 0,02 und pendelt in Teillast ohne Versatz um 1 (±0,03); Kat-Temperatur +133 K/min unter Last, −26 K/min im Schub. Ein Broadcast-Gegenstück zur Kat-Temperatur gibt es nicht: kein Byte/Bytepaar
korreliert in allen fünf Logs besser als die Geschwindigkeit selbst (r≈0,66), 0x4DA schwächer.
Nebenwirkung: die schnelle Pollgruppe hat am 26.09. den Handy-Dongle verdrängt (Fix lokal, siehe
`status/can-bus.md`).

Jeder Test braucht nur das laufende CAN-Logging und eine Zeitnotiz (Handy-Stoppuhr oder Foto
mit Uhrzeit). Nichts davon verlangt Eingriffe in Steuergeräte.

1. **Stand, Zündung EIN, dann Motor an (10 min):** Lampentest beobachten (welche Leuchten wie
   lange). Außentemperatur-Anzeige ablesen. Multimeter an der Batterie (Motor aus / an) und,
   falls vorhanden, Stromzange am Batteriekabel. Nacheinander mit 20 s Abstand schalten und die
   Uhrzeit notieren: Abblendlicht, Heckscheibenheizung, Gebläse max., Klima an/aus, Sitzheizung.
   Klärt Spannungen/Strom (0x08A, 0x43F, 0x45A), Außentemperatur-Skala, i-ELOOP-Wandlerfeld,
   Lampentest-Bits, 0x42B/0x4FA, 0x09B.
2. **Rückwärtsgang im Stand** mit voll getretener Kupplung ein-/auslegen (3×). Bestätigt
   `ReverseGear`, klärt `MT_Gear_Actual=7`, 0x21D.
3. **Bordcomputer:** Trip und Durchschnittsverbrauch zurücksetzen, 20-30 km fahren, Anzeige
   (Verbrauch, Reichweite, Ø-Geschwindigkeit) fotografieren. Legt die Einheit von
   `FuelConsumption_Counter` fest und prüft 0x4DF.
4. **Eco-/i-DM-Anzeige** in MZD Connect während der Fahrt 2-3× fotografieren (mit Uhrzeit).
   Für 0x4D4 und 0x3D2.
5. **i-stop-Leuchte** beim Halten beobachten (grün/aus) gegen `iStop_Ready_maybe`.
6. **Traktionseingriff:** auf abgesperrter, rutschiger Fläche (nasser Parkplatz, Kiesweg) im
   1./2. Gang Gas geben, bis die DSC-Leuchte blinkt; einmal mit gedrückter DSC-OFF-Taste
   wiederholen. Kalibriert `TCS_TorqueRequest_maybe`, bestätigt `TCS_Active_maybe`,
   `DSC_Indicator_maybe`, den DSC-OFF-Leuchtenbit (heutiges `DSC_Status`).
7. **Vollbremsung** aus 60-80 km/h auf freier Strecke (> 0,6 g), Warnblinker beobachten.
   Bestätigt `HighDecel_maybe` und die Notbremssignal-Logik.
8. **Tempomat** (erledigt 26.09.). Offen bleibt nur `0x0FD Bit 4` (unabhängig vom Tempomat, 41 Episoden in 22 Logs) und ob 149 auch „Tempomat an, nicht gesetzt“ meint (der Hauptschalter allein ergibt 141).
9. **Zusätzliches Polling** (Code in `scripts/tpms_poller.py` und die Offline-Dekoder sind seit
   26.09. fertig, **nur noch auf den Pi kopieren und den Poller neu starten**, siehe
   `status/pi-runtime-state.md`):
   PID 0x3C (Katalysatortemperatur B1S1) für 0x4DA; PID 0x34 (gemessenes Lambda, schon als
   unterstützt bekannt); PID 0x2F (Tankfüllstand) als zweite FLI-Referenz. Alle drei stehen in
   `data/can/probe-20260916-081915.csv` als unterstützt.
10. **Kamera:** auf gerader Straße mit bekannter Spurbreite bewusst an die linke, dann die
    rechte Linie fahren; hinter einem vorausfahrenden Auto Abstand ändern. Für
    `LaneOffset_*`, 0x244, 0x246. **26.09.:** Linientest gefahren; das Auflaufen auf das Fahrzeug bei 130-149 km/h (12:19-12:21, `…120235`) ließ 0x244 auf dem Basismuster (kein Abstandssignal); 0x244 wich nur bei 12:26:28 (18 s, ~70 km/h) ab - dort Objekt vor dem Auto? Offen: Abstandstest mit Ansage und Uhrzeit.

11. **Wartungsanzeige** im MZD-Menü (Einstellungen > Fahrzeug > Wartung) ablesen: Restdistanz
    gegen `DistanceToService_related` (0x3D1).

12. **Beifahrer/Gurte:** im Stand nacheinander Fahrergurt, Beifahrersitz belegen (Tasche ab
    ~ 10 kg genügt oft nicht, besser Person), Beifahrergurt stecken - jeweils Uhrzeit notieren.
    Für 0x340/0x344/0x09F Bit 40.

13. **Steigung:** an einer ausgeschilderten Steigung (z. B. 8 %) anhalten und langsam anfahren -
    `RoadIncline_maybe` (0x49C) muss den Schildwert zeigen.

Aus dem vorherigen Stand weiterhin offen (siehe `status/can-bus.md`): Auslöser des
ECU-Soft-Limiters. Seit dem langen Aufenthalt am 26.09. klar: Momentrampe auf ~0, gehalten bis zum
Gaswegnehmen, kein Kraftstoff-Cut, kein Drehzahlregler. Der 4.-Gang-Zug vom 27.09. ist erledigt:
Einsatz bei ~7235/min nach ~1,55 s über 7000, der Zeitgeber ist widerlegt, gangabhängige Schwellen sind wahrscheinlich
(Logbuch "Soft-Limiter im 4. Gang"). Sinnvoll wären weitere Züge im 3. Gang zur Bestätigung der niedrigen Schwelle. TPMS-Vorderachs-Zuordnung am 26.09. geklärt (Tire1 VL, Tire2 VR).
