# Pi-Setup (Reproduzierbarkeit)

Momentaufnahme der Raspberry-Pi-Konfiguration im Auto (`ras5`, `pi@ras5.local`,
Raspberry Pi OS Bookworm), Stand 2026-09-17, Packen/Aufräumen 2026-10-10. Anwendungsskripte und DBC kommen seit 2026-09-28
per `git push` auf den Pi (siehe "Deploy per Git"). Dateien im Overlay-Unterbau (autostart,
Units, udev, `config.txt`) weiterhin von Hand, die Kopien hier dann nachziehen.

**Welcher Pi?** Seit Dezember 2026 fährt `ras5` mit 7"-Display im Auto. Die allgemeinen Abschnitte entstanden bis
10.12.2026 am Vorgänger mit 10"-Display (`ras8` → `car` → `dash`), der nicht mehr zum Projekt gehört. ras5 ist nach
demselben Rezept aufgesetzt. Abweichungen: `/home/pi/canlogs` ist eine SD-Partition statt eines USB-Sticks (wo unten
„Stick“ steht, ist auf ras5 diese Partition gemeint), das Dash startet per `mx5-dash.service` statt aus labwc.
Alles Weitere im Abschnitt „ras5“.

## Hardware/Partitionierung

- 7"-Touchdisplay (1024×600, GeeekPi EP-0194), CANable-2.0-Adapter (`can0`, 500kbit/s) am OBD-Port.
- SD-Karte 64 GB: p1 Boot, p2 Root-Dateisystem (`overlayroot`, siehe unten), p3 (43,1 GiB, ext4, Label `canlogs`) für
  `/home/pi/canlogs`. Logs, Skripte und venv liegen dort.
- Passwortloses SSH + `sudo` für den User `pi` bereits eingerichtet.

## overlayroot (schützt die SD-Karte vor Stromausfall-Korruption)

Kernel-Cmdline-Parameter in `/boot/firmware/cmdline.txt`:
```
overlayroot=tmpfs:recurse=0
```
`recurse=0` ist wichtig — sonst zieht overlayroot auch die separat gemountete
`/home/pi/canlogs`-Partition ins RAM-Overlay (Daten weg nach jedem Reboot).

**Konsequenz:** Alles außerhalb von `/home/pi/canlogs` (System-Configs, `/etc`,
systemd-Units, `.config`, installierte apt-Pakete) liegt read-only mit einem
RAM-Overlay obendrauf — ein einfaches `scp`/`ssh ... > datei` dorthin verschwindet
beim nächsten Reboot wieder. Um eine Änderung dauerhaft zu machen, ohne die
komplette Karte neu zu bespielen:

```bash
# Datei schreiben (Beispiel):
cat lokale_datei | ssh pi@ras5.local "sudo overlayroot-chroot tee /pfad/zur/datei >/dev/null"
ssh pi@ras5.local "sudo overlayroot-chroot chmod +x /pfad/zur/datei"  # falls noetig

# Verifikation: die ECHTE Basis pruefen, nicht den Live-Mount
ssh pi@ras5.local "cat /media/root-ro/pfad/zur/datei"
```

`/home/pi/canlogs` selbst ist davon nicht betroffen — normales `scp` dorthin ist
immer schon sofort persistent.

## USB-Stick-Mount (nur Vorgänger-Pi; ras5: p3, siehe Abschnitt ras5)

```
UUID=93602dc0-0a15-41d4-9b7c-3dbdfbb4a644  /home/pi/canlogs  ext4  defaults,noatime,nofail  0  2
```
`nofail` ist wichtig, sonst hängt der Bootvorgang, falls der Stick mal fehlt. Fehlt er, greift seit 18.11.2026 die
Log-Stick-Prüfung (siehe "Log-Stick-Prüfung beim Boot"). Die Zeile des alten Sticks
(`UUID=eb921b71-…`) steht auskommentiert darüber, die fstab davor als `/etc/fstab.vor-sandisk-2026-10-10`.

**Stick tauschen** (so am 10.10. gemacht): neuen Stick zusätzlich einstecken (wird nicht automatisch
eingehängt), über `/dev/disk/by-id` sicher identifizieren, `wipefs -a`, eine Partition (`sfdisk`),
`mkfs.ext4 -L canlogs -i 65536 -E lazy_itable_init=0,lazy_journal_init=0` (sonst initialisiert ext4 die
Inode-Tabellen tagelang im Hintergrund, also auch während der Fahrten), nach `/mnt/…` einhängen,
`rsync -aHAX --numeric-ids --exclude=/lost+found /home/pi/canlogs/ /mnt/…/`, UUID in der fstab des
Unterbaus tauschen (`overlayroot-chroot`), zweites `rsync --delete`, aushängen, `poweroff`, Sticks tauschen.

## Python-Umgebung

Eigenes venv unter `/home/pi/canlogs/venv` (Debian 12 blockt system-weites `pip`
per PEP 668; ein System-Install würde durchs Overlay ohnehin nicht überleben):
```bash
python3 -m venv /home/pi/canlogs/venv
/home/pi/canlogs/venv/bin/pip install -r requirements.txt
```
`requirements.txt` in diesem Ordner ist ein `pip freeze` vom 2026-09-17.

## CAN-Logging (systemd + udev)

`can-logger.service` startet/stoppt `session_logger.py` automatisch, sobald der
CAN-Adapter er-/verschwindet (`BindsTo=` auf das `can0`-Device). Muss als root
laufen, nicht als `pi` — `ip link ... type can` braucht `CAP_NET_ADMIN`.

Installation (über `overlayroot-chroot`, siehe oben):
```bash
# can-logger.service -> /etc/systemd/system/can-logger.service
# 90-can-logger.rules -> /etc/udev/rules.d/90-can-logger.rules
sudo systemctl daemon-reload
sudo systemctl enable can-logger.service
sudo udevadm control --reload-rules
```

