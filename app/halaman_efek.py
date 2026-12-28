"""Halaman efek jendela, launcher, notch, kompositor, Dock, dan desktop."""
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

import efek as be  # noqa: E402
from efek import BackendError, Draft  # noqa: E402
from halaman_lirik import GrupLirik  # noqa: E402
from halaman_cermin import GrupCermin  # noqa: E402
from halaman_notch import GrupCuaca, GrupPintasan, GrupTab  # noqa: E402
from halaman_teleprompter import GrupTeleprompter  # noqa: E402
from pratinjau import GridPreview, Preview  # noqa: E402

TITLE = "Nusantara Tweaks"  # judul jendela utama, dicari saat mencoba efek


class PanelEfek(Adw.Bin):
    def __init__(self, backend):
        super().__init__()
        # Halaman mengubah rancangan ini; desktop baru berubah saat "Terapkan".
        self.live, self.backend, self.loading = backend, Draft(backend), False
        self.refreshers, self.pending = [], {}

        self.stack = Adw.ViewStack()
        for name, title, icon, build in (
                ("effects", "Efek", "view-restore-symbolic", self.effects_page),
                ("launcher", "Launcher", "view-grid-symbolic", self.launcher_page),
                ("notch", "Notch", "go-top-symbolic", self.notch_page),
                ("compositor", "Kompositor", "applications-graphics-symbolic", self.compositor_page),
                ("dock", "Dock", "view-app-grid-symbolic", self.dock_page),
                ("desktop", "Desktop", "video-display-symbolic", self.desktop_page)):
            self.stack.add_titled_with_icon(build(), name, title, icon)
        self.toasts = Adw.ToastOverlay(child=self.stack)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_bottom_bar(self.apply_bar())
        self.set_child(view)
        self.refresh()

    # --- Pembantu --------------------------------------------------------
    def flush(self):
        """Geseran yang masih ditunda ikut dihitung sekarang."""
        for source, commit in list(self.pending.values()):
            GLib.source_remove(source)
            commit()

    def on_close(self, *_):
        self.flush()
        if not self.backend.staged:
            return False
        dialog = Adw.AlertDialog(heading="Terapkan perubahan?",
                                 body="Ada perubahan yang belum diterapkan.",
                                 default_response="apply", close_response="cancel")
        for name, label in (("cancel", "Batal"), ("discard", "Buang"), ("apply", "Terapkan")):
            dialog.add_response(name, label)
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_response_appearance("apply", Adw.ResponseAppearance.SUGGESTED)

        def answered(_, response):
            if response == "discard":
                self.backend.discard()
                self.get_root().close()
            elif response == "apply" and self.on_apply():
                self.get_root().close()
        dialog.connect("response", answered)
        dialog.present(self)
        return True

    def apply_bar(self):
        """Bilah bawah: terapkan rancangan, lalu pertahankan atau kembalikan."""
        d, bar = self.backend, Gtk.ActionBar(revealed=False)
        label = Gtk.Label(xalign=0, wrap=True)
        bar.pack_start(label)

        def button(text, action, *css):
            b = Gtk.Button(label=text, css_classes=list(css))
            b.connect("clicked", lambda _: action())
            return b

        def discard():
            self.flush()
            d.discard()
            self.refresh()

        def keep():
            d.keep()
            self.refresh()
        apply = button("Terapkan", self.on_apply, "suggested-action")
        drop = button("Buang", discard)
        accept = button("Pertahankan", keep, "suggested-action")
        undo = button("Kembalikan", self.on_undo)
        for b in (apply, drop, accept, undo):
            bar.pack_end(b)

        def refresh():
            dirty, trying = bool(d.staged), bool(d.previous)
            if dirty:
                label.set_label(f"{len(d.staged)} perubahan belum diterapkan")
            elif trying:
                label.set_label("Konfigurasi baru sudah diterapkan. Cocok?")
            for b in (apply, drop):
                b.set_visible(dirty)
            for b in (accept, undo):
                b.set_visible(trying and not dirty)
            bar.set_revealed(dirty or trying)
        self.refreshers.append(refresh)
        return bar

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=5))

    def refresh(self):
        self.loading, problem = True, None
        for fn in self.refreshers:
            try:
                fn()
            except BackendError as e:
                problem = e
        self.loading = False
        if problem:
            self.toast(f"Sebagian setelan tidak terbaca: {problem}")

    def change(self, fn, *args):
        if self.loading:
            return
        try:
            fn(*args)
        except (BackendError, OSError) as e:
            self.toast(str(e))
        self.refresh()

    def switch(self, title, subtitle, key):
        read, write = self.backend.get, self.backend.set
        if key in be.TWEAKS:
            read, write = lambda k: self.backend.tweaks()[k], self.backend.set_tweak
        row = Adw.SwitchRow(title=title, subtitle=subtitle)
        row.connect("notify::active", lambda r, _: self.change(write, key, r.get_active()))
        self.refreshers.append(lambda: row.set_active(read(key)))
        return row

    def tweak_slider(self, title, key, step, ends, marks=(), subtitle=""):
        kind = type(be.TWEAK_DEFAULTS[key])
        row = self.slider(title, key, lambda: self.backend.tweaks()[key],
                          lambda v: self.backend.set_tweak(key, kind(v)), *be.TWEAKS[key][1], step, ends, marks)
        row.set_subtitle(subtitle)
        return row

    def combo(self, title, labels, read, write):
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new(labels))
        row.connect("notify::selected", lambda r, _: self.change(write, r.get_selected()))
        self.refreshers.append(lambda: row.set_selected(read()))
        return row

    def slider(self, title, name, read, write, lo, hi, step, ends, marks=()):
        row = Adw.ActionRow(title=title)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_draw_value(False)
        scale.set_size_request(230, -1)
        scale.set_valign(Gtk.Align.CENTER)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [title])
        for m in marks:
            scale.add_mark(m, Gtk.PositionType.BOTTOM, None)
        box = Gtk.Box(spacing=6)
        for child in (Gtk.Label(label=ends[0], css_classes=["dim-label", "caption"]), scale,
                      Gtk.Label(label=ends[1], css_classes=["dim-label", "caption"])):
            box.append(child)
        row.add_suffix(box)

        def commit():
            self.pending.pop(name, None)
            value = scale.get_value()
            self.change(write, round(value) if isinstance(step, int) else round(value, 3))
            return GLib.SOURCE_REMOVE

        def moved(_):
            if self.loading:
                return
            if name in self.pending:
                GLib.source_remove(self.pending[name][0])
            self.pending[name] = (GLib.timeout_add(150, commit), commit)

        def refresh():
            if name not in self.pending:  # jangan lawan geseran pengguna
                scale.set_value(read())
        scale.connect("value-changed", moved)
        self.refreshers.append(refresh)
        return row

    @staticmethod
    def group(title, rows, description=None):
        g = Adw.PreferencesGroup(title=title)
        if description:
            g.set_description(description)
        for r in rows:
            g.add(r)
        return g

    @staticmethod
    def page(*groups):
        p = Adw.PreferencesPage()
        for g in groups:
            p.add(g)
        return p

    # --- Halaman ---------------------------------------------------------
    def effect_group(self, title, key, kind, choices):
        b, preview = self.backend, Preview(kind)
        group = self.group("", [])
        first = None
        for name, label, what in choices:
            row = Adw.ActionRow(title=label, subtitle=what)
            check = Gtk.CheckButton(group=first, valign=Gtk.Align.CENTER)
            first = first or check
            row.add_prefix(check)
            row.set_activatable_widget(check)
            check.connect("toggled", lambda c, n=name:
                          c.get_active() and self.change(b.set_effect, key, n))
            self.refreshers.append(lambda c=check, n=name:
                                   b.effects()[key] == n and c.set_active(True))
            group.add(row)

        def refresh():
            values = b.effects()
            preview.show_effect(values[key], values["Speed"])
        self.refreshers.append(refresh)
        return self.group(title, [preview]), group

    def status_row(self, test=None):
        """Apakah pilihan di halaman ini berlaku di sesi yang sekarang."""
        b, status = self.live, Adw.ActionRow()
        icon = Gtk.Image(pixel_size=24)
        status.add_prefix(icon)
        if test:
            status.add_suffix(test)

        def refresh():
            state = b.compositor()
            title, subtitle, image = {
                "aktif": ("Aktif", "Pilihan di bawah berlaku begitu “Terapkan” ditekan.", "object-select-symbolic"),
                "terpasang": ("Tinggal masuk lewat sesi “Nusantara Tweaks”",
                              "Keluar, lalu pilih “Nusantara Tweaks” di layar masuk. "
                              "Pilihan yang diterapkan akan berlaku di sana.", "dialog-information-symbolic"),
                "belum": ("Compositor Nusantara Tweaks belum terpasang",
                          "Pasang paket RPM nusantara-tweaks. "
                          "Pilihan di bawah baru berlaku setelah itu.", "dialog-warning-symbolic")}[state]
            status.set_title(title)
            status.set_subtitle(subtitle)
            icon.set_from_icon_name(image)
            if test:
                test.set_visible(state == "aktif")
        self.refreshers.append(refresh)
        return status

    def effects_page(self):
        b = self.backend
        test = Gtk.Button(label="Coba di jendela ini", valign=Gtk.Align.CENTER,
                          css_classes=["suggested-action"])
        test.connect("clicked", self.on_test)
        self.refreshers.append(lambda: test.set_label(
            "Terapkan dan coba" if b.staged else "Coba di jendela ini"))
        status = self.status_row(test)

        speed = self.slider("Kecepatan animasi", "speed", lambda: b.effects()["Speed"],
                            lambda v: b.set_effect("Speed", float(v)), *be.SPEED, 0.05,
                            ("Lambat", "Cepat"), marks=(1,))

        def hint():
            values = b.effects()
            still = values["Minimize"] == values["Open"] == "none"
            speed.set_subtitle("Tidak terlihat pada jendela: kedua efek di bawah “Tanpa efek”" if still else "")
        self.refreshers.append(hint)
        return self.page(self.group("", [status, speed]),
                         *self.effect_group("Saat jendela dikecilkan", "Minimize", "minimize", be.MINIMIZE),
                         *self.effect_group("Saat jendela dibuka dan ditutup", "Open", "open", be.OPEN))

    def logo_row(self, title, key, original):
        """Pemilih logo: galeri siap pakai, berkas sendiri, atau bawaan."""
        b, row = self.backend, Adw.ActionRow(title=title)
        image = Gtk.Image(pixel_size=40)
        row.add_prefix(image)
        flow = Gtk.FlowBox(max_children_per_line=6, min_children_per_line=6,
                           selection_mode=Gtk.SelectionMode.NONE)
        popover = Gtk.Popover(child=Gtk.ScrolledWindow(
            child=flow, hscrollbar_policy=Gtk.PolicyType.NEVER, width_request=360, height_request=300))

        def use(path):
            popover.popdown()
            self.change(b.set_logo, key, path)
        for name, path in be.ready_logos():
            button = Gtk.Button(child=Gtk.Image(file=str(path), pixel_size=40), tooltip_text=name,
                                css_classes=["flat"])
            button.update_property([Gtk.AccessibleProperty.LABEL], [name])
            button.connect("clicked", lambda _, p=path: use(p))
            flow.append(button)

        def chosen(dialog, result):
            try:
                file = dialog.open_finish(result)
            except GLib.Error:  # dibatalkan
                return
            use(file.get_path())

        def browse(_):
            pictures = Gtk.FileFilter(name="Gambar")
            for mime in ("image/svg+xml", "image/png", "image/jpeg", "image/webp"):
                pictures.add_mime_type(mime)
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(pictures)
            Gtk.FileDialog(title=title, filters=filters).open(self.get_root(), None, chosen)
        reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Pakai bawaan", css_classes=["flat"])
        reset.connect("clicked", lambda _: self.change(b.set_tweak, key, ""))
        file = Gtk.Button(label="Berkas…")
        file.connect("clicked", browse)
        for widget in (reset, Gtk.MenuButton(label="Galeri", popover=popover), file):
            widget.set_valign(Gtk.Align.CENTER)
            row.add_suffix(widget)

        def refresh():
            path = b.tweaks()[key]
            image.set_from_file(path or original)
            row.set_subtitle("Pilihan sendiri" if path else "Bawaan Bayu")
            reset.set_visible(bool(path))
        self.refreshers.append(refresh)
        return row

    def launcher_page(self):
        b, preview = self.backend, GridPreview()

        def count(title, key):
            limits = be.TWEAKS[key][1]
            values = [0, *range(2, limits[1] + 1)]
            return self.combo(title, ["Otomatis", *map(str, values[1:])],
                              lambda: values.index(v) if (v := b.tweaks()[key]) in values else 0,
                              lambda i: b.set_tweak(key, values[i]))

        def refresh():
            t = b.tweaks()
            preview.show_grid(t["Launcher/Columns"], t["Launcher/Rows"], t["Launcher/IconScale"])
        self.refreshers.append(refresh)
        arrange = Adw.ActionRow(title="Penata Launcher",
                                subtitle="Urutan ikon, folder, dan aplikasi yang disembunyikan")
        button = Gtk.Button(label="Buka", valign=Gtk.Align.CENTER)
        button.connect("clicked", self.on_arrange)
        arrange.add_suffix(button)
        round_logo = self.switch("Potong bulat", "Untuk logo sendiri di bilah atas", "Logo/BarRound")
        self.refreshers.append(lambda: round_logo.set_sensitive(bool(b.tweaks()["Logo/Bar"])))
        return self.page(
            self.group("", [self.status_row()]),
            self.group("Logo", [
                self.logo_row("Logo di bilah atas", "Logo/Bar",
                              "/usr/share/icons/hicolor/scalable/apps/ign.svg"),
                round_logo,
                self.logo_row("Ikon launcher di Dock", "Logo/Launcher",
                              "/usr/share/bayu-compositor/shell/launcher.svg")]),
            self.group("Urutan dan folder", [arrange]),
            self.group("Grid launcher", [preview]),
            self.group("", [
                count("Kolom", "Launcher/Columns"), count("Baris", "Launcher/Rows"),
                self.tweak_slider("Ukuran ikon", "Launcher/IconScale", 0.05, ("Kecil", "Besar"), (1,))]))

    def notch_page(self):
        b = self.backend
        shapes = be.TWEAKS["Notch/Shape"][1]
        rows = [self.tweak_slider("Lebar", "Notch/Width", 10, ("Sempit", "Lebar"), (180,)),
                self.switch("Buka saat disentuh kursor", "Jika mati, notch dibuka dengan klik", "Notch/Hover")]
        whatsapp = self.switch("Pesan WhatsApp", "Tetap lewat notch walau notifikasi lain memakai banner", "Notch/Messages")
        shown = [self.switch("Musik", "Sampul, judul, dan tombol putar", "Notch/Music"),
                 self.switch("Baterai", "Saat pengisi daya dipasang, dan saat tersisa 20% atau 10%",
                             "Notch/Battery"),
                 self.switch("Indikator sistem", "Volume, kecerahan, Fokus, kunci layar, dan AirPlay. Jika mati, "
                             "tampilan bawaan Bayu yang dipakai", "Notch/System"),
                 self.switch("Semua notifikasi", "Dari aplikasi apa pun, bergantian bila banyak. Jika mati, tampil sebagai "
                             "banner di pojok", "Notch/Notifications"),
                 whatsapp,
                 self.switch("Cari pengeras suara AirPlay", "Yang ada di jaringan ini muncul di tab Suara",
                             "Notch/AirPlay")]
        terminal = self.group("Terminal", [self.tweak_slider("Ukuran huruf", "Notch/TerminalSize", 1, ("Kecil", "Besar"), (12,))],
                              "Klik di dalamnya untuk mengetik. ⌘C dan ⌘V, atau Ctrl+Shift+C dan Ctrl+Shift+V, untuk menyalin "
                              "dan menempel. Yang sedang berjalan tetap berjalan saat notch ditutup.")
        parts = [GrupTab(self), GrupCermin(self), GrupTeleprompter(self), GrupCuaca(self), terminal, GrupPintasan(self)]
        lyrics = GrupLirik(self)

        def refresh():
            terminal.set_visible("terminal" in b.tweaks()["Notch/Tabs"])
            for row in rows + shown + parts:
                row.set_sensitive(b.tweaks()["Notch/Shape"] != "none")
            whatsapp.set_sensitive(b.tweaks()["Notch/Shape"] != "none" and not b.tweaks()["Notch/Notifications"])
            lyrics.set_sensitive(b.tweaks()["Notch/Shape"] != "none" and b.tweaks()["Notch/Music"])
        self.refreshers.append(refresh)
        return self.page(
            self.group("", [self.status_row()]),
            self.group("Bentuk", [
                self.combo("Notch di tengah atas", ["Tidak ada", "Notch (menempel di tepi)", "Pulau (pil lepas)"],
                           lambda: shapes.index(b.tweaks()["Notch/Shape"]),
                           lambda i: b.set_tweak("Notch/Shape", shapes[i])), *rows]),
            *parts,
            self.group("Yang ditampilkan", shown,
                       "Timer dan rekaman layar selalu tampil selama berjalan."),
            lyrics)

    def compositor_page(self):
        b = self.backend
        strength = self.tweak_slider("Kekuatan blur", "Compositor/BlurStrength", 0.1, ("Tipis", "Tebal"), (1,),
                                     "Di atas bawaan hanya menebalkan panel kaca")
        bend = self.switch("Pembiasan kaca", "Tepi panel membelokkan gambar di belakangnya",
                           "Compositor/Refraction")

        def refresh():
            blur = b.tweaks()["Compositor/Blur"]
            strength.set_sensitive(blur)
            bend.set_sensitive(blur)
        self.refreshers.append(refresh)
        reset = Adw.ActionRow(title="Efek compositor bawaan")
        button = Gtk.Button(label="Atur ulang", valign=Gtk.Align.CENTER)

        def on_reset(_):
            for key in be.TWEAKS:
                if key.startswith(("Compositor/", "Menu/")):
                    b.set_tweak(key, be.TWEAK_DEFAULTS[key])
        button.connect("clicked", lambda w: self.change(on_reset, w))
        reset.add_suffix(button)
        return self.page(
            self.group("", [self.status_row()]),
            self.group("Blur dan kaca", [
                self.switch("Blur di belakang panel", "Matikan untuk meringankan GPU", "Compositor/Blur"),
                strength, bend]),
            self.group("Menu", [
                self.tweak_slider("Transparansi menu", "Menu/Transparency", 5, ("Pekat", "Bening"), (40,),
                                  "Menu logo, menu aplikasi di bilah atas, dan menu klik kanan Dock")]),
            self.group("Jendela", [
                self.tweak_slider("Bayangan", "Compositor/Shadow", 0.1, ("Tanpa", "Pekat"), (1,)),
                self.tweak_slider("Lengkung sudut", "Compositor/CornerRadius", 1, ("Tajam", "Bulat"), (14,),
                                  "Sebagian aplikasi menggambar sudutnya sendiri")]),
            self.group("", [reset]))

    def dock_page(self):
        b = self.backend

        def pick(title, labels, key):
            return self.combo(title, labels, lambda: b.get(key), lambda i: b.set(key, i))
        return self.page(
            self.group("Tampilan Dock", [
                self.slider("Ukuran ikon", "dock-size", lambda: b.get("dock-size"),
                            lambda v: b.set("dock-size", v), 32, 128, 1, ("Kecil", "Besar")),
                self.slider("Efek kaca", "dock-glass", lambda: b.get("dock-glass"),
                            lambda v: b.set("dock-glass", float(v)), 0.0, 1.0, 0.05,
                            ("Bening", "Pekat")),
                pick("Posisi", ["Kiri", "Bawah", "Kanan"], "dock-side"),
                pick("Sembunyikan Dock", ["Selalu tampil", "Selalu sembunyi", "Saat tertutup jendela"],
                     "dock-visibility")]),
            self.group("Jendela yang dikecilkan", [
                self.switch("Tampilkan gambar kecilnya di Dock",
                            "Jika mati, jendela masuk ke ikon aplikasinya", "dock-minimized")]))

    def desktop_page(self):
        b = self.backend
        actions = [a for a, _ in be.CORNER_ACTIONS]

        def corner(prop, name, title):
            def read():
                action = b.corner(prop)[0]
                return actions.index(action) if action in actions else 0
            return self.combo(title, [label for _, label in be.CORNER_ACTIONS], read,
                              lambda i: b.set_corner(name, actions[i]))
        return self.page(
            self.group("Tampilan", [
                self.switch("Mode gelap", "", "dark"),
                self.switch("Sudut jendela halus", "Lengkung sudut menyatu, seperti di macOS",
                            "smooth-corners")]),
            self.group("Sudut layar", [corner(*c) for c in be.CORNERS],
                       "Yang terjadi saat kursor didorong ke sudut."),
            self.group("Jendela berjajar otomatis", [
                self.switch("Jajarkan jendela di desktop baru", "", "tile"),
                self.slider("Jarak antarjendela", "gap", lambda: b.get("gap"),
                            lambda v: b.set("gap", v), 0, 32, 1, ("Rapat", "Renggang"))]),
            self.group("Bilah atas", [
                self.switch("Persentase baterai", "", "battery"),
                self.switch("Jam 24 jam", "", "clock24"),
                self.switch("Tampilkan detik", "", "seconds")]))

    # --- Tindakan --------------------------------------------------------
    def on_apply(self):
        """Terapkan rancangan ke desktop; True kalau semuanya berhasil."""
        self.flush()
        try:
            problems = self.backend.apply()
        except (BackendError, OSError) as e:
            problems = [str(e)]
        self.refresh()
        if problems:
            self.toast("Sebagian belum diterapkan: " + "; ".join(problems))
        return not problems

    def on_undo(self):
        try:
            problems = self.backend.undo()
        except (BackendError, OSError) as e:
            problems = [str(e)]
        self.refresh()
        self.toast("Sebagian gagal: " + "; ".join(problems) if problems
                   else "Konfigurasi sebelumnya sudah dikembalikan")

    def on_test(self, button):
        b = self.live
        self.flush()
        if self.backend.staged and not self.on_apply():
            return
        try:
            window = b.window_id(TITLE)
            if window is None:
                raise BackendError("jendela ini tidak ditemukan compositor")
            b.window("MinimizeWindow", window)
        except BackendError as e:
            self.toast(f"Tidak bisa mencoba: {e}")
            return
        button.set_sensitive(False)

        def back():
            try:
                b.window("RestoreWindow", window)
            except BackendError as e:
                self.toast(str(e))
            button.set_sensitive(True)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(900 + round(520 / b.effects()["Speed"]), back)

    def on_arrange(self, _):
        try:
            Gio.Subprocess.new([sys.executable, str(be.Path(__file__).resolve().with_name("nusantara_tahoe.py")), "--penata"],
                               Gio.SubprocessFlags.NONE)
        except GLib.Error as e:
            self.toast(f"Penata Launcher tidak bisa dibuka: {e.message}")
