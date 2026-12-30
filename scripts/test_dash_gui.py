"""Selbsttest fuer den Screen-Umschalter in dash_gui.py (MX5DashApp.update_state):
seit 2026-09-16 abends haengt "drive" vs "status" nur noch an snap["logging"]
(== Zuendung an, siehe session_logger.py KeyState-Check), nicht mehr an der
Motordrehzahl - sonst wirft Mazdas Start/Stop-System (Motor aus, Zuendung an)
den Fahrer waehrend der Fahrt zurueck auf den Status-Screen.

Braucht kein echtes Kivy-Fenster: ruft update_state() ungebunden auf einem
minimalen Fake-"self" auf, der nur die dafuer gelesenen/geschriebenen
Attribute bereitstellt. Kivy selbst muss trotzdem importierbar sein (laeuft
regulaer nur auf dem Pi) - ohne Kivy wird der Test uebersprungen.
"""
import gzip
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import dash_gui
except ImportError:
    dash_gui = None


def _fuel_raw_for_pct(pct):
    """Fuel_Tank-Wert (DBC), fuer den der Geber-Ersatzweg pct anzeigt (0 % = 9,5 l, 100 % = 45 l,
    Liter = 3,0 + 1,10 * roh)."""
    liters = dash_gui.FUEL_ZERO_PCT_L + pct / 100.0 * (dash_gui.FUEL_FULL_L - dash_gui.FUEL_ZERO_PCT_L)
    return (liters - dash_gui.FUEL_SENSOR_L0) / dash_gui.FUEL_SENSOR_L_PER_RAW


class FakeScreenManager:
    def __init__(self):
        self.current = "status"


class FakeScreen:
    def __init__(self):
        self.refreshed = False

    def refresh(self, *_args):
        self.refreshed = True


class FakeApp:
    """Traegt nur, was MX5DashApp.update_state liest/schreibt."""

    def __init__(self, snap):
        self.client = self
        self._snap = snap
        self.sm = FakeScreenManager()
        self.drive_screen = FakeScreen()
        self.status_screen = FakeScreen()
        self.testmode_screen = FakeScreen()
        self._in_testmode = False
        self._plugin = None
        self.plugin_screens = {}

    def snapshot(self):
        return self._snap


class FakeSnapshotClient:
    """Minimaler Ersatz fuer SnapshotClient: gleiche .get()/.snapshot()-
    Signatur, Werte von Hand statt vom UDP-Socket."""

    def __init__(self):
        self._values = {}

    def set(self, can_id, signal, value):
        self._values[(can_id, signal)] = value

    def get(self, can_id, signal, max_age=None):
        return self._values.get((can_id, signal))

    def snapshot(self):
        return {}


def test_logging_without_rpm_stays_on_drive():
    app = FakeApp({"logging": True})
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "drive"
    assert app.drive_screen.refreshed  # beim Umschalten sofort gefuellt


def test_health_line_shows_what_the_tiles_display():
    client = FakeSnapshotClient()
    client.set(514, "VehicleSpeed", 87.4)
    line = dash_gui.dash_health_line(client, "drive")
    assert "screen=drive" in line and "'speed': 87.4" in line and "'lambda': None" in line, line


def test_drive_tick_renders_only_while_drive_screen_is_visible():
    app = FakeApp({})
    dash_gui.MX5DashApp._drive_tick(app, 1 / 30)
    assert not app.drive_screen.refreshed
    app.sm.current = "drive"
    dash_gui.MX5DashApp._drive_tick(app, 1 / 30)
    assert app.drive_screen.refreshed


def _client_with(snap, received_at=100.0):
    client = dash_gui.SnapshotClient(start=False)
    client._receive(snap, now=received_at)
    return client


def test_snapshot_client_reports_backend_down_instead_of_freezing_last_snapshot():
    """Stirbt can_backend.py waehrend der Fahrt, darf "logging" nicht auf True
    haengen bleiben (Drive-Screen + REC-Timer liefen sonst eingefroren weiter)."""
    snap = {"values": {}, "logging": True, "can_up": True}
    client = _client_with(snap)
    assert client.snapshot(now=101.0) is snap
    down = client.snapshot(now=100.0 + dash_gui.BACKEND_STALE_S + 0.5)
    assert down["backend_down"] and down["backend_seen"]
    assert down["logging"] is False and down["can_up"] is False
    assert "antwortet" in down["error"]

    app = FakeApp(down)
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "status"


def test_snapshot_client_before_first_snapshot_is_waiting_not_error():
    client = dash_gui.SnapshotClient(start=False)
    snap = client.snapshot()
    assert snap["backend_down"] and not snap["backend_seen"]
    assert snap["error"] == "warte auf can_backend.py"


def test_snapshot_client_get_uses_the_backends_clock():
    """Neues Backend stempelt monoton (NTP-Spruenge), altes mit der Wanduhr."""
    import time
    mono = {"values": {"514:EngineRPM": [3000, time.monotonic()],
                       "1832:Tire1_Pressure": [2.1, time.monotonic() - 150]},
            "clock": "monotonic"}
    client = _client_with(mono, received_at=time.monotonic())
    assert client.get(514, "EngineRPM") == 3000
    assert client.get(1832, "Tire1_Pressure") is None
    assert client.get(1832, "Tire1_Pressure", max_age=dash_gui.TPMS_STALE_S) == 2.1

    wall = {"values": {"514:EngineRPM": [2500, time.time()]}}
    client = _client_with(wall, received_at=time.monotonic())
    assert client.get(514, "EngineRPM") == 2500


def test_status_screen_shows_backend_failure_and_hides_sim_button():
    screen = dash_gui.StatusScreen(FakeSnapshotClient(), on_start_test=lambda: None)
    down = dash_gui.SnapshotClient(start=False)
    down._receive({"values": {}}, now=0.0)
    screen.refresh(down.snapshot(now=60.0))
    assert "BACKEND" in screen.state_label.text
    assert "antwortet" in screen.error_label.text
    assert not screen._sim_button_visible

    screen.refresh({"values": {}, "can_up": False, "error": "CAN-Bus nicht verfügbar (x)"})
    assert screen.state_label.text == "WARTE AUF CAN-BUS"
    assert screen.error_label.text == "CAN-Bus nicht verfügbar (x)"
    assert screen._sim_button_visible


def test_rec_timer_uses_monotonic_elapsed_not_wall_clock():
    """NTP stellt die Uhr oft erst waehrend der Fahrt (No-RTC) - der REC-Timer darf
    dabei nicht um Stunden springen."""
    import time
    bar = dash_gui.StatusBar()
    bar.update({"logging": True, "logging_elapsed": 65.4,
                "logging_since": time.time() - 6 * 86400})
    assert bar.log_label.text == "LOG  REC  01:05"
    bar.update({"logging": True, "logging_since": time.time() - 30})  # altes Backend
    assert bar.log_label.text == "LOG  REC  00:30"
    bar.update({"logging": False, "logging_elapsed": None})
    assert bar.log_label.text == "LOG  --"


