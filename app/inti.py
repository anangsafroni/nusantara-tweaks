"""Inti Nusantara Tweaks: menerapkan seluruh tampilan sekaligus, dan mengembalikannya.

Sebelum perubahan pertama, keadaan semua bagian dicadangkan bersama ke ~/.local/state/nusantara-tahoe.
"""
import json
import os
import signal
import subprocess
import time
from pathlib import Path

from gi.repository import Gio, GLib

import efek
import cuaca
import daya
import masukan
import tema

STATE = tema.STATE
PILIHAN = STATE / "pilihan.json"
SUARA_AWAL = STATE / "suara.json"
PROGRAM = os.environ.get("NUSANTARA_TAHOE_PROGRAM") or "/usr/bin/nusantara-tweaks"
OTOMATIS = tema.CONFIG / "autostart/id.igos.NusantaraTahoe.Layanan.desktop"
KUNCI = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "nusantara-tahoe.lock"
SESI = "nusantara-tahoe"
PEMBANTU = "/usr/libexec/nusantara-tahoe-sesi"
TEMA_SUARA = "igos-nusantara"
SUARA = Path(os.environ.get("NUSANTARA_TAHOE_SUARA") or "/usr/share/sounds") / TEMA_SUARA
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
RANA = DATA / "sounds/freedesktop/stereo/screen-capture.oga"
PW_PLAY = Path.home() / ".local/bin/pw-play"
GALAT = (efek.BackendError, masukan.BackendError, tema.TemaError, GLib.Error, OSError, ValueError, KeyError)


def keyboard_apple():
    try:
        return efek._read("/sys/class/dmi/id/sys_vendor").startswith("Apple")
    except OSError:
        return False


def bawaan():
    return {"gaya": "tahoe", "ikon": "tahoe", "mode": "ikut", "wallpaper": True, "kaca": False, "tombol": True,
            "logo": True, "efek": False, "dock": True, "notch": "none", "masukan": keyboard_apple(), "suara": True}


def pilihan():
    """Pilihan terakhir; yang hilang atau tak dikenal memakai bawaan."""
    hasil, sah = bawaan(), {"gaya": tema.GAYA, "ikon": tema.TEMA_IKON, "mode": ("ikut", "terang", "gelap"),
                            "notch": ("none", "notch", "island")}
    try:
        simpanan = json.loads(PILIHAN.read_text())
    except (OSError, ValueError):
        return hasil
    for k, v in simpanan.items():
        if k in sah and v in sah[k] or k in hasil and k not in sah and isinstance(v, bool):
            hasil[k] = v
    return hasil


# --- Layanan latar -------------------------------------------------------
def hentikan_layanan():
    """Hanya proses layanan milik aplikasi ini."""
    try:
        pid = int(KUNCI.read_text())
        if b"--layanan" not in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0"):
            return
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not Path(f"/proc/{pid}").exists():
                return
            time.sleep(.1)
    except (OSError, ValueError):
        pass


