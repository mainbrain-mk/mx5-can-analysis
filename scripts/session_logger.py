"""
KeyState-gesteuerter CAN-Logger fuer den MX-5-Pi (ersetzt den direkten
candump-Aufruf in can-logger.service).

Warum: der Pi laeuft waehrend der Fahrt durchgehend an einer Powerbank,
unabhaengig von der Zuendung. Ohne diesen Trigger wuerde ein ganzer Tag
mit mehreren Fahrten in einer einzigen candump-Datei landen. Stattdessen
lauscht dieses Skript selbst auf KeyState (CAN-ID 0x050, HS_SSU, siehe
data/can/MX5ND_6thGenMazda_HSCAN.dbc) und startet/stoppt candump als
Kindprozess bei jedem Wechsel OFF <-> ACC/ON/START -> ein Log pro Fahrt.

candump selbst macht weiterhin das eigentliche Loggen (bewaehrt, schneller
als eine eigene Python-Schreibschleife) - dieses Skript ist nur der
Start/Stop-Trigger.

`session_logger.py --pack` packt fertige Logs (canlogs-pack.timer, alle 15 min), aber nur,
solange kein candump laeuft - siehe pack_logs().
"""

import glob
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime

DBC_PATH = os.environ.get("MX5_DBC", "/home/pi/canlogs/MX5ND_6thGenMazda_HSCAN.dbc")
LOG_DIR = os.environ.get("MX5_LOG_DIR", "/home/pi/canlogs")
CAN_CHANNEL = os.environ.get("MX5_CAN_CHANNEL", "can0")
KEYSTATE_CAN_ID = 0x050
TPMS_POLLER_PATH = os.environ.get(
    "MX5_TPMS_POLLER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tpms_poller.py")
)
# candump-Empfangspuffer (Bytes, SO_RCVBUFFORCE, Dienst laeuft als root). Default 212992 B
# reicht bei ~2800 Frames/s nur ~0,1 s: haengt candump beim Schreiben auf den USB-Stick
# (ext4-Commit/Writeback alle 5 s, Stick ~25 ms je Sync-Schreibvorgang), verwirft der Kernel
# Frames. Seit 02.10. so bis ~100 s Luecke je Fahrt, siehe docs/logs/can-bus-status.md.
# Gemessen 10.10. auf dem Pi (vcan0, 2900 Frames/s): 16 MiB ueberbruecken ~13 s angehaltenes candump,
# der Stick haengt bis ~2,3 s (zu Hause) bzw. ~3,9 s (Fahrt) - mit Default-Puffer 4,5 % Verlust, damit 0.
CANDUMP_RCVBUF = 16 * 1024 * 1024
# Packen laeuft als eigener systemd-Dienst (Timer), session_logger stoppt ihn bei Fahrtbeginn
PACK_UNIT = "canlogs-pack.service"
TPMS_POLL_INTERVAL_S = 120  # Reifendruck aendert sich langsam, Bus/OBD moeglichst wenig belasten

# Zuendung aus -> Pi faehrt sauber herunter, bevor die Kondensator-USV leer ist (~10 s, 16.12.2026).
# poweroff, kein reboot (Nutzerentscheid 16.12.): das Netzteil im GeeekPi-Gehaeuse schaltet bei
# Unterspannung nicht sauber ab, ein neu startender Pi versucht dann mit ~4,5 V zu booten.
# Bekannte Grenze: geht die Zuendung erst nach SHUTDOWN_GRACE_S wieder an, bleibt der Pi aus, bis
# der Kondensator leer war. MX5_SHUTDOWN_ON_OFF=0 schaltet das ab (z.B. Arbeiten am Pi im Auto).
SHUTDOWN_ON_OFF = os.environ.get("MX5_SHUTDOWN_ON_OFF", "1") != "0"
SHUTDOWN_GRACE_S = 0.5    # nur gegen einen einzelnen OFF-Frame; Aus/An (11.09.: 2,4 s) war Bedienfehler,
                          # dann Pi per Knopf am Display wieder einschalten (Nutzerentscheid 17.12.)
