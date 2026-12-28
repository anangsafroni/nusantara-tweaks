#!/usr/bin/python3
"""Ikon aplikasi Nusantara Tweaks. ikon_aplikasi.py BERKAS.svg"""
import sys

from ikon import BADAN, aplikasi, gradien

PITA = [("a", "#1f7fee", "#0b55cf", "M4 70C34 44 62 92 124 54V124H4Z"),
        ("c", "#66cbff", "#1f8ff0", "M4 88C40 62 70 108 124 72V124H4Z"),
        ("d", "#d9f5ff", "#66cbff", "M4 106C44 82 80 122 124 92V124H4Z")]
defs = f'<clipPath id="r"><path d="{BADAN}"/></clipPath>' + "".join(gradien(i, x, y) for i, x, y, _ in PITA)
isi = '<g clip-path="url(#r)"><circle cx="86" cy="40" r="13" fill="#fff" fill-opacity=".92"/>' + "".join(
    f'<path d="{d}" fill="url(#{i})" fill-opacity=".9"/><path d="{d}" fill="none" stroke="#fff" stroke-opacity=".55" '
    'stroke-width="1.4"/>' for i, _, _, d in PITA) + "</g>"
with open(sys.argv[1], "w") as f:
    f.write(aplikasi("#4a5bd8", "#8fd3ff", isi, defs))
