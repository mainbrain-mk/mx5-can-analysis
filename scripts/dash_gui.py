"""
Renncockpit-Frontend - reines Kivy/OpenGL-Rendering, liest CAN-Werte nicht
mehr selbst, sondern per UDP-Snapshot von can_backend.py (siehe dort fuer den
Hintergrund/die Architekturbegruendung: getrennte Prozesse statt Thread+Tk,
damit Rendering und CAN-Decode nicht mehr um den GIL konkurrieren).

Ersetzt status_gui.py produktiv (das bleibt unveraendert als sofortiger
Fallback liegen). Drei Screens wie zuvor:
  - "status"   - Wartezustand/Logging-Anzeige (frueher StatusGui.status_frame)
  - "testmode" - Checkliste mit Zeitstempel-Protokoll (frueher ChecklistGui)
  - "drive"    - Renncockpit, neu gestaltet nach Design-Vorlage 2026-09-16
Die Umschaltlogik entspricht StatusGui.update_state() in status_gui.py.
"""
import csv
import datetime
import glob
import json
import math
import os
import signal
import socket
import subprocess
import threading
import time

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.config import Config

# Jeder Tipp kam doppelt an (10.10.2026 auf dem Pi protokolliert): probesysfs/MTD liest den Touchscreen
# direkt (event4), Xwayland meldet denselben Tipp zusaetzlich als Maus. Jeder Knopf loeste zweimal aus
# (Sim-Start -> zwei canplayer). disable_on_activity verwirft Maus-Ereignisse, solange ein echter Touch
# aktiv ist; eine USB-Maus funktioniert weiter. Muss vor dem Start der Eingabe-Provider gesetzt sein.
Config.set("input", "mouse", "mouse,disable_on_activity")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle, Ellipse, PushMatrix, PopMatrix, Rotate
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.widget import Widget
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.core.image import Image as CoreImage
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.screenmanager import ScreenManager, Screen, NoTransition

LOG_DIR = os.environ.get("MX5_LOG_DIR", "/home/pi/canlogs")
# Neben dem Skript statt in LOG_DIR - ein Asset, kein Laufzeit-/Log-Artefakt.
CAR_TOP_VIEW_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mx5_top_view.png")
# Leuchten und Lichtkegel in Draufsicht, mit PhotoCraft gemalt (04.11., Ebenen in ~/Bilder/PhotoCraft/
# top_*.pcraft und headlight_beam_*.pcraft). realpath: auf dem Pi liegt dash_gui.py als Symlink in canlogs/,
# die Assets nur im Repo daneben.
LAMP_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "lamps")
# Titillium Web Bold Italic (Google Fonts, OFL) statt Kivys Standard-Roboto -
# Nutzer zeigte ein Foto des echten Chrom-Emblems: fett UND kursiv/schraeg,
# nicht aufrecht. Kein Font trifft das handgezeichnete Original exakt, das
# ist nur eine Annaeherung (siehe scripts/fonts/OFL.txt fuer die Lizenz).
MX5_LOGO_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "TitilliumWeb-BoldItalic.ttf")
UDP_PORT = int(os.environ.get("MX5_DASH_UDP_PORT", "51234"))
# Gegenstueck zu can_backend.py SIM_TRIGGER_PATH - siehe SimController unten.
SIM_TRIGGER_PATH = "/tmp/mx5_sim_active"
# Ganzes Log gestreamt statt vorab nach /tmp entpackt: /tmp liegt im RAM (overlayroot, 923 MB), ganze
# Fahrten sind 600-900 MB Text, darum spielte die Simulation bis 10.10. nur die ersten ~10 min.
# zcat entpackt nur so schnell, wie canplayer abspielt. Pro Durchlauf ein frischer canplayer: von stdin
# kann er nicht zurueckspulen (-l), und eine abgeschnittene letzte Zeile beendet nur diesen Durchlauf.
# Schleifenbedingung Trigger-Datei: can_backend.py loescht sie, wenn can0 kommt (und killt canplayer).
# -s 5 ueberspringt Luecken >5 s und synchronisiert auch bei Uhrspruengen rueckwaerts neu (auf dem Pi
# mit canplayer 2020.11 geprueft). sleep 1: kein Leerlauf-Karussell, falls canplayer sofort scheitert.
# zcat -f spielt auch ungepackte .log ab; hat der Packdienst sie waehrend der Sim gepackt, die .gz nehmen
SIM_LOOP_SH = ('while [ -e "$1" ]; do p="$2"; [ -e "$p" ] || p="$p.gz"; '
               'zcat -f -- "$p" | canplayer -s 5 vcan0=can0; sleep 1; done')
# Log-Liste neu einlesen, solange der Sim-Knopf sichtbar ist: der Packdienst legt die .gz der letzten Fahrt
# erst ~10 min nach dem Boot an, das Dash steht dann schon (16.10.2026: nur das erste Log des Tages da).
SIM_LOGS_REFRESH_S = 2.0
# Screen-Umschaltung + Status-/Testmodus-Refresh. War 1 s - zu traege fuer die
# Pedal-Kacheln im Testmodus ("Kupplung ca. 25 %" usw.), die Arbeit pro Takt ist klein.
POLL_INTERVAL_S = 0.2
DRIVE_REFRESH_HZ = 30
STATUS_BAR_REFRESH_S = 0.25  # Fusszeile (Uhr, Hz, NTP) braucht keine 30 Hz
LIVE_STALE_S = 2.0

NTP_SYNC_PATH = "/run/systemd/timesync/synchronized"
RTC_EPOCH_PATH = "/sys/class/rtc/rtc0/since_epoch"
RTC_MIN_PLAUSIBLE_EPOCH = 1790546400  # 2026-09-28, Einbau der RTC (wie session_logger.RTC_MIN_PLAUSIBLE)
GPS_STATUS_PATH = "/tmp/mx5_gps_status.json"  # schreibt gps_logger.py einmal pro Sekunde
GPS_STALE_S = 3.0
GPS_HDOP_WARN = 2.0  # Startwert, nach der Testfahrt nachstellen (Plan: docs/plans/gps-bluetooth-plan.md)


def clock_source(ntp_path=NTP_SYNC_PATH, rtc_path=RTC_EPOCH_PATH):
    """-> (Fusszeilen-Text, Uhr verlaesslich). timesyncd legt die Datei (tmpfs) erst beim ersten
    Sync nach dem Boot an. Ohne NTP traegt seit 28.09. die DS3231-RTC die Uhr - leere Zelle
    = RTC auf 2000-01-01 = unglaubwuerdig. Nur stat()/read, kein Fork (vgl. pgrep-Lag im
    alten status_gui.py)."""
    if os.path.exists(ntp_path):
        return "NTP  SYNC", True
    try:
        with open(rtc_path) as fh:
            if int(fh.read()) >= RTC_MIN_PLAUSIBLE_EPOCH:
                return "RTC  OK", True
    except (OSError, ValueError):
        pass
    return "UHR  ?", False


def gps_status(logging, path=GPS_STATUS_PATH, now=None):
    """-> (Fusszeilen-Text, Farbe). Fehlt die Datei oder ist sie alt, laeuft gps_logger.py nicht:
    gilt wie "keine Verbindung", rot nur waehrend ein Log laeuft (sonst stoert es zuhause). Die App
    sendet ohne Fix nichts oder wiederholt den alten, "kein Fix" zeigt sich also am Alter des letzten
    neuen Fix (last_fix_mono). Nur read, kein Fork, wie clock_source()."""
    now = time.monotonic() if now is None else now
    try:
        with open(path) as fh:
            s = json.load(fh)
        connected = s["connected"] and now - s["written_mono"] <= GPS_STALE_S
        last = s["last_fix_mono"]
        receiving = s["fix"] and last is not None and now - last <= GPS_STALE_S
        sats, hdop = s["sats"], s["hdop"]
    except (OSError, ValueError, KeyError, TypeError):
        connected = False
    if not connected:
        return ("GPS  keine Verbindung", RED) if logging else ("GPS  --", TEXT_DIM)
    if not receiving:
        return "GPS  kein Fix", WARN
    if hdop is None:
        return f"GPS  {sats} Sat", WARN
    return f"GPS  {sats} Sat  HDOP {hdop:.1f}", GOOD if hdop <= GPS_HDOP_WARN else WARN


# can_backend.py publiziert mit 50 Hz; kommt so lange nichts, gilt es als ausgefallen
# (Snapshot sonst eingefroren: "logging" bliebe True, Drive-Screen + REC-Timer liefen weiter).
BACKEND_STALE_S = 3.0
OIL_STALE_S = 25
TPMS_STALE_S = 200
HEALTH_LOG_S = 10  # Zustandszeile ins Log, Gegenstueck zu can_backend.py health_line()
LAMBDA_STALE_S = 25

DRIVE_RPM_MAX = 8000
DRIVE_RPM_YELLOW = 7000
DRIVE_RPM_ORANGE = 7400
DRIVE_RPM_RED = 7500
# Nachglimmen des Drehzahlbalkens (Nutzerwunsch 31.10., v. a. nach dem Hochschalten): erloschene
# Segmente springen auf diese Helligkeit (Anteil der Zonenfarbe, Sprung bleibt sichtbar) und blenden
# in RPM_GLOW_S auf die dunkle Ruhefarbe (DARK_FACTOR).
RPM_GLOW_START = 0.5
RPM_GLOW_S = 0.6
DRIVE_SHIFTLIGHT_MIN = 4000
DRIVE_SHIFTLIGHT_N = 16
# ECU-Soft-Limiter-Erkennung (2026-09-20 im CAN-Log gefunden: Drosselklappe
# faellt trotz Vollgas schon ab ~7150-7440 U/min ein, deutlich vor dem
# nominellen 7500er-Redline) - Kriterien vom Nutzer frei definiert.
LIMITER_RPM_MIN = 7000
LIMITER_APP_MIN = 99  # APP ist float, exakt 100 kommt selten an
LIMITER_ETC_MAX = 90
LIMITER_BLINK_HZ = 8
# Tempomat-Anzeige in der GASPEDAL-Kachel (Nutzerwunsch 2026-09-26): regelt der
# Tempomat und der Fahrer tritt nicht selbst aufs Gas, zeigt die Kachel statt APP
# (dann ohnehin ~0) die Drosselklappe ETC_ACT in Gruen - also das, was der
# Tempomat gerade "gibt". Sobald der Fahrer selbst Gas gibt (APP ueber
# CRUISE_APP_MAX) oder der Tempomat aus ist, wieder APP in Normalfarbe.
# Tempomat-Zustand: bevorzugt 0x0FD Bit 61 (CruiseActive_Inv, 50 Hz, 0 = regelt; deckt
# sich zu 99,98 % mit CC_Mode_Related == 149, belegt 26.09. an 60 Tempomat-Laeufen).
# Fehlt das Signal (aeltere DBC auf dem Pi), gilt weiter 0x165 CC_Mode_Related (357):
# Roh 149 = regelt bzw. uebersteuert (bleibt beim Gasgeben an), 141 = aus/bereit, 182/302/310 =
# Bremse; CC_SetSpeed bleibt dagegen nach dem Abbrechen gespeichert.
CRUISE_FLAG_CAN_ID = 253
CRUISE_FLAG_SIGNAL = "CruiseActive_Inv"
CRUISE_CAN_ID = 357
CRUISE_SIGNAL = "CC_Mode_Related"
CRUISE_ACTIVE_RAW = 149
CRUISE_APP_MAX = 2.0  # APP ist float und liegt losgelassen nicht exakt bei 0
DRIVE_STEER_VMAX = 60
CLUTCH_ACTIVE_RAW = 15  # roh, vor der /1.99-Prozent-Umrechnung - gleiche
                        # Schwelle/Konvention wie can_traction_circle.py und
                        # shift_time_analysis.py fuer "Pedal nicht mehr oben"
CLUTCH_FULL_RAW = 199   # = 100 % (Kachel rechnet roh / 1.99)


def _clutch_gear_color(clutch_raw):
    """GEAR-Farbe: normal bei geschlossener Kupplung, darueber linear von
    BABY_BLUE (Schwelle) nach NAVY (100 %) - je weiter getreten, desto dunkler."""
    if clutch_raw is None or clutch_raw <= CLUTCH_ACTIVE_RAW:
        return TEXT
    f = min(1.0, (clutch_raw - CLUTCH_ACTIVE_RAW) / (CLUTCH_FULL_RAW - CLUTCH_ACTIVE_RAW))
    return tuple(a + (b - a) * f for a, b in zip(BABY_BLUE, NAVY))

SOC_CAN_ID = 1067  # 0x42B BatterySOC
OIL_RESPONSE_KEY = "2024"  # 0x7E8 als String, siehe can_backend.py-Snapshot-Keys "can_id:signal"
FUEL_TANK_CAN_ID = 158
CONSUMPTION_BAR_L100 = (4.0, 25.0)  # Verbrauchsbalken der KRAFTSTOFF-Kachel: leer .. voll (Nutzerwunsch 31.10.)
FUEL_SMOOTH_TAU_S = 8.0  # Zeitkonstante gg. Tankschwappen (Slosh-Periode
                         # liegt bei ~1-2s, echter Fuellstand aendert sich
                         # ueber Minuten - 8s glaettet das eine, verzoegert
                         # das andere kaum sichtbar). Nur noch fuer den Geber-
                         # Ersatzweg, der Zaehlerwert vom Backend ist ruhig.
# KRAFTSTOFF-Kachel (Nutzerwunsch 04.11.2026): 100 % = 45 l (voll), 0 % = 9,5 l Rest, linear
# dazwischen. Liter kommen bevorzugt aus can_backend.py ("fuel_liters": Volltanken = 45 l, dann
# Kraftstoffzaehler 0x420 abgezogen); fehlt der Wert (aeltere Backend-Version/DBC, Zaehler noch
# nicht gesehen), aus dem Tankgeber mit derselben Kennlinie wie im Backend.
FUEL_FULL_L = 45.0
FUEL_ZERO_PCT_L = 9.5
FUEL_SENSOR_L0 = 3.0       # Liter = 3,0 + 1,10 * Fuel_Tank, siehe can_backend.fuel_sensor_liters
FUEL_SENSOR_L_PER_RAW = 1.10