KEYSTATE_SILENCE_S = 2.0  # kein KeyState-Frame mehr waehrend einer Fahrt = Zuendung aus

# Einmal-Erhebung (2026-09-15): liegt die Flag-Datei, wird bei der naechsten Fahrt einmal
# uds_did_sweep.py --probe gestartet und die Flagge danach umbenannt. Ohne die Datei
# verhaelt sich dieses Skript exakt wie zuvor - das ist Absicht, der Logger soll nicht von
# einer neuen, selten genutzten Funktion abhaengen.
# Zweck: die beiden Fragen, die sich nur am laufenden Fahrzeug klaeren lassen - welche
# Standard-OBD-PIDs das Fahrzeug unterstuetzt (u.a. die GEMESSENEN Lambdawerte beider
# Sonden und ggf. PID 0x5C Oeltemperatur) und was die DSC-DID-Bloecke hergeben (Suche nach
# dem ABS/DSC-Eingriffsindikator). Rein lesende Dienste, siehe uds_did_sweep.py.
PROBE_FLAG_PATH = os.path.join(LOG_DIR, "RUN_PROBE")
PROBE_SCRIPT_PATH = os.environ.get(
    "MX5_PROBE_SCRIPT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "uds_did_sweep.py")
)
# Erster Lauf am 2026-09-15 zeigte: eine feste Wartezeit reicht nicht. KeyState loest schon
# bei Zuendung ACC aus, der Motor lief nach 90s noch nicht (Drehzahl 0, Laufzeit seit Start 0)
# - die dynamischen Werte waren damit wertlos. Jetzt wird auf Drehzahl > 400 gewartet.
PROBE_WAIT_RPM_S = 600   # hoechstens 10 Minuten auf den Motorstart warten

# Uhr-Absicherung (2026-09-15). Der Pi hatte damals keine RTC (seit 28.09. schon, siehe
# unten). fake-hwclock war installiert und aktiviert, kann aber nichts ausrichten: seine Datei /etc/fake-hwclock.data liegt auf dem
# overlayroot=tmpfs-Overlay und ist nach jedem Reboot weg. Im Auto gibt es kein Netz, also
# auch kein NTP -> nach einem Reboot ohne Netz laeuft die Uhr auf dem Datum des Images
# weiter, OHNE dass im Log ein Sprung sichtbar waere (genau der Fehler, der 2026-09-13 und
# 2026-09-14 je ein Log falsch datiert hat, siehe docs/logs/can-bus-status.md).
#
# Gegenmassnahme ohne Eingriff ins schreibgeschuetzte Root-Dateisystem: Zeitstempel auf dem
# USB-Stick mitschreiben. Beim Start wird die Uhr NUR dann gestellt, wenn sie nachweislich
# falsch ist (kein NTP-Sync UND gespeicherte Zeit neuer als die Systemzeit) - sonst wird
# nichts angefasst. Zusaetzlich landet neben jedem Log ein Marker mit dem Uhr-Zustand,
# damit eine zweifelhafte Datierung spaeter erkennbar ist statt still zu bleiben.
CLOCK_FILE_PATH = os.path.join(LOG_DIR, "last_known_time")
CLOCK_WRITE_INTERVAL_S = 60

# Seit 2026-09-28 steckt eine DS3231-RTC auf dem Pi (dtoverlay=i2c-rtc,ds3231, fake-hwclock
# aus). Der Kernel stellt die Systemzeit beim Laden des Treibers selbst aus der RTC. Hier
# wird nur geprueft, ob die RTC glaubwuerdig ist - eine leere Zelle setzt sie auf 2000-01-01
# zurueck, dann greift weiter die Anker-Logik oben.
RTC_EPOCH_PATH = "/sys/class/rtc/rtc0/since_epoch"
RTC_MIN_PLAUSIBLE = datetime(2026, 9, 28)

