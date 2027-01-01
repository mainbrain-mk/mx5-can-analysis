# Pi-Laufzeitstatus: was läuft gerade auf dem Auto-Pi

Momentaufnahme des tatsächlichen Zustands auf dem Raspberry Pi im Auto. Die Ersteinrichtung und
Reproduzierbarkeit beschreibt [`../../scripts/pi-config/SETUP.md`](../../scripts/pi-config/SETUP.md).
**Bei jedem Umbau auf dem Pi in-place aktualisieren.** Den laufenden Code-Stand zeigt das Git auf dem Pi
(siehe unten). Ältere Stände bis 28.09. sind ins Logbuch ausgelagert, siehe `logs/can-bus-status.md`,
„Pi-Infrastruktur: Lücken zu Hause reproduziert…“ (10.10.2026).

**Stand 2026-12-31:** Der Auto-Pi ist **`ras5`** mit 7"-Display. Der frühere Pi mit 10"-Display (`ras8` → `car` → `dash`,
`dash.local`) gehört nicht mehr zum Projekt. Seine letzten Stände stehen im Logbuch, 31.12. „10-Zoll-Display…“.

**Nachtrag 2026-12-29 (ras5, Bootzeit):** ras5 läuft von einer neuen 64-GB-Karte (SK64G, Klon der SK128 mit
gleichen IDs, p2 16 GiB, p3 43,1 GiB; alte Karte = Rückfall). initramfs ohne Plymouth (`MODULES=list`, 7,4 MB).
**Dash ohne Desktop:** Standardziel `multi-user.target`, Backend+Dash über `mx5-dash.service` per KMSDRM, lightdm
nur noch als Rückfall (`sudo systemctl start lightdm`). Strom → erstes Dash-Bild ~17 s (früher ~27 s im Auto; seit 30.12. eigener Kernel ohne initramfs, aktuell 6.12.119-ras5-8f5f2e15, Updates macht die tägliche Aufgabe per `ras5_kernel_update.py`, SETUP.md); seit 21:45 nutzt das Dash ein eigenes Mesa ohne LLVM (`canlogs/mesa-nollvm`, nach Mesa-Updates neu bauen, SETUP.md). Abends dazu: abgespeckte GPU-Firmware, Bootloader 2026-09-23 ohne Netzwerkinstallation, Dash meldet READY (WLAN/SSH/Avahi starten danach), `deployed` = `4976e71`.
Bootzeiten je Start: `canlogs/repo/scripts/boot_timing.log`. Vom Nutzer am Display bestätigt (29.12.), erste Fahrt offen. Details: SETUP.md „Dash ohne Desktop“, Logbuch 29.12.

**Nachtrag 2026-12-27 (abends):** `deployed` auf ras5 = `ba4a984` (Branch `pcm-stufe3-2026-12-07`). Einzige Laufzeitänderung gegenüber `fdccfa7`: `can_backend.FUEL_STEPS_PER_L` 4913 → 4710 (Tankzähler/Momentanverbrauch). Nur `can_backend.py` neu gestartet (19:04, PID-Kill, respawn), Dash, GPS-Logger und Poller unverändert; Fahrzeug aus, kein canplayer. Tankbuch: die 230 nachberechneten Zeilen mit 4710/l ersetzt, die 276 Live-Zeilen unverändert; Sicherung `canlogs/fuel_ledger.jsonl.bak-4913`. PCM-Kampagne weiter Stufe 3 (Hotlist 0378).

**Nachtrag 2026-12-27 (19:23):** `deployed` auf ras5 = `4ceca3d`. Dash 2 schreibt jetzt in jede 10-s-Statuszeile von `applogs/dash2_gui.log` `pi_temp`, `drossel` und `drossel_seit_boot` (Pi sitzt im Displaygehäuse; Anlass: vier Display-Abrisse am 27.12.). Nur das Dash neu gestartet (PID-Kill, respawn), Backend und Poller unverändert. Erste Zeilen ohne Fahrt: 61,3–61,8 °C, keine Drosselung.

**Nachtrag 2026-12-15 (ras5):** `deployed` = `5908c55` (Branch `pcm-stufe3-2026-12-07`). Neu in Dash 2: **Pi-Status-Screen** per Wischen nach links (CPU-Temp/-Takt/-Last, RAM, Drosselung, WLAN, Bluetooth, Laufzeit, Speicher; `pi_info.py`), nach rechts zurück, hat Vorrang auch während der Fahrt. Dash um 22:01 neu gestartet, Tests auf dem Pi grün. Details: Logbuch `logs/can-bus-status.md`, 15.12.

**Nachtrag 2026-12-11 (Pipeline):** Die Tagespipeline holt seit 11.12. abends von **ras5** (`PI_HOST = pi@ras5.local`), nicht mehr von car. Tankbuch auf ras5 = car-Tankbuch (439 Zeilen) + 3 ras5-Einträge; Schreibtisch-GPS vom 10.12. nach `canlogs/archiv/ras5-vor-auto-2026-12-11/`.

