"""Efek jendela, logo, launcher, Dock, dan perilaku desktop: membaca dan mengubah setelan desktop Bayu.

Dock, bilah status, sudut layar, dan ubin diatur lewat D-Bus; Bayu yang menyimpannya.
Efek jendela, logo, grid launcher, dan efek compositor ditulis ke ~/.config/bayu/tweak.conf, yang hanya dibaca oleh
compositor Nusantara Tweaks (sesi "Nusantara Tweaks" di layar masuk).
"""
import configparser
import hashlib
import json
import math
import os
import re
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

# Compositor dari paket ini, lalu yang dipasang alat lama (Bayu Tweak); keduanya sama-sama membaca tweak.conf.
LIBS = (Path("/usr/lib/nusantara-tahoe"), Path("/usr/local/lib/bayu-tweak"))
LIB = LIBS[0]
SESSION = Path("/usr/share/wayland-sessions/nusantara-tahoe.desktop")

MINIMIZE = [("default", "Bawaan Bayu", "Mengecil lurus ke Dock"),
            ("genie", "Genie", "Melengkung masuk ke Dock, seperti di macOS"),
            ("suck", "Sedot", "Tersedot cepat ke satu titik"),
            ("fade", "Pudar", "Memudar di tempat"),
            ("none", "Tanpa efek", "Langsung hilang")]
OPEN = [("default", "Bawaan Bayu", "Membesar sedikit sambil muncul"),
        ("zoom", "Zoom", "Membesar dari tengah"),
        ("slide", "Luncur", "Naik dari bawah"),
        ("fade", "Pudar", "Muncul di tempat"),
        ("none", "Tanpa efek", "Langsung tampil")]
SPEED = (0.25, 3.0)
EFFECTS = {"Minimize": "default", "Open": "default", "Speed": 1.0}

# Yang juga hanya dibaca compositor Nusantara Tweaks: "Bagian/Kunci" -> (bawaan, batas).
# Batas berupa fungsi memeriksa nilainya; yang ditolak menjadi bawaan.
# Batasnya sama dengan di efek.patch (src/core/effect_preferences.cpp).
TWEAKS = {
    "Logo/Bar": ("", None),
    "Logo/BarRound": (False, None),
    "Logo/Launcher": ("", None),
    "Launcher/Columns": (0, (0, 12)),  # 0: otomatis
    "Launcher/Rows": (0, (0, 8)),
    "Launcher/IconScale": (1.0, (0.5, 1.5)),
    "Launcher/AutoSort": (False, None),  # selalu urut abjad
    "Launcher/Hidden": ((), None),       # id aplikasi yang tidak ditampilkan
    "Menu/Transparency": (40, (0, 90)),  # persen; 40 bawaan Bayu
    "Compositor/Blur": (True, None),
    "Compositor/BlurStrength": (1.0, (0.1, 4.0)),
    "Compositor/Refraction": (True, None),
    "Compositor/Shadow": (1.0, (0.0, 2.0)),
    "Compositor/CornerRadius": (14, (0, 28)),
    "Notch/Shape": ("none", ("none", "notch", "island")),
    "Notch/Width": (180, (100, 260)),
    "Notch/Hover": (True, None),
    "Notch/Music": (True, None),
    "Notch/Battery": (True, None),
    "Notch/System": (True, None),     # volume, kecerahan, Fokus, kunci, AirPlay
    "Notch/Messages": (True, None),   # pesan WhatsApp
    "Notch/Notifications": (True, None),  # notifikasi semua aplikasi
    "Notch/Lyrics": (False, None),    # lirik melayang; judul lagu dikirim ke lrclib.net
    "Notch/LyricsSize": (26, (14, 60)),
    "Notch/LyricsX": (50, (0, 100)),   # persen: 0 kiri, 100 kanan
    "Notch/LyricsY": (100, (0, 100)),  # persen: 0 atas, 100 bawah
    "Notch/LyricsColor": ("#ffffff", re.compile("#[0-9a-fA-F]{6}").fullmatch),
    "Notch/LyricsFont": ("", str.isprintable),  # kosong: font sistem
    "Notch/LyricsSource": ("lrclib", ("lrclib", "semua", "netease", "berkas")),  # dibaca lirik.py, seperti foldernya
    "Notch/LyricsFolder": ("", lambda v: Path(v).is_dir()),
    "Notch/Prompter": (False, None),  # teleprompter di tab Cermin
    "Notch/PrompterFile": ("", None),
    "Notch/PrompterSpeed": (120, (40, 300)),  # kata per menit
    "Notch/PrompterSize": (26, (14, 60)),
    "Notch/PrompterColor": ("#ffffff", re.compile("#[0-9a-fA-F]{6}").fullmatch),
    "Notch/MirrorSize": (100, (80, 300)),  # persen
    "Notch/MirrorFloat": (False, None),    # lepas dari notch, di MirrorX dan MirrorY
    "Notch/MirrorX": (100.0, (0, 100)),    # persen: 0 kiri, 100 kanan
    "Notch/MirrorY": (0.0, (0, 100)),      # persen: 0 atas, 100 bawah
    "Notch/VideoFolder": ("", str.isprintable),  # dibaca kamera.py; tetap tersimpan walau flashdisknya dicabut
    "Notch/AirPlay": (True, None),    # dibaca airplay.py, bukan compositor
    "Notch/TerminalSize": (12, (9, 24)),
    "Notch/Tabs": (("utama", "cuaca", "kontrol", "suara", "cermin", "terminal", "rekam", "jadwal"),
                   ("utama", "cuaca", "kontrol", "suara", "cermin", "terminal", "rekam", "jadwal", "pintasan")),
    "Notch/Shortcuts": ((), None),  # id aplikasi di tab Pintasan
    "Window/ButtonsLeft": (False, None),  # disetel oleh tema.py
}
TWEAK_DEFAULTS = {k: default for k, (default, _) in TWEAKS.items()}
LOGO_SIZE = 512  # cukup untuk ikon Dock terbesar di layar berskala 2

