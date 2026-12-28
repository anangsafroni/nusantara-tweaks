"""Bagian halaman Notch: urutan tab, kota untuk cuaca, dan aplikasi di tab Pintasan."""
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

import cuaca  # noqa: E402

TAB = {"utama": ("Utama", "Musik, rekaman layar, dan timer", "audio-x-generic-symbolic"),
       "cuaca": ("Cuaca", "Sekarang dan lima hari ke depan", "weather-few-clouds-symbolic"),
       "kontrol": ("Pusat Kendali", "Ikon Wi-Fi, Bluetooth, jangan ganggu, mode gelap, suara, mikrofon, kamera, "
                   "hemat daya; slider volume dan kecerahan", "emblem-system-symbolic"),
       "suara": ("Suara", "Slider volume dan pilihan keluaran, termasuk AirPlay", "audio-volume-high-symbolic"),
       "cermin": ("Cermin", "Foto, rekam video, dan teleprompter. Kamera menyala hanya selama tab ini dibuka", "camera-web-symbolic"),
       "terminal": ("Terminal", "Terminal kecil yang bisa diperbesar. Klik untuk mengetik", "utilities-terminal-symbolic"),
       "rekam": ("Rekam Suara", "Merekam ke Musik, folder Rekaman Suara. Mikrofon menyala hanya selama merekam", "audio-input-microphone-symbolic"),
       "jadwal": ("Jadwal", "Membuat jadwal di Kalender Bayu, lengkap dengan pengingatnya", "x-office-calendar-symbolic"),
       "pintasan": ("Pintasan", "Aplikasi pilihan sendiri", "view-app-grid-symbolic")}
MAKS_PINTASAN = 12  # sama dengan kMaxShortcuts di notch_window.cpp


def _tombol(ikon, ket, aksi):
    b = Gtk.Button(icon_name=ikon, tooltip_text=ket, valign=Gtk.Align.CENTER, css_classes=["flat"])
    b.connect("clicked", lambda _: aksi())
    return b


class GrupTab(Adw.PreferencesGroup):
    """Tab mana yang tampil, dan urutannya."""

    def __init__(self, panel):
        super().__init__(title="Tab", description="Yang menyala tampil sebagai ikon di atas notch yang terbuka, dari kiri ke kanan.")
        self.panel, self.urutan, self.baris = panel, [], {}
        for nama, (judul, ket, ikon) in TAB.items():
            r = Adw.ActionRow(title=judul, subtitle=ket)
            r.add_prefix(Gtk.Image(icon_name=ikon))
            naik = _tombol("go-up-symbolic", "Ke kiri", lambda n=nama: self.geser(n, -1))
            turun = _tombol("go-down-symbolic", "Ke kanan", lambda n=nama: self.geser(n, 1))
            saklar = Gtk.Switch(valign=Gtk.Align.CENTER)
            saklar.update_property([Gtk.AccessibleProperty.LABEL], [f"Tampilkan tab {judul}"])
            saklar.connect("notify::active", lambda s, _, n=nama: self.nyala(n, s.get_active()))
            for w in (naik, turun, saklar):
                r.add_suffix(w)
            self.baris[nama] = (r, naik, turun, saklar)
        panel.refreshers.append(self.segarkan)

    def tab(self):
        return list(self.panel.backend.tweaks()["Notch/Tabs"])

    def simpan(self, tab):
        self.panel.change(self.panel.backend.set_tweak, "Notch/Tabs", tuple(tab))

    def geser(self, nama, arah):
        t = self.tab()
        i = t.index(nama)
        t[i], t[i + arah] = t[i + arah], t[i]
        self.simpan(t)

    def nyala(self, nama, ya):
        t = self.tab()
        if ya != (nama in t):
            self.simpan(t + [nama] if ya else [x for x in t if x != nama])

    def segarkan(self):
        t = self.tab()
        urutan = t + [n for n in TAB if n not in t]
        if urutan != self.urutan:
            for n in self.urutan:
                self.remove(self.baris[n][0])
            for n in urutan:
                self.add(self.baris[n][0])
            self.urutan = urutan
        for n, (_, naik, turun, saklar) in self.baris.items():
            saklar.set_active(n in t)
            saklar.set_sensitive(n not in t or len(t) > 1)  # paling sedikit satu
            naik.set_sensitive(n in t and t[0] != n)
            turun.set_sensitive(n in t and t[-1] != n)


