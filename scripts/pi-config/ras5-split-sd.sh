#!/bin/sh
# ras5-SD-Karte teilen: Root (p2) auf 32 GiB verkleinern, Rest als eigene Datenpartition p3 (ext4, Label canlogs).
# Laeuft am Laptop mit der Karte im USB3.0-Kartenleser, als root (sudo). Vorher am Pi: sudo poweroff.
# Prueft zuerst mit f3probe (nicht-destruktiv), ob die 128 GB echt sind - Faelschungsverdacht wegen ~2 MB/s.
# Einmal-Skript vom 10.12.2026, Hintergrund: SETUP.md, Abschnitt ras5.
set -eu
DEV=$(readlink -f /dev/disk/by-id/usb-Generic-_USB3.0_CRW_201408282030-0:0)
ROOT_SECTORS=67108864          # 32 GiB fuer p2
P2_START=1064960               # wie vom Image angelegt (sfdisk -d am Pi, 10.12.)

[ "$(id -u)" = 0 ] || { echo "bitte mit sudo starten"; exit 1; }
[ "$(lsblk -no LABEL "${DEV}1")" = bootfs ] && [ "$(lsblk -no LABEL "${DEV}2")" = rootfs ] \
    || { echo "$DEV ist nicht die ras5-Karte (Labels bootfs/rootfs fehlen) - Abbruch"; exit 1; }
[ "$(sfdisk -d "$DEV" | awk '/'"$(basename "$DEV")"'2 :/{gsub(",","");print $4}')" = $P2_START ] \
    || { echo "p2 beginnt nicht bei $P2_START - Abbruch"; exit 1; }
[ -e "${DEV}3" ] && { echo "${DEV}3 existiert schon - Abbruch"; exit 1; }
for p in "${DEV}"?*; do umount "$p" 2>/dev/null || true; done

echo "== 1/4 f3probe (nicht-destruktiv, dauert ein paar Minuten)"
command -v f3probe >/dev/null || apt-get install -y f3
f3probe --time-ops "$DEV" | tee /tmp/ras5-f3probe.txt
grep -q "is the real thing" /tmp/ras5-f3probe.txt \
    || { echo "Karte NICHT echt (siehe oben) - nichts veraendert, Abbruch"; exit 1; }

echo "== 2/4 Root-Dateisystem pruefen und verkleinern"
e2fsck -f -y "${DEV}2"
resize2fs "${DEV}2" 31G

echo "== 3/4 Partitionen: p2 auf 32 GiB, p3 = Rest"
echo "$P2_START,$ROOT_SECTORS" | sfdisk --no-reread -N 2 "$DEV"
echo "$((P2_START + ROOT_SECTORS)),,83" | sfdisk --no-reread --append "$DEV"
partprobe "$DEV"; udevadm settle
resize2fs "${DEV}2"            # p2 wieder ganz ausfuellen
e2fsck -f -y "${DEV}2"

echo "== 4/4 Datenpartition anlegen (ext4, Label canlogs, wie der Stick bei car)"
mkfs.ext4 -F -L canlogs -i 65536 -E lazy_itable_init=0,lazy_journal_init=0 "${DEV}3"
sync
sfdisk -l "$DEV"; lsblk -f "$DEV"
echo "FERTIG - Karte zurueck in den Pi"
