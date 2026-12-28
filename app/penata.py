#!/usr/bin/python3
"""Penata Launcher — grid, urutan ikon, dan folder launcher Bayu."""
import argparse
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

import efek as be  # noqa: E402
import tata  # noqa: E402
from efek import Backend, BackendError, Draft  # noqa: E402
from pratinjau import launcher_grid  # noqa: E402
from tata import Folder, Layout  # noqa: E402

APP_ID = "id.igos.PenataLauncher"
TITLE = "Penata Launcher"
WIDTH = 820  # lebar layar kecil di editor
SORTS = [("name", "Abjad", "A sampai Z"), ("category", "Kategori", "Yang sejenis berdekatan"),
         ("newest", "Terbaru", "Yang baru dipasang di depan"),
         ("dock", "Isi Dock di depan", "Selebihnya tetap di tempatnya")]
CSS = """
.layar { background: linear-gradient(160deg, #2b3a5c, #1c2338); border-radius: 14px; padding: 14px 0; }
.sel { padding: 0; min-width: 0; min-height: 0; border-radius: 10px; color: white; background: none; box-shadow: none; }
.sel:hover { background: rgba(255,255,255,.08); }
.sel:checked { background: rgba(255,255,255,.24); }
.sel label { font-size: 9px; color: white; }
.map { background: rgba(255,255,255,.22); border-radius: 22%; }
.sel.gabung .gambar { background: rgba(255,255,255,.45); border-radius: 12px; }
.sel.sebelum { box-shadow: inset 3px 0 @accent_bg_color; }
.sel.sesudah { box-shadow: inset -3px 0 @accent_bg_color; }
"""


def picture(icon, size):
    image = Gtk.Image(pixel_size=size)
    image.set_from_gicon(icon or Gio.ThemedIcon.new("application-x-executable"))
    return image