class GrupCuaca(Adw.PreferencesGroup):
    """Kota pilihan. Berlaku langsung, tidak menunggu “Terapkan”."""

    def __init__(self, panel):
        super().__init__(title="Cuaca", description="Data dari Open-Meteo.com. Hanya nama kota yang dicari dan koordinat "
                         "kotanya yang dikirim. Diperbarui tiap setengah jam selama tampilan ini diterapkan.")
        self.panel, self.hasil, self.nomor = panel, [], 0
        self.kini = Adw.ActionRow()
        self.kini.add_prefix(Gtk.Image(icon_name="mark-location-symbolic"))
        self.segar = _tombol("view-refresh-symbolic", "Perbarui sekarang", self.ambil)
        self.buang = _tombol("user-trash-symbolic", "Hapus kota", lambda: self.pilih(None))
        self.kini.add_suffix(self.segar)
        self.kini.add_suffix(self.buang)
        self.add(self.kini)
        self.isian = Adw.EntryRow(title="Cari kota atau kabupaten", show_apply_button=True)
        self.isian.connect("apply", lambda _: self.cari())
        self.add(self.isian)
        panel.refreshers.append(self.segarkan)

    def segarkan(self):
        self.set_visible("cuaca" in self.panel.backend.tweaks()["Notch/Tabs"])
        k, c = cuaca.kota(), cuaca.terakhir()
        self.kini.set_title(GLib.markup_escape_text(k["nama"]) if k else "Belum ada kota")
        ket = k["wilayah"] if k else "Cari kotanya di bawah"
        if k and c:
            jam = time.strftime("%H.%M", time.localtime(int(c.get("Waktu", 0))))
            ket = f"{c.get('Suhu')}°, {c.get('Teks', '').lower()} · pukul {jam} · {ket}"
        self.kini.set_subtitle(GLib.markup_escape_text(ket))
        for b in (self.segar, self.buang):
            b.set_visible(bool(k))

    def di_utas(self, fungsi, selesai):
        """Permintaan jaringan di utas lain; jawaban yang sudah usang diabaikan."""
        self.nomor += 1
        nomor = self.nomor

        def lapor(hasil, galat):
            if nomor == self.nomor:
                if galat:
                    self.panel.toast(str(galat))
                else:
                    selesai(hasil)
                self.segarkan()

        def kerja():
            try:
                hasil, galat = fungsi(), None
            except (cuaca.CuacaError, OSError) as e:
                hasil, galat = None, e
            GLib.idle_add(lapor, hasil, galat)
        threading.Thread(target=kerja, daemon=True).start()

    def bersihkan(self):
        for r in self.hasil:
            self.remove(r)
        self.hasil = []

    def cari(self):
        nama = self.isian.get_text().strip()
        self.bersihkan()
        if len(nama) >= 2:
            self.di_utas(lambda: cuaca.cari(nama), self.tampilkan)

    def tampilkan(self, daftar):
        self.bersihkan()
        if not daftar:
            self.panel.toast("Kota itu tidak ditemukan")
        for k in daftar:
            r = Adw.ActionRow(title=GLib.markup_escape_text(k["nama"]), subtitle=GLib.markup_escape_text(k["wilayah"]),
                              activatable=True)
            r.add_suffix(Gtk.Image(icon_name="list-add-symbolic"))
            r.connect("activated", lambda _, k=k: self.pilih(k))
            self.add(r)
            self.hasil.append(r)

    def pilih(self, k):
        try:
            cuaca.pilih(k)
        except OSError as e:
            return self.panel.toast(str(e))
        self.isian.set_text("")
        GLib.idle_add(self.bersihkan)  # barisnya sendiri yang sedang diklik
        self.segarkan()
        if k:
            self.ambil()

    def ambil(self):
        self.di_utas(cuaca.ambil, lambda _: None)


