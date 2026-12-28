"""Suara Nusantara: bunyi sistem untuk desktop Bayu (IGOS Nusantara).

    nusantara-tweaks --suara --status              setelan sekarang
    nusantara-tweaks --suara --coba [NAMA]         dengarkan satu suara, atau semuanya bergiliran
    nusantara-tweaks --suara --matikan NAMA        NAMA: semua, masuk, notifikasi, daya, perangkat, sampah, layar
    nusantara-tweaks --suara --nyalakan NAMA
    nusantara-tweaks --suara --ganti BUNYI BERKAS  suara sendiri; BUNYI seperti yang dicetak --coba
    nusantara-tweaks --suara --bawaan BUNYI        kembali ke suara bawaan
    nusantara-tweaks --suara --volume 0-100        keras suara sistem, terpisah dari volume utama
"""
import configparser
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
KONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                    "suara-nusantara.conf")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
TEMA = os.path.join(os.environ.get("NUSANTARA_TAHOE_SUARA") or "/usr/share/sounds", "igos-nusantara", "stereo")
KELOMPOK = {
    "masuk": ["service-login"],
    "notifikasi": ["message-new-instant", "bell"],
    "daya": ["power-plug", "power-unplug"],
    "perangkat": ["device-added", "device-removed"],
    "sampah": ["file-trash", "trash-empty"],
    "layar": ["screen-capture"],
}


BUNYI = [n for isi in KELOMPOK.values() for n in isi]
SENDIRI = os.path.join(DATA, "nusantara-tahoe", "suara")  # salinan suara pilihan pengguna
TERPANJANG = 30  # detik
KUNCI = os.path.join(RUNTIME, "suara-nusantara.lock")
AUTO_LAMA = os.path.join(os.path.dirname(KONF), "autostart", "id.igos.SuaraNusantara.desktop")


class SuaraError(Exception):
    pass


# "ya"/"tidak" di berkas setelan.
configparser.ConfigParser.BOOLEAN_STATES = {**configparser.ConfigParser.BOOLEAN_STATES, "ya": True, "tidak": False}


class Setelan:
    def __init__(self):
        self.isi = configparser.ConfigParser(interpolation=None)  # nama berkas boleh berisi %
        try:
            self.isi.read(KONF)
        except configparser.Error:
            pass
        for bagian in ("suara", "berkas"):
            if not self.isi.has_section(bagian):
                self.isi[bagian] = {}

    def nyala(self, nama):
        try:
            return self.isi.getboolean("suara", nama, fallback=True)
        except ValueError:
            return True

    @property
    def volume(self):
        try:
            return max(0, min(100, self.isi.getint("suara", "volume", fallback=80)))
        except ValueError:
            return 80

    def sendiri(self, bunyi):
        """Jalur suara pilihan pengguna, atau None bila memakai bawaan."""
        nama = os.path.basename(self.isi.get("berkas", bunyi, fallback=""))
        jalur = os.path.join(SENDIRI, nama)
        return jalur if nama and os.path.isfile(jalur) else None

    def berkas(self, bunyi):
        return self.sendiri(bunyi) or os.path.join(TEMA, bunyi + ".oga")

    def judul(self, bunyi):
        """Nama berkas asalnya, untuk ditampilkan."""
        return self.isi.get("berkas", bunyi + ".judul", fallback="Suara sendiri")

    def ganti(self, bunyi, sumber):
        """Salin suara pengguna untuk satu bunyi; aslinya jadi boleh dipindah."""
        periksa_suara(sumber)
        nama = bunyi + os.path.splitext(sumber)[1].lower()
        lama = self.sendiri(bunyi)
        os.makedirs(SENDIRI, exist_ok=True)
        shutil.copyfile(sumber, os.path.join(SENDIRI, nama + ".baru"))
        os.replace(os.path.join(SENDIRI, nama + ".baru"), os.path.join(SENDIRI, nama))
        if lama and os.path.basename(lama) != nama:
            os.unlink(lama)
        self.isi["berkas"][bunyi] = nama
        self.isi["berkas"][bunyi + ".judul"] = " ".join(os.path.basename(sumber).split())
        self.tulis()

    def bawaan(self, bunyi):
        lama = self.sendiri(bunyi)
        for kunci in (bunyi, bunyi + ".judul"):
            self.isi.remove_option("berkas", kunci)
        self.tulis()
        if lama:
            os.unlink(lama)

    def simpan(self, nama, nilai):
        self.isi["suara"][nama] = str(nilai)
        self.tulis()

    def tulis(self):
        os.makedirs(os.path.dirname(KONF), exist_ok=True)
        with open(KONF + ".baru", "w") as f:
            self.isi.write(f)
        os.replace(KONF + ".baru", KONF)


