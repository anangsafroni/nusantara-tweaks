#!/usr/bin/python3
"""Kamera untuk tab Cermin di notch: proses sendiri yang dijalankan compositor selama tab itu dibuka.

    kamera.py [--besar] [sumber GStreamer...]     (bawaan: v4l2src)

Gambar cermin 640x360 BGRA (1280x720 dengan --besar) ditulis ke deskriptor 3. Perintah dibaca per baris dari masukan standar: foto, rekam,
berhenti. Jawabannya per baris di keluaran standar: "foto JALUR", "mulai", "video JALUR", "gagal PESAN".
Yang disimpan tidak dicerminkan, supaya tulisan di dalamnya terbaca. Rekaman ditutup dengan benar juga bila proses
ini disuruh berhenti atau compositor-nya hilang.
"""
import os
import signal
import sys
import time
from pathlib import Path

import cermin
import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import GLib, Gst, GstApp, GstVideo  # noqa: E402,F401

KECIL, BESAR = (640, 360), (1280, 720)  # sama dengan CameraFeed
FD = 3
TUTUP = 5000  # ms, paling lama menunggu rekaman ditutup; sedikit di bawah batas compositor


def lapor(*kata):
    try:
        print(*kata, flush=True)
    except OSError:  # compositor sudah pergi
        pass


def tujuan(jenis, akhiran):
    """Berkas baru di Gambar/Kamera, atau di folder video pilihan pengguna; tidak pernah menimpa."""
    if jenis == "Foto":
        folder = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or Path.home() / "Pictures") / "Kamera"
        folder.mkdir(parents=True, exist_ok=True)
    else:
        folder = cermin.folder_video()
    nama = f"{jenis} {time.strftime('%Y-%m-%d %H.%M.%S')}"
    for n in range(1, 1000):
        jalur = folder / f"{nama}{f' ({n})' if n > 1 else ''}{akhiran}"
        if not jalur.exists():
            return jalur
    raise OSError("nama berkas habis")


def pilih_format(sumber):
    """Format kamera terbaik sampai 1080p: paling sedikit 24 gambar per detik, lalu yang mendekati 720p."""
    uji = Gst.ElementFactory.make(sumber)
    if not uji or uji.set_state(Gst.State.READY) == Gst.StateChangeReturn.FAILURE:
        return ""
    caps, calon = uji.get_static_pad("src").query_caps(None), []
    for i in range(caps.get_size()):
        s = caps.get_structure(i)
        lebar, tinggi, laju = s.get_int("width"), s.get_int("height"), s.get_fraction("framerate")
        if s.get_name() not in ("video/x-raw", "image/jpeg") or s.get_string("format") == "DMA_DRM":
            continue
        # Hanya ukuran dan laju yang pasti, dan yang mendatar.
        if not (lebar[0] and tinggi[0] and laju[0] and laju[2]) or lebar[1] < tinggi[1] or tinggi[1] > 1088:
            continue
        fps = laju[1] / laju[2]
        calon.append((fps >= 24, -abs(tinggi[1] - 720), s.get_name() == "video/x-raw",
                      f"{s.get_name()},width={lebar[1]},height={tinggi[1]},framerate={laju[1]}/{laju[2]}"))
    uji.set_state(Gst.State.NULL)
    return max(calon)[3] if calon else ""


