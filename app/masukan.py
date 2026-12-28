"""Keyboard dan touchpad ala Mac: membaca dan mengubah pengaturan input Bayu lewat D-Bus.

Tidak butuh root dan tidak ada proses latar; Bayu sendiri yang menyimpan
pengaturannya. Keadaan awal dicadangkan sebelum perubahan pertama.
"""
import json
import os
from pathlib import Path

from gi.repository import Gio, GLib

SHIFT, CTRL, ALT, SUPER = 1, 2, 4, 8
MAC = "command"

# (layanan, properti) -> tipe D-Bus. Penyetelnya selalu bernama setNamaProperti.
SETTINGS = {
    ("Keyboard1", "shortcutConvention"): "s",
    ("Keyboard1", "repeatEnabled"): "b",
    ("Keyboard1", "repeatDelay"): "i",
    ("Keyboard1", "repeatInterval"): "i",
    ("Touchpad1", "enabled"): "b",
    ("Touchpad1", "naturalScroll"): "b",
    ("Touchpad1", "tapToClick"): "b",
    ("Touchpad1", "tapDragging"): "b",
    ("Touchpad1", "twoFingerSecondaryClick"): "b",
    ("Touchpad1", "disableWhileTyping"): "b",
    ("Touchpad1", "disableWithMouse"): "b",
    ("Touchpad1", "pointerAcceleration"): "d",
    ("Touchpad1", "scrollSpeed"): "d",
}

# Kecepatan pointer/gulir dan tap-to-click sengaja tidak disentuh: itu selera.
MAC_PRESET = {
    ("Keyboard1", "repeatEnabled"): True,
    ("Keyboard1", "repeatDelay"): 300,
    ("Keyboard1", "repeatInterval"): 33,
    ("Touchpad1", "enabled"): True,
    ("Touchpad1", "naturalScroll"): True,
    ("Touchpad1", "twoFingerSecondaryClick"): True,
    ("Touchpad1", "disableWhileTyping"): True,
    ("Touchpad1", "disableWithMouse"): False,
}

# Pintasan macOS yang belum ada di mode Command bawaan Bayu.
# id -> (judul, tombol, [(aksi, keysym, modifier)])
EXTRAS = {
    "launcher": ("Buka peluncur aplikasi (seperti Spotlight)", "⌘ Spasi",
                 [("toggle-app-list", 0x20, SUPER)]),
    "desks": ("Pindah desktop kiri / kanan", "Ctrl ← / Ctrl →",
              [("desks-activate-desk-left", 0xFF51, CTRL),
               ("desks-activate-desk-right", 0xFF53, CTRL)]),
    "show-desktop": ("Tampilkan desktop", "Fn F11",
                     [("toggle-show-desktop", 0xFFC8, 0)]),
}


class BackendError(Exception):
    pass


def state_file():
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "nusantara-tahoe" / "masukan.json"