def _gps(logging=True, raw=None, **fields):
    """gps_status() gegen eine Statusdatei; now=100 s, ohne Angabe frisch und mit gutem Fix."""
    status = {"connected": True, "fix": True, "sats": 21, "hdop": 0.61,
              "last_fix_mono": 100.0, "written_mono": 100.0, **fields}
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "status.json")
        with open(path, "w") as fh:
            fh.write(json.dumps(status) if raw is None else raw)
        return dash_gui.gps_status(logging, path, now=100.0)


def test_gps_status_shows_each_state_of_the_logger():
    assert _gps() == ("GPS  21 Sat  HDOP 0.6", dash_gui.GOOD)
    assert _gps(sats=9, hdop=2.4) == ("GPS  9 Sat  HDOP 2.4", dash_gui.WARN)
    assert _gps(hdop=2.0)[1] == dash_gui.GOOD  # Schwelle selbst ist noch in Ordnung
    assert _gps(sats=9, hdop=None) == ("GPS  9 Sat", dash_gui.WARN)
    assert _gps(fix=False) == ("GPS  kein Fix", dash_gui.WARN)
    assert _gps(last_fix_mono=None) == ("GPS  kein Fix", dash_gui.WARN)
    assert _gps(last_fix_mono=96.9) == ("GPS  kein Fix", dash_gui.WARN)  # kein neuer Fix mehr
    assert _gps(connected=False) == ("GPS  keine Verbindung", dash_gui.RED)
    assert _gps(connected=False, logging=False) == ("GPS  --", dash_gui.TEXT_DIM)


def test_gps_status_counts_dead_logger_as_no_connection():
    assert _gps(written_mono=96.9) == ("GPS  keine Verbindung", dash_gui.RED)  # gps_logger.py abgestuerzt
    assert _gps(written_mono=96.9, logging=False) == ("GPS  --", dash_gui.TEXT_DIM)
    assert dash_gui.gps_status(True, "/nicht/vorhanden", now=100.0) == ("GPS  keine Verbindung", dash_gui.RED)
    for garbage in ("", "{kaputt", "[1, 2]", '{"connected": true}', '{"connected": true, "written_mono": "x"}'):
        assert _gps(raw=garbage) == ("GPS  keine Verbindung", dash_gui.RED), garbage


def test_status_bar_shows_gps_state():
    bar = dash_gui.StatusBar()
    with tempfile.TemporaryDirectory() as tmp:  # Statusdatei fehlt = Logger laeuft nicht
        original = dash_gui.gps_status.__defaults__
        dash_gui.gps_status.__defaults__ = (os.path.join(tmp, "fehlt.json"), None)
        try:
            bar.update({"logging": True})
            assert bar.gps_label.text == "GPS  keine Verbindung"
            assert list(bar.gps_label.color) == list(dash_gui.RED)  # Kivy liefert die Farbe als Liste
            bar.update({"logging": False})
            assert bar.gps_label.text == "GPS  --"
            assert list(bar.gps_label.color) == list(dash_gui.TEXT_DIM)
        finally:
            dash_gui.gps_status.__defaults__ = original


def test_rpm_bar_only_recolors_changed_segments_and_matches_zones():
    bar = dash_gui._RpmBarCanvas(60)
    bar.size = (600, 40)
    bar.update(4000)
    assert bar.lit_n == 30
    lit = [tuple(c.rgba) for c in bar._colors]
    assert lit[0] == dash_gui.TEXT and lit[29] == dash_gui.TEXT
    assert lit[30] == dash_gui._darken(dash_gui.TEXT)
    bar.update(8000)
    assert tuple(bar._colors[-1].rgba) == dash_gui.RED
    bar.update(None)
    assert bar.lit_n == 0
    bar.update(None, dt=dash_gui.RPM_GLOW_S)     # nach dem Nachglimmen alles dunkel
    assert all(tuple(c.rgba) == dash_gui._darken(z) for c, z in zip(bar._colors, bar._zone_colors))
    # Geometrie: 60 Segmente fuellen die Breite ohne Ueberlauf
    last = bar._rects[-1]
    assert abs(last.pos[0] + last.size[0] - 600) < 1e-3  # Kivy speichert float32


def test_rpm_bar_afterglow_fades_out_after_upshift():
    """Hochschalten 7000 -> 4500: Segmente dazwischen glimmen nach und sind nach
    RPM_GLOW_S dunkel; steigt die Drehzahl wieder, leuchten sie sofort voll."""
    bar = dash_gui._RpmBarCanvas(60)
    bar.update(7000)
    bar.update(4500)
    seg = 40                                     # 5333 rpm: weisse Zone, zwischen 4500 und 7000
    def brightness():
        return bar._colors[seg].rgba[0] / dash_gui.TEXT[0]
    full, dark = 1.0, dash_gui._darken(dash_gui.TEXT)[0] / dash_gui.TEXT[0]
    assert abs(brightness() - dash_gui.RPM_GLOW_START) < 1e-4   # Sprung auf 50 %
    first = brightness()
    for _ in range(5):
        bar.update(4500, dt=0.05)
    assert dark < brightness() < first           # blendet aus
    bar.update(4500, dt=dash_gui.RPM_GLOW_S)
    assert abs(brightness() - dark) < 1e-6 and not bar._glow
    bar.update(7000)
    bar.update(4500)
    bar.update(6000)                             # wieder hoch, mitten im Glimmen
    assert abs(brightness() - full) < 1e-6


def test_led_dot_recolors_without_rebuilding_canvas():
    dot = dash_gui.LedDot()
    n_instr = len(dot.canvas.children)
    dot.set_lit(True, dash_gui.RED)
    assert tuple(dot._color_instr.rgba) == dash_gui.RED
    dot.set_lit(False, dash_gui.RED)
    assert tuple(dot._color_instr.rgba) == dash_gui._darken(dash_gui.RED)
    assert len(dot.canvas.children) == n_instr


def test_fuel_smoothing_is_frame_rate_independent_and_resets_on_new_drive():
    """Gleiche Zeitkonstante bei 30 Hz und bei eingebrochenen 10 Hz; neue Fahrt
    (Drive-Screen erscheint) startet ohne den Fuellstand von vor dem Tanken."""
    def run(hz, seconds, raw_after):
        client = FakeSnapshotClient()
        screen = dash_gui.DriveScreen(client)
        client.set(158, "Fuel_Tank", _fuel_raw_for_pct(20.0))
        screen.refresh(1 / hz)
        client.set(158, "Fuel_Tank", raw_after)
        for _ in range(int(seconds * hz)):
            screen.refresh(1 / hz)
        return screen

    raw80 = _fuel_raw_for_pct(80.0)
    fast = run(30, 8, raw80)._fuel_smooth
    slow = run(10, 8, raw80)._fuel_smooth
    assert abs(fast - slow) < 0.5, (fast, slow)
    assert 55 < fast < 62  # nach 1 tau ~63 % des Sprungs 20 -> 80

    screen = run(30, 1, raw80)
    screen.on_pre_enter()
    screen.refresh()
    assert abs(screen._fuel_smooth - 80.0) < 0.1

    # Init-0 des Gebers nach Zuendung an (04.11.2026) darf die neue Fahrt nicht bei 0 % starten lassen
    screen.on_pre_enter()
    screen.client.set(158, "Fuel_Tank", 0.0)
    screen.refresh(1 / 30)
    assert screen._fuel_smooth is None
    screen.client.set(158, "Fuel_Tank", raw80)
    screen.refresh(1 / 30)
    assert abs(screen._fuel_smooth - 80.0) < 0.1