# Uhrsprung-Protokoll (2026-09-28): bootet der Pi offline, laeuft er auf RTC-Zeit; kommt
# spaeter NTP, stellt timesyncd die Uhr ab 0,4 s Abweichung per Sprung (darunter geslewt,
# max. 0,5 ms/s). Wand- minus Monotonuhr bleibt konstant, bis jemand die Uhr stellt - aendert
# sie sich, ist das genau der Sprung. Pro Sprung eine clockjump-*.txt mit Zeit vor/nach dem
# Sprung und dem laufenden Log, damit die Pipeline den Teil davor exakt nachziehen kann
# (run_daily_pipeline.fix_clock_jump).
CLOCK_JUMP_MIN_S = 0.1


def ntp_synchronized(run=subprocess.run):
    try:
        out = run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                  capture_output=True, text=True, timeout=5)
        return out.stdout.strip() == "yes"
    except Exception:
        return False


def rtc_time(path=RTC_EPOCH_PATH):
    try:
        with open(path) as fh:
            return datetime.fromtimestamp(int(fh.read()))
    except Exception:
        return None


def restore_clock(clock_path=CLOCK_FILE_PATH, run=subprocess.run, now=None, rtc_path=RTC_EPOCH_PATH):
    """-> (zustand, meldung). Stellt die Uhr nur bei nachgewiesenem Fehlstand."""
    now = now or datetime.now()
    if ntp_synchronized(run):
        return "ntp", f"Uhr per NTP synchronisiert ({now:%Y-%m-%d %H:%M:%S})"
    try:
        with open(clock_path) as fh:
            saved = datetime.strptime(fh.read().strip(), "%Y-%m-%d %H:%M:%S")
    except Exception:
        saved = None
    rtc = rtc_time(rtc_path)
    if rtc is not None and rtc >= max(saved or RTC_MIN_PLAUSIBLE, RTC_MIN_PLAUSIBLE):
        if abs((rtc - now).total_seconds()) > 2:   # sollte der Kernel schon erledigt haben
            try:
                run(["date", "-s", rtc.strftime("%Y-%m-%d %H:%M:%S")], check=True,
                    capture_output=True, timeout=5)
            except Exception as exc:
                return "stellen_fehlgeschlagen", f"Uhr war {now:%Y-%m-%d %H:%M:%S}, Stellen auf RTC {rtc:%Y-%m-%d %H:%M:%S} fehlgeschlagen: {exc!r}"
            return "rtc", f"kein NTP, Uhr von {now:%Y-%m-%d %H:%M:%S} auf RTC {rtc:%Y-%m-%d %H:%M:%S} gestellt"
        return "rtc", f"kein NTP, Uhr stimmt mit RTC ueberein ({now:%Y-%m-%d %H:%M:%S})"
    rtc_hint = "" if rtc is None else f" RTC unglaubwuerdig ({rtc:%Y-%m-%d %H:%M:%S}, Zelle leer?)."
    if saved is None:
        return "kein_anker", f"kein NTP und keine gespeicherte Zeit - Datum unsicher ({now:%Y-%m-%d %H:%M:%S}).{rtc_hint}"
    if saved <= now:
        return "plausibel", f"kein NTP, Systemzeit >= gespeicherte Zeit - vermutlich ok ({now:%Y-%m-%d %H:%M:%S}).{rtc_hint}"
    try:
        run(["date", "-s", saved.strftime("%Y-%m-%d %H:%M:%S")], check=True,
            capture_output=True, timeout=5)
    except Exception as exc:
        return "stellen_fehlgeschlagen", f"Uhr war {now:%Y-%m-%d %H:%M:%S}, Korrektur auf {saved:%Y-%m-%d %H:%M:%S} fehlgeschlagen: {exc!r}"
    # WICHTIG (Erfahrung 2026-09-15): der Anker ist nur so aktuell wie die letzte Fahrt.
    # Stand das Auto dazwischen 8 Stunden, ist die korrigierte Zeit zwar besser als der
    # Image-Wert (Fehler 2 Tage -> 8 Stunden), aber immer noch falsch - und schlimmer:
    # Dateiname und Frames koennen sich dann auf dieselbe falsche Zeit einigen und der
    # Fehler wird wieder unsichtbar. Deshalb wird die verbleibende Unsicherheit ausdruecklich
    # in den Marker geschrieben, damit die Auswertung sie sieht.
    return "korrigiert", (f"Uhr von {now:%Y-%m-%d %H:%M:%S} auf gespeicherte "
                          f"{saved:%Y-%m-%d %H:%M:%S} vorgestellt (kein NTP). "
                          f"ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre "
                          f"Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit "
                          f"externem Anker (Handy-.dlg oder GPS) verlaesslich.{rtc_hint}")


