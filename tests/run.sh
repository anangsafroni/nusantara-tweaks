#!/bin/bash
# Uji paket seperti di komputer baru: isi RPM ditumpangkan ke /usr di namespace sendiri, home kosong,
# compositor tanpa layar. Desktop, home, dan sistem yang asli tidak disentuh.
# Pakai: tests/run.sh [perintah...]   (bawaan: tests/uji.py; HASIL=folder untuk gambar)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
if [ -z "${DALAM:-}" ]; then
  kotak=$(mktemp -d); trap 'chmod -R u+w "$kotak"; rm -rf "$kotak"' EXIT
  mkdir "$kotak"/{akar,kerja,bus,rumah}
  ( cd "$kotak/akar" && rpm2cpio "$here"/../rilis/*.rpm | cpio -idm --quiet )
  # Skrip dan modul terbaru, tanpa membangun ulang RPM: BARU=1
  [ -z "${BARU:-}" ] || cp "$here"/../app/*.py "$kotak/akar/usr/share/nusantara-tahoe/app/"
  DALAM=$kotak unshare -Urm "$0" "$@"; exit
fi
mount -t overlay overlay -o "lowerdir=$DALAM/akar/usr:/usr" /usr
[ $# -gt 0 ] || set -- python3 -B "$here/uji.py" -v
# Setelan tidur yang terpasang di komputer ini bukan bagian ujinya.
[ ! -d /etc/nusantara-tweaks ] || tutup="--tmpfs /etc/nusantara-tweaks"
rumah=/root; mkdir -p "$DALAM/run"; chmod 700 "$DALAM/run"
timeout 60 bwrap --bind / / --dev-bind /dev /dev --proc /proc --tmpfs /tmp --bind "$DALAM" "$DALAM" --ro-bind "$here/.." "$here/.." \
  --bind "$DALAM/rumah" "$rumah" ${tutup:-} ${HASIL:+--bind "$HASIL" "$HASIL"} --unshare-pid --die-with-parent --unsetenv WAYLAND_DISPLAY \
  --unsetenv DISPLAY --unsetenv XAUTHORITY --unsetenv DBUS_SESSION_BUS_ADDRESS --setenv DBUS_SYSTEM_BUS_ADDRESS unix:path=/tidak-ada \
  --setenv HOME "$rumah" --setenv XDG_RUNTIME_DIR "$DALAM/run" --unsetenv XDG_CONFIG_HOME --unsetenv XDG_DATA_HOME \
  --unsetenv XDG_STATE_HOME --unsetenv XDG_CACHE_HOME --setenv KOTAK "$DALAM" --setenv SINI "$here" \
  --setenv GSETTINGS_BACKEND keyfile --setenv GTK_A11Y none --setenv SUARA_SINK fakesink --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv BAYU_TWEAK_UJI "${AKTIF-python3}" \
  dbus-run-session -- bash -c '
  /usr/lib/nusantara-tahoe/bayu-compositor --no-drm --no-xwayland --socket uji-0 >"$KOTAK/comp.log" 2>&1 &
  for t in mock_shell mock_input tiruan_tampilan; do python3 "$SINI/$t.py" & done
  for i in $(seq 80); do
    n=0; for b in Statusbar Shortcuts1 Touchpad1 Tiling1 Services; do busctl --user status org.bayu.$b >/dev/null 2>&1 && n=$((n+1)); done
    [ $n = 5 ] && [ -S "$XDG_RUNTIME_DIR/uji-0" ] && break; sleep .1
  done
  [ $n = 5 ] || { echo "layanan uji tidak siap ($n)"; tail "$KOTAK/comp.log"; }
  export WAYLAND_DISPLAY=uji-0
  "$@"; r=$?; kill $(jobs -p) 2>/dev/null; exit $r' _ "$@"
