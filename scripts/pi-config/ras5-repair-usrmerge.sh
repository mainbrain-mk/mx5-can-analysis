#!/bin/bash
# Repariert die ras5-SD-Karte nach dem Fehler vom 30.12.2026: Beim Einspielen des eigenen Kernels hat tar die
# usrmerge-Symlinks /lib -> usr/lib und /sbin -> usr/sbin der Systempartition durch echte Ordner ersetzt
# (GNU tar ohne --keep-directory-symlink). Danach fehlen /sbin/init und der Lader /lib/ld-linux-aarch64.so.1,
# kein Kernel bootet mehr. Das Skript verschiebt die zwei neuen Inhalte nach usr/ und stellt die Symlinks wieder her.
# Aufruf am Notebook, Karte im Kartenleser:  sudo bash ras5-repair-usrmerge.sh
set -euo pipefail
DEV=$(blkid -t PARTUUID=14ea3e4a-02 -o device | head -1)
[ -n "$DEV" ] || { echo "ras5-Systempartition (PARTUUID 14ea3e4a-02) nicht gefunden. Karte drin?"; exit 1; }
echo "Systempartition: $DEV"
while grep -q "^$DEV " /proc/mounts; do umount "$DEV"; done   # Desktop haengt Karten oft selbst ein
e2fsck -p "$DEV" || [ $? -le 1 ]
MP=$(mktemp -d /tmp/ras5root.XXXX)
mount "$DEV" "$MP"
trap 'cd /; umount "$MP"; rmdir "$MP"' EXIT
cd "$MP"

# Nur genau den erwarteten Fehlerzustand anfassen.
if [ -L lib ] && [ -L sbin ]; then echo "lib und sbin sind schon Symlinks, nichts zu tun."; exit 0; fi
[ -d usr/lib ] && [ -d usr/sbin ] && [ -L usr/sbin/init ] || { echo "usr/ sieht unerwartet aus, Abbruch."; exit 1; }
if [ -d lib ] && [ ! -L lib ]; then
	[ "$(ls -A lib)" = "modules" ] && [ "$(ls -A lib/modules)" = "6.12.119-ras5" ] \
		|| { echo "lib enthaelt Unerwartetes: $(ls -A lib lib/modules)"; exit 1; }
fi
if [ -d sbin ] && [ ! -L sbin ]; then
	[ "$(ls -A sbin)" = "ras5-overlay-init" ] || { echo "sbin enthaelt Unerwartetes: $(ls -A sbin)"; exit 1; }
fi

if [ -d lib ] && [ ! -L lib ]; then
	rm -rf usr/lib/modules/6.12.119-ras5
	mv lib/modules/6.12.119-ras5 usr/lib/modules/
	rmdir lib/modules lib
	ln -s usr/lib lib
fi
if [ -d sbin ] && [ ! -L sbin ]; then
	mv sbin/ras5-overlay-init usr/sbin/
	rmdir sbin
	ln -s usr/sbin sbin
fi
sync
ls -ld lib sbin bin
ls -l lib/ld-linux-aarch64.so.1 sbin/init sbin/ras5-overlay-init
ls -d lib/modules/*
echo "Fertig. Karte auswerfen und wieder in ras5 stecken."
