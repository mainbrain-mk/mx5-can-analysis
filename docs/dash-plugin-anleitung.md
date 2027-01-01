# Ein Plugin für das MX-5-Dash bauen (Anleitung für einen neuen Chat)

**Zweck:** Universelle Vorlage für jedes neue Plugin. Zu Beginn eines neuen Chats im Plugin-Repo lesen lassen
(„Lies `~/claude/docs/dash-plugin-anleitung.md`“). Sie klärt, wie ein Plugin aussehen muss, was es darf und wie es
auf den Pi kommt.

**Platzhalter:** `<name>` = Ordnername des Plugins auf dem Pi (klein, ohne Leerzeichen, z. B. `wetter`),
`<Titel>` = Anzeigename auf dem Knopf, `<NAME>` = `<name>` in Großbuchstaben für Umgebungsvariablen.

Stand: 2026-11-30, Dash 2 (`dash2_gui.py`, Commit `4437900` in `main`).

**Zielgerät (seit 31.12.2026):** Der Pi mit 10"-Display (`dash.local`) gehört nicht mehr zum MX-5-Projekt. Im Auto fährt
`ras5` mit 7"-Display (1024×600), dort laufen keine Plugins. Diese Anleitung gilt nur für Plugins auf `dash.local`.

## Worum es geht

- Ein **10"-Touchdisplay mit 1920×1080** hängt an einem Raspberry Pi (`pi@dash.local`, Hostname
  `dash`, bis 31.12.2026 `car` im Auto). Darauf läuft das **Dash** (Kivy), ein Renncockpit für den MX-5.
- Ein **Plugin** ist ein zusätzlicher Vollbild-Screen in diesem Dash, aus einem **eigenen Repo**. Es muss mit dem
  MX-5 nichts zu tun haben. Sein Code kommt nie ins MX-5-Repo (`~/claude`), und das MX-5-Repo wird für ein Plugin
  nicht geändert.
- Vorhandene Plugins als Vorbild (nur lesen):
  - `~/bbq/mx5_plugin.py`: Grillthermometer. Zeigt sich von selbst, skaliert mit dem Fenster und bekommt Daten von
    einem eigenen Dienst über einen Unix-Socket. Das beste Vorbild.
  - `~/Ai Projects/ets2-app/mx5_plugin.py`: Truck-Simulator-Anzeige mit Knopf, empfängt Daten per UDP.
- Das Dash selbst (nur lesen, nicht ändern): `~/claude/scripts/dash2_gui.py` (Dash 2), Logik aus
  `~/claude/scripts/dash_gui.py` (Dash 1).

## Laufzeitumgebung auf dem Pi

- Python **3.11.2**, Kivy **2.3.1**. Das Plugin läuft **im Prozess des Dash**, mit dessen venv
  `/home/pi/canlogs/venv`. Dort ist nur wenig installiert (Kivy, python-can, cantools u. a.).
- Braucht das Plugin weitere Pakete oder Hardware-Zugriff (Bluetooth, Netzwerkdienste …), gehört das in einen
  **eigenen Dienst mit eigener venv**, der dem Plugin die Daten liefert, zum Beispiel über einen Unix-Socket wie
  bei BBQ (`bbq.py` → `bbq.sock` → Plugin).
- Root-Dateisystem ist schreibgeschützt (overlayroot). Dauerhaft beschreibbar ist nur `/home/pi/canlogs` (USB-Stick).
  Alles, was bleiben soll, gehört dorthin.
- Touchbedienung, keine Tastatur. Knöpfe groß genug machen, Richtwert ≥ 70 px hoch bei 1920×1080.

## Der Vertrag: `mx5_plugin.py`

Das Dash lädt beim Start jede Datei `/home/pi/canlogs/plugins/<name>/mx5_plugin.py`. `<name>` ist der Ordnername,
also `<name>` (klein, keine Leerzeichen). Der Plugin-Ordner steht im Importpfad, Module
daneben lassen sich also normal importieren.

**Pflicht:**

