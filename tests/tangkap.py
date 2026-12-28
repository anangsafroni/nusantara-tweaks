"""Buka jendela aslinya, klik Terapkan, dan simpan gambar tiap halaman ke $HASIL."""
import ctypes
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, "/usr/share/nusantara-tahoe/app")
import cairo
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk
import inti
import jendela

out, app = Path(os.environ["HASIL"]), Adw.Application(application_id="id.igos.NusantaraTahoe")


def shot(win, name):
    w, h = win.get_width(), win.get_height()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    gtk = ctypes.CDLL("libgtk-4.so.1")
    gtk.gtk_snapshot_to_node.argtypes, gtk.gtk_snapshot_to_node.restype = [ctypes.c_void_p], ctypes.c_void_p
    gtk.gsk_render_node_draw.argtypes = [ctypes.c_void_p] * 2
    context = ctypes.c_void_p.from_address(id(cr) + object.__basicsize__).value
    gtk.gsk_render_node_draw(gtk.gtk_snapshot_to_node(hash(snap)), context)
    surface.write_to_png(str(out / f"{name}.png"))
    print(name, w, h, flush=True)


def mulai():
    w = app.get_active_window()
    langkah = [lambda: shot(w, "0-beranda"), lambda: w.beranda.pakai.emit("clicked")] + [lambda: None] * 12
    langkah += [lambda: print("status:", w.inti.status(), flush=True), lambda: shot(w, "0-diterapkan")]
    n = 0
    while (b := w.daftar.get_row_at_index(n)):
        langkah += [lambda b=b: w.daftar.select_row(b), lambda: None, lambda b=b, n=n: shot(w, f"{n + 1:02}-{b.halaman[2]}")]
        n += 1
    langkah += [lambda: w.daftar.select_row(w.daftar.get_row_at_index(0)),
                lambda: w.beranda.jalankan(w.inti.langkah_kembali(), "ok")] + [lambda: None] * 10
    langkah += [lambda: print("sesudah kembali:", w.inti.ada_cadangan(), w.efek.backend.staged, flush=True), w.close]

    def step():
        if not langkah:
            app.quit()
            return False
        try:
            langkah.pop(0)()
        except Exception:
            traceback.print_exc()
            os._exit(1)
        return True
    GLib.timeout_add(300, step)


app.connect("activate", lambda a: jendela.Jendela(a, inti.Inti()).present())
GLib.timeout_add(1500, mulai)
app.run([])