def _fuel_pct_from_liters(liters):
    if liters is None:
        return None
    pct = 100.0 * (liters - FUEL_ZERO_PCT_L) / (FUEL_FULL_L - FUEL_ZERO_PCT_L)
    return max(0.0, min(100.0, pct))
COOLANT_TEMP_CAN_ID = 1056
ABS_CAN_ID = 529
IAT_CAN_ID = 1274
LOAD_CAN_ID = 359
TPMS_CAN_ID = 0x728

# Farben, konsistent mit dem bisherigen Renncockpit (status_gui.py DriveDashPanel)
# und der neuen Design-Vorlage.
BG = (0.03, 0.03, 0.04, 1)
CARD_BG = (0.08, 0.09, 0.11, 1)
BORDER = (0.15, 0.16, 0.2, 1)
CAR_LINE = (1, 1, 1, 1)  # "Blueprint" beschreibt nur den Zeichenstil, nicht die Farbe -
                          # Nutzer wollte weiss statt blau, moeglichst kraeftig/detailreich
                          # trotz kleiner Darstellungsgroesse (2026-09-20)
TEXT = (0.91, 0.92, 0.96, 1)
TEXT_DIM = (0.4, 0.42, 0.47, 1)
RED = (1, 0.18, 0.23, 1)
YELLOW = (1, 0.83, 0, 1)
LIGHT_YELLOW = (1, 0.93, 0.55, 1)  # Verbrauchsbalken ueber dem (gelben) Tankbalken, Nutzerwunsch 31.10.
ORANGE = (1, 0.55, 0.1, 1)
GREEN = (0.18, 0.8, 0.32, 1)
BLUE = (0.22, 0.53, 0.9, 1)
BABY_BLUE = (0.54, 0.81, 0.94, 1)
NAVY = (0, 0, 0.5, 1)  # #000080 - GEAR-Farbe bei voll getretener Kupplung (Nutzerwunsch 2026-09-29)
SILVER = (0.75, 0.76, 0.79, 1)
SIM_BUTTON_BG = (0.11, 0.48, 0.24, 1)  # Gruen wie LOGGING LAEUFT
GOOD = GREEN
WARN = YELLOW


def _rpm_zone_color_range(lo, hi):
    """Farbe fuer eine LED, die den RPM-Bereich [lo, hi) abdeckt - nimmt die
    dringlichste Zone, die der Bereich beruehrt, nicht nur einen Einzelwert.
    Sonst faellt die 100rpm breite Orange-Zone (7400-7500) beim 250rpm-Raster
    der 16 Shiftlight-LEDs komplett durch (keine LED trifft exakt hinein) -
    Orange wurde nie angezeigt (gelb -> direkt rot), bestaetigt 2026-09-17."""
    if hi > DRIVE_RPM_RED:
        return RED
    if hi > DRIVE_RPM_ORANGE:
        return ORANGE
    if hi > DRIVE_RPM_YELLOW:
        return YELLOW
    return GREEN


def _is_limiter_active(rpm, app, etc):
    """RPM>7000 & Pedal voll & Drosselklappe trotzdem zu - die ECU regelt
    selbst ab, siehe LIMITER_*-Konstanten oben."""
    if rpm is None or app is None or etc is None:
        return False
    return rpm > LIMITER_RPM_MIN and app >= LIMITER_APP_MIN and etc < LIMITER_ETC_MAX


def _cruise_active(flag, mode):
    """Tempomat regelt: 0x0FD-Flag (0 = regelt), sonst Rueckfall auf 0x165 == 149."""
    if flag is not None:
        return flag == 0
    return mode == CRUISE_ACTIVE_RAW


def _gas_card_source(app, etc, cruise_active):
    """(Wert, Textfarbe) fuer die GASPEDAL-Kachel: Drosselklappe in Gruen, solange
    der Tempomat regelt und das Pedal losgelassen ist, sonst APP in Normalfarbe.
    Fehlt die Drosselklappe (OBD-Poll aelter als LIVE_STALE_S), faellt die Kachel
    auch bei aktivem Tempomat auf APP zurueck statt einen Strich zu zeigen."""
    if cruise_active and etc is not None and (app is None or app <= CRUISE_APP_MAX):
        return etc, GREEN
    return app, TEXT


def _ema_alpha(dt, tau):
    """Glaettungsfaktor fuer einen Refresh nach dt Sekunden. Rechnet mit der echten
    Frame-Zeit statt fester 30 Hz, damit die Zeitkonstante auch bei Frame-Einbruechen
    stimmt; dt ist nach oben begrenzt, ein einzelner Haenger springt nicht durch."""
    dt = min(max(dt, 0.0), 1.0)
    return 1.0 - math.exp(-dt / tau)


def _blink_on(t=None, hz=LIMITER_BLINK_HZ):
    t = time.time() if t is None else t
    return int(t * hz * 2) % 2 == 0


def _rpm_zone_color(rpm):
    if rpm is None:
        return TEXT_DIM
    if rpm >= DRIVE_RPM_RED:
        return RED
    if rpm >= DRIVE_RPM_ORANGE:
        return ORANGE
    if rpm >= DRIVE_RPM_YELLOW:
        return YELLOW
    return TEXT


DARK_FACTOR = 0.19


def _darken(color, factor=DARK_FACTOR):
    # Gleicher Faktor, mit dem TEXT (weisse Zone) bisher auf das feste
    # Inaktiv-Grau (0.16, 0.17, 0.2) abgedunkelt wirkte - jetzt auf jede
    # Zonenfarbe angewandt statt nur auf Weiss.
    r, g, b, a = color
    return (r * factor, g * factor, b * factor, a)


GEAR_POSITION_FIRST = 19  # MT_Gear_Position >= 19: Stand/Anfahren im 1. (oder N, s. Select)
GEAR_ROLLING_KMH = 3.0    # darueber ist Leerlaufschalter + Kupplung ein Schaltvorgang


def _gear_label(reverse, select, actual, position, clutch_raw=None, speed=None):
    """Ganganzeige aus Rueckfahrschalter, Leerlaufschalter und Gang (26.09., Logbuch
    "Offene Fragen vom Fahrtag 26.09."). MT_Gear_Actual allein zeigt im Stand, im
    Rueckwaertsgang und bei getretener Kupplung 0 und direkt nach Zuendung EIN 7 (Initwert).
    select/position kommen wegen decode_choices als Text ("Neutral", "N/1st") oder, ohne
    VAL_-Eintrag, als Zahl (z.B. Position 20).
    Rollend mit getretener Kupplung ist "Neutral" ein Schaltvorgang (0,2-0,3 s durch die
    Neutralgasse) - dann kein "N"-Flackern, sondern letzten Gang stehen lassen.
    None = nicht bestimmbar: letzten Gang stehen lassen."""
    if reverse == 1:
        return "R"
    if select in ("Neutral", 2):
        shifting = (clutch_raw is not None and clutch_raw > CLUTCH_ACTIVE_RAW
                    and speed is not None and speed > GEAR_ROLLING_KMH)
        return None if shifting else "N"
    if isinstance(actual, (int, float)) and 1 <= actual <= 6:
        return str(int(actual))
    if select in ("InGear", 1) and (
            position == "N/1st"
            or isinstance(position, (int, float)) and position >= GEAR_POSITION_FIRST):
        return "1"
    return None


def _measure_text_width(text, font_size, bold=False):
    """Rendert eine Textur nur zur Breitenmessung (fuer den SPEED-Trenner
    unten) - kein Widget im Baum noetig, texture_update() reicht."""
    probe = Label(text=text, font_size=font_size, bold=bold)
    probe.texture_update()
    return probe.texture_size[0]


# --- IPC: liest die can_backend.py-UDP-Snapshots -----------------------------------------

_NO_BACKEND_SNAPSHOT = {
    "values": {}, "dbc_ok": False, "can_up": False, "logging": False,
    "session_logger_running": False, "frames_per_sec": 0, "session_max_speed": 0,
    "logging_since": None, "logging_elapsed": None, "backend_down": True,
}


def dash_health_line(client, screen_name):
    """Was das Dash gerade tatsaechlich anzeigt (mit denselben Veraltungsgrenzen wie die
    Kacheln) - zusammen mit der Backend-Zeile laesst sich "Backend hat keine Werte" von
    "Dash verwirft sie" trennen. Anlass: 27.09., "–" ueberall ausser TPMS bei OBD Fusion."""
    snap = client.snapshot()
    received = getattr(client, "_received_mono", None)
    snap_age = None if received is None else round(time.monotonic() - received, 1)
    shown = {
        "speed": client.get(514, "VehicleSpeed"),
        "lambda": client.get(OIL_RESPONSE_KEY, "_LambdaCommanded_derived", max_age=LAMBDA_STALE_S),
        "oel": client.get(OIL_RESPONSE_KEY, "_OilTemp_derived", max_age=OIL_STALE_S),
        "tpms": client.get(TPMS_CAN_ID, "Tire1_Pressure", max_age=TPMS_STALE_S),
    }
    shown = {k: (None if v is None else round(v, 2)) for k, v in shown.items()}
    return (f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} screen={screen_name} "
            f"snapshot_alter={snap_age} backend_down={snap.get('backend_down', False)} "
            f"fps={snap.get('frames_per_sec')} angezeigt={shown} fehler={snap.get('error')}")


class SnapshotClient:
    """Haelt nur den jeweils neuesten Snapshot vor (kein Verlauf noetig) -
    UDP-Datagramme sind atomar, also kein Lock fuer Torn-Reads noetig, nur
    fuer den gemeinsamen Zugriff auf die Referenz selbst.

    Kommt laenger als BACKEND_STALE_S kein Snapshot (can_backend.py abgestuerzt oder
    noch beim Start), liefert snapshot() einen Ersatz mit backend_down=True und allen
    Status-Flags auf False statt des letzten, eingefrorenen Stands."""

    def __init__(self, port=UDP_PORT, start=True):
        self.port = port
        self._lock = threading.Lock()
        self._snapshot = None
        self._received_mono = None
        self.bind_error = None
        if start:
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Belegter Port (z.B. zweite, von Hand gestartete dash_gui.py-Instanz) liess den
        # Thread frueher still sterben - das Dash zeigte dann fuer immer "warte auf ...".
        while True:
            try:
                sock.bind(("127.0.0.1", self.port))
                break
            except OSError as exc:
                self.bind_error = f"UDP-Port {self.port} belegt ({exc.strerror or exc})"
                time.sleep(2)
        self.bind_error = None
        while True:
            try:
                data, _ = sock.recvfrom(65536)
                snap = json.loads(data)
            except (OSError, ValueError):
                continue
            if isinstance(snap, dict) and isinstance(snap.get("values"), dict):
                self._receive(snap)

    def _receive(self, snap, now=None):
        with self._lock:
            self._snapshot = snap
            self._received_mono = time.monotonic() if now is None else now

    def snapshot(self, now=None):
        with self._lock:
            snap, received = self._snapshot, self._received_mono
        now = time.monotonic() if now is None else now
        if snap is not None and now - received <= BACKEND_STALE_S:
            return snap
        if self.bind_error:
            error = self.bind_error
        elif snap is None:
            error = "warte auf can_backend.py"
        else:
            error = f"can_backend.py antwortet seit {now - received:.0f} s nicht"
        return dict(_NO_BACKEND_SNAPSHOT, error=error, backend_seen=snap is not None)

    def get(self, can_id, signal, max_age=LIVE_STALE_S):
        snap = self.snapshot()
        entry = snap["values"].get(f"{can_id}:{signal}")
        if entry is None:
            return None
        value, ts = entry
        # Neuere can_backend.py-Staende stempeln monoton (NTP-Spruenge, siehe dort),
        # aeltere mit der Wanduhr - beides wird unterstuetzt.
        now = time.monotonic() if snap.get("clock") == "monotonic" else time.time()
        if now - ts > max_age:
            return None
        return value


# --- Wiederverwendbare Widgets -------------------------------------------------------------

class Panel(BoxLayout):
    """Rahmen-Panel, Nachfolger von make_panel() in status_gui.py - bewusst
    schlichte Rechtecke, keine angeschnittenen Ecken (siehe docs/logs/can-bus-status.md,
    Renncockpit-Zuverlaessigkeits-Odyssee - Chamfer-Panels waren auf dem alten
    Wayland/Tk-Stack unzuverlaessig; hier zwar ein anderer Rendering-Stack,
    aber kein Grund, dasselbe Risiko erneut einzugehen)."""

    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        with self.canvas.before:
            Color(*CARD_BG)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[8])
            Color(*BORDER)
            self._border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, 8), width=1.2)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_args):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, 8)


