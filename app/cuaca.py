"""Cuaca untuk notch: diambil di sini dari Open-Meteo, dibaca compositor dari berkas.

Yang dikirim ke open-meteo.com hanya nama kota yang dicari dan koordinat kota yang dipilih; tidak ada
pelacakan lokasi. Tanpa kota pilihan, tidak ada permintaan sama sekali.
"""
import datetime
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from gi.repository import Gio, GLib

import efek
import tema

KOTA = tema.STATE / "cuaca.json"
HASIL = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nusantara-tahoe" / "cuaca.conf"
CARI = os.environ.get("NUSANTARA_TAHOE_CARI_KOTA") or "https://geocoding-api.open-meteo.com/v1/search"
RAMAL = os.environ.get("NUSANTARA_TAHOE_CUACA") or "https://api.open-meteo.com/v1/forecast"
SEGAR = 30 * 60  # detik
HARI = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
LANGIT = {0: "Cerah", 1: "Cerah", 2: "Cerah berawan", 3: "Berawan", 45: "Berkabut", 48: "Berkabut",
          51: "Gerimis", 53: "Gerimis", 55: "Gerimis lebat", 56: "Gerimis beku", 57: "Gerimis beku",
          61: "Hujan ringan", 63: "Hujan", 65: "Hujan lebat", 66: "Hujan beku", 67: "Hujan beku",
          71: "Salju ringan", 73: "Salju", 75: "Salju lebat", 77: "Butiran salju",
          80: "Hujan ringan", 81: "Hujan", 82: "Hujan sangat lebat", 85: "Hujan salju", 86: "Hujan salju",
          95: "Badai petir", 96: "Badai petir", 99: "Badai petir"}


class CuacaError(Exception):
    pass


def _minta(alamat, **isi):
    permintaan = urllib.request.Request(f"{alamat}?{urllib.parse.urlencode(isi)}", headers={"User-Agent": "nusantara-tahoe"})
    try:
        with urllib.request.urlopen(permintaan, timeout=15) as jawaban:
            return json.loads(jawaban.read(1 << 20))
    except (OSError, ValueError) as e:  # URLError dan batas waktu termasuk OSError
        raise CuacaError(f"open-meteo.com tidak terjangkau: {getattr(e, 'reason', e)}") from e


def cari(nama):
    """[{nama, wilayah, lat, lon}] untuk kota yang namanya mirip."""
    hasil = []
    for k in _minta(CARI, name=nama.strip(), count=8, language="id").get("results") or ():
        wilayah = [k.get(x) for x in ("admin2", "admin1", "country")]
        hasil.append({"nama": k["name"], "lat": round(k["latitude"], 3), "lon": round(k["longitude"], 3),
                      "wilayah": ", ".join(dict.fromkeys(w for w in wilayah if w and w != k["name"]))})
    return hasil


def kota():
    try:
        k = json.loads(KOTA.read_text())
        return k if isinstance(k["nama"], str) and k["lat"] + k["lon"] is not None else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def pilih(k):
    if k:
        tema.tulis(KOTA, json.dumps(k))
    else:
        KOTA.unlink(missing_ok=True)
    HASIL.unlink(missing_ok=True)  # cuaca kota lama jangan sampai tampil


def ambil():
    """Ambil cuaca kota pilihan dan tulis berkasnya. Boleh dari utas lain."""
    k = kota()
    if not k:
        return
    d = _minta(RAMAL, latitude=k["lat"], longitude=k["lon"], timezone="auto", forecast_days=6,
               current="temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m",
               daily="weather_code,temperature_2m_max,temperature_2m_min")
    try:
        c, h = d["current"], d["daily"]
        isi = {"Kota": efek.ini_text([k["nama"]]), "Teks": LANGIT.get(c["weather_code"], "Berawan"), "Waktu": int(time.time()),
               "Suhu": round(c["temperature_2m"]), "Terasa": round(c["apparent_temperature"]),
               "Lembap": round(c["relative_humidity_2m"]), "Angin": round(c["wind_speed_10m"]),
               "Kode": int(c["weather_code"]), "Siang": str(bool(c["is_day"])).lower()}
        teks = "[Cuaca]\n" + "".join(f"{a}={b}\n" for a, b in isi.items())
        besok = list(zip(h["time"], h["weather_code"], h["temperature_2m_max"], h["temperature_2m_min"]))[1:]
        for n, (hari, kode, tinggi, rendah) in enumerate(besok, 1):
            nama = HARI[datetime.date.fromisoformat(hari).weekday()]
            teks += f"[Hari{n}]\nNama={nama}\nKode={int(kode)}\nTinggi={round(tinggi)}\nRendah={round(rendah)}\n"
    except (KeyError, TypeError, ValueError) as e:
        raise CuacaError(f"jawaban open-meteo.com tidak dikenali: {e}") from e
    if kota() == k:  # kotanya bisa diganti selama menunggu
        tema.tulis(HASIL, teks)


def terakhir():
    """Cuaca yang tersimpan sebagai dict, atau None."""
    isi = efek._ini(HASIL)
    return dict(isi["Cuaca"]) if isi.has_section("Cuaca") else None


def basi():
    try:
        umur = time.time() - HASIL.stat().st_mtime
    except OSError:
        return True
    return not 0 <= umur < SEGAR


class Layanan:
    """Menjaga cuaca tetap baru, hanya selama tabnya memang bisa tampil."""

    def __init__(self, backend):
        self.efek, self.sedang = backend, False
        GLib.timeout_add_seconds(300, self.periksa)
        self.jaringan = Gio.NetworkMonitor.get_default()
        self.jaringan.connect("network-changed", lambda _, ada: ada and self.periksa())
        self.periksa()

    def perlu(self):
        t = self.efek.tweaks()
        return t["Notch/Shape"] != "none" and "cuaca" in t["Notch/Tabs"] and kota() and basi()

    def periksa(self):
        if not self.sedang and self.perlu():
            self.sedang = True
            threading.Thread(target=self.kerja, daemon=True).start()
        return True

    def kerja(self):
        try:
            ambil()
        except (CuacaError, OSError) as e:
            print("cuaca:", e, file=sys.stderr, flush=True)
        self.sedang = False