def save_clock(clock_path=CLOCK_FILE_PATH):
    try:
        tmp = clock_path + ".tmp"
        with open(tmp, "w") as fh:
            fh.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        os.replace(tmp, clock_path)   # atomar - ein Stromausfall darf keine halbe Datei hinterlassen
    except Exception:
        pass


def candump_running(run=subprocess.run):
    """Laeuft irgendein candump (auch ein von Hand gestartetes)? Dann wird nicht gepackt."""
    return run(["pgrep", "-x", "candump"], capture_output=True).returncode == 0


def pack_logs(log_dir=LOG_DIR, run=subprocess.run):
    """Fertige candump-Logs packen, nie waehrend einer Aufzeichnung (10.10.2026).

    Bis 10.10. packte main() beim Dienststart VOR der Bus-Schleife: nach einer Fahrt mit hartem
    Stromverlust (.log ~600 MB) hielt das candump ~1-1,5 min auf ("WARTE AUF ZUENDUNG", Fahrtbeginn
    fehlte im Log). Parallel zum Loggen packen ist aber genauso schlecht: der Stick haengt schon
    ohne Fremdlast alle paar Sekunden, gzip schreibt dann noch ~100 MB dazu. Deshalb laeuft das
    Packen als eigener Dienst (canlogs-pack.timer, alle 15 min) und nur, solange kein candump
    laeuft - zu Hause oder geparkt mit Pi an. Startet waehrend des Packens eine Fahrt, beendet
    start_logging() den Dienst (systemctl stop); die Rohdatei bleibt dabei immer heil, siehe
    _gzip_one().

    Die Dateiliste kommt VOR der candump-Pruefung: ein spaeter gestartetes candump legt eine neue
    Datei an, die nicht in der Liste steht. Nur candump-*.log - bis 10.10. traf "*.log" auch
    boot_timing.log von dash_gui.py."""
    paths = sorted(glob.glob(os.path.join(log_dir, "candump-*.log")))
    if not paths:
        return
    if candump_running(run):
        print(f"[session_logger] candump laeuft, packe nicht ({len(paths)} Logs offen)", flush=True)
        return
    for log_path in paths:
        _gzip_one(log_path, log_dir, run)


