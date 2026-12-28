#!/bin/bash
# Membuat paket RPM di ../rilis. Tanpa root. Internet hanya untuk unduhan pertama (versinya dikunci).
# Pakai: paket/bangun.sh     (compositor/hasil dibangun dulu bila belum ada; itu butuh Podman)
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
simpan=${XDG_CACHE_HOME:-$HOME/.cache}/nusantara-tahoe kerja=$(mktemp -d); trap 'rm -rf "$kerja"' EXIT
versi=$(sed -n 's/^VERSI = "\(.*\)"$/\1/p' "$here/app/versi.py")
ikon=839848b9a8a38a92a6936e30c4abe35cc6f2546d
inter=https://raw.githubusercontent.com/google/fonts/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9/ofl/inter/Inter%5Bopsz,wght%5D.ttf
mkdir -p "$simpan" "$here/rilis"
[ -e "$here/compositor/hasil/versi" ] || "$here/compositor/bangun.sh"
if [ "$(git -C "$simpan/MacTahoe" rev-parse HEAD 2>/dev/null)" != $ikon ]; then
  rm -rf "$simpan/MacTahoe"; git init -q "$simpan/MacTahoe"
  git -C "$simpan/MacTahoe" fetch -q --depth 1 https://github.com/vinceliuice/MacTahoe-icon-theme $ikon
  git -C "$simpan/MacTahoe" checkout -q FETCH_HEAD
fi
[ -s "$simpan/Inter.ttf" ] || { curl -fsSL -o "$simpan/Inter.tmp" "$inter"; mv "$simpan/Inter.tmp" "$simpan/Inter.ttf"; }

akar=$kerja/akar bagi=$kerja/akar/usr/share lib=$kerja/akar/usr/lib/nusantara-tahoe
isi=$bagi/nusantara-tahoe
mkdir -p "$bagi"/{icons/hicolor/scalable/apps,sounds,fonts/nusantara-tahoe,applications,wayland-sessions,polkit-1/actions} \
  "$isi"/{app,css} "$lib/tombol" "$akar/usr/bin" "$akar/usr/libexec"
jadi=$simpan/ikon-$ikon  # pemasang MacTahoe lambat (puluhan ribu berkas), jadi hasilnya disimpan
if [ ! -d "$jadi" ]; then
  rm -rf "$jadi.tmp"; mkdir "$jadi.tmp"
  ( cd "$simpan/MacTahoe" && DESKTOP_SESSION= bash ./install.sh -d "$jadi.tmp" >/dev/null 2>&1 )
  cp -r "$simpan/MacTahoe/cursors/dist" "$jadi.tmp/MacTahoe-cursors"
  mv "$jadi.tmp" "$jadi"
fi
cp -a "$jadi/." "$bagi/icons/"
python3 -B "$here/alat/ikon.py" "$bagi/icons" &
python3 -B "$here/alat/ikon_aplikasi.py" "$bagi/icons/hicolor/scalable/apps/id.igos.NusantaraTahoe.svg" &
python3 -B "$here/alat/wallpaper.py" "$isi/wallpaper" &
python3 -B "$here/alat/logo.py" "$here/aset/logo" "$isi/logo" &
for p in $(jobs -p); do wait "$p"; done
cp -r "$here/aset/suara/igos-nusantara" "$bagi/sounds/"
install -m644 "$simpan/Inter.ttf" "$bagi/fonts/nusantara-tahoe/Inter.ttf"
install -m644 "$here"/aset/css/*.css "$isi/css/"; install -m644 "$here/aset/pw-play" "$here/aset/airplay.conf" "$isi/"
install -m644 "$here"/app/*.py "$isi/app/"; chmod 755 "$isi/app/nusantara_tahoe.py"
# Nama lama tetap ada: dipakai compositor, dan oleh autostart serta pw-play dari versi 1.
for n in nusantara-tweaks nusantara-tahoe; do ln -s ../share/nusantara-tahoe/app/nusantara_tahoe.py "$akar/usr/bin/$n"; done
install -m755 "$here"/compositor/hasil/{bayu-compositor,bayu-session} "$here/compositor/sesi" "$lib/"
install -m644 "$here/compositor/hasil/versi" "$lib/"
install -m755 "$here/compositor/hasil/tombol/libbayu-toolkit.so.1" "$lib/tombol/"
install -m644 "$here/compositor/nusantara-tahoe.desktop" "$bagi/wayland-sessions/"
install -m644 "$here/paket/id.igos.NusantaraTahoe.desktop" "$bagi/applications/"
install -m644 "$here/paket/id.igos.NusantaraTahoe.policy" "$bagi/polkit-1/actions/"
install -m755 "$here"/paket/nusantara-{tahoe-sesi,tweaks-tidur} "$akar/usr/libexec/"
install -Dm644 "$here/paket/nusantara-tidur.service" "$akar/usr/lib/systemd/system/nusantara-tidur.service"
find "$akar" -xtype l -print -delete | sed 's/^/tautan putus dibuang: /' | tail -3

mkdir -p "$kerja/SOURCES"
tar -C "$akar" --owner=0 --group=0 --sort=name -cf "$kerja/SOURCES/akar.tar" .
# Sumber lengkap disertakan di samping RPM (kewajiban lisensi GPL).
tar -C "$here/.." --owner=0 --group=0 --exclude=hasil --exclude=rilis --exclude=__pycache__ \
  -czf "$kerja/SOURCES/nusantara-tweaks-$versi.tar.gz" "$(basename "$here")"
rpmbuild -bb --define "_topdir $kerja" --define "versi $versi" "$here/paket/nusantara-tweaks.spec" > "$kerja/log" 2>&1 ||
  { tail -30 "$kerja/log" >&2; exit 1; }
mkdir -p "$simpan/lama"  # versi sebelumnya disimpan, untuk mundur bila perlu
find "$here/rilis" -name '*.rpm' ! -name "*-$versi-*" -exec mv -f {} "$simpan/lama/" \;
rm -f "$here"/rilis/*.rpm "$here"/rilis/*.tar.gz
cp "$kerja"/RPMS/x86_64/*.rpm "$kerja/SOURCES/nusantara-tweaks-$versi.tar.gz" "$here/rilis/"
( cd "$here/rilis" && sha256sum -- *.rpm *.tar.gz > SHA256SUMS && ls -lh )
