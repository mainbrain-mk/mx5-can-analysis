"""
Dash 2: dasselbe Renncockpit wie dash_gui.py (Dash 1), aber mit der Fenstergroesse skalierbar
(Nutzerwunsch 30.11.2026: 10"-Panel, Test als 7" mit 1024x600 im Fenster sah zerschossen aus -
Dash 1 rechnet in festen Pixeln fuer 1920x1080).

Prinzip: jede feste Groesse aus Dash 1 (Hoehen, Breiten, Abstaende, Schriftgroessen, Radien,
Strichstaerken) gilt als Wert bei 1920x1080 und wird mit s = min(B/1920, H/1080) multipliziert.
Die Schrift wird dabei in der neuen Groesse gerastert (bleibt scharf), nicht als Bild gestaucht.
Das Dash liegt als 16:9-Flaeche mittig im Fenster (Proportionen bleiben, bei anderem
Seitenverhaeltnis Raender in Hintergrundfarbe). Bei 1920x1080 ist s = 1: dasselbe Bild wie Dash 1.

Logik (refresh, Simulation, Zustandswechsel, Plugins) kommt unveraendert aus dash_gui.py - hier
stehen nur die Layouts. Den Testmodus (Checkliste) hat Dash 2 nicht mehr: ungenutzt (Nutzer 30.11.). Zurueck auf Dash 1: MX5_DASH=1 im Autostart (siehe canlogs-autostart.sh).

Plugins bauen ihre Screens selbst und skalieren nur, wenn sie dash2_gui.UI.s beachten. Neu in Dash 2: Plugins
ohne Knopf, die sich selbst zeigen (BUTTON/wants_screen, siehe MX5DashApp.update_state).
"""
import os
import sys
import weakref

# Als Skript gestartet heisst dieses Modul "__main__". Ein "import dash2_gui" in einem Plugin laedt sonst eine
# zweite Kopie mit eigenem UI, deren Skalierung nie wechselt (30.11. an einem Plugin aufgefallen). Darum
# gleich zu Beginn unter dem echten Namen eintragen, vor dem Laden der Plugins.
if __name__ == "__main__":
    sys.modules.setdefault("dash2_gui", sys.modules[__name__])

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import dash_gui as d1
from dash_gui import (  # noqa: F401  (Konstanten fuer Plugins/Tests ueber dash2_gui erreichbar)
    BG, BLUE, CARD_BG, GREEN, LIGHT_YELLOW, MX5_LOGO_FONT, ORANGE, RED, SILVER, SIM_BUTTON_BG,
    TEXT, TEXT_DIM, YELLOW, CAR_LINE, CAR_TOP_VIEW_PNG, DRIVE_SHIFTLIGHT_N, PLUGIN_SCREEN_PREFIX,
    Clock, Window, Color, Rectangle, BoxLayout, AnchorLayout, FloatLayout, GridLayout, Widget,
    Label, Button, Image, ScrollView, ScreenManager, Screen, NoTransition,
    FillBar, LedDot, SnapshotClient, SimController, load_plugins, _HDivider, _measure_text_width,
    _log_first_frame,
)
from kivy.event import EventDispatcher
from kivy.metrics import sp
from kivy.properties import NumericProperty

BASE_W, BASE_H = 1920, 1080
# Dash-1-Basisklassen fest gebunden: test_dash2_gui.py tauscht dash_gui.<Klasse> gegen die Dash-2-Klasse,
# ein Aufruf ueber d1.<Klasse>.__init__ liefe dann in sich selbst.
_Panel1, _TpmsCarView1 = d1.Panel, d1.TpmsCarView


class _UiScale(EventDispatcher):
    s = NumericProperty(1.0)


UI = _UiScale()
_SCALED = weakref.WeakKeyDictionary()  # Widget -> {Attribut: Wert bei 1920x1080}


def fit_scale(win_w, win_h):
    """Fenstergroesse -> (s, (x, y) der 16:9-Flaeche, mittig)."""
    s = min(win_w / BASE_W, win_h / BASE_H)
    return s, ((win_w - BASE_W * s) / 2, (win_h - BASE_H * s) / 2)


def _scaled_value(key, value, s):
    if key == "font_size":
        return sp(value) * s
    if isinstance(value, (tuple, list)):
        return [v * s for v in value]
    return value * s


def scaled(widget, **base):
    """Setzt Attribute auf Wert(1920x1080) * s und haelt sie bei jedem Skalenwechsel nach.
    font_size in sp wie "18sp" in Dash 1, alles andere in Pixeln. Mehrfach aufrufbar."""
    _SCALED.setdefault(widget, {}).update(base)
    for key, value in base.items():
        setattr(widget, key, _scaled_value(key, value, UI.s))
    return widget


def _rescale_all(_inst, s):
    for widget, base in list(_SCALED.items()):
        for key, value in base.items():
            setattr(widget, key, _scaled_value(key, value, s))


UI.bind(s=_rescale_all)


