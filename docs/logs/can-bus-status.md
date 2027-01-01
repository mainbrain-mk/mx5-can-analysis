# Projektstand: MX-5 ND CAN-Bus-Logging

## Kontext
Ich besitze einen Mazda MX-5 ND RF G184 (Handschalter). Ich entwickle bereits seit Wochen ein physikalisches Python-Fahrleistungsmodell (Längsdynamik: Antrieb, Traktion, Schaltzeiten, Teillastkennfeld, Fahrwiderstände) basierend auf eigenen OBD/GPS-Logs (App "OBD Fusion", Mazda-Paket, Handy-GPS vom OnePlus CE5). Ziel ist perspektivisch die Berechnung einer theoretischen Bestzeit aus einem GPS-Track (Querdynamik/Kurvenmodell fehlt aktuell noch).

Um höher aufgelöste Rohdaten als über OBD-Fusion-Polling zu bekommen, logge ich jetzt zusätzlich rohe CAN-Bus-Frames.

**Dieses Dokument ist das chronologische Logbuch zum CAN-Bus-Logging-Teilprojekt.**
Der aktuelle Stand steht in [`docs/status/can-bus.md`](../status/can-bus.md). Der
uebergeordnete Projektstand (Fahrleistungs-/Fahrdynamikmodell insgesamt -
Antriebsstrang, Teillast, Ausrollversuche, Vmax, IMU/Vibration etc.) steht in
[`docs/logs/projekt-stand.md`](projekt-stand.md).

---

## Verlauf / Logbuch (chronologisch, Details & Herleitungen)

Ab hier folgt das vollständige chronologische Arbeitsprotokoll mit allen Herleitungen,
Messungen und verworfenen Hypothesen – die Kurzfassung oben fasst den aktuell gültigen Stand
zusammen, hier stehen die Belege dazu.

## Workflow auf dem Pi (überholt, siehe "Pi-Infrastruktur" unten)
```bash
sudo apt install can-utils python3-pip
pip3 install python-can
sudo modprobe gs_usb
sudo ip link set can0 up type can bitrate 500000
candump -l can0        # schreibt candump-<timestamp>.log
```
Das war der manuelle Weg fürs allererste Testlog. Seit 2026-09-11 läuft das automatisiert, siehe unten.

## Pi-Infrastruktur (2026-09-11)
Pi (damals `ras8`, seit 2026-09-13 umbenannt zu `car` – siehe Kurzüberblick oben, Debian 12 Bookworm/Raspberry Pi OS, erreichbar unter `pi@192.168.0.247`) hat ein 10"-Touchdisplay, wird während der Fahrt vorerst nur über eine Powerbank versorgt (Stromversorgung im Auto noch nicht final verbaut). Bekanntes Risiko: harter Stromverlust ohne sauberes Shutdown lässt Raspberry-Pi-SD-Karten oft nicht mehr booten (Flash-Controller-Korruption, das ext4-Journal schützt nur Metadaten, nicht die Karte selbst).

**Aufbau:**
- **`can-logger.service`** (`/etc/systemd/system/can-logger.service`): startet/stoppt automatisch, sobald das Interface `can0` auftaucht/verschwindet (USB-Adapter rein/raus oder Boot), über ein systemd-Device-Binding (`BindsTo=sys-subsystem-net-devices-can0.device`) + udev-Rule (`/etc/udev/rules.d/90-can-logger.rules`, löst `SYSTEMD_WANTS` aus). Funktioniert unabhängig davon, ob der Pi durchläuft oder mit der Zündung bootet. Muss als root laufen (nicht `User=pi`), weil `ip link ... type can` `CAP_NET_ADMIN` braucht. `ExecStartPre` bringt `can0` runter/rauf mit 500kbit und komprimiert beim Start alte, fertige `.log`-Dateien mit gzip (6,1x) – das passiert beim nächsten Start statt beim Stop, damit es auch nach hartem Stromverlust nachgeholt wird.
- **`gs_usb`** lädt automatisch beim Boot (`/etc/modules-load.d/can.conf`), NetworkManager ignoriert CAN-Interfaces (`/etc/NetworkManager/conf.d/90-can-unmanaged.conf`).
- **USB-Stick (14,6GB) für Logs:** ext4-formatiert, gemountet auf `/home/pi/canlogs` (per UUID in `/etc/fstab`, `nofail` damit der Boot nicht hängt falls der Stick mal fehlt). Physisch getrennt von der SD-Karte, damit Log-Schreibvorgänge (die häufigsten/größten Writes) nicht die System-SD-Karte gefährden.
- **Overlay-Root** (`overlayroot`-Paket, über `raspi-config nonint do_overlayfs 0` aktiviert, `overlayroot=tmpfs:recurse=0` in `/boot/firmware/cmdline.txt`): Root-Dateisystem wird bei jedem Boot schreibgeschützt gemountet + RAM-Overlay für Schreibzugriffe (verworfen bei jedem Neustart) → das OS selbst kann durch Stromverlust nicht mehr korrumpieren, bootet garantiert wieder.
  - **Wichtiger Stolperstein:** `recurse` (Standard 1) zieht *alle* Mounts inkl. separat gemounteter Filesysteme ins RAM-Overlay – damit wäre auch der USB-Stick nur noch RAM-gestützt und nichts hätte einen Reboot überlebt. Explizit `recurse=0` setzen, damit nur `/` selbst geschützt wird und der Stick ein echter, persistenter Mount bleibt.
  - Verifiziert (2x echter Reboot): Testdatei auf `/home/pi/` verschwindet nach Reboot (Overlay funktioniert), Dateien auf `/home/pi/canlogs` (Stick) überleben unverändert.
  - Alle bisherigen Configs (`can-logger.service`, udev-Rule, `/etc/modules-load.d`, NetworkManager-Conf) liegen auf der jetzt schreibgeschützten SD-Karten-Basis – Änderungen daran brauchen künftig Overlay deaktivieren, ändern, reboot, wieder aktivieren, reboot.
  - **Achtung:** `raspi-config nonint do_overlayfs 1` (deaktivieren) erkennt unseren `:recurse=0`-Parameter nicht (ihr Regex erwartet exakt `overlayroot=tmpfs `, nicht `overlayroot=tmpfs:recurse=0 `) – zum De-/Aktivieren `overlayroot=tmpfs:recurse=0 ` direkt in `/boot/firmware/cmdline.txt` ein-/austragen (`sudo mount -o remount,rw /boot/firmware` davor), nicht raspi-config nutzen.

## KeyState-getriggertes Logging (2026-09-11)
`can-logger.service` ruft nicht mehr direkt `candump` auf, sondern `scripts/session_logger.py` (Kopie liegt auf dem Pi unter `/home/pi/canlogs/session_logger.py`, eigenes venv dort unter `/home/pi/canlogs/venv` – `pip install` systemweit geht auf Debian 12 nicht mehr (PEP 668) und würde durchs Overlay sowieso bei jedem Reboot verschwinden).

**Warum:** Der Pi läuft während der Fahrt durchgehend an einer Powerbank, unabhängig von der Zündung. Ohne eigenen Trigger würde ein ganzer Tag mit mehreren Fahrten in eine einzige candump-Datei laufen (Start/Stop war bisher an die `can0`-Geräte-Präsenz gebunden, nicht an die Zündung).

**Wie:** Das Skript lauscht selbst per `python-can` auf `0x050` (KeyState, HS_SSU) und startet/stoppt `candump -l can0` als Kindprozess bei jedem Wechsel `OFF <-> ACC/ON/START` – ein sauberes Log pro Fahrt. `candump` selbst bleibt fürs eigentliche Schreiben zuständig (bewährt, schneller als eine eigene Python-Schreibschleife), das Skript ist nur der Trigger. Nach jedem Stop wird die gerade geschlossene Datei automatisch gezippt (ersetzt das alte "beim Service-Start gzippen", passiert jetzt pro Fahrt statt pro Pi-Boot).

**Getestet:**
- Offline gegen die echten KeyState-Übergänge im ersten Testlog (`scripts/test_session_logger.py`) – erkennt beide Fahrt-Segmente korrekt (inkl. der versehentlichen Zündungs-Aus/Ein-Episode als eigenes Segment, was inhaltlich korrekt ist)
- Live auf dem Pi: synthetische `KeyState=ON`/`OFF`-Frames per `cansend` injiziert (echte Fahrt stand nicht zur Verfügung), Start/Stop/Gzip liefen wie erwartet

**Aufbau:** `data/can/MX5ND_6thGenMazda_HSCAN.dbc` liegt zusätzlich auf dem Pi (`/home/pi/canlogs/`, USB-Stick, übersteht Overlay-Reboots). Umgebungsvariablen `MX5_DBC`, `MX5_LOG_DIR`, `MX5_CAN_CHANNEL` erlauben Pfad-/Kanal-Overrides ohne Code-Änderung.

**Alles startet automatisch beim Boot** – verifiziert: `gs_usb` (modules-load.d) → `can0` erscheint sobald Adapter Strom hat → udev löst `can-logger.service` aus (`enabled`, startet auch ohne Adapter-Replug beim Boot) → `session_logger.py` wartet auf KeyState. Kein manueller Schritt nötig.

## Status-GUI auf dem Touchdisplay (2026-09-11)
`scripts/status_gui.py` (Tkinter, stdlib – `python3-tk` war auf dem Pi schon vorhanden, keine neue Abhängigkeit nötig). Vollbild-Anzeige mit großer farbiger Status-Meldung, leitet den Zustand rein aus bereits vorhandenen System-Fakten ab (kein eigenes Status-File/IPC nötig):
- **Blau "WARTE AUF CAN-BUS"** – `can0` existiert nicht (`/sys/class/net/can0/operstate` fehlt)
- **Gelb "BUS AKTIV / WARTE AUF ZÜNDUNG"** – `can0` da, `session_logger.py` läuft, aber kein `candump`-Kindprozess
- **Grün "LOGGING LÄUFT"** – `candump -l can0` läuft
- **Rot "FEHLER"** – `can0` da, aber `session_logger.py` läuft nicht (Service abgestürzt)

Live auf dem Pi getestet (alle 3 Normalzustände per `cansend`-Simulation durchgespielt, visuell vom Nutzer bestätigt). Deployment: Skript liegt auf dem Stick (`/home/pi/canlogs/status_gui.py`), Autostart über `~/.config/labwc/autostart` (labwc/Wayland-Compositor, Raspberry Pi OS Bookworm Standard) – diese Datei liegt auf der schreibgeschützten SD-Basis, Änderungen brauchen wieder die Overlay-Disable/Edit/Enable-Runde; das GUI-Skript selbst liegt auf dem Stick und lässt sich ohne Reboot-Tanz aktualisieren (labwc-Session neu starten oder Prozess manuell neu starten reicht).

**Pi-Uhr-Hinweis:** keine gepufferte RTC – nach jedem Boot ist die Systemzeit erst nach NTP-Sync (paar Sekunden) korrekt, `uptime -s` kurz nach Boot kann verwirrend/falsch aussehen.

## Bisherige Logs & Erkenntnisse
Ein erster ~76s-Testdump (`candump-2026-09-11_180456.log`, 160.290 Frames, 101 unique CAN-IDs) wurde bei stehendem Fahrzeug aufgenommen (Zündung an, dann versehentlich Zündung aus/ein wegen nicht getretener Kupplung, dann Motorstart, Warmlauf).

**Gefundene Community-Ressourcen für den ND:**
- `github.com/timurrrr/RaceChronoDiyBleDevice/blob/master/can_db/mazda_mx5_nd.md` – einfache RaceChrono-Formeln (RPM, Gas, Speed, Lenkwinkel, Bremse)
- `github.com/berumiya/CAN_DBC_6thGenMazda` – vollständiges DBC-File (HS-CAN + MS-CAN) für ND1/ND2, Community-reverse-engineered, CC-BY-4.0
- `RCP-ND-v9.rcp` (lokale Datei, RaceCapture/Track-MK2-Konfig für den ND) – 4 CAN-Kanäle inkl. Bremsdruck-Rollover-Algorithmus (Lua), 3 Standard-OBD-PIDs, siehe unten
- Autosport Labs Forum ("ND Miata CAN mapping – First pass" etc.) – Lenkwinkel-Offset pro Modelljahr, Bremsdruck-Rollover-Bug unabhängig bestätigt (Threads Cloudflare-blockiert, nur Suchergebnis-Snippets ausgewertet)
- `madox.net/blog/projects/mazda-can-bus/` – andere/ältere Mazda-CAN-Generation (RX-8/Mazda3 BK), IDs nicht übertragbar, aber Denkanstoß für Byte 6-7 von `0x202` (siehe unten)

**Erfolgreich dekodiert und im Log plausibel bestätigt:**
- `0x202` (PCM): Drehzahl (0.25·raw), Geschwindigkeit, Gaspedal
- `0x050` (SSU): Zündungsstatus (KeyState: 0=OFF,1=ACC,2=ON,3=START) – bildet die komplette Session-Timeline sauber ab
- `0x165` (PCM): Gangwahl/-position (zeigte korrekt "Neutral")
- `0x166` (PCM): Bremskraftverstärkerdruck, Luftdruck (~101,7 kPa – realistisch)
- `0x0FD` (PCM): MAP-Sensor (Saugrohrdruck, 22–102 kPa – realistisch)
- `0x215` (ABS): Radgeschwindigkeiten (alle 0 km/h, Auto stand)
- `0x420`, `0x4FA`, `0x325`: Kühlmittel-/Ansauglufttemperatur, Vakuumsensor – plausibel
- `0x25E`, `0x09F`, `0x43E`, `0x09A`: Anzeige-Geschwindigkeit, Parkbremse, Türstatus, Licht/Blinker – plausibel

**Noch unklar / unplausibel, braucht gezielten Test:**
- Lenkwinkel (`0x082`, `0x086`) – auch nach DBC-Decode unplausible Range (0x82: -5.3..1676.7, 0x86: 15816..48768 "raw counts"), da im Log nie gezielt gelenkt wurde. Laut Autosport-Labs-Forum ist die Formel modelljahr-abhängig (ein "adder"-Offset: 331.6 bei 2019er, 328.6 bei 2016er ND) – unser eigener Offset muss per Lenkradschwenk-Test bestimmt werden.
- Außentemperatur (`0x420` AmbientTemp) – Rohwert ~10368-12567, Skalierung im DBC weiterhin nicht plausibel
- Tankfüllstand (`0x09E` `Fuel_Tank`) – Rohwert 0-21, für ~vollen Tank (45l) zu niedrig, DBC-Skala vermutlich falsch. **Einfacherer Ausweg gefunden** (siehe unten): Standard-OBD-Mode-1-PID 0x2F liefert Tankfüllstand direkt, keine Mazda-Reverse-Engineering nötig.

**NEU gefunden (2026-09-11, DBC-Decode):**
- **`0x43E` DoorLeft/DoorRight vertauscht:** Im gesamten 76s-Log (linke Tür laut Test durchgehend offen) zeigt der DBC-Kanal `DoorLeft`=`Closed` und `DoorRight`=`Ajar` konstant. Bit-Layout ist `DoorRight`=Bit37, `DoorLeft`=Bit36 (direkt benachbart, klassischer RE-Vertauschungsfehler) → **Labels im Community-DBC sind mit hoher Sicherheit vertauscht**, physikalisch Bit37=links, Bit36=rechts. Beim Verwenden dieses DBC-Kanals umbenennen/spiegeln.
- **`KeyStateInv`** (0x050, zweites Byte) läuft invers zu `KeyState` mit, aber fällt bei manchen Frames auf reine Zahlencodes (`'1'`,`'2'`) statt Enum-Namen zurück – evtl. Redundanz-/Checksummen-Byte, nicht weiter untersucht.

## Bremsdruck-Rollover gelöst (2026-09-11, aus RaceCapture-Config `RCP-ND-v9.rcp`)
Eine gefundene RaceCapture/Track-MK2-Konfigfile für den ND enthält ein fertiges Lua-Script, das CAN-ID `120` (`0x78`, Byte-Offset 4, 2 Byte, big-endian) als Bremskanal dekodiert:

```
brake% = raw*60/65536 - 36.272278    (auf 0 geclampt)
```

Der eigentliche Fund ist die **Rollover-Korrektur**: der 16-bit-Rohwert läuft bei starkem Bremsen über/unter. Das Script erkennt Sprünge >30000 Counts zwischen aufeinanderfolgenden Samples und korrigiert mit +65535 (einfacher Wrap) bzw. +131070 (doppelter Wrap), bevor skaliert wird. Das deckt sich mit einem unabhängigen Autosport-Labs-Forenpost ("Bremswert läuft von 90 auf negativ über"). Unsere DBC dekodiert denselben Byte-Bereich naiv linear (`BrakePressure`, `raw*0.001-40` bar, **ohne** Rollover-Fix) → beim nächsten Bremstest diese Rollover-Logik statt der DBC-Formel verwenden.

**Weitere DBC-Bug-Bestätigung:** `Longi_Acc_Corr` (0x78, Byte 0) und `Lateral_Acc_Corr_maybe` (0x79, Byte 0) haben in der DBC identische Skalierungskonstanten (`0.000512295`, `-29.2787`) – für zwei unabhängig reverse-engineerte, physikalisch verschiedene Signale (Längs- vs. Querbeschleunigung) praktisch ausgeschlossen. Vermutlich copy-paste im Community-DBC, erklärt die identischen Min/Max/Mean-Werte im Log. Mindestens einer der beiden Kanäle ist mit hoher Wahrscheinlichkeit falsch/unverifiziert.

**Standard-OBD-Mode-1-PIDs bestätigt funktionsfähig** (aus derselben RCP-Datei, `obd2Cfg.pids`): EngineTemp (PID 0x05), IAT (PID 0x0F), **FuelLevel (PID 0x2F)** – alles normale SAE-J1979-Standard-PIDs (kein Mazda-Mode-22 nötig), Request auf `0x7E0`, Response `0x7E8`, Antwortformat `LL 41 <PID> <Data>` (Offset 3 im Frame). Für den Pi umsetzbar ohne die unsichere Mode-22-PID-Suche von letztem Mal.

**Cross-Validierung eigener DBC-Skalierung** gegen die RCP-Config (unabhängige Quelle): Gaspedal exakt identisch (`raw*0.0015625`), Speed sehr nah (0.01 km/h/count vs. 1/160 mph/count, ~0,6% Differenz), RPM nah (0.25 vs. 0.2525) – bestätigt, dass unsere DBC-Werte für diese drei Kanäle stimmen.

## Kandidat für Motorlast/Drehmoment (2026-09-11, aus madox.net-Blog-Inspiration)
Ein Blogpost (madox.net) zu einer **älteren** Mazda-CAN-Generation (RX-8/Mazda3 BK, andere CAN-IDs, nicht direkt übertragbar) vermutet in einem undokumentierten Byte-Paar neben RPM ein Drehmoment-Delta. Das brachte uns dazu, das ND-Äquivalent zu prüfen: `0x202` (HS_PCM) ist 8 Byte groß, unsere DBC nutzt nur Byte 0-5 (RPM, Speed, Gas) – **Byte 6-7 sind undokumentiert und NICHT konstant** (240 verschiedene Werte im Log). Verhalten im Log:
- Zündung an, Motor aus: konstant 6547
- Anlasser-Phase: springt auf ~6593, deutlich höhere Streuung (Kurbel-Transiente)
- Leerlauf/Warmlauf: sinkt allmählich auf ~6414

Korrelation mit RPM nur 0,28 (bewegt sich also eigenständig, nicht einfach ein RPM-Derivat) – passt zum Muster einer Last-/Drehmoment-/Zündwinkel-Schätzung. Skalierung/Bedeutung aus einem Stand-Log nicht bestimmbar. **Zu testen:** Log mit variabler Last (Gasstöße bei verschiedenen Drehzahlen), prüfen ob sich Byte 6-7 sinnvoll gegen Gaspedal/RPM fitten lässt – wäre ein Broadcast-Ersatz für das nicht-broadcastete `ActualEnginePercentTorque`.

## DBC-Integration (2026-09-11)
Community-DBC (`berumiya/CAN_DBC_6thGenMazda`, CC-BY-4.0) nach `data/can/` geladen und dekodiert – deckt 98 von 101 im Log vorkommenden CAN-IDs ab (vorher nur ~15 Signale von Hand). Nicht im DBC: `0x344`, `0x438`, `0x491`.

- Dateien: `data/can/MX5ND_6thGenMazda_HSCAN.dbc`, `..._MSCAN.dbc` (lokal minimal gepatcht, Original-Repo hat 3 DBC-Syntaxfehler: Bindestrich in Message-Name, rein numerische Signalnamen, eingebettetes "LICENSE"-Pseudo-Frame mit ungültiger 29-bit-ID)
- **Wichtig:** HS-CAN- und MS-CAN-DBC dürfen NICHT in dieselbe cantools-Datenbank gemerged werden – CAN-IDs sind pro Bus vergeben und überschneiden sich (MS-CAN-Platzhalter ohne Signale haben sonst echte HS-CAN-Messages verdeckt). Wir loggen nur `can0` = HS-CAN, also nur `MX5ND_6thGenMazda_HSCAN.dbc` laden.
- Parser/Decoder: `scripts/can_log_parser.py <candump.log>` → Long-Format-CSV (`t, can_id, message, signal, value`) in `data/can/`

## Erste echte Fahrt: candump-2026-09-11_202803 (9,5 Min, bis 151 km/h)
Erster Log über den vollautomatischen Pi-Unterbau (KeyState-Trigger, siehe unten), inkl. begleitendem GPS-Track (`20260911-202812.gpx`, BasicAirData GPS Logger, Handy separat da CAN-Adapter den OBD-Port belegt). Uhren von Pi und Handy stimmten ohne Korrektur überein (CAN-Start 18:28:03 UTC, GPS-Start 18:28:12 UTC, beide Enden <4s auseinander).

**Bestätigt/direkt nutzbar:** RPM/Speed/Gas/Gang, `0x75`/`0x76` (RCM, roh) Quer-/Längsbeschleunigung + Gierrate plausibel für spirited driving (Querbeschl. bis 0,78g), einzelne Radgeschwindigkeiten sauber bis 151 km/h.

**Widerlegt:** Byte 6-7 von `0x202` ist **kein** Drehmoment/Last-Signal – bei echter Fahrt Korrelation mit Gas/RPM praktisch Null (r=0,02/0,06), Mittelwert bei Vollgas (6525) und Leerlauf (6501) fast identisch. Kandidat gestrichen.

**GPS-Kreuzcheck (Gierrate):** grobe GPS-Gierrate (Peilungsänderung, 1Hz) korreliert nach Vorzeichenkorrektur mit `0x75 YawRate_Raw` (r=+0,30) – CAN nutzt SAE-Konvention (+ = links/gegen Uhrzeigersinn), GPS-Peilung zählt im Uhrzeigersinn positiv. Größte Peaks beider Quellen fallen auf dieselbe Sekunde.

**Lenkwinkel-Nullpunkt via OSM (analog `steering_zero_offset.py`, gleicher gecachter Korridor):** 14 bestätigte Geradeausfahrt-Fenster (262s), Median-Offset = **0,0°** – anders als bei `STEER_ANGL_EPS` (OBD, dort +148°/+20° Offset in anderen Logs) ist `0x82 Steering_Wheel_Absolute_Angle` bereits korrekt genullt, keine Korrektur nötig. Skript: `scripts/can_gps_yawrate_and_steering_offset.py`.

**Kupplung – Richtung bekannt, absolute Skala noch NICHT verifiziert (`Clutch_Related`, 0x165):**
- **Richtung gesichert:** höherer Rohwert = mehr ausgekuppelt. `23` ist mit hoher Sicherheit "ganz eingekuppelt" (62% aller Samples über die ganze Fahrt, konstanter Cruise-Wert).
- **Frühere Annahme "43 = ganz durchgetreten/Bodenanschlag" war falsch und wurde zurückgenommen.** Begründung (User-Einwand, physikalisch stichhaltig): die alten OBD-Logs haben einen echten, Mazda-skalierten 0-100%-Kanal `CPP_PER_MZ` ("Clutch Pedal Position", siehe `build_datalake.py`/`partial_load_model.py`), aus dem bekannt ist, dass die Kupplung bei ca. **55%** zu greifen beginnt. Mit nur ~15% der vermeintlichen 23-43-Skala (der Wert `26`, kurz vor beiden Ampel-Anfahrten beobachtet) könnte man realistischerweise weder einen Gang einlegen noch anfahren, ohne abzuwürgen.
- Richtiger Schluss: `StarterInterLockSW` ist ein Sicherheitsschalter, der typischerweise mit Marge *jenseits* des Greifpunkts auslöst, nicht zwingend am mechanischen Anschlag. Der in diesem Log beobachtete Rohwertbereich (23-43) ist also vermutlich nur ein schmaler Ausschnitt nahe dem oberen (eingekuppelten) Ende der wirklichen Pedal-Range, keine vollständige 0-100%-Spanne.
- **Für eine echte %-Kalibrierung fehlt ein Log mit gleichzeitig OBD-Fusion (`CPP_PER_MZ`) UND CAN** – genau der Y-Splitter-Ansatz aus der Unterbau-Diskussion (OBD-Fusion + Pi gleichzeitig am selben Bus). Damit ließe sich `Clutch_Related` direkt gegen die echte %-Skala regressieren.
- Schaltvorgänge und beide Ampel-Anfahrten zeigen reproduzierbar einen kurzen Anstieg auf `26`, gehalten bis kurz nach Bewegungsbeginn, dann Abfall zurück auf 23 – als *relative* Beobachtung (Kupplung wird betätigt) weiterhin gültig, nur die absolute %-Aussage dazu nicht.
- **Methodisches Muster, weiterhin gültig:** nach technisch erzwungenen Referenzpunkten suchen statt auf Fahrererinnerung zu vertrauen (das Interlock hat trotzdem die Richtung und den 23er-Anker bestätigt) – aber jeden Referenzpunkt selbst auf Physik gegenprüfen, bevor er als Kalibrierung gilt.

**Kupplungspedal identifiziert und ins DBC nachgetragen (2026-09-11):** systematische Suche in allen noch unzugeordneten Bytes (83 komplett leere + Rest-Bytes der 32 teilweise dekodierten Messages) nach einem Kandidaten, der mit der bekannten `Clutch_Related`-Trajektorie während des einzigen vollen Anfahrvorgangs korreliert (|r|>0,85) UND im ruhigen Cruise-Fenster (kein Kupplungseinsatz) nahezu konstant bleibt. Ein einziger Treffer: **`0x130` Byte 7** (`HS_PCM`), Korrelation +0,947, Wertebereich **0-199 über die komplette Fahrt** (viel vollständiger als `Clutch_Related`s schmale 23-43-Spanne).

- 0 = ganz eingekuppelt, ~199 = ganz ausgekuppelt (Vollbereich, nicht nur ein Ausschnitt)
- Beide bekannten Schaltvorgänge zeigen jetzt saubere Dreieckspulse 0→199→0 in 250-500ms (bei `Clutch_Related` nur ein kleiner Ausschlag) – erklärt, warum die alte Interpretation falsch wirkte: die Kupplung geht bei normalen Schaltungen tatsächlich ganz durch, `Clutch_Related` konnte das nur nicht zeigen.
- **Bisspunkt-Gegenprobe über RPM-Verhalten:** während des vollen Anfahrvorgangs sinkt die Drehzahl (Reibphase, RPM wird Richtung Raddrehzahl "eingefangen") exakt im Bereich raw≈114-123, das entspricht **~59% Pedalweg getreten** – nah am unabhängig bekannten **~55%-Bisspunkt aus den alten OBD-Logs** (`CPP_PER_MZ`). Zwei komplett unabhängige Quellen (CAN-Rohbyte-Suche vs. OBD-Referenzkanal) bestätigen sich gegenseitig.
- Eingetragen in `data/can/MX5ND_6thGenMazda_HSCAN.dbc` als `Clutch_Pedal_Position_raw` (BO_ 304/0x130), mit Kommentar zur Herleitung. **Lineare 0-100%-Skalierung plausibel, aber nicht durch Referenzmessung (Y-Splitter-Log) bestätigt** – bleibt als offener Punkt markiert.
- Methodik (skript-fähig, falls für andere unklare Signale gebraucht): bekanntes Referenzsignal/-verhalten in einem Zeitfenster nehmen, alle unzugeordneten Bytes/2-Byte-Felder aller Messages im selben Fenster auf Korrelation prüfen, mit einem ruhigen Gegenfenster ohne das gesuchte Verhalten filtern.

**MassAirFlowRate – Kandidat, NICHT verifiziert (2026-09-11):** `0x167` Byte 4 korreliert mit Gas (+0,89). Physik-Gegenprobe versucht (MAF sollte nach dem Speed-Density-Prinzip eher mit RPM×MAP als mit MAP allein korrelieren): Korrelation mit MAP allein (+0,87) ist aber **stärker** als mit RPM×MAP (+0,82) – untypisch für echten MAF, eher ein Hinweis, dass der Kandidat näher an MAP selbst liegt als an einem eigenständigen Luftmassenstrom-Signal. Kein OBD-Referenzkanal für MAP vorhanden, daher keine echte Gegenprobe möglich. Trotzdem als `MassAirFlowRate_maybe` (BO_ 359/0x167) ins DBC eingetragen, damit es beim nächsten Log automatisch mitdekodiert wird – **explizit als unsicher markiert**, braucht weitere Analyse (z.B. mit echtem OBD-MAF-Log parallel).

**CommandEquivalenceRatio, KnockingRetard, TimingAdvance, ActualValveTiming – kein Kandidat gefunden:** gezielte Suche nach dem aus alten OBD-Daten bekannten Muster (Einbruch bei Vollgas Richtung ~0,9, Sprung auf Sentinel-Wert ~2,0 bei Schubabschaltung) ergab keinen überzeugenden Treffer, der beide Kriterien erfüllt. Plausibelste Erklärung: eng verwandt mit Lambda/AFR_MZ und ActualEnginePercentTorque, die schon als nicht-broadcastet (nur Mode-22-Polling) bekannt sind – vermutlich ebenfalls nicht auf HS-CAN vorhanden.

**Bremse (`0x78`) weiterhin ungeklärt:** in dieser Fahrt kein einziger Rollover-Event aufgetreten – die %-Formel (RaceCapture) und die naive DBC-bar-Formel sind für dieses Log nur unterscheidbare Skalierungen derselben Rohwerte, nicht verifizierbar, welche stimmt. Braucht weiterhin einen Vollbrems-Test.

**Visualisierung:** `Rechtskurve → Vollgas-Beschleunigung` (t=249-282s, 151 km/h Peak) als interaktives HTML-Artefakt mit 6 synchronisierten Kanälen gebaut (Speed/RPM/Gas/Gierrate/Querbeschl./Lenkwinkel).

## Systematisches Reverse-Engineering unbekannter Signale (2026-09-11, zweiter Durchlauf)

Vollständiger Bericht: `data/can/CAN_unbekannte_signale_bericht_2026-09-11.md`, erweiterte
DBC: `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc`, unaufgelöste IDs:
`results/can_unresolved_ids.csv`. Methodik: DBC-Abgleich, Ereigniserkennung (37 Schaltvorgänge,
2 Vollgas-Phasen, 3 harte Bremsungen, 2 Standstills automatisch erkannt), Ganz-Log-Korrelation
aller offenen Bytes gegen 32 bekannte Anker (20Hz-Raster, ±0,3s Lag-Suche) mit anschließender
Trendbereinigungs-Gegenprobe (gleitender Median entfernt, um Schein-Korrelationen durch
gemeinsamen langsamen Drift über die 9,5-Minuten-Fahrt auszuschließen), Web-Recherche, Heuristiken.

**Wichtigste Funde:**
- **`Longi_Acc_Corr`/`Lateral_Acc_Corr_maybe` (0x78/0x79, HS_ABS) bestätigt fehlerhaft**: Werte bis
  -25g im echten Fahr-Log. Mehrere Kandidaten, die stark damit korrelierten, verschwinden komplett
  (r→0) gegen den sauberen RCM-Kanal (`Longitudinal_Acc_Raw`, 0x76) – reines Artefakt der
  Rollover-/Skalierungs-Ausreißer. **Für g-Kraft-Analysen künftig 0x75/0x76 (RCM) statt 0x78/0x79
  (ABS) nutzen.**
- Neue redundante Signale gefunden: **0x217 Byte4-5 BE = Fahrzeuggeschwindigkeit** (raw*0.01 km/h,
  r=1.000 vs. 0x202), **0x130 Byte5-6 BE ≈ Drehzahl*2** (r=0.9999/0.845 trendbereinigt),
  **0x166 Byte0 ≈ Kupplungsweg*0.8** (r=0.9987/0.998 trendbereinigt) – alle drei "wahrscheinlich".
- **Bremspedal-% gefunden** (0x78, Bit 27|12 MSB-first) über Web-Quelle (`mazda_mx5_nd.md`,
  RaceChrono-Formel) bestätigt, r=0.998 gegen die schon vorhandene BrakePressure-Dekodierung –
  überlappt aber bitweise mit BrakePressure selbst (kein eigenständiges DBC-Signal möglich, nur
  als Formel dokumentiert).
- Web bestätigt zwei bestehende `_maybe`-Signale: `Reverse_Flag_maybe` (0x9F) und
  `RoofGraphicStatus` (0x472) via `mx5things.blog`.
- **Rollzähler-Muster** (4-Bit, >93% +1 mod 256) in Byte6 mehrerer Botschaften gefunden
  (0x217, 0x21e, 0x325, 0x344) sowie Byte3 von 0x91 – strukturell, kein Messwert.
- **0x438 (nicht in DBC)** sendet konstant den ASCII-String "D01690QK" (vermutlich Teilenummer),
  **0x491 (nicht in DBC)** ist ein reiner Heartbeat (immer 0x00…00), mehrere Botschaften
  (0x581/0x588/0x591) senden ein 0xAA/0x55-Füllmuster.
- Ein vermeintlicher Bremslichtschalter-Fund (0x43e Byte6) wurde **verworfen**: die Korrelation
  stammt vom bereits bekannten `ROOM_FUSE`-Bit im selben Byte, nicht von einem neuen Signal.
- Die im Fahr-Log gefundene 0x7xx-ID-Gruppe (~17 IDs, nur einmalig bei t≈17s) ist ein
  UDS-Diagnose-Sweep (Service 0x19 ReadDTCInformation) kurz nach Zündung ein, nicht
  fahrdynamik-relevant.
- **Methodischer Fallstrick bestätigt**: Korrelationen gegen `AmbientTemp`/`CoolantTemp` sind bei
  Einzelfahrten fast immer Trend-Artefakte (gemeinsamer langsamer Drift), keine echte Kopplung –
  Gegenprobe mit Trendbereinigung künftig Standard bei jeder Kanal-Identifikation per Korrelation.

## Testplan für gezielte Verifikationsfahrten (2026-09-12)

Vollständiger Maßnahmenkatalog (Y-Splitter, Standtests, Fahrmanöver, Reihenfolge-Empfehlung)
in `data/can/test_plan_2026-09-12.md`. Y-Kabel für OBD-Fusion+CAN gleichzeitig ist bestellt,
noch nicht geliefert – Standtests aus Abschnitt B sind schon vorher möglich (dafür ist jetzt
der Testmodus auf dem Pi-Display gebaut, siehe unten).

## Pi-Touchdisplay-GUI: Testmodus, Live-Werte, Pedal-Gauges (2026-09-12)

`scripts/status_gui.py` wurde stark erweitert (599 Zeilen, war ursprünglich ein reines
Status-Label). Lokale Datei ist die Quelle der Wahrheit; Deployment auf den Pi ist ein reiner
Datei-Kopiervorgang (siehe Abschnitt "Kommunikation mit dem Pi" unten) – **nach jeder Änderung
an der lokalen Datei erneut auf den Pi kopieren und den Prozess neu starten**, sonst läuft dort
weiter die alte Version.

**Neue Bausteine (alle in `status_gui.py`):**
- **Testmodus/Checkliste** (`ChecklistGui`, Konstante `CHECKLIST`): 30-Schritte-Checkliste
  exakt nach Testplan-Abschnitt B (Lenkrad, Blinker, Licht, Wischer, Türen, Kofferraum,
  Handbremse, Rückwärtsgang, Kupplung in 5 Stufen). Erscheint per Knopf "Testmodus starten",
  der nur sichtbar ist, wenn der Status "LOGGING LÄUFT" zeigt. Pro Schritt: **Start**-Tap
  markiert Beginn, **Fertig**-Tap markiert Ende und protokolliert beides als Unix-Epoch-
  Zeitstempel (`_write_row`) in `LOG_DIR/actions-<Datum_Zeit>.log` (CSV: step, phase,
  t_start_epoch, t_end_epoch, t_start_local, t_end_local). Abgleich mit dem CAN-Log läuft rein
  über die gemeinsame absolute Unix-Zeit (candump-Zeilen sind schon Epoch) – keine Kopplung an
  Dateinamen nötig. Zusätzlich Zurück/Überspringen/Test-beenden-Buttons.
- **Doppel-Tap-Fenstermodus** (`FullscreenToggler`): Doppel-Tap auf einen Hintergrund-Bereich
  (nicht auf einen Button, damit schnelles Start/Fertig-Tippen nichts auslöst) wechselt
  zwischen Vollbild und Fenstermodus. Zustand wird selbst in Python getrackt (nicht bei Tk
  abgefragt – `root.attributes("-fullscreen")` liefert je nach Fensterumgebung keinen
  verlässlichen Wert zurück).
- **Live-CAN-Werte** (`LiveCanValues`): Hintergrund-Thread liest direkt vom CAN-Socket
  (`python-can`, `interface="socketcan"`) **parallel** zu candump (SocketCAN erlaubt beliebig
  viele gleichzeitige Leser, kein Konflikt) und dekodiert mit `cantools` gegen die erweiterte
  DBC (Fallback auf die Basis-DBC, siehe `DBC_CANDIDATES`). Hält nur den jeweils letzten Wert +
  Zeitstempel pro (CAN-ID, Signal) vor, kein Verlauf nötig. Reconnect-Loop mit 2s-Backoff, falls
  `can0` (noch) nicht existiert.
- **Textwerte-Panel** (`LiveValuesPanel`, Liste `LIVE_SIGNALS`): 2-spaltige kompakte
  Live-Anzeige für alle übrigen Kanäle (Zündung, Drehzahl, Gang, Blinker, Licht, Wischer, Türen,
  Kofferraum, Parkbremse, Rückwärtsgang, plus die 5 neuen Kandidatensignale aus dem
  CAN-Bericht). Werte älter als `LIVE_STALE_S` (2s) werden ausgegraut.
- **Pedal-/Lenkwinkel-Gauges** (`BarGauge`, `PedalGaugesPanel`, Konstante `PEDAL_GAUGES`):
  grafische Balken für Gas, Bremse, Kupplung, Lenkwinkel, Speed – siehe unten.
  - Gas (blau, 0x202/514 `APP_Accelerator_Pedal_Position`, 0–100%)
  - Bremse (orange, 0–100%) – **kein echtes DBC-Signal**: die RaceChrono-Bremspedal-%-Formel aus
    dem CAN-Bericht überlappt bitweise mit `BrakePressure` und kann deshalb nicht als `SG_`
    existieren. Wird stattdessen live per Hand aus den Rohbytes von 0x78 berechnet
    (`extract_brake_pct`, Bit 27\|12 motorola).
  - Kupplung (aqua/grün, 0x130/304 `Clutch_Pedal_Position_raw`, 0–199 auf 0–100% normiert)
  - Lenkwinkel (gelb, 0x82/130 `Steering_Wheel_Absolute_Angle`, bidirektional, Skala ±480°,
    Balken füllt von der Mitte)
  - Speed (violett, 0x202/514 `VehicleSpeed`, 0–220 km/h)
  - Redundante Textzeilen für diese 5 Kanäle wurden aus `LIVE_SIGNALS` entfernt (nicht doppelt
    anzeigen). Rendering ist reines Tkinter-Canvas (2-3 Primitive pro Gauge, billig).
- **Env-Var-Overrides** (analog zu `session_logger.py`): `MX5_LOG_DIR`, `MX5_CAN_CHANNEL`
  (Default `can0`, für Tests z.B. `vcan0`), `MX5_DBC` (expliziter Pfad, sonst
  `DBC_CANDIDATES`-Fallback-Liste). Nur für Demo/Test gedacht, nicht persistiert:
  `MX5_SIMULATE_STATE` (`LOGGING`/`WAITING_IGNITION`/`WAITING_CAN`/`ERROR` – erzwingt einen
  Anzeigezustand ohne echten CAN-Bus) und `MX5_START_IN_TESTMODE=1` (startet direkt im
  Testmodus-Screen statt im Status-Screen).

**Lasttests (Raspberry Pi 4B, 4 Kerne, 1.8GiB RAM) – siehe Methodik unten:**

| | ohne Gauges | mit Gauges (Gas/Bremse/Kupplung/Lenkwinkel/Speed) |
|---|---|---|
| GUI-CPU Ø (1 Kern=100%) | 10,1% | 12,1% |
| GUI-CPU Max | 30% (einmalig) | 30% (einmalig) |
| RSS-Speicher | konstant 43.816 KB, kein Leck | konstant 45.012 KB, kein Leck |
| Load-Average (4 Kerne) | 1,4–2,2 | 0,9–2,3 |

Beide Tests liefen über den **kompletten** 567s-Fahrt-Log-Replay (1,45 Mio. Frames), nicht nur
eine Stichprobe – Ergebnis ist auch bei dichtestem echten Verkehr (Vollgas, Schaltvorgänge)
stabil. Kein Speicherwachstum über die volle Laufzeit in beiden Fällen.

## Kommunikation mit dem Pi (Referenz für künftige Sessions)

Der Pi (Hostname `car`, seit 2026-09-13, davor `ras8`) ist per SSH erreichbar unter
**`pi@192.168.0.247`** (auch `car.local`) – Passwort-loses SSH UND
passwort-loses `sudo` funktionieren direkt, keine weitere Authentifizierung nötig.

**WICHTIG (Overlayroot!):** Nur `/home/pi/canlogs` (der USB-Stick) ist persistent. Die
SD-Karten-Root ist schreibgeschützt + RAM-Overlay (siehe Abschnitt "Pi-Infrastruktur" oben) –
`/tmp` liegt ebenfalls auf dem RAM-Overlay (`overlayroot`-Dateisystem), Schreibvorgänge dort
verbrauchen also echtes RAM und werden bei Reboot verworfen. Für Tests ok, aber große Dateien
in `/tmp` (z.B. entpackte Logs) nach Gebrauch wieder löschen.

**Deployment (Code/DBC-Änderungen auf den Pi bringen):**
```bash
scp scripts/status_gui.py pi@192.168.0.247:/home/pi/canlogs/status_gui.py
scp data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc pi@192.168.0.247:/home/pi/canlogs/
scp data/can/MX5ND_6thGenMazda_HSCAN.dbc pi@192.168.0.247:/home/pi/canlogs/
```
Kein Overlay-Disable/Enable-Reboot-Tanz nötig, da `/home/pi/canlogs` der echte Stick-Mount ist.

**GUI-Prozess neu starten** (Python lädt Code nicht automatisch neu, nach jedem Deployment
nötig):
```bash
ssh pi@192.168.0.247 "pgrep -af status_gui.py"   # aktuelle PID herausfinden
ssh pi@192.168.0.247 "kill <PID>; sleep 1; DISPLAY=:0 setsid nohup /home/pi/canlogs/venv/bin/python3 /home/pi/canlogs/status_gui.py >/home/pi/canlogs/status_gui.out 2>&1 < /dev/null & disown"
```
Normalerweise übernimmt das der `~/.config/labwc/autostart` beim Boot/Session-Neustart
automatisch; der manuelle Neustart ist nur für Live-Iteration ohne Reboot.

**Screenshot vom echten Display machen** (Wayland/labwc, `grim` ist installiert):
```bash
ssh pi@192.168.0.247 "XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 grim /tmp/screenshot.png"
scp pi@192.168.0.247:/tmp/screenshot.png ./screenshot.png
```

**Ohne echten CAN-Adapter testen (vcan0 + synthetische Frames):**
```bash
ssh pi@192.168.0.247 "sudo modprobe vcan; sudo ip link add dev vcan0 type vcan; sudo ip link set vcan0 up"
# GUI mit Simulations-Flags gegen vcan0 starten:
ssh pi@192.168.0.247 "MX5_SIMULATE_STATE=LOGGING MX5_CAN_CHANNEL=vcan0 DISPLAY=:0 setsid nohup /home/pi/canlogs/venv/bin/python3 /home/pi/canlogs/status_gui.py >/home/pi/canlogs/status_gui.out 2>&1 < /dev/null & disown"
# einzelne Testframes injizieren (cansend braucht die CAN-ID als GENAU 3 Hex-Zeichen, also z.B. "078" nicht "78"!):
ssh pi@192.168.0.247 "cansend vcan0 202#2EE01F4096000000"   # RPM=3000, Speed=80, Gas=60%
# aufräumen danach:
ssh pi@192.168.0.247 "sudo ip link delete vcan0"
```

**Realistischen Lasttest mit echtem Log-Replay fahren** (für Performance-Checks bei
Code-Änderungen an `LiveCanValues`/den Gauges):
```bash
ssh pi@192.168.0.247 "gunzip -k -c /home/pi/canlogs/candump-2026-09-11_202803.log.gz > /tmp/replay.log"
scp scripts/monitor_load.sh pi@192.168.0.247:/tmp/monitor_load.sh   # liegt nur lokal im Projekt, jedes Mal frisch aufs (RAM-)/tmp kopieren
ssh pi@192.168.0.247 "chmod +x /tmp/monitor_load.sh"
ssh pi@192.168.0.247 "pgrep -af status_gui.py"   # GUI-PID fuer den Monitor-Aufruf ermitteln
ssh pi@192.168.0.247 "nohup /tmp/monitor_load.sh <GUI_PID> 580 /tmp/load.csv > /tmp/monitor.out 2>&1 & echo \$! > /tmp/monitor.pid"
ssh pi@192.168.0.247 "nohup canplayer -I /tmp/replay.log vcan0=can0 > /tmp/canplayer.out 2>&1 & echo \$! > /tmp/canplayer.pid"
# CSV-Spalten: t, loadavg1 (System, alle Kerne), gui_cpu_pct (Anteil EINES Kerns,
# 100%=1 Kern voll ausgelastet), gui_rss_kb. Nach Abschluss auswerten (z.B. min/avg/max
# per Python/pandas) und mit den Referenzwerten oben vergleichen.
```
Nach jedem Test: `canplayer`/`monitor`-Prozesse killen, `/tmp/replay.log` löschen, `vcan0`
löschen, GUI-Prozess ohne Simulations-Flags neu starten (siehe oben), übrig gebliebene
`actions-*.log`-Testdateien in `/home/pi/canlogs` löschen.

## Übersicht: alle gesicherten CAN-Signale (2026-09-12)

Vollständige Liste aller **gesicherten** Signale (unmarkierte DBC-`SG_`-Einträge, keine
`_maybe`/`_related`-Kandidaten) aus `MX5ND_6thGenMazda_HSCAN.dbc`, nach Funktion gruppiert.
✓ = bereits als eigener Kanal im Datalake (`data/datalake.duckdb`, siehe Abschnitt oben),
⚠ = trotz unmarkierter DBC-Definition durch eigene Analyse als fehlerhaft/unplausibel
identifiziert - nicht blind vertrauen.

**Antrieb/Motor:** EngineRPM✓ (rpm), APP_Accelerator_Pedal_Position✓ (%, Gaspedal),
CoolantTemp✓ (°C), IAT_Sensor_No1✓ (°C), MAP_Manifold_absolute_pressure_sensor (kPa,
Saugrohrdruck), VS1_Vaccum_Sensor_1 (kPa, Vakuum), MT_Gear_Actual✓ (0-7, Gang),
MT_Gear_Position/MT_Gear_Select/MT_Gear_Recommend (weitere Getriebe-Rohsignale),
Clutch_Pedal_Position_raw✓ (0-199 roh, Kupplungspedalweg), Fuel_Tank✓
(als `FuelTank_CAN_raw`, roh 0x09E - Kalibrierung `FLI% ≈ 2,486·raw-0,02` per
Y-Splitter-Log bestätigt, siehe oben, Umrechnung bewusst noch nicht im Datalake
angewendet, erst nach weiteren Kalibrierfahrten).

**Fahrdynamik (IMU, RCM):** Longitudinal_Acc_Raw✓ (G), Lateral_Acc_Raw✓ (G),
YawRate_Raw✓ (deg/s). ⚠ Longi_Acc_Corr/YawRate_Corr/Lateral_Acc_Corr_maybe (HS_ABS,
0x78/0x79) - nachweislich fehlerhaft skaliert (Ausreißer bis -25g), RCM-Werte oben nutzen,
NICHT diese. ⚠ AmbientTemp - Skala unplausibel, ungeklärt.

**Bremse/ABS:** BrakePressure✓ (bar, ⚠ bekannter Rollover-Bug bei starkem Bremsen, in der
bisherigen Fahrt nicht ausgelöst), BBP_Brake_Booster_Pressure_2/BARO_Barometric_pressure
(kPa), WheelSpeed_1-4✓ (km/h, einzelne Radgeschwindigkeiten, Sentinel-Ausreißer 0xFFFF
beim Datalake-Import gefiltert), DSC_Status (nur System an/aus, KEIN
Regelungseingriff - Annahme vom 2026-09-11 war falsch, siehe Korrektur
2026-09-13 unten), VehicleSpeed✓ (km/h).

**Lenkung:** Steering_Wheel_Absolute_Angle✓ (deg) - Nullpunkt per GPS bestätigt, ein
bekannter Einzel-Ausreißer im Fahrt-Log (t≈0,65s).

**Zündung/Fahrzustand:** KeyState✓/KeyStateInv (OFF/ACC/ON/START), StarterInterLockSW
(Anlasssperren-Schalter), Parking_Brake (Handbremse), CC_SetSpeed (km/h, Tempomat-Soll).

**Karosserie/Komfort:** DoorLeft/DoorRight (Labels im Original-DBC vertauscht, hier
korrigiert vermerkt), Trunk, Turn/TURN_SW (Blinker), HAZ_SW (Warnblinker),
Headlight/LIGHT/PanelLight/F_FOG_RELAY/R_FOG_LAMP (Lichtfunktionen),
FrontWiper/RearWiper/Washer/WIP_F_INT (Wischer/Waschanlage), ROOM_FUSE
(Innenraumlicht-Sicherung).

**Fahrerassistenz:** BSM_Left/BSM_Right/BSM_Status/BSM_Warning (Toter-Winkel-Warner),
LDWS_Status1/LDWS_Status2/LDWS_ON_Switch (Spurhalteassistent), SCBS_SBS_Status
(Notbremsassistent), DSC_OFF_Switch/iStop_OFF_Switch (Deaktivierungsschalter),
RoofGraphicStatus (Verdeckstatus, web-bestätigt).

**Sonstiges:** Mileage/Date (HS_CMU, multiplex-kodiert), HUD_Height/HUD_Height_Moving/
HUD_Bright (Head-Up-Display), Key_hold/Key_notfound/Key_Batt/Key_fob/IC_Buzz/INFO_SW/
CRU_CON_SW1 (Schlüssel/Bedienelemente), SpeedUnit/StopVehicle (Anzeigeeinstellungen).

**GPS (begleitender Track, nicht CAN selbst):** Breite✓/Länge✓ (deg), Höhe✓ (m),
GPS-Geschwindigkeit✓ (km/h).

Aktuell im Datalake sind nur die ✓-markierten, durchgehend numerischen Telemetriekanäle
(21 Kanäle, siehe "CAN-Log + GPS-Track in den Datalake integriert" oben) - Schalter/Status-
Signale (Türen, Blinker, Licht, Wischer, Assistenzsysteme etc.) sind zwar genauso gesichert
dekodierbar, aber bisher nicht übernommen (bei Bedarf leicht ergänzbar, siehe
`CAN_SIGNAL_MAP` in `scripts/build_datalake.py`).

## Weitere Referenzen aus dieser Session (2026-09-11/12)

- `data/can/CAN_unbekannte_signale_bericht_2026-09-11.md` – vollständiger Reverse-Engineering-
  Bericht (Methodik, Tabelle neuer/bestätigter Signale, verworfene Hypothesen, unaufgelöste IDs)
- `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc` – erweiterte DBC (Basis-DBC + neue Funde,
  mit CM_-Kommentaren dokumentiert). **Ist die primäre DBC für `LiveCanValues`** auf dem Pi.
- `results/can_unresolved_ids.csv` – 65 CAN-IDs ohne belastbaren Treffer, zur manuellen Prüfung
- `data/can/test_plan_2026-09-12.md` – Testplan für morgen (Standtests, Fahrmanöver, Y-Splitter)
- Interaktives Artefakt "Pedal- und Lenkkanäle" (Gas/Bremse/Kupplung/Lenkwinkel-Zeitreihen aus
  dem Fahrt-Log, mit Zoom + synchronisiertem Tooltip) – über `/artifacts` bzw. die Konversation
  vom 2026-09-12 auffindbar, nicht im Projektverzeichnis abgelegt (reines Analyse-Artefakt)

## CAN-Log + GPS-Track in den Datalake integriert (2026-09-12)

`scripts/build_datalake.py` liest jetzt zusätzlich zu den OBD-Logs auch CAN-Logs mit
begleitendem GPS-Track ein (`candump-2026-09-11_202803.log` + `20260911-202812.gpx` als
erstes/bisher einziges Paar, Konfig-Liste `CAN_GPS_PAIRS` - neue Paare dort einfach ergänzen,
sobald weitere Fahrten mit CAN+GPS vorliegen). Nutzt die bereits vorhandene
`*_decoded.csv` von `can_log_parser.py` statt neu zu dekodieren. Zeitachse: CAN- und
GPS-Zeitstempel sind beide echte UTC-Epoch-Zeiten (NTP-synchronisiert) - Ausrichtung
also direkt über die absolute Zeit, kein manueller Offset nötig (per Stichprobe verifiziert:
Geschwindigkeit aus CAN vs. GPS zu gemeinsamen Zeitpunkten plausibel im selben Bereich).

**Kanal-Mapping** (`CAN_SIGNAL_MAP` in `build_datalake.py`): nur "sichere" (unmarkierte)
DBC-Signale mit eindeutiger physikalischer Entsprechung zu einem bestehenden OBD-Kanal werden
dorthin gemapped (`EngineRPM`, `VehicleSpeed`, `APP`, `EngineCoolantTemp`,
`IntakeAirTemperature`). Alles andere bekommt einen eigenen, klar mit `_CAN`-Suffix
markierten Namen (`BrakePressure_CAN`, `SteeringAngle_CAN`, `ClutchPosition_CAN_raw`,
`LongitudinalAcc_CAN`, `LateralAcc_CAN`, `YawRate_CAN`, `Gear_CAN`, `WheelSpeed_CAN_1..4`,
`KeyState_CAN`) - bewusst NICHT mit den gleichnamigen OBD-Kanälen (`CPP_PER_MZ`,
`BFP_PRE_MZ`) gleichgesetzt, weil deren CAN-Entsprechungen noch nicht referenzgemessen sind
bzw. einen bekannten Rollover-Bug haben (siehe CAN-Bericht). GPS-Felder (`Breite`, `Länge`,
`Höhe`, `GPS-Geschwindigkeit`) direkt in die bestehenden gleichnamigen Kanäle gemapped
(Einheiten passen: deg/deg/m/km/h).

**Zwei Bugs beim ersten Build gefunden und gefixt:**
- `KeyState` dekodiert (wie jedes Signal mit `VAL_`-Tabelle) per cantools-Default als
  Enum-String ("ACC"/"ON"/...) statt Zahl - hätte beim Zusammenführen mit den rein
  numerischen OBD-Werten die **gesamte** `value`-Spalte der Datenbank zu VARCHAR gemacht
  (inkl. dann falscher lexikographischer statt numerischer MIN/MAX über ALLE 83 Logs!).
  Fix: `KeyState` auf den DBC-Rohcode zurückgemappt, Rest zur Sicherheit hart numerisch
  erzwungen (nicht-numerische Ausreißer werden gedroppt).
- `WheelSpeed_1..4` (HS_ABS): der CAN-Sentinelwert `0xFFFF` ("Sensor ungültig") dekodiert
  nach der DBC-Formel zu genau 555,35 km/h - selten (<0,02% der Samples), aber eindeutig
  kein Messwert. Wird jetzt beim Einlesen rausgefiltert (>300 km/h auf diesen Kanälen).

Nach dem Fix: `WheelSpeed_CAN_1..4` max ~150-151 km/h (deckt sich mit dem dokumentierten
Topspeed), `EngineRPM` max ~7287 rpm, `GPS-Geschwindigkeit` max ~145 km/h (deckt sich mit
der "Max Speed = 145 km/h" aus dem GPX-Header) - alles plausibel. Datalake jetzt 83 Logs,
~45,4 Mio. Messwerte gesamt.

## Standtests durchgeführt (2026-09-12, Testmodus-Checkliste) – Ergebnis: Klima grösstenteils unbrauchbar

Fahrzeug stand, Zündung war während der gesamten Session nur in **ACC** (nicht ON/Motor an,
per `KeyState`-Decode verifiziert: `1`=ACC durchgehend von t=0 bis t=137s, kurz `2`=ON nur für
~6s ganz am Ende). Das widerspricht der Testplan-Vorgabe "Motor an" für Abschnitt B – Konsequenz:
**alle PCM-Botschaften (0x130 Kupplung, 0x165, 0x166) waren während der gesamten Session
komplett still** (0 Frames in den relevanten Zeitfenstern, erst ab t=150s kurz wieder aktiv).

Verwendete Logs: `data/can/2026-09-12/candump-2026-09-12_121333.log` (143s) +
`data/can/2026-09-12/actions-2026-09-12_121005.log` (Checkliste-Zeitstempel, Unix-Epoch,
direkt gegen candump-Zeitstempel abgleichbar, kein Offset nötig – wie schon beim GPS-Abgleich).
Dritte kurze Session (`candump-2026-09-12_121906.log`, 24s, nur `_session_start` in der
zugehörigen Actions-Datei) enthält keine Testschritte, nicht weiter ausgewertet.

**Im Detail pro Schritt:**

- **Kupplung (0/25/50/75/100%, 5 Stufen gehalten):** keine einzige Kupplungs-Botschaft im Log
  während der fünf Fenster (91-117s) – Test hat **keine verwertbaren Daten** geliefert, weil der
  Motor nicht lief. Einziges Signal mit Reaktion: `StarterInterLockSW` (0x50, läuft auch in ACC)
  kippt einmal zusammenhängend von t=113,3s bis t=117,3s (also ab Ende der 75%-Stufe bis Ende der
  100%-Stufe) – bestätigt nur qualitativ nochmal die Richtung/ungefähre Lage des Bisspunkts,
  bringt aber keine neue Kalibrierungsinformation (binäres Signal, kein Ersatz für den
  PCM-Kanal oder den Y-Splitter-Referenzwert).
- **Rückwärtsgang (rein/raus):** `Reverse_Flag_maybe` (0x9F) blieb während der gesamten Session
  konstant `0`, auch im "rein"-Fenster (76,5-80,6s) – keine Bestätigung. Ungeklärt, ob das
  Signal Zündung=ON statt ACC braucht, oder ob der web-bestätigte Kandidat doch nicht stimmt.
  Auffällig: zwei kurze `StarterInterLockSW`-Blips bei t=70,7-72,2s und 73,9-75,4s, beide
  **vor** dem geloggten "rein"-Fenster – passt dazu, dass man zum Einlegen des Rückwärtsgangs
  kurz kuppelt, aber nicht als eigener Checklisten-Schritt erfasst.
- **Handbremse (anziehen/lösen) – KORRIGIERT nach Nachfrage des Nutzers:** ursprünglich als
  "Tap-Timing-Drift" fehlinterpretiert. Beim Abgleich aller drei heutigen Sessions zeigt sich
  ein glasklares Muster: `Parking_Brake` springt in **allen drei** Logs exakt (<0,1s) beim
  `KeyState`-Wechsel ACC→ON auf `Released` und beim Wechsel zurück auf ACC/OFF sofort wieder auf
  `Applied` – unabhängig davon, was am Handbremshebel tatsächlich passiert. Bestätigt die
  Vermutung des Nutzers: **`Parking_Brake` liefert bei Motor aus/ACC keinen echten Wert, sondern
  fällt fest auf `Applied` (raw=1) zurück** (vermutlich Default/Sleep-Zustand des sendenden
  Moduls oder ein anderes, tatsächlich vom Motorzustand abhängiges Signal an gleicher Bit-Position
  kollidiert). Der Handbremsentest im Checklisten-Fenster (ACC, Motor aus) konnte damit **technisch
  nicht funktionieren**, unabhängig vom Tap-Timing – braucht Wiederholung bei laufendem Motor.
- **Tür rechts (öffnen/schliessen):** uneindeutig – sowohl `DoorLeft` als auch `DoorRight`
  (DBC-Label, bekannter Seitentausch siehe oben) kippen mehrfach, aber keines der beiden bracket
  das geloggte Aktionsfenster (20,3-41,6s) saubér: `DoorRight` kippt Ajar→Closed schon bei
  6,9-13,2s (vor dem "öffnen"-Start), dann wieder Ajar→Closed bei 29,4-36,4s (zwischen öffnen-Ende
  und schliessen-Start); `DoorLeft` kippt einmal Ajar→Closed bei 16,9-26,6s, auch nicht im
  Fenster. Bringt keine neue Erkenntnis zum bekannten Seitentausch – anders als bei der
  Handbremse ist `Parking_Brake`-artiges Einfrieren hier nicht die Ursache (Türsignale ändern
  sich auch bei Motor aus/ACC sichtbar, siehe Zeitstempel oben), bleibt also ein echtes
  Tap-Timing-Problem.
- **Kofferraum:** "öffnen"-Schritt wurde übersprungen (skipped), `Trunk` bleibt die ganze
  Session `Closed` – erwartungsgemäß keine Daten.
- **Lenkrad (Anschlag zu Anschlag) – NICHT fehlend, nur ausserhalb der Checkliste gefahren:**
  Nutzer hat den Motor vor dem eigentlichen Checklisten-Lauf kurz angelassen ("ohne
  Servounterstützung dreht sich das Lenkrad nicht bis zum Anschlag") – das ist in
  `data/can/2026-09-12/candump-2026-09-12_120952.log` erfasst, Motor ON von rel. t=23,6s bis
  t=218,6s (195s), **vor** Beginn der Actions-Datei, daher ohne Start/Fertig-Zeitstempel.
  `Steering_Wheel_Absolute_Angle` (0x82) erreicht in diesem Fenster **+489,9° bis −490,2°**
  (nach Entfernen zweier bekannter Einzel-Ausreißer bei 1676,7°, klassischer Glitch direkt nach
  Motorstart) – beide Extremwerte halten über mehrere aufeinanderfolgende Frames (Sättigung am
  mechanischen Anschlag), **Gesamtrange ≈980°, plausibel symmetrisch für den ND** (bestätigt die
  bereits bekannte Nullpunkt-Kalibrierung zusätzlich durch Symmetrie). Cross-Korrelation mit den
  offenen Kandidaten im selben Fenster: `SteeringAngle_related` (0x86) bleibt schwach (r=0,56,
  lineare Anpassung `raw≈10,28·angle+15712`) – der vermutete Modelljahr-Offset allein erklärt das
  nicht, Signal bleibt ungeklärt. Neu: `SteeringAngle_related_2_maybe` (0x240 Byte4, r=0,88) und
  `SteeringTorque_related` (0x240 Byte1, r=0,80) korrelieren deutlich besser, aber auf Basis von
  nur einer Sweep-Fahrt nicht von einem Zeit-Trend-Artefakt unterscheidbar – weitere Prüfung nötig.
- **Blinker/Licht – KORREKTUR, waren NICHT fehlend:** genau wie beim Lenkrad hat der Nutzer diese
  Punkte bereits während des Motor-an-Fensters in `candump-2026-09-12_120952.log` durchgeführt,
  nur nicht über die Checkliste erfasst. `Turn` (0x9A, HS_BCMM, das echte Relais-Ausgangssignal)
  zeigt drei klar abgegrenzte Blinkphasen: **Links** t=78,4-84,2s (8 Zyklen L↔Off, Periode
  ≈0,68s ≈ 1,47Hz), **Rechts** t=85,6-90,0s (7 Zyklen), **Warnblinker** t=95,9-100,3s (7 Zyklen,
  Zustand `LR`) – alles plausibel inkl. realistischer Blinkfrequenz. `Headlight` (0x9A) zeigt
  zwei komplette Durchschaltungen Aus→TNS→TNS_Lo→Hi→TNS_Lo→TNS→Aus zwischen t=107,7s und
  t=158,3s – deckt Testplan-Punkt 3 ab. **Tür (DoorRight/DBC-Label, d.h. nach Seitentausch
  physisch links):** durchgehend `Ajar` von t=0,4s bis t=211,1s (Fahrertür offen fast die ganze
  Session, dann beim Verstauen/Losfahren geschlossen) – kein gezielter Einzeltest, aber plausibel.
  **Gefunden dabei: `TURN_SW`/`FOG_SW`/`LIGHT`/die drei Wischer-Signale (alle auf 0x91, HS_SSU)
  lassen sich mit beiden DBC-Varianten GAR NICHT decodieren** (`LIGHT : 7|10@0+` ist mit 10 Bit
  offensichtlich fehlerhaft definiert, `cantools` wirft bei jedem Frame "Short data" →
  `can_log_parser.py`s pauschales `except Exception: continue` schluckt das, d.h. 0x91 wird seit
  jeher in der gesamten Pipeline lautlos komplett übersprungen). Betrifft nur die Schalter-Eingänge
  (Blinkerhebel-Stellung, Licht-Stellung, Wischerstufen) – die tatsächlichen Ausgangssignale
  (`Turn`, `Headlight`) auf 0x9A sind davon nicht betroffen und funktionieren wie oben gezeigt.
  **Wischer-Test (Testplan Punkt 4) bleibt daher unverifizierbar**, bis der DBC-Fehler behoben ist.

- **DBC-Fehler auf 0x91 (HS_SSU) behoben, 2026-09-12:** Ursache gefunden: `LIGHT : 7|10@0+`
  (10 Bit ab Bit7, Byte0 komplett + Bit15-14 von Byte1) überlappt zwangsläufig `FOG_SW`
  (Bit1-0 in Byte0). `cantools` baut für alle Big-Endian-Signale einer Botschaft EIN
  gemeinsames Packformat und geht dabei von überlappungsfreien Signalen aus – durch den
  Overlap zählt es Bit1-0 doppelt, kommt auf >64 Bit Gesamtlänge und wirft bei JEDEM Frame
  `ValueError: Short data` / `DecodeError`. Betraf 0x91 komplett, also auch `TURN_SW`,
  `HAZ_SW`, die drei Wischer-Signale und `WIP_F_INT`. Fix: `LIGHT` auf `7|6@0+` gekürzt
  (nur Bit7-2 von Byte0, die einzigen mit `FOG_SW` überlappungsfreien Bits ab Startbit 7)
  in beiden DBC-Dateien (`MX5ND_6thGenMazda_HSCAN.dbc` und `_extended.dbc`), inkl.
  `CM_ SG_`-Kommentar mit der Herleitung. Verifiziert gegen das komplette
  `candump-2026-09-12_120952.log`: alle 2218 Frames von 0x91 dekodieren jetzt fehlerfrei
  (vorher 100% Fehlerquote), `LIGHT` zeigt genau 4 saubere Werte 48/56/60/62 (binär
  110000/111000/111100/111110, Thermometer-/Balkencode-Muster, passt zu Lichtschalter-
  Raststufen). **Cross-Check `TURN_SW` gegen `Turn`@0x9A bestanden:** `TURN_SW` zeigt jetzt
  durchgehend `L` von t=78,4-84,2s und `R` von t=85,6-90,0s – exakt deckungsgleich mit den
  oben dokumentierten Blinkphasen auf 0x9A – und bleibt korrekt `Off` während des separaten
  Warnblinker-Tests (t=95,9-100,3s), da der Blinkerhebel dabei ja nicht bewegt wird.
  **Offen:** die bereits vorhandene `VAL_ 145 LIGHT`-Tabelle (769=Off/768=AUTO/896=TNS/
  960=HEAD) wurde für das alte 10-Bit-Feld erstellt und passt nicht mehr zum gekürzten
  6-Bit-Feld (max. Rohwert jetzt 63) – bewusst nicht angepasst, da eine korrekte
  Neuzuordnung (v.a. was aus "Off" vs "AUTO" wird, die im alten Feld nur über das jetzt
  entfernte Bit14 von Byte1 unterschieden wurden) eine echte Bedeutungs-Interpretation
  wäre, keine reine Bitlängen-Korrektur mehr. `LIGHT`s Skalierung/Bedeutung bleibt daher
  vorerst unsicher (Status `_maybe`). Der Wischer-Test selbst ist damit strukturell
  verifizierbar, aber inhaltlich noch nicht ausgewertet.

- **Systematischer Scan nach weiteren stillen Decode-Fehlern, 2026-09-12:** nach dem
  LIGHT-Fix per Skript geprüft, ob noch andere Botschaften am selben Bug leiden (`decode()`
  in `can_log_parser.py` hat *alle* Fehler global verschluckt, nicht nur die von 0x91).
  Gegen beide verfügbaren Logs (`candump-2026-09-12_120952.log` + `candump-2026-09-11_180456.log`,
  zusammen >670k Frames) getestet: zwei weitere Botschaften waren betroffen, beide behoben.
  - **0x4F2 (HUD_Height, HS_CMU) – 100% Fehlerquote:** `HUD_Bright : 35|4@0+` überlappte
    mit den unteren 4 Bit von `HUD_Height`s Byte4 (`27|12@0+`), exakt derselbe Fehlertyp wie
    LIGHT/FOG_SW. `HUD_Bright` **entfernt** (nicht verschoben – die Botschaft hat 6 komplett
    freie Bytes, eine neue Position wäre reines Raten ohne Beleg). Danach 2663/2663 Frames
    fehlerfrei, `HUD_Height` liegt bei 1797-1861 (0x705-0x745) – passt zum bereits vorhandenen
    Original-Kommentar "Min[+] 0x00C5, Max[-] 0x0DC5". `HUD_Bright` müsste bei Bedarf über
    einen gezielten Test (HUD-Helligkeit verstellen, welches freie Byte sich ändert) neu
    gefunden werden.
  - **0x40A (HS_IC_CentralConfig) – 316 Fehler:** `C100_VIN_1_6`/`C101_VIN_7_12`/
    `C102_VIN_13_17` hatten `@4-` als Byte-Order – "4" ist im DBC-Format ungültig (nur 0/1
    erlaubt), cantools interpretierte es stillschweigend als Little-Endian, was mit den
    Geschwisterfeldern derselben gemultiplexten Botschaft kollidierte. Auf `@0-` (Motorola,
    passend zum Muster aller anderen 48-Bit-Felder in dieser Botschaft) korrigiert. Danach
    5901/5901 Frames fehlerfrei, und die drei Rohwerte ergeben als ASCII gelesen durchgehend
    `JMZND6` + `E76004` + `12218` = `JMZND6E7600412218` (17 Zeichen, exakt VIN-Länge) – starkes
    Indiz für einen korrekten Fix, aber nicht gegen den echten Fahrzeugschein gegengeprüft.
  - **Ergebnis:** beide DBC-Dateien laden jetzt auch mit `strict=True` fehlerfrei, und alle
    Frames in beiden Logs dekodieren ohne Fehler (671956/671956 bzw. 660769/660769 Samples).
    `can_log_parser.py`s `decode()` verschluckt Fehler nicht mehr lautlos, sondern zählt und
    meldet sie pro Botschaft am Ende des Laufs – falls künftige Logs neue/andere Bit-Konflikte
    zeigen, fällt das jetzt sofort auf statt für Jahre unbemerkt zu bleiben.
  - **Nebenbefund, unabhängig von den obigen Fixes entdeckt:** `MX5ND_6thGenMazda_HSCAN.dbc`
    (die Basis-Datei) hatte gegenüber `_extended.dbc` zwischenzeitlich den Busknoten
    `UNKNOWN_ECU` sowie die drei darauf aufbauenden Botschaften 0x344/0x438/0x491 UND die
    `MsgCounter_maybe`-Signale in 0x121/0x542 verloren – nicht durch mich in dieser Session
    geändert, Nutzer bestätigt ebenfalls keine eigene Bearbeitung, Ursache bleibt ungeklärt.
    Anlass für die untenstehende Architekturklärung.
  - **DBC-Architektur geklärt (2026-09-12):** `HSCAN.dbc` soll unverändertes Original/Fallback
    bleiben (Spiegel des berumiya-Upstream-Repos), `_extended.dbc` ist der Fork, in dem Funde
    und Fixes gesammelt werden – deckt sich mit der schon bestehenden Notiz weiter unten
    ("Ist die primäre DBC für `LiveCanValues`"). `can_log_parser.py` folgte dem bisher NICHT
    (`DBC_HSCAN` zeigte auf die Basis-Datei) – jetzt behoben: lädt bevorzugt `_extended.dbc`,
    fällt nur auf die Basis-Datei zurück falls die erweiterte mal fehlt (gleiches Muster wie
    `status_gui.py` auf dem Pi). Sofort messbarer Effekt: `can_log_parser.py` deckt jetzt
    101/101 statt 98/101 IDs ab, 812128 statt 650039 dekodierte Signal-Samples im
    2026-09-12-Log. Die Basis-Datei bleibt ab jetzt bewusst unangetastet.

- **Gesamtkilometerstand gefunden und bestätigt, 2026-09-12:** `C001_ODO` in derselben
  gemultiplexten Botschaft 0x40A (HS_IC_CentralConfig) wie die VIN, Multiplexer-Wert 49153,
  Skalierung 1:1 km. Decodiert in `candump-2026-09-12_120952.log` durchgehend zu **169756 km**
  – deckt sich **exakt** mit dem am Kombiinstrument abgelesenen Wert. Im älteren
  `candump-2026-09-11_180456.log` 169749 km (7 km weniger, konsistent mit einer Fahrt am
  Vortag). Damit unabhängig vom VIN-Fund gegenverifiziert und ohne `_maybe` eingetragen.
  Zum Vergleich geprüft: `Mileage` bei 0x977 (andere Botschaft, `SG_ Mileage : 39|22@0+`)
  liefert dagegen nur Müllwerte (z.B. 1576872, 4008) – ist NICHT der Gesamtkilometerstand,
  bisher nicht weiter untersucht.

- **`Mileage`@0x977 gegen Momentan-/Durchschnittsverbrauch geprüft, 2026-09-12 – Hypothese
  verworfen, neue Hypothese offen:** Bitherkunft empirisch geprüft (Einzelbit-Tests): Feld
  besteht aus Byte4 (komplett) + Byte5 (komplett) + oberen 6 Bit von Byte6, kein Overlap mit
  `Date`. Werteverlauf über die Fahrt `candump-2026-09-11_202803.log` neben RPM/Speed/Pedal
  (0x202) gelegt: springt zwischen wenigen Clustern (z.B. ~2625450, ~528300, ~1576878) hin
  und her, OHNE erkennbaren Zusammenhang zu Drehzahl/Pedal/Geschwindigkeit (derselbe Cluster
  tritt bei 15-73 km/h und Pedal 8-37% auf, kehrt auch wiederholt zu fast denselben Werten
  zurück). Spricht GEGEN Momentanverbrauch/Durchschnittsverbrauch/Einspritzmenge – dafür
  müsste der Wert eng mit Pedal/Drehzahl mitlaufen. Byte4 allein macht bei den großen
  Sprüngen einen Satz (z.B. +1,57 Mio. Gesamtwert in 20s), der für keine übliche
  Verbrauchsgröße plausibel ist – eher ein Hinweis, dass Byte4 nicht zu Byte5/6 gehört
  (Botschaftsname `HS_CMU_MMmonth` deutet auf eine eigene, nie sauber verifizierte
  Vermutung des Original-Autors hin). **Neue Hypothese (Nutzer, 2026-09-12): könnte
  Restreichweite sein, aber noch nicht in km** – die Cluster-Größenordnung (Zehntausende bis
  niedrige Millionen) passt der Größenordnung nach eher zu einer sehr fein aufgelösten
  Reichweiten-/Distanzgröße (z.B. in Metern oder einer internen Einheit) als zu einer
  Verbrauchsrate. **Bei künftigen Logs im Auge behalten** und sobald das Y-Splitter-Kabel da
  ist (heute Abend erwartet) gegen den OBD-Fusion-Reichweiten-/Tankfüllstandswert legen und
  vergleichen (siehe `data/can/test_plan_2026-09-12.md` Abschnitt A).

- **Restlicher Bytebereich von 0x40A durchsucht, 2026-09-12:** `Central_Config_Index` ist
  praktisch eine UDS-DID (die Mux-Werte 49152/49153/49408/48896 etc. sind exakt die Hex-Codes
  0xC000/0xC001/0xC100/0xBF00...), Byte2-7 die zugehörige "ReadDataByIdentifier"-Antwort –
  erklärt das Namensschema C0xx/BFxx. Alle 41 definierten Sub-Felder dekodieren fehlerfrei
  (Datei besteht komplett `strict=True`, keine weiteren Bit-Overlaps/ungültigen Byte-Order-
  Ziffern wie beim VIN-Fix gefunden). Zwei weitere zusätzlich zu VIN/ODO unabhängig bestätigt:
  - `C000_TOTAL_TIME`: läuft in allen drei verfügbaren Logs exakt 1:1 mit der echten
    verstrichenen Zeit mit (+566,0s bei 566,7s Log-Dauer, +76,0s bei 76,0s, +218,0s bei
    218,4s) – vermutlich ein interner Uptime-/Betriebszeit-Zähler des Steuergeräts.
  - `BF00_IG_ON_Timer`: zählt Sekunden seit Zündung an. Fällt in
    `candump-2026-09-11_180456.log` mitten im Log von 191 auf 0 zurück – exakt der bereits
    dokumentierte Moment, in dem die Zündung wegen nicht getretener Kupplung versehentlich
    aus/ein ging, bevor der Motor gestartet wurde. Schöne unabhängige Kreuzbestätigung einer
    bereits bekannten Beobachtung.
  - Die restlichen 34 Felder (`C102`-`C104`, `BF01`-`BF21` außer `BF00`) sind in allen drei
    Logs komplett konstant – passt zu statischer Fahrzeug-Konfiguration/Kalibrierdaten, nicht
    zu Live-Telemetrie. Auffällig: viele haben nur 1-3 führende Bytes ungleich Null, der Rest
    durchgehend `00` (z.B. `BF01`=`31 00 00 00 00 00`) – möglicherweise ist die echte
    UDS-Nutzlast kürzer als die pauschal angenommenen 48 Bit (Präzedenzfall: `BF00` hat sich
    unabhängig als echte 16-Bit-Größe herausgestellt). **Bewusst nicht gekürzt** – mit nur
    einem Fahrzeugstand nicht unterscheidbar, ob die Nullbytes strukturell ungenutzt sind
    oder nur zufällig bei diesem Fahrzeug Null sind. Offen für den Fall, dass ein zweites
    Fahrzeug oder ein Log nach einem Konfigurations-Update zum Diffen verfügbar wird.

**Lektion für den nächsten Durchlauf:** (1) Zündung wirklich auf ON/Motor-an bringen, sonst sind
Kupplungs- UND Handbremsentest komplett wertlos (PCM-Kanäle senden nur mit laufendem Motor, und
`Parking_Brake` springt bei ACC/OFF fest auf "Applied" zurück). (2) Start-Tap erst drücken, wenn
man direkt an der Bedienung ist (bei der Tür lag die echte Aktion ausserhalb des geloggten
Fensters) – oder testweise die Checkliste durchgehen statt frei zu handeln, damit alles erfasst
wird. (3) Restliche Checklisten-Punkte (Blinker/Licht/Wischer/Tür links) noch nachholen.

## Y-Splitter-Kalibrierung durchgeführt (2026-09-12, candump-2026-09-12_211833, 20 Min)

Erste Fahrt mit OBD-Fusion + CAN gleichzeitig (Y-Kabel). Lag-Suche (Kreuzkorrelation, 5Hz-
Gitter) + lineare Regression zwischen echtem OBD-Referenzkanal und CAN-Kandidat:

- **Kupplung:** `CPP_PER_MZ` (OBD, echte 0-100%) vs. `Clutch_Pedal_Position_raw` (CAN, 0x130
  Byte7, 0-199 roh) – r=0,96 bei Lag -0,4s. Kalibrierung: **`CPP_PER_MZ% ≈ 0,4665 · raw + 0,56`**.
  Gegenprobe: der bekannte Bisspunkt-Rohwert (114-123, aus RPM-Reibphase) ergibt damit 55,6% –
  deckt sich exakt mit dem alten ~55%-Bisspunkt aus `CPP_PER_MZ`. Absolute Skala von
  `Clutch_Pedal_Position_raw` damit referenzgemessen (vorher nur Richtung+Anker bekannt).
  RMSE 6,4 Prozentpunkte, einzelne Ausreißer bei schnellen Schaltvorgängen (OBD pollt nur ~2Hz,
  aliast bei den 250-500ms-Kupplungspulsen) – kein Kalibrierfehler, Sampling-Artefakt.
- **Tankfüllstand:** `FLI` (OBD, echte %) vs. `Fuel_Tank` (CAN, 0x09E roh) – r=0,995 nach 15s-
  Medianglättung (filtert Tankschwappen raus). Kalibrierung: **`FLI% ≈ 2,486 · Fuel_Tank_raw − 0,02`**,
  RMSE 0,85 Prozentpunkte. **Löst den bisherigen "Fuel_Tank-Skala vermutlich falsch"-Verdacht** –
  die DBC-Formel kann durch diese lineare Beziehung ersetzt werden (bisheriger Ausweg über den
  Standard-OBD-PID 0x2F bleibt trotzdem als unabhängiger Referenzkanal sinnvoll).
- **MAF-Kandidat:** `MassAirFlowRate` (OBD, echt) vs. `MassAirFlowRate_maybe` (CAN, 0x167 Byte4) –
  nur r=0,85, hohe Residuen. Bestätigt den früheren Verdacht (korreliert eher mit MAP als mit
  echtem Luftmassenstrom) – **weiterhin nicht vertrauenswürdig**, keine neue Erkenntnis.

Analyseskript war Ad-hoc (nicht ins Projekt übernommen), Methodik (Lag-Suche per
Kreuzkorrelation auf gemeinsamem Zeitgitter, dann lineare Regression) bei Bedarf reproduzierbar.

## Byte-Suche Drosselklappenstellung (ETC_ACT) - kein Broadcast-Signal gefunden (2026-09-12)

Auftrag: eigenständiges CAN-Signal für die tatsächliche Drosselklappenstellung (`ETC_ACT`,
OBD-Referenzkanal) im Y-Splitter-Log (`candump-2026-09-12_211833.log`) per Byte-Suche
identifizieren - nicht das Gaspedal (`APP`), das schon bekannt ist.

**Methodik:** alle 111 CAN-IDs, jedes einzelne Byte + jedes benachbarte 16-Bit-Bytepaar
(BE/LE), auf gemeinsames 10Hz-Zeitraster gebracht, gegen `ETC_ACT` korreliert (roh +
trendbereinigt per gleitendem Median, wie im Bericht vom 2026-09-11).

**Ergebnis:** stärkste Kandidaten (r=0,93 roh/0,83 trendbereinigt) sind ausschließlich
bereits bekannte `APP_Accelerator_Pedal_Position`-Bytes (0x202/0x167) - die Suche findet
nur das Pedal wieder, kein unbekanntes Byte kommt annähernd heran.

**Berechnungsversuch:** `ETC_ACT ~ Pedal` linear, R²=0,87; mit Drehzahl zusätzlich
R²=0,89-0,91. Systematischer Rest bleibt, konzentriert um Schaltvorgänge/hohe Drehzahl
(z.B. t=325,9s: Pedal=0%, ETC_ACT=78,7% - entweder echter Zwischengas-Effekt oder
Latenzartefakt der nur ~2Hz gepollten OBD-Quelle). Keine belastbare 1:1-Rekonstruktion.

**Zwei externe Gegenproben, beide negativ:**
- Werks-Kommunikationsmatrix (`mx-5_can1.xlsx`): keine eigene Zeile für Drosselklappen-
  stellung, nur "Accelerator pedal opening angle information" (= Pedalsignal).
- RaceChrono-DB der NC-Vorgängerplattform (2005-2015, `mazda_mx5_nc.md`): 3 Kandidaten
  (0x200 Byte7, 0x215 Byte6, 0x240 Byte3) genannt - alle drei gegen unsere ND-Daten
  getestet, keine relevante Korrelation (≤0,15 trendbereinigt); 0x215 Byte6 ist bei uns
  bereits `WheelSpeed_4` - Byte-Belegung zwischen den Generationen neu vergeben.

**Fazit:** kein Beleg für ein eigenständig gebroadcastetes Drosselklappen-Signal auf
diesem HS-CAN-Bus - passt zum bekannten Muster (`AFR_MZ`/`ActualEnginePercentTorque`
ebenfalls Mode-22-only). Beste CAN-Näherung: berechnete Schätzung aus Pedal+Drehzahl
(R²~0,89), mit bekannten Schwachstellen bei Schaltvorgängen/Volllast. Nicht ohne neue
Datenlage (z.B. gezielter Leerlauf-mit-Last-Test) erneut aufrollen.

## Nachtrag: nichtlineare Pedal-Drossel-Beziehung + Abgleich gegen Teillastmodell (2026-09-12)

**Sättigung bestätigt:** eigene Bin-Analyse zeigt, `ETC_ACT` erreicht sein Maximum (86,2°)
bereits bei mehreren APP-Bins deutlich unter 80% - die Pedal->Drossel-Kennlinie ist
nichtlinear/sättigend, keine einfache lineare Skalierung. Pearson-Korrelation
unterschätzt das systematisch. Byte-Suche mit Rangkorrelation (Spearman) auf den
trendbereinigten Werten neu gerankt: die bereits bekannten Last-Signale
`MAP_Manifold_absolute_pressure_sensor` (0xFD Byte6, r=0,63), `MassAirFlowRate_maybe`
(0x167 Byte4-5, r=0,62) und `EngineLoad_related_maybe` (0x200 Byte0-1, r=0,59) liegen
jetzt VOR dem Pedalsignal selbst (r=0,58) - physikalisch schlüssig, da Luftmasse/MAP
direkte Folgen der echten Klappenstellung sind, das Pedal dagegen erst vom ECU
nichtlinear verarbeitet wird. Kein neues Byte gefunden, aber `MAP_CAN` ist der
physikalisch beste verfügbare CAN-Ersatz, falls je ein kontinuierliches
"wie offen ist die Drossel"-Signal gebraucht wird.

Nebenbefund: die frühere "Pedal=0%, ETC_ACT=78%"-Diskrepanz (t≈325,9s) war ein
Auflösungsartefakt der nur ~2Hz gepollten `ETC_ACT`-Quelle während einer <0,5s-
Schaltvorgangsserie bei Volllast (t=320-330s) - kein echtes Phänomen.

**Abgleich gegen das Teillastmodell (`ActualEnginePercentTorque`, siehe
`PROJEKT_STAND.md` "Teillastmodell"):** dieselbe Byte-Suche direkt gegen den
Teillastmodell-Zielkanal `ActualEnginePercentTorque` (auch in diesem Log vorhanden,
2415 Samples) wiederholt. Ergebnis deutlich klarer als bei ETC_ACT:
**`MassAirFlowRate_maybe` (0x167 Byte4-5) korreliert mit r=0,86 roh/0,79 rang-
trendbereinigt** - klar vor Pedal (0,72/0,68), `EngineLoad_related_maybe`
(0,76/0,76) und MAP (0,76/0,72). Lineares Modell (bester Lag -0,3s):
**`Torque% ≈ 3,17 · MassAirFlowRate_maybe_raw - 185,3`, R²=0,96, RMSE 6,1
Prozentpunkte**; mit Drehzahl zusätzlich R²=0,975. Das ist eine deutlich bessere
Drehmoment-Schätzung rein aus CAN-Daten als der bisherige (ETC_ACT,Drehzahl)-
Kennfeld-Ansatz nahelegen würde - stützt die Vermutung, dass `MassAirFlowRate_maybe`
trotz der am 2026-09-11 geäußerten Zweifel (Korrelation eher mit MAP als mit
RPM×MAP) eine echte last-/luftmassenbezogene Größe ist. Noch nicht in
`partial_load_model.py`/`performance_simulation.py` eingebaut, nur auf diesem
einen Log geprüft.

**Nachgetragen + validiert (2026-09-12):** direkte Kalibrierung des Rohwerts gegen
echten OBD-Luftmassenstrom (g/s) passt schlecht (R²=0,72, nicht durchgehend monoton -
Sprung zwischen raw=80 und raw=85). Grund: echter Luftmassenstrom skaliert bei
Volllast weiter mit der Drehzahl, Last-/Drehmomentprozent dagegen sättigt bei
Volllast unabhängig von der Drehzahl (per Definition "% des bei DIESER Drehzahl
möglichen Maximaldrehmoments") - genau das beobachtete Muster im engen Rohwertbereich
54-89. **Sinnvolle Einheit ist also Prozent (Last/Drehmoment), nicht g/s.** DBC-Signal
`MassAirFlowRate_maybe` (0x167, `MX5ND_6thGenMazda_HSCAN_extended.dbc`) umbenannt zu
`EngineLoad_or_Torque_pct_maybe`, Skalierung eingetragen (`raw*3.17-185.3`, [0|100]%).
Log neu dekodiert und direkt gegen den echten OBD-Kanal geprüft: **RMSE=5,65
Prozentpunkte, R²=0,966, mittlere Abweichung -0,33pp** (unverzerrt) - Formel greift
korrekt. Rohwerte außerhalb des in diesem Log beobachteten Bereichs (54-89) laufen
über die lineare Formel ins Negative/>100 (Extrapolation), auf 0-100 clippen. Nur auf
diesem einen Log kalibriert/geprüft, keine Cross-Validation über mehrere Fahrten.

## Konzept: weitere OBD-Werte per Byte-Suche in CAN-Daten wiederfinden (2026-09-12)

Nach dem Muster von ETC_ACT/Torque%: welche OBD-Kanäle aus `2026-09-12 211851`
(Y-Splitter-Log) sind noch nicht als CAN-Signal bestätigt, und lohnt sich dafür
eine Byte-Suche? Übersicht aller 60 Kanäle dieses Logs geprüft und in drei Gruppen
sortiert - **noch keine Suche durchgeführt, nur Priorisierung.**

**Methodik (unverändert, wie ETC_ACT/Torque%):** CAN-Rohlog einmal parsen, alle
111 IDs x (8 Einzelbytes + 14 Bytepaare BE/LE), gegen Zielkanal auf 10Hz-Raster
korrelieren (Pearson roh, Pearson+Spearman trendbereinigt - Spearman nicht
vergessen, hat bei ETC_ACT/Torque% die eigentlich besseren Kandidaten erst
sichtbar gemacht), bekannte Signal-Belegung aus der DBC ausschließen/kennzeichnen,
Web-Gegenprobe (Werksmatrix `mx-5_can1.xlsx`, Community-DBCs/RaceChrono) wo
sinnvoll. **Technische Verbesserung fürs nächste Mal:** Rohlog-Parsing +
Byte-Extraktion einmal pro Log in ein Skript auslagern (`scripts/can_byte_search.py
<log> <ziel_channel>` o.ä.), das den bisher jedes Mal neu geschriebenen Ad-hoc-Code
ersetzt - bisher 3x fast identisch neu getippt.

**Gruppe A - lohnt sich, genug Samples (~2000+, ~2Hz) für Korrelation:**
- `MassAirFlowRate` (echter g/s-Kanal) - **erneut offen**, weil sich der bisherige
  Kandidat (0x167 Byte4-5) als Last-/Drehmomentprozent statt echtem Luftmassenstrom
  herausgestellt hat (s.o.). Eigener, neuer Suchlauf nötig.
- `BFP_PRE_MZ` (Bremsflüssigkeitsdruck) direkt gegen CAN `BrakePressure` (0x78,
  bereits signed-korrigiert) - beide sollen dieselbe physikalische Größe sein,
  einfacher direkter Plausibilitätscheck (Kalibrierung/Einheit), kein Byte-Scan
  nötig, nur Lag+Regression wie bei Kupplung/Tank.
- `AFR_MZ`/`AFR_ACT_MZ` (Lambda/AFR) - bisher nur als "wahrscheinlich Mode-22-only"
  angenommen (Analogieschluss zu ActualEnginePercentTorque), nie selbst durchsucht.
  Für WOT-Erkennung relevant ([[mx5_wot_detection_criteria]]) - ein CAN-Fund wäre
  fürs Live-GUI (`status_gui.py`) wertvoll.
- `CommandEquivalenceRatio` - am 2026-09-11 schon gesucht (kein Treffer), aber nur
  mit Pearson, vor der Sättigungs-Erkenntnis. Mit Spearman erneut versuchen.
- `TimingAdvance` - gleicher Fall wie CommandEquivalenceRatio, gleiche Wiederholung
  wert.

**Gruppe B - nur ~20 Samples/Log (grob 1/Minute, "Slow-Group"-PIDs), Korrelation
nicht sinnvoll (zu wenig Zeitauflösung):** `BATT_SOC`, `ControlModuleVoltage` (nur
2 Samples!), `CatalystTemperatureBank1Sensor1`, `CommandedFuelRailPressureA`,
`FuelRailPressureA`, `FuelRailTemperatureA`, `FuelPressureControlSystemSupported`,
`TransmissionActualGearRatio/Status/Supported`, `WU1-4_P_TPM_IC`, `Rpm`, `APP`
(die beiden letzten sind ohnehin die bekannten Duplikat-Slots, siehe
`build_datalake.py`-Kommentare). **Alternative statt Byte-Korrelation:** groben
Fenster-Mittelwert-Vergleich (z.B. 60s-Bins) statt Zeitreihen-Korrelation, oder
die OBD-Fusion-PID-Priorität für die interessanten Kanäle (`ControlModuleVoltage`,
`BATT_SOC`) erhöhen, falls die App das zulässt - sonst bleibt die Zeitauflösung
zu grob für einen Byte-Fund. `ControlModuleVoltage`/`BATT_SOC` haben zudem
mögliche Entsprechungen in der Werksmatrix ("Supply voltage", "Battery charge
status") - dort zuerst nach Kandidaten-IDs suchen, dann grob gegenprüfen.

**Gruppe C - abgeleitet/berechnet, kein eigener Sensor-Rohwert, keine Suche
sinnvoll:** `CO2Flow`, `InstantCO2Rate`, `TotalCO2`, `InstantFuelEconomy`,
`TotalFuelEconomy`, `FuelRate` (alle vermutlich reine Funktionen von
MAF/AFR/Speed, keine eigenständige Bus-Nachricht zu erwarten). `TM_GEST`
(Getriebe-Gangstatus) ist ebenfalls kein neues Ziel - Gang ist über
`Gear_CAN`/`MT_Gear_Status` bereits aus CAN bekannt, `TM_GEST` wäre nur eine
redundante Bestätigung, kein neuer Fund.

**Empfohlene Reihenfolge:** BFP_PRE_MZ-Check zuerst (billig, hohe Erfolgschance,
kein neuer Scan-Code nötig), dann MassAirFlowRate (echtes g/s), dann AFR_MZ,
zuletzt CommandEquivalenceRatio/TimingAdvance-Wiederholung (niedrigere
Erfolgswahrscheinlichkeit, schon einmal ergebnislos durchsucht).

### Detailplan Gruppe A - DBC-Richtigkeit explizit mit in Frage stellen (2026-09-12)

**Leitgedanke:** die Community-DBC hat sich wiederholt als fehlerhaft erwiesen
(DoorLeft/Right vertauscht, BrakePressure Vorzeichenfehler, LIGHT-Bit-Overlap,
VIN-Byte-Order-Fehler, und jetzt `MassAirFlowRate_maybe` war tatsächlich Last-%).
Die Byte-Suche darf sich deshalb NICHT auf unbelegte ("unclaimed") Bytes
beschränken - bereits durch ein `SG_` belegte Bytes bleiben Teil des
Kandidaten-Pools (technisch ohnehin schon so: die `coverage`-Prüfung markiert
bekannte Belegung nur als Kontext-Spalte, filtert nicht raus). Auswertung
explizit auch auf diese Frage hin: **korreliert ein bereits belegtes Byte
stärker mit einer ANDEREN physikalischen Größe als der, die die DBC ihm
zuschreibt?** Das wäre ein Hinweis auf eine weitere DBC-Fehlzuordnung, nicht nur
auf ein neues Signal.

Pro Zielkanal geplanter Ablauf:

1. **`BFP_PRE_MZ` (Bremsflüssigkeitsdruck, OBD) vs. `BrakePressure`@0x78 (CAN)** -
   direkter DBC-Korrektheitstest, kein Byte-Scan nötig (Ziel-Byte schon bekannt).
   Bisher wurde bei `BrakePressure` nur der Vorzeichenfehler (Unstetigkeit)
   behoben, die **absolute Kalibrierung nie gegen einen echten Referenzkanal
   geprüft** (Statusdok: "bleibt weiterhin ungeklärt"). Plan: `BFP_PRE_MZ`
   (Einheit prüfen - vermutlich kPa laut `CANONICAL_UNIT`) direkt gegen die
   DBC-Formel (`raw*0.001-40` bar, signed) mit Lag-Suche + Regression
   vergleichen, wie bei Kupplung/Tank. Stimmt Steigung/Offset NICHT (z.B. falscher
   Faktor oder Offset ungleich der erwarteten Einheitenumrechnung) - Faktor/Offset
   in der DBC korrigieren, nicht nur als "ungeklärt" stehen lassen.
2. **`MassAirFlowRate` (echtes g/s) - voller Byte-Scan, KEINE Bytes ausschließen.**
   Da der bisherige Kandidat an dieser Stelle (0x167 B4-5) nachweislich falsch
   benannt war, ist auch zu prüfen, ob ein AKTUELL ANDERS belegtes Byte
   (z.B. `EngineLoad_related_maybe`@0x200, `MAP_Manifold_absolute_pressure_sensor`
   @0xFD, oder sogar ein bisher als "sicher" geltendes Signal) in Wirklichkeit
   besser zu echtem Luftmassenstrom passt als zu seiner jetzigen Bezeichnung.
   Physik-Erwartung als Gegenprobe (wie am 2026-09-11 versucht, aber diesmal mit
   echtem MAF-Referenzkanal statt Kandidat-gegen-Kandidat): MAF sollte mit
   RPM*MAP staerker korrelieren als mit MAP allein (Speed-Density-Prinzip) -
   dieser Test war vorher nicht moeglich (kein Referenzkanal), jetzt schon.
3. **`AFR_MZ`/`AFR_ACT_MZ` (Lambda) - voller Byte-Scan.** Bisher nie gezielt
   gesucht, nur als "wahrscheinlich Mode-22-only" angenommen (Analogieschluss).
   Zusaetzlich pruefen: gibt es ein Byte, das aktuell als etwas anderes
   deklariert ist, aber das bekannte AFR-Verhalten zeigt (Absinken Richtung
   ~0.9 bei Volllast, Sprung auf ~2.0-Sentinel bei Schubabschaltung - das
   Fingerprint-Muster aus der 2026-09-11-Suche, diesmal mit echtem
   Referenzkanal statt nur Muster-Heuristik pruefbar)?
4. **`CommandEquivalenceRatio` / `TimingAdvance` - Wiederholung mit Spearman +
   Reference vorhanden.** Der Suchlauf vom 2026-09-11 hatte noch KEINEN
   Referenzkanal (beide OBD-Werte lagen damals nicht vor/wurden nicht genutzt)
   und nur Pearson - beide Einschraenkungen sind jetzt behoben. Gleiche
   "auch belegte Bytes pruefen"-Regel wie oben.

**Ergebnisformat wie gewohnt:** Treffer mit Formel + R²/RMSE (roh + trendbereinigt
+ Spearman) ins Statusdok/Memory, inkl. expliziter Aussage ob eine bestehende
DBC-Zuordnung dadurch bestaetigt, unveraendert unsicher, oder widerlegt wird.

### Gruppe A abgearbeitet (2026-09-12)

**1. `BFP_PRE_MZ` vs. `BrakePressure` - DBC-Fehler gefunden und behoben.** Direkter
Soll-Ist-Vergleich (Lag-Suche + Regression, kein Byte-Scan noetig) zeigt: die
bisherige Formel `(0.001,-40)` sagt beim Ruhewert (92,6% der `BFP_PRE_MZ`-Samples
sind exakt 0 kPa, haeufigster Rohwert -26429) `-66,4 bar` voraus - physikalisch
unmoeglich. Neu kalibriert direkt gegen `BFP_PRE_MZ` (bester Lag -0,3s):
**Faktor `0.0012413`, Offset `+32.7986`** statt `(0.001,-40)` - nicht nur die
Groesse des Offsets war falsch, auch das Vorzeichen. Trifft den Ruhewert jetzt
korrekt (Vorhersage bei raw=-26429: ~0 bar), **R²=0,986, RMSE 0,57 bar** ueber die
komplette Fahrt inkl. mehrerer Bremsungen. DBC (`MX5ND_6thGenMazda_HSCAN_extended.dbc`,
BO_120/0x78) aktualisiert, alle 4 CAN-Logs neu dekodiert, Datalake neu gebaut -
`BrakePressure_CAN` liegt jetzt bei ~0 bar in Ruhe und bis ~49 bar bei einer
bekannten Vollbremsung (vorher durchgehend -27 bis -67 bar). Nur an diesem einen
Log kalibriert.

**2. `MassAirFlowRate` (echtes g/s) - voller Scan ohne Ausschluss: kein CAN-Byte,
aber ein physikalischer Ersatz gefunden.** Bester Byte-Kandidat nur r=0,58
(Spearman, trendbereinigt) - deutlich schwaecher als die Treffer bei Torque%
(0,79) oder Bremsdruck (0,99). Physik-Gegenprobe (diesmal mit echtem
Referenzkanal moeglich): **`RPM*MAP` korreliert mit r=0,956 (unbereinigt) bzw.
0,972 (bester Lag -0,4s)**, deutlich vor MAP allein (r=0,69) - genau das
erwartete Speed-Density-Verhalten fuer echten Luftmassenstrom (im Gegensatz zu
`EngineLoad_or_Torque_pct_maybe`, das staerker mit MAP allein als mit RPM*MAP
korreliert - bestaetigt nochmal, dass es KEIN echtes MAF-Signal ist). Lineares
Modell: **`MAF(g/s) ≈ 0.00019004*(RPM*MAP) - 8.08`, R²=0,945, RMSE 8,6 g/s**.
Kein neuer CAN-Fund, aber ein berechenbarer Ersatz aus zwei bereits bekannten,
bestaetigten Signalen - kein Mode-22-Polling fuer MAF mehr noetig.

**3. `AFR_MZ`/`AFR_ACT_MZ` (Lambda) - kein Kandidat.** Voller Scan (auch belegte
Bytes), bester Treffer nur r≈0,47 (Spearman) - deutlich unter der Signifikanz-
Schwelle aller bisherigen echten Funde (≥0,6). Bestaetigt die bisherige Annahme
"wahrscheinlich Mode-22-only" jetzt direkt statt nur per Analogieschluss.

**4. `CommandEquivalenceRatio`/`TimingAdvance` - Wiederholung mit Spearman +
Referenzkanal, weiterhin kein Kandidat.** Max. r≈0,43 bzw. 0,53 (Spearman) - auch
mit den beiden Verbesserungen gegenueber dem 2026-09-11-Suchlauf (Referenzkanal
diesmal vorhanden, Spearman statt nur Pearson) kein belastbarer Treffer.
Schliesst die am 2026-09-11 offen gelassene Frage endgueltig: beide Kanaele sind
nicht auf HS-CAN broadcastet.

**Fazit Gruppe A:** von 5 gepruesten Zielen 1 echter DBC-Fehler gefunden+behoben
(Bremsdruck), 1 physikalischer Ersatz statt direktem Fund (MAF via RPM*MAP), 3
Bestaetigungen "nicht broadcastet" (AFR, CommandEquivalenceRatio, TimingAdvance).
Der DBC-Skepsis-Ansatz (auch belegte Bytes mitpruefen) hat sich bei Punkt 1
ausgezahlt - kein weiterer Fehlkandidat bei den anderen vier gefunden.

## Bidirektionale Vollgas-Fahrt: Beschleunigungsmodell validiert (2026-09-12)

Lang erwartetes Ereignis im Y-Splitter-Log: derselbe Autobahn-Abschnitt in beide
Richtungen mit Vollgas gefahren, ~142s Abstand. Automatisch erkannt aus CAN-Pedal
+ GPS-Peilung: West t=508,6-566,9s (Peilung ~270-276°, Gänge 4-6, 131->228 km/h),
Ost t=709,4-791,8s (Peilung ~82-93°, Gänge 3-6, 104->237 km/h) - exakt derselbe
Lat/Lon-Korridor. Vollständige Auswertung, siehe Memory `mx5_bidirectional_wot_
validation.md` fuer alle Details.

**Erster Durchgang (nur bidirektionale Mittelung):** Gang 4 zeigte in beiden
Richtungen ein Verhaeltnis Messung/Modell < 1,0 (0,90/0,94-0,99) - sah nach echtem
Modell-Bias aus. Gang 5 zeigte grosse Ost-West-Differenz (0,68-0,76 vs. 0,93-0,96)
- Verdacht auf Windeinfluss.

**Zweiter Durchgang, MIT echten Hoehendaten (DGM) und echtem Wind (Nutzer-Hinweis:
die Strecke fuehrt ueber eine Kuppe) - bestehende Infrastruktur wiederverwendet
(`top_speed_validation.segment_grade()`, `coastdown_analysis.wind_at()`):**
- **Kuppe bestaetigt und in beiden Richtungen fast identisch vermessen** (Median-
  Differenz nur 0,25m ueber 3045m gemeinsame Strecke - starker Beleg, dass es
  wirklich dieselbe Strasse ist): Hoehe steigt von ~51,6m auf einen Scheitelpunkt
  ~57,6m (bei ~55-65% der gemeinsamen Strecke), dann Abfall auf ~49,2m.
- **Echter Wind fuer exakt diese Stunde** (Open-Meteo-Archiv): ~5,6 km/h aus
  ~253-254° (WSW) -> Ruckenwind-Komponente West -1,50 m/s, Ost +1,49 m/s - fast
  perfekt symmetrisch (validiert die Winddaten selbst).
- **Korrigiertes Verhaeltnis Messung/Modell:** West Gang4 (Steigung +0,77%):
  0,91->**0,98**. West Gang5 (+0,74%): 0,76->**0,93**. West Gang6 (-0,52%):
  0,95->**1,05**. Ost Gang3/4: Segmente nur 34m/177m lang - unter der 200m-
  Mindestlaenge von `segment_grade()`, Korrektur dort nicht belastbar. Ost Gang5
  (-0,07%, fast flach): 0,97->0,89. Ost Gang6 (-0,38% ueber 3,3km gemittelt, nahe
  Vmax): 1,54->0,65, aber absolute Differenz nur 0,06 m/s² - Verhaeltnis nahe
  Vmax weiterhin nicht aussagekraeftig.

**Revidierte Kernaussage:** der zunaechst vermutete "Modell-Bias" in Gang 4/5 war
zu einem grossen Teil echte Physik - die Westfahrt lag genau auf dem Anstieg zur
Kuppe plus Gegenwind. Nach Korrektur trifft das Modell alle drei West-Gaenge sehr
gut (0,93-1,05). Das Antriebsstrangmodell validiert sich damit deutlich besser,
als die erste (hoehen-naive) Auswertung nahelegte.

**Nebenfund:** `wot_segments()` in `drivetrain_model_validation.py` lieferte fuer
dieses Log lautlos 0 Segmente (bekannter kaputter APP-Duplikat-Kanal wurde nicht
als unplausibel erkannt) - gefixt: faellt jetzt automatisch auf den ETC_ACT+
Lambda-Fallback zurueck. Keine Regression (166 statt 153 Segmente insgesamt ueber
alle Logs, Korrelation weiterhin 0,99).

## Praezisions-Kuppenmodell aus ALS-Rohdaten gebaut (2026-09-13)

Auftrag: Kuppe so genau wie moeglich modellieren und fuer die Vmax-Validierung
verfuegbar machen. Vorfrage des Nutzers dazu bereits beantwortet: das global
genutzte 1m-DGM-Cache-Raster (`elevation_model.py`, `GRID_RES_M=1.0`) ist eine
Vereinfachung - die rohen ALS-Punktwolken haben eine native Dichte von
**~12-15 Punkten/m² (mittlerer Abstand ~0,27-0,29m)**, also deutlich feiner als
die angefragten 0,4m.

**Neues Skript `scripts/crest_profile_wot_2026_09_12.py`:** extrahiert rohe
Bodenpunkte direkt aus `höhendaten/als_*.zip` (6 Kacheln, ~75 Mio. Punkte) in
einem Fahrbahnkorridor um die tatsaechlich gefahrene GPS-Spur, robuster
Median je 1m-Bin, 60m-Glaettung (loest die ~1km-Kuppenform sauber auf, ohne
ALS-Rauschen).

**Zwei Iterationen bis zur sauberen Loesung:**
1. Erster Versuch: EINE gemeinsame Mittellinie (Polynom durch beide
   Richtungen kombiniert) + 20m-Korridor - erzeugte eine falsche -11,5%-
   Steigungsspitze direkt nach dem Scheitelpunkt. Ursache gefunden: die beiden
   Fahrbahnen dieser geteilten Autobahn liegen ~14-16m seitlich versetzt
   (direkt an den GPS-Spuren beider Richtungen bei gleicher Ost-Koordinate
   nachgewiesen) - eine gemeinsame Mittellinie liegt dazwischen, der 20m-
   Korridor faengt streckenweise BEIDE Fahrbahnen ein.
2. Fix: **getrenntes Profil pro Richtung**, jeweils eigene GPS-Spur als
   Mittellinie, 8m-Korridor (bleibt sicher auf der eigenen Fahrspur). Zusaetzlich
   Mittellinie von Polynom-Fit auf **stueckweise-lineare Interpolation durch die
   rohen GPS-Fixe** umgestellt - ein Polynom durch nur 65-89 Punkte ueber 3-5km
   war nicht flexibel genug (erste Version: West-Scheitelpunkt 370m von Ost's
   unabhaengig ermitteltem Scheitelpunkt entfernt, 3m niedriger). Nach dem Fix:
   **beide unabhaengig aus entgegengesetzten Fahrten gebauten Profile stimmen
   fast exakt ueberein** (Scheitelpunkt 4m auseinander, Hoehe 0,31m Differenz) -
   starke Validierung der Methode selbst.

**Neues Skript `scripts/precise_vmax_validation_2026_09_12.py`:** nutzt fuer
jedes der 7 Gang-Segmente (3x West, 4x Ost) die LOKALE Steigung an der
tatsaechlichen GPS-Position (nicht einen Segment-Mittelwert) plus echten
historischen Wind. Wichtige Vorzeichenfalle dokumentiert: die Kuppen-Datei
speichert d(Hoehe)/d(Ost-Koordinate) - Ost kann das direkt nutzen (faehrt in
Ost-Richtung), West (faehrt in West-Richtung) muss das Vorzeichen umdrehen.

**Ergebnis - deutlich praeziser als die Segment-Mittelwert-Methode:**

| Richtung | Gang | v_mean | lokale Steigung | Verh. flach | Verh. korrigiert |
|---|---|---|---|---|---|
| West | 4 | 159 km/h | +0,13% | 0,94 | **0,98** |
| West | 5 | 206 km/h | +0,67% | 0,81 | **1,01** |
| West | 6 | 227 km/h | -0,36% | 1,91 | 3,51 (Vmax-nah, absolute Luecke nur 0,08 m/s²) |
| Ost | 3 | 124 km/h | +0,02% | 0,97 | **0,96** |
| Ost | 4 | 163 km/h | +0,02% | 1,01 | **0,98** |
| Ost | 5 | 202 km/h | -0,07% | 1,05 | **0,97** |
| Ost | 6 | 229 km/h | -0,42% | 3,01 | 0,77 (Vmax-nah, absolute Luecke nur ~0,03 m/s²) |

Alle nicht-Vmax-limitierten Gaenge (3,4,5 in beide Richtungen, 124-206 km/h)
landen bei **0,96-1,01** - eine sehr starke Bestaetigung der CdA/Crr/eta-Kette
des Modells ueber einen weiten Geschwindigkeitsbereich. Die beiden Vmax-nahen
Gang-6-Segmente bleiben der bekannte Schwierigkeitsfall (winzige Nettokraft
nahe dem Gleichgewicht macht die Verhaeltniszahl instabil bei kleiner absoluter
Differenz).

**Datenprodukte:** `data/elevation/crest_profile_2026-09-12_wot.npz` (Profile
pro Richtung: `s_m`, `elev_m`, `grade`, GPS-Referenzpunkte),
`results/precise_vmax_validation_2026-09-12.json`. Spezifisch fuer diese eine
Fahrt/Strecke - fuer eine andere Strecke muesste `crest_profile_wot_2026_09_12.py`
erneut mit anderen Zeitfenstern/Kacheln laufen.

## Praezisions-Steigung in segment_grade() selbst uebernommen (2026-09-13)

Auf Nutzerwunsch generalisiert: nicht nur dieses eine Kuppenereignis, sondern
alle Modelle, die in die Simulation einfliessen, sollen von der hoeheren
Aufloesung profitieren. Die Korridor-Technik aus `crest_profile_wot_2026_09_12.py`
ist jetzt fest in `top_speed_validation.segment_grade()` eingebaut - der
Funktion, die BEIDE Pipelines (`coastdown_analysis.py` fuer CdA/Crr-Fits,
`top_speed_validation.py` fuer Vmax-Checks) fuer jedes Segment ueber alle ~100
Logs aufrufen.

**Neue Funktion `_precise_grade_from_raw_points()`:** eigene GPS-Spur des
Segments als Mittellinie, 8m-Korridor, dominante Achse (Ost oder Nord, je nach
Spannweite) als Positionsachse. Faellt automatisch auf die alte 1m-Raster-
Methode zurueck, wenn eine beruehrte Kachel keine rohe ALS-Punktwolke hat, oder
das Segment zu kurz (<50m, vorher 200m) bzw. zu duenn besetzt ist.

**Neu in `elevation_model.py`:** `get_raw_ground_points(e_km, n_km)` - 8-Kacheln-
LRU-Cache fuer rohe ALS-Bodenpunkte (float32, ~150MB/Kachel), bewusst kleiner
als der bestehende 1m-Raster-Cache (64 Kacheln, ~4MB/Kachel je nach Groesse).

**Bug gefunden + behoben beim Testen:** die Positionsachse hatte einen ±50m-
Rand ueber die GPS-Spur hinaus (fuer den Glaettungsfenster-Rand), aber das
Binning nutzte `s = p_pos - pos_sorted[0]` - Punkte im Rand VOR dem Spurbeginn
bekamen negatives `s`, `np.digitize` warf sie alle in Bin 0, und
`bins[grouped.index-1]` fuer Index 0 ergab `bins[-1]` (Python-Negativindex)
statt `bins[0]` - verwuerfelte die Positions-Reihenfolge komplett. Fix:
`s = p_pos - p_pos.min()` (immer nicht-negativ). Durch Gegenpruefung gegen die
bereits bekannten West/Ost-Kuppenwerte sofort aufgefallen.

**Validiert:** die 7 urspruenglichen bidirektionalen Segmente durch die neu
generalisierte Funktion gejagt - liegen 0,02-0,05 Prozentpunkte von den alten
Werten entfernt (z.B. West Gang4: +0,755% neu vs. +0,77% alt), **Ost Gang4
(177m) bekommt jetzt erstmals ueberhaupt eine Steigung** (+0,202%) - die alte
200m-Mindestlaenge hatte das vorher ausgeschlossen.

**Voller Regressionslauf, beide Pipelines, alle ~100 Logs:** keine Abstuerze,
keine Verzerrung. `top_speed_validation.py`: 104 Segmente, 96 mit Steigungs-
korrektur, mehrere jetzt mit Quelle "Brandenburg-ALS-praezise". `coastdown_
analysis.py`: 14 Ausrollereignisse, ebenfalls teilweise aufgewertet. Bekanntes
Muster (Bayern-DGM1 unzuverlaessig, Steigungskorrektur hilft moderat) bleibt
erhalten. Tradeoff wie angekuendigt: pro Segment spuerbar langsamer (volle
Rohpunktwolke statt kompaktem Cache) - fuer gelegentliche Validierungslaeufe
akzeptabel, kein Hot-Path-Einsatz.

**Dritter Abgleich mit `top_speed_validation.py`** (spezialisiert auf Gang-6/
Vmax, regressionsbasierte Beschleunigung statt Endpunkt-Differenz, eigene
DGM-Gefaellekorrektur, bias-korrigiertes Modell aus `performance_simulation.py`):
fand dieselben zwei Segmente automatisch (nach demselben Silent-Bug-Fix in
`wot_gear6_candidate_mask()`, gleiches Muster wie oben - keine Regression,
104 Segmente insgesamt).

| | West (523,6-548,1s) | Ost (719,5-773,2s) |
|---|---|---|
| Gefaelle (DGM, Segment-Mittel) | -0,55% | -0,34% |
| a gemessen (Regression) | +0,119 m/s² | +0,106 m/s² |
| a Modell flach (bias-korr.) | -0,023 m/s² | -0,048 m/s² |
| a Modell +Gefaelle (bias-korr.) | **+0,031 m/s²** | -0,015 m/s² |
| Vmax bei diesem Gefaelle | **227,0 km/h** | 225,4 km/h |

West: Gefaellekorrektur bringt das Modell sehr nah an die Messung, berechnete
Vmax (227,0) trifft die tatsaechlich erreichte Hoechstgeschwindigkeit (228 km/h)
fast exakt. Ost: Korrektur hilft deutlich weniger, berechnete Vmax (225,4) liegt
klar unter der tatsaechlich erreichten 237 km/h. Erklaerung: Ost-Segment ist mit
53,6s/~3,3km viel laenger als West (24,5s) - der eine gemittelte Gefaellewert
verwaessert eine guenstigere (staerker abschuessige) Teilstrecke gegen Ende, wo
237 km/h erreicht wurden - eine Grenze der Ein-Wert-Gefaellekorrektur bei langen,
ungleichmaessigen Segmenten, kein Modellfehler.

## Nächste sinnvolle Schritte
1. ~~Y-Splitter-Kabel ankommen lassen, dann Abschnitt A aus `data/can/test_plan_2026-09-12.md`
   (OBD-Fusion + CAN gleichzeitig) für echte %-Referenzwerte (Kupplung, Tankfüllstand, MAF).~~
   **Erledigt für Kupplung + Tank (siehe oben), MAF weiterhin ungeklärt.**
2. ~~Standtests aus Testplan-Abschnitt B~~ **teilweise am 2026-09-12 durchgeführt, siehe
   "Standtests durchgeführt" oben.** Lenkrad-Anschläge erfolgreich eingefangen (±490°,
   Motor lief kurz vorher). Kupplung + Handbremse unbrauchbar, weil Motor während der
   Checkliste aus/ACC war (PCM still, `Parking_Brake` springt bei ACC fest auf "Applied").
   Tür-Test durch Tap-Timing-Drift uneindeutig. Wiederholen mit: Zündung durchgehend auf
   ON/Motor an, Start-Tap direkt bei der Handlung drücken, und die noch fehlenden Punkte
   (Blinker/Licht/Wischer, Tür links) ergänzen.
3. Fahrmanöver aus Testplan-Abschnitt C (mehrere Vollbremsungen für Rollover-Test, Schaltvorgänge
   in verschiedenen Drehzahlbereichen, Vollgas-Sprints, Kurven beidseitig).
4. Standard-OBD-Mode-1-Polling (PID 0x05/0x0F/0x2F) auf dem Pi ergänzen, für sauberen Tankfüllstand.
5. Sobald weitere CAN-Logs mit begleitendem GPS-Track vorliegen: Paar in `CAN_GPS_PAIRS`
   (`scripts/build_datalake.py`) ergänzen und `python scripts/build_datalake.py` neu laufen lassen.
6. Perspektivisch: verifizierte CAN-Signale (jetzt schon im Datalake: Drehzahl, Gas, Bremse,
   Lenkwinkel, Kupplung, Radgeschwindigkeiten) ins bestehende Fahrleistungsmodell einspeisen,
   für die geplante Querdynamik/Kurvenmodell-Erweiterung.
7. **Laufende Prüfung:** `EngineLoad_or_Torque_pct_maybe` (0x167, Formel `raw*3.17-185.3`)
   ist bisher nur an EINEM Log (2026-09-12 211851) kalibriert/geprüft (RMSE 5,65pp,
   R²=0,966) - keine Cross-Validation über mehrere Fahrten. Bei jedem künftigen Log mit
   gleichzeitig CAN und dem OBD-Kanal `ActualEnginePercentTorque` (selten, siehe
   Teillastmodell-Datenbasis): decodierten Wert gegen `ActualEnginePercentTorque`
   desselben Logs vergleichen (RMSE/R²) und hier nachtragen.

## Bremsmodell mit CAN-Daten angereichert (2026-09-13)

Auf Nutzerwunsch begonnen (siehe "weitere Modelle, die von CAN-Aufloesung
profitieren wuerden" oben): `scripts/braking_model.py` nutzt jetzt zusaetzlich
`CAN_LOG_PAIRS` (analog zu `CAN_GPS_PAIRS`, bisher nur `2026-09-12 211851.dlg`
<-> `candump-2026-09-12_211833`) und eine neue Funktion `_can_enrich_event()`:
pro Bremsereignis auf einem gepaarten Log zusaetzlich CAN-`VehicleSpeed`
(~50Hz statt OBD ~2-4Hz, regressionsbasierte Verzoegerung statt Zwei-Punkt-
Differenz), das heute erst korrekt kalibrierte `BrakePressure_CAN` (bar) als
unabhaengige Referenz neben `BFP_PRE_MZ` (kPa), und ein erster ABS-/Schlupf-
Indikator (max. Spreizung zwischen den 4 `WheelSpeed_CAN_*`-Kanaelen, kein
vollstaendiges ABS-Modell). Rein additiv (neue `can_*`-Felder) - die ~100
OBD-only-Logs bleiben unveraendert (Anreicherung wird uebersprungen, wenn kein
gepaartes CAN-Log existiert).

**Vorzeichenfehler beim Test sofort aufgefallen** (Gegenprobe gegen das
etablierte `obd_avg_decel_g`): `can_decel_g` hatte ein zusaetzliches
Vorzeichen-Flip - ergab zunaechst eine unsinnige Korrelation von -0,925
zwischen OBD und CAN, nach dem Fix +0,925. Gleiche Lektion wie bei der
Hoehen-Praezisionsarbeit: neue Kennzahl immer gegen eine bekannt-gute
gegenpruefen, bevor man ihr vertraut.

**Ergebnis ueber die 14 auswertbaren Bremsereignisse dieses einen gepaarten
Logs:**
- **Korrelation OBD- vs. CAN-Verzoegerung: 0,925, RMSE 0,048g** - beide
  Methoden bestaetigen sich gegenseitig, CAN liefert bei kurzen/schwachen
  Ereignissen die praezisere Zahl (mehr Stuetzpunkte fuer die Regression).
- `BrakePressure_CAN` (bar) folgt `BFP_PRE_MZ` (kPa) proportional ueber den
  ganzen beobachteten Bereich (5-44 bar / 470-4498 kPa).
- Radspreizung meist klein (0,2-1,8 km/h), ein 3,3 km/h-Ausreisser beim
  schwaechsten Ereignis (470 kPa/0,18g) - nicht ueberinterpretieren (nur ein
  Sample), aber im Auge behalten.

**Voller Regressionslauf ueber alle Logs** (987 Bremsereignisse insgesamt,
unveraendert fuer die CAN-losen Logs) - kein Absturz, keine Verzerrung.

**Naechster Schritt fuer dieses Modell:** wie bei Drivetrain/Coastdown wirkt
sich das erst auf zukuenftige CAN-gepaarte Fahrten aus - fuer eine breitere
Wirkung braucht es mehr Sessions mit laufendem CAN-Logger waehrend echter
Bremsmanoever (idealerweise auch eine Vollbremsung mit ABS-Eingriff, um den
Radspreizungs-Indikator an einem eindeutigen Fall zu pruefen).

## Drivetrainmodell: Steigungs-/Windkorrektur auf alle Gaenge/Logs erweitert (2026-09-13)

`drivetrain_model_validation.py`s breiterer WOT-Check (alle Gaenge, alle Logs -
bisher nur der spezialisierte Gang-6/Vmax-Zwilling `top_speed_validation.py`
hatte die Korrektur) nutzt jetzt optional dieselbe `segment_grade()`+Wind-
Korrektur. Neue `_grade_and_tailwind()`-Hilfsfunktion mit Lazy-Imports (um
einen Zirkelimport zu vermeiden - `top_speed_validation.py` und
`coastdown_analysis.py` importieren beide bereits VON diesem Modul).
`a_model_ms2` (flach) bleibt fuer Ruecktkompatibilitaet unveraendert, neue
Felder `a_model_corrected_ms2`/`grade_pct`/`tailwind_ms`.

**Ergebnis ueber alle 166 Segmente/alle Logs: Korrektur bewegt das
Gesamtbild kaum** (Median-Verhaeltnis weiterhin 1,00, Std weiterhin 0,14;
Gang-Mediane verschieben sich um hoechstens 0,02: Gang 2 bleibt 0,89, Gang 6
geht 1,12->1,09). **Das ist ein aussagekraeftiges Negativergebnis:** bestaetigt,
dass das bekannte Gang-abhaengige Muster eine echte Modelleigenschaft ist
(CdA/eta/Drehmomentkurve nicht perfekt gang-unabhaengig), nicht ein Artefakt
ignorierter Steigung/Wind - anders als beim einen kontrollierten
bidirektionalen Ereignis (ein langer Anstieg + konstanter Seitenwind, wo die
Korrektur stark half) verteilen sich Steigung/Wind im grossen, ueberwiegend
kurzen/opportunistischen Datensatz ueber viele verschiedene Orte/Zeiten und
heben sich im Aggregat weitgehend auf. Zeigt gut, warum der kontrollierte
bidirektionale Test als eigene Untersuchung lohnend war - er isoliert einen
Effekt, der in der Aggregatstatistik unsichtbar bleibt.

## TPMS (Reifendruck/-temperatur) per aktivem UDS-Request erschlossen (2026-09-13)

Reifendruck/-temperatur werden nicht periodisch gebroadcastet (mehrfach erfolglos gesucht,
siehe oben) - anders als der Rest dieses Projekts (reines passives Mitlesen) braucht das
einen **aktiven** Diagnose-Request. Nutzer hat die PIDs bereits eigenstaendig per Handy-OBD-
Adapter live getestet und funktionierende Werte gefunden, ein ND-spezifisches Forum
(mx5-nd-forum.de) bestaetigte dieselben PIDs unabhaengig:

- Header `0x720` (Kombiinstrument), Mode `0x22` (ReadDataByIdentifier)
- Druck-PIDs `0x2A05`-`0x2A08` (Tire1-4), Formel `(raw*1373/1000)/100` → bar
- Temperatur-PIDs `0x2A0A`-`0x2A0D` (Tire1-4), Formel `raw-50` → °C (nur vom Nutzer per OBD
  getestet, noch nie als eigener CAN-Frame beobachtet - bleibt `_maybe`)

**Offene Frage aus dem Forenbericht widerlegt:** das Forum behauptet, Header 0x720 sei
"nur ans MS-CAN angebunden" - unsere Verkabelung haengt aber nur an HS-CAN (`can0`, Pins
6/14). Direkt am **Y-Splitter-Log** (`candump-2026-09-12_211833.log`, OBD+CAN gleichzeitig)
geprueft: im exakt selben Zeitfenster, in dem OBD-Fusion die vier `WU1-4_P_TPM_IC`-Werte
loggt (166.1/179.9/175.7/192.2 kPa), erscheinen im candump-Log Request/Antwort-Paare
`720#03222A05...`/`728#04622A0583...` usw. - **byte-genau** deckungsgleich mit den erwarteten
Formeln (z.B. raw=0x83=131 -> 1.79863 bar, exakt der OBD-Wert). Das beantwortet gleich zwei
offene Punkte: **HS-CAN reicht aus** (kein zweiter MS-CAN-Tap noetig) und die **Antwort-ID ist
`0x728`** (Request+8, vorher nur vermutet).

**Rad-Zuordnung teilweise geklaert:** Nutzer berichtete fuer denselben Zeitpunkt reale
Reifendruecke "hinten rechts=1,9 bar, hinten links=1,7 bar" (gerundet). Abgleich mit den
dekodierten Werten: **Tire3 (DID 0x2A07) = 1.661 bar = Hinten Links**, **Tire4 (DID 0x2A08)
= 1.922 bar = Hinten Rechts**. Tire1 (1.799 bar) und Tire2 (1.757 bar) sind damit die
Vorderachse, aber die Reihenfolge (welches vorne-links vs. vorne-rechts ist) folgt nur der
Vermutung "Nummerierung 1-2-3-4 = VL-VR-HL-HR" - noch NICHT durch einen gezielten Test
(z.B. Luft an einem einzelnen Vorderrad ablassen) bestaetigt.

**Gebaut:**
- `scripts/tpms_poller.py` - sendet die 8 UDS-Requests aktiv auf `can0`, ISO-TP-Single-Frame
  (kein `isotp`-Paket noetig, Request/Antwort passen beide in einen CAN-Frame). Eigener
  Selbsttest `scripts/test_tpms_poller.py` fuer Framing/Decoding ohne echten Bus.
- `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc`: neue Botschaft `BO_ 1832` (0x728),
  gemultiplext nach DID (analog zum bestehenden `HS_IC_CentralConfig`-Muster bei 0x40A) -
  gegen das komplette Y-Splitter-Log verifiziert (`can_log_parser.py` dekodiert alle Frames
  fehlerfrei, Werte exakt wie oben).
- `session_logger.py` startet `tpms_poller.py` jetzt automatisch als zweiten Kindprozess
  bei jeder Fahrt (gleicher KeyState-Trigger wie candump) - die Antwort-Frames landen wie
  jeder andere Frame im ohnehin laufenden candump-Log, kein separates TPMS-Log noetig.
  Alle drei Dateien per `scp` auf den Pi deployt, noch nicht live am Fahrzeug getestet
  (Pi/Adapter beim Schreiben dieses Eintrags nicht am Auto).
- **Poll-Intervall bewusst auf 120s begrenzt** (`TPMS_POLL_INTERVAL_S` in `session_logger.py`,
  `--interval`-Default in `tpms_poller.py`) - Reifendruck aendert sich langsam, Nutzerwunsch
  war, Bus/OBD-Schnittstelle so wenig wie moeglich mit eigenen Requests zu belasten.

**Naechster Schritt:** bei der naechsten Fahrt pruefen, ob `tpms_poller.py` automatisch
mitlaeuft und die TPMS-Werte im neuen Log auftauchen; danach Vorderachsen-Zuordnung (Tire1
vs. Tire2 = vorne-links/-rechts) per gezieltem Luftablass-Test klaeren, und Temperatur-PIDs
einmal live gegen einen echten CAN-Capture bestaetigen (bisher nur die Druck-PIDs).

**Kollisionsfrage geklaert (2026-09-13): eigener Sender vs. Handy-OBD-Adapter am Y-Kabel.**
Nutzer will das Y-Splitter-Setup (Handy + Pi gleichzeitig am OBD-Port) dauerhaft beibehalten
und fragte, ob unser aktiver TPMS-Request mit dem Handy kollidieren kann. Kompletten
OBD-Bereich des Y-Splitter-Logs dafuer ausgewertet (nicht nur das TPMS-Fenster):
- Alle 80 Requests auf `0x720` in der ganzen 20-Minuten-Fahrt liegen in einem einzigen
  ~22s-Fenster (max. Luecke 1,25s dazwischen) - davor/danach null Traffic. Bestaetigt: TPMS
  ist ein einmaliger, vom Nutzer manuell ausgeloester Dashboard-Aufruf der App, kein
  Bestandteil der normalen Polling-Liste.
- Das Handy selbst sendet waehrend der GESAMTEN Fahrt kontinuierlich Mode-22-Requests:
  `0x7E0`/`0x7E8` (Standardkette: ETC_ACT, AFR_MZ, ActualEnginePercentTorque, MassAirFlowRate,
  TimingAdvance, CommandEquivalenceRatio, Speed, Kupplung, Bremsdruck, ...) mit **14.737
  Requests ueber 1199s (~12,3/s)**, plus `0x730`/`0x738` (2 alternierende PIDs) mit **4.881
  Requests (~4,1/s)** - macht ~16-17 Requests/Sekunde, die ganze Zeit, nur vom Handy.
- Unser geplanter Poller (4 Requests alle 120s ≈ 0,03/s) auf einem Header, den das Handy im
  Normalfall gar nicht anfasst, ist dagegen vernachlaessigbar. Einzige verbleibende (sehr
  kleine) Kollisionsgefahr: Nutzer oeffnet manuell das TPMS-Dashboard, waehrend der Poller
  zufaellig zeitgleich auf `0x720` sendet - CAN-Arbitrierung ist bei UNTERSCHIEDLICHEN IDs
  non-destruktiv/selbstheilend, nur bei IDENTISCHER ID + gleichzeitigem Sendebeginn mit
  unterschiedlichen Daten koennte es zu einem einzelnen Bitfehler kommen (beide Seiten
  wiederholen automatisch). Setup bleibt wie gehabt (Y-Splitter dauerhaft dran), keine
  Aenderung noetig - Nutzer loest TPMS-Dashboard weiterhin manuell aus, nicht automatisiert.

## TPMS-Anzeige im Touchdisplay-GUI ergaenzt (2026-09-13)

`scripts/status_gui.py` bekam eine neue `TpmsCornersPanel`-Klasse: Reifendruck (bar, gross)
+ Temperatur (°C) in den vier Bildschirmecken, an der Radposition ausgerichtet (oben=vorne,
unten=hinten) - nutzt `place()` statt `pack()`, damit die Ecken unabhaengig vom mittigen
Status-Layout auf dem ganzen Fenster sitzen. "Vorne Links"/"Vorne Rechts" tragen ein "*" im
Label als staendige Erinnerung, dass diese Zuordnung nur eine Vermutung ist (siehe TPMS-
Abschnitt oben) - "Hinten Links"/"Hinten Rechts" sind dagegen bestaetigt und ohne Markierung.
Werte gelten 200s als aktuell (`TPMS_STALE_S`, grosszuegiger als die sonst ueblichen 2s
`LIVE_STALE_S`), passend zum 120s-Poll-Intervall - kein staendiges Ausgrauen zwischen den
Abfragen. Erscheint/verschwindet zusammen mit den anderen Live-Panels, nur waehrend
"LOGGING LAEUFT".

**Verifiziert per Simulation (gleiche Methode wie schon beim urspruenglichen GUI-Bau):**
`vcan0` auf dem Pi aufgesetzt, synthetische `728#...`-Antwort-Frames fuer alle 8 Signale
(4x Druck, 4x Temperatur) per `cansend` injiziert, `MX5_SIMULATE_STATE=LOGGING
MX5_CAN_CHANNEL=vcan0` gestartet, echten Screenshot vom Display gezogen (`grim`) - zeigt
exakt die erwarteten Werte in allen vier Ecken (z.B. raw=0x83 -> 1.80 bar bei "Vorne Links").
Danach `vcan0` geloescht und der normale Prozess (echtes `can0`, kein Simulations-Flag)
wiederhergestellt. Noch nicht mit echten TPMS-Antworten vom Fahrzeug getestet (dafuer muss
zuerst der Poller selbst einmal live laufen, siehe "Naechster Schritt" oben).

## TPMS erstmals live ausgewertet & zweiter No-RTC-Uhr-Bug gefunden (2026-09-14)

Nutzerfrage "können wir uns die Reifendruck-Daten anschauen?" stieß die erste echte Auswertung
an - `tpms_poller.py`/`session_logger.py` liefen zwar schon länger automatisch mit, wurden aber
nie ausgewertet. 0x720/0x728-Frames sind zuverlässig in den Logs (~192-200 pro Fahrt, exakt
Fahrtdauer/120s · 8 PIDs).

**Neues Skript `scripts/tpms_log_decode.py`** (parst 0x728-Antworten direkt aus einem
candump-Log, wiederverwendet `tpms_poller.py`s PID-Formeln/`decode_response()` als einzige
Quelle der Wahrheit). Dabei aufgefallen: die DBC (`BO_1832`) dekodiert die TPMS-Signale schon
korrekt in die `*_decoded.csv`, aber `build_datalake.py`s `CAN_SIGNAL_MAP` hatte sie nie
aufgenommen - landeten also nirgends im Datalake. Nachgetragen (`TirePressure_CAN_Tire1-4` bar,
`TireTemp_CAN_Tire1-4` °C), Datalake neu gebaut.

**Ergebnis (2 Fahrten):** physikalisch sauberes Bild - Druck steigt mit Temperatur (ideales
Gasgesetz, 22-40°C), erste 2-3 Samples pro Fahrt zeigen oft noch "alte" warme Werte vom
Sensor, bevor er nach etwas Raddrehung frische, oft kältere Werte sendet (erwartetes
Sensorverhalten). **Tire4 (hinten rechts) liegt in beiden Fahrten durchgängig ~0,15-0,2 bar
über den anderen drei Reifen** - konsistent, kein Ausreißer, dem Nutzer noch nicht bestätigt.

**Zweiter No-RTC-Uhr-Bug gefunden, diesmal ohne erkennbaren Zeitsprung im Log.** Zwei CAN-only-
Logs (ursprünglich `candump-2026-09-13_135400`/`144611` datiert) hatten laut Nutzer-Hinweis
vermutlich das falsche Datum. Bestätigt per Dauer- UND VehicleSpeed-Kreuzkorrelation
(r=1,0000 bzw. r=0,9997) gegen die zwei OBD-Logs vom Nachmittag des 14.09.: beide CAN-Logs
waren ~2:43-2:45h zu früh datiert (fast identischer Versatz in beiden Fällen - ein einziger,
konsistenter Uhrenfehler für die ganze Pi-Session). Grund: der Pi hat keine RTC und bekam
während dieser Session nie NTP (Powerbank im Auto, kein WLAN unterwegs) - die Uhr bleibt dann
für die GANZE Session falsch, OHNE den sonst erkennbaren Zeitsprung mitten im Log zu zeigen
(der nur bei einer NTP-Korrektur MITTEN im Log entsteht). Bestätigt per `uptime -p` auf dem Pi
(`journalctl --list-boots` hatte fälschlich einen durchgehenden Boot seit dem 11.09. behauptet,
echte monotone Uptime war nur 65 Minuten).

**Korrektur durchgeführt:** Dateien umbenannt (lokal UND auf dem Pi) auf die wahren Zeitstempel
(`candump-2026-09-14_163711.log`/`candump-2026-09-14_173057.log`), `data/can_gps_pairs.json`
nachgezogen, Datalake + Kurven-/TPMS-Auswertung neu gelaufen - alle Werte identisch zu vorher,
nur unter korrektem Namen. Rohdateien selbst wurden nicht inhaltlich verändert, nur umbenannt.
Damit ist auch klar: `tpms_poller.py` lief zum ersten Mal am 14.09. morgens (`081105`), dann
nochmal nachmittags (`163711`/`173057`) - nicht schon am 13.09. wie zunächst angenommen.

**Lehre:** jeder CAN-only-Log ohne GPS-/OBD-Zeitanker ist grundsätzlich mit Vorsicht zu
behandeln, egal ob ein Zeitsprung sichtbar ist oder nicht - fehlendes NTP während der ganzen
Session zeigt sich NICHT als Sprung. Details in der `mx5_can_bus_logging`-Memory.

## Pi-Touchdisplay-Gauge-Lag gefunden und gefixt (2026-09-14)

Nutzer meldete sichtbare Verzögerung (>2s) bei den Gas/Bremse/Kupplung/Lenkwinkel/Speed-
Balkenanzeigen auf dem Pi-Touchdisplay. Per SSH auf `car` diagnostiziert: Hardware unauffällig
(kein Throttling, 50°C, Load niedrig), deployte Version identisch zum Repo. Zwei echte
Ursachen im Code:
1. `get_state()` forkte JEDE Sekunde zwei `pgrep -f ...`-Subprozesse direkt im Tk-`.after()`-
   Callback - blockierte dabei die komplette Mainloop inkl. aller 300ms-Gauge-Refreshes für die
   fork()+exec()-Dauer, verschärft durch I/O-Last von candump/session_logger/tpms_poller
   während einer Fahrt.
2. `LiveCanValues._run()` öffnete den SocketCAN-Bus ohne Filter - jeder Frame (nicht nur die
   ~17 angezeigten IDs) wurde per cantools in Python dekodiert, unnötige CPU-Last im
   Hintergrundthread (konkurriert um die GIL mit der Mainloop).

Der Zufallstreffer: `LIVE_STALE_S=2.0` (Schwelle für "ausgegraut") erklärt, warum der Nutzer
die Verzögerung genau bei ">2s" verortete - ein Mainloop-Stall zeigt sich nicht als sanfter
Nachlauf, sondern als eingefrorener Wert bis zum Ausgrauen, dann Sprung auf aktuell.

**Fix (committed, deployed):** `process_running()` liest jetzt `/proc/*/cmdline` direkt (kein
Subprozess-Fork mehr). `can.interface.Bus(...)` bekommt jetzt `can_filters` mit
`NEEDED_CAN_IDS` (Kernel-seitiger `SO_CAN_RAW_FILTER`, aus LIVE_SIGNALS/PEDAL_GAUGES/
BRAKE_PCT_CAN_ID/TPMS_CAN_ID zusammengesetzt). Deployt und auf dem Pi neu gestartet, läuft
fehlerfrei - aber die eigentliche Verbesserung ist noch NICHT bei einer echten Fahrt
verifiziert.

## CAN-Byte-Search-Projekt: OBD direkt aus dem CAN-Log, neues Sweep-Tool, 3 neue Signale, SteeringAngle_related-Rätsel gelöst (2026-09-14)

Ausgangsfrage: wie kommen wir systematisch an weitere Signale in den 107 komplett leeren und
39 teilweise dekodierten DBC-Botschaften? Die letzte systematische Suche war vom 11.09. und
nie als wiederverwendbares Werkzeug verstetigt. Vollständiger Plan und alle Zwischenschritte
in der `mx5_can_bus_logging`-Memory; hier nur die Kurzfassung der Ergebnisse.

**Schlüsseleinsicht (Nutzer-Vorschlag):** das Handy-OBD-Fusion sendet seine Mode-1/Mode-22-
Anfragen über denselben physischen Bus, den auch der CANable-Adapter mitschneidet - immer
wenn das Y-Splitter-Kabel benutzt wird, stehen die `0x7E0`/`0x7E8`-Frames also direkt IM
CAN-Log. Geprüft: das betrifft inzwischen 4 von 14 nicht-leeren Logs (nicht nur die eine
bekannte Kalibrierfahrt) - das Y-Kabel ist offenbar seit dem 14.09. Standard bei jeder Fahrt.
Das ersetzt die bisherige Zeitsynchronisation zweier unabhängig getakteter Dateien (CAN-Log +
`.dlg`, per geschätztem Kreuzkorrelations-Lag) durch framegenaue Ground-Truth auf derselben
Pi-Uhr.

**Gebaute Werkzeuge (alle in `scripts/`, committed):**
- `obd_from_can.py` - dekodiert UDS-Request/Response-Paare direkt aus jedem CAN-Log.
- `map_obd_dids.py` - ordnet die gefundenen DIDs benannten OBD-Kanälen zu (per Lag-gesuchter
  Regression gegen die `.dlg`, einmaliger Bootstrap-Schritt - danach `.dlg`-unabhängig). 6
  DIDs über 4 Logs identisch bestätigt: `AFR_MZ`, `BFP_PRE_MZ`, `ETC_ACT`, `CPP_PER_MZ`, `FLI`
  (alle mit sauberer Fixed-Point-Formel, R²=0,99+), plus `TM_GEST` (vermutlich eine Bitmask).
- `can_byte_search.py` - das eigentliche wiederverwendbare Sweep-Tool: DBC-Coverage-Diff,
  Pearson+Spearman roh UND detrended (ein Kandidat zählt nur, wenn BEIDES die Schwelle r≥0,6
  übersteigt - Schutz gegen die bekannten Trend-Artefakte), abgeleitete Ereignis-Proxys
  (ABS-/DSC-Verdacht aus Radgeschwindigkeits-Divergenz bzw. Querbeschleunigung), Selbsttest.
- `can_retest_maybe_signals.py` - testet den bestehenden `_maybe`/`_related`-Rückstand gegen
  die neue OBD-Ground-Truth.
- `can_steering_angle_0x86.py` - nichtlineare Umrechnung für `SteeringAngle_related` (siehe
  unten).

**Sweep über alle 5 datenreichen Logs, konsolidiert:** mehrere Kandidaten 4-5/5 Logs
cross-log-bestätigt (`0x078`→Gierrate, `0x200`→Last-Proxy, `0x0FD`/`0x20A`→AFR-Proxy,
`0x086`→Lenkwinkel, `0x42B`→Drehzahl-verwandt). Drei davon nach Prüfung VERWORFEN und in der
DBC als "geprüft, nicht bestätigt" dokumentiert (0x0FD/0x20A: Rohwert zu grobkörnig bzw.
Vorzeichen-Artefakte; ein Radgeschwindigkeits-Cluster erwies sich bei Gegenprüfung an zwei
weiteren Logs als reines Kurzlog-Trendartefakt, r fiel von 0,97 auf -0,06).

**Drei neue Signale in die DBC übernommen:**
- `YawRate_related` (0x78 Byte2-3) - eigenständiges ABS-Modul-Gierratensignal, `≈0,0011·raw`
  deg/s, R²=0,91-0,96.
- `SteeringAngle_related_3` (0x86 Byte4-5) - zweites, unabhängiges Lenkwinkelsignal in
  derselben Botschaft, r=0,88 mit dem echten Winkel.
- `EngineRPM_related_3_maybe` (0x42B, vorher komplett leer) - drehzahlverwandt, aber nur
  R²=0,44, kein reines Duplikat des bekannten "Drehzahl×2"-Signals auf 0x130.

**Echter Formel-Fix:** `YawRate_Corr` (0x79) hatte eine nie überprüfte Formel direkt aus der
ursprünglichen Community-DBC - falsch skaliert. Per Regression gegen `YawRate_Raw` neu
kalibriert (`(0,133,-68,1)`, R²=0,89-0,92, cross-log r=0,94-1,00 über alle 4 Logs) - anders
als seine bekanntermaßen kaputten Geschwister `Longi_Acc_Corr`/`Lateral_Acc_Corr_maybe` war
dieses Signal nur falsch kalibriert, nicht grundsätzlich fehlerhaft.

**Zwei Cross-Validation-Lücken geschlossen:** `EngineLoad_or_Torque_pct_maybe` (0x167) und
`EngineLoad_related_maybe` (0x200) waren beide nur an einem einzigen Log kalibriert (explizit
als offener Punkt vermerkt) - jetzt an 3-4 von 4 Logs gegen das Gaspedal bestätigt.

**Größter Einzelfund: `SteeringAngle_related`-Rätsel gelöst.** Die seit Wochen offene Frage
"warum bleibt dieses Signal schwach korreliert (r≈0,56) trotz bestätigt korrekter
Bit-Position" ist ein Messmethoden-Artefakt, kein reales schwaches Signal. Mit Spearman statt
Pearson gegen den echten Lenkwinkel: r=0,987. Gebinnte Analyse zeigt eine klar monotone, aber
stark nichtlineare Kurve (sehr flach/grobauflösend um 0°, deutlich steiler außen) - derselbe
Effekt wie beim `ETC_ACT`-Sättigungsfund vom 12.09. (Pearson unterschätzt sättigende
Zusammenhänge systematisch), hier aber nie zurückangewendet. Bit-Position war die ganze Zeit
richtig, nur die Bewertungsmethode falsch.

Darauf aufbauend eine echte nichtlineare Umrechnung gebaut (Isotonic-Regression-Lookup-
Tabelle). Erster Versuch (nur der Lenkrad-Schwenk-Log als Training) scheiterte krachend
(Out-of-Sample-R²=-0,39) - der Schwenk-Log deckt zwar den vollen Winkelbereich ab, aber
extrem ungleichmäßig (lange Verweildauer an den Anschlägen, kaum Samples im
Übergangsbereich). Fix: Schwenk-Log (für die Extreme) plus zwei normale Fahrten (für dichte
Alltagsabdeckung) kombiniert trainiert. Out-of-Sample-Validierung auf einem komplett
unbeteiligten Log: **R²=0,90, RMSE=10,5°.**

**Datalake neu gebaut** mit der erweiterten/korrigierten DBC - alle 11 im Datalake genutzten
CAN-Logs neu decodiert, `data/datalake.duckdb` neu erstellt. `CAN_SIGNAL_MAP` (die kuratierte
Liste, die tatsächlich zu Datalake-Spalten wird) bewusst NICHT um die neuen/reparierten
Signale erweitert - folgt der bestehenden Konvention, dass ein Signal in der DBC dekodierbar
zu sein nicht automatisch heißt, dass es einen eigenen Datalake-Kanal verdient (z.B. wurde das
bestätigte "Drehzahl×2"-Duplikat auf 0x130 auch nie aufgenommen).

**Plan-Status:** alle Kernphasen (OBD-aus-CAN-Decoder, DID-Zuordnung, Sweep-Tool, Rückstands-
Check, Validierung/Einpflegen) abgeschlossen. Eine externe Mode-22-Formeltabelle wurde bewusst
übersprungen (Aufwand/Nutzen für die 5 seltenen DIDs nicht gerechtfertigt). Offen bleibt nur
eine gezielte Testfahrt für den ABS/DSC-Eingriffsindikator und die Reverse-Gang-Bestätigung -
das braucht echte neue Daten, keine weitere Log-Analyse.

Alle Zwischenergebnisse, Formeln und verworfenen Kandidaten sind zusätzlich direkt als
`CM_`-Kommentare in `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc` dokumentiert. Commit
`f6b4ea2`.

## OBD-Fusion-App: wie viele Datenpunkte finden wir im CAN wieder? (2026-09-14)

Nutzerfrage: die App zeigt aktuell ~32 PIDs an – wie viele davon finden wir im CAN wieder?
Tatsächlich zeigt die App (konsistent in allen drei 09-14-Logs) **20 durchgehend
aktualisierte Fahrzeug-Kanäle**, nicht 32. Aufschlüsselung nach tatsächlichem Ursprung:

- **6 echte, häufig abgefragte Mode-22-DIDs**: AFR_MZ, BFP_PRE_MZ, ETC_ACT, CPP_PER_MZ,
  TM_GEST, FLI (siehe oben, "Bekannte offene Punkte" für den AFR_MZ/ETC_ACT/TM_GEST-Status).
- **2 echte, aber seltene DIDs** (~alle 10-30s): ActualEnginePercentTorque (0x032B, deckt
  sich mit `EngineLoad_or_Torque_pct_maybe`@0x167), ~~VehicleOdometerReading (0x1310)~~ - **2026-09-15
  WIDERLEGT, siehe unten: 0x1310 ist die OELTEMPERATUR.**
- **2 Kanäle, die GAR KEINE OBD-Anfrage sind** – die App liest hier nachweislich selbst
  nativ CAN mit, exakt wie wir: `VehicleSpeed` korreliert mit unserem `0x202.VehicleSpeed`
  bei r=0,9998, `STEER_ANGL_EPS` mit unserem `0x82.Steering_Wheel_Absolute_Angle` bei
  r=0,98. Bestätigt (auf Nutzer-Vermutung hin geprüft): OBD-Fusion hat für diese beiden
  eigenes, unabhängiges Reverse-Engineering des Mazda-CAN.
- **~9-10 clientseitig berechnete Werte, keine eigene Anfrage**: FuelRate,
  InstantFuelEconomy, TotalFuelEconomy, CO2Flow, InstantCO2Rate, TotalCO2,
  MassAirFlowRate, CommandEquivalenceRatio, TimingAdvance, vermutlich auch STEER_SPD_EPS
  (Ableitung von STEER_ANGL_EPS). Gegen **alle 147 uns bekannten nativen CAN-Signale**
  korreliert (nicht nur die OBD-Anker) – bester Treffer war nur 0,87-0,88 mit dem Gaspedal
  (physikalische Kausalität: Verbrauch hängt vom Gasgeben ab, kein gemeinsames Signal) bzw.
  0,97-0,99 mit dem Kilometerstand für die "Total"-Werte (Scheinkorrelation zweier über eine
  Fahrt hinweg monoton steigender Größen). Keiner kommt in die Nähe der r>0,95, die die
  echten Direktlesungen zeigen – erklärt nebenbei endgültig, warum frühere gezielte Suchen
  nach `CommandEquivalenceRatio`/`TimingAdvance` nie einen Treffer fanden: die existieren
  gar nicht unabhängig auf dem Bus.

**Nutzer-Einschätzung: "Problem noch nicht gelöst, weiter untersuchen"** – zu Recht.
**2026-09-15 aufgelöst, und zwar gegen die obige Analyse:** die App liest nichts nativ vom
CAN und berechnet auch nichts clientseitig. Alle diese Kanäle sind echte OBD-Anfragen – wir
konnten sie nur nicht sehen, weil `obd_from_can.py` (a) nur den Header `0x7E0/0x7E8`
dekodierte und den EPS-Verkehr auf `0x730/0x738` (10.820 Frames pro Log!) ignorierte und
(b) ISO-TP-Multiframe-Antworten verwarf, in denen die App fünf Mode-1-PIDs gebündelt
abfragt. Beides ist behoben; siehe Abschnitt "Deep-Search-Projekt" unten. Damit sind
VehicleSpeed, STEER_ANGL_EPS, STEER_SPD_EPS, MassAirFlowRate, CommandEquivalenceRatio
(Lambda), TimingAdvance und ActualEnginePercentTorque als echte Messwerte verfügbar.

## Externe Quelle github.com/gitgc/mx5-miata-nd2-obd-can (2026-09-15)

Community-Dokumentation für den ND2 MX-5 (2020-2021, RaceChrono-Konfiguration statt DBC) –
dokumentiert Rohbyte-Formeln statt einer DBC-Datei. Andere Baujahre als unser ND, aber
identische Botschaftsstruktur (PID-Zahlen sind einfach die Dezimaldarstellung unserer
bekannten CAN-IDs, z.B. PID 514 = 0x202). Alle Formeln gegen unsere eigenen Logs (nicht
blind übernommen) geprüft:

- **AmbientTemp (0x420, Byte6-7) – GELÖST, DBC korrigiert.** Bisherige DBC-Formel war
  unsigned `(0,25,-3200)` und lieferte durchgehend unplausible ~103-126°C. Externe Quelle
  zeigt: Rohwert muss SIGNED interpretiert werden. Neu kalibriert: `(0,0025, +32)` signed –
  über 3 Logs konsistent plausibel (3,8-25,9°C, meist konstant ~25,8°C). Gleicher Bug-Typ
  wie der frühere BrakePressure-Fix (unsigned statt signed plus falsche Konstanten).
- **Kupplungs-Flag (0x050 Byte3) – hochgestuft von Vermutung zu bestätigt.** Bereits am
  2026-09-11 gefunden (Byte3 korreliert binär mit Clutch_Pedal_Position_raw), damals aber
  der Verdacht "ist wahrscheinlich nur das schon bekannte StarterInterLockSW-Bit, kein
  Zusatzsignal". Externe Quelle dokumentiert Byte3 als GANZES als eigenständiges binäres
  Kupplungspedal-Flag (Rohwert 1=frei, 2=getreten) – über alle 3 verfügbaren Logs bestätigt
  (r=0,86-0,90 gegen die Analogposition, Werteverteilung durchgehend nur {1,2}). Kein
  eigenes `SG_` ergänzt (überlappt mit StarterInterLockSW@Bit25, cantools würde die
  Botschaft sonst nicht mehr dekodieren) – Fund als `CM_`-Kommentar dokumentiert.
- **Fuel Level (0x43F "Fuel_Related") – vielversprechend, NICHT übernommen.** Als volle
  16-Bit-Lesung (statt der bisherigen ungenutzten 10-Bit-Rohdefinition aus dem
  Original-Community-DBC) korreliert der Rohwert mit der OBD-Referenz FLI in allen 3
  Logs mit |r|=0,86-0,95 – aber das **Vorzeichen kippt zwischen den Logs** (+0,95 im
  ersten, -0,86/-0,88 in den anderen zwei). Klassisches Warnsignal für eine über kurze
  Fahrten (Tankstand ändert sich pro Fahrt kaum) instabile Korrelation, nicht zwingend
  ein falsches Signal. Byte-Lage vermutlich richtig, Kalibrierung aber noch offen –
  braucht Logs mit echter Tankstandsänderung (z.B. vor/nach dem Tanken).
- **Lenkwinkel (0x86) – externe lineare Formel getestet und verworfen, bestätigt unser
  eigenes Modell.** Gegen unsere Referenz (Steering_Wheel_Absolute_Angle@0x82): Spearman
  r=-0,99 (starke monotone Übereinstimmung, nur Vorzeichen gedreht), aber linearer Fit nur
  R²=0,25. Bestätigt (statt widerlegt) unseren eigenen Befund, dass dieses Signal stark
  nichtlinear ist – die externe lineare Formel taugt für unser Fahrzeug nicht, unser
  Isotonic-Regression-Modell (`scripts/can_steering_angle_0x86.py`) bleibt die richtige
  Lösung.
- **Wheel Speed (0x215) – unabhängige Bestätigung, nichts Neues.** Externe Formel nutzt
  Offset -10000 in Rohwert-Einheiten, was exakt unserem eigenen bestätigten Offset -100
  (in km/h-Einheiten, gleiche Struktur) entspricht – schöne Kreuzvalidierung unseres
  bereits bestätigten Fundes.
- **Gear (0x165 Byte6-7) – geprüft, nicht übernommen.** Nur r=-0,48 gegen EngineRPM, sehr
  hohe Kardinalität (2569 unterschiedliche Werte) – sieht nicht nach diskreten
  Gang-Stufen aus, eher eine andere, nicht identifizierte Größe. Externe Quelle nutzt es
  selbst nur indirekt (RPM-artiger Wert, manuell in Gang-Stufen gebucketed) – kein klarer
  Gewinn für uns, nicht weiterverfolgt.
- Nicht getestet (niedrige Priorität): Brems-Pedal-% als 12-Bit-Feld bei Bit 28 in 0x78
  (andere Größe als unsere BrakePressure, überschneidet sich vermutlich bitweise), TPMS-
  Druckformel `(raw·1,373)+20 kPa` (wir haben schon eine funktionierende TPMS-Kalibrierung).

## Deep-Search-Projekt: opendbc, referenzfreie Segmentierung, verworfener UDS-Verkehr (2026-09-15)

Systematische Online-Recherche mit dem Ziel, moeglichst viele weitere Daten aus den
vorhandenen Logs zu dekodieren. Vollstaendiger Plan, alle sechs Tracks und die
Detailergebnisse in [`mx5_can_deep_search_plan.md`](mx5_can_deep_search_plan.md); hier die
Kurzfassung. **Zwei bisher als abgeschlossen gefuehrte Befunde wurden dabei widerlegt.**

### 1. opendbc (comma.ai) ist die groesste bisher ungenutzte Fremdquelle
`mazda_2017.dbc` (CX-5/Mazda3 ab MY2017) nutzt **exakt dieselben CAN-IDs wie unser ND** -
gleiche SkyActiv-Busarchitektur, 84 von 102 IDs identisch. Bei **58 davon hat opendbc mehr
Signale als wir**, darunter bei uns komplett leere Botschaften: `0x415 TRACTION`
(Warnleuchten-Flags: ABS_MALFUNCTION, DSC_OFF, BRAKE_WARNING, TCS_DCS_MALFUNCTION),
`0x217 CURVE_CTRS`, `0x21F CRZ_EVENTS`, `0x340 SEATBELT`, `0x436 HVAC`, `0x242-0x246`
(Frontkamera/Spurdaten). Radar (`0x361-0x366`) hat unser Fahrzeug nicht.

Neues Werkzeug `scripts/can_opendbc_crosscheck.py` dekodiert jedes Fremdsignal aus unseren
eigenen Logs und bewertet es (Variabilitaet, Zaehler-/Checksummenverdacht, Bitueberlappung
mit unserer DBC, Korrelation gegen die validierten Anker) - nichts wird blind uebernommen.
Fremd-DBC liegt als `data/can/external/opendbc_mazda_2017.dbc` (nur Syntax gepatcht).

Nebenbei geprueft und erschoepft: `berumiya`-Upstream hat seit unserem Stand nichts Neues
(letzter Commit 2026-07-22); Racelogics VBOX-Datenblatt fuer den ND listet 9 Kanaele, alle
bereits bei uns.

### 2. WIDERLEGT: `SteeringAngle_related`@0x86 ist linear, nicht nichtlinear
Der Befund vom 2026-09-14 ("stark nichtlinear, Isotonic-Regression noetig, R²=0,90,
RMSE=10,5°") und die darauf gestuetzte Verwerfung der externen linearen Formel am
2026-09-15 waren **beide falsch, aus demselben Grund**.

Die Bitlage war immer richtig. Der Fehler: das oberste Bit ist **kein Teil des Zahlenwerts,
sondern ein Gueltigkeits-/Init-Flag des EPAS**. Es ist in 0,0-0,5% der Frames gesetzt -
ausschliesslich in einem Block am Logstart bei Stillstand, Rohwert konstant 16000 (= exakt
0°) plus 32768. Diese wenigen Frames springen um 32768 und druecken den Pearson ueber das
ganze Log von 1,00 auf 0,50. Spearman ist gegen solche Ausreisser robust - daher die
Fehldiagnose "monoton, aber nichtlinear".

Nach Abtrennen des Flags, ueber 6 Logs: **R² = 0,9997-0,99995, RMSE 0,65-0,94°** (altes
Isotonic-Modell: R²=0,90, RMSE=10,5° - Faktor 11 schlechter). DBC korrigiert:
`SteeringAngle_EPAS : 6|15@0+ (0.1,-1600) "deg"` plus `SteeringAngle_EPAS_Invalid : 7|1@0+`.
**`scripts/can_steering_angle_0x86.py` (Isotonic-Lookup) ist damit obsolet.**

Lehre: `can_re_toolkit.detect_extreme_outliers` haette das gefunden, wurde auf dieses Signal
aber nie angewendet, weil es als "erklaert" galt.

### 3. WIDERLEGT: OBD-Fusion liest nichts nativ vom CAN - wir haben nur nicht hingesehen
Der Befund vom 2026-09-14 ("2 Kanaele sind gar keine OBD-Anfrage, die App liest nativ CAN
mit; ~9-10 Kanaele clientseitig berechnet") war falsch. Unser `obd_from_can.py` hatte zwei
blinde Flecken:

- **Nur `0x7E0/0x7E8` wurde dekodiert.** Unsere Logs enthalten aber Verkehr auf drei
  weiteren Headern: `0x730/0x738` (EPS, **10.820 Frames pro Log**), `0x760/0x768` (DSC),
  `0x720/0x728` (unser eigener TPMS-Poller).
- **ISO-TP-Multiframe-Antworten wurden verworfen.** OBD-Fusion buendelt fuenf Mode-1-PIDs
  in eine Anfrage (`06 01 0D 10 44 0E 62`) - die Antwort passt nicht in einen Single Frame.

`obd_from_can.py` kann jetzt beides (`ECU_HEADERS`, `_reassemble()`, `_split_mode1_multi()`).
Damit stehen **sieben zusaetzliche echte Messkanaele** aus jedem Y-Kabel-Log zur Verfuegung:

| Quelle | Kanal | Formel | Bereich | Validierung |
|---|---|---|---|---|
| EPS DID 0x3302 | STEER_ANGL_EPS | - | - | R²=0,998 gegen 0x82, 3 Logs |
| EPS DID 0x3301 | STEER_SPD_EPS | - | 0-149 | r=0,82-0,94 gegen d(Winkel)/dt |
| Mode1 0x0D | VehicleSpeed | A | 0-218 km/h | r=1,0000 gegen CAN |
| Mode1 0x10 | MassAirFlowRate | A/100 | 0-152 g/s | plausibel |
| Mode1 0x44 | **Lambda (SOLL, commanded)** | A/32768 | 0,81-2,00 | plausibel (fett WOT / Schubabschaltung) |
| Mode1 0x0E | TimingAdvance | A/2-64 | -30..+53° | plausibel |
| Mode1 0x62 | ActualEnginePercentTorque | A-125 | 0-97 % | plausibel |
| DSC DID 0x2B0D | Bremspedalstellung | - | - | Zuordnung aus ND3-Quelle, noch nicht kalibriert |

Zu Lambda (0x44) eine **Praezisierung vom 2026-09-15**: das ist die *commanded* equivalence
ratio, also der SOLLWERT des Steuergeraets, kein Sondenmesswert. Das Fahrzeug hat zwei
Lambdasonden (vorn Breitband-Regelsonde, hinten Diagnosesonde hinter dem Kat, Nutzerangabe);
deren gemessene Werte liefern die Standard-PIDs 0x24/0x25 bzw. 0x34/0x35 - die fragt bisher
niemand ab, `uds_did_sweep.py --mode1-survey` holt sie. Das erklaert die Abweichung zu
AFR_MZ besser als die zuvor vermutete Abtastproblematik: Soll- und Ist-Lambda weichen im
Transienten und in der Regelschwingung systematisch voneinander ab. Und der
**gemessene MAF** relativiert unsere Schaetzformel `0,00019*(RPM*MAP)-8,08`: gegen den
echten Wert nur R²=0,87 (RMSE 7,4 g/s); neu gefittet `0,000163*(RPM*MAP)-3,63`, R²=0,90.

### 4. Root-Cause-Bug: beide Beschleunigungsanker fehlten in JEDEM bisherigen Sweep
`ANCHOR_SIGNALS` in `can_byte_search.py` hatte Laengs- und Querbeschleunigung vertauscht
(`Longitudinal_Acc_Raw` auf 0x75 statt 0x76, `Lateral_Acc_Raw` auf 0x76 statt 0x75).
`extract_anchors()` verwirft einen Anker **stillschweigend**, wenn der Signalname in der
Botschaft fehlt - beide fehlten dadurch in jedem Sweep, und der davon abhaengige
`PROXY_high_lat_g` wurde nie gebaut. Plausible Miterklaerung, warum der DSC-Eingriffs-
indikator nie gefunden wurde: die relevanteste Referenzgroesse war nie dabei.
Ankerzahl nach Fix plus den neuen OBD-Kanaelen: **29 statt 19**.

### 5. Neues Werkzeug: referenzfreie Feld-Segmentierung (READ)
`scripts/can_field_segmentation.py` nach Marchetti & Stabili (IEEE TIFS 2019). Schliesst die
strukturelle Luecke aller bisherigen Werkzeuge: es braucht **keine Referenzgroesse**, sondern
segmentiert Botschaften allein aus der Bit-Kipprate in Felder und klassifiziert sie
(CONST / COUNTER / CRC / PHYSICAL / FLAG). Ergaenzt um einen **Signedness-Verdachtstest** fuer
genau den Bug-Typ, der das Projekt zweimal getroffen hat (BrakePressure, AmbientTemp).

Validierung gegen unsere 147 bekannten Signale: findet Drehzahl, Geschwindigkeit, Gaspedal,
alle vier Radgeschwindigkeiten, Lenkwinkel, Gierrate und Querbeschleunigung bitgenau wieder.

Ausbeute ueber 11 Logs: 2059 Felder, davon **177 unbelegte PHYSICAL/FLAG-Felder** in
mindestens 6 Logs. Auffaelligste Kandidaten: `0x08A` (HS_DCDC, 100 Hz, fuenf analoge Felder,
in KEINER DBC - Verdacht i-ELOOP/Lichtmaschinenregelung, waere als parasitaerer
Widerstandsterm im Fahrleistungsmodell relevant), `0x45A`, `0x3D2`, `0x242/0x245/0x246`
(Kameradaten) und `0x200` (zwei 16-Bit-Felder um 32768 zentriert = klassische signierte
Sensoren).

### 6. Neues Werkzeug: Ereignis-Bit-Differenzanalyse
`scripts/can_event_bit_diff.py`. Korrelation ueber ein ganzes Log ist das falsche Werkzeug
fuer ein Flag, das pro Fahrt einmal 300 ms gesetzt wird - es geht im Rauschen unter.
Stattdessen: Setzquote jedes Bits innerhalb eines Ereignisfensters gegen ausserhalb.

Funktionsnachweis am bekannten Bremsereignis bestanden (findet `BrakePressure` und, mit
hoeherem Lift, `0x415` Bit 10 - bei uns bisher nur `BrakeRelated_weak_maybe`).

**ABS/DSC weiterhin nicht gefunden, aber jetzt aus nachweisbarem Grund:** in keinem der 11
Logs gibt es ein Ereignis, das die Schwellen erreicht (max. 154 Samples ueber 30 bar
Bremsdruck, keine nennenswerte Radgeschwindigkeits-Divergenz). Es fehlen die Rohdaten, nicht
die Methode - das Werkzeug steht fuer die gezielte Testfahrt bereit.

### 7. Neues Werkzeug: UDS-DID-Sweep (gebaut, noch nicht am Fahrzeug gelaufen)
`scripts/uds_did_sweep.py` probiert DID-Bereiche pro Steuergeraet durch und protokolliert,
was antwortet - braucht keine externe Quelle und keine Referenzgroesse, jede positive
Antwort ist der Fund. Nur Standardbibliothek (`socket.AF_CAN`), da python-can auf dem Pi im
Default-Interpreter fehlt. **Ausschliesslich lesender Dienst 0x22**; schreibende/aendernde
Dienste (0x2E, 0x31, 0x11, 0x28) sind bewusst nicht implementiert.
End-to-end gegen ein vcan-Fake-Steuergeraet auf dem Pi getestet.

Zielbereiche aus der ND3-Quelle (`drewid74/2024-nd3-mazda-obdii`, Range-Scan 2026-06-23):
`0x760/22 2B xx` (11 Treffer, Fahrwerk - **wahrscheinlichster Ort fuer den ABS/DSC-
Eingriffsindikator**), `0x760/22 20 xx` (4, Lenkung), `0x7E0/22 13 10` = **Oeltemperatur**
(`((A*256)+B)/100-40`), `0x7E0/22 F4 xx` (60 Treffer, groesster Block), `22 DA xx` (36),
`22 03 xx` (38), `22 09 xx` (8, Nockenwelle/VVT).

### 8. MS-CAN (Track 2): Recherche abgeschlossen, Empfehlung zurueckstellen
Zweiter Bus liegt bei Mazda auf **OBD-Pin 3/11 mit 125 kbit** (Pin 6/14 = HS-CAN 500 kbit).
`data/can/MX5ND_6thGenMazda_MSCAN.dbc` liegt bereits im Repo, wird aber nie geladen (wir
loggen nur `can0`): 34 Botschaften, nur 6 Signale - reines Geruest. Inhaltlich interessant
sind `MS_EATC` (Klima - **erklaert, warum die Klima-Standtests am 2026-09-12 groesstenteils
unbrauchbar waren**) und `MS_IC_BCMM` (Karosserie); viele `MS_IC_*`-IDs sind dagegen
gateway-gespiegelte HS-CAN-Botschaften (0x78, 0x79, 0x202, 0x215 mit denselben Nummern).
Ein zweiter Adapter (~30 EUR) plus Integration lohnt erst, wenn Klima-/Karosseriedaten
gebraucht werden - die 177 unbelegten HS-CAN-Felder sind der billigere Hebel.

### 9. `0x2A` ReadDataByPeriodicIdentifier: vermutlich Sackgasse
Der Dienst nimmt nur 1-Byte-periodicDataIdentifier aus dem Bereich `0xF2xx`. Unsere DIDs
(0xDA85, 0x093C, 0x2A0x, 0x33xx) liegen nicht darin. Billig mitzutesten, aber keine
Erwartung - der DID-Sweep ist der sichere Hebel.

## Nachtrag zum Deep-Search: Oeltemperatur gefunden, Lambda-PID praezisiert (2026-09-15)

Anlass war die Nutzerangabe, dass der ND2 G184 **zwei Lambdasonden** hat (vorn
Breitband-Regelsonde, hinten Diagnosesonde hinter dem Kat).

### Praezisierung: PID 0x44 ist das SOLL-Lambda, kein Messwert
`CommandEquivalenceRatio` ist per SAE J1979 die vom Steuergeraet **angeforderte**
Gemischzusammensetzung. Im Deep-Search-Abschnitt oben war das als "echter Messwert"
bezeichnet - falsch. Das aendert auch die Deutung der AFR_MZ-Abweichung: Soll- und
Ist-Lambda weichen im Transienten und in der Regelschwingung systematisch voneinander ab -
eine bessere Erklaerung als die zuvor vermutete reine Abtastproblematik.

**Die gemessenen Sondenwerte fehlen uns noch.** Sie liegen in den Standard-PIDs
0x24/0x25 (Lambda + Spannung je Sonde) bzw. 0x34/0x35 (Lambda + Strom); 0x13/0x1D sagen,
welche Sonden verbaut sind. Keiner davon wird vom Handy abgefragt, also stehen sie auch
nicht in unseren Logs. `uds_did_sweep.py --mode1-survey` holt sie: erst die
Support-Bitmasken (5 Anfragen -> vollstaendige Liste aller Standard-PIDs dieses
Fahrzeugs), dann jeden unterstuetzten PID einmal. End-to-end gegen ein vcan-Fake-
Steuergeraet getestet.

### DID 0xDA86 = zweite Sonde? UNENTSCHIEDEN
Naheliegende Hypothese: `0xDA85`/`0xDA86` sind die beiden Sonden. `0xDA86` liegt in seinen
20 Stichproben bei 125-129, also praktisch konstant bei Lambda~0,99 - genau, was eine
Sonde hinter dem Kat zeigen wuerde. **Gegenprobe im SELBEN Zeitfenster widerlegt das als
Beleg:** `0xDA85` liegt dort ebenfalls bei 126-130 (identische Streuung 0,85). Der schmale
Bereich kommt allein daher, dass die 20 Stichproben in eine ruhige Teillastphase fallen
(14-18% Gas, Regelbetrieb, beide Sonden bei Stoechiometrie). Erst `0xDA86`-Stichproben
waehrend Volllast oder Schubabschaltung koennten die Frage entscheiden.

### DID 0x1310 ist die OELTEMPERATUR, nicht der Kilometerstand
Die Zuordnung vom 2026-09-14 ("VehicleOdometerReading, deckt sich mit `C001_ODO`@0x40A")
ist falsch - ein weiterer Fall der Scheinkorrelation zweier ueber eine Fahrt monoton
steigender Groessen, genau des Artefakts, das im selben Abschnitt fuer die "Total"-Werte
schon beschrieben wurde. Belege:

- Der echte Kilometerstand (`C001_ODO`) steht in diesem Log bei **169.765-169.795 km**,
  `0x1310` bei **7053-7109**. Die Werte haben nichts miteinander zu tun.
- Mit der Formel der ND3-Quelle (`((A*256)+B)/100-40`) ergibt `0x1310` **30,5-31,1 °C**,
  waehrend das Kuehlwasser im selben Fenster bei **49-51 °C** liegt und ueber das Log von
  29 auf 92 °C steigt. Oel deutlich kaelter als Kuehlwasser und langsamer steigend - genau
  das Warmlaufverhalten, das man erwartet.
- Der Wert steigt im 22-Sekunden-Fenster gleichmaessig um ~0,03 °C/s (~1,8 °C/min).

**Oeltemperatur ist ein echter Neuzugang** und fuer das Fahrleistungsmodell relevant
(Oelviskositaet -> Reibleistung). Sie wird bisher nur vom Handy abgefragt, und zwar selten
(20 Stichproben pro Log); per `uds_did_sweep.py` bzw. einem eigenen Poller waere sie
durchgehend verfuegbar - alternativ liefert der Standard-PID 0x5C dasselbe, falls
unterstuetzt (im Mode-1-Survey mit abgedeckt).

## Nachgeholtes Log candump-2026-09-15_171047: zwei Bugs, Öltemperatur live, stärkste CAN-Kurve (2026-09-15)

Das Log fiel im automatischen Durchlauf komplett aus (Parser-Absturz) und trug
zusätzlich die falsche Uhrzeit. Beides aufgelöst, Log vollständig verarbeitet.

### Bug 1: abgeschnittene letzte Zeile bricht den ganzen Parser ab
Die Datei endet mitten im Frame (`(1789459376.467328) can0 076` – kein `#`, kein
Zeilenumbruch) und war als einzige nie gegzippt. Ursache: harter Stromverlust am
Fahrtende. Belegt über den Pi selbst – `uptime -s` = 17:49:26, also 3 Minuten nach
dem letzten Frame; der Pi bootete erst zu Hause wieder. `candump` wurde getötet,
bevor die Zeile fertig war und `session_logger.py` gzippen konnte.

`parse_candump()` überspringt defekte Zeilen jetzt (`try/except ValueError`) statt
den Lauf abzubrechen, und meldet die Anzahl auf stderr – stilles Verschlucken wäre
hier der gefährlichere Fehler, weil echte Korruption dann unsichtbar bliebe.
Ein Fix, neun Aufrufer (`can_bitsearch`, `can_byte_search`, `can_field_segmentation`,
`can_event_bit_diff`, `can_opendbc_crosscheck`, `can_retest_maybe_signals`,
`can_steering_angle_0x86`, `can_gps_yawrate_and_steering_offset`, das Skript selbst).
Test: `scripts/test_can_log_parser.py`.

Ergebnis: 1 Zeile übersprungen, **5.567.710 Frames**, 105 unique IDs, 104 davon per
DBC abgedeckt (nur `0x7df` fehlt), 9,34 Mio Signal-Samples.

### Bug 2: dritter Pi-Uhr-ohne-NTP-Fall (−7h43m15s)
Die Frame-Zeitstempel behaupteten 09:27:32–10:02:56. Widerlegt per
VehicleSpeed-Kreuzkorrelation (dieselbe Methode wie am 14.09.):

| Vergleich | bester Lag | r | gemeinsame Samples |
|---|---|---|---|
| `092732` vs. `2026-09-15 170941.dlg` | **+27795,0 s** (7h43m15s) | **0,99994** | 10032 (0,2s-Raster) |
| `084853` vs. `2026-09-15 085014.dlg` | −0,4 s | 0,99996 | 5888 |

Das Morgen-Log war also korrekt datiert, nur die Nachmittags-Session nicht. Die
Signatur ist eindeutig: der Pi startete die zweite Session mit einer Uhr bei
09:27:32 – 37 Sekunden **vor** dem Ende der Morgen-Session (09:28:09). Er hat die
Zeit also dort wieder aufgenommen, wo sie zuletzt bekannt war, statt sie zu
synchronisieren. Wahre Fahrtzeit: **17:10:47–17:46:11**.

Umbenannt lokal und auf dem Pi (`candump-2026-09-15_171047.log`),
`data/can_gps_pairs.json` nachgezogen, Rohinhalt unverändert.

### Folgefund: Umbenennen allein hat den Datalake nie mitkorrigiert
`log_start_epoch()` in `build_datalake.py` las die Startzeit aus dem **ersten Frame**.
Die am 14.09. umbenannten Logs standen deshalb bis heute mit dem alten
13.09.-Zeitstempel in `measurements.timestamp_local` – die Dateien hießen richtig,
der Datalake log weiter. Gefixt an dieser einen Stelle: weichen Dateiname und
Frame-Zeitstempel um >60s ab, gewinnt der Dateiname (er trägt im Projekt die per
Kreuzkorrelation ermittelte Wahrheit), mit Hinweis beim Build. Greift bei genau
den drei bekannten Fällen und lässt alle anderen Logs unberührt – verifiziert:

```
candump-2026-09-14_163711  13.09. 13:54 -> 14.09. 16:37
candump-2026-09-14_173057  13.09. 14:46 -> 14.09. 17:30
candump-2026-09-15_171047  15.09. 09:27 -> 15.09. 17:10
```

### Bug 3 (nebenbei): tpms_log_decode.py war seit der Öltemperatur kaputt
`tpms_poller.PIDS` bekam beim Oil-Temp-Umbau ein drittes Feld (Byte-Anzahl),
`tpms_log_decode.py` entpackte weiter zwei → `ValueError`. Einzeiler gefixt.

### Inhalt der Fahrt
- **Öltemperatur erstmals über eine ganze Fahrt** (180 Samples, erster Live-Lauf des
  10s-Pollers): **31,3 → 102,5 °C**. Das Kühlwasser steht nach ~12 min bei 89 °C und
  bleibt dort, das Öl zieht danach weiter und endet **~12 K darüber** – genau das
  erwartete Warmlauf-/Lastbild. `OilTemp_CAN` ist damit produktiv.
- **Stärkste je per CAN gemessene Kurven des Projekts**, beide in dieser Fahrt:
  **+1,09g rechts** (t=1876,7s, 120 km/h, 3. Gang) und **−1,00g links** (t=1916,1s).
  Der Rechts-Peak hält der Gegenprobe stand: `a_lat = v·ω` aus VehicleSpeed und
  Gierrate liefert im selben Sample **0,98g**, r=0,96 über das Kurvenfenster, das
  0,25s-Mittel um den Peak 0,92g (v·ω: 0,95g). Über 0,9g blieb es ~0,48s. Also kein
  Einzelsample-Ausreißer, sondern ein echter Grenzbereich – anders als die
  bekannten `a_lat_peak`-Überschätzungen beim Rutschen.
- Damit existiert **erstmals ein CAN-bestätigter Punkt an der unteren Kante des
  Lap-Sim-Brackets** (mu=1,0–1,3); bisher lag dort nur der GPS/Gyro-Referenzpunkt
  aus 170146. `corner_speed_model.py` warnt jetzt entsprechend (p90 aller Kurven
  weiterhin nur 0,59g).
- vmax 194,6 km/h, neue Schaltbestzeit 3→2 (downshift) 1,60s, TPMS unauffällig
  (Hinterachse wie gewohnt über der Vorderachse).

## Erster Fahrtlauf mit Oeltemperatur-Polling und Einmal-Erhebung (2026-09-15, Hinfahrt)

### Oeltemperatur: Formel dreifach unabhaengig bestaetigt
Hinfahrt `candump-2026-09-15_084853` (39,3 Min, 6,02 Mio Frames): **222 Stichproben im
exakten 10-Sekunden-Takt**, 11,7 -> 92,3 °C. Zum Vergleich: in allen 12 Logs davor
zusammen gab es 20 Stichproben, alle in einem einzigen Log.

| t [min] | Oel °C | Kuehlwasser °C | Diff |
|---|---|---|---|
| 1,1 | 11,66 | 12,0 | −0,3 |
| 4,6 | 13,96 | 42,0 | −28,0 |
| 6,6 | 31,12 | 70,0 | −38,9 |
| 10,3 | 70,29 | 87,0 | −16,7 |
| 16,4 | 87,98 | 88,0 | 0,0 |
| 23,9 | 90,82 | 89,0 | +1,8 |
| 39,1 | 92,30 | 93,0 | −0,7 |

Die Formel `((A*256)+B)/100-40` ist damit ohne jeden Anpassungsparameter bestaetigt:
(1) beim Kaltstart stimmen Oel, Kuehlwasser und Ansauglufttemperatur auf 0,3 °C ueberein,
(2) im Warmlauf haengt das Oel mit bis zu 39 °C hinterher (groessere Waermekapazitaet),
(3) im warmen Zustand liegt es 1,8 °C ueber dem Kuehlwasser. Alles physikalisch korrekt.

### Uhr-Absicherung hat am ersten Tag einen echten Fehler gefangen
`clockstate-20260915-092732.txt`: *"Uhr von 2026-09-13 13:54:00 auf gespeicherte
2026-09-15 09:27:11 vorgestellt (kein NTP)"*. Der Pi war neu gebootet (`uptime -s` bestaetigt
einen Boot heute; `last reboot` und das Journal liegen auf dem RAM-Overlay und zeigen
deshalb veraltete Staende) und kam mit dem Datum vom 13.09. hoch - genau der
fake-hwclock-Wert aus dem Overlay. Ohne den Fix waere das Log zwei Tage falsch datiert
gewesen, ohne erkennbaren Sprung.

**KORREKTUR (nachtraeglich, siehe Abschnitt "Nachgeholtes Log candump-2026-09-15_171047"
weiter unten): die Absicherung hat den Fehler nicht behoben, nur verkleinert - und die
erste Deutung der Nebenwirkung war in allen drei Punkten falsch.** Was die Absicherung
laut ihrem eigenen Protokoll getan hat: Uhr von 13.09. 13:54 auf den **gespeicherten
Anker** 15.09. 09:27:11 vorgestellt, *ohne* NTP. Der Anker ist aber nur die zuletzt
bekannte Zeit, also ungefaehr das Ende der Hinfahrt (09:28:09) - er stimmt nur, wenn der
Pi durchgehend lief. Hier lag dazwischen der halbe Tag im Stand. Aus einem 2-Tage-Fehler
wurde damit ein **7h43m-Fehler**, kein korrekter Wert.

Konkret falsch war:
- *"das Log heisst 171047"* - nein, der Pi hat es als `candump-2026-09-15_092732.log`
  angelegt (21 s nach der Uhrkorrektur, passend zum Anker). Der Name `171047` stammt aus
  der nachtraeglichen Umbenennung anhand der Kreuzkorrelation, nicht aus der Absicherung.
- *"Nebenwirkung kosmetisch, nur der Dateiname ist irrefuehrend"* - genau andersherum:
  der Dateiname traegt die **verifizierte** Zeit (17:10:47, r=0,99994 gegen das Handy-Log),
  die Frames sind um 7h43m15s daneben.
- *"`log_start_epoch()` liest ohnehin den ersten Frame-Epoch, der Datalake ist immun"* -
  das war der Bug, nicht die Immunitaet. Genau dadurch standen die am 14.09. umbenannten
  Logs einen Tag lang mit falschem Datum im Datalake. Seit 2026-09-15 gewinnt bei einer
  Abweichung > 60 s der Dateiname.

Richtig bleibt: **die Messdaten selbst sind in Ordnung** (kein Sprung > 60 s ueber 5,57 Mio
Frames), und die Datei blieb unkomprimiert, weil die Session hart beendet wurde und
`stop_logging()` nicht mehr zum gzip kam.

**Lehre fuer die Absicherung:** ein gespeicherter Zeit-Anker ersetzt kein NTP und keine RTC.
Er hilft gegen den fake-hwclock-Ruecksprung, aber jede Standzeit zwischen zwei Sessions
geht als Fehler direkt durch. Solange keine RTC verbaut ist, bleibt die Kreuzkorrelation
gegen ein Handy-Log der einzige belastbare Zeitbeleg.

### Einmal-Erhebung: statische Ergebnisse gueltig, dynamische wertlos
Die Erhebung lief - aber **bei stehendem Motor** (Drehzahl 0, Laufzeit seit Start 0, Last 0,
MAF 0). Ursache: die feste Wartezeit von 90 s reichte nicht, weil KeyState schon bei
Zuendung ACC ausloest. Behoben: der Ausloeser wartet jetzt auf Drehzahl > 400 (Standard-PID
0x0C), hoechstens 10 Minuten. Live gegen ein vcan-Fake-Steuergeraet geprueft.

Was trotzdem gesichert ist, weil es nicht vom Motorzustand abhaengt:

- **52 Standard-Mode-1-PIDs werden unterstuetzt** (vollstaendige Liste in
  `probe-20260915-084853.csv`).
- **PID 0x5C (Motoroeltemperatur) wird NICHT unterstuetzt.** Damit ist DID 0x1310 die
  einzige Quelle - die Entscheidung, sie selbst zu pollen, war richtig.
- **PID 0x34 WIRD unterstuetzt**: O2 Bank1 Sensor1, Breitband-Lambda + Sondenstrom. Das ist
  der gemessene Wert der vorderen Regelsonde, der uns bisher komplett fehlte (wir hatten nur
  das SOLL-Lambda aus PID 0x44). Bei stehendem Motor lieferte er den Ruhewert lambda=1,0000 /
  −0,47 mA - der echte Messwert kommt beim naechsten Lauf.
- **PID 0x13 = 0b00000011**: genau zwei Sonden, Bank 1 Sensor 1 und Sensor 2 - deckt sich
  mit der Nutzerangabe. Fuer Sensor 2 gibt es nur den Schmalband-PID 0x15, kein 0x25/0x35.
- **DSC-Bloecke bestaetigt**: `2B00-2BFF` liefert 11 Treffer, `2000-20FF` vier - exakt wie in
  der ND3-Quelle. Im Stand sind erwartungsgemaess fast alle null (2B0D Bremspedal = 0,
  2033/2034 Lenkwinkel/-rate = 0). `2B11 = 0xFFF5` (signed −11) und `2B05 = 0x40000000`
  sind die einzigen von null verschiedenen Werte. Ein ABS/DSC-Eingriffsindikator laesst sich
  daraus im Stand nicht identifizieren - dafuer braucht es dieselben DIDs waehrend der Fahrt.

## Broadcast-Gegenstuecke zu den OBD-Kanaelen gesucht (2026-09-15)

Nutzerfrage: die per Diagnose geholten Werte kommen mit 1-2 Hz. Werden dieselben Groessen
zusaetzlich nativ gebroadcastet, haetten wir sie mit voller Botschaftsrate und ohne eigene
Anfragen. Werkzeug: `scripts/can_find_native_counterpart.py` (Partialkorrelation gegen eine
Kontrollgroesse + **Uebertragungstest ueber zwei Fahrten** + Multiplex-Erkennung).

**Positivkontrolle bestanden:** mit `EngineRPM` als Referenz findet das Werkzeug `0x202`
(die echte Drehzahl) und `0x130` (das bekannte Drehzahl-mal-2-Duplikat) mit Transfer-R²
= +1,000, dazu die Radgeschwindigkeiten mit +0,70 (ueber die Uebersetzung gekoppelt).

| Referenz | bester Kandidat | R² je Fahrt | **Transfer** | Ergebnis |
|---|---|---|---|---|
| ActualEnginePercentTorque (PID 0x62) | `0x167` Byte4 | 0,967 / 0,965 | **+0,962** | **bestaetigt** |
| LambdaCommanded (PID 0x44) | `0x0FD` Byte4-5 | 0,874 / 0,887 | +0,881 | **kein Lambda** - siehe unten |
| Oeltemperatur (DID 0x1310) | `0x4DF` Byte5 | 0,811 / 0,941 | −0,369 | kein Gegenstueck |
| TimingAdvance (PID 0x0E) | `0x0FD` Byte6-7 | 0,453 / 0,235 | +0,202 | kein Gegenstueck |
| MassAirFlow (PID 0x10) | `0x167` Byte4-5 | 0,719 / 0,623 | +0,570 | kein Gegenstueck |

Der Uebertragungstest ist dabei das Entscheidende: bei der Oeltemperatur sahen **alle**
Kandidaten innerhalb einer Fahrt mit R²=0,81-0,94 hervorragend aus und lieferten uebertragen
−0,37 bis −0,66, also schlechter als der blosse Mittelwert. Reine "steigt auch ueber die
Fahrt"-Artefakte (Kilometerstand und Aehnliches). Zum Vergleich: die Kontrollbotschaft mit
dem echten Kuehlwasser uebertraegt mit +0,57, weil Kuehlwasser und Oel physikalisch wirklich
zusammenhaengen.

**Methodische Falle, in die ich zuerst gelaufen bin:** Botschaft `0x45B` belegte die gesamte
Trefferliste mit partial_r ~ 0,91 - bis auffiel, dass Byte0 dort 1..5 zykliert. Eine
multiplexte Botschaft mischt bei flacher Byte-Lesung Werte verschiedener Bedeutung, und das
blosse Rotationsmuster korreliert mit allem, was ueber die Fahrt monoton laeuft. Multiplexte
Botschaften werden jetzt pro Gruppe durchsucht.

### `ActualEnginePercentTorque` (0x167 Byte4) - bestaetigt und neu kalibriert
War `EngineLoad_or_Torque_pct_maybe`. Der Uebertragungstest gegen den Standard-PID 0x62 hebt
das von einer Vermutung zu einer Bestaetigung. Kalibrierung gemeinsam ueber beide Fahrten
neu gefittet (n=4410): **3,0242·raw − 177,849**, R²=0,962, RMSE 4,07 Prozentpunkte. Die
alte Formel (3,17, −185,3) stammte aus einem einzelnen Log; die neue ist auf **beiden**
Fahrten besser (RMSE 4,07 gegen 4,70). Einschraenkung: die Steigung schwankt zwischen den
Fahrten um 3,4 % - praeziser als ~4 Prozentpunkte wird die Formel nicht.

### Neuer Fund: `FuelCut` (0x0FD Byte5 Bit1) - Schubabschaltung
Der Lambda-Kandidat ist **kein Lambda**: der Rohwert von Byte4-5 springt nur zwischen 0x1E00
und 0x1E02, kennt also genau zwei Zustaende. Die Korrelation von 0,88 kam daher, dass die
Varianz des Soll-Lambdas von den Schubphasen dominiert wird. Das Bit selbst ist aber ein
echter, wertvoller Fund - ueber beide Fahrten bestaetigt:

- Ist das Soll-Lambda > 1,9 (Kraftstoff abgeschaltet), ist das Bit in **99,4 %** bzw.
  **98,8 %** der Faelle gesetzt.
- Gesetzt ist es zu **96-98 %** nur bei geschlossenem Gaspedal UND Drehzahl > 1200 1/min,
  ausserhalb dieser Bedingung nur zu 0,4 %.
- Es deckt rund 38 % aller Schubphasen ab - passend dazu, dass die Schubabschaltung erst
  oberhalb einer Drehzahlschwelle greift und vor dem Leerlauf wieder aufmacht.

**Relevanz fuers Fahrleistungsmodell:** das Schleppmoment unterscheidet sich grundlegend
zwischen abgeschalteter und weiterlaufender Einspritzung. Dieses Bit liefert den Zustand mit
voller Botschaftsrate statt mit 1-2 Hz Polling - siehe `scripts/engine_braking_analysis.py`.

**Lehre fuers Werkzeug:** ein bestandener Uebertragungstest heisst nicht automatisch
"dieselbe Groesse". Ein Flag mit zwei Zustaenden kann eine analoge Referenz gut vorhersagen,
wenn deren Varianz von genau diesem Zustand dominiert wird. Das Skript gibt die Kardinalitaet
jetzt mit aus und warnt bei weniger als 10 verschiedenen Rohwerten.

## ABS-EINGRIFFSINDIKATOR GEFUNDEN (2026-09-15, Heimfahrt ab t=1880s)

Der seit Wochen offene Kernpunkt ist geloest. Moeglich wurde das durch die Heimfahrt vom
15.09., das erste Log mit echten Regeleingriffen: ab t=1880 s enthaelt es ein voellig anderes
Fahrprofil als alles bisher Aufgezeichnete - bis **1,0 g quer**, **-0,98 g laengs**, 100 %
Gas, 6397 1/min, 73 bar Bremsdruck, Lenkwinkel bis -450 Grad (ueber das ganze Log sogar
-1,09 g quer und 194,6 km/h).

**`ABS_Active` = 0x211 (HS_ABS) Bit 42.** Die Botschaft war bis dahin komplett leer.

### Befund
Das Bit ist ueber das gesamte 35-Minuten-Log zu **0,052 %** gesetzt - in genau **zwei**
zusammenhaengenden Phasen: 1888,05-1888,45 s (0,40 s) und 1961,97-1962,63 s (0,66 s).
Genau dort und nur dort zeigen die Radgeschwindigkeiten (100 Hz) echte ABS-Modulation:

- Bremsung 1 (90,8 -> 56,9 km/h, 67,7 bar): Rad 2 (vorn rechts) faellt zweimal um bis zu
  9 km/h unter die drei anderen und springt jeweils wieder darueber zurueck -
  Druckabbau/Wiederaufbau mit rund 3 Hz.
- Bremsung 2 (109,8 -> 57,3 km/h, 72,6 bar): dasselbe Muster an Rad 1.

Das Bit schaltet bei t=1888,052 ein, exakt als die Radspreizung erstmals 4 km/h
ueberschreitet, bleibt waehrend der kurzen Erholung zwischen den Regelzyklen gesetzt (der
Regler ist noch aktiv, Spreizung zwischenzeitlich nur 0,37 km/h) und faellt ab, sobald sich
die Raeder gefangen haben.

### Negativkontrollen
- Hinfahrt desselben Tages (114.635 Frames von 0x211, 39 Minuten): **0,000 %** - dort lag
  die maximale Radspreizung beim Bremsen auch nur bei 2,18 km/h.
- `candump-2026-09-11_180456`: ebenfalls 0,000 %.
- Feuert nicht bei den Standbrems-Tests mit 72 bar und nicht bei hoher Querbeschleunigung.

### Warum es vorher nicht gefunden wurde - zwei methodische Gruende
1. **Es gab schlicht kein Ereignis.** In allen frueheren Logs blieb die Radspreizung beim
   Bremsen unter ~2,2 km/h. Kein Suchverfahren haette etwas finden koennen.
2. **Das Vergleichsfenster war falsch.** Ein Vergleich der Regelphase gegen den ganzen Rest
   des Logs findet nur Bremslichtschalter und Rueckschaltvorgaenge - alles, was mit Bremsen
   ueberhaupt zusammenhaengt. Erst der Vergleich gegen den **Rest DERSELBEN Bremsungen**
   isoliert den Eingriff (Lift 0,88; innen 93 %, in den Vergleichsphasen < 5 %). Dazu
   mussten die Fenster auf die tatsaechliche Regelphase von 0,4-0,66 s eingegrenzt und das
   Zeitraster auf 100 Hz erhoeht werden; mit 20 Hz und 0,5 s Fensterverbreiterung war das
   Ereignis zu stark verduennt.

`can_event_bit_diff.py` kann jetzt explizite `--window`/`--baseline`-Fenster sowie `--hz`
und `--pad`.

### Zwei Fehlalarme unterwegs - und ein eigener Bug
Ein erster Lauf meldete `0x09E` Bit 57 und `0x21F` Bit 4 mit Lift 0,95. Beide waren
**Artefakte eines Fehlers in meiner frisch gebauten `--baseline`-Option**: sie beschnitt das
Zeitraster, `bit_lift()` ordnet Frames aber per `searchsorted` zu - in ein lueckenhaftes
Raster fallen dann auch alle Frames von ausserhalb. Die beiden Bits sind in Wahrheit auch
waehrend der Vergleichsbremsung ohne Schlupf zu 100 % gesetzt, unterscheiden also nichts.
Behoben: das Raster bleibt vollstaendig, eine zusaetzliche `valid`-Maske blendet aus, was
weder Ereignis noch Baseline ist. Selbsttest deckt jetzt genau diesen Fall ab.

### Offen
Ob dasselbe Bit auch bei einem reinen DSC-/Traktionseingriff ohne Bremsung gesetzt wird, ist
mangels eines solchen Ereignisses nicht geprueft. `ABS_Active` und `FuelCut` sind als
Datalake-Kanaele (`ABS_Active_CAN`, `FuelCut_CAN`) aufgenommen.

## Erster geprüfter Kandidat für einen DSC-Eingriff ohne Bremsung – negativ (2026-09-15)

Nutzerhinweis: an einem bestimmten Ort (52,53923 / 13,32655) gab es auf der Heimfahrt einen
Vollgas-Pull, der einen DSC-Regeleingriff ausgelöst haben könnte. Das ist genau der Fall, der
zur Klärung von `ABS_Active` (feuert es auch ohne Bremsung?) fehlt – deshalb gezielt geprüft.

### Ortszuordnung: Handy-GPS statt GPX
`candump-2026-09-15_171047` hat keinen GPX-Track, aber das Y-Kabel-Handy-Log
`2026-09-15 170941.dlg` liefert GPS. Zeitbezug per VehicleSpeed-Kreuzkorrelation im Datalake:
**CAN t = dlg t − 66,4 s** (r=0,99997, 10287 Samples im 0,2s-Raster). Der Punkt wird genau
**einmal** passiert, minimale Distanz **8 m** bei dlg t=796 s → **CAN t ≈ 708–745 s**
(17:22:35–17:23:12). Hinweis: die `.dlg`-Zeitstempel stehen im Datalake in UTC, die
CAN-Zeitstempel lokal – ein Abgleich über `timestamp_local` wäre um 2 h danebengegangen,
deshalb der Umweg über `t_elapsed_s` + Kreuzkorrelation.

### Das Ereignis ist echt
| CAN t | Vorgang |
|---|---|
| 719–721 s | Rückschaltung 6 → 2 |
| 722–726 s | enge Linkskurve: Lenkwinkel −151°, Gierrate −40 °/s, −0,76 g quer (0,25s-Mittel; Einzelsample-Spitze −1,04 g während des Hoppelns) |
| 726,5–728,9 s | **Vollgas im 2. Gang**, APP 100 %, 3600 → 6100 1/min, 46 → 84 km/h, bis +0,6 g längs |
| 729 s | Lupfen, Schaltung in den 4. |

Und es gab **echten Hinterradschlupf**: die Hinterachse läuft bis **9,3 km/h** über der
Vorderachse (Einzelrad bis 13,1 km/h), in vier Stößen mit ~12 Hz – Radhoppeln/Traktionsabriss
am Kurvenausgang, nicht Sensorrauschen (die Drehzahl zeigt die passende Delle). Spreizung
> 4 km/h über 0,25 s, > 2 km/h über 1,17 s.

### Trotzdem kein Eingriff
- `ABS_Active` (0x211 Bit 42): **0,000 %** im Fenster. Im ganzen Log ist das Bit nur in den
  zwei bekannten Bremsphasen (1888 s / 1962 s) gesetzt, 55 Frames insgesamt.
- Bremsdruck ≈ 0 bar.
- `ActualEnginePercentTorque` steigt durchgehend auf 85 %, OBD-Moment 84 → 94 %, MAP konstant
  ~100 kPa, Zündwinkel fällt glatt lastbedingt auf 10,5° – **kein Momenten-, Drossel- oder
  Zündeingriff** bei APP = 100 %.
- **Rarity-Scan über alle 105 IDs × 64 Bits** (im Fenster ≥ 80 % gesetzt, über das ganze Log
  ≤ 2 %): **kein einziges** Ereignisbit. Gegenprobe mit derselben Methode auf die zwei
  bekannten ABS-Fenster: findet sauber 0x211 Bit 42 (bei Ereignis 1 zusätzlich Bit 43) – das
  Verfahren funktioniert also, das Ereignis war schlicht keins.

### Einziger Treffer war kein DSC-Flag
`0x0FD` Bit 16 (1,3 % über das Log) sitzt direkt unter dem 3-Bit-Feld `MT_Gear_Actual` und ist
auch **im Stand, beim lastfreien Cruisen und bei voll getretener Kupplung** gesetzt – ein
Gang-Gültigkeits-/Übergangsbit, kein Eingriffsindikator. In der ruhigen Hinfahrt desselben
Tages liegt es bei 0,158 %, in der Heimfahrt bei 1,288 % (mehr Schaltvorgänge), in
`candump-2026-09-11_180456` bei 0,000 %. Erste Fehldeutung unterwegs: ein `can_event_bit_diff`
-Lauf mit nur 1,65 s Vergleichsfenster meldete 0x08A Bit 15 und 0x45A Bit 12 mit Lift 1,0 –
beides sind Bits schnell veränderlicher Analogfelder (Duty 38 % bzw. 51 % über das Log), die in
einem so kurzen Baseline-Fenster zufällig konstant bleiben. **Lehre:** bei Ereignisfenstern
unter ~1 s zusätzlich gegen die Duty über das GANZE Log filtern, nicht nur gegen die Baseline.

### Zwei Vorbehalte
- Ein **radindividueller** Bremseingriff müsste im Hauptbremszylinderdruck nicht zwingend
  sichtbar sein. Das Radmuster spricht aber für Hoppeln (ein Rad springt hoch und wird beim
  Aufsetzen schlagartig zurückgezogen), nicht für einen geregelten Bremsimpuls – und ein
  aktiver Regler hätte fast sicher irgendein Statusbit gekippt, wie bei ABS.
- **`DSC_Status` (0x415 Bit 4) ist unbrauchbar:** steht über das ganze Log auf "Off", obwohl
  `DSC_OFF_Switch` nie gedrückt wurde (ebenfalls über das ganze Log 0). Das DBC-Label taugt
  nicht als Beleg für den DSC-Zustand – wer den Zustand braucht, muss ihn erst neu suchen.

**Fazit:** der Grenzbereich war da, das DSC hat ihn durchgehen lassen. Die Frage, ob
`ABS_Active` auch bei reinem Traktionseingriff feuert, bleibt offen – es braucht ein Ereignis,
bei dem das DSC nachweislich eingreift (Warnleuchte im Blick behalten).

## Renncockpit-Ansicht implementiert und auf dem Pi verifiziert (2026-09-15)

Der "ND Renncockpit"-Vorschlag (Artefakt, siehe Chat) ist jetzt echtes Tkinter in
`scripts/status_gui.py` (`DriveDashPanel` + `RpmArcGauge`/`GMeterGauge`/`ShiftLightBar`) und
auf dem Pi deployt. **Schaltet automatisch um**, sobald `EngineRPM` > 300/min bei Status
"LOGGING LÄUFT" ist (`DRIVE_RPM_THRESHOLD`) – Testmodus hat immer Vorrang, auch bei laufendem
Motor. Redline 7500, Bernstein 7000–7400, Rot 7400–7500 (Nutzer bestätigt); eigene enge
Lenkwinkel-Spanne ±60° nur für diese Ansicht (Lock-to-Lock-Balken im Testmodus bleibt ±480°).

**Neue Kanäle verkabelt:** `ABS_Active` (0x211), `Lateral_Acc_Raw`/`Longitudinal_Acc_Raw`
(0x75/0x76, G-Kreis), `CoolantTemp` (0x420), `Fuel_Tank` (0x9E, FLI-Formel angewendet).
**Öltemperatur erstmals live im GUI**: `tpms_poller.py`s eigener UDS-Response-Frame (0x7E8,
DID 0x1310) wird vom selben `LiveCanValues`-Socket mitgelesen statt selbst zu pollen –
`decode_response()`/`PCM_PIDS` werden direkt von dort importiert (kein Logik-Duplikat).

**ponytail-Vereinfachung:** Gas/Bremse/Kupplung/Lenkwinkel blieben horizontale `BarGauge`-
Balken (bestehende Klasse, nur mit anderer Lenkwinkel-Spanne) statt neuer vertikaler Balken
wie im Web-Mockup – spart eine ganze Widget-Klasse, bei Bedarf später nachrüstbar.

**Verifikation:**
- Lokaler Tk-Selbsttest (`scripts/test_status_gui_drive_dash.py`, `python3 test_status_gui_drive_dash.py`
  im `scripts`-Verzeichnis): Winkel-Konvention, Live-Wert-Formatierung inkl. fehlender Kanäle,
  automatischer Screen-Wechsel inkl. Testmodus-Vorrang.
- **Live auf der echten Pi-Hardware** über `vcan0` + `cantools`-encodierte synthetische Frames
  (RPM 6800, Speed 140, Lenkwinkel -15°, G -0,32/+0,37 etc.), Screenshot per `grim`.
- **Ein echter Bug dabei gefunden und behoben:** der physische Bildschirm ist **1920×1080**
  (nicht wie angenommen ~1280×800, per `wlr-randr` bestätigt) – bei voller Fensterbreite
  drückte die Top-Leiste (Shift-Lights/ABS/Schub-Lampen) bis an den Fensterrand und
  überlappte dort mit den TPMS-Ecken. Fix: Top-Leiste ohne `fill="x"`, dadurch von `pack()`
  automatisch zentriert statt randbündig.
- **Nutzer-Feedback nach dem ersten Screenshot: "noch überhaupt nicht zufriedenstellend"**
  im Vergleich zum Mockup – berechtigt. Zweiter Durchlauf (selber Tag): feste, deutlich
  größere "Geräte"-Karte (1680×900, `DriveDashPanel.CARD_W/CARD_H`) statt bildschirmfüllend
  gestreckter Einzelwidgets, auf dem Screen zentriert (genau wie im Mockup die `.dash`-Karte
  kleiner als die Seite ist). RPM-Arc/G-Kreis/Shift-Lights deutlich vergrößert. **TPMS jetzt
  als eigenes 2x2-Raster INNERHALB der Karte** (`TpmsMiniGrid`) statt an den echten
  Bildschirmecken (`TpmsCornersPanel` bleibt für den normalen Status-/Testmodus-Screen
  unverändert) – löst die Top-Leisten-Kollision von vorhin strukturell. Gas/Bremse/Kupplung
  jetzt doch als eigene `VerticalBarGauge`-Klasse (hohe Balken wie im Mockup) statt der
  horizontalen `BarGauge`-Wiederverwendung vom ersten Wurf – die Lenkwinkel-Anzeige blieb
  horizontal (passt so auch im Mockup). Labels nutzen jetzt "Piboto Condensed" (auf dem Pi
  bereits installiert, kommt Barlow Condensed aus dem Mockup näher als DejaVu Sans). Erneut
  live über `vcan0` verifiziert, Screenshot bestätigt: keine Überlappungen mehr, deutlich
  näher am Mockup.
- Manueller Neustart lief unfullscreened (Fensterrahmen sichtbar) – wie dokumentiert normal,
  da `-fullscreen` sonst vom `labwc`-Autostart übernommen wird; nächster echter Boot/Fahrt
  sollte das wie gewohnt regeln.


## Renncockpit: chamfered Panels + engere Mockup-Angleichung (2026-09-15, dritter Durchlauf)

Nutzer hat direkt das Mockup-Bild gegen den zweiten Screenshot gehalten: "noch besser treffen".
Groesster verbleibender Unterschied war das wiederkehrende Chamfer-Motiv (angeschnittene
oben-links/unten-rechts-Ecke) aus dem Web-Mockup, das Tkinter nicht nativ kennt (kein
clip-path). Neue Hilfsfunktion **`make_chamfer_panel()`**: zeichnet das Panel als
Canvas-Polygon (Fuellung + Outline), echte Widgets kommen per `canvas.create_window()`
hinein - angewendet auf ABS/Schub-Lampen, Öl/Kühlwasser/Tank-Zellen, TPMS-Minizellen und neu
auf die Gang-Anzeige. Lenkwinkel und G-Kreis haben jetzt eigene umrandete Boxen (vorher frei
auf der Karte schwebend, im Mockup aber `.plate`-umrandet) - Lenkwinkel zeigt den Wert jetzt
gross im Box-Kopf statt klein neben dem Balken (`BarGauge` hat dafuer einen neuen
`show_label`-Schalter bekommen, ohne den Testmodus-Screen zu beruehren). Dazu ein schwacher
warmer Glow hinter dem Drehzahlmesser (zwei kaum abgesetzte Ovale - Tk kennt keine echten
Gradients/Transparenz).

**Lokale Iteration statt jedes Mal auf den Pi**: `local_preview.py` (Scratch-Verzeichnis)
startet `DriveDashPanel` direkt mit einem `FakeLive`-Stub in einem 1920x1080-Fenster und
schiesst per `PIL.ImageGrab` einen Screenshot - deutlich schneller als der `vcan0`+SSH+`grim`-
Weg fuers reine Layout-Feintuning, echte Hardware-Verifikation (Fonts, echte Aufloesung,
CAN-Pfad) blieb trotzdem der letzte Schritt vor dem Deploy.


## Renncockpit: Skizzen-Feedback umgesetzt + Wayland-Renderflackern gefunden (2026-09-16)

Nutzer hat Aenderungswuensche direkt auf einen Screenshot skizziert. Umgesetzt: Titel-Header
("MX-5 ND RF G184" + neutrale Rauten-Logo-Platzhalter, kein echtes Mazda-Logo wegen
Markenrechten), Top-Leiste jetzt kompakt zentriert statt mit grosser Luecke, Drehzahlskala
geht bis 8 wie ein echter Tacho (Redline bleibt 7000/7400 bestaetigt, `DRIVE_RPM_MAX=8000`
nur fuer die Visualisierung), der Drehzahlmesser hat jetzt eine eigene umrandete Box wie alle
anderen Module, TPMS-Hoehe an die Ribbon-Zellen angeglichen, mehr Bildschirmbreite/-hoehe
genutzt (G-Kreis-Box vergroessert).

**Ernsthafter Zwischenfall dabei: intermittentes Leer-Rendern einzelner Panels auf dem
Pi.** Beim Chamfer-Versuch (angeschnittene Ecke aus dem Mockup, per Canvas nachgebaut) blieben
TPMS-Raster/Gang-Anzeige/Lenkwinkel-Box beim Live-Test sporadisch leer - lokal auf X11 nie
reproduzierbar. Zwei Techniken durchprobiert (`canvas.create_window()`, dann zwei per
`place()` uebereinandergelegte Geschwister-Widgets) - beide zeigten dasselbe Symptom.
Rueckbau auf einfache, nicht ueberlappende `tk.Frame`/`tk.Label` (dieselbe Technik wie im
Rest der Datei seit Monaten) - das Flackern trat **trotzdem weiter auf**, sogar bei den
**monatelang unveraenderten** `PedalGaugesPanel`/`LiveValuesPanel`/`TpmsCornersPanel`-Klassen
im normalen Status-Screen, sobald mit demselben aggressiven Rhythmus getestet wurde (viele
`cansend`-Bursts + `grim`-Screenshots im Sekundentakt). Ein Versuch mit zusaetzlichem
`update_idletasks()` nach jedem Refresh machte es **schlimmer** (erstmals blieb sogar der
Drehzahlmesser leer) - sofort zurueckgenommen.

**Schlussfolgerung:** sehr wahrscheinlich ein Artefakt der eigenen Stresstest-Methode
(schnelle `grim`/wlr-screencopy-Aufrufe kurz hintereinander unter XWayland/labwc), nicht ein
echter Darstellungsfehler - echtes Fahren erzeugt diese Screenshot-Rate nie. Aber **nicht
abschliessend bewiesen**, da ich den echten Bildschirm nicht selbst ansehen kann. `make_panel()`
(einfache Rahmen-Panels, kein Chamfer mehr) ist die jetzt deployte, robusteste Variante -
TPMS wieder ueber die bewaehrte `TpmsCornersPanel` an den Bildschirmecken. **Nutzer sollte bei
der naechsten echten Fahrt gezielt darauf achten, ob je ein Panel (v.a. Gang-Anzeige,
Lenkwinkel-Box, G-Kreis) kurz leer bleibt** - das waere der einzige wirklich schluessige Beleg
in die eine oder andere Richtung.

## Renncockpit: TPMS zurück in die Ribbon + Performance-Untersuchung (2026-09-16, Nacht vor einer Fahrt)

**TPMS-Layout:** Nutzer wollte TPMS doch wieder wie im Mockup unten rechts in der Ribbon statt
an den Bildschirmecken (die Ecken waren eine Vorgabe für den alten Testmodus-Screen, nicht
fürs Renncockpit). Neue, schlanke `TpmsMiniGrid`-Klasse (2x2-Raster, einfache `make_panel()`-
Rahmen, kein Chamfer) lebt jetzt in der Ribbon neben Öl/Kühlwasser/Tank, alle vier Zellen auf
volle Kartenbreite gestreckt (315px Öl/Kühlwasser/Tank, 298px×2 TPMS-Spalten). Seither in
mehreren Live-Tests (inkl. der unten beschriebenen Replay-Sessions) durchgehend stabil
gerendert - kein Wiederauftreten des früheren Flacker-Verdachts.

### Performance-Untersuchung: gemessen statt geraten

Nutzer bemerkte Ruckeln beim Log-Replay-Test. Temporäre Instrumentierung (`MX5_PERF_DEBUG=1`,
bleibt dauerhaft im Code als No-Op-Diagnosewerkzeug) protokolliert pro Refresh das Intervall
zum letzten Refresh + das Alter des zuletzt empfangenen `EngineRPM`-Samples.

**Befund 1 (Datenlatenz):** exzellent, ~5ms Mittel / ~12ms Max von Bus bis Refresh - kein
Datenproblem.

**Befund 2 (Refresh-Kadenz):** Median trifft die 300ms-Vorgabe exakt, aber 13-18% der Frames
rissen bis zu 1,8s aus - das gemessene Ruckeln.

**Root Cause gefunden (mit `py-spy`, echtes Profiling statt Vermutung):** `StatusGui.
update_state()` verließ sich darauf, dass ein unsichtbarer Vorfahre (`status_frame.
pack_forget()`) auch dessen `place()`-Kinder (TPMS-Ecken, inzwischen obsolet) und andere
Panels automatisch mit verdeckt - tat es aber nicht zuverlässig. `PedalGaugesPanel`/
`LiveValuesPanel`/`TpmsCornersPanel` liefen dadurch mit eigenem 300ms-Timer weiter, auch wenn
laengst das Renncockpit sichtbar war. Gefixt: jeder Screen-Wechsel blendet jetzt zuerst ALLES
explizit aus, dann nur das Ziel ein (`update_state()`), und die drei alten Panels prüfen
zusätzlich `winfo_ismapped()` in ihrem eigenen Refresh, bevor sie arbeiten.

**Nach dem Fix, py-spy erneut auf dem *bestätigten* Renncockpit-Screen (nicht mehr dem alten
Status-Screen) laufen lassen:** `.config()`-Aufrufe fielen von 20-23% auf 3,4% der Profilzeit -
die frühere hohe Zahl war fast komplett die (jetzt korrekt stillgelegte) `LiveValuesPanel` mit
ihren ~28 Textfeldern. Der eigentliche Renncockpit-Screen verbringt seine aktive Zeit
überwiegend in der CAN-Dekodierung selbst (`capture_message`/`decode_data`/Enum-Lookups für
`decode_choices=True`, zusammen gut 30%+).

**Wichtige Einschränkung, nicht auflösbar ohne echte Fahrt:** die gesamte Messung lief über
`vcan0` (Log-Replay via `canplayer`), das anders als der echte 500kbit-Bus **keine
Bandbreitenbremse** kennt - Frame-Bursts können dort dichter ankommen als am echten Auto
physikalisch möglich. Ein Teil des gemessenen Ruckelns könnte also ein Artefakt der
Simulationsmethode sein, kein echtes Fahrverhalten. **Bei der nächsten echten Fahrt gezielt
beobachten, ob es dort genauso ruckelt** - das ist der einzige schlüssige Test.

**Sonstige umgesetzte Maßnahmen (sicher, reversibel, nicht Boot-persistent):**
- CPU-Governor auf `performance` gesetzt (war `ondemand`) - alle 4 Kerne fest auf 1800MHz.
- GUI-Prozess-Priorität angehoben (`renice -5`).
- Beide gelten nur bis zum nächsten Reboot (liegen außerhalb von `/home/pi/canlogs`, dem
  einzigen persistenten Bereich) - falls der Pi vor der Fahrt neu startet, sind sie weg und
  müssten manuell wiederholt werden. Bewusst NICHT boot-persistent gemacht (Risiko, die
  Boot-Kette der Nacht vor einer Fahrt ungetestet zu verändern, wurde als groesser eingeschätzt
  als der Nutzen).
- `decode_choices=True` bewusst NICHT abgeschaltet, obwohl er ~5-6% Profilzeit kostet - wird
  für lesbare Klartext-Werte (Türen, Licht, etc.) im Testmodus-Screen gebraucht, eine
  Regression dort wog schwerer als der Gewinn.

**Tier 2 (Architekturumbau: CAN-Dekodierung in einen eigenen Prozess statt Thread auslagern,
umgeht GIL-Konkurrenz strukturell) bewusst NICHT in dieser Nacht angegangen** - zu riskant für
ungetesteten Einsatz bei der Fahrt am nächsten Morgen. Naechster Schritt, falls das Ruckeln bei
echtem Fahren bestätigt wird.

**Pi-Zustand am Ende der Nacht:** `vcan0` entfernt, `canplayer` gestoppt, echter
`status_gui.py`-Prozess läuft gegen echtes `can0` (meldet erwartungsgemäß "WARTE AUF CAN-BUS",
da nachts kein Adapter dran hängt), Governor auf `performance`, Priorität angehoben. Bereit für
die Fahrt.

## Drosselklappen-PID ergänzt, schnelle Poll-Gruppe von Öl/Batterie getrennt (2026-09-19)

`tpms_poller.py` bekam PID `0x11` (Mode 1, Drosselklappenstellung, `raw*100/255` %) neu in
`OBD1_PIDS`. Bisher liefen Lambda (SOLL, 0x44) und Batteriespannung (0x42) zusammen im selben
10s-Takt wie die Öltemperatur (siehe 2026-09-16-Eintrag oben). Weil Lambda+Drosselklappe für
eine geplante Klopf-/Limiter-Analyse möglichst hochfrequent gebraucht werden, Batteriespannung
und Öl aber bewusst langsam bleiben sollen (ändern sich kaum, unnötige Buslast vermeiden):
neue Konstante `OBD1_FAST_PIDS = {0x44, 0x11}`, zwei getrennte Pollfunktionen
(`poll_obd1` bleibt langsam/10s für Batteriespannung, neues `poll_obd1_fast` fragt Lambda+
Drosselklappe jede Schleifenrunde ohne Intervall-Gate ab — die erreichbare Frequenz ist damit
allein durch die Antwortzeit der ECU begrenzt, nicht durch ein festes Sleep). Der bisherige
feste `time.sleep(0.25)` in der Hauptschleife entfällt entsprechend (das blockierende
`bus.recv()` der schnellen Gruppe übernimmt die Taktung); nur im `--no-oil`-Fall (kein
blockierender Call mehr pro Runde) bleibt ein Sleep-Fallback gegen Busy-Loop. `can_backend.py`
brauchte keine Änderung — es iteriert `OBD1_PIDS` bereits generisch und dekodiert die neue PID
automatisch mit (`_ThrottlePosition_pct_derived` im UDP-Snapshot). Test ergänzt
(`test_tpms_poller.py`), lokal grün. Per `scp` auf den Pi kopiert und dort mit dem venv-Python
auf Kompilierbarkeit geprüft — der Dienst (`can-logger.service`) lief zum Deploy-Zeitpunkt
nicht (kein CAN-Adapter dran), aktiv wird die neue Version also erst beim nächsten Start.

## ECU begrenzt im 3. Gang schon vor 7500 U/min — Drosselklappe wird von der ECU selbst zugemacht (2026-09-19)

Log `2026-09-19 150438` (Handy-`.dlg`, **kein Drehzahlkanal diesmal geloggt** — die App hat
diese Session keine RPM-PID abgefragt). Volllast-Zug 76,9→137,5 km/h über t=199,4–207,2s
(erkannt über den ETC_ACT>80°-&-Lambda<0,9-Fallback aus `wot_segments()`, da `TM_GEST` in
diesem Log fehlt). Drehzahl über `VehicleSpeed` + 3.-Gang-Verhältnis modelliert (2,035,
Endantrieb 2,866, R_dyn 0,2985m — Konstanten aus `drivetrain_model_validation.py`), NICHT
gemessen.

Ab t≈207,25s (13:08:06 Uhr) bricht `ETC_ACT` (die tatsächliche, ECU-gesteuerte
Drosselklappen-Ist-Position, nicht das Pedal) schlagartig von konstant ~86° auf 41°→…→11°
ein, `ActualEnginePercentTorque` gleichzeitig von 91% auf 0%, Geschwindigkeit bleibt für ~1s
bei 140 km/h stehen. Modellierte Drehzahl an dieser Stelle: ~7100-7150 U/min — spürbar unter
dem nominellen Redline von 7500. Davor bereits eine sanfte Drehmoment-Abregelung von 98%
(Peak bei ~4900-5100 U/min) auf 91% bis zum harten Cut. Interpretation: die ECU schließt hier
selbst die Drosselklappe (Drive-by-Wire-Eingriff), nicht nur eine reine Zündungs-/
Einspritzabregelung — ein Soft-Limiter deutlich vor dem erwarteten Redline.

`TimingAdvance` für denselben Zeitraum geprüft (Frage: Klopfen als Auslöser?): steigt bis
t=206,85s sauber monoton von ~8° auf ~19,5° (kein Hinweis auf Klopf-typischen Einbruch+
Erholung), wird aber ab genau t=207,06s (Beginn des ECU-Eingriffs) chaotisch (Sprünge
zwischen -2,5° und 45,5°) — zeitlich deckungsgleich mit dem Drosselklappen-/Drehmoment-Cut,
eher Nebeneffekt der Limiter-Strategie selbst als eigenständiger Klopf-Beleg.

**KnockingRetard-Recherche (kein CAN-Kanal, kein bekannter OBD-PID):** dieses Log hat gar
keinen Klopf-Kanal (nicht abgefragt). `KnockingRetard` existiert im Datalake nur aus 5 alten
`CSVLog_*`-Sessions vom 12./13./17.08.2026 (Car-Scanner-App), Werte meist 0 mit vereinzelten
negativen Ausreißern bis -3° (Vorzeichen für einen "Retard" unplausibel, Formel/PID nie
verifiziert). Aus jener Zeit gibt es kein begleitendes Y-Splitter-CAN-Log, aus dem sich die
tatsächlich gesendete PID zurückrechnen ließe (CAN-Logging startete erst ~09-11/09-12).
Websuche bestätigt: "Knocking Retard" ist **keine SAE-J1979-Standard-Mode-1-PID**, sondern
herstellerspezifisch (GM: proprietäre PID 0x125D/0x125E; Toyota: komplett anderer
Diagnose-Mode 0x21) — für Mazda nirgends dokumentiert gefunden. Ein Blindversuch in
`tpms_poller.py` wurde deshalb bewusst NICHT gemacht (Risiko, versehentlich eine falsche PID
zu treffen und Datenmüll als "Klopfen" zu loggen).

**Nutzer-Plan (Stand Abend 19.09.):** fragt `KnockRetard` direkt per Handy-OBD-App ab und
wiederholt den Drehzahl-Max-Test im 3. Gang. Auswertung frühestens 20.09. Sobald das Log da
ist: prüfen, ob parallel ein CAN-Log mit Y-Splitter mitlief — falls ja, die tatsächlich
gesendete Mode-1-PID über `scripts/obd_from_can.py` aus dem CAN-Traffic auslesen (gleiche
Technik wie bei TimingAdvance=0x0E/LambdaCommanded=0x44/EnginePercentTorque=0x62 in
`can_find_native_counterpart.py`), dann PID in `OBD1_PIDS`/`OBD1_FAST_PIDS` ergänzen und
`tpms_poller.py` neu deployen.

## `build_datalake.py` von Full-Rebuild auf inkrementell umgestellt (2026-09-20)

Bei inzwischen 139 Logs (>100 Mio Messwerte, 15 GB Rohdaten) dauerte der bisherige
volle Neubau (`DROP TABLE` + `CREATE TABLE ... AS SELECT` bei jedem Lauf) zuletzt
**13 Minuten** statt der 380s vom 15.09. — mit demselben Timeout-Risiko wie damals
(siehe `run_daily_pipeline.py`-Kommentar zum 600s-Vorfall).

Umgestellt auf Reconciliation: jeder Lauf bestimmt weiterhin per billigem
Dateisystem-Scan die Ziel-Menge an `log_id`s, vergleicht sie aber gegen einen in
`logs.content_fingerprint`/`logs.schema_version` gespeicherten Fingerabdruck (mtime+size
der Quelldatei(en), plus eine manuell hochzuzaehlende `SCHEMA_VERSION`-Konstante fuer
Mapping-Logik-Aenderungen) und laedt nur noch neue/geaenderte Logs tatsaechlich neu ein.

**Der entscheidende Punkt fuer dieses Dokument:** jeder Lauf entfernt zuerst IMMER alle
`log_id`s aus der DB, die nicht mehr in der aktuellen Ziel-Menge sind. Das ist der
strukturelle Fix fuer genau den oben dokumentierten Bug ("Folgefund: Umbenennen allein
hat den Datalake nie mitkorrigiert") — ein wegen der fehlenden Pi-RTC nachtraeglich
umbenanntes CAN-Log verschwindet unter seinem alten Dateinamen aus dem Scan und wird
jetzt automatisch aus der DB entfernt, statt bis zum naechsten (zufaelligen) vollen
Rebuild mit falschem Zeitstempel stehen zu bleiben. Das Pi-Uhr-Problem selbst (keine
RTC, Umbenennung per Kreuzkorrelation bleibt noetig) ist davon unberuehrt — nur die
Nebenwirkung im Datalake ist jetzt strukturell abgesichert statt zufaellig.

Verifiziert: `--full`-Lauf mit neuem Schema liefert exakt dieselben 139 Logs /
119.907.023 Messwerte wie die letzte alte Full-Rebuild-Version (Stichprobenvergleich
Summe/Anzahl pro log_id+channel, Abweichungen nur im Bereich 1e-10 durch andere
Summierungsreihenfolge in DuckDB). Ein direkt folgender Lauf ohne Quelländerungen:
2s statt 13min. `--full` bleibt als manueller Fluchtweg nach Mapping-Aenderungen.

## KnockingRetard-PID gefunden: DID 0x03EC, per Korrelation gegen den Y-Splitter-Log identifiziert (2026-09-20)

Fortsetzung von gestern ("ECU begrenzt im 3. Gang..."): Nutzer fragte `KnockRetard` (Car
Scanner nennt den Kanal `KNOCKR`) am Abend des 19.09. per Handy-OBD-App ab und wiederholte
den Drehzahl-Max-Test (Log `2026-09-19 233619`, kein begleitendes CAN-Log). Beim Sichten der
neuen Logs im Datalake fiel auf, dass `KNOCKR` auch in einem FRÜHEREN Log desselben Tages
steckt: `2026-09-19 163857` (dlg, ~16:38-16:55 lokal) — und dafür existiert sehr wohl ein
zeitgleiches Y-Splitter-CAN-Log, `candump-2026-09-19_163755`. Genau die Konstellation, die
gestern als Plan für "sobald ein Log mit CAN-Pairing da ist" festgehalten wurde.

**Vorgehen:** `obd_from_can.py`s `decode_obd_traffic()`/`extract_did_series()` auf das CAN-Log
angewandt, alle im Log vorkommenden Mode-1/22-Antworten (0x44, 0x11, 0x0D, 0x10, 0x62, 0x0E,
0x42, sowie zwei bis dahin unbenannte Mode-22-DIDs `F42F`/`03EC`) per `merge_asof`
(Toleranz 2s) gegen die zeitgleichen `KNOCKR`-Werte aus dem dlg gemappt (dabei den bekannten
dlg-UTC-Mislabeling-Bug beachtet: dlg-`timestamp_local` ist tatsaechlich UTC, +2h fuer den
Vergleich mit der CAN-Log-Uhr). `F42F` fiel schnell raus (bereits als `FLI`/Tankfuellstand
bekannt, r=0,15, reiner Zufallstreffer). **`03EC` (Mode 0x22, PCM-Header 0x7E0/0x7E8, 2 Byte)
korreliert r=-0,857 (unsigned) bzw. r=+0,979 nach Vorzeichenkorrektur.** Formel
`signed_int16(raw)/512` trifft **73% der 3568 App-Werte bitgenau** (Rest ist
Zeitstempel-Jitter beim 2s-Nearest-Match, keine Formelabweichung), R²=0,958 im
Least-Squares-Fit. Bestätigt damit auch die gestrige Websuche: `KnockRetard` ist keine
SAE-J1979-Mode-1-PID, sondern ein herstellerspezifisches Mode-22-UDS-DID.

**Vorzeichen weiterhin ungeklärt** (Werte in den Daten fast ausschließlich ≤0, für einen
"Retard" an sich unerwartet, siehe gestriger Eintrag) — hier unveraendert wie von der App
gemeldet übernommen, keine Umkehrung vorgenommen ohne physikalische Bestätigung.

**Umgesetzt:**
- `scripts/tpms_poller.py`: neue Konstante `UDS_FAST_PIDS = {0x03EC: (...)}`, neue Funktion
  `poll_knock_fast()`, in der Hauptschleife zusammen mit `poll_obd1_fast()` (Lambda+
  Drosselklappe) ungebremst jede Runde abgefragt — selbe Begründung wie gestern: für eine
  Klopf-/Limiter-Analyse sind seltene Samples wertlos. Test ergänzt (`test_tpms_poller.py`,
  mit echten exakten Rohwert/App-Wert-Paaren aus genau diesem Log), lokal grün. Per `scp` auf
  den Pi deployt und mit dem venv-Python kompiliert geprüft (Dienst lief beim Deploy nicht).
- `scripts/can_log_parser.py`: `OBD_CHANNELS` um `("mode22", 0x03EC): ("KnockRetard_OBD", ...)`
  ergänzt — damit bekommt JEDES künftige CAN-Log (auch ohne Handy/dlg) automatisch einen
  `KnockRetard_OBD`-Kanal, sobald `tpms_poller.py` die DID pollt oder ein Y-Splitter-Handy sie
  abfragt.
- `scripts/build_datalake.py`: `NAME_ALIASES["KnockRetard_OBD"] = ("KnockRetard_CAN", "°")`,
  `SCHEMA_VERSION` 1→2 hochgezaehlt (Mapping-Aenderung, siehe Docstring-Konvention weiter
  oben) — erzwingt einen Re-Ingest aller 139 Logs, damit der neue Kanal auch rückwirkend für
  bereits vorhandene CAN-Logs berechnet wird (die allermeisten davon werden leer sein, da
  `tpms_poller.py` die DID vor heute nie abgefragt hat und die Handy-App sie nur in den 2
  Logs vom 19.09. abends/nachmittags abgefragt hat).
- `scripts/can_find_native_counterpart.py`: `OBD_REFS["KnockRetard"]` ergänzt, für künftige
  Cross-Checks/Sweeps im selben Werkzeug wie die übrigen bekannten OBD-Referenzen.

**Damit ist die von gestern offene Frage geklärt:** wir können Klopfen (bzw. das, was diese
DID tatsächlich meldet) jetzt sowohl live auf dem Pi (schnelle Poll-Gruppe) als auch
rückwirkend aus jedem CAN-Log erfassen. Offen bleibt die physikalische Interpretation des
Vorzeichens sowie erneute Bestätigung an einem zweiten, unabhängigen Log (bisher nur an
einem einzigen Y-Splitter-Log verifiziert).

## Viertes No-RTC-Vorkommnis: candump-2026-09-19_165600 war in Wahrheit der Abend-Y-Splitter-Log (2026-09-20)

Nutzer fragte nach den WOT-Zügen in den letzten beiden Logs vom 19.09. abends. Bei der
Gelegenheit fiel auf, dass laut Nutzer eigentlich zu BEIDEN dlg-Sessions (`163857` nachmittags,
`233619` abends) ein CAN-Log existieren sollte — vorhanden war aber nur eins (`163755`,
nachmittags). Erste Diagnose (Journal-Check, `uptime -s`) hatte fälschlich nahegelegt, der
CAN-Adapter sei abends schlicht nicht angeschlossen gewesen. **Nutzer widersprach: er hat den
Pi um 16:56 selbst vom Strom getrennt** — die Root-Cause ist damit klar: `overlayroot` setzt
bei jedem Boot den kompletten Root-Zustand zurück (inkl. Journal), meine "kein Reboot
zwischen 17:12 und 00:27"-Schlussfolgerung war deshalb wertlos, nicht weil sie falsch
argumentiert war, sondern weil die Prämisse (Journal-Kontinuität beweist Boot-Kontinuität)
auf diesem Pi nicht gilt.

**Test wie gefordert:** `candump-2026-09-19_165600.log` (bis dahin als 16:56–17:12 Uhr
gelabelt) gegen `KNOCKR` aus dem dlg `2026-09-19 233619` per Kreuzkorrelation geprüft
(`obd_from_can.py`, DID 0x03EC, gleiche Methode wie beim gestrigen PID-Fund, diesmal aber
ohne Zeit-Annahme — Offset per Sliding-Window-Suche über VehicleSpeed UND per bitgenauem
KnockRetard-Formel-Treffer bestimmt statt angenommen). **Eindeutiges Ergebnis:** bei Offset
+23916s (6h38min36s) treffen 1653/2034 KnockRetard-Werte (81%) bitgenau, r=0,997 — sogar
besser als beim ursprünglichen Fund gestern. Die echte Startzeit dieses Logs ist **23:34:36
Uhr**, nicht 16:56 — es ist der fehlende Y-Splitter-Log für den Abendtest.

**Vierter dokumentierter Fall des No-RTC-Bugs** (nach den beiden vom 09-14 und dem vom
09-15/171047, siehe `mx5_can_bus_logging`-Memory) — und ein neuer Unterfall: bisher wurde der
Bug immer über eine Diskrepanz zwischen Dateiname und internem Frame-Zeitstempel erkannt
(`log_start_epoch()` fängt genau das ab). Hier stimmten Dateiname UND Frame-Zeitstempel
überein — beide sind unter derselben falschen, nie synchronisierten Uhr entstanden. Diese
Klasse von Fehler ist strukturell NUR über einen externen Abgleich (hier: der dlg mit
GPS/Handy-Uhr) auffindbar, nicht automatisch.

**Korrektur durchgeführt:**
- `data/can/candump-2026-09-19_165600.log[.gz]` → `candump-2026-09-19_233436.log[.gz]`
  umbenannt (lokal und auf dem Pi), stale `_decoded.csv` gelöscht und unter neuem Namen
  frisch generiert (Inhalt unverändert, nur Dateiname).
- `data/can_gps_pairs.json`: Eintrag auf den neuen Dateinamen nachgezogen (sonst hätte
  `build_datalake.py` das Log als "Log oder decoded.csv fehlt" übersprungen).
- Datalake neu gebaut (normaler inkrementeller Lauf reicht — `log_start_epoch()` erkennt die
  jetzt >60s-Abweichung zwischen [korrigiertem] Dateinamen und Frame-Zeitstempeln automatisch
  und gewinnt zugunsten des Dateinamens, exakt wie im Docstring beschrieben). Alter
  `log_id` `candump-2026-09-19_165600` automatisch entfernt, neuer `candump-2026-09-19_233436`
  mit korrektem `start_time_local=2026-09-19 23:34:36` und `KnockRetard_CAN` (2034 Werte)
  bestätigt.

**Bonus: der dritte WOT-Zug lässt sich jetzt mit echten CAN-Daten statt Speed-Modell prüfen**
(t=265–276s im korrigierten Log). Peak-RPM **7269 U/min bei t=273,95s** (nicht ~7930 wie das
Speed-Modell gestern schätzte — ~9% Modellfehler, vermutlich Phone-GPS-Speed-Ungenauigkeit
bei dem Tempo). Echtes `APP` (Gaspedal) fällt exakt bei t=273,81s von 100%→0% — der Fahrer hat
selbst das Gas rausgenommen, BEVOR die Drehzahl ihren Peak erreichte. `Gear_CAN`/
`MT_Gear_Status` springen 3→0(Neutral)→4, `LambdaCommanded_CAN` springt kurz auf den
Schubabschaltungs-Sentinel (1,999969), `FuelCut_CAN` wird kurz aktiv — die vollständige,
saubere Schaltvorgangs-Signatur, keine vorgelagerte Drehmoment-/Drosselklappen-Unterbrechung
wie in den beiden anderen Zügen. **Interpretation:** dieser Zug zeigt einen normalen
Fahrerschaltvorgang bei 7269 U/min, kein ECU-Eingriff — der Fahrer hat hier selbst knapp
unterhalb der Zone geschaltet, in der `150438`/`163857` den echten Limiter-Cut zeigten
(~7150–7300 U/min). Kein Widerspruch zum gestrigen Fund, sondern zusätzliche Bestätigung
derselben Zone aus einer dritten, unabhängigen Quelle — diesmal mit echtem statt
modelliertem RPM.

## Pipeline warnt jetzt beim Download vor ungesyncter Pi-Uhr (2026-09-20)

Nutzer fragte nach einem Erkennungsweg fürs No-RTC-Problem, mit dem Ziel, es "beim Download
sichtbar" zu machen. Beim Nachschauen stellte sich heraus: **die Erkennung existiert schon**,
seit dem 15.09. (`session_logger.py`, `restore_clock()`/`write_clock_marker()`) — bei jedem
neuen candump-Start prüft der Pi `timedatectl show -p NTPSynchronized`, versucht bei fehlendem
NTP eine Bestenfalls-Korrektur über den zuletzt gespeicherten Zeitstempel (`last_known_time`)
und schreibt daneben `clockstate-<Datum>-<Zeit>.txt` mit dem Ergebnis. Für den gestrigen Fall
(`candump-2026-09-19_165600`→`_233436`) existiert genau so ein Marker, mit exakt der
richtigen Warnung ("ACHTUNG: der Anker stammt vom Ende der letzten Fahrt..."). **Es fehlte
nur die letzte Meile:** die Pipeline hat diese Marker nie heruntergeladen oder ausgewertet.

Zwischenzeitlich am Pi selbst nachvollzogen, WARUM Boot-basierte "kein Reboot"-Schlüsse
generell heikel sind: `who -b` zeigt für den aktuellen Boot "2026-09-13", `journalctl
--list-boots` sogar "2026-04-27" als First-Entry — beide schreiben ihren Zeitstempel einmalig
beim Ereignis und aktualisieren ihn nie retroaktiv, selbst nachdem NTP die Uhr längst korrigiert
hat. Nur `uptime -s` (aus monotoner Boot-Zeit + aktueller korrigierter Wanduhr live berechnet)
ist verlässlich. Kein neuer Fund, aber eine gute Illustration dafür, warum ein Marker, der
GENAU beim fraglichen Ereignis geschrieben wird (wie `clockstate-*.txt`), jeder nachträglichen
Rekonstruktion überlegen ist.

**Umgesetzt in `scripts/run_daily_pipeline.py`** (Nutzer-Entscheidung: einmaliger Check beim
Log-Start reicht, nur eine Warnung nötig, Hook bleibt im `session_logger.py`):
- `sync_can_logs_from_pi()` holt jetzt zusätzlich alle neuen `clockstate-*.txt` vom Pi (gleicher
  `find`/`scp`-Mechanismus wie für die CAN-Logs selbst, kein neuer Transportweg).
- Neue Funktion `_clockstate_warning(log_name)`: liest den zum Log gehörigen Marker (Name aus
  Zeitstempel im Dateinamen abgeleitet), gibt `None` zurück wenn `ntp` oder kein Marker
  vorhanden (ältere Logs vor 15.09.), sonst eine Warnung mit dem vollen Original-Hinweistext.
- Warnung landet im bestehenden `errors`-Kanal (`(log_name, warning)`) → erscheint automatisch
  als `script_error`-Finding im Report/`projekt-stand.md`, kein neuer Meldeweg nötig.
- Tests ergänzt (`test_run_daily_pipeline.py`, u.a. mit dem echten `165600`-Marker als
  Beispiel), lokal grün.

**Rückwirkend gegen alle 22 bisher existierenden Marker laufen lassen (Bootstrap, einmalig
per Hand synct):** Überraschung — **19 von 22 Logs (09-16 bis 09-19) sind als "korrigiert"
markiert**, nicht nur die eine bekannt falsche (`233436`). Das ist kein Fehlalarm im Sinne
von "Bug", sondern das erwartete Verhalten der bestehenden Logik: `restore_clock()` läuft
NUR EINMAL pro `session_logger.py`-Prozessstart (= pro Boot), nicht pro neuem Log. Holt sich
das Netz später im selben Boot doch noch (z.B. auf dem Schreibtisch), kann die tatsächliche
Uhr für spätere Logs desselben Boots trotzdem stimmen (wie bei `163755`, per KnockRetard
bitgenau OHNE Offset bestätigt) — der Marker bleibt aber "korrigiert", weil er nie erneut
geprüft wird. Der Marker ist also bewusst konservativ (lieber zu oft warnen als einen echten
Fall verpassen) — passt zum Nutzerwunsch "nur warnen, nicht blockieren".

## ECU-Soft-Limiter: 5 Eingriffe in den letzten beiden Logs vom 19.09. bestätigt, Klopfen und Radschlupf ausgeschlossen, Live-Erkennung im Dash (2026-09-20)

Nutzer fragte gezielt nach Limiter-Events in den letzten beiden Logs vom 19.09. (`163857`
nachmittags, `233619` abends) — mit dem Hinweis, dass der Eingriff auch schon vor 7500 U/min
ansetzen kann (siehe "ECU begrenzt im 3. Gang…" weiter oben). Beide `.dlg`-Logs selbst haben
diesmal **keinen Drehzahlkanal** (Handy-App hat kein RPM geloggt) — ausgewertet über die
zeitgleichen CAN-Logs (`candump-2026-09-19_163755`/`_233436`), die `EngineRPM` echt und
hochauflösend (~90 Hz) liefern, plus `APP`, `ThrottlePosition_CAN` (= `ETC_ACT`, aus der
OBD-Mode-1-PID 0x11, nicht Broadcast), `EnginePercentTorque_CAN`, `Gear_CAN`.

**Kriterium für "echter Eingriff" statt "nur hohe Drehzahl":** Pedal (`APP`) bleibt bei 100%,
aber die ECU macht die Drosselklappe trotzdem selbst zu — das unterscheidet einen ECU-Cut von
einem normalen, fahrerinitiierten Schaltvorgang (dort fällt `APP` VOR dem RPM-Peak).

**7 Volllast-Züge gefunden (RPM>6800-Cluster), 5 davon echte Eingriffe:**

| Zeit | Log | Gang | Peak-RPM | Befund |
|---|---|---|---|---|
| 16:45:12 | 163755 | 3 | 7273 | ECU-Eingriff, `ETC_ACT` 92°→48° ab ~7215 U/min |
| 16:45:58 | 163755 | 3 | 7281 | ECU-Eingriff, 92°→47° ab ~7205 U/min |
| 16:52:03 | 163755 | 2 | 7439 | ECU-Eingriff, 92°→~24° ab ~7357 U/min |
| 16:53:34 | 163755 | 2 | 7429 | ECU-Eingriff, 92°→29° ab ~7355 U/min |
| 23:39:10 | 233436 | 3 | 7215 | **kein** Eingriff — `APP` fällt selbst schon bei 6897 U/min |
| 23:40:36 | 233436 | 4 | 7297 | **kein** Eingriff — `ETC_ACT` bleibt konstant 92°, reiner Fahrerschaltvorgang |
| 23:45:07 | 233436 | 3 | 7307 | ECU-Eingriff, 92°→37° ab ~7271 U/min bei vollem Pedal |

Bei allen 5 Eingriffen fällt `EnginePercentTorque_CAN` synchron mit `ETC_ACT` (z.B. 91%→80%→
…→0% bei Event 1), `FuelCut_CAN` wird kurz danach aktiv — aber `FuelCut_CAN` feuert auch bei
den 2 Nicht-Eingriffen (normale Schubabschaltung beim Lupfen), taugt also NICHT als
Unterscheidungsmerkmal, nur `APP` vs. `ETC_ACT` tut das.

**Klopfen als Auslöser geprüft und erneut verworfen:** `KnockRetard_CAN` wurde für alle 5
Zeitfenster gezogen. Bei 3 der 5 (437s/483s/631s) laufen die Werte bis zum Cut sanft im
üblichen Nahe-Null-Band (0…0,15) und fallen exakt am Cut auf 0,000000 (eher ein
Reset-Artefakt während der Schubabschaltung als ein echtes Klopfsignal). Bei den anderen 2
(848s/939s, beide Gang 2) liegt im Cut-Fenster gar kein Messwert vor (Datenlücke). Die
tatsächlichen Ausreißer im Kanal (bis −3,0 in `163755`, bis −3,5 in `233436`) liegen bei
völlig anderen Zeitpunkten (t≈571-573s, t≈103s bzw. t≈494-540s), mit keinem der 5
Limiter-Momente überlappend. Deckt sich mit dem alten Befund an Log `150438`
("Klopfen als Auslöser nicht belegbar").

**Radschlupf/Traktionskontrolle als Auslöser geprüft und verworfen:** max. Spread zwischen
den 4 `WheelSpeed_CAN`-Kanälen bei allen 5 Events zwischen 1,35 und 2,27 km/h (nahe am Peak
±1s sogar noch enger). Zum Vergleich: der dokumentierte Rauschboden zwischen denselben 4
Kanälen liegt bei bis zu 4,5 km/h — SELBST bei unbeschleunigter Geradeausfahrt (siehe
`docs/logs/projekt-stand.md`, Abschnitt "Bonus-Check: Radschlupf-Kandidaten"). Alle 5 Events
liegen klar darunter. `ABS_Active_CAN` und `DSC_Status_CAN` sind bei allen 5 durchgängig 0.
Einschränkung: `WheelSpeed_CAN_1-4` sind laut derselben Quelle nicht sicher Achse/Seite
zugeordnet — für die Ja/Nein-Frage "gibt es überhaupt Schlupf" spielt das aber keine Rolle.

**Fazit: der tatsächliche Auslöser des Soft-Limiters bleibt offen.** Weder Klopfen noch
Traktionsverlust erklären ihn. Auffällig: die Cut-Schwelle ist gangabhängig (Gang 2
~7350-7440 U/min, Gang 3 ~7200-7310 U/min) — spricht eher gegen einen simplen festen
RPM-Trigger, eventuell spielt die höhere RPM-Anstiegsrate im niedrigeren Gang (mehr
Drehmomentwandlung) eine Rolle (ECU triggert ggf. auf denselben Schwellwert, aber der
Ist-Wert schießt in Gang 2 zwischen Erkennung und wirksamer Drosselklappenreaktion weiter
drüber hinaus).

### Live-Erkennung im Renncockpit (`dash_gui.py`)

Nutzer wollte eine Live-Warnung: Shiftlight-Reihe soll bei Erreichen des Zustands schnell
blau blitzen. Bedingungen (vom Nutzer frei definiert, an die obige Signatur angelehnt):
RPM>7000, `APP`≥99% ("voll"), `ETC_ACT`<90 (Drosselklappe merklich unter dem Vollgas-Maximum
von 92°).

**Alle drei Kanäle waren schon live vorhanden, ohne neues Polling** — erst fälschlich
angenommen, `ETC_ACT` sei mangels laufendem `tpms_poller.py` nicht verfügbar (nur
`can_backend.py`+`dash_gui.py` stehen in `scripts/pi-config/autostart`). Nutzer korrigierte:
`session_logger.py` (über `can-logger.service`, systemd-getriggert bei `can0`) startet
`tpms_poller.py` bei jeder Fahrt selbst als Subprozess mit — dessen ungegatete Fast-Gruppe
(`poll_obd1_fast`, PID 0x11) sendet die `ETC_ACT`-Anfragen aktiv auf den Bus, `can_backend.py`
deckt die Antworten passiv über `_OBD1_PIDS` ab (Snapshot-Key
`"2024:_ThrottlePosition_pct_derived"`, 0x7E8=2024) — bisher nur nie für irgendein Dash-Feld
genutzt. Details zur laufenden Prozesskette: `docs/status/pi-runtime-state.md`.

**Umsetzung** (`scripts/dash_gui.py`):
- Neue Konstanten `LIMITER_RPM_MIN=7000`, `LIMITER_APP_MIN=99`, `LIMITER_ETC_MAX=90`,
  `LIMITER_BLINK_HZ=8`.
- `_is_limiter_active(rpm, app, etc)` (reine Funktion) und `_blink_on(t, hz)` (Zeit-basierter
  Blink-Toggle, kein Extra-Timer nötig — `refresh()` läuft ohnehin mit `DRIVE_REFRESH_HZ=30`).
- `ShiftLightRow.update()` bekommt neuen `limiter_active`-Parameter: bei Treffer werden alle
  16 LEDs im Blink-Takt komplett blau statt in der normalen RPM-Zonenfarbe gesetzt.
- `DriveScreen.refresh()` berechnet `limiter_active` aus den schon vorhandenen
  Snapshot-Werten (`514:EngineRPM`, `514:APP_Accelerator_Pedal_Position`,
  `2024:_ThrottlePosition_pct_derived`) und reicht es durch.
- Tests ergänzt (`test_dash_gui.py`: Bedingungslogik + Blink-Toggle) — lokal nicht lauffähig
  in dieser Sandbox (Kivy scheitert an GLX, `BadValue X_GLXCreateContext`, auch für ein
  triviales leeres Kivy-App — Sandbox-Limitierung, kein Code-Bug).

**Deploy auf den Pi:** `dash_gui.py`+`test_dash_gui.py` per `scp` kopiert, mit dem
venv-Python auf Kompilierbarkeit geprüft (`py_compile`, OK), `dash_gui.py`-Prozess einzeln
beendet und mit denselben Env-Variablen wie im Autostart (`DISPLAY=:0
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 MX5_FULLSCREEN=1`) über `setsid`
neu gestartet (überlebt das Ende der SSH-Session). Log zeigt sauberen Neustart ("Start
application main loop"), vom Nutzer bei der nächsten Sichtprüfung als "perfekt umgesetzt"
bestätigt. `can_backend.py` blieb unangetastet (keine Änderung daran).

## Vollständiges Feld-Clustering über alle Rohlogs (2026-09-20)

Auf Nutzerwunsch `scripts/can_field_segmentation.py` (READ-Algorithmus, referenzfrei) über
**alle 32 Rohlogs ≥2MB** laufen lassen (statt wie bisher nur stichprobenartig einzelne Logs) und
JEDE der 151 in der erweiterten DBC referenzierten Botschaften in drei Eimer sortiert: **bereits
bekannt** (44 Botschaften, mind. 1 DBC-Signal deckt einen Teil ab), **statisch & unbelegt** (92
Botschaften, in jedem Log konstant, kein Hebel ohne Referenzereignis) und **dynamisch &
unbelegt** (74 Botschaften, davon 36 komplett unbelegte `BO_` und 38 mit Restbytes neben schon
bekannten Signalen). 34 Botschaften sind bekannte OBD2/UDS-Diagnoseheader (Protokoll, keine
Broadcast-Nutzdaten) und wurden aus der Wertung genommen. 43 Botschaften kamen in keinem
ausgewerteten Log mit ≥200 Frames vor (davon 41 OBD2-Header ohne Verkehr plus 2 echte
Bus-IDs — u.a. die MRCC-Spurhalte-Gruppe 0x361-0x366 und die TPMS-Antwort 0x728, letztere
erwartbar wegen ihres 120s-Poll-Intervalls).

Ergebnis kuratiert und committet in
[`data/can/can_field_clustering_2026-09-20.md`](../../data/can/can_field_clustering_2026-09-20.md)
(volle Tabellen aller drei Cluster inkl. Bit-Lagen, Wertebereichen und Log-Robustheit je
Kandidatenfeld) — die Rohdaten (`results/can_field_segmentation*.csv`) bleiben wie üblich
lokal/nicht im Repo, per Skript jederzeit reproduzierbar (~25s für das größte Log).

**Bemerkenswerte Cross-Referenzen zu offenen Punkten aus `docs/status/can-bus.md`:**
- `0x086` (EPAS, Lenkwinkel) — das dort als "Byte4-5 bleibt unidentifiziert" vermerkte Feld hat
  jetzt konkrete Kandidaten: ein über alle 32 Logs robustes 8-Bit-Feld bei Bit 50 (Wert 0-255)
  sowie zwei 4-Bit-Zähler bei Bit 17 und Bit 46.
- `0x0FD` (u.a. `FuelCut`/MAP/Gang) — mehrere robuste FLAG-Kandidaten (Bit 14, 23, 46, 58) und ein
  3-Bit-Feld (Bit 20, Wert 0-7), naheliegend für den vermuteten `TM_GEST`-Bitmask-Kandidaten.
- `0x340`/`0x08A`/`0x45A` (HS_RCM, HS_DCDC, HS_BCMM) sind komplett unbelegte Botschaften mit
  mehreren über 25+/32 Logs robusten, mehrbittigen PHYSICAL-Feldern — aussichtsreichste
  Kandidaten für einen künftigen `--correlate`-Lauf gegen die vorhandenen validierten Anker.

Kein neues Signal in dieser Session final identifiziert (reine Bestandsaufnahme/Priorisierung),
aber die Grundlage für die nächsten gezielten `can_bitsearch.py`/`can_re_toolkit.py`-Läufe.

## Cluster-C-Kandidaten gegen den bekannten Fahrtverlauf geraten + validiert (2026-09-20)

Direkte Folgesession zum obigen Feld-Clustering: `scripts/can_byte_search.py::ANCHOR_SIGNALS`/
`KNOWN_DIDS`/`KNOWN_MODE1_PIDS` um alle seit dem letzten Ausbau (2026-09-15) gefundenen Signale
erweitert (`ABS_Active`, `DSC_Status`, `MT_Gear_Actual`, `FuelCut`, `AmbientTemp`,
`SteeringAngle_EPAS`, `YawRate_related`, `KnockRetard`-DID) sowie fünf neue **abgeleitete
Ereignis-Anker** in `extract_anchors()` ergänzt (`PROXY_gear_shift`, `PROXY_standstill`,
`PROXY_braking`, `PROXY_wot_active`, `PROXY_limiter_active`) — letzterer reproduziert
`dash_gui.py::_is_limiter_active()`s Schwellwerte direkt auf den rohen Log-Ankern und wurde
gegen die beiden vom ECU-Soft-Limiter-Fund bekannten ("ECU-Soft-Limiter…") Logs verifiziert:
schlägt exakt dort an (0,56% bzw. 0,15% der Frames), Null in allen anderen Stichproben-Logs.

**Wichtiger Fund dabei:** die Mode-1-PID 0x11 (Drosselklappenstellung, seit 2026-09-19 von
`tpms_poller.py` selbst in JEDEM Log gepollt, `raw*100/255` -> `_ThrottlePosition_pct_derived`)
fehlte bisher komplett in `can_byte_search.py::KNOWN_MODE1_PIDS` — nur der seltene Mode-22-DID
`0x093C` (nur bei aktivem Phone-Y-Splitter) war als "ETC_ACT"-Anker bekannt. Jetzt ergänzt.

**`--correlate`-Batch-Lauf über alle 32 Logs** (`can_field_segmentation.py --correlate`,
Ergebnis wie ueblich in `results/can_field_segmentation_consolidated.csv`, nicht im Repo):
205 Kandidatenfelder mit mindestens einem Anker-Treffer, davon 119 mit `hit_logs>=2` UND
`r_min>=0.6`. Die Selbstkonsistenz-Probe fiel positiv aus: alle bereits bekannten Signale
(WheelSpeed, VehicleSpeed, EngineRPM, YawRate, SteeringAngle_EPAS, ...) finden sich unter den
Top-Treffern mit r≈1,0 gegen sich selbst wieder — die Pipeline misst, was sie messen soll.

**Zwei Kandidaten stichprobenartig nach der vollen Methodik geprüft (can_bitsearch.py + manuelle
Cross-Log-Regression, NICHT nur der Fenster-r aus dem Batch-Lauf):**

1. **`0x0FD` Bit 20+3 (Wert 0-7) vs. `MT_Gear_Actual`, r=1,000 über 21/25 Logs — KORREKTUR
   2026-09-20 (Folgesession): war KEIN Falschpositiv, sondern schlicht `MT_Gear_Actual` selbst,
   nur mit falscher Coverage-Zuordnung.** Die ursprüngliche Gegenprobe unten verglich das
   Kandidatenfeld gegen eine per Hand aus der DBC-Bitnummer "19|3@0+" abgeleitete Referenz an
   Bit 17-19 — das war falsch. `MT_Gear_Actual`s TATSÄCHLICH von cantools dekodierte Bits sind
   **20-22**, exakt identisch mit dem "neuen" Kandidatenfeld. Ursache: ein echter Bug in
   `can_opendbc_crosscheck.py::signal_bit_indices()` (siehe eigener Abschnitt unten,
   "Bit-Indizierungs-Bug…") — die Funktion gab bei nicht byte-ausgerichteten Signalen die
   rohen DBC-eigenen Bitnummern zurück, statt sie in die sequenzielle 0-63-MSB-first-Zählung
   umzurechnen, die `can_field_segmentation.py`s eigene Bit-Matrix nutzt. Dadurch hielt
   `our_bit_owner()` `MT_Gear_Actual`s wahre Bits (20-22) faelschlich fuer "unbelegt" und listete
   sie im Feld-Clustering als neuen Cluster-C-Kandidaten - der `--correlate`-Lauf fand dann
   folgerichtig eine perfekte Korrelation, weil es buchstaeblich dasselbe Signal war. **Die
   damalige "Ganz-Log-Gegenprobe zeigt r≈0,0006"-Beobachtung war real, bezog sich aber auf den
   FALSCHEN Referenzbereich (Bit 17-19, ein anderes, zufaelliges Datenfeld) und ist damit
   hinfaellig.** Kein neuer TM_GEST-Fund, aber auch keine Widerlegung der TM_GEST-Hypothese -
   die steht weiterhin offen, jetzt mit korrekter Bit-Buchhaltung erneut zu pruefen.
2. **`0x200` Bit 32-47 (16 Bit, Byte 4-5) vs. `ActualEnginePercentTorque` (0x167) — BESTÄTIGT,
   real aber noch nicht kalibriert.** Ganz-Log-Regression über 4 unabhängige Logs: r=0,62-0,82,
   Steigung 2,4-3,8 pro %-Punkt, Offset ~32738-32757 (alle vier klar von 0 verschieden, aber
   nicht identisch - kein sauberer linearer Fit, eher eine reale aber nichtlineare/RPM-
   modulierte Beziehung, ähnlich wie `EngineLoad_related_maybe` im selben Byte-Bereich der
   Botschaft, aber nachweislich ein ANDERES Feld, Bits 32-47 statt 0-15, keine Überlappung).
   Als `EngineTorque_related_maybe` (0x200, Bits 39|16@0+ motorola) in die Master-DBC
   eingetragen, Rohwert-Durchreichung ohne Formel (wie `EngineRPM_related_3_maybe`) - Skala/
   Einheit/genaue physikalische Bedeutung bleiben offen für eine künftige Session.
3. **`0x200` Bit 16-31 (16 Bit, Byte 2-3)** — beim Nachprüfen der Nachbar-Botschaft auffällig
   negativ mit `EngineRPM` korreliert (r=-0,50 bis -0,55 über 2 Logs), NICHT mit Drehmoment.
   Nicht in die DBC übernommen (zu wenig geprüft), aber als offener Kandidat vermerkt.
4. **`0x082` Bit 49+9 (Wert 0-419) vs. `OBD_STEER_SPD_EPS` — BESTÄTIGT.** Ganz-Log-Regression
   über alle 4 Logs mit dieser DID: r=0,978-0,995, Steigung konstant ≈2,0-2,05, Offset ≈0-0,25
   in JEDEM der 4 Logs (deutlich saubererer, konsistenterer Fit als der Drehmoment-Kandidat
   oben) - praktisch `feld = 2·STEER_SPD_EPS_raw`. Die längere Alternative (Bit 49+15) ist ein
   Over-Wide-Read (Parsimonie-Regel: 9 Bit gewinnt). Physikalisch plausibel: Lenkrad-Drehrate
   direkt neben dem bekannten `Steering_Wheel_Absolute_Angle` in derselben SSU-Botschaft (0x082,
   HS_SSU) - vermutlich eine SSU-eigene, feiner aufgelöste Zweitmessung derselben Größe wie das
   EPS-Modul. Physikalische Einheit weiterhin offen (auch `STEER_SPD_EPS` selbst hat noch kein
   bestätigtes deg/s, siehe `docs/logs/can-bus-status.md` Zeile zu "EPS DID 0x3301"). Als
   `SteeringWheelSpeed_related` (0x082, Bit 54|9@0+ motorola) in die Master-DBC eingetragen,
   Rohwert-Durchreichung ohne Formel.

### Bit-Indizierungs-Bug in `signal_bit_indices()` gefunden und behoben (2026-09-20)

Beim Verifizieren von Fund 1 oben fiel auf: `can_opendbc_crosscheck.py::signal_bit_indices()`
(zentraler Helfer für JEDE "covered"-Prüfung im Projekt - genutzt von
`can_field_segmentation.py`, `can_event_bit_diff.py`, `can_find_native_counterpart.py` und
`can_opendbc_crosscheck.py` selbst) gab für big-endian-Signale, die NICHT eine volle
Byte-/Mehrbyte-Spanne belegen, die falschen Bitnummern zurück. Die Funktion reichte die
DBC-eigene (Motorola-)Bitnummerierung unverändert durch, obwohl sie als "sequenzielle
0-63-MSB-first-Nummerierung" (dieselbe Konvention wie `can_field_segmentation.py`s
`np.unpackbits`-Bit-Matrix) deklariert und genutzt wurde - beide Zählweisen sind innerhalb eines
Bytes GESPIEGELT zueinander und stimmen nur zufällig überein, wenn ein Signal genau ein
vollständiges Byte (oder ein volles Vielfaches davon) belegt.

**Belegt per direktem cantools-Dekodier-Test gegen echte Logs** (nicht nur Bit-Rechnung): z.B.
`MT_Gear_Actual` (DBC `19|3@0+`) dekodiert TATSÄCHLICH Bit 20-22, die alte Funktion meldete
17-19; `MT_Gear_Recommend` (`13|3@0+`) dekodiert 10-12, gemeldet wurden 11-13. Volle Bytes/
Bytepaare (MAP, `EngineLoad_related_maybe`, `BrakePressure`, `YawRate_related`, ...) waren NICHT
betroffen (Zufallsübereinstimmung bei Byte-Ausrichtung). **Tragweite:** jede `_maybe`/`_related`-
Einstufung und jede "covered"-Markierung im Feld-Clustering vom 2026-09-20 (voriger Abschnitt)
für ein NICHT byte-ausgerichtetes Sub-Byte-Signal (die meisten Flags/kleinen Enums der DBC) kann
betroffen sein - sowohl falsch als "unbelegt" gemeldete bereits bekannte Bits (wie hier bei
`MT_Gear_Actual`) als auch umgekehrt faelschlich als "belegt" ausgeschlossene, tatsaechlich
unbekannte Bits an der vom Bug angenommenen (falschen) Stelle.

**Fix:** `signal_bit_indices()` rechnet die DBC-Traversierung jetzt bitweise in die sequenzielle
Nummer zurueck (`seq = 8*(dbc//8) + (7 - dbc%8)`, dieselbe Formel ist ihre eigene Umkehrung).
Gegen 7 unabhaengige Ground-Truth-Faelle verifiziert (volles Byte, volles Bytepaar, 2
Bytegrenzen-kreuzende und 2 NICHT kreuzende Sub-Byte-Faelle, je per echtem cantools-Decode
gegen einen Log geprueft, nicht nur Bit-Arithmetik). Zwei Regressionstests in
`can_opendbc_crosscheck.py::self_test()` ergaenzt (`MT_Gear_Actual`, `SteeringWheelSpeed_related`).

**Konsequenz fuer die Cluster-B/C-Listen vom Vortag:** `can_field_segmentation.py --correlate`
mit dem gefixten Helfer erneut über alle 32 Logs laufen lassen (Ergebnis siehe unten/naechster
Abschnitt) - die Kandidatenliste in `data/can/can_field_clustering_2026-09-20.md` war mit dem
Bug erstellt und kann vereinzelt falsche Cluster-B/C-Zuordnungen enthalten. Nicht neu
geschrieben (zu aufwaendig), aber mit einem Warnhinweis versehen.

**Nicht mehr im Detail geprüft** (Zeitgrund) - restliche ~13 Kandidaten aus der
`hit_logs>=3 & r_min>=0.6`-Priorität, insbesondere `0x4F7`/`0x415` (beide gegen `DSC_Status`,
DSC/ABS-Statuswort-Umfeld), `0x340` Bit 12 (gegen `AmbientTemp`, Verdacht auf Drift-Artefakt
trotz bestandener Doppelschwelle) und `0x050` Bit 6/61 (instabiler Anker über die Logs - je Log
ein anderer Treffer, starkes Zufallskorrelations-Indiz wie einst bei `0x20A`/`0x200`-Byte4-5).
Volle, jetzt bugfreie Priorisierungsliste nach dem `--correlate`-Rerun reproduzierbar über
`results/can_field_segmentation_consolidated.csv`, gefiltert auf
`covered==False & hit_logs>=2 & r_min>=0.6`. **Ergebnis des Reruns:** 79 unbelegte Felder mit
Anker-Treffer (vorher 86 mit dem Bug) - die Differenz sind genau die durch den Bug erzeugten
Phantomfunde (`0x0FD`/`0x082`), jetzt korrekt als "covered" ausgeschlossen.

## Suche nach einem Datum/Uhrzeit-Kanal fürs No-RTC-Problem (2026-09-21)

Nutzerfrage: gibt es auf dem HS-CAN-Bus einen Datums-/Uhrzeitkanal, der beim wiederkehrenden
No-RTC-Problem des Pi (siehe diverse fruehere Eintraege, zuletzt "Viertes No-RTC-Vorkommnis")
als unabhaengiger Zeitanker helfen koennte? Drei Kandidatenbereiche systematisch geprueft:

1. **`Date`/`Mileage` (0x3D1, HS_CMU_MMmonth)** - bereits vorher bekannt, aber nie auf
   Tauglichkeit geprueft. `Date` aendert sich tatsaechlich (33->32), aber nur EINMAL in den
   ganzen 9 Tagen/34 Logs, und zwar mitten am Vormittag des 16.09. - NICHT an einer
   Kalendertagesgrenze. Kein brauchbares Kalenderdatum.
2. **Alle 41 UDS-artigen Sub-Felder unter `Central_Config_Index` (0x40A)** erneut geprueft, jetzt
   mit 34 statt nur 3 Logs (9 Tage statt 1 Tag Spanne): C000_TOTAL_TIME/BF00_IG_ON_Timer sind
   bestaetigt RELATIVE Zaehler (Betriebszeit/Zuendungsdauer, keine Kalenderzeit). Die restlichen
   34 Sub-Felder (C103/C104, BF01-BF21 ausser BF00) sind ausnahmslos WEITERHIN komplett konstant
   ueber alle 34 Logs - kein verstecktes Datum darunter, die 2026-09-12-Einschaetzung
   ("statische Konfigurationsdaten") haelt.
3. **Systematischer Cluster-B-Rueckblick:** alle Felder durchsucht, die *innerhalb* jedes Logs
   konstant sind (Cluster B aus dem Feld-Clustering vom 20.09.), aber *zwischen* Logs mit
   unterschiedlichem Datum verschiedene Werte zeigen - genau die Signatur eines Tage-/
   Datumszaehlers. **Fund:** `0x3D1` Bit 40-53 (im 16-Bit-Versuch Bit 40-55) fiel nahezu
   perfekt monoton mit dem Kalenderdatum.

**Ergebnis von Punkt 3, nach Verifikation KEIN Datum, sondern ein Distanzzaehler:**
Ganz-Log-Regression gegen `C001_ODO` (0x40A, der bestaetigte Gesamtkilometerstand) ueber ALLE
34 Logs (85.175 Punkte, 578km Spanne 169749-170327km): **exaktes R²=1,000000**, `raw = 173764 -
ODO_km` - ein Restkilometer-bis-naechster-Service-Zaehler (naechster Service bei ~173.764 km,
aktuell ~3.465 km entfernt), KEIN Kalenderdatum. Als `DistanceToService_related` (0x3D1, Bit
47|14@0+ motorola) in die Master-DBC eingetragen.

**Nebenbefund (echter cantools-Fallstrick):** die urspruenglich gefundene 16-Bit-Variante
(Bit 40-55) ueberlappte sich in 2 Bit mit dem bestehenden `Date`-Signal (Bit 54-60) - das brachte
cantools' `decode()` fuer die GESAMTE Botschaft 0x3D1 zum Absturz (`unpacking failed`), sobald
alle drei sich ueberlappenden Signale (`Mileage`, `Date`, neues Signal) gleichzeitig in der DBC
standen. `strict=False` beim Laden verhindert das nicht - der Fehler tritt erst beim Dekodieren
auf. Geloest durch Kuerzung auf 14 Bit (verliert nur die 0,25km-Nachkommastelle, unkritisch) und
komplettes Entfernen des ohnehin als Muellwert dokumentierten `Mileage`-Signals, das denselben
Bybereich beanspruchte. **Lehre fuer kuenftige Funde:** vor dem Eintragen eines neuen,
ueberlappenden Signals immer `msg.decode()` an einem echten Frame testen, nicht nur das isolierte
neue Signal - `strict=False` schuetzt nur vor Ladefehlern, nicht vor Decodefehlern zur Laufzeit.

**Antwort an den Nutzer:** kein absolutes Kalenderdatum/keine Uhrzeit im passiven HS-CAN-Broadcast
gefunden. Alle drei durchsuchten Bereiche sind entweder rein relative Zaehler (Betriebszeit),
statische Konfiguration, oder (der einzige neue, aber verworfene Fund) ein Distanz- statt
Zeitzaehler. Ein echter Fahrzeug-Kalenderkanal existiert vermutlich nur ueber eine AKTIVE
UDS-Anfrage an das Kombiinstrument (analog zu `OilTemp`/`KnockRetard`, die ebenfalls nicht
gebroadcastet werden) - dafuer fehlt bisher ein gezielter DID-Sweep gegen das IC-Modul
(`uds_did_sweep.py` deckt bisher nur PCM/TPMS ab). Waere ein moeglicher naechster Schritt, falls
das No-RTC-Problem weiterhin Probleme macht.

## Zweite, systematische Suche nach einem Zaehler/Timestamp fuers No-RTC-Problem (2026-09-21)

Nutzer-Auftrag (eigenstaendig durchzufuehren): ALLE unbekannten Felder aus Cluster C
systematisch auf etwas durchsuchen, das wie ein Zaehler aussieht - explizit OHNE Annahme
ueber die Taktrate (koennte schneller als 1Hz sein, exakt 1Hz, oder auch nur einmal pro
Minute ticken). Der bisherige `is_counter()` in `can_field_segmentation.py` findet nur
Zaehler, die bei JEDEM Frame um +1 hochzaehlen (an die Sendefrequenz der Botschaft
gekoppelt) - das haette einen langsamer tickenden Zaehler komplett uebersehen.

**Neues Werkzeug: `scripts/can_find_clock_candidate.py`** - ratenunabhaengige Zaehler-
Erkennung ueber ALLE unbelegten Felder (nicht nur die schon geclusterten): pro Feld wird
der Rohwert unwrapped (Rollover bei > halber Bitspannweite als Fortsetzung interpretiert,
in beide Richtungen probiert), ein Monotonie-Score berechnet, und bei genuegend echten
Wertwechseln eine Tick-Rate geschaetzt (Wertaenderung/Zeitabstand, unabhaengig von der
Botschafts-Sendefrequenz). Zusaetzlich ein unabhaengiger Scan auf Werte im plausiblen
Unix-Epoch-Sekundenbereich (~1,5-2 Mrd, vgl. die candump-eigenen Zeitstempel) fuer breite
Felder (>=28 Bit) - kein direkter Zufallstreffer gefunden, alle Treffer erklaerbar als
zufaellige Bytemuster von Botschaften mit mehreren nebeneinanderliegenden kleineren
Sub-Countern (z.B. 0x217s vier 8-Bit-Radpuls-Zaehler, die als EIN 32-Bit-Wert gelesen
zufaellig durch den Suchbereich wandern).

**Lauf ueber alle 34 Logs:** 2.905 Zaehler-Kandidat-Log-Paare, 676 eindeutige Felder, davon
255 mit Zaehlverhalten (Monotonie >=97%) in mindestens 3 Logs. Die allermeisten davon sind
simple pro-Frame-Sequenzzaehler, deren "Taktrate" exakt der Sendefrequenz ihrer Botschaft
entspricht (10/50/83/100/500 Hz, "known_signals"-aehnliche `MsgCounter`-Kandidaten) - fuer
eine Uhr uninteressant, weil an die Botschaft statt an echte Zeit gekoppelt.

**Gefiltert auf "tickt SELTENER als die Botschaft gesendet wird"** (Inkrement-Anteil
zwischen 0,05% und 60% der Frames) plus strenge Monotonie: nur **2 Kandidaten** bestehen,
`0x3D1` Bit 61+3 und `0x3D2` Bit 10+3 (beide HS_CMU) - stellten sich bei genauerem Hinsehen
als **dasselbe Signal** heraus (r=0,9994, ~0,2s Zeitversatz zwischen den zwei Botschaften
derselben Quelle). Transitionsanalyse zeigt aber: die Abstaende zwischen den Wertwechseln
sind WILDKOMMEN unregelmaessig (2s bis 194s), und der Zaehler springt 1→2→…→7→1 (ueberspringt
die 0) - eindeutig KEIN fester Takt, eher ein Ereignis-/Rotationsindex.

**Regularitaets-Nachpruefung** (Variationskoeffizient der Zeitabstaende zwischen reinen
+1-Schritten, robuster als die grobe dv/dt-Rate oben) auf einer breiteren Kandidatenmenge
ergab einen einzelnen herausragenden Treffer: **`0x4FE` Bit 5+11 (`IgnitionTick_related`,
neu in die DBC eingetragen)** - Tick-Periode ueber 3 unabhaengige Stichproben-Logs praktisch
IDENTISCH (0,300038s, Konsistenz-Variationskoeffizient 0,000025!), Tick-zu-Tick-Regelmaessig-
keit CV=0,049 - mit Abstand der beste aller >600 geprueften Kandidaten. **Aber:** ein
anschliessender Cross-Log-Persistenz-Check (`scripts/can_clock_persistence_check.py`, neu)
zeigt: der Zaehler springt bei >80% aller Log-Uebergaenge auf 0 zurueck - er startet bei
JEDER Zuendung neu bei 0. Ein hochpraeziser Betriebszeit-Tick (deutlich feiner als das
bekannte `BF00_IG_ON_Timer` mit 1Hz), aber kein persistenter Zeitstempel.

**Persistenz-Check ueber ALLE 255 Kandidaten:** 63 zeigen ueber alle 34 Logs KEINEN
erkannten Reset - aber bei genauerer Pruefung sind das fast ausnahmslos Felder, die einfach
die meiste Zeit nahe ihrem Maximalwert "haengen bleiben" (z.B. `0x21D` mehrere Felder,
konstant bei 63/31/15 - vermutlich Status-Bits, kein Zaehler) oder zwischen einer Handvoll
fester Werte hin- und herspringen (`0x3D0` Bit 54+9 exemplarisch geprueft: pendelt zwischen
31/95/458/479/484/486/490 in BEIDE Richtungen, kein monotoner Zaehler). Das bereits bekannte
`C000_TOTAL_TIME` (0x40A) ist der einzige echte "kein Reset ueber alle 34 Logs"-Fall mit
substanziellem Wertebereich - **neue Erkenntnis dabei:** es laeuft tatsaechlich OHNE Reset
durch alle 9 Tage (225.159.427 -> 225.870.478, Skala 0,1s), aber der Zuwachs (71.105s ≈ 19,75h)
entspricht NICHT der echten Kalenderzeit-Luecke (≈197,5h) - es ist also kumulierte
Betriebszeit (pausiert bei Motor aus), keine Wanduhr, wie schon 2026-09-12 vermutet, jetzt
aber ueber 9 Tage statt 3 Logs bestaetigt.

**Ergebnis: kein Kalenderdatum/Zeitstempel gefunden, der die No-RTC-Problematik loesen
wuerde.** Weder ein reiner Zaehler-Scan (beliebige Taktrate) noch ein direkter Wertebereichs-
Scan auf Unix-Epoch-aehnliche Zahlen ergaben einen Treffer. Der einzige neue, greifbare Fund
(`IgnitionTick_related`) ist ein praeziser, aber zuendungsrelativer System-Tick - nuetzlich
fuer Intra-Log-Zeitbasis-Zwecke, nicht fuer das eigentliche Problem. Die Einschaetzung vom
Vortag bleibt bestehen: ein echter Kalenderkanal existiert vermutlich nur per aktiver
UDS-Anfrage ans Kombiinstrument, nicht im passiven Broadcast-Verkehr.

Neue Skripte: `scripts/can_find_clock_candidate.py` (ratenunabhaengige Zaehler-Erkennung +
Epoch-Wertebereichs-Scan), `scripts/can_clock_persistence_check.py` (Cross-Log-Reset-Check).
Rohdaten: `results/clock_candidates_raw.csv`, `..._aggregated.csv`, `..._persistence.csv`
(alle drei nicht im Repo, reproduzierbar).

## Beifahrer-Gurtschloss gefunden: `0x340`/`HS_RCM` Byte3 Bit2 (2026-09-20)

Ausgangspunkt: Nutzer wollte aus den Logs ablesen können, ob der Beifahrersitz belegt war,
Verdacht auf ein CAN-Signal wegen der Gurt-nicht-eingesteckt-Warnung. `0x340` (832) steht in
unserer eigenen DBC bereits als leere `BO_ 832 HS_RCM`-Botschaft (Restraint Control Module —
inhaltlich der richtige Ort für Gurt-/Rückhaltesystem-Signale). Die opendbc-`mazda_2017.dbc`
(bereits als externe Quelle importiert, siehe Deep-Search-Eintrag 2026-09-15) benennt dieselbe
ID `SEATBELT` mit u.a. `PASSENGER_SEATBELT` (Bit 26, little-endian) und `DRIVER_SEATBELT`
(Bit 27) — Namen aus einer Fremd-DBC, laut Methodik nicht blind übernommen, sondern gegen
eigene Logs geprüft (`can_opendbc_crosscheck.py`: `PASSENGER_SEATBELT` variiert 0/1 in 3 von 10
geprüften Logs, `DRIVER_SEATBELT` in allen 10 — beide plausibel als Schaltersignale, nicht als
Zähler).

**Kreuzvalidierung gegen Nutzer-Zeitangaben (Freitag, 18.09.):**
- `candump-2026-09-18_093544.log`: Nutzer nannte exakt den Ablauf "Beifahrer steigt in der
  ersten Minute nach Motorstart ein und schnallt sich an, steigt später im Lauf der Fahrt aus
  (schnallt vorher ab), Log läuft weiter". Bit 26 kippt auf 1 bei **t+35,3s** (Motorstart), auf
  0 bei **t+745,2s** (12,4 min später) — beides passt exakt zur beschriebenen Zeitstruktur.
- `candump-2026-09-18_090404.log`: Nutzer hatte den Gurt nur eingesteckt, um einen Pi zu
  halten, kein echter Insasse ("Sitzbelegungsschalter dürfte nicht aktiv gewesen sein"). Bit 26
  bleibt hier die ganze Fahrt konstant 1 — konsistent damit, dass es der **mechanische
  Gurtschloss-Schalter** ist (reagiert aufs Einstecken, nicht auf Gewicht).
- `candump-2026-09-18_170350.log` + Folgelog `..._171150.log` (vom Nutzer als zusammenhängende
  Fahrt mit Beifahrer bestätigt): Bit kippt in `170350` bei t+130,3s auf 1 (Beifahrer steigt
  während der Fahrt zu) und in `171150` bei t+393,7s (kurz vor Logende) wieder auf 0 — zweites,
  unabhängiges Log, damit nach Projekt-Konvention (2-4 unabhängige Logs) als **bestätigt**
  eingestuft.

**Wichtige Einschränkung:** Bit 26 ist der Gurtschloss-Schalter, keine (Gewichts-)
Sitzbelegungserkennung. In allen bisherigen Logs fiel "Beifahrer sitzt" und "Beifahrer
angeschnallt" zeitlich praktisch zusammen — der Fall "sitzt, aber nicht angeschnallt"
(genau das Warnungs-Szenario) wurde noch nie beobachtet. Byte 0 derselben Botschaft (opendbc
`NEW_SIGNAL_1`) wurde als Kandidat geprüft und verworfen: es ändert sich nur kurz nach
Motorstart (Zündungs-/BCM-Hochlauf), nicht mit Ein-/Ausstieg des Beifahrers. Kein weiteres,
gering-kardinales Bit in `0x340` zeigt ein Muster, das eher zu einer Gewichtssensorik passt.
**Offener Punkt (Nutzer will später eine gezielte Testfahrt machen):** Beifahrer sitzt bewusst
einige Sekunden *ohne* sich anzuschnallen (bis die Gurtwarnung kommt), exakte Zeit notieren,
danach erneut alle Bits von `0x340` (und ggf. andere leere Botschaften) auf ein zusätzliches,
vom Gurtschloss unabhängiges Bit absuchen.

DBC ergänzt: `PassengerSeatbelt_Buckled : 26|1@1+ (1,0) [0|1] ""` unter `BO_ 832 HS_RCM`, mit
Herleitungskommentar. `DRIVER_SEATBELT` (Bit 27) nicht übernommen — Bitlage bei Motorola-
Byte-Order (`@0`) noch nicht sauber verifiziert (siehe Herleitung oben, out of scope für diese
Anfrage), nur der bereits bestätigte Kandidat eingetragen.

## Suche nach dem Momentanverbrauch (l/100km, Kombiinstrument) auf dem HS-CAN (2026-09-20)

Nutzerfrage: im Kombiinstrument/MID ist ein Momentanverbrauch (l/100km) sichtbar - trägt ein
CAN-Byte diesen Wert oder eine Vorstufe davon (Einspritzmenge/Kraftstoffrate)?

**Erster Check: Standard-OBD-Weg ausgeschlossen.** Mode-1-PID `0x5E` ("Engine Fuel Rate",
SAE J1979, Liter/h) steht zwar seit dem multiframe-Fix vom 15.09. in `obd_from_can.py`s
`MODE1_PID_LEN` (falls er je auftaucht), wird vom OBD-Fusion-Handy aber in keinem geprüften
Y-Splitter-Log tatsächlich abgefragt (`candump-2026-09-19_233436`: nur PIDs 0x0D/0x0E/0x10/
0x11/0x42/0x44 als Mode-1-Antworten, macht 0/113510 Treffer für 0x5E). Ebenso kein
passender Mode-22-DID im PCM-Traffic (nur die bekannten `0xF42F`=FLI, `0x3EC`=KnockRetard,
`0x1310`=Öltemp, plus unbekannte Slow-Group-DIDs `0x2A05-0x2A0D`). Damit bestätigt: die
App-Kanäle "FuelRate"/"InstantFuelEconomy"/"Sofortiger Kraftstoffverbrauch" aus den
`.dlg`-Exports sind wie in Gruppe C (14.09.) vermutet rein clientseitig aus MAF/Lambda/Speed
berechnet, kein eigener OBD-Messwert.

**HS-CAN-Sweep mit `can_byte_search.py` gegen 3 unabhängige Y-Splitter-Logs**
(`candump-2026-09-18_162411`, `candump-2026-09-19_163755`, `candump-2026-09-19_233436`) -
erstmals mit dem seit 15.09. verfügbaren `OBD_OBD1_MAF`-Anker (echter Luftmassenstrom, g/s)
im Ankerset; frühere Sweeps vom 14.09. liefen noch ohne ihn. **Kein freies Byte erreicht
gegen `OBD_OBD1_MAF` die MIN_R=0,6-Doppelschwelle in irgendeinem der 3 Logs.** Die einzigen
Treffer über der Schwelle sind bereits bekannte/bereits verworfene Signale: `0x086`
(Lenkwinkel-Duplikat), `0x242` (Querbeschleunigungs-Duplikat), `0x200`/`0x20A` gegen
`OBD_OBD1_LambdaCommanded` - letzteres ist exakt der schon am 14.09. geprüfte und wegen
Vorzeichen-/Wrap-Artefakten verworfene Kandidat (DBC-Kommentar `BO_ 522`), hier nur mit dem
neuen, direkteren Lambda-Anker (statt AFR_MZ) nochmal mit höherem r bestätigt - ändert nichts
an der damaligen Ablehnung.

**Explorativer Nachlauf ohne Detrend-Schwelle** (nur rohe Pearson/Spearman-Korrelation gegen
`OBD_OBD1_MAF`, um knapp unter der Doppelschwelle liegende Kandidaten nicht zu verpassen):
ein Kandidat sticht in allen 3 Logs heraus - **`0x4FA` (HS_PCM) Byte 3**, in derselben
Botschaft wie das bereits bestätigte `IAT_Sensor_No1` (Byte 4). Feinsuche mit
`can_bitsearch.py` (Referenz: `OBD1_MAF`-Rohwert/100 nach SAE-Standardformel) bestätigt volles
Byte 3 als besten Kandidaten in allen 3 Logs, aber **nur mit R²=0,40 / 0,59 / 0,62** (Scale
≈0,67-0,78 g/s/LSB, Offset ≈14-15 g/s) - deutlich unter der Projekt-Bestätigungsschwelle
(alle bisher bestätigten Signale: R²>0,9, stabil über Logs). **NICHT in die DBC übernommen,
zu unsicher** - gleiches Muster wie die verworfenen AFR_MZ-Kandidaten vom 14.09. Denkbare
Erklärung: eine grob quantisierte 1-Byte-Nebengröße (z.B. gerundete/geglättete Lastanzeige),
die nur zufällig mit dem MAF-Trend mitläuft, kein echter Luftmassenstrom-Kanal - dafür ist ein
einzelnes Byte über den beobachteten Bereich (0-180 g/s) ohnehin zu grobauflösend.

**Ergebnis: kein Momentanverbrauch-Kandidat auf dem HS-CAN gefunden.** Bester verfügbarer
Ersatz bleibt der bereits validierte `MAF(g/s) ≈ 0,00019·(RPM·MAP) - 8,08`
(R²=0,945, siehe oben) kombiniert mit Lambda - beides nur per Mode-22-Polling verfügbar, kein
Broadcast-Signal. Plausibelste Erklärung, konsistent mit dem AFR_MZ/ETC_ACT-Befund vom
14./15.09.: das Kombiinstrument berechnet den Momentanverbrauch intern aus Größen, die es
direkt vom PCM erhält (z.B. Einspritzzeit), ohne das Ergebnis auf den geteilten HS-CAN-Bus
zurückzuspiegeln. **Offener Punkt für später:** `0x4FA` Byte 3 bei zukünftigen Logs mit
größerem MAF-Wertebereich (mehr Volllast-Anteil) im Auge behalten, falls sich die Korrelation
dort verbessert.

**Nachtrag (Nutzer-Einwand, 2026-09-20 später):** Nutzer widerspricht der Vermutung, das
Kombiinstrument schätze den Verbrauch aus MAF/Lambda/Speed - er geht davon aus, dass die
Anzeige aus der tatsächlichen Einspritzmenge berechnet wird und dieser Wert (oder eine
Vorstufe in Abhängigkeit von Drehzahl/Drosselklappe/MAF/Last) im Rohdatenstrom stecken muss.
Klarstellung: die "MAF/Lambda/Speed"-Vermutung bezog sich nur auf die Handy-App-Kanäle
("InstantFuelEconomy" etc., siehe Gruppe C vom 14.09.), nicht auf das Kombiinstrument selbst -
dafür war "Einspritzzeit" schon die eigene Vermutung. Zwei zusätzliche, gezieltere Prüfungen
auf denselben Nutzer-Vorschlag hin (RPM/Last/MAF als Treiber):

1. **Dichterer nativer MAF-Proxy statt gepolltem OBD-MAF.** Bisher stützte sich die
   Ankersuche auf `OBD_OBD1_MAF` (nur ~2000-5500 Samples/Log, durch OBD-Poll-Rate begrenzt).
   Mit der bereits validierten Formel `MAF(g/s) ≈ 0,000163·(RPM·MAP) - 3,63` (R²=0,90 gegen
   echtes MAF, siehe oben "Root-Cause-Bug"-Abschnitt) lässt sich ein lückenloser,
   nativ-getakteter Proxy bauen (RPM@0x202 × MAP@0xFD, beide Broadcast, ~50000-62000
   Samples/Log statt ~2000-5500). Sweep mit diesem dichteren Anker über dieselben 3 Logs:
   einziger Treffer über MIN_R=0,6 bleibt `0x200` Byte4-5 (r_detrend 0,68-0,82) - dieselbe
   bereits bekannte, mehrdeutige Bytespanne, die schon mit `EnginePercentTorque`,
   `LambdaCommanded` UND `MAP` korreliert (klassische Multikollinearität: alle Lastgrößen
   laufen im Normalbetrieb zusammen, die Korrelation allein kann nicht zwischen ihnen
   unterscheiden). Kein neuer, eigenständiger Kandidat.
2. **Schubabschaltung als Diskriminator.** Bei geschlossenem Gaspedal UND Drehzahl>1200 wird
   die Einspritzung abgeschaltet (`FuelCut_CAN`, siehe oben), aber der Luftmassenstrom ändert
   sich dabei NICHT (gleiche Drosselklappenstellung/Drehzahl) - ein echter
   Einspritzmengen-Kanal MUSS also bei `FuelCut=1` einbrechen, ein reiner Last-/Luft-Proxy
   NICHT. Test: bei festem Drehzahlband (1400-2000 U/min) und geschlossenem Pedal (APP<3%)
   Median von `0x200` Byte4-5 und `0x4FA` Byte3 zwischen `FuelCut=0` und `FuelCut=1`
   verglichen (alle 3 Logs). `0x4FA` Byte3 ist in diesem Band durchgehend 0 (keine Aussage
   möglich, Signal zu klein/grobaufgelöst in diesem Lastbereich). `0x200` Byte4-5 (BE,
   Rohwert um 32768 herum - vermutlich ein vorzeichenbehafteter Wert nahe 0) zeigt einen
   KLEINEN, aber in allen 3 Logs GLEICHSINNIGEN Rückgang bei FuelCut (Median ca. 32793→32741,
   32796→32742, 32788→32745 - je ~50 Rohwert-Counts) - das ist real und reproduzierbar,
   aber viel zu klein für einen kompletten Einspritz-Stopp (der Rohwert bricht nicht annähernd
   ein, er verschiebt sich nur leicht) und passt eher zum bereits bekannten
   Lambda-Sentinel-Sprung (Soll-Lambda springt bei FuelCut auf ~2,0) als zu einer eigenen
   Einspritzmengen-Kodierung.

**Aktualisiertes Fazit: weiterhin kein sauberer, eigenständiger Einspritzmengen-/
Verbrauchs-Kanal auf dem HS-CAN identifizierbar** - auch mit dichterer Referenz und einem
physikalischen Diskriminator-Test bleibt nur dieselbe mehrdeutige, nicht klar zuordenbare
Bytespanne (`0x200` Byte4-5) übrig. Das schließt die Existenz eines solchen Kanals nicht aus
(das PCM könnte ihn broadcasten, ohne dass wir das richtige Byte/Bitfenster getroffen haben,
oder er könnte in einer noch nie auf Last-Bezug geprüften Botschaft stecken), macht ihn aber
per passiver Log-Analyse allein nicht auffindbar. **Einzig verlässlicher nächster Schritt:**
ein aktiver UDS-DID-Sweep am stehenden Fahrzeug (`scripts/uds_did_sweep.py`, muss auf dem Pi
laufen) gezielt nach einer Einspritzzeit-/"Injection Pulse Width"-DID im PCM-Bereich (z.B.
`--range F400-F4FF`, analog zum größten bekannten Block am verwandten ND3) - das lieferte erst
eine belastbare Referenz, gegen die sich ein HS-CAN-Byte dann sauber kalibrieren ließe.

## Kreativ-Runde ohne Testfahrt (2026-09-20, Nutzer: Auto bis übernächsten Montag nicht verfügbar)

Nutzer widerspricht der Einschätzung "wahrscheinlich rein intern berechnet, keine Suche mehr
sinnvoll" und fordert eine kreativere Auswertung der VORHANDENEN Logs, da er sicher ist, dass
die Daten (in Abhängigkeit von Drehzahl/Drosselklappe/MAF/Last) im Rohdatenstrom stecken.
Fünf weitere, unabhängige Ansätze:

1. **Dichter nativer MAF-Proxy (RPM×MAP statt gepolltem OBD-MAF)** und **2. Schubabschaltung
   als physikalischer Diskriminator** - siehe vorheriger Abschnitt, beide ohne neuen Fund.
2. **`0x40A` HS_IC_CentralConfig komplett decodiert** (alle 34 BFxx/C0xx-Multiplexer-Werte,
   nicht nur die 3 bekannten). Ergebnis: bis auf `BF00_IG_ON_Timer`, `C000_TOTAL_TIME` und
   `C001_ODO` sind ALLE anderen Sub-Felder über das gesamte Log hinweg KONSTANT (n_unique=1)
   - reine statische Konfig-/Kalibrier-/Teilenummern-Daten, keine Trip-Computer-Werte. Sackgasse.
3. **Referenzfreie Feld-Segmentierung** (`can_field_segmentation.py --correlate`) über ALLE
   101 im Log vorkommenden Botschaften (nicht nur DBC-unbelegte Bytes), mit dem nativen
   MAF-Proxy im Ankerset: 117 stabile unbelegte PHYSICAL/FLAG-Felder gefunden, aber nur 4 mit
   Anker-Treffer - alles bereits bekannte Kandidaten (0x200 Torque%, 0x242 Querbeschleunigung,
   0x167 ABS-Proxy). Nichts Neues zu Last/Verbrauch.
4. **MS-CAN-Architektur geprüft:** zweiter Fahrzeugbus liegt auf OBD-Pin 3/11 (125 kbit),
   unser Pi/CANable haengt nur an Pin 6/14 (HS-CAN, 500 kbit) - eine dedizierte
   Verbrauchs-Botschaft dort waere fuer uns unsichtbar. Das vorhandene, nie geladene
   `MX5ND_6thGenMazda_MSCAN.dbc` (34 Botschaften, nur 6 Signale, reines Geruest) zeigt aber:
   die meisten `MS_IC_*`-IDs sind Gateway-Spiegelungen derselben HS-CAN-Botschaften (0x78,
   0x79, 0x202, 0x215 etc.) - nur Klima (`MS_EATC`) und Karosserie (`MS_IC_BCMM`) sind
   erkennbar MS-CAN-exklusiv. Kein Hinweis, dass Antriebsstrang-/Verbrauchsdaten NUR dort
   liefen (PCM ist HS-CAN-Knoten) - zweiter Adapter (~30 EUR) bleibt zurückgestellt, siehe
   bereits vorhandener Abschnitt 8 oben.
5. **Nutzer-Beobachtung als Fingerabdruck (entscheidender neuer Hebel):** auf Nachfrage
   bestätigt der Nutzer, dass die Kombiinstrument-Anzeige bei Schubabschaltung/Ausrollen auf
   0,0 l/100km faellt, ABER sich nur alle paar HUNDERT METER aktualisiert (nicht kontinuierlich,
   nicht zeitgetaktet) - reagiert bei Kickdown "schlagartig, aber erst bei der naechsten
   Aktualisierung". Das ist eine fundamental andere Signatur als alles bisher Gesuchte: kein
   glatter 20-50Hz-Sensorwert, sondern eine TREPPENFUNKTION, die nur alle paar hundert Meter
   Fahrstrecke springt und dazwischen exakt konstant bleibt. Eigener Distanz-Sprung-Detektor
   gebaut (Aenderungszeitpunkt jedes Bytes/Byte-Paars gegen aus `VehicleSpeed` integrierte
   Fahrstrecke statt gegen Zeit geprueft, gesucht: Schrittweite 0.03-1.0 km mit Variationskoeffizient
   <0.6 über alle Aenderungsereignisse) - über ALLE 101 Botschaften in allen 3 Logs.

   **Fund (kein Verbrauch, aber ein echter, sauberer neuer Kanal): `0x977` (`HS_CMU_MMmonth`)
   Byte5-6.** Aendert sich in allen 3 Logs mit fast perfekter 1.000-km-Schrittweite
   (Variationskoeffizient nur 1-2%). Direkter Abgleich gegen den echten Kilometerstand
   (`C001_ODO`@0x40A) im SELBEN Log: r=-0.9999 UND die Steigung ist in allen 3 Logs EXAKT
   -4.000 Rohwert-Counts pro gefahrenem km (keine Naeherung, exakte Ganzzahl-Arithmetik) -
   damit Skala 0.25 km/Count. Der Rohwert FAELLT mit der Fahrt, unabhaengig vom Fahrverhalten
   (alle 3 Logs exakt dieselbe Steigung trotz unterschiedlicher Fahrprofile) - das schliesst
   Verbrauchsabhaengigkeit aus (ein Reichweiten-/Verbrauchssignal waere fahrstilabhaengig
   unterschiedlich stark gefallen). Plausibelste Deutung: **Wartungsintervall-Restkilometer**
   (aktuell ~3440-3530 km, Botschaftsname "MMmonth" passt zu einer Datums-/Wartungserinnerung).
   Erklaert nebenbei das jahrelange Raetsel: das alte, alle laengst als "liefert nur
   Muellwerte" verworfene Signal `Mileage` (Byte4 KOMPLETT + Byte5-6) hatte dieses saubere
   Feld mit dem benachbarten UNRUHIGEN Byte4 zu einer bedeutungslosen 22-Bit-Zahl
   zusammengemischt - derselbe Bug-Typ wie beim TM_GEST-Dual-Column-Fall. Das nie verifizierte
   `Date`-Signal (49|7, ueberlappte bitweise mit dem neuen Fund) wurde mitentfernt. In die
   DBC uebernommen als `DistanceCountdown_maybe` (Bedeutung Wartungsintervall nicht
   unabhaengig bestaetigt, nur Bitlage/Skala/Countdown-Verhalten sind harte Fakten).

   **Nachtrag beim Zusammenfuehren mit der No-RTC-Uhr-Suche (2026-09-21, siehe unten):** dort
   wurde derselbe Kanal unabhaengig ueber eine Ganz-Log-Regression gegen `C001_ODO` gefunden
   und als `DistanceToService_related` in einer crash-sicheren 14-Bit-Breite (statt 16 Bit)
   eingetragen, die `Date` NICHT loescht, sondern nur auf den ueberlappungsfreien Bitbereich
   kuerzt. Beide Funde stimmen in Bitlage/Steigung/Interpretation exakt ueberein - zwei
   unabhaengige Methoden, dieselbe Antwort. `DistanceCountdown_maybe` existiert als DBC-Signal
   nicht mehr, `DistanceToService_related` ist der vereinheitlichte Name; `Date` bleibt in der
   DBC erhalten (siehe dortiger CM_-Kommentar zur Interpretation).

   **Offener Anschlusspunkt:** das ebenfalls in `0x977` liegende, unruhige Byte3-4 (Vielfache
   von 32, Bereich 0-2000, NICHT monoton) zeigt beim gezielten `can_bitsearch.py`-Lauf gegen
   RPM/den nativen MAF-Proxy die bisher STAERKSTE Korrelation aller Verbrauchs-Kandidaten
   (R²=0.33-0.71 gegen MAF, bis 0.71 gegen RPM) - aber die Gewinner-Bitlage wandert zwischen
   den 3 Logs (Byte3-Bit1 vs. Byte2-Bit0), das klassische Instabilitaets-Muster bereits
   verworfener Kandidaten (AFR_MZ@0x0FD/0x20A). NICHT in die DBC uebernommen, aber der
   bisher vielversprechendste Faden - lohnt sich bei neuen Logs erneut zu pruefen, evtl. mit
   laengerer/mehrerer Datenbasis um die Bitlage zu stabilisieren.

**Fazit der Kreativ-Runde:** kein Durchbruch beim eigentlichen Verbrauchswert, aber ein echter
neuer, cross-log-bestaetigter Kanal (Wartungsintervall-Countdown) plus ein konkreter,
statistisch staerkerer (wenn auch noch nicht bestaetigter) Kandidat fuer die naechste Runde
- beides nur durch den distanz- statt zeitbasierten Such-Ansatz gefunden, den der
Nutzerhinweis zur Aktualisierungsrate der Anzeige ausgeloest hat.

## Kraftstofffluss aus MAF/Lambda berechnet und gegen Tankanzeige + Tankvorgang validiert (2026-09-20)

Nutzer-Vorschlag: statt nach einem gebroadcasteten Verbrauchswert zu suchen, den
Kraftstofffluss selbst aus MAF (g/s, echt, Mode-1-PID 0x10) und Lambda (Soll-Wert,
Mode-1-PID 0x44) berechnen (`fuel_g_s = MAF/(Lambda*14.7)`, mit `FuelCut_CAN` als Override auf
0 während Schubabschaltung) und gegen die Tankanzeige plausibilisieren.

**Einzelfahrten (3 Logs, wie in der vorherigen Runde):** 5,82 / 8,20 / 8,57 l/100km - alle drei
Werte liegen genau im erwarteten Bereich für einen ND2 2.0l SkyActiv-G (WLTP-kombiniert
~6,9-7,9 l/100km).

**Tankvorgang gefunden:** über alle 38 verfügbaren Logs seit dem 11.09. gibt es genau EINEN
klaren Sprung im rohen `Fuel_Tank`-Byte (0x9E Byte5) - von ~28-31 (candump-2026-09-16_082929,
ODO 169941) auf 181 (candump-2026-09-16_083214, ODO 169968), ein Sprung von ~150
Rohwert-Einheiten. Nutzerangabe (mehrfach online bestätigt): nach Aufleuchten der
Tankwarnung passen nur ca. 36l nach. Das ergibt eine Kalibrierung **0,24 l pro
Rohwert-Einheit** - auffällig nah an der ohnehin im (nie verifizierten) Original-DBC
hinterlegten Skala (0,2 l/Count). Löst nebenbei den alten "Rohwert 0-21 zu niedrig für vollen
Tank"-Verdacht vom 12.09: das war der bereits DBC-skalierte Wert (roh~100*0,2=20), nicht der
rohe Byte-Wert selbst (der reicht bis ~230, beobachtet bis 181 nach dem Volltanken).

**Kreuzvalidierung ueber den laengsten zusammenhaengenden Abschnitt mit durchgehendem
Y-Splitter-OBD-Traffic** (10 Logs, 2026-09-18 09:04 bis 2026-09-19 23:34, ODO 170139->170327,
+188 km):
- **MAF/Lambda-Hochrechnung** (Summe über alle 10 Logs, Tankvorgang liegt NICHT in diesem
  Fenster): 13,15 l über 185,1 km (eigene Geschwindigkeitsintegration, 1,5% unter der echten
  ODO-Distanz) -> **7,11 l/100km** (7,00 l/100km bei echter ODO-Distanz).
- **Tankanzeige** (robuster Median über je 180s am Anfang/Ende, Rohwert-Nullen durch
  CAN-Aufwach-Transienten rausgefiltert, deutliche Schwapprausch-Streuung std~9-21
  Rohwert-Einheiten beobachtet): 119 -> 60, Delta 59 Einheiten * 0,24 l/Einheit = 14,16 l ->
  **7,53 l/100km**.
- **Beide unabhängigen Methoden (Luftmasse/Lambda-Physik vs. direkte Pegelmessung, kalibriert
  an einer realen Nutzer-Beobachtung) liegen innerhalb von 0,4-0,5 l/100km (~6-7%)
  zueinander** - für zwei völlig unabhängige Messprinzipien mit Schwapprauschen auf der einen
  und Dichte-/Stöchiometrie-Annahmen auf der anderen Seite ein sehr gutes Ergebnis. Beide
  Werte plausibel für diesen Motor.

**Einordnung fürs Hauptthema (Momentanverbrauch/CAN-Byte-Suche):** validiert die physikalische
Grundannahme hinter der bisherigen MAF-Proxy-Suche - der native MAF×Lambda-Kraftstofffluss ist
eine vertrauenswürdige, plausible Referenzgröße. Dass trotzdem kein HS-CAN-Byte gefunden wurde,
das gut damit korreliert, spricht also eher gegen einen eigenen Broadcast-Kanal als für eine
falsche Referenz. `fuel_g_s`/`l_100km` selbst ist aber jetzt eine einsatzbereite, validierte
Rechengröße (nur bei Y-Splitter-Logs verfügbar, da MAF/Lambda gepollt werden) - für künftige
Verbrauchsanalysen direkt nutzbar, ohne neue Kalibrierarbeit.

**Offene Punkte:** Dichte 750 g/l ist ein Standardwert, nicht fahrzeug-/tankstellenspezifisch
gemessen; Lambda ist der SOLL- nicht IST-Wert (Abweichung im Transienten dokumentiert, siehe
oben); Schwapprauschen macht die Tankanzeige-Methode für kurze Fenster unbrauchbar (deshalb
180s-Median nötig) - für Momentanverbrauch (Sekundenbereich) ist sie ohnehin ungeeignet, nur
MAF/Lambda liefert die nötige Zeitauflösung.

## KnockRetard-Vorzeichen: negativ = Zündrücknahme, an drei unabhängigen Indizien (2026-09-25)

Offline-Prüfung an vorhandenen Logs (kein Fahrzeugzugang), Ziel: die seit 20.09. offene Frage,
ob die überwiegend negativen `KnockRetard`-Werte (DID 0x03EC) "Zündung zurückgenommen" oder das
Gegenteil bedeuten. Datenbasis: die zwei CAN-Logs vom 19.09. (`163755`, `233436`, mit
`KnockRetard_CAN`, `TimingAdvance_CAN`, RPM, `MAP_CAN`, APP, Drosselklappe) plus die fünf
OBD-Fusion-Logs vom 12.-17.08. (Kanal `KnockingRetard`, dieselbe Größe aus der App, 35.099
Samples, mit `ActualEnginePercentTorque`, Speed, RPM).

1. **Last-Abhängigkeit (Aug-Logs, 5 unabhängige Fahrten):** Anteil der Samples mit
   `KnockingRetard` < -1° steigt monoton mit dem Drehmoment: 0,0 % (<20 %), 0,2 %, 2,4 %, 11,7 %,
   **28,4 %** (80-100 %). Nach Geschwindigkeit: 0,1 % (<60 km/h) bis 10,8 % (>170 km/h). Genau
   das Verhalten eines echten Klopfreglers (Klopfneigung wächst mit Last/Temperatur).
2. **Sägezahn-Form (Log `163755`, t=562-645 s, Gang 6, 187 km/h, ~4760 U/min, Drosselklappe
   34-38 %, MAP ~80 kPa):** `KnockRetard` springt schlagartig auf -1,3...-3,0 und klingt danach
   in ~0,3°/0,5 s linear zurück Richtung 0, dann nächster Sprung — Periode ~5 s. Das ist die
   typische Regler-Signatur "Klopf erkannt -> sofort zurücknehmen -> schrittweise wieder
   annähern". 391 Samples mit < -1° in diesem Log, 96 % davon bei MAP 70-90 kPa, alle bei
   3500-5000 U/min, in vier Episoden (2,5 s bis 49 s). Auffällig: APP=0 bei ~35 % Drosselklappe
   und konstant 187 km/h — vermutlich Tempomat (nicht per `CC_SetSpeed` geprüft), jedenfalls
   taugt APP hier nicht als Lastindikator.
3. **Positive Werte gibt es nur klein** (Maximum +0,5°) — passend zu einem Regler, der nur
   zurücknimmt und maximal minimal zurückholt, nicht zu einem symmetrischen Korrekturwert.

**Nicht bestätigt:** `TimingAdvance` (Mode-1-PID 0x0E) zeigt die Rücknahme nicht. Im
stationären Segment aus Punkt 2 (konstant Gang 6/RPM/MAP) ist die Regression
`TA ~ KR + MAP + RPM` ohne Signal (Koeffizient KR = +0,27 ± 0,14 statt ~+1; Kreuzkorrelation
|r| ≤ 0,15 bei allen Lags ±1 s). Mögliche Erklärungen: PID 0x0E meldet den Basis-/Sollwinkel
vor Klopfkorrektur, oder die 2-Hz-Abfrage plus 0,5°-Quantisierung und ±2° Rauschen verdecken
ein 2-3°-Signal. Deshalb bewusst **kein** Bitgenau-/Formel-Nachweis über TA, sondern
Indizienlage aus Punkt 1-3. Ein naiver Bin-Vergleich (RPM x MAP) sah zunächst wie ein
Gegenbeleg aus (TA-Residuum bei KR<-0,5 sogar höher) — das war ein Confounder: Klopfen tritt fast
nur bei stationär hoher Last auf, wo der Regler ohnehin anders arbeitet, und dabei nichts mit
dem Vorzeichen zu tun.

**Konsequenz:** Vorzeichen kann als "negativ = Zündrücknahme (Klopf-Retard)" geführt werden,
Einheit °KW (Skala /512 aus der Formel). Bei Bedarf noch offen: ein direkter Nachweis über eine
Referenz, die den Winkel nach Korrektur liefert (nicht PID 0x0E), oder der Abgleich mit einer
Mazda-Diagnoseanleitung. Der ECU-Soft-Limiter (siehe voriger Abschnitt) bleibt davon
unberührt: dort war `KnockRetard` bei allen 5 Eingriffen im Nahe-Null-Band.

## Byte-Sweep-Neulauf über alle Logs: Lenkgeschwindigkeit auf 0x082 gefunden (2026-09-26)

Offline (kein Fahrzeugzugang). `can_byte_search.py` mit den seit 15.09. korrigierten 29 Ankern
über alle 28 Logs >=20 MB neu laufen lassen (vorher nur 8 Logs, davon 5 noch mit dem alten,
unvollständigen Ankersatz). Nebenbei einen Absturz behoben: ein Log
(`candump-2026-09-16_090826`) enthielt Frames unterschiedlicher Länge auf derselben ID
(abgeschnittene letzte Zeile), `np.stack` scheiterte — jetzt wird auf die häufigste Länge
gefiltert. Konsolidierung: `results/can_byte_search_consolidated_2026-09-26.csv` (pro
Feld+Anker: Anzahl Logs, r min/median/max; das alte `..._consolidated.csv` vom 14.09. ist
überholt).

### Neuer Fund: `SteeringRate_Abs_maybe` + `SteeringRate_Dir_maybe` (0x082, HS_SSU)

Der Sweep zeigte `0x082` "b5-6" gegen `STEER_SPD_EPS` mit r=0,92 (4 Logs mit OBD-Traffic).
Weil `0x082` schon den Lenkwinkel trägt, ließ sich die Vermutung ohne OBD-Referenz und in
**allen** 28 Logs prüfen: Betrag gegen die Ableitung des eigenen Winkels (`d Winkel/dt`,
Zentraldifferenz über ±45 ms, Ausreißer >1500 deg/s verworfen).

- **Betrag:** 12 Bit little-endian, Startbit 44 (Byte6 = High, Byte5 obere Nibble = Low; die
  untere Nibble von Byte5 ist konstant 4). r(|Rate|) = **0,988-0,998 in allen 28 Logs**,
  Steigung 0,468-0,486 deg/s je LSB, praktisch identisch von Log zu Log.
- **Vorzeichen:** Byte7 Bit0. Korrelation mit sign(Rate) bei |Rate|>20 deg/s: -0,9987 und
  -0,9995 (zwei Logs). 1 = Winkel sinkt.
- Mit Vorzeichen decodiert (cantools, `44|12@1+ (0.5,0)` + `56|1@1+`): r=0,9926, Steigung
  0,962 gegen die Referenzableitung (Log `093544`, n=185.066).
- **Erste, naive Auswertung lag falsch:** unsigned/little-endian-Fehler und ein
  ungefilterter Wrap-Ausreißer (-18.854 deg/s) drückten r auf ~0,00. Erst Endianness prüfen
  (die Sweep-Bezeichnung `b5-6_LE` bedeutet Byte6 als High-Byte) und den Betrag statt der
  vorzeichenbehafteten Rate vergleichen.
- **Skala nicht kalibriert:** 0,5 deg/s je LSB als runder Wert angenommen; die gemessene
  Steigung liegt 3-6 % darunter, was auch von der Glättung der Referenzableitung kommen kann.
  Offen: Regressions-Offset von ca. -2 deg/s, und ein Abgleich gegen `STEER_SPD_EPS`
  (Vorzeichenkonvention beider Kanäle prüfen).
- In `MX5ND_6thGenMazda_HSCAN_extended.dbc` als `_maybe` eingetragen (Kommentare mit
  Herleitung). **Nicht im Datalake** (`CAN_SIGNAL_MAP` unverändert) — nachziehen, wenn der
  Kanal gebraucht wird, z.B. für Lenkgeschwindigkeit bei der Übersteuer-Erkennung.

### Übrige Sweep-Treffer (Kandidaten, nicht geprüft)

Nur Felder mit Treffer in mehreren Logs zählen; die r=1,0-Einzelläufer (0x211/0x243 gegen
`WheelSpeed_2`, viele IDs gegen die Kupplung) stammen aus je einem Log mit Standphase bzw.
Ties und sind Artefakte.

| Feld | Anker | Logs | r (min-max) | Einschätzung |
|---|---|---|---|---|
| `0x086` Byte4-5 | Lenkwinkel (Spearman) | 25 | 0,61-0,94 | monoton, aber nicht linear (Pearson früher ~0); vermutlich EPAS-Größe (Motorstrom/Torsion?). Bekannter, bisher unaufgelöster Rest von 0x86 |
| `0x20A` Byte3-5 | Soll-Lambda | 22 | 0,64-0,85 | Zustands-/Schubbezug (Soll-Lambda springt bei Schub auf 2,0); Bitlage wechselte früher zwischen Logs, siehe "Nächste Schritte" 12 |
| `0x200` Byte4-5 | %-Drehmoment / Pedal / MAP | 16 / 5 / 3 | 0,63-0,87 | bekannter Top-Kandidat Last-Domäne, jetzt über 16 statt 10 Logs |
| `0x4DB` (HS_DCDC) Byte2-4 | Soll-Lambda | 16 | 0,60-0,76 | neu; passt zu i-ELOOP-Rekuperation in der Schubphase, Hypothese ungeprüft (gegen `FuelCut_CAN`/Verzögerung testen) |
| `0x4FA` Byte2-3 | %-Drehmoment / ETC_ACT | 6 / 4 | 0,61-0,74 | schwach |
| `0x242` (HS_FSC2, Kamera) Byte2-4 | Querbeschleunigung | 5 | 0,61-0,70 | vermutlich Kamera-Kurvenkrümmung, schwach |

## 0x4DB (HS_DCDC) = i-ELOOP-Rekuperationszustand, an 5 Logs bestätigt (2026-09-26)

Nachtest zum Sweep-Kandidaten `0x4DB` gegen Soll-Lambda (16 Logs, r 0,60-0,76). Das Soll-Lambda
springt bei Schubabschaltung auf ~2,0 und ist deshalb ein Zustandsindikator; daraus die
Hypothese "DCDC/i-ELOOP lädt den Kondensator in der Schubphase". Geprüft gegen Gaspedal
(`APP`), Längsbeschleunigung, Bremsdruck, `FuelCut` in den Logs `163755`, `093544`,
`084511`, `081105`, `211833`. 10-Hz-Botschaft; nur Byte0 und Byte3 (Byte4=248) variieren.

- **`Byte3` = Zustand:** 8 = normal (~85 %), **4 = Rekuperation**, 11 = selten (338-2390 Frames,
  immer mit Byte4=248, Bedeutung offen). Zustand 4 tritt in 7,7-12,4 % aller Frames auf; darin
  ist das Pedal zu **100 % (APP<1)** und die Längsbeschleunigung zu 91-98 % negativ
  (< -0,03 g), in den übrigen Frames sind es nur 39-55 % bzw. 12-17 %. Umgekehrt liegt bei
  Pedal-zu nur in ~15 % der Zeit Zustand 4 an, also nicht jede Schubphase rekuperiert.
- **`Byte0`:** Bit4 = Rekuperations-Flag (in Zustand 4 immer 1, sonst nie), Bits 7-5 = Stufe
  0-4 (Rohwerte 22/54/86/118/150 bzw. 17/50/82/115/148, untere Nibble variiert). Die Stufe
  fällt im Lauf einer Verzögerung meist stufenweise ab (86 -> 54 -> 22). Bedeutung
  (Ladeleistung, Ladestrom oder Kondensator-Ladezustand) offen; Korrelation mit Speed in
  Zustand 4 nur 0,51.
- **Nicht deckungsgleich mit `FuelCut`:** es gibt Frames mit FuelCut=1 und Zustand 8 und
  umgekehrt — die beiden Bits beschreiben verwandte, aber verschiedene Zustände.
- Das Rohbyte-Korrelieren gegen `FuelCut` allein hätte es nur als r~0,7 stehen lassen; erst
  der Vergleich gegen Gaspedal/Verzögerung (100 %) macht den Fund belastbar.
- In der DBC als `DCDC_State_maybe`, `DCDC_RegenFlag_maybe`, `DCDC_RegenLevel_maybe`
  eingetragen (`BO_ 1243`, cantools-Decode geprüft: Flag=1 in 100 % der Zustand-4-Frames,
  0 % sonst; P(APP<1 | Zustand 4)=0,996). Nicht im Datalake. Der Nachbar `0x08A` (100 Hz,
  ebenfalls DCDC) bleibt offen: Byte1 zeigt r=0,53 gegen `FuelCut`, Byte5-6 r=-0,34 — noch
  nichts Eindeutiges.
- Mögliche Relevanz fürs Fahrleistungsmodell (nicht geprüft): Zustand 4 markiert Schubphasen,
  in denen der Generator zusätzlich bremst. Ob sich das Schleppmoment in
  `engine_braking_analysis.py` zwischen Zustand 4 und 8 unterscheidet, wäre ein einfacher Test.

## Soft-Limiter offline: Ereignis-Bitdiff und zwei Hypothesen, kein Auslöser gefunden (2026-09-26)

Erneute Suche nach dem Auslöser des ECU-Soft-Limiters (siehe 2026-09-20) an den vorhandenen
Logs `163755` (4 Eingriffe) und `233436` (2 Eingriffe + 1 Kontrollzug ohne Eingriff, Gang 4,
Peak 7136 U/min). Eingriffsbeginn = erste Abtastung mit `ETC_ACT` < 88 % bei `APP` >= 99 %.
Beginne (Log-Sekunden, Gang, U/min): 436,3 (3, 7146), 481,7 (3, 7155), 847,8 (2, 7386),
938,4 (2, 7355) | 273,9 (3, 7139), 630,2 (3, 7216).

1. **Ereignis-Bitdiff** (`can_event_bit_diff.py --event window`, Fenster kurz vor dem Beginn
   gegen die Vorlaufphase desselben Vollgaszugs bzw. den Kontrollzug): in beiden Logs treffen
   dieselben Bits an, nämlich `0x08A` Bit 14/54 (DCDC), `0x200` Bit 28, `0x45A` Bit 46,
   `0x49C` Bit 58-60, `0x4D4` Bit 6/23/29/30 (jeweils Lift 0,44-0,77, ausserhalb <= 0,12).
   **Auf Rauschniveau:** nur 2 bzw. 4 Ereignisse, und die Fenster liegen im Drehzahlmaximum
   (>7000 U/min), sodass jedes drehzahl-, last- oder zustandsabhängige Bit mitgeht. Nicht
   als Auslöser gewertet, nur als Kandidatenliste notiert. Ein Ergebnis mit dem breiteren
   Fenster (±0,5 s um den Beginn) enthielt zusätzlich `0x4DB` Rekuperationsstufe — das ist
   eine Folge des Eingriffs (Schub danach), keine Ursache.
2. **"Vorhergesagte Drehzahl" als Schwelle** (RPM + Anstieg × Vorlauf): die Streuung des
   Beginn-RPM steigt mit jedem Vorlauf (Standardabweichung 111 U/min bei 0 s auf 165 U/min
   bei 0,3 s). Anstiegsrate am Beginn: Gang 3 340-470 U/min/s, Gang 2 740-750 U/min/s. Damit
   ist die Gangabhängigkeit (Gang 2 ~7355-7386, Gang 3 ~7139-7216) **nicht** durch die
   Anstiegsrate erklärbar — diese Hypothese aus dem 20.09.-Eintrag ist widerlegt.
3. **Zeitgeber "Dauer über 7000 U/min":** Dauer bis zum Beginn 0,46-0,60 s bei 5 Eingriffen
   (der sechste, `273,9`, setzt schon beim ersten Überschreiten ein, Dauer 0), aber der
   Kontrollzug (Gang 4, 7136 U/min) blieb 0,74 s über 7000 ohne Eingriff. Kein reiner
   Zeitgeber. Hinweis: dieser Kontrollzug lag mit 7136 knapp unter der Gang-3-Schwelle
   (~7139-7216); der zweite Kontrollzug aus dem Eintrag vom 20.09. (Gang 4, 7297 U/min, ohne
   Eingriff) liegt darüber. Die Schwellen wären damit nicht monoton in der Gangnummer
   (Gang 2 ~7370, Gang 3 ~7150, Gang 4 > 7300) — sofern der Gang-4-Zug überhaupt bei vollem
   Pedal lief (dort fiel APP schon selbst ab).

**Stand:** der Auslöser bleibt offen. Mit 6 Eingriffen und 2 Kontrollen lässt sich keine der
Hypothesen (Drehzahl, Anstieg, Zeit, Klopfen, Schlupf) tragfähig trennen. Sinnvoll wäre neue
Fahrdaten: gezielte Vollgaszüge in Gang 2, 3 und 4 bis in die Begrenzung, damit sich Gang,
Drehzahl, Temperatur (Öl/Kühlwasser/Ansaugluft) und Last entkoppeln lassen. Die Kandidaten
aus 1. dann an diesen Zügen gegenprüfen.

## Familien-Clusterung unbelegter Bytes: nur Zähler-Familien und ein offenes Duplikat (2026-09-26)

Neues Skript `scripts/can_field_families.py`: alle unbelegten Bytes und Byte-Paare der DBC
(rund 300 je Log, ohne Konstanten/Flags mit <8 Werten) plus alle Datalake-Kanäle des Logs
auf ein 10-Hz-Raster, monotone Reihen (Zähler, Kilometerstand) verworfen, 20-s-Trend
abgezogen, Spearman-Rang-Korrelation untereinander. Kanten zählen nur, wenn sie in >=4 von 6
grossen Logs (`081105`, `163711`, `084511`, `083214`, `084853`, `093544`) mit Median-|r| >= 0,90
halten (Nachbarschaft zu bekannten Kanälen ab 0,7).

**Ergebnis: 5 Familien über 6/6 Logs, aber praktisch nur Zähler.** Prüfung der Schrittweiten
je Byte (häufigster Schritt mod 256) zeigt, dass die Familien synchron laufende Rollzähler
sind, die verschiedene Botschaften eines Steuergeräts teilen:

| Familie | Mitglieder | Befund |
|---|---|---|
| RCM | `0x075` B0, `0x076` B0 | Zähler, Schritt +5, r=0,998 |
| ABS | `0x078` B6, `0x211` B4, `0x21E` B7 | Zähler (Schritt 16 bzw. 255), r 0,97-0,98 |
| PCM | `0x167` B3, `0x200` B6 | Zähler (Schritt 32 bzw. 2), r 0,98-0,99 |
| Kamera | `0x242` B0, `0x243` B0-7 | Zähler (Schritt 16), r=0,998 |
| **`0x42B` B4-6 ~ `0x4FA` B0-2** | — | **kein Zähler**: 99 % der Schritte 0, 8-11 verschiedene Werte, r 0,97-0,99. Byte0 von `0x4FA` nimmt Werte in der Form 1024·k (Bit 2-6 einzeln gesetzt, ein Zustandsbyte), Byte1 = 35-40. Wechselt bei Fahrt/Stillstand (Anfahren, Halt), keine Korrelation mit den bekannten Kanälen (|r| <= 0,18). Bedeutung offen |

Nebengewinn (aus dem Deep-Search-Plan): diese Zähler sind jetzt benannt und lassen sich aus
künftigen Sweeps herausnehmen; sie erklären einen Teil der Zufallstreffer früherer Läufe.
Einziger benannter Nachbar: `0x200` Byte4-5 korreliert in 6/6 Logs mit `APP` (0,86), `%`-Drehmoment
(0,78), Längsbeschleunigung (0,73), `MAP` (0,72) — Last-Domäne, bekannt (siehe Sweep-Neulauf).
**Fazit:** die Clusterung zeigt, dass es unter den unbelegten Bytes kaum "versteckte
Duplikate bekannter Größen" gibt; die Ausbeute liegt bei Zuständen/Ereignissen
(`0x4FA`/`0x42B`, `0x4DB`) und Einzelfeldern (`0x086` Byte4-5), nicht bei Familien.

## 0x086 Byte4-5 aufgelöst: zweite, nullpunktstabile Winkelspur (2026-09-26)

Aus dem Sweep-Neulauf (`0x086` Byte4-5 gegen den Lenkwinkel, 25 Logs, r 0,61-0,94 nur
monoton-nichtlinear) — der seit 15.09. offene Rest von 0x86 ("Byte4-5 unidentifiziert").
Byte4 zeigt über dem Lenkwinkel einen Sägezahn (232 bei 0°, +0,62 pro Grad, Wrap alle ~410°),
Byte5 hat nur 64 verschiedene Werte (Bit3=1, Bit2=0 konstant, obere Nibble 16 Stufen). Das
erklärt die schwache lineare Korrelation, das Signal ist **modulo** (Pearson auf einem
Sägezahn ~0).

- **Deutung:** Byte4 ist das untere Byte von `SteeringAngle_EPAS_Coarse` (26|11, 1,6°/LSB, die
  Bits liefen bis in Byte4 hinein), und die obere Nibble von Byte5 sind die **4 fehlenden
  Feinbits desselben Winkels**. Zusammen: 15 Bit `26|15@0+`, 0,1°/LSB, `raw*0,1-1600` —
  exakt die Auflösung und Codierung des primären `SteeringAngle_EPAS` (6|15) derselben
  Botschaft.
- **Zirkuläre Prüfung** (raw12 = Byte4<<4 | Byte5>>4 gegen `10*Winkel` mod 4096): Skala 10,0
  Zähler/Grad in allen Logs, Konzentration R=1,000.
- **Entscheidend — Nullpunkt:** Median-Versatz gegen den absoluten SSU-Winkel (`0x082`), vier
  Logs (`093544`, `081105`, `084511`, `084853`): **0,10 / 0,65 / 0,03 / 0,00°** für die neue
  Spur, dagegen **-4,47 / +10,00 / -3,90 / +2,62°** für das primäre `SteeringAngle_EPAS`
  (das bekanntlich pro Log eine Nullpunktkorrektur braucht). 90 %-Perzentil der Restabweichung
  0,75-2,05° (Interpolationsschätzung, keine synchronen Abtastungen, hauptsächlich Zeitversatz
  bei schnellen Lenkbewegungen).
- **Konsequenz:** die neue Spur ist eine zweite, nullpunktstabile Winkelquelle auf 0x086.
  Für CAN-Logs, die `0x082` nicht enthalten, ist sie der bessere Ersatz als
  `SteeringAngle_EPAS`. DBC: `SteeringAngle_EPAS_Coarse` wurde zu
  `SteeringAngle_EPAS_Abs_maybe` (`26|15@0+ (0.1,-1600)`), cantools-Decode geprüft (30,0° ->
  30,0). Unerklärt bleiben die unteren Bits von Byte5 (Werte 0-3 auf Bit1-0).
- Erster Versuch bei dieser Untersuchung war eine "12-Bit-Wrap-Kopie" auf Byte4-5, das
  überlappte in der DBC mit `Coarse` und ließ sich erst durch den Überlappungsfehler von
  cantools erklären: die beiden waren dasselbe Signal.

## 0x20A (HS_PCM_w_i_ELOOP): Motorzustand und ein Teilmengen-Schubbit (2026-09-26)

Sweep-Treffer `0x20A` Byte3-5 gegen Soll-Lambda (22 Logs, r 0,64-0,85) und die frühere
Beobachtung, dass die Bitlage zwischen Logs wechselte (siehe "Nächste Schritte" 12). Die
Botschaft ist 8 Byte / 66 Hz; Byte5=0, Byte6=15, Byte7=128 konstant, Byte1-3 variieren
(analog, nicht ausgewertet), Byte0 und Byte4 sind Zustandsbytes:

- **Byte4 Bit7 = 0 (`FuelNotCut_maybe`)** ist die Teilmenge einer Schubphase: P(Bit=0 | Soll-
  Lambda > 1,9) = 0,81/0,85/0,83 in drei Logs, P(Schub | Bit=0) = 0,95/0,96/0,77, nie bei
  Gaspedal >= 1 (0,000). Das erklärt den Lambda-Treffer, aber `FuelCut` (0x0FD) ist die
  bessere Größe (P(FuelCut | Schub) = 0,98/0,98/0,91). Bitlage-Wechsel: hier nicht
  reproduziert, das Bit sitzt in allen drei geprüften Logs auf derselben Position; vermutlich
  waren die früheren Wechsel Suchartefakte breiter Byte-Paare (nicht einzeln nachgeprüft).
- **Byte0 = Motorzustand (`EngineState_raw_maybe`):** 17-54 (meist 53) = Zündung an, Motor
  steht (RPM ~1, Kühlwasser = Umgebung); 86 = Anlassen (2 Frames, Kupplung 198); 117/118 =
  Motor läuft (117 im Leerlauf/Warmlauf, 118 überwiegend Fahrt; Bit0/1 wechseln);
  245/246 = Motor steht nach dem Lauf (RPM ~20, Kühlwasser 90 °C, nur in `081105`,
  vermutlich i-stop). Aus zwei Logs, Zuordnung nicht referenzgestützt.
- Beides in der DBC als `_maybe` eingetragen (`BO_ 522`), cantools-Decode geprüft.
- Kein neues analoges Signal; **`0x20A` ist damit als Zustandsbotschaft eingeordnet** und kann aus
  der Suche nach analogen Kanälen herausgenommen werden.

## 0x200 Byte4-5 ist nicht das Motormoment; 0x4FA nur teilweise eingeordnet (2026-09-26)

**0x200 Byte4-5** (Last-Domäne, zuletzt r=0,72-0,94 gegen Pedal/Drehmoment in 6-16 Logs). Test,
ob es ein echtes Motormoment in Nm ist: Vergleich gegen ein kinematisches Referenzmoment
(Beschleunigung aus `VehicleSpeed`, Fahrwiderstände und Übersetzungen aus
`drivetrain_model_validation.py`, nur eingekuppelt, Gang 2-6, Pedal > 0,5 %, > 1500 U/min):

| Größe | R² gegen das kinematische Moment (Logs `163755` / `093544`) |
|---|---|
| OBD-`EnginePercentTorque_CAN` (PID 0x62) | 0,88 / 0,91 |
| `0x200` Byte4-5 (raw - 32768) | 0,49 / 0,60 |

Die Nm-je-Zähler-Steigung schwankt zwischen 0,50 und 0,84 (fünf Logs), der Achsenabschnitt
zwischen 10 und 44 Nm — also **kein** gut kalibrierbares Moment. Die Beziehung zum
OBD-%Moment ist konvex (raw ~178 bei 80-100 %, ~34 bei 20-40 %, ~ -22 bei 0-20 %). Am Limiter
fällt es sanft mit, nicht sprunghaft wie das OBD-%Moment. Eher ein Fahrerwunsch- oder
Indiziertes-Moment-Signal als das abgegebene Moment. Nicht in die DBC.

**0x4FA / 0x42B (Familie, siehe vorheriger Abschnitt):** `0x4FA` Byte0 ist 0 bei Motor aus, im
Betrieb überwiegend 4 und steigt mit Last (128 bei Pedal 100 % und 5600 U/min, 104/108 bei
Pedal 90-96 %) — Bitfeld einer Lastzuordnung, kein Gang (Kreuztabelle gegen `Gear_CAN`
ohne Struktur). Byte1 = 34-40 (0 bei Motor aus) korreliert mit der Ansauglufttemperatur
(r=-0,71 in einem Log) und Drehzahl (0,41), nicht mit dem Rekuperationszustand. Deutung offen.

**Einzelbeobachtung zum Limiter:** in `163755` fällt das OBD-%Moment bei einem Eingriff
(t=847,2 s, Gang 2) schon von 93 auf 58 %, wenn die Drosselklappe (`ETC_ACT`) noch bei 92°
steht (0,6 s vor deren Abfall, bei ~6970 U/min statt 7385). Das deutet auf einen früheren
Drehmomenteingriff (z.B. Zündung) hin. Nicht verwertet: das %Moment ist mit ~0,15 s
Abtastung zu grob und in vier der sechs Ereignisse lückenhaft; ein Onset über %Moment statt
`ETC_ACT` bräuchte neue Züge mit mehr Abtastpunkten.

## Offline-Ausbeute: 30 neue bzw. korrigierte Signale aus den vorhandenen Logs (2026-09-26)

Ohne Fahrzeugzugang, nur die 29 Logs >= 20 MB. Plan: `docs/plans/can-offline-ausbeute-plan.md`,
Katalog aller neuen und offenen Werte mit Fahrzeugtests: `docs/status/can-open-fields.md`.
Referenzlog `candump-2026-09-18_093544`: ohne DBC-Signal variierten vorher 1311 von 1977 Bits,
jetzt 1124.

### Neue Werkzeuge
- `scripts/can_offline_lab.py`: Frames je ID als numpy, Cache in `data/can/cache/*.npz` (Aufbau
  aller Logs 3 min, danach Sekunden je Analyse), vektorisiertes Dekodieren in DBC-Bitnummerierung
  (Selbsttest gegen cantools), Zeitraster ohne Uhrsprung-Lücken.
- `scripts/can_rare_bits.py`: **Katalog seltener Bits** (Minderheitszustand <= 2 % im Log), jede
  Episode mit Fahrzustand. Vom Bit aus statt vom Ereignis aus - das hat den TCS-Eingriff gefunden.
- `scripts/can_natural_events.py`: natürliche Experimente (Rückwärtsfahrt über das
  Gierraten-Vorzeichen, Motorstart/-stopp, Kupplung, Leerlauf, Bremse, Blinker, Licht, Tür, kalt,
  Hochdrehzahl, Stillstand) jeweils gegen eine gleichartige Kontrolle.
- `scripts/can_anchor_sweep.py`: Sweep mit ~80 Ankern inkl. abgeleiteter Größen
  (Kraftstoffstrom, Steigung, Gierrate aus Rädern, Gierabweichung, Schlupf, Trip-Mittelwerte,
  Batteriespannung ...), bitgenau freie Felder, Spearman roh + Pearson trendbereinigt.
- `scripts/can_field_inspect.py` (ein Feld gegen alle Anker), `scripts/can_open_fields.py`
  (Rest-Budget offener Felder).
- `can_log_parser.OBD_CHANNELS`: PID 0x42 (Batteriespannung) ergänzt.

### Funde (Details in den DBC-Kommentaren)
1. **Traktionskontrolle (lange offen):** 0x211 Bit 40 (`TCS_Active_maybe`) in 6 Episoden/5 Logs,
   alle am Kurvenausgang mit Hinterachsschlupf 0,6-4,4 km/h und 0,45-0,8 g quer. In den zwei
   längsten fällt das Motormoment bei konstantem Pedal (083214 t=45,5 s: 67 -> 7 %). Dazu
   0x211 Byte2-3 (`TCS_TorqueRequest_maybe`: 0xFFFE = keine Begrenzung, im Eingriff raw-32768 =
   -98..632, r=0,77 gegen das Moment), Byte6 Bit5 (Anforderung aktiv) und 0x415 Byte0 = 6
   (DSC-Leuchte blinkt). **`ABS_Active` wird dabei nicht gesetzt** - die Frage vom 15.09. ist
   beantwortet. Auch die damals verworfene Stelle (171047 t=726,2 s) trägt Bit 40 für 0,26 s:
   der Rarity-Scan verlangte >= 80 % Setzquote im 37-s-Fenster und konnte ein 0,26-s-Flag nie
   sehen. Geradeaus-Schlupf bis 14 km/h ohne Querbeschleunigung setzt das Bit nicht.
2. **0x211 Bit 43 (`HighDecel_maybe`):** gesetzt ab ~0,55-0,6 g Verzögerung (96 % bei
   -0,68..-0,85 g, 2 % bei -0,32..-0,41 g), unabhängig von v (26-224 km/h) und nicht vom Druck
   allein (73 bar im Stand nie). Nebenbei: bei drei harten Bremsungen am 15.09. blinkte der
   Warnblinker ohne Schalter (0x09A `Turn`=3, `HAZ_SW`=0) = Notbremssignal.
3. **Rückwärtsgang:** 0x445 Byte0 Bit7 (`ReverseGear`, HS_IC_PSM_MZ). Rückwärtsfahrt offline
   über das umgekehrte Vorzeichen Gierrate/Lenkwinkel erkannt; bei `ReverseGear`=1 umgekehrt in
   99,7 % (n=1195), sonst 0,4 % (n=13.930). `MT_Gear_Actual` zeigt dabei 0, `Reverse_Flag_maybe`
   (0x9F) ist in keinem Log je gesetzt.
4. **Kraftstoffzähler:** 0x420 Byte2-3, umlaufend; gefunden erst mit einer Suche nach Zählern mit
   variabler Rate (alle früheren Sweeps verwarfen monotone Reihen). Zuwachsrate gegen
   Moment*Drehzahl r=0,992 (5 Logs), gegen OBD-Luftmasse/(14,7*Soll-Lambda) r=0,99-0,999 in 20 von
   24 Logs, **1750-1850 Schritte/g** (~0,75 uL). Leerlauf ~300/s = 0,8 l/h, Schub ~25/s. Einzelne
   Sprünge > 5000 in 3 Logs. Tankgeber als Gegenprobe zu verrauscht (Tanken zwischen Logs).
5. **Wegzähler:** 0x420 Byte1 (`Travel_distance_related`) r=1,000 gegen integrierte
   Geschwindigkeit, 0,209 m/Schritt in drei Logs gleich.
6. **Außentemperatur korrigiert:** die Formel vom 15.09. (55|16 signed, 0,0025, +32) liefert in
   allen 29 Logs 25,7-25,9 °C. Byte6 ist konstant 246, der Wert steckt in Byte7 (48-114): morgens
   niedrig, nachmittags hoch, nachts niedriger, nach kurzem Abstellen erhöht und während der Fahrt
   fallend (Stauwärme). Die damalige Spanne 3,8-25,9 °C kam vom Init-Wert 0xD400. Vorläufig
   0,3477*raw-6,3 °C gegen die Ansauglufttemperatur bei 10 Kaltstarts (r=0,987, RMSE 1,2 K). PID
   0x46 wird nicht unterstützt, also keine OBD-Referenz.
7. **Spannungen:** 0x08A 19|10 = Bordnetz 0,02 V/LSB (r=0,9986 gegen PID 0x42, höchstes Bit =
   10,24 V immer gesetzt); 0x08A 13|10 (+Kopie 53|10) = i-ELOOP-Kondensator 13,8-24,6 V bei
   angenommenen 0,04 V/LSB, steigt in der Rekuperation um +0,43 V/s, fällt sonst (-0,2 V/s), steht
   bei Motor aus. 0x43F 19|10 = BCM-Versorgung 0,016 V/LSB, konstant 0,68 V unter PCM/DCDC.
   0x45A = Batteriesensor: Spannung 45|13 (1/512 V, Einbruch auf 9,65 V beim Anlassen), Strom
   roh 3|12 (~3665 aus / ~3730 lädt / ~2900 Anlassen), Byte3 = Batterietemperatur raw-40 (r=0,966).
8. **Temperaturen:** 0x4F7 Byte0 = 48 bei Kühlwasser <= 55 °C, in 21/21 Übergängen exakt bei 55,0 °C
   aus (Kaltlauf-Leuchte). 0x075 Byte6 = RCM-Temperatur raw-103 (Kaltstarts r=0,980).
9. **i-stop:** 97 automatische Stopps in den Logs. 0x0FD Bit0/6 und 0x09F Bit16 = Motor läuft
   (1,000/0,03); 0x130 Bit30 + 0x167 Bit22 = Stoppanforderung 0,85 s vor dem Drehzahlabfall;
   0x130 Bit0/10 0,58 s davor; 0x130 Bit19 + 0x050 Bit20 = automatisch gestoppt; 0x130 Bit20
   vor jedem Stopp gesetzt, in der Warmlaufphase 0 (vermutlich i-stop-bereit).
10. **Bremse/Tür:** 0x167 Byte2 Bit3/2/0 = Bremsschalter im PCM (1,000 bei > 2 bar, 0,018 sonst),
    0x43E Bit53 = Bremsleuchte, 0x43E Bit30 = eine Tür offen (1,000/0,0002), 0x415 Bit13
    (`BrakeRelated_weak_maybe`) ebenfalls ein Bremsschalterbit (0,918/0,0003).
11. **Frontkamera:** 0x35F 4|7 = erkanntes Tempolimit in km/h (30…120, 0 = kein Limit, passend
    zur gefahrenen v); 0x242 Byte3 = Spurkrümmung, r=0,94-0,97 gegen Gierrate/v bei > 60 km/h,
    0,3 1/km je Schritt, 0,4-0,8 s verzögert; 0x242 LINE1/LINE2 = Querversatz in der Spur,
    Sägezahn bei 233 Spurwechseln mit Sprung 335 Schritten (~1 cm/LSB bei 3,35 m); 0x245 Byte4/0
    korrelieren mit Krümmung bzw. Versatzdifferenz (r=0,88).
12. **DSC_Status umgedeutet:** 0x415 Byte0 ist ein Kontrollleuchten-Byte (114 = Lampentest für
    25 Frames nach Zündung EIN, 98 beim Abstellen). Bit 4 leuchtet nur im Lampentest, 0 heißt also
    "DSC-OFF-Leuchte aus", nicht "DSC aus".

### Verworfen / Fallstricke
- **Scheinfund Licht:** 0x20A Bit9, 0x4FA Bit2, 0x42B Bit42 sahen nach Abblendlicht aus
  (P=0,7-0,85 zu 0,0000). `Headlight` ist aber bei fast jeder Fahrt > 0 (Tagfahrlicht), die Bits
  hängen am laufenden Motor.
- **Trendbereinigte Korrelation gegen langsame Anker** (Luftdruck, Außentemperatur, Temperaturen,
  Batteriespannung) erzeugt am Zündungs-/Startsprung Scheinkorrelationen bis 1,0 mit jedem Feld,
  das beim Start den Wert wechselt. Langsame Anker werden jetzt nur roh (Spearman) gewertet.
- **Speicherfehler:** `candump-2026-09-11_201950` reicht wegen des Uhrsprungs scheinbar über 19 h;
  ein 10-Hz-Raster darüber belegte 24 GB. `can_offline_lab.grid()` lässt Lücken > 2 s jetzt aus.
- 0x4D4 (ab Zündung 0, Werte erscheinen nach Minuten) ist kein Trip-Mittelwert; vermutlich
  Fahrbewertung/Eco-Monitor, offline nicht zu klären. 0x3D2 ist eine gemultiplexte CMU-Tabelle.
- 0x4DA Byte3 Bit6 (1,4 % der Zeit, im Schub) ist nicht deckungsgleich mit `FuelCut`.
- Zähler mit variabler Rate gegen die Geschwindigkeit: nur 0x420 Byte1 (s. o.); 0x4FE, 0x45B,
  0x21D, 0x4DA negativ.

### Datalake
`CAN_SIGNAL_MAP` um 19 Kanäle erweitert (u. a. `SystemVoltage_CAN`, `iELOOP_CapVoltage_CAN`,
`BatteryVoltage_CAN`, `BatteryTemp_CAN`, `AmbientTemp_CAN`, `TCS_*_CAN`, `HighDecel_CAN`,
`ReverseGear_CAN`, `BrakeSwitch_CAN`, `EngineRunning_CAN`, `iStop_Stopped_CAN`,
`SpeedLimitSign_CAN`, `LaneCurvature_CAN`, `SteeringRateAbs_CAN`) plus **`FuelRate_CAN` (g/s)**,
abgeleitet aus dem Kraftstoffzähler. `SCHEMA_VERSION` 3 -> 4.

### Nachtrag: zwei Punkte aus Plan-Schritt 6 (2026-09-26)
- **Rekuperation bremst messbar, aber schwach:** Schubphasen mit FuelCut, eingekuppelt, ohne
  Bremse, Gang 2-6, > 30 km/h, verglichen in Zellen gleicher Gang/Drehzahl/Geschwindigkeit
  (Verzögerung aus den Radgeschwindigkeiten der Vorderachse, 18 Zellen mit je > 50 Proben):
  `DCDC_State_maybe`=4 verzögert im Mittel 0,0042 g stärker als Zustand 8 (Median 0,0049 g, in
  83 % der Zellen stärker), bei 1150 kg ~47 N bzw. ~1,3 kW bei 100 km/h. Für
  `engine_braking_analysis.py` eine kleine Korrektur, nicht eingebaut.
- **WOT-Kriterium mit dem echten Soll-Lambda (PID 0x44):** Anfettung nur bei Pedal >= 95 %
  (Median 0,850; Quantile 5/50/95 % = 0,841/0,850/0,971), bei 0-95 % Pedal Median 0,99 und
  höchstens 2 % unter 0,9. `ETC` >= 80 % allein: nur 52 % unter 0,9. Empfehlung: APP >= 95 % UND
  `LambdaCommanded_CAN` < 0,9.

### Nachtrag: weitere Felder (2026-09-26, später)
- **0x3D1 Byte5 + Byte6 Bit7..2 = Service-Restdistanz** (`Service_DistanceRemaining_maybe`, 14 Bit):
  zählt 0,952 Schritte je km integrierter `VehicleSpeed` herunter (513 auf 538,8 km), über alle
  29 Logs lückenlos stetig (Endwert = Startwert des nächsten Logs), 4008 km am 12.09. -> 3437 km
  am 19.09.; einzige Lücke 41 km zwischen 16.09. und 17.09. (Fahrten ohne Logger). Das
  Community-Signal `Mileage` (39|22) schloss Byte4 mit ein und lieferte deshalb Müll - ersetzt.
  Nebenbefund: die ~5 % Differenz passt dazu, dass `VehicleSpeed` etwas über der Tachostrecke liegt.
- **0x200 Byte2-3** (`PCM_TorqueLoss_raw_maybe`, raw-32768 wie Byte4-5): im Mittel -19..-26,
  in der Rekuperation -30..-36, bei kaltem Motor in 2/3 Logs -40..-49, keine Korrelation mit
  Pedal/Moment -> Hypothese Verlust-/Nebenaggregate-Lastmoment.
- **0x20A Byte0 Bit1..0 + Byte1 Bit7..2** ist ein 8-Bit-Feld (`PCM_20A_Ramp_raw_maybe`), steigt bei
  Volllast und im Schub, fällt bei Teillast, keine Ankerkorrelation. Die "117/118-Wechsel" von
  `EngineState_raw_maybe` waren dessen oberste Bits -> `EngineState_raw_maybe` auf 7|6 gekürzt.
- **0x09B Bit 2** (11-29 % der Zeit, ~10-s-Episoden): im Leerlauf sinkt dabei der
  Batteriesensor-Strom in 6/6 Logs um ~100 Schritte und die Spannung leicht -> großer
  elektrischer Verbraucher, vermutlich Kühlerlüfter. Bestätigt nebenbei die Stromrichtung von
  `BattSensor_Current_raw_maybe` (kleiner = mehr Entladung).
- **0x4DF (DCDC, ~1,6 Hz) Byte0/Byte5:** beim Kaltstart r=0,980/0,994 gegen die Ansaugluft, steigen je
  Fahrt, aber 1,44 bzw. 2,24 K/Schritt - temperaturabhängig, keine Standardkodierung.
- **Negativ:** 0x21D-Episoden (Stand, Kupplung) zeigen keinen Steigungsunterschied
  (|Steigung| 0,0065 gegen 0,0057 g) -> keine Berganfahrhilfe; 0x4D4 gegen i-stop-Zeit,
  Rekuperations-/Leerlauf-/Schubanteil und gleitende Mittel: Vorzeichen wechseln zwischen Logs,
  offline nicht zu klären.
- **Taktanalyse (Plan-Schritt 4):** 99 von 101 Broadcast-IDs sind streng periodisch (< 5 % der
  Abstände weichen um mehr als 50 % vom Median ab); nur 0x3D2 (CMU-Tabelle, Schübe) und 0x046
  (nur in einem Log) nicht. Kein Hinweis auf ereignisgetriebene Botschaften.
- **`SteeringRate_Abs_maybe` gegen EPS-DID 0x3301 (`STEER_SPD_EPS`):** r=0,985-0,993 in 4 Logs,
  EPS_raw = 0,241-0,247 * CAN-Wert; bei 4 deg/s je EPS-Schritt wäre die CAN-Skala 0,49 statt 0,5.
- **Zwischen-Log-Konstanten (Plan-Schritt 5):** 19 Bits sind je Log konstant, aber zwischen Logs
  verschieden. Außer Temperatur-/Countdown-Oberbits bilden 0x340 Bits 26/28/29/31, 0x344 Bits 6/7
  und 0x09F Bit 40 zwei Log-Gruppen zu je 14 (Pendelfahrten morgens vs. Mittag/Nachmittag/
  Wochenende). Innerhalb eines Logs wechseln sie nur im Stand bei offener Fahrertür bzw. nach
  Zündung AUS/Verdeckbewegung (093544: 5,1 s, 763,7 s, 2775,1 s). Hypothese Beifahrer-/Gurtstatus
  (opendbc: 0x340 `SEATBELT`), offline nicht entscheidbar -> Test C12 im Katalog.
- **Korrektur Kraftstoffzähler:** nach dem ersten Datalake-Lauf hatte `FuelRate_CAN` Median 0 - die
  Frame-Inkremente kommen nur in 256er-Schritten. Byte3 von 0x420 ist in allen Logs konstant 51/52;
  der Zähler ist **nur Byte2** (8 Bit): ~7,0 Schritte/g, ~0,142 g bzw. ~0,19 ml je Schritt,
  Leerlauf ~1,2 Schritte/s. Die Kalibrierung (Verhältnis zur Luftmasse) bleibt, nur durch 256 geteilt.
  `FuelRate_CAN` wird jetzt über ein 2-s-Fenster gebildet (Mittelwert im synthetischen Test exakt).
  Außerdem filtert `ingest_can()` Init-/Ungültig-Werte (Batterietemperatur 215 = Rohwert 255,
  Außentemperatur -6,3 = Rohwert 0, Spannungen 0 V). `SCHEMA_VERSION` 5.
- **0x4D9 Byte7:** meist 0, in 0,8 % der Zeit 1-21 (2544 Einsätze über alle Logs), in allen
  ABS-/TCS-/Starkbrems-Ereignissen gesetzt. Einsatzwahrscheinlichkeit steigt mit |Längs-| (bis 9 %
  bei < -0,6 g) und Querbeschleunigung; an den Einsätzen ist der Ruck doppelt so hoch wie zu
  zufälligen Zeitpunkten (0,21 gegen 0,11 g/s). Hypothese: Bewertung von G-Wechseln (i-DM-artig).
- **0x4FE** ist eine Tabellenübertragung (Byte0-1 = 10-Bit-Adresse, +1 je 0,3 s, ~1280 Einträge;
  Byte2-7 sechs Werte je Adresse), kein Kilometerzähler (opendbc `MILAGE_MAYBE` passt nicht).
- **Fahrbahnsteigung gefunden:** 0x49C (HS_IC) Byte7 Bit7..1 (`RoadIncline_maybe`, (raw-32) %), gegen
  den abgeleiteten Steigungsanker r=0,82-0,96 in 16 von 19 Logs, gepoolt r=0,875 (n=232.412), ~1 % je
  Stufe (Stufenmediane 0,6/1,6/2,8/3,8/4,5 %), + = bergauf. Gefunden erst mit dem synthetischen Anker
  'slope' - die 0x49C-Bits standen am 26.09. schon auf der Soft-Limiter-Kandidatenliste (dort als
  Zufall gewertet, zu Recht: die Steigung hat mit dem Limiter nichts zu tun).
- **Bug unterwegs:** der neue PID-0x34-Dekoder bekam den Rohwert als float (`>>` schlug fehl) und
  brach `can_log_parser.py` für Logs mit 0x34-Antworten (Einmal-Erhebung 15./16.09.) ab - behoben
  (`int(r)`), betroffene Logs neu dekodiert.
- **Zweiter Sweep** mit geglätteten abgeleiteten Ankern (Steigung 5 s, Gierabweichung, Krümmung,
  Schlupf) und roher Rangkorrelation für alle Anker: keine neuen unbelegten Felder über der
  Schwelle (nur bekannte 0x200 Byte4-5 und schwache 0x4FA Byte2-3 r~0,65, Kamera-Bytes ~0,7 gegen v).
- **Datalake** neu gebaut (Schema 5, danach die zwei vom 0x34-Bug betroffenen Logs nachdekodiert und
  inkrementell nachgezogen): `FuelRate_CAN` Mittel 0,83 g/s, max 10,3 g/s; `AmbientTemp_CAN`
  10,5-33,6 °C; `BatteryTemp_CAN` 13-35 °C; keine Init-Werte mehr.
- Hinweis für Test C9: die Handy-App hat PID 0x3C (Katalysatortemperatur) in den .dlg-Logs vom
  20.-25.08. schon abgefragt (300-900 °C); zeitgleich mit einem CAN-Log gibt es aber nur 20 Samples
  (12.09. 211851, konstant ~370 °C) - zu wenig, um 0x4DA offline zu prüfen.

## Fahrtag 26.09.: fünfter No-RTC-Fall (6 Logs um 6,5 Tage falsch), Dongle-Konflikt durch den Pi-Poller, Fahrzeugtests C3/C7/C12 (2026-09-26 abends)

Nutzer: Logs von heute auswerten (CAN + dlg), Zeiten prüfen ("Pi war zwischendurch stromlos"),
dazu die gemachten Tests (1-2 Vollbremsungen, Start aus dem Stand, Tanken + Tageskilometerzähler
zurückgesetzt, blaue Shiftlights vor dem Schalten, Ein-/Anschnall-Reihenfolge Fahrer/Beifahrer
im ersten Log) und ein möglicher Konflikt zwischen OBD-Dongle und unserem Mode-1/22-Polling.

### Zeitkorrektur: die "neuen" Logs vom 19./20.09. waren die Fahrten vom 26.09.

Auf dem Pi lag kein einziges candump mit Datum 26.09. Der Pipeline-Lauf von 17:19 hatte aber sechs
bis dahin unbekannte Logs geholt (`candump-2026-09-19_235203` bis `…-20_020042`), alle mit
Clock-Marker "korrigiert" (Uhr ohne NTP auf den gespeicherten Anker vorgestellt). Der Anker stammte
vom 19.09. abends, dazwischen stand das Auto eine Woche - jede Session landete deshalb direkt hinter
der vorherigen, 6,5 Tage zu früh. Die Marker zeigen vier Boots (Anker 23:51:49 / 00:22:49 /
00:45:13 / 01:58:47), also drei Stromausfälle des Pi.

Abgleich per Geschwindigkeits-Kreuzkorrelation gegen die GPS-Geschwindigkeit der vier dlg-Dateien
und anschließend bitgenau über KnockRetard (DID 0x03EC, gleiche Methode wie am 20.09.):

| altes Log | Boot | wahrer Start | Beleg |
|---|---|---|---|
| `…19_235203` | A | 12:00:29 | gleicher Boot wie 235409 (Offset +6 d 12:08:26), stehend, 2 min |
| `…19_235409` | A | 12:02:35 | KnockRetard 319/319 = 100 % bitgenau gegen dlg 121414 |
| `…20_002313` | B | 13:04:40 | 97,5 % bitgenau gegen dlg 130327, Speed-RMSE 1,3 km/h |
| `…20_004532` | C | 13:58:55 | 98,3 % bitgenau gegen dlg 135743 |
| `…20_010853` | C | 14:22:16 | gleicher Boot wie 004532 und per GPS-Speed unabhängig derselbe Offset (+13:13:23/24) |
| `…20_020042` | D | ~15:40:00 | **geschätzt**, siehe unten |

Kilometerstand bestätigt die Reihenfolge lückenlos (170 327 → 351 → 367 → 387 → 432 | 437 → 467);
die 5 km zwischen 142216 und 154000 fehlen, weil der Pi während der Fahrt neu bootete (154000
beginnt bei 74 km/h). Für 154000 gibt es keinen externen Anker: das dlg 142514 zeichnete nach
15:14 fast nichts mehr auf (nur 15:32:45 stehend am selben Ort wie 15:12 und 16:13-16:14 zu Hause).
Eingrenzung: Abfahrt nach 15:32:45 + 5 km Anfahrt, Ende vor dem Pi-Boot um 16:12:42 (`uptime -s`,
ohne CAN-Adapter) → Start zwischen ~15:38 und 15:41:07, benannt auf 15:40:00 (±1,5 min).

Korrektur wie beim vierten Fall: Dateien (`.log`, `.log.gz`, `_decoded.csv`, `clockstate-*`) lokal
**und auf dem Pi** umbenannt, `data/can_gps_pairs.json` nachgezogen, Datalake neu gebaut
(`log_start_epoch()` erkennt die Abweichung von +156-158 h und nimmt den Dateinamen). Die alten
log_ids sind aus dem Datalake verschwunden.

Folgen im Pipeline-Lauf von 17:19: die Massen der heutigen dlg-Logs liefen mit "kein CAN-Log,
SOLO", obwohl den ganzen Tag ein Beifahrer dabei war (beide Gurte gesteckt) - in
`data/log_mass_overrides.json` korrigiert (Beifahrer mit Default 75 kg, Tank aus dem
CAN-Tankgeber, weil der dlg-FLI zu Beginn zweier Logs auf 20,3 % einfror): 1243,1 / 1241,1 /
1239,8 / 1263,5 kg. Die beiden gemeldeten "neuen Querbeschleunigungs-Rekorde" (1,15 g / 1,12 g)
sind Einzel-Sample-Spitzen: 0,2-s-Mittel 0,88 g (130440, 13:07:32) und 0,97 g (154000, ~15:57),
kinematisch (v·Gierrate) 0,74/0,85 g; der zweite ist ein Leistungsübersteuern beim
Herausbeschleunigen mit TCS-Eingriff und Gegenlenken (-141° → -10° in 1 s) - kein neuer Grip-Wert.

### Dongle-Konflikt: der Pi-Poller hat das Handy vom Bus gedrängt

Beide Tester fragen das PCM über **denselben Header 0x7E0** ab, beide sehen alle Antworten auf
0x7E8. Seit dem 19.09. läuft in `tpms_poller.py` die schnelle Gruppe (0x44, 0x11, ab 20.09. 0x03EC)
ohne Pause - die Rate ist nur durch die ECU-Antwortzeit begrenzt:

| Zeitraum | Pi-Anfragen/s (+ 0x03EC) | Handy-Anfragen/s | Handy beantwortet | erste 0x7E8 nach Handy-Anfrage ist fremd |
|---|---|---|---|---|
| 16.-18.09. (nur Öl/TPMS) | 0,1-2,7 | 18-20 | 99,9 % | 0,2 % |
| 19.09. 163755 | 77 (+4) | 9,4 | 94,6 % | 18,5 % |
| 19.09. 233436 | 109 (+2) | 6,6 | 90,4 % | 19,5 % |
| 26.09. 120235 / 130440 / 135855 | 85-110 (+44-55) | 0,5 / 4,8 / 3,2 | 94 / 87 / 82 % | 19 / 27 / 29 % |
| 26.09. 142216 / 154000 | 103-115 (+51-57) | 0 | - | - |

Das Handy sieht in einem Viertel der Fälle zuerst unsere Antwort (andere PID) und bekommt 5-18 %
gar keine Antwort. Die App reagiert stufenweise: Multi-PID-Anfragen (`01 0D 10 44 0E 62`) → nur
noch Einzel-PIDs (135855) → 13 erfolglose Initialisierungen (`7DF 01 00`, `09 02`, `22 F810`) in
142216 → Stille. Im dlg sieht man dasselbe als OBD-Rate: ~39 Werte/s bis 19.09. mittags, 25,8
(163857), 10,7 (233619), heute 9,8 → 9,5 → 3,8 → **0** (dlg 142514 hat keinen einzigen OBD-Kanal).
Die Buslast selbst ist unkritisch (~7 %); der Engpass ist der Diagnose-Server des PCM und die
gemeinsame Antwort-ID. Die frühere Einschätzung "Kollision unkritisch" (14.09., TPMS mit 0,005 %
Zusatzlast) stimmte für die langsamen Gruppen, nicht mehr für die schnelle.

**Fix in `tpms_poller.py`:** sieht der Poller fremde Anfragen auf 0x7DF/0x7E0 (SocketCAN liefert
eigene Frames nicht zurück), läuft die schnelle Gruppe 5 s lang höchstens alle 0,2 s
(`fast_poll_delay()`, Knopf `--fast-period-shared`), also ~15 statt ~170 Anfragen/s; ohne Handy
unverändert. Zusätzlich Kernel-Filter auf 0x7E0-0x7EF/0x7DF/0x720-0x72F (vorher las der Poller
jeden Frame, ~2000/s). Test in `test_tpms_poller.py`, Simulation auf einem virtuellen Bus
(Steuergerät + Handy 4 s aktiv): 62 → 5 → 67 Runden/s wie erwartet. **Noch nicht auf dem Pi** - der
Pi war beim Deploy-Versuch nicht mehr erreichbar.

### Blaue Shiftlights = echte ECU-Eingriffe

Drosselklappe (PID 0x11) steht bei Vollgas stabil auf 91,8 %, die Dash-Schwelle 90 passt also.
Heute 12 Drehzahlspitzen > 7000/min, in 9 davon schloss die Drosselklappe bei vollem Pedal
(2. Gang bei 7307-7417/min, 1. Gang 7121-7379/min), 0,2-0,8 s bevor der Fahrer vom Gas ging -
genau die beobachteten blauen LEDs vor dem Schalten. Maximaldrehzahl 7441-7525/min, KnockRetard
dabei 0 bis -1,0°. Eine Auslösung im 1. Gang (135855, 821,7 s bei 6521/min) war ein
TCS-Eingriff, kein Limiter. Bestätigt die Limiterzone vom 19./20.09.

### Fahrzeugtests aus `status/can-open-fields.md`

- **C12 Ein-/Anschnallen (120235):** 12:11:21 Fahrergurt ein (0x340 **Bit 27** = neues
  `DriverSeatbelt_Buckled`), 12:11:23 Fahrertür zu - wie vom Nutzer beschrieben. 12:11:24
  Beifahrertür auf, 12:11:32 zu, 12:11:33 Belegungscode B→6, 12:11:40 Beifahrergurt, 12:12:33 (60,0 s
  nach der Belegung) Code 6→2 und Bit 16. Der Beifahrer hat also **erst die Tür geschlossen, dann
  angeschnallt**. Byte3-High-Nibble von 0x340 ist der Belegungscode: 0xB leer (Bit 28), 0x6 besetzt
  + Klassifizierung läuft (Bit 30), 0x2 besetzt bestätigt (+ Bit 16). Damit ist der bisher nie
  gesehene Zustand "besetzt, nicht angeschnallt" belegt (7 s), und die 60-s-Verzögerung von Bit 16
  bezieht sich auf die Belegung, nicht auf den Motorstart. Bestätigt in 142216 (Beifahrer sitzt
  schon: Code 6 von 9,5-69,5 s nach Zündung) und durch Fahrer ab/an beim Tankstopp (120,23/138,55 s,
  Tür auf 123,24/zu 133,96 s).
- **C7 Vollbremsungen (120235):** 12:16:05 73→24 km/h, -0,87 g, 12:16:16 73→2 km/h, -0,91 g, beide
  mit ABS. `HighDecel_maybe` bei beiden gesetzt (Einschalten bei ~-0,74 bis -0,79 g), bei einer
  normalen -0,55-g-Bremsung nicht. Nach der zweiten startet exakt beim Abfallen von HighDecel das
  **Notbremssignal**: Warnblinker im 0,3-s-Takt 822,28-824,83 s, dazu **0x09A Bit 61**
  (`EmergencyStopSignal_maybe`, neu). Bei der ersten (endete bei 24 km/h) kein Notbremssignal.
- **C3 Bordcomputer:** getankt zwischen 14:19:50 und 14:22:16 (km 170 387, Tankgeber ~7 → 36 roh ≈
  17 → 90 %). Der Trip-Zähler selbst ist auf dem HS-CAN nicht zu finden (Suche über alle Felder
  aller Botschaften gegen die Strecke, auch ohne Reset-Bedingung: nur 0x3D1). Aber der daran
  gekoppelte **Durchschnittsverbrauch**: 0x4F3 Byte4-5 BE in 0,01 l/100km, Update alle 60 s,
  vorher 7,51 → 7,42, um 14:23:17 der Reset-Wert 0xFFFE, danach 40,38 → 19,38 → 9,27 … → 6,31
  (`AvgFuelConsumption`, neu). Ein früherer Reset steckt in candump-2026-09-16_083214.
  Damit ließ sich **`FuelConsumption_Counter` kalibrieren**: 5024 Schritte je Anzeige-Liter
  (142216, 40 Updates, Rest 2,6 ml), unabhängig 5026 in 154000 (Fit mit unbekanntem Stand bei
  Logbeginn liefert nebenbei die 50,0 km seit Reset = 44,4 km + die 5-km-Lücke) → **0,199 ml je
  Schritt**, 4,5 % mehr als die MAF/Lambda-Schätzung. `FUEL_COUNTS_PER_G` im Datalake
  entsprechend auf 5025/745 umgestellt.
- **Wegzähler 0x420 Byte1 korrigiert:** gegen die exakten Inkremente von `C001_ODO` in allen fünf
  Logs 0,1992 m/Schritt (vorher 0,209 aus dem VehicleSpeed-Integral). Nebenbefund:
  `VehicleSpeed` liegt 5 % über der ODO-Strecke und ~3,1 % über GPS (GPS/VehicleSpeed =
  0,966-0,970 in drei Logs) - relevant fürs Fahrleistungsmodell, dort noch nicht geprüft.
- **Start aus dem Stand:** bester Start 14:39:14 (142216) mit Einkuppeln bei ~4800-6400/min:
  0-50 in 2,42 s, 0-80 in 4,78 s, 0-100 in 6,72 s (Vorderräder, nicht angetrieben; GPS-korrigiert
  ~6,9 s, Werksangabe 6,8 s). 14:12:33 und 14:41:43 mit TCS-Eingriff (Radschlupf hinten bis 109 %,
  DSC-Leuchte blinkt), 14:07:22 ohne.

- **C9 Zusatz-PIDs** (langsame Gruppe, alle 10 s, sauber beantwortet): `CatalystTemp_OBD` 25-780 °C,
  `LambdaMeasured_OBD` 0,78-2,0, `FuelLevel_OBD` 90,6 % nach dem Tanken (CAN-Tankgeber 90 %).
  Bisher nicht im Datalake - `CAN_SIGNAL_MAP` ergänzt (`CatalystTemp_CAN`, `LambdaMeasured_CAN`,
  `FuelLevel_CAN`). Broadcast-Gegenstück zur Kat-Temperatur: Korrelation aller Bytes und
  BE-Bytepaare aller IDs gegen die Kat-Temperatur in fünf Logs - Bestwert r=0,66, und das sind
  Geschwindigkeitsfelder (0x202/0x215); 0x4DA schwächer. Kein eigener Kanal.

### Pipeline-Bug

`corner_event_analysis.py` brach für alle vier heutigen dlg ab (`np.interp` auf leerer
Object-Spalte), weil 142514 keinen `VehicleSpeed` hat. Jetzt Rückfall auf die GPS-Geschwindigkeit.

### Nachtrag 18:55: zwei Abendfahrten, Poller deployt

Der Pi war ab ~18:05 offline und bootete um 18:53:41 wieder zu Hause (NTP). Dazwischen zwei
weitere Sessions im selben Boot ohne NTP (Anker 02:31:42 = Ende von 154000):
`candump-2026-09-20_023215` (383 s, km 170 467 → 471, bis 98 km/h) und `_031203` (413 s,
km 471 → 475, bis 118 km/h), dazwischen 33 min Pause. Keine dlg dazu, also kein externer Anker.
Obergrenze: Ende der zweiten Fahrt vor dem Pi-Boot 18:53:41 (KeyState OFF bei 413,5 s, gzip 4 s
später, dann Strom weg). Angenommen 2 min bis zum Boot zu Hause → Offset +6 d 15:32:44 →
`candump-2026-09-26_180459` und `_184447` (höchstens ~2 min zu früh, eher später falls der Pi
länger stromlos war). Lokal und auf dem Pi umbenannt; auf dem Pi zusätzlich `last_known_time`
auf "2026-09-26 18:53:00" gesetzt (stand auf dem falschen 20.09.), damit der nächste Start ohne
NTP nicht wieder eine Woche zurückspringt. `tpms_poller.py` deployt (md5 identisch, Backup in
`backup-2026-09-26b/`), 6-s-Lauftest auf vcan0 ohne Fehler.

Inhalt der Abendfahrten: keine Vollbremsung, kein Start aus dem Stand, ein Limiter-Eingriff im
2. Gang bei 7349/min (Drosselklappe 2,3 s vor dem Gaswegnehmen zu), kein Handy-Verkehr auf dem Bus
(App lief nicht). Datalake-Neubau Schema 7 danach komplett: 40 CAN-Logs, die neuen Kanäle in 38.
Fallstrick: `build_datalake.py` trägt beim Lauf gefundene Logs selbst in `data/can_gps_pairs.json`
ein - wer während eines laufenden Builds umbenennt, bekommt dort die alten Namen zurück (hier
passiert, von Hand nachgezogen).

### Offen
- Bei der nächsten Fahrt mit Handy-Dongle prüfen, ob die App wieder ~19 Anfragen/s schafft
  (dlg-OBD-Rate ~39 Werte/s).
- Startzeiten der beiden Abendfahrten vom Nutzer bestätigen lassen.
- Beifahrermasse (Default 75 kg) vom Nutzer erfragen; Startzeit von 154000 nur geschätzt.
- `VehicleSpeed`-Voreilung (~3 % gegen GPS) im Fahrleistungsmodell berücksichtigen?
- Handy-IMU: die dlg-Kurvenauswertung zeigte heute a_lat ≈ 0 bei 10-16 °/s Gierrate. Ursache ist
  nicht heute-spezifisch: die schwerkraftbereinigten dlg-Kanäle `AccelerationX/Y` korrelieren auch
  am 15.09. und 19.09. kaum mit `LateralAcc_CAN` (r = -0,42…+0,04, Streuung 0,2-0,27 m/s²), die
  `AccelerationWithGravity*`-Kanäle dagegen mit r = 0,88-0,98. Betrifft die dlg-basierte
  Kurven-/Grip-Auswertung grundsätzlich - separat zu prüfen.

### Nachtrag: Nutzerangaben zum Fahrtag (2026-09-26 abends)

- **Beifahrermasse 75 kg ist gewogen**, nicht geschätzt - die Massen der heutigen Fahrten
  (1243,1/1241,1/1239,8/1263,5 kg) bleiben, nur die Notizen in `data/log_mass_overrides.json` und
  der Kommentar an `PASSENGER_MASS_KG` angepasst.
- **Startzeiten** `_154000`, `_180459`, `_184447`: vom Nutzer als ungefähr richtig bestätigt, bleiben.
- **Getankt 34,4 l** (Rechnung). Tankgeber vorher ~16,9 % (PID 0x2F, Median der letzten 2 min vor
  dem Abstellen, schwappend), nachher 90,6 % (PID 0x2F; `Fuel_Tank` 36,2 roh ≈ 90,0 % - beide Quellen
  einig). Δ 73,7 % für 34,4 l entspräche 46,7 l Skalenendwert statt 45 l Tankinhalt; war der Tank
  randvoll, lag der wahre Stand vorher bei 45 - 34,4 = 10,6 l (23,6 %) statt 16,9 % - die Anzeige
  geht bei niedrigem Stand und nach oben (Einfüllstutzen) nicht linear. Für den Kraftstoffzähler
  ist das noch **keine absolute Kalibrierung** (dafür bräuchte es Voll-bis-Voll). Referenzstand
  dafür: seit dem Tanken bis zum Ende von `_184447` laut Bordcomputer 5,95 l/100km über ~88 km
  (ODO 170 387 → 170 475) = **~5,2 l**. Wird beim nächsten Mal wieder bis zum Abschalten getankt,
  ergibt getankte Menge gegen Bordcomputer-Liter (Pi loggt `AvgFuelConsumption_CAN` bis kurz vor dem
  Tanken) die absolute Einheit des Zählers.
- **TPMS-Vorderachse geklärt:** Nutzer hat den Reifen **vorne rechts** mit etwas weniger Druck
  gefüllt. Auf 20 °C normierter Druck (ideales Gas, Absolutdruck), Differenz Tire1 − Tire2 je Tag
  (Median aller Abfragen): 14.09. 0,024 · 15.09. 0,024 · 16.09. 0,026 · 17.09. 0,028 · 18.09. 0,027 ·
  19.09. 0,029 · **26.09. 0,085 bar** (69 Abfragen). Tire2 ist also relativ um ~0,06 bar gesunken →
  **Tire1 = vorne links, Tire2 = vorne rechts** (Tire3/4 = hinten links/rechts waren schon bestätigt).
  DBC-Kommentare, `build_datalake.py`-Kommentar und `status_gui.py` (Sternchen an "Vorne Links/Rechts"
  entfernt) nachgezogen; das Kivy-Dash hatte die Zuordnung VL/VR schon so. `status_gui.py` und DBC
  auf den Pi kopiert, md5 identisch.

## Automatische Uhrkorrektur in der Pipeline (2026-09-26 spätabends)

Nutzer: die Handkorrektur vom Fahrtag (Speed-Kreuzkorrelation gegen dlg, Umbenennen lokal + Pi,
`can_gps_pairs.json`, Datalake) soll die Pipeline selbst versuchen.

**Umgesetzt in `scripts/run_daily_pipeline.py`**, neuer Schritt `fix_can_log_clocks()` direkt
nach `sync_can_logs_from_pi()` (die dlg sind zu dem Zeitpunkt schon per rclone geholt):
- Nur neue Logs mit Marker `korrigiert`; gruppiert nach dem Anker im Marker ("auf gespeicherte
  …") = ein Pi-Boot = ein gemeinsamer Offset.
- `VehicleSpeed` (0x202 Byte2-3, direkt aus dem `.log`, 1-Hz-Mittel, ×0,968 wegen der ~3 %
  Voreilung gegen GPS) gegen `GPS-Geschwindigkeit` aller dlg ab einem Tag vor dem Pi-Datum
  (.NET-Ticks = UTC). Brute Force über alle Sekunden-Lags ≥ -120 s.
- Ein Lag zählt nur mit Überlappung ≥ min(300 GPS-Punkte, 50 % der CAN-Log-Sekunden), aber nie
  unter 60 Punkten, und GPS-Speed-Streuung ≥ 5 km/h in der Überlappung (Stillstand passt sonst auf
  jeden Offset).
- Eindeutig = bester Lag mit RMSE ≤ 5 km/h und kein weiterer Lag unter der Schwelle, der mehr als
  30 s davon entfernt liegt. Logs eines Boots müssen sich auf ±5 s einig sein; Logs ohne eigenen
  Treffer (z.B. stehend) übernehmen den Offset ihres Boots.
- Treffer → Umbenennen erst auf dem Pi (`sudo mv`, bricht ab, wenn der Zielname existiert; ohne
  Pi-Erfolg lokal nichts ändern, sonst holte der nächste Sync das Log erneut), dann lokal `.log`,
  `.log.gz`, `_decoded.csv`, `clockstate-*`, dann `can_gps_pairs.json` (neu gepaart). Alle
  folgenden Schritte (Datalake, Kurven-/Schaltanalysen) laufen schon mit dem neuen Namen. Im
  Report steht ein `info`-Befund `can_clock_fixed` mit Offset, dlg, Punktzahl und RMSE.
- Kein Treffer → die bisherige clockstate-Warnung, ergänzt um den Grund ("kein eindeutiger
  dlg-Treffer" bzw. "Logs desselben Boots uneinig").

**Gegen die Fahrtag-Logs geprüft** (Logs unter den alten Namen in ein Scratch-Verzeichnis
verlinkt, Pi-Aufrufe abgefangen):

| altes Log | Boot | Ergebnis | Referenz (KnockRetard) | Speed-RMSE / Punkte |
|---|---|---|---|---|
| `…19_235203` | A | Warnung | 12:00:29 | - |
| `…19_235409` | A | Warnung | 12:02:35 | bester Lag 6,4 km/h, nur 150 Punkte (dlg 121414 ist 156 s lang) |
| `…20_002313` | B | 13:04:39 | 13:04:40 | 3,4 / 1365 |
| `…20_004532` | C | 13:58:55 | 13:58:55 | 3,3 / 1255 |
| `…20_010853` | C | 14:22:16 | 14:22:16 | eigener Treffer gegen dlg 142514 (3,4 / 2778), gleicher Offset |
| `…20_020042` | D | Warnung | ~15:40 geschätzt | bester Lag 19,8 km/h |
| `…20_023215`, `…20_031203` | E | Warnung | keine dlg | beste Lags 9,4-9,5 km/h gegen dlg 121414 |

Die Fehltreffer der Abendfahrten (9,4 km/h mit 150 Punkten gegen das kurze 121414) sind der Grund,
warum Boot A nicht automatisch geht: bei 150 Punkten liegt der echte Treffer (6,4) zu nah an den
falschen. Mit der Überlappungsregel (50 % der CAN-Sekunden) fallen beide raus.

**Genauigkeit:** Die GPS-Geschwindigkeit des Handys hängt 0,8-2,7 s nach (Feinsuche mit 0,1 s gegen
die KnockRetard-Referenz). Die Pipeline zieht pauschal 1 s ab (`GPS_SPEED_LAG_S`), das Ergebnis
liegt damit auf ±1 s (2 von 3 Treffern exakt). Für die bitgenaue Zuordnung bleibt KnockRetard der
Weg; in die Pipeline eingebaut ist das noch nicht.

Laufzeit ~1 min für sechs Logs. Test: `test_fix_can_log_clocks_renames_whole_boot_group` in
`scripts/test_run_daily_pipeline.py` (synthetischer Boot mit einem fahrenden und einem stehenden
Log, dlg mit verzögerter GPS-Spur).

**Grenze:** Ein CAN-Log wird nur in dem Lauf geprüft, der es vom Pi holt. Kommt die dlg erst
später über Google Drive, bleibt es bei der Warnung und der Handkorrektur.

## Kraftstoff absolut: Voll-bis-Voll 16.09. → 26.09., Tankgeber-Literkennlinie (2026-09-26 abends)

Nutzerangaben: 34,4 l getankt (Rechnung); beim Anfahren der Tankstelle zeigte das Auto 33 km
Restreichweite; bei Reichweite 0 sind noch 9 l im Tank, die Tankanzeige steht dann schon auf 0.
Und: das vorige Volltanken liegt ebenfalls in den CAN-Logs.

**Vorige Volltankung:** zwischen `candump-2026-09-16_082929` (Ende 08:29, `Fuel_Tank` 4,6 roh) und
`_083214` (36,2 roh = gesättigt). Dort setzte der Nutzer auch den Durchschnittsverbrauch zurück
(0xFFFE in 0x4F3 bei 76,1 s, Wert davor 7,38). Beide Resets liegen direkt nach dem Tanken an der
Zapfsäule, der Bordcomputer-Mittelwert kurz vor dem heutigen Reset deckt deshalb genau die
Strecke zwischen den beiden Volltankungen ab - **einschließlich der Fahrten ohne Logger** (41 + 23
+ 2 km).

- Kilometerstand an den Resets (letztes `C001_ODO`-Inkrement ± Wegzähler 0,1992 m/Schritt):
  169 941,87 und 170 387,84 → **445,97 km**.
- Bordcomputer vor dem heutigen Reset: 7,42 l/100km → **33,09 l**. Getankt: **34,4 l**.
- → Der Bordcomputer zählt **4,0 % zu wenig**. Da er dem Zähler 0x420 Byte2 auf 2,6 ml folgt
  (5025 Schritte je Anzeige-Liter), ist die echte Einheit **4834 Schritte je Liter = 0,207 ml je
  Schritt** (6,49 Schritte/g bei 0,745 kg/l). Die MAF/Lambda-Schätzung (0,19 ml) lag ~8 % zu tief.
  Unsicherheit v. a. der Füllstand beim Abschalten der Zapfpistole (~1-1,5 %).
- `FUEL_COUNTS_PER_G` im Datalake auf 4834/745, `SCHEMA_VERSION` 8, DBC-Kommentare ergänzt.

**Restreichweite als Plausibilität:** 33 km bei ~7,4 l/100km (Anzeige) sind 2,45 l Anzeige = 2,55 l
echt über der 9-l-Reserve → vor dem Tanken ≈ 11,5 l, nach dem Tanken ≈ **46 l** (Nenninhalt 45 l +
Einfüllstutzen) - passt zu "bis zum Abschalten getankt".

**Tankgeber-Kennlinie:** für den ganzen Tank 16.→26.09. in 5-min-Fenstern (66 Stützpunkte aus 20
Logs) den Median von `Fuel_Tank` gegen die bis dahin verbrauchten Liter (Bordcomputer-Mittelwert ×
Strecke seit Reset × 1,04) aufgetragen: roh = 38,08 − 0,908 · verbraucht (Rest 0,5 roh), gesättigt
bei 36,2 bis ~2,3 l nach dem Tanken. Mit voll = 46 l: **Liter ≈ 4,0 + 1,10 · roh**. Die Steigung
entspricht der alten Formel FLI % = 2,486 · roh bei 45 l (1,12 l/roh), neu ist der Sockel von ~4 l
unter "0 %". Tankanzeige 0 ↔ 9 l ↔ roh ≈ 4,6 (folgt aus den Nutzerangaben, keine unabhängige
Probe). `run_daily_pipeline.py::compute_mass()` rechnet jetzt `4,0 + 1,10/2,486 · FLI%` statt
`FLI% · 45 l` (≈ +2-3 kg je Fahrt); die vier heutigen Massen neu: 1245,9 / 1243,9 / 1242,7 / 1266,4 kg.
Ältere Einträge in `data/log_mass_overrides.json` bleiben (Differenz ~0,2 %).

**Restreichweite/Trip-km auf dem Bus:** gezielte Suche nach einem Feld, das beim Tanken von ~33 auf
mehrere hundert springt (alle IDs, 8-16 Bit, beide Byte-Reihenfolgen, Skalen 0,1-10) - nur
Zufallstreffer aus verschobenen Bitfenstern, keine echte Reichweite. Beide Werte leben offenbar nur
im Kombiinstrument.

**Nebenbei:** Die Parallelsession (automatische Neudatierung) lief im selben Arbeitsverzeichnis;
mein Commit `4410007` hat einen Zwischenstand ihrer `run_daily_pipeline.py` mitgenommen, der Rest
steht in `2c35136`. Inhaltlich vollständig, Tests grün.

**Korrektur (Nutzer, gleicher Abend):** voll sind laut Mazda **45 l**, nicht die aus der Reichweite
abgeleiteten ~46 l. Damit Liter ≈ **3,0** + 1,10 · roh, vor dem Tanken 10,6 l, Tankanzeige 0
(roh ≈ 4,6) bei ~8 l. Die ~1 l Differenz zur Reichweiten-Rechnung (dort 9 l Reserve + 2,55 l)
liegt im Rahmen: die Reichweite rechnet das Kombiinstrument mit einem eigenen Verbrauchswert, und
der Füllstand beim Abschalten der Zapfpistole schwankt. Die Zählerkalibrierung (4834 Schritte/l)
hängt davon nicht ab - Voll-bis-Voll braucht nur zweimal denselben Füllstand. `FUEL_L_AT_FLI0`
auf 3,0, heutige Massen neu: 1245,2 / 1243,2 / 1242,0 / 1265,7 kg.

## Handy-PIDs ausgedünnt, beste Sync-Referenz ist MAF, nicht KnockRetard (2026-09-26 abends)

Nutzer hat in OBD Fusion Motordrehmoment (Broadcast 0x167) und FuelLevel % (Broadcast 0x09E)
abgewählt. Offen waren KnockRetard, Zündzeitpunkt Zyl. 1 und Luftmassenstrom. Test als
Zeit-Referenz (candump-2026-09-26_130440 gegen dlg 130327, Offset in 0,1-s-Schritten ±30 s,
Anteil bitgenau gleicher Werte, dlg-Wert gegen nächsten CAN-Wert ≤ 0,3 s):

| dlg-Kanal | am richtigen Offset | bester falscher Offset (> 1 s daneben) | distinkte Werte |
|---|---|---|---|
| `MassAirFlowRate` | 94 % | 11 % | 795 |
| `TimingAdvance` | 95 % | 19 % | 110 |
| `KNOCKR` | 98 % | **94 %** | 42 |

KnockRetard ist meist 0 und trennt richtige und falsche Offsets kaum - die bisherigen
Zuordnungen hielten nur, weil die Geschwindigkeits-Korrelation den Offset vorher schon auf wenige
Sekunden eingegrenzt hatte. **Künftig MAF (oder Zündzeitpunkt) für die bitgenaue Synchronisation
nehmen**, GPS-Geschwindigkeit für die Grobsuche (so macht es die Pipeline automatisch). Das Handy
braucht KnockRetard nicht mehr (der Pi pollt es ~50×/s, die Antworten stehen im CAN-Log); MAF und
Zündzeitpunkt bleiben im Handy (kein Broadcast, der Pi fragt sie nicht ab).

**Nachtrag: MAF jetzt vom Pi (26.09. abends).** PID 0x10 (Luftmassenstrom) in `OBD1_FAST_PIDS` von
`tpms_poller.py` aufgenommen (Dekoder in `can_log_parser.py` und Datalake-Kanal `MassAirFlow_CAN`
gab es schon). Schnelle Runde jetzt 0x44/0x11/0x10 + 0x03EC: ohne Handy ~51 Runden/s (Simulation,
vorher ~62), mit Handy gedrosselt auf 5 Runden/s = 20 Anfragen/s. Deployt 26.09. abends (md5
identisch, vorige Version in `backup-2026-09-26b/tpms_poller.py.vor_maf`). Das Handy kann MAF damit
abwählen; **als Sync-Referenz bleibt dort der Zündzeitpunkt** (95 % gegen 19 %, siehe oben).

**Nachtrag: doppelte Abfragen aus dem Poller entfernt (26.09., ~20:25).** Nutzer hat im Handy
Motordrehmoment, FuelLevel, KnockRetard und MAF abgewählt (bleibt: Zündzeitpunkt als
Sync-Referenz). Im Pi-Poller entfallen PID 0x42 (Batteriespannung → Broadcast 0x08A
`DCDC_Voltage`, r=0,998-1,000, 100 Hz) und PID 0x2F (Tankfüllstand → 0x09E `Fuel_Tank`, derselbe
Geber). Das Renncockpit zeigt die Batterie jetzt aus `DCDC_Voltage` (`can_backend.py`: 0x08A in
`NEEDED_CAN_IDS`; `dash_gui.py`: `c.get(138, "DCDC_Voltage")`, `BATTERY_STALE_S` entfällt).
Verbleibende Abfragen: schnell 0x44/0x11/0x10 + DID 0x03EC, langsam (10 s) 0x3C/0x34 + DID 0x1310,
TPMS alle 120 s. Tests lokal grün (`test_dash_gui.py` scheitert lokal auch ohne Änderung am
fehlenden GL-Kontext), auf dem Pi `test_dash_gui.py`/`test_can_backend.py` grün. Deployt,
`can_backend.py`/`dash_gui.py` auf dem Pi neu gestartet (20:24), Backup in `backup-2026-09-26c/`.
Ältere Logs behalten ihre PID-0x42/0x2F-Werte (`can_log_parser.py` dekodiert sie weiter).

## Offene Fragen vom Fahrtag 26.09. geklärt: Rückwärtsgang-Test, langer Limiter-Aufenthalt, Einmal-Befunde, C9, VehicleSpeed (2026-09-26 spätabends)

Nutzer: vor dem Losfahren die Rückwärtsgang-Routine im Stand gemacht (Test C2); im letzten Log
(`_184447`) den Motor bewusst etwas länger im Limiter gehalten. Dazu die übrigen offenen Punkte des
Fahrtags. Skripte nur im Scratchpad (Auswertungen auf `can_offline_lab.py`), keine Codeänderung.

### 1. Rückwärtsgang im Stand (C2): bestätigt, Quellenkette gefunden

`candump-2026-09-26_120235`, Zündung ein, Motor aus: `ReverseGear` (0x445 Bit 7) dreimal gesetzt,
64,78-70,87 / 73,27-83,47 / 90,21-97,47 s (12:03:40-12:04:12), wie im Testplan (3×). Die Kupplung
war nur beim ersten Mal durchgehend getreten (Motor aus, geht auch ohne). Bit-Abgleich aller Frames
im Fenster gegen `ReverseGear` und danach über alle Logs (42 Rückwärts-Episoden, jede 1:1):

| Quelle | Bit | Einlegen relativ zu 0x445 (Median) | Auslegen | außerhalb R |
|---|---|---|---|---|
| PCM 0x165 | Bit 24 + Bit 25 (Byte3 0x03) | −0,56 s | gleichzeitig | nur die Vorlaufzeit |
| IC 0x09F | Bit 0 | −0,53 s | −0,03 s | dto. |
| IC 0x477 | Bit 17 (Bit 16 invers, aber nicht exklusiv) | −0,39 s | +0,10 s | dto. |
| 0x445 | Bit 7 `ReverseGear` | 0 | 0 | – |

Der Rückfahrschalter kommt also im PCM an (0x165), das Kombiinstrument spiegelt ihn, 0x445
entprellt das Einlegen um ~0,5 s. `Reverse_Flag_maybe` (0x09F Bit 7, nie gesetzt) sitzt vermutlich
nur an der falschen Bitposition der Quell-DBC: das echte Bit ist 0x09F Bit 0.
Kein eigenes DBC-Signal für 0x165 eingetragen, weil es `CC_Mode_Related2` (31|8) überlappen würde
(strict-Laden); nur als `CM_` dokumentiert.

- `MT_Gear_Select` springt beim Einlegen auf 1 (InGear), `MT_Gear_Position` bleibt 19 (wie N/1.).
- `MT_Gear_Actual` ist im Rückwärtsgang immer 0, auch mit eingekuppelter Kupplung und rollend.
  **Die 7 ist kein Rückwärtsgang:** sie steht in jedem Log für ~2 s direkt nach Zündung EIN
  (28 Logs, nie bei `ReverseGear`=1), ist also ein Initialisierungswert. Die Deutung vom
  12.09. (7 = R bei eingekuppelter Kupplung) ist widerlegt.
- 0x165 Byte4 Bit 39-37 zeigt die Gangnummer 1-6 wie `MT_Gear_Actual` (in R die 6) - Duplikat,
  nicht eingetragen.
- **0x21D** (Absender HS_FSC2, Frontkamera) hat mit dem Rückwärtsgang nichts zu tun: während der
  ganzen Routine konstant `7f3fff000000ffff` (Ungültig-Muster), die seltenen anderen Werte
  treten meist bei stehendem Motor auf und nie mit R zusammen. Byte0-2 kodieren dabei einen Wert
  dreifach (B1 = B0 − 0x40, B2 = 4·B1 + 3). Offen, aber aus C2 herausgenommen.

Weitere Rückwärts-Episoden am 26.09. (Rangieren mit laufendem Motor): 120235 1743 s, 130440 9 s,
135855 3 s, 154000 1865 s, 180459 369 s, 184447 11/30/403 s.

### 2. Langer Limiter-Aufenthalt (`_184447`, 2. Gang): Momentrampe auf null, gehalten bis zum Gaswegnehmen

Ablauf (APP durchgehend 100 %):

| t [s] | Drehzahl | Moment 0x167 | Drosselklappe (PID 0x11) | Lambda soll | FuelCut |
|---|---|---|---|---|---|
| 235,0 | 6987 | 79 % | 91,8 % | 0,9 | 0 |
| 235,38 | 7284 | **Beginn Rampe** (≤ 73 %) | 91,8 % | 0,9 | 0 |
| 235,6 | 7349 | 52 % | 86 % → 30 % | 0,8 | 0 |
| 235,9 | 7455 (Max.) | 19 % | 28 % | 0,8 | 0 |
| 236,1-237,8 | 7395 → 7177 | 6,6 % | 22-27 % | 0,8 | 0 |
| 237,9 | 7195 | Fahrer geht vom Gas | | | danach 1 |

- **Kein harter Kraftstoff-Cut:** `FuelCut` bleibt die ganzen 2,5 s bei 0, gemessenes Lambda
  0,845 bei 0,846 Soll in dieser Phase (die Einspritzung läuft, fett).
- **Kein Drehzahlregler:** das Moment läuft auf ~6,6 % (≈ Reibung, netto null) und bleibt dort.
  Das Auto verzögert am Luftwiderstand (102 → 98 km/h), die Drehzahl fällt auf 7177/min, also
  110 unter den Rampenbeginn und 280 unter das Maximum, **ohne dass die ECU wieder Moment
  freigibt**. Der Eingriff ist gehalten (Latch oder Hysterese > 280/min), bis der Fahrer das Pedal
  loslässt; kein Pendeln an einer Grenze.
- Die Drosselklappen-PID zeigt den Eingriff 0,14-0,40 s (Median 0,25 s) **nach** dem
  Broadcast-Moment 0x167 (100 Hz), das Moment ist der schnellere Indikator. Das Dash erkennt über
  ETC < 90 % (siehe 20.09.); auf `ActualEnginePercentTorque` umzustellen würde ~0,2 s früher
  blinken, nicht umgesetzt.
- KnockRetard 0, keine TCS-Bits, keine Radschlupf-Auffälligkeit.

**Vergleich aller Eingriffe vom 19. und 26.09.** (Beginn = Moment fällt ≥ 6 % unter den
Volllastwert bei 6700-7000/min, APP ≥ 99 %; Anfahr-/Schaltsequenzen ausgenommen):

| Gang | n | Drehzahl bei Rampenbeginn | Zeit über 7000 bis dahin | Anstieg | Rampe 79 → 15 % | Max. Drehzahl |
|---|---|---|---|---|---|---|
| 2 | 8 | 7184-7366 (Median 7262) | 0,22-0,39 s | 780-913 /min/s | 0,54-0,84 s | 7410-7458 |
| 3 | 2 | 7152 / 7160 | 0,39 / 0,47 s | 373 /min/s | 0,92 / 1,36 s | 7286 / 7306 |

- Im 3. Gang nähert sich die Drehzahl wegen der langsameren Rampe einem Plateau (7250-7300),
  das wie Regelung aussieht; der lange Aufenthalt im 2. Gang zeigt, dass es keine ist.
- Die Rampe ist zeitgesteuert, die Steilheit gangabhängig (2. Gang 75-120 %/s, 3. Gang 47-70 %/s).
- Der **Auslöser bleibt offen**:
  - Die Beginndrehzahl ist im 2. Gang ~100/min höher als im 3.
  - Die Zeit über 7000/min ist im 2. Gang kürzer.
  - Keine der beiden Größen ist über die Gänge konstant.
  - Öl 78-102 °C, Kühlwasser 83-90 °C und Ansaugluft 16-37 °C zeigen keinen Zusammenhang mit der
    Beginndrehzahl im 2. Gang.
- **Korrektur zum 20.09.:** der Kontrollzug "Gang 4, 7297/min ohne Eingriff" (233436, 360 s) lief
  bei vollem Pedal nur bis 7137/min; die 7420 danach sind das Hochdrehen beim Auskuppeln nach dem
  Gaswegnehmen. Er liegt damit unter allen Beginndrehzahlen und widerlegt nichts.
- Für die Trennung von Drehzahl und Zeit fehlen weiterhin Vollgaszüge im 3. und 4. Gang bis
  in die Begrenzung (im 4. Gang gibt es noch keinen Eingriff).

### 3. Einmal-Befunde gegen alle Logs

- **`EmergencyStopSignal_maybe` (0x09A Bit 61):**
  - 4 Episoden in allen Logs: die 3 Notbremssignale vom 15.09. (171047: 1881,9 / 1888,0 /
    1963,5 s) und das vom 26.09.
  - Jede beginnt im selben Frame wie das Schnellblinken (`Turn`=3 bei `HAZ_SW`=0) und endet
    mit ihm; beim manuellen Warnblinker (12.09.) ist das Bit nie gesetzt. **Als Flag bestätigt**,
    der Name bleibt aus Kompatibilität.
  - Auslösebedingung unklar: allen vier ging `HighDecel_maybe` voraus (3 mit ABS, 1 ohne bei
    −0,86 g). 11 andere HighDecel-Episoden (17-211 km/h, bis −0,95 g) lösten keins aus, auch die
    erste Vollbremsung vom 26.09. mit ABS nicht.
- **`HighDecel_maybe`:** 16 Episoden in 6 Logs. Die Verzögerung beim Einschalten
  (`Longi_Acc_Corr`) liegt bei 0,46-0,84 g, Median 0,60 g. Die höheren Werte (0,73-0,84 g, darunter
  die Vollbremsungen vom 26.09.) gehören zu steilen Bremsanstiegen, bei denen das Flag hinterherläuft.
  Die Schwelle bleibt also ~0,55-0,6 g, die "~0,75 g" vom Fahrtag waren Anstiegsverzug.
  Unabhängig von v (17-211 km/h).
- **Beifahrer-Belegungscode 0x340 Byte3-High-Nibble** (42 Logs mit 0x340):
  - Nach Zündung EIN läuft immer dieselbe Initfolge: 0x0 (3 s), dann 0x1/0x2/0x3 mit Bit 16 = 1
    für 2 s, dann der Endzustand.
  - Besetzt: 0x6 → nach **exakt 60,0 s** 0x2 + Bit 16, in allen 14 Fällen mit vollständigem Verlauf.
  - Leer: 0xB (Gurt offen) bzw. 0x9 (Gurt gesteckt ohne Insasse; so sind die Solofahrten
    geloggt, z. B. 18.09. 090404 "Gurt um den Pi").
  - Deutung als Kontrollleuchten (im Nachtrag unten widerlegt): Bit 30 = PASSENGER AIRBAG ON (60 s nach Belegung), Bit 31 = OFF
    (dauerhaft bei leerem Sitz), Bit 16 danach = Airbag scharf, Bit 28 = leer (in allen Logs
    konsistent). Die Leuchten am Auto sind noch nicht angesehen.
  - 7 Ein-/Ausstiege passen zu den Türereignissen (u. a. 18.09. 093544: B→6 bei 5,1 s, 2→B bei
    763,7 s; 18.09. 170350: B→6 bei 122,6 s).
- **`DriverSeatbelt_Buckled` (0x340 Bit 27):** in keinem der 312 928 Frames bei > 20 km/h offen.
  Das Einstecken liegt 2,6-225 s nach Zündung, das Lösen am Fahrtende bzw. beim Tankstopp. Plausibel.

### 4. C9: gemessenes Lambda und Kat-Temperatur

`LambdaMeasured_CAN` (PID 0x34, alle 10 s) gegen das nächste `LambdaCommanded_CAN`-Sample
(≤ 0,2 s) in 7 Logs vom 26.09.:

| Zustand | n | Ist (Median) | Soll (Median) | Ist − Soll: Median (P10…P90) |
|---|---|---|---|---|
| Volllast (APP ≥ 90) | 12 | 0,874 | 0,874 | −0,003 (−0,018…+0,004) |
| Teillast | 424 | 0,990 | 0,992 | +0,001 (−0,030…+0,058) |
| Leerlauf/Rollen | 342 | 0,991 | 0,992 | 0,000 (−0,021…+0,026) |
| Schub (FuelCut) | 118 | 2,000 | 2,000 | 0,000 |

- Die Volllast-Anfettung (0,83-0,96) wird auf 0,02 genau getroffen.
- In Teillast pendelt der Ist-Wert im geschlossenen Regelkreis um 1 (72 % innerhalb ±0,03),
  ohne systematische Abweichung.
- Im Schub stehen beide auf 2,0 (Anschlag der Sonde bzw. der Kodierung).
- Größere Abweichungen sind Übergänge (Schubeintritt, Gasstoß) mit dem 10-s-Raster.

`CatalystTemp_CAN`: 358-898 °C in den Fahrten (Maximum 120235 auf der Autobahn, ~12:22).

- Anstieg unter Last (> 40 % Moment, kein Schub): Median +133 K/min.
- In Schubphasen (> 80 % des Intervalls): −26 K/min.
- Korrelation Anstieg ↔ mittleres Moment im Intervall r = 0,47 (876 Intervalle).
- Ein Broadcast-Gegenstück gibt es nicht (Suche 26.09. abends: bestes Byte r = 0,66, und das
  ist Geschwindigkeit); der Kanal geht nur über das Polling.

### 5. `VehicleSpeed` liest 2,9 % zu hoch - betrifft das ganze Fahrleistungsmodell

GPS-Geschwindigkeit / `VehicleSpeed` (dlg, OBD PID 0x0D, beide > 40 km/h, GPS-Verzug 0-3 s
ausgeglichen) über **70 dlg-Logs** vom August und September: **Median 0,971** (IQR 0,970-0,972),
August und September gleich. Der CAN-Wert 0x202 ist derselbe (0,966-0,970 an drei Logs vom
26.09.). Der Tacho-/ECU-Wert rechnet also mit einem ~3 % zu großen Abrollumfang; bei 205/40 R17
mit abgefahrenen Semi-Slicks plausibel.

Alle Modellskripte nehmen `VehicleSpeed` als wahre Geschwindigkeit, keines nutzt GPS:
`drivetrain_model_validation.py`, `top_speed_validation.py`, `partial_load_model.py`,
`precise_vmax_validation_2026_09_12.py`, `coastdown_analysis.py`, `braking_model.py`,
`corner_speed_model.py` und die CAN-Kurvenauswertung. `r_dyn` = 0,2985 m wurde über
Drehzahl/`VehicleSpeed` "bestätigt" (Fehler 0,4-0,7 %). Das zeigt nur, dass der ECU-Wert mit
diesem Radius rechnet.

Wirkung (k = 0,971):

| Größe | im `VehicleSpeed`-Rahmen | wahr |
|---|---|---|
| Geschwindigkeiten, Vmax, Strecken | +3,0 % | z. B. 236 → 229 km/h |
| gemessene Längsbeschleunigung/Verzögerung | +3,0 % | −0,91 → −0,88 g |
| Querbeschleunigung aus v·Gierrate | +3,0 % | |
| μ bzw. a_lat aus v²/R (Kurvenmodell) | +6,1 % (k⁻²) | μ-Band 1,0-1,3 → 0,94-1,23 |
| r_dyn | 0,2985 m | **≈ 0,290 m** |
| CdA aus Ausrollversuch (Rahmenfehler) | CdA_fit = k · CdA_wahr | 0,647 → ~0,666 |
| Crr aus Ausrollversuch | Crr_fit = Crr_wahr / k | 0,013 → ~0,0126 |
| η bei festem Momentkennfeld | η_fit = η_wahr / k² | 0,93 → ~0,88 |

- Innerhalb des Modells ist das weitgehend konsistent: Gangerkennung, Drehzahl ↔ v und relative
  Vergleiche Modell/Messung laufen alle im selben Rahmen. Die Parameter η/CdA sind ohnehin nur
  "gekoppelt plausibilisiert" und haben den Faktor aufgenommen.
- **Schief wird es, wo absolute Größen herauskommen oder mit echter Geometrie gemischt wird:**
  - Vmax-, 0-100- und Brems-g-Angaben liegen ~3 % zu hoch.
  - Der μ-Wert aus dem Kurvenmodell liegt ~6 % zu hoch.
  - Die Rundenzeitsimulation am Spreewaldring rechnet Modellkräfte aus dem v-Rahmen auf echten
    Metern der Streckengeometrie.

**Vorschlag, nicht umgesetzt** (validiertes Modell, Entscheidung beim Nutzer):
- Eine Konstante `SPEED_TRUE_FACTOR = 0.971` an einer Stelle (Lade-Helfer für `VehicleSpeed`)
  einführen.
- Danach r_dyn auf ~0,290 m setzen, CdA/Crr/η im wahren Rahmen neu anpassen und die
  Validierungen (Gang 4, Vmax-Plateaus, Ausrollen, μ-Band) neu laufen lassen.
- Bis dahin absolute Angaben mit 0,971 (Geschwindigkeit, Beschleunigung) bzw. 0,943 (μ)
  umrechnen.

### Sonst geändert

- DBC nur Kommentare:
  - `ReverseGear`, `Reverse_Flag_maybe`, `MT_Gear_Actual` und `CC_Mode_Related2`: Rückfahrschalter.
  - `EmergencyStopSignal_maybe`, `HighDecel_maybe`, `PassengerSeatEmpty_maybe` und
    `PassengerSeatPending_maybe`: Nachträge.
- Keine neuen Signale, also kein Neudekodieren und kein Datalake-Lauf nötig.
- DBC auf den Pi kopiert (md5 identisch).

### Nachtrag: Beifahrer-Leuchte (Nutzer) und Ganganzeige im Dash (2026-09-26, ~21:00)

**Beifahrer-Leuchte:** der Nutzer hat sie heute beobachtet. Sie geht beim Hinsetzen an und aus,
sobald der Beifahrer angeschnallt ist - im 120235 also 7 s (538,5 → 545,1 s), nicht 60 s. Damit
ist die Deutung oben (Bit 30 = Airbag-ON-Leuchte, Bit 31 = OFF-Leuchte) **falsch**.
- Bit-Suche über alle IDs in beiden Einstiegen mit bekannter Reihenfolge (26.09. 120235 und
  18.09. 170350, 122,6 → 130,3 s): nur das Gurtbit 26 selbst trennt das Fenster.
- Die Leuchte hat kein eigenes HS-CAN-Bit; das Kombiinstrument bildet sie aus
  "besetzt" (Bit 28 = 0) und "Gurt offen" (Bit 26 = 0).
- Bit 30 bleibt "Klassifizierung läuft" (60 s), Bit 31 "leer bestätigt".
- DBC-Kommentar und Katalog korrigiert.

**Ganganzeige im Renncockpit (`dash_gui.py`):** bisher `MT_Gear_Actual` allein. Das zeigte im
Stand, im Rückwärtsgang und bei getretener Kupplung "N" und direkt nach Zündung EIN "R" (Initwert
7). Neu `_gear_label()`:
1. `ReverseGear_IC` (0x09F Bit 0, neu in der DBC, 5 Hz) = 1 → **R**. Das ist ~0,3-0,5 s schneller
   als 0x445 und stimmt in allen Logs bis auf Flanken mit dem PCM-Rückfahrschalter überein.
2. `MT_Gear_Select` = Neutral → **N**, außer beim Rollen (> 3 km/h) mit getretener Kupplung. Das
   sind Schaltvorgänge durch die Neutralgasse (0,2-0,3 s, Kupplung in 90 %, Drehzahl passt zu
   keinem Gang); dann bleibt der letzte Gang stehen, die Anzeige ist ohnehin babyblau.
3. `MT_Gear_Actual` 1-6 → dieser Gang.
4. Gang drin und `MT_Gear_Position` ≥ 19 (Stand/Anfahren, Kupplung schleift) → **1**.
   `MT_Gear_Position` ist keine Hebelposition, sondern übersetzungsartig (im 1. Gang 11-20 beim
   Anfahren); 19/20 ohne Neutral heißt 1. Gang.
5. sonst letzten Gang stehen lassen.

Wiedergabe mit echten Frames und derselben cantools-Dekodierung wie `can_backend.py`
(`decode_choices=True`, Select/Position kommen als Text "InGear"/"N/1st", Position 20 als Zahl),
Logs 120235/142216/184447:
- R in 99,6-100 % der Rückwärtszeit.
- Beim Fahren gleich `MT_Gear_Actual` in 99,8-100 %; der Rest sind Schaltflanken von 0,1 s.
- Anzeigewechsel 446 → 168 (142216).
- Im Stand mit Gang "1" statt "N".

Tests in `test_dash_gui.py` (Funktion + Halten beim Schalten), auf dem Pi grün, ebenso
`test_can_backend.py`. Die Live-Liste "Rückwärtsgang" in `can_backend.py`, `status_gui.py` und
`dash_gui.py` zeigt jetzt `ReverseGear_IC` statt des toten `Reverse_Flag_maybe`. Deployt, md5
identisch (Backup `backup-2026-09-26d/`), `can_backend.py` und `dash_gui.py` um 21:01 neu
gestartet. Live-Prüfung bei der nächsten Fahrt.

## Tempomat-Anzeige in der Gaspedal-Kachel des Dash (2026-09-26, Nutzerwunsch)

**Anlass:** Nutzer will, dass die GASPEDAL-Kachel im Renncockpit bei aktivem Tempomat statt
der (dann ohnehin ~0 %) Pedalstellung die Drosselklappe zeigt - in **grüner Schrift** als
Kennzeichnung. Sobald der Tempomat aus ist oder der Fahrer selbst Gas gibt, wieder `APP` in
Normalfarbe.

**Umsetzung (`dash_gui.py`, `can_backend.py`):**
- `_gas_card_source(app, etc, cruise_active)` liefert `(Wert, Farbe)` für die Kachel:
  Tempomat-Flag gesetzt UND `APP` ≤ `CRUISE_APP_MAX` (2 %, `APP` liegt losgelassen nicht
  exakt bei 0) → `ETC_ACT` (`_ThrottlePosition_pct_derived`, OBD-PID 0x11 aus dem schnellen
  `tpms_poller`-Poll) in `GREEN`; sonst `APP` in `TEXT`. Fehlt die Drosselklappe (Poll
  älter als `LIVE_STALE_S`), fällt die Kachel auch bei aktivem Tempomat auf `APP` zurück
  statt einen Strich zu zeigen. `MetricCard.set_value()` nimmt dafür jetzt eine optionale
  Textfarbe.
- **Das eigentliche Problem: wir haben kein verifiziertes "Tempomat regelt"-Signal.**
  Kandidaten aus Fremdquellen, alle noch nie gegen ein eigenes Log geprüft:
  - opendbc `mazda_2017` (`data/can/external/`): `0x21F CRZ_EVENTS` (Sender PCM),
    `CRUISE_ACTIVE_CAR_MOVING` = 16|1@0+ = **Byte2 Bit0**, `CRZ_SPEED` = Byte0-1. `0x21F`
    ist bei uns eine komplett leere `HS_PCM`-Botschaft (siehe Deep-Search-Plan). Da der
    Tempomat beim ND vom PCM geregelt wird, ist das der plausibelste Kandidat.
  - opendbc `0x21C CRZ_CTRL`, `CRZ_ACTIVE` = Byte0 Bit3 - kommt vom FSC/MRCC-Modul; ohne
    Radar-Tempomat beim ND vermutlich nicht gesetzt.
  - berumiya-Upstream in unserer DBC: `0x165` `CC_Mode_Related`/`CC_Mode_Related2`
    (VAL 0=OFF/1=ON) und `CC_SetSpeed`.
- Gewählt: **`0x21F` Byte2 Bit0**, roh in `can_backend.py` extrahiert
  (`extract_cruise_active`, Snapshot-Key `543:_CruiseActive_maybe_derived`, `0x21F` neu in
  `NEEDED_CAN_IDS`). **Bewusst NICHT in die DBC übernommen** (Regel aus
  `data/can/external/README.md`: erst gegen eigene Logs prüfen). Fehlermodi sind gutartig:
  Flag nie gesetzt → Kachel zeigt wie bisher `APP`; Flag bedeutet "Tempomat bereit" statt
  "regelt" → bei losgelassenem Pedal steht die Drosselklappe in Grün, was inhaltlich weiter
  stimmt.
- **Prüfwerkzeug `scripts/can_cruise_flag_check.py`** (neu): teilt ein Log anhand der
  Fahrsituation in "Tempomat plausibel" (Pedal los, >40 km/h, Drosselklappe/Last trotzdem
  offen), "Schubbetrieb" (Pedal los, Last aus) und "Fahrer gibt Gas" und gibt für jeden
  Kandidaten - sowie für **alle 64 Bits von `0x21F`** - den Anteil gesetzter Zeit je
  Situation aus. Ein brauchbares Flag ist in der ersten Spalte ~100 %, sonst ~0 %.
  `--window t0 t1` für eine sicher bekannte Tempomat-Phase. Gegen ein synthetisches Log
  (Byte2 Bit0 nur in der Tempomat-Phase gesetzt) verifiziert; **gegen ein echtes Log noch
  offen** - Kandidat: der letzte Log vom 06.09.2026 (5 Tempomat-Kurven bei 92-94 km/h, siehe
  `projekt-stand.md` "Kurvendetektion für schnelle Großradius-Kurven").

**Tests:** `test_dash_gui.py` (+2: Quellen-/Farbwahl, `MetricCard`-Farbe),
`test_can_backend.py` (+1: Bit-Extraktion, `0x21F` im SocketCAN-Filter). Alle 14 unter
Xvfb grün. **Noch nicht auf den Pi deployt** (`dash_gui.py` + `can_backend.py` müssen
zusammen, siehe `status/pi-runtime-state.md`).

**Nächster Schritt:** `python scripts/can_cruise_flag_check.py data/can/candump-2026-09-06_<…>.log`
auf dem Tempomat-Log laufen lassen. Bestätigt sich Byte2 Bit0 → Signal als
`CruiseActive` in `MX5ND_6thGenMazda_HSCAN_extended.dbc` eintragen (mit CM_-Herleitung) und
`can_backend.py` auf den DBC-Decode umstellen; ist es ein anderes Bit → `CRUISE_FLAG_BYTE`/
`CRUISE_FLAG_BIT` anpassen; ist `0x165 CC_Mode_Related*` besser → `CRUISE_FLAG_*` in
`dash_gui.py` auf `(357, "CC_Mode_Related2")` umstellen (Wert kommt dann als Choice-String
`"ON"`/`"OFF"`, `bool()` reicht nicht mehr).

## Tempomat-Zustand gefunden: `0x165 CC_Mode_Related == 149` (2026-09-26)

Ergänzt den Abschnitt "Tempomat-Anzeige in der Gaspedal-Kachel" oben; dessen Kandidat
(`0x21F` Byte2 Bit0) ist widerlegt. Ein Log vom 06.09. gibt es als CAN nicht (CAN-Logging
startet 11.09., am 06.09. nur Handy-`.dlg`). Stattdessen:

- **`candump-2026-09-19_163755`, `--window 562 645`** (Logbuch: APP=0 bei 187 km/h, Nutzer hält
  Tempomat für sehr wahrscheinlich): `0x21F` Byte2 ist in allen 52.226 Frames **konstant 0** →
  das opendbc-Bit gibt es beim ND nicht. Die Bit-Tabelle des Skripts blieb unbrauchbar (Byte0/1
  sind ein stufenweise springender Wert, "Fahrer gibt Gas" hat nur 2 s).
- **`candump-2026-09-26_184447`** (Nutzer: Tempomat in den letzten Minuten bei ~42 km/h):
  `CC_SetSpeed` (0x165) steigt bei t=179 s auf 55 und bei t=318 s auf 45, jeweils bei losgelassenem
  Pedal und 51,5 bzw. 41,7 km/h. `0x21F` Byte0-1 (big-endian, `0,005·raw − 0,5`, opendbc
  `CRZ_SPEED`) zeigt exakt diese echte Geschwindigkeit im Setzmoment, `CC_SetSpeed` die
  Tacho-Anzeige (~4 % höher). **Beide bleiben nach dem Abbrechen gespeichert** — sie sagen "Soll
  gesetzt", nicht "regelt".
- **`CC_Mode_Related`** (0x165, 9 Bit) hat die Werte 141 (aus/bereit), **149**, 302 (Bremse/Stand),
  selten 129/174. Das Skript hatte es nur auf "≠ 0" geprüft und als konstant verworfen. 149-Segmente
  beginnen in beiden Logs genau dort, wo sich `CC_SetSpeed` ändert (26.09.: 179–218 s bei 51,9 km/h,
  318,5–349,5 s bei 42,2 km/h mit `APP` = 0; 19.09.: u.a. 564,5–655,5 s bei 187 km/h), und enden
  beim Abbrechen (Wert fällt auf 141, Soll bleibt gespeichert). `APP` ist in fast allen Segmenten
  durchgehend 0; bei Übersteuern durch Gasgeben (19.09. 155–217 s, 318–340 s) bleibt 149 stehen.
- **Umsetzung:** `dash_gui.py` liest `c.get(357, "CC_Mode_Related") == 149`; `0x165` ist per DBC
  ohnehin im Snapshot (`decode_choices=True` liefert für 141/149/302 Ints, nur 0/1 wären
  "OFF"/"ON"). Die Roh-Extraktion von `0x21F` in `can_backend.py` samt Test ist entfernt, das
  Backend ist damit wieder identisch mit dem Pi-Stand. DBC: nur CM_-Kommentare zu `CC_Mode_Related`
  und `CC_SetSpeed` ergänzt, keine Signaländerung.
- **Offen:** ob 149 auch "Tempomat an, noch nicht gesetzt" abdeckt (nie beobachtet), und die
  Bedeutung der Bits von 141/149/302 im Einzelnen (149 = 0x95, 141 = 0x8D).
- **Verhalten nach dem Beenden (Nutzer hat heute Vormittag mit der Bremse beendet; ~50
  149-Segmente in `candump-2026-09-26_130440` bis `_154000` ausgewertet):** Beim Abbrechen fällt
  `CC_Mode_Related` von 149 auf 141 (bei Bremse zeitweise über 302, dann 141), `CC_SetSpeed`
  bleibt **unverändert gespeichert** (z. B. 65/60/57/61/43 km/h Tacho), das Tempo rollt danach
  frei aus (~2-4 km/h pro Sekunde), `APP` ist zunächst 0. Innerhalb eines 149-Segments ist
  `BrakeSwitch_PCM` nie gesetzt. Segmente enden sowohl mit Bremse (Ende 302/310, `BrakeSwitch`=1)
  als auch ohne (direkt 141, Auslöser aus dem Bus nicht erkennbar: Tempomat-Taste, Kupplung o. ä.).
  Bei Übersteuern durch Gasgeben (`APP` bis 90 %) bleibt 149 stehen, dann zeigt der Dash wegen
  `APP` > 2 % korrekt `APP` statt der Drosselklappe. Einmal (`154000`, ~98 s) wurde
  `CC_SetSpeed` beim Beenden zusätzlich auf 0 gesetzt, vermutlich Hauptschalter aus; nicht geprüft.
  **Für den Dash ändert sich nichts:** 141 = keine grüne Anzeige, egal was `CC_SetSpeed` sagt.


## Tempomat-Tests, Spur-Linien, Außentemperatur und i-stop-Uhr aus den Logs vom 26.09. (2026-09-26 nachts)

Anlass: Nutzer meldet vier Beobachtungen zu `status/can-open-fields.md` und will wissen, was von
den Tests sonst noch in den heutigen Logs steckt. Datenbasis: die 8 CAN-Logs `…_120029` bis
`…_184447` (Filenamen = Ortszeit).

### AmbientTemp: 20 °C in der letzten Fahrt

Nutzer las in der letzten Fahrt (`…184447`, Byte7 73-81) 20 °C am Kombiinstrument ab. Die
DBC-Formel 0,35·raw − 6,3 gibt dafür 19,3-22,1 °C, 0,25·raw dagegen 18,3-20,3 - **ein
Ankerpunkt trennt die Steigung nicht**. Zusatz: Byte7 im Minutenmedian bei > 90 km/h (89 Fenster,
alle Logs seit 11.09.) gegen die Stundentemperatur der Open-Meteo-Station (Berlin-Nord):
T = 0,215·raw + 0,9, r = 0,85, RMSE 1,6 K; wegen Regressionsverdünnung liegt die wahre Steigung
bei 0,22-0,30. Die Wetterstation zeigte 18-19 °C, das Kombiinstrument 20 (warmer Asphalt, üblich).
Formel bleibt, Größenordnung ist bestätigt, für die Skala fehlt ein zweiter Anzeigewert bei
deutlich anderer Temperatur (< 10 °C).

### Tempomat: Tasten, Regelflag, Enden (Test C8)

Das Bit-Übergangsverfahren (jede Botschaft/jedes Bit, dessen Übergänge in ±0,5 s um die 55
Tempomat-Segmente ≥ 10 s liegen, gegen die Zufallsrate) findet drei Bits mit 55/55 Treffern:

- **`0x0FD` Bit 61** (Byte7 Bit5, 50 Hz): 0, solange `CC_Mode_Related` (0x165) 149 ist. Über 33
  Logs 356.029 Frames beide gleichzeitig, 61 Frames Flag 1 bei 149. Schneller als 0x165, in der DBC
  als `CruiseActive_Inv`.
- **`0x09D`** (Botschaft mit `CRU_CON_SW1`, 10 Hz): Lenkrad-Tastenpulse, Byte2 ist die invertierte
  Kopie von Byte0. Byte0 Bit5 = **SET/-** (60 von 60 Tempomat-Starts), Bit0 = **CANCEL** (26 von 60
  Enden, `CC_Mode_Related` 149 → 141 zeitgleich), Bit3 = **RES/+** (Sollgeschwindigkeit 45 → 46 →
  48 → 49 bei einzelnen Tippern). Das sind die bisher offenen „0x09D Bits 17/20/22" (Byte2).
  Byte1 Bit5 pulst beim ersten Hauptschalterdruck nach Zündung EIN (129 → 141, 4 Ereignisse,
  `CruiseMainSwitch_maybe`); 129 = Hauptschalter aus, 141 = ein/bereit.
- **Enden aller 60 Segmente erklärt:** Bremse 17, CANCEL-Taste 26, Kupplung 17 (Kupplungsweg > 20
  raw am Ende, alle 17 „sonstigen"). 149 gibt es nie ohne SET.

**Der B96-Fall (Nutzerbericht, 120-150 km/h, Bremse, Auflaufen, wieder Gas):** ist in `…_120235`
das Fenster 12:18:50-12:21:14. Ablauf: SET bei 132 (12:18:50), Gas + SET bei 146 (12:19:46), Bremse
12:19:51 bei 145 km/h (149 → 182 → 302 → 141) - Tempo fällt in 4 s auf 130 -, Gas, SET bei 149
(12:20:01), wieder Bremse 12:20:07 (149 → 127 km/h in 6 s), SET bei 131 (12:20:11), danach 63 s Tempomat mit konstanten
131 km/h (VehicleSpeed; ~127 GPS, das Auto war vor dir), 12:21:14 **CANCEL-Taste** (nicht Bremse)
und sofort Vollgas bis 200 km/h. Das passt zu „Auto war weg, wieder beschleunigt", nur dass das
Ende mit der Taste geschah. Die Bremsenden bei 120-150 km/h heute sind genau zwei: 12:19:51 und
15:01:26 (`…142216`, 120 km/h). Wert 182 (statt 302/310) beim Bremsen steht nur bei hohem Tempo.

**Kamera-Abstand (0x244):** blieb bei dem ganzen Auflaufen auf dem Basismuster
(`64 F0 64 F0 64 F0 64 F0`), die Frontkamera meldet auf dem Bus keinen Vorausfahrzeug-Abstand.
Die einzige Abweichung heute: 12:26:28, 18 s bei ~70 km/h in `…120235` (Byte4 113-115 langsam
steigend, Byte5/7 identisch und schnell fallend, Byte6 zählt 44 → 4 in 3 s herunter) - nur ein
Kandidat, Nutzer fragen, was da vor dem Auto war.

### LaneOffset: die Linien-Anfahrten (Test C10)

Nur in `…120235` gibt es bei > 100 km/h Ausschläge von |Line1| ≥ 70 in nennenswerter Zahl (elf in
3,5 min, 12:18:44-12:22:16); in allen anderen Logs heute keine (dort v < 100 km/h) außer 8 verstreuten
in `…142216`. Sie liegen bei ±71…±97 - erwartet für „Rad auf der Linie" sind bei 3,35 m Spur und
1,73 m Fahrzeug ±80 (Skala 1 cm/LSB passt also). Bei TSR 120 (12:19:23-12:20:04):
+77 (12:19:23), +81 (12:19:33), +71 (12:20:04), bei TSR 100 danach −85 (12:20:32), +81
(12:20:42), −71 (12:20:50), −96 (12:21:07); davor −97 (12:18:44) beim Auffahren. Vorzeichen laut
DBC-Kommentar: nach links negativ. „Erst links, dann rechts" passt zu 12:20:32/12:20:42 und zu
12:18:44/12:19:23; eindeutig lässt es sich nicht zuordnen (auch die Kurve mit +7° Lenkwinkel
12:20:42-12:21:12 verschiebt den Wert). Scharfe Spitzen bis −175 und +233 (12:18:45, 12:19:42,
12:20:06, 12:20:27, 12:21:24, 12:21:57): vier fallen mit Gasgeben/Bremsen zusammen (Nickartefakt
der Kamera vermutet), zwei (12:20:27, 12:21:57) ohne erkennbaren Auslöser; als Linienberührung
gedeutet passen sie nicht (zurück nach wenigen Zehntelsekunden). Ein unabhängiger Skalenbeleg aus dem Gyro-integrierten Seitenversatz
scheiterte (r = 0,03 über 289 Fenster, Gyrodrift zu groß).

### 0x4D4 Byte1 ist nicht die i-stop-Uhr

66 automatische Stopps ≥ 20 s in allen Logs (längste 123 s und 119 s am 17.09. 131635, 92 s am
16.09.): alle sechs Bytes von 0x4D4 bleiben während des Stopps konstant. Byte1 springt teils 1-3
s nach dem Ende um ein paar Stufen, in einem Stopp nach Motorstart 0 → 4 → 3. Alle Bytes
korrelieren mit Fahrzeit und Strecke (r 0,4-0,8), nicht mit Stillstand oder Stoppdauer. Heute
war der längste Stopp 43 s (`…135855`), ein 2,5-min-Stopp kam in den Logs nicht vor. Die Uhr im
Infotainment rechnet das CMU vermutlich selbst aus `iStop_EngineStopped` (0x130).

### Was sonst von den Tests in den Logs steckt

C2 (Rückwärtsgang), C3 (Bordcomputer/Durchschnittsverbrauch, 14:23 Tanken), C7 (zwei
Vollbremsungen), C9 (Zusatz-PIDs), C12 (Gurte) waren bereits ausgewertet. Neu: C8 (Tempomat,
siehe oben), C10 teilweise. Nicht in den Logs: C1-Lastsprünge (kein Sprung im Batteriestrom
`BattSensor_Current_raw_maybe` ≥ 25 Schritte bei stehendem Fahrzeug mit laufendem Motor in
keinem der 8 Logs; die Zündung-EIN-Phasen vor dem Motorstart, 106 s in `…120029`, 190 s in
`…120235`, 68 s in `…142216`, sind C12/C2), C4/C5/C11/C13 (Anzeigen fotografieren, i-stop-Leuchte,
Wartungsanzeige, Steigungsschild): am Bus nicht erkennbar, Nutzer müsste sagen, ob er sie
gemacht hat.

### Nachtrag: Dash-Trigger auf `0x0FD` Bit 61 umgestellt; Ort des 0x244-Ereignisses (2026-09-26 nachts)

- `dash_gui.py`: `_cruise_active(flag, mode)` nimmt `CruiseActive_Inv` (0x0FD Bit 61, 0 = regelt),
  bei fehlendem Signal (alte DBC) `CC_Mode_Related == 149`. `0x0FD` war schon im Backend-Filter
  (`MT_Gear_Actual`), also keine Backend-Änderung. Test `test_cruise_active_prefers_0x0fd_flag_and_falls_back_to_0x165`;
  die Kivy-Tests laufen in dieser Sitzung nicht (GLX-Fehler), die reine Logik wurde separat geprüft.
  **Nicht deployt** (dash_gui.py + DBC zusammen, siehe `status/pi-runtime-state.md`).
- **Position 12:26:28 (0x244-Abweichung):** kein GPS vorhanden - das Handy-`.dlg` fehlt von 12:16:50 bis
  13:03:27. Koppelnavigation aus dem letzten GPS-Punkt (12:16:50, 52,7450 N / 13,1988 E, Kurs 112°) mit
  CAN-Geschwindigkeit (×0,971) und Gierrate, Gyro-Bias über die Schlussbedingung (Logende ≈ Start des dlg
  130327, 52,5916 N / 13,2833 E) angepasst: **etwa 52,604 N / 13,256 E, Kurs ~120° (ESE)**, Unsicherheit
  ~1-2 km (Restabstand am Logende 0,7 km, Validierung über 40 s: 69 m). Bias-Empfindlichkeit: ±0,05°/s
  verschiebt den Punkt um ~5 km.

### AmbientTemp gegen Morgenstarts und Garagenstart: Skala 0,25 °C/LSB, Offset 0 (2026-09-26 nachts)

Alle Logs seit 11.09. gegen die 15-min-Temperatur von Open-Meteo (52,65 N / 13,25 E, Byte7 von 0x420):
- **Morgenstarts** (08-09 Uhr, Auto über Nacht draußen, Sensor im Gleichgewicht; raw → Wetter): 50 → 11,5 °C,
  55 → 14,0, 58 → 14,5, 69 → 17,2, 72 → 17,4, (48 → 12,6): T = 0,235·raw + 0,7, **RMSE 0,5 K**.
  `raw/4` trifft dieselben Punkte gleich gut (12,5 / 13,8 / 14,5 / 17,3 / 18,0 / 12,0).
- **Garagenstart** (Nutzer: 24-28 °C): `…09-14_163711` beginnt bei raw 103 und fällt in der Fahrt auf 76 (Wetter 17,9 °C):
  Steigung 0,23-0,37 je nach Garagentemperatur. `raw/4` gibt 25,8 °C (im Bereich), die DBC-Formel 29,7 °C
  (darüber) - 0,35 ist damit zu steil. Bestätigung: 15.09. 17:10, Wetter 24,4 °C, raw 100-104 (`raw/4` = 25-26).
- **Anzeige 20 °C** bei raw 73-81: `raw/4` gibt 18,2-20,2 °C. Die Anzeige im Kombiinstrument ist träge (Nutzer) -
  der CAN-Wert (Rohsensor) reagiert schneller; dieser Anker ist deshalb nur grob.
- Alle Logs bei > 90 km/h gegen Wetter (raw_min, n=28): 0,193·raw + 3,6, r = 0,82, RMSE 1,5 K - streut mehr
  (Sensor-Eigenwärme, Asphalt), spricht nicht gegen 0,25.
Ergebnis: **T = raw/4 °C** passt zu allen drei Ankern; DBC steht noch auf 0,35·raw − 6,3 (Änderung nicht
durchgeführt, betrifft auch `CAN_SENTINELS["AmbientTemp"] = -6.3` in `build_datalake.py` → 0,0).
Einschränkung: nur 6 Morgenpunkte, Annahme „über Nacht draußen", Garagenwert nur als Spanne bekannt.

**Umsetzung (2026-09-26 nachts):** DBC `AmbientTemp` = `(0.25, 0)`, Sentinel in `build_datalake.py` `CAN_SENTINELS["AmbientTemp"]` von −6,3 auf 0,0. Die `*_decoded.csv` wurden nicht neu dekodiert (Aufwand), sondern nur die `AmbientTemp`-Zeilen per awk umgerechnet (`raw = (alt + 6,3)/0,35`, neu `raw·0,25`); Gegenprobe an `candump-2026-09-26_120029` gegen eine frische `can_log_parser.py`-Ausgabe: alle 184 `AmbientTemp`-Zeilen byteidentisch. Danach Datalake-Neuaufbau (Fingerabdruck der geänderten CSVs löst das Neueinlesen aus).


## Bootzeit-Optimierung 27.09.2026

Ausgangslage (Pi 4B, overlayroot): `systemd-analyze` 1:35 min, aber verzerrt - ohne CANable haelt `can-logger.service`
(`BindsTo`/`After` `can0.device`, `WantedBy=multi-user`) `graphical.target` bis zum 90-s-Device-Timeout. Aussagekraeftig
sind lightdm-Zeitpunkt (`ActiveEnterTimestampMonotonic`) bzw. der neue Dash-Erstframe in `boot_timing.log`.

**Hauptbremse:** `systemd-journal-flush` 30,8 s (370 MB persistente Alt-Journals im ro-Unterbau werden bei jedem Boot
durchgelesen; das Upper-Layer ist tmpfs, die Journals ueberleben also nie). Fix `Storage=volatile` -> sysinit.target
36,1 s -> 9,7 s, lightdm 45,4 s -> 13,3 s. Nebeneffekt: der `can-logger` steht ~26 s frueher bereit (Zeit-/NTP-Pruefung
in `restore_clock` laeuft frueher, im Auto ohne Netz egal).

Weitere Schritte: Boot-Timer/Dienste abgeschaltet, ModemManager maskiert, `camera_auto_detect=0` (siehe `SETUP.md`,
Abschnitt "Bootzeit-Optimierung"). Der Kamera-Schritt brachte messbar nichts: `bcm2835_isp/codec/v4l2` bleiben geladen
(gehoeren zur Pi-4-Media-Hardware), wireplumber laedt libcamera weiterhin (1 Journalzeile).

**Erste echte Messung (ohne CANable):** labwc startet bei 14,4 s, der Autostart (can_backend, dash_gui, panel) aber erst
bei ~32,7 s, Dash-Erstframe bei 43,4 s (Kivy: 10,7 s vom Prozessstart bis zum ersten Frame).

**Offen: 18 s zwischen labwc-Start und Autostart.** Im Leerlauf (Session-Neustart) betraegt die Luecke <1 s, mit
geleertem Page-Cache 4 s; die SD-Karte ist mit 47 MB/s nicht der Engpass (ein erster Messwert von 7,7 MB/s war ein
Artefakt). strace am labwc-Hauptthread zeigt mehrsekuendige syscall-freie Pausen (Rechenzeit/Page-Faults/Konkurrenz)
waehrend Theme-/Icon-Laden. Kandidaten fuer den naechsten Test: `initial_turbo=30`, pipewire/wireplumber/xdg-desktop-portal/
panel/pcmanfm nicht starten (Audio und Desktop werden im Auto nicht gebraucht).

**Nachtrag 27.09.2026 (Turbo, Desktop-Autostart, I/O-Befund):**
- `initial_turbo=30`: keine Wirkung (Prozessstart 33,0 s, Erstframe 43,9 s vs. 32,7/43,4), wieder entfernt.
- `pcmanfm --desktop` + `wf-panel-pi` aus dem System-Autostart genommen: Dash-Erstframe 43,4 -> 39,5 s (Kivy
  10,7 -> 6,4 s ab Prozessstart), RAM belegt 665 -> 519 MB, WLAN unbeeintraechtigt (nach Reboot verbunden).
  Der Autostart-Start selbst bleibt bei ~33 s (32,7 / 33,0 / 33,1) - die ~18 s nach labwc-Start sind also nicht das Panel.
- **Befund I/O-gebunden:** labwc hat bis zum Autostart nur 0,7 s CPU verbraucht, aber 82 MB von der SD gelesen; Gesamt-iowait
  seit Boot 54 CPU-s bei 93 s Laufzeit (4 Kerne). Im Leerlauf mit kaltem Cache dauert dieselbe Session nur 4-5 s -> beim
  Boot konkurriert alles parallel um die SD (Zufallslesen ~2450 IOPS/4k, sequenziell 47 MB/s, UHS DDR50). `read_ahead_kb`
  128/1024/4096 bringt nichts (4,0/4,5/5,5 s). Hebel waeren schnellere Karte (A2) oder weniger gleichzeitiger Start.
- Offen: wireplumber/pipewire registrieren die Bluetooth-A2DP-Endpoints erst bei ~28 s. Nur relevant, falls Bluetooth-Audio
  gebraucht wird; sonst koennten pipewire/wireplumber (und die Portals) abgeschaltet werden - Nutzerentscheid zu BT-Nutzung offen.

**Nachtrag 27.09.2026, ~00:50 (SD-Karte ist der Engpass - Korrektur):**
- **Korrektur zur obigen Aussage "SD mit 47 MB/s nicht der Engpass, 7,7 MB/s Artefakt": es ist umgekehrt.** Die 47 MB/s
  stammten aus unbeschriebenen Kartenbereichen (die Karte liefert dort ohne echten Flash-Zugriff). Auf belegten
  Bereichen: `dd` Anfang p2 **5,1 MB/s** vs. leerer Bereich 46,5 MB/s; `cat libLLVM-15.so.1` (111 MB) kalt 15,4 s = 7,2 MB/s.
  Zum Vergleich der No-Name-USB-2.0-Stick (`/home/pi/canlogs`): 19,6 MB/s auf echten Daten. Karte: SanDisk-IDs, "SD64G",
  08/2024, UHS DDR50. So langsame Lesewerte auf belegten Daten sind fuer eine intakte Karte untypisch (Alterung/
  Faelschung moeglich, nicht belegt) - auch ein Robustheitsthema, nicht nur Bootzeit.
- Per-Prozess-Sampling: labwc liest beim Start ~37 MB (v.a. `libLLVM-15` 52 MB resident, `libgallium` 14 MB) per Page-Faults.
- Boot-Preload (diese Bibliotheken frueh am Stueck lesen, 204 MB) getestet: **schlechter** (lightdm 13 s -> 40 s,
  Erstframe 48 s), weil der Preload bei ~6 MB/s ~33 s die Karte belegt. Wieder entfernt.
- Audio-Kette + polkit-Agent/pwrkey/pprompt abgeschaltet (Details `SETUP.md`). Erstframe-Verlauf ohne CANable:
  43,4 -> 39,5 (Panel weg) -> 35,7/35,2 -> **34,6 s**. RAM belegt ~500 MB.
- **WLAN-Regression gefunden+behoben:** Boot mit "4-Way Handshake failed" (Signal 89 %) -> NM fragt Passwort-Agenten, es gibt
  ohne Panel keinen -> "no-secrets", Autoconnect gesperrt. Vorher hat vermutlich die Agent-Registrierung des Panels (Start
  nach dem Fehler) die Sperre aufgehoben (abgeleitet aus dem NM-Verhalten, nicht nachgewiesen). Fix: `wlan-watchdog.timer`,
  live getestet (verbunden -> nichts; `nmcli dev disconnect` -> wieder verbunden).
- Groesster verbleibender Hebel: andere Karte (A1/A2, Markenware) oder USB-Boot; per Software ist nicht mehr viel zu holen.

**Nachtrag 27.09.2026, ~00:45 (WLAN-Watchdog kuerzer, Uhrsprung im laufenden Log):**
- Watchdog-Timer auf OnBootSec=30/OnUnitActiveSec=15/AccuracySec=1s (vorher 60/120 und implizit bis +1 min Verzug).
  Kosten ~40 ms CPU/Lauf; Erstframe unveraendert 35,0 s; Laeufe im Journal bei 30,5 s und 46,5 s.
- Analyse Uhrsprung: `candump -l` benennt die Datei einmal beim Start, der clockstate-Marker wird ebenfalls nur
  beim Start geschrieben (`restore_clock()` laeuft einmal beim Start des Loggers). Kommt NTP erst waehrend der Fahrt,
  springen die Frame-Zeitstempel mitten in der Datei um die Uhrabweichung nach vorn (keine Datenluecke, nur Zeitsprung).
  `build_datalake.py` nimmt dann den ersten Frame als t0 (Name und erster Frame stimmen ueberein) -> Teil vor dem Sprung
  falsch datiert, Teil danach richtig, dazwischen eine Scheinluecke. `fix_can_log_clocks()` greift nur bei Marker
  "korrigiert" und verschiebt das ganze Log um EINEN Offset - passt bei Sprung im Log nicht. Seit der Bootbeschleunigung
  startet der Logger (~10 s) fast immer vor dem NTP-Sync (~35-50 s) -> zu Hause ist das der Normalfall.
  Live-Wirkung auf dem Pi harmlos (Poller feuern einmal sofort, REC-Timer im Dash springt).

## Sprungkorrektur fuer Uhrspruenge mitten im Log (27.09.2026)

`run_daily_pipeline.py`: `find_clock_jump()`/`fix_clock_jump()` laufen in `sync_can_logs_from_pi()` direkt nach dem
Entpacken, vor `can_log_parser.py`. Eine Frame-Luecke > 5 s gilt als Uhrsprung (bei laufendem Bus kommen Frames im
ms-Takt; Scan aller 48 lokalen Logs: groesste normale Luecke 1,27 s). Sprung = Luecke minus Frame-Abstand davor.
Ablauf wie `fix_can_log_clocks()`: erst umbenennen (Pi + lokal, `_rename_can_log`), dann Zeitstempel vor dem Sprung
ganzzahlig in us verschieben, Marker auf `ntp_sprung_korrigiert` (gilt in `_clockstate_warning` als ok, damit
`fix_can_log_clocks` nicht ein zweites Mal korrigiert). Mehrere Spruenge oder Rueckwaertssprung -> nur Meldung.
Originale Zeitstempel bleiben in der `.log.gz` (lokal und Pi).

**Validierung am echten Fall:** Bestands-Scan findet genau einen Sprung, `candump-2026-09-11_201950` Zeile 43321,
+67588,875 s -> neuer Name `candump-2026-09-12_150619` = das bekannte Duplikat. Der korrigierte Teil vor dem Sprung
endet bei 1789218396,712 s, `_150619` beginnt bei ...396,713 s: lueckenloser Anschluss auf 1 ms. Das Bestands-Log selbst
bleibt unangetastet (steht in `KNOWN_CAN_LOG_DUPLICATES`, Korrektur wuerde mit `_150619` kollidieren).

Nebenbei: `fix_can_log_clocks()` benennt nicht mehr um, wenn der ermittelte Offset den Namen nicht aendert (spaeteres Log
desselben Boots nach NTP-Sync; der Marker stammt vom Logger-Start). Offener Rest dazu: `session_logger.write_clock_marker()`
sollte den NTP-Zustand je Log neu pruefen - zusammen mit dem RTC-Einbau (Zustand "rtc") erledigen.
Test: `scripts/test_run_daily_pipeline.py` (8/8).

## Kupplungspedal "haengt" beim Launch 14:39:14 (26.09.2026, Analyse 27.09.2026)

Anlass: Nutzer liess beim besten Start aus dem Stand (candump-2026-09-26_142216, t=1018,8 s) nach dem Bisspunkt das
Pedal nach eigener Wahrnehmung fallen; das Pedal blieb in zwei Stufen stehen und schlug am Ende gegen die Schuhsohle,
danach roch die Kupplung deutlich. Nachstellen mit weniger Last gelang nicht.

Befund aus `Clutch_Pedal_Position_raw` (50 Hz, % = 0,4665*raw+0,56), Motordrehzahl und Hinterraedern (1. Gang,
130,2 1/min je km/h, aus eingekuppeltem Zustand bestimmt):
- Anfahrt 90 % → 45 % in 0,35 s, dann **Plateau 1 ≈43 % (raw 91-92) 0,5 s**, langsam auf 33 %,
  **Plateau 2 = 33 % (raw 69,0 ohne jede Aenderung) 0,56 s**, dann 33 → 23 % in 0,24 s und 23 → 0 % in 60 ms
  (am Ende ≈0,8 m/s am Pedal = so schnell wie ein im Stand fallen gelassenes Pedal, 14:41:33: 0,9 m/s).
- Kein Sensor-Artefakt: die Kupplung rutschte waehrend beider Plateaus wirklich (Schlupf 4600 → 2400 1/min,
  Motor 6000-6300 1/min, 0,5-0,7 g). Reibleistung aus Laengsbeschleunigung (1180,7 kg, r 0,2985 m, eta 0,9)
  bis 75 kW, **≈88 kJ in 1,5 s**, Kupplungsmoment 130-180 Nm.
- Plateau 2 endet bei t≈1,44 s, genau als der Kupplungsschlupf endet: die Hinterraeder brechen bei 1,3-1,4 s durch
  (hinten 49-51 km/h, vorn 29-31 km/h) und drehen die Kupplungsausgangsseite auf Motordrehzahl; ab 1,28 s
  TCS-Momentenanforderung, Laengsbeschleunigung 0,7 → 0,5 g.
- Einzigartig im Datalake: laengste Episode "Pedal 20-120 raw bei >4500 1/min" aller CAN-Logs seit 12.09. und die
  einzige davon mit Vollgas. Zwischengas-Rueckschaltungen bei 6000-6800 1/min (15:05:04, 15:45:54; APP 0,
  kaum Moment) zeigen ein sauber folgendes Pedal ohne Plateaus → Drehzahl allein loest es an diesem Auto nicht aus.
- Nachstellversuch 14:41:33 (Stand, Leerlauf, 750 1/min): 198 → 0 raw in 0,28 s, kein Haenger. Die Starts
  14:07:22/14:12:33 (135855) und 14:41:47 liefen bei ~2000 1/min mit wenig Schlupfenergie.

Recherche: NHTSA PE 11-024 (Ford Mustang 2011-12) beschreibt "clutch stay-out" bei >4000 1/min, Ursache
"rotating inertia of the clutch components", Abhilfe neue Pedalteile (TSB 10-19-4). Fuer den ND weder TSB noch
bekanntes Fehlerbild gefunden; Werkstatthandbuch (mx5manual.com) zeigt keine Verzoegerungsdrossel in der
Kupplungsleitung und einen "clutch stroke sensor" am Pedal (i-stop). Allgemeine Ursachen fuer ein haengendes Pedal:
schwergaengiger Geber-/Nehmerkolben, korrodiertes Fuehrungsrohr des Ausruecklagers (wird bei Hitze schlimmer).

Offen: Fuss/Sohle, Stay-out oder Reibung im Ausruecksystem lassen sich aus den CAN-Daten nicht trennen.
Entscheidend waere eine Fussraumkamera beim naechsten Start mit viel Schlupf; bis dahin Pedal, Druckstange und
Kupplungsfluessigkeit (Stand, Farbe, Leckage am Nehmer) sichtpruefen.

## Dash-Überarbeitung: Backend-Ausfall, NTP-feste Zeitbasis, Selbstneustart, Rendering (27.09.2026)

Anlass: Nutzerauftrag, alles rund um das Dash auf dem Pi durchzusehen und eigenständig zu verbessern. Code-Durchsicht
von `dash_gui.py`, `can_backend.py`, `scripts/pi-config/` und Tests; kein Layout-/Design-Umbau. **Nicht deployt**
(kein Netzzugang zum Pi aus der Arbeitsumgebung), Deploy-Schritte in `status/pi-runtime-state.md`.

**Gefundene Schwächen und Fixes:**
1. **Backend-Ausfall wurde nicht erkannt.** `SnapshotClient` hielt den letzten UDP-Snapshot unbegrenzt. Stirbt
   `can_backend.py` während der Fahrt, blieben `logging=True` und der Drive-Screen stehen, der REC-Timer lief
   weiter, nur die Werte wurden nach 2 s zu "–". Jetzt gilt das Backend nach 3 s ohne Snapshot
   (`BACKEND_STALE_S`, Backend sendet mit 50 Hz) als ausgefallen: der Status-Screen zeigt rot "FEHLER / BACKEND
   ANTWORTET NICHT" mit der Dauer, vor dem ersten Snapshot "WARTE AUF BACKEND". Kommt das Backend zurück, schaltet
   das Dash selbst wieder auf den Drive-Screen. Außerdem zeigt der Status-Screen jetzt den Fehlertext des Backends
   (`error`, z. B. "keine DBC gefunden"); der wurde bisher nirgends angezeigt.
2. **Belegter UDP-Port** (z. B. eine zweite, von Hand gestartete `dash_gui.py`) ließ den Empfangs-Thread still
   sterben; das Dash blieb dann für immer auf "warte auf can_backend.py". Jetzt neuer Versuch alle 2 s, der Grund
   steht im Fehlertext.
3. **Zeitbasis bei NTP-Sprüngen.** Seit der Bootbeschleunigung kommt der NTP-Sync fast immer während der Fahrt
   (Abschnitt "Bootzeit-Optimierung 27.09."), die Wanduhr springt dann um Stunden bis Tage. Die Wert-Stempel im
   Snapshot waren Wanduhr-Zeit: nach einem Vorwärtssprung galten TPMS (Poll alle 120 s) und Öltemperatur bis zum
   nächsten Poll als veraltet, nach einem Rückwärtssprung wären ausgefallene Werte nie mehr veraltet, und der
   REC-Timer sprang. Jetzt stempelt `can_backend.py` mit `CLOCK_MONOTONIC` (systemweit, beide Prozesse sehen dieselbe
   Uhr) und meldet das im Snapshot (`"clock": "monotonic"`), dazu `logging_elapsed` für den REC-Timer.
   `dash_gui.py` versteht beide Formate. **Umgekehrt nicht**: ein neues Backend mit altem Dash zeigt überall "–",
   deshalb beide zusammen deployen.
4. **VMAX wurde nie zurückgesetzt.** Das Backend läuft seit dem Desktop-Login, zu Hause auch über mehrere Fahrten;
   VMAX zeigte dann den Höchstwert einer früheren Fahrt. Jetzt Reset bei jedem Beginn einer Logging-Session.
5. **Kein Neustart nach Absturz.** Backend und Dash liefen per `&` aus dem labwc-Autostart; ein Absturz (z. B. der
   OOM-Fall vom 17.09.) ließ das Dash bis zum nächsten Reboot tot. Neu `scripts/pi-config/respawn.sh`: Schleife, die
   das Skript nach 2 s neu startet (10 s, wenn es nach weniger als 10 s endet), Ausgabe nach `/tmp/<skript>.log` mit
   Exit-Code und Laufzeit je Ende. `autostart` ruft beide Prozesse darüber auf. Manueller Neustart nach einem Deploy
   ist damit nur noch `pkill -f "python3 /home/pi/canlogs/dash_gui.py"` (nicht `pkill -f dash_gui.py`, das trifft
   auch die Schleife).
6. **Rendering:** Der 30-Hz-Refresh des Drive-Screens lief auch auf Status- und Testmodus-Screen mit; jetzt nur,
   wenn der Drive-Screen sichtbar ist. Der Drehzahlbalken baute in jedem Frame die Canvas mit 60 Rechtecken neu
   auf, jetzt werden die Segmente einmal angelegt und nur die Farben der wechselnden Segmente gesetzt; ebenso die
   Shiftlight-LEDs (nur `Color.rgba`) und die Füllbalken (kein Redraw bei gleichem Wert). Fußzeile nur noch 4×/s.
   Python-Anteil von `DriveScreen.refresh()` am Desktop unter Xvfb gemessen (600 Frames): 0,29-0,33 → 0,02-0,03 ms
   pro Frame. Die GPU-Seite und die Textur-Neuberechnung der Labels sind darin nicht enthalten, auf dem Pi
   nicht gemessen.
7. **Tankglättung:** der EMA-Faktor setzte feste 30 Hz voraus; jetzt aus der echten Frame-Zeit (`_ema_alpha`,
   gleiche Zeitkonstante 8 s auch bei Frame-Einbrüchen). Beim Erscheinen des Drive-Screens (neue Fahrt) startet
   die Glättung neu; vorher kroch die Anzeige nach dem Tanken ~20 s vom alten Füllstand hoch.
8. Status-/Testmodus-Refresh 1 → 5 Hz (`POLL_INTERVAL_S` 0,2 s): die Pedal-Kacheln im Testmodus
   ("Kupplung ca. 25 %") waren mit 1 Hz zu träge; die Screen-Umschaltung reagiert damit auch schneller.

**Tests** (unter Xvfb ausgeführt, Kivy 2.3.1 wie auf dem Pi): `test_dash_gui.py` +11, `test_can_backend.py` +2, alle
41 Tests in `test_dash_gui.py`/`test_can_backend.py`/`test_tpms_poller.py` grün. Neu ist u. a. ein Test, der jedes vom
Dash gelesene Signal gegen den Kernelfilter `NEEDED_CAN_IDS` des Backends und gegen die DBC prüft (derzeit alle
vorhanden). Zusätzlich End-to-End: echte `CanBackend`-Klasse mit synthetischen Werten als UDP-Publisher, Dash
unter Xvfb in 1920×1080, Backend nach 5 s beendet und nach 5 s neu gestartet: Drive-Screen → rote Backend-Meldung
→ zurück auf den Drive-Screen, VMAX beginnt bei der neuen Session bei 0. SocketCAN/vcan gibt es in der
Arbeitsumgebung nicht; der Decode-Pfad selbst ist unverändert bis auf den Zeitstempel.

Bewusst nicht geändert: Tacho-Korrektur (`VehicleSpeed` liest 2,9 % zu hoch, Anzeige bleibt wie im Kombiinstrument,
Nutzerentscheid offen) und das Layout.

## Dash "–" bei laufendem OBD Fusion: Analyse + Zustandslogs auf SSD (27.09.2026)

**Beobachtung (Nutzer):** erste Fahrt mit dem neuen Dash/Backend (11:25-11:47, OBD Fusion am
Handy-Dongle aktiv): während der Fahrt standen alle Kacheln auf "–", nur TPMS zeigte Werte.
CAN-Adapter zweimal abgezogen/neu gesteckt (= die Lücken 11:34:16-11:36:15 und 11:47:38-11:48:12
zwischen `candump-2026-09-27_112539`/`_113615`/`_114812`, **keine** Zündungswechsel); der erste
Neustart half nicht, nach dem zweiten + Trennen von Fusion lief alles stabil (bis 16:42).

**Lesart des Symptoms:** TPMS hat im Dash 200 s Veraltungsgrenze, alles andere 2 s (Öl/Lambda
25 s). Snapshots kamen also an (sonst "BACKEND ANTWORTET NICHT"), aber ohne frische Werte.

**Ausgeschlossen (alle Tests mit den echten Frames von 11:25-11:47):**
- Bus: Broadcasts durchgehend (0x202 mit 100 Hz, keine ID-Lücke, keine Fehler-Frames).
  Fusion (Log `2026-09-27 112512.dlg`, 11:25:12-11:48:08) fragte Mode-01-Multi-PID ab
  (`05/06 01 0D …` + Flow-Control `30`, Init auf 0x7DF) und bekam durchgehend 14-17 Werte/s.
- Pi-Poller: gedrosselt wie vorgesehen (~13 statt ~170 Anfragen/s, 92 % beantwortet), schnelle
  PIDs im Median alle 0,2 s (max. 3,2 s), Öl max. 21 s. Reaktionszeit Antwort→nächste Anfrage
  0,5 ms Median wie danach - kein CPU-Engpass.
- Backend: Echtzeit-Replay 11:26-11:31 auf vcan0 in eine zweite Instanz - alle Leitwerte ≤ 2,6 s
  alt, kein Fehler. Alle 0x7E8-Payloads beider Logs durch die Poller-Decoder: keine Exception,
  keine Fehldeutung als Pi-Wert.
- Dash: komplette Dongle-Phase → echte Backend-Decodierung → echte `DriveScreen.refresh()`
  (auf dem Pi, 23.621 Durchläufe): keine Exception.
- Adapter weg/wieder da sowie `down`/`up` (vcan0 del/add): Backend verbindet sich nach 2-3 s neu.
- Ein kaputter Backend-Socket hätte der erste Adapter-Neustart behoben → eher ein Zustand, der
  an laufendem Fusion hing und nur live auftritt. **Ursache offen.**

**Warum kein Log:** `respawn.sh` schrieb nach `/tmp` (RAM); der Pi läuft im Auto am Akku und
startet je Fahrt neu. **Geändert + deployt (27.09. ~20:00):** Logs nach
`/home/pi/canlogs/applogs/<skript>.log` (eigener Ordner, weil `session_logger.py` jede `*.log`
in `canlogs/` gzippt; Pipeline holt nur `-maxdepth 1`), Rotation ab 5 MB beim (Neu-)Start.
`can_backend.py` schreibt alle 10 s `health_line()` (Framerate, Anzahl Werte, Alter von
Speed/Lambda/Öl/TPMS, Anzahl Frames auf 0x7DF/0x7E0 - dafür beide IDs im Kernelfilter, werden
nur gezählt), dazu eine Zeile bei "Verbindung verloren"; `dash_gui.py` alle 10 s
`dash_health_line()` (Snapshot-Alter, was die Kacheln mit ihren Grenzen tatsächlich anzeigen).
Nächster Schritt: kontrollierter Repro im Stand mit Fusion; beim nächsten Auftreten auf
"CAN … Hz" in der Statuszeile achten (hoch = Frames kommen an, werden aber keine Werte).

Nebenbefund: der Screenshot "CAN 1249 Hz" beim Deploy 11:04 war vermutlich die Vcan-Simulation
(can0 fehlte, kein candump aus der Zeit) - Status-Doku korrigiert.

## 2026-09-27 abends: Pipeline-Absturz an `.log.gz.tmp`, sechster No-RTC-Fall per GPX korrigiert

**Absturz:** Der Tageslauf brach mit `FileNotFoundError …150720.log.gz.log` ab. Auf dem Pi lag neben
`candump-2026-09-27_150720.log` eine halbe `….log.gz.tmp` (43 MB, Stand 16:42:48). Das Packen durch
`session_logger.py` war durch das Abschalten abgebrochen, die Rohdatei war intakt. Das Find-Muster
`candump-*.log*` hat die `.tmp` mitgenommen. Fix: `sync_can_logs_from_pi()` übernimmt nur noch `.log`,
`.log.gz` und `.txt`. Auf dem Pi habe ich das Packen von Hand nachgeholt (gzip → `gzip -t` → mv → rm,
152 MB).

**GPX als Zeitanker:** Die BasicAirData-Tracks `20260927-115642.gpx` (11:56-14:43) und
`20260927-163740.gpx` (16:37-18:41) lagen im Drive. Der Abgleich von CAN-VehicleSpeed mit der
GPX-Geschwindigkeit nutzt `_offset_candidates` und dieselben Schwellen wie der dlg-Abgleich:

| CAN-Log | GPX | RMSE | Offset | n |
|---|---|---|---|---|
| 114812 (NTP) | 115642 | 1,74 km/h | ±0 s | 3276 |
| 125452 (NTP) | 115642 | 2,07 km/h | ±0 s | 6444 |
| 144352 (kein NTP, Anker 14:41:35) | 163740 | 1,61 km/h | +6948 s | 1199 |
| 150720 (kein NTP) | 163740 | 3,51 km/h | +6947 s | 5705 |

Bei den NTP-Logs liegt der Offset genau bei 0. Damit gilt die Methode samt `GPS_SPEED_LAG_S` auch
für GPX. Umbenannt (Pi + lokal): `144352 → candump-2026-09-27_163940` und
`150720 → candump-2026-09-27_170308`. Das ist der sechste No-RTC-Fall. 112539 und 113615 liegen vor
dem ersten Track, laufen aber mit NTP. Ihr GPS steckt in der dlg `2026-09-27 112512` (GPS 11:25:15-11:48:07).
Gegenprobe gegen die dlg: 112539 RMSE 2,83 km/h bei +1 s (n=502), 113615 RMSE 1,91 km/h bei -1 s
(n=677), beide eindeutig, also im 1-s-Raster deckungsgleich. Im Datalake bleibt das GPS wie bisher
unter der dlg-log_id. Deren `timestamp_local` ist wegen des bekannten Mislabelings UTC, für einen Join
mit CAN also +2 h rechnen.

**Pipeline-Änderungen:**
- `_find_clock_offset` durchsucht jetzt auch `data/can/*.gpx`.
- `_find_matching_gpx` wählt den Track mit der größten Zeitüberlappung. Die Zeiten kommen aus dem
  GPX-Inhalt, nicht mehr aus dem Namen mit ±180 s. Ein Track deckt jetzt mehrere Logs ab, auch
  wenn candump vor dem Track startet.
- `build_datalake._build_can_target` schneidet den GPS-Teil auf den Zeitraum des CAN-Logs zu.
  Die Altpaare 11./12.09. bleiben unverändert.

Die GPX-Dateien holt die Pipeline weiterhin **nicht** automatisch aus dem Drive (nur `.dlg`),
diesmal habe ich sie von Hand nach `data/can/` kopiert.

**Nachtrag: GPS aus der dlg direkt am CAN-Log.** Wenn ein CAN-Log keinen GPX-Track hat, hängt
`build_datalake._build_can_target` jetzt die GPS-Kanäle (Breite/Länge/Höhe/GPS-Geschwindigkeit) der dlg
mit der längsten GPS-Zeitüberlappung an. Nötig sind mindestens 60 s Überlappung, sonst würden
Randsekunden einer Nachbarfahrt zählen. Die Zeitachse wird auf den CAN-Start umgerechnet, die dlg-Ticks
sind UTC. Die Daten liegen damit doppelt im Datalake, das ist so gewollt. `SCHEMA_VERSIONS["can"]` ist
auf 9 erhöht.

Alle 23 Kandidatenpaare habe ich vorher per Speed-Kreuzkorrelation geprüft. Der Rest-Offset ist
Offset minus (Name − Frames):
- ≤ 2 s bei 14 Paaren, im Abgleich eindeutig.
- `17_081218`, `18_090404` und `18_161130` liegen bei 0/−1 s, aber mit RMSE 6-7,6 km/h knapp über
  der Schwelle. Angehängt.
- Insgesamt sind damit 18 Logs angehängt.
- `26_120235` hat nur 150 GPS-Punkte in der dlg. Die KnockRetard-Datierung ist bitgenau, daher
  angehängt.
- **Ausgeschlossen** (`DLG_GPS_EXCLUDE`):
  - `14_163711`: wahrer Start **+68 s** später als der Name, die Umbenennung vom 15.09. war ungenau.
  - `14_173057`: −26 s bei nur 174 Punkten.
  - `18_165510` und `18_170350`: kein passender Offset, bestes RMSE 18,8 km/h.
  - `26_154000`: nur geschätzt datiert, bestes RMSE 26,8 km/h.

Nebenfund: `_can_log_duration_s` musste Müll am Ende von `candump-2026-09-16_090826` (Stromverlust)
ignorieren, sonst ergab sich eine Dauer von 10^16 s.

**Offen:** `candump-2026-09-14_163711` um +68 s nachdatieren (→ `_163819`)? Das habe ich nicht
gemacht. `18_165510`/`_170350` sind möglicherweise falsch datiert: Sie liefen ohne NTP, der Marker
steht auf "korrigiert", aber das GPS passt nicht.

## Tankstopp 27.09. zwischen `_163940` und `_170308`: 18,67 l, Tankgeber-Kennlinie bestätigt (2026-09-27 abends)

Nutzerangabe: 18,67 l zwischen den beiden Nachmittags-Logs getankt (16:59:38 → 17:03:08).

- **Tankgeber (`Fuel_Tank`):** Median der letzten 2 min von `_163940` = 20,0 roh → nach der Kennlinie
  vom 26.09. (Liter ≈ 3,0 + 1,10 · roh) **25,0 l**. Median der ersten 2 min von `_170308` = 36,2 roh,
  also gesättigt.
- **Zähler 0x420 seit der Volltankung 26.09. (14:19-14:22):** `FuelRate_CAN` integriert über die 9 Logs
  `26_142216` … `27_163940` ergibt **19,41 l** auf 328 geloggten km (5,92 l/100 km). Laut ODO fehlen 9 km
  ohne Logger (432→437, 476→478, 492→493, 705→706), bei gleichem Verbrauch ≈ 0,53 l. Verbraucht also
  ≈ **19,9 l** → vor dem Tanken 45 − 19,9 = **25,1 l**.
- Die zwei unabhängigen Wege liegen 0,1 l auseinander. Das bestätigt die Kennlinie (Steigung und
  3,0-l-Sockel bei 45 l voll) und die Zählerkalibrierung 4834 Schritte/l.
- Nach dem Tanken ≈ 25,0 + 18,67 = **43,7 l**, also ~1,3 l unter voll. Entweder wurde nicht bis zum
  Abschalten getankt, oder die Zapfpistole hat früher abgeschaltet. Offen, Nutzer fragen. Nur bei
  "bis zum Abschalten" taugt der Stopp als neuer Voll-Anker.

**Nachtrag, gleicher Abend: Nutzer hat bis zum Abschalten getankt (wie immer, kein Nachdrücken), der
Stopp ist also ein zweites Voll-bis-Voll-Intervall 26.09. → 27.09.**

- Den Bordcomputer-Mittelwert hat der Nutzer beim Tanken zurückgesetzt (`_170308` bei 113 s, 5,74 →
  11,49). Der Wert davor lautet **5,74 l/100 km** auf 170 387,84 → ~170 724,5 km = 336,7 km, also
  **19,33 l Anzeige**. Das schließt die 9 km ohne Logger ein.
- Getankt wurden 18,67 l. Die Anzeige liegt diesmal **3,5 % zu hoch**, im Intervall 16.→26.09. lag sie
  4,0 % zu tief (33,09 gegen 34,4 l). Aus dem Zähler direkt: 19,41 l geloggt (bei 4834/l) plus ~0,5 l
  ungeloggt, das ist ebenso ~7 % über den getankten Litern.
- Eine Spreizung von 7,5 % zwischen zwei Intervallen kann nicht vom Zähler kommen, der folgt der
  Anzeige auf 2,6 ml. Sie entspricht ~1,3 l Unterschied im Füllstand beim Abschalten. Das kurze
  Intervall mit 18,67 l reagiert darauf fast doppelt so stark.
- **Gepoolt** (52,42 l Anzeige gegen 53,07 l getankt) liegt die Anzeige 1,2 % zu tief, das entspricht
  **≈ 4963 Schritten/l** statt 4834. Unsicherheit ±2-3 %, solange nur zwei Intervalle vorliegen.
  **Entscheid Nutzer (27.09.): 4963/l vorerst nur hier notiert, NICHT integriert.** Datalake
  (`FUEL_COUNTS_PER_G = 4834/745` in `build_datalake.py`), DBC-Kommentare und Status-Doku rechnen
  weiter mit 4834/l. Neu bewerten, sobald weitere Voll-bis-Voll-Intervalle vorliegen.
  Mit 4963/l wären vor dem Tanken 45 − 19,4 = 25,6 l im Tank gewesen (Tankgeber: 25,0 l).
- Die Übereinstimmung Tankgeber/Zähler von oben (0,1 l) ist damit teils Zufall. Sie hängt an denselben
  45 l "voll", die hier streuen.

## Soft-Limiter im 4. Gang: langer Aufenthalt, kein reiner Zeitgeber (27.09.2026)

Log `candump-2026-09-27_170308`, alle Züge mit `APP` >= 99 %. Beginn = erstes `ActualEnginePercentTorque`
(0x167) <= 70 % bei > 6900/min. "Über 7000" = Zeit seit dem ersten Überschreiten von 7000/min.

| t [s] | Gang | Beginn | über 7000 | Anstieg | Max. | Öl/KW/IAT [°C] | v (VS, ~3 % hoch) |
|---|---|---|---|---|---|---|---|
| 1264,66 | 4 | 7237/min | 1,56 s | 146/min/s | 7269 | 113/90/26 | 178 km/h |
| 4268,60 | 4 | 7233/min | 1,54 s | 150/min/s | 7259 | 107/89/27 | 178 km/h |
| 2941,20 | 3 | 7189/min | 0,60 s | 358/min/s | 7227 | 96/87/26 | 138 km/h |
| 5533,00 | 2 | 7409/min | 0,52 s | 847/min/s | 7427 | 103/88/25 | 97 km/h |
| 2944-2951 | 4 | **kein Eingriff** | 0,68 s | ~190/min/s | 7129 | | 175 km/h |

**Langer Aufenthalt im 4. Gang (1264,6-1268,2 s, 3,6 s):**
- Moment 76 % → 61 % in 0,25 s, dann ~20-30 % mit Pendeln (min. 18,7 %).
- Drosselklappe 92 → 21-36 %, MAP 100 → 37-58 kPa.
- Kein Kraftstoff-Cut; Lambda soll bleibt 0,85, `TCS_Active` bleibt 0.
- Die Drehzahl fällt von 7269 auf 7110/min, die Geschwindigkeit von 179 auf 175 km/h. Die ECU gibt trotzdem kein Moment frei.
- Danach Gaswegnehmen und Schalten in den 5. Gang.

Das deckt sich mit dem Befund vom 26.09.: gehalten bis zum Gaswegnehmen, kein Drehzahlregler. Die Momentuntergrenze liegt hier aber bei ~20-30 % statt 6,6 % im 2. Gang. Sie ist also nicht fest. Offen ist, ob sie von der Last abhängt (179 km/h Luftwiderstand) oder vom Gang.

`KnockRetard_CAN` springt beim ersten Zug zeitgleich mit dem Beginn von 0,15 auf 0,00. Beim zweiten Zug und beim Kontrollzug gibt es solche Wechsel ohne Eingriff (-0,3/-0,85). Das ist also kein Auslöser.

**Folgerungen:**
- **Zeitgeber widerlegt:** im 4. Gang kommt der Eingriff erst nach 1,55 s über 7000. Der Kontrollzug blieb 0,68 s über 7000 ohne Eingriff, im 2./3. Gang griff die ECU schon nach 0,52/0,60 s ein.
- **Anstiegsrate erklärt es nicht:** die Beginndrehzahl ist nicht monoton im Anstieg (847 → 7409, 358 → 7189, 148 → 7235).
- **Beste Beschreibung jetzt:** gangabhängige Drehzahlschwellen.
  - Gang 2: ~7260-7410 (hier 7409, 26.09. Median 7262)
  - Gang 3: ~7150-7190 (am 26.09. und heute am niedrigsten)
  - Gang 4: ~7235, beide Züge auf 4/min gleich
- Der Kontrollzug (7129) liegt unter der 4.-Gang-Schwelle und passt dazu.
- Eine Tabelle pro Gang (Momentbegrenzung pro Gang) ist plausibel, aber nicht bewiesen. Die Streuung im 2. Gang (7184-7409) ist deutlich größer als im 4. Gang.

## Vertikal/Wanken/Nicken im HS-CAN gesucht: Negativbefund (2026-09-28)

Plan: [`docs/plans/can-vertikal-wank-nick-plan.md`](../plans/can-vertikal-wank-nick-plan.md).
Skript: `scripts/can_phone_imu_sweep.py` (Paare in `data/can_phone_pairs.json`).

**Paare:** 25 CAN-Logs mit mitlaufendem Handy (10,1 h), aus 120 Kandidaten; Zuordnung grob per
Geschwindigkeits-Kreuzkorrelation, fein per Querbeschleunigung, Abnahme ueber Gierrate
(gedrehte Handy-RotationRate-z gegen `YawRate_Raw`: echte Paare r ≥ 0,948, falsche ≤ 0,34).
Achsenumrechnung Handy → Fahrzeug aus Roh-Beschleunigung (g-Richtung + Regression gegen
`Longitudinal_Acc_Raw`), Kontrolle Gierrate Steigung 0,99.

**Handy-Daten, gelernt:**
- `Acceleration` (gravitationsbereinigt) ist fuer Fahrdynamik unbrauchbar: die Sensorfusion schlaegt
  anhaltende Querbeschl. dem Schwerevektor zu (< 0,5 Hz nur 27 % der CAN-Querbeschl.). Immer
  `AccelerationWithGravity` nehmen.
- `RotationRate` nur ~5 Hz (dt 0,20 s), °/s, Einzelspitzen bis 160 °/s (maskiert > 60 °/s).
  Wankrate enthaelt echtes Signal (r = 0,41 gegen d(a_lat)/dt), ist aber verrauscht.
- Wank-/Nickwinkel sind aus Beschleunigungen prinzipiell nicht zu trennen: RCM und Handy kippen
  beide mit der Karosserie.

**Suche:** freie Bits aller IDs (Bytes/Nibbles/Byte-Paare BE/LE, signed) UND alle DBC-Signale
gegen `a_z` (0,5-5 Hz), Wank-/Nickrate (0,2-2 Hz), Wank-/Nickwinkel (0,05-2 Hz), Anker vorher gegen
bekannte Signale bereinigt. **Kein Kandidat:** bestes |r| mit Konsistenz ueber ≥ 3 Paare < 0,2
(a_z 0,10, phi 0,28 = nur `Lateral_Acc_Raw` selbst, theta 0,11 = `RoadIncline_maybe`, also
Fahrbahnsteigung, p 0,10, q 0,04).
**Positivkontrolle** mit denselben Paaren und Filtern: Handy-Gierrate findet `YawRate_Raw` mit
r = 0,95 (9/9 Paare), Handy-Querbeschl. findet `Lateral_Acc_Raw` mit r = 0,63. Ein echtes
Vertikal-/Wank-/Nicksignal waere also aufgefallen.

**`0x075`/`0x076` einzeln geprueft:** `0x076` Byte 4-7 konstant (117/48/0/0), `0x075` Byte 7 = 0,
Rest Zaehler/Temperatur/bekannte Signale. Das RCM sendet keine Z-Achse und keine Wankrate.

**LWR-Referenzfahrt:** 5 Nachtstarts mit Abblendlicht direkt nach Zuendung (11.09. 202803,
12.09. 211833, 16.09. 083214, 19.09. 233436, 26.09. 184447) gegen 18 Tagesstarts, Fenster je
0-22 s ab Log-Beginn: nur `0x09A` unterscheidet sich (Byte 2 = 0x02, Byte 7 = 0x10 als
Abblendlicht-Status, danach konstant). Keine Hoch-/Runter-Rampe auf HS-CAN. Die Referenzfahrt
laeuft offenbar lokal im Scheinwerfer-/LWR-Steuergeraet.

**Fazit:** Vertikalbeschleunigung, Wank- und Nickbewegung werden auf HS-CAN nicht gesendet
(weder frei noch unter bestehendem DBC-Namen). Offen bleiben nur: UDS-Live-Daten des
LWR-Steuergeraets (Hoehenstandssensor) oder ein MS-CAN-Abgriff.

**Nebenbefund Uhr (No-RTC), bisher undokumentiert:** die Handy-Zuordnung liefert die wahre
Startzeit folgender CAN-Logs (Dateiname + Versatz):
`2026-09-17_084511` +12914 s, `2026-09-17_131635` +14105 s, `2026-09-17_133436` +14107 s,
`2026-09-18_093544` +18394 s, `2026-09-18_162411` +1598 s, `2026-09-18_165510` +1597 s,
`2026-09-14_163711` +68 s, `2026-09-14_173057` −26 s. Im Datalake noch nicht korrigiert.

## No-RTC-Versätze aus der Handy-Zuordnung im Datalake korrigiert (2026-09-28)

Anschluss an den Nebenbefund im vorigen Abschnitt: acht CAN-Logs standen mit falscher Startzeit im
Datalake.

**Bisheriger Umgang mit No-RTC-Fällen:** Datei auf die wahre Startzeit umbenennen, lokal und auf dem
Pi (`fix_can_log_clocks()` bzw. von Hand), `log_start_epoch()` lässt dann den Namen gegen die Frames
gewinnen. Für diese acht Logs habe ich das nicht gemacht: Umbenennen müsste auch auf dem Pi
passieren, sonst holt `sync_can_logs_from_pi()` das alte Log wieder. Außerdem ist der Versatz hier
auf 0,1 s bekannt, ein Dateiname nur auf 1 s.

**Neu: `data/can_clock_offsets.json`** (lokal, wie `can_gps_pairs.json` nicht im Repo), Format
`{can_name: Sekunden}`, wahre Startzeit = Zeit im Dateinamen + Wert. `build_datalake.log_start_epoch()`
nimmt bei einem Eintrag Dateiname + Versatz, egal was die Frames sagen. Die Datei hängt bei diesen Logs
im Fingerabdruck, eine Änderung löst also Re-Ingest aus. Test: `test_clock_offset_override`.

| CAN-Log | Versatz | wahrer Start | dlg (IMU-Paar) |
|---|---|---|---|
| `candump-2026-09-14_163711` | +68,2 s | 14.09. 16:38:19 | 163745 |
| `candump-2026-09-14_173057` | −26,3 s | 14.09. 17:30:31 | 173044 |
| `candump-2026-09-17_084511` | +12914,4 s | 17.09. 12:20:25 | 121947 |
| `candump-2026-09-17_131635` | +14105,3 s | 17.09. 17:11:40 | 171117 |
| `candump-2026-09-17_133436` | +14106,5 s | 17.09. 17:29:42 | 173053 |
| `candump-2026-09-18_093544` | +18393,8 s | 18.09. 14:42:18 | 144153 |
| `candump-2026-09-18_162411` | +1597,6 s | 18.09. 16:50:49 | 164955 |
| `candump-2026-09-18_165510` | +1596,9 s | 18.09. 17:21:47 | 172154 |

Werte = `lag_s` aus `data/can_phone_pairs.json` (Paare mit Gierraten-Abnahme, r_yaw ≥ 0,988), auf
0,1 s gerundet. Alle übrigen 17 abgenommenen Paare liegen bei |lag| ≤ 1,04 s und bekommen keinen
Eintrag.

**Plausibilität Boot-Ketten:** Die Paare innerhalb eines Boots passen zusammen. `17_131635` und
`_133436` liegen 1,2 s auseinander, `18_162411` und `_165510` 0,7 s. Bei `14_163711`/`_173057` ist
der Abstand korrigiert 4:53 min, in der Frame-Uhr 4:51 min. Nach der alten Umbenennung vom 15.09.
waren es 6:28 min.

**`DLG_GPS_EXCLUDE`:** `14_163711`, `14_173057` und `18_165510` standen nur wegen der Fehldatierung
drin und sind jetzt raus. Übrig bleiben `18_170350` und `26_154000`. Vor dem Neubau hing an keinem
der acht Logs GPS: drei waren ausgeschlossen, fünf hatten zur falschen Zeit keine dlg-Überlappung.
Falsches GPS stand also nie im Datalake.

**Neubau** (inkrementell): genau die acht Logs neu eingelesen, 28,1 Mio Messwerte, ~2,5 min. Jedes
Log hat automatisch die dlg angehängt bekommen, die auch der IMU-Sweep zugeordnet hatte.

**Stichprobe:** CAN-`VehicleSpeed` (×0,971) gegen Handy-`VehicleSpeed` der überlappenden dlg, beide
über `timestamp_local` (dlg = UTC). Restversatz per 0,1-s-Suche ±30 s:

| CAN-Log | vorher | nachher: RMSE bei 0 / bester Rest |
|---|---|---|
| `14_163711` | RMSE 32 km/h | 2,4 km/h / −0,3 s |
| `14_173057` | Rest +25,6 s | 2,1 km/h / −0,7 s |
| `17_084511` | keine Überlappung | 3,2 km/h / −1,0 s |
| `17_131635` | keine Überlappung | 3,1 km/h / −1,1 s |
| `17_133436` | keine Überlappung | 1,9 km/h / −0,3 s |
| `18_093544` | keine Überlappung | 3,0 km/h / −0,9 s |
| `18_162411` | keine Überlappung | 2,6 km/h / −0,5 s |
| `18_165510` | RMSE 76 km/h (gegen falsche dlg 164955) | 2,6 km/h / −0,8 s |

Kontrollen mit NTP (`17_081218`, `18_090404`): Rest +0,3 s bzw. −0,4 s. Der Rest von bis zu −1 s ist
die Latenz des OBD-Speed im Handy. Die IMU-Zuordnung ist genauer. Das angehängte GPS gegen CAN-Speed
in derselben log_id liegt bei RMSE 1,5-4,4 km/h, im Rahmen der übrigen Logs (2-8 km/h).

**Betroffene Auswertungen:**
- `can_corner_event_analysis.py` / `corner_speed_model.py`: nicht betroffen. Sie lesen nur
  `t_elapsed_s` von `LateralAcc_CAN`/`VehicleSpeed`, die Startzeit spielt keine Rolle.
- CAN-GPX-Paarung (`can_gps_pairs.json`): nicht betroffen. Für 14./17./18.09. gibt es keine GPX,
  alle acht Einträge sind leer.
- CAN-dlg-GPS (`_find_overlapping_dlg`): siehe oben. Vorher nichts Falsches angehängt, jetzt acht
  Logs zusätzlich mit GPS.
- Die übrigen CAN-Skripte mit Zeitbezug (`can_lateral_validation.py`,
  `can_gps_yawrate_and_steering_offset.py`, `precise_vmax_validation_2026_09_12.py`, …) nutzen nur
  die 11./12.09.-Logs.
- Alles, was CAN-Logs nach `start_time_local` sortiert oder per Uhrzeit mit Handy-Logs verbindet,
  sieht jetzt die richtige Zeit. Vorher lagen z. B. `17_084511` und `18_093544` Stunden vor ihrer
  Fahrt.

**Offen:** `candump-2026-09-18_170350` und `_171150` sind vermutlich ebenfalls falsch datiert.
`_171150` beginnt in der Frame-Uhr (17:11:50) vor dem Ende von `_170350` (17:12:06), das ist ein neuer
Boot mit zurückgesetzter Uhr. `_170350` schließt 20 s an `_165510` an, das in Wahrheit erst 17:21
begann. Im Datalake stehen beide jetzt vor `_165510`. Es gibt kein Handy-Paar (alle r_yaw ≤ 0,33)
und keine GPX, der Versatz ist damit nicht bestimmbar.

## RTC DS3231 eingerichtet (2026-09-28)

ARCELI-DS3231-Aufsteckmodul auf dem Pi (Pin 1-3-5-7-9). Einrichtung siehe
`scripts/pi-config/SETUP.md`, "RTC DS3231".

- `i2c_arm` + `dtoverlay=i2c-rtc,ds3231` in `config.txt`, fake-hwclock abgeschaltet.
- **Erster Boot:** Chip auf 0x68 (`UU`), `rtc0` da, RTC stand noch nie gestellt auf 2000-01-01;
  der Kernel hat die Systemzeit darauf gestellt, `timesyncd` hat sie danach auf den Image-Stempel
  13.09. vorgezogen. Nach NTP-Sync `hwclock -w`.
- **Annahme verworfen:** gedacht war, dass `RTC_HCTOSYS` nicht greift, weil `rtc-ds1307` ein
  Modul ist. Falsch: der Kernel stellt die Uhr beim Registrieren von `rtc0` selbst. Die vorsorglich
  angelegte udev-Regel (`hwclock --hctosys`) war überflüssig und schlug zudem fehl (Exit 1).
  Sie ist wieder entfernt.
- **Zweiter Boot (warm, 13:40:06):** dmesg bei 1,29 s: "setting system clock to 2026-09-28T11:40:07 UTC",
  also richtig und vor jedem Netz. NTP kam erst bei 13:40:46 dazu. RTC und System nach dem Sync
  gleich (hwclock liest ~0,2 s später, weil es auf die Sekundengrenze wartet).
- **OSF-Flag:** Statusregister 0x0F = 0x88. OSF ist gesetzt, weil der Treiber es beim DS3231 nur
  meldet ("SET TIME!") und nicht löscht. Von Hand auf 0x08 gesetzt, damit ein erneutes "SET TIME!"
  künftig wirklich eine leere Zelle anzeigt.
- `session_logger.restore_clock`: neuer Zustand `rtc`, wenn die RTC glaubwürdig ist (≥ Anker und
  ≥ 28.09.2026). Weicht die Systemzeit mehr als 2 s ab, wird sie auf die RTC gestellt. Eine
  unglaubwürdige RTC (leere Zelle) fällt auf die alte Anker-Logik zurück, mit Hinweis im Marker.
  Tests 5-8 neu, alle grün. Auf dem Pi gegen die echte RTC geprüft (NTP-Abfrage gestubbt):
  `rtc`/"Uhr stimmt mit RTC überein", bei falscher Systemzeit ein `date -s` auf die RTC-Zeit.
  Deployt (md5 430382a2), Vorstand in `session_logger.py.bak-2026-09-28-vor-rtc`.

**Offen:** Haltetest der Zelle. Pi komplett stromlos (Powerbank ab), dann ohne Netz booten und prüfen:
dmesg ohne "SET TIME!", "setting system clock" = wahre Zeit. Ein erster Fahrtmarker `clockstate-*`
mit `rtc` kommt bei der nächsten Fahrt ohne WLAN.

### Uhrsprung RTC -> NTP protokollieren (2026-09-28, Vorschlag des Nutzers)
Mit RTC springt die Uhr beim spaeten NTP-Sync nur noch um Sekunden, auch rueckwaerts. Die
Luecken-Erkennung der Pipeline (> 5 s, nur vorwaerts) sieht das nicht mehr. Deshalb:
- `session_logger.check_clock_jump` (bei jedem Frame): Wand- minus Monotonuhr ist konstant,
  bis die Uhr gestellt wird. Aendert sich der Wert um >= 0,1 s, ist das genau der Sprung.
  timesyncd springt erst ab 0,4 s, darunter slewt er mit max. 0,5 ms/s. Ergebnis ist eine
  `clockjump-<neue Zeit>.txt` mit `jump_us`, `wall_before` (letzte alte Wanduhr), `wall_after`,
  laufendem `log` und `clock_state`.
- Pipeline: holt `clockjump-*.txt` mit. `fix_clock_jump` nimmt, falls fuer das Log ein Protokoll
  existiert, dessen Sprung und sucht im Fenster +-2 s um `wall_before` den Frame-Abstand, der
  am besten zum Sprung passt (Toleranz 50 ms). Der Teil davor wird um genau `jump_us`
  verschoben. Ohne Protokoll greift die alte Luecken-Logik. Umbenannt wird nur noch, wenn
  sich der Name dadurch wirklich aendert.
- Tests: `test_clock_jump_recorded` (Slew loest nichts aus, Sprung auf die us) und
  `test_fix_clock_jump_uses_recorded_small_backward_jump` (-1,236518 s mit einer 1,2-s-Buspause
  als Stoerer). Alle Tests gruen, auf dem Pi deployt (md5 78a47573).

**Auf dem Pi gegen die echte Uhr geprueft (13:52):**
- RTC-Rueckschreiben: die RTC wurde absichtlich (versehentlich um 2 h statt 30 s) verstellt.
  Der Kernel (`RTC_SYSTOHC`) hat sie nach 490 s von selbst auf die NTP-Zeit gesetzt. Die RTC
  wird also bei jedem NTP-Kontakt mitgefuehrt.
- Uhrsprung: `SessionLogger.on_frame` im 1-ms-Takt, dazwischen `clock_settime(-1,5 s)`. Beide
  Spruenge wurden protokolliert: -1,500036 s (der eigene Eingriff, 36 us zwischen Lesen und
  Stellen) und +1,502491 s. Den zweiten hat timesyncd selbst ausgeloest, er stellt nach einer
  fremden Uhraenderung sofort neu. Genau diesen Fall (NTP stellt die Uhr) soll das Protokoll
  erfassen. Danach wieder NTP-synchron.

### Dash-Fusszeile zeigt RTC (2026-09-28)
Das Flag zeigte bisher nur NTP. Nach einem Offline-Boot stand dort rot "NTP UNSYNC", obwohl die
RTC die Uhr richtig stellt. Jetzt `dash_gui.clock_source()`: `NTP  SYNC` gruen, sonst `RTC  OK`
gruen, wenn `/sys/class/rtc/rtc0/since_epoch` >= 28.09.2026, sonst `UHR  ?` rot. Nur
Dateizugriffe, kein Fork. Test `test_clock_source_ntp_then_rtc_then_unknown`. Auf dem Pi alle
Dash-Tests ok, mit der echten RTC ohne NTP-Datei -> `RTC  OK`. Deployt (md5 b58c056d), Dash per
respawn neu gestartet (lief gerade die Vcan-Simulation, keine Fahrt).

### Uhr-Marker zeigte Dienststart-Zustand statt Stand bei Fahrtbeginn (2026-09-28)
Der Tageslauf meldete die 4 Vormittags-Logs (`candump-2026-09-28_100752`, `_102235`, `_103753`,
`_105353`) als "korrigiert" (Uhr ohne NTP auf den Anker vom 27.09. 16:42 vorgestellt). Nutzer:
die Zeiten stimmen. Pi-Journal (`data/pi_volatile/20260928_113820/journal_boot0.txt`) bestaetigt
das: timesyncd-Erstsync 10:04:36, erstes Log 10:07:52. Die Namen stimmen also, die automatische
Korrektur hat mangels dlg-Treffer ohnehin nichts umbenannt.
- Ursache: `restore_clock()` laeuft nur einmal beim Dienststart (hier noch ohne NTP), und
  `write_clock_marker()` schrieb diesen Zustand bei jeder spaeteren Fahrt unveraendert weiter.
- Fix: `start_logging()` prueft vor dem Marker erneut `ntp_synchronized()` und schreibt
  dann "ntp". Test `test_marker_picks_up_late_ntp`, alle session_logger-Tests gruen.
  Noch NICHT auf dem Pi deployt.
- Die 4 lokalen Marker in `data/can/` wurden von Hand auf `ntp` gesetzt, mit Verweis auf das
  Journal. Die Pipeline holt nur fehlende Marker, die Korrektur bleibt also bestehen.
- Nachtrag: der Nutzer bestaetigt die RTC als gueltige Uhrquelle. `_clockstate_warning()` in der
  Pipeline behandelt den Marker-Zustand `rtc` jetzt wie `ntp` (keine Warnung mehr, betrifft
  z.B. `_151742`/`_153504`). Test in `test_clockstate_warning_none_when_ntp_confirmed`
  ergaenzt, alle Pipeline-Tests gruen.

## Git auf dem Pi statt scp-Deploy (2026-09-28)

Anlass: Der Pi-Stand war nur über md5-Tabellen in `status/pi-runtime-state.md` nachvollziehbar,
am 26.09. lief dort Code aus ungepushten Commits. Vorher PR #33, #34 und #35 nach `main` gemergt
(#35 hatte Doku-Konflikte mit #34 in diesem Logbuch und `status/can-bus.md`, beide Abschnitte
behalten).

- **Abgleich vorher:** alle 11 Code-/DBC-Dateien auf dem Pi md5-identisch mit `main` `158f154`.
  Auch `session_logger.py` (241c3288) enthält schon den Fix "spätes NTP" aus dem Abschnitt oben,
  der dort noch als "nicht deployt" steht.
- **Umbau:** `git init -b deployed` in `/home/pi/canlogs/repo` mit
  `receive.denyCurrentBranch=updateInstead`, vom Laptop `git push car main:deployed`. Die Dateien
  in `canlogs/` durch Symlinks ins Repo ersetzt (Originale in `backup-2026-09-28-vor-git/`).
  Pfade in autostart, `respawn.sh` und `can-logger.service` bleiben so unverändert. Python löst den
  Symlink für `sys.path[0]` auf, `from tpms_poller import` findet also die Repo-Kopie.
  `dash_gui.py` nimmt Bild/Schrift über `abspath(__file__)` (nicht `realpath`), also aus `canlogs/`;
  deshalb sind `mx5_top_view.png` und `fonts/` ebenfalls verlinkt.
- **Hook:** `scripts/pi-config/git-pre-push` (lokal als `.git/hooks/pre-push` verlinkt) lehnt
  einen Push nach `car` ab, wenn der Commit in keinem origin-Branch liegt. Getestet mit einem
  lokalen Leer-Commit (abgelehnt) und `main` (durch).
- **Prüfung:** Backend/Dash per PID neu gestartet, `respawn.sh` hat beide nach 2 s über die
  Symlinks neu gestartet. `test_can_backend.py`/`test_dash_gui.py` auf dem Pi ok. Screenshot:
  "WARTE AUF CAN-BUS" (kein `can0` am Heimnetz). `session_logger` importiert, DBC-Pfad löst auf.
  Eine echte CAN-Session über die Symlinks steht noch aus (nächste Fahrt).

## 2026-09-29: GPX-Track für die CAN-Logs vom 29.09. nachgetragen

`20260929-162619.gpx` (16:26–18:09 lokal, 6159 Punkte) aus dem Drive von Hand nach `data/can/` geholt
und in `data/can_gps_pairs.json` beiden Logs zugeordnet. `build_datalake` schneidet das GPS auf das
jeweilige CAN-Fenster zu: Breite/Länge/Höhe/GPS-Geschwindigkeit, 353 bzw. 208 Punkte.

Zeitabgleich CAN-VehicleSpeed ↔ GPX (`_offset_candidates`):
- `162615` (NTP): bester Offset 0 s, RMSE 2,40 km/h, n=192. Passt.
- `164522` (RTC): Minimum bei +5 s, RMSE 4,90 km/h, n=209, aber die Kurve ist flach (0 s: 5,43 km/h).
  Mit nur ~3,5 min Stadtverkehr ist der Offset nicht auflösbar, also bleibt es bei 0 s wie vom
  RTC-Zustand angezeigt. Nicht umbenannt.

Beide Logs sind kurz (6 bzw. 3,5 min, beim ersten liefert 0x202 erst ab 16:29), der Track lief deutlich länger.

## 2026-09-29: Skill-Test mit bekanntem Signal, zwei Schwächen der Sweep-Werkzeuge

Beim Test des überarbeiteten RE-Skills `can_bitsearch.py 0x082 --ref-did STEER_SPD_EPS` auf
`candump-2026-09-14_173057` laufen lassen, also gegen ein Feld mit bekannter Lösung
(`SteeringRate_Abs_maybe`, `44|12@1+`). Ergebnis: Gewinner war `48|7` LE (R²=0,886, Skala 1,74),
das echte 12-Bit-Feld tauchte gar nicht auf, auch nicht mit `--min-len 12`.

1. **Felder mit nie gesetztem MSB werden übersprungen.** `search_field()` erzeugt nur Kandidaten,
   deren letztes Bit sich im Log ändert. Bit 55 ist in diesem Log nie gesetzt (Maximum 1304 von
   4095), damit fehlt `44|12` in der Kandidatenliste. Die Parsimonie-Regel wählt danach eine
   Teilspanne, weil die OBD-Referenz (0-149) die unteren Bits nicht auflöst.
2. **Resampling-Richtung.** `can_byte_search._resample` (auch in `can_bitsearch.py`)
   interpoliert die OBD-Referenz (Median-Abstand 0,48 s, 353 Werte) linear auf ein 10-Hz-Raster,
   statt den Kandidaten auf die Referenz-Zeitstempel. Am selben Feld `48|7`:
   - Kandidat auf die Referenz-Zeitpunkte: R² 0,990, Steigung 1,94
   - wie das Tool: R² 0,886, Steigung 1,74 (−10 %)

   `44|12` und `44|11` liefern in richtiger Richtung ebenfalls R² 0,989.

Folge: Rangfolgen aus den Sweeps sind meist brauchbar. Skalen und R² aus Sweeps gegen OBD-DIDs
sind aber zu niedrig bzw. verzerrt und müssen vor der Übernahme ad hoc nachgerechnet werden.
Werkzeuge nicht geändert. In der Skill-Doku
(`.claude/skills/mx5-can-reverse-engineering/`) als bekannte Grenze vermerkt. Nebenbefund:
Die EPS-DID 0x3301 steckt nur in 4 Logs (`12_211833`, `14_081105`, `14_163711`, `14_173057`).

## 2026-09-29: Resampling in den Sweep-Werkzeugen korrigiert, OBD-Skalen nachgerechnet

**Werkzeuge.** `can_byte_search._resample` behält jetzt nur Rasterpunkte, an denen im
Abstand von höchstens einer halben Rasterweite (±0,05 s) eine echte Stützstelle liegt, alle
anderen werden NaN. Dünne OBD-Referenzen zählen damit nur an ihren eigenen Zeitpunkten, und
Log-Lücken werden nicht mehr linear überbrückt. Betroffen sind alle Aufrufer:
`can_byte_search`, `can_bitsearch`, `can_field_segmentation --correlate`,
`can_opendbc_crosscheck`, `can_retest_maybe_signals`. `_detrend` braucht dafür nur noch
w/20 statt w/2 Punkte im Fenster. Folge: Referenzen mit ≤ 0,1 Hz (PID 0x42) bekommen in
`can_byte_search` keinen trendbereinigten Wert mehr, dafür bleibt `can_anchor_sweep`.
`can_find_native_counterpart.py` vergleicht jetzt direkt an den Referenz-Zeitstempeln statt
auf einem 5-s-Raster. `can_anchor_sweep.py` blieb unverändert: Sample-and-hold, nur
Rangkorrelation, keine Skalen. Nebenbei: Der Selbsttest von `can_byte_search --demo`
prüfte noch „0x211 komplett leer“ und war seit dem ABS-Fund rot, jetzt angepasst.
Kontrolle am bekannten Feld 0x082 gegen `STEER_SPD_EPS`: `can_bitsearch` liefert jetzt
R² 0,98 und Steigung 1,87 statt 0,886/1,74.

**Rohwert-Formeln der Y-Splitter-DIDs** exakt bestimmt (R² = 1,000, DID-Antworten im CAN-Log
gegen dieselben Werte in `2026-09-12 211851.dlg`, Versatz −0,5 s):
`BFP_PRE_MZ` kPa = raw, `CPP_PER_MZ` % = raw·100/65535, `FLI` % = raw·100/256.

**Nachrechnung** mit `scripts/can_obd_scale_recheck.py` über alle 50 Logs ≥ 20 MB:
Kandidat an den Referenz-Zeitstempeln abgelesen, Lag-Suche ±1 s, Fit
`Referenz = a·Bit-Rohwert + b`. Zum Vergleich die alte Methode (beides linear auf ein 5-Hz-Raster):

| Signal | Referenz | Logs | bisher | neu (gepoolt) | R² neu | Skala |
|---|---|---|---|---|---|---|
| `Clutch_Pedal_Position_raw` | CPP_PER_MZ | 4 | 0,4665·raw + 0,56 % | **0,5002·raw + 0,00 %** | 0,9999 | **+7,2 %** |
| `ActualEnginePercentTorque` | PID 0x62 | 25 | 3,0242·raw − 177,85 % | 3,1028·raw − 183,0 % | 0,977 | +2,6 % |
| `BrakePressure` | BFP_PRE_MZ | 4 | 0,0012413·raw + 32,80 bar | 0,0012709·raw + 33,55 bar | 0,9998 | +2,4 % |
| `BattSensor_Voltage_maybe` | PID 0x42 | 22 | 1/512 V (Fit 0,00196·raw + 0,19) | 0,0020026·raw − 0,10 V | 0,997 | +2,2 % gegen den Fit, +2,5 % gegen die DBC |
| `SteeringRate_Abs_maybe` | STEER_SPD_EPS | 4 | EPS = 0,241–0,247·Kanal − 1 | 0,2406·Kanal − 0,47 | 0,972 | −1,4 % |
| `BCM_SupplyVoltage` | PID 0x42 | 22 | 0,016·raw + 0,68 V | 0,016067·raw + 0,645 V | 0,997 | +0,4 % |
| `DCDC_Voltage` | PID 0x42 | 22 | 0,0199·raw + 0,08 (DBC 0,02) | 0,019969·raw + 0,031 V | 0,998 | +0,3 % |
| `Fuel_Tank` | FLI | 27 | FLI % = 2,486·DBC-Wert − 0,02 | 2,4919·DBC-Wert − 0,015 | 0,999 | +0,2 % |

Deutung:
- **Kupplung**: Der CAN-Rohwert ist exakt 2 × Pedalweg in % (0–199 → 0–99,5 %), bei Lag 0 und
  R² = 1,000. Das ist dieselbe Größe wie die DID. Die alte Kalibrierung (R² 0,92, RMSE 6,4 %-Punkte,
  „Sampling-Artefakt“) war genau der Interpolationsfehler plus die Uhrenpaarung CAN↔dlg.
  Den Bisspunkt (roh 114–123) setzt das von 55,6 % auf 57–61,5 %.
- **Bremsdruck**: Lag jetzt −0,02 s statt −0,3 s. Die −0,3 s kamen aus der Zeitpaarung mit der
  `.dlg`. Die Ruhelage bleibt bei ~0 bar (raw −26429 → −0,04 bar).
- **Motormoment**: Steigung je Log 2,88–3,25. Die neue gepoolte Formel ist 2,6 % steiler, die
  Streuung zwischen den Fahrten bleibt aber größer als die Korrektur.
- **Batteriesensor**: 0,002 V/LSB mit −0,10 V passt besser als 1/512. Beides ist rund, der Befund
  bleibt `_maybe`.
- **Lenkgeschwindigkeit**: 0,2406 EPS-Schritte je deg/s Kanal. Bei 4 deg/s je EPS-Schritt sind
  das 0,481 deg/s je Bit. Das deckt sich mit der Steigung 0,468–0,486 gegen die Winkelableitung
  (26.09.). Zwei unabhängige Anker liegen damit ~4 % unter der DBC-Skala 0,5.
- **Spannungen, Tank**: bestätigt, die langsamen Größen waren kaum betroffen.
- Die alte Methode lag je Log 0,5–80 % daneben (Median 1,7–13 %). Am schlimmsten traf es kurze
  Logs und dünne Referenzen (PID 0x42 alle 10 s: Median +11 %).

DBC und Datalake **noch nicht geändert**. Die Korrekturen für Kupplung, Bremsdruck, Moment und
Batteriesensor stehen zur Entscheidung aus. Einzelwerte je Log: `results/can_obd_scale_recheck.csv`.

### Nachkalibrierung in die DBC übernommen (2026-09-29)

Aus der Nachrechnung oben (`can_obd_scale_recheck.py`, gepoolte Fits):
- `BrakePressure` (0x078): (0.0012413, 32.7986) → **(0.0012709, 33.5487)**
- `ActualEnginePercentTorque` (0x167): (3.0242, −177.849) → **(3.1028, −183.019)**, Bereich [−183.019|608.195]
- `BattSensor_Voltage_maybe` (0x45A): (1/512, 0) → **(0.002, −0.1)**. Das ist die runde Skala, der Fit lag bei 0,00200264/−0,1006.
- `Clutch_Pedal_Position_raw`: DBC bleibt Rohwert (1,0), neuer Kommentar „% = raw/2“.

Nicht übernommen: `SteeringRate_Abs_maybe`. Die EPS-Referenz hat selbst keine bestätigte
deg/s-Einheit, also bleibt es bei 0,5. Zwei Anker deuten auf ~0,48.

Alle `CM_`-Nachträge tragen das Datum 2026-09-29. Die `*_decoded.csv` wurden wie beim
AmbientTemp-Fix nur für diese drei Signale umgerechnet (Rohwert aus alter Skala, neue Skala
angewendet). Gegenprobe an `candump-2026-09-29_164522` gegen eine frische
`can_log_parser.py`-Ausgabe: byteidentisch. `test_can_backend.py` und `test_can_log_parser.py`
laufen durch. Im Datalake ändert sich nur `BrakePressure_CAN`, CAN-Moment und Batteriesensor
stehen nicht in `CAN_SIGNAL_MAP`. Betroffene Auswertung: `braking_model.py`. Das Dash zeigt
Bremsdruck und Last aus der DBC, der Pi braucht also die neue DBC per Deploy.

Datalake inkrementell neu aufgebaut: 56 Logs neu eingelesen (über den Fingerabdruck der
umgeschriebenen `*_decoded.csv`), `SCHEMA_VERSIONS` unverändert. `BrakePressure_CAN`: Median
bzw. Ruhelage −0,04 bar, Maximum 75,1 bar, n = 3,26 Mio.

## 2026-09-29 (Abend): Bremsmodell, Pi-Deploy, can_bitsearch-Hinweise, OBD-Suchen wiederholt

**Pi-Deploy.** PR #39 (`a8d8269`) per `git push car HEAD:deployed`, Backend und Dash per PID
neu gestartet. Mein erster Blick aufs Dash-Log („38 km/h, Auto fährt“) war falsch: Auf dem Pi
lief seit ~18:50 eine Simulation (`canplayer -I /tmp/mx5_sim_replay.log -l i` auf `vcan0`,
Zyklus ~7,5 min). Vor einem Neustart deshalb auf `canplayer` und `can0` prüfen, nicht nur auf
die angezeigte Geschwindigkeit. Details in `docs/status/pi-runtime-state.md`.

**Bremsmodell** (`braking_model.py`) neu gerechnet. Es nutzt `BFP_PRE_MZ` aus der `.dlg`,
`BrakePressure_CAN` nur als Spitzendruck der Y-Splitter-Fahrt (14 Ereignisse): +2,2 bis +2,5 %.
CAN-Spitze / OBD-Spitze liegt jetzt bei Median 1,032, Minimum 1,005 (vorher 1,010/0,982). Dass
der 50-Hz-CAN-Wert die Spitze nie unterschreitet, die das ~2-Hz-OBD-Polling erwischt, passt
physikalisch. Vorher lag CAN teils darunter.

**`can_bitsearch.py`: drei Hinweise statt einem.**
- `[Auflösungshinweis]` wählt jetzt den ähnlich guten Kandidaten im selben Layout mit den meisten
  variierenden Bits, lückenlos, statt den mit dem besten R².
- Neu `[Layout-Hinweis]`: gleich guter Fit in der anderen Byte-Reihenfolge, nur bei Feldern über
  mehrere Bytes.
- Neu `[MSB-Hinweis]`: konstante Bits über dem Feld, die Länge ist dann nur eine untere Schranke.

Geprüft an zwei bekannten Fällen, beide als Selbsttest eingebaut:
- 0x082 gegen `STEER_SPD_EPS` → 44|11 + Bit 55 konstant = echtes `44|12`
- 0x215 gegen `WheelSpeed_1` → Layout-Hinweis BE 7|16, Skala 0,01 = echte Definition

Der Gewinner selbst ist bei beiden weiterhin eine Teilspanne bzw. das falsche Layout. Das Ranking
rundet R² auf 2 Stellen, das war schon auf `main` so. Unterwegs verworfen: „längster Kandidat“
(belohnt Überbreite über konstante Bytes) und „meiste variierende Bits über alle Layouts“ (hängt
bei 0x082 das Richtungsbit-Byte als niederwertiges BE-Byte an).

**OBD-Suchen mit korrigiertem Resampling wiederholt.**
- `can_find_native_counterpart.py` mit denselben 5 Referenzen wie am 15.09. (Logs `15_084853`,
  `15_171047`). Transfer-R² alt → neu:
  - Öltemperatur −0,37 → −0,33
  - Zündwinkel +0,20 → +0,19
  - Luftmasse +0,57 → +0,58
  - Soll-Lambda (FuelCut-Flag) +0,88 → +0,96

  Also weiterhin **kein natives Gegenstück**. KnockRetard (erst ab 26.09. gepollt, Logs
  `26_120235`/`26_142216`): bestes |r| 0,46, keins.
- `can_byte_search.py` über alle 50 Logs neu, konsolidiert in
  `results/can_byte_search_consolidated_2026-09-29.csv`. Ohne die inzwischen in der DBC belegten
  Bytes (0x082, 0x20A Byte 0/1/4, 0x200 Byte 4–5, 0x4DB) ergibt sich **kein neues starkes
  OBD-Gegenstück**. Übrig bleiben mäßige Treffer:
  - `0x4FA` Byte 2–3 gegen Moment (9 Logs, r_med 0,65), Drosselklappe (6), ETC_ACT (4) und
    Luftmasse (3). `can_field_inspect` zeigt als stärkste Rangkorrelation aber
    Strecke/Zeit/Öltemperatur (0,73), also eher ein Warmlauf-/Adaptionswert mit Lastanteil.
  - `0x20A` Byte 2–3 gegen Soll-Lambda (7 Logs, 0,69), das widerspricht dem Katalogeintrag
    „keine Korrelation“.
  - `0x200` Byte 6–7 gegen Moment (6 Logs, 0,64).

Zwei Fehler in den Werkzeugen dabei gefunden und behoben:
- **Selbst-Treffer der OBD-Antworten.** Seit dem Vergleich an den Referenz-Zeitstempeln matcht
  `0x7E8` seine eigene Referenz (native_counterpart: Öltemperatur Transfer-R² 1,000; byte_search:
  0x7E8 gegen KnockRetard). Beide Skripte schließen 0x700–0x7FF jetzt aus.
- **`dbc_unclaimed_bytes` war nicht bitgenau.** Motorola-Signale über eine Bytegrenze belegten nur
  das Startbyte. Der 0x20A-Treffer „Byte 1–2 gegen Soll-Lambda“ (alt 8 Logs) war dadurch das
  bekannte `PCM_20A_Ramp_raw_maybe` (1|8). Jetzt bitgenau über `can_offline_lab.bit_order`.

Nebenbei: In `can_find_native_counterpart.py` war die KnockRetard-Formel für Einzelwerte statt
Arrays geschrieben, wurde also nie benutzt. Außerdem stürzte `transfer_check` ohne gemeinsame
Kandidaten ab. Beides korrigiert.

**Richtigstellung zu 0x20A Byte 2–3 (2026-09-29, später):** Oben stand, der Byte-Sweep-Treffer
gegen Soll-Lambda „widerspricht“ dem Katalogeintrag „keine Korrelation“. Das stimmt nicht. Der
Katalogeintrag stammt aus `can_anchor_sweep.py` mit Trefferschwelle |r| ≥ 0,8, dort lag das Feld
bei Median r 0,59 (Byte 2 signed) bzw. 0,58 (Byte 2–3 BE signed), also ohne Treffer.
`can_byte_search.py` zählt ab 0,6 und kommt auf ~0,69. Beide sehen denselben mäßigen
Zusammenhang, nur mit unterschiedlicher Schwelle. Neu ist höchstens: signed korreliert deutlich
besser als unsigned (0,59 gegen 0,31), das deutet auf einen vorzeichenbehafteten Wert hin.
Katalog entsprechend korrigiert.

### Lehren aus dem Tag in den RE-Skill übernommen (2026-09-29)

In `.claude/skills/mx5-can-reverse-engineering/SKILL.md` neu:
- Zahlen berichten statt Urteile, mit einer Tabelle der Trefferschwellen je Werkzeug.
- Zwei Sweep-Läufe nur bei gleicher DBC-Abdeckung vergleichen.
- Zu gute Treffer (R² ≥ 0,999) zuerst als Selbst-Treffer oder Duplikat prüfen.
- Testfälle mit bekannter Lösung für Werkzeug-Änderungen (0x082, 0x215, Bremslicht,
  Kupplungsskala).
- Bei jeder Kalibrierung Bit-Rohwert und DBC-Wert ausdrücklich unterscheiden.
- Kalibrieren gegen die OBD-Antwort im CAN-Log statt gegen die `.dlg`.
- Signed/unsigned-Vergleich als Hinweis.
- Praxis für Sweeps über den ganzen Bestand (Laufzeit, Ergebnisse vorher sichern).

Neues Skript `scripts/can_sweep_consolidate.py`, der Vergleich von heute Abend als Werkzeug:
fasst die Byte-Sweep-CSVs über alle Logs zusammen, vergleicht optional mit einem älteren Lauf
und markiert Felder, die in der aktuellen DBC schon belegt sind. Gegenprobe gegen den Lauf vom
26.09.: alle 10 „weggefallenen“ OBD-Treffer liegen auf inzwischen belegten Bytes.

## 2026-09-30: Byte-Sweep sauber neu, A/B-Vergleich der Zeitbasis, zwei Init-Artefakte behoben

Anlass: Der Sweep vom 29.09. lief mit einem Werkzeugstand, der bei seinem Ende schon überholt
war. Außerdem ließ sich die Wirkung der Zeitbasis-Korrektur gegen den Lauf vom 26.09. nicht
isolieren (andere DBC, andere Logs, anderes `_detrend`).

**Vorgehen.** Kurztest an zwei Logs, dann A/B über dieselben 50 Logs mit derselben DBC.
Der Wrapper tauschte nur `_resample`/`_detrend` gegen den Stand vor dem 29.09.,
0x7xx-Ausschluss und bitgenaue Belegung waren in beiden Varianten gleich. 100 Läufe,
4 parallel, ~3 h.

**Ergebnis A/B (Zeitbasis).** Gegen OBD-Anker findet die Suche dieselben Kandidaten:
12 Paare in beiden Varianten, 1 neu (`0x440` gegen AFR_MZ, 1 Log), 4 weg (Einzel-Log-Treffer
gegen die Öltemperatur, die nur alle 10 s kommt). Der Median von r ändert sich um +0,003,
die Zahl der Logs mit Treffer steigt leicht (`0x4FA` Moment 6→9, `0x20A` Lambda 5→7). Die
Korrektur zählt damit vor allem für Skalen und R² von Kalibrierungen (Nachkalibrierung
29.09.), kaum dafür, ob ein Feld gefunden wird.

**Zwei Init-Artefakte gefunden und behoben.**
1. `0x596`, `0x243` und `0x488` sind bis auf **einen** Frame nach dem Start (t ≈ 1,5 s)
   konstant. Zusammen mit dem Init-Sentinel der Radgeschwindigkeit bzw. von AmbientTemp
   ergab dieser eine Punkt r ≈ 0,99. Bei `0x596` hatten alle Byte-Paare dasselbe r, das ist
   das Erkennungszeichen. Aufgedeckt hat es erst die neue Trendbereinigung (kleineres
   `min_periods` nimmt die Randpunkte mit). → Kandidaten mit weniger als max(10, 0,5 %)
   abweichenden Frames werden übersprungen.
2. **DSC_Status** korrelierte mit sechs Botschaften, mehrfach mit identischem r = 0,875
   (`0x425`, `0x325`, `0x240`). Seine einzige Varianz ist der Lampentest (~2,5 s) und der
   Abstell-Frame, jede Botschaft mit eigener Startphase passt dazu. AmbientTemp (Init 0)
   genauso. Der alte Treffer „0x596 gegen DSC_Status, 29 Logs“ war dasselbe. →
   `_clean_anchors` schneidet die ersten 5 s ab dem ersten Frame jedes Ankers ab und
   verwirft Anker, die danach fast konstant sind. Der Bezug ist der Anker, nicht der
   Logbeginn: `29_162615` startet vor der Zündung, dort griff ein Schnitt ab Logbeginn nicht.
   Nebeneffekt: Echte Zusammenhänge werden stärker (14_173057: OBD-Treffer 5 → 11, u.a. neu
   `0x3D0` Byte 6–7 gegen Bremsdruck r −0,68, nur in 1 Log).

**Bereinigte Liste** (`results/can_byte_search_consolidated_2026-09-30.csv`: 58 statt 105
Paare, freie Felder mit ≥ 3 Logs, Byte-Sweep-Schwelle |r| ≥ 0,6):

| Feld | Anker (Logs, r_med) |
|---|---|
| `0x20A` Byte 2–3 | FuelCut (15, 0,71), Soll-Lambda (7, 0,69), Stillstand (6, 0,67) |
| `0x4FA` Byte 2–3 | Moment (11, 0,65), Drosselklappe (6, 0,66), ETC (4, 0,70), Luftmasse (3, 0,74) |
| `0x200` Byte 6–7 | Moment (6, 0,64), MAP (4, 0,71), Soll-Lambda (3, 0,66) |
| `0x21F` Byte 4–5 | MAP (6, 0,70) |

Alle mäßig, kein Fund für die DBC. In `can-open-fields.md` Teil B eingetragen bzw.
aktualisiert. Die Liste vom 29.09. (`..._consolidated_2026-09-29.csv`) ist überholt.

## 2026-09-30: GPX-Track für die CAN-Logs vom 30.09. nachgetragen

`20260930-153606.gpx` (15:36–18:11 lokal, 8885 Punkte) aus dem Drive von Hand nach `data/can/` geholt
und in `data/can_gps_pairs.json` allen drei Logs zugeordnet. Nach `build_datalake` hat jeder Log
Breite/Länge/Höhe/GPS-Geschwindigkeit: 461 bzw. 1321 bzw. 159 Punkte.
`can_corner_event_analysis` und `corner_peak_tracker` danach erneut ausgeführt. Die Bestwerte bleiben unverändert.

Zeitabgleich CAN-VehicleSpeed ↔ GPX (`_offset_candidates`):
- `153606`: bester Offset 0 s, RMSE 1,22 km/h, n=461.
- `155641`: bester Offset 0 s, RMSE 2,19 km/h, n=1321.
- `163027`: Minimum bei +1 s, RMSE 4,29 km/h, n=160 (bei 0 s: 5,21 km/h). Der Log ist nur 2,6 min lang,
  der Offset ist damit nicht auflösbar. Es bleibt bei 0 s, nicht umbenannt (wie `29_164522`).

## 2026-10-01: GPX-Track für die CAN-Logs vom 01.10. nachgetragen, GPX-Zeitparser repariert

`20261001-135802.gpx` (13:58:02–14:35:39 lokal, 1211 Punkte) aus dem Drive von Hand nach `data/can/` geholt
und in `data/can_gps_pairs.json` beiden Logs zugeordnet (`135820`: 535, `142300`: 396 GPS-Punkte im Datalake).
`can_corner_event_analysis` und `corner_peak_tracker` danach erneut ausgeführt. Die Bestwerte bleiben unverändert.

**Parser-Bug:** In dieser GPX haben 10 Zeitstempel Sekundenbruchteile (`12:09:12.439Z`). An ihnen ist
`strptime("%Y-%m-%dT%H:%M:%SZ")` in `run_daily_pipeline._gpx_speed_1hz` abgestürzt, und ebenso
der gleichlautende Parser in `build_datalake.py`. Der nächste Pipeline-Lauf wäre damit an jeder
GPX-Zuordnung gescheitert. Beide Stellen nutzen jetzt `datetime.fromisoformat`.

Zeitabgleich CAN-VehicleSpeed ↔ GPX (`_offset_candidates`):
- `135820` (NTP): bester Offset 0 s, RMSE 2,39 km/h, n=536.
- `142300` (nur RTC, kein NTP): Minimum bei 0 s, RMSE 5,44 km/h, n=397 (±1 s: 5,52/8,01). Liegt knapp über
  `CLOCK_FIX_MAX_RMSE_KMH`=5. Plausibler Grund: Fahrt bis 171 km/h und VehicleSpeed liest 2,9 % zu hoch.
  Die RTC-Zeit stimmt, kein Umbenennen nötig.

**Nachtrag, gleicher Tag: GPX-Download automatisiert.** `run_daily_pipeline.py` lädt jetzt neue `.gpx` aus dem
Drive nach `data/can/` (`rclone_sync_new_logs` mit `ext`/`dest` parametrisiert, gleicher Mechanismus wie
für `.dlg`). Kommt eine GPX erst nach ihrem CAN-Log an (so war es heute), trägt `pair_late_gpx()` sie bei
Einträgen in `can_gps_pairs.json` nach, die noch leer sind. Bekannte Duplikate (`KNOWN_CAN_LOG_DUPLICATES`,
z. B. `09-11_201950`) bleiben außen vor. Danach wird der Datalake neu gebaut; das geht auch in einem Lauf ohne neue Logs.
Den Uhrzeit-Abgleich mit dem GPS (`fix_can_log_clocks`) wiederholt die Pipeline für solche alten Logs nicht.
Test: `test_pair_late_gpx_fills_only_empty_entries`.

## Datenlücken im candump seit 02.10.2026 (Befund 10.10.2026)

Bei der Durchsicht des Tageslaufs vom 10.10. fielen zwei Schalt-„Rekorde“ auf (5→6 in 0,28 s, 5→4 in 0,30 s,
vorher je ~0,98 s). Beide liegen auf Lücken, in denen **alle** CAN-IDs fehlen (`133226` t=2791,9–2793,1 s,
`092939` t=2537,2–2539,2 s). Die Lücken stehen schon im Roh-candump, sie entstehen also nicht beim Dekodieren.

Lücken > 0,5 s in `EngineRPM` je Log:

| Zeitraum | Lücken je Log | verlorene Zeit je Log |
|---|---|---|
| 12.09.–01.10. | 0–6 (meist 0–1) | 0–6 s |
| 02.10. | 3–27 | 3–28 s |
| 04.10. (lange Fahrten) | 72–88 | 81–102 s |
| 10.10. | 15–85 | 15–97 s |

Bei `candump-2026-10-10_133226` sind es 84 Lücken mit 0,6–3,9 s Länge, im Median eine alle ~35 s. Die Framerate
zwischen den Lücken ist normal (2807/s, 27.09. 2909/s). Seit dem Deploy vom 30.09. (`car/deployed` = 3022d15)
hat sich auf dem Pi keine Software geändert. Den Pi am 10.10. abends geprüft: `throttled=0x0`, kein CAN-Fehler
im dmesg. Das Auto war aber nicht dran (`can0` fehlt), und vom Fahrtzeitraum gibt es kein Journal (overlayroot).
Vor fast jeder Lücke steht eine eigene 0x7E0-Anfrage. Bei ~150 Anfragen/s beweist das allein aber nichts.

**Hypothese (ungeprüft):** Das Schreiben auf den USB-Stick (`/dev/sda1`) hängt kurzzeitig. candump blockiert,
der Socket-Puffer (`rmem_default` 212992 B, bei ~2900 Frames/s etwa 0,5 s) läuft über, und Frames gehen verloren.
Das würde auch erklären, warum keine Lücke unter ~0,5 s auftaucht. Alternativen sind ein USB-CAN-Adapter oder
Kabel bzw. Stromversorgung (Kälte?). Nächste Schritte: in einer Fahrt `ip -s -d link show can0` (rx dropped/
overrun) und candump-Drop-Zähler (`-d`) mitloggen, Schreiblatenz des Sticks prüfen, Socket-Puffer vergrößern.

**Folgen für die Auswertung:** Die Schaltzeit-Bestwerte 5→6 und 5→4 vom 04./10.10. sind Artefakte.
`shift_time_analysis` und andere ereignisbasierte Auswertungen (Bremsungen, Volllastsegmente) sollten
Ereignisse verwerfen, die eine Datenlücke überspannen.

### Nachtrag 10.10. abends: 5-s-Takt, Ursache eingegrenzt, Gegenmaßnahme

- **Die Lücken folgen einem ~5,05-s-Takt.** Die Abstände zwischen Lückenanfängen sind Vielfache von ~5 s
  (5,0/5,1/10,1/15,1/20,2/30,3 …). Die Phasenkohärenz beim besten Takt beträgt 0,49 (`133226`, 106 Lücken
  > 0,1 s) bzw. 0,41 (`125513`, 110), zufällig wären ~0,1. Das passt zum 5-s-Rhythmus von ext4-Journal-Commit
  bzw. Kernel-Writeback (`dirty_writeback_centisecs`=500) auf dem Stick.
- **Kein Schwall nach der Lücke:** Die Framerate 10–200 ms vor und nach jeder Lücke ist normal (~2850/s). Die
  Frames gehen also verloren und werden nicht verspätet nachgeliefert.
- **Der Stick ist langsam:** `dd` mit `oflag=dsync` braucht 12,4–13,0 s für 500 × 4 kB (~25 ms je
  Sync-Schreibvorgang), sequenziell sind es 200 MB in 40,8 s (~5 MB/s). Gerät „USB Disk 2.0“ (346d:5678), ext4
  mit noatime.
- **Der Socket-Puffer ist winzig:** candump lief mit dem Default `rmem_default` = 212992 B. Bei ~0,8 kB
  skb-truesize je CAN-Frame sind das ~270 Frames ≈ 0,1 s. Genau dort liegt die Untergrenze der Lücken
  (dt > 0,02 s: 106, dt > 0,1 s: 106, dt > 0,5 s: 84).
- **Offen:** Warum es erst ab 02.10. so stark ist (27.09.–01.10. schon leicht erhöht, 1–6 je Fahrt). Ein
  Software-Deploy war es nicht. Vermutlich wird der Stick langsamer (Verschleiß/Füllstand), oder mehrere Fahrten
  enden seit 04.10. mit hartem Stromverlust (`.log` bleibt ungezippt, `gzip_finished_logs` läuft dann beim
  nächsten Dienststart).
- **Gegenmaßnahme in `session_logger.py`:** candump startet mit `-r 16777216` (16 MiB, ~7 s Puffer, als root per
  SO_RCVBUFFORCE, auf dem Pi mit vcan geprüft). Neu ist `ifstats-<stamp>.txt` je Fahrt mit `ip -s -s -d link
  show can0` bei Start, jede Minute und bei Stopp. Bleiben die Lücken trotz großem Puffer und sind die
  rx-dropped/overrun-Zähler dort > 0, liegt das Problem am Adapter und nicht am Stick.
- **`shift_time_analysis.py`:** Kupplungsereignisse mit einer Datenlücke > 0,15 s (`GAP_BRIDGE_S`) direkt
  davor, darin oder danach laufen jetzt als `data_gap` und zählen nicht für Bestzeiten (Test
  `scripts/test_shift_time_analysis.py`). Nachberechnet: Es gibt 51 `data_gap`-Ereignisse. Die Bestzeiten 2→3
  (0,64 s), 5→6 (0,28 s) und 5→4 (0,30 s) entfallen. Jetzt gelten 2→3 0,96 s (09-11), 5→6 0,98 s (09-12) und
  5→4 0,98 s (09-27). Der neue Bestwert 4→5 mit 0,94 s (`133226`) bleibt, weil er keine Lücke enthält.

### Nachtrag 10.10.: Packen beim Dienststart blockierte das Logging („WARTE AUF ZÜNDUNG“)

**Nutzerbeobachtung:** Das Dash bleibt lange auf dem orangen „BUS AKTIV / WARTE AUF ZÜNDUNG“, obwohl der Motor
längst läuft. Das Orange bedeutet: `session_logger` läuft, candump aber nicht (`dash_gui.py` `refresh()`).
**Ursache:** `main()` rief `gzip_finished_logs()` vor der Bus-Schleife auf. Endet eine Fahrt mit hartem
Stromverlust, bleibt ihr `.log` ungepackt liegen. Das war 04./10.10. mehrfach so, die Fahrt `133226` liegt mit
585 MB noch roh auf dem Stick. Beim nächsten Start wird erst gepackt, dann geloggt. Gemessen auf dem Pi:
`gzip -c` der 585 MB dauert 43 s (kalter Cache, nach /dev/null). Dazu kommen ~100 MB Schreiben auf den Stick
(~5 MB/s), fsync und `gzip -t`, zusammen grob 1–1,5 min ohne Log und mit orangem Dash. Beleg aus den
Zeitstempeln: `candump-2026-10-10_121411.log.gz` war um 13:32:10 fertig, das Logging der nächsten Fahrt begann
um 13:32:26.
**Fix:** `gzip_in_background()` nimmt die Dateiliste vor dem nächsten candump-Start und packt in einem
Daemon-Thread. Das gilt beim Dienststart und am Fahrtende (Tankstopp: Zündung gleich wieder an). Ein Lock
verhindert, dass zwei Threads dieselbe Datei packen. gzip läuft mit `nice -n 19` (`ionice -c3` wirkt mit
mq-deadline nicht). Das laufende Log kann nicht in die Liste geraten, Test `test_gzip_in_background_spares_new_log`.

## Pi-Infrastruktur: Lücken zu Hause reproduziert, Packen per Timer, Aufräumen (10.10.2026 abends)

**Auftrag (Nutzer):** Die Pi-Infrastruktur im Detail durchgehen und ordnen, die Logging-Performance
sicherstellen, das Packen an einen geordneten Zeitpunkt legen und die langen Fahrten der letzten Woche
berücksichtigen (04./10.10. bis 1,6 h, ungepackt bis ~600 MB je Log).

### Bestandsaufnahme per SSH
- Pi 4B Rev 1.5 mit 1,8 GB RAM, Kernel 6.12.109, `throttled=0x0`, 52 °C im Leerlauf, keine failed units,
  `/media/root-ro` ro. Die Repo-Kopien der Overlay-Dateien (`can-logger.service`, udev-Regel, labwc-`autostart`,
  `wlan-watchdog.*`) sind byteidentisch mit dem Unterbau.
- Stick `/dev/sda1`: „USB Disk 2.0“ (346d:5678), USB 2.0 (480M) am internen Hub, ext4 mit `noatime` und
  `data=ordered`, 2,7 GB belegt, 11 GB frei. Die ext4-Lifetime-Writes liegen bei nur 11 GB, Verschleiß ist als
  Ursache also eher unwahrscheinlich (das FTL-Innenleben bleibt unbekannt). An den USB-3-Ports steckt nichts.
- Writeback-Defaults: `dirty_ratio` 20, `dirty_background_ratio` 10, Expire 30 s, Writeback alle 5 s.
  `rmem_max` = `rmem_default` = 212992. `candump -r` umgeht das als root per `SO_RCVBUFFORCE`.
- Timer: `wlan-watchdog`, `logrotate`, `systemd-tmpfiles-clean`, `fstrim` (montags 01:15; der Stick kann über
  usb-storage kein TRIM, die Root ist ro, harmlos).
- `canlogs/` hatte 186 Einträge, darunter 11 `backup-*`-Ordner und 9 Altdateien.
- **Glob-Bug:** `gzip_finished_logs()` packte `*.log` und erwischte damit auch `boot_timing.log` von
  `dash_gui.py`. Daraus wurde eine root-eigene `boot_timing.log.gz`, die bei jedem Dienststart überschrieben
  wurde. Die Bootzeiten vor dem 10.10. 13:18 sind dadurch verloren.
- `candump-2026-10-10_133226.log` (585 MB) lag noch ungepackt auf dem Stick.

### Beweis: die Frames gehen im candump-Socket verloren, nicht im Adapter
`can_backend.py` liest dasselbe `can0` über einen eigenen Socket und schreibt alle 10 s die Framerate der letzten
Sekunde nach `applogs/can_backend.log`. Fahrt `133226`: 452 Zustandszeilen im Log-Fenster, Median 1375 fps
(gefilterte IDs). Hätte das Backend dieselben 106 Lücken (101,9 s) gehabt, wären ~20 Zeilen mit mehr als 30 %
Einbruch zu erwarten gewesen. Beobachtet wurden 0, keine Zeile lag unter 1000 fps. Bei `121411` ebenfalls 0.
Die Frames kamen also im Kernel an und gingen verloren, weil candump nicht las.

### Reproduktion zu Hause auf vcan0
`cangen vcan0 -g 0.28 -L 8 -D i -I 123` erzeugt ~2900 Frames/s mit Zähler in der Nutzlast. Zwei candumps
schrieben 10 min parallel auf den Stick, die `write()`-Latenz kam aus
`strace --seccomp-bpf -T -e trace=write`.

| candump | Frames verloren | Lücken > 0,1 s | längste Lücke | `write()` > 0,5 s | längster `write()` |
|---|---|---|---|---|---|
| A: Default-Puffer (Stand bis 10.10.) | 76 589 (4,5 %) | 26 (26,9 s) | 2,2 s | 10 | 2,0 s |
| B: `-r 16777216` (PR #44) | 0 | 0 | – | 8 | 2,3 s |

Der Stick hängt also auch zu Hause, ohne Auto, Kälte oder Adapter. Der Default-Puffer reicht nur ~0,1 s.
**Pufferkapazität:** candump mit 16 MiB per `SIGSTOP` angehalten: bis 12 s verlustfrei, bei 20/30/45 s fehlten
7,3/17,0/30,9 s. Das ergibt ~13 s Puffer (der Kernel verdoppelt den Wert, ~0,9 kB je Frame), gut 3× Reserve zum
längsten beobachteten Hänger (3,9 s in `133226`). Der Fix aus PR #44 ist damit auch ohne Fahrt bestätigt. Die
`ifstats-*.txt` der nächsten Fahrt bleiben die Gegenprobe.

### Packen nur außerhalb der Aufzeichnung (`canlogs-pack.timer`)
- **Verworfen:** der Hintergrund-Thread aus `2a23d14` (PR #45, erste Fassung). Beim Dienststart, also zu
  Fahrtbeginn, hätte er ~100 MB parallel auf den Stick geschrieben, der schon ohne Fremdlast bis 2–4 s hängt.
  Packen direkt am Fahrtende ist auch keine gute Wahl: Viele Fahrten enden mit hartem Stromverlust ohne
  `stop_logging()`, und kurz nach dem Fahrtende fällt oft der Strom. Das wäre die unsicherste Phase.
- **Neu:** `session_logger.py --pack` (`pack_logs()`) läuft als `canlogs-pack.service` (oneshot, `Nice=19`,
  `RequiresMountsFor=/home/pi/canlogs`). Der Timer startet ihn 10 min nach dem Boot und danach alle 15 min.
  Er packt nur `candump-*.log` und nur, wenn kein candump läuft (`pgrep -x candump`), also zu Hause oder geparkt
  mit eingeschaltetem Pi. Die Dateiliste entsteht vor der Prüfung, ein später gestartetes candump kann also nie
  darin landen. Beginnt während des Packens eine Fahrt, ruft `start_logging()` nach dem candump-Start
  `systemctl stop --no-block canlogs-pack.service` auf. Die Rohdatei bleibt dabei heil (tmp → `gzip -t` →
  `os.replace` → Rohdatei löschen, wie bisher), der `.gz.tmp`-Rest wird beim nächsten Lauf überschrieben.
  `SuccessExitStatus=SIGTERM`, weil ein Oneshot sonst als `failed` dastünde.
- **E2E auf dem Pi** (vcan0, neues Skript per Laufzeit-Drop-in in `/run`, inzwischen entfernt): Der Packdienst
  packte `133226`, nach 12 s lagen 32 MB tmp vor. Bei Zündung AN (KeyState 0x050 = `02…`) wurde er in derselben
  Sekunde beendet, die Rohdatei blieb unverändert (585 269 248 B). Im E2E-Log fehlten 0 von 94 971 Frames.
  candump lief mit `-r`, `clockstate`/`ifstats` kamen, bei Zündung AUS stoppte candump, und der Logger packte
  nichts.
- **Erster echter Lauf:** `133226` 585 MB → 116 MB in 55 s (48 s CPU), `gzip -t` ok. Lange Fahrten: 1,6 h ≈ 750 MB
  roh ≈ 70 s Packen. Ein abgebrochener Lauf wird beim nächsten Mal komplett neu gemacht.

### Weitere Änderungen
- **KeyState-Kernelfilter im Logger:** `session_logger.py` las bisher alle ~2900 Frames/s in Python, nur um 0x050
  (~10 Hz) zu sehen. Mit dem Filter sinkt die Last von 18,8 % auf 0,4 % eines Kerns (gleiche Schleife mit
  python-can auf dem Pi gemessen). Uhr-Checks und Minuten-Schreiber laufen weiter, dafür reichen 10 Hz.
  `cantools` wird erst in `main()` importiert, ein `--pack`-Lauf lädt also keine DBC.
- **Pipeline (`run_daily_pipeline.py`):** holt jetzt auch `ifstats-*.txt` (erst nach 5 min Ruhe, wie die Logs).
  `scp` hat keine feste Grenze von 180 s mehr, sondern ServerAlive 15 s × 4. Ein ungepacktes 600-MB-Log hätte
  über WLAN die 180 s gerissen.
- **Aufräumen `canlogs/`:** Nach `archiv/` verschoben, nichts gelöscht: alle `backup-*`-Ordner, `*.bak*`,
  `dash_gui.out`, `status_gui.out`/`_replay.out`/`.log.gz`, `RUN_PROBE.gestartet-*`, `actions-*.log.gz`,
  `probe-*.csv` und `boot_timing.log.gz` (ihr Inhalt steht vorher wieder in `boot_timing.log`). `actions-*` und
  `probe-20260915-084853.csv` lagen nur auf dem Pi und sind jetzt auch in `data/can/`. **Pfade `backup-…/` in
  älteren Einträgen dieses Logbuchs liegen seitdem unter `canlogs/archiv/backup-…/`.** Oben in `canlogs/`
  stehen jetzt nur noch Fahrtdaten, Symlinks, `repo/`, `venv/`, `applogs/`, `archiv/`, `boot_timing.log`
  und `last_known_time`.
- Testreste auf dem Pi entfernt (`rt-test/`, `vcan0`). Deploy: `deployed` = `2db08af`.

### Offen
- **Nächste Fahrt:** Lücken je Log sollten bei 0 liegen, `ifstats` rx dropped/overrun ebenfalls bei 0. Die
  `.gz`-Zeitstempel zeigen, wann gepackt wurde (das Journal ist volatile).
- **Hardware (Nutzerentscheid, derzeit nicht nötig):** Ein USB-3-Stick oder eine kleine SSD am blauen Port würde
  die Hänger selbst beseitigen. Mit ~13 s Puffer reicht der jetzige Stick aber.
- Warum es ab 02.10. stärker wurde, bleibt offen. Das Kernel-Update vom 30.09. fällt zwar in die Zeit, die
  Fahrten vom 30.09./01.10. danach hatten aber nur 1–6 Lücken.

### Aus `status/pi-runtime-state.md` ausgelagert (Altstände bis 28.09., wörtlich)

Das Status-Doc ist jetzt eine reine Momentaufnahme. Die folgenden Nachträge standen bis 10.10. dort:

> **Deploy 2026-09-29 ~21:57:** `deployed` = `a8d8269` (Branch `can-resample-obd-skalen`, PR #39,
> noch nicht in `main`). Neu auf dem Pi ist vor allem die DBC mit nachkalibriertem
> `BrakePressure`/`ActualEnginePercentTorque`/`BattSensor_Voltage_maybe`. Backend und Dash per PID
> neu gestartet, `respawn.sh` hat sie nach 2 s wieder hochgefahren, Backend ~2800 fps. Zu dem
> Zeitpunkt lief auf dem Pi eine Simulation: `canplayer -I /tmp/mx5_sim_replay.log -l i` auf
> `vcan0` seit ~18:50, kein `can0`, kein Auto. Die Simulation wurde nicht angefasst.
> Danach den Folge-Commit derselben Branch nachgeschoben (nur Analyse-Skripte und Doku, keine
> Pi-Dateien, kein Neustart nötig). Stand 2026-10-01: `deployed` = `3022d15`, inhaltlich identisch
> mit `main` (`d67aa43`, Merge von PR #39, der Merge-Commit ändert keine Datei).
>
> **Git auf dem Pi (2026-09-28, ~19:00):** `/home/pi/canlogs/repo`, Branch `deployed` = `main`
> `158f154` (nach Merge von PR #33-#35). Vorher alle Pi-Dateien per md5 gegen `main` geprüft:
> identisch, kein Drift. Die Dateien in `canlogs/` sind jetzt Symlinks ins Repo, Originale in
> `backup-2026-09-28-vor-git/`. Backend/Dash danach neu gestartet, beide Pi-Tests ok, Dash zeigt
> "WARTE AUF CAN-BUS" (kein `can0` am Heimnetz). Vorgehen: `scripts/pi-config/SETUP.md`, "Deploy per Git".
>
> **Dash-Überarbeitung deployt (2026-09-27, ~10:55-11:10 Uhr):** `dash_gui.py` (md5 45299806),
> `can_backend.py` (446e6f1c), `test_dash_gui.py`, `test_can_backend.py`, neu `respawn.sh` (a17ca9a2),
> labwc-`autostart` (e66c54c6, per `overlayroot-chroot tee` in den Unterbau) = Repo `830bcaf`.
> Nach Reboot laufen Backend/Dash über `respawn.sh`, beide Tests ok, Selbstneustart geprüft
> (`kill` der Dash-PID → nach 2 s neu). Live-CAN beim Deploy NICHT geprüft (can0 fehlte; der Screenshot
> mit "CAN 1249 Hz" um 11:04 war vermutlich die Vcan-Simulation). Vorstände (= Git
> `a66ec59`/`8a3663a` + alter autostart) in `backup-2026-09-27-dash/`; Rollback: zurückkopieren,
> autostart wieder per `overlayroot-chroot tee`. Inhalt: Logbuch "Dash-Überarbeitung… (27.09.2026)".
> **~20:00: Zustandslogs auf SSD** (Logbuch "Dash '–' bei laufendem OBD Fusion…"): `can_backend.py`
> (md5 30fdb8e9), `dash_gui.py` (566903b0), Tests, `respawn.sh` (8c6fbdef), autostart-Kommentar
> (f51ed5d4) deployt, Tests auf dem Pi ok, Reboot, beide loggen nach `canlogs/applogs/`.
> Vorstände in `backup-2026-09-27-healthlog/`.
> Pi im WLAN war an dem Tag 192.168.0.248 (DHCP, `car` löste darauf auf, Verbindung wackelig);
> per LAN-Kabel 192.168.0.247.

**Nachtrag 2026-09-26, ~17:30-18:15 Uhr:** Pi lief ab 16:12:42 (`uptime -s`) am Heimnetz **ohne
CAN-Adapter** (`lsusb` ohne CANable, `can-logger.service` "dependency failed"); jemand hatte um
17:30 die Vcan-Simulation im Dash gestartet (`/tmp/mx5_sim_active`). Die sechs Fahrt-Logs des
Tages lagen dort unter falschem Datum (No-RTC, Anker 19.09.) und wurden **auf dem Pi umbenannt**
(`candump-2026-09-26_120029` … `_154000`, samt `clockstate-*`), siehe Logbuch "Fahrtag 26.09.".
`last_known_time` steht noch auf "2026-09-20 02:31:42" (falscher Anker aus der letzten Session) -
beim nächsten Start ohne NTP wird die Uhr darauf gestellt, der Marker warnt aber korrekt.
**18:55 Uhr, Pi wieder online (Boot 18:53:41, NTP ok):** in der Offline-Zeit liefen zwei weitere
Fahrten (ohne NTP, als `candump-2026-09-20_023215/_031203` benannt) - auf dem Pi umbenannt in
`candump-2026-09-26_180459/_184447` (geschätzt, siehe Logbuch). `last_known_time` von der falschen
"2026-09-20 03:18:16" auf "2026-09-26 18:53:00" gesetzt, damit der nächste Start ohne NTP
wenigstens beim heutigen Abend beginnt. **`tpms_poller.py` deployt** (md5 = Repo, altes Skript in
`backup-2026-09-26b/`), 6-s-Lauftest auf vcan0 ohne Fehler. Greift ab der nächsten Session.

**Nachtrag 2026-09-27, ~00:05 Uhr (Bootzeit-Optimierung):** journald `Storage=volatile`, Boot-Timer/-Dienste abgeschaltet, ModemManager maskiert, `camera_auto_detect=0` (per `raspi-config nonint do_camera 1`), `dash_gui.py` (md5 4a7c1a56, Vorversion `backup-boot-2026-09-26/dash_gui.py.94b3dc87`) schreibt beim ersten Frame eine Zeile nach `/home/pi/canlogs/boot_timing.log`. Details/Messwerte: `logs/can-bus-status.md` ("Bootzeit-Optimierung 27.09."), Config-Kopien in `scripts/pi-config/SETUP.md`. Panel/pcmanfm im System-Autostart deaktiviert (`/etc/xdg/labwc/autostart`, Original `backup-boot-2026-09-26/labwc-autostart.orig`). Danach (27.09. ~00:45): Audio-Kette (pipewire/wireplumber/pulseaudio) global maskiert, polkit-Agent/pwrkey/pprompt aus dem Session-Autostart, `wlan-watchdog.timer` neu (siehe SETUP.md). Dash-Erstframe zuletzt bei 34,6 s nach Boot (ohne CANable). **Engpass ist die SD-Karte selbst (~5-7 MB/s auf belegten Bereichen)** - siehe Logbuch.

**Stand davor: 2026-09-26, 11:40 Uhr** (Deploy der Offline-Ausbeute; per SSH auf `pi@192.168.0.247` geprüft,
Hostname `car`, passwordless SSH+sudo — siehe `mx5_can_bus_logging`-Memory).

## Stick-Tausch auf SanDisk Ultra Flair (10.10.2026 spätabends)

Ein Foto der Einbausituation zeigte als Stick einen USB-2.0-Werbe-Schlüsselstick. Der Nutzer hatte einen
ungenutzten SanDisk Ultra Flair 128 GB (USB 3.2 Gen1, 0781:5591, zuvor Ubuntu-Installer) und gab ihn frei.

**Messung, beide Sticks gleichzeitig am Pi** (der SanDisk dabei noch im USB-2-Port):

| | 4-kB-Synchronschreiben | 200 MB am Stück | candump 10 min, Default-Puffer, vcan1 ~2900/s |
|---|---|---|---|
| Werbestick | 25 ms je Vorgang | 0,9 MB/s (228 s; nachmittags noch ~5 MB/s) | 6,6 % verloren, 29 Lücken bis 3,1 s, `write()` max 1,7 s |
| SanDisk (USB 2) | 4,6 ms | 21,6 MB/s | 0,01 % (95 Frames), keine Lücke > 0,1 s, `write()` max 0,02 s |

Im blauen USB-3-Port nach dem Tausch: 3,5 ms je Sync-Schreibvorgang, 60 MB/s schreiben, 144 MB/s lesen.
candump-Gegenprobe dort, 5 min, **Default-Puffer**: 0 von 854 623 Frames verloren, `write()` max. 0,01 s
(p99 0,2 ms).

**Umzug:** Gerät per `/dev/disk/by-id` und Modell geprüft, `wipefs`, eine Partition, `mkfs.ext4 -L canlogs
-i 65536 -E lazy_itable_init=0,lazy_journal_init=0` (45 s; ohne das schreibt ext4lazyinit tagelang im
Hintergrund). Dann `rsync -aHAX --numeric-ids` (2,7 GB, 3:18 min). Dateizahl gleich (5293), Git-Repo sauber auf
`14b5246`. Die fstab im Unterbau läuft jetzt über UUID `93602dc0-0a15-41d4-9b7c-3dbdfbb4a644`, die alte Zeile
steht als Kommentar darüber, Sicherung in `/etc/fstab.vor-sandisk-2026-10-10`. `/media/root-ro` blieb danach
wie bekannt auf `rw` hängen, der Neustart hat das behoben. Abschluss: `rsync --delete`, 0 Unterschiede,
aushängen, `poweroff`, Tausch durch den Nutzer. Nach dem Boot ist alles ok: USB 3 mit 5 Gbit/s, `ro`,
`throttled=0x0`, Backend/Dash laufen, Dash-Erstframe 34,9 s, Pack-Timer geplant, 106 GB frei.
Der Werbestick bleibt als Backup mit dem Stand von 10.10. 22:20.

**Nebenbefund:** Beim Umbau lief die Vcan-Simulation aus dem Dash (Start 20:51), und zwar mit zwei
canplayer-Prozessen gleichzeitig. Ob das ein doppeltes Antippen war, ist noch offen.

## USV-Recherche für den Pi im Auto (10.10.2026)

**Randbedingungen (vom Nutzer):** Der Pi sitzt direkt auf der Rückseite des 10,1"-Displays
(„10.1inch LCD Display-H“), darunter ist kein Platz. Im Mazda steckt ein 12V/5V-36-W-Adapter. Die 12-V-Buchse
ist bei Zündung aus **und während des Anlassens** stromlos. Leistung laut Nutzer: Pi 4B 6–8 W bei Volllast,
Display 1–2 W. Mit USB-Geräten im schlechtesten Fall ~11 W ≈ 2,2 A.

**Anforderungen:** das Anlassen (1–2 s) lückenlos überbrücken, bei Zündung aus sauber herunterfahren, danach
alles stromlos, beim nächsten Zündung-An selbst booten. Der Zündzustand kommt aus dem CAN-Bus (KeyState). Die
Abschaltregel soll deshalb lauten: Strom weg **und** KeyState OFF. So lösen Anlassen und i-stop nie einen
Shutdown aus.

**Bewertung:**
- **AQEX qUPS-P-SC (Superkondensator, 49,80 €): Favorit.** −40 bis +65 °C, kein Akku, laut Hersteller
  29/44/84 s Überbrückung bei voller/halber/keiner Last, 2,5 A (reicht, ~12 % Reserve im schlechtesten Fall).
  Signale Power Good/Limit Low/Shutdown auf GPIO 17/27/22 (DIP-Schalter, Pins 11/13/15, frei). Er startet den
  Pi erst, wenn genug Energie für Boot und Shutdown da ist, und fängt ab, wenn der Strom während des
  Shutdowns zurückkommt. Er ist ein aufsteckbarer HAT; geplant ist aber, ihn **neben** den Pi auf die freie
  untere Display-Rückseite zu kleben (selbstklebende Abstandshalter ≥ 10 mm) und zu verkabeln: 5 V auf
  Pins 2+4, GND auf 6+14, je doppelt; das Display-Kabel kommt an den qUPS. Die USB-C-Buchse des Pi bleibt
  dann leer.
- Waveshare UPS HAT (D) (2× 21700, Pogo-Pins von unten): passt mechanisch nicht. Außerdem bleibt nach dem
  Shutdown vermutlich der 5-V-Ausgang an (der Akku läuft im Stand leer), und Li-Ionen im Auto sind bei Hitze
  und beim Laden unter 0 °C problematisch.
- PiSugar 3 Plus: max. 3 A, RTC auf 0x68 kollidiert mit der DS3231. Geekworm X728: teuer, RTC auf 0x68.
  Billige USV-Module ohne Signal: verschieben den harten Stromausfall nur. 12-V-Superkondensator-Modul
  (25 F, 9–24 V): ~3 min Ladezeit, kein Schutz, wenn der Strom während des Shutdowns zurückkommt, und auf
  Marktplätzen 100–160 $.

**Offen (Nutzerentscheid):** Bestellung, Halterungspunkte an der Display-Rückseite, Typenschild des
36-W-Adapters (5 V/3 A an einem Port?). Software (Abschaltlogik, Auto-Boot, Anzeige im Dash) nach dem Einbau.

## Dash: jeder Tipp kam doppelt an, Simulation entpackte ganze Fahrten in den RAM (10.10.2026 spätabends)

**Befund:** Ein Klick auf „Vcan-Simulation starten“ startete zweimal zwei canplayer-Prozesse. Beide liefen
unter dem Dash als Elternprozess und starteten in derselben Sekunde. Das hat eine Diagnose-Kopie des Dash
mit Touch-Protokoll belegt: **Ein** Fingertipp erzeugt `MTDMotionEvent` (probesysfs liest `/dev/input/event4`
direkt) **und** `MouseMotionEvent` (Xwayland meldet denselben Tipp als Maus), beide mit Druck vor dem Loslassen.
Damit löste jeder Knopf zweimal `on_release` aus. Betroffen waren alle Knöpfe, auch der Testmodus
(„Überspringen“ sprang zwei Schritte). Ursache ist die Kivy-Konfiguration auf dem Pi (`~/.kivy/config.ini`,
`[input] mouse = mouse` plus `%(name)s = probesysfs`).
Zweites Problem: `SimController._prepare_replay_log()` entpackte das **ganze** letzte Log nach `/tmp`. Das
liegt im RAM-Overlay (923 MB). Bei der Fahrt `133226` waren das 585 MB (62 % des Overlays) und ~40 s Startzeit.
Nach einer 2-h-Fahrt (~900 MB) wäre das Overlay übergelaufen. Die beiden gleichzeitigen Starts schrieben
außerdem in dieselbe Datei.

**Fix (`c22b68b`, auf dem Pi):**
- `Config.set("input", "mouse", "mouse,disable_on_activity")` in `dash_gui.py`, vor dem Start der
  Eingabe-Provider. Mausereignisse werden verworfen, solange ein echter Touch aktiv ist, eine USB-Maus geht
  weiter. Bewusst im Code und nicht in `~/.kivy/config.ini` (Overlay-Unterbau, nicht im Git).
- `SimController.start/stop` laufen unter einer Sperre.
- Das Replay umfasst nur die ersten 1,8 Mio. Zeilen (~10 min, ~83 MB, `SIM_MAX_LINES`).
- Tests: `test_prepare_replay_log_keeps_only_the_start_of_long_logs` und
  `test_sim_start_twice_at_once_starts_one_canplayer`. Alle Dash-Tests laufen auf dem Pi.

**Verifiziert nach dem Reboot (Nutzer tippt einmal):** Start in wenigen Sekunden, genau 1 canplayer, Replay
83 MB, Overlay 10 % belegt, Backend ~1370 Frames/s.
**Zwischenfall dabei:** `pgrep -f "python3 /home/pi/canlogs/dash_gui.py"` im SSH-Kommando traf die eigene
Shell (bekannte Falle). Dash-Prozesse deshalb nur per explizit ermittelter PID beenden.
**Nachtrag: Simulation ließ sich nicht beenden (`083c1e1`).** Während der Simulation meldet das Backend
„logging“, und das Dash zeigt den Fahrbildschirm. Der Knopf „Simulation stoppen“ auf dem Status-Bildschirm
war dann nie zu sehen, die Simulation lief bis zum Reboot oder bis der echte `can0` kam. Neu: In der Fußzeile
des Fahrbildschirms erscheint ein roter Knopf „SIMULATION BEENDEN“, nur solange die Simulation läuft. Er stoppt
gezielt, ein Doppeltipp kann also nichts neu starten (Test
`test_sim_stop_button_appears_on_drive_screen_only_while_sim_runs`). Der Nutzer hat den Ablauf
Start → Fahrbildschirm → Beenden → Status-Bildschirm durchgespielt. Danach: 0 canplayer, Trigger- und
Replay-Datei sowie `vcan0` entfernt, Overlay 2 %.

**Nachtrag USV (10.10.2026, nachts): Handbuch qUPS-P-SC v1.3 gelesen** (`aqexhu/qups-guard`, `docs/UserManual`).
- Netzteil: 5 V, mindestens 2 A, empfohlen 3 A. Laut Kapitel 3.2.3 sind „Safety power supplies that disable 5V at
  their output in the absence of a connected device“ ungeeignet. So arbeitet jeder USB-C-PD-Port, auch der des
  Schwaiger-Kfz-Adapters (USB-C 5 V/3 A, USB-A 5 V/2,4 A, Modellreihe LADC0140). Widerspruch: Der Anhang listet
  das Pi-5-Netzteil als getestet. **Nach Lieferung testen**, ob die Eingangs-LED (6) am USB-C-Port leuchtet.
  Sonst USB-A mit A-auf-C-Kabel (2,4 A) oder einen 12→5-V/5-A-Wandler auf den Klemmeneingang (5).
- AUTO-Modus: Der Pi bekommt erst Strom, wenn die Kondensatoren den HIGH-Pegel (Boot + Shutdown) erreicht haben,
  laut Handbuch „up to minutes“. Im Auto fehlt dann der Fahrtbeginn. Die Pegel lassen sich mit L1–L4 einstellen
  (Pi 4 bei 50 % Last: L1 ON, Rest OFF). ON-Modus: sofort an, ein Shutdown ist aber erst garantiert, wenn
  genug geladen ist. Plan: AUTO mit gesenktem Pegel, Verzögerung nach dem Einbau messen.
- Signale: pfo (Power Good, 1 = Netz), lim (1 = Energie über Grenzwert), shd (Pi setzt 1, solange er läuft; 0
  nach dem Shutdown, dann startet der qUPS den Pi bei Netzrückkehr sicher neu). Umschaltung 100–300 µs, eine
  „Under-voltage“-Meldung ist dabei möglich und harmlos. Die Eingangsschwelle stellt das Poti (8) ein (bei zu
  hoher Einstellung pendelt er zwischen den Modi). Reset-Kontakt (10) unterbricht die Versorgung. Verkabelter
  Betrieb über Pin 2/4 (+5 V) und GND ist vorgesehen (Kapitel 3.2.2).
- Der Hersteller-Daemon fährt erst bei lim = 0 herunter. Für uns ist eine eigene Logik geplant: shd setzen;
  pfo = 0 und KeyState OFF → sofort Shutdown; lim = 0 → immer Shutdown.

## Dash: Log-Auswahl und ganze Logs in der Vcan-Simulation (10.10.2026, nachts)

**Wunsch des Nutzers:** In der Simulation ein Log auswählen und es komplett abspielen, nicht nur die ersten
~10 min (`SIM_MAX_LINES`, siehe Abschnitt davor).

**Umbau (`bce5930`, auf dem Pi):**
- Neben „Vcan-Simulation starten“ sitzt eine Auswahlliste (Kivy-`Spinner`) mit allen `candump-*.log.gz`,
  neuestes oben und vorausgewählt, mit Größe. Sortiert nach Name, nicht nach mtime: Die mtimes der Logs ohne
  RTC liegen teils Tage daneben (z. B. `2026-09-26_*` mit mtime 20.09.). Leere 50-Byte-Stummel vom 11.09.
  fehlen. Die Liste wird neu eingelesen, sobald der Knopf erscheint. Auf dem Pi sind es 73 Logs.
- Replay: `while [ -e TRIGGER ]; do zcat -- LOG | canplayer -s 5 vcan0=can0; sleep 1; done` in eigener
  Prozessgruppe. Das Entpacken nach `/tmp` (`_prepare_replay_log`) entfällt ganz.
  - Pro Durchlauf ein neuer canplayer, weil er von stdin nicht zurückspulen kann (`-l`).
  - Bricht eine abgeschnittene letzte Zeile canplayer ab, endet nur dieser Durchlauf.
  - Endbedingung ist die Trigger-Datei. Das Backend (`kill_processes("canplayer")`, wenn `can0` kommt) trifft
    auch die `sh`-Schleife, weil „canplayer“ in ihrer Kommandozeile steht, und löscht danach den Trigger.
  - `stop()` beendet die ganze Gruppe per `killpg`.

**canplayer 2020.11 auf dem Pi von Hand geprüft** (`stdout=can0`, ohne Interface):
- liest von stdin;
- `-s 5` synchronisiert bei einem Uhrsprung **rückwärts** sofort neu (kein Frame-Schwall) und überspringt
  Vorwärtslücken > 5 s;
- eine abgeschnittene gzip-Datei liefert alles bis zum Bruch.

**Test mit echtem canplayer auf `vcan1`** (Backend unberührt), Log `133226` (116 MB):
- Start nach 0,00 s statt einigen Sekunden.
- ~2765 Frames/s, das entspricht der Fahrzeugrate.
- `/tmp` bei 2 %; sh, zcat und canplayer je ~1,4 MB RSS.
- Beide Wege zum Beenden lassen keine Prozesse übrig: das Backend, wenn `can0` kommt, und `stop()`.

Tests: `test_sim_loop_replays_whole_log_until_stopped` (canplayer durch `cat` ersetzt: zwei volle
Durchläufe, danach keine Prozessgruppe mehr) und `test_sim_log_choice_newest_first_without_stubs`. Alle
Dash-Tests laufen auf dem Pi. Nach dem Deploy nur das Dash per PID neu gestartet. Ein Bildschirmfoto (`grim`)
zeigt die Auswahl auf dem Status-Bildschirm.
**Bestätigt (11.10.2026, 00:31):** Der Nutzer hat per Touch `2026-10-04_142137` (142 MB, 5558 s) gestartet.
- Nach 39 min lief noch der erste canplayer-Prozess, gzip hatte 42 % der Datei gelesen (= 2347/5558 s).
- Das Dash zeigte 130,2–130,5 km/h, Öl 97,8 → 97,5 °C und Lambda 0,99. Im Datalake stehen dieselben Werte bei
  15:00:17–15:00:47 (t = 2320–2350 s), das passt bis auf wenige Sekunden zur Wanduhr seit dem Start.
- Das Backend dekodiert ~1410 Frames/s wie bei früheren Simulationen.

## CAN-Empfang nach i-stop-Neustart auf ~5 % eingebrochen (Fahrt 16.10.2026, untersucht 16.10. abends)

Log `candump-2026-10-16_181006` (18:10–18:31). Der Nutzer hat im letzten Viertel fehlende Werte im Dash
und eine CAN-Rate von nur 30–70 Hz gesehen. Untersucht per SSH; der Pi war um 19:00 neu gestartet, das
Journal der Fahrt ist also weg (volatile). Ausgewertet wurden `ifstats-*`, `applogs/can_backend.log` und das Roh-Log.

- **Beginn: 18:21:12–18:21:22**, genau als der Motor nach dem i-stop wieder ansprang (i-stop 638–671 s im Log).
  - Davor: Backend ~1410 fps, 7E0 ~1750 Antworten/10 s, Roh-Log ~2920 Frames/s.
  - Danach: 20–100 fps, keine 7E0-Antworten mehr, im Roh-Log ~85–200 Frames/s.
- **Alle IDs gleichmäßig betroffen** (2–7 % der vorherigen Rate). Die Frames kommen gebündelt mit gleichem
  Zeitstempel. Das Auto hat den Bus also nicht ruhiger gemacht, die Frames gingen auf dem Weg zum Pi verloren.
- **Der Kernel sah nichts davon:** `ifstats` blieb ERROR-ACTIVE, Bus-Errors, Drops, missed und Overrun alle 0.
  RX stieg ab 18:21 nur um ~8000/min statt ~175000/min.
  - TX fror bei 113563 ein: Der Poller hat ab da gar nicht mehr gesendet, ohne TX-Fehler. Vermutlich hängt er
    beim Schreiben, weil der Adapter nichts mehr annimmt.
  - Die minütlichen ifstats-Einträge kamen ab 18:22 jeweils 4–5 s zu spät.
  - Arbeitshypothese: Die Lücke entsteht im CANable/gs_usb oder auf der USB-Strecke und nicht in candump.
- **Erholung erst durch einen neuen USB-Anmeldevorgang:** `can_backend.log` meldet um 18:32:37 „Network is down“, danach
  „No such device“. `can0` war also kurz weg. In der Sitzung `183252` lief es wieder voll mit ~2910 Frames/s
  und dem Poller. Die 20-s-Sitzung `183204` dazwischen war noch im kaputten Zustand (~59 Frames/s).
- **Neu:** 39 frühere Logs mit i-stop hatten danach keinen Einbruch. Die Fahrt `183252` hatte keinen i-stop.

Offene Fragen an den Nutzer:
- War das Ab- und Anmelden von `can0` um 18:32:37 ein Umstecken von Hand?
- Hängt die Powerbank am Zigarettenanzünder? Die Buchse ist beim Anlassen tot, ein kurzer Spannungseinbruch auf VBUS wäre plausibel.

Ohne Journal und `vcgencmd get_throttled` der Fahrt ist die Ursache nicht belegt.

**Nachtrag (16.10.2026, später):** Laut Nutzer war der CAN-Stecker am CANable lose. Er fiel beim Anheben ganz
ab, und beim Wiederanstecken wurde auch USB kurz getrennt. Die Daten sprechen klar für den **CAN-Stecker** und
gegen USB:
- **Keine aufgestauten Frames:** Nach dem Einbruch kam keine einzige Botschaft schneller als ihre Periode an
  (0x215/0x075 10 ms, 0x086/0x240 12 ms, 0 % mit dt < 0,5 Periode). Hätte die USB-Strecke gehangen, hätte der
  Adapter Frames gepuffert und gestaucht nachgeliefert. Die Frames kamen also in Echtzeit an, nur viele davon gar nicht.
- **Kurze Empfangsfenster:** 9321 Fenster mit im Median 4 Frames und ~7 ms Dauer. Darin liegen die Frames
  0,25 ms auseinander wie auf dem Bus, dazwischen ~33 ms Pause. Das passt zu einem Wackelkontakt.
- **USB blieb angemeldet:** Das erste „No such device“ kam um 18:32:37, beim Trennen durch den Nutzer.
- **Senden fror ein:** TX blieb ab 18:21 ohne Fehler stehen. Das passt zu fehlendem ACK auf einer unterbrochenen Leitung.
- **Nicht aussagekräftig:** Die Fehlerzähler bleiben auch beim kompletten Abziehen um 18:32 bei 0, weil
  BERR-Reporting aus ist. Die Restrate hängt nicht von der Geschwindigkeit ab (Spearman −0,04).
- **Auslöser:** vermutlich der Ruck beim Motorstart nach dem i-stop.

**Korrektur zum Abschnitt oben:** „gebündelt mit gleichem Zeitstempel“ war ein Ausgabefehler.
awk unter `de_DE` liest `1792...123.456` nur bis zum Punkt. Für Zeitstempel `LC_ALL=C` setzen oder Python nehmen.
Die Arbeitshypothese „CANable/USB“ ist damit widerlegt.

## Dash: Sim-Logliste zeigte nur das erste Log des Tages (16.10.2026 abends)

**Befund (Nutzer):** In der Auswahlliste der Vcan-Simulation stand von heute nur `181006`. Es fehlten `183204`
und `183252`, obwohl alle drei gepackt auf dem Stick lagen.
- Ursache: Das Dash startete um 19:01:00 und las die Liste dabei einmal ein. Der Packdienst packte die beiden
  späteren Logs erst um 19:10 (`gepackt: candump-2026-10-16_183252.log in 13 s`), wie üblich 10 min nach dem Boot.
- Die Liste wurde nur neu eingelesen, wenn der Sim-Knopf neu erschien. Ohne `can0` blieb er die ganze Zeit
  sichtbar, die Liste also auf dem Stand vom Boot.

**Fix (`487d19c`, auf dem Pi):**
- Solange der Knopf sichtbar ist und keine Simulation läuft, liest das Dash die Liste alle 2 s neu ein
  (`SIM_LOGS_REFRESH_S`). Das Dropdown wird nur bei Änderungen neu aufgebaut.
- Stand die Auswahl auf dem neuesten Log, folgt sie einem neu gepackten. Eine bewusst gewählte ältere bleibt.
- Halbe Dateien können nicht in der Liste auftauchen: `_gzip_one()` schreibt `.gz.tmp` und benennt atomar um.
- Test `test_sim_log_list_picks_up_logs_packed_after_dash_start`. Alle Dash-Tests laufen auf dem Pi.
- Nach dem Deploy das Dash per PID neu gestartet. Das Bildschirmfoto zeigt `2026-10-16_183252 · 30 MB` vorausgewählt.

## Tankabgleich 26.10.2026: 34,86 l nachgetankt

**Angabe (Nutzer):** heute 34,86 l Benzin nachgetankt, bis zum Abschalten der Zapfpistole (voll, bestätigt).
Getankt wurde zwischen `candump-2026-10-26_151415` (Ende 15:30:50) und `candump-2026-10-26_153332`
(Start 15:33:32). Der Kilometerstand liegt bei beiden bei 172104 km.

| | `Fuel_Tank` roh (Median 120 s) | Liter (3,0 + 1,10 · roh) |
|---|---|---|
| Ende 151415 (vor dem Tanken) | 5,6 | 9,2 |
| + getankt | | 34,86 |
| = erwartet nach dem Tanken | | **44,0** |
| Start 153332 | 36,2 (Sättigung) | 42,8 (Formelwert, gedeckelt) |

- Vor dem Tanken stand der Geber auf roh 5,6, knapp über der Anzeige-0 (roh ~4,6, ~8 l).
- Nach dem Tanken sättigt der Geber wie am 26.09. bei 36,2. 9,2 + 34,86 = 44,0 l liegt passend zu „voll = 45 l“
  oberhalb der Sättigung. Da voll getankt wurde, ist die Kennlinie im unteren Bereich auf ~1 l bestätigt.
  Gemessen an 45 l läge der untere Ast um ~1 l zu tief. Die Abweichung liegt aber in der Größenordnung
  von Geberschwappen und Zapfabschaltung, die Kennlinie bleibt daher unverändert.
- Plausibilitätscheck des Kraftstoffzählers (FuelRate_CAN integriert, 0,745 kg/l): 080634 2,32 l / 33 km,
  151415 0,52 l / 7 km, 153332 1,76 l / 30 km.
- Masse von 153332: Der gesättigte Median unterschätzt den Tank um höchstens ~1 l, also < 1 kg.
  Das ist für das Modell vernachlässigbar.
- **Startpunkt für den nächsten Voll-bis-Voll-Abgleich:** voll ab `candump-2026-10-26_153332`, 172104 km.
  Beim nächsten Volltanken die Zählerliter ab hier gegen die getankte Menge prüfen, so wie 16.→26.09.
  (4834 Schritte/l).

## Tankstopp 10.10. ~11:00: 24,24 l voll, Voll-bis-Voll 10.10.→26.10. (26.10.2026)

**Angabe (Nutzer, 26.10.):** am 10.10. gegen 11:00 24,24 l getankt, voll (bis zum Abschalten).
Liegt zwischen `candump-2026-10-10_104315` (Ende 10:58:27) und `_110130` (Start 11:01:30), ODO 171575 km bei beiden.

- **Tankgeber:** Vor dem Tanken roh 16,4 → 21,0 l. Mit 24,24 l ergibt das 45,2 l und trifft „voll = 45 l“.
  Danach ist der Geber gesättigt (36,2).
- **Ungemeldeter Tankstopp 04.10.:** Zwischen `candump-2026-10-04_092939` (Ende 10:58, roh 8,8 → 12,7 l) und `_110018`
  (Start 11:00, roh 36,2), ODO 171166 km bei beiden. Damit ist 27.09.→10.10. **kein** Voll-bis-Voll-Intervall:
  Die Zähler über 851 km summieren sich auf 57,45 l, getankt wurden 24,24 l. Menge vom 04.10. und „voll?“ sind offen.

**Intervall D 10.10. 11:00 → 26.10. 15:32 (voll → voll, 34,86 l getankt), Zähler mit 4834 Schritten/l:**

| Posten | km | Liter |
|---|---|---|
| 10 Logs `10_110130` … `26_151415`, geloggt | ~477 | 32,81 |
| ODO-Lücken ohne Logger: 171829→850 (10.10., Stick-Hänger-Tag), 171991→172005, 172056→064 | 43 | ~3,0 |
| `16_181006`: CAN-Empfangseinbruch nach i-stop (Zählerlücken bis 191 s, ODO 172026→035) | ~9 | ~0,6 |
| **Summe** | 529 | **≈ 36,4 ± 1** |

- Der Zähler liegt ≈ **4 % über** den getankten 34,86 l. Das entspräche ~5050 Schritten/l. Die Unsicherheit ist groß,
  weil ~10 % der Strecke hochgerechnet sind (Verbrauch geloggt im Mittel 6,9 l/100 km).
- **Bedingt nutzbar, Intervall E 04.10. 11:00 → 10.10. 11:00:** Gilt nur, falls am 04.10. voll getankt wurde.
  Geloggt 23,71 l auf 399 km (`04_110018` … `10_104315`), dazu 10 km ohne Logger (171554→557→564), ≈ 0,6 l.
  Summe ≈ **24,3 l gegen 24,24 l** getankt, also 4834/l auf 0,3 % genau.
- Bisherige Intervalle: 16.→26.09. 4834/l (Definition), 26.→27.09. ~7 % Zähler zu hoch, gepoolt 4963/l.
  D liegt mit ~4 % zu hoch dazwischen. Die Streuung je Intervall bleibt einige %, typisch für den Füllstand beim
  Abschalten der Zapfpistole. Gepoolt über die drei sicheren Intervalle (Zähler 34,4 + 19,9 + 36,4 = 90,7 l gegen
  34,4 + 18,67 + 34,86 = 87,93 l getankt, also +3,2 %) läge man bei ≈ 4990/l.
- **Kalibrierung bleibt 4834/l**, wie am 27.09. vom Nutzer entschieden. Neu bewerten, falls sich E bestätigt.
- Bordcomputer-Mittelwert (`AvgFuelConsumption_CAN`) ist für D nicht auswertbar: Er wurde am 10.10. nicht zurückgesetzt,
  zwischen 04.10. (7,67) und 10.10. (5,71) aber ungeloggt schon, und in `26_153332` erneut (6,64 → 5,37).

**Nachtrag (Nutzer, 26.10.):** Es wird **immer bis voll** getankt, also auch am 04.10. Getankte Menge 04.10. unbekannt.

- **Intervall E 04.10. → 10.10. gilt damit:** Zähler ≈ 24,3 l gegen 24,24 l getankt, also 4834/l auf 0,3 % genau.
- **27.09. 17:03 → 04.10. 11:00:** Zähler 33,74 l auf 442 km (`27_170308` … `04_092939`), ohne ODO-Lücken.
  Ohne getankte Menge ist das kein Kalibrierpunkt. Gegenprobe: 45 − 33,74 = 11,3 l Rest laut Zähler,
  Tankgeber vor dem Tanken 12,7 l. Erwartete Tankmenge ≈ 32–34 l.
- **Gepoolt über vier Voll-bis-Voll-Intervalle** (16.→26.09., 26.→27.09., 04.→10.10., 10.→26.10.):
  Zähler 34,4 + 19,9 + 24,3 + 36,4 = 115,0 l gegen 34,4 + 18,67 + 24,24 + 34,86 = 112,17 l getankt.
  Das sind +2,5 %, also ≈ 4955 Schritte/l. Die Einzelwerte streuen von 0 % bis +7 %.
  Die Kalibrierung bleibt bei 4834/l, bis der Nutzer anders entscheidet.

## Kalibrierung 4960/l: Kraftstoffzähler 0x420 über alle Tankstopps neu angepasst (26.10.2026)

**Auftrag (Nutzer):** Schritte je Liter so anpassen, dass sie über die bekannten Tankstopps am besten zur Realität passen.

Alle Intervalle in Zählerschritten. A und B stammen vom Bordcomputer (Anzeige-Liter × 5025, schließt Fahrten ohne
Logger ein), E und D vom geloggten Zähler bei 4834/l mit hochgerechneten Lücken (siehe oben).

| Intervall | Schritte | getankt | Schritte/l | Rest bei 4960/l |
|---|---|---|---|---|
| A 16.→26.09. | 166 277 | 34,40 l | 4834 | −0,88 l |
| B 26.→27.09. | 97 133 | 18,67 l | 5203 | +0,91 l |
| E 04.→10.10. | 117 466 | 24,24 l | 4846 | −0,56 l |
| D 10.→26.10. | 175 958 | 34,86 l | 5048 | +0,62 l |
| **gepoolt** | 556 834 | 112,17 l | **4964** | |

- Kleinste Quadrate durch den Ursprung ergeben 4952, der Median 4947. Gewählt: **4960 Schritte/l** (0,202 ml je
  Schritt, 6,66 Schritte/g bei 0,745 kg/l). Bisher galten 4834, gemessen nur an A. Die Literwerte des Zählers
  sinken dadurch um 2,5 %.
- Die Reste liegen alle innerhalb ±0,9 l und wechseln das Vorzeichen. Das passt zum Füllstand beim Abschalten der
  Zapfpistole (~1 l Streuung je Stopp) und nicht zu einem Fehler in der Steigung. Die Unsicherheit der 4960 schätze
  ich auf ~±1,5 %.
- **Verbesserung möglich:** Mit der Tankmenge vom 04.10. (Beleg?) wäre 16.09.→26.10. eine lückenlose Kette mit
  ~150 l. Dort zählt die Streuung beim Abschalten nur an den beiden Enden, die Unsicherheit fiele unter 1 %.
- Umgesetzt: `FUEL_COUNTS_PER_G = 4960/745` in `build_datalake.py`, `SCHEMA_VERSIONS["can"]` 10 → 11 (alle CAN-Logs
  neu ingestiert, `FuelRate_CAN` um −2,5 %), DBC-Kommentar, `docs/status/can-bus.md`, `docs/status/can-open-fields.md`,
  Skill-Referenz `abgeleitete-anker.md`.
- Nicht betroffen: Masse und Tankinhalt (beide aus dem Tankgeber `Fuel_Tank`, Kennlinie 3,0 + 1,10 · roh unverändert),
  Dash/Pi (rechnet keine Liter aus dem Zähler).

**Nachtrag 04.10. (Nutzer, 26.10.):** Am 04.10. um 10:59 für 70,99 € an der Sprint Germendorf (Germendorfer Allee,
MTS-K „Sprint er Allee“) getankt. Sorte ist nicht notiert. Den Literpreis habe ich nicht gefunden: Das Tankerkönig-Archiv
(Azure DevOps) verlangt eine Anmeldung, benzinpreis-aktuell.de zeigt nur den aktuellen Preis
(26.10. abends: Super 2,049, E10 1,989).
- Erwartung aus dem Zähler (27.09.→04.10., 4960/l): 32,9 l, also **≈ 2,16 €/l** (±1 l → 2,09–2,23 €/l).
  Aus dem Tankgeber (45 − 12,7 l) folgen 32,3 l, also ≈ 2,20 €/l. Ohne bekannten Literpreis ist das ein
  Zirkelschluss und deshalb kein Kalibrierpunkt.
- Mit Literpreis (Beleg/App) oder Litern wird 16.09.→26.10. eine lückenlose Kette.

## Kalibrierung 4985/l: lückenlose Voll-bis-Voll-Kette 16.09.→26.10. (26.10.2026)

**Angabe (Nutzer):** Am 04.10. wurde Super E10 getankt, Literpreis nach Erinnerung 2,199 €, kein Bon.
70,99 € / 2,199 €/l = **32,28 l**. Erwartet waren aus dem Tankgeber 32,3 l und aus dem Zähler (4960/l) 32,9 l.

Weil alle fünf Stopps voll waren, bilden die Intervalle eine lückenlose Kette. Die Streuung beim Abschalten der
Zapfpistole hebt sich an jedem inneren Stopp auf und wirkt nur an den Enden 16.09. und 26.10.:

| Intervall | Schritte | getankt | Schritte/l | Rest bei 4985/l |
|---|---|---|---|---|
| A 16.→26.09. | 166 277 | 34,40 l | 4834 | −1,04 l |
| B 26.→27.09. | 97 133 | 18,67 l | 5203 | +0,82 l |
| F 27.09.→04.10. | 163 099 | 32,28 l | 5053 | +0,44 l |
| E 04.→10.10. | 117 466 | 24,24 l | 4846 | −0,68 l |
| D 10.→26.10. | 175 958 | 34,86 l | 5048 | +0,44 l |
| **Kette** | 719 933 | 144,45 l | **4984** | Summe 0 |

- F: geloggter Zähler 33,74 l bei 4834/l über `27_170308` … `04_092939`, ohne ODO-Lücken.
- **Neu: 4985 Schritte/l** (0,201 ml je Schritt, 6,69 Schritte/g). Unsicherheit ~1 %: ±1 l Füllstand an
  den zwei Enden auf 144 l, dazu hochgerechnete Lücken in D. Der Literpreis aus der Erinnerung wirkt kaum
  (1 ct/l ≈ 0,15 l ≈ 0,1 %). Die 4960/l von vorhin sind damit überholt.
- Umgesetzt: `FUEL_COUNTS_PER_G = 4985/745`, `SCHEMA_VERSIONS["can"]` 11 → 12, DBC-Kommentar, Status-Docs,
  Skill-Referenz. `FuelRate_CAN` liegt jetzt 3,0 % unter dem alten Stand mit 4834/l.

## Momentanverbrauch im Dash (31.10.2026)

**Wunsch (Nutzer):** In der KRAFTSTOFF-Kachel, gleiche Zeile wie der Füllstand, rechtsbündig `x,xl/100km`.

- `can_backend.py`: `ConsumptionMeter` differenziert je 0x420-Frame (10 Hz) Byte2 (`FuelConsumption_Counter`,
  4985 Schritte/l) und Byte1 (`Travel_distance_related`, 0,1992 m/Schritt), beide 8 Bit umlaufend, und
  mittelt über 2 s (wie `FUEL_RATE_WINDOW_S` im Datalake; ein Schritt = 0,2 ml ist grob). Strecke aus dem
  ODO-kalibrierten Wegzähler, nicht aus `VehicleSpeed` (2,9 % zu hoch). Sprünge > 60 Weg-/20 Kraftstoffschritte
  je Frame verworfen, Lücke > 1 s startet neu, unter 5 m im Fenster kein Wert. Neuer Snapshot-Schlüssel
  `1056:_FuelConsumption_l100km_derived`.
- `dash_gui.py`: `MetricCard(side=True)` mit Zweitwert rechts in der Wertzeile (26 sp, Breite = Textbreite).
  Gemessen auf dem Pi: „100%" 128 px + „45,3l/100km" 150 px bei 279 px Kachel-Innenbreite, daher Deckel 99,9.
- Abgespielt gegen `candump-2026-10-30_173217` (4,2 km): P5/P50/P95 0,0/5,6/21,2 l/100km, max 45,3,
  Gesamt 6,65 l/100km. Schub zeigt 0,0.
- Tests: `test_can_backend.py` (Umlauf, Stand, Lücke), `test_dash_gui.py` (Kachel) auf dem Pi grün.
- **Offen:** Deploy auf den Pi, Ablesen während einer Fahrt (zappelt die Zahl bei 2 s zu sehr?).

**Nachtrag 31.10. (Nutzer: „im Stillstand stehen wir auf l/h um"):** unter 5 m im 2-s-Fenster zeigt die Kachel
jetzt `x,xl/h` statt nichts; Backend liefert dafür zusätzlich `1056:_FuelRate_lh_derived`. Im Log
`30_173217` (44 s im Stand): häufigster Wert 0,7 l/h, P50 1,8, P95 4,5. Ein Schritt = 0,2 ml macht den
Leerlaufwert grob (~1 Schritt/s → Sprünge um ~0,4 l/h); bei Bedarf Fenster im Stand verlängern.

**Nachtrag 31.10. (Nutzer: 1 s, ab 4 km/h):** `CONSUMPTION_WINDOW_S` 2 → 1 s, Umschaltschwelle jetzt als
Geschwindigkeit `CONSUMPTION_MIN_KMH = 4` (vorher 5 m im Fenster ≈ 9 km/h). Replay `30_173217`, Median-Sprung
der Anzeige je 0,5 s (P90) bei 2 s → 1 s: 9–30 km/h 1,2 (3,8) → 1,4 (6,7); 30–70 km/h 0,5 (2,2) → 0,5 (3,1);
4–9 km/h (neu als l/100km) Median 29 l/100km, Sprung 18 (P90 64). Bewusst schneller statt ruhiger.

**Deploy 31.10.:** `7095095` per `git push car HEAD:deployed` (f9130b2 → 7095095), Backend/Dash per PID neu
gestartet, laufen ohne Traceback (Pi ohne can0, keine Fahrt). Offen: Ablesen während der nächsten Fahrt.

**Nachtrag 31.10. (Designentscheidung Nutzer):** Verbrauchswert in derselben Schriftgröße wie der Füllstand
(52 sp, gleiche Höhe), Einheit `l/100km`/`l/h` klein (20 sp, gedimmt) mittig darunter. Auf dem Pi gerendert
(1920×1080): „100%" neben „99,9" passt mit Abstand; Deckel 99,9 bleibt.

## Drehzahlbalken: Nachglimmen nach dem Hochschalten (31.10.2026)

**Wunsch (Nutzer):** Nach dem Hochschalten soll die Drehzahl im Balken „nachglimmen".

- `_RpmBarCanvas.update(rpm, dt)`: erlöschende Segmente starten bei `RPM_GLOW_START = 0,6` der Zonenfarbe
  und blenden linear in `RPM_GLOW_S = 0,6 s` auf die dunkle Ruhefarbe; steigt die Drehzahl wieder, leuchten
  sie sofort voll. Nur die glimmenden Segmente werden je Frame umgefärbt, kein Canvas-Neuaufbau.
- Bewusst ohne Schalterkennung: jeder Drehzahlabfall glimmt nach. Beim Hochschalten (schneller Abfall) ist das
  deutlich zu sehen, beim langsamen Gaswegnehmen bleibt nur eine kurze Spur.
- Auf dem Pi gerendert (7000 → 4500, 0,1 s/0,35 s danach), `test_dash_gui.py` auf dem Pi grün.
- **Offen:** Wirkung während einer Fahrt; die zwei Konstanten sind die Stellschrauben.

**Nachtrag 31.10. (Nutzer: Ausblenden muss bei 50 % Helligkeit beginnen, damit man den Sprung sieht):**
`RPM_GLOW_START` ist jetzt ein echter Helligkeitsfaktor (0,5 × Zonenfarbe) statt eines Mischanteils zwischen
dunkel und voll (0,6 ergab effektiv ~68 %). Ausblenden linear auf `DARK_FACTOR = 0,19` (bisherige Ruhefarbe,
jetzt als Konstante für `_darken()`). Auf dem Pi gerendert und getestet.

**Nachtrag 31.10. (Nutzer: Balken für den Momentanverbrauch über dem Tankbalken, 4,0–25 l/100km):**
`CONSUMPTION_BAR_L100 = (4.0, 25.0)` in `dash_gui.py`, weißer `FillBar` (Farbe nicht vorgegeben, weiß wie
die Verbrauchszahl) direkt über dem gelben Tankbalken, darunter leer, darüber voll. Im Stand (nur l/h) leer.
Auf dem Pi gerendert und getestet.

**Nachtrag 31.10. (Nutzer: hellgelb statt weiß):** Verbrauchsbalken jetzt `LIGHT_YELLOW = (1, 0,93, 0,55)`,
vom gelben Tankbalken (`YELLOW = (1, 0,83, 0)`) auf dem Pi-Rendering gut zu unterscheiden.

## Tankanzeige aus dem Kraftstoffzähler: voll = 100 % = 45 l, 0 % = 9,5 l (04.11.2026)

**Auftrag (Nutzer):** Nach dem Volltanken zeigte die KRAFTSTOFF-Kachel lange ~90 %. Gewünscht: direkt nach dem
Volltanken 100 % (= 45 l), danach nach verbrauchter Menge herunterzählen, 0 % bei 9,5 l Rest.

**Ursache der 90 %:** Die Kachel rechnete `2,486 · Fuel_Tank`. Der Geber sättigt bei 36,2 (Kennlinie 3,0 + 1,10 · roh
= 42,8 l), die ersten ~2,3 l nach dem Tanken sind unsichtbar (Abschnitt „Kraftstoff absolut…“ 26.09.). 2,486 · 36,2 = 90 %.

**Umsetzung (`can_backend.py`, Klasse `FuelEstimator`):**
- **Zähler:** `FuelConsumption_Counter` (0x420 Byte2, 8 Bit umlaufend, 4985 Schritte/l, Voll-bis-Voll-Kette ~1 %).
  Jeder Zuwachs mod 256 wird vom Literstand abgezogen. Sprünge über 60 Schritte/s (~43 l/h) gelten als Lesefehler,
  nach einer Lücke über 5 s setzt der Zähler nur neu auf.
- **Abgleich mit dem Geber** (geglättet, τ 20 s): Weicht er um mehr als 4 l ab, gilt nach 3 s im Stand
  (v < 2 km/h oder Tempo noch unbekannt) bzw. 60 s in Fahrt der Geber. Steht der Geber dabei in der Sättigung, gilt das als **Volltanken
  → 45 l**. Gesättigt heißt „mindestens 42,8 l“, das widerspricht nur einem Stand unter 38,8 l. Damit sind
  abgedeckt: Volltanken (Sättigung, Stand vorher niedrig), Teilbetankung > 4 l (Geberwert) und Fahrten ohne Pi
  (Geber tiefer als der Stand).
- **Persistenz:** `/home/pi/canlogs/fuel_state.json` (Stick, also nicht im RAM-Overlay), atomar per `os.replace`.
  Speichern alle 30 s bei Änderung, sofort nach Volltanken/Abgleich und bei Zündung aus. Ohne Datei startet der
  Stand beim Geberwert.
- **Vcan-Simulation:** eigener, flüchtiger Schätzer ohne Datei. Ein abgespieltes Log verstellt den gespeicherten
  Stand nicht.
- Snapshot-Feld `fuel_liters`, aber nur, solange Zählerframes kommen (≤ 5 s alt). Die Zustandszeile in
  `applogs/can_backend.log` zeigt `tank=…l`, Volltanken/Abgleiche stehen dort als eigene Zeile `Tank: …`.

**Dash (`dash_gui.py`):** Prozent = 100 · (Liter − 9,5) / (45 − 9,5), auf 0–100 begrenzt. Der Zählerwert wird ohne
Glättung angezeigt (die EMA hätte nach dem Tanken nur nachgezogen). Fehlt `fuel_liters` (älteres Backend, DBC
ohne Zähler, erste Frames), gilt der Geber über dieselbe Kennlinie mit der bisherigen EMA (τ 8 s). Gesättigt zeigt der
Geber damit 94 % statt bisher 90 %.

**Grenzen:**
- Teilbetankungen unter 4 l erkennt der Abgleich nicht.
- Zählerschritte gehen verloren, solange das Backend nicht läuft und der Motor schon läuft (Neustart in Fahrt:
  wenige ml).
- Gegen echte Logs nicht nachgespielt: die Session hatte keine Rohlogs/Datalake. Geprüft per Unit-Tests
  (`test_can_backend.py`: Volltanken → 45 l, Abzählen über den 8-Bit-Umlauf, Sättigung nahe voll, Schwappen in Fahrt,
  Fahrt ohne Pi, Lesefehler/Lücken, Persistenz/Zündung aus; `test_dash_gui.py`: 45 l → 100 %, 9,5 l → 0 %,
  Ersatzweg) und DBC-Dekodierung von 0x420/0x09E mit cantools.
- **Noch nicht auf dem Pi.** Beim ersten Start nach dem Deploy gibt es keinen gespeicherten Stand. Er beginnt beim
  Geberwert (gesättigt 42,8 l), ab dem nächsten Volltanken gilt 45 l. Prüfen beim nächsten Tankstopp:
  `grep Tank: applogs/can_backend.log` sollte „Volltanken: … -> 45.0 l“ zeigen, die Kachel 100 %.

**Nachtrag 04.11. (Deploy):** Merge von `main` (Tankanzeige) mit dem Nachglimmen/Verbrauchsbalken als `551bc36` auf
dem Pi. `test_dash_gui.py` und `test_can_backend.py` dort grün. Vcan-Replay von `candump-2026-11-04_163818`: Backend
meldet `tank=41.72l` und zählt im Leerlauf herunter (41,65 l nach ~70 s), Kachel zeigt 91 % (= (41,7 − 9,5)/35,5),
Verbrauchsbalken bei 3,5 l/100km leer. Die Simulation legt kein `fuel_state.json` an (eigener Schätzer, der echte
hat ohne `can0` keinen Stand). Offen: erste echte Fahrt (Start beim Geberwert) und der nächste Tankstopp (→ 45 l, 100 %).

**Nachtrag 04.11. (Tankstopp heute Morgen offline nachgespielt):** Die Logs `candump-2026-11-03_174347`,
`…-11-04_075453` und `…-11-04_080151` liefen auf dem Rechner durch `FuelEstimator` (Repo-DBC, Stand über die Logs
weitergereicht wie auf dem Pi; live lief morgens noch der alte Code). Ablauf: Gestern Abend ~9,8 l (Geber roh 6,2), Fahrt zur Tankstelle
07:55–07:59 (0,18 l laut Zähler), Zündung nach dem Tanken 08:01:51, Geber sofort 36,2 (gesättigt).
Ergebnis: **Volltanken erkannt, aber erst 08:04:40 in Fahrt** (60-s-Haltezeit). Davor um 08:02:39 ein
Zwischen-Abgleich auf 37,9 l (Anzeige 80 %). Bis Logende 43,05 l (2,26 l verbraucht).

**Ursache:** Der Geber meldet direkt nach Zündung an kurz `Fuel_Tank = 0,0` (heute 30 ms, gestern Abend 5,5 s),
danach den echten Wert. `on_sensor` setzt die Glättung nach einer Lücke > 5 s auf den ersten Rohwert, also auf 0, und
läuft mit τ 20 s über Minuten zum echten Wert hoch. Unterwegs greift der 3-s-Abgleich im Stand auf einen Zwischenwert.
Liegt der über 38,8 l, ist die Abweichung zur Sättigung (42,8 l) ≤ 4 l: **das Volltanken würde dann nie erkannt**, die
Anzeige bliebe bis zum nächsten Tankstopp bei ~83 %. Heute fehlten dazu 0,9 l. Ohne gespeicherten Stand startet der
Schätzer zudem bei 3,0 l (gestern Abend 80 s lang 0 %), bis der Abgleich in Fahrt greift.
**Fix (04.11.):** `on_sensor` verwirft Rohwerte ≤ 0 (Init-Artefakt; 0 roh = 3,0 l kommt real nicht vor), ebenso der
Geber-Ersatzweg in `dash_gui.py`. Neuer Test `test_fuel_sensor_init_zero_after_ignition_is_ignored`, Dash-Test erweitert.
Offline-Replay derselben drei Logs danach: Volltanken **08:01:54, 3 s nach Zündung an im Stand** (9,6 → 45 l), kein
Zwischen-Abgleich; gestern Abend Start direkt bei 9,8 l laut Geber. Das 0,0 beim Abschalten (Ende `075453`) fällt so
ebenfalls weg. Ende `080151`: 42,74 l.

## Tankstopp 04.11.: 36,14 l voll, Voll-bis-Voll 26.10.→04.11. (04.11.2026)

**Angabe (Nutzer):** heute Morgen 36,14 l getankt (voll, wie immer). Zwischen `candump-2026-11-04_075453` (Ende
07:59) und `_080151` (Start 08:01:51), ODO 172583 km bei beiden. Vor dem Tanken Geber roh ~6,2 → 9,8 l.

**Intervall G 26.10. 15:33 → 04.11. 07:59**, 23 Logs (`26_153332` … `04_075453`), `FuelConsumption_Counter` je Log
summiert (Lücke > 5 s = kein Zählen, Sprünge > 60/s verworfen; in allen Logs keine Lücke > 1 s, 11 verworfene Frames):

| | Wert |
|---|---|
| Zählerschritte geloggt | 166 924 = 33,49 l bei 4985/l (475 km, 7,05 l/100km) |
| ODO-Sprünge ohne Logger | +1 km (27.→28.10.), +3 km (29.10. 08:35→10:36) ≈ 0,28 l ≈ 1 400 Schritte |
| Schritte/l | 4619 geloggt, **≈ 4658 mit Lücke** |
| Rest bei 4985/l | **−2,4 l** (Zähler unter der getankten Menge; bisher je Intervall ≤ 1,0 l) |

- **Tankgeber als Gegenprobe:** 26.10. nach dem Tanken 9,2 + 34,86 = 44,1 l, heute 9,8 + 36,14 = 45,9 l. Heute ging
  also ~1,8 l mehr in den Tank als am 26.10. (Abschaltstreuung der Zapfpistole und Geber-Unterast ±1 l). Verbrauch
  laut Geber 44,1 − 9,8 = 34,3 l → 4913/l, d. h. Zähler und 4985/l liegen ~1,5 % auseinander, nicht 7 %.
- **Kette 16.09.→04.11.** (sechs Intervalle, 180,59 l): **4919/l**, 1,3 % unter 4985. Das liegt an der Grenze der
  bisherigen Unsicherheit (~1 %); das Ende 04.11. ist laut Geber eher überfüllt, was die Kette nach unten zieht.
- **Entscheidung (Nutzer, 04.11.):** 4985/l bleibt. Beim nächsten Stopp neu bewerten (dann ist 04.11. innerer Punkt).
- **Startpunkt nächstes Intervall:** voll ab `candump-2026-11-04_080151`, 172583 km.

## Gegenrechnung 4913/l über die Kette 16.09.→04.11. (04.11.2026)

**Frage (Nutzer):** Wie verhalten sich die Intervalle mit 4913/l (Geber-Steigung aus G) statt 4985/l?
Fehler = gezählt − getankt; G inklusive ~1 400 Schritte ODO-Lücke.

| Intervall | getankt | 4985/l | 4913/l |
|---|---|---|---|
| A 16.→26.09. | 34,40 l | −1,04 | −0,56 |
| B 26.→27.09. | 18,67 l | +0,82 | +1,10 |
| F 27.09.→04.10. | 32,28 l | +0,44 | +0,92 |
| E 04.→10.10. | 24,24 l | −0,68 | −0,33 |
| D 10.→26.10. | 34,86 l | +0,44 | +0,95 |
| G 26.10.→04.11. | 36,14 l | −2,37 | −1,88 |
| **Summe / RMS** | 180,59 l | −2,40 / 1,17 | +0,21 / 1,07 |

- 4913/l schließt die Kette, die Streuung je Intervall bleibt ~±1 l (Zapfpistolen-Abschaltung). Den Ausschlag gibt
  allein G (laut Geber ~1,8 l Überfüllung am 04.11.).
- Restmenge laut Zähler Ende `04_075453`: 11,2 l (4985/l) bzw. 10,7 l (4913/l), Geber 9,8 l, aus Tankmenge 8,9 l.
- Nebenbefund: `run_daily_pipeline.py` rechnet den Tank linear ohne Geber-Sättigung (roh 36,2 → 42,8 l statt 45 l,
  betrifft `04_080151`, `_152230`, `_163818`, ~2 kg); `can_backend.py` kennt die Sättigung. Nicht geändert.
- **Entscheidung (Nutzer):** 4985/l bleibt bis zum nächsten Stopp. Dann ist 04.11. innerer Punkt; liegt H wieder
  deutlich im Minus, spricht das für 4913/l.

## Vcan-Sim nach dem Tanken zeigte 94 % statt 100 % (04.11.2026)

**Beobachtung (Nutzer):** Sim von `candump-2026-11-04_080151` (direkt nach dem Tankstopp) zeigt 94 % Tank.
- Ursache: Der Sim-`FuelEstimator` hat keinen gespeicherten Stand (`state_path=None`) und übernimmt beim ersten
  Geberwert dessen Liter. Der Geber steht ab Sekunde 0 gesättigt auf roh 36,2 → 42,8 l → (42,8 − 9,5)/35,5 = 94 %.
  Der Volltank-Abgleich auf 45 l greift nur gegen einen *niedrigeren* Stand, den es in der Sim nicht gibt.
- Fix `can_backend.py`: Start ohne Stand bei gesättigtem Geber = 45 l (Nutzer tankt immer voll). Betrifft im Auto
  nur den Fall ohne `fuel_state.json`. Test in `test_fuel_sensor_init_zero_after_ignition_is_ignored`.
- Grenze: Eine Sim mitten aus einer Fahrt mit noch gesättigtem Geber (42,8–45 l) startet jetzt bei 100 % statt 94 %.

## Tankbuch: Literstand je Log, Sim startet beim echten Stand (04.11.2026)

**Anlass (Nutzer):** Sim von `candump-2026-11-04_152230` zeigte 100 %, obwohl dort nicht getankt wurde. Der Fix
vom selben Abend (gesättigter Geber = 45 l) stimmt nur für das erste Log nach dem Tanken. Der Geber sättigt bis
42,8 l und kann „voll“ nicht von „2 l verbraucht“ unterscheiden; die Sim hatte keine Vorgeschichte.

**Umsetzung (Konzept vom Nutzer abgenommen):**
- `canlogs/fuel_ledger.jsonl` auf dem Stick, eine JSON-Zeile je Ereignis, nur angehängt, `fsync` (keine USV):
  `{"log", "event": start|refuel|resync|end, "liters", "before", "time", "source": live|nachberechnet}`.
- `can_backend.py`: Bei Logging-Beginn einer echten Fahrt (nicht in der Sim) gilt das jüngste ungepackte
  `candump-*.log` als laufendes Log. `start` kommt sofort aus `fuel_state.json`, also vor einem Volltank-Abgleich;
  die Sim spielt den Abgleich dann genauso nach. Volltanken/Abgleich schreibt der `FuelEstimator` über den neuen
  Callback `on_resync`, `end` kommt bei Zündung aus.
- Sim: `dash_gui.py` schreibt den Logpfad in `/tmp/mx5_sim_active` (bisher „vcan0“, las niemand), das Backend
  setzt den Sim-Schätzer auf den `start`-Stand. Der erste Live-Eintrag gilt (ein Backend-Neustart in Fahrt schreibt
  einen zweiten, mittendrin), ohne ihn der letzte nachberechnete, ohne Eintrag der Geber wie bisher.
- `scripts/fuel_ledger_backfill.py` (PC): alle 114 Parquets chronologisch (No-RTC-Versätze aus
  `data/can_clock_offsets.json`) durch denselben `FuelEstimator`, 248 Einträge. Auf den Pi kopiert, dazu
  `fuel_state.json` = 40,37 l (Ende `04_163818`); die Datei gab es noch nicht, seit dem Deploy lief keine echte Fahrt.

**Ergebnis Nachberechnung (Auszug):** `04_080151` Start 7,74 → Volltanken → Ende 42,74; `04_152230` Start
**42,74 l = 93 %** (statt 100 %); `04_163818` Ende 40,37. Tankstopps 16.09., 26.09., 27.09., 04.10., 10.10., 26.10.,
04.11. erkennt die Kette selbst (04.10. erst als Abgleich 12,3 → 40,9, Volltanken 42 min später).

**Offen, nicht geändert:** In Fahrt löst der Geber-Abgleich (> 4 l für 60 s) mehrfach hin und zurück aus, z. B.
`10-27_151224` 38,5 → 33,4 → 39,4 → 33,3, `10-30_162447`/`164517` 30,2 → 26,1 → 29,5, `10-31` dreimal. Das sind
eher Steigung/Schwappen als echte Sprünge; der Live-Schätzer macht dasselbe. Die Logs vor dem 16.09. haben den
Zähler, der Startwert 11.09. (25 l) ist aber nur ein Geberwert. Läuft eine Sim in Schleife, startet die zweite
Runde beim Endstand der ersten, nicht beim Tankbuch-Start.

## Geber-Abgleich nur bei Zündung an, Tankstopp zwischen zwei Logs (04.11.2026)

**Hinweis (Nutzer):** Getankt wird immer mit Motor/Zündung aus, also immer zwischen zwei Logs.
- Geprüft an allen 7 Tankstopps (16.09.–04.11.): Der Geber steht im ersten Log danach ab der ersten Sekunde auf
  36,2 (gesättigt). Ein Abgleich in Fahrt ist also nie ein Tankstopp. Bisher (Halten 60 s in Fahrt) löste er bei
  Steigung/Schwappen hin und her aus (27.10., 30.10., 31.10.) und am 04.10. kam das Volltanken erst 42 min nach
  Logbeginn, weil der Nutzer nach 2 s losfuhr und der Abgleich nicht gesättigt landete (12,3 → 40,9 l).
- `FuelEstimator`: Geber nur im Startfenster `FUEL_START_WINDOW_S` = 3 s ab dem ersten Wert nach `start_session()`
  (Backend: Logging-Beginn = Zündung an; ein frischer Schätzer hat das Fenster offen). Entscheidung über den Median,
  Schwelle wie bisher 4 l, gesättigt = 45 l. Glättung (τ 20 s), Haltezeiten und Tempo-Parameter entfallen.
- Tankbuch: `refuel` steht vor `start`, `start` ist der Stand nach dem Abgleich (nach dem Tanken 45 l). Kurze Logs
  ohne Geberwert bekommen den Stand vom Logbeginn.
- Nachberechnung neu (228 Einträge, auf dem Pi ersetzt, keine Live-Zeilen vorhanden): `04_080151` Start 45,0,
  `04_152230` 42,74, `10-04_110018` 45,0. In Fahrt keine Abgleiche mehr; bei Zündung an noch fünf (17.09. drei,
  26.09. zwei, je 4–8 l, tiefer Tank bzw. No-RTC-Tag).
- **Gegenprobe Zapfsäule** (Stand vor dem Tanken + getankt, soll 45): 26.09. 45,3; 27.09. 44,9; 04.10. 44,5;
  10.10. 46,1; 26.10. 47,8; 04.11. 47,7 l. Die letzten beiden Intervalle zählen ~2,8 l zu wenig Verbrauch (passt zur
  4913-statt-4985-Frage und zur ODO-Lücke in G); unter der 4-l-Schwelle, der Volltank setzt es zurück.

## Fahrten ohne Logger in den Intervallen D und G: Kilometerstand-Lücken (04.11.2026)

**Frage (Nutzer):** Erklären Fahrten ohne Dash die ~2,8 l, die der Zähler in den letzten zwei Tankintervallen zu
wenig zählt? `C001_ODO` je Log (Anfang/Ende) und Zähler-Lücken > 5 s innerhalb der Logs, gegen das Tankbuch.

| Intervall | getankt | gezählt (Tankbuch) | fehlt | ODO-Lücken zwischen Logs | Lücken im Log | ≈ Liter (6,6 l/100 km) |
|---|---|---|---|---|---|---|
| D 10.10.→26.10. | 34,86 l | 32,02 l | 2,84 l | 21 km (10.10. 12:14→13:32, Stick-Hänger-Tag), 14 km (10.→15.10.), 8 km (16.→26.10.) | `10-16_181006`: 3 Zählerlücken 17–23 s, ~7 km | ~2,8 + ~0,5 l |
| G 26.10.→04.11. | 36,14 l | 33,48 l | 2,66 l | 1 km (27.→28.10.), 3 km (29.10. 08:35→10:36) | keine | ~0,3 l |

- **D ist erklärt:** 43 km ohne Aufzeichnung (wie schon am 26.10. gefunden) plus Aufnahmelücken am 16.10.
- **G nicht:** nur 4 km Lücke. Es bleiben ~2,4 l, das passt zur Überfüllung laut Geber am 04.11. (~1,8 l) und zur
  Skalenfrage 4913/4985 (1,5 % ≈ 0,5 l). Beim nächsten Stopp neu bewerten (siehe „Gegenrechnung 4913/l“).
- Tankbuch/Schätzer ziehen ODO-Lücken bisher nicht ab: Eine Fahrt ohne Pi unter ~4 l bleibt unsichtbar, bis zum
  nächsten Volltanken.

## Wie voll war „voll“? Verbrauch bis der Geber die Sättigung verlässt (04.11.2026)

**Frage (Nutzer):** 47,7 l Tankinhalt (Stand vor dem Tanken + getankt) wären unmöglich bzw. müssten in der Reichweite
auffallen. Prüfung: Zählerliter ab Volltanken, bis der Geber (Median 120 s) unter roh 35,9 fällt (≈ 42,6 l).

| Tankstopp | Liter bis Sättigung verlassen | ⇒ Inhalt nach dem Tanken |
|---|---|---|
| 26.09. | 2,61 | ~45,2 l |
| 27.09. | 1,97 | ~44,6 l |
| 04.10. | 2,95 | ~45,6 l |
| 10.10. | 2,50 | ~45,1 l |
| **26.10.** | **1,52** | **~44,1 l** |
| **04.11.** | **3,45** | **~46,1 l** |

- Der Tank war nie bei 48 l. „Voll“ streut ±1 l (Abschalten der Zapfpistole, Einfüllstutzen); 26.10. knapp, 04.11.
  reichlich. Deckt sich mit dem Geber vor dem Tanken (26.10. 9,2 + 34,86 = 44,1 l; 04.11. 9,8 + 36,14 = 45,9 l).
- Intervall G damit: Start ~44,1, Ende ~9,8 → ~34,3 l verbraucht; Zähler 33,42 + ODO-Lücke 0,3 = 33,7 l. Rest
  ~0,6 l (1,7 %) = die Skalenfrage 4913/4985. Die 47,7 l kamen aus dem festen 45-l-Anker an beiden Enden.
- Pro Tankfüllung je km: G 479 km/36,14 l = 7,54 l/100 km (Säule) gegen 7,04 (Zähler); ±1 l Füllung sind ~15 km
  Reichweite, im Alltag nicht zu merken.
- Möglicher Ausbau (nicht umgesetzt): Den Moment, in dem der Geber die Sättigung verlässt, als zweiten Anker
  (~42,6 l) nutzen; korrigiert die Füllstreuung nach ~1,5–3,5 l Verbrauch.

## Sättigungsende als zweiter Anker, Startabgleich ab 5 l (04.11.2026)

**Umsetzung des Befunds „Wie voll war voll?“ (Nutzerwunsch: in `fuel_state.json` einbauen).**
- `FuelEstimator`: Nach dem Volltanken `await_desat`. Liegt der Median der letzten 120 s (≥ 96 s Daten) zwischen roh
  33,9 und 35,9, gilt `FUEL_DESAT_L` = 42,6 l (= 3,0 + 1,10 · 36,0). Tiefer zählt nicht (Schwappen/Steigung). Ist der
  Zähler schon > 2,5 l darunter, wird das Warten aufgegeben; eine Korrektur > 2,5 l wird verworfen.
- `await_desat` steht in `fuel_state.json` und im Tankbuch-`start` (das Sättigungsende kommt oft erst im nächsten
  Log, 04.11. nach 3,45 l in `_152230`); die Sim übernimmt es. Tankbuch-Ereignis `anchor`.
- `FUEL_RESYNC_L` 4 → 5 l: Mit Anker lag 29.10. `_103615` 4,1 l unter dem Geber und 30.10. `_162447` 4,7 l darüber,
  beides Parken am Hang. Mit 5 l verschwinden auch die Hin-und-zurück-Paare 17.09. und 26.09.; 6 l ändert nichts mehr.
  Übrig: 17.09. `_084511` −7,7 l (No-RTC-Tag, evtl. Fahrt ohne Pi).
- Nachberechnung (230 Einträge, auf dem Pi ersetzt). Anker je Tankstopp: 26.09. +0,2, 27.09. −0,4, 04.10. +0,6,
  10.10. +0,1, 26.10. −0,9, 04.11. +1,1 l (16.09.: Geber sprang über Nacht unter das Band, aufgegeben).
- **`fuel_state.json` auf dem Pi: 41,42 l** (vorher 40,37), `await_desat` false, Backend neu gestartet. Die Sim von
  `_152230` startet mit 42,74 l und springt nach ~1,2 l auf 42,6 l, wie es live gewesen wäre.

## Dash: Blinker in der TPMS-Autozeichnung (04.11.2026)

**Wunsch (Nutzer):** Blinker in der Autozeichnung der TPMS-Kachel gelb blinken lassen.
- Quelle `Turn` auf 0x09A (0 Off, 1 L, 2 R, 3 LR): Das ist der Lampenzustand selbst, er geht im Blinktakt an und
  aus (Log `09-12_120952`: 0,35 s an / 0,35 s aus, 12 Frames/s). Das Dash spiegelt ihn ohne eigenen Takt, Warnblinker
  und Notbremssignal (LR) leuchten beidseitig. Älter als 0,5 s = aus. 0x09A lief schon durch den Backend-Filter.
- Leuchtflächen in Pixeln der `mx5_top_view.png` (linke Seite, rechts gespiegelt): Scheinwerfer-Außenkante,
  Seitenblinker auf dem vorderen Kotflügel (Oval bei y≈410), runde Rückleuchte; je ein breiter Schein (35 %) und ein
  satter Kern in Bernstein.
- Fallstrick: `bind(pos=…)` am Bild feuerte nur vor dem endgültigen Layout, die Lampen lagen ~450 px zu tief.
  Platziert wird jetzt bei jedem `set_turn`, sobald sich die Geometrie ändert.
- Nebenbefund: `test_sim_loop_replays_whole_log_until_stopped` scheitert auf dem Pi gelegentlich auch mit dem
  unveränderten Stand („Prozessgruppe lebt nach stop() noch“), vermutlich Timing unter Last (laufende Sim).

## Dash: Licht, Bremse und Lichtkegel in der Autozeichnung (04.11.2026)

**Wunsch (Nutzer, mit Skizze):** Licht und Bremslicht in der TPMS-Zeichnung, Lichtschein in Draufsicht (PhotoCraft).
- Positionen nach der Skizze (Maßstab 0,72 auf `mx5_top_view.png` umgerechnet): weißer Punkt (176, 120) innen am
  Scheinwerfer, roter Punkt (240, 1265) hinten innen; Blinker unverändert (Skizze davor).
- `0x09A Headlight` je Log gegen die Tageszeit: `1` nur mittags (Tagfahrlicht), `TNS_Lo` morgens/abends (Abblend),
  `TNS` kurz beim Umschalten, `Off` bei Zündung an, `Hi` 152 Frames am 02.11. abends (Fernlicht), `9` zweimal am
  02.11. morgens (Lichthupe zum Tagfahrlicht). Bit 3 = Fernlicht.
- Bremslicht aus `BrakeSwitch_PCM` (0x167 Bit 19, ~50 Hz, gegen Bremsdruck geprüft). `BrakeLamp` auf 0x43E käme nur
  mit ~2 Hz (4965 gegen 121563 Frames in `11-04_152230`).
- Kegel mit PhotoCraft (Lasso mit 22–26 px Weichzeichnung, radialer Verlauf warmweiß → transparent, Gauß 6–7 px):
  Abblendlicht 400×600 asymmetrisch für Rechtsverkehr (rechts länger), Fernlicht 400×900 symmetrisch. Ebenen in
  `~/Bilder/PhotoCraft/headlight_beam_{low,high}.pcraft`, PNGs in `scripts/`. Beide Scheinwerfer nutzen denselben
  (nicht gespiegelten) Kegel. Pfad über `realpath`, weil `dash_gui.py` auf dem Pi ein Symlink in `canlogs/` ist.
- Zustände: Tagfahrlicht = weißer Punkt; Stand-/Abblendlicht = Punkt + Rücklicht 50 % (+ Abblendkegel); Fernlicht =
  beide Kegel; Bremse = Rücklicht voll. Blinker laufen über dieselbe Lampengruppen-Logik (`set_lamps`).
- Auto in der Kachel 0,92 → 0,8 hoch und etwas tiefer, damit die Kegel unter „TPMS“ enden.
- Nachtrag (zweite Skizze): Tagfahrlicht ist ein eigener kleiner Punkt (209, 107) innen neben dem Scheinwerfer.
  `1`/`9` = nur dieser Punkt; Stand-/Abblend-/Fernlicht = Punkt gedimmt (Positionslicht), Scheinwerferpunkt (176, 120)
  nur bei Abblend/Fern.
- Nachtrag (Detailfoto Front/Heck): Tagfahrlicht als LED-Lichtleiter-Streifen innen (durch den Skizzenpunkt), kühles
  Weiß; Projektorlinse als großer heller Kreis mit bläulich-weißem Schein; Blinker vorn als Bernstein-Klammer am
  äußeren Scheinwerferende; Rücklicht als roter Leuchtring mit dunkler Mitte (neue Form `ring`: Durchmesser fest,
  der Schein wächst nur in der Strichstärke).
- Nachtrag (Vogelperspektive, Hinweis des Nutzers): Von oben sieht man weder die runde Projektorlinse noch den
  Leuchtring. Leuchten jetzt als PhotoCraft-Overlays (`scripts/lamps/`, Ebenen `~/Bilder/PhotoCraft/top_*.pcraft`):
  leuchtender Glassaum genau auf der Außenkontur (per Flood-Fill aus der Zeichnung bestimmt) und Lichtschein nur
  außerhalb der Karosserie in Abstrahlrichtung (PhotoCraft-Auswahl „aussen“ per Zauberstab aus der Zeichnung,
  `select.loadSelection` über Dokumente hinweg). Leinwand mit 60 px Rand, damit der Schein vor Nase/Heck nicht
  abgeschnitten wird. Blinker nur links gemalt, rechts in Kivy gespiegelt (nur u der `tex_coords` umdrehen, Kivy-
  Bildtexturen sind schon vertikal gedreht). Kegel-Ursprung an die Frontkante (176, 80) verlegt.
  PhotoCraft-Fallstrick: `doc_select`/`index` gehen im GUI-Modus nicht, Dokument per `document.activate` wechseln.
- Nachtrag (Nutzer: rechter Front-/Seitenblinker sitzen nicht perfekt): Die Zeichnung ist nicht symmetrisch, rechts
  liegt die Frontkontur an der Blinkerecke ~4 px höher (Projektor/Lichtleiter 1–3 px, Heck 0–2 px), das rechte
  Seitenblinker-Oval beginnt 4 px höher (Linienpixel y 382 statt 386). Gespiegelt saß der rechte Blinker darum neben
  der Kante. Jetzt beide Seiten einzeln gemalt: jeder linke Pinselpunkt auf die echte rechte Kontur übertragen (Front/
  Heck gleicher Abstand zur Kante an gespiegeltem x, Flanke gleicher Abstand zur Seitenkontur bei y − 4). Eigenes
  `turn_right.png`, keine Spiegelung mehr in Kivy.

## Dash: mitlenkende Vorderräder in der TPMS-Zeichnung (04.11.2026)

**Wunsch (Nutzer, Variante 2 von 4 Vorschlägen).**
- Lenkradwinkel `Steering_Wheel_Absolute_Angle` (0x082), Vorzeichen gegen den Blinker geprüft (15 Logs): mit `TURN_SW`
  L lagen die Lenkwinkel > 60° bei +117 … +432°, mit R bei −99 … −185° → positiv = links. Median 0° (zentriert).
- Geometrie in Zeichnungspixeln (0,328 px/mm aus 3915 mm Länge): Reifen 195/50 R16 = 64 × 197, Vorderachse y 285
  (breiteste Stelle der Kotflügel, Spec-Überhang 765 mm ergäbe 275), Hinterachse y 1000, Spur 1495/1505 mm = ±245 px.
  Geradeaus liegt der Reifen 26 px unter der Karosseriekante; ohne Überhöhung erst ab ~16° Rad (~255° Lenkrad) sichtbar.
- Darstellung: Reifen voll → Karosseriefläche in Kachelfarbe (`lamps/body.png`, Flood-Fill aus der Zeichnung) →
  Reifen nochmal mit 30 % („verdeckte Kanten“) → Linienzeichnung. Vorderräder drehen um ihre Mitte mit
  Lenkrad/15,5 × 3, begrenzt auf ±40°; Hinterräder fest. Reifen- und Karosseriebild mit PIL (PhotoCraft war
  geschlossen worden; reine Geometrie ohne Lichteffekte).

## Traktionseingriffe: Stand über alle Logs, Anzeige im Dash (04.11.2026)

- `TCS_Active_maybe` (0x211 Bit 40) in allen Logs: **53 Episoden** (0,02–1,6 s), seit den Winterreifen (01.10.)
  deutlich häufiger (26.09.: 6). Bei den meisten liegt die Hinterachse 5–9 km/h vor der Vorderachse (max. 17,5 km/h
  am 16.09.). Umgekehrt war nur gut ein Viertel aller 0,1-s-Schritte mit > 4 km/h Hinterachs-Vorsprung (v > 10 km/h)
  mit Eingriff: Geradeaus-Schlupf wird toleriert, eingegriffen wird bei Schlupf plus Querdynamik (wie 26.09. gefunden).
  Einzelne Pulse ohne nennenswerten Schlupf (0,3 km/h, 0,02–0,1 s am 17.09. und 04.11.) eher Stabilitätsregelung.
- Dash: Bei Eingriff leuchten die Hinterräder in der TPMS-Zeichnung orange (`lamps/tcs.png`, PIL), 1 s gehalten
  (`TCS_HOLD_S`), weil viele Eingriffe nur 0,02–0,1 s dauern.

## Radzuordnung 0x215 und Schlupf ohne Regeleingriff (04.11.2026)

- **`WheelSpeed_1-4` (0x215) = VL, VR, HL, HR**, aus der Kurvengeometrie (20 Logs, |Lenkrad| > 150°, 12–40 km/h):
  in Linkskurven 2 und 4 (rechts außen) +9,1/+6,5 %, 1 und 3 −7,1/−8,5 %; in Rechtskurven spiegelbildlich; auf jeder
  Seite das Vorderrad weiter außen (größerer Bogen). Bisher nur angenommen (`can_traction_circle.py`: „nicht zugeordnet“).
- Hinterachse/Vorderachse geradeaus (|Lenkrad| < 15°, v > 40): 1,0001–1,0029 je Log (Median 1,001), also < 0,3 km/h
  bei 100 km/h; fester Faktor genügt.
- Schlupf = Hinterachse − 1,001 · Vorderachse > 3 km/h für ≥ 0,3 s bei v_vorn > 10 km/h: **44 Ereignisse, 15 mit
  TCS-Eingriff (±0,5 s), 29 ohne.** Mit Eingriff: Median 6,8 km/h, Lenkrad bis 168°, 0,8 s. Ohne: 5,0 km/h, 49°,
  0,4 s. Größte ohne Eingriff: Anfahren (vorn 6 km/h, hinten bis 31 km/h; 28.10., 02.11., 15.09.) und Volllast-Züge
  um 57 km/h (01.10., 02.11., bis 19 km/h), Bremsdruck < 4 bar, Moment 75–90 %. Nicht geprüft: 13 km/h bei 412° Lenkrad
  (28.10.), einzelne > 20 km/h-Spitzen könnten Einkuppeln beim Schalten sein.
- Dash: Schlupf ohne Eingriff → Hinterräder gelb (`lamps/slip.png`), Eingriff → orange hat Vorrang; je 1 s gehalten.
  `can_backend.py` lässt 0x215 jetzt durch.

## Sim-Liste zeigt auch ungepackte Logs (06.11.2026)

- Gemeldet: In der Sim-Auswahl fehlten die fünf Fahrten vom 05.11. Sie lagen noch als rohe `candump-*.log` (49–323 MB)
  auf dem Stick. Der Pi war nach der letzten Fahrt (17:40) gleich aus, und `canlogs-pack.timer` läuft erst 10 min
  nach dem nächsten Boot. `SimController.list_logs()` las nur `*.log.gz`.
- Jetzt zählen auch `.log`. Gibt es kurz beides (die `.gz` ist fertig, die Rohdatei noch nicht gelöscht), gewinnt die
  `.gz`; `.gz.tmp` vom laufenden Packen bleibt draußen. Die Sim-Schleife nimmt `zcat -f` (liest auch Ungepacktes)
  und weicht auf `<pfad>.gz` aus, wenn der Packdienst die Rohdatei während der Simulation ersetzt hat. Die
  MB-Angabe ungepackter Logs ist die Rohgröße, etwa 8× die der `.gz`.
- Nachtrag: Beim Packen ändert sich die MB-Zahl im Listentext. Eine gewählte ältere Fahrt sprang dadurch auf die
  neueste zurück. `_refresh_sim_logs()` nimmt die Auswahl jetzt über Datum und Uhrzeit mit.

## Pi: Mono-Quelle entfernt, apt-Updates, Kernel 6.12.115 (06.11.2026)

- `apt update` meldete das Mono-Repo: kein arm64 und Schlüssel im alten `trusted.gpg`. Mono selbst kommt aus Debian
  Bookworm und bleibt installiert. `mono-official-stable.list` und `/etc/apt/trusted.gpg` (einziger Schlüssel: Xamarin)
  sind in SD-Basis und Overlay gelöscht.
- 84 Updates + 6 neue Pakete nach dem Rezept vom 30.09. in die SD-Basis gespielt (`--force-confold`, 7,5 min, nichts
  entfernt). In der Basis steht danach 0 offen. `initramfs8` und `kernel8.img` sind bitgleich zu 6.12.115, beide
  initramfs enthalten overlayroot. Sicherung als `*.6.12.109` auf `/boot/firmware`.
- Das Overlay zeigt bis zum Neustart weiter 84 offene Updates, seine `dpkg/status` weicht von der Basis ab.
- `/media/root-ro` blieb danach `rw`, `remount,ro` scheitert mit EBUSY: Das python3 von `can_backend`/`dash_gui` hält
  das ersetzte `/usr/bin/python3.11` offen (`lsof +L1`), ext4 lässt dann kein ro zu. Das erklärt vermutlich auch den
  Fund vom 26.09. teilweise (dort kein Halter gefunden, aber ohne `+L1`). Der Neustart behebt es.
- Stand beim Eintrag: Neustart steht aus, 6.12.115 ist noch nicht gebootet.

## Handy-GPS per Bluetooth auf dem Pi: Phase 0 (06.11.2026)

Konzept in [`plans/gps-bluetooth-plan.md`](../plans/gps-bluetooth-plan.md). OnePlus Nord CE5 mit GPS NMEA Tether (Bluetooth
Classic SPP), der Pi baut die Verbindung auf. Noch kein Logger-Code, Messung mit Einmal-Skripten über Python-RFCOMM-Sockets.
- Pairing vom Pi aus. Das `NoInputNoOutput`-Agent ließ sich neben dem Standard-Agent von `bluetoothctl` nicht registrieren,
  der Pi fragt dann selbst nach dem Code. Ergebnis: authentifizierter Schlüssel (`Type=8`).
- Der Schlüssel liegt erst nach dem Kopieren in die Basisschicht dauerhaft (`SETUP.md`, „Handy-GPS“); der Neustart-Test steht aus.
- Der Dienst heißt „GPS NMEA Tether“. `sdptool browse` zeigt ihn nicht, weil er nicht in der öffentlichen Browse-Gruppe steht;
  `sdptool search --bdaddr <mac> 0x1101` findet ihn.
- **Ohne Fix keine Daten:** Die Verbindung steht, es kommt aber nichts (erste Versuche: 3 s Timeout, einmal Reset durch die App).
- **Kanal wechselt:** Nach jeder Trennung lauscht die App auf neuer Nummer, gesehen 9, 10, 11, 13, 14, 15. Direkt nach einer Trennung
  meldet SDP noch den alten Kanal, dort kommt `Connection reset`/`refused`. Danach ist der Dienst etwa 24 s weg, in Summe
  rund 30 s bis zur nächsten Verbindung. Was am Ende des Bereichs (30) passiert, ist offen.
- Messung stehend am Haus, Bildschirm aus, 60,8 s: 1460 Zeilen, alle Prüfsummen gültig, 1,48 kB/s. RMC 0,99/s mit 60 verschiedenen
  Zeitstempeln, alle `.000`, Empfangsabstand Median 1000 ms, max 1219 ms. **Trotz App-Einstellung 5 Hz also 1 Hz.** Die Sätze
  (GN-Talker, GSV mit Signalstärke) sehen nach Chip-Rohdaten aus; ob der Chip mehr kann, klärt das nicht.
- Inhalt: GGA, RMC, VTG, GSA, GSV für GPS/GLONASS/Galileo/BeiDou, 16–21 genutzte Satelliten, HDOP ab 0,61, kein GST
  (also keine Genauigkeit in Metern). Geoid-Abstand 44,7 m in GGA, bestätigt die nötige Höhenkorrektur gegenüber den GPX
  („Altitudes = Raw“). Höhe anfangs 144,6 m, bei gutem Fix 59,8 m. Im Stand bleibt die Position völlig konstant.
- `bbq.service` lief währenddessen und suchte alle 20 s nach dem ausgeschalteten Thermometer, ohne Wirkung auf die Daten.
  Mit verbundenem Thermometer ist das noch nicht getestet.
- Das Dash-Feld `GPS  -- (kein Empfaenger)` wird Teil von Phase 1, Zustände im Plan.
- **Neustart-Test bestanden (12:36):** Pi nach 42 s erreichbar, jetzt Kernel 6.12.115, `/media/root-ro` wieder `ro`, `dpkg --audit` leer,
  keine fehlgeschlagenen Units, `can_backend`/`dash_gui`/`bbq.service` laufen. Das Handy ist ohne neues Pairing gekoppelt, die Verbindung
  steht nach 2 s (Kanal 16). 30,6 s: 778 Zeilen, alle Prüfsummen gültig, RMC 1,01/s, Empfangsabstand max 1195 ms, 19–26 Satelliten, HDOP ab 0,51.
  Der App-Dienst überlebt den Neustart des Pi ohne Eingriff am Handy. Damit ist auch der Neustart aus dem Mono-Eintrag oben erledigt.

## Handy-GPS per Bluetooth: Phase 1, Logger und Dash-Feld (06.11.2026)

`gps_logger.py` als `gps-logger.service`, Rohdaten in `canlogs/gps-*.nmea`, Zustand über `/tmp/mx5_gps_status.json` im Dash-Feld
(`gps_status()`). Noch nicht im Datalake, das ist Phase 2. Stand auf dem Pi: `ef8122e`.
- **Fehler 1, gefunden im Standort-Test:** Bei ausgeschaltetem Standort sendet die App alle 5 s denselben Fix erneut, RMC-Status `A`,
  GGA-Qualität 1 (siebenmal GPS-Zeit 12:29:34). Die erste Fassung wertete jede gültige Zeile als Lebenszeichen, das Feld sprang
  zwischen grün und gelb. Jetzt ist nur ein GGA mit neuer GPS-Zeit frisch. Das Rohlog behält die Wiederholungen, **beim Einlesen in
  Phase 2 müssen sie wegfallen.**
- **Fehler 2, gefunden im Kanal-Test:** Der 1-s-Schreibtakt der Statusdatei lief gegen die 1-Hz-Daten, ein Schreibvorgang fiel
  gelegentlich aus (Datei 1,93 s alt, Fix 3,008 s alt, Schwelle 3 s). Folge: kurzes „kein Fix“ im Dash, einmal im Standort-Test und zweimal
  in 17 Minuten Kanal-Test. Jetzt wird nach jedem Paket geschrieben. Dauertest danach: 719 Proben in 3 min, kein Abfall von grün, Fix
  höchstens 1,14 s alt, Datei höchstens 0,99 s.
- **Trennungen, alle ohne Eingriff am Pi:** Bluetooth am Handy aus und an 30 s, App beendet und neu gestartet 25 s, `bluetoothctl disconnect`
  42–44 s (Wartezeit `NO_SERVICE_RETRY_S` = 15 s). Kanal: 16 Runden von 13 bis 30, danach weiter bei 2. Nach einem Bluetooth-Neustart am
  Handy fängt die Nummer auch tiefer an (17 auf 7). Das Kanal-Ende ist damit kein Risiko.
- **Dash:** Grün, gelb `kein Fix`, gelb bei HDOP 7,8 und rot `keine Verbindung` auf dem echten Display per Screenshot gesehen, in der
  Simulation. Die Fußzeile gibt es nur im Fahrt-Screen. Kosten: Datei lesen und parsen 75 µs bei 4 Hz, Logger 0,4 % CPU. Die Dash-Latenz
  selbst ist nicht neu gemessen.
- **Neustart:** Der Dienst startet aus der Basisschicht von selbst. Der erste Versuch fand 2 s nach dem Start keinen Dienst, 18 s später stand
  die Verbindung. `/media/root-ro` blieb `ro`.
- **Falle beim Einrichten:** Neue Dateien der Basisschicht sieht das laufende Overlay erst nach dem Neustart, also zusätzlich live installieren
  (`SETUP.md`).
- **Falle `pkill -f`:** Das Muster passt auch auf die eigene SSH-Befehlszeile und beendet die eigene Shell. `[p]ython3 ...` schreiben.
- Offen für Phase 2: ganze Fahrt mit gesperrtem OnePlus, Qualität bei Bewegung, Einlesen, Abholen der `.nmea`, Parallelbetrieb mit
  verbundenem Thermometer. Die drei `gps-2026-11-06_*.nmea` auf dem Stick sind Testdaten vom Stand am Haus.

## Handy-GPS: Logger erkannte Funkabriss nicht, Dash blieb auf "kein Fix" (2026-11-06)

**Beobachtung (Testfahrt):** Nach dem Aussteigen mit dem Handy und der Rückkehr zeigte das Dash im zweiten Log dauerhaft gelb
`GPS  kein Fix`, die App aber einen Fix. Im Rohlog keine einzige Zeile mehr: letzte GPS-Zeile 14:59:31, 35 s nach dem Ende des
ersten CAN-Logs (14:58:56), danach nichts bis zum Pi-Neustart um 15:09. Das Journal ist flüchtig und war damit weg.

**Reproduziert (15:36–15:43):** CAN-Log endet 15:37:32, letzte GPS-Zeile 15:37:48, zweites CAN-Log 15:39:07–15:39:46. Zustand danach,
Pi lief durch, Handy wieder in Reichweite:

| Prüfung | Ergebnis |
|---|---|
| Statusdatei | `connected: true`, Datei frisch, letzter Fix 224 s alt |
| Journal | keine Meldung einer Trennung |
| `hcitool con`, `bluetoothctl info` | keine Verbindung |
| `/sys/kernel/debug/bluetooth/rfcomm` | Socket auf Kanal 16 in Zustand 9 (`BT_CLOSED`) |
| `sdptool search` | App lauscht bereits auf Kanal 18 |
| CPU des Loggers | 87,5 % (sonst rund 0,4 %) |
| `strace` | `ppoll` → `revents=POLLHUP`, `recvfrom` → `EAGAIN`, in Schleife |

**Ursache:** Bei einem Funkabriss schließt der Kernel den RFCOMM-Socket, ohne dass `recv()` einen Fehler oder ein Ende meldet. Pythons
`recv()` mit Timeout wertet `EAGAIN` nach dem Poll als Fehlalarm, wiederholt bis zum Timeout und wirft `socket.timeout`. Für `read_session()`
sah das aus wie „gerade keine Daten“, also wie der bekannte Fall ohne Fix. Der Logger hat nie neu verbunden. Dass das Handy dabei den
Abriss selbst bemerkt und auf einen neuen Kanal gewechselt ist, zeigt der Kanal 18.

Die Trennungen aus Phase 1 (Bluetooth aus, App-Neustart, `disconnect`) waren alle sauber und liefen über einen `recv()`-Fehler oder ein
Ende. Der echte Abgang aus der Reichweite war nicht getestet.

**Gegenprobe:** `systemctl restart gps-logger` um 15:43:13: verbunden auf Kanal 18 nach 1,5 s, Daten nach 2,2 s, 60 s später frischer Fix,
CPU 0 %. Die App sendet nach so einem Abriss also normal weiter, der Fehler lag allein im Logger.

**Fix:** `link_lost()` in `gps_logger.py` fragt nach jedem Empfangs-Timeout per `poll()` mit leerer Ereignismaske nach `POLLHUP`/`POLLERR`.
Gepufferte Daten gehen nicht verloren, denn solange welche da sind, kommt kein Timeout. Ein Watchdog „30 s keine Daten → neu verbinden“ ist damit
nicht nötig und bliebe auch beim Warten auf den Fix störend. Regressionstest mit echtem Deskriptor (`socketpair`), schlägt ohne Fix fehl.
Am echten Funkabriss noch nicht geprüft.

### Nachtrag: Fix `16e8cf4` am echten Funkabriss bestanden (2026-11-06)

Mit dem Handy aus der Reichweite gegangen und zurück, Pi lief durch, kein Eingriff:

| Zeit | Ereignis |
|---|---|
| 15:51:00 | letzte Daten |
| 15:51:06 | `Funkverbindung verloren`, 5,6 s später, Status `connected: false`, kein Socket mehr im Kernel, CPU 0 % |
| 15:52:13, 15:54:07, 15:56:00 | je `verbunden auf Kanal 21/22/23`, nach 6,5/6,3/5,5 s wieder verloren, keine Daten |
| 15:56:44 | `verbunden auf Kanal 24`, Daten fließen, Fix frisch, bleibt stabil |

Die drei kurzen Verbindungen lagen vor der Meldung „bin zurück“ (spätestens 15:56:30), die genaue Ankunftszeit fehlt. Der Fahrer hält für möglich, dass das Handy da nicht weit genug weg war. Vermutung: Rand der Reichweite, ein Verbindungsaufbau gelingt, danach reißt der Funkkontakt ab und die
Verbindung fällt nach dem Supervision-Timeout (gut 5 s, passt zu den 5,6 s oben). Nicht belegt, der btmon-Mitschnitt begann erst nach 15:56:44. Sie kosten
nichts: Es geht keine Zeile verloren, nur die Lücke selbst bleibt. Wiederkehr beim Pi unter 1 min. Noch offen: Verhalten während einer ganzen Fahrt.

## Handy-GPS Phase 2: Abholen, Einlesen und Zuordnung der `.nmea` (2026-11-06)

**Gebaut:** `sync_gps_logs_from_pi()` holt neue oder gewachsene `gps-*.nmea` (Größenvergleich, auch laufende Dateien, das Rohlog wird nur angehängt). `gps_logger.read_fixes()`
liest das Rohlog: Prüfsumme, nur Status `A`, jede GPS-Zeit einmal, Knoten → km/h. `ingest_nmea()` schreibt dieselben vier Kanäle wie die GPX. `_find_matching_gpx()` nimmt
weiter zuerst eine GPX, sonst das Rohlog mit den meisten Fixes in der Zeit des Logs (nicht die Überlappung, das Handy kann mitten im Rohlog lange weg sein). In
`can_gps_pairs.json` steht dann der `.nmea`-Name, die Dateiendung entscheidet in `_build_can_target()` über den Leser.

**Geprüft am echten Pi, in einem Testordner:** Lauf 1 holt 8 Dateien, Lauf 2 keine. `candump-2026-11-06_145524` → `gps-2026-11-06_145515.nmea`, `_150333` → keine Zuordnung (dort keine
Fixes, das Rohlog endet 14:59:31). Im Rohlog `_125837` fallen 7 von 2.322 RMC als Wiederholung oder ungültig weg. Der echte Datalake und `data/can/` sind noch nicht berührt.

**Höhe:** GPX ist tatsächlich auf das Ellipsoid bezogen. An denselben Orten (30-m-Raster, 15.035 GPX-Punkte aus 9 Tracks) liegt die GPX im Median 49,1 m über der GGA-Höhe, der
Geoid-Abstand beträgt 44,7 m. Die Tracks streuen von 41 bis 58 m. `read_fixes()` liefert deshalb GGA-Höhe + Geoid-Abstand.

**GPX als Referenz fehlt:** Neueste GPX im Drive vom 04.10., 38 CAN-Logs seither ohne GPS. Für die `.nmea` gibt es derzeit also keinen GPX-Vergleich.

**Zeit, gegen `VehicleSpeed` im einzigen Fahrtstück (`_145524`, 212 s, bis 42 km/h, Stadtverkehr):**

| Messung | Ergebnis |
|---|---|
| Empfang minus GPS-Zeit, Pi mit NTP (7 Rohlogs) | Median +0,19 bis +0,31 s, das ist die Bluetooth-Latenz |
| Empfang minus GPS-Zeit, Testfahrt auf RTC | Median −0,29 s, die Pi-Uhr ging also rund 0,5 s nach |
| Bester Versatz RMC-Tempo gegen CAN | −4,25 bis −4,75 s, r 0,962 (ohne Versatz 0,923), Minimum flach |
| Bester Versatz Positionstempo gegen CAN | −2,75 bis −3,25 s, r 0,954 (ohne Versatz 0,916) |
| Anhalten (10-km/h-Kante) | CAN 192,1 s, Position 193,3 s, RMC 194,8 s |
| Anfahren (10-km/h-Kante) | CAN 42,1 s, Position 44,3 s, RMC 53,8 s |

Das RMC-Tempo läuft also dem Positionstempo nach und bleibt beim Anfahren lange zu niedrig, vermutlich ein Filter und eine Totzone im Handy. Der Grund für den Rest des Versatzes ist offen.
Bewusst nicht korrigiert: Zeitachse bleibt die GPS-Zeit. Für Versätze je Log gibt es `can_clock_offsets.json`. Der Verlauf passt, aber das Stück taugt nicht für die 2,9 %: CAN/GPS bei
bestem Versatz 1,05, in diesem Tempo und mit dieser Dauer nicht aussagekräftig. Offen bis zur Fahrt am 09.11.


## Handy-GPS: drei Fahrten am 07.11., Handy-Lage entscheidet, 2,9 % bestätigt (2026-11-07)

Drei längere Fahrten, zusammen 104 min, bis 181 km/h. Das ersetzt die für den 09.11. geplante Prüfung. Handy in der Mittelkonsole, in der
dritten Fahrt um 13:09:04 aufs Armaturenbrett hinter das Mazda-Display gelegt (nach oben nur die Frontscheibe). Das ergibt einen direkten
Vergleich in derselben Fahrt. Journal nur vom letzten Boot erhalten: `data/pi-journal/journal-boot-2026-11-07_125703.txt`.

**Bluetooth hielt durch.** Je Fahrt ein Rohlog, längste Empfangslücke 10,4 s, eine Wiederverbindung bräuchte 25–45 s. Der Dienst verband beim
Boot nach 3 s. Das Journal der dritten Fahrt zeigt nur das Ende um 13:39:20 (`Connection reset by peer`, nach dem Fahrtende um 13:39:01).

| Dritte Fahrt | Konsole (703 s) | Armaturenbrett (1816 s) |
|---|---|---|
| Fixe je Sekunde | 94,6 % | 100,0 % |
| Satelliten (Median) | 9 | 31 |
| HDOP (Median), Anteil über 2 | 1,42, 26,7 % | 0,50, 0,0 % |
| RMC-Tempo gegen `0x202`: bester Versatz, r | −3,25 s, 0,930 | −0,5 s, 0,9997 |
| Sprünge im Positionstempo über 30 km/h | 3 | 4, alle in den ersten 4 s nach dem Umlegen |

Die Fahrten 1 und 2 (Konsole) hatten Ausfälle bis 55 s und 37 s, Abdeckung 93,0 und 97,5 %, Versatz je −1,75 s. Das lange Nachlaufen des
RMC-Tempos vom 06.11. ist also vor allem Empfang, kein festes Verhalten des Handys. Die Lage am 06.11. ist nicht festgehalten.

**Versatz:** Die −0,5 s auf dem Armaturenbrett erklärt schon die Pi-Uhr. Empfang minus GPS-Zeit lag dort bei −0,26 s, bei rund +0,25 s Bluetooth-Latenz
geht die Uhr also rund 0,5 s nach. Mit gutem Empfang läuft das RMC-Tempo dem CAN-Tempo innerhalb der Auflösung von 0,25 s nicht nach, auch
bei 100–180 km/h. Der Uhrversatz ist je Boot anders und in der Fahrt fast fest: Empfang minus GPS −0,12 / −0,39 / −0,26 s. Vermutung, nicht
geprüft: Die RTC liefert beim Boot nur ganze Sekunden. Nicht korrigiert, 0,5 s sind bei 180 km/h 25 m.

**2,9 % bestätigt.** `0x202` gegen RMC, nur Armaturenbrett, stationäre Stücke (±3 s unter 2 km/h Änderung, über 20 km/h), n = 332:

| km/h (GPS) | n | CAN/GPS (Median) | CAN − GPS |
|---|---|---|---|
| 20–50 | 66 | 1,0324 | +1,2 km/h |
| 50–80 | 164 | 1,0318 | +1,8 km/h |
| 110–140 | 43 | 1,0285 | +3,4 km/h |
| 140–200 | 57 | 1,0252 | +3,7 km/h |
| alle | 332 | 1,0286 | |

Das passt zu den alten 2,9 % (GPS/VS 0,971, also 1,030, 70 dlg-Logs). Bemerkenswert: Die alten Logs fuhren auf den NS-R2. Der Winterreifen ist nominell
0,9 % größer (205/40 R17 596 mm, 195/50 R16 601 mm), bei einem radbasierten Signal wären also rund 2,0 % zu erwarten. Gemessen ist das nicht. Offen: echter Abrollumfang,
und ob die leichte Abnahme mit dem Tempo real ist. Eine Fahrt, ein Tag, 80–110 km/h fehlt im guten Teil.

**Schwache Fixe:** Status „gültig“ gibt es auch bei 3 Satelliten und HDOP 21 oder 99,99, die App schickt dann alle 5 s den alten Fix und danach
gesammelt die Sätze ohne Fix (Status V, `read_fixes()` verwirft sie). Ein HDOP-Filter hilft nicht: Von 38 Sprüngen über 30 km/h im
Positionstempo entfernt eine Schwelle von 5 nur 3 (bei 3,7 % weniger Fixen). Deshalb kein Filter gebaut. Die Dash-Schwelle 2,0 bleibt: Gerechnet aus den Rohlogs wäre sie in der Konsole 7–31 % der Zeit gelb gewesen, auf dem
Armaturenbrett nie, sie warnt also genau bei schlechter Lage.

**Korrektur Messung 06.11.:** `read_decoded(signals=["VehicleSpeed"])` liefert `0x202` und den Tachowert `0x25E` gemischt (derselbe Signalname), mein
Prüfskript hat beide durcheinander interpoliert. Neu nur mit `0x202`: RMC −4,0 bis −4,5 s (statt −4,25 bis −4,75), r 0,962 wie gehabt, Positionstempo unverändert,
CAN/GPS 1,056 statt 1,05. Am Befund ändert das nichts. `build_datalake.py` trennt beide korrekt.

**Bug behoben:** Das erste Log bekam keine Zuordnung. Es endet nach dem Stromverlust mit 2,7 MB Nullbytes,
`_can_log_span()` las nur die letzten 4 KB und kam auf 0 s Dauer. Jetzt nutzt es `_can_log_duration_s()` aus `build_datalake.py`, das die Nullbytes überspringt (die
doppelte Logik entfällt, Test ergänzt, schlug ohne Fix fehl). Danach von Hand `pair_late_gpx()` und `build_datalake.py`. Nur dieses eine Log war betroffen. Im Datalake
jetzt alle drei mit 2114 / 1406 / 2450 Fixen im CAN-Zeitraum, Höhe im Median 71–77 m. Nebenbei: Der erste Lauf wurde auf Wunsch abgebrochen, `pending_can_logs.json` hat
den zweiten sauber aufsetzen lassen.

## Dash zeigt die Editor-Simulation (2026-11-08)

Nutzerwunsch: Beim Play im Ideallinien-Editor sollen die Simulationsdaten auf dem Dash im Auto erscheinen. Was die
Simulation nicht rechnet, wird nicht dargestellt.

- **Weg:** Editor-Seite → `/api/dash` des Editor-Dienstes (höchstens alle 50 ms, eine Anfrage zugleich) → UDP an
  `car:51235` → `can_backend.py` (`editor_feed()`) → wie bisher Snapshot auf 127.0.0.1:51234 → `dash_gui.py`. Das Dash
  bleibt reiner Empfänger, das Backend entscheidet, welche Quelle gilt.
- **Inhalt:** `speed_kmh` (wahres Simulationstempo, wie im Editor, also nicht der um 2,9 % zu hohe Tacho), `rpm`,
  `gear`, `throttle_pct`, `brake_pct` (daraus Bremslicht), `steer_deg` (Ackermann-Anzeige des Editors, links positiv),
  `lap_t`. Nur diese Schlüssel kommen in den Snapshot, alle anderen Kacheln zeigen „–“, der Tank wird nicht aus
  dem alten Stand nachgeführt, VMAX gilt je Wiedergabe.
- **Sicherheit:** Mit echtem `can0` verwirft das Backend jede Editor-Nachricht, eine Fahrt kann also nicht
  überschrieben werden. Nur bekannte Größen als endliche Zahlen werden übernommen.
- **Geprüft (PC):** Test `test_editor_feed_replaces_can_values_only_while_fresh`; 60 Pakete vom Editor-Dienst kamen
  auf dem Pi an (Probe-Empfänger, 17/s); bei der Wiedergabe gingen in 9 s 147 Pakete raus, die Werte stimmten mit
  der Editor-Anzeige überein. Kivy-Tests und Anzeige auf dem Pi stehen bis zum Deploy aus.

## Limiter-Schwellen über alle Logs, Rampe je Gang (2026-11-08)

Nutzerfrage: Was wissen wir über die Höchstdrehzahl, lässt sich die Begrenzung über ~7000/min mitsimulieren?
Erinnerung an den Stand: Den Schaltblitz-Blau löst der ECU-Soft-Limiter aus (`_is_limiter_active`: >7000/min,
APP ≥ 99 %, Drosselklappe < 90). Kein Klopfen/keine Zündwinkelrücknahme als Ursache (`KnockRetard_CAN` im
Nahe-Null-Band), kein Drehzahlregler, kein Kraftstoff-Cut: das Moment (0x167) rampt auf ~0 und bleibt dort bis
zum Gaswegnehmen.

Neues Skript `scripts/ecu_limiter_events.py` (alle CAN-Logs, beide Reifensätze, Motorverhalten). Zug = APP ≥ 99 %
bis zum Schalten (Drehzahl > 150/min unter ihrem Maximum), Volllastniveau = Median bei 6000-6800/min (≥ 70 %).
Eingriff = Moment ≤ 80 % des Niveaus über 6900/min, Beginn = letzter Punkt davor mit ≥ 95 %. Ohne die Begrenzung auf
den Zug vor dem Schalten zählten Schaltungen mit durchgetretenem Gas als Eingriffe (Moment fällt, Drehzahl fällt).

**68 Vollgaszüge über 6900/min, 32 mit Eingriff:**

| Gang | n | Beginn Median | Spanne | ohne Eingriff höchstens |
|---|---:|---:|---|---:|
| 1 | 3 | 7303 | 7123-7486 | 7451 |
| 2 | 11 | 7377 | 7200-7409 | 7402 |
| 3 | 12 | 7146 | 7127-7158 | 7213 |
| 4 | 6 | 7194 | 7183-7211 | 7215 |
| 5 | 0 | – | – | 7088 |

Züge ohne Eingriff über der Schwelle liegen nur knapp darüber und kurz (der Fahrer schaltete, bevor das Moment unter
80 % fiel). Gang 3 und 4 sind eng, Gang 2 streut wie schon am 26.09.

**Rampe (Moment/Volllast über Drehzahl seit Beginn, Median):** Gang 3: 0,89 (0-20), 0,79 (40-60), 0,65 (80-100),
0,38 (100-130); Gang 4: 0,93, 0,69, 0,64. Also ~0,44 %/min. Gang 2: sofort 0,3, danach 0,23-0,3 (die Drehzahl steigt
dort kaum noch). Die Spitzen im 2. Gang liegen trotzdem bei 7400-7450/min, weil die ECU in der Zeit rampt.

**In der Simulation** (`spreewaldring_lap_simulation.py`, `LIMITER_*`, `limiter_factor()`): Faktor auf die
Antriebskraft, ab Beginn linear auf 0 über 30/min (Gang 1/2) bzw. 230/min (Gang 3-6); Gang 5/6 wie Gang 4 angenommen.
Die Momentuntergrenze beim Halten (5-30 %) fehlt. Ergebnis siehe `projekt-stand.md` (08.11.).

## Pi bootete morgens nur bis schwarzem Bildschirm, nichts aufgezeichnet (2026-11-18)

**Meldung des Nutzers:** Die Fahrt am Morgen des 18.11. hat nichts aufgezeichnet. Das Display war schwarz, nur der
Mauszeiger war zu sehen. Ein Doppelklick aufs Display führte zum Anmeldebildschirm des Systems. Am CANable leuchteten
rot und grün. Die Fahrt am Nachmittag (`candump-2026-11-18_155537`) lief normal.

**Befund per SSH (18.11., 18:16, Pi seit 17:48 an, ohne CANable, nur gelesen):**
- Das Journal ist seit 26.09. flüchtig. Der Morgen-Boot ist deshalb im Journal nicht mehr zu sehen.
- Auf dem Stick gibt es vom Morgen gar nichts: kein `clockstate-`, `ifstats-`, `candump-` oder `gps-*.nmea`, keine
  Zeile in `boot_timing.log`, im Tankbuch nichts zwischen 17.11. 17:37 und 18.11. 15:55. In `applogs/can_backend.log`
  steht keine Zeile zwischen 17.11. 23:44 und 18.11. 15:55.
- `respawn.sh` rotiert `dash_gui.log` beim ersten Start nach dem Boot (Datei > 5 MB). Das neue `dash_gui.log` beginnt mit
  dem Kivy-Start von 15:55. Am Morgen ist `respawn.sh` aus dem labwc-Autostart also gar nicht gelaufen.
- `can-logger.service` (`session_logger.py`) ist vom Desktop unabhängig. Er hat am Morgen ebenfalls nichts auf den
  Stick geschrieben.
- Der Stick ist jetzt sauber (`Filesystem state: clean`, letzte Prüfung 10.10.). Es gibt keine USB- oder ext4-Fehler im
  dmesg des jetzigen Boots, und `systemctl --failed` ist leer.
- Mount-Zähler des Sticks: 84. Seit dem Einbau gab es 82 Boots mit Dash-Start. Die Differenz von 2 lässt sich nicht
  zuordnen (Einrichtung am 10.10. plus vielleicht der Morgen-Boot), daher ist das kein Beweis.
- Am Vorabend lief der Pi bis 17.11. ~23:44 ohne CAN (`No such device`, Dash im Plugin ets2), danach endet er ohne
  Herunterfahren. Ein Stromverlust ohne Herunterfahren ist bei jeder Fahrt normal (keine USV).

**Wahrscheinlichste Ursache (nicht bewiesen):** Der Stick war am Morgen nicht unter `/home/pi/canlogs` eingehängt.
Das erklärt alles auf einmal: `respawn.sh` und `session_logger.py` liegen auf dem Stick (Symlinks ins `repo/`). Der
Autostart findet sie nicht, labwc zeigt also schwarzen Hintergrund mit Mauszeiger, und der Logger startet nicht.
`fstab` hat `nofail`, deshalb bootet der Pi trotzdem durch. Kommt der Stick später als das Geräte-Timeout (90 s), wird
er auch nicht mehr nachträglich eingehängt. Warum der Stick fehlte (nicht erkannt, kurzer Spannungseinbruch beim
Anlassen, langsamer Start bei Kälte), lässt sich ohne Journal nicht klären. Ein Hänger vor dem Autostart ist weniger
wahrscheinlich, weil der Mauszeiger zeigt, dass labwc lief.

**Lücke:** `can-logger.service` hat kein `RequiresMountsFor=/home/pi/canlogs` (`gps-logger.service` schon). Ohne Stick
ginge eine Aufzeichnung ins tmpfs-Overlay und wäre nach dem Ausschalten weg. Zur Diagnose fehlt jede Spur von einem
Boot ohne Stick.

**Vorschläge (nicht umgesetzt, Nutzerentscheid offen):**
1. Kleiner Boot-Check: Ist `/home/pi/canlogs` nach z.B. 60 s nicht eingehängt, zeigt der Pi eine gut sichtbare Meldung
   auf dem Display (statt schwarz) und versucht `mount /home/pi/canlogs` noch einmal.
2. `RequiresMountsFor=/home/pi/canlogs` auch für `can-logger.service`.
3. Für die nächste Diagnose `journalctl -b`, `lsusb` und `dmesg` eines Boots ohne Stick an einen Ort schreiben, der
   ohne Stick erreichbar ist (z.B. ein kleiner Ordner auf der SD-Karte über die Overlay-Basis).

Bis dahin hilft im Auto: Bleibt das Display schwarz mit Mauszeiger, den Pi einmal stromlos machen und neu starten.

### Umsetzung: Log-Stick-Prüfung beim Boot (2026-11-18, abends)

Auf Wunsch des Nutzers die Vorschläge 1–3 von oben gebaut. Details und Installation stehen in
`scripts/pi-config/SETUP.md` („Log-Stick-Prüfung beim Boot“).
- `canlogs-bootcheck.sh` und `.service` hängen einen fehlenden Stick bis 120 s lang nach und starten danach die
  Logger. Bleibt er weg, landet die Diagnose gepackt in `/media/root-ro/var/log/canlogs-bootcheck/` (SD-Basis).
- `canlogs-autostart.sh` ersetzt die beiden `respawn.sh`-Zeilen im labwc-Autostart. Es wartet auf den Stick und zeigt
  nach 60 s eine große Meldung „Log-Stick nicht gefunden“ statt eines schwarzen Bildschirms.
- `can-logger.service` hat jetzt `RequiresMountsFor=/home/pi/canlogs`.

**Getestet am Pi (zu Hause, ohne CANable):**
- Pfad ohne Stick über Umgebungsvariablen: Diagnose 45 kB. Remount der Basis rw/ro direkt (ohne chroot) klappt, die
  Basis ist danach wieder `ro`. Testordner wieder gelöscht.
- Meldung auf dem Display per `grim` geprüft. Mit Stick beendet sich der Check nach 10 ms.
- Nach der Installation neu gestartet: Stick eingehängt, Basis `ro`, Bootcheck `status=0`, can-logger mit
  `home-pi-canlogs.mount` in Requires/After, keine failed units. Dash-Erstframe 40,1 s, wie vorher.

**Nicht getestet:** ein echter Boot ohne Stick, und das Nachhängen eines spät erkannten Sticks im Auto. Den nächsten
Ausfall zeigt jetzt das Display an, die Ursache steht dann in der Diagnosedatei auf der SD.

## PCM-Bits vollständig zuordnen: Start (2026-11-22)

Nutzerauftrag: alle Bits der PCM-Botschaften zuordnen und verstehen, selbständig, der Pi arbeitet im Auto ohne
Kontakt, Auswertung und Rückfragen in der Aufgabe „process-new-mx5-logs“, Genauigkeit vor Tempo. Konzept, Beweisregeln
und Freigabestufen: [`plans/pcm-bits-plan.md`](../plans/pcm-bits-plan.md), Register:
[`plans/pcm-bits-hypotheses.json`](../plans/pcm-bits-hypotheses.json).

### Ausgangslage

`can_open_fields.py` mit der DBC vom 22.11. über 132 Logs: in den 24 Botschaften mit DBC-Absender `HS_PCM` ~326
variierende Bits ohne Signal (in ≥ 10 % der Logs), dazu ~15 Signale `_maybe`/`_related`. 0x040 kommt in keinem Log vor.

### A1: Welche Botschaften sendet das PCM wirklich? (Taktdrift)

**Methode** (`scripts/can_sender_clock.py`): Jedes Steuergerät taktet aus seinem Quarz. Je ID und 60-s-Fenster wird die
Periode gegen die Pi-Uhr per Regression geschätzt (Frame-Nummer je Fenster gezählt). Zwei IDs vergleicht das
Periodenverhältnis gegen den nächsten einfachen Bruch, die Pi-Uhr kürzt sich heraus. Gleicher Quarz → ~0 ppm in jedem
Log, fremder Quarz → zweistellig und je Log wandernd.

**Verworfen unterwegs (Methodenfehler, nicht Befund):** Die erste Fassung zählte die Frame-Nummer über das ganze Log
mit einer auf 0,1 ms gerundeten Nennperiode. Bei 100.000+ Frames verrutscht die Nummer schon bei ppm-Fehlern. Folge:
0x4D9/0x4DA erschienen mit −52 ppm als „nicht PCM“, nach der Korrektur der Rundung kippten sie in den Cluster. Erst die
fensterweise Zählung mit Frequenzverhältnis ist stabil (Selbsttest mit Jitter wie 0x20A, verlorenen Frames, fremdem Quarz).
Außerdem nähert `limit_denominator(20)` bei großen Verhältnissen fast jeden Wert an; Kriterium daher nicht der Median,
sondern festes Nennverhältnis über alle Logs **und** Anteil der Logs mit |Abw.| ≤ 5 ppm.

**Belegt:** Herleitung an 12 Logs (12.09.–21.11.), Bestätigung an 103 weiteren Logs (Holdout):
- Alle **23** PCM-IDs auf dem Bus (24 laut DBC ohne 0x040) laufen auf dem Quarz von 0x0FD, mit exakt rationalen
  Verhältnissen (0,5/0,75/1/2,5/5/50). Anteil der Logs mit |Abw.| ≤ 5 ppm: 37–100 % (10-Hz-Botschaften rauschen mehr);
  beste fremde ID ≤ 7 %. Auch 0x4D4, 0x4D9, 0x4DA, 0x4FE (vorher als IC/CMU vermutet) sind PCM.
- 0x4FE: in 102/103 Logs Verhältnis 5,0; 2026-09-26_120235 hat 2,5 % zusätzliche ereignisgesteuerte Frames.
- Keine weitere ID ohne DBC-Absender PCM läuft auf dem PCM-Quarz.
- Kontrollen: ABS-Cluster (0x078, 0x079, 0x211, 0x215, 0x217, 0x21E, 0x596) und EPS-Cluster (0x086, 0x11C, 0x240)
  decken sich mit den DBC-Absendern.
- Einzelnes 0x4F0 (1 Hz) ist je Fahrt zu kurz für eine eigene Prüfung, im Holdout aber im Cluster.

### A2: Zähler und Prüfsummen (bitgenau über alle Frames aller 139 Logs)

`scripts/pcm_counter_checksum.py`. Hergeleitet je aus `candump-2026-11-21_190853`, geprüft an allen anderen Logs.

**Prüfsummen, 0 Verstöße:**
| ID | Regel | Frames |
|---|---|---|
| 0x0FE | B7 = (6 + Σ B0..B6) mod 256; B0..B5 sind in allen Logs konstant (3F FE 00 00 00 00), daher gleichwertig B7 = B6 + 0x43 | 20,2 Mio. |
| 0x200 | B7 = 0xFF − (B0 + B1 + B6) mod 256, deckt **nur** Byte0-1 und das Zählerbyte ab | 10,1 Mio. |
| 0x202 | B7 = 0x93 − [hi(U13)+lo(U13) + B2 + B3 + hi(A10)+lo(A10)] mod 256, U13 = B0B1>>3, A10 = B4B5>>6 | 20,2 Mio. |
| 0x21F | B7 = 0x7E − Σ B0..B6 mod 256 | 10,1 Mio. |

Fundweg 0x200/0x202: Über GF(2) sind beide nur im niedrigsten Bit affin (Signatur einer Additions-, keiner
CRC-Prüfsumme; Kontrolle 0x21F zeigt dasselbe). 0x200 per Gewichtssuche je Byte. 0x202 über die Ableitung: B7 ändert
sich um −1 je 8 Schritte in B1, −1 je Schritt in B3, −4 je Schritt in B4, −1 je 64 in B5 → die Summe läuft über
**Signalwerte**. Nebenbefund: Drehzahl ist intern 13 Bit (2 1/min je LSB, B1 Bit2..0 stets 3), Fahrpedal 10 Bit
(0,1 %, B5 Bit5..0 stets 0). Die DBC-Signale (16 Bit) dekodieren trotzdem richtig.

**Zähler:** 0x0FD B2 Bit7..4, 0x0FE B6 Bit3..0, 0x167 B3 Bit7..5, 0x200 B6 Bit3..1, 0x21F B6 Bit3..0. Verworfen:
„Schritt immer 1“ (7–20 % Abweichung). Belegt: Schritt 0, 1 oder 2, wobei 0 und 2 paarweise und gleich häufig
auftreten (z. B. 0x0FD 412.924/405.634). Die Zähler zählen den Rechentakt, nicht die Sendungen: rutscht der Takt gegen
den Sendeplan, geht ein Wert doppelt raus und der nächste fällt aus. 0x167 und 0x200 haben je Log identische
Schritt-0/2-Zahlen, also dieselbe Rechenaufgabe. Ohne Lücke nie ein anderer Schritt, außer **einem** Fall in
`candump-2026-09-19_233436` bei 65,45 s: viermal dasselbe 0x167-Frame binnen 1 ms, danach Sprung um 3 – Bild einer
CAN-Störung (Wiederholung nach Fehlerrahmen), kein Widerspruch.

**0x4FA Byte6-7 (vorher „Prüfsumme/Rauschen“):** ein 7-seitiger Multiplex. B6 Bit7..5 = Seite 1..7 (ohne 0), zyklisch
im Rechentakt (modulo 7; modulo 8 gerechnet sah ein ausgelassenes Seite-1 wie Schritt 3 aus). Je Seite ein konstanter
7-Bit-Wert in B6 Bit4..0 + B7 Bit7..6: 63, 39, 60, 48, 62, 58, 117, in allen Logs gleich (Kennung oder
Kalibrierdaten?). B7 Bit5..3 und Bit1..0 stets 0. 0 Verstöße in 2,0 Mio. Frames.

**0x4FA B7 Bit2:** Zustand, keine Konstante (1,5 % der Frames wichen ab, immer am Logbeginn). Erste Fassung „Motor seit
Zündung angesprungen“ scheiterte an 3 Logs (`2026-09-26_142216`, `2026-10-27_075726`, `2026-10-31_114834`): dort fällt das
Bit ~4 s nach Abstellen bei Zündung EIN (Tankstopp) auf 0. Belegt: **1 = Motor läuft (0x202 > 400/min) oder i-stop-Stopp
(0x130 Bit 19)**. Bei i-stop bleibt es 1 (z. B. 4645 Frames am 14.09.). Hergeleitet aus 8 Logs, Holdout 131 Logs, 0
Verstöße in 1,95 Mio. Frames (Übergänge ±6 s ausgenommen).

**In die DBC übernommen** (nur Bestätigtes, mit `CM_`-Beleg): `PCM_0FD_Counter`, `PCM_0FE_Counter`/`_Checksum` (ersetzen
`MsgCounter_maybe`/`SlowlyVarying_unclear`), `PCM_167_Counter`, `PCM_200_Counter`/`_Checksum`, `PCM_202_Checksum`,
`PCM_21F_Counter`/`_Checksum`, `PCM_4FA_Page`/`_PageValue`, `EngineRunOrIstop_4FA`. Tests `can_log_parser`,
`can_backend`, `build_datalake` grün.

### Strang B: Kampagnen-Werkzeug (gebaut, nicht deployt)

- `scripts/pcm_campaign.py` läuft **im** `tpms_poller.py`: höchstens eine Anfrage je schneller Runde, gesendet über den
  Socket des Pollers. Ein eigener Sende-Socket hätte den Poller unsere Anfragen als fremden Tester sehen und sich auf
  5 Runden/s drosseln lassen. Empfang über einen eigenen Socket (0x7E8 + 0x202). Jobs J0 Mode-01-Inventar, J1 DID-Sweep
  (Prioritätsblöcke zuerst), J2 Rotation, J3 Hotlist; Stufe in `scripts/pcm_campaign_config.json` (steht auf **−1 = aus**).
  Zustand atomar auf dem Stick (`canlogs/pcm_campaign/state.json`, `.bak`), Notaus per Datei `STOP`, nach 20 Fehlern aus.
- Poller: SIGTERM löst jetzt ein geordnetes Ende aus (vorher ohne Aufräumen beendet), damit die Kampagne beim Abstellen
  sichert.
- PCM-Antwortzeit gemessen (19.09., 3550 Anfragen 22 03EC): Median 3,5 ms, max. 16 ms. NRCs kamen in keinem Log vor; ob
  das PCM bei unbekannten DIDs schweigt oder mit 0x31 antwortet, misst der Pilot.
- **Integrationstest** (`scripts/test_pcm_campaign_integration.py`, echter Poller gegen Ersatz-PCM auf dem virtuellen
  python-can-Bus, je 40 s): Mit 15 % Zeitanteil sank die schnelle Gruppe bei schweigendem PCM auf **84 %** des Bezugs –
  durchgefallen. Daher Zeitanteil 10 % und Wartezeit 30 ms: NRC-Fall 92 %, Schweige-Fall 87 %, Handy aktiv → 0
  Kampagnen-Anfragen; Pilot-Block mit 0x1310 und Mehrrahmen-DID gefunden; nur 0x22/0x01 + Flow Control gesendet.
  Durchsatz im Test: NRC-Fall ~7/s, Schweige-Fall ~3/s → voller Sweep ~2,5–6 h Motorlaufzeit (reale Werte misst der Pilot).
- Ein echter Lauf gegen `vcan0` auf dem Pi steht noch aus (lokal kein vcan, kein sudo).

### Pipeline und Aufgabe

- `scripts/pcm_campaign_eval.py` als Schritt 12 in `run_daily_pipeline.py`: Gesundheit je Log (schnelle Gruppe im
  90. Perzentil der 10-s-Fenster gegen den Median der 10 Logs davor, Antwortquote der Poller-Anfragen, Kampagnen-Anfragen),
  Prüfung aller Register-Hypothesen an jedem neuen Log, Kampagnen-Antworten aus dem candump. Report-Abschnitt
  „PCM-Kampagne“. Vergleichsbasis 14.–21.11.: schnelle Gruppe 41–46/s, Poller-Antworten 99,98–100 %, kein Handy.
- Die Aufgabe „process-new-mx5-logs“ hat einen Schritt 5 für Prüfung, Logbuch und Rückfragen bekommen.
- Mehrkern (Nutzerwunsch): Absender-Analyse und Prüfung über alle Logs laufen parallel (139 Logs in 51 s statt ~10 min).

### Bilanz

`can_open_fields.py` mit der neuen DBC (132 Logs, Felder in ≥ 10 % der Logs): offene PCM-Bits **326 → 278**. Geklärt:
0x200 11 von 12, 0x202 8 von 8, 0x21F 12 von 39, 0x4FA 10 von 26, 0x0FD 4, 0x167 3. Größte Reste: 0x4DA 48, 0x4FE 48,
0x4D4 34, 0x42B 32, 0x21F 27, 0x20A 20 – überwiegend Mess- und Zustandswerte, das Ziel der PCM-Kampagne.

### Offen

- Pilot-Deploy (Stufe 0) mit Freigabe des Nutzers; vorher `vcan0`-Lauf auf dem Pi.
- Kandidatensuche (offene Felder gegen gepollte DIDs) vor Stufe 2 bauen; vorher ergeben einzelne Sweep-Antworten keine
  Zeitreihen.
- Strang A3 (natürliche Ereignisse) für die übrigen Flags/Zustände.

## Batterie-Ladezustand in Prozent (2026-11-22)

### Batterie-Ladezustand: DID 0x4028 am PCM (2026-11-22)

Frage des Nutzers: Haben wir den Ladezustand der Batterie in %? Bisher nur unbestätigte Kandidaten auf `0x45A`
(`BattSensor_Byte4_maybe`, `BattSensor_Byte7_maybe`).

- Im Datalake liegen alte Handy-Kanäle mit Ladezustand: `BatteryStateOfCharge` (OBD-Fusion-CSV, 20.–25.08.,
  „Battery Estimated State Of Charge (%)“, 80–96 % ohne die 0-Init-Werte) und `BATT_SOC` (.dlg, 03./05./12.09.: 79, 94, 88).
- Alle OBD-Anfragen in den CAN-Logs ab 12.09. ausgezählt (`7E0`/`7DF`). Selten gestellte Mode-22-DIDs: `0x4028`,
  `0xDA86`, `0x032B`, `0xF40C` (je ~20 Mal, nur in `candump-2026-09-12_211833`, das ist die Fahrt mit `BATT_SOC` = 88).
- **`0x4028` antwortet in allen 20 Fällen mit `62 40 28 58` → 0x58 = 88**, gleich dem App-Wert. 1 Byte, % direkt
  (raw = %). Das ist eine Übereinstimmung an einem Wert in einer Fahrt, kein Verlauf. Die Skala ist deshalb plausibel,
  aber nicht belegt (raw/1 oder z. B. raw·100/255 = 34,5 % wäre gegen die App falsch → raw/1).
- Zum Vergleich in derselben Fahrt `0x45A`: Byte 7 = 0x9A–0x9E (154–158), Byte 4 = 0x3E–0x43. Keins davon ist
  direkt 88. Byte 7 als Ladezustand bleibt offen, ein Faktor lässt sich aus einem Punkt nicht bestimmen.
- Nebenbei: `0x032B` (0x1D–0x24) und `0xDA86` (0x7D–0x81) sind 1-Byte-Werte, `0xF40C` ist die Drehzahl (Mode-1-PID 0x0C
  über Mode 22). Nicht weiter verfolgt.

**Nächster Schritt (Nutzerentscheid):** `0x4028` in `tpms_poller.py` in die langsame 10-s-Gruppe aufnehmen. Dann gibt es
einen Verlauf, um raw/1 zu bestätigen und Byte 7 auf `0x45A` dagegen zu kalibrieren.

### Batterie-Ladezustand im Broadcast: 0x42B Byte 2, 0,5 %/LSB (2026-11-22, später)

Auf Wunsch des Nutzers vor dem Pollen von `0x4028` zuerst im CAN-Stream gesucht. Ankerwert: 88 % in
`candump-2026-09-12_211833` (DID `0x4028` und App-Kanal `BATT_SOC`, siehe Abschnitt davor).

- **Fehlgriff zuerst:** `0x344` Byte 1 steht im Ankerlog zu 100 % auf 88, aber in allen 129 Logs ebenfalls
  (11.09.–21.11.). Konstante, kein Ladezustand.
- **Suche:** pro (ID, Byte) und Log den Median, dann Felder behalten, die innerhalb einer Fahrt ruhig sind
  (Median-Std ≤ 2), zwischen Fahrten wechseln und im Ankerlog unter Skala 1 / 0,5 / 100/255 / 0,4 auf 88 ± 2 kommen.
  Übrig: `0x42B` Byte 2 (×0,5) und `0x45B` Byte 1. `0x45B` Byte 1 ist ein Flag-Byte (meist 0/4, gelegentlich 255).
- **`0x42B` Byte 2 × 0,5 = Ladezustand in %:**
  - Ankerlog: Median 178 → 89 % (DID: 88 %, also eine Stufe Abweichung, 1-%-Auflösung der DID).
  - Über alle Logs 74,5–99 %, viele Fahrten pendeln sich bei 180 = 90 % ein (die Handy-App zeigte im August meist
    90–91 %). 254 = ungültig (vier Logs, ganze Fahrt konstant 254).
  - **Laden sichtbar:** 26.10. drei Fahrten hintereinander 73,0 → 75,0 %, 75,0 → 76,5 %, 77,0 → 79,0 %, 02.10.
    77,0 → 81,5 % in 48 min (~0,1 %/min). Dabei hält die Lichtmaschine 14,1–14,5 V (`DCDC_Voltage`).
  - **Voll = kein Laden:** 03.11. bei 94–98 % nur 13,1–13,4 V, der Wert bleibt stehen oder sinkt um 0,5 %. Genau das
    Verhalten einer geregelten Lichtmaschine (lädt nur bis zu einem Ziel-Ladezustand, darüber Spannung absenken).
  - Zwischen zwei Fahrten springt er teils nach oben (03.11. morgens Ende 94 %, nachmittags Start 98 %). Vermutlich
    korrigiert der Batteriesensor nach der Standzeit über die Ruhespannung. Nicht geprüft.
- **DBC-Konflikt:** `EngineRPM_related_3_maybe` (`0x42B` 15|16, Motorola) liest Byte 1 und Byte 2 als ein 16-Bit-Wort.
  Byte 1 ist das drehzahlnahe Feld, Byte 2 der Ladezustand. Das erklärt das schwache R² = 0,44 gegen die Drehzahl.
  Richtig wäre: Byte 1 allein (15|8) und ein neues Signal Byte 2 (23|8, ×0,5, %).
- `0x45A` Byte 7 läuft ähnlich langsam (133–170), passt aber nicht direkt zu 88 % und ist damit nicht der Ladezustand.

Offen: Bestätigung über einen Verlauf (DID `0x4028` mitpollen oder Ladegerät über Nacht), DBC-Änderung und
Datalake/Dash nach Nutzerentscheid.

## Externe Quellen geprüft + ECU-Discovery gebaut (2026-11-22)

**Geprüft, nichts übernommen:** akj7.github.io „Reverse-Engineering a Car's CAN Bus with Claude“ (CANExplorer + MCP).
Alles darin (Bitkipprate, MSB-/Feldbreiten-Fall, Korrelation mit Skala/Offset/Lag, Marker-Reaktion) deckt der Skill
schon ab. Einzige Lücke bleibt die fehlende automatische Lag-Suche in `can_bitsearch.py` (bekannt).

**Geprüft, eine Idee übernommen:** `github.com/philipkocanda/canair` (WiCAN-CLI, Ioniq-Profil). Analysebefehle
entsprechen unseren Skripten (`correlate --control` ≈ `can_find_native_counterpart.py`, `--discriminate` ≈
`can_event_bit_diff.py`, `--find-mirrors` ≈ `can_field_families.py`, `--counters` ≈ `can_find_clock_candidate.py`).
Neu für uns: `discover`, also alle Diagnoseadressen abfragen statt nur der vier bekannten.

**Passt das zum ND? Recherche:**
- Mazda-Schema Antwort = Anfrage+8 ist an unserem Auto belegt (720→728, 7E0→7E8, 730→738, 760→768).
- Adressliste Skyactiv (carcoding.app, miatafy.com für ND, forum.miata.net t=727561 für NC): PCM 7E0, TCM 7E1,
  ABS/DSC 760, IC 720, FBCM 726, RBCM 7B7, SSU 731, Gateway 723, EPS 730, Frontkamera 706, Radar 764/793,
  RCM Airbag 737, EPB 756. 0x720 ist das Kombiinstrument (bei uns bisher „TPMS“ genannt).
- **Einschränkung:** FBCM/RBCM/SSU hängen laut miatafy am MS-CAN (125 kbit, Pins 3/11). Wir sind nur am HS-CAN.
  Das IC antwortet trotzdem am HS-CAN (12.09. belegt). Ob es Diagnose zu MS-CAN-Geräten durchreicht, ist offen;
  genau das zeigt die Discovery.
- Unsere Logs: im Bereich 0x7xx kommen nur 720/728 und 7E0/7E8 vor, also keine Kollision mit Nutzverkehr.

**Umsetzung:** `uds_did_sweep.py --discover [--out ecus.csv]`. Sendet TesterPresent (`3E 00`, ändert nichts am
Steuergerät) an 236 Anfrage-IDs 0x700–0x7F7, ohne 0x7DF und ohne bekannte Antwort-IDs; schreibt jede positive
Antwort oder NRC auf 0x700–0x7FF mit Namen aus `MAZDA_ECU_NAMES` mit. Dauer ca. 40 s. Selbsttest erweitert,
Schleife gegen einen simulierten Bus getestet. **Noch nicht am Auto gelaufen** (im Stand, Motor an).
Neue Steuergeräte dann mit dem vorhandenen DID-Sweep abklopfen (Identität `F18x/F19x` zuerst).

## PCM-Kampagne: Pilot (Stufe 0) deployt (2026-11-22, abends)

Freigabe des Nutzers nach dem Ergebnis vom Nachmittag. Ablauf:

- Auf dem Pi lief inzwischen `17fa36b` (ECU-Discovery aus einer anderen Sitzung, um 14:00 einmal gelaufen,
  `RUN_PROBE` danach weg). Beide Stände per Merge zusammengeführt (`58bacbb`); einziger Konflikt war dieses
  Logbuch (beide Abschnitte behalten, die Batterie-Abschnitte unter eigener `##`-Überschrift).
- Tests auf dem Merge lokal grün (Poller, Backend, Session-Logger, Datalake, Pipeline, Kampagnen-Selbsttest).
  Integrationstest lokal 40 s einmal knapp unter der Schwelle (Schweige-Fall 84 % < 85 %), mit 60 s 93 %: Rauschen
  der kurzen Messung, kein Befund.
- **Integrationstest auf dem Pi** mit echtem SocketCAN (`vcan9`, eigenes Interface, damit Dash/Sim nichts sehen;
  neu `TEST_IFACE`/`TEST_CHANNEL`), 60 s je Szenario: Schnellgruppe aus 3156, mit Kampagne 2992 (95 %), PCM schweigt
  2810 (89 %), Handy aktiv 0 Kampagnen-Anfragen; Pilot findet 0x1310/0x1301. Danach `vcan9` und Testkopie entfernt.
- Deploy `0cce4fe` (Konfiguration `stage: 0`), Pi-Checkout sauber, Zustand landet in `canlogs/pcm_campaign/`.

Nächste Prüfung in der Tagespipeline nach der ersten Fahrt: Gesundheit (Raten gegen die Vergleichsbasis 14.–21.11.),
ob das PCM bei unbekannten DIDs mit NRC antwortet oder schweigt (bestimmt die Dauer von Stufe 1), Mode-01-Inventar.

Offen, beim nächsten Inventurlauf: die andere Sitzung hat `0x42B` Byte 2 (Batterie-Ladezustand) in die DBC gebracht;
die Bilanz 278 offene PCM-Bits ist darauf noch nicht nachgerechnet.

## Tankstopp 22.11.: 35,63 l voll, Voll-bis-Voll 14.11.→22.11. (2026-11-22)

**Angabe (Nutzer):** heute 35,63 l getankt (voll, wie immer). Zwischen `candump-2026-11-22_175159` (Ende 18:34,
ODO 173552) und `_183708` (Start 18:37); das Backend hat den Stopp live erkannt (`refuel`, vorher 10,93 l).

**Zwischenstopp 14.11. entdeckt:** Über 04.11.→22.11. zählt 0x420 64,5 l bei 969 km, mehr als ein Tank. Im
Tankbuch springt der Stand am 14.11. zwischen `_104203` (Ende 10:48, 11,3 l) und `_105221` (Start 10:52, 45,0 l),
Geber roh 5,6 → 36,2, ODO 173107/173108. **Einen `refuel`-Eintrag gibt es dafür nicht**, nur den Start mit 45 l
(Ursache im Backend offen). Getankte Menge 14.11. unbekannt; damit ist Intervall H (04.→14.11.) offen.

**Intervall I 14.11. 10:52 → 22.11. 18:34**, 16 Logs (`14_105221` … `22_175159`), Summierung wie bei G:

| | Wert |
|---|---|
| Zählerschritte geloggt | 148 428 = 29,77 l bei 4985/l (395 km geloggt) |
| ODO-Sprünge ohne Logger | 34 km (17.11. 17:37 → 18.11.), 14 km (18.→21.11.), 1 km (21.11.) = 49 km ≈ 3,7 l bei 7,5 l/100 km |
| Summe | ≈ 33,5 l → **Rest −2,2 l** bei 4985/l, −1,7 l bei 4913/l; ≈ 4680 Schritte/l |

- Wie G (−2,4 l) wieder deutlich im Minus, und zwar unabhängig von der Überfüllung am 04.11.: Laut der Regel vom
  04.11. spricht das für eine kleinere Skala. Allerdings schließt auch 4913/l I nicht, und die 49 km ohne Logger
  (11 % der Strecke) sind nur geschätzt. Keine Änderung an `FUEL_STEPS_PER_L` ohne Nutzerentscheid.
- Die Resyncs am 21.11. (Tag nach dem Reifenwechsel) betreffen nur den Geberabgleich, nicht die Zählersumme.
- **Nachtrag (Nutzer, 22.11.):** Die Menge vom 14.11. ist nicht bekannt. Intervall H (04.→14.11.) bleibt ohne
  Voll-bis-Voll-Abgleich und zählt nur als Volltank-Anker für den Beginn von I.

## PCM-Kampagne: Pilotfahrt ausgewertet (2026-11-22, abends)

Fahrt `candump-2026-11-22_195529` (ca. 12 min, Motor 693 s), erste Fahrt mit Stufe 0. Zustand vom Pi
(`canlogs/pcm_campaign/`), Auswertung mit `pcm_campaign_eval` (Gesundheit, Hypothesen) von Hand vor dem Pipeline-Lauf.

**Ablauf laut `events.log`:** Start 19:55:30, Mode-01-Inventar fertig nach 53 s, DID-Block 0x13xx nach weiteren
19 s (256 DIDs, ~13,5/s, also nahe der Obergrenze 15/s), danach nichts mehr zu tun. 313 Anfragen, 0 Fehler, 0
Pausen wegen fremder Tester, 2,6 s Pause wegen Volllast.

**Gesundheit:** Lambda/KnockRetard 45,3/s (p90) gegen 45,25/s Vergleichsbasis (letzte 10 Logs ohne Kampagne),
99,98 % der Poller-Anfragen binnen 60 ms beantwortet, 73 Öltemperatur-Werte. Keine Beeinträchtigung messbar.

**Antwortverhalten des PCM:** Unbekannte DIDs bekommen sofort NRC 0x31 (requestOutOfRange), 255 von 256 im Block
0x13xx; Schweigen kam nicht vor. Folge für Stufe 1: mit ~13,5 Anfragen/s braucht der volle Mode-22-Raum (65 536 DIDs)
etwa **80 min Motorlauf** statt der geplanten 2,5–6 h. Im Block 0x13xx antwortet nur 0x1310 (Öltemperatur,
Selbstkontrolle ok); 0x1301 gibt es am echten PCM nicht (war nur im Testsimulator).

**Mode-01-Inventar:** 56 unterstützte PIDs (Basen 0x00–0xA0), jede einmal gelesen. Neu gegenüber dem, was der Pi
pollt, u. a. 0x67/0x68 (Kühlmittel-/Ansaugtemperatur-Sensoren), 0x8E (Reibmoment), 0x9D/0x9E (Kraftstoff-/
Abgasmassenstrom), **0xA4** und **0xA6**:
- 0xA4 = `03 20 0B AF`: Gang 2, Übersetzung 2,991. Zeitgleich `MT_Gear_Actual` = 2, Kupplung los, 799/min bei
  10,5 km/h. Kandidat H-P0-01 (Ist-Gang, nicht Empfehlung), braucht eine Zeitreihe.
- 0xA6 = `00 1A 7C 8D` = 173 582,1 km, zeitgleich `C001_ODO` (0x40A) = 173 582 km. Hypothese H-P0-02 (Kilometerstand in
  0,1 km, feiner als der CAN-Zähler).

**Hypothesen an der Pilotfahrt:** 33 von 34 prüfbaren sofort sauber (H-A1-20, 0x4F0, im kurzen Log zu wenige
Fenster). **H-A1-22 (0x4FE) meldete −2460 ppm**, stabil in jedem Fenster. Prüfung: nur 0x4FE betroffen, alle anderen
15 PCM-IDs +4…+20 ppm; eine einfache Regression je Abschnitt (0–25 s vor der ersten Kampagnen-Anfrage, danach) gibt
100,01 ms wie immer. Ursache ist ein **Messfehler in `can_sender_clock.period_windows`**: 0x4FE sendet beim Abstellen
17–20 Null-Frames im 20-ms-Takt, im 12-min-Log senkten sie den Mittelwert der Abstände um 0,18 %, die Frame-Zählung
im 60-s-Fenster verrutschte. In längeren Logs blieb der Effekt unter einem halben Frame und fiel nie auf. Fix: nur
Abstände ±30 % um den Median mitteln; Selbsttest um genau diesen Fall erweitert (alte Fassung 99,757 ms, neue
besteht). A1 neu gerechnet: Holdout (inzwischen 123 Logs) ergibt genau die 22 Register-IDs (+0x0FD), beste fremde
ID 4 %, kleinste PCM-ID 45 %; danach auch an der Pilotfahrt alle 34 sauber. Verworfen als V-A1-02.

**Bewertet:** Pilot erfolgreich, Gesundheit sauber. Stufe 1 (voller DID-Sweep) ist damit technisch bereit; Freigabe
nur durch den Nutzer. 0xA4/0xA6 wären Kandidaten für die Hotlist (Stufe 3), um Zeitreihen zu bekommen.

## PCM-Kampagne: Stufe 1 deployt (2026-11-22, spät)

Freigabe des Nutzers nach der Pilotauswertung. Konfiguration `stage: 1`, sonst nichts geändert; Selbsttest grün,
Planer am echten Pilotstand durchgespielt: Job J1, erste Anfrage DID 0x0300 (Prioritätsblöcke 03, 04, 09, 28, DA,
F4, 0C, dann der Rest), Block 0x13 wird übersprungen. Deploy `a58710b`, Pi-Checkout sauber. Erwartet ~80 min
Motorlauf; die Tagespipeline prüft je Fahrt Gesundheit und Fortschritt.

## PCM-Kampagne: Community-DID-Listen eingesammelt (2026-11-22, spät)

Auf Nutzerwunsch öffentliche Mazda-Mode-22-Listen geholt, als Namensvorschläge für Sweep-Treffer. Ergebnis:
[`plans/pcm-community-dids.csv`](../plans/pcm-community-dids.csv), 353 Signale, davon 235 DIDs auf 0x7E0 (PCM).
Quellen: **OBDb** (github.com/OBDb, Repos `Mazda-MX-5`, `Mazda-CX-5`, `Mazda-3`, Lizenz CC BY-SA 4.0;
MX-5 nur 49 PCM-DIDs, CX-5/Mazda3 viel mehr, gleiche Skyactiv-PCM-Familie) und gist `agronick/…/pids.csv`
(Torque-Liste Mazda3, eher Diesel; nur ergänzt, was OBDb nicht hat). Gesichtet, aber ohne neue DIDs:
`gitgc/mx5-miata-nd2-obd-can` (ND2, reine Broadcast-Zuordnung + TPMS) und `drewid74/2024-nd3-mazda-obdii`.

**Abgleich mit unserem Stand:**
- 0x1310 Öltemperatur und 0x03EC (bei uns KnockRetard) stimmen **bis auf die Formel** mit OBDb überein
  (`raw/100−40`, `signed16/512`). OBDb nennt 0x03EC „Ignition correction, cylinder 1“, also Zündkorrektur
  Zylinder 1; passt zu unserem Befund, Vorzeichenfrage bleibt.
- 0x4028 (am 12.09. konstant 88) = laut OBDb Batterie-Ladezustand in %, plausibel.
- 0xF40C: F4xx ist der Spiegel der Mode-01-PIDs (F40C = Drehzahl). 0xF4A6 = Kilometerstand/10 stützt H-P0-02.
- 0xDA86 steht in keiner Liste.

**Vorbehalt:** Fremdlisten sind nur Kandidaten, kein Beleg. Ein Name aus der Liste wird erst nach den Beweisregeln
(Plan, Regel 1–5) übernommen, also gegen unsere Anker und am Holdout. Viele Einträge stammen von Diesel/Turbo/
Automatik und gibt es beim G184-Sauger mit Schaltgetriebe nicht; der Sweep zeigt, welche antworten.

## PCM-Kampagne: Stufe 1, zwei Fahrten am 23.11. (2026-11-23, Tageslauf)

**Untersucht:** Fahrten 23.11. 08:14 (`candump-2026-11-23_081407`, 2203 s Motor) und 14:11 (`…_141117`, 1908 s),
dazu der Pilot-Log 22.11. 19:55 jetzt auch über die Pipeline. Pi-Ereignisse: 27 259 bzw. 23 186 Anfragen,
161 bzw. 6 positiv, 3 bzw. 1 ohne Antwort, 0 Fehler, 0 s Pause wegen fremdem Tester, je ~72 s Pause wegen
Volllast/Start. Sweep-Stand 198/256 Blöcke, 168 DIDs mit positiver Antwort, kein gesperrter oder besonderer.
Rest ~58 Blöcke ≈ 15 000 Anfragen ≈ 20 min Motorlauf bei ~12,6/s, also voraussichtlich nächste Fahrt fertig.

**Gesundheit:** 141117 Lambda 41,3/s, Klopfen 41,2/s (p90) gegen ~45,2/s davor = 91 %, über der 85-%-Schwelle,
wie im Integrationstest (92 %). Poller-Antwortquote 100 %. 081407 lief nicht durch den Parser (s. u.); eigene
Zählung am Roh-candump: Klopf-DID 0x03EC 40,0/s über die Logdauer gegen 39,1/s bei 141117, also gleich.

**Problem (nicht behoben, Grenze der Tagesaufgabe):** `can_log_parser.py` bricht an 081407 mit
`OverflowError: int too large to convert to float` ab. Ursache: `obd_from_can.decode_obd_traffic()`
(`scripts/obd_from_can.py:142`) macht aus jeder Mode-22-Antwort `int.from_bytes(raw)`; die Kampagne erzeugt jetzt
Mehrrahmen-Antworten mit bis zu 307 Byte (0xDA9F 0x133, 0xDA9E 0x107, 0x053B 0x2A, 0xDAB5 0x23 …), das passt in
keine DataFrame-Spalte. Damit fehlt 081407 im Datalake und in allen Tagesanalysen. In Stufe 2 (Rotation über alle
positiven DIDs) träfe das jedes Log. Vor Stufe 2 reparieren (z. B. Rohwert > 8 Byte nur als Bytes/Hex führen).

**Inventar (nur Einzelwerte, noch keine Zuordnung):** 168 DIDs, nach Block F4 57 (Mode-01-Spiegel), 03 35, DA 33,
09 8, 04 5, 40 5, C1 5, Rest einzeln. 58 davon tragen einen Namen aus `pcm-community-dids.csv`. Als Anker für
offene Flags interessant (Stufe 2): 0x0415 Öldruck, 0x0393/0x9800 Klimadruck, 0x099B Klimakompressor-Zustand,
0x03B9 Lüfter-Tastgrad, 0x0316–0x0319 Nockenwellenverstellung, 0x0378/0x0304/0x16E8 Generatorsteuerung,
0x280A Bremsdruck, 0x03BD Lambda-Regelkorrektur. Alles Kandidaten aus Fremdlisten, kein Registereintrag, solange
keine Zeitreihe vorliegt (Regel 1/2).

**Belegt/verworfen:** nichts; Register unverändert. 35 Hypothesen an den neuen Logs ohne Verstoß.

**Nachtrag (2026-11-23, abends, Fix nach Ja des Nutzers):** `decode_obd_traffic()` gibt Mode-22-Antworten mit mehr als
8 Byte jetzt mit `raw_value=None` aus (`n_bytes` bleibt). Kein Aufrufer braucht diese langen Antworten als Zahl,
die Kampagnen-Auswertung holt sich die Rohbytes selbst über `_reassemble`. Danach habe ich die lokale Kopie von 081407
beiseitegelegt und die Pipeline neu laufen lassen: Das Log ist jetzt im Datalake. PCM-Gesundheit: Lambda/Klopfen 42,4/s,
das sind 94 %. Kampagne 27 258 Anfragen, 163 positiv, kein Hypothesenverstoß. Der erste Report des Tages liegt als
`data/runs/2026-11-23/report_lauf1.md`.

## PCM-Kampagne: Stufe 1 fertig, Bilanz (2026-11-24, Tageslauf)

**Untersucht:** Fahrten 24.11. 08:23 (`candump-2026-11-24_082325`, Motor 46 min) und 16:36 (`…_163639`, 41 min).
Pi-Ereignisse: 08:45:13 „J1 fertig, weiter mit None“, also DID-Sweep 0x0000–0xFFFF komplett (256/256 Blöcke).
Fahrt 1: 14 835 Anfragen, 39 positiv, 14 796 NRC, 4 ohne Antwort, 0 Fehler; Fahrt 2: Kampagne in Pause (Stufe 2 nicht
freigegeben), 0 Anfragen, wie vorgesehen.

**Gesundheit:** Lambda/Klopfen p90 43,8/s bzw. 44,3/s gegen ~45,2/s Vergleichsbasis (97 %/98 %), Poller-Antwortquote
100,00 %, keine fremden Tester (0x7DF/Handy 0), keine Kampagnen-Fehler, keine `pcm_campaign_*`-Warnung. 082325 hat eine
abgeschnittene candump-Zeile (Pipeline-Hinweis), ohne Folgen für die Auswertung.

**Sweep-Ergebnis gesamt:** 203 DIDs mit positiver Antwort (gestern 168), 8 ohne Antwort (DA 2, DE 2, 05/C4/D9/F8 je 1),
eine Besonderheit: 0xFDF0 antwortet mit NRC 0x22 (conditionsNotCorrect), also vorhanden, aber in der Default-Sitzung
gesperrt; Sitzungswechsel sind laut Plan ausgeschlossen, bleibt so. Verteilung: F4 57 (Mode-01-Spiegel), 03 35, DA 33,
F8 10, 09 8, F1 8, D9 7, DB 6, 04/40/C1 je 5, 20 4, Rest einzeln.

Die 35 neuen DIDs von heute liegen fast alle im Bereich der Kennungen (D1, D9, DB, DD, DE, EF, F1, F8): Teilenummern
(0xF111/F112/F113/F188 ASCII „PYFB-188K1-“, „PA9R-18881-B“, „PX43-18881-“, „PA9R-188K2-B“), Kalibrier-ID 0xF804,
Steuergerätename 0xF80A „ECM-EngineControl“, Fahrgestellnummer (0xF190, 0xF802, auch am Anfang von 0xDE00; hier
absichtlich nicht ausgeschrieben), 0xF166 `19121104` (vermutlich Datum), 0xD100 = 01 (aktive Sitzung = Default).
Lange Blöcke 0xF808/0xF816–F819, 0xD983/D984, 0xDE01 sind Zähler-/Tabellenstrukturen. Als Zeitreihen-Anker für
Broadcast-Bits taugen diese Kennungen nicht (konstant); Kandidaten für Stufe 2 bleiben die gestern genannten
(0x0415, 0x0393/0x9800, 0x099B, 0x03B9, 0x0316–0x0319, 0x0378/0x0304/0x16E8, 0x280A, 0x03BD) plus die übrigen 03xx/04xx/DAxx.

**Belegt/verworfen:** nichts; Register unverändert. 35 Hypothesen an beiden Logs ohne Verstoß. H-P0-01 (PID 0xA4 Gang)
und H-P0-02 (PID 0xA6 km) brauchen Zeitreihen aus Stufe 2/3.

### Bilanz bei Stufenwechsel (Stufe 1 → Pause)

| Klasse | Bits | Stand |
|---|---|---|
| 1 Messwert | 0 neu aus der Kampagne | Anker erst mit Stufe 2 |
| 2 Zustand/Flag | 0 neu | Strang A3 offen |
| 3 Zähler/Prüfsumme | 48 (A2, 22.11.) | bestätigt, in der DBC |
| 4 Konstante/Reserve | – | noch nicht getrennt gezählt |
| 5 Rest | – | – |
| offen | 278 (Stand 22.11.; 0x42B Byte 2 Ladezustand noch nicht abgezogen, nicht nachgerechnet) | |

Fortschritt je ID unverändert gegenüber 22.11.: größte Reste 0x4DA 48, 0x4FE 48, 0x4D4 34, 0x42B 32 (minus Ladezustand),
0x21F 27, 0x20A 20.

**Vor Stufe 2 nötig (laut Plan, noch nicht gebaut):** Kandidatensuche offene Felder × gepollte DIDs in
`pcm_campaign_eval.py` (Regeln 2–4, Gegenprobe mit Scheinkorrelation) und die Gruppeneinteilung der positiven DIDs
(≥ 1 Hz je DID, Kennungen/Konstanten raus). Beides ist Arbeit an Kampagnenskripten, also nicht im Tageslauf.

## PCM-Kampagne: Kandidatensuche und Gruppen für Stufe 2 gebaut (2026-11-24, abends)

Nach Ja des Nutzers im Tageslauf („Ja, bauen“). Stufe bleibt 1, nichts deployt, nichts committet.

**Kandidatensuche `scripts/pcm_candidates.py`** (läuft je Log in `pcm_campaign_eval.py`, Aggregat
`results/pcm_campaign/candidates_latest.json`, eine Zeile im Tagesreport):
- Anker: jede positive Diagnoseantwort im candump (Kampagne, Poller und früher das Handy), zerlegt in Bytes,
  BE-Wörter, Gesamtwert (3–4 Byte) und Einzelbits; ≥ 50 Antworten je Log, bis 4000 gleichmäßig ausgedünnt.
- Felder: feste offene Bits je PCM-ID aus der Feldinventur (`can_open_fields.csv`, ≥ 3 Logs) plus Bits von
  `_maybe/_related/_raw`-Signalen, ohne bestätigte Signale; alle Teilfelder 1–16 Bit (Motorola). Fest statt je Log,
  sonst verschwindet ein Feld, dessen oberstes Bit in einem Log konstant ist (im Selbsttest so passiert).
- Je Paar: r auf Pegeln, r auf Änderungen (Regel 3), Bitgleichheit `Feld == (Anker >> s) & Maske` mit Frame
  davor/danach (Rechentakt rutscht, H-A2-08; ohne das war eine eingebaute 12-Bit-Kopie nur 43 % gleich), Lag
  −0,5…+0,5 s. Treffer je Log: ≥ 5 Wertwechsel und (≥ 95 % bitgleich oder r ≥ 0,9 und r_diff ≥ 0,5 und Breite passt).
  Die Wechselregel kam vom ersten echten Lauf: Flags mit genau einem Wechsel „trafen“ Bit 5 der Öltemperatur
  (eine Schwelle beim Warmlaufen), das ist keine Kopie.
- Kandidat: trifft in **jedem** Log, in dem das Paar prüfbar war, in ≥ 2 Logs, Lag-Streuung ≤ 0,3 s.
- Selbsttest: zwei eingebaute Kopien (12 Bit exakt, oberes Byte eines 16-Bit-Werts), ein Flag, ein Rauschbyte und
  zwei unabhängige monotone Größen (r_pegel 0,998, r_diff 0,07) – Scheinkorrelation und Rauschen werden nicht
  Kandidat, ein einzelnes Log reicht nicht.
- Grenze: Bitgleichheit nur über Verschiebungen. Skalierte Abbilder (z. B. ×200/65536) findet nur die Korrelation;
  die exakte Formel kommt aus der Prüfung von Hand.

**Lauf über alle 140 Logs mit Ankern (8 Kerne, ~45 min):** 22 Kandidatenzeilen, alle aus vier Handy-Logs
12.09./14.09. (081105, 163711, 173057, 211833), in denen der Dongle 0x0478 (CPP_PER_MZ) und 0xF4A4 abfragte. Gegen die
Poller-Werte (Öl 0x1310, Klopfen 0x03EC, Lambda, MAF, TP, Kat-Temperatur) trägt **kein** offenes PCM-Feld. Von Hand
geprüft, drei Hypothesen (Register, Herleitung nur an diesen Altlogs, Holdout = Stufe-2-Logs):
- **H-B-01** 0x165 Byte6-7 = Ist-Übersetzung ×1000 wie Mode-01 A4 (1. 5087 … 6. 1000, Leerlauf ~970–990).
  Byte6 == High-Byte 96,6–100 %, Byte7 == Low-Byte 95,7–98 %. Die DBC nennt Byte6 `MT_Gear_Position`; es ist das
  High-Byte, 6. Gang und Leerlauf teilen 0x03. Stützt H-P0-01.
- **H-B-03** 0x130 Byte7 (`Clutch_Pedal_Position_raw`) = round(W(0x0478)·200/65536), **bitgleich 99,6–99,9 %**, also
  0,5 %/LSB; das macht die Kalibrierung vom 29.09. (`0,5·raw`) zur exakten Formel. Ein erster Gedanke „Bit 56 ist ein
  eigenes Bit“ war falsch und ist nicht eingetragen.
- **H-B-02** 0x166 Byte0 (`Clutch_Pedal_Position_related_2`) ≈ W·250/65536 (0..249, 0,4 %/LSB; DBC-Skala 1,25 passt
  nicht), r 0,994–0,998, aber höchstens 95 % bitgleich, auch gegen 0x130 nicht (1,248·B7, 89 %). Weil 0x130 bei
  derselben Abtastung 99,9 % schafft, ist das kein Abtastversatz: gefiltert, anders getaktet oder zweiter Sensor, offen.

**Gruppen für Stufe 2** (`pcm_campaign_config.json`, `rotation_exclude`, 38 DIDs): Kennungen/Kalibrierdaten
(D100, F110–F113, F163, F166, F188, F190, F800–F819), Mode-01-Masken und feste Angaben (F400/F420/…/F4A0, F41C, F451,
F463), schon vom Poller gelesene Werte (03EC, 1310, F410, F411, F434, F43C, F444), DTC-Zähler (0202, F421, F430).
Bleiben 165 DIDs in 21 Gruppen zu 8 (~1,6 Hz je DID), ein Umlauf ≈ 5¼ h Motorlauf; 0x0478 und 0xF4A4 sind drin.
`Planner` mit `stage: 2` gegen den echten state.json geprüft (erste Anfrage 0x0301), `pcm_campaign.py --self-test` grün.
Konstante DIDs schlägt die Aggregation nach dem ersten Umlauf zum Ausmustern vor (nur DIDs mit ≥ 50 Antworten je Log).

**Bilanz:** Klasse 1 (Messwert) jetzt 3 Hypothesen über 32 Bits (0x165 B6–7, 0x166 B0, 0x130 B7), noch keine bestätigt.

## PCM-Kampagne: Stufe 2 deployt (2026-11-24, abends)

Freigabe des Nutzers („Ja, freigeben“). Konfiguration `stage: 2`, sonst nichts geändert; `pcm_campaign.py`,
`pcm_candidates.py` und `pcm_campaign_eval.py` Selbsttest grün. Planer am frisch geholten Pi-`state.json`
durchgespielt: Job J2, 21 Gruppen / 165 DIDs, erste Anfrage DID 0x0301. Commits `5dd171b` (Kandidatensuche, Doku)
und `565b83a` (Stufe 2), Branch `pcm-bits-2026-11-22` auf GitHub, Deploy `565b83a`, Pi-Checkout sauber; der Poller
liest die Konfiguration über den Symlink aus `repo/scripts/`. Beim Deploy lief kein `tpms_poller` (kein `can0`,
nur die Nutzer-Simulation auf `vcan0`), Stufe 2 startet also mit der nächsten Zündung.
Erwartet: Umlauf ≈ 5¼ h Motorlauf; die Tagespipeline prüft je Fahrt Gesundheit, die Kandidatensuche testet
H-B-01..03 am Holdout und listet nach dem ersten Umlauf konstante DIDs zum Ausmustern.

## Dash: Momentanverbrauch gleitend statt springend (2026-11-24, abends)

Nutzer: der Verbrauchswert in der KRAFTSTOFF-Kachel (rechts) aktualisiert sehr schnell und springt. Ursache:
0x420 Byte2 kommt bei 10 Hz mit nur 0 oder 1 Schritt je Frame (Quantisierung), das 1-s-Kastenfenster setzt
das in Stufen um. Nachgerechnet am Log `candump-2026-11-24_082325` (Sprung Frame zu Frame p90 / Verzögerung
gegen zentriertes 1-s-Fenster):

| Variante | Sprung p90 | Verzögerung |
|---|---|---|
| Kasten 1 s (bisher) | 2,8 l/100km | ~0,5 s |
| Kasten 2 s | 1,6 | ~1,0 s |
| EMA auf Zählerraten τ 1,0 s | 2,1 | ~0,5 s |
| zwei EMAs τ 0,7 s | 0,72 | ~1,0 s |
| **Kasten 1 s + EMA τ 0,6 s** | **0,85** | **~0,9 s** |

Zwischenschritte (beide deployt, verworfen): erst 1,5 s Fenster (kaum Wirkung), dann 2 s + Dash-Anzeige nur
2x/s — Nutzer: „wirkt träge, aber nicht geglättet“ (2-Hz-Stufen). Endstand `bb39441`: 1-s-Fenster, dahinter
EMA τ 0,6 s auf l/100km und l/h, Anzeige wieder jeden Frame; Test `test_consumption_meter_glides_instead_of_jumping`.
Auf dem Pi deployt, in der Simulation vom Nutzer für „viel besser“ befunden; **Fahrttest steht aus**.

## PCM-Bits: Stufe 2, erste Holdout-Prüfung und Pedal-Flag 0x4FA (2026-11-26, Tageslauf)

**Untersucht:** acht neue CAN-Logs 25.11. (080625, 140441, 144806, 145228, 150042, 151456, 155252) und 26.11.
(075954). Stufe 2 (Anker-Rotation) läuft seit 25.11. 08:06: 74 870 Kampagnen-Anfragen in den Logs, alle positiv,
0 NRC, 0 stumm, 0 Fehler. Rotation laut `state.json` in Gruppe 12 von 21 (erster Umlauf gut zur Hälfte).
Die Fahrt 26.11. 17:20 (Pi-Ereignis bis 18:04) war beim Lauf noch nicht als candump abgeholt.

**Gesundheit:** Lambda/Klopfen 40,6–45,4/s, Poller-Antwortquote 99,79–100,00 %, keine `pcm_campaign_*`-Warnung,
keine fremden Tester, Pausen nur durch die App-Regeln (Pedal/Start, 27–74 s je Fahrt). 155252 hat eine abgeschnittene
Zeile (Pipeline-Hinweis), ohne Folgen. In `events.log` stehen Zeilen mit Füllbytes vor einigen `start`-Einträgen
(harte Abschaltung mitten im Schreiben, betrifft nur das Ereignisprotokoll, nicht `state.json`).

**Hypothesen am Holdout:** 35 maschinenprüfbare Einträge an allen acht Logs ohne Verstoß. Die Kampagnen-Hypothesen
prüft die Pipeline noch nicht selbst, deshalb von Hand (Scratch-Skript, Frame davor/danach):
- **H-B-03** (0x130 Byte7 = round(W(0x0478)·200/65536)): 140441, 1413 Antworten, **100,00 % bitgleich**, Max 200.
- **H-B-02** (0x166 Byte0 ≈ W·250/65536): r 0,9927, Steigung −0,9 % gegen 250/65536, Max 249; floor-Formel 95,7 %,
  also weiterhin nicht bitgleich. Vorhersage erfüllt.
- Damit Holdout-Tag 1 von 3 für beide; Kaltstart fehlt (140441 war die zweite Fahrt des Tages). H-B-01 (0xF4A4) und
  H-P0-01/02 noch ohne Holdout, 0xF4A4 war in diesen Logs nicht an der Reihe.

**Neuer Kandidat → H-B-04 (kandidat):** Die Kandidatensuche meldete 0x4FA 30|1 gegen DID 0x0914 Byte0 Bit3 (3 Logs,
97–99 % gleich). Die Gleichheit kommt größtenteils von der Grundrate 0. Die Kreuztabelle zeigt trotzdem einen echten
Zusammenhang: Anker=1 → Feld=1 in 16/21, Anker=0 → Feld=1 in 26/1395. 0x0914 ist laut OBDb die Spannung von APP-Sensor 1
(Ruhe 789 mV, Spitzen bis 3,56 V). Gegenprobe mit dem Pedal aus 0x202 bei voller Rate (140441, 075954, 080625):
Byte3 ist nur 0x00/0x40 und hängt nicht von der Seite ab. P(1) ≈ 0,02 bei Pedal < 20 %, 0,13 bei 20–40 %, 0,83–0,92 ab 40 %.
Die beste Einzelschwelle (Pedal ≥ 31,5–32,5 %, Lag 2 Frames) trifft 98,1–98,4 % bei 93–94 % Grundrate. Für einen
reinen Schwellwert reicht das **nicht**: Anstiege kommen auch bei Pedal 0–5 % vor, die Pulse dauern 3–5 Frames,
und beim schnellen Loslassen ist P(1) = 0,42. Eingetragen als Klasse-2-Kandidat mit prüfbarer Vorhersage
(P(1|APP ≥ 40 %) ≥ 0,75, P(1|APP < 20 %) ≤ 0,05), Mechanismus offen.

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. DBC und `status/can-open-fields.md` unverändert.

### Nachtrag: Kaltstarts 25./26.11. (2026-11-26, auf Hinweis des Nutzers)

Laut Nutzer wurde der Motor an beiden Morgen kalt gestartet. Die Daten bestätigen das:
- **25.11. 08:06 (080625):** Kühlmittel 3 °C, Öl 2,8 °C, Kat −1 °C, Motorstart 1,3 s nach Logbeginn.
- **26.11. 07:59 (075954):** Kühlmittel 12 °C, Öl 0,1 °C. Das Log beginnt aber erst bei laufendem Motor (1300/min,
  Kat schon 378 °C), die ersten Sekunden fehlen also. Uhrsprung bei diesem Log korrigiert (−1,0 s).

**Für H-B-01..03 zählen beide Fahrten nicht als Kaltstart-Holdout.** 0x0478 und 0xF4A4 standen nicht in den aktiven
Rotationsgruppen, abgefragt wurden 0x0301–0x03BD bzw. 0x2028–0xDA83. In Stufe 2 trifft eine Kaltstartfahrt die
passende Gruppe nur zufällig (15 min von ~5¼ h Umlauf, ≈ 1/21 je Morgen). Ein Kaltstart-Beleg braucht deshalb die
Hotlist (Stufe 3) mit diesen DIDs.

**H-B-04 im Warmlauf (Regel 5, Grenzfall):** Bei Pedal ≥ 40 % ist das Flag im Warmlauf in 97–99 % der Frames gesetzt,
genauso eindeutig wie warm. Bei wenig Pedal (< 20 %) unterscheiden sich die beiden Morgen: am 25.11. war es unter
80 °C Kühlmittel in 10–12 % der Frames gesetzt (warm 1 %), am 26.11. in 0,2–1,4 %. Im Register vermerkt, Ursache
offen. Beide Logs sind Herleitungslogs, nicht Holdout.

**Entscheid des Nutzers (26.11.):** Stufe 2 läuft weiter, vorerst keine Umstellung auf Stufe 3 mit Hotlist. Für H-B-01..03
kommt der Kaltstart-Holdout damit nur, wenn eine Kaltstartfahrt zufällig die Gruppe mit 0x0478/0xF4A4 trifft. Den
Hotlist-Vorschlag erst wieder aufbringen, wenn sich etwas ändert, z. B. der erste Umlauf fertig ist und die Bilanz ansteht.

## PCM-Bits: H-B-04 am Holdout, Lastflag 0x4FA, Skala 0x130-Drehzahl (2026-11-27, Tageslauf)

**Untersucht:** sechs neue CAN-Logs, 26.11. 17:20 (172045) und 27.11. (072029 Kaltstart, 152421, 162628, 164821,
172326; die letzten drei mit Beifahrer laut 0x340). Stufe 2: 81 264 Kampagnen-Anfragen in den Logs, alle positiv,
0 NRC. Rotation laut `state.json` in Gruppe 18 von 21, abgefragt wurden heute 0xD988–0xF44C.

**Gesundheit:** Lambda/Klopfen 39,9–42,5/s, Poller-Antwortquote 99,98–100,00 %, keine `pcm_campaign_*`-Warnung.
`events.log` meldet für 072029 43 stumme Anfragen. Im candump ist jede Mode-22-Anfrage beantwortet, der candump endet
12 s vor dem Sitzungsende (07:53:57 gegen 07:54:09). Die stummen Anfragen fallen also ins Abschalten, harmlos.
Taktabweichungen +221…+249 ppm (H-A1-01/03/07/08) nur in 162628, als Einzellog-Hinweis gemeldet, nicht weiter verfolgt.

**H-B-01..03:** kein Holdout, 0x0478/0xF4A4 waren nicht in den heutigen Gruppen.

**H-B-04 (Pedal-Vorhersage) am Holdout** (Scratch-Skript, APP aus 0x202 als letzter Wert, ohne Lag):
P(1 | APP ≥ 40 %) 0,92–0,95 in allen fünf Logs ≥ 10 min (erfüllt). P(1 | APP < 20 %) 0,026–0,038, **164821: 0,054,
damit knapp verletzt** (ohne die Sekunde nach APP ≥ 20 %: 0,046). Die Tiefpedal-Rate liegt durchweg über der der
Herleitung (~0,01–0,02). Kaltstart 072029 (Öl 0,5 °C, Kat −3 °C, Motorstart 1,2 s nach Logbeginn): erste 10 min
P(1 | APP < 20 %) = 0,091, danach 0,012. Das ist dasselbe Muster wie am 25.11., jetzt an einem Holdout-Log. Die
Vorhersage wird nicht nachträglich gelockert. H-B-04 bleibt Kandidat, Verstoß im Register vermerkt.

**Neu → H-B-05 (hypothese):** Die Kandidatensuche meldete 0x4FA 30|1 gegen DID 0xF443 (Mode-01-PID 0x43, absolute Last,
W·100/255 %). Von Hand, mit dem 0x4FA-Frame vor der Antwort: 164821 (n = 989, Grundrate 13,8 %) trifft Bit30 == (W ≥ 128)
zu 98,79 %, 172326 (n = 211, Grundrate 8,1 %) zu 98,58 %, beste Schwelle dort 120 (99,05 %). P(1) je Lastband: unter 40 %
0,00, 40–50 % 0,05/0,30, 50–60 % 0,94/1,00, ab 60 % 1,00. **Bit30 ist also ein Flag „absolute Last ≥ ~50 %“.** Das erklärt
H-B-04: das Pedal wirkt nur indirekt, die Last bleibt beim Loslassen kurz hoch und ist im Warmlauf bei wenig Pedal höher.
Bei W_max = 250 lässt sich die Schwelle 128 nicht von W-Bit7 trennen, eine Hysterese ist offen. Holdout: Logs nach dem 27.11.
mit F443 in der Rotation.

**Neu → H-B-06 (hypothese):** Die Kandidatensuche meldete 0x130 Teilfelder in Byte5–6 gegen 0xF40C (Drehzahl·4).
Das ist das schon bekannte `EngineRPM_related_2`, aber dekodiert liegt es bei **0,2499 × EngineRPM (0x202)** (162628,
IQR 0,0002). Die DBC-Skala 0,5 ist also um den Faktor 4 falsch, richtig sind 2 rpm/LSB. Gegen F40C nicht bitgleich
(floor(F40C/8) 51–54 %, ±2 LSB 92–94 %), also eigener Takt bzw. Filter. Betroffen ist nur die Testmodus-Liste
`LIVE_SIGNALS` („Drehzahl 0x130 (neu)“ in `dash_gui`/`can_backend`/`status_gui`), nicht die Fahranzeige. DBC erst nach Bestätigung ändern.

**Zurückgestellt** (nächste Läufe): 0x130 Bit63 und 0x166 Bit6 gegen 0xDA02 b1.0 (2 Logs, 95–97 %), 0x42B Byte1
(Bits 11–15) gegen 0xD993 Byte0 (2 Logs, r_pegel 0,96, nicht exakt), Einzelbits 0x130 40–42/52–55 gegen F40C (Teilbits der
Drehzahl, kein eigener Befund).

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. DBC und `status/can-open-fields.md` unverändert.

### Nachtrag: Antworten des Nutzers (2026-11-27)

- Die Dash-Fahranzeige hat kein 0x130-Drehzahlfeld, nur die Testmodus-Liste. Ein Sichtbeleg für H-B-06 entfällt. Die
  Hypothese bleibt offen, bis sie an neuen Logs bestätigt ist (Verhältnis zu 0x202 bzw. F40C).
- **Am 27.11. nachmittags lief die Klimaanlage** (162628, 164821, 172326). Die Zusatzlast des Kompressors passt
  qualitativ zur erhöhten Tiefpedal-Rate von H-B-04 (164821: 0,054) und dazu, dass Bit30 an der Last hängt (H-B-05).
  Einen Beleg liefert das nicht: Ein-/Aus-Zeiten sind unbekannt und es gibt keinen CAN-Anker für den Kompressor. Für H-B-05
  waren beide Herleitungslogs mit Klima, der Holdout sollte möglichst auch Fahrten ohne Klima enthalten.

## PCM-Bits: Tempomat widerlegt H-B-04, Kaltstart-Holdout H-B-01/H-B-06, neu H-B-07/H-B-08 (2026-11-28, Tageslauf)

**Untersucht:** fünf neue CAN-Logs vom 28.11. (120307 Kaltstart 3,8 min, 120849 30 min, 124031 ohne Motor, 222117
Kaltstart 9 min, 223258 21 min; Kaltstarts: Öl 0,6/1,0 °C, Kühlmittel 0/1 °C). Stufe 2: 42 199 Kampagnen-Anfragen,
davon 42 198 positiv, 0 NRC. Die Rotation ist einmal ganz herum und steht wieder in Gruppe 1. Abgefragt wurden heute
u. a. F443 (nur 120307), F4A4, F462, F465 und der 03xx-Block. Prüfskripte liegen nur im Scratch.

**Gesundheit:** Lambda/Klopfen 37,3–42,4/s, Poller-Antwortquote 99,97–100,00 %, keine `pcm_campaign_*`-Warnung. Alle
H-A1/H-A2-Prüfungen sind ohne Fehlframe. In 124031 gibt es eine defekte candump-Zeile (Log abgeschnitten, Motor aus,
harmlos).

**H-B-04 widerlegt (echter Widerspruch, kein Logfehler):** P(Bit30 | APP < 20 %) liegt bei 0,329 (120849), 0,371
(223258) und 0,074 (222117, Kaltstart). Aufgeteilt nach 0x0FD Bit61 (`CruiseActive_Inv`, 0 = Tempomat regelt): Mit
Tempomat ist P(1 | APP < 20 %) 0,768 bzw. 0,495, bei APP ≈ 0, ~4900 rpm und ~193 km/h. Ohne Tempomat ist es 0,015 bzw.
0,028. Der Tempomat hält also hohe Last ohne Pedal, und genau dann ist das Bit gesetzt. Die Pedal-Deutung ist damit
falsch. Die Last-Deutung von H-B-05 erklärt den Befund, ist an diesen Logs aber nicht geprüft, weil F443 hier nicht
abgefragt wurde. H-B-04 bleibt mit Begründung im Register stehen.

**H-B-05:** 120307 (Kaltstart) hat nur 188 F443-Antworten (Mindestzahl 200), wird also nicht gezählt. Informativ:
Bit30 == (W ≥ 128) zu 100,00 %, Grundrate 5,9 %.

**H-B-01 Holdout-Tag 1/3 inkl. Kaltstart:** 0x165 Byte6–7 == F4A4 Byte2–3 zu 98,72 % in 120849 (n 1645) und 99,19 % in
222117 (n 619, Kaltstart). Damit ist die bisher fehlende Kaltstart-Bedingung erfüllt.

**H-B-06 Holdout-Tag 1/3 inkl. Kaltstart:** Median W130·2/EngineRPM liegt bei 0,99976 / 0,99945 / 0,99962, IQR
0,0003–0,0010. Erfüllt in 120849, 222117 (Kaltstart) und 223258. Der F40C-Teil ist heute nicht prüfbar.

**Neu, Kandidaten (Herleitung 120307/120849, Holdout ab 29.11.):**
- **H-B-07:** 0x0FD Bit3 == F465 (Mode-01-PID 0x65) Byte1 Bit6, 121/121 bzw. 1266/1281 gleich. Das obere Nibble von
  F465 Byte1 läuft 0..6 und sieht nach einer Gangnummer aus (vgl. ND3-Repo „01 65 = empfohlener Gang“). Bedeutung und
  Feldbreite in 0x0FD sind offen.
- **H-B-08:** 0x20A Bit39 (`FuelNotCut_maybe`) und das invertierte Bit24 folgen dem Ist-Moment (F462 = PID 0x62):
  P(1 | Moment ≥ 6 %) 0,963/0,998, P(1 | 0 %) 0,077/0,061. Nicht bitgleich, die Übergänge sind offen.

**Belegt/verworfen:** nichts bestätigt, H-B-04 als Pedal-Deutung widerlegt (bleibt im Register). DBC und
`status/can-open-fields.md` unverändert.

## Tankstopps 28.11. und Intervall J (2026-11-28, Angaben des Nutzers)

- **12:07 Teilbetankung 5,32 l** (ausdrücklich *nachgetankt*, nicht voll, die erste bekannte Ausnahme von der
  Voll-Regel). Das Tankbuch hat sie als `resync` 13,63 → 19,5 l erkannt (+5,87 l), der Geber liegt also ~0,55 l über
  der getankten Menge. Kein Voll-Anker.
- **22:31 Vollbetankung 32,5 l**, im Tankbuch `refuel` vor 14,32 l (live, candump-2026-11-28_223258).
- **Intervall J (22.11. 18:37 → 28.11. 22:31):** getankt 5,32 + 32,5 = 37,82 l. Laut Tankbuch zählt der Zähler 36,30 l
  (4985/l, Summe aller Abnahmen inkl. Sprung beim resync, keine Lücke zwischen den Logs). Er liegt damit 1,5 l unter der
  getankten Menge, mit 4913/l wären es ≈ −1,0 l. Das ist nach G und I das dritte Intervall in Folge deutlich im Minus.
  Grobe Tankbuch-Rechnung, keine Nachrechnung aus dem candump. Skala bleibt 4985, die Entscheidung trifft der Nutzer.
- **Entscheidung (Nutzer, 28.11. abends): Skala 4913/l.** Umgesetzt in `can_backend.FUEL_STEPS_PER_L`,
  `build_datalake.FUEL_COUNTS_PER_G = 4913/745`, `SCHEMA_VERSIONS["can"]` 12 → 13 (der nächste Datalake-Bau liest
  alle CAN-Logs neu ein, `FuelRate_CAN` steigt um 1,5 %), DBC-Kommentar (extended), Status-Docs. `test_can_backend.py`
  grün. `fuel_ledger_backfill.py` mit 4913 neu gerechnet → `data/derived/fuel_ledger_backfill.jsonl`. **Nicht
  deployt:** Das Dash und das Tankbuch auf dem Pi rechnen weiter mit 4985, bis der Deploy freigegeben ist. Danach
  die nachberechneten Zeilen im Tankbuch auf dem Pi ersetzen und die Live-Zeilen behalten.

### Nachtrag: Antworten des Nutzers (2026-11-28)

- **Tempomat:** In 120849 und 223258 war der Tempomat an, wie aus 0x0FD Bit61 abgeleitet. Die Widerlegung von H-B-04
  bleibt so stehen. (Die Frage war unnötig, das Signal ist bestätigt. Solche Fragen stelle ich künftig nicht mehr.)
- **Klima:** Sie läuft fast immer mit, damit die Scheibe nicht beschlägt. Aus ist sie nur bei offenem Dach. Ein
  Klima-/Kompressor-Bit auf dem HS-CAN kennen wir nicht. Die DBC hat keins, und der Fahrzeugtest „Klima an/aus im Stand“
  aus `status/can-open-fields.md` ist noch nicht gefahren. Über das Dach lässt sich der Zustand trotzdem eingrenzen:
  `RoofGraphicStatus` (0x472, Bits 23|4) ist im Ruhezustand 0 und zeigt nur während einer Dachbewegung für ~10–20 s die
  Werte 2/10 bzw. 4/12. Das kam in 8 Logs vom 15.09. bis 01.10. vor, seitdem in keinem der 177 Logs mehr. Es zeigt also
  die Bewegung, nicht den Zustand offen/zu (welche Werte Öffnen und welche Schließen bedeuten, ist offen: am 01.10.
  kommt 4/12 zweimal nacheinander). Seit Oktober hat sich das Dach in keinem Log bewegt, alle Logs von Oktober und
  November laufen damit praktisch mit Klima. Für H-B-05 heißt das: Die Holdout-Logs „ohne Klima“ gibt es im Winter
  nicht. Das war ein Wunsch, keine Beweisbedingung. Die Bestätigung nach Regel 1 gilt dann für den Betrieb mit Klima.

## Sitzheizung Beifahrer: Bitsuche ohne Treffer (2026-11-28)

**Anlass:** Laut Nutzer wurde die Beifahrer-Sitzheizung am 28.11. in der ersten Fahrt (120307) kurz nach dem Motorstart
ein- und in der letzten Fahrt (223258, Annahofer Str. kurz vor Germendorf) ausgeschaltet. Sie lief also durch 120849,
124031 und 222117 durch.

**Suche** (Scratch, alle IDs in allen fünf Logs, jedes der 64 Bits): Gesucht war ein Bit, das in 223258 1–20 Mal wechselt
und am Ende anders steht als am Anfang, in den drei Logs dazwischen zu ≥ 95 % den Anfangswert von 223258 hat und in
120307 am Ende ebenfalls diesen Wert. Die strenge Variante, mit genau einem Einschalten in 120307 und konstantem Wert
dazwischen, fand nichts. Die gelockerte fand drei Bits, alle verworfen:
- 0x4F3 Byte4 Bit0: `AvgFuelConsumption` (Bordcomputer), ein Wertebit.
- 0x3D1 Byte4 Bit6: `DistanceToService_related`, ein Zählerbit.
- 0x35F Byte1 Bit6: Botschaft der Frontkamera (Verkehrszeichen). Das Bit wechselt in fast jedem Log (27.11., 26.11.,
  25.11.), meist in der ersten Minute, und steht dann nur 1–36 % der Zeit auf 1. Es gehört zur Zeichenerkennung.

**Ergebnis:** Auf dem HS-CAN gibt es kein Einzelbit, das dem Zustand der Sitzheizung folgt. Vermutlich ist sie direkt
verdrahtet oder läuft über einen anderen Bus (Karosserie), den der Pi nicht mitschneidet. Indirekt bliebe nur die
Stromaufnahme (0x45A `BattSensor_Current_raw_maybe`, 0x08A `DCDC_Field45_raw_maybe`, beide unkalibriert). Bei
laufendem Motor regeln Lichtmaschine und i-ELOOP einen Laststoß aber großteils aus. Klären ließe es nur der Standtest
aus `status/can-open-fields.md` (Punkt 1) mit notierten Schaltzeiten.
- **Deploy 28.11. 23:50 (nach Ja des Nutzers):** `8ccaf4f` auf dem Pi, `can_backend.py` neu gestartet (läuft, Log
  ohne Fehler). Im Tankbuch auf dem Pi sind die 230 nachberechneten Zeilen durch die Nachrechnung mit 4913/l ersetzt,
  die 132 Live-Zeilen bleiben (Sicherung `fuel_ledger.jsonl.bak-4985`). Der laufende Tankstand (40,8 l nach der
  Vollbetankung) wurde nicht angefasst. Der Unterschied seit dem Desaturierungsanker (42,6 l) liegt unter 0,03 l.

## Soft-Limiter in der Abendfahrt 28.11. (223258)

Vier Vollgaszüge über 6900/min (Datalake, `ecu_limiter_events.py` plus Verlauf von Hand):

| t | Gang | v | Eingriff ab | Moment am Ende | Gas weg bei |
|---|---|---|---|---|---|
| 234,6 s | 3 | 140 km/h | ~7090–7110/min (93 → 87 %, dann Rampe) | 53 % bei 7243/min | 7253/min |
| 357,7 s | 4 | 175 km/h | kein Eingriff (87–90 % bis 7130/min) | – | 7124/min |
| 565,7 s | 4 | 175 km/h | kein Eingriff (87 % bis 7132/min) | – | 7132/min |
| 894,2 s | 3 | 137 km/h | ~7110/min (90 → 84 %, dann Rampe) | 59 % bei 7187/min | ~7190/min |

Die Spitzen von 7419 und 7435/min in den beiden 4.-Gang-Zügen sind Hochdrehen beim Schalten (APP 0, Moment −12 %),
kein Limiter. Im 3. Gang setzt der Eingriff wieder knapp über 7100/min ein, wie bisher (Median 7144, Spanne 7085–7158;
das Skript nennt jetzt 7085/7113). Die 4.-Gang-Schwelle (~7165–7211) wurde mit 7130/min nicht erreicht.
- **Mittag 28.11. (120849):** nur ein Zug über 6900/min, im 4. Gang bei 175 km/h, unter Vollgas bis 7152/min und
  Moment 87–90 %, ohne Eingriff (der letzte Wert vor dem Gaswegnehmen ist 84 %, wahrscheinlich schon das
  Gaswegnehmen). 7427/min ist wieder Hochdrehen beim Schalten. 120307 erreichte höchstens 2871/min.
- **Blaues Blitzen im Dash auch mittags (Nutzer):** stimmt. Das Dash blinkt blau bei `rpm > 7000 & APP ≥ 99 &
  Drosselklappe < 90 %` (`dash_gui._is_limiter_active`), nicht nach dem Moment. In allen drei 4.-Gang-Zügen des
  28.11. (120849 bei 339,8 s, 223258 bei 358 s und 566 s) fällt die Drosselklappe unter Vollgas schon ab ~6750/min
  von 91,8 auf ~70 %, während das gemeldete Moment bei 87–90 % bleibt. Über 7000/min war das Dash damit jeweils
  ~0,8 s blau, obwohl es keinen Momenteingriff gab. Im 3. Gang bleibt die Klappe bis zum Momenteingriff bei 91,8 %
  und fällt erst mit ihm (~7100/min). Die blaue Anzeige ist also im 4. Gang kein Zeichen für den Moment-Limiter.
- **Klopfen? Nein.** `KnockRetard_CAN` (DID 0x03EC, ~40/s) ist in allen fünf Vollgaszügen des 28.11. (3. und 4. Gang)
  über das ganze Drehzahlband 5000–7250/min durchgehend 0,00. Der Kanal arbeitet: Im selben Log 120849 gibt es
  2874 Werte ≠ 0 bis −1,5° bei Teillast. **4. Gang, Klappe zu ab 6250–6750/min:** Die Luftmasse bleibt gleich
  (`MassAirFlow_CAN` 131–143 g/s, je Umdrehung 19–20 gegen 19–22 vorher), das Moment ebenso (87–92 %). Die
  Klappe nimmt also kaum Füllung weg. Im 3. Gang dagegen fallen beim Eingriff Moment (→ 76 % im Band
  7000–7250/min) und Luft je Umdrehung (18,0). Ansaugluft −6…+1 °C. Vermutung (unbestätigt): Bei kalter, dichter
  Luft regelt die ECU im 4. Gang auf eine Füll-/Momentgrenze, und die Klappe muss dafür nicht ganz offen sein.

## Frühes Klappe-Zu im 4./5. Gang gegen Luftzustand, alle Logs (2026-11-29)

Frage des Nutzers: Schließt die Klappe im 4. Gang nur bei kalter Luft so früh (6000–6750/min statt beim
Limiter ~7200)? Datalake, alle sauberen Vollgaszüge im 4./5. Gang mit offener Klappe bei 5000–6000/min (39 Züge,
Scratch `tpclose2/3.py`). „Früh zu“ heißt: ab einem 250er-Band ≥ 5500/min bis zum Schalten im Median < 85 %. Kurze
Einbrüche beim Gasgeben zählen nicht.

- **Früh zu (6 Züge, plus die beiden 4.-Gang-Züge 223258 bei 566 s und 120849 bei 339 s, die die Zugsuche nicht
  sauber trennt):** 03.11. 4. Gang ab 6750 (Ansaugluft 4 °C, 103 kPa), 23.11. 5. Gang ab 6000 (0 °C, 101), 26.11.
  5. ab 6000 (4 °C, 102), 28.11. 5. ab 5750/6000 (1/3 °C, 103), 28.11. 4. ab ~6000–6750 (−3 °C, 103). Klappe danach
  64–72 %, das Moment bleibt.
- **Nie bei warmer Luft:** 13 Züge September/Oktober bei 11–26 °C, alle offen bis zum Limiter bzw. bis zum Schalten
  (4. Gang bis 7000–7250, 5. Gang 27.09. bis 7000).
- **Aber nicht jeder kalte Zug:** 07.11. (2 °C, 102 kPa), 17.11. (6 °C, 99), 21./22.11. (6–10 °C, 100; acht Züge,
  5. Gang bis 6400), 24.11. (8 °C), 27.11. (5 °C, 102) bleiben offen.
- Trennt am besten nach **Luftdichte** p/(R·T): Die frühen Schließer liegen bei 1,28–1,33 kg/m³, die offenen
  kalten Züge bei 1,24–1,29 (07.11. mit 1,29 im Grenzbereich, 7000/min dort 89 %). Öltemperatur trennt nicht
  (62–106 °C auf beiden Seiten), ebenso wenig die Luft je Umdrehung bei offener Klappe (19–22).
- **Vermutung (Hypothese, n klein, Druck nur auf 1 kPa genau):** Ab einer Luftdichte von ~1,29 kg/m³ erreicht der
  Motor bei hoher Drehzahl eine Füll- bzw. Momentgrenze schon vor voll offener Klappe, und die ECU nimmt die Klappe
  zurück, ohne Moment abzugeben. Prüfbar an weiteren 4./5.-Gang-Zügen an kalten Hochdrucktagen gegen milde bzw.
  Tiefdrucktage.
- **Korrektur (gleicher Tag):** Der Luftdruck kommt vom CAN (0x166 `BARO_Barometric_pressure`, 0,1 kPa/LSB,
  `BarometricPressure_CAN`), nicht nur auf 1 kPa genau. Im Skript war er auf ganze kPa gerundet. Genau gerechnet
  (Median über 15 s ab Zugbeginn, Ansaugluft wie oben): früh zu 1,289–1,328 kg/m³ (03.11. 1,302; 23.11. 1,291;
  26.11. 1,289; 28.11. 1,302/1,310/1,328), offen 1,184–1,301 (07.11. 1,299; 27.11. 1,301; 04.11. 1,281; alle
  anderen ≤ 1,265). Unter ~1,28 schließt die Klappe also nie früh. Zwischen 1,29 und 1,30 kommt beides vor
  (07.11. und 27.11. offen, 4. Gang; 23./26.11. zu, 5. Gang). Die Dichte ist damit eine notwendige, aber keine
  hinreichende Bedingung. Ein zweiter Einfluss (Gang/Tempo, Trägheit des Ansaugluftfühlers, Kühlmittel) ist offen.
- **Lambda in den Zügen vom 28.11.:** Gemessen wird Lambda nur alle ~10 s (`LambdaMeasured_CAN`), das Soll-Lambda
  (`LambdaCommanded_CAN`, PID 0x44) dagegen mit ~40/s. Unter Vollgas läuft das Soll in jedem Zug in einer Rampe von
  ~0,98 auf den festen Boden **0,845** (Anfettung) und bleibt dort. Die Rampe dauert 2–4 s, eher nach Zeit als nach
  Drehzahl. Die gemessenen Einzelwerte passen dazu (0,834–0,893 unter Vollgas). Im **4. Gang** schließt die Klappe genau
  in dem 250er-Band, in dem das Soll 0,845 erreicht (mittags 6750, abends 6500/6750, einmal 250/min früher). Im
  5. Gang gleich oder 250–750/min später. Im **3. Gang** steht das Soll schon ab ~6250 auf 0,845, die Klappe bleibt aber
  offen bis zum Limiter (~7000–7100). Beim Limiter-Eingriff fällt das Soll kurz auf 0,815–0,822. Den
  Zeitzusammenhang „Anfettung voll, dann Klappe zu“ gibt es also nur im 4./5. Gang. Ein Hinweis auf Bauteilschutz
  (Abgas-/Kat-Temperaturmodell) bei langer Hochlast in den hohen Gängen? Ungeprüft. Die Kat-Temperatur wird nur
  alle 10 s abgefragt.

## Schwimmen bei ~190 km/h? Rückfahrt 28.11. (223258) gegen alle Reifensätze (2026-11-29)

Frage des Nutzers: Lässt sich auf der Rückfahrt bei ~190 km/h ein Schwimmen des Fahrzeugs in den Daten erkennen?
Methode (Scratch `wander.py`, Datalake): 10-s-Fenster, halb überlappend, auf geraden bzw. flachen Abschnitten
(|mittlere Gierrate| ≤ 1,5°/s, Lenkspanne ≤ 30°, v-Streuung ≤ 6 km/h). Je Fenster ohne Trend gerechnet:
Streuung von Lenkwinkel (`SteeringAngle_CAN`), Gierrate (`YawRate_CAN`) und Querbeschleunigung, dazu die Kohärenz
Lenkung → Gierrate bei 0,2–2 Hz. Liegt die Kohärenz niedrig und die Gierrate streut stark, bewegt sich das Auto ohne
Lenkeingriff (Wind, Fahrbahn, Reifen). 31 Logs mit > 175 km/h.

180–200 km/h (Quartile 25/50/75 %):

| Reifen | Fenster | Lenkung σ [°] | Gierrate σ [°/s] | Gier/Lenk | Kohärenz |
|---|---|---|---|---|---|
| NS-R2 (bis 01.10.) | 243 | 0,32/0,45/0,68 | 0,22/0,27/0,34 | 0,56 | 0,77 |
| Hankook Winter (01.10.–20.11.) | 125 | 0,32/0,51/0,79 | 0,20/0,25/0,32 | 0,50 | 0,77 |
| Falken HS02 (seit 20.11.) | 295 | 0,33/0,41/0,59 | 0,24/0,29/0,36 | 0,68 | 0,77 |
| davon 223258 | 75 | 0,35/0,45/0,59 | 0,25/0,29/0,34 | 0,63 | 0,82 |

- **Kein Schwimmen erkennbar.** Die Lenkkorrekturen sind winzig (σ ~0,45°, nahe der Auflösung von 0,1°). Die
  Gierrate streut mit 0,29°/s im Bereich der Sommerreifen (0,27), und die Kohärenz ist mit 0,82 sogar höher als im
  Mittel. Was das Auto giert, folgt also der Lenkung und nicht äußeren Störungen.
- Einziger Unterschied: Auf den neuen Falken giert das Auto **je Grad Lenkung mehr** (0,63–0,68 gegen 0,50 auf den
  abgefahrenen Hankook). Es reagiert eher direkter als schwammiger.
- Aktivste Fenster in 223258: 415–445 s und 685–740 s (193 km/h), Lenkung σ 0,7–0,96°, Gierrate σ 0,41–0,49°/s,
  Kohärenz 0,63–0,95. Das sind Korrekturen mit passender Gierreaktion, keine freie Gierbewegung.
- Nicht erfasst: Hub- und Nickbewegungen (Auftrieb an der Vorderachse), seitlicher Versatz in der Spur
  (`LaneOffset_Line1_maybe` steht nicht im Datalake), Böen.

### Nachtrag: Seitliches Pendeln („Sinus links/rechts“), Kamera und Spektren (2026-11-29)

Laut Nutzer fühlt sich das Auto bei ~190 km/h wie eine Sinusbewegung links/rechts an, leicht instabil, auch dem
Beifahrer aufgefallen. Scratch `sinus.py`/`lag.py`: 20-s-Fenster auf geraden Abschnitten, Band 0,3–3 Hz bzw.
0,3–1,2 Hz, je zwei bis vier Logs pro Reifensatz.

- **Kamera** (`LaneOffset_Line1_maybe`, ~16 Hz, 1 cm/LSB, Fenster mit Spurwechsel-Sprung verworfen):
  Spurversatz im Band 0,3–3 Hz 1,4–1,6 cm RMS bei 180–200 km/h, auf NS-R2 und Hankook 1,4–1,6 cm. Kein Spitzenwert
  im Spektrum, nur langsame Drift. Ein Pendeln in der Spur sieht die Kamera nicht. Bei der Auflösung von 1 cm wären
  wenige Zentimeter aber auch kaum zu trennen.
- **Querbeschleunigung 0,3–1,2 Hz, 180–200 km/h:** Falken 14,3–15,2 mg RMS (Spitze-Spitze im Median 71–77 mg,
  einzelne Fenster bis 124–169 mg), NS-R2 11,0–11,8 mg (55–63, max 83–108), Hankook 10,9–12,0 mg (60–62, max
  64–109). **Auf den Falken etwa 25–35 % mehr**, vor allem bei 0,3–1,0 Hz (Spektrum: 0,3–0,6 Hz 10,2 gegen
  7,2–7,6 mg). Bei 120–150 km/h ist kein Unterschied zu sehen (8,3–9,2 gegen 7,1–8,1 mg).
- **Gierrate im selben Band:** Falken 0,19–0,21°/s, NS-R2 0,11–0,13, Hankook 0,13–0,14, also **+50–80 %**. Die
  Lenkbewegung ist gleich (0,20–0,24° RMS). Lenkung und Gierrate korrelieren mit −0,79…−0,86 (Vorzeichen: Lenkwinkel
  + = rechts), der Versatz liegt bei 0,00–0,06 s. Die Gierbewegung folgt also unmittelbar den kleinen Lenkkorrekturen.
  Das Auto pendelt nicht von selbst, es setzt die Korrekturen aber stärker um: **Gier je Grad Lenkung 0,81–0,96
  (Falken) gegen 0,55–0,61** (NS-R2, Hankook).
- **Reifendruck** (TPMS) unauffällig: 28.11. 2,18–2,25 bar an allen vier Rädern, vorne gleich hinten.
- **Deutung:** Das gespürte Pendeln ist eine ~0,4–0,8-Hz-Gier- und Querbewegung, die durch die normalen
  Mikro-Lenkkorrekturen angeregt wird. Auf den neuen Falken ist die Gierverstärkung bei hohem Tempo deutlich größer
  als auf den beiden früheren Sätzen. Das passt zu einem „nervösen“ bzw. leicht instabil wirkenden Auto: weniger
  Untersteuer-Reserve bei hohem Tempo, z. B. durch die Seitensteifigkeit vorne gegen hinten. Die Ursache (Reifenaufbau,
  Laufrichtung, Spur, Profil im Neuzustand) lässt sich aus den Daten nicht trennen.

## PCM-Bits: Kaltstart-Holdout H-B-02/H-B-03, Tag 2 H-B-06, neu H-B-09 Gangnummer 0x165 (2026-11-30, Tageslauf)

**Untersucht:** fünf neue CAN-Logs vom 30.11. (080808 Kaltstart, Öl −2,1 °C, 50 min; 143248 65 min, Öl 27,5 °C;
155654 3 min; 161047 8 min; 162650 8 min, die letzten drei warm). Stufe 2: 94 010 Kampagnen-Anfragen, davon 94 009
positiv, 0 NRC. Rotationsgruppe jetzt 10. Abgefragt wurden heute u. a. 0x0478 (080808 n 1140, 143248 n 252) und 0x0914,
**nicht** F4A4, F443, F40C, F462, F465. Prüfskripte nur im Scratch (`hb_check.py` um H-B-02/03 erweitert, `c1985.py`,
`g165.py`).

**Gesundheit:** Lambda/Klopfen 39,4–43,9/s, Poller-Antwortquote 99,96–100,00 %, keine `pcm_campaign_*`-Warnung, alle
H-A1/H-A2-Prüfungen ohne Fehlframe. Taktabweichungen H-A1-15/16/19/21/22 in 161047/162650 −25 bis −48 ppm (ℹ️,
Einzellogs mit 8 min, Muster wie 27.11.). Eine defekte candump-Zeile in 080808.

**H-B-02 Holdout-Tag 2/3 inkl. Kaltstart:** r 0,9982 / 0,9988, Steigung 0,9979 / 0,9998 × 250/65536, Byte0 max 249
(080808 Kaltstart / 143248). Weiter nicht bitgleich (floor-Formel 76–78 %).

**H-B-03 Holdout-Tag 2/3 inkl. Kaltstart:** 0x130 Byte7 == round(W(0x0478)·200/65536) zu 99,65 % (080808, Kaltstart)
und 100,00 % (143248), Maximum 200.

**H-B-06 Holdout-Tag 2/3 (Verhältnisteil) inkl. Kaltstart:** Median W130·2/EngineRPM 0,99945–0,99947, IQR
0,0005–0,0006 in 080808, 143248, 161047, 162650; 155654 (2,6 min) nicht gezählt (0,99912). F40C-Teil nicht prüfbar.

**H-B-01, H-B-05, H-B-07, H-B-08:** Anker heute nicht in der Rotation, kein Fortschritt. H-B-04 (widerlegt,
informativ): ohne Tempomat P(1 | APP < 20 %) 0,012–0,024, passt zur Last-Deutung.

**Kandidatensuche:** 81 Kandidaten (58 am 28.11.), 29 neu. Von Hand geprüft:
- **H-B-09 neu (Kandidat):** 0x165 Byte4 Bits 7..5 (39|3, in der DBC unbelegt) == DID 0x1985 Byte0, in 151456 1403/1404
  diagonal, Werte 0..6. Drehzahl/v je Wert: 1 → 130,7, 2 → 76,4, 3 → 51,8, 4 → 40,6, 5 → 32,7, 6 → 25,4 rpm/(km/h),
  also eine Gangnummer. Sie ist **nicht** dieselbe wie `MT_Gear_Actual` (0x0FD 19|3): gleich nur in 85,5 % (151456)
  bzw. 93,1 % (080808). Die Abweichungen sind vor allem 0x165 = 1 bei `MT_Gear_Actual` = 0 (Stand, Anfahren) und
  0x165 = 0 bei erkanntem Gang (vermutlich Kupplung getreten bzw. Schalten). Bedeutung offen, Holdout ab Logs nach dem
  30.11. mit 0x1985 in der Rotation.
- Noch nicht von Hand geprüft (nächster Lauf): 0x130 Byte7 / 0x166 Byte0 gegen 0x1E04 (vermutlich ein zweites
  Kupplungspedal-Wort, bestätigt H-B-02/03 nur indirekt, keine neuen Bits), 0x4FA Bit30 gegen 0x036C (Lastflag, vgl.
  H-B-05), 0x42B Bit7 gegen 0x0378 (OBDb: „Generator control“).

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. DBC unverändert. H-B-02/03/06 brauchen noch einen
Holdout-Tag, dann ist Regel 1 für sie erfüllt.

## Dash 2: skaliert mit der Fenstergröße, Testmodus raus (2026-11-30)

**Anlass:** Das Display im Auto ist ein 10"-Panel (EDID „MPI7002“, 180×130 mm). Der Compositor betreibt es mit
1920×1080, und `dash_gui.py` übernimmt im Vollbild genau diese Größe. Zum Test lief das Dash auf dem Pi als
1024×600-Fenster (7"-Emulation): `~/.kivy/config.ini` 1024×600, `wlr-randr --scale 1.3` (1024 logische Pixel ≈ 7"
auf dem 10"-Panel), `MX5_FULLSCREEN=0`. Ergebnis: Schrift und Kacheln überlappen. Ursache: Dash 1 rechnet fast alle
Größen in festen Pixeln für 1920×1080 (Höhen, Breiten, Abstände, Schrift in `sp` bei Dichte 1, Rahmenradius,
Strichstärke, LED-Durchmesser 104 px usw.).

**Wunsch des Nutzers:** bei 1920×1080 optisch unverändert, sonst mit dem Fenster wachsen oder schrumpfen, mit
gleichen Proportionen. Rückfall auf Dash 1 muss jederzeit gehen.

**Umsetzung (`scripts/dash2_gui.py`, neu; `dash_gui.py` unverändert):**
- Jede feste Größe aus Dash 1 gilt als Wert bei 1920×1080 und wird mit s = min(B/1920, H/1080) multipliziert. Das
  gilt auch für die Schrift: sie wird in der neuen Größe gerastert und nicht als Bild gestaucht. Helfer
  `scaled(widget, height=…, font_size=…)` merkt sich die Basiswerte (WeakKeyDictionary) und setzt sie bei jedem
  Wechsel von `UI.s` neu. Rahmen (Radius 8, Strich 1,2), Segmentlücke im Drehzahlbalken und der rote Trenner
  unter km/h (Breite von „188“ in der Hero-Schrift) rechnen in ihrem Redraw mit `UI.s`.
- Das Dash liegt als 16:9-Fläche mittig im Fenster, also mit Rändern in `BG`, wenn das Seitenverhältnis abweicht.
  Bei 1024×600 sind das 1024×576 mit 12 px Rand oben und unten.
- Logik (refresh, Simulation, Zustandswechsel, Plugins) erbt Dash 2 von Dash 1. Neu geschrieben sind nur die
  `__init__`-Layouts. Die Dash-1-Basisklassen sind beim Import fest gebunden (`_Panel1`, `_TpmsCarView1`).
- **Testmodus (Checkliste) entfernt** (Nutzer: uralt, ungenutzt): kein Screen, kein Knopf „Testmodus starten“.
  In Dash 1 bleibt er, bis Dash 1 ganz rausfliegt.
- **Gefundener Fehler beim Umskalieren:** Beim Verkleinern meldet das Fenster (Xwayland) die Größen kurz
  hintereinander als 1024 → 1920 → 1024. Kivys Layout-Trigger ließ den sichtbaren Screen und das Fenster-Layout
  dann auf der vorletzten Größe stehen. Abhilfe: In `_fit_window` werden Wurzel-Layout und ScreenManager sofort
  gesetzt und `sm.do_layout()` direkt aufgerufen.
- Plugins (ETS2) bauen ihre Screens selbst und skalieren nur, wenn sie `dash2_gui.UI.s` beachten. Noch nicht
  angepasst, bei 1920×1080 ohne Belang.

**Prüfung (lokal, Kivy 2.3.1 wie auf dem Pi, Python 3.12 in einer Wegwerf-venv):**
- Prüfskript rendert Status-, Drive- und (nur Dash 1) Testmodus-Screen mit festen Werten und fester Uhrzeit,
  exportiert über `export_to_png` (der Framebuffer-Screenshot war nach Größenwechseln unzuverlässig).
- **1920×1080: Dash 1 und Dash 2 pixelgleich**, 0 von 2 073 600 Pixeln abweichend, Status- und Drive-Screen.
  Der Testmodus war vor dem Entfernen ebenfalls pixelgleich.
- Start in 1920×1080, dann Fenster auf 1024×600 verkleinern = pixelgleich zum direkten Start in 1024×600, mit
  festem und mit veränderbarem Fenster. 1280×800 (16:10) ergibt Ränder oben und unten, sonst dasselbe Bild.
- `test_dash2_gui.py`: 6 neue Tests (Skalenrechnung, Schrift/Höhe/Rahmen folgen `UI.s`, Trennerbreite, kein
  Testmodus-Knopf) und alle 47 Tests aus `test_dash_gui.py` noch einmal mit den Dash-2-Klassen. Alle grün, Dash 1
  weiter 47/47.
- Nebenbefund, unverändert übernommen: Im Testmodus von Dash 1 überlappt die Livewerte-Tabelle die
  Pedal-Kacheln (fest 20 px je Zeile, zu wenig Platz). Mit dem Testmodus in Dash 2 erledigt.

**Umschalten:** `canlogs-autostart.sh` startet `dash2_gui.py`, außer `/home/pi/canlogs/dash_version` enthält `1`
(dann Dash 1). Die Datei liegt auf dem Stick, das Zurückschalten braucht also kein `overlayroot-chroot`. Einmalig
nötig: Symlinks `dash2_gui.py`/`test_dash2_gui.py` in `canlogs/` und das neue `canlogs-autostart.sh` nach
`/usr/local/bin/` (SETUP.md, „Dash 1 / Dash 2“).

**Probelauf auf dem Pi (20:04–20:06, ohne Deploy):** `dash2_gui.py` aus `/tmp/dash2test` (Symlinks auf
`repo/scripts/dash_gui.py`, `fonts`, `lamps`, `mx5_top_view.png`), Dash 1 so lange gestoppt. Der deployte
`dash_gui.py` (8ccaf4f) ist gleich dem lokalen.
- Vollbild 1920×1080: startet ohne Fehler, gleiches Layout wie Dash 1 (Pixelvergleich hier nicht möglich, Live-Werte
  und Screen unterschiedlich: Dash 1 stand auf Status, Dash 2 auf Drive).
- 7"-Fenster (1024×600, Skalierung 1,3): wie lokal, alle Kacheln passend, Schrift scharf.
- **Ungeklärt:** 10 s nach dem Start von Dash 2 lief eine Simulation an (`candump-2026-11-30_143248`, Kind des
  Dash-2-Prozesses, 20:04:44). Im Code startet sie nur ein Tipp auf den Sim-Knopf, und ohne Tipp auf eine Zeile
  wäre das neueste Log (16:26:50) gewählt worden. Also zwei Touch-Eingaben, Nutzer gefragt.
- Danach zurückgestellt: Skalierung 1, `config.ini` wie vorher, Dash 1 im Vollbild unter `respawn.sh` (Simulation
  läuft weiter, Dash 1 zeigt den Beenden-Knopf).

**Stand:** im Repo, **nicht deployt**. Offen: Deploy (Symlinks, `canlogs-autostart.sh` per `overlayroot-chroot`,
Neustart), Touch im Fenstermodus.

**Nachtrag (abends): Plugins ohne Knopf, die sich selbst zeigen (nur Dash 2).** `mx5_plugin.py` darf zusätzlich
`BUTTON = False` (kein Knopf auf dem Status-Screen) und `wants_screen() -> bool` haben. Das Dash fragt alle 0,2 s
und zeigt den Screen, solange True kommt. Vorrang: Fahrt > per Knopf geöffnetes Plugin > Plugin, das sich zeigen
will > Status-Screen. „Zurück“ schließt es, bis `wants_screen()` einmal False war, sonst käme es sofort wieder.
Eine Ausnahme in `wants_screen()` zählt als False und landet im Log. 4 neue Tests (57 insgesamt grün, dreimal
hintereinander). Ein Lauf vorher scheiterte einmal an `test_sim_loop_replays_whole_log_until_stopped`
(Dash 1, echte Prozesse mit `sleep`, zeitabhängig), danach nicht mehr reproduzierbar.
Das ETS2-Plugin (eigenes Repo) skaliert noch nicht mit, Anpassung dort. Vertrag in SETUP.md, „Dash-Plugins“.

**Nachtrag 2: `import dash2_gui` im Plugin sah eine Kopie.** Läuft Dash 2 als Skript, heißt das Modul `__main__`.
`import dash2_gui` in einem Plugin lud deshalb eine zweite Kopie mit eigenem `UI`, deren Faktor fest auf 1,0 blieb.
Ein Plugin, das sich an die Doku hielt, skalierte also nicht (an einem Plugin aufgefallen). Fix: `dash2_gui.py`
trägt sich beim Skriptstart als Erstes in `sys.modules["dash2_gui"]` ein. Geprüft mit einem Test-Plugin im
echten Skriptstart (Fenster 800×600): vorher Plugin 1,0 / Dash 0,4167 und verschiedene `UI`-Objekte, nachher
dasselbe Objekt und 0,4167. Der Test dazu (`test_plugin_importing_dash2_gui_sees_the_running_scale`) startet das
Skript, braucht ein Display und schlägt ohne den Fix fehl. 58 Tests grün.

**Deploy (20:40–20:43):** Commit `71afe44` auf Branch `dash2-2026-11-30`, nach GitHub gepusht, dann
`git push car HEAD:deployed` (Fast-Forward von `8ccaf4f`). Symlinks `dash2_gui.py`/`test_dash2_gui.py` in
`canlogs/` angelegt, Tests auf dem Pi grün (`test_dash_gui.py`, `test_dash2_gui.py`; der Skripttest ist ohne Display
übersprungen). `canlogs-autostart.sh` per `overlayroot-chroot` in die SD-Basis (im Chroot ist der Stick nicht
eingehängt, darum per `tar`-Pipe wie in SETUP.md). Neustart: Dash 2 kommt über den Autostart, Status-Screen wie
bisher mit ETS2-Knopf, keine Plugin-Fehler im Log, `/media/root-ro` wieder ro. Vorher geprüft: kein candump, keine
Simulation.

## PCM-Bits: H-B-06 Holdout-Tag 3 und erster F40C-Vergleich, Kandidat 0x4FA Bit30/F404 verworfen (2026-12-01, Tageslauf)

**Untersucht:** vier neue CAN-Logs vom 01.12. (081719 39 min; 143246 63 min; 164836 7 min; 171802 6 min). Stufe 2:
74 887 Kampagnen-Anfragen, alle positiv, 0 NRC. Rotationsgruppe jetzt 17. Abgefragt wurden heute u. a. F40C
(143246 n 336, 164836 n 618, 171802 n 435) und F404 (143246 n 1409), **nicht** 0x0478, F4A4, F443, F462, F465, 0x1985,
0x0914. Prüfskripte nur im Scratch (`hb06.py`, `hb06b.py`, `f404.py`).

**Gesundheit:** Lambda/Klopfen 39,9–42,0/s, Poller-Antwortquote 99,99–100,00 %, keine `pcm_campaign_*`-Warnung, keine
`pcm_hypothesis_violated`. Taktabweichung H-A1-07 +176,9 ppm und H-A1-21 −26,9 ppm nur in 164836 (ℹ️, 7-min-Log).
Je eine defekte candump-Zeile in 081719 und 164836.

**H-B-06 Verhältnisteil Holdout-Tag 3/3:** Median W130·2/EngineRPM 0,99950–0,99954, IQR 0,00056–0,00069 in allen vier
Logs (alle ≥ 5 min). Zusammen mit 28.11. (Kaltstart 222117) und 30.11. (Kaltstart 080808) sind damit drei Tage erfüllt.
**F40C-Teil erstmals prüfbar:** |W130 − F40C/8| ≤ 2 in 91,67 % (143246), **89,81 %** (164836) und 93,56 % (171802).
Die Ausreißer liegen nur bei schnellem Drehzahlwechsel (Median |dn/dt| 580–960 rpm/s gegen 26–43 rpm/s bei den Treffern);
bei |dn/dt| < 200 rpm/s stimmen 96,7–100 %. Das ist Zeitabgleich zwischen Diagnoseantwort und Broadcast, kein
Skalenwiderspruch. floor-gleich wie bei der Herleitung nur 46–57 %. Formal ist die F40C-Teilvorhersage in 164836
knapp verfehlt, deshalb bleibt H-B-06 auf „hypothese“; ob die Bestätigung trotzdem gilt, entscheidet der Nutzer.

**Neuer Kandidat 0x4FA Bit30 gegen F404 Byte0 Bit7 (berechnete Last ≥ 50 %), verworfen (V-B-01):** an 143246
(Grundrate Bit30 0,032) beste Schwelle L ≥ 141 mit 99,08 % gleich, P(1 | L ≥ 141) nur 0,848 (n 46), Fehltreffer
gehäuft bei L 128–152 mit Bit 0. Die absolute Last (H-B-05, F443) erklärt das Bit deutlich besser; der Treffer kommt
über die Korrelation beider Lastgrößen zustande. H-B-05 bleibt, ohne F443 heute kein Fortschritt.

**H-B-01/02/03/05/07/08/09, H-P0-01/02:** Anker heute nicht in der Rotation, kein Fortschritt. Die drei am 30.11.
vorgemerkten Kandidaten (0x1E04, 0x036C, 0x0378) sind weiter nicht von Hand geprüft.

**Belegt/verworfen:** nichts bestätigt, V-B-01 verworfen. DBC unverändert.

### Wochenbilanz (01.12., eine Woche nach 24.11.)

| Klasse | bestätigt | in Prüfung (Register) |
|---|---|---|
| 1 Messwert | 0 | 48 Bits: H-B-01 0x165 B6–7 (16), H-B-02 0x166 B0 (8), H-B-03 0x130 B7 (8), H-B-06 0x130 B5–6 (16) |
| 2 Zustand/Flag | 1 (H-A2-07) | 7 Bits: H-B-05 0x4FA Bit30, H-B-07 0x0FD Bit3, H-B-08 0x20A Bit39/24, H-B-09 0x165 Bits 39..37 |
| 3 Zähler/Prüfsumme | 48 (A2, 22.11.) | – |
| 4 Konstante/Reserve | H-A2-06 (0x4FA B7) | nicht getrennt gezählt |
| 5 Rest | – | – |

Fortschritt je ID: Bewegung nur bei 0x130 (B5–7, je 3/3 bzw. 2/3 Holdout-Tage), 0x166 B0, 0x165 (B4, B6–7), 0x4FA Bit30,
0x0FD Bit3, 0x20A. Bei 0x4DA, 0x4FE, 0x4D4, 0x42B, 0x21F noch kein Kandidat aus der Kampagne. Die Zahl der offenen
Bits (278 am 22.11.) ist nicht neu gerechnet, weil noch nichts aus der Kampagne bestätigt ist. Engpass ist die Rotation:
die Anker-DIDs der offenen Hypothesen (0x0478, F4A4, F443, F462, F465, 0x1985) kommen nur alle paar Tage dran.

### Nachtrag 01.12.: H-B-06 bestätigt (Nutzer-Ja)

Auf die Rückfrage im Tageslauf hat der Nutzer H-B-06 bestätigt: der Verhältnisteil hält an 3 Holdout-Tagen inkl.
Kaltstart, die F40C-Teilabweichung in 164836 (89,81 %) gilt als Zeitabgleich bei schnellem Drehzahlwechsel. Register:
H-B-06 → „bestaetigt“, Klasse 1, 16 Bits (0x130 Byte5–6). DBC: `EngineRPM_related_2` Skala 0,5 → **2,0 rpm/LSB**,
Kommentar ergänzt (Name unverändert, damit `dash_gui`/`can_backend`/`status_gui` LIVE_SIGNALS und
`can_retest_maybe_signals.py` weiter passen). Probe: Rohwert 0x017F → 766 rpm (F40C damals 767,5). Auf dem Pi erst mit
dem nächsten Deploy wirksam; betrifft dort nur die Testmodus-Liste, nicht die Fahranzeige. Nicht committet.

## PCM-Bits Tageslauf 02.12.2026

Vier neue Logs (074006 82 min Motor, Kaltstart Kühlmittel 1 °C; 145918 39 min; 161500/162743 je 3 min). Gesundheit
sauber (Poller 100 %, Lambda/Klopfen 40–44/s, 0 NRC), keine `pcm_campaign_*`-Warnung, keine A1/A2-Verletzung.
Anker der offenen Hypothesen nur in **074006** (Rotationsgruppe mit F4A4/F4A6/F443/F462/F465); die anderen drei Logs
ohne passende DID. Prüfskript im Scratch (wie 28.11./30.11., erweitert um F465/F462/F4A6).

**Holdout-Fortschritt (074006, Kaltstart):**
- H-B-01 (0x165 B6–7 = F4A4 B2–3): bitgleich 98,94 % (n 2268) → **Tag 2/3**.
- H-B-07 (0x0FD Bit3 = F465 B1 Bit6): 99,72 % gleich bei Anker-Grundrate 0,092 (n 1411) → **Tag 1/3 inkl. Kaltstart**.
  Nebenbefund: F465 B1>>4 ist in 81 % der Abtastungen 0, sonst fast immer „aktueller Gang + 1“ (5 ↔ 4., 6 ↔ 5./4.,
  4 ↔ 3., 3 ↔ 2.) – sieht nach Hochschalt-Empfehlung aus (0 = keine). Nur Deutung, nicht geprüft.
- H-P0-02 (Mode-01 0xA6 = km × 10): F4A6/10 − C001_ODO in −0,10…+0,90 km (n 2267), ODO = abgerundeter Wert,
  monoton → **Tag 1/3 inkl. Kaltstart**.
- H-B-05 (0x4FA Bit30 = abs. Last ≥ 50 %): **nicht gezählt**, Grundrate 0,040 < 5 % (Vorbedingung). Informativ alle
  Teilwerte im Sinne der Hypothese: 99,79 % gleich, P(1|W<102) 0,001, P(1|W≥141) 0,978 (n 46).
- H-P0-01 (Mode-01 0xA4 = Ist-Gang): Übersetzung je Gang konstant (5087/2991/2035/1594/1286/1000), Gang ==
  MT_Gear_Actual in 94,33 % (n 1675). Stützt die Deutung; die Vorhersage hat keine Quote, bleibt Kandidat.

**H-B-08 am Holdout verletzt (kein Logfehler):** P(Bit39=1 | Moment ≥ 6 %) 0,995 und Bit24 == NOT Bit39 100 % erfüllt,
aber P(1 | Moment == 0 %) **0,328** (n 64) statt ≤ 0,10. Nach Zeit seit letzter Abtastung mit Moment > 0 (F462 alle
~0,63 s): 0–1 s 0,562, 1–2 s 0,105, 2–4 s 0,100, > 4 s 0,000. Das Bit fällt erst ~1–2 s nach Moment 0, also eher
„Schubabschaltung aktiv“ mit Verzögerung (passt zum DBC-Namen FuelNotCut) als Vorzeichen des Moments. Kandidat bleibt,
Vorhersage nicht gelockert; neue Deutung braucht einen eigenen Anker (z. B. Kraftstoffzähler 0x420). Passend dazu ist
0x20A 24|1 gegen F462 aus der Kandidatenliste gefallen.

**Kandidatenliste:** 81 → 76. Neu nur 0x20A 1|10 gegen 22:0304 B0 (nur Korrelation, r_pegel ≥ 0,93, exakt 0;
0304 B0 mit 11 Werten) – nicht von Hand geprüft, ebenso weiter offen 0x1E04/0x036C/0x0378 (vorgemerkt 30.11.).
Weggefallen u. a. 0x4FA 30|1 gegen F443 (heutige niedrige Grundrate) und 0x200 7|16/39|1 gegen F462.

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. DBC und `status/can-open-fields.md` unverändert.

## PCM-Bits Tageslauf 03.12.2026

Zwei neue Logs (081511 38 min Motor, 170407 40 min). Gesundheit sauber (Poller 100 %, Lambda/Klopfen 40,4–40,6/s,
0 NRC), keine `pcm_campaign_*`-Warnung, keine A1/A2-Verletzung. Anker offener Hypothesen: **0x0478** in 081511
(1416 Antworten), **0x1985** und 0x1E04 in 170407 (je ~1407). Prüfskript im Scratch (wie 30.11./02.12.).
Nebenbei: `drivetrain_model_validation.py` lief heute in den 1800-s-Timeout (script_error), ohne Bezug zur Kampagne.

**Holdout-Fortschritt:**
- H-B-03 (0x130 B7 = round(W(0x0478)·200/65536)): bitgleich **100,00 %** (Frame davor/danach; nur davor 92,16 %),
  B7 max 200 (n 1416) → **Tag 3/3**. Regel 1 erfüllt (25.11./30.11./03.12., Kaltstart 30.11.).
- H-B-02 (0x166 B0 ≈ W(0x0478)·250/65536): r 0,9981, auf Differenzen 0,9770, Steigung 0,9967 × 250/65536 (−0,3 %),
  B0 max 249 (n 1416); floor-Formel 90,8 % gleich, weiter nicht bitgleich → **Tag 3/3**. Regel 1 erfüllt, aber nur
  als Korrelation (keine exakte Abbildung, Regel 2).
- H-B-09 (0x165 B4>>5 = DID 0x1985 B0): 99,93 % gleich mit Frame davor, 100 % mit davor/danach (n 1407), alle Werte
  0..6 vertreten, einzige Abweichung 6→0 → **Tag 1/3** (kein Kaltstart). Gegen MT_Gear_Actual (0x0FD 19|3) 92,1 %;
  von 111 Abweichungen sind mindestens 106 vom Typ 1985 = 0 bei MT = Gang, 69–74 mit Kupplung > 50 % (0x130 B7 > 100). Stützt die
  Deutung „Gang mit Kupplungsbedingung“ (0 = ausgekuppelt/N), der Rest ist nicht geprüft.

**Nicht geprüft:** 0x1E04 (vorgemerkt 30.11.) lag in 170407 vor, ebenso weiter offen 0x036C/0x0378 und 0x20A 1|10.
Kandidatenliste unverändert 76 (50 exakt) über 174 Logs.

**Belegt/verworfen:** nichts. H-B-02/H-B-03 sind reif für „bestätigt“, Stand bleibt „hypothese“ bis zum Nutzer-Ja
(wie bei H-B-06). DBC und `status/can-open-fields.md` unverändert.

### Nachtrag 03.12.: H-B-02 und H-B-03 bestätigt (Nutzer-Ja)

Auf die Rückfrage im Tageslauf hat der Nutzer beide bestätigt. Register: H-B-02 und H-B-03 → „bestaetigt“, Klasse 1,
je 8 Bits. DBC:
- `Clutch_Pedal_Position_raw` (0x130 63|8): bleibt Rohwert (1,0), weil `dash_gui`/`can_backend` und der Datalake-Kanal
  `ClutchPosition_CAN_raw` den Rohwert erwarten; Bereich 0..199 → 0..200, Kommentar „BESTAETIGT“ (% = raw/2 exakt).
- `Clutch_Pedal_Position_related_2` (0x166 7|8): Skala 1,25 → **0,4 %/LSB**, Einheit %, Bereich 0..100; Name unverändert
  (LIVE_SIGNALS-Testliste, `can_retest_maybe_signals.py`). Probe: Rohwert 249 → 99,6 %. Die alte Skala 1,25 stammte aus
  der Regression gegen 0x130 in falscher Richtung (0x166 = 1,248 × 0x130, nicht umgekehrt).
Nicht im Datalake gemappt, daher keine Neuberechnung nötig. Auf dem Pi erst mit dem nächsten Deploy wirksam (nur die
Testmodus-Liste). Nicht committet.

## PCM-Bits Tageslauf 06.12.2026

Drei neue Logs (142622 7 min Motor, 143537 16 min, 145455 18 min mit Beifahrer). Gesundheit sauber (Poller 100 %,
Lambda/Klopfen 40,5–40,9/s, 0 NRC), keine `pcm_campaign_*`-Warnung, keine Hypothesen-Verletzung (34 geprüft).
Die ℹ️-Taktabweichungen (+215…+228 ppm, H-A1-08 −129 ppm) betreffen nur 142622, das Log mit dem Uhrsprung −6,88 s
(clockjump-20261206-142739, `clock_state=rtc`). Fast gleicher Versatz über alle Sender spricht für die Pi-Uhr
(Nachstellen nach dem Sprung), nicht für das PCM. Nicht weiter verfolgt, weil es nur ein Einzellog ist.
Rotation heute: F401–F40F (142622/143537), F413–F433 und F441–F44C (145455). Von den Ankern offener Hypothesen liegt
nur **F443** vor (145455, n 526). Prüfskript im Scratch: 0x4FA-Frame davor, Zeitbezug per Versatz geprüft.

**Holdout-Fortschritt:**
- H-B-05 (0x4FA Bit30 = W(F443) ≥ 128): Grundrate 0,234 (Vorbedingung ≥ 5 % erfüllt), gleich **97,53 %** (≥ 97 %),
  P(1|W<102) 0,000 (n 321, ≤ 0,02), P(1|W≥141) 0,968 (n 31, ≥ 0,95), Wmax 225. Versatz ±0,5 s: 94,5–94,7 %,
  ±2 s: 86–87 %, Maximum bei 0. Vorhersage erfüllt → **Tag 1/3**, kein Kaltstart (zweite Fahrt des Tages).
  Knapp über der 97-%-Schwelle; die Abweichungen sind nicht nach Lastband aufgeschlüsselt (Hysterese weiter offen).

**Nicht geprüft:** 0x1E04/0x036C/0x0378 und 0x20A 1|10 (vorgemerkt), kamen heute nicht in der Rotation vor.
Kandidatenliste 76 (50 exakt) über 183 Logs, gegenüber dem 05.12. unverändert.
Die Logs vom 04./05.12. haben keinen eigenen Abschnitt hier. Ihre Rotation (C1xx/D9xx/DAxx/DBxx/F401–F404) enthielt
keinen Anker offener Hypothesen.

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` unverändert.

## Tankstopps 06./07.12. und Intervall K (2026-12-07, Angaben des Nutzers)

- **06.12. 14:35 Teilbetankung 6,0 l** (nachgetankt, kein Voll-Anker). Das Tankbuch hat sie als `resync` 9,8 → 16,2 l
  erkannt (+6,4 l). Der Geber liegt also ~0,4 l über der getankten Menge (am 28.11. waren es ~0,55 l).
- **07.12. 08:49 Vollbetankung 35,33 l**, im Tankbuch `refuel` vor 11,37 l (live, candump-2026-12-07_085110).
- **Intervall K (28.11. 22:31 → 07.12. 08:49):** getankt 6,0 + 35,33 = 41,33 l. Der Zähler laut Tankbuch zählt 40,00 l
  (Summe aller Abnahmen in 27 Logs, ohne den resync-Sprung und ohne die Anker-Korrektur −0,03 l; zwischen den Logs
  0,03 l). Das Log 223258 vom 28.11. lief noch live mit 4985/l (Deploy 23:50). Auf 4913/l umgerechnet kommen +0,06 l
  dazu, also ≈ 40,06 l. **Zähler −1,3 l unter getankt, mit der neuen Skala 4913/l.** Das ist nach G, I und J das vierte
  Intervall in Folge im Minus. Rechnerisch passen würden ≈ 4760 Schritte/l (die Basis ist dünn: grobe
  Tankbuch-Rechnung, keine Nachrechnung aus dem candump, Annahme „voll = 45,0 l“ an beiden Enden). Die Skala bleibt
  4913, die Entscheidung trifft der Nutzer.

## PCM-Bits Tageslauf 07.12.2026

Drei neue Logs: 081733 (31 min Motor, **Kaltstart** Kühlmittel 1 °C, Öl 1,2 °C), 085110 (14 min, warm, nach dem
Tanken), 150117 (44 min, Kühlmittel 26 °C). Gesundheit sauber (Poller 100 %, Lambda/Klopfen 39,9–43,5/s, 0 NRC), keine
`pcm_campaign_*`-Warnung, keine Hypothesen-Verletzung im Pipeline-Check (35 geprüft). Rotation: 081733 F441–F4A6
(enthält F443, F462, F465, F4A4, F4A6), 085110 03xx + F49E–F4A6 (F4A4, F4A6), 150117 03xx (036C/0378).
Prüfskript im Scratch (`hold.py`: Frame davor bzw. davor/danach, Zeitbasis wie `hb05.py`). Am Log 074006 gegengerechnet,
es reproduziert die Holdout-Werte vom 02.12. exakt (99,79/98,94/99,72 %).

**Holdout-Fortschritt:**
- **H-B-05** (0x4FA Bit30 = W(F443) ≥ 128), 081733: Grundrate 0,112, gleich **99,77 %**, P(1|W<102) 0,000 (n 687),
  P(1|W≥141) 1,000 (n 59), Wmax 229. Versatz ±0,5 s 95,2/95,8 %, ±2 s 88,8/89,4 %, Maximum bei 0. → **Tag 2/3, mit
  Kaltstart.**
- **H-B-01** (0x165 Byte6–7 = F4A4 Byte2–3): 081733 **97,30 %** (Kaltstart, n 851), 085110 **97,23 %** (n 1406), beide
  ≥ 95 %. → **Tag 3/3** (28.11., 02.12., 07.12., Kaltstart dabei). Alle Stufe-2-Logs seit 28.11. mit F4A4 erfüllen die
  Vorhersage. Damit ist Regel 1 formal erfüllt, die Bestätigung wartet auf das Ja des Nutzers. Die Quote liegt heute
  ~1,5 pp unter den früheren Tagen, die Abweichungen sind nicht einzeln angesehen.
- **H-P0-02** (F4A6/10 = Kilometerstand): 081733 (Kaltstart) und 085110: Differenz −0,10…+0,90 km, |floor−ODO| ≤ 1 in
  100 %, monoton. → **Tag 2/3.**
- **H-B-08** (0x20A Bit39): 081733 P(1|Moment ≥ 6 %) 0,986 (n 1134), P(1|Moment 0 %) 0,069 (n 204), Bit24 == NOT
  Bit39 in 100 %. Die Vorhersage ist heute erfüllt. Der Eintrag bleibt Kandidat wegen der Verletzung vom 02.12.
  (verzögerte Schubabschaltung), heute nur informativ.
- **H-B-07 verletzt** (0x0FD Bit3 = F465 Byte1 Bit6), 081733: nur **95,75 %** (< 98 %, Anker-Grundrate 0,145).
  Kein Logfehler: die 56 Abweichungen sind mehrsekündige Blöcke mit Bit3 = 1 bei F465-Nibble 2 oder 3 (Bit6 = 0).
  Der Frame danach heilt sie nicht. Am 02.12. kam Nibble 2/3 fast nie vor, deshalb passte Bit6 dort.
  Kreuztabelle Nibble × Bit3: Nibble 0 → Bit3 0 in 1152/1153, Nibble 2–6 → Bit3 1 in 255/259 (4× Nibble 5/Bit3 0)
  = 99,65 %; 074006: 1410/1411 = 99,93 %. Die Bit6-Deutung ist damit widerlegt. Der Eintrag bleibt mit Begründung
  stehen und wird abgelöst durch **neu H-B-10: 0x0FD Bit3 = (F465 Byte1 >> 4) ≠ 0**, also „Schaltempfehlung aktiv“.
  Herleitung aus 074006/081733, Holdout erst ab Logs nach dem 07.12.

**Nicht geprüft:** 0x036C/0x0378 aus 150117 (vorgemerkt, noch ohne Hypothese), H-P0-01 (Vorhersage ohne Quote).
Kandidatenliste 72 (47 exakt) über 186 Logs (06.12.: 76/50 über 183).

**Belegt/verworfen:** nichts endgültig. DBC und `status/can-open-fields.md` bleiben unverändert, bis der Nutzer H-B-01
bestätigt.

### Wochenbilanz (07.12., eine Woche nach 01.12.)

| Klasse | bestätigt | in Prüfung (Register) |
|---|---|---|
| 1 Messwert | 32 Bits: H-B-02 0x166 B0 (8), H-B-03 0x130 B7 (8), H-B-06 0x130 B5–6 (16) | 16 Bits: H-B-01 0x165 B6–7 (3/3, Ja offen) |
| 2 Zustand/Flag | 1 (H-A2-07) | 7 Bits: H-B-05 0x4FA Bit30 (2/3), H-B-10 0x0FD Bit3 (neu, 0/3), H-B-08 0x20A Bit39/24, H-B-09 0x165 Bits 39..37 (1/3) |
| 3 Zähler/Prüfsumme | 48 (A2, 22.11.) | – |
| 4 Konstante/Reserve | H-A2-06 (0x4FA B7) | nicht getrennt gezählt |
| 5 Rest | – | – |

Fortschritt je ID: 0x130 ist fertig (B5–7 bestätigt), ebenso 0x166 B0. 0x165 B6–7 wartet auf das Ja, B4 hat 1/3.
0x4FA Bit30 steht bei 2/3. 0x0FD Bit3 ist neu gedeutet. Bei 0x20A gilt die Moment-Deutung nicht, ein eigener Anker für
die Schubabschaltung fehlt. 0x4DA, 0x4FE, 0x4D4, 0x42B und 0x21F haben weiter keinen Kandidaten. Engpass bleibt die
Rotation: in den 15 Logs vom 02.–06.12. kamen die Anker-DIDs nur in 074006, 170407 und 145455 vor.

### Nachtrag 07.12.: H-B-01 bestätigt (Nutzer-Ja)

Auf die Rückfrage im Tageslauf hat der Nutzer H-B-01 bestätigt: 0x165 Byte6–7 (55|16 BE) = Ist-Übersetzung ×1000
(Mode-01-PID 0xA4 Byte C,D), 3/3 Holdout-Tage inkl. Kaltstart (28.11. 99,19/98,72 %, 02.12. 98,94 %, 07.12. 97,30/97,23 %).
Register: H-B-01 → „bestaetigt“, Klasse 1, 16 Bits. Bestätigt sind damit 48 Bits der Klasse 1. DBC: nur ein Kommentar an
`MT_Gear_Position`. Das Byte6-Signal bleibt mit seiner VAL-Tabelle bestehen, weil Dash, Datalake (MT_Gear_Status) und
`can_backend` es lesen. Ein eigenes 16-Bit-Signal würde es überlappen, die Übersetzung steht deshalb als Formel im
Kommentar. DBC lädt mit cantools. `status/can-open-fields.md` ist nachgeführt (0x165 Byte7 aus Teil B als geklärt
entfernt). Nicht committet, nicht deployt.

### Nachtrag 07.12.: Stufe 3 (Hotlist) freigegeben (Nutzer-Ja)

Der Nutzer hat auf die Frage zum Kampagnenstand Stufe 3 freigegeben. `pcm_campaign_config.json`: `stage` 2 → 3,
`hotlist` = F443 (H-B-05), F465 (H-B-10), 1985 (H-B-09), F462 (H-B-08), F4A6 (H-P0-02), F4A4 (H-P0-01, dazu laufende
Gegenkontrolle H-B-01). Bei ~13 Anfragen/s auf 6 DIDs sind das ~2 Hz je DID statt ~1,6 Hz in einer von 21 Gruppen. Jede
Fahrt liefert damit alle Anker, Kaltstarts eingeschlossen. Der Code war schon da (Job J3), nur die Konfiguration ändert
sich. Geprüft: `pcm_campaign.py --self-test` ok, Planer mit echter `state.json` vom Pi → Job J3, Folge
F443/F465/1985/F462/F4A6/F4A4 im Kreis. Die Rotation pausiert, ihr Stand (Gruppe 2) bleibt in `state.json`. Preis: Für
0x4DA/0x4FE/0x4D4/0x42B/0x21F kommen in der Zeit keine neuen DID-Daten dazu. Zurück auf Stufe 2, sobald die
Hotlist-Hypothesen entschieden sind (frühestens nach 3 Fahrtagen inkl. Kaltstart).

## PCM-Bits Tageslauf 08.12.2026 (erste Stufe-3-Fahrten, Hotlist)

Vier neue Logs: 082627 (42 min Motor, **Kaltstart** Kühlmittel 5 °C), 142822 (63 min, Start 30 °C), 161218 (3 min),
162647 (3 min, Rangieren mit Rückwärtsgang). Gesundheit sauber (Poller 99,99–100 %, Lambda/Klopfen 41,0–42,3/s,
Kampagne 77 861 Anfragen, 0 NRC), keine `pcm_campaign_*`-Warnung, keine Verletzung im Pipeline-Check (35 geprüft).
Hotlist läuft wie geplant: jede der 6 DIDs 4800× in 082627 (~1,9 Hz). Prüfskript im Scratch (`hot.py`/`dig.py`,
Frame davor wie `hold.py`, Antworten aus `results/pcm_campaign/responses/`).

**Holdout:**
- **H-B-05** (0x4FA Bit30 = W(F443) ≥ 128): 082627 **99,02 %** (Kaltstart, n 4800, Grundrate 0,092, P(1|W<102) 0,001,
  P(1|W≥141) 0,979), 142822 **99,10 %**, 161218 **98,83 %**; 162647 nur informativ (Grundrate 0,049 < 5 %). → **Tag 3/3**
  (Kaltstarts 07.12. und 08.12.). Regel 1 formal erfüllt, Bestätigung wartet auf das Ja des Nutzers.
- **H-P0-02** (F4A6/10 = Kilometerstand): alle 4 Logs |floor−ODO| ≤ 1 in 100 %, Differenz −0,10…+0,90 km, monoton.
  → **Tag 3/3** inkl. Kaltstart, wartet auf das Ja.
- **H-B-10** (0x0FD Bit3 = F465-Nibble ≠ 0): 99,21 % (Kaltstart) / 99,88 % / 100 % (162647); 161218 nicht gezählt
  (Grundrate 1,6 %). → **Tag 1/3** inkl. Kaltstart. Die Bit6-Deutung (H-B-07) liegt heute bei 94,5–98,4 %.
- **H-B-09 verletzt** in 162647: **89,34 %** (n 347). Ursache ist kein Logfehler. 0x1985 Byte0 nimmt auch **7** an, und
  zwar genau im Rückwärtsgang (0x165 Bit24 = 1 in 110/110 Abtastungen über drei Logs). 0x165 39|3 zeigt dann **6**
  (110/110). Ohne 7 liegt die Gleichheit bei 99,96/99,92/99,68 %; 082627 und 142822 erfüllen die Vorhersage trotz
  Rückwärtsgang (≥ 99,25 %), 161218 hatte keinen. Der Eintrag bleibt mit Befund stehen, neu **H-B-11** (Vorwärtsgänge gleich, 7 = Rückwärts ↔
  0x165 zeigt 6 + Bit24), Holdout ab den Logs nach dem 08.12.
- **H-B-08**: P(1|Moment 0 %) wieder > 0,10 (0,13–0,37), sonst erfüllt. Bestätigt das verzögerte Abfallen vom 02.12.,
  bleibt Kandidat ohne eigenen Schubabschalt-Anker.
- **H-P0-01**: Gang == MT_Gear_Actual 98,7/98,9/100/85,9 % (162647 Rangieren). Bleibt Kandidat ohne Quote.
- **H-B-01** (bestätigt) Gegenkontrolle: mit Frame davor nur 84,7–94,2 %, mit davor/danach (wie in der Vorhersage)
  97,9/98,4/99,1 %. Fast alle Abweichungen liegen bei F4A4-Gang 0 (ausgekuppelt, Übersetzung = Drehzahl/v, ändert sich
  schnell), mit Gang > 0 99,4–99,8 % schon mit Frame davor. Die Hotlist tastet mehr im Leerlauf ab als die Rotation,
  daher die niedrigere Quote. Kein Widerspruch.

**Nicht geprüft:** neue Einträge der Kandidatenliste (65, davon 39 exakt, über 190 Logs; 07.12.: 72/47), 0x036C/0x0378
(weiter vorgemerkt).

**Belegt/verworfen:** nichts endgültig. DBC und `status/can-open-fields.md` bleiben unverändert, bis der Nutzer H-B-05
bzw. H-P0-02 bestätigt.

### Nachtrag 09.12.: H-B-05 und H-P0-02 bestätigt (Nutzer-Ja)

Auf die Rückfragen im Tageslauf 08.12. hat der Nutzer beide bestätigt.
- **H-B-05:** 0x4FA Bit30 = absolute Last (Mode-01 PID 0x43) ≥ ~50 %. Holdout 06.12. (97,53 %), 07.12. (Kaltstart,
  99,77 %), 08.12. (Kaltstart, 98,83–99,10 %). Register → „bestaetigt“, Klasse 2, 1 Bit. DBC: neues Signal
  `HighLoad_4FA` (30|1) mit Kommentar, keine Überlappung (lädt mit cantools, Testframe dekodiert richtig).
  Schwelle/Hysterese (120–128) bleibt als Restfrage im Kommentar.
- **H-P0-02:** Mode-01 PID 0xA6 = Kilometerstand in 0,1 km. Holdout 02.12./07.12./08.12. inkl. Kaltstarts. Register →
  „bestaetigt“. Das ist eine Diagnose-PID und kein Broadcast-Bit, deshalb gibt es keine DBC-Änderung.
- `status/can-open-fields.md` ist nachgeführt. Bestätigt sind jetzt 48 Bits der Klasse 1 und 2 der Klasse 2 (H-A2-07,
  H-B-05). Auf der Hotlist bleibt F4A6 ohne offene Hypothese; beim nächsten Umbau der Hotlist kann sie raus (kein Deploy
  ohne Freigabe). Nicht committet, nicht deployt.

## Tageskilometerzähler: Suche auf 0,1 km, Zehntel-km auf 0x40A gefunden (2026-12-09)

Anlass: Der Nutzer fragt nach dem Tageskilometerzähler, den das Display auf 100 m genau zeigt (z. B. 107,3 km). Am 26.09.
war er nicht gefunden worden, damals aber ohne Vergleichswert auf 0,1 km. Den gibt es jetzt mit Mode-01 PID 0xA6 (H-P0-02,
bestätigt 09.12.).

**Suche** (Scratch `tripsearch.py`, Log 142822, 45,4 km): alle IDs und zusätzlich jede Multiplex-Seite (Byte0 bzw.
Byte0–1, wenn ≤ 32 Werte), 1-Hz-Raster, jedes Bitfenster 6–32 Bit in beiden Byte-Reihenfolgen. Überläufe werden
herausgerechnet, steigend oder fallend, ≥ 99 % der Änderungen in einer Richtung, r gegen die Strecke aus 0xA6 > 0,9995.
Treffer gab es nur in **0x40A Seite C001** (Kilometerstand) und **0x3D1** (Restkilometer bis Service, bekannt). Kein
eigenes Trip-Feld, auch kein überlaufender Wegzähler.

**Neu:** Die Treffer auf 0x40A reichten über das bekannte `C001_ODO` (Bytes 2–5) hinaus nach Byte6. Dessen **High-Nibble
ist die Zehntelstelle** (0…9, beim km-Sprung zurück auf 0, Low-Nibble immer 0). Byte7 hat damit nichts zu tun, es
läuft langsam von 57 auf 45. ODO·10 + Nibble == F4A6 bitgleich in 99,27/99,38/100,00/99,14 % (Frame davor/danach;
082627/142822/161218/162647, n 4799/7573/257/347), immer steigend. DBC: neues Signal `C001_ODO_Tenths`
(m49153, 55|4, Skala 0,1 km), lädt mit cantools, das letzte Frame vom 08.12. dekodiert zu 174705,0 km.

**Trip-Reset:** Der Durchschnittsverbrauch 0x4F3 springt beim Zurücksetzen auf 0xFFFE (bekannt seit dem Tanktest
26.09.). Über alle Logs seit 01.10. gab es 8 Resets, jeder in der ersten Minute nach dem Tanken (z. B. 28.11. 22:33:52
bei 174 034,0 km, 07.12. 08:52:08 bei 174 581,9 km; Tankbuch-Einträge `refuel` 22:33:01 bzw. 08:51:14). Ob dabei auch
der Trip zurückgesetzt wird (von Hand oder per Fahrzeugeinstellung), zeigt der Bus nicht. **Prüfbare Vorhersage:** Wird
der Trip beim Tanken genullt und ist das Auto seit dem 08.12. 16:30 nicht gefahren, zeigt das Display
174 705,0 − 174 581,9 = **123,1 km**. Bestätigung durch einen Blick des Nutzers aufs Display steht aus.

**Nachtrag 09.12. (Nutzer):** Der Tageskilometerzähler fällt beim Reset auf 0. Der Reset von Trip und Durchschnittsverbrauch
ist also ein gemeinsamer Vorgang, und 0x4F3 = 0xFFFE markiert den Trip-Nullpunkt. Damit gilt:
**Trip = (C001_ODO + C001_ODO_Tenths) − Stand beim letzten 0x4F3-Reset**, auf 0,1 km (Rundung des Kombiinstruments ±0,1 km
nicht geprüft). Offen bleibt der direkte Abgleich mit dem Display (Vorhersage 123,1 km für den Stand 08.12. 16:30).

### Nachtrag 09.12.: 0x40A Seite C001 Byte7 = Außentemperatur; AmbientTemp (0x420) läuft unter 0 °C über

Auf die Frage des Nutzers nach den übrigen Bytes von 0x40A/C001: Byte0–1 sind der Multiplexer (0xC001), Byte2–5 sind
`C001_ODO` (km), das Byte6-High-Nibble ist `C001_ODO_Tenths` und das Byte6-Low-Nibble ist immer 0. **Byte7** lief am
07./08.12. mit der Außentemperatur mit (r +0,84…+0,99 gegen AmbientTemp). Exakt gilt: **B7 − 40 == floor(AmbientTemp 0x420)
in 100 %** (081733, 150117, 082627, 142822; n 11 391). 255 steht in den ersten Frames nach Zündung EIN für „noch kein
Wert“. DBC: neues Signal `C001_AmbientTemp` (63|8, Offset −40, 1 °C).

**Nebenbefund, Fehler in der DBC:** Seit November war Byte7 bis −5 °C kalt (30.11. 080808, 28.11. −4 °C). In denselben
Frames zeigt `AmbientTemp` (0x420 63|8, unsigned, 0,25 °C) 59,5…61,25 °C. Gelesen als **signed** ergibt das
−4,5…−2,75 °C, und floor passt dann wieder zu Byte7. Das Feld ist also vorzeichenbehaftet. Betroffen ist im Datalake
`AmbientTemp_CAN`, das nur `grip_circle_by_tire.py` als Median je Log berichtet. Die Luftdichte-Korrektur rechnet nicht
damit. Nicht korrigiert, der Vorschlag geht an den Nutzer: 0x420 AmbientTemp auf `@0-` umstellen. Dann ist zu prüfen, ob
der Sentinel 0,0 in `CAN_SENTINELS` echte 0-°C-Werte verwirft, und der Datalake ist neu zu bauen.

### Nachtrag 09.12.: AmbientTemp (0x420) auf signed korrigiert (Nutzer-Ja)

- DBC: `AmbientTemp` 63|8@0**-** (0,25 °C), Bereich −32…+31,75 °C, Kommentar ergänzt. Rohwert 238 → −4,5 °C (vorher 59,5).
- Betroffen waren nur 14 Logs mit Rohwert ≥ 128 (23.11.–06.12.): 081407, 075954, 072029, 152421, 162628, 164821, 172326,
  222117, 223258, 080808, 114353, 142622, 143537, 145455. In allen zeigt 0x40A/C001 Byte7 −5…0 °C. Kein Log davor hatte
  einen Rohwert ≥ 128 (die Sommerwerte lagen alle unter 32 °C), ältere Daten ändern sich also nicht.
- Die 14 Logs sind mit `can_log_parser.py` neu dekodiert (nacheinander, `run_capped.sh`, 12 GB), danach `build_datalake.py`
  inkrementell gelaufen. Kontrolle: `AmbientTemp_CAN` liegt über alle Logs bei −4,5…+28,5 °C (vorher bis 63,75), z. B. 30.11.
  080808 −4,5…+1,25 °C, 28.11. 222117 −3,25…−3,0 °C. `test_build_datalake.py`: 16 Tests bestanden.
- Der Sentinel `AmbientTemp: 0.0` (Init-Rohwert 0) bleibt. Er verwirft damit auch echte Messungen von genau 0,00 °C,
  die Nachbarwerte ±0,25 °C bleiben erhalten (Kommentar in `build_datalake.py`).
- **Grenze:** Über 32 °C würde 0x420 jetzt negativ dekodiert. Ob das Steuergerät dort wirklich überläuft oder anders
  kodiert, zeigt erst ein heißer Sommertag, Gegenprobe dann `C001_AmbientTemp`. Die Pi-Seite nutzt `AmbientTemp` nicht,
  der Kraftkreis-Bericht übernimmt die korrigierten Werte beim nächsten Lauf. Nicht committet, nicht deployt.

## PCM-Bits Tageslauf 09.12.2026 (Hotlist, Tag 2)

Zwei neue Logs: 145503 (16 min Motor, **Kaltstart** Kühlmittel 4 °C) und 151659 (18 min, warm, mit Beifahrer und
Rückwärtsgang). Gesundheit sauber (Poller 100,00 %, Lambda/Klopfen 41,3–41,6/s, Kampagne 24 473 Anfragen, alle positiv,
0 Fehler), keine `pcm_campaign_*`-Warnung, keine Verletzung im Pipeline-Check (34 geprüft). Jede Hotlist-DID ~1900–2170×.
Prüfskript im Scratch (`hot.py`, Frame davor; Antworten aus `results/pcm_campaign/responses/`).

**Holdout:**
- **H-B-10** (0x0FD Bit3 = F465-Nibble ≠ 0): 145503 **99,79 %** (Kaltstart, n 1908, Grundrate 0,292), 151659 **99,86 %**
  (n 2171). Nibble 0 → Bit3 1 nur 2/1351 bzw. 3/1840. → **Tag 2/3** (08.12. und 09.12., beide mit Kaltstart).
- **H-B-11** (0x165 39|3 = 0x1985 B0 vorwärts, 7 = Rückwärts → 6 + Bit24): vorwärts 99,95/99,86 %, mit Frame danach je
  100 %; Rückwärtsteil in 151659: 1985 = 7 in 34 Abtastungen, davon 34/34 mit 0x165 = 6 und Bit24 = 1. → **Tag 1/3** inkl. Kaltstart.
- **H-B-08**: P(1|Moment 0 %) wieder 0,166/0,188 (> 0,10), sonst erfüllt. Gleiches Muster wie 02./08.12., bleibt Kandidat.
- **H-P0-01**: Gang == MT_Gear_Actual 99,57 % (145503) / 97,70 % (151659, Rangieren rückwärts). Bleibt Kandidat ohne Quote.
- Gegenkontrollen bestätigter Einträge ohne Widerspruch: H-B-05 99,21/99,12 % (P(1|W<102) 0,000, P(1|W≥141) 1,000/0,977),
  H-B-01 98,95/98,34 % (Gang > 0 je 99,94 %), C001_ODO·10 + Zehntel == F4A6 99,21/99,03 %.

**Nicht geprüft:** Kandidatenliste (65, davon 39 exakt, unverändert seit 08.12.), 0x036C/0x0378 (weiter vorgemerkt).

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` bleiben unverändert. Nicht committet, nicht deployt.

## PCM-Bits Tageslauf 10.12.2026 (Hotlist, Tag 3)

Drei neue Logs: 081852 (34 min Motor, **Kaltstart** Kühlmittel 7 °C), 162849 (47 min, Kühlmittel 25 °C) und 172454 (3 min,
warm). Gesundheit sauber (Poller 100,00 %, Lambda/Klopfen 41,4–41,8/s, Kampagne 58 190 Anfragen, alle positiv, 0 Fehler),
keine `pcm_campaign_*`-Warnung, keine Verletzung im Pipeline-Check (35 geprüft). Prüfskript wie 09.12. (Scratch `hot.py`,
Frame davor; jetzt mit Überspringen abgeschnittener candump-Zeilen, 081852 und 172454 haben je eine).

**Holdout:**
- **H-B-10** (0x0FD Bit3 = F465-Nibble ≠ 0): 081852 **99,72 %** (Kaltstart, n 3901, Grundrate 0,067), 162849 **99,86 %**
  (n 5553), 172454 **100 %** (n 244). → **Tag 3/3** (08./09./10.12., jeweils mit Kaltstart). Regel 1 formal erfüllt,
  Bestätigung wartet auf das Ja des Nutzers. **Restbefund:** Nibble 2 → Bit3 0 in 8/31 bzw. 5/74, jeweils als
  zusammenhängende Episode von ~3 s (081852 t 1950–1953 s, 162849 t 591–593 s) bei 14–26 km/h mit Kupplung und
  Gangwechsel; der Frame danach ändert daran nichts. Ursache offen, kein Verstoß (Quote ≥ 98 %).
- **H-B-11** (0x165 39|3 = 0x1985 B0 vorwärts, 7 = Rückwärts → 6 + Bit24): vorwärts 99,97/99,93/100 %, mit Frame danach
  je 100 %; Rückwärtsteil 081852 54/54 (162849 3/3, 172454 4/4 informativ). → **Tag 2/3** inkl. Kaltstart.
- **H-B-08**: P(1|Moment 0 %) wieder 0,15/0,19/0,37 (> 0,10), P(1|M ≥ 6 %) 0,988–0,990, Bit24 = NOT Bit39 100 %. Gleiches
  Muster wie bisher, bleibt Kandidat.
- **H-P0-01**: Gang == MT_Gear_Actual 97,89/98,85/96,55 %. Bleibt Kandidat ohne Quote.
- Gegenkontrollen bestätigter Einträge ohne Widerspruch: H-B-05 99,10/98,85/99,59 %, H-B-01 98,38/98,29/96,33 %
  (Gang > 0 100,00/99,97/99,51 %), C001_ODO·10 + Zehntel == F4A6 99,15/99,05/100 %.

**Nicht geprüft:** Kandidatenliste (65, davon 39 exakt, über 195 Logs, unverändert), 0x036C/0x0378 (weiter vorgemerkt).

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` bleiben unverändert, bis der Nutzer H-B-10 bestätigt.
Nicht committet, nicht deployt.

### Nachtrag 10.12.: H-B-10 bestätigt (Nutzer-Ja)

Auf die Rückfrage im Tageslauf 10.12. hat der Nutzer H-B-10 bestätigt: **0x0FD Bit3 = Schaltempfehlung aktiv**
(Mode-01 PID 0x65 Byte1 oberes Nibble ≠ 0). Holdout 08.12./09.12./10.12., jeweils mit Kaltstart (082627, 145503, 081852).
Register → „bestaetigt“, Klasse 2, 1 Bit; H-B-07 (Bit6-Deutung) als abgelöst vermerkt. DBC: neues Signal
`ShiftRecommendActive` (0x0FD 3|1) mit Kommentar inkl. der offenen Nibble-2-Episoden, keine Überlappung (lädt mit
cantools, Testframe 0x08 → 1, Nullframe → 0). `status/can-open-fields.md` nachgeführt: bestätigt sind jetzt 48 Bits der
Klasse 1 und 3 der Klasse 2 (H-A2-07, H-B-05, H-B-10). Datalake nicht neu gebaut (neues Signal erscheint ab der nächsten
Dekodierung). Nicht committet, nicht deployt.

## ras5 als Nachfolger von car aufgesetzt (2026-12-10)

Neuer Pi 4B (Rev 1.5, 0,9 GB RAM) kommt fest ins Auto und übernimmt Dash + CAN-Logging (Nutzer: ohne Plugins,
BBQ, GPS). SD-Karte (128 GB, exFAT neu) mit Bookworm arm64 Desktop 2026-12-10 bespielt. Auffällig: die Karte
schrieb im Schnitt nur ~2 MB/s in Schüben (Leser an USB 3, 5 Gbit/s) → Verdacht auf gefälschte Kapazität,
`f3probe` steht aus. Einrichtung mit car als Vorlage (Pakete, Units, Bootzeit, venv-Freeze), Details und die
Liste offener Punkte in `scripts/pi-config/SETUP.md` (Abschnitt ras5). Ohne Stick vorerst Bind-Mount
`canlogs-sd` → `canlogs`, overlayroot noch aus. vcan0-Replay (candump-2026-12-07_150117): Backend 1480–1550
Frames/s, Dash 2 auf Drive-Screen mit plausiblen Werten, Backend 18 % + Dash 29 % eines Kerns, 518 MB frei,
60 °C, `throttled=0x0`, keine failed units. `can-logger` startet ohne can0 erwartungsgemäß nicht.

## ras5: Handy-GPS per Bluetooth angebunden (2026-12-10, abends)

Auf Wunsch des Nutzers doch mit GPS. ras5 5 min lang sichtbar/koppelbar (`bt-agent -c NoInputNoOutput`), OnePlus
gekoppelt und vertraut, Fenster danach zu. `gps-logger` wie bei car (`gps_phone.env`, Symlinks, Unit). Erster
Versuch „kein SPP-Dienst am Handy“, nach ~50 s „verbunden auf Kanal 27“; Fix mit 8 Satelliten, HDOP 3,4, im Haus.
Gleichzeitig verlor car die Verbindung (`Connection reset`, danach `Connection refused`): das SPP der App bedient nur
einen Client. Solange beide Pis in Reichweite laufen, bekommt das GPS, wer zuerst verbindet.

## ras5: DS3231-RTC in Betrieb (2026-12-10, abends)

ras5 hat ein eigenes RTC-Modul (I2C 0x68, Treiber `rtc-ds1307` gebunden, Overlay war schon in `config.txt`). Erster
Boot: „SET TIME!“, `hctosys: unable to read`. Nach NTP-Sync `hwclock -w --utc`, OSF-Bit gelöscht (0x0f = 0x08).
Neustart: Kernel stellt die Uhr bei 1,7 s aus der RTC. Kalter Haltetest (Boot ohne Netz nach Stromlos-Phase) offen.

## ras5: Gehäuse-Leiste steuert das Display (2026-12-10, abends)

Gehäuse GeeekPi EP-0194, keine Herstellerdoku auffindbar (52Pi-Wiki ohne Seite). Vermutung aus der Beschriftung war
„GND/PWM/EN = Lüftersteuerung“; Test am Gerät widerlegt das: EN schaltet das Display, PWM dimmt die
Hintergrundbeleuchtung invertiert (0 % hell, 25/50 % dunkler, 100 % dunkel, vom Nutzer beobachtet). Lüfter laufen fest
an 12 V (CPU 45–48 °C unter Dash-Last, vorher ohne Lüfter 67,6 °C). Verdrahtung und Testbefehle in SETUP.md.
Idee für später: Dash dimmt nachts bzw. schaltet das Display bei Zündung aus.
Nachtrag: Kabel wieder ausgebaut, das Gehäuse schloss damit nicht. Pins am Pi wieder Eingänge, PWM-Overlay entladen.
Belegung bleibt in SETUP.md (Tabelle im ras5-Abschnitt) für einen späteren Einbau.

## ras5: Schreibschutz mit eigener Datenpartition auf der SD (2026-12-10, spätabends)

Nutzerwunsch: System read-only gegen Stromausfall, Logs auf eigener Partition der SD statt Stick. Am Laptop
`scripts/pi-config/ras5-split-sd.sh` (Nutzer mit sudo): `f3probe` meldete die Karte als echt – der Fälschungsverdacht
wegen ~2 MB/s Schreibrate ist damit vom Tisch, die Karte ist nur langsam. rootfs auf 32 GiB, p3 = 86,7 GiB ext4
`canlogs`. Am Pi Daten umgezogen (293 MB, `diff -rq` gleich), fstab auf p3, overlayroot an. Nach Neustart:
Basis `ro`, Overlay im RAM (512 MB frei), canlogs `rw` auf p3, Dash und Backend laufen. GPS danach „kein SPP-Dienst“
– auch car bekam keine Verbindung, Handy-App war offenbar aus. Details in SETUP.md (ras5).

## ras5: WLAN eingerichtet (2026-12-10, spätabends)

WLAN war per rfkill soft-blockiert (Pi OS ohne WLAN-Land), Scan meldete „unavailable“. Live entsperrt und den Zustand
in der overlayroot-Basis festgeschrieben; Profil `wireless` vom Nutzer per SSH mit `nmcli --ask` angelegt (Passwort am
Laptop getippt), Profildatei in die Basis kopiert. Nach Neustart: `wireless` aktiv auf wlan0 (192.168.0.85), Basis `ro`.

## PCM-Bits Tageslauf 11.12.2026 (Hotlist, Tag 4): 0x0FD Bit3/Bit4 = hoch-/runterschalten

Zwei neue Logs: 140559 (12 min Motor, Kühlmittel 14 °C beim Start) und 142610 (11 min, warm), beide mit Beifahrer. Gesundheit
sauber (Poller 100,00 %, Lambda/Klopfen 41,2–41,4/s, Kampagne 16 140 Anfragen, alle positiv), keine `pcm_campaign_*`-Warnung,
34 Hypothesen im Pipeline-Check ohne Verstoß. Der erste Pipeline-Lauf (18:06) starb um 18:15 in Schritt 11 am OOM-Killer
(Prozess 11 GB, RAM und Swap voll); Wiederholung über `run_capped.sh` mit 19 GB ab 19:16 vollständig.

**Neu, H-B-12 (löst H-B-10 ab):** In 140559 (t 243,8–245,7 s) empfiehlt das PCM im 6. Gang bei ~1000/min den 5. Gang
(F465-Nibble 5). Bit3 bleibt dabei 0, dafür ist **Bit4** 1 und `MT_Gear_Recommend` (0x0FD 13|3) zeigt 5; der Fahrer schaltet
in den 5. Bit3 ist also nicht „Schaltempfehlung aktiv“, sondern nur „hochschalten“, Bit4 „runterschalten“. Gegenprobe
(Scratch `shift.py`, Frame davor) über alle 13 Logs mit F465 (02., 07.–11.12., n 32 268):

| Nibble gegen Ist-Gang | Bit3/Bit4 wie erwartet |
|---|---|
| höher (hochschalten) | (1,0) in 5087/5099 |
| niedriger (runterschalten) | (0,1) in 53/53, ohne das Herleitungslog 48/48 an drei Tagen (07./08./10.12.) |
| 0 (keine Empfehlung) | (0,0) in 27 094/27 116 |

`MT_Gear_Recommend` == Nibble in 99,74–100 % je Log. Auf Busseite, alle 0x0FD-Frames der 33 Dezember-Logs: (1,0) nur bei
Empfehlung > Ist-Gang, (0,1) nur bei Empfehlung < Ist-Gang (Ausnahme: 25 Frames in 145918 mit Ist-Gang 0), (1,1) nur mit den
Initwerten 7/7 am Logbeginn (an drei Logs geprüft). Die offenen Nibble-2-Episoden vom 10.12. sind damit erklärt (Rückschaltempfehlung in den 2.).
H-B-10 → „hypothese“ zurückgestuft: die Quote hielt weiter (99,56/99,85 %), die Deutung war zu weit.

**Holdout:**
- **H-B-11** (0x165 39|3 = 0x1985 B0, 7 = Rückwärts → 6 + Bit24): vorwärts 100/100 % (n 1353/1329), rückwärts 9/9. → **Tag 3/3**
  (09./10./11.12., Kaltstarts 09. und 10.12.). Wartet auf das Ja des Nutzers.
- **H-B-08**: P(1|Moment 0 %) wieder 0,19/0,25 (> 0,10), sonst erfüllt. Bleibt Kandidat.
- **H-P0-01**: Gang == MT_Gear_Actual 99,19/99,00 %. Bleibt Kandidat ohne Quote.
- Gegenkontrollen ohne Widerspruch: H-B-05 99,19/99,18 %, H-B-01 97,34/98,88 % (Gang > 0 100 %), ODO+Zehntel == F4A6 98,67/98,95 %.

**Nicht geprüft:** Kandidatenliste (65, davon 39 exakt, 197 Logs, gleiche Einträge wie am 10.12.), 0x036C/0x0378 (weiter vorgemerkt).

DBC unverändert: `ShiftRecommendActive` trägt bis zur Bestätigung von H-B-12 noch den zu weiten Namen. Nicht committet, nicht deployt.

### Nachtrag 11.12.: H-B-11 und H-B-12 bestätigt (Nutzer-Ja)

Register: beide „bestaetigt“, H-B-10 als durch H-B-12 ersetzt auf „verworfen“. DBC:
- 0x0FD: `ShiftRecommendActive` (3|1) heißt jetzt `ShiftUp_Recommend`, neu `ShiftDown_Recommend` (4|1), Kommentar an
  `MT_Gear_Recommend` (13|3, empfohlener Gang).
- 0x165: neu `MT_Gear_PCM` (39|3), Gangnummer 0..6. Im Rückwärtsgang steht dort 6, zusammen mit Bit 24 = 1.

Kontrolle mit cantools (strict, keine Überlappung) an 140559/142610: alle Frames mit `ShiftUp` = 1 haben Empfehlung > Ist-Gang
(2306/5932), alle mit `ShiftDown` = 1 Empfehlung < Ist-Gang (110/0). Bit 24 = 1 nur zusammen mit `MT_Gear_PCM` = 6 (493 Frames).
**Bilanz:** bestätigt sind 48 Bits der Klasse 1 und 10 der Klasse 2 (H-A2-07 1, H-B-05 1, H-B-11 3, H-B-12 5).
Datalake nicht neu gebaut, die neuen Signale erscheinen ab der nächsten Dekodierung. Nicht committet, nicht deployt.

## ras5: erster Einsatz im Auto (2026-12-11, 19:08–19:13, nur Stand)

Drei Logs auf ras5 (`canlogs`, nicht in den Datalake übernommen): 190825 (10 s, Zündung, Motor aus), 190907 (4,8 s, Motor
läuft), 190946 (163 s, Leerlauf ~790/min, ein Gasstoß auf 1493/min, Kühlmittel 42 → 50 °C). Motorstart laut PID 0x1F um 19:08:44.

**In Ordnung:** CAN-Adapter ~2930 Frames/s, 103 IDs, 0 Busfehler, 0 verworfene Pakete während der Aufzeichnung (4137 „dropped“ nur vor dem
Start von candump), 0x202 durchgehend 100/s ohne echte Lücke. Poller/Dash wie auf car (Lambda/Speed 0,0 s alt, Öl 31 → 33 °C,
TPMS beantwortet), Uhr kalt aus der RTC, Tankstand 26,98 l gleich dem Endstand von car (14:37).

**Befunde:**
- **Drei Kaltstarts:** Vor jedem Log sind Backend, Dash-Dienste und Logger neu gestartet, jedes Log ist hart abgeschnitten. Ausfall 1
  (19:08:39 → 19:09:07) fällt auf den Motorstart 19:08:44, die Buchse ist beim Anlassen tot (bekannt). **Ausfall 2 (nach 19:09:13,
  neuer Log 19:09:46) liegt bei durchlaufendem Motor** (PID 0x1F zählt durch) und ist ungeklärt: Stecker/Kabel/Netzteil
  oder von Hand getrennt. Kein Journal (flüchtig), Unterspannung daher nicht nachweisbar.
- **Datenverlust am Ende:** candump endet 19:12:29,8, der Pi lief bis mind. 19:12:51, also fehlen ≥ 21 s (Kernel schreibt erst
  nach bis zu 30 s auf die Karte, `dirty_expire_centisecs` 3000, gleicher Wert wie auf car).
- **Uhrsprünge** +1,58 s (19:11:55) und −1,41 s (19:12:26) in 190946, netto +0,17 s; vermutlich zwei NTP-Abgleiche über schwaches
  WLAN (Abstand ~32 s = kürzestes Abfrageintervall), nicht belegt. Protokolliert in `clockjump-*.txt`.
- **PCM-Kampagne fängt bei null an:** `pcm_campaign/state.json` von car fehlt auf ras5. Trotz Stufe 3 laufen deshalb Inventar (J0) und
  DID-Sweep (J1) erneut, bis der Sweep fertig ist kommt keine Hotlist/Rotation. Zustand von car übernehmen (SETUP.md, offener Punkt 1).
- Die Tagespipeline holt nur von car, ras5-Logs kommen noch nicht von selbst an (offener Punkt 2).
- Kilometerstand 174 835,7 gegen 174 831,8 am Ende des letzten car-Logs (14:37): 3,9 km ohne Aufzeichnung.

**Nachtrag 11.12. (Nutzer):** Ausfall 2 ist geklärt. Neben dem Einstellknopf am Display sitzt ein Ausschalter, den der Nutzer
um 19:09 versehentlich gedrückt hat. Er trennt auch den Pi vom Strom (Neustart von Backend und Logger, Log hart abgeschnitten).
Kein Hinweis auf ein Problem mit Kabel oder Netzteil.

### PCM-Kampagne: Stufe 2 läuft auf ras5 weiter (2026-12-11, Nutzer-Ja)

Von car nach ras5 kopiert: `pcm_campaign/state.json` + `.bak` (SHA-256 gleich), `events.log` (car, dahinter die 4 ras5-Zeilen).
Der angefangene ras5-Stand liegt in `pcm_campaign/vor-car-stand-2026-12-11/`. Konfiguration `stage: 2` (`d37d6de`) per Git auf ras5,
Laufzeitcode unverändert gegenüber `c7f4ab1`. Selbsttest und `test_tpms_poller` grün. Auf ras5 mit den echten Dateien
nachgestellt: Job J2, Gruppe 2 (035D, 035F, 0366, 0367, 036C, 0378, 0393, 03A1) bei 626 s, nächste Anfrage DID 0x0366. Echte
Anfragen stehen aus, sie beginnen mit der nächsten Fahrt. Die Pipeline holt weiter nur von car, Kampagnendaten von ras5
kommen erst nach der Umstellung dort an.

### Tagespipeline holt von ras5 (2026-12-11, Nutzer-Ja)

`run_daily_pipeline.py`: `PI_HOST` von car auf `pi@ras5.local` (vorher stand dort uncommittet schon `pi@car.local` statt
der IP). Vorbereitung auf ras5, damit der Abgleich nichts Falsches holt oder überschreibt:
- **Tankbuch:** Die Pipeline kopiert `fuel_ledger.jsonl` vom Pi über die lokale Datei. Auf ras5 standen nur die 3 Einträge von
  heute, ohne Abgleich wäre die Tankhistorie (439 Zeilen) lokal verloren gegangen. Jetzt car-Tankbuch (md5 gleich lokal) plus
  die 3 ras5-Zeilen (alle nach dem letzten car-Eintrag 14:26); die alte ras5-Datei liegt im Archiv.
- **Schreibtisch-GPS** vom 10.12. (4 Dateien, gekoppelt im Haus) nach `canlogs/archiv/ras5-vor-auto-2026-12-11/` verschoben, die
  Pipeline sucht nur in `canlogs/` selbst.
- Die car-Logkopien vom 10.12. auf ras5 gibt es lokal unter gleichem Namen, sie gelten nicht als neu.

Trockenlauf (Dateiliste wie `sync_can_logs_from_pi`, ohne Kopieren): ras5 erreichbar, als neu gelten genau die 3 Logs vom 11.12.
19:08–19:12 mit ihren clockstate/clockjump/ifstats-Dateien, keine GPS-Datei. Die Uhrsprünge (±1,5 s) liegen unter der
Korrekturschwelle von 5 s. Pipeline-Änderung nicht committet.

### Klima-/Sitzheizungstest 11.12. abends nicht aufgezeichnet, Schreibverzögerung auf ras5 gesenkt (2026-12-11, Nutzer-Ja)

Der Nutzer hat in der ras5-Sitzung 19:09–19:13 im Leerlauf die Sitzheizung durchgeschaltet und A/C mehrmals aus/ein
geschaltet, markiert mit „Gang kurz rein/raus, 10–15 s Pause, Gang rein/raus“. Im Log `candump-2026-12-11_190946`
(19:09:46–19:12:29,8) steht nur der **erste** Marker (Kupplung 19:12:21,9–:24,6, `MT_Gear_Select` = 1 von 19:12:22,7 bis :24,1).
Das Log endet 5 s danach mitten in einer Zeile, Motor läuft (`KeyState` 2, ~780/min). Zweiter Marker und Test fehlen.

Ursache: Der Pi hängt ungepuffert an der 12-V-Dose, Linux schrieb geänderte Daten erst nach bis zu 30 s auf die SD
(`vm.dirty_expire_centisecs` 3000, Writeback alle 5 s). Beim Abschalten gegen 19:13 war der Rest nur im RAM.
Abhilfe: `scripts/pi-config/90-canlogs-writeback.conf` (100/100 cs, also ~1–2 s) per `overlayroot-chroot` nach
`/etc/sysctl.d/`, live gesetzt und geprüft (Datei in der Basis bytegleich, `systemd-analyze cat-config sysctl.d` zeigt sie).
Die USV (qUPS-P-SC) bleibt die eigentliche Lösung.

Nebenbefunde aus dem Log (alle unbestätigt, nichts in der DBC):
- 0x436 (`HS_IC_EATC`) kippt 6-mal zwischen `00 01 80` und `04 00 00` (Byte0 Bit 2 + Byte1 Bit 0 + Byte2 Bit 7, gegenläufig),
  je 4–10 s, dabei steigt `DCDC_Field45_raw_maybe` (0x08A 45|8) um 10–20. Dasselbe Kippen läuft in normalen Fahrten periodisch
  alle 20–40 s (z. B. `140559`), also kein Tastendruck; mit 0x09B Bit 2 (Lüfter-Kandidat) nicht deckungsgleich.
- 0x436 Byte0 trägt weitere Bits: 0x10 im Sommer fast immer gesetzt (A/C an?), 0x01/0x02 erst ab Mitte Oktober, an zu
  Fahrtbeginn, später aus (Sitzheizung oder Defrost?). Am 11.12. abends waren alle drei die ganze Zeit 0.
- Laststufen im Wandlerfeld 0x08A 45|8 bei 19:12:03, :11, :13 (152 → 120, → 150, → 119), Kandidat Sitzheizungsstufen.

Die Tastenzuordnung braucht eine Wiederholung des Tests mit gesteckter CANable (fehlt an ras5 seit dem Neustart 20:53).

## PCM-Bits Tageslauf 12.12.2026 (Stufe 2 auf ras5, Tag 1)

Neu: zwei Fahrten auf ras5, 132056 (7 min Motor) und 140129 (6 min), beide mit Beifahrer, dazu die drei Stand-Logs vom 11.12.
abends (190907 ohne Kampagne, 190948 noch mit dem leeren ras5-Zustand: J0/J1 neu, 187 positiv / 1545 NRC, wie erwartet).
Gesundheit sauber (Poller 100,00 %, Lambda/Klopfen 41,6/42,2/s, Kampagne 8839 Anfragen, alle positiv), keine
`pcm_campaign_*`-Warnung, 34 Hypothesen ohne Verstoß. Rotation wie geplant mit dem von car übernommenen Stand: Gruppe 2
(035D … 03A1) bis 313 s in 132056 fertig, danach Gruppe 3 (03A2, 03A9, 03AC, 03AD, 03B5, 03B9, 03BA, 03BD), Stand 391 s.

**0x42B Bit7 gegen 0x0378 (vorgemerkt seit 30.11.), jetzt von Hand geprüft** (Scratch `b42.py`): Der Rechner-Kandidat
„Bit7 == 0378 B0 Bit6“ (B0 ≥ 64) ist am 12.12. aus der Liste gefallen und trägt so nicht: 0378 B0 ist ein schwankender
Wert 12..88 (Grundwert 0x0C), Bit6 nur die Überschreitung von 64, die 99,5 % Gleichheit kommen von der Nullen-Grundrate.
Bit7 selbst ist ein Kurzpuls (meist 0,05–1 s) und fällt aber durchweg mit **Spitzen** in B0 zusammen:

| Log | Pulse | B0-Maximum ±0,7 s um den Puls | P(Puls ±0,7 s \| B0 ≥ 60) |
|---|---|---|---|
| 25.11. 080625 | 29 | 30–84 (9 ohne Abtastung) | 16/21 |
| 30.11. 080808 | 13 | 48–88 | 20/29 |
| 02.12. 145918 | 28 | 43–83 | 26/30 |
| 07.12. 150117 | 11 | 60–86 | 24/28 |
| 12.12. 132056 | 7 | 44–70 | 5/6 |

Keine feste Schwelle erkennbar (bei ~1,5 Hz Abtastung von 0378 auch nicht messbar). Neu im Register als **H-B-13**
(Kandidat, Klasse 2) mit Vorhersage; alle Logs bis heute sind Herleitung. Entscheidend wäre 0378 allein mit ≥ 5 Hz
(Hotlist), dann lassen sich Schwelle/Hysterese direkt messen.

**Holdout:** H-B-08 und H-P0-01 brauchen F462/F465/F4A4, die in der Rotation erst wieder in späteren Gruppen kommen,
heute kein Fortschritt.

**Nicht geprüft:** 0x1E04 und 0x036C (Gruppe 2 lief heute nur 282 s in 132056; 0x4FA Bit30 gegen 036C bleibt vorgemerkt),
0x20A 1|10, Kandidatenliste sonst (64, davon 38 exakt, 201 Logs; gegenüber 11.12. nur 0x42B 7|1 weg).

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. DBC und `status/can-open-fields.md` unverändert. Nicht committet.

## PCM-Bits Tageslauf 14.12.2026 (Stufe 2 auf ras5, Tag 2)

Neu: fünf Fahrten auf ras5 (073923 62 min Motor, 150104 44 min, 161715 13 min, 165514 12 min, 171448 1 min).
Gesundheit sauber: Poller 99,98–100,00 %, Lambda/Klopfen 41–45/s, 88 778 Kampagnen-Anfragen, alle positiv, 0 NRC,
keine `pcm_campaign_*`-Warnung. 35 Hypothesen ohne Verstoß. Info-Befund: 165514 Taktabweichung H-A1-14/-15/-16
−27…−29 ppm (Einzellog, kurze Fahrt, nicht weiter verfolgt). Rotation: Gruppen 3 bis 11 durchlaufen (073923 von 03A9 bis
280A, danach 2B00 … DA8A), Stand Gruppe 11, 209 s.

**0x1E04 (vorgemerkt seit 30.11.) von Hand geprüft** an 073923 (n 1431, Holdout): 4 Byte, nur Byte2 variiert, genau
vier Werte. Gegen 0x130 Byte7 (Kupplungspedal 0,5 %/LSB, H-B-03):

| 1E04 Byte2 | n | 0x130 Byte7 (min–max, Median) |
|---|---|---|
| 0x20 | 1019 | 0–84, 0 (los) |
| 0x00 | 27 | 0–82, 20 (Übergang) |
| 0x80 | 71 | 84–171, 109 |
| 0xC0 | 314 | 169–200, 199 (ganz getreten) |

Byte2 ist eine Stufenanzeige des Kupplungspedals (Bit7 ab ~42 %, Bit6 ab ~85 %, Bit5 = ganz los; die Schwellen sind bei
~1 Hz Abtastung unscharf), keine Kopie (r 0,98, bitgleich nur 0,6–1,2 %). Die Rechner-Kandidaten 0x130 63|1..3 und
0x166 6|x/7|x gegen 1E04 treffen nur die MSBs der schon belegten Pedalwerte (H-B-02/H-B-03, Klasse 1). Als **V-B-02**
verworfen, keine offenen Bits betroffen.

**Holdout:** 0x1985 und 0x0914 kamen in 073923 vor, ihre Hypothesen H-B-09/H-B-04 sind aber durch H-B-11/H-B-05 abgelöst.
0x0378 (H-B-13), F462/F465/F4A4 (H-B-08, H-B-07, H-P0-01) und 0x036C waren heute nicht in der Rotation, also kein
Fortschritt.

**Kandidatenliste:** 62 (37 exakt) über 206 Logs. Gegenüber 12.12. nur 0x130 63|2 gegen DA02 weggefallen, nichts neu.

**Belegt/verworfen:** nichts bestätigt, V-B-02 verworfen. DBC und `status/can-open-fields.md` unverändert. Nicht committet.

## USV für ras5: Kondensatormodul geliefert (2026-12-14)

Geliefert ist ein Superkondensator-Modul von cda-cap (Platine HPV1025BBC), nicht der früher favorisierte qUPS-P-SC.
Fotos liegen unter `docs/status/images/usv/`.

- **Modul:** 6 Zellen 10 F/2,7 V in Reihe, zusammen 1,67 F bei maximal 16,2 V. Jede Zelle hat einen eigenen
  Shunt-Balancer (Spannungswächter U, Transistor Q, 100 Ω in Bauform 2512, ≈27 mA bei 2,7 V). Bei 14,4 V liegt jede
  Zelle bei 2,4 V, die Balancer sind dann aus. Lötstellen an den Zellanschlüssen sind von Hand gelötet; bei C3/C4 mit
  der Lupe nachsehen.
- **Energie:** 14→8 V ≈ 110 J, 14→6 V ≈ 133 J. Das reicht für etwa 9–11 s bei 10 W bzw. 15–19 s bei 6 W. Genug, um
  das Anlassen zu überbrücken (Buchse 1–3 s stromlos) und sofort herunterzufahren; nicht für eine Wartezeit danach.
- **Stromversorgung von ras5:** ras5 hängt NICHT am 36-W-Adapter (das war car). Die 12-V-Hohlbuchse des
  GeeekPi-Gehäuses EP-0194 sitzt auf der Anschlussplatine CX-PORT-V2 (dazu USB-C, HDMI, Klinke, 50-polige Leiste zur
  Hauptplatine) und hängt direkt an der Zigarettenanzünder-Buchse. Auf der CX-PORT-V2 sitzen nur ein SMD-Bauteil im
  SMA/SMB-Gehäuse (wahrscheinlich Verpolschutz- oder TVS-Diode) und ein Elko 100 µF/25 V. Der 12→5-V-Wandler sitzt
  also auf der Hauptplatine; die minimale Eingangsspannung ist unbekannt und wird gemessen statt geschätzt (Modul
  laden, Stecker ziehen, Sekunden bis zum Ausfall zählen, Spannung am Modul im Moment des Ausfalls messen).
- **Geplante Verschaltung:** Buchse + → Sicherung 7,5 A → D1 (Schottky SR560, gegen Rückspeisung) → Knoten A →
  Hohlbuchse. Am Knoten A eine TVS 1.5KE18A nach Masse und das Modul über 4,7 Ω/10 W, parallel dazu D2 (Anode zum
  Modul): laden über den Widerstand (≈3 A Spitze, voll nach ≈40 s), entladen über D2. D1 bleibt nötig, auch wenn
  die CX-PORT-V2 eine eigene Diode hat, weil diese hinter dem Modul sitzt.
- **Signal „Strom weg“ (Nutzerentscheid):** kommt über CAN, kein Optokoppler. Abschalten bei KeyState OFF, Stille
  auf dem Bus nur als Rückfallebene mit kurzer Wartezeit. Nicht abgedeckt: Stromausfall bei laufender Zündung und
  der Ausschalter am Display (trennt hinter dem Modul hart).

## PCM-Bits Tageslauf 15.12.2026 (Stufe 2 auf ras5, Tag 3)

Neu: zwei Fahrten (075558 46 min Motor, 155613 45 min). Gesundheit sauber: Poller 100,00/99,99 %, Lambda/Klopfen
42–43/s, 56 488 Kampagnen-Anfragen, alle positiv, 0 NRC (155613: 116 Anfragen ohne Antwort, 0,4 %, keine Warnung),
keine `pcm_campaign_*`-Warnung. 35 Hypothesen ohne Verstoß. Rotation heute nur Mode 22 über DA84…DAB4 und F40x
(24 bzw. 32 DIDs), Stand Gruppe 16, 463 s.

**Holdout:** 0x0378 (H-B-13), 0x036C, F462/F465/F4A4 (H-B-08, H-B-07, H-P0-01) waren nicht in der Rotation, kein
Fortschritt.

**Kandidatenliste:** 62 (37 exakt) über 208 Logs, gegenüber 14.12. nichts weg, nichts neu. Einzige Änderung: die zehn
0x130-Bits 40…55 gegen F40C (Mode-01-PID 0x0C, Drehzahl) haben einen Log mehr (7→8). Das sind die Bits von
EngineRPM_related_2 (H-B-06, Klasse 1), nichts Offenes.

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` unverändert. Nicht committet.

## Dash 2: Pi-Status-Screen per Wischen (15.12.2026)

Nutzerwunsch: auf ras5 ein Screen mit den Pi-Grunddaten, offline auch während der Fahrt, erreichbar durch Wischen
nach links. Umgesetzt in Dash 2 selbst (kein Plugin, ras5 läuft ohne Plugins):

- `scripts/pi_info.py`: sammelt in einem Hintergrund-Thread (startet beim ersten Öffnen, 1 s; `vcgencmd`, `nmcli`,
  `bluetoothctl` nur alle 3 s) CPU-Temperatur, Takt (aktuell/max), Last gesamt und je Kern (`/proc/stat`), RAM/Swap,
  Drosselung jetzt und seit Boot (`vcgencmd get_throttled`), WLAN (SSID, Signal, Frequenz, IP), Bluetooth (Controller
  an, verbundene Geräte mit Namen), Laufzeit/Load, freien Platz in `canlogs`. Nur lokal, kein Netz nötig. `iw` gibt es
  auf ras5 nicht, `get_throttled` nicht in `/sys` → Unterprozesse im Thread, nie im GUI-Thread.
- `dash2_gui.py`: `PiInfoScreen` (3×3 Kacheln, Temperatur orange ab 70 °C, rot ab 80 °C), `_SwipeRoot` wertet jede
  Berührung aus: waagerecht ≥ 20 % der Breite und mindestens doppelt so weit wie senkrecht. Links → Pi-Screen, rechts →
  zurück. Der Pi-Screen hat Vorrang vor allem, auch vor der Fahrt (`update_state`), bis zurückgewischt wird.
- Fallstrick beim lokalen Test: `Clock.schedule_interval(lambda: cond and f())` meldet den Timer ab, sobald die Lambda
  `False` liefert – Werte blieben leer. Jetzt Methode `_pi_tick` ohne Rückgabewert.
- Tests: `pi_info.py --selftest`, `test_dash2_gui.py` um Wisch-Richtung/Vorrang und Screen-Aufbau erweitert, lokal
  und auf ras5 grün. Commit `5908c55`, auf ras5 deployt (`deployed` = `5908c55`), Dash 22:01:58 neu gestartet, Log
  ohne Fehler. Auf ras5 gemessen: 52,6 °C, 700/1800 MHz, 397/907 MB RAM, WLAN 66 %, `throttled=0x0`.

**Offen:** echtes Wischen am Touchdisplay noch nicht vom Nutzer bestätigt (Touch kommt dort als Maus-Ereignis,
`touch.ox` gilt dafür ebenso). car hat den Screen nicht (steht auf älterem Stand).

**Nachtrag 15.12.2026, später:** Nutzer bestätigt am Touchdisplay von ras5: Wischen klappt, Screen sieht gut aus.
- **16.12.: Modul „ideale Diode“ da** (Foto `ideale-diode-modul.jpg`): großer MOSFET plus Steuer-IC U1 (SOT-23-6), Anschlüsse
  VIN/VOUT/GND/GND. Durchlassrichtung ist VIN → VOUT. GND muss angeschlossen werden, sonst steuert U1 den MOSFET
  nicht an und der Strom fließt nur über die Body-Diode (≈0,7 V Abfall, Wärme). Für GND reicht ein dünnes Kabel.
  Prüfen: unter Last nur wenige mV zwischen VIN und VOUT, mit Spannung nur an VOUT bleibt VIN spannungsfrei.
  Laut Amazon-Angebot (OTOTEC, B0FNY9MWLX, 2er-Pack) ist der Steuerbaustein ein TI LM74700: arbeitet ab 3,2 V
  (Modul angegeben mit 5–30 V), Ruhestrom ≈80 µA, sperrt in weniger als 1 µs gegen Rückstrom, bis 10 A. Damit passt
  das Modul für D1 und D2: Entladen bis 6–8 V geht, gegen Lastspitzen schützt weiter die TVS 1.5KE18A (bleibt unter 30 V).

## ras5: Herunterfahren bei Zündung aus (2026-12-16)

Die Kondensator-USV ist eingebaut und funktioniert: ras5 übersteht das Anlassen; nach Zündung aus bleiben ≈10 s bis
zum Ausgehen (passt zur Rechnung, ≈100 J bei ≈10 W). Bisher stoppte `session_logger.py` bei KeyState OFF nur candump,
danach ging der Pi hart aus.

Neu in `session_logger.py`:
- Bei KeyState OFF: candump stoppen, `os.sync()`, nach `SHUTDOWN_GRACE_S` = 3 s `systemctl poweroff`. Kommt die Zündung
  vorher zurück, wird abgebrochen. 3 s, weil im Testlog vom 11.09. die Zündung nach 2,4 s wieder anging.
- **poweroff, kein reboot (Nutzerentscheid):** Ich hatte zuerst reboot gebaut, damit ein Pi, dessen Zündung während
  des Herunterfahrens zurückkommt, nicht die ganze Fahrt aus bleibt. Der Nutzer will das nicht: Das Netzteil im
  GeeekPi-Gehäuse schaltet bei Unterspannung nicht sauber ab, ein neu startender Pi versucht dann mit ≈4,5 V zu booten.
  Bekannte Grenze: Geht die Zündung erst nach den 3 s wieder an, bleibt der Pi aus, bis der Kondensator einmal leer war.
- Fällt KeyState während einer Fahrt 2 s lang ganz aus (`KEYSTATE_SILENCE_S`), gilt das als Zündung aus.
- Jedes Herunterfahren wird in `canlogs/shutdown.log` vermerkt, weil das Journal mit overlayroot danach weg ist.
- `MX5_SHUTDOWN_ON_OFF=0` in der Dienstdatei schaltet das ab, z.B. für Arbeiten am Pi im Auto bei Zündung aus.
- Hauptschleife liest jetzt mit `bus.recv(timeout=0.5)`, damit der Zeitplan auch bei stillem Bus weiterläuft.
- Test `test_poweroff_after_ignition_off` (Testlog 11.09. plus stiller Bus), alle Tests in `test_session_logger.py` grün.

Zeitbudget: ≈0,5 s Aufzeichnung schließen + 3 s Wartezeit + Herunterfahren muss unter ≈10 s bleiben.
can-logger.service läuft als root, `systemctl poweroff` geht ohne sudo. Commit 7682606, auf ras5 deployt (deployed =
7682606, Import auf dem Pi geprüft; der Dienst läuft erst mit can0 im Auto).

**Messung am Schreibtisch (Netzteil, einmal reboot):** ras5 antwortete nach dem Befehl noch 1,5 s auf Ping. Das Netz
stoppt spät in der Abschaltreihenfolge, danach folgen nur noch NetworkManager, das Aushängen und der Halt; geschätzt
insgesamt 2,5–3,5 s. Damit ≈6–7 s ab Zündung aus, innerhalb der ≈10 s. Nicht exakt gemessen.
**Prüfung nach der ersten Fahrt:** `sudo dmesg | grep mmcblk0p3`. Steht beim Einhängen „recovery complete“ oder
„orphan cleanup“, war die Log-Partition nicht sauber ausgehängt, dann reicht das Zeitbudget nicht. Nach dem
Schreibtisch-Neustart war sie sauber. Dazu `canlogs/shutdown.log` ansehen: ein Eintrag je Fahrtende.

**Erster Test im Auto (16.12., Stand, Motor aus):** `shutdown.log` hat zwei Einträge (13:59:56, 14:01:25). Das Display
entlädt den Kondensator weit genug, danach läuft bei wiederkehrender Spannung alles normal an. Das zweite Herunterfahren
kam aber nicht bis zum Aushängen: Beim Start danach meldete fsck auf p3 „recovering journal“ und auf p1 das Dirty-Bit.
Verloren ging nichts, candump war vorher geschlossen. Nicht repräsentativ: Laut Aufzeichnung ≈13 s ACC und ≈6 s ON,
kein Motorstart, Batterie 11,9 V; der Kondensator war also nur auf ≈11,9 V und evtl. nicht voll geladen. Prüfen nach
einer echten Fahrt mit `journalctl -b 0 | grep systemd-fsck`; `dmesg` allein zeigt das nicht, weil fsck das Journal
schon vor dem Einhängen nachfährt. Genauere Protokollierung (fsck-Ergebnis je Start, Zeitstempel vor dem Aushängen)
vorgeschlagen, vom Nutzer vorerst zurückgestellt.

**17.12.: Wartezeit auf 0,5 s gesenkt (Nutzerentscheid).** Das Aus/An am 11.09. war ein Bedienfehler. Passiert es
wieder, schaltet der Nutzer den Pi per Knopf am Display neu ein. Die 0,5 s fangen nur einen einzelnen OFF-Frame
zwischen ON-Frames ab. `sync` war nie der Grund für die Wartezeit, es dauert höchstens ≈0,4 s. Zeitbudget jetzt
≈0,5 s Aufzeichnung schließen + 0,5 s + Herunterfahren (≈2,5–3,5 s geschätzt) ≈ 4 s.

## PCM-Bits Tageslauf 16.12.2026 (Stufe 2 auf ras5, Tag 4)

Neu: zehn Logs, davon fünf Fahrten mit Motor (080919 40 min, 103729 38 min, 112232/171141/171946/174030/174723
je 3–6 min) und drei Standlogs vom USV-Test (133458, 135923, 140103, Motor 0 min, keine Kampagnen-Anfragen).
Gesundheit sauber: Poller 98,65–100,00 % (die niedrigsten Werte in den Standlogs 135923/140103, je ~15 Anfragen ohne
Antwort), Lambda/Klopfen 41–44/s bei laufendem Motor, 67 612 Kampagnen-Anfragen, alle positiv, 0 NRC, keine
`pcm_campaign_*`-Warnung. 35 Hypothesen ohne Verstoß. Vier Logs (080919, 103729, 112232, 174030) haben je eine defekte
letzte Zeile – passt zum Abschalten, nicht zur Kampagne. Rotation heute F40x…F46D, F48E…F4A6 und 0301…0357.

**H-B-08 (0x20A Bit39/Bit24 gegen F462), von Hand (Scratch `hb08.py`, nächster 0x20A-Frame zur Antwort):**
103729 P(1|Moment==0 %) 0,505 (n 111), P(1|Moment>=6 %) 0,990 (n 1146), Bit24 == NOT Bit39 100 % (n 1346);
080919 nur kurz F462 (n 109): 0,375 (n 8) / 0,966 (n 87) / 100 %. Gleiches Muster wie 02.–11.12., Schub-Anteil mit
Bit 1 diesmal höher (bisher 0,17–0,25). Bleibt Kandidat.

**Holdout:** 0x0378 (H-B-13) und 0x036C nicht in der Rotation, kein Fortschritt.

**Kandidatenliste:** 62 (37 exakt) über 218 Logs, gegenüber 15.12. nichts weg, nichts neu. Nur Log-Zähler erhöht:
0x130 Bits 40…55 gegen F40C (8→9, H-B-06, Klasse 1) und 0x165 Bits 60…63 gegen F4A4 (20→21, H-P0-01-Umfeld/Gang,
schon belegt). F433 (Mode-01-PID 0x33, Luftdruck) ist nicht mehr überall konstant (52 statt 53 konstante DIDs) –
erwartbar, keine Bit-Deutung.

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` unverändert. Nicht committet.

## PCM-Bits Tageslauf 17.12.2026 (Stufe 2 auf ras5, Tag 5)

Neu: zwei Fahrten (080704 43 min Motor, 162418 49 min). Abgeholt im zweiten Lauf (18:43), weil ras5 beim ersten Lauf
(18:06) nicht erreichbar war. Gesundheit sauber: Poller 99,99 % in beiden Logs, Lambda/Klopfen 41,9/42,4 pro s, 62 312
Kampagnen-Anfragen, alle positiv, 0 NRC, keine `pcm_campaign_*`-Warnung. 35 Hypothesen ohne Verstoß. Rotation:
080704 Mode 22 0319…03BD (24 DIDs, darin 0x0378 und 0x036C mit je 1420 Antworten), 162418 03A2…1E04 (32 DIDs, darin
0x0478 1425, 0x0914 1430, 0x1985/0x1E04 je 1135). Stand Gruppe 6.

**H-B-13 (0x42B Bit7 gegen 0x0378 B0), erster Holdout-Log 080704** (Scratch `hb13.py`): 57 Pulse, 26 davon mit
Abtastung im Fenster ±0,7 s. (a) B0max ≥ 44 nur bei 22/26 = **0,846 < 0,90, verletzt**; (b) P(Puls | B0 ≥ 60) 28/34
= 0,824, erfüllt. Alle vier Fehltreffer sind Ein-Frame-Pulse (0,05 s, B0max 29/29/21/12). Bei einem (t 849,6 s)
kommt die B0-Spitze 65 erst 0,82 s nach dem Puls, also knapp außerhalb des Fensters. Ein Log-Fehler ist nicht zu
sehen. Die Vorhersage wird nicht gelockert; H-B-13 bleibt Kandidat, das Scheitern steht im Register. Kurze Pulse
lassen sich mit ~1,6 Hz Abtastung nicht entscheiden, das klärt erst 0x0378 in einer Hotlist mit ≥ 5 Hz.

**0x036C (vorgemerkt seit 30.11.) von Hand an 080704:** 2 Byte, B0 nur 0/1 (79-mal 1), B1 ein Wert 0…255. Der
Rechner-Kandidat 0x4FA Bit30 == B0 trifft 96,62 % (Kreuztabelle [[1301,40],[8,71]]). Bit30 ist schon durch H-B-05
(absolute Last ≥ ~50 %, Klasse 2, bestätigt) belegt, und das trifft mit 98,8–99,8 % besser. 0x036C B0 ist offenbar
selbst ein Lastflag der PCM. Als **V-B-03** verworfen, keine offenen Bits betroffen.

**Gegenprobe H-B-02/H-B-03 an 162418** (0x0478 n 1425, Scratch `hb0203.py`): 0x130 B7 == round(W·200/65536)
bitgleich 99,37 % (Frame davor oder danach; nur davor 81,68 %). 0x166 B0 gegen W: r 0,9983, auf Differenzen
0,9873, Steigung −0,4 % gegen 250/65536, Bereich 0…249. Beide weiter erfüllt.

**Kandidatenliste:** 60 (37 exakt) über 220 Logs, gegenüber 16.12. 4 weg, 2 neu. Alle betroffenen Einträge
betreffen Kupplungsbits: 0x130 63|2 gegen 0x0478 (B0/W0/b0.7) ist weg, dafür 63|1 (B0/W0) neu; 0x166 6|2 gegen
0x1E04 b2.6 ist zu 6|1 zusammengefallen. Sonst sind nur Log-Zähler gestiegen, bei 0x0478 (9→10) und 0x1E04 (4→5).
Das sind die MSBs der Kupplungspedalwerte (H-B-02/03, Klasse 1) bzw. V-B-02, nichts Offenes. 52 DIDs weiter überall
konstant.

**Belegt/verworfen:** nichts bestätigt; V-B-03 verworfen; H-B-13 mit Vorhersageverletzung, bleibt Kandidat. DBC und
`status/can-open-fields.md` unverändert. Nicht committet.

## ras5: erste Fahrten mit Kondensator-USV, Dateisysteme sauber (2026-12-17)

`canlogs/shutdown.log` auf ras5 meldet „Zuendung aus, poweroff“ um 08:52:52 und 17:16:50, je eine Sekunde nach dem
Kampagnen-Ende der Fahrt. Beim nächsten Start (18:41:56, nur ein Boot im Journal) meldet
`journalctl -b 0 | grep systemd-fsck`: `canlogs: clean` (p3) und p1 ohne „dirty“. Damit lief das Herunterfahren nach
einer echten Fahrt (Wartezeit 0,5 s, Commit 94a2bd0) bis zum Aushängen durch, anders als im Standtest am 16.12.
(11,9 V, p3 journal recovery). Geprüft wurde nur der letzte Boot; die Abschaltung um 08:52 ist im Journal nicht mehr
sichtbar.

## PCM-Bits Tageslauf 18.12.2026 (Stufe 2 auf ras5, Tag 6)

Neu: vier kurze Fahrten (141713 7 min Motor, 145551 12 min, 153755 12 min, 155653 3 min). Gesundheit sauber: Poller
99,98–100,00 %, Lambda/Klopfen 40,7–43,0/s, 23 271 Kampagnen-Anfragen, alle positiv, 0 NRC, keine
`pcm_campaign_*`-Warnung. Hypothesen ohne Verstoß; geprüft 34 statt 35, weil H-A1-20 (0x4F0) in so kurzen Logs kein
Ergebnis liefert (155653 hat nur die 13 H-A2-Prüfungen). Rotation: 093C…1E04, 2028…4028, 4029…C126, Stand Gruppe 8, 749 s.

**Gegenprobe H-B-11 (0x165 39|3 gegen 0x1985) an 141713:** vorwärts 268/268 gleich, rückwärts (1985 = 7) 24/24 mit
0x165 39|3 = 6 und Bit24 = 1. Weiter erfüllt.

**0x1E04, Korrektur zu V-B-02:** Byte2 zeigte heute zwei Werte (0x90, 0xD0), die im Eintrag vom 14.12. fehlen. Alle sechs
Logs mit dieser DID nachgerechnet (n 7084, Scratch `e04.py`, Frame davor), gegen 0x165 (Gang, Bit24) und 0x130 Byte7:

| Bit in Byte2 | Bedeutung | Beleg |
|---|---|---|
| Bit7 / Bit6 | Kupplung ab ~42 % / ab ~85 % | wie am 14.12. |
| Bit5 | Gang eingelegt, Kupplung nicht getreten (nicht „ganz los“) | 0x00 nur mit Gang 0 (116/116, davon 92 bei Pedal 0) = Leerlauf |
| Bit4 | Rückwärtsgang | 39/39 bei 0x165 Bit24 = 1, sonst nie (162418, 141713) |

0x1E04 ist also ein Gang-/Kupplungs-Statuswort. Die Verwerfung der Feldkandidaten bleibt, keine offenen Bits betroffen.

**Neu → H-B-14 (hypothese): 0x42B Byte1 = DID 0xD993 Byte0.** Der Rechner-Kandidat steht seit dem 26.11. in der Liste, wurde am
27.11. zurückgestellt und erst heute von Hand geprüft (Scratch `d993.py`, acht Logs vom 26.11. bis 14.12.). Wenn die vier
0x42B-Frames um die Antwort gleich sind, stimmen die Werte zu 94,0–98,7 % überein (n 134–1009; 162650 nur 7/7); im
Min/Max-Fenster dieser Frames liegen 93,7–98,4 %. Der Frame davor allein trifft nur 41–85 %, weil sich der Wert schneller ändert
als der Zeitabgleich. Offen: einzelne Ausreißer von 40–100 je Log. Verhalten (Scratch `gen.py`): Motor aus 0, Leerlauf im Stand
Median 104–113, Fahrt meist ~170, Anschlag 190. Es ist nicht die Drehzahl (D993: r 0,67–0,84), der DBC-Name
`EngineRPM_related_3_maybe` führt in die Irre. Auch mit 0x0378 (Generator) kein Zusammenhang (|r| ≤ 0,15). Welche Größe
es ist, bleibt offen. Alle acht Logs sind Herleitung, Holdout = Logs nach dem 18.12. mit 0xD993.

**Holdout:** 0x0378 (H-B-13), F462 (H-B-08), F4A4 (H-P0-01) nicht in der Rotation, kein Fortschritt.

**Kandidatenliste:** 57 (35 exakt) über 224 Logs, gegenüber 17.12. 3 weg (0x130 62|1 und 63|1 gegen 1E04 b2.7, 0x166 7|1
gegen b2.5), nichts neu; Log-Zähler nur bei 1E04 gestiegen (5→6). 52 DIDs weiter konstant.

**Belegt/verworfen:** nichts bestätigt, H-B-14 neu. `status/can-open-fields.md` um 0x42B Byte1 ergänzt, DBC unverändert.
Nicht committet.

### Wochenbilanz (18.12., eine Woche nach 11.12.)

| Klasse | bestätigt | in Prüfung (Register) |
|---|---|---|
| 1 Messwert | 48 Bits: 0x165 B6–7 (16), 0x166 B0 (8), 0x130 B5–7 (24) | 8 Bits: H-B-14 0x42B Byte1 (neu, 0/3) |
| 2 Zustand/Flag | 10 Bits: H-A2-07, H-B-05, H-B-11 (3), H-B-12 (5) | 3 Bits: H-B-08 0x20A Bit39/24, H-B-13 0x42B Bit7 |
| 3 Zähler/Prüfsumme | 48 (A2, 22.11.) | – |
| 4 Konstante/Reserve | H-A2-06 (0x4FA B7) | nicht getrennt gezählt |
| 5 Rest | – | – |

Seit dem 11.12. ist kein Bit dazugekommen. Die Rotation hat auf ras5 einen vollen Umlauf hinter sich (Start Gruppe 2 am
11.12., wieder erreicht am 17.12.). Außer 0xD993 (H-B-14) steht in der Kandidatenliste nur schon Belegtes. H-B-13 braucht 0x0378 mit ≥ 5 Hz (Hotlist), H-B-08 einen eigenen Anker für die Schubabschaltung.
0x4DA, 0x4FE, 0x4D4 und 0x21F haben weiter keine Hypothese im Register.

### Nachtrag 19.12.: Stufe 3 (Hotlist 0378 und D993) freigegeben und deployt (Nutzer-Ja)

`pcm_campaign_config.json`: `stage` 2 → 3, `hotlist` = 0378 (H-B-13), D993 (H-B-14). Bei ~13 Anfragen/s sind das rechnerisch
~6 Hz je DID statt ~1,6 Hz. Geprüft: `pcm_campaign.py --self-test` ok; Planer auf ras5 mit der dortigen Konfiguration und
`state.json` → Job J3, 0378/D993 im Wechsel. Commit `e8c256e`, auf GitHub und ras5 (`deployed`). Wirksam ab der nächsten
Zündung, der Poller lief beim Deploy nicht (kein can0); an einer Fahrt noch nicht geprüft. Die Rotation pausiert bei
Gruppe 8. Zurück auf Stufe 2, sobald beide Hypothesen entschieden sind (frühestens nach 3 Fahrtagen inkl. Kaltstart).

## PCM-Bits Tageslauf 21.12.2026 (Stufe 3, erste Hotlist-Fahrten)

Neu: vier Fahrten, 19.12. 173640 (6 min Motor, Kaltstart, Kühlmittel 6 °C) und 181417 (7 min, warm 43 °C), 21.12. 080844
(33 min, Kaltstart 4 °C) und 150241 (37 min, 28 °C). Gesundheit sauber: Poller 99,99–100,00 %, Lambda/Klopfen 42,2–42,6/s,
57 943 Kampagnen-Anfragen, alle positiv, 0 NRC, keine `pcm_campaign_*`-Warnung, kein Hypothesenverstoß in der Pipeline
(35 geprüft). **Stufe 3 läuft wie geplant:** 0x0378 und 0xD993 abwechselnd, je 5,5–6,3 Hz (vorher ~1,6 Hz).

**H-B-14 (0x42B Byte1 = D993 Byte0), Holdout** (Scratch `hb1314.py`, 4 Frames um die Antwort):

| Log | ruhig gleich (n) | im Min/Max-Fenster (n) |
|---|---|---|
| 19.12. 173640 (kalt) | 0,978 (1088) | 0,966 (2243) |
| 19.12. 181417 | 0,985 (1057) | 0,956 (2489) |
| 21.12. 080844 (kalt) | 0,983 (7039) | 0,977 (11513) |
| 21.12. 150241 | 0,985 (7648) | 0,980 (12726) |

Vorhersage (≥ 93 %) überall erfüllt, Wertebereich 0..190 wie hergeleitet. 2 von 3 Holdout-Tagen, Kaltstart dabei. Bleibt
Hypothese bis zum dritten Tag. Die Kandidatenliste bestätigt das: die D993-Teilfelder (0x42B 11|1, 12|1, 13|1, 15|3) stehen
jetzt in 12 statt 8 Logs, nur 15|5 ist herausgefallen (exakt 0,89, die Restabweichungen um ±1 treffen das LSB).

**H-B-13 (0x42B Bit7 gegen 0x0378 B0), Holdout mit 6 Hz** (Scratch `hb1314.py`, `hb13b.py`):

| Log | Pulse (mit Abtastung) | (a) B0max ≥ 44 | (b) P(Puls \| B0 ≥ 60) |
|---|---|---|---|
| 173640 | 9 (9) | 9/9, min 67 | 73/109 = 0,670 ✗ |
| 181417 | 10 (9) | 9/9, min 67 | 42/68 = 0,618 ✗ |
| 080844 | 47 (39) | 39/39, min 58 | 177/218 = 0,812 |
| 150241 | 64 (56) | 56/56, min 55 | 223/291 = 0,766 |

(a) hält jetzt überall, die Fehltreffer vom 17.12. kamen also von der langsamen Abtastung. (b) ist an beiden Logs vom 19.12.
verletzt, ohne Logfehler. Mit 6 Hz sieht man: der Puls beginnt, wenn B0 von meist 48–63 auf 64–87 springt. Es gibt aber
Episoden mit B0 ≥ 60 ohne Puls, meist Einzelwerte 60–66, doch auch bis 75/84/87 (181417 bei t 57 s: 2,2 s lang bis 87).
Eine reine Pegelschwelle reicht also nicht, eher ein Ereignis beim Anstieg. Vorhersage nicht gelockert, bleibt Kandidat.
Nächster Lauf: Anstiegsrate von B0 vor Pulsen gegen Anstiege ohne Puls.

**Kandidatenliste:** 56 (35 exakt) über 228 Logs, gegenüber 18.12. nur 0x42B 15|5/D993 weg, nichts neu; 52 DIDs weiter
konstant.

**Belegt/verworfen:** nichts bestätigt, nichts verworfen. `status/can-open-fields.md` Zeile 0x42B Byte1 aktualisiert, DBC
unverändert. Nicht committet.

## PCM-Bits Tageslauf 22.12.2026 (Stufe 3, dritter Hotlist-Tag)

Neu: acht Fahrten vom 22.12. (075630 42 min, 120006 43 min, 124426 3 min, 125630 9 min, 140050 15 min, 142241 22 min,
181243 7 min, 185633 6 min Motor; ras5 war vormittags nicht erreichbar, Lauf am Abend). Gesundheit sauber: Poller
99,97–100,00 %, Lambda/Klopfen 41,6–44,7/s, 102 608 Kampagnen-Anfragen, alle positiv, 0 NRC, keine `pcm_campaign_*`-Warnung,
kein Hypothesenverstoß in der Pipeline (35 geprüft). Einziges Kampagnen-Signal: ℹ️ H-A1-07 Taktabweichung +127 ppm an 142241
(Einzellog, nur Info). 0x0378/0xD993 je 5,8–6,4 Hz.

**H-B-14 (0x42B Byte1 = D993 Byte0), dritter Holdout-Tag** (Scratch `hb1314.py`):

| Log | ruhig gleich (n) | im Min/Max-Fenster |
|---|---|---|
| 075630 | 0,984 (9164) | 0,975 |
| 120006 | 0,983 (8259) | 0,977 |
| 124426 | 0,987 (236) | 0,964 |
| 125630 | 0,984 (1453) | 0,965 |
| 140050 | 0,981 (3354) | 0,970 |
| 142241 | 0,981 (3931) | 0,965 |
| 181243 | 0,982 (1251) | 0,963 |
| 185633 | 0,991 (1246) | 0,962 |

Vorhersage (≥ 93 %) an allen 8 Logs erfüllt, Bereich 0..190. Damit drei Holdout-Tage (19./21./22.12., 12/12 Logs) inkl.
Kaltstart: Regel 1 für *bestätigt* ist erreicht. Wie bei H-B-11/12 erst nach Nutzer-Ja auf `bestaetigt` setzen und
DBC-Kommentar (`EngineRPM_related_3_maybe` 15|8: Kopie D993 B0; Name/Größe bleiben offen) eintragen.

**H-B-13 (0x42B Bit7 gegen 0x0378 B0):** (a) an allen 8 Logs erfüllt (B0max ≥ 50 bei jedem abgetasteten Puls). (b) an 6
Logs erfüllt (0,82–0,92), verletzt an 140050 (164/237 = 0,692) und 124426 (1/5, n klein). Ohne Logfehler.

Anstiegsrate (Scratch `hb13rise.py`, alle 12 Hotlist-Logs 19.–22.12.): 415 Übertritte von B0 < 60 auf ≥ 60 ohne schon
laufenden Puls, davon 271 mit Puls zwischen der vorigen Abtastung und +0,7 s.

| Merkmal beim Übertritt | P(Puls \| ja) | P(Puls \| nein) |
|---|---|---|
| Sprung zur vorigen Abtastung d1 ≥ 15 | 0,971 (n 102) | 0,550 (n 313) |
| d1 ≥ 10 | 0,802 (n 253) | 0,420 (n 162) |
| B0 ≥ 70 beim Übertritt | 0,966 (n 59) | 0,601 (n 356) |
| B0 ≥ 64 beim Übertritt | 0,893 (n 178) | 0,473 (n 237) |

d1 im Median 13 mit Puls gegen 7 ohne; mit Puls steigt B0 weiter (nächster Wert Median 69 gegen 57). Steile, hohe Anstiege
bringen fast immer den Puls, flache aber noch in gut der Hälfte der Fälle. Die Flanke ist bei ~6 Hz also nicht scharf zu
trennen, oder das Bit hängt an einer schnelleren internen Größe. Vorhersage nicht gelockert, bleibt Kandidat. Nächster
Schritt: Pulsbeginn zeitlich gegen den B0-Übertritt (kommt das Bit vor oder nach dem Anstieg?).

**Belegt/verworfen:** nichts neu bestätigt, nichts verworfen; H-B-14 erfüllt Regel 1 (Übernahme offen).
`status/can-open-fields.md` Zeile 0x42B Byte1 aktualisiert, DBC unverändert. Nicht committet.

### Nachtrag 22.12.: H-B-14 bestätigt (Nutzer-Ja)

Register `stand` hypothese → bestaetigt. DBC: Kommentar zu `EngineRPM_related_3_maybe` (0x42B 15|8) beginnt jetzt mit
„BESTAETIGT 2026-12-22 … bitgleiche Kopie von PCM-DID 0xD993 Byte0“, die alte Herleitung bleibt dahinter stehen. Signalname,
Lage und Skalierung unverändert, weil die physikalische Größe von D993 offen ist; die Dekodierung ändert sich also nicht
(cantools lädt die DBC, Testframe ergibt dieselben Werte). Damit Klasse 1 +8 Bits: 56 Bits bestätigt. H-B-13 bleibt offen,
deshalb weiter Stufe 3 (Hotlist 0378 + D993). D993 könnte aus der Hotlist, das ist eine Konfigurationsänderung auf dem Pi und
braucht ein eigenes Ja. Nicht committet.

### Nachtrag 22.12. abends: D993 von der Hotlist, deployt (Nutzer-Ja)

`pcm_campaign_config.json`: `hotlist` 0378, D993 → nur 0378 (H-B-13), Stufe 3 bleibt. Bei ~13 Anfragen/s sind das rechnerisch
~13 Hz für 0x0378 statt ~6 Hz; das hilft auch beim nächsten Schritt (Pulsbeginn gegen B0-Anstieg zeitlich). Geprüft:
`pcm_campaign.py --self-test` ok; Planer mit der neuen Konfiguration und dem `state.json` von ras5 → nur noch `22 0378`.
Commits `23fc5f8` (Doku/DBC bis 22.12.) und `fdccfa7` (Konfiguration), auf GitHub und ras5 (`deployed`, Arbeitskopie
aktualisiert). Beim Deploy lief auf ras5 kein Poller, kein can0 und kein canplayer; wirksam ab der nächsten Zündung, an
einer Fahrt noch nicht geprüft.

### PCM-Bits 24.12.: erste Fahrten mit 0378 allein in der Hotlist (H-B-13)

Drei Logs vom 23.12. (ras5: 123926 13 min, 131011 11 min, 132619 3 min Motor). Gesundheit sauber: Poller 99,97–100,00 %,
Lambda/Klopfen 41,8–45,0/s, 18 126 Kampagnen-Anfragen, alle positiv, 0 NRC, keine `pcm_campaign_*`-Warnung, kein
Hypothesenverstoß (34 geprüft). ℹ️ H-A1-22 +26,4 ppm an 131011 (Einzellog). Der Deploy vom 22.12. wirkt: 0x0378 jetzt mit
11,8–12,6 Hz (vorher ~6 Hz), keine D993-Anfragen mehr.

**H-B-13 Vorhersage** (Scratch `hb1314.py`): (a) an allen 3 Logs erfüllt, jeder abgetastete Puls hat B0max ≥ 63 (11/11,
22/22, 2/2). (b) P(Puls | B0 ≥ 60) 123926 110/145 = 0,759, 131011 213/237 = 0,899, 132619 18/21 = 0,857, alle erfüllt.

**Pulsbeginn gegen B0-Übertritt** (Scratch `hb13lag.py`, 35 Pulse, 0x42B alle 0,05 s, 0378 alle ~0,083 s): Übertritt von
B0 auf ≥ 60 liegt im Median −0,01 s vor dem Pulsbeginn (Quartile −0,06/+0,005 s, 31/35 in −0,11…+0,05 s), also im Rahmen der
Auflösung gleichzeitig; kein fester Vorlauf in eine Richtung. B0 direkt vor dem Puls 55–77, direkt danach immer ≥ 61. Die
vier Ausreißer (−0,13 bis −0,54 s) sind Fälle, in denen B0 schon ohne Puls ≥ 60 war (66–77).

**Pegelverhalten** (Scratch `hb13thr.py`, je 0378-Abtastung, Puls im nächsten 0x42B-Frame):

| B0 | P(an \| vorher aus) (n) | P(an \| vorher an) (n) |
|---|---|---|
| 44–59 | 0,00–0,01 (1072) | 0,00 (5) |
| 60–63 | 0,15 (80) | 0,37 (19) |
| 64–67 | 0,56 (34) | 0,71 (42) |
| 68–87 | 0,03 (29) | 0,89–1,00 (199) |

Eingeschaltet wird fast nur beim Durchlauf durch 60–67. Ist B0 schon hoch (≥ 68) und das Bit aus, kommt es praktisch nie
(1/29). Steht das Bit, bleibt es bei hohem B0 an, endet aber nach 0,05–1,3 s trotzdem (B0 beim Ende Median 70 → 63). Das
passt zu einem flankengetriggerten Ereignis mit Haltezeit, nicht zu einer Pegelschwelle. Neu gegenüber 22.12.: bei 12 Hz ist
die Flanke zeitlich nicht mehr von der Ursache zu trennen, die Frage „vor oder nach dem Anstieg“ ist damit beantwortet
(gleichzeitig). Offen bleiben Haltezeit/Ende und warum manche Durchläufe durch 60–67 keinen Puls bringen.

**Belegt/verworfen:** nichts. H-B-13 bleibt Kandidat, Vorhersage unverändert (an diesen 3 Logs erfüllt). Register ergänzt,
`status/can-open-fields.md` und DBC unverändert. Nicht committet.

### PCM-Bits 27.12.: fünf Fahrten mit 0378 bei 12 Hz (H-B-13), Wochenbilanz

Fünf Logs vom 27.12. (ras5: 112453 6 min, 113553 105 min, 133140 33 min, 145316 87 min, 162254 32 min Motor). Gesundheit
sauber: Poller 99,99–100,00 %, Lambda/Klopfen 41,8–42,5/s, 186 846 Kampagnen-Anfragen, alle positiv, 0 NRC, keine
`pcm_campaign_*`-Warnung, kein Hypothesenverstoß (35 geprüft). 0x0378 mit 11,6–12,8 Hz.

**H-B-13 Vorhersage** (Scratch `hb1314.py`): (a) überall erfüllt: 6/6, 110/110, 56/57 = 0,982, 89/89, 60/60 Pulse mit
B0max ≥ 44. Der eine Fehltreffer (133140 t 105,9 s, Puls 0,10 s, B0max 33) fällt in eine 0,7-s-Lücke der 0378-Abtastung; B0
steigt danach auf 67–80 (+1,1 s). Abtastlücke, kein Widerspruch. (b) P(Puls | B0 ≥ 60) 112453 65/88 = 0,739, 113553
1503/1876 = 0,801, 133140 776/815 = 0,952, 145316 1679/1727 = 0,972, 162254 853/872 = 0,978, alle erfüllt.

**Pegelverhalten** (Scratch `hb13thr.py`, alle 5 Logs, je 0378-Abtastung, Puls im nächsten 0x42B-Frame):

| B0 | P(an \| vorher aus) (n) | P(an \| vorher an) (n) |
|---|---|---|
| 44–55 | 0,00–0,01 (7107) | 0,00–0,12 (27) |
| 56–59 | 0,04 (1614) | 0,06 (52) |
| 60–63 | 0,17 (815) | 0,63 (355) |
| 64–71 | 0,39 (251) | 0,93–0,97 (1430) |
| 72–88 | 0,00–0,25 (75) | 0,99–1,00 (2452) |

Einschalten wie am 24.12. fast nur beim Durchlauf durch 60–71, bei schon hohem B0 kaum (8/75). Neu: steht das Bit, hält es
bei B0 ≥ 72 praktisch immer (0,99–1,00), und es endet, wenn B0 fällt (letzter Wert im Puls Median 65, erster danach 61).
Pulse hier bis 4,15 s, 90-%-Quantil 0,9–3,6 s (Scratch `hb13dur.py`). Das passt eher zu Einschalten an der Flanke über ~60
und Halten, bis B0 unter ~60–64 sinkt (Hysterese mit Einschaltbedingung), als zur Haltezeit-Deutung vom 24.12. (dort n 199 im
Halte-Bereich, hier 2452). Offen bleibt, warum ein schon hohes B0 ohne Puls praktisch nie einschaltet.

**Belegt/verworfen:** nichts. H-B-13 bleibt Kandidat, Vorhersage unverändert (an allen 5 Logs erfüllt, zusammen mit 24.12.
jetzt 8 Hotlist-Holdout-Logs in Folge ohne Verstoß). Register ergänzt, `status/can-open-fields.md` und DBC unverändert.

**Wochenbilanz (27.12., Vorwoche 18.12.):**

| Klasse | bestätigt | in Prüfung (Register) |
|---|---|---|
| 1 Messwert | 56 Bits: 0x165 B6–7 (16), 0x166 B0 (8), 0x130 B5–7 (24), 0x42B Byte1 (8, H-B-14 am 22.12.) | – |
| 2 Zustand/Flag | 10 Bits: H-A2-07, H-B-05, H-B-11 (3), H-B-12 (5) | 3 Bits: H-B-08 0x20A Bit39/24, H-B-13 0x42B Bit7 |
| 3 Zähler/Prüfsumme | 48 (A2, 22.11.) | – |
| 4 Konstante/Reserve | H-A2-06 (0x4FA B7) | nicht getrennt gezählt |
| 5 Rest | – | – |

Seit 18.12. +8 Bits Klasse 1 (H-B-14). Stufe 3 läuft mit Hotlist nur 0x0378. 0x4DA, 0x4FE, 0x4D4 und 0x21F weiter ohne
Hypothese. Nicht committet.

## Tankstopps 16.12. und 27.12., Intervalle L und M (2026-12-27, Angaben des Nutzers)

Nutzerangaben: 16.12. 11:21 voll 36,99 l, 27.12. 11:35 voll 26,98 l, 27.12. 16:21 **Teilbetankung 10,47 l** (nicht voll).
Alle drei sind im Tankbuch live erkannt: `refuel` 16.12. 11:22 vor 10,20 l (112232), `refuel` 27.12. 11:36 vor 19,25 l
(113553), `resync` 27.12. 16:23 11,76 → 21,26 l (162254). Zählerverbrauch = Summe aller Abnahmen im Tankbuch, ohne die
Sprünge bei refuel/anchor/resync (Scratch `fuel.py`). Fahrten ohne Logger aus `VehicleOdometerReading` (Lücken zwischen
aufeinanderfolgenden Logs), mit ~7,5 l/100 km geschätzt.

| Intervall | getankt | Zähler (4913/l) | km ohne Logger | Zähler + Schätzung | Rest | rechnerisch |
|---|---|---|---|---|---|---|
| L 07.12. 08:49 → 16.12. 11:21 (485 km) | 36,99 l | 35,11 l | 6 (11.12. ras5-Wechsel 4, 16.12. 2) | ≈ 35,5 l | **−1,5 l** | ≈ 4715/l |
| M 16.12. 11:21 → 27.12. 11:35 (333 km) | 26,98 l | 25,25 l | 2 (je 1, evtl. Rundung) | ≈ 25,4 l | **−1,6 l** | ≈ 4625/l |

Anker dazwischen (Geber verlässt die Sättigung, Tankbuch setzt 42,6 l): 07.12. vorher 42,29, 17.12. vorher 43,10, 27.12.
vorher 41,76. Die Streuung der Anker (±0,8 l) zeigt, wie unsicher „voll = 45,0 l“ je Einzelintervall ist. Von Anker zu Anker
gerechnet (ohne Logger-Schätzung): 07.12.→17.12. −2,7 l, 17.12.→27.12. −0,4 l, zusammen −3,1 l (mit Schätzung ≈ −2,5 l),
gleiche Richtung und Größe wie L + M (−3,1 l mit Schätzung).

**Teilbetankung 27.12. 16:21:** der Geber springt nur um +9,50 l, getankt waren 10,47 l. Am 28.11. (+0,55 l) und 06.12.
(+0,4 l) lag der Geber über der getankten Menge. Diesmal liegt er ~1 l darunter, gemessen gegen den Zählerstand vor dem
Tanken. Seit dem Anker 27.12. 12:18 hat der Zähler 30,84 l gezählt. Bei ~4 % Unterzählung wären es real ≈ 32,1 l, der Tank also
vor dem Tanken bei ≈ 10,5 statt 11,76 l, nach dem Tanken bei ≈ 21,0 l. Der Geber zeigt 21,26 l, also wieder +0,3 l wie an den
früheren Teilbetankungen. Die Teilbetankung passt damit unabhängig zu einer Unterzählung von ~4 %.

**Bilanz:** G, I, J, K, L, M, also sechs Intervalle in Folge, liegen im Minus. Kette K+L+M (28.11. 22:31 → 27.12. 11:35):
getankt 105,30 l, Zähler mit Schätzung ≈ 100,96 l → −4,3 l (−4,1 %), rechnerisch **≈ 4710 Schritte/l** statt 4913. Die
Skala bleibt 4913, die Entscheidung trifft der Nutzer (Umstellung = can_backend, build_datalake + SCHEMA, DBC, Backfill, Pi-Deploy wie
am 28.11.).

### Nachtrag 27.12.: Skala 4710/l (Nutzer-Ja)

Umgesetzt wie am 28.11.: `can_backend.FUEL_STEPS_PER_L` 4913 → 4710 (Dash-Verbrauch, Tankinhalt, Tankbuch),
`build_datalake.FUEL_COUNTS_PER_G = 4710/745`, `SCHEMA_VERSIONS["can"]` 13 → 14 (der nächste Datalake-Bau liest alle
CAN-Logs neu ein, `FuelRate_CAN` steigt um 4,3 %), DBC-Kommentar (extended), Status-Docs. `test_can_backend.py` grün.
`fuel_ledger_backfill.py` mit 4710 neu gerechnet (545 Zeilen bis 27.12.). Im Tankbuch werden wie am 28.11. nur die 230
nachberechneten Zeilen (bis 04.11. 163818) ersetzt, die 276 Live-Zeilen (ab 04.11. abends, mit 4985 bzw. 4913 gerechnet)
bleiben. Die Massen der schon verarbeiteten Logs ändern sich dadurch nicht.

Nebenbefund der Nachrechnung: Sie setzt bei 23.12. 132619 einen resync 18,5 → 30,1 l und bei 27.12. 112453 zurück
30,0 → 19,3 l. Bei 162254 setzt sie den Geber auf 16,4 l statt 21,26 l wie live. Das Live-Tankbuch kennt beide Sprünge nicht. Die
Nachrechnung liest den Geber aus dem dekodierten Parquet, live liest das Backend die ersten Sekunden nach Zündung. Vermutlich
schwappt der Tank beim Abstellen. Für die Skala unerheblich (L/M/Teilbetankung sind aus dem Live-Tankbuch gerechnet), nicht
weiter untersucht.

## Dash 2: vier Abstürze am 27.12. beim Abreißen des Displays (2026-12-27, Nutzer sah zwei Neustarts)

Quelle: `canlogs/applogs/dash2_gui.log` auf ras5 (das Journal ist flüchtig, ältere Boots fehlen). `respawn.sh` hat das Dash
viermal nach `rc=1` neu gestartet: 12:49:52 und 13:11:06 (Fahrt 113553), 13:59:35 (133140), 16:20:15 (145316, 10 s vor
Zündung aus). Davor gab es seit dem 10.12. nur einen einzigen `rc=0` (15.12., von Hand).

Jedes Mal läuft es gleich ab: Die Kivy-Zeile `MTD </dev/input/eventN> input device disconnected` zeigt, dass der Touch-Controller des
Displays (USB `0416:c168` TSTP MTouch, hinter dem VIA-Hub) weg ist. 1–5 s später kommt `X Error … BadRROutput
(RANDR, RRGetOutputInfo)`, und der Prozess endet. Um 12:49 kam der Touch kurz zurück, um 13:59 fehlte der Gerätenode ganz
(`FileNotFoundError /dev/input/event0`), um 16:20 hieß er `event5`, war also schon einmal neu angemeldet worden. Bis
zur letzten Statuszeile vorher läuft das Dash normal (fps ~1500, Snapshot-Alter 0, Backend da).

Ursache ist also das Display, das kurz von Pi oder Strom getrennt wird. Touch (USB) und Bildausgang (HDMI, RANDR-Output
weg) verschwinden zusammen. Kivy/SDL fragt dann einen nicht mehr vorhandenen Output ab, und Xlib beendet den Prozess.
Die Bordspannung bricht dabei nicht ein (CAN, ±90 s um die ersten drei Zeitpunkte: `BCM_SupplyVoltage` 12,5–14,1 V,
`DCDC_Voltage` 13,2–14,8 V, gleiche Spanne wie davor). Am 22.12. 12:27:50 riss nur der Touch ab, ohne Absturz. Damals fehlte
der Bildausgang offenbar nicht.

Offen: Kabel/Stecker (USB und HDMI) und die Stromversorgung des Displays prüfen. Softwareseitig ließe sich der Absturz
abfangen (eigener X-Fehlerhandler, sodass der Output-Wegfall nicht beendet). Der Respawn holt das Dash aber nach ~2 s zurück. Nichts geändert.

### Nachtrag 27.12.: Pi-Temperatur und Drosselung in der Dash-Statuszeile (Nutzerwunsch)

Der Pi sitzt im Displaygehäuse. Die Temperatur wurde bisher nur auf dem Pi-Screen angezeigt, nicht geloggt, und die
`get_throttled`-Flags sind nach jedem Boot gelöscht. Deshalb ließ sich für die Abrisse heute weder Hitze noch Unterspannung
prüfen. Laut Nutzer war der Lüfter vermutlich aus. Außen hatte es 7 °C, ras5 zu Hause im Leerlauf 59–60 °C. Neu: Dash 2 startet
den `pi_info`-Thread gleich beim Start (bisher erst beim ersten Öffnen des Pi-Screens) und hängt an jede 10-s-Statuszeile
`pi_temp=… drossel=[…] drossel_seit_boot=[…]` an (Unterspannung, Takt begrenzt, gedrosselt, Temperaturgrenze).
`test_dash2_gui.py` prüft das Format.

## ras5: Bootzeit Zündung an → Dash, Rolle des WLANs (2026-12-29, Schreibtisch, nur gelesen)

Frage des Nutzers: wie lange von Zündung an bis Dash, gerade weil im Auto kein WLAN da ist? Gemessen am Boot
29.12. 18:03 (Schreibtisch, WLAN da, kein CANable), nichts geändert.

Zeitleiste ab Stromanlegen (Firmware-Log `sudo vclog -m`, dann Monotonuhr + 14,0 s):
- 0–14,0 s **Bootloader/Firmware**, bevor der Kernel läuft (zählt `systemd-analyze` nicht mit): ~3,8 s bis die SD
  geöffnet ist, ~2,5 s `initramfs8` (13,9 MB), ~5,4 s `kernel8.img` (10,1 MB). Die Firmware liest die Karte mit
  ~2,5 MB/s, passt zur langsamen Karte (SK128, ~2 MB/s laut f3probe-Notiz vom 10.12.).
- +2,7 s Kernel, lightdm 21,1 s, labwc 22,8 s, `canlogs-autostart.sh`/`dash2_gui.py` gestartet 25,8 s,
  Kivy-Hauptschleife ~30 s, erste Dash-Statuszeile 37 s (10-s-Takt, also obere Schranke).
- `/home/pi/canlogs` hängt nach 4,3 s fsck bei 24 s, liegt damit knapp nicht auf dem Weg zum Dash.

**WLAN liegt nicht auf dem Weg zum Dash.** `network-online.target` will nur `rpc-statd-notify`; lightdm, labwc,
Autostart, `can-logger` und `gps-logger` hängen weder an `network-online` noch an `time-sync` (RTC statt NTP).
`NetworkManager-wait-online` (Timeout 60 s) blockiert nichts davon. `pi_info.py` ruft `nmcli` nur im Thread mit 3-s-Timeout.
Gegenprobe mit echten Autostarts ohne WLAN: candump-Dateiname → erste Dash-Statuszeile 11–14 s (14.12. 07:39,
21.12. 08:08, 22.12. 07:56 und 12:00), am Schreibtisch mit WLAN Mount → erste Statuszeile 13 s. Kein Nachteil im Auto erkennbar.

Messfalle wie bei car: ohne CANable meldet `systemd-analyze` 1:33 min (can0-Device-Timeout), nicht maßgeblich.
Dash 2 schreibt keine `boot_timing.log` (das tat nur `dash_gui.py`), Bootzeiten echter Fahrten fehlen deshalb.

Hebel, nach Wirkung: (1) schnellere SD-Karte (trifft Firmware-Lesen ~8 s und den I/O-gebundenen Userspace);
(2) `initramfs8` verkleinern (schon `MODULES=dep`, trotzdem 13,9 MB; overlayroot braucht es); (3) Bootloader
`NET_INSTALL_AT_POWER_ON=1` → 0 (Netzwerkinstallation beim Einschalten, Gewinn ungemessen). Offen, Nutzerentscheid.

## ras5: Klon auf schnellere SD-Karte (2026-12-29, abends)

Nutzer steckte eine 64-GB-Karte (~140 MB/s) in den Laptop-Kartenleser. `scripts/pi-config/ras5-clone-sd.sh` legte sie
mit gleicher Disk-ID (`0x14ea3e4a`) und gleichen UUIDs/Labels wie die alte SK128 an: p1 512 MiB vfat, p2 rootfs 16 GiB
(vorher 32 GiB), p3 canlogs 43,1 GiB (`-i 65536`, ohne Lazy-Init). Kopiert per rsync über SSH vom laufenden ras5: Boot
aus `/boot/firmware`, System aus der schreibgeschützten Basis `/media/root-ro` (ohne `home/pi/canlogs-sd`), Daten aus
`/home/pi/canlogs` (2,0 GB, ~14 MB/s, durch die alte Karte begrenzt). Prüflauf (rsync -n) danach: Boot und System leer,
Daten nur `can_backend.log`/`dash2_gui.log` (laufen weiter). Belegung neu: 71 MB / 5,1 GB / 2,0 GB.
Offen: Karte tauschen, erster Boot, Bootzeit neu messen (`vclog -m`, Monotonuhr).

**Nachtrag 29.12. 19:31, erster Boot von der neuen Karte (SK64G):** läuft sauber (keine failed units, `/media/root-ro`
ro, p3 rw, Dash/Backend/GPS-Logger aktiv). Linux liest jetzt 46 MB/s (`dd iflag=direct`, DDR50 50 MHz, Busgrenze des
Pi 4), vorher 5–7 MB/s. Bootzeit (Schreibtisch, mit WLAN, ohne CANable), alt → neu:

| ab Stromanlegen | alte Karte | neue Karte |
|---|---|---|
| Kernel startet (Firmware) | 14,0 s | 13,9 s |
| canlogs gemountet (fsck) | 24,0 s | 19,0 s |
| labwc | 22,8 s | 21,0 s |
| Dash-Prozess | 25,8 s | 24,0 s |
| Kivy-Hauptschleife | ~30 s | ~28 s |

**Korrektur zum Befund oben:** die 14 s Firmware hängen NICHT an der Karte, sie sind mit der schnellen Karte gleich.
Die Firmware lädt mit ~5 MB/s unabhängig von der Karte, und `kernel8.img` ist gzip (27,8 MB entpackt). Das Entpacken
erklärt die 3,4 s zwischen „Loaded kernel8.img“ und „Starting ARM“. Gewinn der Karte also nur ~2 s im Userspace.
Weitere Hebel liegen in der Firmware-Phase (Bootloader 0–3,8 s, `initramfs8` 13,9 MB, Kernel-Entpacken) und sind
ungetestet. Ein Fehlversuch macht den Pi unbootbar, deshalb nur mit der alten Karte als Rückfall probieren.

## ras5: Firmware-Phase verkürzt, initramfs ohne Plymouth (2026-12-29, abends)

Messungen per `sudo vclog -m` (Zeit ab Einschalten bzw. Reset), Schreibtisch, neue SK64G-Karte:
- **Reboot statt Stromanlegen:** SD-Öffnen bei 3,3 s statt 3,8 s. Die Netzwerkinstallation des Bootloaders
  (`NET_INSTALL_AT_POWER_ON=1`) kostet also höchstens ~0,5 s und nur beim Einschalten. Nicht geändert: `--apply`
  würde zugleich den Bootloader von 2026-05-17 auf 2026-09-23 heben.
- **Boot-Partition FAT16 mit 32-KiB-Clustern** (statt FAT32/4 KiB): bootet, aber kein Gewinn. Die Firmware liest
  ~5,7–5,9 MB/s, egal ob Karte oder Clustergröße. Zurück auf FAT32 wie im Image (Inhalt per `diff -r` geprüft).
  Sicherung `canlogs/archiv/bootfs-stand-2026-12-29b/`.
- **Also weniger laden:** Die initramfs (13,9 MB) enthielt die komplette Plymouth-Grafik (X11, Cairo, glib,
  Schriften, DRM/vc4, Sound). Umgesetzt in der Basis per `overlayroot-chroot`:
  - Plymouth-Hook per `dpkg-divert --local --rename` nach `/usr/share/initramfs-tools/plymouth-hook.ras5-disabled`.
    Wichtig: außerhalb von `hooks/`, sonst führt initramfs-tools auch `plymouth.disabled` aus (erster Versuch).
  - `/etc/initramfs-tools/conf.d/90-ras5-modules-list`: `MODULES=list` und `FSTYPE=ext4`. Grund: `MODULES=dep`
    scheitert im overlayroot-chroot („failed to determine device for /“, Root ist das Overlay). Das hätte auch
    jedes künftige Kernel-Update auf ras5 abgebrochen. Ohne `FSTYPE` fehlt der fsck-Wrapper in der initramfs.
  - `/etc/initramfs-tools/modules` + `overlay i2c-bcm2835 rtc-ds1307` (Original `modules.orig-2026-12-29`);
    ext4 und mmc sind fest im Kernel.
  - Ergebnis 7,4 MB. Alte initramfs: `canlogs/archiv/initramfs8.mit-plymouth-2026-12-29`.
- Geprüft nach Neustart: overlayroot aktiv (`/media/root-ro` ro), p3 eingehängt, `overlay`/`rtc_ds1307` geladen,
  Root-fsck in der initramfs gelaufen (`/run/initramfs/fsck.log`), Uhr = RTC, keine failed units. Der Splash startet
  jetzt erst aus dem System.

| Reboot, ab Reset | vorher | nachher |
|---|---|---|
| initramfs gelesen | 6,6 s | 5,4 s |
| Kernel startet | 13,3 s | 12,2 s |
| Kivy-Hauptschleife | ~27 s | ~26 s |

Beim Stromanlegen jeweils ~0,5 s mehr, also Strom → Dash jetzt ~26,5 s (Anfang heute ~30 s).
Rest der Firmware-Phase: Bootloader 3,3 s, Kernel lesen ~2 s + gzip entpacken 3,4 s. Ein unkomprimierter
Kernel (27,8 MB bei ~5,9 MB/s ≈ 4,7 s) spart nur ~0,7 s und bräuchte einen Kernel-Update-Hook. Nicht gemacht.

## ras5: echte Auto-Bootzeiten gefunden + Dash ohne Desktop getestet (2026-12-29, spätabends)

- **Bootzeiten aus dem Auto:** `dash2_gui` schreibt die Erstframe-Zeile über `dash_gui._log_first_frame`. Die Datei
  landet in `canlogs/repo/scripts/boot_timing.log`, weil `__file__` der Repo-Pfad ist, nicht in `canlogs/`. Alle
  Auto-Starts 15.–27.12. (alte Karte): Dash-Prozess 10,3–12,3 s, **erstes Bild 14,0–16,4 s nach Kernelstart**.
  Das ist gleich wie am Schreibtisch, also bestätigt: kein WLAN-Effekt. Ausreißer 19.12. 17:36 mit 18,6 s.
  Neue Karte am Schreibtisch: 14,2–14,4 s. Plus Firmware ~12,7 s (Einschalten) ergibt Strom → Bild ~27 s.
- **Machbarkeitstest Dash per SDL2/KMSDRM** (`canlogs/archiv/kmstest.sh`): lightdm gestoppt, `dash2_gui.py` als pi
  mit `SDL_VIDEODRIVER=kmsdrm KIVY_WINDOW=sdl2` gestartet. Das Kivy-Wheel bringt SDL 2.30.7 mit KMSDRM mit.
  Ergebnis: OpenGL 3.1 V3D, Touch über MTD (`/dev/input/event0`), Hauptschleife läuft, Prozess → erstes Bild
  **2,3 s statt ~4 s** unter Xwayland. Danach lightdm wieder gestartet, Dash/Backend laufen wie vorher.
  Das Bild selbst hat niemand angesehen (Schreibtisch, ohne Nutzer).

## ras5: Dash ohne Desktop umgesetzt (2026-12-29, ~20:00–20:20)

Umsetzung nach Nutzerwahl „Dash ohne Desktop“. Neu `scripts/pi-config/mx5-dash.service`, `canlogs-autostart.sh`
mit `MX5_KMS`-Zweig (Details SETUP.md). In der Basis per `overlayroot-chroot`: Dienst enabled, Standardziel
`multi-user.target`, triggerhappy-udev-Regel nach `/dev/null`. Altes Startskript: `canlogs/archiv/canlogs-autostart.sh.vor-kms-2026-12-29`.

Messreihe (Reboot, Sekunden ab Kernelstart, `canlogs/archiv/bootmeas.sh`):

| Stand | Dash-Dienst/Prozess | erstes Bild |
|---|---|---|
| Desktop (labwc-Autostart), vorher | 10,2 | 14,3 |
| KMS, mit `After=systemd-user-sessions` | 6,4 | 11,4 |
| KMS ohne diese Ordnung, `Nice=-5` (Endstand, 5 Boots) | 5,0 | 10,9–11,0 |

Ausreißer: der erste Boot nach einem chroot-Eingriff hängte das Root-Dateisystem erst bei 4,9 s statt 2,0 s ein,
weil `/media/root-ro` rw geblieben war und die initramfs das Journal nachspielte. Einmalig, kein Befund.

Restzeit Kivy beim Boot 6 s gegen 2,2 s warm und 3,3 s mit kaltem Cache (`drop_caches`). Ursache laut
`PYTHONPROFILEIMPORTTIME` (ein Boot, danach entfernt): alles ~3,5× langsamer (`dash_gui`-Import 4,1 s statt 1,1 s,
`kivy.core.window` 2,5 s statt 0,6 s). Der CPU-Regler ist von Anfang an `ondemand`, vc4 ist bei 4,1 s bereit. Es
ist also Konkurrenz mit den übrigen Boot-Diensten (udevd 4 s CPU, NetworkManager, dbus, ssh …) plus kalter Cache
(gemappt u. a. libLLVM 112 MB, libgallium 32 MB). Nicht weiter verfolgt: geschätzt höchstens 1–2 s, dafür müssten
Dienste umsortiert werden.

Rückfall-Desktop getestet (lightdm starten → Dienst stoppt, labwc-Autostart startet Dash; stoppen → Dienst wieder an).
Gesamtstand Strom → erstes Bild beim Einschalten: ~12,7 s Firmware + ~11 s ≈ **23,5–24 s** (Morgen 29.12.: ~27 s im
Auto, ~30 s am Schreibtisch). **Offen:** Sichtprüfung mit dem Nutzer am Display (Bild, kein Mauszeiger, Touch/Wischen,
Sim) und die erste Fahrt.

**Nachtrag 29.12. (Nutzer am Display):** Sichtprüfung bestanden („Alles in Ordnung“): Bild, Touch, Wischen. Offen
bleibt nur die erste echte Fahrt (Bootzeit aus `boot_timing.log` und Verhalten bei Display-Abriss im KMS-Betrieb).

**Nachtrag 29.12. ~20:25 („not found“ beim Start):** Der Nutzer sah beim Start kurz „not found“-Meldungen auf der
Konsole. Die Ursache war die Plymouth-Entfernung von vorhin: Der Hook war umgeleitet, die initramfs-Skripte
`init-premount/plymouth` und `init-bottom/plymouth` waren aber noch drin und riefen `plymouthd`/`plymouth` auf, die
fehlten. Früher hat der Splash die Konsole verdeckt. Behoben: die Skripte (dazu `panic/plymouth`) ebenfalls per
`dpkg-divert` aus `scripts/` heraus, initramfs neu gebaut (keine Plymouth-Dateien mehr, 7,4 MB), Neustart sauber,
Zeiten unverändert (erstes Bild 11,0 s). Die Kernel-Zeilen „supply … not found, using dummy regulator“ (PCIe,
Bluetooth) sind harmlos und waren immer da. Alte initramfs: `canlogs/archiv/initramfs8.mit-plymouth-skripten-2026-12-29`.

## ras5: Firmware und Systemstart weiter optimiert (2026-12-29, ~20:30–21:16)

Messmethode ohne `vclog` (geht mit der abgespeckten Firmware nicht): Laptop-Zeit des Reboot-Befehls bis Kernelstart
(Laptop-Uhr beim ersten SSH-Kontakt minus `/proc/uptime`). Enthält das Herunterfahren, A/B-Vergleiche je 2–3 Reboots.

**Firmware (`config.txt`, Sicherung `canlogs/archiv/config.txt.vor-runde1-2026-12-29`):**
- `dtparam=audio=off`, `display_auto_detect=0`, `disable_splash=1`, **`start_file=start4cd.elf`,
  `fixup_file=fixup4cd.dat`, `gpu_mem=16`** (abgespeckte GPU-Firmware; das Bild macht vc4-kms im Kernel, keine
  Video-/Kamerafunktionen nötig). Reboot→Kernel 13,99 s gegen 14,25 s mit Standard-Firmware, also −0,26 s. Nachteil:
  `vclog` liefert nichts mehr; für Firmware-Diagnose die drei Zeilen auskommentieren.
- **Ungepackter Kernel** getestet: 14,17 s, also schlechter (28 MB lesen > 10 MB lesen + entpacken). Zurück auf gzip.
- `boot_delay` war schon 0.
- **Bootloader** 2026-05-17 → 2026-09-23, `NET_INSTALL_AT_POWER_ON=0` (Sicherung der alten Einstellungen
  `canlogs/archiv/eeprom-config-vor-2026-12-29.txt`). Beim Reboot kein messbarer Unterschied, wirkt nur beim
  Einschalten (bis ~0,5 s, dort nicht gemessen). Update-Reste (`pieeprom.upd/.sig`, `RECOVERY.000`) von Hand
  gelöscht, weil `rpi-eeprom-update.service` abgeschaltet ist.

**Was beim Boot wirklich bremst (Page-Cache-Trace, `trace_event=filemap:mm_filemap_add_to_page_cache`, ein Boot):**
2,5–11,5 s werden 212 MB gelesen, die Karte läuft dabei mit ~40 MB/s am Anschlag (Boot-Sonde: iowait hoch, CPU 1–5 %).
Python (Dash/Backend/GPS) liest 112 MB, davon **libLLVM 52,6 MB** und libgallium 12,1 MB. Mesa lädt LLVM immer mit,
obwohl V3D es nicht braucht. Dazu WLAN-Kette ~25 MB, udev ~12 MB, alsactl 5,9 MB, sshd 4,2 MB. Ein kalter
Dash-Neustart im Leerlauf liest nur ~40 MB (3,3 s), `read_ahead_kb` ändert daran nichts.
Nebenbei: `fincore` ist auf overlayfs unbrauchbar (meldete Chromium/Firefox als „im Cache“).

**Systemstart:**
- `mx5-dash.service` jetzt `Type=notify` (`NotifyAccess=all`, `TimeoutStartSec=30`), `dash_gui._sd_notify_ready()`
  meldet READY=1 beim ersten Bild. NetworkManager, wpa_supplicant, ssh, avahi-daemon haben das Drop-in
  `after-mx5-dash.conf` (`After=mx5-dash.service`). `alsa-restore`/`alsa-state` maskiert (Audio aus).
  Ergebnis: erstes Bild **10,4–10,8 s** statt 11,0 s.
- **Fehler unterwegs:** `bluetoothctl` (vom Pi-Status-Thread aufgerufen) erbte `NOTIFY_SOCKET` und meldete beim Beenden
  STOPPING=1. systemd hielt den Dienst darauf für „stoppt“ (stop-sigterm ohne Job), das Herunterfahren hing ~70 s.
  Behoben: dash_gui nimmt `NOTIFY_SOCKET` beim Import aus der Umgebung, das Backend startet mit `env -u NOTIFY_SOCKET`.
  Commits `d391b4c`, `4976e71`, deployt.
- Nebenwirkung: Herunterfahren ~0,7 s länger (systemd stoppt jetzt erst WLAN/SSH, dann das Dash), gesamt ~2,7 s,
  weit unter den ~10 s der Kondensator-USV.
- **Vorladen verworfen:** genau die vom Trace gelesenen Bereiche (87 MB, 209 Dateien) per `posix_fadvise(WILLNEED)` ab
  3,1 s. Kivy wurde schneller (3,6 statt 5,6 s), aber das Einhängen von p3 rutschte von 4,6 auf 6,1 s, erstes Bild
  netto 10,2–10,7 s. Mit BFQ und Idle-Klasse schlechter (11,0–11,4 s). Die Karte ist der Engpass, Vorladen ändert nur
  die Reihenfolge. Wieder ausgebaut, Boot-Sonde ebenfalls.
- `test_dash2_gui.py` schlug einmal mit `test_sim_loop_replays_whole_log_until_stopped` fehl („Prozessgruppe lebt nach
  stop() noch“), danach 3/3 grün mit altem und neuem Stand. Zeitabhängiger Test, nicht durch die Änderung.

**Stand:** Reboot: Kernel bei ~12 s, erstes Bild 10,4–10,8 s danach. Einschalten → erstes Bild ≈ **22,5–23 s**
(Morgen: ~27 s im Auto). Was jetzt noch viel bringen würde, braucht Hardware oder Eigenbau: Mesa ohne LLVM
(~65 MB weniger lesen, eigener Paketbau bei jedem Update), Pi 5 (Firmware 2–3 s statt ~12 s), Pi nach Zündung aus
weiterlaufen lassen (Dauerplus).

## ras5: Mesa ohne LLVM nur fürs Dash (2026-12-29, ~21:20–21:50)

Anlass: der Page-Cache-Trace (oben) zeigte libLLVM 52,6 MB + libgallium 12,1 MB, die das Dash beim Boot von der
Karte liest. Mesa lädt LLVM nur für llvmpipe/radeonsi, der V3D-Treiber braucht es nicht.

- **Bau** auf ras5 (`scripts/pi-config/mesa-nollvm-build.sh`): Quellpaket `mesa_24.2.8-1~bpo12+rpt5` aus
  archive.raspberrypi.com (md5 geprüft, RPi-Patches angewendet), meson `-Dllvm=disabled -Dgallium-drivers=v3d,vc4`
  (kmsro automatisch), `-Dplatforms=` (nur surfaceless/drm), glvnd, GBM, EGL, GLES2, ohne GLX/Vulkan/Video.
  Build-Pakete ins RAM-Overlay, -dev auf die installierten Laufzeitversionen gepinnt (libdrm 2.4.123-1~bpo12+1+rpt1 …),
  Paketlisten/Downloads auf p3. Der erste Lauf mit `MemoryMax=450M` wurde bei Schritt 144 gekillt
  (`nir_opt_algebraic.py` > 450 MB). Zweiter Lauf mit angehaltenem Dash, 700M, `-j2`, ~20 min, fehlerfrei.
- **Ergebnis** `/home/pi/canlogs/mesa-nollvm` (18 MB): libEGL_mesa, libgbm, libglapi, `libgallium-24.2.8.so`.
  Der Dateiname unterscheidet sich von dem des Systems (`…-1~bpo12+rpt5.so`), eine Verwechslung ist also
  ausgeschlossen. Ohne dri-Ordner: in 24.2 linken EGL/GBM libgallium direkt. NEEDED ohne LLVM/z3/ICU/libxml2.
- **Einbindung nur fürs Dash** (`canlogs-autostart.sh`, KMS-Zweig): `LD_LIBRARY_PATH`, `LIBGL_DRIVERS_PATH`,
  `__EGL_VENDOR_LIBRARY_FILENAMES` auf den Ordner, nur wenn `50_mesa.json` dort liegt, sonst System-Mesa. Das
  System-Mesa, der Desktop-Rückfall und apt-Updates sind unberührt. Geprüft: `/proc/<dash>/maps` enthält nur noch
  die eigenen Mesa-Libs, kein libLLVM. Kivy meldet V3D 4.2.14.0, OpenGL 3.1 wie vorher.
- **Messung** (4 Reboots): erstes Bild **9,3–9,4 s** nach Kernelstart (vorher 10,4–10,8), Dash-Prozess bei 5,7 s.
  `plymouth quit` braucht jetzt meist 0,3–0,9 s vor dem Start. Einschalten → erstes Bild ≈ **21,5 s**.
- **Pflege:** Nach einem Update des System-Mesa auf eine andere Version passen die eigenen Libs nicht mehr zur
  System-libdrm/-glvnd. Dann `VER/DEB` in `mesa-nollvm-build.sh` anpassen und neu bauen, oder vorübergehend
  `mesa-nollvm` umbenennen (das Dash nimmt dann das System-Mesa).
- **Offen:** Sichtprüfung des Bildes durch den Nutzer (Schriften, Farben, Grafiken) und die erste Fahrt.

## ras5: Dash verschwand nach wenigen Sekunden, Konsolentext sichtbar (2026-12-29, ~21:50–22:02)

Der Nutzer sah nach dem Start kurz das Dash, dann Terminaltext. Das Dash lief weiter (`running`), SDL meldete aber
dauerhaft `ERROR: Could not queue pageflip: -22`.

**Ursache (nachgestellt):** Seit WLAN/SSH auf das READY des Dashs warten, startet `systemd-user-sessions` (wartet auf
`network.target`) und damit `getty@tty1` erst bei ~10,4 s, also *nach* dem ersten Dash-Bild. Plymouth hinterlässt tty1
im Grafikmodus (`--retain-splash`). systemd setzt beim getty-Start tty1 zurück (`TTYReset=yes`,
`TTYVTDisallocate=yes`), dadurch kommt fbcon zurück aufs Display und die Pageflips des Dashs scheitern. Nachgestellt im
laufenden Betrieb: `KDSETMODE KD_GRAPHICS` auf tty1, dann `systemctl restart getty@tty1` → sofort neue pageflip-Fehler.
Vorher lief getty vor dem Dash, deshalb fiel es bei der Sichtprüfung am Abend nicht auf. **Das LLVM-freie Mesa ist
nicht beteiligt.** Meine Boot-Messungen danach prüften nur „erstes Bild + Dienst läuft“, nicht ob das Bild stehen
bleibt. Das war die Lücke.

**Lösung:** Drop-in `getty-tty1-no-reset.conf` (`TTYReset=no`, `TTYVTDisallocate=no`) als
`/etc/systemd/system/getty@tty1.service.d/no-reset.conf` in der Basis. Die Konsolen-Anmeldung auf tty1 bleibt erhalten.
Verworfen: das Dash auf VT 8 (`chvt 8` im ExecStartPre) hilft auch, kostet aber ~1 s (erstes Bild 10,4 statt 9,3 s).
Geprüft: Nachstellung 2× ohne neue Fehler; 3 Reboots, 30 s danach 0 neue pageflip-Fehler, erstes Bild 9,3 s,
keine failed units.

**Merkregel:** Nach Änderungen am Bild-/Startpfad nicht nur das erste Bild messen, sondern ≥30 s danach
`grep -c pageflip applogs/dash2_gui.log` gegen den Stand vor dem Boot prüfen.

**Nachtrag 29.12. (Nutzer am Display):** Dash bleibt nach dem Start sichtbar, auch mit dem LLVM-freien Mesa.
Offen bleibt die erste Fahrt (Bootzeit aus `boot_timing.log`, Display-Abriss im KMS-Betrieb).

**Nachtrag 29.12. (Nutzerentscheid):** Den Pi nach Zündung aus weiterlaufen zu lassen ist **keine Option**. Der
Vorschlag „Pi nach Zündung aus weiterlaufen lassen (Dauerplus)“ weiter oben ist damit gestrichen. Es bleibt beim
Abschalten 0,5 s nach Zündung aus. Startzeit wird nur über den Kaltstart verbessert.

## ras5: eigener schlanker Kernel ohne initramfs, Test per tryboot (2026-12-29/30, ~23:15–00:25)

**Bau (Notebook):** Quelle = exakt der laufende Kernel (raspberrypi/linux Commit `8f5f2e15`, 6.12.119), Konfiguration
von ras5 (`/boot/config-6.12.119+rpt-rpi-v8`) als Basis, Cross-Compiler gcc 15 (Ubuntu-Paket). Kernelname
`6.12.119-ras5`. `localmodconfig` mit der Modulliste vom Schreibtisch plus Fahrt-Hardware (gs_usb, slcan, cdc-acm,
can-bcm/gw/isotp, rfcomm, hidp, uinput, btusb, exFAT, nls …). Ausgebaut: NFS/SUNRPC, NVMe, KVM, MPTCP, Binder,
AppArmor (auf ras5 ohnehin aus), RAID/DM, EFI, NUMA, Funktions-Tracing (Trace-Events bleiben), KALLSYMS_ALL,
SLUB_DEBUG, Bootlogo; Module ungepackt. Fest eingebaut: overlay, i2c-bcm2835, rtc-ds1307.
Ergebnis: Image **17,9 MB ungepackt** (Standard 24,5 MB, auf der Karte gzip), 109 Module (13 MB).
Konfiguration: `scripts/pi-config/ras5-kernel.config`.

**Ohne initramfs:** `scripts/pi-config/ras5-overlay-init` (in der Basis `/usr/sbin/`) läuft als PID 1
(`ro init=/sbin/ras5-overlay-init`): proc/sys einhängen, `e2fsck -p` der Systempartition, tmpfs auf
`/media/root-rw`, Overlay mit Quelle `overlayroot` und `lowerdir=/media/root-ro`, `pivot_root`, dann systemd.
Die fstab fürs Overlay (`fstab.ras5-overlay`) ist die von overlayroot erzeugte. Ergebnis wie mit overlayroot
(gleiche Mounts, `overlayroot-chroot` geht). `run-rpc_pipefs.mount` in der Basis maskiert (kein NFS mehr).
Boot-Partition: `kernel8-ras5.img`, `cmdline-ras5.txt`, `tryboot.txt` (= config.txt + `kernel=`, `cmdline=`,
`auto_initramfs=0`). Der Normalstart ist **unverändert**; Test nur per `sudo reboot "0 tryboot"` (einmalig).

**Zwischenfall (mein Fehler):** Das Einspielen per `tar -C / -xf` hat die usrmerge-Symlinks `/lib` und `/sbin` der
Basis durch echte Ordner ersetzt (GNU tar ersetzt Symlinks auf Ordner ohne `--keep-directory-symlink`). Danach
fehlten `/sbin/init` und der Lader `/lib/ld-linux-aarch64.so.1`: Panic „Requested init … failed (error -2)“ beim
tryboot, und auch der alte Kernel bootete nicht mehr. Reparatur an der Karte im Notebook mit
`scripts/pi-config/ras5-repair-usrmerge.sh` (prüft genau den Fehlerzustand, verschiebt nach `usr/`, setzt die
Symlinks). Keine Daten verloren. **Regel: nie ins Wurzelverzeichnis der Basis entpacken, Dateien unter `usr/…`
ablegen und `--keep-directory-symlink` setzen.** Zweiter Fehler beim Prüfen gefunden: `/media/root-ro` und
`/media/root-rw` fehlten in der Basis (overlayroot legt sie nur im Overlay an), angelegt. Erster Testboot meldete
`e2fsck rc=8` (sysfs fehlte), behoben.

**Messung (3 tryboots):** Reboot → Kernelstart **11,46–11,60 s** (Standard 14,64–14,72), erstes Bild **8,1–8,2 s**
nach Kernelstart (9,3), Systempartition bei 0,90 s statt 2,0 s. 30 s nach dem Boot 0 neue pageflip-Fehler, keine
failed units, WLAN da, fsck sauber (rc=0). **Zusammen −4,3 s: Strom → Dash geschätzt ~17 s** (vorher ~21,5).

**Offen:** CANable (gs_usb) und Handy-GPS (rfcomm) nur im Auto prüfbar; VCHI-Meldungen (`vc_sm_cma`, `mmal`) mit dem
Standardkernel gegenprüfen (vermutlich Folge der cd-Firmware); Entscheidung, ob der eigene Kernel Standard wird
(dann `config.txt` wie `tryboot.txt`, Rückweg = drei Zeilen löschen). Kernel-Updates per apt wirken dann nicht mehr.

**Nachtrag 30.12. ~00:30 (Nutzerentscheid): eigener Kernel ist Standard.** `config.txt` hat am Ende
`kernel=kernel8-ras5.img`, `cmdline=cmdline-ras5.txt`, `auto_initramfs=0` (Sicherung
`canlogs/archiv/config.txt.vor-eigenkernel-2026-12-30`, Repo: `scripts/pi-config/config-ras5.txt`). `tryboot.txt` ist
jetzt umgekehrt der **Standardkernel** (`sudo reboot "0 tryboot"` startet einmalig den alten Kernel zum Vergleich).
4 normale Reboots: Reboot→Kernel 11,31–11,50 s, erstes Bild 8,1–8,2 s, 0 pageflip-Fehler nach 30 s, WLAN verbunden,
keine failed units. Gegenprobe Standardkernel per tryboot: 14,62 s / 9,3 s, dieselben 6 VCHI-Meldungen
(`vc_sm_cma`/`mmal`) → kommen von der cd-Firmware, nicht vom eigenen Kernel. Offen: CANable und Handy-GPS im Auto.

**Nachtrag 30.12. (Nutzer):** Handy-GPS per Bluetooth läuft mit dem eigenen Kernel: Das Dash (Simulation) zeigt nach
dem Koppeln Position und Satellitenzahl. Offen bleibt nur der CANable im Auto (Nutzer testet am 30.12.).

## ras5: Kernel-Updates in der täglichen Aufgabe (2026-12-30, ~17:00)

**Nutzerwunsch:** täglich prüfen, ob es ein Kernel-Update für ras5 gibt; wenn ja neu bauen, einspielen, testen.
Neu: `scripts/ras5_kernel_update.py` (Ablauf in `scripts/pi-config/SETUP.md`), Schritt 6 der täglichen Aufgabe
`process-new-mx5-logs`, läuft auch ohne neue Logs. Vergleichsquelle ist `linux-image-rpi-v8` in bookworm, nicht die
apt-Listen auf dem Pi (dort Stand 10.12.).

**Geprüft:** Kein Update vorhanden (Archiv 6.12.119-1+rpt1 = eingespielt). Probebau desselben Commits `8f5f2e15`:
12,5 min, Image gleich groß wie das laufende (17 891 336 Byte), dieselben 109 Module, Konfiguration bis auf den Namen
gleich. Vorprüfung und Boot-Prüfungen laufen gegen den aktuellen Boot von ras5 fehlerfrei.

**Probelauf mit Neustarts (17:07, vom Nutzer freigegeben, `--force`):** Einspielen, tryboot und Umstellung bestanden.
ras5 läuft jetzt mit `6.12.119-ras5-8f5f2e15` (gleicher Quellstand, neuer Name), erstes Bild 8,2 s bei beiden Starts
(vorher 8,1). Der vorige Kernel liegt als `kernel8-ras5-old.img` daneben.
**Nicht geprüft:** der Rückfall auf den alten Kernel (Panic, gescheiterte Prüfung) und der CANable im Auto.

## PCM-Bits Tageslauf 30.12.2026 (Stufe 3, 0378 bei 12 Hz)

Ein Log, `candump-2026-12-30_113419` (ras5, 23 min Motor). Gesundheit sauber: Poller 99,99 %, Lambda/Klopfen 41,8/s, 16 813
Kampagnen-Anfragen, alle positiv, 0 NRC, keine `pcm_campaign_*`-Warnung, kein Hypothesenverstoß (34 geprüft).
Kandidatenliste unverändert gegenüber 27.12. (56).

**H-B-13 (0x42B Bit7 gegen 0x0378 B0)** (Scratch `hb1314.py`, `hb13thr.py`, `hb13lag.py`): (a) 34/34 abgetastete Pulse mit
B0max ≥ 62 (38 Pulse, 4 ohne Abtastung im Fenster), (b) P(Puls | B0 ≥ 60) 350/424 = 0,825, beide erfüllt. Damit 9
Hotlist-Logs in Folge ohne Verstoß. Pulsbeginn und Übertritt auf ≥ 60 wieder praktisch gleichzeitig (Median −0,02 s, n 30).

| B0 | P(an \| vorher aus) (n) | P(an \| vorher an) (n) |
|---|---|---|
| 44–55 | 0,00 (831) | 0,00 (3) |
| 60–63 | 0,18 (88) | 0,25 (12) |
| 64–67 | 0,23 (30) | 0,61 (28) |
| 68–71 | 0,24 (17) | 0,91 (33) |
| 72–91 | 2/20 | 0,89–1,00 (196) |

**Neu im Register:** H-B-15 (Hysterese: an beim Anstieg über ~60, gehalten ab ~72, aus beim Abfall unter ~60–64) mit
prüfbarer Vorhersage. Alle Logs bis heute sind Herleitung, Holdout ab der nächsten Fahrt. H-B-13 bleibt Kandidat.
**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` unverändert.

**Datalake heute unvollständig:** `build_datalake.py` lief in das 30-min-Limit der Pipeline. Schema 14 (Kraftstoffskala
4710, 27.12.) macht alle CAN-Logs neu, eingelesen sind sie bis einschließlich `2026-11-24_163639`; die 106 späteren (25.11.
bis 30.12.) fehlen. Keine halben Logs, der nächste Bau setzt dort fort. Auswertungen über alle Logs vom 30.12. (Teillast,
Lenkmodell, Schaltbestzeiten, Kraftkreis, Antrieb) beruhen auf diesem Teilstand. Die PCM-Auswertung nicht, sie liest die candumps.

**Nachtrag 30.12., ~20 Uhr (Nutzer-Ja): Datalake vollständig.** Rest außerhalb der Pipeline gebaut (`run_capped.sh`, 107 Logs in
19 min): 367 Logs, 1,04 Mrd. Messwerte, Zeilenzahlen je Log stimmen. Kurven/Bremsen/Vibration für 113419 nachgeholt und alle
Auswertungen über alle Logs neu gerechnet, die Werte aus dem Teilstand sind damit überschrieben. Bestzeit 2→3 wieder 0,82 s
(27.12.). `data/runs/2026-12-30/report.md` zeigt weiter den Teilstand.

## 10-Zoll-Display (`dash.local`) gehört nicht mehr zum Projekt (2026-12-31)

**Nutzer:** Der Pi mit 10"-Display (`ras8` → `car`, seit heute `dash`) gehört nicht mehr zum Projekt. Seine Aufgaben hat
`ras5` mit 7"-Display übernommen. Status-Dokumente, SETUP.md und Plugin-Anleitung sind darauf umgestellt. Reine
Doku-Änderung, ras5 war dabei nicht erreichbar, die Angaben zu ras5 stammen aus diesem Logbuch und SETUP.md.
Noch auf `dash.local` steht der Standard von `MX5_DASH_HOST` in `spreewaldring_racing_line_editor.py`.

Die Stände des alten Pi standen bis heute in `status/pi-runtime-state.md`:

> **Stand 2026-10-10, ~23:50** (per SSH geprüft, Pi zu Hause ohne CAN-Adapter, nach dem Stick-Tausch):
> - Deploy: `deployed` = Kopf von Branch `gzip-hintergrund-2026-10-10` (PR #45, noch nicht in `main`), zuletzt `487d19c` (Dash: Sim-Logliste wird laufend nachgelesen). PR #46 offen.
> - `throttled=0x0`, keine failed units, `/media/root-ro` ro, Stick 2,7 GB belegt, 106 GB frei.
> - Alle Fahrt-Logs gepackt. Repo-Kopien der Overlay-Dateien sind identisch mit dem Unterbau.
>
> **Nachtrag 2026-11-30 (abends):** `deployed` = `71afe44` (Branch `dash2-2026-11-30`, Fast-Forward von `8ccaf4f`, noch
> nicht in `main`). Neu: **Dash 2** (`dash2_gui.py`, skaliert mit der Fenstergröße, ohne Testmodus) startet per
> `canlogs-autostart.sh` (SD-Basis aktualisiert, danach Neustart 20:42, `/media/root-ro` wieder ro). Neue Symlinks
> `canlogs/dash2_gui.py`, `canlogs/test_dash2_gui.py`. Log: `applogs/dash2_gui.log`. Zurück auf Dash 1:
> `echo 1 > canlogs/dash_version` + Neustart. Tests auf dem Pi grün (Dash 1 47/47, Dash 2 inkl. Dash-1-Tests).
> Dash-Plugins: zusätzlich eines ohne Knopf, das sich selbst zeigt (eigenes Repo, nicht hier dokumentiert).
>
> **Nachtrag 2026-12-07:** `deployed` = `c7f4ab1` (Branch `pcm-stufe3-2026-12-07`, PR #74, noch nicht in `main`), Fast-Forward von `a5f7789`. PCM-Kampagne **Stufe 3** (Hotlist F443/F465/1985/F462/F4A6/F4A4) nach Freigabe des Nutzers; Rotation pausiert (Stand Gruppe 2 bleibt in `state.json`). Sonst nur DBC-Kommentar und Doku. Kein Neustart nötig: Auto stand (kein `can0`, kein Poller), der `tpms_poller` liest die Konfiguration beim nächsten Start.
>
> **Nachtrag 2026-11-22 (spät):** `deployed` = `a58710b`, PCM-Kampagne **Stufe 1** (voller Mode-22-DID-Sweep) nach
> Freigabe des Nutzers; setzt am Pilotstand an (erste Anfrage DID 0x0300, Block 0x13 erledigt). Erwartet ~80 min
> Motorlauf über die nächsten Fahrten. Sonst unverändert gegenüber `0cce4fe`.
>
> **Nachtrag 2026-11-28 (spät):** `deployed` = `8ccaf4f` (Branch `tankskala-4913-2026-11-28`, PR #68, noch nicht in `main`). Einzige Laufzeitänderung gegenüber `bb39441`: `can_backend.FUEL_STEPS_PER_L` 4985 → 4913 (Tankzähler/Momentanverbrauch). Nur `can_backend.py` neu gestartet (23:50, PID-Kill, respawn), Dash und Poller unverändert; eine laufende Dash-Simulation lief weiter. Tankbuch: die 230 nachberechneten Zeilen mit 4913/l ersetzt (aus `fuel_ledger_backfill.py`), die 132 Live-Zeilen unverändert; Sicherung `canlogs/fuel_ledger.jsonl.bak-4985`. PCM-Kampagne weiter Stufe 2.
>
> **Nachtrag 2026-11-22 (abends):** `deployed` = `0cce4fe` (Branch `pcm-bits-2026-11-22`, noch nicht in `main`; enthält
> den vorher deployten Stand `17fa36b` ECU-Discovery per Merge). Neu: PCM-Kampagne im `tpms_poller.py`, **Stufe 0 (Pilot)**
> aktiv laut `repo/scripts/pcm_campaign_config.json`: Mode-01-Inventar + DID-Block 0x13xx, höchstens 10 % Zeitanteil,
> 15 Anfragen/s, Pause bei Handy-Anfragen. Zustand/Ereignisse auf dem Stick unter `canlogs/pcm_campaign/`
> (`state.json`, `events.log`). Notaus: `touch canlogs/pcm_campaign/STOP` (wirkt binnen 10 s) oder Konfiguration auf
> `stage: -1` deployen. Vorher auf dem Pi geprüft: Integrationstest auf `vcan9` (SocketCAN), `test_tpms_poller` grün.
> Dash/Backend nicht neu gestartet (unverändert bis auf die DBC, die erst beim nächsten Start gelesen wird).
>
> **Nachtrag 2026-11-18:** Log-Stick-Prüfung beim Boot in der SD-Basis (`canlogs-bootcheck.service`,
> `/usr/local/bin/canlogs-{bootcheck,autostart}.sh`, Autostart ruft nur noch `canlogs-autostart.sh`, `can-logger` mit
> `RequiresMountsFor`). Fehlt der Stick, gibt es eine Meldung auf dem Display und Diagnose unter
> `/var/log/canlogs-bootcheck/`. Nach dem Neustart: keine failed units, `/media/root-ro` ro, Dash-Erstframe 40,1 s. Repo-Kopien
> in `scripts/pi-config/` identisch mit der Basis. Details SETUP.md, Logbuch 18.11.
>
> **Nachtrag 2026-11-06:** `deployed` = Kopf von Branch `gps-bluetooth-2026-11-06` (`16e8cf4`, noch nicht in `main`). Handy per
> Bluetooth gekoppelt, Schlüssel in der Basisschicht. Nach dem Neustart: keine failed units, `/media/root-ro` ro.
>
> **Nachtrag 2026-11-08:** `deployed` = `3eff2b3` (Branch `spreewaldring-streckenmodell-2026-11-07`, noch nicht in `main`):
> Editor-Simulation aufs Dash, `can_backend.py` lauscht zusätzlich auf UDP 51235. Kivy- und Backend-Tests auf dem Pi grün,
> Wiedergabe am Display geprüft.
> **Nachtrag 2026-11-08 (2):** `deployed` = `731d0e8`, nur `can_backend.py` neu gestartet: Motorlast und Drosselklappe aus
> der Editor-Simulation, am Display geprüft (Teilgas 21 %/Last 28 %, VMAX = Maximum der gesendeten Werte).
> **Nachtrag 2026-11-08 (3):** `deployed` = `ddb4398`, nur `can_backend.py` neu gestartet: Kupplung aus der Editor-Simulation,
> am Display geprüft (Ganganzeige navy bei getretener Kupplung).
>
> **Hardware**
>
> Nachfolger `ras5` (Pi 4B, 0,9 GB) seit 10.12. eingerichtet, noch nicht im Auto, siehe SETUP.md. Pi 4B Rev 1.5 (1,8 GB RAM), Hostname `dash` (bis 31.12.2026 `car`), `pi@dash.local`, Kernel 6.12.115 (seit 06.11.). DS3231-RTC seit 28.09.
> CANable 2.0 an `can0`, steckt nur im Auto. SD-Karte 64 GB mit overlayroot, also ro und mit RAM-Overlay.
> `/home/pi/canlogs` liegt seit 10.10. auf einem SanDisk Ultra Flair 128 GB (ext4, Label `canlogs`) im blauen
> USB-3-Port, `write()` max. 0,02 s. Der alte USB-2.0-Werbestick hing beim Schreiben bis 3 s, er ist als Backup
> aufbewahrt. candump behält den 16-MiB-Empfangspuffer (~13 s) als Reserve, siehe Logbuch 10.10.
> Der Pi sitzt auf der Rückseite des 10,1"-Displays („10.1inch LCD Display-H“), Strom kommt im Auto noch von
> einer Powerbank. Eine USV ist geplant, siehe Logbuch 10.10. „USV-Recherche“.

## PCM-Bits Tageslauf 01.01.2027 (Stufe 3, 0378 bei 12 Hz)

Fünf Logs (ras5): 30.12. `191237`, `192056`, `200141` (5/8/6 min Motor) und 01.01. `161659`, `163934` (13/11 min). Gesundheit
sauber: Poller 99,92–100,00 %, Lambda/Klopfen 42,1–43,4/s, 29 493 Kampagnen-Anfragen, alle positiv, 0 NRC, keine
`pcm_campaign_*`-Warnung, kein Verstoß bei den 34 automatisch geprüften Hypothesen. Kandidatenliste unverändert (56).

**H-B-15 (0x42B Bit7, Hysterese auf 0x0378 B0), erster Holdout-Tag** (Scratch `hb15.py`):

| Log | Halten, B0 ≥ 72 (≥ 0,90) | Halten, B0 < 56 (≤ 0,20, gepoolt n ≥ 20) | Einschalten, B0 < 56 (≤ 0,02) |
|---|---|---|---|
| 01.01. 161659 (Kaltstart, Kühlmittel 4 °C) | 111/112 | 0/2 | 0/9067 |
| 01.01. 163934 | 95/95 | 0/2 | 1/7368 |
| 30.12. abends, 3 Logs (nicht als Holdout gezählt) | 181/182 | 0/3 | 0/11934 |

Teil 1 und 3 sind erfüllt, Teil 2 ist mit n = 4 noch nicht auswertbar. Das eine Einschalten unter 56 (163934, t 506,16 s) liegt
mitten in einem steilen Anstieg (42 → 55 → 64 → 83), also Abtastversatz. Die Logs vom 30.12. abends liegen nach dem Eintrag,
aber am Eintragstag; das Register verlangt Logs nach dem 30.12. Stand: Tag 1/3, Kaltstart erledigt, bleibt Hypothese.

**H-B-13** (Scratch `hb1314.py`): (a) überall erfüllt (79/80; der Fehltreffer 163934 t 305,3 s liegt in einer Abtastlücke von
0x0378). (b) an vier Logs erfüllt (0,747–0,897), an 30.12. `191237` mit 54/78 = 0,692 knapp **verletzt** (Grenze 0,7), kein
Logfehler erkennbar. Vorhersage nicht gelockert, bleibt Kandidat.

**Belegt/verworfen:** nichts. DBC und `status/can-open-fields.md` unverändert. Kernel ras5: kein Update (6.12.119). Nicht committet.

## Tankstopp 30.12., Intervall N: erste Prüfung der Skala 4710/l (2027-01-01, Angabe des Nutzers)

Nutzerangabe: 30.12. (Tankbuch `refuel` 19:21, 192056) **32,98 l**, als voll gewertet (Tankbuch meldet Sättigung). Dazu im Intervall
die Teilbetankung vom 27.12. 16:21 mit 10,47 l, zusammen **43,45 l** seit dem Vollstopp 27.12. 11:35.

Zähler 0x420 Byte2 direkt aus den Parquets der sechs Logs 27.12. 113553 bis 30.12. 191237 summiert (Umlauf mod 256): 206 957
Schritte. Der Kilometerstand ist von Log zu Log lückenlos (175399 → 175879, 480 km), also keine Schätzung nötig. Verbrauch
9,05 l/100 km.

| Skala | Zähler | Rest gegen getankt |
|---|---|---|
| **4710/l** | 43,94 l | **+0,5 l (+1,1 %)** |
| 4913/l (alt) | 42,12 l | −1,3 l |

Rechnerisch 4763/l. Kette K+L+M+N (28.11. → 30.12., 148,75 l, K–M mit Schätzung): ≈ 4726/l. Nach sechs Intervallen im Minus liegt
das erste mit 4710 leicht im Plus und innerhalb der Anker-Streuung (±0,8 l). **Skala 4710 bleibt.** N ist von der Herleitung
(K+L+M) unabhängig, aber ein einzelnes Intervall.

Das Live-Tankbuch hätte 31,81 l erwartet (45,0 − 13,19), 1,2 l zu wenig. Das prüft die Skala nicht: Am 27.12. zählte es noch mit
4913/l, und der Anker (+0,84 l) sowie der resync auf den Geber (+9,50 statt 10,47 l) haben den Stand verschoben.
