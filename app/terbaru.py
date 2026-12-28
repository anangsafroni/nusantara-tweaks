"""Item Terbaru di menu logo: aplikasi dan dokumen yang terakhir dibuka.

Dicatat layanan latar dari pengumuman AppRuntime Bayu tiap kali aplikasi dijalankan (berkasnya terbaca dari perintahnya)
dan dari daftar GTK, recently-used.xbel. Hanya nama dan jalurnya, di ~/.local/state/nusantara-tahoe/terbaru.conf, yang
dibaca compositor saat menunya dibuka. Tidak ada yang dikirim ke mana pun.

    nusantara-tweaks --terbaru [hapus]
"""
import os
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

from gi.repository import Gio, GLib

import efek
import tema

BERKAS = tema.STATE / "terbaru.conf"
MAKS = 10
RUNTIME = ("org.bayu.AppRuntime", "/AppRuntime")
XBEL = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "recently-used.xbel"
LUAR = ("/run/media/", "/media/", "/mnt/")


def baca():
    ini = efek._ini(BERKAS)
    try:
        dihapus = float(ini.get("Umum", "Dihapus", fallback="0"))
    except ValueError:
        dihapus = 0
    return (efek.ini_list(ini.get("Terbaru", "Aplikasi", fallback="")),
            efek.ini_list(ini.get("Terbaru", "Dokumen", fallback="")), dihapus)


def tulis(aplikasi, dokumen, dihapus):
    tema.STATE.mkdir(parents=True, exist_ok=True)
    tmp = BERKAS.with_name(BERKAS.name + ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:  # hanya untuk pengguna ini
        f.write(f"[Umum]\nDihapus={dihapus:.0f}\n[Terbaru]\nAplikasi={efek.ini_text(aplikasi)}\nDokumen={efek.ini_text(dokumen)}\n")
    tmp.replace(BERKAS)


def catat(aplikasi=(), dokumen=()):
    """Yang baru di depan; aplikasi yang sudah dicopot dan berkas yang sudah tidak ada ikut keluar."""
    lama_a, lama_d, dihapus = baca()
    a = list(dict.fromkeys([*aplikasi, *lama_a]))[:MAKS]
    d = [x for x in dict.fromkeys([*dokumen, *lama_d]) if os.path.isfile(x)][:MAKS]
    if (a, d) != (lama_a, lama_d):
        tulis(a, d, dihapus)


def layak(jalur):
    """Dokumen milik pengguna: di rumahnya atau di media lepas, dan bukan berkas tersembunyi."""
    rumah = str(Path.home()) + "/"
    if not jalur.isprintable() or not jalur.startswith((rumah, *LUAR)):
        return False
    return "/." not in jalur and os.path.isfile(jalur)


def dari_perintah(kata, exec_entri=""):
    """Berkas pengguna di antara kata-kata sebuah perintah; yang memang tertulis di .desktop-nya bukan dokumen."""
    hasil = []
    for k in kata[1:]:
        if k.startswith("file://"):
            k = unquote(urlparse(k).path)
        if k.startswith("/") and k not in exec_entri and layak(k):
            hasil.append(os.path.normpath(k))
    return hasil


def dari_gtk(sejak):
    """[jalur] dari daftar GTK, terbaru dulu."""
    daftar = GLib.BookmarkFile.new()
    try:
        daftar.load_from_file(str(XBEL))
    except GLib.Error:
        return []
    isi = []
    for uri in daftar.get_uris() or []:
        try:
            kapan = daftar.get_modified_date_time(uri).to_unix()
        except (GLib.Error, AttributeError):
            continue
        jalur = unquote(urlparse(uri).path) if uri.startswith("file://") else ""
        if kapan > sejak and jalur and layak(jalur):
            isi.append((kapan, jalur))
    return [j for _, j in sorted(isi, reverse=True)[:MAKS]]


class Layanan:
    def __init__(self, bus):
        self.xbel_terakhir = max(time.time(), baca()[2])
        if not BERKAS.exists():
            catat(dokumen=dari_gtk(0))
        bus.signal_subscribe(RUNTIME[0], RUNTIME[0], "applicationLaunched", RUNTIME[1], None, Gio.DBusSignalFlags.NONE, self.dibuka)
        self.pantau = Gio.File.new_for_path(str(XBEL)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.pantau.connect("changed", self.gtk_berubah)

    def dibuka(self, _b, _s, _j, _a, _n, isi):
        nama, pid = isi.unpack()
        app = None
        try:
            app = Gio.DesktopAppInfo.new(nama + ".desktop")
        except TypeError:  # tidak ada
            pass
        tampil = bool(app) and app.should_show()
        perintah = (app.get_commandline() or "") if app else ""
        temuan = []

        def lihat(terakhir):
            # Dua kali: sekali segera karena sebagian program cepat selesai, sekali setelah perintahnya pasti sudah terpasang.
            try:
                kata = Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0")
                temuan.extend(dari_perintah(kata, perintah))
            except OSError:
                pass
            if terakhir and (tampil or temuan):
                try:
                    catat([nama] if tampil else [], temuan)
                except OSError as e:
                    print("terbaru:", e, file=sys.stderr, flush=True)
            return False
        lihat(False)
        GLib.timeout_add(150, lihat, True)

    def gtk_berubah(self, *_):
        baru = dari_gtk(max(self.xbel_terakhir, baca()[2]))
        self.xbel_terakhir = time.time() - 1
        if baru:
            try:
                catat(dokumen=baru)
            except OSError as e:
                print("terbaru:", e, file=sys.stderr, flush=True)


def main(argv):
    if argv == ["hapus"]:
        tulis([], [], time.time())
    elif argv:
        sys.exit("Pakai: nusantara-tweaks --terbaru [hapus]")
    aplikasi, dokumen, _ = baca()
    print("Aplikasi:", ", ".join(aplikasi) or "-")
    print("Dokumen:", *(dokumen or ["-"]), sep="\n  ")
    return 0
