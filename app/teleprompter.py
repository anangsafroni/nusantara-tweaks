"""nusantara-tweaks --teleprompter: dipakai notch untuk menyimpan setelan dan memilih berkas teksnya."""
import sys
from pathlib import Path

PAKAI = "Pakai: nusantara-tweaks --teleprompter [nyala|mati|tukar|pilih] [berkas=…] [kecepatan=40-300] [ukuran=14-60] [warna=#rrggbb]"
KUNCI = {"berkas": "Notch/PrompterFile", "kecepatan": "Notch/PrompterSpeed", "ukuran": "Notch/PrompterSize",
         "warna": "Notch/PrompterColor"}


def dialog(judul="Naskah teleprompter", kini=""):
    """Dialog pemilih berkas teks, dipakai juga oleh halaman setelan."""
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, Gtk
    teks, semua = Gtk.FileFilter(name="Berkas teks"), Gtk.FileFilter(name="Semua berkas")
    teks.add_mime_type("text/plain")
    teks.add_mime_type("text/markdown")
    semua.add_pattern("*")
    saring = Gio.ListStore.new(Gtk.FileFilter)
    saring.append(teks)
    saring.append(semua)
    d = Gtk.FileDialog(title=judul, filters=saring)
    if kini:
        d.set_initial_file(Gio.File.new_for_path(kini))
    return d


def terpilih(d, hasil):
    """Jalur yang dipilih, atau kosong bila dibatalkan."""
    from gi.repository import GLib
    try:
        return d.open_finish(hasil).get_path() or ""
    except GLib.Error:
        return ""


def pilih(kini):
    from gi.repository import GLib
    putaran, jalur = GLib.MainLoop(), []

    def selesai(d, hasil):
        jalur.append(terpilih(d, hasil))
        putaran.quit()
    dialog(kini=kini).open(None, None, selesai)
    putaran.run()
    return jalur[0]


def main(argv):
    import efek
    b = efek.Backend()
    kini, ubah = b.tweaks(), {}
    for a in argv:
        nama, ada, nilai = a.partition("=")
        if a in ("nyala", "mati", "tukar"):
            ubah["Notch/Prompter"] = not kini["Notch/Prompter"] if a == "tukar" else a == "nyala"
        elif a == "pilih":
            jalur = pilih(kini["Notch/PrompterFile"])
            if not jalur:
                return 1
            ubah |= {"Notch/PrompterFile": jalur, "Notch/Prompter": True}
        elif ada and nama in KUNCI:
            bawaan, batas = efek.TWEAKS[KUNCI[nama]]
            try:
                if nama == "berkas":
                    nilai = str(Path(nilai).resolve(strict=True)) if nilai else ""
                elif nama == "warna" and not batas(nilai):
                    raise ValueError
                elif isinstance(bawaan, int):
                    nilai = min(max(int(nilai), batas[0]), batas[1])
            except (OSError, ValueError):
                sys.exit(f"Tidak bisa dipakai: {a}\n{PAKAI}")
            ubah[KUNCI[nama]] = nilai
        else:
            sys.exit(PAKAI)
    if ubah:
        b.set_tweaks(ubah)
        kini = b.tweaks()
    print("Teleprompter", "nyala" if kini["Notch/Prompter"] else "mati")
    for nama, k in KUNCI.items():
        print(f"{nama:10} {kini[k] or '-'}")
    return 0