**Schreibverzögerung kurz halten (seit 2026-12-11, ras5):** `90-canlogs-writeback.conf` →
`/etc/sysctl.d/` (per `overlayroot-chroot`), live mit `sudo sysctl -p <datei>`. Setzt
`vm.dirty_expire_centisecs`/`vm.dirty_writeback_centisecs` von 3000/500 auf 100/100: geänderte Daten
landen nach ~1–2 s statt bis zu 30 s auf der Karte. Der Pi hängt ungepuffert an der 12-V-Dose, beim
harten Abschalten fehlten sonst die letzten ~30 s des Logs (11.12.: `candump-2026-12-11_190946` endete
mitten in einer Zeile, der Test danach war weg). Prüfen: `cat /proc/sys/vm/dirty_expire_centisecs` = 100.

## Logs packen (`canlogs-pack.timer`, seit 2026-10-10)

`canlogs-pack.service` + `.timer` (dieser Ordner -> `/etc/systemd/system/`) rufen
`session_logger.py --pack` 10 min nach dem Boot und dann alle 15 min auf. Gepackt werden nur `candump-*.log`
und nur, solange kein candump läuft. Bei Fahrtbeginn stoppt `session_logger.py` einen laufenden Packlauf.
Vorher packte der Logger beim Dienststart bzw. am Fahrtende und hielt damit candump auf oder schrieb parallel
auf den Stick (Logbuch 10.10.). Installation in EINEM `overlayroot-chroot`-Aufruf, danach auch live:

```bash
tar -c canlogs-pack.service canlogs-pack.timer | ssh pi@ras5.local 'sudo overlayroot-chroot sh -c \
  "mkdir -p /root/pk && tar -x -C /root/pk && install -m 644 /root/pk/canlogs-pack.* /etc/systemd/system/ \
   && systemctl enable canlogs-pack.timer && rm -rf /root/pk" && findmnt -no OPTIONS /media/root-ro'
ssh pi@ras5.local 'for f in canlogs-pack.service canlogs-pack.timer; do sudo install -m 644 /media/root-ro/etc/systemd/system/$f /etc/systemd/system/; done; sudo systemctl daemon-reload && sudo systemctl start canlogs-pack.timer'
```

Von Hand packen: `sudo systemctl start canlogs-pack.service` (blockiert bis fertig). Stand: `systemctl list-timers canlogs-pack.timer`.

**Stick (gemessen 10.10.):** Der alte USB-2.0-Werbestick schrieb 0,9–5 MB/s am Stück, brauchte ~25 ms je
Sync-Schreibvorgang, und `write()` hing regelmäßig 1–3 s. Der SanDisk im blauen Port: 60 MB/s schreiben,
144 MB/s lesen, 3,5 ms je Sync-Schreibvorgang, `write()` max. 0,02 s. candump läuft weiter mit `-r 16777216`
(~13 s Puffer bei 2900 Frames/s) als Reserve.
Prüfen lässt sich ein Stick ohne Auto: `vcan0` anlegen, `cangen vcan0 -g 0.28 -L 8 -D i -I 123` (~2900/s mit
Zähler), daneben `candump -l` mit und ohne `-r` und Lücken bzw. Zählersprünge zählen (Logbuch 10.10.).

## Renncockpit-Autostart

`autostart` in diesem Ordner -> `/home/pi/.config/labwc/autostart` (per
`overlayroot-chroot`, ausführbar). Startet `can_backend.py` (Decode-Daemon) +
`dash_gui.py` (Kivy-Frontend) als zwei getrennte Prozesse — Hintergrund dazu in
[[mx5-renncockpit-kivy-rewrite-2026-09-16]]. Das alte `status_gui.py` bleibt als
auskommentierte Fallback-Zeile in derselben Datei stehen.

Seit 2026-09-27 laufen beide über `respawn.sh` (dieser Ordner -> `/home/pi/canlogs/respawn.sh`,
ausführbar, Symlink ins Repo, siehe "Deploy per Git"): startet das Skript nach einem Absturz neu, Ausgabe nach
`/home/pi/canlogs/applogs/can_backend.log` bzw. `dash_gui.log` (SSD, seit 27.09. abends; vorher
`/tmp` und damit nach jedem Reboot weg). Beide Skripte schreiben dort alle 10 s eine
Zustandszeile (Backend: Framerate, Alter der Leitwerte, OBD-Anfragen; Dash: was die Kacheln
anzeigen). Neustart von Hand, z.B. nach einem Deploy:
`pkill -f "python3 /home/pi/canlogs/dash_gui.py"` (die Schleife startet ihn nach 2 s neu;
`pkill -f dash_gui.py` würde auch die Schleife beenden).

Seit 2026-11-18 ruft der Autostart nur noch `canlogs-autostart.sh` auf (siehe nächster Abschnitt), das die
beiden `respawn.sh`-Zeilen erst startet, wenn der Stick hängt.

### Dash 1 / Dash 2 (seit 2026-11-30)

`canlogs-autostart.sh` startet `dash2_gui.py` (Dash 2: gleiches Bild wie Dash 1 bei 1920x1080, skaliert mit der
Fenstergröße, ohne Testmodus). Zurück auf Dash 1 (`dash_gui.py`, unverändert):
`echo 1 > /home/pi/canlogs/dash_version`, dann neu starten. Datei löschen = wieder Dash 2. Die Datei liegt auf
dem Stick, das Umschalten braucht also kein `overlayroot-chroot`. Von Hand neu starten bei Dash 2:
`pkill -f "python3 /home/pi/canlogs/dash2_gui.py"`, Log `applogs/dash2_gui.log`.

Einmalig für Dash 2: Symlinks `canlogs/dash2_gui.py` und `canlogs/test_dash2_gui.py` -> `repo/scripts/`,
`canlogs-autostart.sh` neu nach `/usr/local/bin/` (Rezept im nächsten Abschnitt). Fenster statt Vollbild zum
Testen: `MX5_FULLSCREEN=0`, Größe aus `~/.kivy/config.ini` (`[graphics] width/height`).

