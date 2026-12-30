#!/bin/sh
# Startet Backend und Dash aus dem labwc-Autostart, aber erst, wenn der Log-Stick haengt (dort liegen
# respawn.sh, Skripte und venv). Fehlt er nach SHOW s, steht eine grosse Meldung auf dem Display statt
# eines schwarzen Bildschirms (18.11.2026). Kommt der Stick spaeter doch (canlogs-bootcheck.sh haengt
# ihn nach), verschwindet die Meldung und das Dash startet normal.
#
# Zum Testen: CANLOGS_MOUNT=<kein Mountpoint> CANLOGS_SHOW=2 canlogs-autostart.sh
set -u
M=${CANLOGS_MOUNT:-/home/pi/canlogs}
SHOW=${CANLOGS_SHOW:-60}

i=0
msg=
while ! mountpoint -q "$M"; do
    # Im KMS-Betrieb (mx5-dash.service, ohne Desktop) gibt es kein Fenster fuer zenity.
    if [ "$i" -ge "$SHOW" ] && [ -z "$msg" ] && [ -z "${MX5_KMS:-}" ]; then
        zenity --error --width=900 --title="Log-Stick fehlt" --text="<span size='xx-large'><b>Log-Stick nicht gefunden</b>

Es wird NICHTS aufgezeichnet, das Dash startet nicht.

Pi stromlos machen und neu starten.
Hilft das nicht: Stick im blauen USB-Port prüfen.</span>" &
        msg=$!
    fi
    sleep 2
    i=$((i + 2))
done
[ -n "$msg" ] && kill "$msg" 2>/dev/null

# Dash 2 (dash2_gui.py, skaliert mit der Fenstergroesse, seit 30.11.2026) ist Standard. Zurueck auf Dash 1:
# echo 1 > /home/pi/canlogs/dash_version und neu starten (Datei liegt auf dem Stick, nicht im Overlay).
DASH=dash2_gui.py
[ "$(cat "$M/dash_version" 2>/dev/null)" = 1 ] && DASH=dash_gui.py

# respawn.sh startet beide Prozesse nach einem Absturz neu (Ausgabe: /home/pi/canlogs/applogs/<skript>.log).
# MX5_KMS (seit 29.12.2026, mx5-dash.service): Dash direkt per SDL2/KMSDRM ohne lightdm/labwc, die Umgebung
# (SDL_VIDEODRIVER, KIVY_WINDOW ...) setzt die Unit. Sonst wie bisher aus dem labwc-Autostart (Rueckfall-Desktop).
if [ -n "${MX5_KMS:-}" ]; then
    # NOTIFY_SOCKET nur fuers Dash (meldet READY beim ersten Bild), nicht fuers Backend
    env -u NOTIFY_SOCKET "$M/respawn.sh" can_backend.py &
    # Mesa ohne LLVM (seit 29.12.2026, nur fuers Dash, Bau siehe SETUP.md): spart beim Boot ~65 MB Lesen von der
    # SD-Karte (libLLVM/libgallium). Fehlt der Ordner, nimmt das Dash das System-Mesa.
    NL=$M/mesa-nollvm
    if [ -f "$NL/share/glvnd/egl_vendor.d/50_mesa.json" ]; then
        MX5_FULLSCREEN=1 LD_LIBRARY_PATH="$NL/lib" LIBGL_DRIVERS_PATH="$NL/lib/dri" \
            __EGL_VENDOR_LIBRARY_FILENAMES="$NL/share/glvnd/egl_vendor.d/50_mesa.json" "$M/respawn.sh" "$DASH" &
    else
        MX5_FULLSCREEN=1 "$M/respawn.sh" "$DASH" &
    fi
else
    DISPLAY=:0 "$M/respawn.sh" can_backend.py &
    DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 MX5_FULLSCREEN=1 "$M/respawn.sh" "$DASH" &
fi
wait