def test_turn_signals_light_the_car_drawing_in_the_cars_own_rhythm():
    """Nutzerwunsch 04.11.2026: Blinker in der TPMS-Zeichnung gelb. 0x09A Turn ist schon der
    Lampentakt (an/aus), das Dash spiegelt ihn; veraltet = aus."""
    assert dash_gui.turn_sides("L") == (True, False)
    assert dash_gui.turn_sides("R") == (False, True)
    assert dash_gui.turn_sides("LR") == (True, True)
    assert dash_gui.turn_sides("Off") == (False, False) and dash_gui.turn_sides(None) == (False, False)
    assert dash_gui.turn_sides(2) == (False, True)

    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    alphas = lambda side: [c.a for c, _ in screen.tpms._lamp_colors["turn_" + side]]
    lit = [1.0]
    dark = [0.0] * len(lit)
    client.set(154, "Turn", "L")
    screen.refresh()
    assert alphas("L") == lit and alphas("R") == dark
    client.set(154, "Turn", "Off")                # Dunkelphase
    screen.refresh()
    assert alphas("L") == dark
    client.set(154, "Turn", "LR")
    screen.refresh()
    assert alphas("L") == alphas("R") == lit


def test_headlights_beams_and_brake_light_follow_0x09a_and_brake_switch():
    """Licht und Bremse in der Autozeichnung (Skizze des Nutzers 04.11.2026). 0x09A Headlight in den
    Logs: 1 mittags = Tagfahrlicht, TNS_Lo morgens/abends = Abblend, Hi kurz = Fern, 9 = Lichthupe am Tag."""
    pos, tail = dash_gui.POSITION_LEVEL, dash_gui.TAIL_LEVEL
    state = lambda *a: dash_gui.light_state(*a)
    assert state("Off", 0) == {"front": 0.0, "drl": 0.0, "rear": 0.0, "low": 0.0, "high": 0.0}
    assert state(1.0, 0) == {"front": 0.0, "drl": 1.0, "rear": 0.0, "low": 0.0, "high": 0.0}       # Tagfahrlicht
    assert state("TNS", 0) == {"front": 0.0, "drl": pos, "rear": tail, "low": 0.0, "high": 0.0}   # Standlicht
    assert state("TNS_Lo", 0) == {"front": 1.0, "drl": pos, "rear": tail, "low": 1.0, "high": 0.0}
    assert state("Hi", 1) == {"front": 1.0, "drl": pos, "rear": 1.0, "low": 1.0, "high": 1.0}
    assert state(9.0, 0)["high"] == 1.0 and state(9.0, 0)["drl"] == 1.0                     # Lichthupe am Tag
    assert state(None, 1) == {"front": 0.0, "drl": 0.0, "rear": 1.0, "low": 0.0, "high": 0.0}

    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    client.set(154, "Headlight", "TNS_Lo")
    client.set(359, "BrakeSwitch_PCM", 1)
    screen.refresh()
    view = screen.tpms
    assert view._beams["low"][0].a == 1.0 and view._beams["high"][0].a == 0.0
    assert [c.a for c, _ in view._lamp_colors["rear"]] == [1.0]
    client.set(359, "BrakeSwitch_PCM", 0)
    screen.refresh()
    assert [c.a for c, _ in view._lamp_colors["rear"]] == [dash_gui.TAIL_LEVEL]
    # rechter Blinker als eigenes Bild an der echten rechten Kontur (Zeichnung nicht symmetrisch)
    (left, _), (right, right_corner) = view._lamp_rects[3], view._lamp_rects[4]
    assert right_corner[0] > dash_gui.CAR_PNG_W / 2 and right.texture.size[1] > 1000


def test_front_wheels_steer_with_the_steering_wheel_rear_wheels_do_not():
    """Mitlenkende Vorderraeder (Nutzerwunsch 04.11.2026): Lenkrad links positiv -> Raeder gegen den Uhrzeigersinn,
    ueberhoeht und begrenzt; ohne Signal geradeaus."""
    assert dash_gui.wheel_angle(None) == 0.0
    assert abs(dash_gui.wheel_angle(93.0) - 93.0 / dash_gui.STEER_RATIO * dash_gui.STEER_VIS_GAIN) < 1e-9
    assert dash_gui.wheel_angle(-480.0) == -dash_gui.STEER_VIS_MAX
    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    client.set(130, "Steering_Wheel_Absolute_Angle", 155.0)   # 10 Grad Radeinschlag links
    screen.refresh()
    angles = [(rot.angle, steers) for rot, _r, _c, steers in screen.tpms._wheels]
    assert all(abs(a - 30.0) < 1e-6 for a, steers in angles if steers)
    assert all(a == 0 for a, steers in angles if not steers)
    client.set(130, "Steering_Wheel_Absolute_Angle", None)
    screen.refresh()
    assert all(rot.angle == 0 for rot, _r, _c, _s in screen.tpms._wheels)


def test_traction_control_lights_rear_wheels_and_holds_short_pulses():
    """Traktionseingriff (0x211 Bit 40) laesst die Hinterraeder leuchten; 0,02-s-Pulse bleiben TCS_HOLD_S stehen."""
    from unittest import mock
    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    tcs = lambda: screen.tpms._lamp_colors["tcs"][0][0].a
    with mock.patch.object(dash_gui.time, "monotonic", return_value=100.0):
        screen.refresh()
        assert tcs() == 0.0
        client.set(529, "TCS_Active_maybe", 1)
        screen.refresh()
        assert tcs() == 1.0
        client.set(529, "TCS_Active_maybe", 0)
    with mock.patch.object(dash_gui.time, "monotonic", return_value=100.0 + dash_gui.TCS_HOLD_S - 0.1):
        screen.refresh()
        assert tcs() == 1.0
    with mock.patch.object(dash_gui.time, "monotonic", return_value=100.0 + dash_gui.TCS_HOLD_S + 0.1):
        screen.refresh()
        assert tcs() == 0.0


