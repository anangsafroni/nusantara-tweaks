"""Bagian halaman Notch: ukuran dan posisi cermin, dan folder rekaman videonya."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

import cermin  # noqa: E402
import efek as be  # noqa: E402

TAMPILAN = [f"Notch/Mirror{k}" for k in ("Size", "Float", "X", "Y")]


class Layar(Gtk.DrawingArea):
    """Layar kecil dengan cermin di tempat dan ukurannya; rumusnya sama dengan notch_window.cpp."""
    TINGGI = 210

    def __init__(self):
        super().__init__(content_height=self.TINGGI, hexpand=True, overflow=Gtk.Overflow.HIDDEN)
        self.nilai = [100, False, 100.0, 0.0, False]
        self.set_draw_func(self.gambar)

    def tampilkan(self, *nilai):
        self.nilai = nilai
        self.queue_draw()

    @staticmethod
    def kotak(c, x, y, w, h, r):
        c.new_sub_path()
        for px, py, a in ((x + w - r, y + r, -1), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2)):
            c.arc(px, py, r, a * 1.5708, (a + 1) * 1.5708)
        c.close_path()

    def gambar(self, _, c, lebar, tinggi, *__):
        ukuran, lepas, x, y, naskah = self.nilai
        # Layar 1440x900 di tengah, supaya kiri dan kanannya sebanding.
        k = min(tinggi / 900, lebar / 1440)
        c.set_source_rgb(.2, .2, .22)
        c.paint()
        c.translate((lebar - 1440 * k) / 2, (tinggi - 900 * k) / 2)
        c.scale(k, k)
        c.rectangle(0, 0, 1440, 900)
        c.set_source_rgb(.33, .45, .62)
        c.fill_preserve()
        c.clip()
        c.set_source_rgba(1, 1, 1, .25)
        c.rectangle(0, 0, 1440, 32)
        c.fill()
        w = min(484 * max(100, ukuran) / 100 if naskah else 364 * ukuran / 100, 1380, (868 - 123) * 16 / 9)
        h = w * 9 / 16
        pw, ph = w + 36, h + 99
        kiri = 12 + (1440 - 24 - pw) * x / 100 if lepas else (1440 - pw) / 2
        atas = 44 + (868 - 24 - ph) * y / 100 if lepas else -26
        c.set_source_rgb(0, 0, 0)
        self.kotak(c, kiri, atas, pw, ph if lepas else ph + 26, 26)
        c.fill()
        atas = max(atas, 0)
        self.kotak(c, kiri + 18, atas + 36, w, h, 16)
        c.set_source_rgb(.42, .44, .48)
        c.fill()
        c.set_source_rgb(.75, .77, .8)  # orang di cermin
        c.save()
        self.kotak(c, kiri + 18, atas + 36, w, h, 16)
        c.clip()
        c.arc(kiri + 18 + w / 2, atas + 36 + h * .42, h * .17, 0, 6.2832)
        c.fill()
        c.arc(kiri + 18 + w / 2, atas + 36 + h * 1.02, h * .36, 0, 6.2832)
        c.fill()
        c.restore()
        c.set_source_rgb(.95, .25, .22)
        c.arc(kiri + pw / 2 + 23, atas + 36 + h + 28, 14, 0, 6.2832)
        c.fill()


class GrupCermin(Adw.PreferencesGroup):
    def __init__(self, panel):
        super().__init__(title="Cermin", description="Kamera di notch. Yang melayang bisa diseret ke mana saja dan tetap "
                         "terbuka sampai ditutup dengan tombol silangnya.")
        self.panel, b = panel, panel.backend
        self.layar = Layar()
        self.letak = [panel.tweak_slider("Posisi mendatar", "Notch/MirrorX", 1, ("Kiri", "Kanan"), (50,)),
                      panel.tweak_slider("Posisi tegak", "Notch/MirrorY", 1, ("Atas", "Bawah"), (50,))]
        ulang = Adw.ActionRow(title="Tampilan bawaan", subtitle="Ukuran dan posisi")
        tombol = Gtk.Button(label="Atur ulang", valign=Gtk.Align.CENTER)
        tombol.connect("clicked", lambda _: panel.change(b.set_tweaks, {k: be.TWEAK_DEFAULTS[k] for k in TAMPILAN}))
        ulang.add_suffix(tombol)

        self.folder = Adw.ActionRow(title="Simpan rekaman video di")
        self.lepas = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Kembali ke Video/Kamera", valign=Gtk.Align.CENTER,
                                css_classes=["flat"])
        self.lepas.connect("clicked", lambda _: panel.change(b.set_tweak, "Notch/VideoFolder", ""))
        lihat = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Buka foldernya", valign=Gtk.Align.CENTER,
                           css_classes=["flat"])
        lihat.connect("clicked", self.buka)
        pilih = Gtk.Button(label="Pilih…", valign=Gtk.Align.CENTER)
        pilih.connect("clicked", self.pilih)
        for w in (self.lepas, lihat, pilih):
            self.folder.add_suffix(w)

        for r in (Adw.PreferencesRow(child=self.layar, activatable=False, title="Pratinjau"),
                  panel.tweak_slider("Ukuran", "Notch/MirrorSize", 5, ("Kecil", "Besar"), (100,)),
                  panel.combo("Posisi", ["Menempel di notch", "Melayang"], lambda: int(b.tweaks()["Notch/MirrorFloat"]),
                              lambda i: b.set_tweak("Notch/MirrorFloat", bool(i))),
                  *self.letak, ulang, self.folder):
            self.add(r)
        panel.refreshers.append(self.segarkan)

    def buka(self, _):
        try:
            folder = cermin.folder_video()
        except OSError as e:
            return self.panel.toast(str(e))
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(folder))).launch(self.get_root(), None, None)

    def pilih(self, _):
        def selesai(dialog, hasil):
            try:
                jalur = dialog.select_folder_finish(hasil).get_path()
            except GLib.Error:  # dibatalkan
                return
            if not jalur or not cermin.bisa_ditulisi(jalur) or not jalur.isprintable():
                return self.panel.toast("Folder itu tidak bisa ditulisi. Pilih folder lain.")
            self.panel.change(self.panel.backend.set_tweak, "Notch/VideoFolder", jalur)
        try:
            kini = Gio.File.new_for_path(str(cermin.folder_video()))
        except OSError:
            kini = None
        Gtk.FileDialog(title="Folder rekaman video", initial_folder=kini).select_folder(self.get_root(), None, selesai)

    def segarkan(self):
        t = self.panel.backend.tweaks()
        self.set_visible("cermin" in t["Notch/Tabs"])
        self.layar.tampilkan(*(t[k] for k in TAMPILAN), t["Notch/Prompter"])
        for r in self.letak:
            r.set_visible(t["Notch/MirrorFloat"])
        folder = t["Notch/VideoFolder"]
        ket = folder or str(cermin.folder_bawaan())
        if folder and not cermin.bisa_ditulisi(folder):
            ket += "\nSedang tidak ada atau tidak bisa ditulisi; sementara ke Video/Kamera"
        self.folder.set_subtitle(GLib.markup_escape_text(ket))
        self.lepas.set_visible(bool(folder))