class GrupPintasan(Adw.PreferencesGroup):
    def __init__(self, panel):
        super().__init__(title="Pintasan", description=f"Paling banyak {MAKS_PINTASAN} aplikasi.")
        self.panel, self.baris, self.tampil = panel, [], None
        self.tambah = Gtk.Button(label="Tambah…", valign=Gtk.Align.CENTER)
        self.tambah.connect("clicked", self.buka)
        self.set_header_suffix(self.tambah)
        panel.refreshers.append(self.segarkan)

    def pilihan(self):
        return list(self.panel.backend.tweaks()["Notch/Shortcuts"])

    def simpan(self, daftar):
        self.panel.change(self.panel.backend.set_tweak, "Notch/Shortcuts", tuple(daftar))

    @staticmethod
    def aplikasi():
        return {a.get_id().removesuffix(".desktop"): a for a in Gio.AppInfo.get_all() if a.get_id() and a.should_show()}

    @staticmethod
    def gambar(app):
        ikon = app and app.get_icon()
        return Gtk.Image(gicon=ikon, pixel_size=32) if ikon else Gtk.Image(icon_name="application-x-executable", pixel_size=32)

    def segarkan(self):
        t = self.panel.backend.tweaks()
        self.set_visible("pintasan" in t["Notch/Tabs"])
        ada = list(t["Notch/Shortcuts"])
        self.tambah.set_sensitive(len(ada) < MAKS_PINTASAN)
        if ada == self.tampil:
            return
        self.tampil = ada
        for r in self.baris:
            self.remove(r)
        self.baris, semua = [], self.aplikasi() if ada else {}
        for nama in ada:
            app = semua.get(nama)
            r = Adw.ActionRow(title=GLib.markup_escape_text(app.get_display_name() if app else nama),
                              subtitle="" if app else "Tidak terpasang")
            r.add_prefix(self.gambar(app))
            r.add_suffix(_tombol("user-trash-symbolic", "Keluarkan", lambda n=nama: self.simpan([x for x in self.pilihan() if x != n])))
            self.add(r)
            self.baris.append(r)
        if not ada:
            r = Adw.ActionRow(title="Belum ada aplikasi", css_classes=["dim-label"])
            self.add(r)
            self.baris.append(r)

    def buka(self, _):
        cari = Gtk.SearchEntry(placeholder_text="Cari aplikasi", margin_start=12, margin_end=12, margin_bottom=6)
        daftar = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START,
                             margin_start=12, margin_end=12, margin_top=6, margin_bottom=12)
        sudah = self.pilihan()
        for nama, app in sorted(self.aplikasi().items(), key=lambda x: x[1].get_display_name().casefold()):
            if nama in sudah:
                continue
            r = Adw.ActionRow(title=GLib.markup_escape_text(app.get_display_name()), activatable=True)
            r.add_prefix(self.gambar(app))
            r.nama = nama
            daftar.append(r)
        daftar.set_filter_func(lambda r: cari.get_text().casefold() in f"{r.get_title()} {r.nama}".casefold())
        cari.connect("search-changed", lambda _: daftar.invalidate_filter())
        isi = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=daftar, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))
        isi.add_top_bar(Adw.HeaderBar())
        isi.add_top_bar(cari)
        dialog = Adw.Dialog(title="Tambah pintasan", content_width=420, content_height=520, child=isi)

        def dipilih(_, r):
            dialog.close()
            self.simpan(self.pilihan() + [r.nama])
        daftar.connect("row-activated", dipilih)
        dialog.present(self)
