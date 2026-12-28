"""Tata letak launcher Bayu: urutan ikon, folder, dan cara menyusunnya.

Urutannya dibaca dari shell.conf dan foldernya dari launcher-folders.conf; keduanya milik
launcher, yang menulis ulang isinya sendiri. Karena itu perubahan dititipkan di
launcher-layout.json: compositor Nusantara Tweaks mengambilnya saat itu juga (atau saat mulai),
menyimpannya, lalu menghapus titipannya.
"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from gi.repository import Gio, GLib

from efek import _ini, _write, config_dir, ini_list, state_file

# Kategori menu XDG -> nama folder; yang pertama cocok yang dipakai.
CATEGORIES = [("Permainan", {"Game"}), ("Pengembangan", {"Development"}),
              ("Grafis", {"Graphics"}), ("Multimedia", {"AudioVideo", "Audio", "Video"}),
              ("Kantor", {"Office"}), ("Internet", {"Network"}),
              ("Pendidikan", {"Education", "Science"}), ("Sistem", {"System", "Settings"}),
              ("Utilitas", {"Utility"})]
ANDROID, OTHER = "Android", "Lainnya"


@dataclass(frozen=True)
class App:
    id: str
    name: str
    icon: Gio.Icon = None
    category: str = OTHER
    installed: float = 0


@dataclass
class Folder:
    name: str
    apps: list = field(default_factory=list)


def category(app_id, categories):
    if app_id.startswith("lapis."):
        return ANDROID
    have = set(categories.split(";"))
    return next((name for name, keys in CATEGORIES if keys & have), OTHER)


def desktop_file(app_id):
    try:
        return Gio.DesktopAppInfo.new(app_id + ".desktop")
    except TypeError:  # tidak ada, atau programnya sudah hilang
        return None


def read_app(app_id):
    info = desktop_file(app_id)
    if not info:
        return App(app_id, app_id)
    try:
        installed = os.lstat(info.get_filename()).st_ctime
    except (OSError, TypeError):
        installed = 0
    return App(app_id, info.get_display_name(), info.get_icon(),
               category(app_id, info.get_categories() or ""), installed)


def key(name):
    return GLib.utf8_collate_key(name.casefold(), -1)


def layout_file():
    return config_dir() / "launcher-layout.json"


def original_file():
    return state_file().with_name("tata-letak-awal.json")


def dock_pins():
    return ini_list(_ini(config_dir() / "shell.conf").get("Dock", "Pinned", fallback=""))


class Layout:
    """Baris launcher: id aplikasi (str) atau Folder, dalam urutan tampilnya."""

    def __init__(self, rows=()):
        self.rows = list(rows)

    # --- Baca dan tulis --------------------------------------------------
    @classmethod
    def from_order(cls, order, folders):
        """folders: [(nama, [id])]. Folder duduk di tempat anggota pertamanya."""
        order, layout, member = list(dict.fromkeys(order)), cls(), {}
        for name, apps in folders:
            folder = Folder(name)
            for app in apps:
                if app in order:
                    member.setdefault(app, folder)
        for app in order:
            folder = member.get(app)
            if folder is None:
                layout.rows.append(app)
                continue
            if not folder.apps:
                layout.rows.append(folder)
            folder.apps.append(app)
        return layout.tidy()

    @classmethod
    def saved(cls):
        """Yang dipakai launcher sekarang."""
        order = ini_list(_ini(config_dir() / "shell.conf").get("Launcher", "order", fallback=""))
        ini = _ini(config_dir() / "launcher-folders.conf")
        folders = [(", ".join(ini_list(ini.get(s, "Name", fallback=""))),
                    ini_list(ini.get(s, "Applications", fallback=""))) for s in ini.sections()]
        return cls.from_order(order, folders)

    @classmethod
    def current(cls):
        """Yang dititipkan dan belum diambil, kalau ada; selain itu yang tersimpan."""
        saved = cls.saved()
        waiting = cls.read(layout_file())
        return waiting.fit(saved.apps()) if waiting else saved

    @classmethod
    def read(cls, path):
        try:
            data = json.loads(Path(path).read_text())
            return cls.from_order([str(a) for a in data["order"]],
                                  [(str(f["name"]), [str(a) for a in f["apps"]]) for f in data["folders"]])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def text(self):
        return json.dumps({"order": self.apps(), "folders": [
            {"name": f.name, "apps": f.apps} for f in self.folders()]}, indent=1, ensure_ascii=False)

    def write(self, path=None):
        _write(path or layout_file(), self.text())

    def copy(self):
        return Layout(Folder(r.name, list(r.apps)) if isinstance(r, Folder) else r for r in self.rows)

    def __eq__(self, other):
        return isinstance(other, Layout) and self.rows == other.rows

    # --- Isi ---------------------------------------------------------------
    def apps(self):
        return [a for r in self.rows for a in (r.apps if isinstance(r, Folder) else [r])]

    def folders(self):
        return [r for r in self.rows if isinstance(r, Folder)]

    def folder_of(self, app):
        return next((f for f in self.folders() if app in f.apps), None)

    def _index(self, row):
        # Folder dibandingkan menurut objeknya: dua folder boleh sama persis.
        return next(i for i, r in enumerate(self.rows) if r is row or (isinstance(r, str) and r == row))

    def fit(self, installed):
        """Hanya yang terpasang; yang belum tertata menyusul di belakang."""
        have = set(installed)
        for f in self.folders():
            f.apps = [a for a in f.apps if a in have]
        self.rows = [r for r in self.rows if isinstance(r, Folder) or r in have]
        known = set(self.apps())
        self.rows += [a for a in installed if a not in known]
        return self.tidy()

    def tidy(self):
        """Folder berisi kurang dari dua aplikasi dibubarkan, seperti di launcher."""
        self.rows = [x for r in self.rows
                     for x in (r.apps if isinstance(r, Folder) and len(r.apps) < 2 else [r])]
        return self

    # --- Mengubah ------------------------------------------------------------
    def move(self, rows, index):
        """Pindahkan baris-baris ke sebelum baris ke-`index`, urutannya tetap."""
        picked = [self.rows[i] for i in sorted({self._index(r) for r in rows})]
        before = sum(self._index(r) < index for r in picked)
        rest = [r for r in self.rows if not any(r is p or (isinstance(r, str) and r == p) for p in picked)]
        index = max(0, min(index - before, len(rest)))
        self.rows = rest[:index] + picked + rest[index:]

    def move_inside(self, folder, apps, index):
        inner = Layout(folder.apps)
        inner.move(apps, index)
        folder.apps = inner.rows

    def group(self, rows, target=None, name="Folder"):
        """Satukan baris-baris ke folder `target`, atau ke folder baru di tempat yang pertama
        (atau di tempat aplikasi `target`)."""
        rows = [self.rows[i] for i in sorted({self._index(r) for r in rows})]
        if isinstance(target, Folder):
            folder = target
        else:
            place = self._index(target if target is not None else rows[0])
            folder = Folder(name, [target] if target is not None else [])
            self.rows[place] = folder if target is not None else self.rows[place]
            if target is None:
                self.rows.insert(place, folder)
        for r in rows:
            if r is folder or r == target:
                continue
            folder.apps += r.apps if isinstance(r, Folder) else [r]
            del self.rows[self._index(r)]
        self.tidy()
        return folder

    def take_out(self, folder, apps):
        """Keluarkan dari folder, ke tepat di belakangnya."""
        place = self._index(folder) + 1
        out = [a for a in folder.apps if a in apps]
        folder.apps = [a for a in folder.apps if a not in apps]
        self.rows[place:place] = out
        self.tidy()

    def ungroup(self, folder):
        place = self._index(folder)
        self.rows[place:place + 1] = folder.apps

    def ungroup_all(self):
        self.rows = self.apps()

    def sort(self, mode, info, pins=()):
        """mode: 'name' | 'category' | 'newest' | 'dock'. Isi folder ikut diurutkan."""
        names = [n for n, _ in CATEGORIES] + [ANDROID, OTHER]
        pin = {a: i for i, a in enumerate(pins)}

        def app_key(a):
            app = info[a]
            return {"name": (), "category": (names.index(app.category),), "newest": (-app.installed,),
                    "dock": (pin.get(a, len(pin)),)}[mode] + (key(app.name),)

        def row_key(r):
            if not isinstance(r, Folder):
                return app_key(r)
            best = min(app_key(a) for a in r.apps)
            return (key(r.name),) if mode == "name" else (*best[:-1], key(r.name))
        if mode == "dock":  # selebihnya tetap di tempatnya
            row = lambda r: min(pin.get(a, len(pin)) for a in (r.apps if isinstance(r, Folder) else [r]))
            self.rows.sort(key=row)
            return
        for f in self.folders():
            f.apps.sort(key=app_key)
        self.rows.sort(key=row_key)

    def group_by_category(self, info):
        """Aplikasi di luar folder masuk ke folder kategorinya; yang sendirian dibiarkan."""
        existing = {f.name: f for f in self.folders()}
        groups = {}
        for r in self.rows:
            if isinstance(r, str) and info[r].category != OTHER:
                groups.setdefault(info[r].category, []).append(r)
        made = 0
        for name, apps in groups.items():
            if name in existing or len(apps) > 1:
                self.group(apps, existing.get(name), name)
                made += 1
        return made


def leave(layout, previous):
    """Titipkan untuk compositor; tata letak sebelum yang pertama kali dicadangkan."""
    if not original_file().exists():
        previous.write(original_file())
    layout.write()


def wait_taken(seconds=3):
    end = time.monotonic() + seconds
    while layout_file().exists():
        if time.monotonic() > end:
            return False
        time.sleep(.05)
    return True
