"""nusantara-tweaks --paksa-keluar: jendela “Paksa Keluar Aplikasi” dari menu logo."""
import json
import os
import signal
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

JENDELA = ("org.bayu.WindowDebug1", "/org/bayu/WindowDebug1", "org.bayu.WindowDebug1")
RUNTIME = ("org.bayu.AppRuntime", "/AppRuntime", "org.bayu.AppRuntime")
# Mengakhiri salah satunya sama dengan keluar dari sesi, atau menutup jendela ini sendiri.
DILINDUNGI = {"bayu-session", "bayu-compositor", "bayu-services", "bayu-appruntime", "bayu-dm", "systemd"}


def panggil(bus, tujuan, metode, isi=None):
    hasil = bus.call_sync(*tujuan, metode, isi, None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()
    return hasil[0] if hasil else None


def mulai(pid):
    """Saat proses itu dimulai, untuk mengenali nomor yang sudah dipakai proses lain; None bila bukan milik pengguna."""
    try:
        if os.stat(f"/proc/{pid}").st_uid != os.getuid():
            return None
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def program(pid):
    try:
        return os.path.basename(os.readlink(f"/proc/{pid}/exe")).removesuffix(" (deleted)")
    except OSError:
        return ""


def saring(jendela):
    """{pid: (id aplikasi, judul)} dari jendela biasa; None bila compositornya belum memberi nomor proses."""
    if jendela and not any("pid" in w for w in jendela):
        return None
    desktop = {w.get("pid") for w in jendela if w["role"] == "desktop"}
    hasil = {}
    for w in jendela:
        pid = w.get("pid", 0)
        if w["role"] != "normal" or w["popup"] or pid <= 1 or pid == os.getpid() or pid in desktop:
            continue
        if mulai(pid) and program(pid) not in DILINDUNGI:
            hasil.setdefault(pid, (w["appId"], w["title"]))
    return hasil


def akhiri(bus, pid, sejak, nama):
    """Hentikan prosesnya, lalu sisa aplikasinya lewat AppRuntime."""
    lain = []
    try:
        lain = panggil(bus, RUNTIME, "pidsForApplication", GLib.Variant("(s)", (nama,))) or []
    except GLib.Error:
        pass
    if mulai(pid) != sejak or sejak is None:
        return
    os.kill(pid, signal.SIGKILL)
    for p in {pid, *lain}:
        try:
            panggil(bus, RUNTIME, "forceQuitByPid", GLib.Variant("(u)", (p,)))
        except GLib.Error:
            pass


class Jendela(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Paksa Keluar Aplikasi", default_width=420, default_height=460)
        self.bus, self.kini, self.semua = Gio.bus_get_sync(Gio.BusType.SESSION), None, {}
        self.daftar = Gtk.ListBox(css_classes=["boxed-list"], valign=Gtk.Align.START, margin_start=16, margin_end=16,
                                  margin_top=6, margin_bottom=16)
        self.daftar.connect("row-selected", lambda _, r: self.tombol.set_sensitive(bool(r)))
        self.kosong = Adw.StatusPage(icon_name="emblem-ok-symbolic", title="Tidak ada aplikasi yang terbuka")
        self.tumpuk = Gtk.Stack(vexpand=True)
        self.tumpuk.add_named(Gtk.ScrolledWindow(child=self.daftar, hscrollbar_policy=Gtk.PolicyType.NEVER), "ada")
        self.tumpuk.add_named(self.kosong, "kosong")
        ket = Gtk.Label(label="Bila sebuah aplikasi tidak menjawab, pilih namanya lalu tekan Paksa Keluar. "
                              "Pekerjaan yang belum disimpan di dalamnya akan hilang.",
                        wrap=True, xalign=0, margin_start=18, margin_end=18, margin_top=4, margin_bottom=6, css_classes=["dim-label"])
        self.tombol = Gtk.Button(label="Paksa Keluar", css_classes=["destructive-action"], sensitive=False)
        self.tombol.connect("clicked", self.tanya)
        bawah = Gtk.ActionBar()
        bawah.pack_end(self.tombol)
        badan = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        badan.append(ket)
        badan.append(self.tumpuk)
        isi = Adw.ToolbarView(content=badan)
        isi.add_top_bar(Adw.HeaderBar())
        isi.add_bottom_bar(bawah)
        self.set_content(isi)
        self.segarkan()
        jam = GLib.timeout_add_seconds(2, self.segarkan)
        self.connect("close-request", lambda _: GLib.source_remove(jam) and False)

    def segarkan(self):
        try:
            ada = saring(json.loads(panggil(self.bus, JENDELA, "ListWindows")))
        except (GLib.Error, ValueError, TypeError):
            ada = None
        if ada is None:
            self.kosong.set_title("Belum tersedia")
            self.kosong.set_description("Keluar lalu masuk lagi lewat sesi Nusantara Tweaks yang baru.")
            ada = {}
        kunci = {p: n for p, (n, _) in ada.items()}
        if kunci == self.kini:
            return True
        terpilih = getattr(self.daftar.get_selected_row(), "pid", None)
        self.kini = kunci
        self.daftar.remove_all()
        self.semua = {a.get_id().removesuffix(".desktop").casefold(): a for a in Gio.AppInfo.get_all() if a.get_id()}

        def rupa(nama, judul):
            app = self.semua.get(nama.casefold())
            return (app.get_display_name() if app else nama or judul or "Tanpa nama"), app and app.get_icon()
        for pid, (nama, judul) in sorted(ada.items(), key=lambda x: rupa(*x[1])[0].casefold()):
            tampil, ikon = rupa(nama, judul)
            r = Adw.ActionRow(title=GLib.markup_escape_text(tampil))
            r.add_prefix(Gtk.Image(gicon=ikon, pixel_size=32) if ikon else
                         Gtk.Image(icon_name="application-x-executable", pixel_size=32))
            r.pid, r.sejak, r.nama = pid, mulai(pid), nama
            self.daftar.append(r)
            if pid == terpilih:
                self.daftar.select_row(r)
        self.tombol.set_sensitive(bool(self.daftar.get_selected_row()))
        self.tumpuk.set_visible_child_name("ada" if ada else "kosong")
        return True

    def tanya(self, _):
        r = self.daftar.get_selected_row()
        if not r:
            return
        d = Adw.AlertDialog(heading=f"Paksa keluar “{r.get_title()}”?", heading_use_markup=True,
                            body="Perubahan yang belum disimpan akan hilang.", default_response="batal", close_response="batal")
        d.add_response("batal", "Batal")
        d.add_response("ya", "Paksa Keluar")
        d.set_response_appearance("ya", Adw.ResponseAppearance.DESTRUCTIVE)
        pid, sejak, nama = r.pid, r.sejak, r.nama

        def jawab(_, kata):
            if kata == "ya":
                try:
                    akhiri(self.bus, pid, sejak, nama)
                except OSError:  # sudah berakhir
                    pass
                GLib.timeout_add(300, lambda: self.segarkan() and False)
        d.connect("response", jawab)
        d.present(self)


def main():
    app = Adw.Application(application_id="id.igos.NusantaraTahoe.PaksaKeluar")
    app.connect("activate", lambda a: (a.get_active_window() or Jendela(a)).present())
    return app.run([])