## Dash ohne Desktop: `mx5-dash.service` (ras5, seit 2026-12-29)

Backend + Dash starten nicht mehr aus dem labwc-Autostart, sondern als systemd-Dienst direkt nach dem Einhängen von
`/home/pi/canlogs`, Bild per **SDL2/KMSDRM** ohne lightdm/labwc/Xwayland (das Kivy-Wheel bringt SDL 2.30.7 mit KMSDRM
mit). Standardziel `multi-user.target`, lightdm startet also nicht. Erstes Bild 10,9–11,0 s nach Kernelstart statt
14,3 s, ~100 MB weniger RAM.
- `mx5-dash.service` (dieser Ordner) nach `/etc/systemd/system/`, `enable`, `systemctl set-default multi-user.target`.
  Läuft als `pi`, `Nice=-5`, setzt `MX5_KMS=1 SDL_VIDEODRIVER=kmsdrm KIVY_WINDOW=sdl2 KCFG_GRAPHICS_SHOW_CURSOR=0`,
  beendet vorher Plymouth (`plymouth quit --retain-splash`, sonst hält es das Display). ExecStart ist dasselbe
  `canlogs-autostart.sh` (mit `MX5_KMS` ohne DISPLAY/WAYLAND und ohne zenity). Dash-1-Umschaltung bleibt gleich.
- **Kein** `After=systemd-user-sessions.service`: kostete 1,8 s, nur für Logins nötig.
- `/etc/udev/rules.d/60-triggerhappy.rules` → `/dev/null` (triggerhappy ist aus, die Regel lief bei jedem
  Eingabegerät mit Fehler).
- **Rückfall-Desktop:** `sudo systemctl start lightdm`. `Conflicts=display-manager.service` stoppt den Dienst, der
  labwc-Autostart startet Backend+Dash wie früher. Zurück: `sudo systemctl stop lightdm; sudo systemctl start
  mx5-dash`. Beides am 29.12. getestet. Dauerhaft zurück (in der Basis): `systemctl set-default graphical.target`,
  `systemctl disable mx5-dash`.
- Nach Änderungen per `overlayroot-chroot` bleibt `/media/root-ro` oft rw. Der nächste Boot spielt dann in der
  initramfs das Root-Journal nach und ist einmalig ~3 s langsamer, das ist kein Befund.

### Weitere Boot-Optimierungen ras5 (2026-12-29 abends)

- `config.txt` (Ende, `[all]`): `disable_splash=1`, `start_file=start4cd.elf`, `fixup_file=fixup4cd.dat`,
  `gpu_mem=16` (abgespeckte GPU-Firmware, −0,26 s; dann geht `vclog` nicht). Oben `dtparam=audio=off`,
  `display_auto_detect=0`. Kernel bleibt gzip (ungepackt war langsamer).
- Bootloader 2026-09-23, `NET_INSTALL_AT_POWER_ON=0` (`rpi-eeprom-config --apply`, danach `pieeprom.upd/.sig` und
  `RECOVERY.000` von Hand löschen, weil `rpi-eeprom-update.service` aus ist).
- `mx5-dash.service` ist `Type=notify`. `after-mx5-dash.conf` (dieser Ordner) liegt als
  `/etc/systemd/system/{NetworkManager,wpa_supplicant,ssh,avahi-daemon}.service.d/after-mx5-dash.conf` in der Basis.
  `alsa-restore`/`alsa-state` maskiert. Kein Dienst im Dash-Cgroup darf `NOTIFY_SOCKET` erben (bluetoothctl meldet
  sonst STOPPING=1).
- Kommt kein Dash-Bild (Display ab), starten WLAN/SSH erst nach dem 30-s-Timeout.
- `getty-tty1-no-reset.conf` (dieser Ordner) als `/etc/systemd/system/getty@tty1.service.d/no-reset.conf`: getty
  startet jetzt nach dem Dash und darf tty1 nicht mehr zurücksetzen, sonst übernimmt die Textkonsole das Display
  (Dash-Log: `Could not queue pageflip: -22`).

### Mesa ohne LLVM fürs Dash (ras5, seit 2026-12-29)

`/home/pi/canlogs/mesa-nollvm` = Mesa 24.2.8-1~bpo12+rpt5 (gleiche Version wie das System) ohne LLVM, nur v3d/vc4.
Bauen mit `mesa-nollvm-build.sh` (dieser Ordner, auf dem Pi als pi, ~20 min, Dash dabei anhalten:
`sudo systemctl stop mx5-dash`). `canlogs-autostart.sh` setzt im KMS-Zweig nur fürs Dash `LD_LIBRARY_PATH`,
`LIBGL_DRIVERS_PATH`, `__EGL_VENDOR_LIBRARY_FILENAMES`, wenn der Ordner da ist. Spart beim Boot ~65 MB Lesen,
erstes Bild −1,2 s. **Nach einem Mesa-Update im System neu bauen** (Version im Skript anpassen), oder den Ordner
umbenennen, dann läuft das Dash mit dem System-Mesa. Prüfen: `sudo grep -c LLVM /proc/$(pgrep -f dash2_gui.py$)/maps`
muss 0 sein.

### Eigener Kernel ohne initramfs (ras5, seit 2026-12-30)

ras5 startet `kernel8-ras5.img` (6.12.119-ras5-8f5f2e15, ungepackt, Konfiguration `ras5-kernel.config`) mit
`cmdline-ras5.txt` und ohne initramfs. Das Overlay-Root baut `ras5-overlay-init` auf (Basis: `/usr/sbin/`, braucht
`/etc/fstab.ras5-overlay` und leere Ordner `/media/root-ro`, `/media/root-rw`). Spart ~4,3 s.
- **Rückweg:** die Zeilen `kernel=`, `cmdline=`, `auto_initramfs=0` am Ende von `config.txt` löschen. Einmalig den
  Standardkernel testen: `sudo reboot "0 tryboot"` (`tryboot.txt` = alte config).
