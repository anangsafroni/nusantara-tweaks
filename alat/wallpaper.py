#!/usr/bin/python3
"""Wallpaper dinamis (pagi, siang, sore, malam): pita kaca di atas langit. wallpaper.py FOLDER"""
import math
import os
import sys

import cairo
import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

W, H = 2880, 1800
# langit (atas, tengah, bawah), lalu warna pita dari belakang ke depan
WAKTU = {
    "morning": (("#5b8fd8", "#f3b9a6", "#ffe1b8"), ("#7fa8ee", "#b79cec", "#f59ab0", "#ffb98a", "#ffd9a0")),
    "day": (("#0f62d6", "#4aa9f5", "#c4ecff"), ("#0b55cf", "#1f7fee", "#36a6fa", "#66cbff", "#b2ecff")),
    "evening": (("#2b2a78", "#c4508a", "#ffab62"), ("#3f3aa8", "#7d3fb4", "#c8478f", "#f2695f", "#ffa45a")),
    "night": (("#03071c", "#0b1d52", "#1b4a94"), ("#0a1c5c", "#12338c", "#1b51b8", "#2a76d6", "#4aa6ee")),
}


def rgb(c):
    return [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def tepi(i, sisi, x):
    """Tinggi tepi atas (0) atau bawah (1) pita ke-i."""
    t = x / W
    dasar = .30 + .105 * i + .16 * math.sin(2.5 * t + .75 * i + .4) - .20 * t
    tebal = .20 + .10 * math.sin(3.3 * t + 1.1 * i)
    return H * (dasar + sisi * tebal)


def gambar(langit, pita):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, H)
    for p, w in zip((0, .55, 1), langit):
        g.add_color_stop_rgb(p, *rgb(w))
    c.set_source(g)
    c.paint()
    for i, warna in enumerate(pita):
        r = rgb(warna)

        def jejak(sisi, mundur=False, geser=0):
            xs = range(-60, W + 61, 12)
            for x in (reversed(xs) if mundur else xs):
                c.line_to(x, tepi(i, sisi, x) + geser)
        for k in range(22):  # bayangan lembut di bawah pita
            c.new_path()
            jejak(1)
            c.set_source_rgba(0, 0, .12, .011)
            c.set_line_width(6 + k * 8)
            c.stroke()
        c.new_path()
        jejak(0)
        jejak(1, True)
        c.close_path()
        c.save()
        c.clip()
        g = cairo.LinearGradient(0, H * (.05 + .1 * i), W * .35, H * (.75 + .08 * i))
        g.add_color_stop_rgba(0, *[min(1, v + .25) for v in r], .88)
        g.add_color_stop_rgba(.5, *r, .72)
        g.add_color_stop_rgba(1, *[v ** 1.35 * .97 for v in r], .92)
        c.set_source(g)
        c.paint()
        for k in range(26):  # tepi atas menangkap cahaya, seperti kaca tebal
            c.new_path()
            jejak(0)
            c.set_source_rgba(1, 1, 1, .016)
            c.set_line_width(2 + k * 6)
            c.stroke()
        c.new_path()
        jejak(0, geser=2)
        c.set_source_rgba(1, 1, 1, .5)
        c.set_line_width(2.5)
        c.stroke()
        c.new_path()
        jejak(1, geser=-2)
        c.set_source_rgba(1, 1, 1, .16)
        c.stroke()
        c.restore()
    return s


def main(folder):
    os.makedirs(folder, exist_ok=True)
    for nama, (langit, pita) in WAKTU.items():
        s = gambar(langit, pita)
        s.flush()
        d, lompat = bytes(s.get_data()), s.get_stride()
        rgbx = bytearray(W * H * 3)
        rgbx[0::3], rgbx[1::3], rgbx[2::3] = d[2::4], d[1::4], d[0::4]
        assert lompat == W * 4
        p = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(rgbx)), GdkPixbuf.Colorspace.RGB, False, 8, W, H, W * 3)
        p.savev(os.path.join(folder, nama + ".jpg"), "jpeg", ["quality"], ["94"])


if __name__ == "__main__":
    main(sys.argv[1])