def test_rear_slip_without_intervention_lights_yellow_after_0_3_s_and_tcs_wins():
    """Schlupf ohne Eingriff (Nutzerwunsch 04.11.2026): Hinterachse > 3 km/h vor der Vorderachse fuer 0,3 s -> gelb;
    kuerzer, langsamer als 10 km/h oder mit Eingriff (orange) nicht."""
    from unittest import mock
    assert dash_gui.rear_slip_kmh([50, 50, 56, 56]) > 5.9
    assert dash_gui.rear_slip_kmh([5, 6, 30, 30]) is None          # unter 10 km/h vorn: kein Urteil
    assert dash_gui.rear_slip_kmh([50, None, 56, 56]) is None
    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    lamps = lambda: (screen.tpms._lamp_colors["slip"][0][0].a, screen.tpms._lamp_colors["tcs"][0][0].a)
    for i, v in enumerate((50, 50, 56, 56), start=1):
        client.set(533, f"WheelSpeed_{i}", v)
    for t, expect in ((10.0, (0.0, 0.0)), (10.2, (0.0, 0.0)), (10.31, (1.0, 0.0))):
        with mock.patch.object(dash_gui.time, "monotonic", return_value=t):
            screen.refresh()
            assert lamps() == expect, (t, lamps())
    client.set(529, "TCS_Active_maybe", 1)
    with mock.patch.object(dash_gui.time, "monotonic", return_value=10.4):
        screen.refresh()
        assert lamps() == (0.0, 1.0)


def test_fuel_card_shows_momentary_consumption_right_of_level():
    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)
    client.set(158, "Fuel_Tank", _fuel_raw_for_pct(33.0))
    client.set(1056, "_FuelConsumption_l100km_derived", 7.25)
    screen.refresh()
    assert screen.fuel_card.value_label.text == "33%"
    side = lambda: (screen.fuel_card.side_label.text, screen.fuel_card.side_unit_label.text)
    assert side() == ("7,2", "l/100km")
    assert abs(screen.consumption_bar.frac - (7.25 - 4.0) / 21.0) < 1e-9   # Balken 4..25 l/100km
    # Verbrauchsbalken sitzt direkt ueber dem Tankbalken (Kivy: children in umgekehrter Reihenfolge)
    assert screen.fuel_card.children[:2] == [screen.fuel_card.bar, screen.consumption_bar]
    client.set(1056, "_FuelRate_lh_derived", 0.84)
    screen.refresh()
    assert side() == ("7,2", "l/100km")   # Fahrt: l/100km hat Vorrang
    client.set(1056, "_FuelConsumption_l100km_derived", 30.0)
    screen.refresh()
    assert screen.consumption_bar.frac == 1.0
    client.set(1056, "_FuelConsumption_l100km_derived", None)   # Stand
    screen.refresh()
    assert side() == ("0,8", "l/h")
    assert screen.consumption_bar.frac == 0.0                   # l/h hat keinen Balken
    client.set(1056, "_FuelRate_lh_derived", None)              # kein 0x420
    screen.refresh()
    assert side() == ("", "")


class RecordingClient(FakeSnapshotClient):
    def __init__(self):
        super().__init__()
        self.requested = set()

    def get(self, can_id, signal, max_age=None):
        self.requested.add((can_id, signal))
        return None


def test_every_signal_the_dash_reads_passes_the_backend_filter_and_exists():
    """Jede CAN-ID, die das Dash liest, muss im SocketCAN-Kernelfilter von
    can_backend.py stehen (sonst zeigt die Kachel dauerhaft "–"), und jedes
    DBC-Signal muss in der Repo-DBC existieren (Tippfehler/Umbenennung)."""
    import can_backend
    client = RecordingClient()
    dash_gui.DriveScreen(client).refresh()
    dash_gui.PedalRow(client).refresh()
    dash_gui.LiveGrid(client).refresh()
    assert len(client.requested) > 30

    derived = {"_BrakePedalPercent_derived", "_OilTemp_derived",
               "_FuelConsumption_l100km_derived", "_FuelRate_lh_derived"} | {
        f"_{name}_derived" for name, _, _ in can_backend._OBD1_PIDS.values()}
    # Repo: ../data/can/, auf dem Pi liegt die DBC neben den Skripten in LOG_DIR.
    here = os.path.dirname(os.path.abspath(__file__))
    dbc_paths = [os.path.join(here, "..", "data", "can", "MX5ND_6thGenMazda_HSCAN_extended.dbc"),
                 os.path.join(can_backend.LOG_DIR, "MX5ND_6thGenMazda_HSCAN_extended.dbc")]
    dbc_path = next((p for p in dbc_paths if os.path.exists(p)), None)
    try:
        import cantools
    except ImportError:
        cantools = None
    dbc = (cantools.database.load_file(dbc_path, strict=False)
           if cantools is not None and dbc_path is not None else None)
    for can_id, signal in sorted(client.requested, key=str):
        assert int(can_id) in can_backend.NEEDED_CAN_IDS, (can_id, signal)
        if signal.startswith("_"):
            assert signal in derived, (can_id, signal)
        elif dbc is not None:
            names = {s.name for s in dbc.get_message_by_frame_id(int(can_id)).signals}
            assert signal in names, (can_id, signal)


def test_not_logging_falls_back_to_status():
    app = FakeApp({"logging": False})
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "status"
    assert app.status_screen.refreshed


def test_testmode_has_priority_over_logging():
    app = FakeApp({"logging": True})
    app._in_testmode = True
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "testmode"
    assert app.testmode_screen.refreshed