- **Bauen** (Notebook, `~/build/ras5-kernel`): Quelle raspberrypi/linux auf dem Commit des Pi-Pakets
  (`/usr/share/doc/linux-image-*/changelog.Debian.gz`), `cp ras5-kernel.config out-ras5/.config`,
  `make -C src O=$PWD/out-ras5 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig Image modules`,
  Module mit `modules_install INSTALL_MOD_PATH=… INSTALL_MOD_STRIP=1` und **nach `usr/lib/modules`** legen.
- **Achtung:** nie per `tar -C /` in die Basis entpacken: GNU tar ersetzt die Symlinks `/lib`, `/sbin` durch Ordner,
  dann bootet nichts mehr (30.12. passiert, Reparatur `ras5-repair-usrmerge.sh` an der Karte im Notebook). Dateien
  unter `usr/…` ablegen und `--keep-directory-symlink` setzen.
- Kernel-Updates per apt ändern nur `kernel8.img`/`initramfs8` (ungenutzt). **Updates macht seit 30.12.2026 die tägliche
  Aufgabe** mit `scripts/ras5_kernel_update.py`: Paketversion im Archiv (bookworm, `linux-image-rpi-v8`) gegen
  `~/build/ras5-kernel/state.json` vergleichen, denselben Commit bauen (`~/build/ras5-kernel/work/<commit>`), als
  `kernel8-ras5-new.img` neben den alten legen, per tryboot testen (`panic=15`: nach einer Panic startet der alte Kernel),
  erst dann zum Standard machen und nochmals normal starten. Der vorige Kernel bleibt als `kernel8-ras5-old.img` samt
  Modulen auf dem Pi. Läuft `candump`/`canplayer` oder ist ras5 aus, wird vertagt; eine gescheiterte Version wird nicht
  erneut versucht (`--force`). Neue Kernel-Serie (z. B. 6.18): nur Meldung, weil DTBs/Overlays mitmüssen.

## Log-Stick-Prüfung beim Boot (seit 2026-11-18)

Anlass: Am 18.11. morgens fehlte der Stick beim Boot. Das Display war schwarz mit Mauszeiger, nichts wurde
aufgezeichnet (Logbuch `can-bus-status.md`, 18.11.). Drei Teile, alle in der SD-Basis, NICHT auf dem Stick:

- `canlogs-bootcheck.sh` -> `/usr/local/bin/`, gestartet von `canlogs-bootcheck.service` (`Type=exec`, hält den
  Boot nicht auf). Hängt der Stick nicht, versucht es 120 s lang alle 10 s `mount /home/pi/canlogs`. Klappt das,
  startet es `can-logger`/`gps-logger` nach. Sonst schreibt es die Diagnose (Journal, dmesg, `lsusb -t`, `lsblk`,
  ~45 kB gz) nach `/media/root-ro/var/log/canlogs-bootcheck/` (kurzes remount rw/ro der Basis).
- `canlogs-autostart.sh` -> `/usr/local/bin/`, aus `~/.config/labwc/autostart`. Wartet auf den Stick, zeigt nach
  60 s eine große zenity-Meldung „Log-Stick nicht gefunden“ und startet dann wie bisher Backend und Dash.
- `can-logger.service` hat `RequiresMountsFor=/home/pi/canlogs`. Ohne Stick wird nicht ins RAM-Overlay geloggt.

Testen ohne Stick-Ziehen (Umgebungsvariablen in den Skripten):
`sudo CANLOGS_MOUNT=/tmp/nomnt CANLOGS_WAIT=4 CANLOGS_DIAG=/tmp/diagtest sh canlogs-bootcheck.sh`,
`WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 CANLOGS_MOUNT=/tmp/nomnt CANLOGS_SHOW=0 sh canlogs-autostart.sh`
(die Meldung liegt hinter einem laufenden Vollbild-Dash). Installation in EINEM `overlayroot-chroot`-Aufruf:

```bash
tar -c canlogs-bootcheck.sh canlogs-autostart.sh canlogs-bootcheck.service can-logger.service autostart | \
  ssh pi@ras5.local 'sudo overlayroot-chroot sh -c "mkdir -p /root/bc && tar -x -C /root/bc \
   && install -m 755 /root/bc/canlogs-*.sh /usr/local/bin/ \
   && install -m 644 /root/bc/canlogs-bootcheck.service /root/bc/can-logger.service /etc/systemd/system/ \
   && install -m 755 -o pi -g pi /root/bc/autostart /home/pi/.config/labwc/autostart \
   && systemctl enable canlogs-bootcheck.service && rm -rf /root/bc"'
```
Danach neu starten (die Basis bleibt nach `overlayroot-chroot` oft `rw`, erst der Neustart macht sie wieder `ro`).

## Deploy per Git (seit 2026-09-28)

- Repo-Checkout auf dem Pi: `/home/pi/canlogs/repo` (SSD, nicht im Overlay), Branch `deployed`,
  `receive.denyCurrentBranch=updateInstead`. Der Pi braucht weder Internet noch GitHub-Zugang.
- Die Dateien, die autostart/`respawn.sh`/`can-logger.service` aufrufen, sind in `canlogs/`
  **Symlinks** ins Repo: `can_backend.py`, `dash_gui.py`, `dash2_gui.py`, `session_logger.py`, `status_gui.py`,
  `tpms_poller.py`, `uds_did_sweep.py`, `test_*.py`, `mx5_top_view.png`, `fonts/`
  (-> `repo/scripts/`), `respawn.sh` (-> `repo/scripts/pi-config/`), beide HSCAN-DBC
  (-> `repo/data/can/`). Pfade in Units/autostart bleiben dadurch unverändert. Ein neues Skript,
  das direkt aus `canlogs/` aufgerufen wird, braucht einen neuen Symlink.