CORNERS = [("topLeft", "top-left", "Kiri atas"), ("topRight", "top-right", "Kanan atas"),
           ("bottomLeft", "bottom-left", "Kiri bawah"), ("bottomRight", "bottom-right", "Kanan bawah")]
CORNER_ACTIONS = [("", "Tidak ada"), ("toggle-overview", "Tampilkan semua jendela"),
                  ("toggle-show-desktop", "Tampilkan desktop"),
                  ("toggle-app-list", "Peluncur aplikasi"), ("lock-screen", "Kunci layar")]

# Setelan yang tidak dilaporkan lewat D-Bus dan dibaca dari shell.conf:
# nama -> (bagian, kunci, tipe D-Bus, bawaan Bayu, layanan, penyetel)
SHELL = {
    "dock-size": ("Dock", "IconSize", "i", 44, "Dock", "setIconSize"),
    "dock-side": ("Dock", "Direction", "i", 1, "Dock", "setDirection"),
    "dock-visibility": ("Dock", "Visibility", "i", 2, "Dock", "setVisibility"),
    "dock-glass": ("Dock", "GlassTint", "d", 0.5, "Dock", "setGlassTint"),
    "dock-minimized": ("Dock", "MinimizedArea", "b", True, "Dock", "setMinimizedArea"),
    "battery": ("Statusbar", "BatteryPercentage", "b", False, "Statusbar", "setBatteryPercentage"),
    "seconds": ("Statusbar", "ShowSeconds", "b", False, "Statusbar", "setShowSeconds"),
    "clock24": ("Statusbar", "TwentyFourTime", "b", False, "Statusbar", "setTwentyFourTime"),
}
# nama -> (nama bus, jalur, antarmuka, properti, tipe, penyetel)
APPEARANCE = ("org.bayu.Services", "/org/bayu/Services/Appearance", "org.bayu.Services.Appearance")
TILING = ("org.bayu.Tiling1", "/org/bayu/Tiling1", "org.bayu.Tiling1")
HOTCORNERS = ("org.bayu.HotCorners1", "/org/bayu/HotCorners1", "org.bayu.HotCorners1")
PROPS = {
    "smooth-corners": (*APPEARANCE, "continuousCorners", "b", "setContinuousCorners"),
    "dark": (*APPEARANCE, "isDarkMode", "b", "setDarkMode"),
    "tile": (*TILING, "tilesByDefault", "b", "setTilesByDefault"),
    "gap": (*TILING, "gap", "i", "setGap"),
}


class BackendError(Exception):
    pass


def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "bayu"


def state_file():
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "nusantara-tahoe" / "efek.json"