class MetricCard(Panel):
    """Kachel: Titel oben, grosser Wert+Einheit, optional ein Fuellbalken darunter -
    Nachfolger der Ribbon-Zellen (Oel/Kuehlwasser/Tank) UND der unteren
    Kennzahlen-Reihe (Gas/Bremse/Lambda/...) aus der Design-Vorlage."""

    def __init__(self, title, unit="", bar_color=None, bar_max=100, value_fmt="{:.0f}", side=False,
                 **kwargs):
        super().__init__(padding=(14, 10), spacing=2, **kwargs)
        self.unit = unit
        self.bar_max = bar_max
        self.value_fmt = value_fmt
        self.title_label = Label(text=title, font_size="18sp", color=TEXT_DIM, bold=True,
                                  size_hint_y=None, height=26, halign="left", valign="middle")
        self.title_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.value_label = Label(text="–", font_size="52sp", color=TEXT, bold=True,
                                  halign="left", valign="middle")
        # Mit Zweitwert nur die Breite vorgeben: die Hoehe folgt dort dem Text (siehe fit unten)
        self.value_label.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None) if side else s))
        self.add_widget(self.title_label)
        # Optionaler Zweitwert rechtsbuendig in der Wertzeile (KRAFTSTOFF: Momentanverbrauch)
        self.side_label = None
        if side:
            row = BoxLayout(orientation="horizontal")
            # Unter dem Hauptwert eine zweite Zeile gleicher Groesse (KRAFTSTOFF: Liter, Nutzerwunsch
            # 04.11.); die Einheit des Zweitwerts steht mittig auf ihrer Hoehe.
            self.sub_label = Label(text="", font_size="52sp", color=TEXT, bold=True,
                                   size_hint_y=None, height=0, halign="left")
            self.sub_label.bind(width=lambda w, width: setattr(w, "text_size", (width, None)))
            self.value_label.size_hint_y = None
            main = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
            main.add_widget(self.value_label)
            main.add_widget(self.sub_label)
            main_anchor = AnchorLayout(anchor_x="left", anchor_y="center")
            main_anchor.add_widget(main)
            row.add_widget(main_anchor)
            # Zweitwert in Hauptwert-Groesse, Einheit klein mittig darunter.
            # Spaltenbreite = Textbreite, den Rest bekommt der Hauptwert.
            self.side_label = Label(text="", font_size="52sp", color=TEXT, bold=True,
                                    size_hint_y=None, height=0)
            self.side_unit_label = Label(text="", font_size="20sp", color=TEXT_DIM, bold=True,
                                         size_hint_y=None, height=0)
            col = BoxLayout(orientation="vertical", size_hint=(None, None), size=(0, 0))
            for w in (self.side_label, self.side_unit_label):
                col.add_widget(w)
            anchor = AnchorLayout(anchor_x="right", anchor_y="center", size_hint_x=None, width=0)
            anchor.add_widget(col)

            def fit(*_args):
                value_w, side_h = self.side_label.texture_size
                unit_w, unit_h = self.side_unit_label.texture_size
                # Je Zeile die hoehere Seite, eine Seite darf leer sein - so stehen beide Zeilen links und rechts gleich
                value_h = max(side_h, self.value_label.texture_size[1])
                line_h = max(unit_h, self.sub_label.texture_size[1])
                self.side_label.height = self.value_label.height = value_h
                main.height = value_h + line_h
                self.side_unit_label.height = self.sub_label.height = line_h
                col.size = (max(value_w, unit_w), value_h + line_h)
                anchor.width = col.width
            self.side_label.bind(texture_size=fit)
            self.side_unit_label.bind(texture_size=fit)
            self.sub_label.bind(texture_size=fit)
            self.value_label.bind(texture_size=fit)
            row.add_widget(anchor)
            self.add_widget(row)
        else:
            self.add_widget(self.value_label)
        self.bar = None
        if bar_color is not None:
            self.bar = FillBar(color=bar_color, size_hint_y=None, height=8)
            self.add_widget(self.bar)

    def set_value(self, value, color=TEXT):
        if value is None:
            self.value_label.text = "–"
            self.value_label.color = TEXT_DIM
            if self.bar is not None:
                self.bar.frac = 0.0
            return
        self.value_label.text = self.value_fmt.format(value) + self.unit
        self.value_label.color = color
        if self.bar is not None:
            self.bar.frac = max(0.0, min(1.0, value / self.bar_max))

    def set_side(self, text, unit=""):
        self.side_label.text = text
        self.side_unit_label.text = unit


class FillBar(Widget):
    def __init__(self, color=GREEN, **kwargs):
        super().__init__(**kwargs)
        self.color = color
        self._frac = 0.0
        with self.canvas:
            Color(1, 1, 1, 0.08)
            self._track = Rectangle(pos=self.pos, size=self.size)
            Color(*self.color)
            self._fill = Rectangle(pos=self.pos, size=(0, self.height))
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_args):
        self._track.pos = self.pos
        self._track.size = self.size
        self._fill.pos = self.pos
        self._fill.size = (self.width * self._frac, self.height)

    # Plain Python-Property statt Kivy-NumericProperty: es gibt keine externen
    # Bindings auf frac, ein simples Redraw-on-set reicht.
    @property
    def frac(self):
        return self._frac

    @frac.setter
    def frac(self, value):
        if value == self._frac:
            return
        self._frac = value
        self._redraw()


class _HDivider(Widget):
    """Feste horizontale Trennlinie (SPEED-Trenner unter der km/h-Einheit) -
    Breite kommt von aussen (an "188" bei der Hero-Schriftgroesse gemessen),
    keine eigene Logik noetig."""

    def __init__(self, color, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            Color(*color)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_args):
        self._rect.pos = self.pos
        self._rect.size = self.size


class ShiftLightRow(BoxLayout):
    """LED-Kette, faerbt sich von unten (Basis) ueber Gelb/Orange bis Rot je
    nach Drehzahl - Nachfolger von ShiftLightBar in status_gui.py, hier als
    horizontale Punktreihe wie in der Design-Vorlage."""

    # Ausgefuellt auf die volle Zeilenhoehe (kein "SHIFT LIGHTS"-Schriftzug
    # mehr, der Platz darunter fraass) - Breite bleibt unter der Bildschirm-
    # breite, damit die Punkte rund bleiben (feste size=(DOT_SIZE, DOT_SIZE),
    # kein Stretching).
    DOT_SIZE = 104
    DOT_GAP = 8

    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        anchor = AnchorLayout(anchor_x="center", anchor_y="center")
        row_width = DRIVE_SHIFTLIGHT_N * self.DOT_SIZE + (DRIVE_SHIFTLIGHT_N - 1) * self.DOT_GAP
        dots_row = BoxLayout(orientation="horizontal", spacing=self.DOT_GAP, size_hint=(None, None),
                              size=(row_width, self.DOT_SIZE))
        self.dots = []
        for i in range(DRIVE_SHIFTLIGHT_N):
            dot = LedDot(size_hint=(None, None), size=(self.DOT_SIZE, self.DOT_SIZE))
            dots_row.add_widget(dot)
            self.dots.append(dot)
        anchor.add_widget(dots_row)
        self.add_widget(anchor)

    def update(self, rpm, limiter_active=False):
        if limiter_active:
            on = _blink_on()
            for dot in self.dots:
                dot.set_lit(on, BLUE)
            return
        span = DRIVE_RPM_MAX - DRIVE_SHIFTLIGHT_MIN
        step = span / DRIVE_SHIFTLIGHT_N
        frac = 0.0 if rpm is None else max(0.0, min(1.0, (rpm - DRIVE_SHIFTLIGHT_MIN) / span))
        lit = round(frac * DRIVE_SHIFTLIGHT_N)
        for i, dot in enumerate(self.dots):
            lo = DRIVE_SHIFTLIGHT_MIN + i * step
            color = _rpm_zone_color_range(lo, lo + step)
            dot.set_lit(i < lit, color)


class LedDot(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.lit = False
        self.color = GREEN
        with self.canvas:
            self._color_instr = Color(*_darken(self.color))
            self._circle = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_args):
        self._circle.pos = self.pos
        self._circle.size = self.size

    def set_lit(self, lit, color):
        if lit == self.lit and color == self.color:
            return
        self.lit, self.color = lit, color
        # Unlit-Punkte in der abgedunkelten eigenen Zonenfarbe statt
        # festem Grau - gleiches Prinzip wie beim RPM-Balken (_darken()).
        # Nur die Farbe umsetzen statt die Canvas neu aufzubauen.
        self._color_instr.rgba = color if lit else _darken(color)


class RpmBar(Panel):
    """Horizontale Segment-Leiste statt Bogen (RpmArcGauge-Nachfolger) - passend
    zur Design-Vorlage. Zonen: <7000 weiss, 7000-7400 gelb, 7400-7500 orange,
    7500-8000 rot (vom Nutzer 2026-09-16 bestaetigtes Schema)."""

    N_SEGMENTS = 60

    LEFT_COL_WIDTH = 230

    def __init__(self, **kwargs):
        super().__init__(padding=(20, 10), spacing=4, **kwargs)

        scale_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=26)
        scale_row.add_widget(Widget(size_hint_x=None, width=self.LEFT_COL_WIDTH))
        scale_row.add_widget(_RpmScaleRow())
        self.add_widget(scale_row)

        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=84)
        left = BoxLayout(orientation="vertical", size_hint_x=None, width=self.LEFT_COL_WIDTH)
        self.rpm_value = Label(text="0", font_size="64sp", bold=True, color=TEXT, halign="left")
        self.rpm_value.bind(size=lambda w, s: setattr(w, "text_size", s))
        left.add_widget(Label(text="RPM", font_size="16sp", color=TEXT_DIM, size_hint_y=None,
                               height=20, halign="left"))
        left.add_widget(self.rpm_value)
        top.add_widget(left)
        self.bar_widget = _RpmBarCanvas(self.N_SEGMENTS)
        top.add_widget(self.bar_widget)
        self.add_widget(top)

    def update(self, rpm, dt=None):
        self.rpm_value.text = "-" if rpm is None else f"{rpm:.0f}"
        self.rpm_value.color = _rpm_zone_color(rpm)
        self.bar_widget.update(rpm, dt)


class _RpmBarCanvas(Widget):
    """Segmente werden einmal angelegt; update() setzt nur die Farben der Segmente um,
    die ihren Zustand wechseln. Vorher wurde die Canvas mit allen 60 Rechtecken in jedem
    Frame (30 Hz) geloescht und neu aufgebaut, auch bei unveraenderter Drehzahl."""

    GAP = 4

    def __init__(self, n_segments, **kwargs):
        super().__init__(**kwargs)
        self.n_segments = n_segments
        self.rpm = 0
        self.lit_n = 0
        self._glow = {}  # Segment -> aktuelle Nachglimm-Helligkeit (DARK_FACTOR..RPM_GLOW_START)
        self._zone_colors = [_rpm_zone_color((i / n_segments) * DRIVE_RPM_MAX)
                             for i in range(n_segments)]
        self._colors = []
        self._rects = []
        with self.canvas:
            for zone_color in self._zone_colors:
                self._colors.append(Color(*_darken(zone_color)))
                self._rects.append(Rectangle(pos=self.pos, size=(0, 0)))
        self.bind(pos=self._layout, size=self._layout)

    def update(self, rpm, dt=None):
        dt = 1.0 / DRIVE_REFRESH_HZ if dt is None else dt
        self.rpm = rpm or 0
        lit_frac = max(0.0, min(1.0, self.rpm / DRIVE_RPM_MAX))
        lit_n = round(lit_frac * self.n_segments)
        if lit_n == self.lit_n and not self._glow:
            return
        for i in list(self._glow):
            self._glow[i] -= dt / RPM_GLOW_S * (RPM_GLOW_START - DARK_FACTOR)
        for i in range(lit_n, self.lit_n):       # gerade erloschen
            self._glow[i] = RPM_GLOW_START
        for i in range(self.lit_n, lit_n):       # (wieder) an
            self._glow.pop(i, None)
            self._colors[i].rgba = self._zone_colors[i]
        for i, glow in list(self._glow.items()):
            if glow <= DARK_FACTOR:
                del self._glow[i]
            self._colors[i].rgba = _darken(self._zone_colors[i], max(glow, DARK_FACTOR))
        self.lit_n = lit_n

    def _layout(self, *_args):
        seg_w = max(0.0, (self.width - self.GAP * (self.n_segments - 1)) / self.n_segments)
        for i, rect in enumerate(self._rects):
            rect.pos = (self.x + i * (seg_w + self.GAP), self.y)
            rect.size = (seg_w, self.height)


class _RpmScaleRow(FloatLayout):
    """Zahlenskala ueber dem Drehzahlbalken (0-8, x1000) wie in der
    Design-Vorlage - reine Beschriftung, keine eigene Logik. Faerbt sich wie
    der Balken selbst (weiss bis gelbe Zone, dann Zonenfarbe)."""

    MARKS = [0, 1, 2, 3, 4, 5, 6, 7, 8]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        for v in self.MARKS:
            rpm = v * 1000
            color = _rpm_zone_color(rpm) if rpm >= DRIVE_RPM_YELLOW else TEXT_DIM
            frac = min(max(rpm / DRIVE_RPM_MAX, 0.015), 0.985)
            self.add_widget(Label(text=f"{v:g}", font_size="20sp", bold=True, color=color,
                                   size_hint=(None, None), size=(60, 26),
                                   pos_hint={"center_x": frac, "top": 1.0}))