- Laptop einmalig: `git remote add ras5 pi@ras5.local:/home/pi/canlogs/repo` und
  `ln -s ../../scripts/pi-config/git-pre-push .git/hooks/pre-push`. Der Hook lässt einen Push
  nach `ras5` nur durch, wenn der Commit schon in einem origin-Branch liegt.
- Deploy: erst nach GitHub pushen, dann `git push ras5 HEAD:deployed` (anderer Branch als zuletzt:
  `git push -f ras5 HEAD:deployed`). Danach die betroffenen Prozesse neu starten (siehe oben).
- Stand prüfen: `ssh pi@ras5.local 'cd canlogs/repo && git log --oneline -1 && git status --short'`.
  Wurde auf dem Pi von Hand editiert, zeigt das `git status`, und der nächste Push wird
  abgelehnt, statt die Änderung zu überschreiben.
- Rollback: `git push -f ras5 <alter-commit>:deployed`.

## Dash-Plugins (seit 2026-11-15)

`dash_gui.py` lädt beim Start jedes Plugin unter `/home/pi/canlogs/plugins/<name>/mx5_plugin.py`
(Vertrag und Verhalten im Kommentar über `load_plugins`). Je Plugin erscheint auf dem Status-Screen
ein Knopf; echte Fahrt (logging) schaltet immer auf den Drive-Screen. Fehler landen in
`applogs/dash_gui.log`, das Dash läuft weiter. Anderer Ordner: Umgebungsvariable `MX5_PLUGIN_DIR`.

Nur Dash 2 (seit 2026-11-30): `BUTTON = False` in `mx5_plugin.py` lässt den Knopf weg, `wants_screen() -> bool`
zeigt den Screen von selbst, solange es True liefert (alle 0,2 s im GUI-Thread gefragt, darf nicht blockieren).
Vorrang: Fahrt > per Knopf geöffnetes Plugin > Plugin, das sich zeigen will > Status-Screen. Schließt man es,
bleibt es zu, bis `wants_screen()` einmal False war. Skalieren mit dem Fenster: Größen mit `dash2_gui.UI.s`
multiplizieren und an `UI.s` binden (Dash 1 kennt das nicht, dort fehlt `dash2_gui` → mit `try/except ImportError`
auf 1,0 zurückfallen). `import dash2_gui` liefert das laufende Dash, auch wenn es als Skript gestartet ist
(trägt sich selbst unter dem Namen ein, seit 30.11. abends; vorher bekam ein Plugin eine Kopie mit festem 1,0).

**ras5 läuft ohne Plugins** (seit der Einrichtung am 10.12.). Das Beispiel unten zielt auf den 10"-Pi `dash.local`, der
nicht mehr zu diesem Projekt gehört.

Ein Plugin ist ein eigenes Repo, deployt wie dieses (Checkout mit `updateInstead`), z. B. ETS2:
```
ssh pi@dash.local 'mkdir -p canlogs/plugins/ets2 && cd canlogs/plugins/ets2 && git init -q -b deployed \
  && git config receive.denyCurrentBranch updateInstead'
# im Repo ets2-app:
git remote add dash pi@dash.local:/home/pi/canlogs/plugins/ets2 && git push dash HEAD:deployed
```
Danach `dash_gui.py` neu starten (siehe Renncockpit-Autostart). Das ETS2-Plugin braucht nur Kivy
aus dem venv und empfängt UDP-Broadcast auf Port 51236 aus dem Heimnetz.

## Was hier bewusst NICHT abgebildet ist

- DBC-Dateien und die eigentlichen Anwendungsskripte (`dash_gui.py`,
  `can_backend.py`, `session_logger.py`, ...) — die liegen schon regulär im
  Repo unter `scripts/`/`data/can/` und kommen per Git auf den Pi (siehe "Deploy per Git").
- Ein Ansible/cloud-init-artiges volles Reproduktions-Tooling — für einen
  einzelnen Pi bewusst nicht gebaut, siehe Trade-off-Diskussion im Chat.

## Bootzeit-Optimierung (2026-09-27)

Alles per `overlayroot-chroot` bzw. `raspi-config`; Rollback-Liste der Unit-Zustaende vorher:
`/home/pi/canlogs/archiv/backup-boot-2026-09-26/unit-files-before.txt` (alle `backup-*` seit 10.10. unter `archiv/`).

- **journald:** `/etc/systemd/journald.conf.d/volatile.conf` mit `Storage=volatile`, `RuntimeMaxUse=30M`.
  Grund: 370 MB Alt-Journals im ro-Unterbau liessen `systemd-journal-flush` 30 s blockieren (sysinit 36 s -> 10 s).
- **Abgeschaltet (`systemctl disable`):** `apt-daily(-upgrade).timer`, `dpkg-db-backup.timer`, `man-db.timer`,
  `e2scrub_all.timer`, `e2scrub_reap.service`, `cups.{service,socket,path}`, `cups-browsed`, `udisks2`,
  `triggerhappy.{service,socket}`, `rpi-eeprom-update`, `dphys-swapfile`. **Maskiert:** `ModemManager` (sonst
  D-Bus-Reaktivierung durch NetworkManager). Bewusst AN: Avahi (`ras5.local`), Bluetooth, NetworkManager, ssh,
  timesyncd (fake-hwclock seit 28.09. aus, siehe RTC).
- **`/boot/firmware/config.txt`:** `camera_auto_detect=0` (`sudo mount -o remount,rw /boot/firmware`,
  `sudo raspi-config nonint do_camera 1`, danach wieder `remount,ro`). Vorher-Kopie `archiv/backup-boot-2026-09-26/config.txt.vorher`.
