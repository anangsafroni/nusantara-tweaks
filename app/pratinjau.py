"""Pratinjau kecil efek jendela, digambar dengan Cairo.

Rumus lengkungnya sama dengan bendIntoDock() di compositor/efek.patch.
"""
import math

from gi.repository import Gtk

BANDS = 48
LENGTH = {"default": 320, "genie": 520, "suck": 420, "fade": 220, "none": 1}
OPEN_LENGTH = {"default": 360, "zoom": 360, "slide": 360, "fade": 360, "none": 1}
PAUSE = 650


def ease(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


def bend(effect, w, s, phase):
    """Pita [(y0, kiri0, kanan0, y1, kiri1, kanan1, v)]; w dan s = (x, y, lebar, tinggi)."""
    suck = effect == "suck"
    side = ease(phase / (.3 if suck else .45))
    near = mix(w[1] + w[3], s[1] + s[3], ease(phase / (.55 if suck else .7)))
    far = mix(w[1], s[1], ease((phase - (.25 if suck else .2)) / (.75 if suck else .8)))

    def across(y):
        t = min(max((y - w[1]) / max(1, s[1] - w[1]), 0), 1)
        t = 1 - (1 - t) ** 2.2 if suck else ease(t)
        t = max(t * side, ease((phase - .7) / .3))
        return mix(w[0], s[0], t), mix(w[0] + w[2], s[0] + s[2], t)
    edges = [(y, *across(y)) for y in (mix(far, near, i / BANDS) for i in range(BANDS + 1))]
    return [(*edges[i], *edges[i + 1], i / BANDS) for i in range(BANDS)]


class Preview(Gtk.DrawingArea):
    """Mengulang minimize → kembali, atau tutup → buka, selama terlihat."""

    def __init__(self, kind):
        super().__init__(content_height=190, hexpand=True, css_classes=["card"],
                         overflow=Gtk.Overflow.HIDDEN)
        self.kind, self.effect, self.speed, self.start = kind, "default", 1.0, None
        self.set_draw_func(self.draw)
        self.phase = 0
        self.add_tick_callback(self.tick)

    def show_effect(self, effect, speed):
        if (effect, speed) != (self.effect, self.speed):
            self.effect, self.speed, self.start = effect, speed, None

    def tick(self, _, clock):
        now = clock.get_frame_time() / 1000
        if self.start is None:
            self.start = now
        lengths = LENGTH if self.kind == "minimize" else OPEN_LENGTH
        length = lengths[self.effect] / self.speed
        t = (now - self.start) % (2 * (PAUSE + length))
        if t < PAUSE:
            phase = 0
        elif t < PAUSE + length:
            phase = (t - PAUSE) / length
        elif t < 2 * PAUSE + length:
            phase = 1
        else:
            phase = 1 - (t - 2 * PAUSE - length) / length
        if phase != self.phase:
            self.phase = phase
            self.queue_draw()
        return True

    def draw(self, _, cr, width, height):
        cr.set_source_rgb(.13, .19, .33)
        cr.paint()
        w = (width / 2 - 95, 18, 190, 112)
        s = (width / 2 + 46, height - 27, 22, 17)
        self.rounded(cr, width / 2 - 80, height - 32, 160, 27, 8)
        cr.set_source_rgba(1, 1, 1, .22)
        cr.fill()
        for i in range(5):
            self.rounded(cr, width / 2 - 72 + i * 23, height - 28, 18, 18, 5)
            cr.set_source_rgba(*((.95, .45, .35), (.35, .7, .95), (.45, .8, .45), (.95, .75, .3),
                                 (.7, .5, .9))[i], .95)
            cr.fill()
        p, effect = self.phase, self.effect
        if self.kind == "minimize":
            if effect in ("genie", "suck"):
                bands = bend(effect, w, s, p)
                title = [b for b in bands if b[6] < .15]
                for part, color in ((bands, (.96, .97, .98)), (title, (.80, .82, .86))):
                    cr.move_to(part[0][1], part[0][0])
                    for band in part:
                        cr.line_to(band[4], band[3])
                    for band in reversed(part):
                        cr.line_to(band[5], band[3])
                    cr.line_to(part[0][2], part[0][0])
                    cr.close_path()
                    cr.set_source_rgb(*color)
                    cr.fill()
            elif p >= 1:
                self.window(cr, s, 1)
            elif effect == "fade":
                self.window(cr, self.scaled(w, 1 - .1 * p), 1 - p)
            else:
                e = ease(p)
                self.window(cr, tuple(mix(a, b, e) for a, b in zip(w, s)), 1)
        elif p < 1:
            e = 1 - (1 - p) ** 3
            if effect == "slide":
                rect = (w[0], w[1] + 30 * e, w[2], w[3])
            else:
                rect = self.scaled(w, 1 - {"default": .06, "zoom": .4}.get(effect, 0) * e)
            self.window(cr, rect, 1 - e)

    @staticmethod
    def scaled(r, k):
        return r[0] + r[2] * (1 - k) / 2, r[1] + r[3] * (1 - k) / 2, r[2] * k, r[3] * k

    @staticmethod
    def rounded(cr, x, y, w, h, r):
        r = min(r, w / 2, h / 2)
        cr.new_sub_path()
        for i, (cx, cy) in enumerate(((x + w - r, y + r), (x + w - r, y + h - r),
                                      (x + r, y + h - r), (x + r, y + r))):
            cr.arc(cx, cy, r, (i - 1) * math.pi / 2, i * math.pi / 2)
        cr.close_path()

    def window(self, cr, rect, alpha):
        x, y, w, h = rect
        cr.save()
        self.rounded(cr, x, y, w, h, 8 * min(1, w / 190))
        cr.clip()
        cr.set_source_rgba(.96, .97, .98, alpha)
        cr.paint()
        cr.set_source_rgba(.80, .82, .86, alpha)
        cr.rectangle(x, y, w, h * .15)
        cr.fill()
        cr.restore()


def launcher_grid(width, height, columns, rows, scale):
    """Kolom, baris, dan sisi ikon; rumusnya LauncherMetrics::compute() di compositor.
    Tepi yang dipakai Dock dikira-kira 86 px, jadi pilihan otomatis bisa beda satu baris."""
    clamp = lambda lo, hi, v: max(lo, min(hi, round(v)))
    gw = width - 2 * clamp(16, 96, width * .035)
    search = round(clamp(12, 22, height * .017) * 2.3)
    gh = (height - 86 - 2 * clamp(16, 64, height * .035) - search
          - 2 * clamp(10, 48, height * .025) - clamp(9, 14, height * .0115))
    pick = lambda v, steps, last: next((n for limit, n in steps if v < limit), last)
    auto_columns = pick(gw, ((720, 4), (1100, 5), (1500, 6), (2000, 7), (2800, 8)), 9)
    auto_rows = pick(gh, ((420, 2), (620, 3), (880, 4), (1440, 5)), 6)
    columns = min(columns or auto_columns, max(1, int(gw * .86 / 64)))
    rows = min(rows or auto_rows, max(1, gh // 64))
    cw, ch = max(64, int(gw * .86 / columns)), max(64, gh // rows)
    label = round(clamp(11, 18, cw * .073) * 1.3)
    icon = max(32, min(192, round(cw * .48), int((ch - label) / 1.5)))
    if scale != 1:
        icon = min(max(round(icon * scale), 24), max(24, min(cw - 8, int((ch - label) / 1.15))))
    return columns, rows, cw, ch, icon


class GridPreview(Gtk.DrawingArea):
    """Layar kecil berisi grid launcher."""

    def __init__(self):
        super().__init__(content_height=230, hexpand=True, css_classes=["card"],
                         overflow=Gtk.Overflow.HIDDEN)
        self.values = (0, 0, 1.0)
        self.set_draw_func(self.draw)

    def screen(self):
        native = self.get_native()
        surface = native and native.get_surface()
        monitor = surface and self.get_display().get_monitor_at_surface(surface)
        if not monitor:
            return 1440, 900
        area = monitor.get_geometry()
        return area.width, area.height

    def show_grid(self, columns, rows, scale):
        self.values = (columns, rows, scale)
        self.queue_draw()

    def draw(self, _, cr, width, height):
        sw, sh = self.screen()
        columns, rows, cw, ch, icon = launcher_grid(sw, sh, *self.values)
        k = min((width - 24) / sw, (height - 24) / sh)
        cr.translate((width - sw * k) / 2, (height - sh * k) / 2)
        cr.scale(k, k)
        Preview.rounded(cr, 0, 0, sw, sh, 24)
        cr.set_source_rgb(.17, .22, .33)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, .25)
        Preview.rounded(cr, sw / 2 - sw * .11, sh * .04, sw * .22, sh * .04, sh * .02)
        cr.fill()
        left, top = (sw - cw * columns) / 2, sh * .11 + (sh * .79 - 86 - ch * rows) / 2 + 20
        colors = ((.36, .62, .98), (.98, .62, .34), (.42, .78, .50), (.80, .50, .86), (.95, .45, .50))
        for i in range(columns * rows):
            x = left + i % columns * cw + (cw - icon) / 2
            y = top + i // columns * ch + (ch - icon * 1.25) / 2
            Preview.rounded(cr, x, y, icon, icon, icon * .24)
            cr.set_source_rgb(*colors[i * 7 % 5])
            cr.fill()
            cr.set_source_rgba(1, 1, 1, .55)
            Preview.rounded(cr, x + icon * .1, y + icon * 1.12, icon * .8, max(6, icon * .1), 5)
            cr.fill()
