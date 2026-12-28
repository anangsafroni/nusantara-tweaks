"""Tampilan: ikon, kursor, font, wallpaper, kaca, dan CSS GTK, lewat D-Bus Bayu, dengan cadangan."""
import json
import os
import re
from pathlib import Path

from gi.repository import Gio, GLib

HOME = Path.home()
DASAR = Path(os.environ.get("NUSANTARA_TAHOE") or "/usr/share/nusantara-tahoe")
IKON = Path(os.environ.get("NUSANTARA_TAHOE_IKON") or "/usr/share/icons")
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "nusantara-tahoe"
CADANGAN = STATE / "tema.json"
WALLPAPER = DASAR / "wallpaper"
TWEAK = CONFIG / "bayu" / "tweak.conf"
TAMPILAN = ("org.bayu.Services", "/org/bayu/Services/Appearance", "org.bayu.Services.Appearance")

# Dua gaya. Angkanya pendekatan mata, bukan ukuran resmi Apple: Tahoe lebih bening dengan sudut sangat
# bulat; Golden Gate (macOS 27) kacanya lebih pekat dan terbaca, sudutnya lebih kecil dan seragam.
GAYA = {
    "tahoe": {"nama": "macOS Tahoe (26)", "sudut": 26, "blur": "1", "dock": 0.2},
    "golden-gate": {"nama": "macOS Golden Gate (27)", "sudut": 16, "blur": "1.6", "dock": 0.6},
}
TEMA_IKON = {"tahoe": "NusantaraTahoe", "nusantara": "NusantaraMac"}
KURSOR = "MacTahoe-cursors"
# Putih, dengan salinan hitam di sebelahnya (putih-gelap.png): compositor memilih menurut terang wallpaper di
# belakang bilah atas. Sampai versi 1.0.1 logonya ditukar menurut mode, dan yang hitam bisa masih tersimpan.
LOGO = DASAR / "logo" / "putih.png"
LOGO_LAMA = DASAR / "logo" / "hitam.png"

# properti -> (tipe, penyetel)
PROPERTI = {
    "iconTheme": ("s", "setIconTheme"), "cursorTheme": ("s", "setCursorTheme"),
    "systemFont": ("s", "setSystemFont"), "accentColor": ("i", "setAccentColor"),
    "continuousCorners": ("b", "setContinuousCorners"), "isDarkMode": ("b", "setDarkMode"),
    "wallpaperFollows": ("i", "setWallpaperFollows"), "backgroundType": ("i", "setBackgroundType"),
}
KACA = ("Blur", "BlurStrength", "Refraction")
BENTUK = ("Shadow", "CornerRadius")
LETAK = "org.gnome.desktop.wm.preferences", "button-layout"
LETAK_KIRI = "close,minimize,maximize:"


class TemaError(Exception):
    pass


def tulis(berkas, teks):
    if berkas.is_symlink():
        berkas = berkas.resolve()
    berkas.parent.mkdir(parents=True, exist_ok=True)
    baru = berkas.with_name(berkas.name + ".tmp")
    baru.write_text(teks)
    baru.replace(berkas)


def baca(berkas):
    try:
        return berkas.read_text()
    except FileNotFoundError:
        return None


def ganti_kunci(teks, bagian, nilai):
    """Ubah kunci di satu bagian INI saja (None: buang kuncinya); baris lain tidak disentuh."""
    hasil, di_dalam, sisa = [], False, dict(nilai)

    def tambah():
        akhir = len(hasil)
        while akhir and not hasil[akhir - 1].strip():
            akhir -= 1
        hasil[akhir:akhir] = [f"{k}={v}" for k, v in sisa.items() if v is not None]
        sisa.clear()
    ada = False
    for baris in teks.splitlines():
        if baris.strip().startswith("["):
            if di_dalam:
                tambah()
            di_dalam = baris.strip() == f"[{bagian}]"
            ada = ada or di_dalam
        elif di_dalam and "=" in baris:
            kunci = baris.split("=", 1)[0].strip()
            if kunci in sisa:
                v = sisa.pop(kunci)
                if v is None:
                    continue
                baris = f"{kunci}={v}"
        hasil.append(baris)
    if di_dalam:
        tambah()
    elif not ada and any(v is not None for v in sisa.values()):
        hasil += ["", f"[{bagian}]"]
        tambah()
    return "\n".join(hasil).lstrip("\n") + "\n"


def nilai_kunci(teks, bagian, kunci):
    di_dalam = False
    for baris in (teks or "").splitlines():
        if baris.strip().startswith("["):
            di_dalam = baris.strip() == f"[{bagian}]"
        elif di_dalam and "=" in baris and baris.split("=", 1)[0].strip() == kunci:
            return baris.split("=", 1)[1].strip()
    return None


def nama_ikon(gaya_ikon, gelap):
    return TEMA_IKON[gaya_ikon] + ("-dark" if gelap else "")


def letak_gtk():
    return Gio.Settings.new(LETAK[0]).get_string(LETAK[1])


def setel_letak_gtk(nilai):
    Gio.Settings.new(LETAK[0]).set_string(LETAK[1], nilai)
    Gio.Settings.sync()