```python
TITLE = "<Titel>"                      # Text auf dem Knopf im Status-Screen

def create_screen(name, on_back):
    """name: Screen-Name, den das Dash vergibt ("plugin:<ordner>") - so an den Screen weitergeben.
    on_back(): aufrufen, um zum Status-Screen zurückzukehren (Zurück-/Schließen-Knopf)."""
    return MeinScreen(name=name, on_back=on_back)

class MeinScreen(Screen):              # kivy.uix.screenmanager.Screen
    def refresh(self, dt):             # 30 Hz, nur solange der Screen sichtbar ist
        ...
```

**Optional (nur Dash 2):**

```python
BUTTON = False        # kein Knopf auf dem Status-Screen (Standard: True)

def wants_screen():   # True: Dash zeigt den Screen von selbst; False: wieder weg
    return ...        # wird alle 0,2 s im GUI-Thread gefragt -> nur einen Zustand lesen, nie blockieren
```

Vorrang beim Anzeigen: **Fahrt (Zündung an) > per Knopf geöffnetes Plugin > Plugin, das sich zeigen will >
Status-Screen.** Mit `on_back()` geschlossen, bleibt ein sich selbst zeigendes Plugin zu, bis `wants_screen()`
einmal `False` geliefert hat.

## Skalieren mit der Fenstergröße

Dash 2 skaliert alles mit `s = min(Breite/1920, Höhe/1080)`, auf 16:9 mittig. Plugins machen es genauso:
**für 1920×1080 entwerfen** und jede feste Größe (Höhen, Breiten, Abstände, `font_size`, Radien, Strichstärken)
mit `s` multiplizieren und bei Änderungen neu setzen. Größen, die schon relativ sind (`size_hint`, `pos_hint`,
Anteile der Widgetgröße), skalieren von selbst.

```python
try:
    from dash2_gui import UI      # das laufende Dash 2 (auch wenn es als Skript gestartet ist)
except ImportError:
    UI = None                     # Dash 1 oder eigenständig gestartet: Faktor 1,0

def scale():
    return UI.s if UI is not None else 1.0

# in __init__:  if UI is not None: UI.bind(s=self._rescale)
# in _rescale:  self.title.font_size = sp(36) * scale(); self.row.height = 84 * scale(); ...
```

Ausgearbeitetes Beispiel: `~/bbq/mx5_plugin.py`, darin nach `UI` suchen.

## Spielregeln

- **Nie den GUI-Thread blockieren.** Kein Netzwerk, kein Bluetooth, kein `sleep`, keine langsamen Dateien in
  `refresh`, `wants_screen` oder Callbacks. Daten in einem Thread oder eigenen Dienst holen und in `refresh` nur den
  letzten Stand anzeigen. Der GUI-Thread ist auch das Renncockpit.
- **Fehler werden aufgefangen:** Scheitert das Laden oder `create_screen`, wird das Plugin übersprungen. Wirft
  `refresh` einen Fehler, wird der Screen geschlossen. Das Dash läuft jeweils weiter, Ausgabe in
  `/home/pi/canlogs/applogs/dash2_gui.log`.
- **Farben wie im Dash:** BG `(0.03, 0.03, 0.04, 1)`, Karten `(0.08, 0.09, 0.11, 1)`, Text `(0.91, 0.92, 0.96, 1)`,
  Text gedimmt `(0.4, 0.42, 0.47, 1)`, Rot `(1, 0.18, 0.23, 1)`, Grün `(0.18, 0.8, 0.32, 1)`.
- **Keine Ports/Dateien belegen, die das Dash nutzt:** UDP 51234 (Dash), 51235 (BBQ), 51236 (ETS2) sind vergeben.
- **Einen Zurück-Knopf** mit `on_back()` vorsehen.
- **Selbsttest:** ein kleiner `assert`-basierter Test, z. B. mit `BBQ_SELFTEST`-artigem Schalter
  (`<NAME>_SELFTEST=1 python mx5_plugin.py`), der ohne Display und ohne Pi läuft.

## Lokal entwickeln (ohne Pi)