- **Gotcha:** mehrere `overlayroot-chroot`-Aufrufe hintereinander lassen `/media/root-ro` auf `rw` haengen
  (remount,ro = EBUSY); erst ein Reboot stellt `ro` sicher her. Aenderungen deshalb in EINEM Aufruf buendeln
  und danach `findmnt -no OPTIONS /media/root-ro` pruefen.
- **Desktop-Autostart:** in `/etc/xdg/labwc/autostart` sind `pcmanfm --desktop` und `wf-panel-pi` auskommentiert
  (Original: `archiv/backup-boot-2026-09-26/labwc-autostart.orig`). labwc fuehrt System- UND User-Autostart aus, der
  User-Autostart (`~/.config/labwc/autostart`) kann System-Eintraege nicht abschalten. WLAN ist davon unabhaengig
  (systemweites NM-Profil, `psk-flags 0`, kein Agent noetig); ohne Panel fehlt nur das Klick-Menue zum WLAN-Wechsel
  (dann `nmcli` per ssh). Wiederherstellen: `#` entfernen (per `overlayroot-chroot`).
- `initial_turbo=30` getestet, ohne Wirkung, wieder auskommentiert (`clear_config_var`). Kein Effekt hatte auch
  `camera_auto_detect=0`; beides ist harmlos.
- **Audio-Kette aus** (Dash nutzt keinen Ton; Bluetooth selbst bleibt an, nur kein BT-Audio):
  `systemctl --global mask pipewire.{socket,service} pipewire-pulse.{socket,service} wireplumber.service
  filter-chain.service pulseaudio.{service,socket}` (pulseaudio springt sonst als Ersatz ein).
- **Session-Autostart ausgeblendet** per `Hidden=true`-Overrides in `/home/pi/.config/autostart/`:
  `polkit-mate-authentication-agent-1`, `pwrkey`, `pprompt`, `pulseaudio`. Bewusst behalten: `autotouch` (Touch),
  `env-display`, `xwayauth` (Kivy laeuft ueber SDL2/X11 -> Xwayland), `kanshi`.
- **WLAN-Watchdog** (`wlan-watchdog.service` + `.timer`, erster Lauf 30 s nach Boot, dann alle 15 s, `AccuracySec=1s` - der systemd-Default von 1 min Spielraum haette ihn sonst verzoegert; ~40 ms CPU je Lauf): ohne Panel gibt es keinen NM-Passwort-Agenten;
  ein einzelner WPA-Handshake-Fehler beim Boot sperrt dann den Autoconnect bis zum Reboot ("no-secrets", am
  27.09. beobachtet). Der Watchdog macht `nmcli con up wireless` nur bei "getrennt" UND sichtbarer SSID.
- **WLAN 5 GHz nach dem Booten** (2026-12-31, `wlan-5ghz.service` + `.timer`, einmal 75 s nach Boot): beim Booten scheitert
  die Verbindung zum 5-GHz-AP .1 (BSSID nicht im Repo, in der Unit als Platzhalter, `status_code=16`, Ursache offen); der Pi landet dann auf
  2,4 GHz oder beim schwaecheren Router .3 (Ping 22-37 ms statt 6 ms). Der Dienst wechselt per `nmcli` zum AP .1, nur wenn
  mit einem anderen AP verbunden UND .1 sichtbar ist (im Auto: nichts); scheitert das, normale Verbindung.
  Timer und Wechsel sind einzeln getestet, zusammen ueber einen Neustart noch nicht.
  Abschalten (wirkt ab Neustart): `sudo overlayroot-chroot systemctl disable wlan-5ghz.timer`.
- **Dateien per stdin in den Unterbau** (im chroot ist `/tmp` das des Unterbaus):
  `tar -c a b | ssh pi@... 'sudo overlayroot-chroot sh -c "mkdir -p /root/x && tar -x -C /root/x && install ..."'`
- **Nicht nachmachen:** ein Boot-Preload der Mesa-Bibliotheken (Page-Cache vorwaermen) wurde getestet und
  verworfen - bei ~5-7 MB/s Kartenlesegeschwindigkeit verdraengt er alles andere (lightdm 13 s -> 40 s).

## RTC DS3231 (2026-09-28)

ARCELI-Aufsteckmodul auf Pin 1-3-5-7-9 (Display belegt 2/6).
- `/boot/firmware/config.txt` (`remount,rw`, danach `ro`; Vorher-Kopie `config.txt.bak-rtc-2026-09-28`):
  `dtparam=i2c_arm=on` und `dtoverlay=i2c-rtc,ds3231` (unter `[all]`).
- `systemctl disable fake-hwclock` per `overlayroot-chroot`.
- Keine udev-Regel noetig: der Kernel (`RTC_HCTOSYS=y`) stellt die Systemzeit beim Registrieren
  von `rtc0` selbst (dmesg "setting system clock to ..." bei ~1,3 s). Die Debian-Regel
  `/lib/udev/hwclock-set` bricht unter systemd ohnehin ab. `RTC_SYSTOHC=y`: bei NTP-Sync schreibt
  der Kernel die Zeit alle 11 min zurueck in die RTC.
- Erstes Stellen: nach NTP-Sync `sudo hwclock -w --utc`.
- **Gotcha:** `rtc-ds1307` warnt bei gesetztem Oszillator-Stopp-Flag nur ("SET TIME!"), loescht es
  beim DS3231 aber nicht. Einmal von Hand loeschen: `sudo i2cset -f -y 1 0x68 0x0f 0x08`
  (Statusregister, Bit 7 = OSF). Danach bedeutet ein neues "SET TIME!", dass die Zelle leer war.
- `session_logger.restore_clock` meldet Zustand `rtc`, wenn die RTC glaubwuerdig ist
  (>= letzter Anker und >= 28.09.2026), sonst weiter die Anker-Logik.
