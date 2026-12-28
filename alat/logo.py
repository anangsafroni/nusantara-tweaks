#!/usr/bin/python3
"""Menyamakan ukuran logo bilah atas, dan membuat ikon aplikasi ini. logo.py ASET/logo FOLDER_LOGO"""
import sys
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

SISI, ISI = 256, 236  # kanvas persegi, dan sisi terpanjang gambarnya


def siapkan(sumber, tujuan):
    """Buang tepi kosong lalu taruh di tengah kanvas, supaya kedua logo sama besar."""
    p = GdkPixbuf.Pixbuf.new_from_file(str(sumber)).add_alpha(False, 0, 0, 0)
    data, w, h, baris = p.get_pixels(), p.get_width(), p.get_height(), p.get_rowstride()
    titik = [(x, y) for y in range(h) for x in range(w) if data[y * baris + x * 4 + 3] > 16]
    if not titik:
        raise SystemExit(f"{sumber}: gambarnya kosong")
    x0, x1 = min(x for x, _ in titik), max(x for x, _ in titik) + 1
    y0, y1 = min(y for _, y in titik), max(y for _, y in titik) + 1
    skala = ISI / max(x1 - x0, y1 - y0)
    lw, lh = round((x1 - x0) * skala), round((y1 - y0) * skala)
    isi = p.new_subpixbuf(x0, y0, x1 - x0, y1 - y0).scale_simple(lw, lh, GdkPixbuf.InterpType.BILINEAR)
    kanvas = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, SISI, SISI)
    kanvas.fill(0)
    isi.copy_area(0, 0, lw, lh, kanvas, (SISI - lw) // 2, (SISI - lh) // 2)
    kanvas.savev(str(tujuan), "png", [], [])


if __name__ == "__main__":
    dari, ke = map(Path, sys.argv[1:])
    ke.mkdir(parents=True, exist_ok=True)
    siapkan(dari / "icon_black.png", ke / "hitam.png")
    siapkan(dari / "icon_white.png", ke / "putih.png")
    # Compositor memakai "<nama>-gelap.png" selama teks bilah atasnya hitam.
    siapkan(dari / "icon_black.png", ke / "putih-gelap.png")
