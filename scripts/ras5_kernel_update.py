"""Kernel-Update fuer ras5: pruefen, bauen, einspielen, testen (Teil der taeglichen Aufgabe, seit 30.12.2026).

ras5 startet einen eigenen Kernel ohne initramfs (scripts/pi-config/SETUP.md, "Eigener Kernel ohne initramfs"),
apt-Updates wirken dort nicht. Dieses Skript vergleicht das Paket linux-image-rpi-v8 im Raspberry-Pi-Archiv
(bookworm) mit dem zuletzt eingespielten Stand (~/build/ras5-kernel/state.json) und baut bei Bedarf denselben
Quellstand mit ras5-kernel.config.

Einspielen: neuer Kernel liegt zuerst NEBEN dem alten und wird einmalig per tryboot gestartet (panic=15: bei einer
Kernel-Panic startet der Pi von selbst wieder den alten; haengt er, genuegt Strom aus/ein). Erst nach bestandener
Pruefung wird er Standard, dann folgt ein normaler Neustart mit derselben Pruefung (sonst zurueck zum alten).

Aufruf: python3 scripts/ras5_kernel_update.py [--check | --build-only] [--force]
Exitcode 0 = nichts zu tun / erfolgreich / vertagt (Pi nicht erreichbar oder in Benutzung), 1 = Fehler.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "scripts/pi-config/ras5-kernel.config"
BUILD = Path.home() / "build/ras5-kernel"
WORK = BUILD / "work"  # je Commit ein Ordner, gehoert ganz diesem Skript
STATE = BUILD / "state.json"
ARCHIVE = "https://archive.raspberrypi.com/debian/"
META = "linux-image-rpi-v8"
PI = "pi@ras5.local"
MIN_FREE_GB = 10
# Fehlt eine davon, bootet der Pi nicht oder es fehlt eine Fahrt-Funktion -> kein Deploy.
CRITICAL = ("OVERLAY_FS EXT4_FS TMPFS DEVTMPFS_MOUNT MMC_SDHCI_IPROC RTC_DRV_DS1307 I2C_BCM2835 USB_STORAGE "
            "CAN_GS_USB CAN_SLCAN CAN_VCAN BT_RFCOMM EXFAT_FS DRM_VC4 DRM_V3D BRCMFMAC").split()
FW = "/boot/firmware"
IMG, IMG_NEW, IMG_OLD = "kernel8-ras5.img", "kernel8-ras5-new.img", "kernel8-ras5-old.img"


class Postponed(Exception):
    """Jetzt nicht moeglich, naechster Lauf versucht es wieder."""


def log(msg):
    print(msg, flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


# --- Pruefen -----------------------------------------------------------------------------------------------------
def parse_packages(text):
    """(Version, Dateipfad, SHA256, Paketname) des Kernels, auf den das Metapaket zeigt."""
    pkgs = {}
    for block in text.split("\n\n"):
        f = dict(re.findall(r"^([A-Za-z0-9-]+): (.*)$", block, re.M))
        if f.get("Package", "").startswith("linux-image-"):
            pkgs[f["Package"], f["Version"]] = f
    meta = [f for (name, _), f in pkgs.items() if name == META]
    if len(meta) != 1:
        raise RuntimeError(f"{len(meta)} Eintraege fuer {META} im Paketindex, erwartet 1")
    name, version = re.match(r"(linux-image-\S+) \(= (\S+)\)", meta[0]["Depends"]).groups()
    f = pkgs[name, version]
    return version, f["Filename"], f["SHA256"], name


def parse_commit(changelog):
    """Linux-Commit aus dem obersten Changelog-Eintrag."""
    m = re.search(r"Linux commit: ([0-9a-f]{40})\b", changelog.split("\n -- ", 1)[0])
    if not m:
        raise RuntimeError("Kein Linux-Commit im obersten Changelog-Eintrag")
    return m.group(1)


def series(version):
    """'1:6.12.119-1+rpt1' -> '6.12'"""
    return re.match(r"(?:\d+:)?(\d+\.\d+)", version).group(1)


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return r.read()
    except OSError as e:
        raise Postponed(f"Download fehlgeschlagen ({url}: {e})")


def latest():
    return parse_packages(gzip.decompress(
        fetch(ARCHIVE + "dists/bookworm/main/binary-arm64/Packages.gz")).decode())


# --- Bauen -------------------------------------------------------------------------------------------------------
def config_values(path):
    return dict(re.findall(r"^CONFIG_(\w+)=(.*)$", Path(path).read_text(), re.M))


def build(version, filename, sha256, pkg):
    """Baut den Quellstand des Pakets; fertige Staende werden wiederverwendet. Liefert (release, Ordner)."""
    WORK.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(WORK).free < MIN_FREE_GB * 1e9:
        raise Postponed(f"weniger als {MIN_FREE_GB} GB frei auf {WORK}")
    deb = fetch(ARCHIVE + filename)
    if hashlib.sha256(deb).hexdigest() != sha256:
        raise RuntimeError("SHA256 des Kernelpakets stimmt nicht")
    deb_path = WORK / "paket.deb"
    deb_path.write_bytes(deb)
    tar = run(["dpkg-deb", "--fsys-tarfile", deb_path], stdout=subprocess.PIPE).stdout
    deb_path.unlink()
    changelog = run(["tar", "-xO", f"./usr/share/doc/{pkg}/changelog.Debian.gz"], input=tar,
                    stdout=subprocess.PIPE).stdout
    commit = parse_commit(gzip.decompress(changelog).decode())

    d = WORK / commit[:8]
    if (d / "release").exists():
        release = (d / "release").read_text()
        log(f"Schon gebaut: {release}")
        return release, d
    shutil.rmtree(d, ignore_errors=True)
    src, out, stage = d / "src", d / "out", d / "stage"
    for p in (src, out, stage):
        p.mkdir(parents=True)
    log(f"Baue Kernel {version} (Commit {commit[:8]}) ...")
    try:
        run(["curl", "-fsSL", "--retry", "3", "-o", d / "src.tar.gz",
             f"https://codeload.github.com/raspberrypi/linux/tar.gz/{commit}"])
    except subprocess.CalledProcessError as e:
        raise Postponed(f"Quellen nicht ladbar ({e})")
    run(["tar", "-xzf", d / "src.tar.gz", "-C", src, "--strip-components=1"])
    (d / "src.tar.gz").unlink()

    shutil.copy(CONFIG, out / ".config")
    # Commit im Namen: jeder Bau hat einen eigenen Modulordner, der alte Kernel behaelt seine Module.
    run([src / "scripts/config", "--file", out / ".config", "--set-str", "LOCALVERSION", f"-ras5-{commit[:8]}"])
    make = [REPO / "scripts/run_capped.sh", "nice", "make", "-C", src, f"O={out}", "ARCH=arm64",
            "CROSS_COMPILE=aarch64-linux-gnu-", f"-j{os.cpu_count()}"]
    with open(d / "build.log", "w") as lf:
        try:
            run(make + ["olddefconfig"], stdout=lf, stderr=subprocess.STDOUT)
            old, new = config_values(CONFIG), config_values(out / ".config")
            missing = [k for k in CRITICAL if new.get(k) not in ("y", old.get(k))]
            if missing:
                raise RuntimeError(f"Wichtige Kerneloptionen fehlen: {missing}")
            lost = sorted(k for k, v in old.items() if v in "ym" and k not in new)
            if lost:
                log(f"Hinweis: im neuen Kernel nicht mehr gesetzt: {', '.join(lost)}")
            run(make + ["Image", "modules"], stdout=lf, stderr=subprocess.STDOUT)
            run(make + ["modules_install", f"INSTALL_MOD_PATH={stage}", "INSTALL_MOD_STRIP=1"],
                stdout=lf, stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Bau fehlgeschlagen, siehe {d / 'build.log'}") from e
    release = (out / "include/config/kernel.release").read_text().strip()
    (stage / "lib/modules" / release / "build").unlink(missing_ok=True)
    shutil.copy(out / "arch/arm64/boot/Image", stage / IMG_NEW)
    (d / "release").write_text(release)  # zuletzt: markiert den Bau als vollstaendig
    log(f"Gebaut: {release}")
    return release, d


# --- Pi ----------------------------------------------------------------------------------------------------------
def ssh(script, check=True, timeout=120, **kw):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-o", "ServerAliveInterval=5",
                           PI, script], check=check, timeout=timeout, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, **kw).stdout.decode().strip()


def preflight():
    try:
        host = ssh("hostname", timeout=20)
    except (subprocess.SubprocessError, OSError):
        raise Postponed("ras5 nicht erreichbar")
    if host != "ras5":
        raise RuntimeError(f"Falscher Rechner: {host}")
    busy = ssh("pgrep -xl candump; pgrep -xl canplayer; true")
    if busy:
        raise Postponed(f"ras5 ist in Benutzung ({busy.split()[-1]} laeuft)")
    if f"kernel={IMG}" not in ssh(f"cat {FW}/config.txt").splitlines():
        raise RuntimeError(f"config.txt startet nicht {IMG} (von Hand zurueckgestellt?), nichts veraendert")


def install(release, d):
    """Module und Image neben den alten Stand legen, tryboot auf den neuen Kernel stellen."""
    stage = d / "stage"
    mods = stage / "lib/modules"
    # Nur nach usr/lib/modules entpacken, nie ins Wurzelverzeichnis (30.12.: /lib-Symlink zerstoert).
    tar = run(["tar", "-C", mods, "--owner=0", "--group=0", "-cf", "-", release], stdout=subprocess.PIPE).stdout
    ssh("sudo overlayroot-chroot tar -C /usr/lib/modules -xf -", input=tar, timeout=300)
    listing = f"find {release} -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum"
    local = run(listing, shell=True, cwd=mods, stdout=subprocess.PIPE).stdout.decode().strip()
    if ssh(f"sync; cd /media/root-ro/usr/lib/modules && {listing}") != local:
        raise RuntimeError("Module auf dem Pi stimmen nicht mit dem Bau ueberein")
    if ssh("findmnt -no OPTIONS /media/root-ro").split(",")[0] != "ro":
        raise RuntimeError("Systempartition ist noch beschreibbar eingehaengt")

    image = (stage / IMG_NEW).read_bytes()
    ssh(f"sudo tee {FW}/{IMG_NEW} > /dev/null && sync", input=image, timeout=300)
    if ssh(f"sha256sum < {FW}/{IMG_NEW}").split()[0] != hashlib.sha256(image).hexdigest():
        raise RuntimeError("Kernel-Image auf dem Pi stimmt nicht mit dem Bau ueberein")
    ssh(f"""set -e; cd {FW}
        [ -f tryboot-stock.txt ] || sudo cp tryboot.txt tryboot-stock.txt
        sed 's/$/ panic=15/' cmdline-ras5.txt | sudo tee cmdline-ras5-test.txt > /dev/null
        sed -e 's/^kernel={IMG}$/kernel={IMG_NEW}/' -e 's/^cmdline=cmdline-ras5.txt$/cmdline=cmdline-ras5-test.txt/' \
            config.txt | sudo tee tryboot.txt > /dev/null
        grep -qx 'kernel={IMG_NEW}' tryboot.txt; grep -qx 'cmdline=cmdline-ras5-test.txt' tryboot.txt; sync""")


def reboot(arg=""):
    """Neustart und warten, bis der Pi mit neuer Boot-ID wieder da ist und 45 s gelaufen ist."""
    before = ssh("cat /proc/sys/kernel/random/boot_id")
    ssh(f"sudo reboot {arg}", check=False)
    end = time.time() + 300
    while time.time() < end:
        time.sleep(5)
        try:
            boot_id, uptime = ssh("cat /proc/sys/kernel/random/boot_id /proc/uptime", timeout=20).splitlines()
        except (subprocess.SubprocessError, OSError, ValueError):
            continue
        if boot_id != before and float(uptime.split()[0]) > 45:
            return
    raise RuntimeError("ras5 kam nach dem Neustart nicht wieder. Strom aus/ein startet den Kernel aus config.txt")


def loaded_modules():
    return set(ssh("lsmod | awk 'NR>1{print $1}'").split())


def health(release, modules_before, timing_before):
    """Liste der Fehler nach einem Boot (leer = bestanden); Hinweise werden nur ausgegeben."""
    uname = ssh("uname -r")
    if uname != release:
        return [f"laeuft mit {uname} statt {release}"]
    errors = []
    checks = {
        "Overlay-Root fehlt": "[ $(findmnt -no FSTYPE /) = overlay ]",
        "Systempartition nicht ro": "findmnt -no OPTIONS /media/root-ro | grep -q '^ro'",
        "Datenpartition fehlt": "mountpoint -q /home/pi/canlogs",
        "Dash laeuft nicht": "systemctl is-active -q mx5-dash",
        "Handy-GPS-Dienst laeuft nicht": "systemctl is-active -q gps-logger",
        "RTC fehlt": "[ -e /dev/rtc0 ]",
        "Bluetooth-Adapter fehlt": "[ -e /sys/class/bluetooth/hci0 ]",
        "CAN-/Bluetooth-Module laden nicht": "sudo modprobe -a gs_usb slcan vcan rfcomm exfat",
        "e2fsck der Systempartition meldet Fehler": "sudo dmesg | grep -q 'e2fsck .* rc=[01]:'",
        "Kernel-Fehler im dmesg": "! sudo dmesg | grep -E 'cut here|Oops|BUG:|Unable to handle|flip_done timed out'",
    }
    for text, cmd in checks.items():
        try:
            ssh(cmd)
        except subprocess.CalledProcessError as e:
            errors.append(f"{text} {e.stdout.decode().strip()[:300]}".strip())
    failed = ssh("systemctl --failed --no-legend --plain | awk '{print $1}'")
    if failed:
        errors.append(f"Fehlgeschlagene Dienste: {failed.split()}")
    timing = ssh("tail -1 canlogs/repo/scripts/boot_timing.log")
    if timing == timing_before:
        errors.append("Dash hat kein erstes Bild gemeldet (boot_timing.log)")
    log(f"  {uname}: {timing}")
    gone = sorted(modules_before - loaded_modules())
    if gone:
        log(f"  Hinweis: vorher geladene Module fehlen jetzt: {', '.join(gone)}")
    return errors


def deploy(release, d):
    preflight()
    modules = loaded_modules()

    def boot_and_check(arg=""):
        timing = ssh("tail -1 canlogs/repo/scripts/boot_timing.log")
        reboot(arg)
        return health(release, modules, timing)

    log(f"Spiele {release} ein (alter Kernel bleibt Standard) ...")
    install(release, d)
    log("Testboot per tryboot ...")
    errors = boot_and_check('"0 tryboot"')
    ssh(f"cd {FW} && sudo cp tryboot-stock.txt tryboot.txt && sync")
    if errors:
        reboot()
        raise RuntimeError("Testboot nicht bestanden, alter Kernel laeuft weiter: " + "; ".join(errors))

    log("Testboot bestanden, mache den neuen Kernel zum Standard ...")
    ssh(f"cd {FW} && sudo cp {IMG} {IMG_OLD} && sync && sudo mv -f {IMG_NEW} {IMG} && sync")
    errors = boot_and_check()
    if errors:
        ssh(f"cd {FW} && sudo cp {IMG_OLD} {IMG_NEW} && sync && sudo mv -f {IMG_NEW} {IMG} && sync")
        reboot()
        raise RuntimeError("Normaler Start nicht bestanden, alter Kernel wiederhergestellt: " + "; ".join(errors))


# --- Ablauf ------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="nur pruefen")
    ap.add_argument("--build-only", action="store_true", help="bauen, nicht einspielen")
    ap.add_argument("--force", action="store_true", help="auch ohne neue Version bzw. nach Fehlschlag")
    args = ap.parse_args()

    state = json.loads(STATE.read_text())
    try:
        version, filename, sha256, pkg = latest()
    except Postponed as e:
        log(f"Vertagt: {e}. Naechster Lauf versucht es wieder.")
        return 0
    log(f"Kernel ras5: eingespielt {state['deployed']}, im Archiv {version}")
    if version == state["deployed"] and not args.force:
        log("Kein Kernel-Update.")
        return 0
    if version == state.get("failed") and not args.force:
        log(f"⚠️ {version} ist schon gescheitert ({state['failed_reason']}). Kein neuer Versuch ohne --force.")
        return 1
    if args.check:
        return 0
    # ponytail: DTBs/Overlays bleiben die des installierten Pakets, das passt nur innerhalb einer Serie.
    if series(version) != series(state["deployed"]):
        log("⚠️ Neue Kernel-Serie: Konfiguration, DTBs und Overlays muessen von Hand mitgezogen werden.")
        return 1
    try:
        release, d = build(version, filename, sha256, pkg)
        if args.build_only:
            return 0
        deploy(release, d)
    except Postponed as e:
        log(f"Vertagt: {e}. Naechster Lauf versucht es wieder.")
        return 0
    except (RuntimeError, subprocess.SubprocessError, OSError) as e:
        detail = (getattr(e, "stderr", None) or b"").decode(errors="replace")[-500:]
        log(f"⚠️ Kernel-Update gescheitert: {e} {detail}")
        state.update(failed=version, failed_reason=str(e)[:500])
        STATE.write_text(json.dumps(state, indent=1))
        return 1
    STATE.write_text(json.dumps({"deployed": version, "release": release, "date": time.strftime("%Y-%m-%d %H:%M")},
                                indent=1))
    for old in WORK.iterdir():  # nur eigene, abgeloeste Baustaende
        if old != d:
            shutil.rmtree(old)
    log(f"Kernel {release} ist auf ras5 Standard, Testboot und normaler Start bestanden. "
        "CANable am Auto zeigt erst die naechste Fahrt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