- Uhrsprung-Protokoll: kommt NTP erst nach einem Offline-Boot, schreibt `session_logger.py` pro
  Sprung eine `clockjump-*.txt` (`jump_us`, `wall_before`, `wall_after`, laufendes `log`). Die Pipeline
  holt sie mit und zieht den Teil des Logs vor dem Sprung exakt nach (`fix_clock_jump`).

## Handy-GPS: Bluetooth-Pairing (2026-11-06)

Plan: `docs/plans/gps-bluetooth-plan.md`. `/var/lib/bluetooth` liegt im Overlay, ein Pairing ist nach dem
Neustart sonst weg. Nach dem Koppeln (`bluetoothctl`: `pairable on`, `pair <HANDY>`, Code am Pi mit `yes` und
am Handy bestätigen, `trust <HANDY>`) den Geräteordner in die Basisschicht kopieren, in EINEM Aufruf:
```
sudo tar -C /var/lib/bluetooth/<ADAPTER> -c <HANDY> | sudo overlayroot-chroot sh -c \
  "tar -x -C /var/lib/bluetooth/<ADAPTER> && chown -R root:root /var/lib/bluetooth/<ADAPTER>/<HANDY> && sync"
```
Die Datei `info` enthält den Schlüssel, also nicht ausgeben. Gegenprobe: `sha256sum` gegen
`/media/root-ro/var/lib/bluetooth/...`.

Dienst `gps-logger.service` (`scripts/gps_logger.py`), nach dem Deploy einmalig, die Unit in EINEM Aufruf:
```
cd /home/pi/canlogs
echo "GPS_PHONE_MAC=<HANDY>" > gps_phone.env
ln -s repo/scripts/gps_logger.py gps_logger.py
ln -s repo/scripts/test_gps_logger.py test_gps_logger.py
cat repo/scripts/pi-config/gps-logger.service | sudo overlayroot-chroot sh -c \
  "cat > /etc/systemd/system/gps-logger.service && systemctl enable gps-logger.service"
# Das laufende Overlay sieht die neue Datei der Basisschicht erst nach dem Neustart, also auch live:
sudo install -m 644 repo/scripts/pi-config/gps-logger.service /etc/systemd/system/gps-logger.service
sudo systemctl daemon-reload && sudo systemctl start gps-logger.service
findmnt -no OPTIONS /media/root-ro
```
Rohdaten: `canlogs/gps-*.nmea`, Zustand fürs Dash: `/tmp/mx5_gps_status.json`, Meldungen: `journalctl -u gps-logger`.

## ras5: der Pi im Auto (eingerichtet 2026-12-10, Nachfolger von car)

Pi 4B Rev 1.5 mit **0,9 GB RAM** (car: 1,8 GB), Hostname `ras5`, `pi@ras5.local`, Raspberry Pi OS Bookworm
arm64 Desktop vom 10.12.2026. Läuft nur Dash + CAN-Logging (inkl. TPMS/PCM aus `session_logger.py`) und seit 10.12. abends Handy-GPS,
**ohne** Plugins und BBQ. Aufgesetzt nach diesem Dokument mit car als Vorlage:
- `firstrun.sh` auf der Boot-Partition (Hostname, SSH nur per Schlüssel `id_ed25519`, Nutzer `pi`;
  Konsolen-Passwort nur lokal in `~/.ssh/ras5_pi_passwort` des Laptops).
- Pakete `can-utils i2c-tools git python3-venv python3-dev zenity`; venv = `pip freeze` von car (10.12.).
- `config.txt`/`cmdline.txt` wie car (I2C, DS3231, `camera_auto_detect=0`, Regdom DE), Originale als `*.orig-2026-12-10`.
- Units, udev, `/usr/local/bin`-Skripte, labwc-Autostart, Kivy-Config und Bootzeit-Abschaltungen wie oben.
- Deploy-Remote `ras5` (`pi@ras5.local:/home/pi/canlogs/repo`), der pre-push-Hook gilt auch dafür.
- Getestet 10.12. per vcan0-Replay: Backend ~1500 Frames/s, Dash 2 zeigt Werte, Backend+Dash ~47 % eines Kerns, 60 °C.

Handy-GPS (10.12.): OnePlus gekoppelt über ein 5-min-Fenster (`bt-agent -c NoInputNoOutput` aus `bluez-tools` als
`systemd-run`-Einheit, `discoverable`/`pairable` danach wieder aus), `trust`, dann `gps-logger` wie im Abschnitt
Handy-GPS. Ohne overlayroot entfällt das Kopieren nach `/var/lib/bluetooth` der Basisschicht – **beim Einschalten von
overlayroot ist die Kopplung schon in der Basis**. car und ras5 loggen dasselbe Handy: das SPP hat nur einen Client,
wer zuerst verbindet, gewinnt (10.12.: ras5, car bekam `Connection refused`).

DS3231-RTC (10.12.): eigenes Modul auf ras5, erster Boot meldete „SET TIME!“; nach NTP `hwclock -w --utc`,
Statusregister 0x0f = 0x08 (OSF aus), nächster Boot: Kernel „setting system clock to …“. fake-hwclock ist aus.