# Blinker (Nutzerwunsch 04.11.): 0x09A Turn ist der Lampenzustand selbst, er geht im Takt der Blinker
# an und aus (0,35 s/0,35 s, 12 Frames/s, Log 2026-09-12_120952) - das Dash spiegelt ihn nur, ohne
# eigenen Takt. "LR" = Warnblinker/Notbremssignal.
TURN_CAN_ID, TURN_SIGNAL = 154, "Turn"
TURN_STALE_S = 0.5
# Leuchten als Bild-Overlays auf der Zeichnung (784x1326, Nase oben, y nach unten). Aus Vogelperspektive
# (Hinweis des Nutzers 04.11.): von oben sieht man nur die Oberkante des Glases als leuchtenden Saum an der
# Karosseriekante und den Lichtschein, der in Abstrahlrichtung vor/hinter/neben das Auto faellt - nie auf
# Haube oder Kofferraum (Schein in PhotoCraft per Auswahl "aussen" auf die Flaeche ausserhalb der Karosserie
# begrenzt). Gruppe -> (Datei, linke obere Ecke in Zeichnungspixeln). Beide Seiten einzeln gemalt, nicht
# gespiegelt: die Zeichnung ist nicht symmetrisch (rechts Front 2-4 px hoeher, Seitenblinker-Oval 4 px hoeher),
# gespiegelt sass der rechte Blinker neben der Kante (Nutzer 04.11.).
CAR_PNG_W, CAR_PNG_H = 784, 1326
# Gemalt auf einer Leinwand mit 60 px Rand, damit der Schein vor Nase und Heck nicht abgeschnitten ist; die Ecke
# darf darum negativ sein.
LAMP_SPRITES = {
    "front": ("front.png", (63, -37)),
    "drl": ("drl.png", (148, -15)),
    "rear": ("rear.png", (129, 1227)),
    "turn_L": ("turn_left.png", (36, 33)),
    "turn_R": ("turn_right.png", (529, 30)),
    "tcs": ("tcs.png", (73, 862)),  # Schein um die Hinterraeder bei Traktionseingriff
    "slip": ("slip.png", (73, 862)),  # dasselbe gelb: Schlupf ohne Eingriff
}
# Traktionskontrolle (Nutzerwunsch 04.11.): 0x211 Bit 40 TCS_Active_maybe, seit 26.09. bekannt, bis 04.11. 53 Eingriffe
# (0,02-1,6 s, meist 5-9 km/h Hinterachs-Vorsprung). Kurze Pulse werden gehalten, sonst sieht man sie nicht.
TCS_CAN_ID, TCS_SIGNAL = ABS_CAN_ID, "TCS_Active_maybe"
TCS_HOLD_S = 1.0
# Schlupf ohne Eingriff (Nutzerwunsch 04.11.): Hinterachse > SLIP_MIN_KMH vor der Vorderachse fuer SLIP_MIN_S, gelb
# statt orange. 0x215: 1 = VL, 2 = VR, 3 = HL, 4 = HR (aus der Kurvengeometrie: links aussen schneller, vorn mehr
# als hinten). Hinten/vorn geradeaus 1,0001-1,0029 in allen Logs, darum fester Faktor statt Lernen. In den Logs
# 29 solcher Ereignisse ohne Eingriff (meist Anfahren/Volllast geradeaus), 15 mit.
WHEEL_SPEED_CAN_ID = 533
SLIP_REAR_FRONT_RATIO = 1.001
SLIP_MIN_KMH = 3.0
SLIP_MIN_VF_KMH = 10.0
SLIP_MIN_S = 0.3


def rear_slip_kmh(wheels):
    """[VL, VR, HL, HR] km/h -> Vorsprung der Hinterachse in km/h, None ohne vollstaendige Werte."""
    if len(wheels) != 4 or not all(isinstance(w, (int, float)) for w in wheels):
        return None
    vf = (wheels[0] + wheels[1]) / 2
    if vf < SLIP_MIN_VF_KMH:
        return None
    return (wheels[2] + wheels[3]) / 2 - SLIP_REAR_FRONT_RATIO * vf
POSITION_LEVEL = 0.5  # Tagfahrlicht als Standlicht gedimmt
BEAM_ORIGIN_LEFT = (176, 80)  # Frontkante vor dem Projektor
# (Textur, Laenge in Autolaengen, Breite relativ zum Texturverhaeltnis, Ursprung in der Textur als
# Anteil von links/unten). Abblendlicht kurz und breit gefaechert, Fernlicht lang.
BEAMS = {"low": ("headlight_beam_low.png", 0.27, 1.7, (0.5, 2 / 600)),
         "high": ("headlight_beam_high.png", 0.29, 1.5, (0.5, 2 / 900))}
# Mitlenkende Vorderraeder (Nutzerwunsch 04.11.): Reifen 195/50 R16 (64 x 197 Zeichnungspixel bei 0,328 px/mm),
# Achsen an der breitesten Stelle der Kotfluegel, Spur 1495/1505 mm. Geradeaus liegen sie 26 px unter der
# Karosseriekante und waeren erst ab ~16 Grad Radeinschlag (~255 Grad Lenkrad) zu sehen. Darum: verdeckter Teil
# gedaempft "durch" die Karosserie (wie verdeckte Kanten einer technischen Zeichnung), herausragender Teil voll,
# Einschlag ueberhoeht. Lenkrad 0x082, positiv = links (gegen den Blinker geprueft: L +117..+432, R -99..-185).
WHEELS = (((146, 285), True), ((637, 285), True), ((145, 1000), False), ((638, 1000), False))  # (Mitte, lenkt?)
STEER_CAN_ID, STEER_SIGNAL = 130, "Steering_Wheel_Absolute_Angle"
STEER_RATIO = 15.5      # Lenkuebersetzung ND (Lenkrad- zu Radwinkel), Stellschraube
STEER_VIS_GAIN = 3.0    # Ueberhoehung in der Zeichnung
STEER_VIS_MAX = 40.0    # Grad, damit voller Einschlag nicht absurd aussieht
WHEEL_XRAY_ALPHA = 0.3  # verdeckter Teil


def wheel_angle(steering_deg):
    """Lenkradwinkel (Grad, links positiv) -> angezeigter Radwinkel (Grad, Kivy: gegen den Uhrzeigersinn)."""
    if not isinstance(steering_deg, (int, float)):
        return 0.0
    return max(-STEER_VIS_MAX, min(STEER_VIS_MAX, steering_deg / STEER_RATIO * STEER_VIS_GAIN))


HEADLIGHT_SIGNAL = "Headlight"  # 0x09A: 0 Off, 1 Tagfahrlicht, 2 TNS, 3 Abblend, 12 Fern, 9 Lichthupe am Tag
HEADLIGHT_NAMES = {"Off": 0, "TNS": 2, "TNS_Lo": 3, "Hi": 12}
BRAKE_LIGHT_CAN_ID, BRAKE_LIGHT_SIGNAL = 359, "BrakeSwitch_PCM"  # 0x167, ~50 Hz; 0x43E BrakeLamp nur ~2 Hz
TAIL_LEVEL = 0.5  # Ruecklicht gedimmt, Bremse voll


def light_state(headlight, brake):
    """-> {Gruppe: Helligkeit 0..1} fuer Scheinwerfer, Tagfahrlicht, Ruecklampen und Kegel aus 0x09A
    Headlight und Bremsschalter. In den Logs: 1 mittags (Tagfahrlicht), 3 morgens/abends, 12 kurz (Fernlicht),
    9 = Lichthupe am Tag."""
    raw = HEADLIGHT_NAMES.get(headlight, headlight)
    raw = int(raw) if isinstance(raw, (int, float)) else 0
    high = bool(raw & 8)
    low = raw & 3 == 3 or high
    tail = bool(raw & 2) or high
    drl = raw == 1 or (raw & 1 and not raw & 2)  # 1 und 9 (Lichthupe am Tag)
    return {"front": 1.0 if low else 0.0,
            "drl": 1.0 if drl else (POSITION_LEVEL if tail else 0.0),
            "rear": 1.0 if brake else (TAIL_LEVEL if tail else 0.0),
            "low": 1.0 if low else 0.0, "high": 1.0 if high else 0.0}


def turn_sides(value):
    """0x09A Turn (Text oder Rohwert) -> (links an, rechts an)."""
    return value in ("L", "LR", 1, 3), value in ("R", "LR", 2, 3)


class TpmsCarView(Panel):
    """Reifendruck/-temperatur an einer Auto-Draufsicht - PNG-Asset
    (mx5_top_view.png, vom Nutzer als Gemini-Grafik geliefert: weisse
    Linienzeichnung auf transparentem Grund, Nase schon oben) statt
    selbstgezeichneter Vektor-Silhouette. Nachfolger von TpmsMiniGrid."""

    NOMINAL_LOW, NOMINAL_HIGH = 2.0, 2.3

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.title_label = Label(text="TPMS", font_size="36sp", color=TEXT_DIM, bold=True,
                                  size_hint_y=None, height=52)
        self.add_widget(self.title_label)
        body = FloatLayout()
        self.add_widget(body)
        # Kleiner als vorher (0.4->0.3), damit bei den jetzt doppelt so
        # breiten Eckkacheln kein Textüberlapp mit der Silhouette entsteht -
        # dafür jetzt wirklich mittig (center_y war 0.44, leicht nach unten
        # versetzt).
        # mipmap=True gg. Kanten-Flimmern/Treppcheneffekt beim Herunterskalieren
        # der 784x1326-PNG auf die kleine Kachelgroesse - Kivys Default-Texturfilter
        # ohne Mipmaps sieht bei einer duennen Linienzeichnung wie dieser sichtbar
        # unruhig/unsauber aus (vom Nutzer 2026-09-20 bemaengelt).
        # Lichtkegel duerfen ueber "TPMS" strahlen (Nutzer 04.11.), das Auto bleibt dafuer gross und mittig.
        self._car = Image(source=CAR_TOP_VIEW_PNG, allow_stretch=True, keep_ratio=True,
                           mipmap=True, color=CAR_LINE, size_hint=(0.3, 0.92),
                           pos_hint={"center_x": 0.5, "center_y": 0.5})
        body.add_widget(self._car)
        # Leuchten ueber, Kegel unter der Zeichnung; Gruppen ein/aus bzw. gedimmt ueber das Alpha ihrer Color.
        self._lamp_colors = {}  # Gruppe -> [(Color, volles Alpha)]
        self._lamp_rects = []   # (Rectangle, linke obere Ecke in Zeichnungspixeln)
        self._beams = {}        # "low"/"high" -> (Color, [Rectangle links, rechts])
        with self._car.canvas.before:
            for name, (path, *_rest) in BEAMS.items():
                texture = CoreImage(os.path.join(LAMP_DIR, path), mipmap=True).texture
                color = Color(1, 1, 1, 0)
                self._beams[name] = (color, [Rectangle(texture=texture), Rectangle(texture=texture)])
            # Reifen voll, darueber die Karosserieflaeche in Kachelfarbe (verdeckt sie), darueber gedaempft nochmal
            tire = CoreImage(os.path.join(LAMP_DIR, "tire.png"), mipmap=True).texture
            self._wheels = []  # (Rotate, Rectangle, Mitte in Zeichnungspixeln, lenkt?)
            for xray in (False, True):
                if xray:
                    Color(*CARD_BG)
                    self._body_fill = Rectangle(texture=CoreImage(os.path.join(LAMP_DIR, "body.png")).texture)
                Color(1, 1, 1, WHEEL_XRAY_ALPHA if xray else 1.0)
                for center, steers in WHEELS:
                    PushMatrix()
                    rotate = Rotate(angle=0, origin=(0, 0))
                    self._wheels.append((rotate, Rectangle(texture=tire), center, steers))
                    PopMatrix()
        with self._car.canvas.after:
            for group, (path, corner) in LAMP_SPRITES.items():
                self._lamp_colors[group] = [(Color(1, 1, 1, 0), 1.0)]
                rect = Rectangle(texture=CoreImage(os.path.join(LAMP_DIR, path), mipmap=True).texture)
                self._lamp_rects.append((rect, corner))
        self._lamp_geometry = None  # (pos, Bildgroesse) der letzten Platzierung
        self.corner_labels = {}
        # (Eckenschluessel, links?, oben?) - Positionierung ueber pos_hint x/right + top,
        # halign ueber text_size=size erzwungen (sonst zentriert Kivy trotz halign).
        # Unten ueber "y" (Abstand von unten) statt "top" verankert - robust
        # gegen die jetzt groessere Kachelhoehe, "top" haette sie nach unten
        # aus dem Panel herausragen lassen.
        specs = [("VL", True, True), ("VR", False, True), ("HL", True, False), ("HR", False, False)]
        for key, left, top in specs:
            pos_hint = {"top": 0.98} if top else {"y": 0.02}
            pos_hint["x" if left else "right"] = 0.02 if left else 0.98
            halign = "left" if left else "right"
            col = BoxLayout(orientation="vertical", size_hint=(None, None), size=(300, 176),
                             pos_hint=pos_hint)
            head = Label(text=key, font_size="32sp", color=TEXT_DIM, halign=halign,
                         size_hint_y=None, height=40)
            val = Label(text="– bar", font_size="64sp", bold=True, color=TEXT, halign=halign,
                        size_hint_y=None, height=84)
            temp = Label(text="–°C", font_size="34sp", color=TEXT_DIM, halign=halign,
                         size_hint_y=None, height=52)
            for lbl in (head, val, temp):
                lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            col.add_widget(head)
            col.add_widget(val)
            col.add_widget(temp)
            body.add_widget(col)
            self.corner_labels[key] = (val, temp)

    def _place_lamps(self):
        # Bei jedem Setzen statt per bind(pos=...): das Binding feuerte nur vor dem endgueltigen
        # Layout, die Lampen lagen dann ~450 px zu tief (Vorschau 04.11.).
        geometry = (tuple(self._car.center), tuple(self._car.norm_image_size))
        if geometry == self._lamp_geometry:
            return
        self._lamp_geometry = geometry
        w, h = self._car.norm_image_size
        scale = w / CAR_PNG_W
        x0, y0 = self._car.center_x - w / 2, self._car.center_y - h / 2

        def to_px(x, y):
            return x0 + x * scale, y0 + (CAR_PNG_H - y) * scale

        for rect, (left, top) in self._lamp_rects:
            tw, th = rect.texture.size
            px, py = to_px(left, top + th)  # Kivy: Ursprung unten links
            rect.pos, rect.size = (px, py), (tw * scale, th * scale)
        self._body_fill.pos, self._body_fill.size = (x0, y0), (w, h)
        for rotate, rect, center, _steers in self._wheels:
            cx, cy = to_px(*center)
            tw, th = rect.texture.size
            rect.size = (tw * scale, th * scale)
            rect.pos = (cx - rect.size[0] / 2, cy - rect.size[1] / 2)
            rotate.origin = (cx, cy)
        # Kegel: beide Scheinwerfer gleich (Abblendlicht ist nicht spiegelsymmetrisch, sondern fuer
        # Rechtsverkehr rechts laenger), Laenge relativ zur Autolaenge auf dem Bildschirm.
        for name, (_path, length, widen, (ox, oy)) in BEAMS.items():
            rects = self._beams[name][1]
            tex_w, tex_h = rects[0].texture.size
            bh = length * h
            bw = bh * tex_w / tex_h * widen
            for rect, x in zip(rects, (BEAM_ORIGIN_LEFT[0], CAR_PNG_W - BEAM_ORIGIN_LEFT[0])):
                px, py = to_px(x, BEAM_ORIGIN_LEFT[1])
                rect.pos, rect.size = (px - ox * bw, py - oy * bh), (bw, bh)

    def set_lamps(self, levels):
        """{Gruppe: 0..1} fuer front/drl/rear/turn_L/turn_R/low/high; fehlende Gruppen bleiben."""
        self._place_lamps()
        for group, level in levels.items():
            if group in self._beams:
                self._beams[group][0].a = level
            else:
                for color, alpha in self._lamp_colors[group]:
                    color.a = alpha * level

    def set_steering(self, steering_deg):
        self._place_lamps()
        angle = wheel_angle(steering_deg)
        for rotate, _rect, _center, steers in self._wheels:
            if steers:
                rotate.angle = angle

    def set_turn(self, left, right):
        self.set_lamps({"turn_L": 1.0 if left else 0.0, "turn_R": 1.0 if right else 0.0})

    def set_corner(self, key, pressure, temp):
        val_label, temp_label = self.corner_labels[key]
        if pressure is None:
            val_label.text = "– bar"
            val_label.color = TEXT_DIM
        else:
            val_label.text = f"{pressure:.2f} bar"
            val_label.color = GOOD if self.NOMINAL_LOW <= pressure <= self.NOMINAL_HIGH else WARN
        temp_label.text = "–°C" if temp is None else f"{temp:.0f}°C"