class Cell(Gtk.ToggleButton):
    """Satu ikon atau folder di layar kecil."""

    def __init__(self, win, row, size, icon):
        super().__init__(css_classes=["sel"], hexpand=True, vexpand=True)
        self.row = row
        name = win.title_of(row)
        self.set_tooltip_text(name)
        if isinstance(row, Folder):
            apps = win.shown(row.apps)
            side = 2 if len(apps) <= 4 else 3
            face = Gtk.Grid(css_classes=["map"], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                            row_homogeneous=True, column_homogeneous=True)
            face.set_size_request(icon, icon)
            for i in range(side * side):
                small = max(4, int(icon * .8 / side))
                child = picture(win.info[apps[i]].icon, small) if i < len(apps) else Gtk.Box()
                child.set_halign(Gtk.Align.CENTER)
                face.attach(child, i % side, i // side, 1, 1)
        else:
            face = picture(win.info[row].icon, icon)
        frame = Gtk.Box(css_classes=["gambar"], halign=Gtk.Align.CENTER)
        frame.append(face)
        label = Gtk.Label(label=name, ellipsize=3, max_width_chars=1, hexpand=True, margin_start=3, margin_end=3)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        box.append(frame)
        box.append(label)
        self.set_child(box)
        self.set_size_request(*size)
        self.set_active(any(row is s or (isinstance(s, str) and s == row) for s in win.selected))
        self.connect("toggled", win.on_toggled)
        if isinstance(row, Folder):
            twice = Gtk.GestureClick()
            twice.connect("pressed", lambda _g, n, *_: n == 2 and GLib.idle_add(win.open_folder, row))
            self.add_controller(twice)
        source = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        source.connect("prepare", win.on_drag, self)
        source.connect("drag-begin", lambda s, _: s.set_icon(Gtk.WidgetPaintable.new(face), icon // 2, icon // 2))
        self.add_controller(source)

    def mark(self, zone):
        for name in ("sebelum", "sesudah", "gabung"):
            (self.add_css_class if name == zone else self.remove_css_class)(name)


class Window(Adw.ApplicationWindow):
    def __init__(self, app, backend):
        super().__init__(application=app, title=TITLE, default_width=1230, default_height=760)
        self.live, self.draft, self.loading = backend, Draft(backend), False
        self.saved = self.layout = None
        self.info, self.history, self.selected, self.dragged = {}, [], [], []
        self.folder, self.page, self.waiting, self.flip = None, 0, 0, 0

        self.toasts = Adw.ToastOverlay()
        self.banner = Adw.Banner(button_label="Batalkan titipan")
        self.banner.connect("button-clicked", self.on_cancel_waiting)
        split = Adw.OverlaySplitView(content=self.editor(), sidebar=self.sidebar(),
                                     sidebar_position=Gtk.PackType.END, min_sidebar_width=330,
                                     max_sidebar_width=350)
        self.toasts.set_child(split)
        header = Adw.HeaderBar()
        self.undo = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Urungkan (Ctrl+Z)")
        self.undo.connect("clicked", self.on_undo)
        header.pack_start(self.undo)
        show = Gtk.Button(label="Lihat launcher")
        show.connect("clicked", self.on_show)
        header.pack_end(show)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(header)
        view.add_top_bar(self.banner)
        view.add_bottom_bar(self.apply_bar())
        self.set_content(view)

        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        for accel, act in (("<Control>z", self.on_undo), ("Escape", self.on_escape)):
            keys.add_shortcut(Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string(accel),
                Gtk.CallbackAction.new(lambda *_, a=act: a() is not False)))
        self.add_controller(keys)
        self.connect("close-request", self.on_close)
        self.connect("notify::is-active", lambda *_: self.is_active() and self.reload())
        # Ukuran layarnya baru diketahui setelah jendela tampil.
        self.connect("map", lambda *_: self.get_surface().connect("enter-monitor", lambda *_: self.on_monitor()))
        self.reload()

    # --- Data --------------------------------------------------------------
    def reload(self):
        """Ikuti perubahan dari launcher sendiri, asal tidak ada yang sedang diubah di sini."""
        if self.saved is not None and (self.dirty() or self.waiting or self.dragged):
            return
        layout = Layout.current()
        if self.saved is not None and layout == self.saved:
            self.refresh()
            return
        self.saved, self.layout = layout, layout.copy()
        self.info = {a: tata.read_app(a) for a in layout.apps()}
        self.history.clear()
        self.reset_view()
        self.refresh()

    def reset_view(self):
        self.folder, self.selected = None, []

    def dirty(self):
        return self.layout != self.saved or bool(self.draft.staged)

    def tweak(self, name):
        return self.draft.tweaks()[f"Launcher/{name}"]

    def shown(self, apps):
        hidden = set(self.tweak("Hidden"))
        return [a for a in apps if a not in hidden]

    def visible_rows(self):
        if self.folder:
            return self.shown(self.folder.apps)
        return [r for r in self.layout.rows if self.shown(r.apps if isinstance(r, Folder) else [r])]

    def title_of(self, row):
        return row.name if isinstance(row, Folder) else self.info[row].name

    def edit(self, fn, *args):
        """Satu perubahan tata letak yang bisa diurungkan."""
        before = self.layout.copy()
        result = fn(*args)
        if self.tweak("AutoSort"):
            self.layout.sort("name", self.info)
        if self.folder and not any(f is self.folder for f in self.layout.folders()):
            self.folder = None
        self.selected = []
        if self.layout != before:
            self.history.append(before)
        self.refresh()
        return result

    def on_undo(self, *_):
        if not self.history:
            return
        self.layout = self.history.pop()
        self.reset_view()
        self.refresh()

    def set_tweak(self, name, value):
        if self.loading:
            return
        self.draft.set_tweak(f"Launcher/{name}", value)
        self.refresh()

    # --- Editor --------------------------------------------------------------
    def editor(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12,
                      margin_start=16, margin_end=16, valign=Gtk.Align.CENTER)
        self.folder_bar = Gtk.Box(spacing=8)
        back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Kembali ke semua aplikasi (Esc)")
        back.connect("clicked", self.on_escape)
        self.folder_name = Gtk.Entry(width_chars=28)
        self.folder_name.update_property([Gtk.AccessibleProperty.LABEL], ["Nama folder"])
        self.folder_name.connect("changed", self.on_rename)
        self.folder_name.connect("activate", self.on_escape)
        self.folder_bar.append(back)
        self.folder_bar.append(self.folder_name)
        box.append(self.folder_bar)
        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, css_classes=["layar"],
                               halign=Gtk.Align.CENTER)
        box.append(self.pages)

        nav = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.page_label = Gtk.Label(css_classes=["dim-label"])
        self.arrows = []
        for icon, tip, step in (("go-previous-symbolic", "Halaman sebelumnya", -1),
                                ("go-next-symbolic", "Halaman berikutnya", 1)):
            arrow = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["circular"])
            arrow.connect("clicked", lambda _, s=step: self.turn(s))
            hover = Gtk.DropControllerMotion()  # menahan seretan di sini membalik halaman
            hover.connect("enter", lambda *_a, s=step: self.start_flip(s))
            hover.connect("leave", lambda *_: self.stop_flip())
            arrow.add_controller(hover)
            self.arrows.append(arrow)
        for child in (self.arrows[0], self.page_label, self.arrows[1]):
            nav.append(child)
        box.append(nav)

        self.hint = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        box.append(self.hint)
        self.actions = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.count = Gtk.Label()
        self.actions.append(self.count)

        def button(label, act):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _: act())
            self.actions.append(b)
            return b
        self.b_open = button("Buka folder", lambda: self.open_folder(self.selected[0]))
        self.b_group = button("Jadikan folder", self.on_group)
        self.b_group.add_css_class("suggested-action")
        self.b_out = button("Keluarkan dari folder",
                            lambda: self.edit(self.layout.take_out, self.folder, self.selected))
        self.b_ungroup = button("Bubarkan folder", self.on_ungroup)
        self.move_menu = Gtk.Popover()
        self.b_move = Gtk.MenuButton(label="Pindahkan ke", popover=self.move_menu)
        self.actions.append(self.b_move)
        button("Sembunyikan", self.on_hide)
        button("Batal pilih", self.on_escape)
        box.append(self.actions)
        # Tinggi tetap, supaya layar kecil tidak bergeser saat memilih.
        same = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.VERTICAL)
        same.add_widget(self.hint)
        same.add_widget(self.b_group)
        return Gtk.ScrolledWindow(child=box, hexpand=True)

    def screen(self):
        surface = self.get_surface()
        monitor = surface and self.get_display().get_monitor_at_surface(surface)
        area = monitor and monitor.get_geometry()
        return (area.width, area.height) if area and area.width else (1440, 900)

    def on_monitor(self):
        if self.screen() != self.drawn_for and not self.dragged:
            self.refresh()

    def fill_pages(self):
        self.drawn_for = self.screen()
        while child := self.pages.get_first_child():
            self.pages.remove(child)
        columns, rows, cw, ch, icon = launcher_grid(
            *self.screen(), self.tweak("Columns"), self.tweak("Rows"), self.tweak("IconScale"))
        k = WIDTH / (cw * columns)
        size, icon = (int(cw * k), max(30, int(ch * k))), max(12, int(icon * k))
        icon = min(icon, size[1] - 16)
        self.columns, self.per_page = columns, columns * rows
        items = self.visible_rows()
        self.page_total = max(1, -(-len(items) // self.per_page))
        self.page = min(self.page, self.page_total - 1)
        for p in range(self.page_total):
            grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True)
            grid.start, grid.cells = p * self.per_page, []
            for i in range(self.per_page):
                index = grid.start + i
                if index < len(items):
                    cell = Cell(self, items[index], size, icon)
                    grid.cells.append(cell)
                else:
                    cell = Gtk.Box()
                    cell.set_size_request(*size)
                grid.attach(cell, i % columns, i // columns, 1, 1)
            drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
            drop.connect("motion", self.on_drag_motion, grid)
            drop.connect("leave", lambda _, g=grid: self.unmark(g))
            drop.connect("drop", self.on_drop, grid)
            grid.add_controller(drop)
            self.pages.add_named(grid, str(p))
        self.show_page()

    def show_page(self):
        self.pages.set_visible_child_name(str(self.page))
        self.page_label.set_label(f"Halaman {self.page + 1} dari {self.page_total}")
        self.arrows[0].set_sensitive(self.page > 0)
        self.arrows[1].set_sensitive(self.page < self.page_total - 1)

    def turn(self, step):
        self.page = max(0, min(self.page + step, self.page_total - 1))
        self.show_page()

    def start_flip(self, step):
        self.stop_flip()

        def flip():
            self.turn(step)
            return GLib.SOURCE_CONTINUE
        self.flip = GLib.timeout_add(550, flip)

    def stop_flip(self):
        if self.flip:
            GLib.source_remove(self.flip)
            self.flip = 0

    def on_toggled(self, cell):
        rest = [r for r in self.selected if not (r is cell.row or (isinstance(r, str) and r == cell.row))]
        self.selected = rest + ([cell.row] if cell.get_active() else [])
        self.refresh_actions()

    def on_escape(self, *_):
        if self.selected:
            self.selected = []
        elif self.folder:
            self.folder = None
        else:
            return False
        self.refresh()
        return True

    def open_folder(self, folder):
        self.folder, self.selected, self.page = folder, [], 0
        self.refresh()
        return GLib.SOURCE_REMOVE

    def on_rename(self, entry):
        name = entry.get_text().strip()
        if self.loading or not self.folder or not name or name == self.folder.name:
            return
        # Satu langkah urungan per pembukaan folder, bukan per huruf.
        if self.renaming is not self.folder:
            self.renaming = self.folder
            self.history.append(self.layout.copy())
        self.folder.name = name
        if self.tweak("AutoSort"):
            self.layout.sort("name", self.info)
        self.refresh_bars()

    # --- Seret ---------------------------------------------------------------
    def on_drag(self, _source, _x, _y, cell):
        if self.tweak("AutoSort") and self.folder:
            return None
        picked = any(cell.row is s or (isinstance(s, str) and s == cell.row) for s in self.selected)
        self.dragged = list(self.selected) if picked else [cell.row]
        return Gdk.ContentProvider.new_for_value("penata")

    def target(self, grid, x, y):
        """(sel, zona) di bawah kursor; tanpa sel berarti ke paling belakang."""
        w, h = grid.get_width(), grid.get_height()
        columns, rows = self.columns, self.per_page // self.columns
        column = min(max(x / w * columns, 0), columns - .001)
        index = int(min(max(y / h * rows, 0), rows - .001)) * columns + int(column)
        if index >= len(grid.cells):
            return None, "sesudah"
        cell, part = grid.cells[index], column % 1
        joins = (not self.folder and not any(isinstance(r, Folder) for r in self.dragged)
                 and cell.row not in self.dragged)
        if joins and (.25 < part < .75 or self.tweak("AutoSort")):
            return cell, "gabung"
        return cell, "sebelum" if part < .5 else "sesudah"

    def unmark(self, grid):
        for cell in grid.cells:
            cell.mark(None)

    def on_drag_motion(self, _drop, x, y, grid):
        self.unmark(grid)
        cell, zone = self.target(grid, x, y)
        if cell and (zone == "gabung" or not self.tweak("AutoSort")):
            cell.mark(zone)
        return Gdk.DragAction.MOVE

    def on_drop(self, _drop, _value, x, y, grid):
        self.stop_flip()
        cell, zone = self.target(grid, x, y)
        self.unmark(grid)
        rows, self.dragged = self.dragged, []
        if not rows:
            return False
        # Setelah seretannya selesai: sel asalnya ikut dibangun ulang.
        GLib.idle_add(lambda: self.place(rows, cell.row if cell else None, zone) and False)
        return True

    def place(self, rows, target, zone):
        if zone == "gabung":
            if isinstance(target, Folder):
                self.edit(self.layout.group, rows, target)
            else:
                self.edit(lambda: self.layout.group(rows, target, self.guess_name([target, *rows])))
            return
        if self.tweak("AutoSort"):
            self.toast("Urutan abjad otomatis sedang aktif")
            return
        inside = self.folder.apps if self.folder else self.layout.rows
        index = len(inside)
        if target is not None:
            index = next(i for i, r in enumerate(inside)
                         if r is target or (isinstance(r, str) and r == target)) + (zone == "sesudah")
        if self.folder:
            self.edit(self.layout.move_inside, self.folder, rows, index)
        else:
            self.edit(self.layout.move, rows, index)

    # --- Tindakan pada pilihan -----------------------------------------------
    def guess_name(self, rows):
        names = {self.info[a].category for r in rows for a in (r.apps if isinstance(r, Folder) else [r])}
        return names.pop() if len(names) == 1 and tata.OTHER not in names else "Folder"

    def on_group(self):
        folder = self.edit(lambda: self.layout.group(self.selected, name=self.guess_name(self.selected)))
        self.open_folder(folder)
        self.folder_name.grab_focus()

    def on_ungroup(self):
        folders = [r for r in self.selected if isinstance(r, Folder)]
        self.edit(lambda: [self.layout.ungroup(f) for f in folders])

    def on_hide(self):
        apps = [a for r in self.selected for a in (r.apps if isinstance(r, Folder) else [r])]
        self.selected = []
        self.set_tweak("Hidden", tuple(dict.fromkeys((*self.tweak("Hidden"), *apps))))

    def fill_move_menu(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        def add(label, act):
            b = Gtk.Button(css_classes=["flat"], child=Gtk.Label(label=label, xalign=0))
            b.connect("clicked", lambda _: (self.move_menu.popdown(), act()))
            box.append(b)
        rows = list(self.selected)
        if not self.folder and not any(isinstance(r, Folder) for r in rows):
            for f in self.layout.folders():
                add(f"Folder “{f.name}”", lambda f=f: self.edit(self.layout.group, rows, f))
        if not self.tweak("AutoSort"):
            for p in range(self.page_total):
                if self.page_total > 1:
                    add(f"Halaman {p + 1}", lambda p=p: self.to_page(rows, p))
            add("Paling depan", lambda: self.place(rows, self.visible_rows()[0], "sebelum"))
            add("Paling belakang", lambda: self.place(rows, None, "sesudah"))
        self.move_menu.set_child(Gtk.ScrolledWindow(child=box, propagate_natural_height=True,
                                                    max_content_height=320, propagate_natural_width=True))
        self.b_move.set_visible(box.get_first_child() is not None)

    def to_page(self, rows, page):
        """Jadi yang pertama di halaman itu."""
        rest = [r for r in self.visible_rows() if not any(r is s or (isinstance(s, str) and r == s) for s in rows)]
        start = page * self.per_page
        self.page = page
        self.place(rows, rest[start] if start < len(rest) else None,
                   "sebelum" if start < len(rest) else "sesudah")

    # --- Bilah samping ---------------------------------------------------------
    def sidebar(self):
        page = Adw.PreferencesPage()

        def group(title, *rows, description=None):
            g = Adw.PreferencesGroup(title=title, description=description)
            for r in rows:
                g.add(r)
            page.add(g)
            return g

        def count(title, name):
            values = [0, *range(2, be.TWEAKS[f"Launcher/{name}"][1][1] + 1)]
            row = Adw.ComboRow(title=title, model=Gtk.StringList.new(["Otomatis", *map(str, values[1:])]))
            row.connect("notify::selected", lambda r, _: self.set_tweak(name, values[r.get_selected()]))
            self.sync.append(lambda: row.set_selected(values.index(v) if (v := self.tweak(name)) in values else 0))
            return row

        def action(title, subtitle, label, act):
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
            button.connect("clicked", lambda _: act())
            button.update_property([Gtk.AccessibleProperty.LABEL], [f"{label}: {title}"])
            row.add_suffix(button)
            return row
        self.sync = []
        size = Adw.SpinRow.new_with_range(50, 150, 5)
        size.set_title("Ukuran ikon (%)")
        size.connect("notify::value", lambda r, _: self.set_tweak("IconScale", round(r.get_value()) / 100))
        self.sync.append(lambda: size.set_value(round(self.tweak("IconScale") * 100)))
        group("Grid", count("Kolom", "Columns"), count("Baris", "Rows"), size)

        auto = Adw.SwitchRow(title="Selalu urut abjad", subtitle="Aplikasi baru langsung masuk ke tempatnya")
        auto.connect("notify::active", self.on_auto_sort)
        self.sync.append(lambda: auto.set_active(self.tweak("AutoSort")))
        sorts = [action(title, what, "Susun", lambda m=mode: self.on_sort(m)) for mode, title, what in SORTS]
        self.sync.append(lambda: [r.set_sensitive(not self.tweak("AutoSort")) for r in sorts])
        group("Susun otomatis", auto, *sorts)

        ungroup = action("Bubarkan semua folder", "", "Bubarkan", lambda: self.edit(self.layout.ungroup_all))
        self.sync.append(lambda: ungroup.set_sensitive(bool(self.layout.folders())))
        group("Folder", action("Folder per kategori", "Internet, Kantor, Grafis, dan lainnya", "Buat",
                               self.on_auto_folder), ungroup)

        self.hidden_rows = []
        self.hidden_group = group("Disembunyikan", description="Tetap terpasang, hanya tidak tampil di launcher.")
        self.original = action("Tata letak awal", "Sebelum Penata Launcher pertama dipakai", "Muat", self.on_original)
        group("Cadangan", self.original)
        return page

    def on_auto_sort(self, row, _):
        if self.loading:
            return
        self.set_tweak("AutoSort", row.get_active())
        if row.get_active():
            self.edit(lambda: None)  # edit() yang mengurutkannya

    def on_sort(self, mode):
        self.page = 0
        self.edit(self.layout.sort, mode, self.info, tata.dock_pins())

    def on_auto_folder(self):
        self.folder, self.page = None, 0
        made = self.edit(self.layout.group_by_category, self.info)
        self.toast(f"{made} folder diisi menurut kategori" if made else "Tidak ada lagi yang bisa dikelompokkan")

    def on_original(self):
        original = Layout.read(tata.original_file())
        if original:
            self.folder = None

            def use():
                self.layout = original.fit(self.layout.apps())
            self.edit(use)

    def fill_hidden(self):
        for row in self.hidden_rows:
            self.hidden_group.remove(row)
        self.hidden_rows = []
        for app in self.tweak("Hidden"):
            info = self.info.get(app) or tata.read_app(app)
            row = Adw.ActionRow(title=GLib.markup_escape_text(info.name))
            row.add_prefix(picture(info.icon, 24))
            button = Gtk.Button(label="Tampilkan", valign=Gtk.Align.CENTER)
            button.connect("clicked", lambda _, a=app: self.set_tweak(
                "Hidden", tuple(h for h in self.tweak("Hidden") if h != a)))
            row.add_suffix(button)
            self.hidden_group.add(row)
            self.hidden_rows.append(row)
        self.hidden_group.set_visible(bool(self.hidden_rows))

    # --- Segarkan ----------------------------------------------------------------
    renaming = None

    def refresh(self):
        self.loading = True
        try:
            for fn in self.sync:
                fn()
            self.folder_bar.set_visible(bool(self.folder))
            if self.folder:
                if self.folder_name.get_text().strip() != self.folder.name:
                    self.folder_name.set_text(self.folder.name)
            else:
                self.renaming = None
            self.fill_pages()
            self.fill_hidden()
            self.refresh_actions()
            self.refresh_bars()
        finally:
            self.loading = False

    def refresh_actions(self):
        rows = self.selected
        folders = [r for r in rows if isinstance(r, Folder)]
        self.actions.set_visible(bool(rows))
        self.hint.set_visible(not rows)
        self.hint.set_label(
            "Klik untuk memilih, seret untuk mengubah urutan." if self.folder else
            "Seret ke tengah ikon lain untuk membuat folder. Klik dua kali folder untuk membukanya."
            if self.tweak("AutoSort") else
            "Klik untuk memilih, seret untuk memindahkan. Lepas di tengah ikon lain untuk membuat folder; "
            "klik dua kali folder untuk membukanya.")
        self.count.set_label(f"{len(rows)} dipilih")
        self.b_open.set_visible(len(rows) == 1 and bool(folders))
        self.b_group.set_visible(len(rows) > 1 and not self.folder)
        self.b_out.set_visible(bool(self.folder))
        self.b_ungroup.set_visible(bool(folders))
        if rows:
            self.fill_move_menu()

    def refresh_bars(self):
        self.undo.set_sensitive(bool(self.history))
        dirty = self.dirty()
        self.bar.set_revealed(dirty or bool(self.waiting))
        self.b_apply.set_sensitive(dirty and not self.waiting)
        self.bar_label.set_label("Menerapkan…" if self.waiting else "Ada perubahan yang belum diterapkan")
        self.original.set_sensitive(tata.original_file().exists())
        state = self.live.compositor()
        left = tata.layout_file().exists() and not self.waiting
        self.banner.set_title({
            "aktif": "Tata letak menunggu: keluar lalu masuk lagi ke sesi “Nusantara Tweaks”.",
            "terpasang": "Berlaku di sesi “Nusantara Tweaks”: keluar, lalu pilih sesi itu di layar masuk.",
            "belum": "Compositor Nusantara Tweaks belum terpasang; pasang paket RPM-nya."}[state])
        self.banner.set_button_label("Batalkan titipan" if left else None)
        self.banner.set_revealed(left or state != "aktif")

    def toast(self, text, label=None, act=None):
        toast = Adw.Toast(title=GLib.markup_escape_text(text), timeout=8 if label else 4)
        if label:
            toast.set_button_label(label)
            toast.connect("button-clicked", lambda _: act())
        self.toasts.add_toast(toast)

    # --- Terapkan ------------------------------------------------------------------
    def apply_bar(self):
        self.bar = Gtk.ActionBar(revealed=False)
        self.bar_label = Gtk.Label(xalign=0)
        self.bar.pack_start(self.bar_label)
        self.b_apply = Gtk.Button(label="Terapkan", css_classes=["suggested-action"])
        self.b_apply.connect("clicked", lambda _: self.on_apply())
        discard = Gtk.Button(label="Buang")
        discard.connect("clicked", lambda _: self.on_discard())
        self.bar.pack_end(self.b_apply)
        self.bar.pack_end(discard)
        return self.bar

    def on_discard(self):
        self.draft.discard()
        self.layout = self.saved.copy()
        self.history.clear()
        self.reset_view()
        self.refresh()

    def on_apply(self, done=None):
        previous = self.saved
        try:
            problems = self.draft.apply()
            undo_tweaks = dict(self.draft.previous)
            self.draft.keep()
            changed = self.layout != self.saved
            if changed:
                tata.leave(self.layout, previous)
        except (BackendError, OSError) as e:
            problems, changed = [str(e)], False
        if problems:
            self.toast("Belum diterapkan: " + "; ".join(problems))
            self.refresh()
            return
        self.saved = self.layout.copy()

        def undo():
            self.history.append(self.layout)
            self.layout = previous.fit(self.layout.apps())
            for (_, name), value in undo_tweaks.items():
                self.draft.set_tweak(name, value)
            self.reset_view()
            self.on_apply()

        def finish(taken):
            self.waiting = 0
            if taken:
                self.toast("Sudah diterapkan", "Kembalikan", undo)
            else:
                self.toast("Tersimpan; tata letaknya berlaku di sesi berikutnya")
            self.refresh_bars()
            if done:
                done()
        if not changed:
            finish(True)
            return
        tries = [30]

        def poll():
            tries[0] -= 1
            taken = not tata.layout_file().exists()
            if not taken and tries[0]:
                return GLib.SOURCE_CONTINUE
            finish(taken)
            return GLib.SOURCE_REMOVE
        self.waiting = GLib.timeout_add(100, poll)
        self.refresh_bars()

    def on_cancel_waiting(self, _):
        tata.layout_file().unlink(missing_ok=True)
        self.draft.discard()
        self.saved = None
        self.reload()

    def on_show(self, _):
        try:
            self.live.call("org.bayu.Launcher", "/Launcher", "org.bayu.Launcher", "show")
        except BackendError as e:
            self.toast(f"Launcher tidak bisa dibuka: {e}")

    def on_close(self, *_):
        if not self.dirty():
            return False
        dialog = Adw.AlertDialog(heading="Terapkan perubahan?", body="Ada perubahan yang belum diterapkan.",
                                 default_response="apply", close_response="cancel")
        for name, label in (("cancel", "Batal"), ("discard", "Buang"), ("apply", "Terapkan")):
            dialog.add_response(name, label)
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_response_appearance("apply", Adw.ResponseAppearance.SUGGESTED)

        def answered(_, response):
            if response == "discard":
                self.on_discard()
                self.close()
            elif response == "apply":
                self.on_apply(self.close)
        dialog.connect("response", answered)
        dialog.present(self)
        return True


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            css = Gtk.CssProvider()
            css.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            if Layout.saved().rows:
                win = Window(self, Backend())
            else:
                win = Adw.ApplicationWindow(application=self, title=TITLE, default_width=480, default_height=360)
                view = Adw.ToolbarView(content=Adw.StatusPage(
                    icon_name="dialog-warning-symbolic", title="Launcher Bayu tidak ditemukan",
                    description="Buka launcher Bayu sekali, lalu jalankan lagi Penata Launcher."))
                view.add_top_bar(Adw.HeaderBar())
                win.set_content(view)
        win.present()


def main():
    p = argparse.ArgumentParser(prog="penata-launcher", description=__doc__)
    p.add_argument("--status", action="store_true", help="tampilkan tata letak sekarang")
    p.add_argument("--susun", choices=["abjad", "kategori", "terbaru", "dock"], help="susun ikon")
    p.add_argument("--folder-otomatis", action="store_true", help="buat folder menurut kategori")
    p.add_argument("--kembalikan", action="store_true", help="kembali ke tata letak awal")
    args = p.parse_args()
    if not any(vars(args).values()):
        return App().run([])
    before = Layout.current()
    layout = before.copy()
    info = {a: tata.read_app(a) for a in layout.apps()}
    if args.kembalikan:
        original = Layout.read(tata.original_file())
        if not original:
            print("Belum ada tata letak awal yang dicadangkan.", file=sys.stderr)
            return 1
        layout = original.fit(layout.apps())
    if args.folder_otomatis:
        layout.group_by_category(info)
    if args.susun:
        layout.sort({"abjad": "name", "kategori": "category", "terbaru": "newest", "dock": "dock"}[args.susun],
                    info, tata.dock_pins())
    if layout != before:
        tata.leave(layout, before)
        print("Sudah diterapkan." if tata.wait_taken() else
              "Tersimpan; berlaku saat sesi “Nusantara Tweaks” dimulai.")
    if args.status:
        for row in layout.rows:
            print(f"[{row.name}] " + ", ".join(info[a].name for a in row.apps)
                  if isinstance(row, Folder) else info[row].name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