Gehäuse (10.12.): GeeekPi EP-0194 (7", 1024x600, Touch per USB, Bild per HDMI), keine Doku gefunden. Auf der
GPIO-Leiste steckt nur die RTC (Pins 1–9). Die Leiste „GND/PWM/EN“ der Gehäuseplatine (Schalter auf „User“) steuert
das **Display**, nicht die Lüfter (FAN-1/2 laufen fest an 12 V): verdrahtet PWM → Pin 12 (GPIO18), GND → Pin 14,
EN → Pin 16 (GPIO23). PWM = Hintergrundbeleuchtung **invertiert** (0 % hell, 100 % dunkel), getestet mit
Hardware-PWM 25 kHz (`dtoverlay pwm pin=18 func=2`, `/sys/class/pwm/pwmchip0/pwm0`); EN schaltet das Display,
mit EN=high war es an. **Kabel am 10.12. wieder entfernt** (Gehäuse ging damit nicht zu). Ohne Kabel
gehört der Schalter vermutlich auf „Default“, bei „User“ hängen PWM und EN offen. Belegung der Gehäuse-Leiste für später:

| Gehäuse-Leiste | Funktion | Pi-Pin (Test 10.12.) |
|---|---|---|
| GND | Masse | 14 |
| PWM | Hintergrundbeleuchtung, invertiert (0 % = hell, 100 % = dunkel), 25 kHz getestet | 12 (GPIO18, PWM0) |
| EN | Display an/aus | 16 (GPIO23) |

**Ausschalter am Display (11.12.):** neben dem Einstellknopf sitzt ein Ausschalter, der auch den Pi hart vom Strom trennt
(am 11.12. im Auto versehentlich gedrückt: Neustart, Log abgeschnitten).

**Schreibschutz + Datenpartition (seit 10.12.2026 abends):** statt eines Sticks eine eigene Partition auf der SD.
`ras5-split-sd.sh` (dieser Ordner, am Laptop mit sudo, Karte im Leser) prüfte die Karte mit `f3probe`
(nicht-destruktiv: echt), verkleinerte `rootfs` (p2) auf 32 GiB und legte p3 = Rest (86,7 GiB, ext4, Label `canlogs`,
`-i 65536`, ohne Lazy-Init) an. Danach am Pi `canlogs-sd` per `rsync -aHAX` nach p3 (mit `diff -rq` gegengeprüft), in
der fstab die Bind-Zeile durch `UUID=0f33eb2e-…  /home/pi/canlogs  ext4  defaults,noatime,nofail  0  2` ersetzt
(vorher: `/etc/fstab.vor-p3-2026-12-10`), dann `overlayroot` (Paket) und `overlayroot=tmpfs:recurse=0` vorn in
`cmdline.txt`. Geprüft nach Neustart: `/` = overlay, `/media/root-ro` = p2 `ro`, `/home/pi/canlogs` = p3 `rw`,
Dash/Backend/GPS-Logger laufen, keine failed units. **Ab jetzt Systemänderungen nur per `overlayroot-chroot`**
(siehe oben). `/home/pi/canlogs-sd` liegt noch als Altkopie in der Basis (293 MB), kann weg.
WLAN (10.12.): war per rfkill gesperrt (frisches Pi OS ohne Ländereinstellung, NM `WirelessEnabled=false`).
Live `nmcli radio wifi on`, in der Basis `/var/lib/systemd/rfkill/platform-fe300000.mmcnr:wlan` = 0 und
`WirelessEnabled=true` (per `overlayroot-chroot`). Profil `wireless` (SSID `wireless`, `psk-flags 0`): Nutzer tippte das
Passwort ohne Tastatur am Pi über `ssh -t pi@ras5.local 'sudo nmcli --ask dev wifi connect wireless name wireless ifname wlan0'`,
danach die Datei `/etc/NetworkManager/system-connections/wireless.nmconnection` per `sudo cat … | sudo overlayroot-chroot sh -c
"cat > …; chmod 600 …"` in die Basis (mit `cmp` geprüft, Inhalt nie ausgegeben). Nach Neustart verbindet `wireless` von selbst.
Gotcha: `pkill -f <muster>` per `ssh '…'` trifft die eigene Sitzung, wenn das Muster in deren Befehlszeile steht –
`[r]espawn.sh`-Schreibweise oder Skriptdatei nehmen.

**Neue SD-Karte (29.12.2026):** 64-GB-Karte mit ~140 MB/s statt der SK128 (~2 MB/s). Läuft seit 29.12. 19:31, Linux liest
46 MB/s; die Firmware-Phase (14 s bis zum Kernel) blieb gleich, siehe Logbuch 29.12. Geklont mit `ras5-clone-sd.sh` (dieser Ordner, am Laptop mit sudo, ras5 läuft und wird
per SSH gelesen): p1 512 MiB, p2 System **16 GiB** (5,1 GB belegt), p3 Daten 43,1 GiB, gleiche Disk-ID `0x14ea3e4a`
und gleiche UUIDs/Labels, darum `cmdline.txt`/`fstab` unverändert. System aus `/media/root-ro` (ohne Altkopie
`canlogs-sd`), Prüflauf danach leer bis auf zwei Applogs. Die alte SK128 bleibt unverändert als Rückfall.

**initramfs ohne Plymouth (29.12.2026, Bootzeit −1,2 s):** in der Basis Plymouth-Hook per
`dpkg-divert --local --rename --divert /usr/share/initramfs-tools/plymouth-hook.ras5-disabled --add
/usr/share/initramfs-tools/hooks/plymouth`, `/etc/initramfs-tools/conf.d/90-ras5-modules-list` mit `MODULES=list` +
`FSTYPE=ext4` (`MODULES=dep` scheitert im overlayroot-chroot), `/etc/initramfs-tools/modules` + `overlay i2c-bcm2835
rtc-ds1307`. initramfs 13,9 → 7,4 MB. Neu bauen (auch nach Kernel-Update) mit gebundenem `/boot/firmware` wie im
Abschnitt apt-Updates. Seit 29.12. abends zusätzlich die drei Plymouth-Skripte der initramfs umgeleitet
(`scripts/{init-premount,init-bottom,panic}/plymouth` → `/usr/share/initramfs-tools/plymouth-<ordner>.ras5-disabled`),
sonst meldet die Konsole beim Start dreimal „plymouthd/plymouth: not found“. Rückweg: alle vier Umleitungen mit
`--remove` aufheben, conf.d-Datei löschen, neu bauen.

**Übernahme von car abgeschlossen (11.12.):** Tankbuch, `fuel_state.json` und `pcm_campaign/` übernommen, Pipeline
(`PI_HOST = pi@ras5.local`) und Deploy (Remote `ras5`) umgestellt.