def _gzip_one(log_path, log_dir, run=subprocess.run):
    """Komprimiert ein Log zu .log.gz. Sicher gegen einen
    Stromausfall WAEHREND dieses Laufs: vorher loeschte `gzip -f` die
    Rohdatei schon beim eigenen Start, bevor das Ergebnis feststand -
    ein Stromausfall mitten im Komprimieren (beobachtet 2026-09-16,
    candump-...-090826.log: 8MB glatt abgebrochen, "ended before
    end-of-stream marker") hinterliess dann eine kaputte .gz UND keine
    Rohdatei mehr, aus der sich neu komprimieren liesse. Jetzt: erst in
    eine temporaere Datei komprimieren, mit `gzip -t` verifizieren, dann
    atomar (os.replace, gleiches Dateisystem) an den Zielnamen haengen
    und ERST DANACH die Rohdatei loeschen - bei jedem Abbruch bleibt so
    mindestens eine der beiden Dateien intakt (die Rohdatei, falls die
    Kompression selbst nicht durchlief, sonst die bereits verifizierte
    .gz).

    Lueckenfall (beobachtet 2026-09-17, candump-...-125935.log.gz: exakt
    dieselben 8MB wie beim allerersten Vorfall, obwohl diese Verify-vor-
    Rename-Logik zu dem Zeitpunkt schon lief): `gzip -t` liest ueber den
    Seiten-Cache und kann erfolgreich sein, obwohl die Daten noch gar
    nicht auf dem Speichermedium stehen - der Pi haengt an einer
    Powerbank, ein Stromverlust kurz nach os.replace() kann dann
    genau die Bytes verlieren, die eben noch als "verifiziert" galten.
    Deshalb jetzt explizit fsync() auf die tmp-Datei VOR dem Verify und
    fsync() auf das Verzeichnis NACH dem Rename - beides Daten, die ein
    Absturz sonst stillschweigend wieder haette rueckgaengig machen
    koennen."""
    gz_path = log_path + ".gz"
    tmp_path = gz_path + ".tmp"
    t0 = time.monotonic()
    try:
        with open(tmp_path, "wb") as f_out:   # Rest eines abgebrochenen Laufs wird ueberschrieben
            run(["gzip", "-c", log_path], stdout=f_out, check=True)
            f_out.flush()
            os.fsync(f_out.fileno())
        run(["gzip", "-t", tmp_path], check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"[session_logger] Komprimieren fehlgeschlagen, Rohdatei bleibt "
              f"erhalten: {log_path} ({exc!r})", flush=True)
        try:
            os.remove(tmp_path)
        except FileNotFoundError:
            pass
        return
    os.replace(tmp_path, gz_path)
    dir_fd = os.open(log_dir, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    os.remove(log_path)
    print(f"[session_logger] gepackt: {os.path.basename(log_path)} in {time.monotonic() - t0:.0f} s", flush=True)


class SessionLogger:
    """Kapselt den Start/Stop-Trigger, damit er ohne echten CAN-Bus/candump testbar ist."""

    def __init__(self, keystate_msg, log_dir=LOG_DIR, can_channel=CAN_CHANNEL,
                 popen=subprocess.Popen, run=subprocess.run):
        self.keystate_msg = keystate_msg
        self.log_dir = log_dir
        self.can_channel = can_channel
        self._popen = popen
        self._run = run
        self.candump_proc = None
        self.tpms_proc = None
        self.probe_proc = None
        self.logging_active = False
        self.clock_state = "unbekannt"
        self.clock_note = ""
        self._last_clock_write = 0.0
        self._clock_offset = None
        self._last_wall = None
        self._session_stamp = None
        self.shutdown_at = None
        self._last_key_mono = None

    def end_session(self, now):
        """Fahrtende: Aufzeichnung schliessen, auf die Karte schreiben, Herunterfahren vormerken."""
        self.stop_logging()
        self.logging_active = False
        os.sync()
        if SHUTDOWN_ON_OFF:
            self.shutdown_at = now + SHUTDOWN_GRACE_S

    def tick(self, now=None):
        """Regelmaessig aus der Hauptschleife, auch wenn keine Frames kommen."""
        now = time.monotonic() if now is None else now
        if (self.logging_active and self._last_key_mono is not None
                and now - self._last_key_mono > KEYSTATE_SILENCE_S):
            print("[session_logger] kein KeyState mehr, Fahrt beendet", flush=True)
            self.end_session(now)
        if self.shutdown_at is None or now < self.shutdown_at:
            return
        self.shutdown_at = None
        try:  # Nachweis fuer die Auswertung, das Journal ist mit overlayroot nach dem Ausschalten weg
            with open(os.path.join(self.log_dir, "shutdown.log"), "a") as fh:
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} Zuendung aus, poweroff\n")
            os.sync()
        except Exception as exc:
            print(f"[session_logger] shutdown.log nicht geschrieben: {exc!r}", flush=True)
        print("[session_logger] Zuendung aus, fahre herunter", flush=True)
        self._run(["systemctl", "poweroff"], capture_output=True)

    def start_logging(self):
        if self.candump_proc is not None:
            return
        self.candump_proc = self._popen(
            ["candump", "-l", "-r", str(CANDUMP_RCVBUF), self.can_channel], cwd=self.log_dir)
        self._session_stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        try:  # laufendes Packen abbrechen (pack_logs), die Rohdatei bleibt dabei heil
            self._run(["systemctl", "stop", "--no-block", PACK_UNIT], capture_output=True, timeout=5)
        except Exception as exc:
            print(f"[session_logger] {PACK_UNIT} nicht gestoppt: {exc!r}", flush=True)
        self.write_ifstats("start")
        # Zustand aus restore_clock() gilt nur fuer den Dienststart - kommt NTP erst spaeter
        # (28.09.: Start 13:53 "korrigiert", NTP 10:04, 4 Fahrten ab 10:07 trotzdem als
        # "korrigiert" markiert), muss der Marker jeder Fahrt den aktuellen Stand zeigen.
        if self.clock_state != "ntp" and ntp_synchronized(self._run):
            self.clock_state = "ntp"
            self.clock_note = f"Uhr per NTP synchronisiert ({datetime.now():%Y-%m-%d %H:%M:%S}, nach Dienststart)"
        self.write_clock_marker()
        print(f"[session_logger] Fahrt erkannt, candump gestartet (pid {self.candump_proc.pid})", flush=True)
        # TPMS wird nicht periodisch gebroadcastet (siehe docs/logs/can-bus-status.md) - aktiver
        # UDS-Poller sendet eigene Requests, deren Antworten wie jeder andere Frame vom
        # gerade gestarteten candump mitgeschrieben werden. Kein eigenes Log noetig.
        # Reifendruck aendert sich sehr langsam - Intervall bewusst gross (siehe
        # TPMS_POLL_INTERVAL_S in tpms_poller.py), um Bus/OBD-Schnittstelle so wenig
        # wie moeglich mit eigenen Requests zu belasten.
        self.tpms_proc = self._popen(
            [sys.executable, TPMS_POLLER_PATH, "--channel", self.can_channel,
             "--interval", str(TPMS_POLL_INTERVAL_S)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.maybe_start_probe()

    def write_ifstats(self, label):
        """Zaehler der CAN-Schnittstelle (rx dropped/overrun, Bus-Fehler) je Fahrt mitschreiben:
        sind sie bei Luecken im candump 0, gingen die Frames erst im Socket verloren (candump
        hat nicht gelesen), sonst schon im Adapter/Treiber. Fehler hier stoeren das Loggen nie."""
        try:
            out = self._run(["ip", "-s", "-s", "-d", "link", "show", self.can_channel],
                            capture_output=True, text=True).stdout
            path = os.path.join(self.log_dir, f"ifstats-{self._session_stamp}.txt")
            with open(path, "a") as fh:
                fh.write(f"== {label} {datetime.now():%Y-%m-%d %H:%M:%S}\n{out}")
        except Exception as exc:
            print(f"[session_logger] ifstats nicht geschrieben: {exc!r}", flush=True)

    def write_clock_marker(self):
        """Uhr-Zustand neben die Logs schreiben, damit eine zweifelhafte Datierung spaeter
        auffaellt. Fehler hier duerfen das Loggen nie stoeren."""
        try:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            with open(os.path.join(self.log_dir, f"clockstate-{stamp}.txt"), "w") as fh:
                fh.write(f"{self.clock_state}\n{self.clock_note}\n")
        except Exception as exc:
            print(f"[session_logger] Uhr-Marker nicht geschrieben: {exc!r}", flush=True)

    def maybe_start_probe(self):
        """Einmal-Erhebung starten, falls die Flag-Datei liegt. Darf unter keinen Umstaenden
        das Loggen verhindern - deshalb alles in try/except und die Flagge wird VOR dem Start
        umbenannt, damit ein Absturz nicht bei jeder Fahrt erneut ausgeloest wird."""
        try:
            if not os.path.exists(PROBE_FLAG_PATH):
                return
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            # Inhalt der Flagge waehlt den Modus (2026-11-22): leer = --probe wie bisher,
            # "--discover" = ECU-Discovery. Nur diese beiden, kein freier Befehl.
            with open(PROBE_FLAG_PATH) as fh:
                mode = "--discover" if "--discover" in fh.read() else "--probe"
            out_path = os.path.join(self.log_dir, f"{mode[2:]}-{stamp}.csv")
            os.rename(PROBE_FLAG_PATH, f"{PROBE_FLAG_PATH}.gestartet-{stamp}")
            self.probe_proc = self._popen(
                [sys.executable, PROBE_SCRIPT_PATH, "--channel", self.can_channel,
                 mode, "--wait-rpm", str(PROBE_WAIT_RPM_S), "--out", out_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            print(f"[session_logger] Einmal-Erhebung gestartet -> {out_path}", flush=True)
        except Exception as exc:
            print(f"[session_logger] Einmal-Erhebung nicht gestartet: {exc!r}", flush=True)

    def stop_logging(self):
        if self.candump_proc is None:
            return
        if self.tpms_proc is not None:
            self.tpms_proc.terminate()
            self.tpms_proc.wait(timeout=5)
            self.tpms_proc = None
        if self.probe_proc is not None:
            self.probe_proc.terminate()
            self.probe_proc.wait(timeout=5)
            self.probe_proc = None
        self.write_ifstats("stop")
        self.candump_proc.terminate()
        self.candump_proc.wait(timeout=5)
        self.candump_proc = None
        print("[session_logger] Fahrt beendet, candump gestoppt", flush=True)

    def check_clock_jump(self, wall, mono):
        offset = wall - mono
        prev, before = self._clock_offset, self._last_wall
        self._clock_offset, self._last_wall = offset, wall
        if prev is None or abs(offset - prev) < CLOCK_JUMP_MIN_S:
            return
        running = sorted(glob.glob(os.path.join(self.log_dir, "candump-*.log")))
        log = os.path.basename(running[-1]) if self.candump_proc is not None and running else "-"
        stamp = datetime.fromtimestamp(wall).strftime("%Y%m%d-%H%M%S")
        path = os.path.join(self.log_dir, f"clockjump-{stamp}.txt")
        try:
            with open(path + ".tmp", "w") as fh:
                fh.write(f"jump_us={round((offset - prev) * 1e6)}\nwall_before={before:.6f}\n"
                         f"wall_after={wall:.6f}\nlog={log}\nclock_state={self.clock_state}\n")
            os.replace(path + ".tmp", path)
        except Exception as exc:
            print(f"[session_logger] Uhrsprung-Protokoll nicht geschrieben: {exc!r}", flush=True)
        print(f"[session_logger] Uhrsprung {offset - prev:+.6f} s ({log})", flush=True)

    def on_frame(self, arbitration_id, data, mono=None):
        now = time.time()
        mono = time.monotonic() if mono is None else mono
        self.check_clock_jump(now, time.monotonic())
        if now - self._last_clock_write >= CLOCK_WRITE_INTERVAL_S:
            self._last_clock_write = now
            save_clock()
            if self.candump_proc is not None:  # Fahrten enden oft mit hartem Stromverlust, ohne "stop"
                self.write_ifstats("laufend")
        if arbitration_id != KEYSTATE_CAN_ID:
            return
        decoded = self.keystate_msg.decode(data, allow_truncated=True)
        key_state = decoded.get("KeyState")
        # ponytail: kein Watchdog fuer einen abgestuerzten candump-Kindprozess
        # waehrend should_log weiterhin True bleibt - Restart=on-failure am
        # systemd-Service faengt nur einen Absturz dieses Skripts selbst ab.
        # Aufwand bisher nicht beobachtet, bei Bedarf candump_proc.poll() pruefen.
        should_log = key_state is not None and key_state != "OFF"
        self._last_key_mono = mono
        if should_log:
            self.shutdown_at = None
        if should_log and not self.logging_active:
            self.start_logging()
            self.logging_active = True
        elif not should_log and self.logging_active:
            self.end_session(mono)


def main():
    if sys.argv[1:] == ["--pack"]:
        pack_logs()
        return
    import can
    import cantools

    logging.disable(logging.WARNING)  # cantools warnt bei jeder doppelten BO_-Definition im DBC (harmlos)
    db = cantools.database.load_file(DBC_PATH, strict=False)
    logging.disable(logging.NOTSET)
    keystate_msg = db.get_message_by_frame_id(KEYSTATE_CAN_ID)
    session = SessionLogger(keystate_msg)
    session.clock_state, session.clock_note = restore_clock()
    print(f"[session_logger] {session.clock_note}", flush=True)
    save_clock()

    # Nur KeyState (~10 Hz) statt aller ~2900 Frames/s in Python: Uhr-Checks laufen hier mit,
    # dafuer reicht das; candump hat seinen eigenen ungefilterten Socket.
    bus = can.interface.Bus(channel=CAN_CHANNEL, interface="socketcan",
                            can_filters=[{"can_id": KEYSTATE_CAN_ID, "can_mask": 0x7FF}])

    def handle_shutdown(signum, frame):
        session.stop_logging()
        bus.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    # Verwaiste candump-Prozesse einer vorherigen Instanz abraeumen: startet systemd diesen
    # Dienst neu (Restart=on-failure), ueberlebt das candump-Kind der alten Instanz und
    # schreibt weiter in seine Datei, ohne dass je jemand stop_logging() dafuer aufruft.
    # Reine Vorsichtsmassnahme - der Fall ist bisher NICHT beobachtet worden. Insbesondere
    # erklaert er NICHT das unkomprimierte Log vom 2026-09-15: dort war die Ursache ein
    # harter Stromverlust am Fahrtende (uptime -s = 17:49:26, drei Minuten nach dem letzten
    # Frame), siehe docs/logs/can-bus-status.md.
    # Muster ohne Selbsttreffer (pgrep/pkill -f matcht sonst die eigene Kommandozeile mit).
    subprocess.run(["pkill", "-f", "[c]andump -l"], capture_output=True)
    # Liegengebliebene Logs (Stromverlust am Fahrtende) packt canlogs-pack.timer, nicht dieser Dienst.

    print(f"[session_logger] warte auf KeyState auf {CAN_CHANNEL}...", flush=True)
    try:
        while True:  # mit Timeout, damit tick() auch bei stillem Bus laeuft
            frame = bus.recv(timeout=0.5)
            if frame is not None:
                session.on_frame(frame.arbitration_id, frame.data)
            session.tick()
    except can.CanOperationError:
        # Adapter wurde getrennt/verlor Strom (z.B. Pi ausgesteckt nach Fahrtende) -
        # kein Fehler, session.stop_logging() lief zu diesem Zeitpunkt schon.
        print("[session_logger] can0 verschwunden, beende", flush=True)
        session.stop_logging()


if __name__ == "__main__":
    main()