class StatusBar(BoxLayout):
    """Fusszeile: CAN-Framerate/DBC-Status/GPS-Status/Log-Status+Timer/Uhr."""

    def __init__(self, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=40,
                          padding=(20, 0), spacing=24, **kwargs)
        self.can_label = self._make_label()
        self.dbc_label = self._make_label()
        self.gps_label = self._make_label()
        self.ntp_label = self._make_label()
        self.log_label = self._make_label()
        self.clock_label = self._make_label()
        for w in (self.can_label, self.dbc_label, self.gps_label, self.ntp_label):
            self.add_widget(w)
        self.add_widget(Widget())  # Spacer
        self.add_widget(self.log_label)
        self.add_widget(self.clock_label)

    def _make_label(self):
        lbl = Label(text="", font_size="18sp", color=TEXT_DIM, size_hint_x=None, halign="left")
        lbl.bind(texture_size=lambda w, s: setattr(w, "width", s[0]))
        return lbl

    def update(self, snap):
        self.clock_label.text = datetime.datetime.now().strftime("%H:%M:%S")
        self.clock_label.color = TEXT
        if snap.get("source") == "editor":  # Werte aus dem Ideallinien-Editor, siehe can_backend.py
            self.can_label.text, self.can_label.color = "EDITOR-SIMULATION", WARN
            self.dbc_label.text = self.gps_label.text = self.ntp_label.text = ""
            t = snap.get("logging_elapsed")
            self.log_label.text = "" if t is None else f"RUNDE  {int(t) // 60}:{t % 60:04.1f}"
            self.log_label.color = TEXT
            return
        fps = snap.get("frames_per_sec", 0)
        self.can_label.text = f"CAN  {fps:.0f} Hz"
        self.can_label.color = GOOD if snap.get("can_up") else RED
        self.dbc_label.text = "DBC  OK" if snap.get("dbc_ok") else "DBC  FEHLT"
        self.dbc_label.color = GOOD if snap.get("dbc_ok") else RED
        self.gps_label.text, self.gps_label.color = gps_status(bool(snap.get("logging")))
        # logging_elapsed rechnet can_backend.py monoton (springt nicht mit, wenn NTP
        # waehrend der Fahrt die Uhr stellt); logging_since nur fuer aeltere Backends.
        elapsed = snap.get("logging_elapsed")
        since = snap.get("logging_since")
        if elapsed is None and since:
            elapsed = time.time() - since
        if snap.get("logging") and elapsed is not None:
            elapsed = max(0, int(elapsed))
            self.log_label.text = f"LOG  REC  {elapsed // 60:02d}:{elapsed % 60:02d}"
            self.log_label.color = RED
        else:
            self.log_label.text = "LOG  --"
            self.log_label.color = TEXT_DIM
        self.ntp_label.text, ok = clock_source()
        self.ntp_label.color = GOOD if ok else RED


# --- Drive-Screen (Renncockpit, Design-Vorlage 2026-09-16) --------------------------------

class DriveScreen(Screen):
    def __init__(self, client, **kwargs):
        super().__init__(**kwargs)
        self.client = client
        self.session_max_speed = 0.0
        self._fuel_smooth = None
        self._tcs_until = 0.0  # time.monotonic(), bis wann der Traktionseingriff angezeigt bleibt
        self._slip_since = None  # Beginn des laufenden Schlupfs
        self._slip_until = 0.0
        self._status_bar_due = 0.0

        # Oben knapper gepolstert als unten - macht Platz fuer die groessere
        # Fusszeile (StatusBar), ohne die proportionalen Kacheln zu stauchen.
        root = BoxLayout(orientation="vertical", spacing=8, padding=(14, 6, 14, 4))
        with root.canvas.before:
            Color(*BG)
            self._bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=lambda w, p: setattr(self._bg_rect, "pos", p),
                  size=lambda w, s: setattr(self._bg_rect, "size", s))
        self.add_widget(root)

        self.shiftlights = ShiftLightRow(size_hint_y=0.13)
        root.add_widget(self.shiftlights)

        mid = BoxLayout(orientation="horizontal", spacing=10, size_hint_y=0.42)
        root.add_widget(mid)

        speed_card = Panel(size_hint_x=0.22, padding=18, spacing=4)
        speed_card.add_widget(Label(text="SPEED", font_size="19sp", color=TEXT_DIM, bold=True,
                                     size_hint_y=None, height=26, halign="left"))
        # Kein text_size-Bind (wie bei gear_value) - Label zentriert die Textur
        # dann automatisch in der Box, statt linksbuendig zu kleben.
        self.speed_value = Label(text="0", font_size="205sp", bold=True, color=TEXT)
        speed_card.add_widget(self.speed_value)
        # Einheitsbeschriftung in derselben Groesse wie die TPMS-Reifendruck-
        # Anzeige (val-Label dort: 32sp) - fuer einheitliche Sekundaerschrift.
        speed_card.add_widget(Label(text="km/h", font_size="32sp", color=TEXT_DIM,
                                     size_hint_y=None, height=40, halign="left"))
        # Roter Trenner darunter, feste Breite wie "188" bei der Hero-Schrift-
        # groesse (nicht am aktuellen Wert orientiert - bleibt so konstant).
        divider_row = AnchorLayout(anchor_x="center", size_hint_y=None, height=10)
        divider_width = _measure_text_width("188", "205sp", bold=True)
        divider_row.add_widget(_HDivider(color=RED, size_hint=(None, None),
                                          size=(divider_width, 3)))
        speed_card.add_widget(divider_row)
        vmax_row = BoxLayout(size_hint_y=None, height=46)
        vmax_row.add_widget(Label(text="VMAX", font_size="32sp", color=TEXT_DIM, halign="left"))
        self.vmax_value = Label(text="0 km/h", font_size="35sp", color=TEXT, bold=True, halign="right")
        vmax_row.add_widget(self.vmax_value)
        speed_card.add_widget(vmax_row)
        mid.add_widget(speed_card)

        gear_card = Panel(size_hint_x=0.18, padding=18, spacing=2)
        gear_card.add_widget(Label(text="GEAR", font_size="19sp", color=RED, bold=True,
                                    size_hint_y=None, height=26, halign="left"))
        self.gear_value = Label(text="-", font_size="205sp", bold=True, color=TEXT)
        gear_card.add_widget(self.gear_value)
        # Hoehe (108) ist kein Zufallswert: gleicht die Fixhoehe unterhalb
        # des Werts an die der SPEED-Karte an (km/h+Trenner+VMAX-Zeile dort),
        # damit GEAR und SPEED auf derselben Hoehe zentriert sind.
        gear_card.add_widget(Label(text="MX-5", font_size="74sp", color=SILVER,
                                    font_name=MX5_LOGO_FONT,
                                    halign="center", size_hint_y=None, height=108))
        mid.add_widget(gear_card)

        stat_col = BoxLayout(orientation="vertical", spacing=8, size_hint_x=0.2)
        self.coolant_card = MetricCard("WASSER", unit="°C")
        self.oil_card = MetricCard("ÖLTEMP.", unit="°C")
        # Ladezustand (0x42B, %) rechtsbuendig neben der Spannung (Nutzerwunsch 22.11.)
        self.battery_card = MetricCard("BATTERIE", unit="V", value_fmt="{:.1f}", side=True)
        stat_col.add_widget(self.coolant_card)
        stat_col.add_widget(self.oil_card)
        stat_col.add_widget(self.battery_card)
        mid.add_widget(stat_col)

        self.tpms = TpmsCarView(size_hint_x=0.4)
        mid.add_widget(self.tpms)

        self.rpm_bar = RpmBar(size_hint_y=0.22)
        root.add_widget(self.rpm_bar)

        bottom = BoxLayout(orientation="horizontal", spacing=10, size_hint_y=0.23)
        self.gas_card = MetricCard("GASPEDAL", unit="%", bar_color=GREEN)
        self.brake_card = MetricCard("BREMSE", unit="%", bar_color=BLUE)
        # Kat-Temperatur (OBD 0x3C, alle 10 s) als zweite Zeile unter Lambda wie Liter beim Kraftstoff
        self.lambda_card = MetricCard("LAMBDA", value_fmt="{:.2f}", side=True)
        # Beschriftung der Kat-Zeile am unteren Rand, im Stil des Titels (Nutzerwunsch 22.11.)
        cat_title = Label(text="KATALYSATOR", font_size="18sp", color=TEXT_DIM, bold=True,
                          size_hint_y=None, height=26, halign="left", valign="middle")
        cat_title.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.lambda_card.add_widget(cat_title)
        self.iat_card = MetricCard("ANSAUGLUFT", unit="°C")
        self.load_card = MetricCard("MOTORLAST", unit="%", bar_color=ORANGE)
        self.fuel_card = MetricCard("KRAFTSTOFF", unit="%", bar_color=YELLOW, side=True)
        # Momentanverbrauch als zweiter Balken direkt ueber dem Tankbalken (index=1: vor dem letzten Kind)
        self.consumption_bar = FillBar(color=LIGHT_YELLOW, size_hint_y=None, height=8)
        self.fuel_card.add_widget(self.consumption_bar, index=1)
        for c in (self.gas_card, self.brake_card, self.lambda_card, self.iat_card,
                  self.load_card, self.fuel_card):
            bottom.add_widget(c)
        root.add_widget(bottom)

        self.status_bar = StatusBar()
        root.add_widget(self.status_bar)

    def get_rpm(self):
        return self.client.get(514, "EngineRPM")

    def on_pre_enter(self, *_args):
        # Neue Fahrt (Drive-Screen erscheint mit Zuendung an): Tankglaettung neu
        # starten - sonst kroch die Anzeige nach dem Tanken ~20 s lang vom alten
        # Fuellstand hoch, weil der Filter noch den Wert von vor dem Tankstopp hielt.
        self._fuel_smooth = None
        self._status_bar_due = 0.0

    def refresh(self, dt=None):
        """dt = Sekunden seit dem letzten Aufruf (kommt von Kivys Clock); ohne dt
        (Tests, Direktaufruf) wird ein Frame bei DRIVE_REFRESH_HZ angenommen."""
        dt = 1.0 / DRIVE_REFRESH_HZ if dt is None else dt
        c = self.client
        rpm = self.get_rpm()
        app = c.get(514, "APP_Accelerator_Pedal_Position")
        etc = c.get(OIL_RESPONSE_KEY, "_ThrottlePosition_pct_derived")
        limiter_active = _is_limiter_active(rpm, app, etc)
        self.shiftlights.update(rpm, limiter_active)
        self.rpm_bar.update(rpm, dt)

        speed = c.get(514, "VehicleSpeed")
        self.speed_value.text = "0" if speed is None else f"{speed:.0f}"
        snap = c.snapshot()
        self.session_max_speed = snap.get("session_max_speed", 0.0)
        self.vmax_value.text = f"{self.session_max_speed:.0f} km/h"

        clutch_raw = c.get(304, "Clutch_Pedal_Position_raw")
        gear = _gear_label(c.get(159, "ReverseGear_IC"), c.get(357, "MT_Gear_Select"),
                           c.get(253, "MT_Gear_Actual"), c.get(357, "MT_Gear_Position"),
                           clutch_raw, speed)
        if gear is not None:
            self.gear_value.text = gear
        self.gear_value.color = _clutch_gear_color(clutch_raw)

        self.coolant_card.set_value(c.get(COOLANT_TEMP_CAN_ID, "CoolantTemp"))
        self.oil_card.set_value(c.get(OIL_RESPONSE_KEY, "_OilTemp_derived", max_age=OIL_STALE_S))
        self.battery_card.set_value(
            c.get(138, "DCDC_Voltage"))  # Broadcast 0x08A statt PID 0x42 (26.09.)
        soc = c.get(SOC_CAN_ID, "BatterySOC")
        # 254 roh (127 %) = ungueltig, siehe DBC-Kommentar
        self.battery_card.set_side("" if soc is None or soc > 100 else f"{soc:.0f}%")

        for key, spec in (("VL", "Tire1"), ("VR", "Tire2"), ("HL", "Tire3"), ("HR", "Tire4")):
            p = c.get(TPMS_CAN_ID, f"{spec}_Pressure", max_age=TPMS_STALE_S)
            t = c.get(TPMS_CAN_ID, f"{spec}_Temp_maybe", max_age=TPMS_STALE_S)
            self.tpms.set_corner(key, p, t)
        self.tpms.set_turn(*turn_sides(c.get(TURN_CAN_ID, TURN_SIGNAL, max_age=TURN_STALE_S)))
        self.tpms.set_lamps(light_state(c.get(TURN_CAN_ID, HEADLIGHT_SIGNAL),
                                        c.get(BRAKE_LIGHT_CAN_ID, BRAKE_LIGHT_SIGNAL, max_age=TURN_STALE_S)))
        self.tpms.set_steering(c.get(STEER_CAN_ID, STEER_SIGNAL, max_age=TURN_STALE_S))
        now = time.monotonic()
        if c.get(TCS_CAN_ID, TCS_SIGNAL, max_age=TURN_STALE_S) == 1:
            self._tcs_until = now + TCS_HOLD_S
        slip = rear_slip_kmh([c.get(WHEEL_SPEED_CAN_ID, f"WheelSpeed_{i}", max_age=TURN_STALE_S) for i in (1, 2, 3, 4)])
        if slip is not None and slip > SLIP_MIN_KMH:
            self._slip_since = now if self._slip_since is None else self._slip_since
            if now - self._slip_since >= SLIP_MIN_S:
                self._slip_until = now + TCS_HOLD_S
        else:
            self._slip_since = None
        tcs = now < self._tcs_until  # Eingriff geht vor: orange statt gelb
        self.tpms.set_lamps({"tcs": 1.0 if tcs else 0.0, "slip": 1.0 if not tcs and now < self._slip_until else 0.0})

        cruise_active = _cruise_active(c.get(CRUISE_FLAG_CAN_ID, CRUISE_FLAG_SIGNAL),
                                      c.get(CRUISE_CAN_ID, CRUISE_SIGNAL))
        self.gas_card.set_value(*_gas_card_source(app, etc, cruise_active))
        self.brake_card.set_value(c.get(120, "_BrakePedalPercent_derived"))
        self.lambda_card.set_value(
            c.get(OIL_RESPONSE_KEY, "_LambdaCommanded_derived", max_age=LAMBDA_STALE_S))
        cat_c = c.get(OIL_RESPONSE_KEY, "_CatalystTemp_B1S1_C_derived", max_age=OIL_STALE_S)
        self.lambda_card.sub_label.text = "" if cat_c is None else f"{cat_c:.0f}°C"
        self.iat_card.set_value(c.get(IAT_CAN_ID, "IAT_Sensor_No1"))
        self.load_card.set_value(c.get(LOAD_CAN_ID, "ActualEnginePercentTorque"))
        fuel_liters = snap.get("fuel_liters")
        if snap.get("source") == "editor":
            self._fuel_smooth = None  # Tank wird nicht simuliert, auch keinen alten Stand zeigen
        if fuel_liters is not None:
            # Zaehlerwert: schon ruhig, keine Glaettung (sie wuerde nach dem Tanken nur nachlaufen).
            self._fuel_smooth = _fuel_pct_from_liters(fuel_liters)
        else:
            fuel_raw = c.get(FUEL_TANK_CAN_ID, "Fuel_Tank")
            # 0,0 = Init-Artefakt nach Zuendung an (wie FuelEstimator.on_sensor), wuerde die EMA bei 0 % starten
            fuel_pct = None if fuel_raw is None or fuel_raw <= 0 else _fuel_pct_from_liters(
                FUEL_SENSOR_L0 + FUEL_SENSOR_L_PER_RAW * fuel_raw)
            if fuel_pct is not None:
                self._fuel_smooth = fuel_pct if self._fuel_smooth is None else (
                    self._fuel_smooth
                    + _ema_alpha(dt, FUEL_SMOOTH_TAU_S) * (fuel_pct - self._fuel_smooth))
        self.fuel_card.set_value(self._fuel_smooth)
        if fuel_liters is None and self._fuel_smooth is not None:
            # ponytail: Geber-Ersatzweg rechnet aus den (bei 0 % gekappten) Prozent zurueck, unter 9,5 l steht dann 9,5
            fuel_liters = FUEL_ZERO_PCT_L + self._fuel_smooth / 100.0 * (FUEL_FULL_L - FUEL_ZERO_PCT_L)
        self.fuel_card.sub_label.text = "" if fuel_liters is None else f"{fuel_liters:.1f} l".replace(".", ",")
        # Fahrt l/100km, im Stand (Backend liefert dann kein l/100km) l/h wie der Bordcomputer.
        # Deckel 99,9: dreistellig wird neben "100%" zu eng
        l100 = c.get(COOLANT_TEMP_CAN_ID, "_FuelConsumption_l100km_derived")
        lh = c.get(COOLANT_TEMP_CAN_ID, "_FuelRate_lh_derived")
        value, unit = (l100, "l/100km") if l100 is not None else (lh, "l/h")
        if value is None:
            self.fuel_card.set_side("")
        else:
            self.fuel_card.set_side(f"{min(value, 99.9):.1f}".replace(".", ","), unit)
        lo, hi = CONSUMPTION_BAR_L100
        self.consumption_bar.frac = 0.0 if l100 is None else max(0.0, min(1.0, (l100 - lo) / (hi - lo)))

        self._status_bar_due -= dt
        if self._status_bar_due <= 0:
            self._status_bar_due = STATUS_BAR_REFRESH_S
            self.status_bar.update(snap)