class Kamera:
    def __init__(self, sumber, ukuran=KECIL):
        self.putaran, self.kode = GLib.MainLoop(), 0
        self.rekaman = self.masuk = self.berkas = None
        self.menutup = self.usai = False
        self.batas = 0
        if not sumber:
            fmt = pilih_format("v4l2src")
            sumber = ["v4l2src"] + (["!", fmt] if fmt else []) + (["!", "jpegdec"] if fmt.startswith("image/jpeg") else [])
        self.pipa = Gst.parse_launch(
            " ".join(sumber) + " ! tee name=t"
            " t. ! queue leaky=downstream max-size-buffers=2 ! videorate drop-only=true max-rate=30 ! videoconvertscale"
            f" ! video/x-raw,format=BGRA,width={ukuran[0]},height={ukuran[1]},pixel-aspect-ratio=1/1"
            f" ! videoflip method=horizontal-flip ! fdsink fd={FD} sync=false"
            " t. ! queue leaky=downstream max-size-buffers=4 ! appsink name=asli emit-signals=true sync=false"
            " max-buffers=2 drop=true enable-last-sample=true")
        self.asli = self.pipa.get_by_name("asli")
        self.asli.connect("new-sample", self.gambar)
        self.pantau(self.pipa, self.galat_kamera)

    def pantau(self, pipa, galat):
        bus = pipa.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", lambda _, m: galat(m))
        bus.connect("message::eos", lambda _, m: self.ditutup() if pipa is self.rekaman else galat(m))

    def jalan(self):
        for s in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, lambda: self.akhiri(0) or True)
        self.sisa = b""
        os.set_blocking(0, False)
        GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR, self.baca)
        if self.pipa.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self.kode = 1
        else:
            self.putaran.run()
        self.pipa.set_state(Gst.State.NULL)
        return self.kode

    def baca(self, fd, _):
        try:
            data = os.read(fd, 4096)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self.akhiri(0)
            return False
        *baris, self.sisa = (self.sisa + data).split(b"\n")
        for b in baris:
            aksi = {b"foto": self.foto, b"rekam": self.rekam, b"berhenti": self.berhenti}.get(b.strip())
            if aksi:
                try:
                    aksi()
                except (OSError, GLib.Error) as e:
                    lapor("gagal", str(e).replace("\n", " "))
        return True

    def foto(self):
        contoh = self.asli.get_property("last-sample")
        if not contoh:
            return lapor("gagal", "Kamera belum siap")
        hasil = GstVideo.video_convert_sample(contoh, Gst.Caps.from_string("image/jpeg"), 5 * Gst.SECOND)
        isi = hasil.get_buffer()
        jalur = tujuan("Foto", ".jpg")
        with open(jalur, "xb") as f:
            f.write(isi.extract_dup(0, isi.get_size()))
        lapor("foto", jalur)

    # --- Rekaman: pipa sendiri, supaya kamera tetap jalan apa pun yang terjadi padanya ---
    def rekam(self, bersuara=True):
        if self.rekaman or self.usai:
            return
        contoh = self.asli.get_property("last-sample")
        if not contoh:
            return lapor("gagal", "Kamera belum siap")
        self.berkas = self.berkas or tujuan("Video", ".webm")
        self.bersuara, self.menutup = bersuara, False
        # VP8 dan Opus: satu-satunya pasangan yang selalu ada di IGOS Nusantara tanpa paket tambahan.
        pipa = Gst.parse_launch(
            "appsrc name=masuk is-live=true format=time max-buffers=60 leaky-type=downstream"
            " ! queue ! videoconvert ! vp8enc deadline=1 cpu-used=8 threads=2 target-bitrate=5000000 end-usage=vbr"
            " keyframe-max-dist=60 ! queue ! webmmux name=m offset-to-zero=true ! filesink name=f"
            + (" pulsesrc client-name=Cermin ! queue ! audioconvert ! audioresample ! opusenc bitrate=128000 ! queue ! m."
               if bersuara else ""))
        pipa.get_by_name("f").set_property("location", str(self.berkas))
        self.masuk = pipa.get_by_name("masuk")
        self.masuk.set_property("caps", contoh.get_caps())
        # Jam yang sama dengan kamera, jadi gambar dan suara seiring.
        pipa.use_clock(self.pipa.get_clock())
        pipa.set_start_time(Gst.CLOCK_TIME_NONE)
        pipa.set_base_time(self.pipa.get_base_time())
        self.rekaman = pipa
        self.pantau(pipa, self.galat_rekaman)
        if pipa.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            return  # pesan galatnya menyusul di bus
        lapor("mulai")
        pilihan = cermin.pilihan_folder()
        if pilihan and self.berkas.parent != Path(pilihan):
            lapor("gagal", "Folder pilihan tidak bisa dipakai; ke Video/Kamera")

    def gambar(self, sink):
        """Di utas GStreamer: tiap gambar kamera diteruskan ke rekaman."""
        contoh, masuk = sink.emit("pull-sample"), self.masuk
        if contoh and masuk and not self.menutup:
            masuk.emit("push-buffer", contoh.get_buffer())
        return Gst.FlowReturn.OK

    def berhenti(self):
        if not self.rekaman or self.menutup:
            return
        self.menutup = True
        self.rekaman.send_event(Gst.Event.new_eos())
        self.masuk.emit("end-of-stream")
        self.batas = GLib.timeout_add(TUTUP, self.ditutup)

    def buang_rekaman(self):
        if self.batas:
            GLib.source_remove(self.batas)
            self.batas = 0
        pipa, self.rekaman, self.masuk = self.rekaman, None, None
        pipa.get_bus().remove_signal_watch()
        pipa.set_state(Gst.State.NULL)

    def ditutup(self):
        if self.rekaman:
            self.buang_rekaman()
            jalur, self.berkas = self.berkas, None
            lapor("video", jalur)
        if self.usai:
            self.putaran.quit()
        return False

    def galat_rekaman(self, pesan):
        if not self.rekaman:
            return
        galat = pesan.parse_error()[0].message
        bekas = self.berkas
        suara = pesan.src.get_factory() and pesan.src.get_factory().get_name() == "pulsesrc"
        self.buang_rekaman()
        if suara and self.bersuara and not self.menutup and (not bekas.exists() or bekas.stat().st_size < 4096):
            return self.rekam(False)  # tanpa mikrofon: gambarnya saja
        self.berkas = None
        if bekas.exists() and not bekas.stat().st_size:
            bekas.unlink()
        lapor("gagal", "Rekaman terhenti: " + galat.replace("\n", " "))
        if self.usai:
            self.putaran.quit()

    def galat_kamera(self, _):
        self.akhiri(1)

    def akhiri(self, kode):
        if self.usai:
            return
        self.usai, self.kode = True, kode
        if self.rekaman:
            self.berhenti()
        else:
            self.putaran.quit()


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    Gst.init(None)
    try:
        besar = sys.argv[1:2] == ["--besar"]
        return Kamera(sys.argv[2:] if besar else sys.argv[1:], BESAR if besar else KECIL).jalan()
    except GLib.Error as e:
        print("kamera:", e.message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
