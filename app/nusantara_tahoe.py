#!/usr/bin/python3
"""Nusantara Tweaks: tampilan macOS Tahoe atau lebih baru dan fitur ala MacBook untuk IGOS Nusantara 26, dalam satu aplikasi.

APP_ID, folder, dan nama sesinya tetap memakai nama lama, Nusantara Tahoe, supaya setelan dan cadangan
dari versi 1 tetap terbaca.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

APP_ID = "id.igos.NusantaraTahoe"


def buka():
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    app = Adw.Application(application_id=APP_ID)

    def aktif(a):
        from jendela import Jendela, tanpa_bayu
        import inti
        w = a.get_active_window()
        if not w:
            i = inti.Inti()
            w = Jendela(a, i) if i.tersedia() else tanpa_bayu(a)
        w.present()
    app.connect("activate", aktif)
    return app.run([])


def main():
    # Bagian yang punya argumennya sendiri.
    if sys.argv[1:2] == ["--suara"]:
        import suara
        return suara.main(sys.argv[2:])
    if sys.argv[1:2] == ["--lirik"]:
        import lirik
        return lirik.main(sys.argv[2:])
    if sys.argv[1:2] == ["--teleprompter"]:
        import teleprompter
        return teleprompter.main(sys.argv[2:])
    if sys.argv[1:2] == ["--cermin"]:
        import cermin
        return cermin.main(sys.argv[2:])
    if sys.argv[1:2] == ["--penata"]:
        import penata
        sys.argv = ["nusantara-tweaks --penata", *sys.argv[2:]]
        return penata.main()
    if sys.argv[1:2] == ["--jadwal"]:
        import jadwal
        return jadwal.main(sys.argv[2:])
    if sys.argv[1:2] == ["--terbaru"]:
        import terbaru
        return terbaru.main(sys.argv[2:])
    if sys.argv[1:] == ["--paksa-keluar"]:
        import paksa_keluar
        return paksa_keluar.main()
    if sys.argv[1:2] == ["--tidur"]:
        import daya
        return daya.main(sys.argv[2:])
    if sys.argv[1:2] == ["--layanan"]:
        import layanan
        return layanan.jalan("--tanpa-sapa" not in sys.argv)

    import versi
    p = argparse.ArgumentParser(prog="nusantara-tweaks", description=__doc__.splitlines()[0],
                                epilog="Bagian lain: --suara … (bunyi sistem), --penata … (tata letak launcher), "
                                       "--lirik nyala|mati|tukar, --teleprompter nyala|mati|pilih …, --cermin menempel|melayang …, "
                                       "--tidur status|atur …|kembalikan, --jadwal [tambah|hapus …], --terbaru [hapus], --paksa-keluar")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--terapkan", action="store_true", help="terapkan semuanya memakai pilihan tersimpan atau bawaan")
    g.add_argument("--kembalikan", action="store_true", help="kembali ke tampilan sebelum aplikasi ini dipakai")
    g.add_argument("--status", action="store_true")
    g.add_argument("--versi", action="version", version=f"Nusantara Tweaks {versi.VERSI}, oleh {versi.PEMBUAT}")
    p.add_argument("--gaya", choices=["tahoe", "golden-gate"])
    p.add_argument("--ikon", choices=["tahoe", "nusantara"])
    p.add_argument("--mode", choices=["ikut", "terang", "gelap"])
    p.add_argument("--notch", choices=["none", "notch", "island"])
    for nama in ("wallpaper", "kaca", "tombol", "logo", "efek", "dock", "masukan", "suara"):
        p.add_argument("--" + nama if nama != "suara" else "--bunyi", dest=nama,
                       action=argparse.BooleanOptionalAction, default=None)
    a = p.parse_args()
    if not (a.terapkan or a.kembalikan or a.status):
        return buka()
    import inti
    i = inti.Inti()
    if not i.tersedia():
        sys.exit("Desktop Bayu tidak ditemukan. Jalankan dari dalam sesi Bayu.")
    if a.status:
        for k, v in i.status().items():
            print(f"{k:15} {'ya' if v is True else 'tidak' if v is False else v}")
        return 0
    if a.kembalikan:
        langkah = i.langkah_kembali()
    else:
        langkah = i.langkah(inti.pilihan() | {k: v for k, v in vars(a).items()
                                              if v is not None and k in inti.bawaan()})
    masalah = i.jalankan(langkah, lambda nama: print("-", nama, flush=True))
    print("\n".join(["Sebagian tidak berhasil:", *masalah]) if masalah else
          "Selesai. Keluar lalu masuk lagi agar Dock dan bilah atas ikut berubah.")
    return bool(masalah)


if __name__ == "__main__":
    sys.exit(main())
