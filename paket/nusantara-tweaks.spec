# Isinya sudah jadi: dirakit oleh paket/bangun.sh, lalu dibungkus di sini.
%global debug_package %{nil}
%global __strip /bin/true
%global __brp_python_bytecompile %{nil}
%global __brp_mangle_shebangs %{nil}
# Pustaka tombol bernama sama dengan toolkit Bayu; jangan diumumkan sebagai penyedianya. Compositor
# hanya jalan pada versi Bayu yang cocok (diperiksa skrip sesi), jadi tidak boleh menahan pembaruan Bayu.
%global __provides_exclude_from ^/usr/lib/nusantara-tahoe/.*$
%global __requires_exclude_from ^/usr/lib/nusantara-tahoe/.*$
%global _binary_payload w12T0.zstdio

Name:           nusantara-tweaks
# Nomornya dari app/versi.py, diberikan paket/bangun.sh.
Version:        %{versi}
Release:        1.el10
Summary:        Tampilan macOS dan fitur ala MacBook untuk IGOS Nusantara 26
License:        GPL-3.0-or-later AND BSD-3-Clause AND OFL-1.1
Source0:        akar.tar
Source1:        nusantara-tweaks-%{version}.tar.gz
ExclusiveArch:  x86_64
# Sampai versi 1.5.0 namanya nusantara-tahoe.
Obsoletes:      nusantara-tahoe < 2
Provides:       nusantara-tahoe = %{version}-%{release}

Requires:       bayu-desktop
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita
Requires:       librsvg2
Requires:       polkit
Requires:       gsettings-desktop-schemas
Requires:       gstreamer1-plugins-base
Requires:       gstreamer1-plugins-good
Requires:       pipewire
Requires:       avahi
Requires:       libical-glib

%description
Satu aplikasi untuk mengubah desktop Bayu di IGOS Nusantara 26 menjadi bergaya
macOS Tahoe atau Golden Gate: ikon, kursor, font, wallpaper, kaca, notch, efek
jendela, Dock, launcher, keyboard, touchpad, suara, terminal kecil di notch, serta
baterai dan tidur. Semua bisa dikembalikan.

%prep
tar -xzf %{SOURCE1}

%install
mkdir -p %{buildroot}
tar -C %{buildroot} -xf %{SOURCE0}

%preun
# Setelan tidur di /etc ikut dilepas saat paketnya dihapus, tidak saat diperbarui.
if [ $1 -eq 0 ] && [ -e /etc/nusantara-tweaks/tidur.json ]; then
  /usr/libexec/nusantara-tweaks-tidur kembalikan || :
fi

%post
systemctl daemon-reload >/dev/null 2>&1 || :

%files
%license nusantara-tweaks/LISENSI.md nusantara-tweaks/aset/Inter-OFL.txt nusantara-tweaks/compositor/LISENSI-GPL3.txt
%doc nusantara-tweaks/README.md
/usr/bin/nusantara-tweaks
/usr/bin/nusantara-tahoe
/usr/libexec/nusantara-tahoe-sesi
/usr/libexec/nusantara-tweaks-tidur
/usr/lib/systemd/system/nusantara-tidur.service
/usr/lib/nusantara-tahoe
/usr/share/nusantara-tahoe
/usr/share/icons/MacTahoe
/usr/share/icons/MacTahoe-dark
/usr/share/icons/MacTahoe-light
/usr/share/icons/MacTahoe-cursors
/usr/share/icons/NusantaraMac
/usr/share/icons/NusantaraMac-dark
/usr/share/icons/NusantaraTahoe
/usr/share/icons/NusantaraTahoe-dark
/usr/share/icons/hicolor/scalable/apps/id.igos.NusantaraTahoe.svg
/usr/share/sounds/igos-nusantara
/usr/share/fonts/nusantara-tahoe
/usr/share/applications/id.igos.NusantaraTahoe.desktop
/usr/share/wayland-sessions/nusantara-tahoe.desktop
/usr/share/polkit-1/actions/id.igos.NusantaraTahoe.policy
