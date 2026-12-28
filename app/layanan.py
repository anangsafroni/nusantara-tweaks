"""Layanan latar, dijalankan saat masuk: satu proses untuk beberapa hal.

- ikon ikut mode terang/gelap, juga bila modenya diganti dari Pengaturan atau oleh jadwal;
- tombol jendela GTK tetap di kiri (Bayu menulis ulang letaknya setiap tampilan berubah);
- cuaca dan lirik untuk notch;
- pengeras suara AirPlay di jaringan;
- Item Terbaru di menu logo;
- Mode Daya Rendah dan catatan tidur;
- bunyi sistem.
"""
import fcntl
import os
import signal
import sys

from gi.repository import Gio, GLib

import airplay
import cuaca
import daya
import efek
import inti
import lirik
import tema
import terbaru

TAB_BARU = {"tab-1.2": ("suara", "cermin"), "tab-2.0": ("terminal",), "tab-2.1": ("rekam", "jadwal")}  # penanda di STATE: tab yang baru ada sejak itu


class Pengikut:
    def __init__(self):
        self.tema, self.efek = tema.Tema(), efek.Backend()
        bus = self.tema.bus
        bus.signal_subscribe(tema.TAMPILAN[0], tema.TAMPILAN[2], "darkModeChanged", tema.TAMPILAN[1], None,
                             Gio.DBusSignalFlags.NONE, self.cocokkan)
        # Juga saat bayu-services baru muncul atau dimulai ulang.
        Gio.bus_watch_name_on_connection(bus, tema.TAMPILAN[0], Gio.BusNameWatcherFlags.NONE, self.cocokkan, None)
        self.letak = Gio.Settings.new(tema.LETAK[0])
        self.letak.connect("changed::" + tema.LETAK[1], self.letak_berubah)
        self.tunda = 0
        self.letak_berubah()

    def cocokkan(self, *_):
        """Hanya mengganti ikon milik kita; pilihan lain pengguna dibiarkan."""
        try:
            kini = self.tema.keadaan()
            for gaya in tema.TEMA_IKON:
                mau = tema.nama_ikon(gaya, kini["isDarkMode"])
                if kini["iconTheme"] == tema.nama_ikon(gaya, not kini["isDarkMode"]):
                    self.tema.setel("iconTheme", mau)
            if self.efek.tweaks()["Logo/Bar"] == str(tema.LOGO_LAMA):  # dari versi 1.0
                self.efek.set_tweak("Logo/Bar", str(tema.LOGO))
        except inti.GALAT as e:
            print("dilewati:", e, file=sys.stderr, flush=True)

    def letak_berubah(self, *_):
        if not self.tunda:
            self.tunda = GLib.timeout_add(500, self.jaga_letak)

    def jaga_letak(self):
        self.tunda = 0
        if (tema.nilai_kunci(tema.baca(tema.TWEAK), "Window", "ButtonsLeft") == "true"
                and self.letak.get_string(tema.LETAK[1]) != tema.LETAK_KIRI):
            self.letak.set_string(tema.LETAK[1], tema.LETAK_KIRI)
        return False


def tambah_tab():
    """Sekali saja: tab yang baru ada ikut tampil bagi yang urutan tabnya sudah tersimpan."""
    baru = [t for tanda, isi in TAB_BARU.items() if not (tema.STATE / tanda).exists() for t in isi]
    if not baru:
        return
    b = efek.Backend()
    if tema.nilai_kunci(tema.baca(tema.TWEAK), "Notch", "Tabs") is not None:
        tab = list(b.tweaks()["Notch/Tabs"])
        b.set_tweak("Notch/Tabs", tuple(tab + [t for t in baru if t not in tab]))
    for tanda in TAB_BARU:
        tema.tulis(tema.STATE / tanda, "")


def jalan(sapa):
    kunci = open(inti.KUNCI, "a+")
    try:
        fcntl.flock(kunci, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Layanan Nusantara Tweaks sudah berjalan.")
    kunci.truncate(0)
    kunci.write(str(os.getpid()))
    kunci.flush()
    pengikut = Pengikut()
    pengikut.tema.bus.set_exit_on_close(False)
    try:
        tambah_tab()
    except inti.GALAT as e:
        print("dilewati:", e, file=sys.stderr, flush=True)
    langit = cuaca.Layanan(pengikut.efek)
    syair, siaran = lirik.Layanan(pengikut.efek, pengikut.tema.bus), airplay.Layanan(pengikut.efek)
    listrik, baru_dibuka = daya.Layanan(), terbaru.Layanan(pengikut.tema.bus)
    putaran, bunyi = GLib.MainLoop(), None
    if inti.pilihan()["suara"]:
        try:
            import suara
            bunyi = suara.Layanan()
            if not bunyi.mulai(sapa):
                print("Suara sudah dilayani proses lain.", file=sys.stderr, flush=True)
        except (ImportError, ValueError) as e:  # GStreamer tidak ada: bagian lain tetap jalan
            print("Suara tidak tersedia:", e, file=sys.stderr, flush=True)
    for s in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, putaran.quit)
    pengikut.tema.bus.connect("closed", lambda *_: putaran.quit())
    putaran.run()
    siaran.tutup()
    listrik.tutup()
    del langit, syair, baru_dibuka
    if bunyi:
        bunyi.tutup()
