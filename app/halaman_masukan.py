"""Halaman keyboard, touchpad, dan daftar pintasan."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from masukan import EXTRAS, BackendError, device_info  # noqa: E402

# Bawaan mode Command Bayu 0.3.37.
CHEATSHEET = [
    ("Aplikasi & jendela", [
        ("⌘ C  /  ⌘ V  /  ⌘ X", "Salin, tempel, potong (juga di terminal)"),
        ("⌘ Tab", "Ganti jendela"), ("⌘ Q", "Keluar dari aplikasi"),
        ("⌘ H  /  Option ⌘ H", "Sembunyikan aplikasi / aplikasi lain"),
        ("⌘ M", "Kecilkan jendela"), ("Ctrl ⌘ F", "Layar penuh"),
        ("Ctrl ⌘ ← / →", "Tempel jendela ke kiri / kanan"),
        ("Ctrl ⌘ Q", "Kunci layar")]),
    ("Desktop", [
        ("Ctrl ↑  atau  F3", "Ringkasan jendela (Mission Control)"),
        ("Ctrl ⌘ 1 … 8", "Langsung ke desktop 1–8"),
        ("Ctrl ⌘ V", "Riwayat papan klip")]),
    ("Tangkapan layar", [
        ("⇧ ⌘ 3", "Seluruh layar"), ("⇧ ⌘ 4", "Sebagian layar"),
        ("⇧ ⌘ 5", "Alat tangkap & rekam layar")]),
    ("Gestur touchpad (bawaan Bayu, selalu aktif)", [
        ("Geser 3 jari ke atas / bawah", "Buka / tutup ringkasan jendela"),
        ("Geser 3 jari ke kiri / kanan", "Pindah desktop")]),
]


class PanelMasukan(Adw.Bin):
    def __init__(self, backend):
        super().__init__()
        self.backend = backend
        self.loading = False
        self.refreshers = []
        self.pending = {}

        self.stack = Adw.ViewStack()
        for name, title, icon, build in (
                ("input", "Gaya Mac", "computer-symbolic", self.home_page),
                ("keyboard", "Keyboard", "input-keyboard-symbolic", self.keyboard_page),
                ("touchpad", "Touchpad", "input-touchpad-symbolic", self.touchpad_page),
                ("keys", "Pintasan", "view-list-symbolic", self.cheatsheet_page)):
            self.stack.add_titled_with_icon(build(), name, title, icon)

        self.toasts = Adw.ToastOverlay(child=self.stack)
        self.set_child(self.toasts)

        # Perubahan dari Pengaturan Bayu langsung tampil di sini juga.
        self.refresh_id = 0
        self.subscriptions = [backend.bus.signal_subscribe(
            f"org.bayu.{s}", None, None, f"/org/bayu/{s}", None,
            Gio.DBusSignalFlags.NONE, lambda *_: self.queue_refresh())
            for s in ("Keyboard1", "Touchpad1", "Shortcuts1")]
        self.refresh()

    def on_close(self, *_):
        for prop, (source, commit) in list(self.pending.items()):
            GLib.source_remove(source)
            commit()
        for s in self.subscriptions:
            self.backend.bus.signal_unsubscribe(s)
        self.subscriptions = []
        return False

    # --- Pembantu --------------------------------------------------------
    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=5))

    def queue_refresh(self):
        if not self.refresh_id:
            self.refresh_id = GLib.timeout_add(80, self._refresh_now)

    def _refresh_now(self):
        self.refresh_id = 0
        self.refresh()
        return GLib.SOURCE_REMOVE

    def refresh(self):
        self.loading = True
        try:
            for fn in self.refreshers:
                fn()
        except BackendError as e:
            self.toast(f"Tidak bisa membaca pengaturan: {e}")
        finally:
            self.loading = False

    def change(self, fn, *args):
        if self.loading:
            return
        try:
            fn(*args)
        except BackendError as e:
            self.toast(str(e))
        self.queue_refresh()

    def switch(self, title, subtitle, read, write, sensitive=None):
        row = Adw.SwitchRow(title=title, subtitle=subtitle)
        row.connect("notify::active", lambda r, _: self.change(write, r.get_active()))

        def refresh():
            row.set_active(read())
            if sensitive:
                row.set_sensitive(sensitive())
        self.refreshers.append(refresh)
        return row

    def prop_switch(self, title, subtitle, service, prop, invert=False):
        b = self.backend
        return self.switch(title, subtitle,
                           lambda: b.get(service, prop) != invert,
                           lambda on: b.set(service, prop, on != invert))

    def slider(self, title, subtitle, service, prop, lo, hi, step, ends, invert=False):
        """invert: geser ke kanan = nilai lebih kecil (jeda pendek = cepat)."""
        b, integer = self.backend, isinstance(step, int)
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_inverted(invert)
        scale.set_draw_value(False)
        scale.set_size_request(190, -1)
        scale.set_valign(Gtk.Align.CENTER)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [title])
        box = Gtk.Box(spacing=6)
        for child in (Gtk.Label(label=ends[0], css_classes=["dim-label", "caption"]), scale,
                      Gtk.Label(label=ends[1], css_classes=["dim-label", "caption"])):
            box.append(child)
        row.add_suffix(box)

        def commit():
            self.pending.pop(prop, None)
            v = scale.get_value()
            self.change(b.set, service, prop, round(v) if integer else v)
            return GLib.SOURCE_REMOVE

        def moved(_):
            if self.loading:
                return
            if prop in self.pending:
                GLib.source_remove(self.pending[prop][0])
            self.pending[prop] = (GLib.timeout_add(150, commit), commit)

        def refresh():
            if prop not in self.pending:  # jangan lawan geseran pengguna
                scale.set_value(b.get(service, prop))
        scale.connect("value-changed", moved)
        self.refreshers.append(refresh)
        return row

    @staticmethod
    def group(title, rows, description=None):
        g = Adw.PreferencesGroup(title=GLib.markup_escape_text(title))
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
    def home_page(self):
        b = self.backend
        status = Adw.ActionRow(title="Gaya Mac")
        icon = Gtk.Image(pixel_size=24)
        status.add_prefix(icon)
        apply_btn = Gtk.Button(label="Terapkan", valign=Gtk.Align.CENTER,
                               css_classes=["suggested-action", "pill"])
        apply_btn.connect("clicked", self.on_apply)
        status.add_suffix(apply_btn)

        restore = Adw.ActionRow(title="Kembalikan seperti semula",
                                subtitle="Ke pengaturan sebelum aplikasi ini pertama kali dipakai")
        restore_btn = Gtk.Button(label="Kembalikan", valign=Gtk.Align.CENTER)
        restore_btn.connect("clicked", self.on_restore)
        restore.add_suffix(restore_btn)

        warning = Adw.ActionRow(
            title="Touchpad mati saat mouse tersambung",
            subtitle="Di macOS touchpad tetap hidup. “Terapkan” memperbaikinya.")
        warning.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic",
                                     css_classes=["warning"]))

        def refresh():
            on = b.is_mac()
            status.set_subtitle("Aktif — keyboard dan touchpad mengikuti kebiasaan macOS" if on
                                else "Belum aktif sepenuhnya. Satu klik untuk mengatur semuanya.")
            icon.set_from_icon_name("object-select-symbolic" if on
                                    else "dialog-information-symbolic")
            apply_btn.set_visible(not on)
            restore.set_sensitive(b.has_backup())
            warning.set_visible(b.get("Touchpad1", "disableWithMouse"))
        self.refreshers.append(refresh)

        info = []
        for k, v in device_info().items():
            info.append(Adw.ActionRow(title=GLib.markup_escape_text(k),
                                      subtitle=GLib.markup_escape_text(v),
                                      css_classes=["property"]))
        return self.page(self.group("Keyboard dan touchpad", [status, warning, restore]),
                         self.group("Perangkat ini", info))

    def keyboard_page(self):
        b = self.backend
        command = self.switch(
            "Tombol ⌘ Command seperti di Mac",
            "⌘C menyalin, ⌘Tab ganti jendela, ⌘Q keluar. Option tetap di sebelahnya.",
            b.mac_keys, b.set_mac_keys)
        extras = [self.switch(title, keys, lambda k=key: b.extra_active(k),
                              lambda on, k=key: b.set_extra(k, on), b.mac_keys)
                  for key, (title, keys, _) in EXTRAS.items()]
        return self.page(
            self.group("Tata letak", [command]),
            self.group("Pintasan tambahan", extras,
                       "Pintasan macOS yang belum ada di Bayu. Butuh tombol Command aktif."),
            self.group("Pengulangan tombol", [
                self.prop_switch("Ulangi tombol yang ditahan", "", "Keyboard1", "repeatEnabled"),
                self.slider("Jeda sebelum mengulang", "", "Keyboard1", "repeatDelay",
                            150, 1000, 10, ("Lama", "Singkat"), invert=True),
                self.slider("Kecepatan mengulang", "", "Keyboard1", "repeatInterval",
                            15, 120, 1, ("Lambat", "Cepat"), invert=True)]))

    def touchpad_page(self):
        sw = self.prop_switch
        t = "Touchpad1"
        return self.page(
            self.group("Gulir", [
                sw("Gulir alami", "Isi halaman mengikuti arah jari, seperti di Mac",
                   t, "naturalScroll"),
                self.slider("Kecepatan gulir", "", t, "scrollSpeed",
                            *SCROLL_RANGE, 0.05, ("Lambat", "Cepat"))]),
            self.group("Pointer & klik", [
                self.slider("Kecepatan pointer", "", t, "pointerAcceleration",
                            -1.0, 1.0, 0.05, ("Lambat", "Cepat")),
                sw("Klik kanan dengan dua jari", "Jika mati: tekan pojok kanan bawah",
                   t, "twoFingerSecondaryClick"),
                sw("Ketuk untuk klik", "", t, "tapToClick"),
                sw("Ketuk lalu seret", "", t, "tapDragging")]),
            self.group("Kapan touchpad aktif", [
                sw("Tetap aktif saat mouse tersambung", "", t, "disableWithMouse", invert=True),
                sw("Abaikan sentuhan saat mengetik", "Mencegah kursor meloncat karena telapak tangan",
                   t, "disableWhileTyping")]))

    def cheatsheet_page(self):
        groups = []
        for title, items in CHEATSHEET:
            rows = []
            for keys, what in items:
                row = Adw.ActionRow(title=GLib.markup_escape_text(what))
                row.add_suffix(Gtk.Label(label=keys, css_classes=["dim-label"]))
                rows.append(row)
            groups.append(self.group(title, rows))
        groups[0].set_description("Berlaku saat tombol Command aktif.")
        return self.page(*groups)

    # --- Tindakan --------------------------------------------------------
    def report(self, problems, ok):
        self.queue_refresh()
        if not problems:
            self.toast(ok)
            return
        dialog = Adw.AlertDialog(heading="Sebagian tidak berhasil", body="\n".join(problems))
        dialog.add_response("ok", "Tutup")
        dialog.present(self)

    def run(self, fn, ok):
        try:
            problems = fn()
        except (BackendError, OSError) as e:
            problems = [str(e)]
        self.report(problems, ok)

    def on_apply(self, _):
        self.run(self.backend.apply_mac, "Gaya Mac aktif. Coba ⌘C dan geser tiga jari.")

    def on_restore(self, _):
        self.run(self.backend.restore, "Pengaturan semula sudah dikembalikan")


SCROLL_RANGE = (0.1, 2.0)  # batas yang diterima Bayu
