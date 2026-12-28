#!/usr/bin/python3
"""Menggambar tema ikon paket ini di FOLDER_ICONS, yang sudah berisi MacTahoe.

NusantaraMac: ikon inti bergaya kaca buatan sendiri, sisanya dari MacTahoe lalu Bayu.
NusantaraTahoe: MacTahoe apa adanya; ikon kaca hanya mengisi yang tidak ada di sana.

    ikon.py FOLDER_ICONS
"""
import math
import os
import sys


def lengkung(cx, cy, r, n=5.0, langkah=72):
    """Kotak bersudut menerus (superelips)."""
    titik = []
    for i in range(langkah):
        t = 2 * math.pi * i / langkah
        c, s = math.cos(t), math.sin(t)
        titik.append("%.2f %.2f" % (cx + r * math.copysign(abs(c) ** (2 / n), c),
                                    cy + r * math.copysign(abs(s) ** (2 / n), s)))
    return "M" + "L".join(titik) + "Z"


BADAN = lengkung(64, 63, 54)
KILAP = ('<linearGradient id="k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".5"/>'
         '<stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>')


def gradien(id_, atas, bawah, a1=1, a2=1):
    return (f'<linearGradient id="{id_}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{atas}" '
            f'stop-opacity="{a1}"/><stop offset="1" stop-color="{bawah}" stop-opacity="{a2}"/></linearGradient>')


