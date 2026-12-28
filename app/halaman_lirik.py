"""Bagian halaman Notch: lirik melayang, tampilannya, dan sumbernya."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import efek as be  # noqa: E402

TAMPILAN = [f"Notch/Lyrics{k}" for k in ("Size", "X", "Y", "Color", "Font")]
SUMBER = {"lrclib": ("lrclib.net", "Judul dan artis lagu dikirim ke lrclib.net; video musik di browser juga termasuk"),
          "semua": ("Keduanya", "Bila tidak ada di lrclib.net, judul dan artisnya juga dikirim ke "
                    "music.163.com (Tiongkok), lewat jalur tidak resmi yang bisa berhenti sewaktu-waktu"),
          "netease": ("NetEase", "Judul dan artis lagu dikirim ke music.163.com (Tiongkok), lewat jalur tidak "
                      "resmi yang bisa berhenti sewaktu-waktu"),
          "berkas": ("Berkas sendiri", "Tanpa internet; tidak ada yang dikirim")}


def _rgb(warna):
    return [int(warna[i:i + 2], 16) / 255 for i in (1, 3, 5)]


class Layar(Gtk.DrawingArea):
    """Layar kecil dengan lirik di tempat, ukuran, dan warna yang dipilih; rumusnya sama dengan lyrics_window.cpp."""
    TINGGI = 210

    def __init__(self):
        super().__init__(content_height=self.TINGGI, hexpand=True, overflow=Gtk.Overflow.HIDDEN)
        self.nilai = [be.TWEAK_DEFAULTS[k] for k in TAMPILAN]
        self.set_draw_func(self.gambar)

    def tampilkan(self, nilai):
        self.nilai = nilai
        self.queue_draw()

    def gambar(self, _, c, lebar, tinggi, *__):
        ukuran, x, y, warna, font = self.nilai
        c.set_source_rgb(.33, .45, .62)
        c.paint()
        k = tinggi / 900  # layar setinggi 900 piksel
        c.set_source_rgba(1, 1, 1, .25)
        c.rectangle(0, 0, lebar, 28 * k)
        c.fill()
        s, rgb = ukuran / 26 * k, _rgb(warna)
        baris = []
        for teks, besar, tebal in (("Betapa hatiku takkan pilu", 26, Pango.Weight.BOLD), ("Telah gugur pahlawanku", 15, Pango.Weight.MEDIUM)):
            tata = PangoCairo.create_layout(c)
            huruf = Pango.FontDescription()
            huruf.set_family(font or self.get_pango_context().get_font_description().get_family() or "Sans")
            huruf.set_absolute_size(besar * s * Pango.SCALE)
            huruf.set_weight(tebal)
            tata.set_font_description(huruf)
            tata.set_text(teks, -1)
            baris.append(tata)
        w = min(lebar - 36 * k, max(t.get_pixel_size()[0] for t in baris) + 48 * s)
        h, tepi, atas = 92 * s, 18 * k, 28 * k
        kiri = tepi + (lebar - 2 * tepi - w) * x / 100
        puncak = atas + tepi + (tinggi - atas - 2 * tepi - h) * y / 100
        gelap = .299 * rgb[0] + .587 * rgb[1] + .114 * rgb[2] < 110 / 255
        r = 22 * s
        c.new_sub_path()
        for px, py, a in ((kiri + w - r, puncak + r, -1), (kiri + w - r, puncak + h - r, 0),
                          (kiri + r, puncak + h - r, 1), (kiri + r, puncak + r, 2)):
            c.arc(px, py, r, a * 1.5708, (a + 1) * 1.5708)
        c.close_path()
        c.set_source_rgba(*((1, 1, 1, .72) if gelap else (0, 0, 0, .58)))
        c.fill()
        for tata, tengah, alfa in zip(baris, (31, 64), (1, .78)):
            tw, th = tata.get_pixel_size()
            c.set_source_rgba(*rgb, alfa)
            c.move_to(kiri + (w - tw) / 2, puncak + tengah * s - th / 2)
            PangoCairo.show_layout(c, tata)


class GrupLirik(Adw.PreferencesGroup):
    def __init__(self, panel):
        super().__init__(title="Lirik melayang", description="Tampil di desktop selama lagu diputar.")
        self.panel, b = panel, panel.backend
        self.nyala = panel.switch("Tampilkan lirik", "", "Notch/Lyrics")
        self.layar = Layar()

        self.warna = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(title="Warna lirik", with_alpha=False), valign=Gtk.Align.CENTER)
        self.warna.connect("notify::rgba", self.pilih_warna)
        warna = Adw.ActionRow(title="Warna", subtitle="Latarnya menjadi terang bila warnanya gelap")
        warna.add_suffix(self.warna)

        self.font = Adw.ActionRow(title="Font")
        pilih = Gtk.Button(label="Pilih…", valign=Gtk.Align.CENTER)
        pilih.connect("clicked", self.pilih_font)
        self.font_bawaan = self.bawaan("Notch/LyricsFont", "Pakai font sistem")
        self.font.add_suffix(self.font_bawaan)
        self.font.add_suffix(pilih)

        kunci = list(SUMBER)
        self.sumber = panel.combo("Sumber lirik", [j for j, _ in SUMBER.values()],
                                  lambda: kunci.index(b.tweaks()["Notch/LyricsSource"]),
                                  lambda i: b.set_tweak("Notch/LyricsSource", kunci[i]))
        self.folder = Adw.ActionRow(title="Folder lirik sendiri")
        buka = Gtk.Button(label="Pilih…", valign=Gtk.Align.CENTER)
        buka.connect("clicked", self.pilih_folder)
        self.folder_bawaan = self.bawaan("Notch/LyricsFolder", "Lepas folder ini")
        self.folder.add_suffix(self.folder_bawaan)
        self.folder.add_suffix(buka)

        ulang = Adw.ActionRow(title="Tampilan bawaan", subtitle="Ukuran, posisi, warna, dan font")
        tombol = Gtk.Button(label="Atur ulang", valign=Gtk.Align.CENTER)
        tombol.connect("clicked", lambda _: panel.change(lambda: [b.set_tweak(k, be.TWEAK_DEFAULTS[k]) for k in TAMPILAN]))
        ulang.add_suffix(tombol)

        self.isi = [Adw.PreferencesRow(child=self.layar, activatable=False, title="Pratinjau"),
                    panel.tweak_slider("Ukuran", "Notch/LyricsSize", 1, ("Kecil", "Besar"), (26,)),
                    panel.tweak_slider("Posisi mendatar", "Notch/LyricsX", 1, ("Kiri", "Kanan"), (50,)),
                    panel.tweak_slider("Posisi tegak", "Notch/LyricsY", 1, ("Atas", "Bawah"), (50,)),
                    warna, self.font, self.sumber, self.folder, ulang]
        for r in (self.nyala, *self.isi):
            self.add(r)
        panel.refreshers.append(self.segarkan)

    def bawaan(self, kunci, ket):
        t = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text=ket, valign=Gtk.Align.CENTER, css_classes=["flat"])
        t.connect("clicked", lambda _: self.simpan(kunci, ""))
        return t

    def simpan(self, kunci, nilai):
        self.panel.change(self.panel.backend.set_tweak, kunci, nilai)

    def pilih_warna(self, tombol, _):
        w = tombol.get_rgba()
        self.simpan("Notch/LyricsColor", "#" + "".join(f"{round(v * 255):02x}" for v in (w.red, w.green, w.blue)))

    def pilih_font(self, _):
        def selesai(dialog, hasil):
            try:
                keluarga = dialog.choose_family_finish(hasil)
            except GLib.Error:  # dibatalkan
                return
            if keluarga:
                self.simpan("Notch/LyricsFont", keluarga.get_name())
        Gtk.FontDialog(title="Font lirik").choose_family(self.get_root(), None, None, selesai)

    def pilih_folder(self, _):
        def selesai(dialog, hasil):
            try:
                jalur = dialog.select_folder_finish(hasil).get_path()
            except GLib.Error:
                return
            if jalur:
                self.simpan("Notch/LyricsFolder", jalur)
        kini = self.panel.backend.tweaks()["Notch/LyricsFolder"]
        Gtk.FileDialog(title="Folder lirik", initial_folder=Gio.File.new_for_path(kini) if kini else None).select_folder(
            self.get_root(), None, selesai)

    def segarkan(self):
        t = self.panel.backend.tweaks()
        bisa = t["Notch/Shape"] != "none" and t["Notch/Music"]
        self.nyala.set_sensitive(bisa)
        self.nyala.set_subtitle("" if bisa else "Butuh notch dan “Musik” yang menyala")
        for r in self.isi:
            r.set_sensitive(bisa and t["Notch/Lyrics"])
        self.layar.tampilkan([t[k] for k in TAMPILAN])
        warna = Gdk.RGBA()
        warna.parse(t["Notch/LyricsColor"])
        self.warna.set_rgba(warna)
        self.font.set_subtitle(GLib.markup_escape_text(t["Notch/LyricsFont"] or "Font sistem"))
        self.font_bawaan.set_visible(bool(t["Notch/LyricsFont"]))
        self.sumber.set_subtitle(SUMBER[t["Notch/LyricsSource"]][1])
        self.folder.set_subtitle(GLib.markup_escape_text(
            t["Notch/LyricsFolder"] or "Berkas “Artis - Judul.lrc”, dipakai sebelum sumber di internet"))
        self.folder_bawaan.set_visible(bool(t["Notch/LyricsFolder"]))