def logo_dir():
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "nusantara-tahoe" / "logo"


def ready_logos():
    """Logo siap pakai: IGOS Nusantara, lalu logo distribusi di tema Bayu."""
    icons = Path("/usr/share/icons")
    found = [("IGOS Nusantara", icons / "hicolor/scalable/apps/ign.svg")]
    names = set()
    for prefix in ("distributor-logo-", "start-here-"):
        for path in sorted((icons / "Bayu/apps/scalable").glob(prefix + "*.svg")):
            name = path.stem.removeprefix(prefix)
            if name not in names:
                names.add(name)
                found.append((name.replace("-", " ").title(), path))
    return [(name, path) for name, path in found if path.is_file()]


def _ini(path):
    parser = configparser.RawConfigParser(strict=False, delimiters=("=",))
    parser.optionxform = str
    try:
        parser.read_string(path.read_text(errors="replace"))
    except (OSError, configparser.Error):
        pass
    return parser


_ESCAPES = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}


def ini_list(raw):
    """Nilai berkas setelan Bayu sebagai daftar: koma, tanda kutip, dan escape gaya C."""
    raw = raw.strip()
    if raw in ("", "@Invalid()"):
        return []
    out, word, quoted, inside, i = [], "", False, False, 0
    while i < len(raw):
        c = raw[i]
        i += 1
        if c == "\\" and i < len(raw):
            c = raw[i]
            i += 1
            if c == "x":
                start = i
                while i < len(raw) and raw[i] in "0123456789abcdefABCDEF":
                    i += 1
                word += chr(int(raw[start:i], 16) & 0xffff) if i > start else ""
            elif c == "0":
                word += "\0"
            else:
                word += _ESCAPES.get(c, c)
        elif c == '"':
            inside, quoted = not inside, True
        elif c == "," and not inside:
            out.append(word if quoted else word.rstrip())
            word, quoted = "", False
        elif inside or word or c not in " \t":
            if inside or not quoted:
                word += c
    out.append(word if quoted else word.rstrip())
    return [w[1:] if w.startswith("@@") else w for w in out]


def ini_text(words):
    def one(w):
        w = "".join(c for c in w if c >= " ").replace("\\", "\\\\").replace('"', '\\"')
        return f'"{w}"' if any(c in w for c in ";,=") or w != w.strip() else w
    return ", ".join(map(one, words)) or "@Invalid()"