def test_sim_start_twice_at_once_starts_one_canplayer():
    """Ein Tipp kam doppelt an (10.10.2026) und startete zwei canplayer. Auch ohne den Touch-Fix darf
    ein zweiter Start waehrend eines langsamen Starts keinen zweiten Prozess erzeugen."""
    import threading
    import time
    from unittest import mock

    started = []

    class Proc:
        def poll(self):
            return None

    with tempfile.TemporaryDirectory() as tmp, \
            mock.patch.object(dash_gui, "SIM_TRIGGER_PATH", os.path.join(tmp, "trigger")), \
            mock.patch.object(dash_gui.subprocess, "run"), \
            mock.patch.object(dash_gui.subprocess, "Popen", side_effect=lambda *a, **k: time.sleep(0.2) or started.append(1) or Proc()):
        sim = dash_gui.SimController()
        threads = [threading.Thread(target=sim.start, args=("x.log.gz",)) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert len(started) == 1, started


def test_sim_loop_replays_whole_log_until_stopped():
    """Ganzes Log statt der ersten ~10 min (10.10.2026): die Schleife streamt das gz komplett und von vorn,
    solange der Trigger existiert; stop() beendet sh, zcat und Abspieler zusammen. canplayer ist hier
    durch cat ersetzt (sein Streaming-/Uhrsprung-Verhalten wurde auf dem Pi von Hand geprueft)."""
    import time
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        log, out = os.path.join(tmp, "candump-x.log.gz"), os.path.join(tmp, "out")
        with gzip.open(log, "wt") as f:
            f.write("(1.000000) can0 123#01\n(2.000000) can0 123#02\n")
        loop = dash_gui.SIM_LOOP_SH.replace("canplayer -s 5 vcan0=can0", f"cat >> {out}")
        assert loop != dash_gui.SIM_LOOP_SH
        with mock.patch.object(dash_gui, "SIM_TRIGGER_PATH", os.path.join(tmp, "trigger")), \
                mock.patch.object(dash_gui, "SIM_LOOP_SH", loop), \
                mock.patch.object(dash_gui.subprocess, "run"):
            sim = dash_gui.SimController()
            assert sim.start(log) == (True, "candump-x.log.gz")
            pgid = sim.proc.pid
            time.sleep(1.5)  # Durchlauf 1, sleep 1, Durchlauf 2
            sim.stop()
        with open(out) as f:
            assert f.read() == "(1.000000) can0 123#01\n(2.000000) can0 123#02\n" * 2
        try:
            os.killpg(pgid, 0)
            raise AssertionError("Prozessgruppe lebt nach stop() noch")
        except ProcessLookupError:
            pass


def test_sim_stop_reaches_sim_from_earlier_dash():
    """Dash neu gestartet, Sim lief weiter (22.11.2026): ein frisches SimController-Objekt muss sie als
    laufend sehen (BEENDEN-Knopf) und ihre ganze Prozessgruppe beenden koennen."""
    import subprocess
    import time
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        trigger = os.path.join(tmp, "trigger")
        open(trigger, "w").close()
        loop = 'while [ -e "$1" ]; do sleep 0.2; done; sleep 30'
        orphan = subprocess.Popen(["sh", "-c", loop, "sh", trigger, "x.log.gz"], start_new_session=True)
        try:
            with mock.patch.object(dash_gui, "SIM_TRIGGER_PATH", trigger), \
                    mock.patch.object(dash_gui.subprocess, "run"):
                sim = dash_gui.SimController()
                assert sim.running
                sim.stop()
                assert not sim.running
            orphan.wait(timeout=3)
        finally:
            if orphan.poll() is None:
                orphan.kill()
                raise AssertionError("fremde Sim-Schleife lebt nach stop() noch")


def test_sim_log_choice_newest_first_without_stubs():
    """Log-Auswahl fuer die Simulation (10.10.2026): neuestes zuerst und vorausgewaehlt, leere
    50-Byte-Stummel nicht waehlbar, der gewaehlte Pfad landet beim Start."""
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        for name, size in (("candump-2026-09-11_194804.log.gz", 50),
                           ("candump-2026-10-04_092939.log.gz", 5000),
                           ("candump-2026-10-10_133226.log.gz", 3_000_000)):
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(b"x" * size)
        with mock.patch.object(dash_gui, "LOG_DIR", tmp):
            names = [os.path.basename(p) for p, _ in dash_gui.SimController.list_logs()]
            assert names == ["candump-2026-10-10_133226.log.gz", "candump-2026-10-04_092939.log.gz"]
            screen = dash_gui.StatusScreen(FakeSnapshotClient(), on_start_test=lambda: None)
            screen.refresh({"values": {}, "can_up": False})
        assert screen.sim_choice == "10.10.2026   13:32:26   3 MB"
        assert len(screen._sim_logs) == 2
        screen._select_sim_log(list(screen._sim_logs)[1])
        with mock.patch.object(dash_gui.threading, "Thread") as thread:
            screen._on_sim_button()
        assert thread.call_args.kwargs["args"] == (os.path.join(tmp, "candump-2026-10-04_092939.log.gz"),)


def test_sim_log_list_includes_unpacked_logs():
    """06.11.2026: Die Fahrten vom Vortag lagen noch als .log da (Packdienst erst 10 min nach dem Boot) und
    fehlten in der Liste. Ungepackte zaehlen mit; gibt es kurz beides (.gz fertig, .log noch nicht geloescht),
    nur einmal und die .gz. .gz.tmp vom laufenden Packen nicht."""
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        for name in ("candump-2026-11-04_163818.log.gz", "candump-2026-11-05_080335.log",
                     "candump-2026-11-05_173353.log", "candump-2026-11-05_173353.log.gz",
                     "candump-2026-11-05_173353.log.gz.tmp"):
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(b"x" * 5000)
        with mock.patch.object(dash_gui, "LOG_DIR", tmp):
            names = [os.path.basename(p) for p, _ in dash_gui.SimController.list_logs()]
    assert names == ["candump-2026-11-05_173353.log.gz", "candump-2026-11-05_080335.log",
                     "candump-2026-11-04_163818.log.gz"]
    assert dash_gui.sim_log_label("/x/candump-2026-11-05_080335.log", 92e6) == "05.11.2026   08:03:35   92 MB"


def test_sim_loop_plays_raw_log_and_falls_back_to_packed():
    """Die Sim-Schleife spielt ungepackte Logs ab und nimmt die .gz, wenn der Packdienst die Rohdatei
    zwischendurch ersetzt hat."""
    import gzip
    import subprocess

    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "candump-x.log")
        with gzip.open(raw + ".gz", "wb") as f:
            f.write(b"packed\n")
        cmd = dash_gui.SIM_LOOP_SH.replace("canplayer -s 5 vcan0=can0", "cat").replace("sleep 1", "rm -f \"$1\"")
        trigger = os.path.join(tmp, "trigger")
        open(trigger, "w").close()
        with open(raw, "w") as f:
            f.write("raw\n")
        assert subprocess.run(["sh", "-c", cmd, "sh", trigger, raw], capture_output=True).stdout == b"raw\n"
        os.remove(raw)
        open(trigger, "w").close()
        assert subprocess.run(["sh", "-c", cmd, "sh", trigger, raw], capture_output=True).stdout == b"packed\n"


def test_sim_log_list_picks_up_logs_packed_after_dash_start():
    """16.10.2026: Das Dash las die Liste beim Boot einmal ein, der Packdienst legte die .gz der letzten Fahrt
    erst 10 min spaeter an - sie fehlte, solange kein can0 kam. Jetzt wird nachgelesen; die Standard-Auswahl
    folgt dem neuesten Log, eine bewusst gewaehlte aeltere bleibt."""
    from unittest import mock

    def put(tmp, stamp):
        with open(os.path.join(tmp, f"candump-{stamp}.log.gz"), "wb") as f:
            f.write(b"x" * 5000)

    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dash_gui, "LOG_DIR", tmp):
        put(tmp, "2026-10-16_181006")
        screen = dash_gui.StatusScreen(FakeSnapshotClient(), on_start_test=lambda: None)
        waiting = {"values": {}, "can_up": False}
        screen.refresh(waiting)
        assert screen.sim_choice.startswith("16.10.2026   18:10:06")

        put(tmp, "2026-10-16_183252")
        screen.refresh(waiting)  # innerhalb von SIM_LOGS_REFRESH_S: noch nicht nachgelesen
        assert len(screen._sim_logs) == 1
        screen._sim_logs_at -= dash_gui.SIM_LOGS_REFRESH_S
        screen.refresh(waiting)
        assert len(screen._sim_logs) == 2
        assert screen.sim_choice.startswith("16.10.2026   18:32:52")

        screen._select_sim_log(list(screen._sim_logs)[1])  # Nutzer waehlt das aeltere
        put(tmp, "2026-10-16_200000")
        screen._sim_logs_at -= dash_gui.SIM_LOGS_REFRESH_S
        screen.refresh(waiting)
        assert len(screen._sim_logs) == 3
        assert screen.sim_choice.startswith("16.10.2026   18:10:06")

        # 06.11.2026: ungepacktes aelteres Log gewaehlt, dann gepackt -> MB-Zahl aendert sich, Auswahl bleibt
        raw = os.path.join(tmp, "candump-2026-10-16_190000.log")
        with open(raw, "wb") as f:
            f.write(b"x" * 9_000_000)
        screen._sim_logs_at -= dash_gui.SIM_LOGS_REFRESH_S
        screen.refresh(waiting)
        screen._select_sim_log("16.10.2026   19:00:00   9 MB")
        os.remove(raw)
        put(tmp, "2026-10-16_190000")
        screen._sim_logs_at -= dash_gui.SIM_LOGS_REFRESH_S
        screen.refresh(waiting)
        assert screen.sim_choice == "16.10.2026   19:00:00   0 MB"
        assert screen._sim_rows[screen.sim_choice].state == "down"


