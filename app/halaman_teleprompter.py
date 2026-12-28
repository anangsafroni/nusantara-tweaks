"""Bagian halaman Notch: teleprompter di tab Cermin."""
import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import efek as be  # noqa: E402
import teleprompter  # noqa: E402

TAMPILAN = [f"Notch/Prompter{k}" for k in ("Speed", "Size", "Color")]
CONTOH = "Selamat pagi, Bapak dan Ibu sekalian. Tulis naskah Anda di berkas teks biasa, lalu pilih berkasnya di bawah ini."


def baca(jalur):
    """Awal naskah, cukup untuk pratinjau dan hitungan kata; None bila bukan teks."""
    try:
        with open(jalur, "rb") as f:
            isi = f.read(128 * 1024)  # sama dengan batas di prompter_view.cpp
    except OSError:
        return None
    if b"\0" in isi:
        return None
    try:
        return isi.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        return isi[:e.start].decode("utf-8-sig") if e.start > len(isi) - 4 and len(isi) == 128 * 1024 else isi.decode("latin-1")


class Naskah(Gtk.DrawingArea):
    """Naskah selebar di notch, dengan ukuran dan warnanya."""

    def __init__(self):
        super().__init__(content_height=150, hexpand=True, overflow=Gtk.Overflow.HIDDEN)
        self.teks, self.ukuran, self.warna = CONTOH, 26, "#ffffff"
        self.set_draw_func(self.gambar)

    def tampilkan(self, teks, ukuran, warna):
        self.teks, self.ukuran, self.warna = teks[:2000], ukuran, warna
        self.queue_draw()

    def gambar(self, _, c, lebar, *__):
        c.set_source_rgb(.13, .13, .14)
        c.paint()
        tata = PangoCairo.create_layout(c)
        huruf = self.get_pango_context().get_font_description().copy()
        huruf.set_absolute_size(self.ukuran * Pango.SCALE)
        huruf.set_weight(Pango.Weight.BOLD)
        tata.set_font_description(huruf)
        tata.set_width(int(min(444, lebar - 40) * Pango.SCALE))
        tata.set_wrap(Pango.WrapMode.WORD_CHAR)
        tata.set_alignment(Pango.Alignment.CENTER)
        tata.set_text(self.teks, -1)
        c.set_source_rgb(*(int(self.warna[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        c.move_to((lebar - min(444, lebar - 40)) / 2, 14)
        PangoCairo.show_layout(c, tata)


class GrupTeleprompter(Adw.PreferencesGroup):
    def __init__(self, panel):
        super().__init__(title="Teleprompter", description="Naskah berjalan di atas gambar kamera di tab Cermin, tepat di bawah "
                         "kamera. Klik naskahnya untuk mulai atau berhenti, gulir untuk berpindah; saat merekam ia mulai sendiri.")
        self.panel, b = panel, panel.backend
        self.nyala = panel.switch("Tampilkan teleprompter", "Juga lewat ikon naskah di tab Cermin", "Notch/Prompter")
        self.naskah = Naskah()
        self.berkas = Adw.ActionRow(title="Berkas teks")
        self.sunting = self.tombol("document-edit-symbolic", "Sunting naskah", self.buka)
        self.lepas = self.tombol("edit-undo-symbolic", "Lepas berkas ini", lambda: self.simpan("Notch/PrompterFile", ""))
        pilih = Gtk.Button(label="Pilih…", valign=Gtk.Align.CENTER)
        pilih.connect("clicked", self.pilih)
        for w in (self.sunting, self.lepas, pilih):
            self.berkas.add_suffix(w)
        self.warna = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(title="Warna naskah", with_alpha=False), valign=Gtk.Align.CENTER)
        self.warna.connect("notify::rgba", self.pilih_warna)
        warna = Adw.ActionRow(title="Warna")
        warna.add_suffix(self.warna)
        ulang = Adw.ActionRow(title="Tampilan bawaan", subtitle="Kecepatan, ukuran, dan warna")
        tombol = Gtk.Button(label="Atur ulang", valign=Gtk.Align.CENTER)
        tombol.connect("clicked", lambda _: panel.change(lambda: [b.set_tweak(k, be.TWEAK_DEFAULTS[k]) for k in TAMPILAN]))
        ulang.add_suffix(tombol)
        self.laju = panel.tweak_slider("Kecepatan", "Notch/PrompterSpeed", 5, ("Lambat", "Cepat"), (120,))
        for r in (self.nyala, Adw.PreferencesRow(child=self.naskah, activatable=False, title="Pratinjau"), self.berkas, self.laju,
                  panel.tweak_slider("Ukuran", "Notch/PrompterSize", 1, ("Kecil", "Besar"), (26,)), warna, ulang):
            self.add(r)
        panel.refreshers.append(self.segarkan)

    @staticmethod
    def tombol(ikon, ket, aksi):
        t = Gtk.Button(icon_name=ikon, tooltip_text=ket, valign=Gtk.Align.CENTER, css_classes=["flat"])
        t.connect("clicked", lambda _: aksi())
        return t

    def simpan(self, kunci, nilai):
        self.panel.change(self.panel.backend.set_tweak, kunci, nilai)

    def pilih(self, _):
        def selesai(d, hasil):
            jalur = teleprompter.terpilih(d, hasil)
            if jalur and baca(jalur) is None:
                self.panel.toast("Itu bukan berkas teks biasa. Simpan naskahnya sebagai .txt dulu.")
            elif jalur:
                self.simpan("Notch/PrompterFile", jalur)
        teleprompter.dialog(kini=self.panel.backend.tweaks()["Notch/PrompterFile"]).open(self.get_root(), None, selesai)

    def buka(self):
        jalur = self.panel.backend.tweaks()["Notch/PrompterFile"]
        Gtk.FileLauncher(file=be.Gio.File.new_for_path(jalur)).launch(self.get_root(), None, None)

    def pilih_warna(self, tombol, _):
        w = tombol.get_rgba()
        self.simpan("Notch/PrompterColor", "#" + "".join(f"{round(v * 255):02x}" for v in (w.red, w.green, w.blue)))

    def segarkan(self):
        t = self.panel.backend.tweaks()
        self.set_visible("cermin" in t["Notch/Tabs"])
        jalur, laju = t["Notch/PrompterFile"], t["Notch/PrompterSpeed"]
        teks = baca(jalur) if jalur else None
        kata = len((teks or "").split())
        ket = "Belum ada; naskah dalam berkas .txt"
        if jalur:
            menit = kata / laju
            lama = f"{max(1, round(menit * 60))} detik" if menit < 1 else f"{menit:.0f} menit"
            ket = f"{os.path.basename(jalur)} · {kata} kata, kira-kira {lama}" if kata else f"{os.path.basename(jalur)} · kosong atau bukan teks"
        self.berkas.set_subtitle(GLib.markup_escape_text(ket))
        for w in (self.sunting, self.lepas):
            w.set_visible(bool(jalur))
        self.laju.set_subtitle(f"{laju} kata per menit")
        self.naskah.tampilkan(teks.strip() if kata else CONTOH, t["Notch/PrompterSize"], t["Notch/PrompterColor"])
        w = Gdk.RGBA()
        w.parse(t["Notch/PrompterColor"])
        self.warna.set_rgba(w)