Kivy 2.3.1 braucht Python ≤ 3.12 (für 3.14 gibt es kein Paket):

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python kivy==2.3.1
```

- **Plugin allein ansehen:** Einen `if __name__ == "__main__":`-Block einbauen, der eine kleine Kivy-App mit einem
  `ScreenManager` und dem Screen aus `create_screen("plugin:test", app.stop)` startet, Fenstergröße zum Beispiel per
  Umgebungsvariable (`1920x1080`, `1024x600`). Vorbild: das Ende von `~/bbq/mx5_plugin.py`.
- **Im echten Dash 2:** Plugin-Ordner als Symlink in einen Testordner legen und Dash 2 im Fenster starten:

```bash
mkdir -p /tmp/plugins && ln -sfn "$PWD" /tmp/plugins/<name>
MX5_FULLSCREEN=0 MX5_PLUGIN_DIR=/tmp/plugins MX5_LOG_DIR=/tmp .venv/bin/python ~/claude/scripts/dash2_gui.py
```

Das Fenster kommt in der Größe aus `~/.kivy/config.ini` (`[graphics] width/height`). Ohne CAN-Backend steht das Dash
auf „WARTE AUF BACKEND“, der Plugin-Knopf erscheint trotzdem.

## Auf den Pi bringen (Deploy)

Das Plugin-Repo bekommt auf dem Pi einen eigenen Git-Checkout, der Push aktualisiert ihn direkt (`updateInstead`).
Erst nach GitHub pushen, damit nichts nur auf dem Pi liegt.

**Einmalig:**

```bash
ssh pi@dash.local 'mkdir -p canlogs/plugins/<name> && cd canlogs/plugins/<name> && git init -q -b deployed && git config receive.denyCurrentBranch updateInstead'
git remote add dash pi@dash.local:/home/pi/canlogs/plugins/<name>
```

**Jedes Mal:**

1. Prüfen, dass keine Fahrt und keine Simulation läuft. Alle drei müssen leer sein:
   `ssh pi@dash.local 'pgrep -a candump; pgrep -a canplayer; ls /tmp/mx5_sim_active'`
2. Pushen:

   ```bash
   git push dash HEAD:deployed
   ```

3. Dash neu starten, denn Plugins werden nur beim Start geladen. `respawn.sh` startet es nach 2 s neu:

   ```bash
   ssh pi@dash.local 'pkill -f "python3 /home/pi/canlogs/dash2_gui.py"'
   ```

   **Nicht** `pkill -f dash2_gui.py`: Das trifft auch die Überwachungsschleife.
4. Prüfen: `ssh pi@dash.local 'tail -20 canlogs/applogs/dash2_gui.log'`. Dort darf kein
   „Plugin <name> uebersprungen“ und kein „Screen nicht erzeugt“ stehen. Optional einen Screenshot machen:
   `ssh pi@dash.local 'WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 grim /tmp/s.png'` und dann
   `scp pi@dash.local:/tmp/s.png .`

Braucht das Plugin einen eigenen Dienst (systemd), muss die Unit in die schreibgeschützte SD-Basis. Das geht per
`sudo overlayroot-chroot` mit anschließendem Neustart, Vorbild ist der Abschnitt „Dienst“ in `~/bbq/DEPLOY.local.md`.
Den Dienst-Code selbst ebenfalls unter `/home/pi/canlogs/` ablegen, nicht im Overlay.

**Wieder entfernen:** `ssh pi@dash.local 'rm -rf canlogs/plugins/<name>'`, danach das Dash neu starten.

## Checkliste „fertig“

- [ ] `mx5_plugin.py` mit `TITLE`, `create_screen`, Screen mit `refresh(dt)` und Zurück-Knopf (`on_back`)
- [ ] Optional `BUTTON`/`wants_screen`, falls sich der Screen selbst zeigen soll
- [ ] Skaliert über `dash2_gui.UI.s` (geprüft bei 1920×1080 und 1024×600)
- [ ] Nichts blockiert den GUI-Thread
- [ ] Selbsttest läuft ohne Display
- [ ] Lokal im echten Dash 2 angesehen
- [ ] Nach GitHub gepusht, dann nach Freigabe auf den Pi deployt (nie während einer Fahrt) und das Log geprüft