**Nachtrag 2026-12-11 (ras5):** auf **ras5** `deployed` = `d37d6de`, PCM-Kampagne **Stufe 2** (Rotation) nach Freigabe des Nutzers. Kampagnenstand von car kopiert (Sweep fertig, Gruppe 2, 626 s), alter ras5-Stand in `canlogs/pcm_campaign/vor-car-stand-2026-12-11/`. Es gilt der Stand von ras5. Kein Neustart nötig (kein `can0`, kein Poller).
Notaus der Kampagne: `touch canlogs/pcm_campaign/STOP` (wirkt binnen 10 s) oder Konfiguration auf `stage: -1` deployen.

## Hardware

Pi 4B Rev 1.5 (0,9 GB RAM), Hostname `ras5`, `pi@ras5.local`, im GeeekPi-Gehäuse EP-0194 mit **7"-Touchdisplay**
(1024×600, Bild per HDMI, Touch per USB). DS3231-RTC. CANable 2.0 an `can0`.
64-GB-SD-Karte (SK64G, seit 29.12.) mit overlayroot, also ro und mit RAM-Overlay. `/home/pi/canlogs` ist die eigene
Partition p3 dieser Karte (ext4, Label `canlogs`, 43,1 GiB), kein USB-Stick. candump behält den
16-MiB-Empfangspuffer (~13 s) als Reserve.
Strom: 12-V-Buchse über die Kondensator-USV (seit 16.12.). Nach Zündung aus bleiben ≈10 s, `session_logger.py` fährt
nach 0,5 s herunter (`poweroff`). Der Ausschalter am Display trennt den Pi hart. Details: SETUP.md, Abschnitt ras5.

## Prozesse und Dienste

| Was | gestartet von | läuft | Ausgabe |
|---|---|---|---|
| `can_backend.py` (Decode-Daemon, UDP-Snapshot Port 51234, sendet selbst nichts) | `mx5-dash.service` → `canlogs-autostart.sh` → `respawn.sh` | immer | `applogs/can_backend.log` |
| `dash2_gui.py` (Kivy-Frontend Dash 2 seit 30.11., erbt Logik aus `dash_gui.py`; Touch nur einfach seit 10.10., `mouse,disable_on_activity`; Dash 1 per `canlogs/dash_version` = 1) | `mx5-dash.service` (KMSDRM, ohne Desktop) → `canlogs-autostart.sh` → `respawn.sh` | immer | `applogs/dash2_gui.log` |
| `can-logger.service` → `session_logger.py` (KeyState-Trigger, Kernelfilter auf 0x050) | udev, `BindsTo` `can0` | solange der Adapter steckt | Journal (volatile) |
| └ `candump -l -r 16777216 can0` | `session_logger`, KeyState ≠ OFF | Zündung an | `candump-*.log`, `clockstate-*`, `ifstats-*` (minütlich) |
| └ `tpms_poller.py --interval 120` (TPMS, Öl, Lambda/ETC/Klopfen per OBD/UDS) | dito | Zündung an | landet im candump |
| `canlogs-pack.timer` → `canlogs-pack.service` (`session_logger.py --pack`) | `timers.target` | 10 min nach dem Boot, dann alle 15 min | Journal |
| `wlan-watchdog.timer` | `timers.target` | alle 15 s | – |
| `gps-logger.service` → `gps_logger.py` (Handy-GPS per Bluetooth, seit 06.11.; Handy-Adresse in `gps_phone.env`) | `multi-user.target` | immer, schreibt sobald die App sendet | `gps-*.nmea`, `/tmp/mx5_gps_status.json`, Journal |

- **Packen:** nur `candump-*.log` und nur, solange kein candump läuft. Fährt man währenddessen los, stoppt
  `session_logger` den Packdienst, die Rohdatei bleibt heil. Ein 600-MB-Log braucht ~1 min.
- **`tpms_poller.py`** schickt die Schnellabfragen (PID 0x11/0x44/0x10, DID 0x03EC), deren Antworten Dash und
  Log zeigen. Ohne Handy-Dongle laufen sie ungebremst (~150 Anfragen/s auf 0x7E0). Sieht er fremde Tester-Anfragen,
  sind es 5 Runden/s (`FAST_PERIOD_SHARED_S`).
- **Vcan-Simulation** (Knopf auf dem Status-Bildschirm, wenn kein `can0` da ist): spielt das in der Liste
  daneben gewählte Log (Standard: neuestes) komplett und in Schleife ab und zeigt den Fahrbildschirm. Die Liste
  wird alle 2 s neu eingelesen; gerade gepackte Logs erscheinen also ohne Dash-Neustart. Gestreamt
  per `zcat | canplayer -s 5`, nichts landet in `/tmp`. Beenden über „SIMULATION BEENDEN“ in dessen Fußzeile.
  Die Trigger-Datei `/tmp/mx5_sim_active` enthält den Logpfad; der Tank startet mit dem Stand aus dem Tankbuch.
  Ein Dash-Neustart während der Simulation lässt sie verwaist weiterlaufen (Knopf weg): vorher beenden.