def periksa_suara(berkas):
    """SuaraError bila berkasnya tidak bisa diputar sebagai bunyi sistem."""
    gi.require_version("GstPbutils", "1.0")
    from gi.repository import GstPbutils
    Gst.init(None)
    try:
        info = GstPbutils.Discoverer.new(5 * Gst.SECOND).discover_uri(Gio.File.new_for_path(berkas).get_uri())
    except GLib.Error as e:
        raise SuaraError(f"{os.path.basename(berkas)} tidak bisa diputar: {e.message}") from e
    if not info.get_audio_streams():
        raise SuaraError(f"{os.path.basename(berkas)} tidak berisi suara")
    if info.get_duration() > TERPANJANG * Gst.SECOND:
        raise SuaraError(f"Suaranya terlalu panjang; paling lama {TERPANJANG} detik")


def _pid_alat_lama():
    """Nomor proses Suara Nusantara versi terpisah yang sedang melayani bunyi, atau 0."""
    try:
        with open(KUNCI) as f:
            pid = int(f.read())
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            perintah = f.read().split(b"\0")
    except (OSError, ValueError):
        return 0
    milik = any(os.path.basename(p) in (b"suara-nusantara", b"suara_nusantara.py") for p in perintah)
    return pid if milik and b"--layanan" in perintah else 0


def alat_lama():
    return bool(_pid_alat_lama()) or os.path.exists(AUTO_LAMA)


def ambil_alih():
    """Hentikan layanan alat lama dan jangan mulai lagi saat masuk; berkasnya disisakan."""
    if os.path.exists(AUTO_LAMA):
        os.replace(AUTO_LAMA, AUTO_LAMA + ".nonaktif")
    pid = _pid_alat_lama()
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not os.path.exists(f"/proc/{pid}"):
                break
            time.sleep(.1)


class Pemutar:
    def __init__(self):
        Gst.init(None)
        self.aktif = set()

    def putar(self, berkas, selesai=None):
        if not os.path.isfile(berkas):
            print("Tidak ada:", berkas, file=sys.stderr)
            if selesai:
                selesai()
            return
        main = Gst.ElementFactory.make("playbin")
        main.set_property("uri", Gio.File.new_for_path(berkas).get_uri())
        # Kurva kubik seperti penggeser volume pada umumnya.
        main.set_property("volume", (Setelan().volume / 100) ** 3)
        keluar = os.environ.get("SUARA_SINK")  # untuk uji
        if keluar:
            main.set_property("audio-sink", Gst.ElementFactory.make(keluar))
        bus = main.get_bus()
        bus.add_signal_watch()

        def pesan(_bus, m):
            if m.type not in (Gst.MessageType.EOS, Gst.MessageType.ERROR) or main not in self.aktif:
                return
            if m.type == Gst.MessageType.ERROR:
                print("Gagal memutar:", m.parse_error()[0].message, file=sys.stderr)
            self.aktif.discard(main)
            bus.remove_signal_watch()
            main.set_state(Gst.State.NULL)
            if selesai:
                selesai()
        bus.connect("message", pesan)
        self.aktif.add(main)
        main.set_state(Gst.State.PLAYING)