def test_sim_stop_button_appears_on_drive_screen_only_while_sim_runs():
    """Waehrend der Simulation zeigt das Dash den Drive-Screen, der Stopp-Knopf des Status-Screens war
    unerreichbar (10.10.2026). Der Fusszeilen-Knopf erscheint nur bei laufender Simulation und stoppt sie."""
    from types import SimpleNamespace
    from kivy.uix.button import Button

    stopped = []
    sim = SimpleNamespace(running=True)
    app = SimpleNamespace(
        drive_screen=SimpleNamespace(status_bar=dash_gui.StatusBar()),
        status_screen=SimpleNamespace(sim=sim, _stop_sim_thread=lambda: stopped.append(1)),
        sim_stop_button=Button())
    sync = lambda: dash_gui.MX5DashApp._sync_sim_stop_button(app)

    sync()
    assert app.sim_stop_button.parent is app.drive_screen.status_bar
    dash_gui.MX5DashApp._stop_sim(app)
    assert app.sim_stop_button.disabled
    sim.running = False
    sync()
    assert app.sim_stop_button.parent is None
    import time
    time.sleep(0.1)  # Stopp laeuft im Thread
    assert stopped == [1], stopped


def test_gear_display_turns_baby_blue_when_clutch_not_closed():
    """Kupplung nicht geschlossen (Pedal getreten) -> GEAR-Anzeige babyblau,
    sonst normale Textfarbe - siehe CLUTCH_ACTIVE_RAW (gleiche Schwelle wie
    can_traction_circle.py/shift_time_analysis.py)."""
    client = FakeSnapshotClient()
    client.set(253, "MT_Gear_Actual", 3)
    screen = dash_gui.DriveScreen(client)

    client.set(304, "Clutch_Pedal_Position_raw", 0.0)
    screen.refresh()
    assert screen.gear_value.color == list(dash_gui.TEXT)

    client.set(304, "Clutch_Pedal_Position_raw", 20.0)
    screen.refresh()
    light = screen.gear_value.color
    assert light[2] > 0.9 and light[0] > 0.5   # nahe BABY_BLUE

    client.set(304, "Clutch_Pedal_Position_raw", 120.0)
    screen.refresh()
    assert sum(screen.gear_value.color[:3]) < sum(light[:3])  # dunkler

    client.set(304, "Clutch_Pedal_Position_raw", 199.0)
    screen.refresh()
    assert screen.gear_value.color == list(dash_gui.NAVY)

    client.set(304, "Clutch_Pedal_Position_raw", None)
    screen.refresh()
    assert screen.gear_value.color == list(dash_gui.TEXT)


def test_fuel_gauge_smooths_out_tank_slosh():
    """Tankschwappen zeigt sich als schnelles Rauschen um den echten
    Fuellstand - der EMA-Filter (FUEL_SMOOTH_TAU_S, tau=8s) soll die
    Schwankung deutlich daempfen, aber einem echten Stufenwechsel (Tanken)
    binnen weniger Sekunden folgen."""
    import math

    client = FakeSnapshotClient()
    screen = dash_gui.DriveScreen(client)

    # Fuel_Tank ist der Geberwert vor der Liter-/Prozent-Umrechnung - Mittelwert
    # hier so gewaehlt, dass fuel_pct um 50% herum schwankt.
    base_raw = _fuel_raw_for_pct(50.0)
    readings = []
    for i in range(240):  # 8s bei 30Hz
        noisy_raw = base_raw + 4.0 * math.sin(i * 1.3)  # schnelles Schwappen
        client.set(158, "Fuel_Tank", noisy_raw)
        screen.refresh()
        readings.append(screen._fuel_smooth)

    raw_values = [dash_gui._fuel_pct_from_liters(
                      dash_gui.FUEL_SENSOR_L0
                      + dash_gui.FUEL_SENSOR_L_PER_RAW * (base_raw + 4.0 * math.sin(i * 1.3)))
                  for i in range(240)]
    tail_raw = raw_values[-60:]
    tail_smoothed = readings[-60:]
    raw_spread = max(tail_raw) - min(tail_raw)
    smoothed_spread = max(tail_smoothed) - min(tail_smoothed)
    assert smoothed_spread < raw_spread * 0.5, (smoothed_spread, raw_spread)

    # Ein echter Sprung (z.B. Tanken) muss trotzdem durchkommen, nicht auf
    # ewig weggeglaettet werden.
    client.set(158, "Fuel_Tank", _fuel_raw_for_pct(90.0))
    for _ in range(720):  # weitere 24s (~3 Tau, ~95% Annaeherung)
        screen.refresh()
    assert screen._fuel_smooth > 80.0, screen._fuel_smooth


def test_fuel_card_shows_backend_liters_unsmoothed_and_maps_45l_to_100_and_9_5l_to_0():
    """Nutzerwunsch 04.11.2026: voll = 45 l = 100 %, 9,5 l Rest = 0 %. Liefert can_backend.py
    "fuel_liters" (Zaehlerintegration), zeigt die Kachel ihn sofort, ohne die Geber-Glaettung -
    und der gesaettigte Geber (42,8 l) spielt dann keine Rolle mehr."""
    assert dash_gui._fuel_pct_from_liters(45.0) == 100.0
    assert dash_gui._fuel_pct_from_liters(9.5) == 0.0
    assert dash_gui._fuel_pct_from_liters(5.0) == 0.0
    assert abs(dash_gui._fuel_pct_from_liters(27.25) - 50.0) < 1e-9

    class Client(FakeSnapshotClient):
        snap = {}

        def snapshot(self):
            return self.snap

    client = Client()
    screen = dash_gui.DriveScreen(client)
    client.set(158, "Fuel_Tank", 36.2)            # Geber gesaettigt
    client.snap = {"fuel_liters": 10.0}
    screen.refresh()
    client.snap = {"fuel_liters": 45.0}           # Volltanken erkannt
    screen.refresh()
    assert screen._fuel_smooth == 100.0
    assert screen.fuel_card.value_label.text.startswith("100")
    assert screen.fuel_card.sub_label.text == "45,0 l"
    client.snap = {"fuel_liters": 44.0}
    screen.refresh()
    assert abs(screen._fuel_smooth - 100.0 * 34.5 / 35.5) < 1e-9

    client.snap = {}                              # aelteres Backend: Geber-Ersatzweg
    screen.on_pre_enter()
    screen.refresh()
    assert abs(screen._fuel_smooth - dash_gui._fuel_pct_from_liters(3.0 + 1.10 * 36.2)) < 1e-9
    assert screen.fuel_card.sub_label.text == "42,8 l"