def _write(path, text):
    """Ganti berkas sekaligus, supaya pembacanya tak pernah melihat separuh isi."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


class Backend:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.sent = {}

    # --- D-Bus -----------------------------------------------------------
    def call(self, name, path, interface, method, args=None):
        try:
            values = self.bus.call_sync(name, path, interface, method, args, None,
                                        Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()
        except GLib.Error as e:
            raise BackendError(f"{interface}.{method}: {e.message}") from e
        return values[0] if values else None

    def available(self):
        try:
            self.call("org.bayu.Dock", "/Dock", "org.freedesktop.DBus.Peer", "Ping")
            return True
        except BackendError:
            return False

    # --- Efek jendela ----------------------------------------------------
    def effects(self):
        """Efek yang tersimpan; nilai yang tak dikenal dianggap bawaan."""
        saved = _ini(config_dir() / "tweak.conf")
        out = dict(EFFECTS)
        for key, names in (("Minimize", MINIMIZE), ("Open", OPEN)):
            value = saved.get("Effects", key, fallback="default")
            if value in {n for n, _, _ in names}:
                out[key] = value
        try:
            speed = float(saved.get("Effects", "Speed", fallback="1"))
            if speed > 0:
                out["Speed"] = min(max(speed, SPEED[0]), SPEED[1])
        except ValueError:
            pass
        return out

    def set_effect(self, key, value):
        self.backup()
        self._write_tweaks(self.effects() | {key: value}, self.tweaks())

    # --- Logo, launcher, compositor ---------------------------------------
    def tweaks(self):
        saved, out = _ini(config_dir() / "tweak.conf"), dict(TWEAK_DEFAULTS)
        for name, (default, limits) in TWEAKS.items():
            raw = saved.get(*name.split("/"), fallback=None)
            if raw is None:
                continue
            raw = raw.strip()
            if callable(limits):
                words = ini_list(raw) if raw.startswith('"') else []
                raw = words[0] if len(words) == 1 else raw
                out[name] = raw if raw and limits(raw) else default
            elif isinstance(default, tuple):
                words = tuple(ini_list(raw))
                if limits:  # hanya yang dikenal, masing-masing sekali, dan tidak boleh kosong
                    words = tuple(dict.fromkeys(w for w in words if w in limits)) or limits[:1]
                out[name] = words
            elif isinstance(default, str) and limits:  # salah satu pilihan
                out[name] = raw if raw in limits else default
            elif isinstance(default, str):
                words = ini_list(raw) if raw.startswith('"') else []
                raw = words[0] if len(words) == 1 else raw
                out[name] = raw if Path(raw).is_file() else ""
            elif isinstance(default, bool):
                out[name] = raw.lower() == "true"
            else:
                try:
                    value = float(raw)
                except ValueError:
                    continue
                if math.isfinite(value):
                    out[name] = type(default)(min(max(value, limits[0]), limits[1]))
        return out

    def set_tweak(self, name, value):
        self.set_tweaks({name: value})

    def set_tweaks(self, values):
        self.backup()
        self._write_tweaks(self.effects(), self.tweaks() | values)

    def set_logo(self, name, source):
        self.set_tweak(name, self.import_logo(source))

    def import_logo(self, source):
        """Salin gambar jadi logo persegi; jalurnya. Aslinya jadi boleh dipindah."""
        try:
            image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(source), LOGO_SIZE, LOGO_SIZE, True)
        except GLib.Error as e:
            raise BackendError(f"gambar tidak bisa dibaca: {e.message}") from e
        # Persegi, supaya logo yang lebar tidak tergencet.
        w, h = image.get_width(), image.get_height()
        square = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, LOGO_SIZE, LOGO_SIZE)
        square.fill(0)
        image.add_alpha(False, 0, 0, 0).copy_area(
            0, 0, w, h, square, (LOGO_SIZE - w) // 2, (LOGO_SIZE - h) // 2)
        data = square.save_to_bufferv("png", [], [])[1]
        # Nama dari isinya: gambar lain selalu berkas lain, jadi compositor memuat ulang.
        target = logo_dir() / f"{hashlib.sha256(data).hexdigest()[:16]}.png"
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        self._dark_logo(square, target)
        return str(target)

    @staticmethod
    def _dark_logo(image, target):
        """Logo putih polos dapat salinan hitam; compositor memakainya saat teks bilah atas hitam."""
        pixels = image.get_pixels()
        alpha = pixels[3::4]
        shown = [min(rgb) for *rgb, a in zip(pixels[0::4], pixels[1::4], pixels[2::4], alpha) if a > 32]
        if not shown or min(shown) < 225:
            return
        black = bytearray(len(pixels))
        black[3::4] = alpha
        dark = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(bytes(black)), GdkPixbuf.Colorspace.RGB, True, 8,
            image.get_width(), image.get_height(), image.get_rowstride())
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(dark.save_to_bufferv("png", [], [])[1])
        tmp.replace(target.with_name(f"{target.stem}-gelap.png"))

    def _write_tweaks(self, effects, tweaks):
        sections = {"Effects": dict(effects)}
        for name, value in tweaks.items():
            section, key = name.split("/")
            sections.setdefault(section, {})[key] = value

        def text(v):
            if isinstance(v, (tuple, list)):
                return ini_text(v)
            if isinstance(v, str) and any(c in v for c in ',;"\\'):  # nama berkas boleh berisi koma
                return ini_text([v])
            return str(v).lower() if isinstance(v, bool) else f"{v:g}" if isinstance(v, float) else str(v)
        _write(config_dir() / "tweak.conf", "\n".join(
            f"[{s}]\n" + "".join(f"{k}={text(v)}\n" for k, v in keys.items())
            for s, keys in sections.items()))

    def compositor(self):
        """'aktif' | 'terpasang' (perlu masuk lewat sesinya) | 'belum'."""
        try:
            pid = self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "GetConnectionUnixProcessID", GLib.Variant("(s)", ("org.bayu.Dock",)))
            exe = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode()
            if Path(exe).parent in LIBS or os.environ.get("BAYU_TWEAK_UJI") == exe:
                return "aktif"
        except (BackendError, OSError):
            pass
        return "terpasang" if SESSION.exists() and (LIB / "bayu-compositor").exists() else "belum"

    # --- Setelan Bayu ----------------------------------------------------
    def get(self, key):
        if key in PROPS:
            name, path, interface, prop, _, _ = PROPS[key]
            return self.call(name, path, "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", (interface, prop)))
        if key in self.sent:  # Bayu menulis berkasnya sesaat kemudian
            return self.sent[key]
        section, name, kind, default, _, _ = SHELL[key]
        raw = _ini(config_dir() / "shell.conf").get(section, name, fallback=None)
        try:
            return (default if raw is None else raw.strip().lower() == "true" if kind == "b"
                    else float(raw) if kind == "d" else int(raw))
        except ValueError:
            return default

    def _set(self, key, value):
        if key in PROPS:
            name, path, interface, _, kind, method = PROPS[key]
        else:
            _, _, kind, _, service, method = SHELL[key]
            name = interface = f"org.bayu.{service}"
            path = f"/{service}"
        self.call(name, path, interface, method, GLib.Variant(f"({kind})", (value,)))
        if key in SHELL:
            self.sent[key] = value

    def set(self, key, value):
        self.backup()
        self._set(key, value)

    def corner(self, prop):
        def read(p):
            return self.call(HOTCORNERS[0], HOTCORNERS[1], "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", (HOTCORNERS[2], p)))
        return read(prop), read(prop + "Modifiers")

    def _set_corner(self, corner, action, modifiers):
        self.call(*HOTCORNERS, "setCorner", GLib.Variant("(ssi)", (corner, action, modifiers)))

    def set_corner(self, corner, action):
        self.backup()
        self._set_corner(corner, action, 0)

    # --- Banyak sekaligus --------------------------------------------------
    # Satu setelan: (jenis, kunci); jenisnya "effect", "tweak", "shell", atau "corner".
    def read(self, item):
        kind, key = item
        if kind == "corner":
            return tuple(self.corner(next(p for p, c, _ in CORNERS if c == key)))
        return self.get(key) if kind == "shell" else (self.effects() if kind == "effect" else self.tweaks())[key]

    def write(self, changes):
        """Terapkan {setelan: nilai}; hasilnya {setelan: pesan} untuk yang gagal."""
        self.backup()
        failed = {}
        # Sekali tulis, supaya compositor hanya memuat ulang satu kali.
        in_file = [i for i in changes if i[0] in ("effect", "tweak")]
        if in_file:
            try:
                self._write_tweaks(
                    self.effects() | {k: changes[t, k] for t, k in in_file if t == "effect"},
                    self.tweaks() | {k: changes[t, k] for t, k in in_file if t == "tweak"})
            except OSError as e:
                failed.update(dict.fromkeys(in_file, str(e)))
        for item, value in changes.items():
            try:
                if item[0] == "shell":
                    self._set(item[1], value)
                elif item[0] == "corner":
                    self._set_corner(item[1], *value)
            except BackendError as e:
                failed[item] = str(e)
        return failed

    # --- Coba efek -------------------------------------------------------
    def window_id(self, title):
        debug = ("org.bayu.WindowDebug1", "/org/bayu/WindowDebug1", "org.bayu.WindowDebug1")
        return next((int(w["id"]) for w in json.loads(self.call(*debug, "ListWindows"))
                     if w["title"] == title and w["role"] == "normal"), None)

    def window(self, method, window):
        return self.call("org.bayu.WindowDebug1", "/org/bayu/WindowDebug1", "org.bayu.WindowDebug1",
                         method, GLib.Variant("(t)", (window,)))

    # --- Cadangan --------------------------------------------------------
    def has_backup(self):
        return state_file().exists()

    def backup(self):
        """Simpan keadaan awal, sekali saja, sebelum perubahan pertama."""
        if state_file().exists():
            return
        values = {}
        for key in (*SHELL, *PROPS):
            try:
                values[key] = self.get(key)
            except BackendError:
                pass  # layanan itu tidak ada, jadi tak akan diubah juga
        try:
            corners = {c: self.corner(p) for p, c, _ in CORNERS}
        except BackendError:
            corners = {}
        _write(state_file(), json.dumps(
            {"version": 1, "effects": self.effects(), "tweaks": self.tweaks(), "values": values, "corners": corners}, indent=2))

    def restore(self):
        """Kembali ke keadaan sebelum aplikasi ini pertama dipakai; daftar yang gagal."""
        try:
            saved = json.loads(state_file().read_text())
        except FileNotFoundError:
            raise BackendError("belum ada cadangan") from None
        except ValueError as e:
            raise BackendError(f"cadangan rusak: {state_file()}") from e
        problems = []

        def attempt(fn, *args):
            try:
                fn(*args)
            except (BackendError, OSError) as e:
                problems.append(str(e))

        attempt(self._write_tweaks, EFFECTS | saved["effects"],
                TWEAK_DEFAULTS | saved.get("tweaks", {}))
        for key, value in saved["values"].items():
            attempt(self._set, key, value)
        for corner, (action, modifiers) in saved["corners"].items():
            attempt(self._set_corner, corner, action, modifiers)
        if not problems:
            state_file().unlink()
        return problems


class Draft:
    """Perubahan yang ditampung dulu, dengan cara baca/tulis yang sama seperti Backend."""

    def __init__(self, live):
        self.live = live
        self.staged = {}    # belum diterapkan
        self.previous = {}  # nilai sebelum percobaan yang sedang berjalan

    def _stage(self, item, value):
        now = self.live.read(item)
        same = math.isclose(now, value, abs_tol=1e-6) if isinstance(value, float) else now == value
        if same:
            self.staged.pop(item, None)
        else:
            self.staged[item] = value

    def _staged(self, kind):
        return {k: v for (t, k), v in self.staged.items() if t == kind}

    def effects(self):
        return self.live.effects() | self._staged("effect")

    def tweaks(self):
        return self.live.tweaks() | self._staged("tweak")

    def get(self, key):
        item = ("shell", key)
        return self.staged[item] if item in self.staged else self.live.get(key)

    def corner(self, prop):
        item = ("corner", next(c for p, c, _ in CORNERS if p == prop))
        return self.staged[item] if item in self.staged else self.live.corner(prop)

    def set_effect(self, key, value):
        self._stage(("effect", key), value)

    def set_tweak(self, key, value):
        self._stage(("tweak", key), value)

    def set_logo(self, key, source):
        self.set_tweak(key, self.live.import_logo(source))

    def set(self, key, value):
        self._stage(("shell", key), value)

    def set_corner(self, corner, action):
        self._stage(("corner", corner), (action, 0))

    def discard(self):
        self.staged.clear()

    def keep(self):
        self.previous.clear()

    def apply(self):
        """Terapkan semuanya; yang gagal tetap ditampung. Hasilnya daftar pesan."""
        before = {item: self.live.read(item) for item in self.staged}
        failed = self.live.write(self.staged)
        for item in before.keys() - failed.keys():
            self.previous.setdefault(item, before[item])  # yang tertua yang dipakai
        self.staged = {i: v for i, v in self.staged.items() if i in failed}
        return list(dict.fromkeys(failed.values()))

    def undo(self):
        """Kembali ke keadaan sebelum percobaan; daftar pesan yang gagal."""
        failed = self.live.write(self.previous)
        self.previous = {i: v for i, v in self.previous.items() if i in failed}
        return list(dict.fromkeys(failed.values()))

    def restore(self):
        problems = self.live.restore()
        self.staged.clear()
        self.previous.clear()
        return problems


# --- Informasi perangkat -------------------------------------------------
MODELS = {"MacBookPro14,1": "MacBook Pro 13″ 2017 (dua port Thunderbolt 3)",
          "MacBookPro14,2": "MacBook Pro 13″ 2017 (Touch Bar)",
          "MacBookPro14,3": "MacBook Pro 15″ 2017 (Touch Bar)"}


def _read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def device_info():
    field = lambda text, key, sep: next(
        (l.split(sep, 1)[1].strip().strip('"') for l in text.splitlines() if l.startswith(key)), "?")
    model = _read("/sys/class/dmi/id/product_name", "?")
    memory = field(_read("/proc/meminfo"), "MemTotal", ":").split()[0]
    return [("Sistem operasi", field(_read("/etc/os-release"), "PRETTY_NAME=", "=")),
            ("Kernel", os.uname().release),
            ("Perangkat", f"{MODELS[model]} — {model}" if model in MODELS else model),
            ("Prosesor", field(_read("/proc/cpuinfo"), "model name", ":")),
            ("Memori", f"{int(memory) / 1024 ** 2:.0f} GB" if memory.isdigit() else "?")]
