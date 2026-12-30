#!/bin/sh
# Mesa ohne LLVM fuer das Dash bauen (ras5, 29.12.2026). Laeuft auf dem Pi als pi, Build-Pakete landen nur im
# overlayroot-RAM (nach dem naechsten Neustart wieder weg), Quellen/Build/Ergebnis auf der Datenpartition.
#
# Warum: Das System-Mesa laedt libLLVM (112 MB) immer mit, obwohl der V3D-Treiber es nicht braucht; beim Boot
# las das Dash davon 52 MB + 12 MB libgallium von der SD-Karte, die dort der Engpass ist (Logbuch 29.12.).
# Ergebnis: /home/pi/canlogs/mesa-nollvm, eingebunden nur fuers Dash ueber canlogs-autostart.sh (KMS-Zweig).
#
# Nach einem Update des System-Mesa: VER auf die installierte Version setzen (dpkg -l libegl-mesa0) und neu bauen.
# Gleiche Version wie das System ist wichtig: libgbm/libEGL_mesa/DRI-Treiber muessen zusammenpassen.
set -eu
VER=24.2.8
DEB=24.2.8-1~bpo12+rpt5
W=/home/pi/canlogs/build/mesa
P=/home/pi/canlogs/mesa-nollvm
A=/home/pi/canlogs/build/apt
APT="-o Dir::State::Lists=$A/lists -o Dir::Cache::archives=$A/archives"

mkdir -p "$W" "$A/lists/partial" "$A/archives/partial"
cd "$W"
B=http://archive.raspberrypi.com/debian/pool/main/m/mesa
for f in "mesa_$DEB.dsc" "mesa_$VER.orig.tar.xz" "mesa_$DEB.debian.tar.xz"; do
    [ -f "$f" ] || curl -fsS -O "$B/$f"
done
[ -d src ] || dpkg-source -x --no-check "mesa_$DEB.dsc" src     # wendet die Raspberry-Pi-Patches an

# Build-Abhaengigkeiten ins Overlay, -dev-Pakete exakt auf die installierten Laufzeitversionen gepinnt
sudo apt-get $APT update -qq
pins=""
for pair in libdrm2:libdrm-dev libexpat1:libexpat1-dev zlib1g:zlib1g-dev libzstd1:libzstd-dev libglvnd0:libglvnd-dev; do
    rt=${pair%%:*}; dev=${pair#*:}
    pins="$pins $dev=$(dpkg-query -W -f='${Version}' "$rt:arm64")"
done
# shellcheck disable=SC2086
sudo apt-get $APT install -y --no-install-recommends --no-upgrade bison flex python3-mako python3-yaml $pins

cd src
rm -rf ../build
meson setup ../build \
  -Dprefix=$P -Dlibdir=lib -Dbuildtype=release -Db_ndebug=true \
  -Dplatforms= -Dgallium-drivers=v3d,vc4 -Dvulkan-drivers= -Dvulkan-layers= \
  -Dllvm=disabled -Dglvnd=enabled -Dshared-glapi=enabled \
  -Dglx=disabled -Degl=enabled -Dgbm=enabled -Dgles1=disabled -Dgles2=enabled -Dopengl=true \
  -Dgallium-va=disabled -Dgallium-vdpau=disabled -Dgallium-xa=disabled -Dgallium-omx=disabled \
  -Dgallium-nine=false -Dgallium-opencl=disabled -Dgallium-rusticl=false -Dteflon=false -Dvideo-codecs= \
  -Dosmesa=false -Dvalgrind=disabled -Dlibunwind=disabled -Dlmsensors=disabled \
  -Dbuild-tests=false -Dtools= -Dzstd=enabled -Dexpat=enabled

# 0,9 GB RAM: -j2 und Speicherdeckel, damit bei Knappheit der Build stirbt und nicht das Dash (~10-20 min)
sudo systemd-run --wait --pipe -p User=pi -p MemoryMax=450M -p MemorySwapMax=0 -p Nice=10 \
    -p WorkingDirectory="$W" ninja -C build -j2
rm -rf "$P"
ninja -C "$W/build" install
echo "fertig: $P - Dash neu starten: sudo systemctl restart mx5-dash"