class Backend:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    # --- D-Bus -----------------------------------------------------------
    def _call(self, service, method, args=None, interface=None):
        name = f"org.bayu.{service}"
        try:
            result = self.bus.call_sync(
                name, f"/org/bayu/{service}", interface or name, method, args,
                None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None)
        except GLib.Error as e:
            raise BackendError(f"{name}.{method}: {e.message}") from e
        values = result.unpack()
        return values[0] if values else None

    def available(self, service):
        try:
            self._call(service, "GetAll", GLib.Variant("(s)", (f"org.bayu.{service}",)),
                       "org.freedesktop.DBus.Properties")
            return True
        except BackendError:
            return False

    def get(self, service, prop):
        return self._call(service, "Get", GLib.Variant("(ss)", (f"org.bayu.{service}", prop)),
                          "org.freedesktop.DBus.Properties")

    def _set(self, service, prop, value):
        kind = SETTINGS[service, prop]
        self._call(service, "set" + prop[0].upper() + prop[1:],
                   GLib.Variant(f"({kind})", (value,)))
        now = self.get(service, prop)
        same = abs(now - value) < 0.02 if kind == "d" else now == value
        if not same:
            raise BackendError(f"{prop} tidak berubah (diminta {value}, sekarang {now})")

    # --- Pintasan --------------------------------------------------------
    def shortcuts(self):
        """{aksi: {(keysym, modifier), ...}} yang sedang berlaku."""
        data = json.loads(self._call("Shortcuts1", "accelerators"))
        return {a["name"]: {(k["keysym"], k["modifiers"]) for k in a["accelerators"]}
                for a in data["actions"]}

    def _bind(self, action, keysym, mods):
        args = GLib.Variant("(suuu)", (action, 0, keysym, mods))
        reply = json.loads(self._call("Shortcuts1", "addAccelerator", args))
        # Bayu minta konfirmasi (panggilan kedua) untuk pintasan tanpa ⌘.
        if reply["result"] == "non-meta-accelerator-warning":
            reply = json.loads(self._call("Shortcuts1", "addAccelerator", args))
        if reply["result"] == "conflict-can-override":
            raise BackendError(f"tombolnya sudah dipakai oleh “{reply.get('conflictAction')}”")
        if reply["result"] != "success":
            raise BackendError(f"ditolak Bayu: {reply['result']}")

    def _unbind(self, action, keysym, mods):
        reply = json.loads(self._call("Shortcuts1", "removeAccelerator",
                                      GLib.Variant("(suu)", (action, keysym, mods))))
        if reply["result"] != "success":
            raise BackendError(f"pintasan {action} gagal dilepas: {reply['result']}")

    def _sync_keys(self, wanted):
        """Samakan tombol-tombol EXTRAS dengan himpunan `wanted`."""
        current = self.shortcuts()
        keys = [k for _, _, ks in EXTRAS.values() for k in ks]
        for a, sym, mods in keys:
            if (a, sym, mods) not in wanted and (sym, mods) in current.get(a, ()):
                self._unbind(a, sym, mods)
        for a, sym, mods in keys:
            if (a, sym, mods) in wanted and (sym, mods) not in current.get(a, ()):
                self._bind(a, sym, mods)

    def _active_keys(self):
        current = self.shortcuts()
        return {(a, s, m) for _, _, ks in EXTRAS.values() for a, s, m in ks
                if (s, m) in current.get(a, ())}

    def extra_active(self, extra):
        return set(EXTRAS[extra][2]) <= self._active_keys()

    def set_extra(self, extra, on):
        if self.extra_active(extra) == on:
            return
        self.backup()
        keys, active = set(EXTRAS[extra][2]), self._active_keys()
        try:
            self._sync_keys(active | keys if on else active - keys)
        except BackendError:
            if on:  # jangan tinggalkan pasangan yang baru setengah terpasang
                self._sync_keys(active)
            raise

    # --- Operasi tingkat atas -------------------------------------------
    def snapshot(self):
        values = {}
        for service, prop in SETTINGS:
            if self.available(service):
                values[f"{service}.{prop}"] = self.get(service, prop)
        return {"version": 1, "settings": values,
                "keys": sorted(self._active_keys())}

    def has_backup(self):
        return state_file().exists()

    def backup(self):
        """Simpan keadaan awal, sekali saja, sebelum perubahan pertama."""
        path = state_file()
        if path.exists():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.snapshot(), indent=2))
        tmp.replace(path)

    def set(self, service, prop, value):
        if (service, prop) == ("Keyboard1", "shortcutConvention"):
            return self.set_mac_keys(value == MAC)
        self.backup()
        self._set(service, prop, value)

    def mac_keys(self):
        return self.get("Keyboard1", "shortcutConvention") == MAC

    def set_mac_keys(self, on):
        self.backup()
        if not on:
            # Ctrl←/→ di mode PC akan merebut lompat-kata di editor teks.
            self._sync_keys(set())
        self._set("Keyboard1", "shortcutConvention", MAC if on else "pc")

    def apply_mac(self):
        """Terapkan semuanya; kembalikan daftar hal yang gagal."""
        self.backup()
        problems = []

        def attempt(label, fn, *args):
            try:
                fn(*args)
            except BackendError as e:
                problems.append(f"{label}: {e}")

        attempt("Tombol Command", self.set_mac_keys, True)
        for (service, prop), value in MAC_PRESET.items():
            attempt(prop, self._set, service, prop, value)
        if not any(p.startswith("Tombol Command") for p in problems):
            for key, (title, _, _) in EXTRAS.items():
                attempt(title, self.set_extra, key, True)
        return problems

    def is_mac(self):
        return (self.mac_keys()
                and all(self.get(s, p) == v for (s, p), v in MAC_PRESET.items()))

    def restore(self):
        """Kembali ke keadaan sebelum aplikasi ini dipakai pertama kali."""
        path = state_file()
        try:
            saved = json.loads(path.read_text())
        except FileNotFoundError:
            raise BackendError("belum ada cadangan") from None
        except ValueError as e:
            raise BackendError(f"cadangan rusak: {path}") from e
        problems = []
        wanted = {tuple(k) for k in saved["keys"]}

        def attempt(fn, *args):
            try:
                fn(*args)
            except BackendError as e:
                problems.append(str(e))

        attempt(self._sync_keys, self._active_keys() & wanted)
        for key, value in saved["settings"].items():
            attempt(self._set, *key.split("."), value)
        attempt(self._sync_keys, wanted)
        if not problems:  # simpan cadangan bila ada yang gagal, agar bisa diulang
            path.unlink()
        return problems


# --- Informasi perangkat -------------------------------------------------
MODELS = {"MacBookPro14,1": "MacBook Pro 13″ 2017 (dua port Thunderbolt 3)",
          "MacBookPro14,2": "MacBook Pro 13″ 2017 (Touch Bar)",
          "MacBookPro14,3": "MacBook Pro 15″ 2017 (Touch Bar)"}


def _read(path, default="?"):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def device_info():
    os_name = "Linux"
    for line in _read("/etc/os-release", "").splitlines():
        if line.startswith("PRETTY_NAME="):
            os_name = line.split("=", 1)[1].strip('"')
    model = _read("/sys/class/dmi/id/product_name")
    names = [l.split('"')[1] for l in _read("/proc/bus/input/devices", "").splitlines()
             if l.startswith("N: Name=")]
    fn = _read("/sys/module/applespi/parameters/fnmode", "")
    return {
        "Sistem operasi": os_name,
        "Kernel": os.uname().release,
        "Perangkat": f"{MODELS.get(model, model)} — {model}" if model in MODELS else model,
        "Keyboard": next((n for n in names if "Apple" in n and "Keyboard" in n), "tidak terdeteksi"),
        "Touchpad": next((n for n in names if "ouchpad" in n or "rackpad" in n), "tidak terdeteksi"),
        "Baris F1–F12": {"1": "Tombol media dulu, Fn untuk F1–F12 (sama seperti Mac)",
                         "2": "F1–F12 dulu, Fn untuk tombol media",
                         "0": "Fn dimatikan"}.get(fn, "tidak diketahui"),
    }