class Layanan:
    def __init__(self):
        self.pemutar = Pemutar()
        self.sesi = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.sistem = None
        self.terakhir = {}
        self.jaga = []
        self.pantau = None
        self.berhenti = False

    def bunyi(self, kelompok, nama):
        # Beberapa kejadian beruntun cukup satu bunyi.
        kini = GLib.get_monotonic_time()
        if kini - self.terakhir.get(kelompok, -10**9) < 400000 or not Setelan().nyala(kelompok):
            return
        self.terakhir[kelompok] = kini
        print("bunyi", kelompok, nama, flush=True)
        self.pemutar.putar(Setelan().berkas(nama))

    def panggil(self, tujuan, jalur, antarmuka, metode, isi=None):
        try:
            return self.sesi.call_sync(tujuan, jalur, antarmuka, metode, isi, None,
                                       Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()
        except GLib.Error:
            return None

    # --- Notifikasi: hanya kepala pesan yang dilihat, isinya tidak disimpan ---
    def mulai_notifikasi(self):
        try:
            self.pantau = Gio.Subprocess.new(
                ["busctl", "--user", "--json=short", "monitor",
                 "--match=type='method_call',interface='org.freedesktop.Notifications',member='Notify'"],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            print("Notifikasi tidak terpantau:", e.message, file=sys.stderr)
            return False
        self.alir = Gio.DataInputStream.new(self.pantau.get_stdout_pipe())
        self.alir.read_line_async(0, None, self.baris)
        return False

    def baris(self, alir, hasil):
        try:
            teks, _ = alir.read_line_finish(hasil)
        except GLib.Error:
            teks = None
        if teks is None:
            if not self.berhenti:
                GLib.timeout_add_seconds(5, self.mulai_notifikasi)
            return
        try:
            self.notifikasi(json.loads(teks)["payload"]["data"])
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            pass
        alir.read_line_async(0, None, self.baris)

    def notifikasi(self, data):
        aplikasi, ganti, petunjuk = data[0], data[1], data[6]

        def ambil(nama, bawaan=None):
            return petunjuk.get(nama, {}).get("data", bawaan)
        # Pembaruan (kemajuan unduhan), bunyi milik aplikasi, dan tangkapan layar (sudah ada rananya).
        if ganti or ambil("suppress-sound") or ambil("sound-file") or ambil("value") is not None:
            return
        kunci = ambil("desktop-entry") or aplikasi.lower()
        if kunci == "bayu-screenshot":
            return
        genting = int(ambil("urgency", 1)) >= 2
        if not genting:
            jalur = ("org.bayu.Notification", "/Notification")
            jangan = self.panggil(*jalur, "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", ("org.bayu.Notification", "doNotDisturb")))
            if jangan and jangan[0]:
                return
            daftar = self.panggil(*jalur, "org.bayu.Notification", "applications")
            if daftar and any(a.get("key") == kunci and a.get("mode") for a in daftar[0]):
                return
        self.bunyi("notifikasi", "bell" if genting else "message-new-instant")

    # --- Daya ---
    def daya(self, _bus, _dari, _jalur, _antar, _sinyal, isi):
        baterai = isi.unpack()[1].get("OnBattery")
        if baterai is not None:
            self.bunyi("daya", "power-unplug" if baterai else "power-plug")

    # --- Perangkat ---
    def hitung_perangkat(self):
        hasil = self.panggil("org.bayu.Mounts1", "/org/bayu/Mounts1", "org.bayu.Mounts1", "Mounts")
        return len(hasil[0]) if hasil else 0

    def perangkat(self, *_):
        kini = self.hitung_perangkat()
        if kini != self.jumlah:
            self.bunyi("perangkat", "device-added" if kini > self.jumlah else "device-removed")
        self.jumlah = kini

    # --- Sampah ---
    def isi_sampah(self):
        try:
            return len(os.listdir(self.sampah))
        except OSError:
            return 0

    def sampah_berubah(self, _pantau, _berkas, _lain, kejadian):
        if kejadian == Gio.FileMonitorEvent.DELETED:
            self.terhapus = True
        if not self.tunda:
            self.tunda = GLib.timeout_add(150, self.periksa_sampah)

    def periksa_sampah(self):
        self.tunda = 0
        kini = self.isi_sampah()
        if kini > self.dalam:
            self.bunyi("sampah", "file-trash")
        elif kini == 0 and self.dalam and self.terhapus:   # dipulihkan bukan dikosongkan
            self.bunyi("sampah", "trash-empty")
        if kini == 0 or kini > self.dalam:
            self.terhapus = False
        self.dalam = kini
        return False

    def mulai(self, sapa):
        """Pasang semua pemantau; False bila suara sudah dilayani proses lain (mis. alat lama)."""
        kunci = open(KUNCI, "a+")
        try:
            fcntl.flock(kunci, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        kunci.truncate(0)
        kunci.write(str(os.getpid()))
        kunci.flush()
        self.mulai_notifikasi()
        try:
            self.sistem = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            self.sistem.signal_subscribe(
                "org.freedesktop.UPower", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                "/org/freedesktop/UPower", None, Gio.DBusSignalFlags.NONE, self.daya)
        except GLib.Error as e:
            print("Daya tidak terpantau:", e.message, file=sys.stderr)
        self.jumlah = self.hitung_perangkat()
        self.sesi.signal_subscribe("org.bayu.Mounts1", "org.bayu.Mounts1", "MountsChanged",
                                   "/org/bayu/Mounts1", None, Gio.DBusSignalFlags.NONE, self.perangkat)
        self.sampah = os.path.join(DATA, "Trash", "files")
        self.dalam, self.tunda, self.terhapus = self.isi_sampah(), 0, False
        pantau = Gio.File.new_for_path(self.sampah).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES)
        pantau.connect("changed", self.sampah_berubah)
        self.jaga += [pantau, kunci]
        if sapa:
            self.bunyi("masuk", "service-login")
        return True

    def tutup(self):
        self.berhenti = True
        if self.pantau:
            self.pantau.send_signal(signal.SIGTERM)


def coba(nama):
    if nama:
        daftar = KELOMPOK.get(nama, [nama])
    else:
        daftar = list(BUNYI)
    pemutar, putaran = Pemutar(), GLib.MainLoop()

    def lanjut():
        if not daftar:
            putaran.quit()
            return False
        kini = daftar.pop(0)
        print(kini, flush=True)
        pemutar.putar(Setelan().berkas(os.path.basename(kini)),
                      lambda: GLib.timeout_add(250, lanjut))
        return False
    GLib.idle_add(lanjut)
    putaran.run()


def atur(nama, nyala):
    if nama != "semua" and nama not in KELOMPOK:
        sys.exit("Pilihan: semua, " + ", ".join(KELOMPOK))
    for n in KELOMPOK if nama == "semua" else [nama]:
        Setelan().simpan(n, "ya" if nyala else "tidak")
    status()


def status():
    s = Setelan()
    print("volume      %d%%" % s.volume)
    for n in KELOMPOK:
        print("%-11s %s" % (n, "nyala" if s.nyala(n) else "mati"))
    for n in BUNYI:
        if s.sendiri(n):
            print("%s: %s" % (n, s.judul(n)))


def main(arg):
    perintah, isi = (arg[0] if arg else ""), arg[1:]
    if perintah == "--coba":
        coba(isi[0] if isi else None)
    elif perintah in ("--matikan", "--nyalakan") and isi:
        atur(isi[0], perintah == "--nyalakan")
    elif perintah == "--volume" and isi and isi[0].isdecimal() and int(isi[0]) <= 100:
        Setelan().simpan("volume", int(isi[0]))
        status()
    elif perintah == "--ganti" and len(isi) == 2 and isi[0] in BUNYI:
        try:
            Setelan().ganti(*isi)
        except (SuaraError, OSError) as e:
            sys.exit(str(e))
    elif perintah == "--bawaan" and isi and isi[0] in BUNYI:
        Setelan().bawaan(isi[0])
    elif perintah == "--status":
        status()
    elif perintah == "--rana" and isi:      # dipanggil lewat pw-play oleh Bayu
        if Setelan().nyala("layar"):
            putaran = GLib.MainLoop()
            pemutar = Pemutar()
            rana = Setelan().sendiri("screen-capture") or isi[0]
            GLib.idle_add(lambda: pemutar.putar(rana, putaran.quit) and False)
            putaran.run()
    else:
        sys.exit(__doc__)