# --- Status-/Testmodus-Screens (funktional gleichwertiger Port, kein Redesign) -------------

LIVE_SIGNALS = [
    ("Zündung", 80, "KeyState"), ("Anlasssperre", 80, "StarterInterLockSW"),
    ("Drehzahl", 514, "EngineRPM"), ("Gang (Actual)", 253, "MT_Gear_Actual"),
    ("Gang-Pos (roh)", 357, "MT_Gear_Position"), ("Gang-Wahl (N/InGear)", 357, "MT_Gear_Select"),
    ("Blinker", 154, "Turn"), ("Warnblinker", 145, "HAZ_SW"), ("Licht", 154, "Headlight"),
    ("Nebel hinten", 1086, "R_FOG_LAMP"), ("Wischer vorne", 145, "FrontWiper"),
    ("Kilometerstand", 1034, "C001_ODO"), ("Waschanlage", 145, "Washer"),
    ("Tür links", 1086, "DoorRight"), ("Tür rechts", 1086, "DoorLeft"),
    ("Kofferraum", 1086, "Trunk"), ("Parkbremse", 159, "Parking_Brake"),
    ("Rückwärtsgang", 159, "ReverseGear_IC"), ("Speed ABS (neu)", 535, "VehicleSpeed_ABS_raw"),
    ("Drehzahl 0x130 (neu)", 304, "EngineRPM_related_2"),
    ("Kupplung 0x166 (neu)", 358, "Clutch_Pedal_Position_related_2"),
    ("Gang-Anzeige (unsicher)", 1143, "GearDisplay_related_maybe"),
    ("Lenkwinkel 0x240 (neu)", 576, "SteeringAngle_related_2_maybe"),
]

CHECKLIST = [
    "Lenkrad: Linksanschlag halten", "Lenkrad: Rechtsanschlag halten", "Lenkrad: Geradeaus (Mitte)",
    "Blinker links", "Blinker rechts", "Warnblinker",
    "Licht: Standlicht", "Licht: Abblendlicht", "Licht: Fernlicht", "Licht: Aus",
    "Nebelschlussleuchte", "Wischer: Intervall", "Wischer: An (normal)", "Wischer: Schnell",
    "Waschanlage", "Tuer links: oeffnen", "Tuer links: schliessen",
    "Tuer rechts: oeffnen", "Tuer rechts: schliessen",
    "Kofferraum: oeffnen", "Kofferraum: schliessen",
    "Handbremse: anziehen", "Handbremse: loesen",
    "Rueckwaertsgang: rein", "Rueckwaertsgang: raus (Leerlauf)",
    "Kupplung: 0% (oben, eingekuppelt)", "Kupplung: ca. 25%", "Kupplung: ca. 50%",
    "Kupplung: ca. 75%", "Kupplung: 100% (durchgetreten)",
]


def _format_live_value(value):
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def new_actions_log_path():
    ts = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return os.path.join(LOG_DIR, f"actions-{ts}.log")


class LiveGrid(BoxLayout):
    """2-spaltige Signal-Tabelle - Nachfolger von LiveValuesPanel."""

    def __init__(self, client, **kwargs):
        super().__init__(orientation="horizontal", spacing=16, **kwargs)
        self.client = client
        self.rows = []
        half = (len(LIVE_SIGNALS) + 1) // 2
        for col_signals in (LIVE_SIGNALS[:half], LIVE_SIGNALS[half:]):
            col = BoxLayout(orientation="vertical", spacing=2)
            for label, can_id, signal in col_signals:
                row = BoxLayout(orientation="horizontal", size_hint_y=None, height=20)
                name_lbl = Label(text=label + ":", font_size="13sp", color=TEXT_DIM, halign="left")
                val_lbl = Label(text="–", font_size="13sp", color=TEXT, halign="right", bold=True)
                for lbl in (name_lbl, val_lbl):
                    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
                row.add_widget(name_lbl)
                row.add_widget(val_lbl)
                col.add_widget(row)
                self.rows.append((can_id, signal, val_lbl))
            self.add_widget(col)

    def refresh(self):
        for can_id, signal, val_lbl in self.rows:
            v = self.client.get(can_id, signal)
            val_lbl.text = "–" if v is None else _format_live_value(v)


PEDAL_GAUGES_STATUS = [
    {"label": "Gas", "can_id": 514, "signal": "APP_Accelerator_Pedal_Position", "unit": "%"},
    {"label": "Bremse", "can_id": 120, "signal": "_BrakePedalPercent_derived", "unit": "%"},
    {"label": "Kupplung", "can_id": 304, "signal": "Clutch_Pedal_Position_raw", "unit": "%",
     "transform": lambda v: v / 1.99},
    {"label": "Lenkwinkel", "can_id": 130, "signal": "Steering_Wheel_Absolute_Angle", "unit": "°"},
    {"label": "Speed", "can_id": 514, "signal": "VehicleSpeed", "unit": " km/h"},
]


class PedalRow(BoxLayout):
    def __init__(self, client, **kwargs):
        super().__init__(orientation="horizontal", spacing=10, size_hint_y=None, height=90, **kwargs)
        self.client = client
        self.cards = []
        for spec in PEDAL_GAUGES_STATUS:
            card = MetricCard(spec["label"], unit=spec["unit"])
            self.add_widget(card)
            self.cards.append((spec, card))

    def refresh(self):
        for spec, card in self.cards:
            v = self.client.get(spec["can_id"], spec["signal"])
            if v is not None and "transform" in spec:
                v = spec["transform"](v)
            card.set_value(v)


def sim_log_label(path, size):
    """candump-2026-11-04_080151.log.gz, 83e6 -> "04.11.2026  08:01:51   83 MB" (Listenzeile Sim-Auswahl)."""
    stamp = os.path.basename(path)[8:25]
    return f"{stamp[8:10]}.{stamp[5:7]}.{stamp[:4]}   {stamp[11:13]}:{stamp[13:15]}:{stamp[15:17]}   {size / 1e6:.0f} MB"


