#!/bin/bash
# ras5 auf eine neue, schnellere SD-Karte klonen (29.12.2026, 64-GB-Karte mit ~140 MB/s statt SK128 mit ~2 MB/s).
# Laeuft am Laptop als root (sudo), neue Karte im USB3.0-Kartenleser, ras5 laeuft weiter und wird per SSH gelesen
# (Boot aus /boot/firmware, System aus der schreibgeschuetzten Basis /media/root-ro, Daten aus /home/pi/canlogs).
# Die alte Karte wird nur gelesen und bleibt als Rueckfall unveraendert.
#
# Gleiche IDs wie die alte Karte (Disk-ID 0x14ea3e4a, rootfs-/canlogs-/bootfs-UUIDs), damit cmdline.txt und fstab
# ohne Aenderung passen. Groessen: p1 512 MiB wie bisher, p2 System 16 GiB (belegt 5,4 GB), p3 Daten = Rest.
#
# Aufruf: sudo scripts/pi-config/ras5-clone-sd.sh /dev/sdX
set -euo pipefail
DEV=${1:?Geraet angeben, z.B. /dev/sde}
PI=pi@ras5.local
P1_START=16384;   P1_SIZE=1048576     # wie Image/alte Karte
P2_START=1064960; P2_SIZE=33554432    # 16 GiB
P3_START=$((P2_START + P2_SIZE))
M=/mnt/ras5-neu

[ "$(id -u)" = 0 ] || { echo "bitte mit sudo starten"; exit 1; }
[ -n "${SUDO_USER:-}" ] || { echo "per sudo aus dem eigenen Konto starten (SSH-Schluessel)"; exit 1; }
SSH="sudo -u $SUDO_USER ssh"
[ "$(lsblk -dno TYPE "$DEV")" = disk ] && [ "$(lsblk -dno RM "$DEV" | tr -d ' ')" = 1 ] \
    && [ "$(lsblk -dno TRAN "$DEV")" = usb ] || { echo "$DEV ist kein entnehmbares USB-Laufwerk - Abbruch"; exit 1; }
SIZE_G=$(( $(blockdev --getsize64 "$DEV") / 1000000000 ))
[ "$SIZE_G" -ge 55 ] && [ "$SIZE_G" -le 70 ] || { echo "$DEV hat $SIZE_G GB, erwartet ~64 - Abbruch"; exit 1; }
$SSH -o ConnectTimeout=8 "$PI" true || { echo "ras5 per SSH nicht erreichbar - Abbruch"; exit 1; }

lsblk -o NAME,SIZE,MODEL,FSTYPE,LABEL "$DEV"
read -r -p "ALLES auf $DEV ($SIZE_G GB) wird geloescht. Weiter? (JA eingeben) " ok
[ "$ok" = JA ] || { echo "Abbruch"; exit 1; }

for p in "$DEV"?*; do umount "$p" 2>/dev/null || true; done

echo "== 1/5 Partitionen"
wipefs -a "$DEV"
sfdisk "$DEV" <<EOF
label: dos
label-id: 0x14ea3e4a
start=$P1_START, size=$P1_SIZE, type=c
start=$P2_START, size=$P2_SIZE, type=83
start=$P3_START, type=83
EOF
partprobe "$DEV"; udevadm settle

echo "== 2/5 Dateisysteme (gleiche UUIDs/Labels wie die alte Karte)"
mkfs.vfat -F 32 -n bootfs -i 7D87480E "${DEV}1"
mkfs.ext4 -F -L rootfs -U 29bdc5a9-0b95-42ca-9cba-a84863b2197e "${DEV}2"
mkfs.ext4 -F -L canlogs -U 0f33eb2e-f500-4725-b83a-df88fe5f5ab8 -i 65536 \
    -E lazy_itable_init=0,lazy_journal_init=0 "${DEV}3"

mkdir -p $M/boot $M/root $M/data
mount "${DEV}1" $M/boot; mount "${DEV}2" $M/root; mount "${DEV}3" $M/data
trap 'sync; umount $M/boot $M/root $M/data 2>/dev/null || true' EXIT

R=(rsync -aHAXx --numeric-ids --rsync-path="sudo rsync" -e "$SSH")
echo "== 3/5 Boot-Partition"
rsync -rt --modify-window=2 --info=progress2 --rsync-path="sudo rsync" -e "$SSH" "$PI:/boot/firmware/" $M/boot/
echo "== 4/5 System (Basis /media/root-ro, ohne die Altkopie canlogs-sd)"
"${R[@]}" --info=progress2 --exclude=/home/pi/canlogs-sd "$PI:/media/root-ro/" $M/root/
echo "== 5/5 Daten (/home/pi/canlogs)"
"${R[@]}" --info=progress2 "$PI:/home/pi/canlogs/" $M/data/

echo "== Pruefung: zweiter Durchlauf muss leer sein (Daten duerfen wenige Logzeilen zeigen)"
rsync -rtn --modify-window=2 -i --rsync-path="sudo rsync" -e "$SSH" "$PI:/boot/firmware/" $M/boot/
"${R[@]}" -n -i --exclude=/home/pi/canlogs-sd "$PI:/media/root-ro/" $M/root/
"${R[@]}" -n -i "$PI:/home/pi/canlogs/" $M/data/
grep -o 'root=PARTUUID=[^ ]*' $M/boot/cmdline.txt
grep -E 'PARTUUID|UUID' $M/root/etc/fstab
df -h $M/boot $M/root $M/data
sync
echo "FERTIG - ras5 herunterfahren (sudo poweroff), Karte tauschen, alte Karte als Rueckfall aufheben"