def test_shiftlight_colors_cover_the_narrow_orange_zone():
    """Regression: bei 16 LEDs ueber 4000-8000rpm (250rpm/LED) faellt die nur
    100rpm breite Orange-Zone (7400-7500) durchs Punktraster, wenn man jede
    LED nur an ihrem exakten rpm-Wert einfaerbt - keine LED trifft je
    hinein. _rpm_zone_color_range() faerbt stattdessen ueber den von der LED
    abgedeckten Bereich, damit Orange sichtbar bleibt."""
    span = dash_gui.DRIVE_RPM_MAX - dash_gui.DRIVE_SHIFTLIGHT_MIN
    step = span / dash_gui.DRIVE_SHIFTLIGHT_N
    colors = []
    for i in range(dash_gui.DRIVE_SHIFTLIGHT_N):
        lo = dash_gui.DRIVE_SHIFTLIGHT_MIN + i * step
        colors.append(dash_gui._rpm_zone_color_range(lo, lo + step))
    assert dash_gui.ORANGE in colors
    assert colors.count(dash_gui.RED) >= 1
    assert colors.count(dash_gui.YELLOW) >= 1
    assert colors.count(dash_gui.GREEN) >= 1
    # Reihenfolge bleibt aufsteigend: gruen -> gelb -> orange -> rot, keine LED
    # springt zurueck auf eine "kaeltere" Farbe.
    severity = {dash_gui.GREEN: 0, dash_gui.YELLOW: 1, dash_gui.ORANGE: 2, dash_gui.RED: 3}
    levels = [severity[c] for c in colors]
    assert levels == sorted(levels)


def test_limiter_active_needs_all_three_conditions():
    """RPM>7000 & Vollgas & Drosselklappe trotzdem zu - siehe die 5 im CAN-Log
    bestaetigten ECU-Limiter-Eingriffe (docs/status/can-bus.md)."""
    assert dash_gui._is_limiter_active(7300, 100, 48)
    assert not dash_gui._is_limiter_active(6900, 100, 48)   # RPM zu niedrig
    assert not dash_gui._is_limiter_active(7300, 50, 48)    # Pedal nicht voll
    assert not dash_gui._is_limiter_active(7300, 100, 92)   # Drosselklappe noch offen
    assert not dash_gui._is_limiter_active(None, 100, 48)   # fehlender Kanal


def test_limiter_blink_toggles_over_time():
    hz = dash_gui.LIMITER_BLINK_HZ
    period = 1.0 / hz
    assert dash_gui._blink_on(0.0, hz) != dash_gui._blink_on(period / 2, hz)
    assert dash_gui._blink_on(0.0, hz) == dash_gui._blink_on(period, hz)


def test_gear_label_shows_reverse_neutral_and_first_at_standstill():
    """Werte wie sie can_backend.py liefert (decode_choices: Select/Position als Text, Position
    ohne VAL_-Eintrag als Zahl). MT_Gear_Actual ist im Stand/R 0 und nach Zuendung EIN 7."""
    label = dash_gui._gear_label
    assert label(1, "InGear", 0, "N/1st") == "R"
    assert label(0, "Neutral", 0, "N/1st") == "N"
    assert label(0, "Neutral", 7, "N/1st") == "N"          # Initwert 7 ist kein R
    assert label(0, "InGear", 0, "N/1st") == "1"            # 1. Gang im Stand
    assert label(0, "InGear", 0, 20) == "1"                 # Anfahren, Kupplung schleift
    assert label(0, "InGear", 3, "3rd") == "3"
    assert label(0, "InGear", 0, 9) is None                 # Kupplung beim Schalten getreten
    assert label(None, None, None, None) is None
    assert label(0, "Neutral", 4, "N/1st", clutch_raw=150, speed=80) is None  # Schalten
    assert label(0, "Neutral", 0, "N/1st", clutch_raw=150, speed=0) == "N"     # Ampel
    assert label(0, "Neutral", 4, "N/1st", clutch_raw=0, speed=80) == "N"      # rollt in N


def test_gear_display_keeps_last_gear_while_clutch_pressed():
    client = FakeSnapshotClient()
    client.set(357, "MT_Gear_Select", "InGear")
    client.set(253, "MT_Gear_Actual", 2)
    client.set(357, "MT_Gear_Position", "2nd")
    screen = dash_gui.DriveScreen(client)
    screen.refresh()
    assert screen.gear_value.text == "2"
    client.set(253, "MT_Gear_Actual", 0)
    client.set(357, "MT_Gear_Position", 9)
    screen.refresh()
    assert screen.gear_value.text == "2"
    client.set(159, "ReverseGear_IC", 1)
    screen.refresh()
    assert screen.gear_value.text == "R"


def test_gas_card_shows_throttle_in_green_only_while_cruise_holds_the_pedal():
    """Tempomat regelt + Pedal losgelassen -> Drosselklappe in Gruen; sobald der
    Fahrer selbst Gas gibt oder der Tempomat aus ist -> APP in Normalfarbe."""
    assert dash_gui._gas_card_source(0.4, 23.0, True) == (23.0, dash_gui.GREEN)
    assert dash_gui._gas_card_source(None, 23.0, True) == (23.0, dash_gui.GREEN)  # APP stale
    assert dash_gui._gas_card_source(35.0, 40.0, True) == (35.0, dash_gui.TEXT)   # Fahrer gibt Gas
    assert dash_gui._gas_card_source(0.4, 23.0, False) == (0.4, dash_gui.TEXT)    # Tempomat aus
    assert dash_gui._gas_card_source(0.4, None, True) == (0.4, dash_gui.TEXT)     # ETC-Poll stale


def test_cruise_active_prefers_0x0fd_flag_and_falls_back_to_0x165():
    assert dash_gui._cruise_active(0, 141) is True     # Flag gewinnt (0 = regelt)
    assert dash_gui._cruise_active(1, 149) is False
    assert dash_gui._cruise_active(None, 149) is True  # alte DBC: Rueckfall
    assert dash_gui._cruise_active(None, 141) is False
    assert dash_gui._cruise_active(None, None) is False


def test_metric_card_set_value_applies_color_and_resets_to_dim_on_none():
    card = dash_gui.MetricCard("GASPEDAL", unit="%", bar_color=dash_gui.GREEN)
    card.set_value(23.0, dash_gui.GREEN)
    assert card.value_label.text == "23%"
    assert tuple(card.value_label.color) == dash_gui.GREEN
    card.set_value(40.0)
    assert tuple(card.value_label.color) == dash_gui.TEXT
    card.set_value(None)
    assert card.value_label.text == "–"
    assert tuple(card.value_label.color) == dash_gui.TEXT_DIM