def mulai_layanan():
    tema.tulis(OTOMATIS, "[Desktop Entry]\nType=Application\nName=Nusantara Tweaks (layanan)\n"
               "Comment=Menjaga ikon, logo, dan suara tetap sesuai\n"
               f"Exec={PROGRAM} --layanan\nTryExec={PROGRAM}\nOnlyShowIn=Bayu;\nNoDisplay=true\n")
    hentikan_layanan()
    subprocess.Popen([PROGRAM, "--layanan", "--tanpa-sapa"], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# --- Suara ---------------------------------------------------------------
def _tema_suara():
    return Gio.Settings.new("org.gnome.desktop.sound")


def pasang_suara():
    if not SUARA_AWAL.exists():
        tema.tulis(SUARA_AWAL, json.dumps({"tema": _tema_suara().get_string("theme-name")}))
    _tema_suara().set_string("theme-name", TEMA_SUARA)
    # Bayu mengambil rana dari tema "freedesktop" dan membunyikannya lewat pw-play, yang belum tentu terpasang.
    if RANA.is_symlink() or not RANA.exists():
        RANA.parent.mkdir(parents=True, exist_ok=True)
        RANA.unlink(missing_ok=True)
        RANA.symlink_to(SUARA / "stereo/screen-capture.oga")
    if not PW_PLAY.exists() or "Suara Nusantara" in PW_PLAY.read_text(errors="replace"):
        PW_PLAY.parent.mkdir(parents=True, exist_ok=True)
        PW_PLAY.write_text((tema.DASAR / "pw-play").read_text())
        PW_PLAY.chmod(0o755)
    Gio.Settings.sync()


def lepas_suara():
    if not SUARA_AWAL.exists():
        return
    awal = json.loads(SUARA_AWAL.read_text())["tema"]
    if _tema_suara().get_string("theme-name") == TEMA_SUARA:
        _tema_suara().set_string("theme-name", awal)
    if RANA.is_symlink() and Path(os.readlink(RANA)).is_relative_to(SUARA):
        RANA.unlink()
    if PW_PLAY.exists() and "nusantara-tahoe" in PW_PLAY.read_text(errors="replace"):
        PW_PLAY.unlink()
    Gio.Settings.sync()
    SUARA_AWAL.unlink()


class Inti:
    def __init__(self):
        self.efek, self.masukan, self.tema = efek.Backend(), masukan.Backend(), tema.Tema()

    def tersedia(self):
        """Desktop Bayu berjalan dan layanan tampilannya menjawab."""
        try:
            self.tema.keadaan()
            return self.efek.available()
        except tema.TemaError:
            return False

    def ada_masukan(self):
        return all(map(self.masukan.available, ("Keyboard1", "Touchpad1", "Shortcuts1")))

    def cadangkan(self):
        """Semua bagian sekaligus, supaya cadangannya dari saat yang sama."""
        self.tema.cadangkan()
        self.efek.backup()
        if self.ada_masukan():
            self.masukan.backup()

    def ada_cadangan(self):
        return any(p.exists() for p in (tema.CADANGAN, efek.state_file(), masukan.state_file()))

    def langkah(self, p):
        """[(nama, fungsi)] untuk menerapkan pilihan p; fungsi boleh mengembalikan daftar masalah."""
        # Layanan yang lama dihentikan dulu: ia ikut mengganti ikon dan logo saat modenya berubah.
        hasil = [("Mencadangkan keadaan sekarang", self.cadangkan), ("Menghentikan layanan lama", hentikan_layanan)]
        if p["mode"] != "ikut":
            hasil.append(("Mode terang atau gelap", lambda: self.tema.mode(p["mode"] == "gelap")))
        hasil.append(("Ikon, kursor, dan font", lambda: self.tema.tampilan(p["ikon"])))
        if p["wallpaper"]:
            hasil.append(("Wallpaper", self.tema.pakai_wallpaper))
        hasil += [("Jendela dan kaca", lambda: self.tema.jendela(p["gaya"], p["kaca"], p["tombol"])),
                  ("Logo, efek, notch, dan Dock", lambda: self._efek(p))]
        if p["masukan"]:
            hasil.append(("Keyboard dan touchpad", self.masukan.apply_mac))
        hasil += [("Suara", pasang_suara if p["suara"] else lepas_suara), ("Layanan latar", lambda: self._simpan(p))]
        return hasil

    def _simpan(self, p):
        tema.tulis(PILIHAN, json.dumps(p, indent=2))
        mulai_layanan()

    def _efek(self, p):
        ubah = {("tweak", "Notch/Shape"): p["notch"]}
        if p["logo"]:
            ubah |= {("tweak", "Logo/Bar"): str(tema.LOGO), ("tweak", "Logo/BarRound"): False}
        elif self.efek.tweaks()["Logo/Bar"] in (str(tema.LOGO), str(tema.LOGO_LAMA)):
            ubah["tweak", "Logo/Bar"] = ""
        if p["efek"]:
            ubah |= {("effect", "Minimize"): "genie", ("effect", "Open"): "zoom", ("effect", "Speed"): 1.0}
        else:  # tanpa efek; yang dipilih sendiri di halaman Efek dibiarkan
            kini = self.efek.effects()
            ubah |= {("effect", k): "none" for k, kita in (("Minimize", "genie"), ("Open", "zoom"))
                     if kini[k] in ("default", kita)}
        if p["dock"]:
            ubah |= {("shell", "dock-side"): 1, ("shell", "dock-visibility"): 0, ("shell", "dock-size"): 52,
                     ("shell", "dock-minimized"): False, ("shell", "dock-glass"): tema.GAYA[p["gaya"]]["dock"]}
        return [f"{k[1]}: {v}" for k, v in self.efek.write(ubah).items()]

    def langkah_kembali(self):
        hasil = []

        def layanan():
            hentikan_layanan()
            OTOMATIS.unlink(missing_ok=True)
        hasil.append(("Layanan latar", layanan))
        hasil.append(("Mode Daya Rendah", daya.lepas))
        hasil.append(("Suara", lepas_suara))
        if tema.CADANGAN.exists():
            hasil.append(("Tampilan", self.tema.kembalikan))
        if efek.state_file().exists():  # sesudah tema: isi tweak.conf dikembalikan utuh di sini
            hasil.append(("Efek, logo, dan Dock", self.efek.restore))
        if masukan.state_file().exists():
            hasil.append(("Keyboard dan touchpad", self.masukan.restore))
        if daya.SIMPANAN.exists():
            def tidur():
                galat = daya.kembalikan()
                return [galat] if galat else None
            hasil.append(("Setelan tidur (meminta sandi)", tidur))
        hasil.append(("Pilihan", lambda: [f.unlink(missing_ok=True) for f in (PILIHAN, cuaca.KOTA, cuaca.HASIL)] and None))
        return hasil

    @staticmethod
    def jalankan(langkah, lapor=lambda nama: None):
        """Jalankan semuanya; yang gagal tidak menghentikan yang lain. Hasilnya daftar masalah."""
        masalah = []
        for nama, fungsi in langkah:
            lapor(nama)
            try:
                masalah += [f"{nama}: {m}" for m in fungsi() or ()]
            except GALAT as e:
                masalah.append(f"{nama}: {e}")
                if fungsi.__name__ == "cadangkan":  # tanpa cadangan, tidak ada yang boleh diubah
                    break
        return masalah

    def status(self):
        k, t = self.tema.keadaan(), self.efek.tweaks()
        return {"Tema aktif": k["iconTheme"].startswith(tuple(tema.TEMA_IKON.values())), "Mode gelap": k["isDarkMode"],
                "Ikon": k["iconTheme"], "Compositor": self.efek.compositor(), "Kaca": t["Compositor/Blur"],
                "Notch": t["Notch/Shape"], "Tombol di kiri": t["Window/ButtonsLeft"], "Logo": t["Logo/Bar"] or "bawaan",
                "Suara": _tema_suara().get_string("theme-name") == TEMA_SUARA}


def pilih_sesi():
    """Jadikan sesi Nusantara Tweaks pilihan awal pengguna ini di layar masuk (meminta sandi)."""
    hasil = subprocess.run(["pkexec", PEMBANTU, SESI], capture_output=True, text=True)
    return "" if hasil.returncode == 0 else hasil.stderr.strip() or "dibatalkan"
