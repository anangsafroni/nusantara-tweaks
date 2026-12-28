"""nusantara-tweaks --cermin: ukuran dan posisi cermin di notch, dan folder rekaman videonya."""
import os
import sys
from pathlib import Path

PAKAI = ("Pakai: nusantara-tweaks --cermin [menempel|melayang] [ukuran=80-300] [x=0-100] [y=0-100] [folder=…]\n"
         "       folder= (kosong) mengembalikan rekaman ke Video/Kamera")
KUNCI = {"ukuran": "Notch/MirrorSize", "x": "Notch/MirrorX", "y": "Notch/MirrorY", "folder": "Notch/VideoFolder"}


def bisa_ditulisi(folder):
    return Path(folder).is_dir() and os.access(folder, os.W_OK | os.X_OK)


def pilihan_folder():
    """Folder rekaman dari setelan; kosong bila memakai bawaan. Tanpa D-Bus, karena dipanggil kamera.py."""
    import efek
    kata = efek.ini_list(efek._ini(efek.config_dir() / "tweak.conf").get("Notch", "VideoFolder", fallback=""))
    return ",".join(kata)


def folder_bawaan():
    from gi.repository import GLib
    return Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS) or Path.home() / "Videos") / "Kamera"


def folder_video():
    """Folder pilihan, atau Video/Kamera bila tidak ada atau tidak bisa ditulisi (misalnya flashdisk dicabut)."""
    pilihan = pilihan_folder()
    if pilihan and bisa_ditulisi(pilihan):
        return Path(pilihan)
    folder = folder_bawaan()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def main(argv):
    import efek
    # Notch menyimpan setelan teleprompter sekaligus, supaya dua proses tidak saling menimpa.
    if "--teleprompter" in argv:
        i = argv.index("--teleprompter")
        argv, sisa = argv[:i], argv[i + 1:]
    else:
        sisa = None
    ubah = {}
    for a in argv:
        nama, ada, nilai = a.partition("=")
        if a in ("menempel", "melayang"):
            ubah["Notch/MirrorFloat"] = a == "melayang"
        elif ada and nama in KUNCI:
            bawaan, batas = efek.TWEAKS[KUNCI[nama]]
            try:
                if nama == "folder":
                    nilai = str(Path(nilai).expanduser().resolve(strict=True)) if nilai else ""
                    if nilai and not bisa_ditulisi(nilai):
                        raise ValueError
                else:
                    angka = float(nilai)
                    if angka != angka:
                        raise ValueError
                    nilai = type(bawaan)(min(max(angka, batas[0]), batas[1]))
            except (OSError, ValueError):
                sys.exit(f"Tidak bisa dipakai: {a}\n{PAKAI}")
            ubah[KUNCI[nama]] = nilai
        else:
            sys.exit(PAKAI)
    b = efek.Backend()
    if ubah:
        b.set_tweaks(ubah)
    if sisa is not None:
        import teleprompter
        return teleprompter.main(sisa)
    kini = b.tweaks()
    print("Cermin", "melayang" if kini["Notch/MirrorFloat"] else "menempel di notch")
    for nama, k in KUNCI.items():
        nilai = kini[k]
        print(f"{nama:10} {f'{nilai:g}' if isinstance(nilai, float) else nilai or folder_bawaan()}")
    return 0