- **Editor-Simulation** (seit 08.11.): Beim Abspielen im Ideallinien-Editor (`spreewaldring_racing_line_editor.py`
  auf dem PC, Endpunkt `/api/dash`) kommen die angezeigten Werte per UDP auf Port **51235** (alle Adressen) in
  `can_backend.py` an, etwa 16 Pakete/s. Solange sie jünger als 1 s sind, besteht der Snapshot nur aus ihnen:
  Tempo (wahres Simulationstempo), Drehzahl, Gang, Gas, Bremse plus Bremslicht, Lenkrad, seit 08.11. auch Motorlast und
  Drosselklappe (rückgerechnet, im Limiter blinkt der Schaltblitz blau) und Kupplung (gemessener Verlauf je
  Schaltung, färbt die Ganganzeige). Alles andere zeigt das Dash
  als „–“, die Fußzeile „EDITOR-SIMULATION“ und die Rundenzeit. Pause → nach 1 s wieder CAN. Mit echtem `can0`
  (im Auto) nimmt das Backend nichts an. Ziel ist `MX5_DASH_HOST`; der Standard im Code ist noch `dash.local`,
  für ras5 den Editor mit `MX5_DASH_HOST=ras5.local` starten.
- Neustart nach einem Deploy: nur die Python-PID beenden, `respawn.sh` startet nach 2 s neu (nicht
  `pkill -f dash_gui.py`, das trifft auch die Schleife). `session_logger` startet beim nächsten Einstecken des
  Adapters, im Auto genügt `sudo systemctl restart can-logger`.

![dash_gui.py auf dem Pi (2026-09-20)](images/pi-dashboard-2026-09-20.png)

## `/home/pi/canlogs` (Datenpartition p3)

- **Fahrtdaten** (die Pipeline holt sie per `find -maxdepth 1`): `candump-*.log(.gz)`, `clockstate-*.txt`,
  `clockjump-*.txt`, `ifstats-*.txt`, seit 06.11. `gps-*.nmea` (nicht gepackt, je Logger-Prozess eine Datei).
- **Symlinks ins Repo:** `can_backend.py`, `dash_gui.py`, `session_logger.py`, `status_gui.py`, `tpms_poller.py`,
  `uds_did_sweep.py`, `test_*.py`, `mx5_top_view.png`, `fonts/`, `respawn.sh`, beide HSCAN-DBC.
- `repo/` (Git-Checkout, Branch `deployed`), `venv/`, `applogs/` (rotiert bei 5 MB beim Neustart),
  `boot_timing.log` (Dash-Erstframe je Boot), `last_known_time` (Uhr-Anker), `fuel_state.json` (Tankinhalt in Litern für die KRAFTSTOFF-Kachel, schreibt
  `can_backend.py`; seit 04.11. aktiv, zuletzt 20:32 von Hand auf 41,42 l gesetzt (Tankbuch mit Sättigungsanker),
  `await_desat` = Volltanken gesehen, Sättigungsende steht aus. Löschen = Neustart beim Geberwert),
  `fuel_ledger.jsonl` (Tankbuch, nur angehängt: je Log Liter bei Start/Ende, Tankstopps und Abgleiche; schreibt
  `can_backend.py` bei jeder echten Fahrt, die Vcan-Simulation startet mit dem `start`-Stand des abgespielten Logs.
  Die Logs bis 04.11. 16:38 sind mit `scripts/fuel_ledger_backfill.py` nachberechnet, `source: nachberechnet`).
- `archiv/`: alte Backups (`backup-*`), Vorversionen und Ausgaben bis 10.10. Nichts davon wird im Betrieb gebraucht.

## Deploy-Stand = Git auf dem Pi

`/home/pi/canlogs/repo` ist ein Git-Checkout (Branch `deployed`). Deploy per `git push ras5 HEAD:deployed`, der
`pre-push`-Hook verlangt, dass der Commit schon auf GitHub liegt. Einrichtung und Regeln:
[`../../scripts/pi-config/SETUP.md`](../../scripts/pi-config/SETUP.md), „Deploy per Git“.

```bash
ssh pi@ras5.local 'cd canlogs/repo && git log --oneline -1 && git status --short'
```

Ist die `git status`-Ausgabe leer, läuft der Pi exakt mit dem angezeigten Commit.

**Nicht im Git-Checkout** (Overlay-Unterbau, per `overlayroot-chroot`): `mx5-dash.service`, labwc-`autostart` (Rückfall),
`can-logger.service`, udev-Regel, `wlan-watchdog.*`, `canlogs-pack.*`, `config.txt`. Die Repo-Kopien liegen in
`scripts/pi-config/`, der Abgleich geht von Hand.

## Uhr

DS3231-RTC: Der Kernel stellt die Zeit beim Boot, fake-hwclock ist aus. `session_logger.py` schreibt den
Uhr-Zustand (`ntp`/`rtc`/…) je Fahrt in `clockstate-*.txt` und NTP-Sprünge als `clockjump-*.txt`. Dash-Fußzeile:
`NTP SYNC` bzw. `RTC OK` in Grün, `UHR ?` in Rot. Der Haltetest der Knopfzelle (kalter Stromausfall, Boot ohne
Netz) steht noch aus.