def label(text="", font=18, **kw):
    """Label mit skalierter Schrift; height/width/padding aus kw ebenfalls skaliert."""
    sized = {k: kw.pop(k) for k in ("height", "width", "size") if k in kw}
    return scaled(Label(text=text, **kw), font_size=font, **sized)


# --- Widgets: Dash-1-Klassen mit skalierten Groessen ---------------------------------------
# Jeweils nur __init__ neu (Layout); update/set_*/refresh erben aus dash_gui.py. Basis-__init__ explizit
# statt super(): sonst liefe ueber die MRO der Dash-1-Aufbau mit festen Pixeln mit.

class Panel(d1.Panel):
    RADIUS, LINE_W = 8, 1.2

    def __init__(self, **kwargs):
        sizes = {k: kwargs.pop(k) for k in ("padding", "spacing") if k in kwargs}
        _Panel1.__init__(self, **kwargs)
        scaled(self, **sizes)
        UI.bind(s=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        s = UI.s
        self._bg.pos, self._bg.size, self._bg.radius = self.pos, self.size, [self.RADIUS * s]
        self._border.width = self.LINE_W * s
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, self.RADIUS * s)


class MetricCard(Panel, d1.MetricCard):
    def __init__(self, title, unit="", bar_color=None, bar_max=100, value_fmt="{:.0f}", side=False,
                 **kwargs):
        Panel.__init__(self, padding=(14, 10), spacing=2, **kwargs)
        self.unit = unit
        self.bar_max = bar_max
        self.value_fmt = value_fmt
        self.title_label = label(title, 18, color=TEXT_DIM, bold=True, size_hint_y=None, height=26,
                                 halign="left", valign="middle")
        self.title_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.value_label = label("–", 52, color=TEXT, bold=True, halign="left", valign="middle")
        self.value_label.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None) if side else s))
        self.add_widget(self.title_label)
        self.side_label = None
        if side:
            # Wie Dash 1: Hoehen folgen den Texturen (fit), skalieren also mit der Schrift.
            row = BoxLayout(orientation="horizontal")
            self.sub_label = label("", 52, color=TEXT, bold=True, size_hint_y=None, height=0, halign="left")
            self.sub_label.bind(width=lambda w, width: setattr(w, "text_size", (width, None)))
            self.value_label.size_hint_y = None
            main = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
            main.add_widget(self.value_label)
            main.add_widget(self.sub_label)
            main_anchor = AnchorLayout(anchor_x="left", anchor_y="center")
            main_anchor.add_widget(main)
            row.add_widget(main_anchor)
            self.side_label = label("", 52, color=TEXT, bold=True, size_hint_y=None, height=0)
            self.side_unit_label = label("", 20, color=TEXT_DIM, bold=True, size_hint_y=None, height=0)
            col = BoxLayout(orientation="vertical", size_hint=(None, None), size=(0, 0))
            for w in (self.side_label, self.side_unit_label):
                col.add_widget(w)
            anchor = AnchorLayout(anchor_x="right", anchor_y="center", size_hint_x=None, width=0)
            anchor.add_widget(col)

            def fit(*_args):
                value_w, side_h = self.side_label.texture_size
                unit_w, unit_h = self.side_unit_label.texture_size
                value_h = max(side_h, self.value_label.texture_size[1])
                line_h = max(unit_h, self.sub_label.texture_size[1])
                self.side_label.height = self.value_label.height = value_h
                main.height = value_h + line_h
                self.side_unit_label.height = self.sub_label.height = line_h
                col.size = (max(value_w, unit_w), value_h + line_h)
                anchor.width = col.width
            for w in (self.side_label, self.side_unit_label, self.sub_label, self.value_label):
                w.bind(texture_size=fit)
            row.add_widget(anchor)
            self.add_widget(row)
        else:
            self.add_widget(self.value_label)
        self.bar = None
        if bar_color is not None:
            self.bar = scaled(FillBar(color=bar_color, size_hint_y=None), height=8)
            self.add_widget(self.bar)


class ShiftLightRow(d1.ShiftLightRow):
    def __init__(self, **kwargs):
        BoxLayout.__init__(self, orientation="vertical", **kwargs)
        anchor = AnchorLayout(anchor_x="center", anchor_y="center")
        n, dot, gap = DRIVE_SHIFTLIGHT_N, self.DOT_SIZE, self.DOT_GAP
        dots_row = scaled(BoxLayout(orientation="horizontal", size_hint=(None, None)),
                          spacing=gap, size=(n * dot + (n - 1) * gap, dot))
        self.dots = []
        for _ in range(n):
            led = scaled(LedDot(size_hint=(None, None)), size=(dot, dot))
            dots_row.add_widget(led)
            self.dots.append(led)
        anchor.add_widget(dots_row)
        self.add_widget(anchor)