class SimController:
    """"Vcan-Simulation starten"-Knopf auf dem WARTE-AUF-CAN-BUS-Screen: baut
    vcan0 auf, spielt das ausgewaehlte (Standard: neueste) candump-Log komplett
    und in Schleife darauf ab (SIM_LOOP_SH) und setzt SIM_TRIGGER_PATH, das
    can_backend.py's run_decode_loop()/run_process_watch() dazu bringt, auf
    vcan0 umzuschalten und can_up/logging als aktiv zu melden."""

    def __init__(self):
        self.proc = None
        self.log_name = None
        # Start/Stopp laufen in Threads; ohne Sperre starteten zwei schnelle Tipps zwei canplayer (10.10.2026)
        self._lock = threading.Lock()

    @property
    def running(self):
        # Auch eine Sim, die ein frueheres Dash gestartet hat (Dash neu gestartet, canplayer lief weiter):
        # der Trigger existiert nur waehrend einer Sim. Sonst fehlte der BEENDEN-Knopf (22.11.2026).
        return (self.proc is not None and self.proc.poll() is None) or os.path.exists(SIM_TRIGGER_PATH)

    @staticmethod
    def _orphan_pgids():
        """Prozessgruppen fremder Sim-Schleifen: deren sh traegt SIM_TRIGGER_PATH als Argument."""
        needle = SIM_TRIGGER_PATH.encode()
        pgids = set()
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    if needle in f.read().split(b"\0"):
                        pgids.add(os.getpgid(int(pid)))
            except OSError:  # zwischendurch beendet
                pass
        pgids.discard(os.getpgid(0))  # nie die eigene Gruppe
        return pgids

    def start(self, log_path=None):
        with self._lock:
            return self._start(log_path)

    def _start(self, log_path):
        if self.running:
            return True, self.log_name
        if log_path is None:
            logs = self.list_logs()
            if not logs:
                return False, "kein Log gefunden"
            log_path = logs[0][0]
        try:
            for cmd in (["sudo", "modprobe", "vcan"],
                        ["sudo", "ip", "link", "add", "dev", "vcan0", "type", "vcan"],
                        ["sudo", "ip", "link", "set", "up", "vcan0"]):
                subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(SIM_TRIGGER_PATH, "w") as f:  # vor dem Start: Schleifenbedingung
                f.write(log_path)  # can_backend.py holt damit den Tank-Startstand aus dem Tankbuch
            # Eigene Prozessgruppe: stop() beendet sh, zcat und canplayer zusammen
            self.proc = subprocess.Popen(
                ["sh", "-c", SIM_LOOP_SH, "sh", SIM_TRIGGER_PATH, log_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.log_name = os.path.basename(log_path)
            return True, self.log_name
        except Exception as exc:
            return False, str(exc)

    def stop(self):
        with self._lock:
            self._stop()

    def _stop(self):
        orphans = self._orphan_pgids() if self.proc is None else set()
        try:
            os.remove(SIM_TRIGGER_PATH)
        except FileNotFoundError:
            pass
        for pgid in orphans:  # sh-Schleife, zcat und canplayer der fremden Sim zusammen
            try:
                os.killpg(pgid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if self.proc is not None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:  # schon weg, z.B. vom Backend beendet (can0 kam)
                pass
            self.proc = None
        subprocess.run(["sudo", "ip", "link", "delete", "vcan0"], check=False,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @staticmethod
    def list_logs():
        """-> [(Pfad, Bytes)], neuestes zuerst. Nach Name statt mtime: die mtimes alter No-RTC-Logs
        sind teils Tage daneben, die Namen stimmen seit der RTC (28.09.). Leere Stummel (50-Byte-gzip
        ohne Frames, z.B. 11.09.) fliegen raus - canplayer haette nichts abzuspielen.
        Auch ungepackte .log (06.11.2026): Pi nach der Fahrt gleich aus, der Packdienst kommt erst 10 min
        nach dem naechsten Boot - bis dahin fehlte die ganze letzte Fahrt. Gibt es beide, gewinnt die .gz."""
        logs = []
        paths = {p.removesuffix(".gz"): p for p in sorted(glob.glob(os.path.join(LOG_DIR, "candump-*.log*")))
                 if p.endswith((".log", ".log.gz"))}  # .log < .log.gz: die .gz ueberschreibt
        for path in (paths[k] for k in sorted(paths, reverse=True)):
            try:
                size = os.path.getsize(path)
            except OSError:  # zwischen glob und stat weggepackt/geloescht
                continue
            if size > 1000:
                logs.append((path, size))
        return logs


class StatusScreen(Screen):
    def __init__(self, client, on_start_test, plugins=(), on_open_plugin=None, **kwargs):
        super().__init__(**kwargs)
        self.client = client
        root = FloatLayout()
        with root.canvas.before:
            self._bg_color = Color(*BG)
            self._bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=lambda w, p: setattr(self._bg_rect, "pos", p),
                  size=lambda w, s: setattr(self._bg_rect, "size", s))
        self.add_widget(root)

        col = BoxLayout(orientation="vertical", spacing=14, padding=24,
                         size_hint=(1, 1))
        root.add_widget(col)

        self.state_label = Label(text="", font_size="46sp", bold=True, color=TEXT,
                                  halign="center", size_hint_y=0.32)
        col.add_widget(self.state_label)
        # Fehlertext aus dem Backend-Snapshot (z.B. "keine DBC gefunden", "CAN-Bus nicht
        # verfuegbar (...)") - wurde bisher nirgends angezeigt.
        self.error_label = Label(text="", font_size="16sp", color=TEXT,
                                  halign="center", size_hint_y=None, height=24)
        col.add_widget(self.error_label)

        self.test_button = Button(text="Testmodus starten", font_size="22sp",
                                   size_hint_y=None, height=56)
        self.test_button.bind(on_release=lambda *_: on_start_test())
        self._test_button_visible = False

        self.pedal_row = PedalRow(client)
        self.live_grid = LiveGrid(client, size_hint_y=0.34)
        self.tpms = TpmsCarView(size_hint_y=0.34)

        self._extras = BoxLayout(orientation="vertical", spacing=10, size_hint_y=None, height=0)
        col.add_widget(self._extras)

        # Nur sichtbar bei WARTE AUF CAN-BUS - Vcan-Simulation mit dem in der Liste gewaehlten Log
        # (Standard: neuestes), siehe SimController. 04.11.: Liste statt Spinner (Dropdown war zu klein
        # und schlecht lesbar), Knopf hoch statt flach-breit - beide fuellen den sonst leeren Bildschirm.
        self.sim = SimController()
        self._sim_logs = {}  # Listentext -> Pfad, neuestes zuerst
        self._sim_logs_at = 0.0  # time.monotonic() des letzten Einlesens
        self.sim_choice = None  # gewaehlter Listentext
        self._sim_rows = {}  # Listentext -> ToggleButton
        self.sim_list = GridLayout(cols=1, spacing=6, size_hint_y=None)
        self.sim_list.bind(minimum_height=self.sim_list.setter("height"))
        self.sim_scroll = ScrollView(size_hint_x=0.62, bar_width=14, scroll_type=["bars", "content"],
                                     bar_color=(*TEXT[:3], 0.7), bar_inactive_color=(*TEXT[:3], 0.35))
        self.sim_scroll.add_widget(self.sim_list)
        self.sim_button = Button(text="", font_size="30sp", bold=True, halign="center",
                                 background_normal="", background_color=SIM_BUTTON_BG)
        self.sim_button.bind(size=lambda b, s: setattr(b, "text_size", (s[0] - 30, None)))
        self.sim_button.bind(on_release=lambda *_: self._on_sim_button())
        self._set_sim_button_idle()
        # Rechte Spalte: Sim-Knopf, darunter die Plugin-Knoepfe - so reicht die Liste links bis unten.
        self._sim_right = BoxLayout(orientation="vertical", spacing=14, size_hint_x=0.38)
        self._sim_right.add_widget(self.sim_button)
        self._sim_area = BoxLayout(orientation="horizontal", spacing=16, size_hint_y=None, height=0)
        self._sim_button_visible = False
        col.add_widget(self._sim_area)

        # Ein Knopf je installiertem Plugin (siehe load_plugins), z.B. die ETS2-Anzeige. Bei sichtbarem
        # Sim-Bereich unter "Simulation starten" in der rechten Spalte, sonst in einer eigenen Zeile mit
        # derselben Aufteilung (0.62 frei | 0.38 Knoepfe) - siehe _place_plugin_buttons.
        self._plugin_buttons = None
        if plugins:
            self._plugin_buttons = BoxLayout(orientation="horizontal", spacing=16, size_hint_y=None, height=72)
            for name, title in plugins:
                btn = Button(text=title, font_size="26sp", bold=True, background_normal="",
                             background_color=CARD_BG)
                btn.bind(on_release=lambda _b, n=name: on_open_plugin(n))
                self._plugin_buttons.add_widget(btn)
            self._plugin_row = BoxLayout(orientation="horizontal", spacing=16, size_hint_y=None, height=72)
            self._plugin_row.add_widget(Widget(size_hint_x=0.62))
            self._plugin_slot = BoxLayout(size_hint_x=0.38)
            self._plugin_row.add_widget(self._plugin_slot)
            self._plugin_slot.add_widget(self._plugin_buttons)
            col.add_widget(self._plugin_row)

        self.clock_label = Label(text="", font_size="18sp", color=TEXT_DIM,
                                  size_hint_y=None, height=30)
        col.add_widget(self.clock_label)

    def _place_plugin_buttons(self, in_sim_column):
        if self._plugin_buttons is None:
            return
        self._plugin_buttons.parent.remove_widget(self._plugin_buttons)
        col = self._sim_area.parent
        if in_sim_column:
            self._sim_right.add_widget(self._plugin_buttons)
            col.remove_widget(self._plugin_row)
        else:
            self._plugin_slot.add_widget(self._plugin_buttons)
            col.add_widget(self._plugin_row, index=1)  # vor der Uhr (children sind umgekehrt)

    def set_logging_extras_visible(self, visible):
        self._extras.clear_widgets()
        self._extras.size_hint_y = 0.6 if visible else None  # leer kein Platzfresser (Sim-Liste braucht ihn)
        self._extras.height = 0
        if visible:
            self._extras.add_widget(self.test_button)
            self._extras.add_widget(self.pedal_row)
            self._extras.add_widget(self.live_grid)
            self._extras.add_widget(self.tpms)

    def _refresh_sim_logs(self):
        self._sim_logs_at = time.monotonic()
        old_newest = next(iter(self._sim_logs), None)
        self._sim_logs = {sim_log_label(p, size): p for p, size in SimController.list_logs()}
        rebuilt = list(self._sim_logs) != list(self._sim_rows)
        if rebuilt:  # baut die Liste neu, also nur bei Aenderung
            self.sim_list.clear_widgets()
            self._sim_rows = {}
            for label in self._sim_logs:
                row = ToggleButton(text=label, group="sim_log", allow_no_selection=False, font_size="24sp",
                                   size_hint_y=None, height=72, background_normal="", background_down="",
                                   background_color=CARD_BG)
                row.bind(state=lambda b, st: setattr(b, "background_color", BLUE if st == "down" else CARD_BG),
                         on_release=lambda b: self._select_sim_log(b.text))
                self.sim_list.add_widget(row)
                self._sim_rows[label] = row
        # Gerade gepackt (06.11.2026): gleiches Log, nur die MB-Zahl im Text ist kleiner - Auswahl mitnehmen
        if self.sim_choice is not None and self.sim_choice not in self._sim_logs:
            stamp = self.sim_choice.rsplit("   ", 1)[0]
            same = next((label for label in self._sim_logs if label.rsplit("   ", 1)[0] == stamp), None)
            if same is not None:
                old_newest = same if self.sim_choice == old_newest else old_newest
                self.sim_choice = same
        # Stand die Auswahl auf dem neuesten Log (Standard), folgt sie einem neu gepackten; eine bewusst
        # gewaehlte aeltere bleibt stehen.
        if self.sim_choice not in self._sim_logs or self.sim_choice == old_newest:
            self._select_sim_log(next(iter(self._sim_logs), None))
            if rebuilt:
                self.sim_scroll.scroll_y = 1  # neuestes oben in Sicht; sonst nie (Nutzer scrollt evtl.)
        elif rebuilt:
            self._select_sim_log(self.sim_choice)  # Markierung nach Neuaufbau wiederherstellen

    def _select_sim_log(self, label):
        self.sim_choice = label
        for text, row in self._sim_rows.items():
            row.state = "down" if text == label else "normal"

    def _set_sim_button_idle(self):
        self.sim_button.text = "SIMULATION\nSTARTEN"
        self.sim_button.background_color = SIM_BUTTON_BG

    def _on_sim_button(self):
        self.sim_button.disabled = True
        self.sim_scroll.disabled = True
        if self.sim.running:
            self.sim_button.text = "Simulation stoppt..."
            threading.Thread(target=self._stop_sim_thread, daemon=True).start()
        else:
            self.sim_button.text = "Simulation startet..."
            log_path = self._sim_logs.get(self.sim_choice)
            threading.Thread(target=self._start_sim_thread, args=(log_path,), daemon=True).start()

    def _start_sim_thread(self, log_path=None):
        ok, info = self.sim.start(log_path)
        Clock.schedule_once(lambda dt: self._on_sim_result(ok, info))

    def _stop_sim_thread(self):
        self.sim.stop()
        Clock.schedule_once(lambda dt: self._on_sim_result(True, None))

    def _on_sim_result(self, ok, info):
        self.sim_button.disabled = False
        self.sim_scroll.disabled = self.sim.running
        if self.sim.running:
            self.sim_button.text = f"SIMULATION\nSTOPPEN\n\n{info}"
            self.sim_button.background_color = RED
        elif ok:
            self._set_sim_button_idle()
        else:
            self.sim_button.text = f"Fehler: {info}"

    def refresh(self, snap):
        can_up = snap.get("can_up")
        logging = snap.get("logging")
        session_logger = snap.get("session_logger_running")
        backend_down = snap.get("backend_down", False)
        if backend_down and snap.get("backend_seen"):
            text, color = "FEHLER\nBACKEND ANTWORTET NICHT", (0.54, 0.11, 0.11, 1)
        elif backend_down:
            text, color = "WARTE AUF BACKEND", (0.17, 0.23, 0.33, 1)
        elif not can_up:
            text, color = "WARTE AUF CAN-BUS", (0.17, 0.23, 0.33, 1)
        elif logging:
            text, color = "LOGGING LÄUFT", (0.11, 0.48, 0.24, 1)
        elif session_logger:
            text, color = "BUS AKTIV\nWARTE AUF ZÜNDUNG", (0.66, 0.42, 0, 1)
        else:
            text, color = "FEHLER\nSERVICE NICHT AKTIV", (0.54, 0.11, 0.11, 1)
        self.state_label.text = text
        self._bg_color.rgba = color
        self.error_label.text = snap.get("error") or ""

        want_extras = logging
        if want_extras != self._test_button_visible:
            self._test_button_visible = want_extras
            self.set_logging_extras_visible(want_extras)
        if want_extras:
            self.pedal_row.refresh()
            self.live_grid.refresh()
            for key, spec in (("VL", "Tire1"), ("VR", "Tire2"), ("HL", "Tire3"), ("HR", "Tire4")):
                p = self.client.get(TPMS_CAN_ID, f"{spec}_Pressure", max_age=TPMS_STALE_S)
                t = self.client.get(TPMS_CAN_ID, f"{spec}_Temp_maybe", max_age=TPMS_STALE_S)
                self.tpms.set_corner(key, p, t)

        # Auch sichtbar, waehrend eine laufende Simulation den Bus als aktiv
        # meldet (can_up dann per Trigger erzwungen True) - sonst gibt es
        # keinen Weg mehr, sie ueber das GUI zu stoppen, sobald sie greift.
        # Ohne Backend ist eine Simulation sinnlos (niemand dekodiert sie).
        want_sim = (not can_up and not backend_down) or self.sim.running
        if want_sim != self._sim_button_visible:
            self._sim_button_visible = want_sim
            self._sim_area.clear_widgets()
            # Sichtbar nimmt der Bereich den freien Platz, versteckt keinen.
            self._sim_area.size_hint_y = 1 if want_sim else None
            self._sim_area.height = 0
            if want_sim:
                self._refresh_sim_logs()  # neue Logs seit dem letzten Mal (Fahrt dazwischen)
                self._sim_area.add_widget(self.sim_scroll)
                self._sim_area.add_widget(self._sim_right)
            self._place_plugin_buttons(want_sim)
        elif want_sim and not self.sim.running and time.monotonic() - self._sim_logs_at >= SIM_LOGS_REFRESH_S:
            self._refresh_sim_logs()
        self.clock_label.text = datetime.datetime.now().strftime("%H:%M:%S")


class TestModeScreen(Screen):
    """Fuehrt per Touch durch CHECKLIST, protokolliert Start/Ende jeder Aktion
    als Unix-Timestamp - Nachfolger von ChecklistGui."""

    def __init__(self, client, on_finish, **kwargs):
        super().__init__(**kwargs)
        self.client = client
        self.on_finish = on_finish
        self.index = 0
        self.step_start = None
        self.log_path = None
        self.history = []

        root = BoxLayout(orientation="vertical", spacing=10, padding=20)
        with root.canvas.before:
            Color(0.1, 0.1, 0.18, 1)
            self._bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=lambda w, p: setattr(self._bg_rect, "pos", p),
                  size=lambda w, s: setattr(self._bg_rect, "size", s))
        self.add_widget(root)

        self.progress_label = Label(text="", font_size="18sp", color=TEXT_DIM,
                                     size_hint_y=None, height=30)
        self.step_label = Label(text="", font_size="34sp", bold=True, color=TEXT, halign="center")
        self.step_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        root.add_widget(self.progress_label)
        root.add_widget(self.step_label)

        self.action_button = Button(text="Start", font_size="26sp", size_hint_y=None, height=90,
                                     background_color=GREEN)
        self.action_button.bind(on_release=lambda *_: self.on_action_button())
        root.add_widget(self.action_button)

        nav = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=None, height=60)
        back_btn = Button(text="< Zurück", font_size="16sp")
        back_btn.bind(on_release=lambda *_: self.go_back())
        skip_btn = Button(text="Überspringen", font_size="16sp")
        skip_btn.bind(on_release=lambda *_: self.skip_step())
        finish_btn = Button(text="Test beenden", font_size="16sp", background_color=RED)
        finish_btn.bind(on_release=lambda *_: self.finish())
        for b in (back_btn, skip_btn, finish_btn):
            nav.add_widget(b)
        root.add_widget(nav)

        self.history_label = Label(text="", font_size="14sp", color=GREEN, halign="left",
                                    size_hint_y=None, height=60)
        self.history_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        root.add_widget(self.history_label)

        self.pedal_row = PedalRow(client)
        root.add_widget(self.pedal_row)
        self.live_grid = LiveGrid(client, size_hint_y=0.4)
        root.add_widget(self.live_grid)

    def start(self):
        self.log_path = new_actions_log_path()
        self.index = 0
        self.history = []
        self._write_row("_session_start", "", time.time(), time.time())
        self.show_step()

    def _write_row(self, step_name, phase, t_start, t_end):
        os.makedirs(LOG_DIR, exist_ok=True)
        is_new = not os.path.exists(self.log_path)
        with open(self.log_path, "a", newline="") as f:
            w = csv.writer(f)
            if is_new:
                w.writerow(["step", "phase", "t_start_epoch", "t_end_epoch",
                            "t_start_local", "t_end_local"])
            w.writerow([step_name, phase, f"{t_start:.3f}", f"{t_end:.3f}",
                        datetime.datetime.fromtimestamp(t_start).strftime("%H:%M:%S"),
                        datetime.datetime.fromtimestamp(t_end).strftime("%H:%M:%S")])

    def show_step(self):
        if self.index >= len(CHECKLIST):
            self.step_label.text = f"Fertig!\n{len(CHECKLIST)} Schritte protokolliert."
            self.action_button.text = "Beenden"
            self.action_button.background_color = GREEN
            self.progress_label.text = ""
            return
        self.progress_label.text = f"Schritt {self.index + 1}/{len(CHECKLIST)}"
        self.step_label.text = CHECKLIST[self.index]
        self.action_button.text = "Start"
        self.action_button.background_color = GREEN
        self.step_start = None

    def on_action_button(self):
        if self.index >= len(CHECKLIST):
            self.finish()
            return
        if self.step_start is None:
            self.step_start = time.time()
            self.action_button.text = "Fertig"
            self.action_button.background_color = ORANGE
        else:
            t_end = time.time()
            step_name = CHECKLIST[self.index]
            self._write_row(step_name, "done", self.step_start, t_end)
            self._push_history(f"✓ {step_name}  ({t_end - self.step_start:.1f}s)")
            self.index += 1
            self.show_step()

    def skip_step(self):
        if self.index >= len(CHECKLIST):
            return
        now = time.time()
        step_name = CHECKLIST[self.index]
        self._write_row(step_name, "skipped", now, now)
        self._push_history(f"– {step_name} übersprungen")
        self.index += 1
        self.show_step()

    def go_back(self):
        if self.index > 0:
            self.index -= 1
            self.show_step()

    def _push_history(self, line):
        self.history.append(line)
        self.history_label.text = "\n".join(self.history[-3:])

    def finish(self):
        self.on_finish()

    def refresh(self):
        self.pedal_row.refresh()
        self.live_grid.refresh()


# --- Plugins -----------------------------------------------------------------------------
# Fremde Anzeigen (z.B. ETS2 aus dem Projekt ets2-app) ohne deren Code in diesem Repo: jedes Plugin
# liegt als Ordner unter PLUGIN_DIR (Stick, ausserhalb des Overlays) und hat eine mx5_plugin.py mit
#   TITLE = "ETS2"                               - Knopftext auf dem Status-Screen
#   create_screen(name, on_back) -> Screen       - Kivy-Screen mit refresh(dt), on_back() fuehrt zurueck
# Der Screen wird nur aktualisiert, solange er sichtbar ist. Echte Fahrt (logging) geht immer vor.
# Ein Plugin, das beim Laden oder im Betrieb scheitert, wird protokolliert und uebersprungen bzw.
# geschlossen - das Dash laeuft weiter.

PLUGIN_DIR = os.environ.get("MX5_PLUGIN_DIR", os.path.join(LOG_DIR, "plugins"))
PLUGIN_SCREEN_PREFIX = "plugin:"


def load_plugins(plugin_dir=PLUGIN_DIR):
    """Liefert [(name, modul)] aller ladbaren Plugins, alphabetisch."""
    import importlib.util
    import sys
    import traceback
    found = []
    for path in sorted(glob.glob(os.path.join(plugin_dir, "*", "mx5_plugin.py"))):
        folder = os.path.dirname(path)
        name = os.path.basename(folder)
        try:
            sys.path.insert(0, folder)  # Plugin darf eigene Module daneben importieren
            spec = importlib.util.spec_from_file_location(f"mx5_plugin_{name}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if not isinstance(module.TITLE, str) or not callable(module.create_screen):
                raise TypeError("braucht TITLE (str) und create_screen(name, on_back)")
            found.append((name, module))
        except Exception:
            print(f"Plugin {name} uebersprungen:\n{traceback.format_exc()}", flush=True)
    return found


# --- App -------------------------------------------------------------------------------

BOOT_TIMING_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot_timing.log")


# Sofort aus der Umgebung nehmen (wie sd_notify(unset_environment=1)): sonst erben Kindprozesse die Adresse, und
# bluetoothctl (pi_info) meldet beim Beenden STOPPING=1 - systemd haelt den Dienst dann fuer "stoppt" (29.12.2026).
_NOTIFY_SOCKET = os.environ.pop("NOTIFY_SOCKET", None)


def _sd_notify_ready(addr=None):
    """Meldet systemd READY=1 (mx5-dash.service, Type=notify, seit 29.12.2026): WLAN/SSH/Avahi starten erst nach dem
    ersten Dash-Bild, damit sie beim Boot nicht um die SD-Karte konkurrieren. Ohne NOTIFY_SOCKET (Desktop-Rueckfall,
    Handstart) passiert nichts."""
    addr = addr or _NOTIFY_SOCKET
    if not addr:
        return
    if addr[0] == "@":
        addr = "\0" + addr[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.connect(addr)
        sock.sendall(b"READY=1")


def _log_first_frame(*_args):
    """Bootzeit-Messung: haengt eine Zeile 'Prozessstart / erster Frame' (Sekunden seit Boot) an."""
    Window.unbind(on_flip=_log_first_frame)
    try:
        _sd_notify_ready()
    except OSError:
        pass
    try:
        with open("/proc/self/stat") as fh:
            start = int(fh.read().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
        with open("/proc/uptime") as fh:
            now = float(fh.read().split()[0])
        with open(BOOT_TIMING_LOG, "a") as fh:
            fh.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} proc_start={start:.1f}s first_frame={now:.1f}s\n")
    except (OSError, ValueError, IndexError):
        pass


class MX5DashApp(App):
    def build(self):
        Window.bind(on_flip=_log_first_frame)
        Window.clearcolor = BG
        self.client = SnapshotClient()
        self.sm = ScreenManager(transition=NoTransition())

        self.drive_screen = DriveScreen(self.client, name="drive")
        self.plugin_screens = {}  # Screen-Name -> Screen
        plugin_buttons = []
        for name, module in load_plugins():
            screen_name = PLUGIN_SCREEN_PREFIX + name
            try:
                self.plugin_screens[screen_name] = module.create_screen(screen_name, self.close_plugin)
                plugin_buttons.append((screen_name, module.TITLE))
            except Exception:
                import traceback
                print(f"Plugin {name}: Screen nicht erzeugt:\n{traceback.format_exc()}", flush=True)
        self.status_screen = StatusScreen(self.client, on_start_test=self.start_test_mode, name="status",
                                          plugins=plugin_buttons, on_open_plugin=self.open_plugin)
        self.testmode_screen = TestModeScreen(self.client, on_finish=self.end_test_mode, name="testmode")
        for s in (self.status_screen, self.drive_screen, self.testmode_screen, *self.plugin_screens.values()):
            self.sm.add_widget(s)
        self.sm.current = "status"

        self._in_testmode = False
        self._plugin = None  # Screen-Name des geoeffneten Plugins
        # Laeuft die Vcan-Simulation, meldet das Backend "logging" und das Dash zeigt den Drive-Screen -
        # der Stopp-Knopf auf dem Status-Screen war dann nie zu sehen (10.10.2026). Darum hier ein eigener
        # Knopf in der Fusszeile, nur solange die Simulation laeuft. Stoppt nur (kein Umschalter): ein
        # doppelt ankommender Tipp darf die Simulation nicht wieder starten.
        self.sim_stop_button = Button(text="SIMULATION BEENDEN", font_size="16sp", bold=True,
                                      size_hint_x=None, width=240, background_color=RED)
        self.sim_stop_button.bind(on_release=lambda *_: self._stop_sim())
        Clock.schedule_interval(self._sync_sim_stop_button, 0.5)
        Clock.schedule_interval(self.update_state, POLL_INTERVAL_S)
        Clock.schedule_interval(self._drive_tick, 1.0 / DRIVE_REFRESH_HZ)
        Clock.schedule_interval(self._plugin_tick, 1.0 / DRIVE_REFRESH_HZ)
        Clock.schedule_interval(
            lambda dt: print(dash_health_line(self.client, self.sm.current), flush=True),
            HEALTH_LOG_S)
        return self.sm

    def _drive_tick(self, dt):
        # Nur rendern, wenn der Drive-Screen sichtbar ist - vorher lief der volle
        # 30-Hz-Refresh auch auf dem Status-/Testmodus-Screen mit (CPU auf dem Pi).
        if self.sm.current == "drive":
            self.drive_screen.refresh(dt)

    def _plugin_tick(self, dt):
        if self._plugin is None or self.sm.current != self._plugin:
            return
        try:
            self.plugin_screens[self._plugin].refresh(dt)
        except Exception:
            import traceback
            print(f"{self._plugin} geschlossen nach Fehler:\n{traceback.format_exc()}", flush=True)
            self.close_plugin()

    def open_plugin(self, screen_name):
        self._plugin = screen_name
        self.update_state()

    def close_plugin(self):
        self._plugin = None
        self.update_state()

    def _sync_sim_stop_button(self, *_args):
        bar = self.drive_screen.status_bar
        shown = self.sim_stop_button.parent is not None
        if self.status_screen.sim.running and not shown:
            self.sim_stop_button.disabled = False
            bar.add_widget(self.sim_stop_button, index=2)  # vor LOG-Status und Uhr
        elif not self.status_screen.sim.running and shown:
            bar.remove_widget(self.sim_stop_button)

    def _stop_sim(self):
        self.sim_stop_button.disabled = True
        threading.Thread(target=self.status_screen._stop_sim_thread, daemon=True).start()

    def start_test_mode(self):
        self._in_testmode = True
        self.sm.current = "testmode"
        self.testmode_screen.start()

    def end_test_mode(self):
        self._in_testmode = False
        self.sm.current = "status"

    def update_state(self, *_args):
        snap = self.client.snapshot()
        logging_now = snap.get("logging", False)

        if self._in_testmode:
            target = "testmode"
        elif logging_now:
            target = "drive"
            self._plugin = None  # echte Fahrt geht vor, danach zurueck auf Status statt ins Plugin
        elif self._plugin:
            target = self._plugin
        else:
            target = "status"

        if self.sm.current != target:
            self.sm.current = target
            if target == "drive":
                # Sofort fuellen statt einen Frame lang die Werte der letzten Fahrt zu zeigen.
                self.drive_screen.refresh()
        if target == "status":
            self.status_screen.refresh(snap)
        elif target == "testmode":
            self.testmode_screen.refresh()


if __name__ == "__main__":
    if os.environ.get("MX5_FULLSCREEN", "1") == "1":
        Window.fullscreen = "auto"
    MX5DashApp().run()
