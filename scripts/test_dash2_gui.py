"""Selbsttest fuer dash2_gui.py (Dash 2, skalierbar).

1. Eigene Tests: Skalenrechnung und dass Groessen/Schrift/Rahmen dem Skalenfaktor folgen.
2. Alle Tests aus test_dash_gui.py noch einmal, mit den Dash-2-Widgets und -Screens statt denen aus
   Dash 1 (dieselbe Logik muss auf dem neuen Layout gleich funktionieren).

Pixelgleichheit bei 1920x1080 prueft das hier nicht (braucht ein Fenster) - siehe Logbuch 30.11.2026.
Ohne Kivy wird der Test uebersprungen, wie test_dash_gui.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import dash_gui
    import dash2_gui
    import test_dash_gui
except ImportError:
    dash2_gui = None


def test_fit_scale_keeps_16_9_centered():
    assert dash2_gui.fit_scale(1920, 1080) == (1.0, (0.0, 0.0))
    s, (x, y) = dash2_gui.fit_scale(1024, 600)  # 7"-Panel: Hoehe hat Luft, Raender oben/unten
    assert abs(s - 1024 / 1920) < 1e-9 and x == 0 and abs(y - 12) < 1e-9
    s, (x, y) = dash2_gui.fit_scale(2560, 1080)  # breiter als 16:9: Raender links/rechts
    assert s == 1.0 and x == 320 and y == 0


def test_scaled_follows_scale_changes_and_is_identity_at_1080p():
    lbl = dash2_gui.label("X", 18, size_hint_y=None, height=26)
    assert lbl.font_size == dash2_gui.sp(18) and lbl.height == 26
    dash2_gui.UI.s = 0.5
    try:
        assert lbl.font_size == dash2_gui.sp(18) * 0.5 and lbl.height == 13
    finally:
        dash2_gui.UI.s = 1.0
    assert lbl.font_size == dash2_gui.sp(18) and lbl.height == 26


def test_panel_frame_scales_with_the_layout():
    panel = dash2_gui.Panel(padding=18, spacing=4)
    panel.size = (400, 300)
    assert panel.padding == [18, 18, 18, 18] and abs(panel._border.width - 1.2) < 1e-6  # Kivy: float32
    dash2_gui.UI.s = 0.5
    try:
        assert panel.padding == [9, 9, 9, 9] and panel.spacing == 2
        assert abs(panel._border.width - 0.6) < 1e-6 and panel._bg.radius[0] == (4.0, 4.0)
    finally:
        dash2_gui.UI.s = 1.0


def test_speed_divider_is_as_wide_as_188_in_the_hero_font():
    divider = dash2_gui._SpeedDivider()
    full = dash_gui._measure_text_width("188", "205sp", bold=True)
    assert divider.size[0] == full and divider.size[1] == 3
    dash2_gui.UI.s = 0.5
    try:
        assert abs(divider.size[0] - full / 2) <= 2 and divider.size[1] == 1.5
    finally:
        dash2_gui.UI.s = 1.0


def test_status_screen_has_no_testmode_button():
    screen = dash2_gui.StatusScreen(test_dash_gui.FakeSnapshotClient())
    assert not hasattr(screen, "test_button")
    screen.set_logging_extras_visible(True)
    assert screen.pedal_row in screen._extras.children and len(screen._extras.children) == 3


class _AutoPlugin:
    """Plugin-Modul-Ersatz mit wants_screen(); want steuert der Test."""

    def __init__(self, want=False):
        self.want = want

    def wants_screen(self):
        if isinstance(self.want, Exception):
            raise self.want
        return self.want


def _auto_app(snap, **auto):
    app = test_dash_gui.FakeApp(snap)
    app._auto_plugins = {f"plugin:{n}": m for n, m in auto.items()}
    app._auto_dismissed = set()
    app.update_state = lambda *_: dash2_gui.MX5DashApp.update_state(app)
    app.close_plugin = lambda: dash2_gui.MX5DashApp.close_plugin(app)
    return app


def test_auto_plugin_shows_itself_while_it_wants_and_drive_wins():
    bbq = _AutoPlugin()
    app = _auto_app({}, bbq=bbq)
    app.update_state()
    assert app.sm.current == "status"
    bbq.want = True
    app.update_state()
    assert app.sm.current == "plugin:bbq"
    app._snap = {"logging": True}  # Zuendung an: Fahrt geht vor
    app.update_state()
    assert app.sm.current == "drive"
    app._snap = {}
    app.update_state()
    assert app.sm.current == "plugin:bbq"  # danach wieder da, solange es will
    bbq.want = False
    app.update_state()
    assert app.sm.current == "status"


def test_swipe_left_opens_pi_screen_even_while_driving():
    assert dash2_gui.swipe_direction(-400, 50, 1920) == "left"
    assert dash2_gui.swipe_direction(400, -50, 1920) == "right"
    assert dash2_gui.swipe_direction(-200, 0, 1920) is None  # zu kurz (Tippen, Scrollen)
    assert dash2_gui.swipe_direction(-500, 400, 1920) is None  # eher senkrecht
    app = _auto_app({"logging": True})
    app._pi_info = False
    app._on_swipe = lambda d: dash2_gui.MX5DashApp._on_swipe(app, d)
    app.update_state()
    assert app.sm.current == "drive"
    app._on_swipe("left")
    assert app.sm.current == "pi"
    app.update_state()
    assert app.sm.current == "pi"  # Fahrt holt den Pi-Screen nicht weg
    app._on_swipe("right")
    assert app.sm.current == "drive"


def test_pi_info_screen_builds_and_shows_values():
    screen = dash2_gui.PiInfoScreen(name="pi")
    screen.info.data = screen.info.collect()
    screen.info.data.update(wifi={"ssid": "x", "signal": 60, "freq": "5 GHz", "ip": "1.2.3.4"},
                            bt_powered=True, bt_devices=["OnePlus"], temp_c=82.0)
    screen.refresh()
    assert screen.wifi.value.text == "x" and screen.bt.detail.text == "OnePlus"
    assert list(screen.temp.value.color) == list(dash2_gui.RED)
    suffix = dash2_gui.pi_health_suffix({"temp_c": 61.3, "throttled": (["Unterspannung"], ["Unterspannung"])})
    assert suffix == " pi_temp=61.3 drossel=['Unterspannung'] drossel_seit_boot=['Unterspannung']", suffix
    assert dash2_gui.pi_health_suffix({}) == " pi_temp=None drossel=None drossel_seit_boot=None"


def test_closed_auto_plugin_stays_closed_until_it_stopped_wanting():
    bbq = _AutoPlugin(True)
    app = _auto_app({}, bbq=bbq)
    app.update_state()
    app.close_plugin()  # Nutzer tippt "Zurueck"
    assert app.sm.current == "status"
    app.update_state()
    assert app.sm.current == "status"
    bbq.want = False
    app.update_state()
    bbq.want = True  # naechstes Grillen
    app.update_state()
    assert app.sm.current == "plugin:bbq"


def test_button_plugin_opened_by_hand_wins_over_auto_plugin():
    app = _auto_app({}, bbq=_AutoPlugin(True))
    dash2_gui.MX5DashApp.open_plugin(app, "plugin:ets2")
    assert app.sm.current == "plugin:ets2"
    app.close_plugin()
    assert app.sm.current == "plugin:bbq"  # danach zeigt sich das wartende


def test_failing_wants_screen_counts_as_false():
    app = _auto_app({}, bbq=_AutoPlugin(RuntimeError("kaputt")))
    app.update_state()
    assert app.sm.current == "status"


_PROBE_PLUGIN = '''
import sys
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.screenmanager import Screen
import dash2_gui

TITLE = "Probe"
BUTTON = False

def _report(_dt):
    main = sys.modules["__main__"]
    print("PROBE", dash2_gui.UI is main.UI, dash2_gui.UI.s == main.UI.s, flush=True)
    App.get_running_app().stop()

def create_screen(name, on_back):
    Clock.schedule_once(_report, 2)
    return Screen(name=name)
'''


def test_plugin_importing_dash2_gui_sees_the_running_scale():
    """Als Skript gestartet ist Dash 2 "__main__"; ein Plugin mit "import dash2_gui" bekam bis 30.11. eine
    zweite Kopie mit eigenem UI (Faktor fest 1,0). Braucht ein Display, startet das echte Skript."""
    import subprocess
    import tempfile
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        print("kein Display - Skript-Test uebersprungen")
        return
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "plugins", "probe"))
        with open(os.path.join(tmp, "plugins", "probe", "mx5_plugin.py"), "w") as f:
            f.write(_PROBE_PLUGIN)
        env = dict(os.environ, MX5_FULLSCREEN="0", MX5_LOG_DIR=tmp, KIVY_NO_ARGS="1",
                   MX5_PLUGIN_DIR=os.path.join(tmp, "plugins"), MX5_DASH_UDP_PORT="51299")
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dash2_gui.py")
        out = subprocess.run([sys.executable, script], env=env, capture_output=True, text=True,
                             timeout=60, cwd=tmp).stdout
    assert "PROBE True True" in out, out[-2000:]


# --- Dash-1-Tests auf Dash-2-Klassen -------------------------------------------------------

def _status_screen(client, on_start_test=None, **kwargs):  # Dash 2 hat keinen Testmodus mehr
    return dash2_gui.StatusScreen(client, **kwargs)


DASH2_CLASSES = {
    "DriveScreen": dash2_gui.DriveScreen if dash2_gui else None,
    "StatusScreen": _status_screen,
    "MetricCard": dash2_gui.MetricCard if dash2_gui else None,
    "TpmsCarView": dash2_gui.TpmsCarView if dash2_gui else None,
    "StatusBar": dash2_gui.StatusBar if dash2_gui else None,
    "ShiftLightRow": dash2_gui.ShiftLightRow if dash2_gui else None,
    "RpmBar": dash2_gui.RpmBar if dash2_gui else None,
    "PedalRow": dash2_gui.PedalRow if dash2_gui else None,
    "LiveGrid": dash2_gui.LiveGrid if dash2_gui else None,
}


def run_dash1_tests_on_dash2():
    """-> Anzahl gelaufener Tests. Tauscht die Klassen in dash_gui nur fuer die Laufzeit."""
    originals = {name: getattr(dash_gui, name) for name in DASH2_CLASSES}
    tests = [getattr(test_dash_gui, n) for n in dir(test_dash_gui) if n.startswith("test_")]
    try:
        for name, cls in DASH2_CLASSES.items():
            setattr(dash_gui, name, cls)
        for test in tests:
            try:
                test()
            except Exception as exc:
                raise AssertionError(f"{test.__name__} mit Dash 2: {exc!r}") from exc
    finally:
        for name, cls in originals.items():
            setattr(dash_gui, name, cls)
    return len(tests)


def test_dash1_tests_pass_with_dash2_widgets():
    assert run_dash1_tests_on_dash2() >= 40


if __name__ == "__main__":
    if dash2_gui is None:
        print("kein Kivy installiert - dash2_gui-Tests uebersprungen")
        sys.exit(0)
    test_fit_scale_keeps_16_9_centered()
    test_scaled_follows_scale_changes_and_is_identity_at_1080p()
    test_panel_frame_scales_with_the_layout()
    test_speed_divider_is_as_wide_as_188_in_the_hero_font()
    test_status_screen_has_no_testmode_button()
    test_auto_plugin_shows_itself_while_it_wants_and_drive_wins()
    test_swipe_left_opens_pi_screen_even_while_driving()
    test_pi_info_screen_builds_and_shows_values()
    test_closed_auto_plugin_stays_closed_until_it_stopped_wanting()
    test_button_plugin_opened_by_hand_wins_over_auto_plugin()
    test_failing_wants_screen_counts_as_false()
    test_plugin_importing_dash2_gui_sees_the_running_scale()
    print(f"ok ({run_dash1_tests_on_dash2()} Dash-1-Tests mit Dash-2-Widgets)")