def test_clock_source_ntp_then_rtc_then_unknown():
    """Seit 28.09. RTC: offline gebootet ist die Uhr trotzdem richtig -> gruen "RTC" statt rot."""
    if dash_gui is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        ntp, rtc = os.path.join(tmp, "synchronized"), os.path.join(tmp, "since_epoch")
        assert dash_gui.clock_source(ntp, rtc) == ("UHR  ?", False)        # keine RTC
        with open(rtc, "w") as fh:
            fh.write("946685210\n")                                         # leere Zelle: 2000-01-01
        assert dash_gui.clock_source(ntp, rtc) == ("UHR  ?", False)
        with open(rtc, "w") as fh:
            fh.write("1790596327\n")
        assert dash_gui.clock_source(ntp, rtc) == ("RTC  OK", True)
        open(ntp, "w").close()
        assert dash_gui.clock_source(ntp, rtc) == ("NTP  SYNC", True)



def test_load_plugins_skips_broken_and_keeps_good_ones():
    with tempfile.TemporaryDirectory() as tmp:
        for name, code in (("good", "import helper\nTITLE = helper.T\ndef create_screen(name, on_back): return name\n"),
                           ("broken", "raise RuntimeError('kaputt')\n"),
                           ("incomplete", "TITLE = 'x'\n")):
            os.makedirs(os.path.join(tmp, name))
            with open(os.path.join(tmp, name, "mx5_plugin.py"), "w") as f:
                f.write(code)
        with open(os.path.join(tmp, "good", "helper.py"), "w") as f:
            f.write("T = 'Gut'\n")  # Plugin importiert eigenes Modul daneben
        os.makedirs(os.path.join(tmp, "no_entry"))
        found = dash_gui.load_plugins(tmp)
    assert [(n, m.TITLE) for n, m in found] == [("good", "Gut")], found


def test_plugin_screen_shown_until_closed_and_logging_wins():
    app = FakeApp({})
    app._plugin = "plugin:ets2"
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "plugin:ets2"
    app._snap = {"logging": True}
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "drive" and app._plugin is None
    app._snap = {}
    dash_gui.MX5DashApp.update_state(app)
    assert app.sm.current == "status"  # nach der Fahrt nicht zurueck ins Plugin


def test_plugin_tick_refreshes_only_visible_plugin_and_closes_it_on_error():
    class Boom:
        calls = 0

        def refresh(self, dt):
            Boom.calls += 1
            raise ValueError("Plugin-Fehler")

    app = FakeApp({})
    app.plugin_screens = {"plugin:x": Boom()}
    app.update_state = lambda *_: dash_gui.MX5DashApp.update_state(app)
    app.close_plugin = lambda: dash_gui.MX5DashApp.close_plugin(app)
    dash_gui.MX5DashApp._plugin_tick(app, 1 / 30)
    assert Boom.calls == 0  # kein Plugin offen
    dash_gui.MX5DashApp.open_plugin(app, "plugin:x")
    assert app.sm.current == "plugin:x"
    dash_gui.MX5DashApp._plugin_tick(app, 1 / 30)
    assert Boom.calls == 1 and app._plugin is None and app.sm.current == "status"

def test_sd_notify_ready_sends_ready_and_is_noop_without_socket():
    import socket
    assert "NOTIFY_SOCKET" not in os.environ   # beim Import entfernt, Kindprozesse erben es nicht
    saved = dash_gui._NOTIFY_SOCKET
    dash_gui._NOTIFY_SOCKET = None
    try:
        dash_gui._sd_notify_ready()             # ohne Socket (Handstart/Desktop): nichts
    finally:
        dash_gui._NOTIFY_SOCKET = saved
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "notify")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(path)
        try:
            dash_gui._sd_notify_ready(path)
            srv.settimeout(1)
            assert srv.recv(64) == b"READY=1"
        finally:
            srv.close()


if __name__ == "__main__":
    if dash_gui is None:
        print("kein Kivy installiert - dash_gui-Tests uebersprungen")
        sys.exit(0)
    test_logging_without_rpm_stays_on_drive()
    test_drive_tick_renders_only_while_drive_screen_is_visible()
    test_snapshot_client_reports_backend_down_instead_of_freezing_last_snapshot()
    test_snapshot_client_before_first_snapshot_is_waiting_not_error()
    test_snapshot_client_get_uses_the_backends_clock()
    test_status_screen_shows_backend_failure_and_hides_sim_button()
    test_rec_timer_uses_monotonic_elapsed_not_wall_clock()
    test_rpm_bar_only_recolors_changed_segments_and_matches_zones()
    test_rpm_bar_afterglow_fades_out_after_upshift()
    test_led_dot_recolors_without_rebuilding_canvas()
    test_fuel_smoothing_is_frame_rate_independent_and_resets_on_new_drive()
    test_fuel_card_shows_momentary_consumption_right_of_level()
    test_turn_signals_light_the_car_drawing_in_the_cars_own_rhythm()
    test_headlights_beams_and_brake_light_follow_0x09a_and_brake_switch()
    test_front_wheels_steer_with_the_steering_wheel_rear_wheels_do_not()
    test_traction_control_lights_rear_wheels_and_holds_short_pulses()
    test_rear_slip_without_intervention_lights_yellow_after_0_3_s_and_tcs_wins()
    test_every_signal_the_dash_reads_passes_the_backend_filter_and_exists()
    test_not_logging_falls_back_to_status()
    test_testmode_has_priority_over_logging()
    test_sim_start_twice_at_once_starts_one_canplayer()
    test_sim_loop_replays_whole_log_until_stopped()
    test_sim_stop_reaches_sim_from_earlier_dash()
    test_sim_log_choice_newest_first_without_stubs()
    test_sim_log_list_includes_unpacked_logs()
    test_sim_loop_plays_raw_log_and_falls_back_to_packed()
    test_sim_log_list_picks_up_logs_packed_after_dash_start()
    test_sim_stop_button_appears_on_drive_screen_only_while_sim_runs()
    test_gear_display_turns_baby_blue_when_clutch_not_closed()
    test_gear_label_shows_reverse_neutral_and_first_at_standstill()
    test_gear_display_keeps_last_gear_while_clutch_pressed()
    test_clock_source_ntp_then_rtc_then_unknown()
    test_fuel_gauge_smooths_out_tank_slosh()
    test_fuel_card_shows_backend_liters_unsmoothed_and_maps_45l_to_100_and_9_5l_to_0()
    test_shiftlight_colors_cover_the_narrow_orange_zone()
    test_limiter_active_needs_all_three_conditions()
    test_limiter_blink_toggles_over_time()
    test_gas_card_shows_throttle_in_green_only_while_cruise_holds_the_pedal()
    test_cruise_active_prefers_0x0fd_flag_and_falls_back_to_0x165()
    test_metric_card_set_value_applies_color_and_resets_to_dim_on_none()
    test_health_line_shows_what_the_tiles_display()
    test_gps_status_shows_each_state_of_the_logger()
    test_gps_status_counts_dead_logger_as_no_connection()
    test_status_bar_shows_gps_state()
    test_load_plugins_skips_broken_and_keeps_good_ones()
    test_plugin_screen_shown_until_closed_and_logging_wins()
    test_plugin_tick_refreshes_only_visible_plugin_and_closes_it_on_error()
    test_sd_notify_ready_sends_ready_and_is_noop_without_socket()
    print("ok")