def svg(isi, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs>{defs}</defs>{isi}</svg>\n')


def aplikasi(atas, bawah, isi, defs=""):
    d = (gradien("b", atas, bawah) + KILAP + gradien("t", "#fff", "#fff", .85, .18)
         + gradien("g", "#fff", "#fff", 1, .80) + defs)
    bayang = "".join(f'<path d="{lengkung(64, 65 + i * .7, 54 + i * .5)}" fill="#000" fill-opacity=".045"/>'
                     for i in range(5))
    return svg(f'{bayang}<path d="{BADAN}" fill="url(#b)"/>'
               f'<path d="{BADAN}" fill="url(#k)" fill-opacity=".45"/>{isi}'
               f'<path d="{lengkung(64, 63, 53.1)}" fill="none" stroke="url(#t)" stroke-width="1.6"/>', d)


def garis(d, w=7, warna="url(#g)", o=1):
    return (f'<path d="{d}" fill="none" stroke="{warna}" stroke-width="{w}" stroke-opacity="{o}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


def kotak(x, y, w, h, r, warna="url(#g)", o=1):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{warna}" fill-opacity="{o}"/>'


def bulat(x, y, r, warna="url(#g)", o=1):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{warna}" fill-opacity="{o}"/>'


def roda():
    titik, gigi = [], 10
    for i in range(gigi):
        for geser, r in ((-.29, 27), (-.19, 35), (.19, 35), (.29, 27)):
            a = 2 * math.pi * (i + geser) / gigi
            titik.append("%.2f %.2f" % (64 + r * math.sin(a), 63 - r * math.cos(a)))
    lubang = "M64 48a15 15 0 1 0 .01 0Z"
    return (f'<path d="M{"L".join(titik)}Z{lubang}" fill="url(#g)" fill-rule="evenodd" '
            f'stroke="#fff" stroke-width="2.5" stroke-linejoin="round" stroke-opacity=".9"/>' + bulat(64, 63, 6.5))


def folder(tanda=""):
    d = (gradien("a", "#2f9df4", "#1477dc") + gradien("d", "#8fd3ff", "#3aa2f5", .96, .96)
         + gradien("t", "#fff", "#fff", .9, .1) + gradien("p", "#fff", "#e4f2ff"))
    return svg('<path d="M12 36q0-12 12-12h22q5 0 8.500 3.500l5 5q3 3 7.500 3h37q12 0 12 12v44q0 12-12 12H24q-12 0-12-12Z" '
               'fill="url(#a)"/>' + kotak(22, 40, 84, 40, 6, "url(#p)", .95)
               + '<path d="M10 60q0-12 12-12h84q12 0 12 12v35q0 13-13 13H23q-13 0-13-13Z" fill="url(#d)"/>'
               '<path d="M11 60q0-11 11-11h84q11 0 11 11" fill="none" stroke="url(#t)" stroke-width="1.6"/>' + tanda, d)


def tanda(d, w=5):
    return garis(d, w, "#0c5fb8", .62)


def sampah(isi):
    d = (gradien("w", "#ffffff", "#c9d3de", .80, .72) + gradien("t", "#fff", "#8d9aa8", 1, .7)
         + gradien("p", "#ffffff", "#dfe6ee"))
    kertas = ('<path d="M38 34l16-14 15 9 14-10 10 16v14H36Z" fill="url(#p)" stroke="#aab5c1" stroke-width="1.5" '
              'stroke-linejoin="round"/>' + garis("M54 20l4 14M69 29l-3 10M83 19l-3 16", 1.5, "#aab5c1")) if isi else ""
    rusuk = "".join(garis(f"M{x} 46L{64 + (x - 64) * .84:.1f} 106", 2, "#7f8c9a", .38) for x in (44, 54, 64, 74, 84))
    return svg('<ellipse cx="64" cy="115" rx="32" ry="4" fill="#000" fill-opacity=".14"/>' + kertas
               + '<path d="M28 36h72l-8 70q-1 9-10 9H46q-9 0-10-9Z" fill="url(#w)" stroke="url(#t)" stroke-width="1.6"/>'
               + rusuk + kotak(24, 31, 80, 9, 4.5, "url(#w)") + kotak(24, 31, 80, 9, 4.5, "#fff", .55), d)


kisi = "".join(bulat(40 + 24 * i, 39 + 24 * j, 8.5, w) for (i, j), w in zip(
    [(i, j) for j in range(3) for i in range(3)],
    ["#ff5f57", "#ff9f0a", "#ffd60a", "#30d158", "#64d2ff", "#0a84ff", "#5e5ce6", "#bf5af2", "#ff375f"]))

APLIKASI = {
    # Berkas: laci dengan folder kaca, bukan wajah Finder.
    ("file-system-manager", "system-file-manager"): aplikasi(
        "#5cc3ff", "#0a6be0", '<path d="M30 48q0-8 8-8h15q4 0 6.500 2.500l3 3q2 2 5 2h22q8 0 8 8v27q0 8-8 8H38q-8 0-8-8Z" '
        'fill="#fff" fill-opacity=".45"/>' + kotak(26, 57, 76, 35, 9) + kotak(54, 71, 20, 6, 3, "#1b7fe8", .55)),
    ("system-software-install", "gnome-software", "org.gnome.Software"): aplikasi(
        "#35c8ff", "#1560ea", garis("M48 52v-5a16 16 0 0 1 32 0v5", 6)
        + '<path d="M36 52h56l5 35q1 9-8 9H39q-9 0-8-9Z" fill="url(#g)"/>'
        + garis("M64 62v20M55 74l9 9 9-9", 6, "#1c74ec")),
    ("utilities-terminal", "org.gnome.Terminal"): aplikasi(
        "#4a4d55", "#111216", garis("M36 46l17 16-17 16", 8) + garis("M62 80h28", 8, "#30d158")),
    ("preferences-system", "org.gnome.Settings"): aplikasi("#b9bec7", "#6a707b", roda()),
    ("utilities-system-monitor", "org.gnome.SystemMonitor"): aplikasi(
        "#2e3340", "#0c0f17", garis("M24 66h16l8-24 13 46 11-34 7 12h25", 6, "#32d74b")),
    ("office-calendar", "org.gnome.Calendar"): aplikasi(
        "#ffffff", "#e9ebf0", f'<path d="M12 45.500V46h104v-.5C115 18 108 9 64 9S13 18 12 45.500Z" fill="#ff453a"/>'
        + kotak(38, 24, 8, 8, 4, "#fff") + kotak(82, 24, 8, 8, 4, "#fff")
        + "".join(bulat(37 + 18 * i, 61 + 16 * j, 4.6, "#ff453a" if (i, j) == (2, 1) else "#3a3d45",
                        1 if (i, j) == (2, 1) else .75) for j in range(3) for i in range(4) if (i, j) != (3, 2))),
    ("accessories-text-editor", "org.gnome.TextEditor"): aplikasi(
        "#ffffff", "#e6e9ef", "".join(garis(f"M32 {y}h{w}", 5, "#b3bac6") for y, w in ((40, 60), (55, 48), (70, 34), (85, 22)))
        + '<path d="M58 88l4-15 31-31q4-4 9 1t1 9L72 84Z" fill="#ff9f0a"/>'
        '<path d="M58 88l4-15 10 11Z" fill="#3a3d45"/>'),
    ("accessories-screenshot", "org.gnome.Screenshot"): aplikasi(
        "#8f7bff", "#4a35d8", garis("M34 50v-9q0-7 7-7h9M78 34h9q7 0 7 7v9M94 76v9q0 7-7 7h-9M50 92h-9q-7 0-7-7v-9", 6)
        + bulat(64, 63, 15) + bulat(64, 63, 9, "#5b46e2", .8)),
    ("help-about", "help-browser"): aplikasi(
        "#ffb340", "#f2650a", garis("M50 51a14 14 0 1 1 20 13q-6 3-6 10", 8) + bulat(64, 90, 5.5)),
    ("accessories-calculator", "org.gnome.Calculator"): aplikasi(
        "#5a5e68", "#1c1e24", kotak(36, 28, 56, 17, 5, "#fff", .9) + "".join(
            bulat(43 + 21 * i, 59 + 17 * j, 6.500, "#ff9f0a" if i == 2 else "#fff", 1 if i == 2 else .8)
            for j in range(3) for i in range(3))),
    ("view-app-grid",): aplikasi("#ffffff", "#e4e8f0", kisi),
    ("preferences-desktop-effects", "org.gnome.tweaks", "preferences-desktop-theme"): aplikasi(
        "#ff6fae", "#8a3ffc", "".join(garis(f"M34 {y}h60", 5, "#fff", .5) + bulat(x, y, 8.5)
                                    for y, x in ((44, 80), (63, 48), (82, 70)))),
    ("input-keyboard", "preferences-desktop-keyboard"): aplikasi(
        "#d9dde5", "#8f96a3", kotak(26, 42, 76, 43, 9) + "".join(
            kotak(33 + 13 * i, 49 + 11 * j, 9, 7, 2, "#5a6170", .8) for j in range(2) for i in range(5))
        + kotak(46, 72, 36, 7, 2, "#5a6170", .8)),
    ("blueman", "preferences-bluetooth"): aplikasi(
        "#4aa8ff", "#0a4fe0", garis("M46 46l36 34-18 16V30l18 16-36 34", 6.5)),
}
TEMPAT = {
    ("folder", "inode-directory", "folder-open"): folder(),
    ("folder-documents",): folder(tanda("M52 66h24M52 77h24M52 88h15")),
    ("folder-download", "folder-downloads"): folder(tanda("M64 63v26M53 79l11 11 11-11")),
    ("folder-pictures", "folder-image", "folder-images"): folder(tanda("M46 90l13-17 9 11 6-7 9 13ZM76 67h.1")),
    ("folder-music", "folder-sound"): folder(tanda("M56 87V67l18-4v20M56 87a4 4 0 1 1-4-4M74 83a4 4 0 1 1-4-4")),
    ("folder-videos", "folder-video"): folder(tanda("M56 65l20 12-20 12Z")),
    ("user-home", "folder-home"): folder(tanda("M48 78l16-14 16 14M53 77v13h22V77")),
    ("user-desktop", "folder-desktop"): folder(tanda("M48 66h32v18H48ZM58 91h12")),
    ("folder-publicshare", "folder-public"): folder(tanda("M64 66a5 5 0 1 0 .1 0M52 91q2-10 12-10t12 10")),
    ("folder-templates", "folder-template"): folder(tanda("M50 65h28v9H50ZM50 81h11v9H50ZM69 81h9v9h-9Z", 4)),
    ("user-trash", "trash-empty"): sampah(False),
    ("user-trash-full", "trash-full"): sampah(True),
}


def ada(folder, induk, bagian, nama):
    return any(os.path.exists(os.path.join(folder, t, bagian, "scalable", nama + ".svg")) for t in (induk, "MacTahoe"))


def tulis(folder, tema, nama_tampil, induk, pelengkap=False):
    folder_tema = os.path.join(folder, tema)
    bagian = {"apps": APLIKASI, "places": TEMPAT}
    for bag, isi in bagian.items():
        tujuan = os.path.join(folder_tema, bag)
        os.makedirs(tujuan, exist_ok=True)
        for lama in os.listdir(tujuan):
            os.remove(os.path.join(tujuan, lama))
        for semua, gambar in isi.items():
            nama = [n for n in semua if not (pelengkap and ada(folder, induk, bag, n))]
            if not nama:
                continue
            with open(os.path.join(tujuan, nama[0] + ".svg"), "w") as f:
                f.write(gambar)
            for lain in nama[1:]:
                os.symlink(nama[0] + ".svg", os.path.join(tujuan, lain + ".svg"))
    with open(os.path.join(folder_tema, "index.theme"), "w") as f:
        f.write(f"[Icon Theme]\nName={nama_tampil}\nComment=Ikon kaca untuk IGOS Nusantara\n"
                f"Inherits={induk},Bayu,hicolor\nExample=folder\nDirectories=apps,places\n")
        for bag, konteks in (("apps", "Applications"), ("places", "Places")):
            f.write(f"\n[{bag}]\nContext={konteks}\nSize=64\nMinSize=16\nMaxSize=512\nType=Scalable\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for akhiran, ket in (("", ""), ("-dark", " (gelap)")):
        tulis(sys.argv[1], "NusantaraMac" + akhiran, "Nusantara Mac" + ket, "MacTahoe" + akhiran)
        tulis(sys.argv[1], "NusantaraTahoe" + akhiran, "Nusantara Tahoe" + ket, "MacTahoe" + akhiran, pelengkap=True)
