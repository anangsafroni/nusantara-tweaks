#!/usr/bin/python3
"""Perekam suara untuk tab Rekam di notch: proses sendiri yang dijalankan compositor.

    perekam.py [sumber GStreamer...]     merekam sampai disuruh berhenti (bawaan: mikrofon)
    perekam.py --putar BERKAS            memutar satu rekaman sampai selesai
    perekam.py --daftar                  menulis daftar rekaman terbaru untuk notch

Rekamannya Ogg Opus di Musik/Rekaman Suara. Perintah "berhenti" dibaca dari masukan standar. Jawabannya per baris:
"mulai", "kuat 0.42", "berkas JALUR", "gagal PESAN". Rekaman ditutup dengan benar juga bila proses ini disuruh berhenti
atau compositor-nya hilang.
"""
import os
import signal
import struct
import sys
import time
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

TUTUP = 4000   # ms, paling lama menunggu rekaman ditutup
SENYAP = 4     # detik tanpa satu pun data dari mikrofon sebelum dianggap macet
MAKS = 3       # sama dengan kMaxVoices di notch_window.cpp
DAFTAR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nusantara-tahoe/rekaman.conf"


def lapor(*kata):
    try:
        print(*kata, flush=True)
    except OSError:  # compositor sudah pergi
        pass


def folder():
    return Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or Path.home() / "Music") / "Rekaman Suara"


def tujuan():
    """Berkas baru; tidak pernah menimpa."""
    f = folder()
    f.mkdir(parents=True, exist_ok=True)
    nama = f"Rekaman {time.strftime('%Y-%m-%d %H.%M.%S')}"
    for n in range(1, 1000):
        jalur = f / f"{nama}{f' ({n})' if n > 1 else ''}.ogg"
        if not jalur.exists():
            return jalur
    raise OSError("nama berkas habis")


def lama(jalur):
    """Detik rekaman Opus, dari penanda di halaman Ogg terakhirnya."""
    with open(jalur, "rb") as f:
        f.seek(max(0, os.path.getsize(jalur) - 65536))
        isi = f.read()
    i = isi.rfind(b"OggS")
    if i < 0 or len(isi) < i + 14:
        return 0
    return max(0, struct.unpack_from("<q", isi, i + 6)[0] // 48000)


def tulis_daftar():
    import efek
    ada = []
    for j in folder().glob("*.ogg") if folder().is_dir() else ():
        try:
            if j.name.isprintable() and j.stat().st_size:
                ada.append((j.stat().st_mtime, j))
        except OSError:
            pass
    isi = ["[Umum]\nJumlah=%d\n" % len(ada)]
    for n, (kapan, j) in enumerate(sorted(ada, reverse=True)[:MAKS], 1):
        isi.append(f"[Rekaman{n}]\nNama={efek.ini_text([j.stem])}\nLama={lama(j)}\nWaktu={kapan:.0f}\n"
                   f"Jalur={efek.ini_text([str(j)])}\n")
    efek._write(DAFTAR, "".join(isi))


class Proses:
    """Satu pipa, dijalankan sampai selesai."""

    def __init__(self, pipa):
        self.putaran, self.pipa, self.kode = GLib.MainLoop(), pipa, 0
        bus = pipa.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", lambda _, m: self.galat(m.parse_error()[0].message))
        bus.connect("message::eos", lambda *_: self.selesai())
        for s in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, lambda: self.berhenti() or True)

    def galat(self, pesan):
        lapor("gagal", pesan.replace("\n", " "))
        self.kode = 1
        self.putaran.quit()

    def selesai(self):
        self.putaran.quit()

    berhenti = selesai

    def jalan(self):
        # Kegagalan memulai juga datang sebagai pesan di bus.
        self.pipa.set_state(Gst.State.PLAYING)
        self.putaran.run()
        self.pipa.set_state(Gst.State.NULL)
        return self.kode


class Perekam(Proses):
    def __init__(self, sumber):
        self.berkas, self.terdengar, self.menutup, self.sisa = tujuan(), False, False, b""
        super().__init__(Gst.parse_launch(
            " ".join(sumber or ["pulsesrc", 'client-name="Perekam Suara"']) +
            " ! queue ! audioconvert ! audioresample ! level interval=100000000 ! audioconvert"
            " ! opusenc bitrate=64000 ! oggmux ! filesink name=f"))
        self.pipa.get_by_name("f").set_property("location", str(self.berkas))
        self.pipa.get_bus().connect("message::element", self.ukur)
        os.set_blocking(0, False)
        GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR, self.baca)
        GLib.timeout_add_seconds(SENYAP, self.periksa)

    def ukur(self, _, pesan):
        s = pesan.get_structure()
        if not s or s.get_name() != "level":
            return
        if not self.terdengar:
            self.terdengar = True
            lapor("mulai")
        nilai = max(s.get_value("rms") or [-100])
        lapor("kuat", f"{min(1, max(0, 1 + nilai / 50)):.2f}")

    def periksa(self):
        if not self.terdengar and not self.menutup:
            self.galat("Mikrofon tidak mengirim suara")
        return False

    def baca(self, fd, _):
        try:
            data = os.read(fd, 4096)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        self.sisa = (self.sisa + data)[-64:]
        if not data or b"berhenti\n" in self.sisa:
            self.berhenti()
            return False
        return True

    def berhenti(self):
        if self.menutup:
            return
        self.menutup = True
        self.pipa.send_event(Gst.Event.new_eos())
        GLib.timeout_add(TUTUP, self.putaran.quit)

    def jalan(self):
        kode = super().jalan()
        if not self.terdengar or not self.berkas.stat().st_size:  # tidak ada isinya
            self.berkas.unlink(missing_ok=True)
            return kode
        lapor("berkas", self.berkas)
        return kode


def main(argv):
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    if argv == ["--daftar"]:
        tulis_daftar()
        return 0
    Gst.init(None)
    try:
        if len(argv) == 2 and argv[0] == "--putar":
            pipa = Gst.ElementFactory.make("playbin")
            pipa.set_property("uri", Gst.filename_to_uri(argv[1]))
            if os.environ.get("SUARA_SINK"):  # uji
                pipa.set_property("audio-sink", Gst.ElementFactory.make(os.environ["SUARA_SINK"]))
            return Proses(pipa).jalan()
        kode = Perekam(argv).jalan()
        tulis_daftar()
        return kode
    except (GLib.Error, OSError) as e:
        lapor("gagal", str(getattr(e, "message", None) or e).replace("\n", " "))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
