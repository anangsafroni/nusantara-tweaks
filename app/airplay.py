"""Pengeras suara AirPlay sebagai keluaran suara biasa.

PipeWire punya modulnya sendiri (RAOP). Modul itu dijalankan di proses terpisah, jadi PipeWire milik sesi tidak
perlu disetel ulang dan suara yang sedang diputar tidak terputus.
"""
from pathlib import Path

from gi.repository import Gio, GLib

import tema

SETELAN = Path(__file__).resolve().parent.parent / "airplay.conf"


class Layanan:
    JEDA = 30  # detik sebelum dicoba lagi, misalnya sesudah PipeWire dimulai ulang

    def __init__(self, backend):
        self.efek, self.proses, self.ulang = backend, None, 0
        self.pantau = Gio.File.new_for_path(str(tema.TWEAK)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.pantau.connect("changed", lambda *_: self.cocokkan())
        self.cocokkan()

    def perlu(self):
        t = self.efek.tweaks()
        return t["Notch/AirPlay"] and t["Notch/Shape"] != "none"

    def cocokkan(self):
        if self.ulang:
            GLib.source_remove(self.ulang)
            self.ulang = 0
        if not self.perlu():
            self.tutup()
        elif not self.proses:
            try:
                self.proses = Gio.Subprocess.new(["setpriv", "--pdeathsig", "TERM", "pipewire", "-c", str(SETELAN)], Gio.SubprocessFlags.STDOUT_SILENCE)
            except GLib.Error as e:
                print("AirPlay:", e.message, flush=True)
                return False
            self.proses.wait_async(None, self.berakhir)
        return False

    def berakhir(self, proses, hasil):
        try:
            proses.wait_finish(hasil)
        except GLib.Error:
            pass
        if proses is self.proses:  # berakhir sendiri
            self.proses = None
            if not self.ulang:
                self.ulang = GLib.timeout_add_seconds(self.JEDA, self.coba_lagi)

    def coba_lagi(self):
        self.ulang = 0
        return self.cocokkan()

    def tutup(self):
        proses, self.proses = self.proses, None
        if proses:
            proses.send_signal(15)