class Tema:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def panggil(self, antarmuka, metode, isi=None):
        try:
            hasil = self.bus.call_sync(TAMPILAN[0], TAMPILAN[1], antarmuka, metode, isi, None,
                                       Gio.DBusCallFlags.NONE, 8000, None).unpack()
        except GLib.Error as e:
            raise TemaError(f"{metode}: {e.message}") from e
        return hasil[0] if hasil else None

    def keadaan(self):
        return self.panggil("org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (TAMPILAN[2],)))

    def setel(self, nama, nilai):
        tipe, metode = PROPERTI[nama]
        self.panggil(TAMPILAN[2], metode, GLib.Variant(f"({tipe})", (nilai,)))

    def setel_wallpaper(self, jalur):
        self.panggil(TAMPILAN[2], "setWallpaper", GLib.Variant("(s)", (str(jalur),)))

    def terpasang(self):
        return CADANGAN.exists()

    def cadangkan(self):
        if CADANGAN.exists():
            return
        kini, tweak = self.keadaan(), baca(TWEAK)
        tulis(CADANGAN, json.dumps({
            "versi": 1,
            "properti": {k: kini[k] for k in PROPERTI if k in kini},
            "wallpaper": kini.get("dynamicWallpaper") or kini.get("wallpaper"),
            "letak": letak_gtk(),
            "kompositor": {k: nilai_kunci(tweak, "Compositor", k) for k in (*KACA, *BENTUK)},
        }, indent=2))

    def css(self, pasang, sudut=0):
        """Baris impor kita tepat setelah milik Bayu, yang harus selalu pertama."""
        for gtk in ("gtk-3.0", "gtk-4.0"):
            berkas, milik = CONFIG / gtk / "gtk.css", CONFIG / gtk / "nusantara-tahoe.css"
            impor = '@import url("nusantara-tahoe.css");'
            semula = baca(berkas) or ""
            baris = [b for b in semula.splitlines() if b != impor]
            if pasang:
                tulis(milik, (DASAR / "css" / f"{gtk}.css").read_text().replace("@SUDUT@", str(sudut)))
                n = 0
                while n < len(baris) and baris[n].startswith("@import") and "bayu-services" in baris[n]:
                    n += 1
                baris.insert(n, impor)
            teks = "\n".join(baris) + "\n" if baris else ""
            if teks != semula:
                tulis(berkas, teks)
            if not pasang:
                milik.unlink(missing_ok=True)

    def mode(self, gelap):
        if self.keadaan()["isDarkMode"] != gelap:
            self.setel("isDarkMode", gelap)

    def tampilan(self, gaya_ikon):
        kini = self.keadaan()
        ikon = nama_ikon(gaya_ikon, kini["isDarkMode"])
        if not (IKON / ikon / "index.theme").exists():
            raise TemaError(f"tema ikon {ikon} tidak ada di {IKON}")
        for nama, nilai in (("iconTheme", ikon), ("cursorTheme", KURSOR), ("systemFont", "Inter"),
                            ("accentColor", 0), ("continuousCorners", True)):
            if kini.get(nama) != nilai:
                self.setel(nama, nilai)

    def pakai_wallpaper(self):
        self.setel("backgroundType", 0)
        self.setel_wallpaper(WALLPAPER)

    def jendela(self, gaya, kaca, tombol_kiri):
        """Sudut, bayangan, kaca, dan letak tombol jendela."""
        g = GAYA[gaya]
        nilai = {"Shadow": "1", "CornerRadius": str(g["sudut"]), "Blur": str(kaca).lower(),
                 "BlurStrength": g["blur"], "Refraction": str(kaca).lower()}
        teks = ganti_kunci(baca(TWEAK) or "", "Compositor", nilai)
        tulis(TWEAK, ganti_kunci(teks, "Window", {"ButtonsLeft": str(tombol_kiri).lower()}))
        self.css(True, g["sudut"])
        setel_letak_gtk(LETAK_KIRI if tombol_kiri else json.loads(CADANGAN.read_text())["letak"])

    def kembalikan(self):
        try:
            simpanan = json.loads(CADANGAN.read_text())
        except FileNotFoundError:
            raise TemaError("belum ada cadangan; tema belum pernah diterapkan") from None
        masalah = []
        for nama, nilai in simpanan["properti"].items():
            try:
                self.setel(nama, nilai)
            except TemaError as e:
                masalah.append(str(e))
        if simpanan["wallpaper"]:
            try:
                self.setel_wallpaper(simpanan["wallpaper"])
                self.setel("wallpaperFollows", simpanan["properti"]["wallpaperFollows"])
            except (TemaError, KeyError) as e:
                masalah.append(str(e))
        if TWEAK.exists():  # sisanya dikembalikan efek.py, yang mencadangkan seluruh isinya
            tulis(TWEAK, ganti_kunci(baca(TWEAK), "Compositor", simpanan["kompositor"]))
        self.css(False)
        setel_letak_gtk(simpanan["letak"])
        if masalah:
            raise TemaError("; ".join(masalah))
        CADANGAN.unlink()
