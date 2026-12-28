"""Baterai dan tidur seperti di MacBook: kesehatan baterai, Mode Daya Rendah, laporan tidur, dan setelan tidur sistem.

Yang butuh root dikerjakan /usr/libexec/nusantara-tweaks-tidur lewat pkexec.
Pakai: nusantara-tweaks --tidur [status | atur NAMA=NILAI... | kembalikan]
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

import tema

AKAR = Path(os.environ.get("NUSANTARA_AKAR") or "/")  # diganti saat diuji
PEMBANTU = os.environ.get("NUSANTARA_TIDUR") or "/usr/libexec/nusantara-tweaks-tidur"
SIMPANAN = AKAR / "etc/nusantara-tweaks/tidur.json"
PILIHAN, KEADAAN, LAPORAN = (tema.STATE / f"{n}.json" for n in ("daya", "daya-keadaan", "tidur"))
SARAN = {"tutup": True, "luar": True, "deep": True, "jaga": True, "nvme": False, "hibernasi": 0}
JAM = (0, 1, 2, 3, 6, 12, 24)
HEMAT = {"tidak": "Tidak pernah", "baterai": "Hanya saat memakai baterai", "selalu": "Selalu"}
PEMICU = {"XHC": "USB", "ARPT": "Wi-Fi", "RP": "Jalur PCI Express", "PEG": "Kartu grafis", "SPIT": "Keyboard dan trackpad bawaan",
          "LID": "Tutup layar", "EC": "Pengendali daya", "ADP": "Pengisi daya", "BLTH": "Bluetooth", "GLAN": "Jaringan kabel",
          "PWRB": "Tombol daya", "SLPB": "Tombol tidur"}
WAJIB = ("LID", "SPIT", "PWRB", "SLPB", "PBTN", "SBTN")  # sama dengan JANGAN di pembantunya
PROFIL = ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles", "org.freedesktop.UPower.PowerProfiles")
UPOWER = ("org.freedesktop.UPower", "/org/freedesktop/UPower", "org.freedesktop.UPower")
LOGIND = ("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager")


def _json(berkas, bawaan):
    try:
        isi = json.loads(berkas.read_text())
        return isi if isinstance(isi, type(bawaan)) else bawaan
    except (OSError, ValueError):
        return bawaan


def _baca(jalur):
    try:
        return (AKAR / jalur).read_text().strip()
    except OSError:
        return ""


# --- Baterai ---------------------------------------------------------------
def baterai():
    """Keadaan baterai pertama, atau None. Isinya dalam satuan perangkatnya sendiri (µAh atau µWh)."""
    for p in sorted((AKAR / "sys/class/power_supply").glob("BAT*")):
        def angka(nama):
            try:
                return int((p / nama).read_text())
            except (OSError, ValueError):
                return 0
        jenis = "charge" if (p / "charge_full").exists() else "energy"
        penuh, rancangan = angka(jenis + "_full"), angka(jenis + "_full_design")
        if penuh > 0:
            return {"isi": angka(jenis + "_now"), "penuh": penuh, "siklus": angka("cycle_count"),
                    "kesehatan": min(100, round(100 * penuh / rancangan)) if rancangan > 0 else None,
                    "status": _baca(p.relative_to(AKAR) / "status")}
    return None


def kondisi(kesehatan):
    """Batas 80% sama dengan yang dipakai Apple untuk baterai Mac."""
    return "" if kesehatan is None else "Normal" if kesehatan >= 80 else "Servis disarankan"


# --- Setelan tidur ---------------------------------------------------------
def setelan():
    """Yang sudah diterapkan, atau None bila belum pernah."""
    s = _json(SIMPANAN, {})
    return SARAN | {k: v for k, v in s.items() if k in SARAN and type(v) is type(SARAN[k])} if s else None


def pemicu():
    """[(nama, sebutan, menyala, wajib)] pembangun dari tidur."""
    hasil = []
    for m in re.finditer(r"^(\w+)\s+S\d\s+\*(enabled|disabled)\b", _baca("proc/acpi/wakeup"), re.M):
        sebutan = next((v for k, v in PEMICU.items() if m[1].startswith(k)), "Perangkat lain")
        hasil.append((m[1], sebutan, m[2] == "enabled", m[1].startswith(WAJIB)))
    return hasil


def mode_tidur():
    """(yang aktif, semua yang ada) dari kernel, mis. ("deep", ["s2idle", "deep"])."""
    semua = _baca("sys/power/mem_sleep").split()
    return next((m.strip("[]") for m in semua if m.startswith("[")), ""), [m.strip("[]") for m in semua]


def mac_2016():
    """MacBook Pro 2016 dan 2017, yang SSD-nya diketahui lambat bangun."""
    return bool(re.match(r"MacBookPro1[34],", _baca("sys/class/dmi/id/product_name")))


def bisa_hibernasi():
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        return bus.call_sync(*LOGIND, "CanSuspendThenHibernate", None, None, 0, 2000, None).unpack()[0] in ("yes", "challenge")
    except GLib.Error:
        return False


def _pembantu(*argumen):
    """Teks galat, atau kosong bila berhasil."""
    try:
        r = subprocess.run(["pkexec", PEMBANTU, *argumen], capture_output=True, text=True)
    except OSError as e:
        return str(e)
    return "" if r.returncode == 0 else "dibatalkan" if r.returncode in (126, 127) else r.stderr.strip() or "gagal"


def argumen(s):
    return [f"{k}={'ya' if v is True else 'tidak' if v is False else v}" for k, v in s.items()]


def terapkan(s):
    return _pembantu("atur", *argumen(s))


def kembalikan():
    return _pembantu("kembalikan") if SIMPANAN.exists() else ""


# --- Mode Daya Rendah ------------------------------------------------------
def hemat():
    p = _json(PILIHAN, {}).get("hemat")
    return p if p in HEMAT else "tidak"


def pilih_hemat(p):
    tema.tulis(PILIHAN, json.dumps({"hemat": p}))


def langkah_hemat(pilihan, di_baterai, kini, keadaan):
    """(profil yang harus dipasang atau None, keadaan baru). Hanya bertindak saat keadaannya berganti, jadi
    pilihan pengguna di Pusat Kendali tetap berlaku sampai pengisi dayanya dicabut atau dipasang lagi."""
    perlu = pilihan == "selalu" or pilihan == "baterai" and di_baterai
    if perlu and not keadaan.get("aktif"):
        return "power-saver" if kini != "power-saver" else None, {"aktif": True, "semula": kini}
    if not perlu and keadaan.get("aktif"):
        semula = keadaan.get("semula") or "balanced"
        return semula if kini == "power-saver" and semula != kini else None, {}
    return None, keadaan


def _properti(bus, tujuan, nama, nilai=None):
    """Baca satu properti, atau ubah bila nilainya diberikan."""
    isi = GLib.Variant("(ss)", (tujuan[2], nama)) if nilai is None else GLib.Variant("(ssv)", (tujuan[2], nama, nilai))
    hasil = bus.call_sync(tujuan[0], tujuan[1], "org.freedesktop.DBus.Properties", "Set" if nilai else "Get", isi, None, 0, 5000, None)
    return None if nilai else hasil.unpack()[0]


def lepas():
    """Mode Daya Rendah dilepas dan catatannya dihapus; layanan latarnya sudah harus berhenti."""
    keadaan = _json(KEADAAN, {})
    for f in (PILIHAN, KEADAAN, LAPORAN):
        f.unlink(missing_ok=True)
    if keadaan.get("aktif"):
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        profil, _ = langkah_hemat("tidak", False, _properti(bus, PROFIL, "ActiveProfile"), keadaan)
        if profil:
            _properti(bus, PROFIL, "ActiveProfile", GLib.Variant("s", profil))


# --- Laporan tidur ---------------------------------------------------------
def catat(sebelum, sesudah):
    """Ringkasan satu tidur dari dua cuplikan, atau None bila terlalu singkat."""
    tidur = (sesudah["boot"] - sebelum["boot"]) - (sesudah["mono"] - sebelum["mono"])  # jam mono berhenti saat tidur
    if tidur < 60:
        return None
    a, b = sebelum["baterai"], sesudah["baterai"]
    turun = None
    if a and b and a["status"] not in ("Charging", "Full") and b["isi"] <= a["isi"]:
        turun = round(100 * (a["isi"] - b["isi"]) / a["penuh"], 1)
    return {"mulai": round(sebelum["jam"]), "lama": round(tidur), "turun": turun}


def cuplikan():
    return {"jam": time.time(), "boot": time.clock_gettime(time.CLOCK_BOOTTIME), "mono": time.monotonic(), "baterai": baterai()}


def laporan():
    return [x for x in _json(LAPORAN, []) if isinstance(x, dict) and {"mulai", "lama", "turun"} <= x.keys()]


def desimal(n):
    return f"{n:.1f}".replace(".", ",").removesuffix(",0")


def kalimat(x):
    jam, menit = divmod(round(x["lama"] / 60), 60)
    lama = " ".join(t for t in (f"{jam} jam" if jam else "", f"{menit} menit" if menit or not jam else "") if t)
    if x["turun"] is None:
        return f"{lama}, sambil diisi"
    per_jam = f" ({desimal(x['turun'] * 3600 / x['lama'])}% per jam)" if x["lama"] >= 1800 else ""
    return f"{lama}, baterai turun {desimal(x['turun'])}%{per_jam}"


class Layanan:
    """Bagian layanan latar: Mode Daya Rendah dan catatan tidur. Tanpa bus sistem, diam saja."""

    def __init__(self):
        self.sebelum = self.kunci = None
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        except GLib.Error as e:
            self.bus = None
            print("Daya tidak dipantau:", e.message, file=sys.stderr, flush=True)
            return
        self.bus.set_exit_on_close(False)
        self.bus.signal_subscribe(LOGIND[0], LOGIND[2], "PrepareForSleep", LOGIND[1], None, 0, self.tidur)
        self.bus.signal_subscribe(UPOWER[0], "org.freedesktop.DBus.Properties", "PropertiesChanged", UPOWER[1], None, 0,
                                  lambda *_: self.cocokkan())
        tema.STATE.mkdir(parents=True, exist_ok=True)
        self.pantau = Gio.File.new_for_path(str(PILIHAN)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES)
        self.pantau.connect("changed", lambda *_: self.cocokkan())
        self.tahan()
        self.cocokkan()

    def tahan(self):
        """Tidurnya menunggu sebentar sampai isi baterai tercatat."""
        try:
            _, fds = self.bus.call_with_unix_fd_list_sync(*LOGIND, "Inhibit", GLib.Variant("(ssss)", (
                "sleep", "Nusantara Tweaks", "Mencatat isi baterai sebelum tidur", "delay")), None, 0, 2000, None, None)
            self.kunci = fds.steal_fds()[0]
        except (GLib.Error, IndexError) as e:
            print("dilewati:", e, file=sys.stderr, flush=True)

    def tidur(self, *a):
        if a[5].unpack()[0]:
            self.sebelum = cuplikan()
            if self.kunci is not None:
                os.close(self.kunci)
                self.kunci = None
            return
        if self.sebelum and (x := catat(self.sebelum, cuplikan())):
            tema.tulis(LAPORAN, json.dumps([x, *laporan()][:10]))
        self.sebelum = None
        if self.kunci is None:
            self.tahan()

    def cocokkan(self):
        keadaan = _json(KEADAAN, {})
        if hemat() == "tidak" and not keadaan:
            return
        try:
            profil, baru = langkah_hemat(hemat(), _properti(self.bus, UPOWER, "OnBattery"),
                                         _properti(self.bus, PROFIL, "ActiveProfile"), keadaan)
            if profil:
                _properti(self.bus, PROFIL, "ActiveProfile", GLib.Variant("s", profil))
            if baru != keadaan:
                tema.tulis(KEADAAN, json.dumps(baru))
        except (GLib.Error, OSError) as e:
            print("Mode Daya Rendah dilewati:", e, file=sys.stderr, flush=True)

    def tutup(self):
        if self.kunci is not None:
            os.close(self.kunci)
            self.kunci = None


def main(a):
    if a[:1] == ["kembalikan"] and len(a) == 1:
        galat = kembalikan()
    elif a[:1] == ["atur"] and len(a) > 1:
        galat = _pembantu(*a)
    elif a in ([], ["status"]):
        b, s, (mode, _) = baterai(), setelan(), mode_tidur()
        if b:
            print(f"Baterai          {b['kesehatan'] or '?'}% dari kapasitas awal, {b['siklus']} siklus. {kondisi(b['kesehatan'])}")
        print(f"Mode tidur       {mode or 'tidak diketahui'}")
        print("Pemicu bangun    " + (", ".join(n for n, _, nyala, _ in pemicu() if nyala) or "tidak ada"))
        print("Setelan          " + (" ".join(argumen(s)) if s else "belum diterapkan"))
        print(f"Daya rendah      {HEMAT[hemat()].lower()}")
        for x in laporan()[:3]:
            print(time.strftime("%d/%m %H:%M      ", time.localtime(x["mulai"])), kalimat(x))
        return 0
    else:
        sys.exit(__doc__)
    if galat:
        sys.exit(f"Belum diubah: {galat}")
    print("Selesai.")
    return 0