class _RpmBarCanvas(d1._RpmBarCanvas):
    def __init__(self, n_segments, **kwargs):
        super().__init__(n_segments, **kwargs)
        UI.bind(s=self._layout)

    def _layout(self, *_args):
        gap = self.GAP * UI.s
        seg_w = max(0.0, (self.width - gap * (self.n_segments - 1)) / self.n_segments)
        for i, rect in enumerate(self._rects):
            rect.pos = (self.x + i * (seg_w + gap), self.y)
            rect.size = (seg_w, self.height)


class _RpmScaleRow(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        for v in d1._RpmScaleRow.MARKS:
            rpm = v * 1000
            color = d1._rpm_zone_color(rpm) if rpm >= d1.DRIVE_RPM_YELLOW else TEXT_DIM
            frac = min(max(rpm / d1.DRIVE_RPM_MAX, 0.015), 0.985)
            self.add_widget(label(f"{v:g}", 20, bold=True, color=color, size_hint=(None, None),
                                  size=(60, 26), pos_hint={"center_x": frac, "top": 1.0}))


class RpmBar(Panel, d1.RpmBar):
    def __init__(self, **kwargs):
        Panel.__init__(self, padding=(20, 10), spacing=4, **kwargs)
        col_w = self.LEFT_COL_WIDTH
        scale_row = scaled(BoxLayout(orientation="horizontal", size_hint_y=None), height=26)
        scale_row.add_widget(scaled(Widget(size_hint_x=None), width=col_w))
        scale_row.add_widget(_RpmScaleRow())
        self.add_widget(scale_row)
        top = scaled(BoxLayout(orientation="horizontal", size_hint_y=None), height=84)
        left = scaled(BoxLayout(orientation="vertical", size_hint_x=None), width=col_w)
        self.rpm_value = label("0", 64, bold=True, color=TEXT, halign="left")
        self.rpm_value.bind(size=lambda w, s: setattr(w, "text_size", s))
        left.add_widget(label("RPM", 16, color=TEXT_DIM, size_hint_y=None, height=20, halign="left"))
        left.add_widget(self.rpm_value)
        top.add_widget(left)
        self.bar_widget = _RpmBarCanvas(self.N_SEGMENTS)
        top.add_widget(self.bar_widget)
        self.add_widget(top)


class TpmsCarView(Panel, d1.TpmsCarView):
    def __init__(self, **kwargs):
        # Dash-1-Aufbau (Bild, Leuchten, Raeder - alles relativ zur Kachel) und danach die festen
        # Groessen nachskalieren: die Eck-Labels werden dort ohne Referenz angelegt.
        _TpmsCarView1.__init__(self, **kwargs)
        UI.bind(s=self._redraw)
        self._redraw()
        scaled(self.title_label, font_size=36, height=52)
        for val, temp in self.corner_labels.values():
            col = val.parent
            head = col.children[-1]  # children umgekehrt: head zuerst angelegt
            scaled(col, size=(300, 176))
            scaled(head, font_size=32, height=40)
            scaled(val, font_size=64, height=84)
            scaled(temp, font_size=34, height=52)


class StatusBar(d1.StatusBar):
    def __init__(self, **kwargs):
        BoxLayout.__init__(self, orientation="horizontal", size_hint_y=None, **kwargs)
        scaled(self, height=40, padding=(20, 0), spacing=24)
        self.can_label = self._make_label()
        self.dbc_label = self._make_label()
        self.gps_label = self._make_label()
        self.ntp_label = self._make_label()
        self.log_label = self._make_label()
        self.clock_label = self._make_label()
        for w in (self.can_label, self.dbc_label, self.gps_label, self.ntp_label):
            self.add_widget(w)
        self.add_widget(Widget())
        self.add_widget(self.log_label)
        self.add_widget(self.clock_label)

    def _make_label(self):
        lbl = label("", 18, color=TEXT_DIM, size_hint_x=None, halign="left")
        lbl.bind(texture_size=lambda w, s: setattr(w, "width", s[0]))
        return lbl


class _SpeedDivider(_HDivider):
    """Roter Trenner unter km/h: Breite wie "188" in der Hero-Schrift (wie Dash 1), je Skala neu gemessen."""

    def __init__(self, **kwargs):
        super().__init__(color=RED, size_hint=(None, None), **kwargs)
        UI.bind(s=self._fit)
        self._fit()

    def _fit(self, *_args):
        s = UI.s
        self.size = (_measure_text_width("188", sp(205) * s, bold=True), 3 * s)


# --- Screens ----------------------------------------------------------------------------

def _screen_bg(screen, root, color):
    with root.canvas.before:
        color_instr = Color(*color)
        screen._bg_rect = Rectangle(pos=root.pos, size=root.size)
    root.bind(pos=lambda w, p: setattr(screen._bg_rect, "pos", p),
              size=lambda w, s: setattr(screen._bg_rect, "size", s))
    return color_instr


class DriveScreen(d1.DriveScreen):
    def __init__(self, client, **kwargs):
        Screen.__init__(self, **kwargs)
        self.client = client
        self.session_max_speed = 0.0
        self._fuel_smooth = None
        self._tcs_until = 0.0
        self._slip_since = None
        self._slip_until = 0.0
        self._status_bar_due = 0.0

        root = scaled(BoxLayout(orientation="vertical"), spacing=8, padding=(14, 6, 14, 4))
        _screen_bg(self, root, BG)
        self.add_widget(root)

        self.shiftlights = ShiftLightRow(size_hint_y=0.13)
        root.add_widget(self.shiftlights)

        mid = scaled(BoxLayout(orientation="horizontal", size_hint_y=0.42), spacing=10)
        root.add_widget(mid)

        speed_card = Panel(size_hint_x=0.22, padding=18, spacing=4)
        speed_card.add_widget(label("SPEED", 19, color=TEXT_DIM, bold=True, size_hint_y=None, height=26,
                                    halign="left"))
        self.speed_value = label("0", 205, bold=True, color=TEXT)
        speed_card.add_widget(self.speed_value)
        speed_card.add_widget(label("km/h", 32, color=TEXT_DIM, size_hint_y=None, height=40, halign="left"))
        divider_row = scaled(AnchorLayout(anchor_x="center", size_hint_y=None), height=10)
        divider_row.add_widget(_SpeedDivider())
        speed_card.add_widget(divider_row)
        vmax_row = scaled(BoxLayout(size_hint_y=None), height=46)
        vmax_row.add_widget(label("VMAX", 32, color=TEXT_DIM, halign="left"))
        self.vmax_value = label("0 km/h", 35, color=TEXT, bold=True, halign="right")
        vmax_row.add_widget(self.vmax_value)
        speed_card.add_widget(vmax_row)
        mid.add_widget(speed_card)

        gear_card = Panel(size_hint_x=0.18, padding=18, spacing=2)
        gear_card.add_widget(label("GEAR", 19, color=RED, bold=True, size_hint_y=None, height=26,
                                   halign="left"))
        self.gear_value = label("-", 205, bold=True, color=TEXT)
        gear_card.add_widget(self.gear_value)
        gear_card.add_widget(label("MX-5", 74, color=SILVER, font_name=MX5_LOGO_FONT, halign="center",
                                   size_hint_y=None, height=108))
        mid.add_widget(gear_card)

        stat_col = scaled(BoxLayout(orientation="vertical", size_hint_x=0.2), spacing=8)
        self.coolant_card = MetricCard("WASSER", unit="°C")
        self.oil_card = MetricCard("ÖLTEMP.", unit="°C")
        self.battery_card = MetricCard("BATTERIE", unit="V", value_fmt="{:.1f}", side=True)
        for card in (self.coolant_card, self.oil_card, self.battery_card):
            stat_col.add_widget(card)
        mid.add_widget(stat_col)

        self.tpms = TpmsCarView(size_hint_x=0.4)
        mid.add_widget(self.tpms)

        self.rpm_bar = RpmBar(size_hint_y=0.22)
        root.add_widget(self.rpm_bar)

        bottom = scaled(BoxLayout(orientation="horizontal", size_hint_y=0.23), spacing=10)
        self.gas_card = MetricCard("GASPEDAL", unit="%", bar_color=GREEN)
        self.brake_card = MetricCard("BREMSE", unit="%", bar_color=BLUE)
        self.lambda_card = MetricCard("LAMBDA", value_fmt="{:.2f}", side=True)
        cat_title = label("KATALYSATOR", 18, color=TEXT_DIM, bold=True, size_hint_y=None, height=26,
                          halign="left", valign="middle")
        cat_title.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.lambda_card.add_widget(cat_title)
        self.iat_card = MetricCard("ANSAUGLUFT", unit="°C")
        self.load_card = MetricCard("MOTORLAST", unit="%", bar_color=ORANGE)
        self.fuel_card = MetricCard("KRAFTSTOFF", unit="%", bar_color=YELLOW, side=True)
        self.consumption_bar = scaled(FillBar(color=LIGHT_YELLOW, size_hint_y=None), height=8)
        self.fuel_card.add_widget(self.consumption_bar, index=1)
        for c in (self.gas_card, self.brake_card, self.lambda_card, self.iat_card,
                  self.load_card, self.fuel_card):
            bottom.add_widget(c)
        root.add_widget(bottom)

        self.status_bar = StatusBar()
        root.add_widget(self.status_bar)


class LiveGrid(d1.LiveGrid):
    def __init__(self, client, **kwargs):
        BoxLayout.__init__(self, orientation="horizontal", **kwargs)
        scaled(self, spacing=16)
        self.client = client
        self.rows = []
        half = (len(d1.LIVE_SIGNALS) + 1) // 2
        for col_signals in (d1.LIVE_SIGNALS[:half], d1.LIVE_SIGNALS[half:]):
            col = scaled(BoxLayout(orientation="vertical"), spacing=2)
            for name, can_id, signal in col_signals:
                row = scaled(BoxLayout(orientation="horizontal", size_hint_y=None), height=20)
                name_lbl = label(name + ":", 13, color=TEXT_DIM, halign="left")
                val_lbl = label("–", 13, color=TEXT, halign="right", bold=True)
                for lbl in (name_lbl, val_lbl):
                    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
                row.add_widget(name_lbl)
                row.add_widget(val_lbl)
                col.add_widget(row)
                self.rows.append((can_id, signal, val_lbl))
            self.add_widget(col)


class PedalRow(d1.PedalRow):
    def __init__(self, client, **kwargs):
        BoxLayout.__init__(self, orientation="horizontal", size_hint_y=None, **kwargs)
        scaled(self, spacing=10, height=90)
        self.client = client
        self.cards = []
        for spec in d1.PEDAL_GAUGES_STATUS:
            card = MetricCard(spec["label"], unit=spec["unit"])
            self.add_widget(card)
            self.cards.append((spec, card))


class StatusScreen(d1.StatusScreen):
    def __init__(self, client, plugins=(), on_open_plugin=None, **kwargs):
        Screen.__init__(self, **kwargs)
        self.client = client
        root = FloatLayout()
        self._bg_color = _screen_bg(self, root, BG)
        self.add_widget(root)

        col = scaled(BoxLayout(orientation="vertical", size_hint=(1, 1)), spacing=14, padding=24)
        root.add_widget(col)

        self.state_label = label("", 46, bold=True, color=TEXT, halign="center", size_hint_y=0.32)
        col.add_widget(self.state_label)
        self.error_label = label("", 16, color=TEXT, halign="center", size_hint_y=None, height=24)
        col.add_widget(self.error_label)

        self._test_button_visible = False  # Name aus Dash 1 (refresh): Zusatzzeilen bei laufendem Log sichtbar

        self.pedal_row = PedalRow(client)
        self.live_grid = LiveGrid(client, size_hint_y=0.34)
        self.tpms = TpmsCarView(size_hint_y=0.34)

        self._extras = scaled(BoxLayout(orientation="vertical", size_hint_y=None, height=0), spacing=10)
        col.add_widget(self._extras)

        self.sim = SimController()
        self._sim_logs = {}
        self._sim_logs_at = 0.0
        self.sim_choice = None
        self._sim_rows = {}
        self.sim_list = scaled(GridLayout(cols=1, size_hint_y=None), spacing=6)
        self.sim_list.bind(minimum_height=self.sim_list.setter("height"))
        self.sim_scroll = scaled(ScrollView(size_hint_x=0.62, scroll_type=["bars", "content"],
                                            bar_color=(*TEXT[:3], 0.7), bar_inactive_color=(*TEXT[:3], 0.35)),
                                 bar_width=14)
        self.sim_scroll.add_widget(self.sim_list)
        self.sim_button = scaled(Button(text="", bold=True, halign="center", background_normal="",
                                        background_color=SIM_BUTTON_BG), font_size=30)
        self.sim_button.bind(size=lambda b, s: setattr(b, "text_size", (s[0] - 30 * UI.s, None)))
        self.sim_button.bind(on_release=lambda *_: self._on_sim_button())
        self._set_sim_button_idle()
        self._sim_right = scaled(BoxLayout(orientation="vertical", size_hint_x=0.38), spacing=14)
        self._sim_right.add_widget(self.sim_button)
        self._sim_area = scaled(BoxLayout(orientation="horizontal", size_hint_y=None, height=0), spacing=16)
        self._sim_button_visible = False
        col.add_widget(self._sim_area)

        self._plugin_buttons = None
        if plugins:
            self._plugin_buttons = scaled(BoxLayout(orientation="horizontal", size_hint_y=None),
                                          spacing=16, height=72)
            for name, title in plugins:
                btn = scaled(Button(text=title, bold=True, background_normal="", background_color=CARD_BG),
                             font_size=26)
                btn.bind(on_release=lambda _b, n=name: on_open_plugin(n))
                self._plugin_buttons.add_widget(btn)
            self._plugin_row = scaled(BoxLayout(orientation="horizontal", size_hint_y=None),
                                      spacing=16, height=72)
            self._plugin_row.add_widget(Widget(size_hint_x=0.62))
            self._plugin_slot = BoxLayout(size_hint_x=0.38)
            self._plugin_row.add_widget(self._plugin_slot)
            self._plugin_slot.add_widget(self._plugin_buttons)
            col.add_widget(self._plugin_row)

        self.clock_label = label("", 18, color=TEXT_DIM, size_hint_y=None, height=30)
        col.add_widget(self.clock_label)

    def set_logging_extras_visible(self, visible):
        # Wie Dash 1, ohne den Testmodus-Knopf (Checkliste ungenutzt, entfernt 30.11.)
        self._extras.clear_widgets()
        self._extras.size_hint_y = 0.6 if visible else None
        self._extras.height = 0
        if visible:
            for w in (self.pedal_row, self.live_grid, self.tpms):
                self._extras.add_widget(w)

    def _refresh_sim_logs(self):
        super()._refresh_sim_logs()
        for row in self._sim_rows.values():  # Zeilen legt Dash 1 mit festen Pixeln an
            scaled(row, font_size=24, height=72)


class _InfoCard(Panel):
    """Kachel fuer den Pi-Screen: Titel, grosser Wert, Detailzeile, optional Balken."""

    def __init__(self, title, bar_color=None, **kwargs):
        Panel.__init__(self, padding=(18, 12), spacing=4, **kwargs)
        title_lbl = label(title, 22, color=TEXT_DIM, bold=True, size_hint_y=None, height=30, halign="left")
        self.add_widget(title_lbl)
        self.value = label("–", 60, bold=True, color=TEXT, halign="left", valign="middle", shorten=True)
        self.detail = label("", 24, color=TEXT_DIM, size_hint_y=None, height=34, halign="left", shorten=True)
        for w in (self.value, self.detail):
            self.add_widget(w)
        for w in (title_lbl, self.value, self.detail):
            w.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.bar = scaled(FillBar(color=bar_color, size_hint_y=None), height=10) if bar_color else None
        if self.bar:
            self.add_widget(self.bar)

    def set(self, value, detail="", color=TEXT, frac=None):
        self.value.text, self.value.color, self.detail.text = value, color, detail
        if self.bar is not None:
            self.bar.frac = min(max(frac or 0.0, 0.0), 1.0)


def _fmt_uptime(sec):
    h, m = divmod(int(sec) // 60, 60)
    return f"{h // 24} d {h % 24} h" if h >= 24 else f"{h} h {m:02d} min"


def pi_health_suffix(data):
    """' pi_temp=60.4 drossel=[] drossel_seit_boot=[]' fuer die Statuszeile (leere Daten -> None)."""
    now, ever = data.get("throttled") or (None, None)
    return f" pi_temp={data.get('temp_c')} drossel={now} drossel_seit_boot={ever}"


class PiInfoScreen(Screen):
    """Pi-Grunddaten (pi_info.py), erreichbar per Wischen nach links von jedem Screen, auch waehrend der Fahrt.
    Zurueck per Wischen nach rechts. Daten sammelt ein Hintergrund-Thread, refresh zeigt nur den letzten Stand."""

    TEMP_WARN, TEMP_HOT = 70, 80  # °C; Pi 4 drosselt ab 80 (Soft-Limit 60 nur auf Wunsch)

    def __init__(self, **kwargs):
        Screen.__init__(self, **kwargs)
        import pi_info
        self.info = pi_info.PiInfo()
        root = scaled(BoxLayout(orientation="vertical"), spacing=14, padding=(24, 16, 24, 16))
        _screen_bg(self, root, BG)
        self.add_widget(root)
        head = scaled(BoxLayout(size_hint_y=None), height=60)
        title = label(f"PI-STATUS  {os.uname().nodename}", 40, bold=True, color=TEXT, halign="left")
        title.bind(size=lambda w, s: setattr(w, "text_size", s))
        head.add_widget(title)
        self.clock = label("", 28, color=TEXT_DIM, halign="right")
        self.clock.bind(size=lambda w, s: setattr(w, "text_size", s))
        head.add_widget(self.clock)
        root.add_widget(head)
        grid = scaled(GridLayout(cols=3), spacing=14)
        self.temp = _InfoCard("CPU-TEMPERATUR", bar_color=ORANGE)
        self.freq = _InfoCard("CPU-TAKT", bar_color=BLUE)
        self.cpu = _InfoCard("CPU-LAST", bar_color=GREEN)
        self.ram = _InfoCard("RAM", bar_color=YELLOW)
        self.throttle = _InfoCard("DROSSELUNG / SPANNUNG")
        self.disk = _InfoCard("SPEICHER CANLOGS", bar_color=BLUE)
        self.wifi = _InfoCard("WLAN", bar_color=GREEN)
        self.bt = _InfoCard("BLUETOOTH")
        self.uptime = _InfoCard("LAUFZEIT / LOAD")
        for c in (self.temp, self.freq, self.cpu, self.ram, self.throttle, self.disk,
                  self.wifi, self.bt, self.uptime):
            grid.add_widget(c)
        root.add_widget(grid)
        root.add_widget(label("nach rechts wischen: zurück", 22, color=TEXT_DIM, size_hint_y=None, height=30))

    def on_pre_enter(self, *_args):
        self.info.start()  # Thread erst beim ersten Oeffnen
        self.refresh()

    def refresh(self, *_args):
        d = self.info.data
        self.clock.text = d1.time.strftime("%H:%M:%S")
        if not d:
            return
        t = d.get("temp_c")
        if t is not None:
            col = RED if t >= self.TEMP_HOT else ORANGE if t >= self.TEMP_WARN else TEXT
            self.temp.set(f"{t:.1f} °C", f"Warnung ab {self.TEMP_WARN} °C, Drosselung ab {self.TEMP_HOT} °C",
                          col, t / 85)
        f, fmax = d.get("freq_mhz"), d.get("freq_max_mhz")
        if f is not None:
            self.freq.set(f"{f:.0f} MHz", f"max. {fmax:.0f} MHz" if fmax else "", frac=f / fmax if fmax else 0)
        if d.get("cpu_pct") is not None:
            cores = "  ".join(f"{c:.0f}" for c in d.get("core_pct", []))
            self.cpu.set(f"{d['cpu_pct']:.0f} %", f"Kerne: {cores} %", frac=d["cpu_pct"] / 100)
        if d.get("ram_total_mb"):
            used, total = d["ram_used_mb"], d["ram_total_mb"]
            swap = d.get("swap_used_mb", 0)
            self.ram.set(f"{used:.0f} / {total:.0f} MB", f"{100 * used / total:.0f} % belegt"
                         + (f", Swap {swap:.0f} MB" if swap >= 1 else ""),
                         RED if used / total > 0.9 else TEXT, used / total)
        now, ever = d.get("throttled", (None, None))
        if now is not None:
            self.throttle.set(", ".join(now) if now else "OK", "seit Boot: " + (", ".join(ever) or "nichts"),
                              RED if now else ORANGE if ever else GREEN)
        if d.get("disk_total_gb"):
            free, total = d["disk_free_gb"], d["disk_total_gb"]
            self.disk.set(f"{free:.1f} GB frei", f"von {total:.1f} GB", RED if free < 2 else TEXT,
                          1 - free / total)
        if "wifi" in d:
            w = d["wifi"]
            if w:
                self.wifi.set(w["ssid"] or "?", f"{w['signal']} %  ·  {w['freq']}  ·  {w['ip'] or 'keine IP'}",
                              frac=w["signal"] / 100)
            else:
                self.wifi.set("getrennt", "", TEXT_DIM, 0)
        if "bt_devices" in d:
            devs = d["bt_devices"]
            if not d.get("bt_powered"):
                self.bt.set("aus", "Controller nicht eingeschaltet", TEXT_DIM)
            else:
                self.bt.set(f"{len(devs)} verbunden", ", ".join(devs) or "kein Gerät",
                            GREEN if devs else TEXT_DIM)
        if d.get("uptime_s") is not None:
            self.uptime.set(_fmt_uptime(d["uptime_s"]), "Load " + " ".join(d.get("load", [])))


class _SwipeRoot(FloatLayout):
    """Wischen ueber das ganze Dash: nach links -> Pi-Screen, nach rechts -> zurueck."""

    MIN_DX = 0.2  # Anteil der Fensterbreite; waagerecht muss klar ueberwiegen

    def __init__(self, on_swipe, **kwargs):
        super().__init__(**kwargs)
        self.on_swipe = on_swipe

    def on_touch_up(self, touch):
        direction = swipe_direction(touch.x - touch.ox, touch.y - touch.oy, self.width, self.MIN_DX)
        if direction:
            self.on_swipe(direction)
        return super().on_touch_up(touch)


def swipe_direction(dx, dy, width, min_frac=0.2):
    """'left'/'right' bei klar waagerechter Bewegung ueber min_frac der Breite, sonst None."""
    if abs(dx) < min_frac * width or abs(dx) < 2 * abs(dy):
        return None
    return "left" if dx < 0 else "right"


# --- App -------------------------------------------------------------------------------

class MX5DashApp(d1.MX5DashApp):
    def build(self):
        Window.bind(on_flip=_log_first_frame)
        Window.clearcolor = BG
        self.client = SnapshotClient()
        self.sm = ScreenManager(transition=NoTransition(), size_hint=(None, None))

        self.drive_screen = DriveScreen(self.client, name="drive")
        self.plugin_screens = {}
        self._auto_plugins = {}  # Screen-Name -> Modul mit wants_screen(), siehe update_state
        self._auto_dismissed = set()
        plugin_buttons = []
        for name, module in load_plugins():
            screen_name = PLUGIN_SCREEN_PREFIX + name
            try:
                self.plugin_screens[screen_name] = module.create_screen(screen_name, self.close_plugin)
                if getattr(module, "BUTTON", True):
                    plugin_buttons.append((screen_name, module.TITLE))
                if callable(getattr(module, "wants_screen", None)):
                    self._auto_plugins[screen_name] = module
            except Exception:
                import traceback
                print(f"Plugin {name}: Screen nicht erzeugt:\n{traceback.format_exc()}", flush=True)
        self.status_screen = StatusScreen(self.client, name="status", plugins=plugin_buttons,
                                          on_open_plugin=self.open_plugin)
        for s in (self.status_screen, self.drive_screen, *self.plugin_screens.values()):
            self.sm.add_widget(s)
        self.sm.current = "status"

        self._in_testmode = False  # update_state aus Dash 1 fragt das ab; Testmodus gibt es in Dash 2 nicht
        self._plugin = None
        self.sim_stop_button = scaled(Button(text="SIMULATION BEENDEN", bold=True, size_hint_x=None,
                                             background_color=RED), font_size=16, width=240)
        self.sim_stop_button.bind(on_release=lambda *_: self._stop_sim())
        Clock.schedule_interval(self._sync_sim_stop_button, 0.5)
        Clock.schedule_interval(self.update_state, d1.POLL_INTERVAL_S)
        Clock.schedule_interval(self._drive_tick, 1.0 / d1.DRIVE_REFRESH_HZ)
        Clock.schedule_interval(self._plugin_tick, 1.0 / d1.DRIVE_REFRESH_HZ)
        self.pi_screen = PiInfoScreen(name="pi")
        self.sm.add_widget(self.pi_screen)
        # Nutzerwunsch 27.12.: Pi sitzt im Displaygehaeuse -> CPU-Temperatur und Drosselung (Unterspannung!)
        # in jede Statuszeile, damit Display-Abrisse (27.12., 4x) im Log gegen Hitze/Spannung pruefbar sind.
        self.pi_screen.info.start()
        Clock.schedule_interval(
            lambda dt: print(d1.dash_health_line(self.client, self.sm.current)
                             + pi_health_suffix(self.pi_screen.info.data), flush=True),
            d1.HEALTH_LOG_S)
        self._pi_info = False
        Clock.schedule_interval(self._pi_tick, 1.0)

        self._root_layout = _SwipeRoot(self._on_swipe)
        self._root_layout.add_widget(self.sm)
        Window.bind(size=self._fit_window)
        self._fit_window(Window, Window.size)
        return self._root_layout

    # Plugins, die sich selbst zeigen (seit 30.11.2026): zusaetzlich zum
    # Vertrag in dash_gui.py (TITLE, create_screen) darf mx5_plugin.py haben
    #   BUTTON = False        - kein Knopf auf dem Status-Screen (Standard True)
    #   wants_screen() -> bool - True: Screen von selbst zeigen, False: wieder weg. Wird alle POLL_INTERVAL_S
    #                            (0,2 s) im GUI-Thread gefragt, darf also nicht blockieren (nur Zustand lesen).
    # Vorrang: echte Fahrt > per Knopf geoeffnetes Plugin > Plugin, das sich zeigen will > Status-Screen.
    # Schliesst der Nutzer es (on_back) oder scheitert refresh, bleibt es zu, bis wants_screen() einmal False war.

    def update_state(self, *_args):
        MX5DashApp._poll_auto_plugins(self)  # explizit statt super(): Tests rufen das auf einem Fake-App auf
        if getattr(self, "_pi_info", False):
            # Pi-Screen per Wischen geoeffnet: bleibt, auch wenn eine Fahrt beginnt, bis zurueckgewischt wird
            if self.sm.current != "pi":
                self.sm.current = "pi"
            return
        d1.MX5DashApp.update_state(self, *_args)

    def _pi_tick(self, _dt):
        if self.sm.current == "pi":  # kein Rueckgabewert: False wuerde den Kivy-Timer abmelden
            self.pi_screen.refresh()

    def _on_swipe(self, direction):
        want = direction == "left"
        if want != self._pi_info:
            self._pi_info = want
            self.update_state()

    def _poll_auto_plugins(self):
        manual = self._plugin is not None and self._plugin not in self._auto_plugins
        want = None
        for name, module in self._auto_plugins.items():
            try:
                on = bool(module.wants_screen())
            except Exception:
                import traceback
                print(f"{name}: wants_screen() fehlgeschlagen:\n{traceback.format_exc()}", flush=True)
                on = False
            if not on:
                self._auto_dismissed.discard(name)
            elif want is None and name not in self._auto_dismissed:
                want = name
        if not manual:
            self._plugin = want

    def close_plugin(self):
        if self._plugin in self._auto_plugins:
            self._auto_dismissed.add(self._plugin)
        d1.MX5DashApp.close_plugin(self)

    def _fit_window(self, _window, size):
        s, pos = fit_scale(*size)
        self._root_layout.size = size  # Fenster-Layout hinkt bei schnellen Groessenwechseln sonst auch nach
        UI.s = s
        self.sm.size = (BASE_W * s, BASE_H * s)
        self.sm.pos = pos
        # Sofort statt per Layout-Trigger: meldet das Fenster mehrere Groessen kurz hintereinander
        # (Xwayland beim Verkleinern: 1024 -> 1920 -> 1024), blieb der sichtbare Screen auf der vorletzten
        # Groesse stehen (lokal reproduziert 30.11.).
        self.sm.do_layout()


if __name__ == "__main__":
    if os.environ.get("MX5_FULLSCREEN", "1") == "1":
        Window.fullscreen = "auto"
    MX5DashApp().run()
