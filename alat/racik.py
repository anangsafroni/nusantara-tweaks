#!/usr/bin/python3
"""Meracik tema suara IGOS Nusantara: semua nada disintesis di sini, tanpa rekaman pihak lain.

    racik.py FOLDER     tulis tema "igos-nusantara" ke FOLDER/igos-nusantara
"""
import array
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

SR = 44100
TAU = 2 * math.pi
# (kelipatan nada dasar, kekuatan, kecepatan padam)
KACA = ((1, 1, 1), (2, .32, 1.7), (3.01, .10, 2.6), (5.4, .045, 5))
BILAH = ((1, 1, 1), (2.756, .22, 3.2), (5.404, .07, 7))        # bilah logam, seperti gender
LEMBUT = ((1, 1, 1), (2, .18, 1.3), (3, .05, 1.8))
NADA = {n: i for i, n in enumerate("C C# D D# E F F# G G# A A# B".split())}


def hz(nama):
    return 440 * 2 ** ((NADA[nama[:-1]] + 12 * int(nama[-1]) - 57) / 12)


class Suara:
    def __init__(self, detik):
        self.n = int(detik * SR)
        self.kiri, self.kanan = [0.0] * self.n, [0.0] * self.n

    def tambah(self, mulai, isi, pan):
        a, l, r = int(mulai * SR), math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
        for i, x in enumerate(isi[:max(0, self.n - a)], a):
            self.kiri[i] += x * l
            self.kanan[i] += x * r

    def nada(self, mulai, f, padam, kuat=1.0, warna=KACA, serang=.004, pan=0.0, ke=None):
        """Nada dengan padam eksponensial; ke = nada tujuan bila meluncur."""
        f = hz(f) if isinstance(f, str) else f
        ke = hz(ke) if isinstance(ke, str) else ke
        n = min(int((serang + padam * 5) * SR), self.n - int(mulai * SR))
        isi = [0.0] * n
        for kali, tinggi, cepat in warna:
            if f * kali > 15000:
                continue
            fase = 0.0
            for i in range(n):
                t = i / SR
                frek = f if ke is None else ke + (f - ke) * math.exp(-t / .05)
                fase += TAU * frek * kali / SR
                naik = .5 - .5 * math.cos(math.pi * t / serang) if t < serang else 1
                isi[i] += math.sin(fase) * tinggi * naik * math.exp(-max(0, t - serang) * cepat / padam)
        self.tambah(mulai, [x * kuat for x in isi], pan)

    def desir(self, mulai, lama, dari, ke, kuat, puncak=.3, pan=0.0, q=1.2, benih=1):
        """Derau yang disaring di sekitar satu frekuensi yang bergerak."""
        acak, n = random.Random(benih), int(lama * SR)
        rendah = pita = 0.0
        isi = []
        for i in range(n):
            u = i / n
            g = 2 * math.sin(math.pi * min(dari * (ke / dari) ** u, 9000) / SR)
            rendah += g * pita
            pita += g * (acak.uniform(-1, 1) - rendah - pita / q)
            sel = (u / puncak) ** 2 if u < puncak else ((1 - u) / (1 - puncak)) ** 2
            isi.append(pita * sel * kuat)
        self.tambah(mulai, isi, pan)

    def gema(self, basah, ruang=.72):
        """Gema ruang kecil (Schroeder), agar tidak terdengar kering."""
        for sisi, geser in ((self.kiri, 0), (self.kanan, 23)):
            jumlah = [0.0] * self.n
            for jeda in (1557, 1617, 1491, 1422):
                jeda += geser
                simpan, redam = [0.0] * jeda, 0.0
                for i in range(self.n):
                    j = i % jeda
                    y = simpan[j]
                    redam = y * .65 + redam * .35
                    simpan[j] = sisi[i] + redam * ruang
                    jumlah[i] += y
            for jeda in (225, 556):
                simpan = [0.0] * jeda
                for i in range(self.n):
                    j = i % jeda
                    y = simpan[j]
                    simpan[j] = jumlah[i] + y * .5
                    jumlah[i] = y - jumlah[i]
            for i in range(self.n):
                sisi[i] += jumlah[i] * basah * .25
        return self

    def simpan(self, berkas, puncak):
        tertinggi = max(max(map(abs, self.kiri)), max(map(abs, self.kanan)))
        kali, ekor = puncak / tertinggi * 32767, min(int(.08 * SR), self.n // 4)
        data = array.array("h")
        for i in range(self.n):
            k = kali * min(1, (self.n - 1 - i) / ekor)
            data.append(int(self.kiri[i] * k))
            data.append(int(self.kanan[i] * k))
        with wave.open(berkas, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(data.tobytes())


def masuk():
    # Akor D mayor yang mekar, disusul empat bilah; pengganti gong pembuka.
    s = Suara(4.2)
    for i, (f, k) in enumerate((("D2", .55), ("A2", .5), ("D3", .5), ("F#3", .36), ("A3", .34), ("E4", .2))):
        s.nada(.01 * i, f, 1.15, k, LEMBUT, .05, (-.5, .5, -.25, .25, -.6, .6)[i])
    for i, f in enumerate(("A4", "D5", "E5", "A5")):
        s.nada(.16 + .11 * i, f, .75, .15, BILAH, .006, -.45 + .3 * i)
    return s.gema(.5, .82), .72


def pesan():
    s = Suara(1.3)
    s.nada(0, "A5", .16, .8, KACA, pan=-.15)
    s.nada(.085, "E6", .24, .7, KACA, pan=.15)
    return s.gema(.35), .5


def peringatan():
    s = Suara(1.0)
    s.nada(0, "E4", .15, 1, BILAH, .003)
    s.nada(0, "E5", .10, .35, KACA, .003)
    return s.gema(.3), .55


def galat():
    s = Suara(1.1)
    s.nada(0, "G4", .12, 1, BILAH, pan=-.1)
    s.nada(.13, "D#4", .2, 1, BILAH, pan=.1)
    return s.gema(.3), .55


def tanya():
    s = Suara(1.1)
    s.nada(0, "D5", .13, .8, LEMBUT, .006)
    s.nada(.11, "G5", .2, .8, LEMBUT, .006)
    return s.gema(.3), .5


def selesai():
    s = Suara(1.7)
    for i, f in enumerate(("D5", "F#5", "A5", "D6")):
        s.nada(.075 * i, f, .28, .6, KACA, pan=-.3 + .2 * i)
    return s.gema(.4), .5


def colok():
    s = Suara(1.3)
    s.nada(0, "D4", .22, .8, LEMBUT, .01, ke="A4")
    s.nada(.10, "A5", .24, .35, KACA)
    return s.gema(.35), .5


def cabut():
    s = Suara(.9)
    s.nada(0, "A4", .17, .8, LEMBUT, .01, ke="D4")
    return s.gema(.3), .42


def pasang():
    s = Suara(.9)
    s.nada(0, "E5", .09, .8, LEMBUT)
    s.nada(.09, "B5", .15, .8, LEMBUT)
    return s.gema(.25), .45


def lepas():
    s = Suara(.9)
    s.nada(0, "B5", .09, .8, LEMBUT)
    s.nada(.09, "E5", .15, .8, LEMBUT)
    return s.gema(.25), .42


def buang():
    s = Suara(.55)
    s.desir(0, .2, 2600, 700, .8, .2, benih=3)
    s.nada(.10, 210, .045, .7, LEMBUT, .002, ke=120)
    return s.gema(.2), .42


def kosongkan():
    # Remasan kertas: banyak letikan pendek di atas satu desir turun.
    s, acak = Suara(1.2), random.Random(26)
    s.desir(0, .75, 3800, 500, .5, .25, benih=4)
    for i in range(46):
        t = .68 * acak.random() ** 1.3
        s.desir(t, acak.uniform(.008, .03), acak.uniform(1500, 6000), 1200,
                acak.uniform(.3, 1.3) * (1 - t), .1, acak.uniform(-.6, .6), 2, i)
    return s.gema(.2), .5


def rana():
    s = Suara(.42)
    for t, f, k in ((0, 4200, 1), (.018, 2500, .7), (.105, 3100, .9), (.122, 1800, .6)):
        s.desir(t, .028, f, f * .5, k, .06, q=1.6, benih=int(f))
    s.nada(.105, 170, .02, .25, LEMBUT, .002)
    return s.gema(.12), .5


def volume():
    s = Suara(.3)
    s.nada(0, "A5", .035, 1, LEMBUT, .002)
    return s, .4


def alarm():
    s = Suara(2.4)
    for ulang in (0, .9):
        for i, f in enumerate(("A5", "E5", "A5", "D6")):
            s.nada(ulang + .14 * i, f, .2, .7, BILAH, pan=-.2 + .13 * i)
    return s.gema(.35), .6


# Nama baku freedesktop yang memakai tiap racikan.
TEMA = {
    masuk: ["service-login", "desktop-login"],
    pesan: ["message-new-instant", "message", "dialog-information", "message-new-email"],
    peringatan: ["bell", "bell-window-system", "dialog-warning", "window-attention"],
    galat: ["dialog-error", "suspend-error", "battery-low"],
    tanya: ["window-question", "dialog-question"],
    selesai: ["complete"],
    colok: ["power-plug"],
    cabut: ["power-unplug"],
    pasang: ["device-added", "network-connectivity-established"],
    lepas: ["device-removed", "network-connectivity-lost"],
    buang: ["file-trash"],
    kosongkan: ["trash-empty"],
    rana: ["screen-capture", "camera-shutter"],
    volume: ["audio-volume-change"],
    alarm: ["alarm-clock-elapsed"],
}


def main(folder):
    tema = os.path.join(folder, "igos-nusantara")
    stereo = os.path.join(tema, "stereo")
    os.makedirs(stereo, exist_ok=True)
    with tempfile.TemporaryDirectory() as sementara:
        for racikan, nama in TEMA.items():
            suara, puncak = racikan()
            wav = os.path.join(sementara, "a.wav")
            suara.simpan(wav, puncak)
            hasil = os.path.join(stereo, nama[0] + ".oga")
            subprocess.run(["gst-launch-1.0", "-q", "filesrc", "location=" + wav, "!", "wavparse", "!",
                            "audioconvert", "!", "vorbisenc", "quality=0.6", "!", "oggmux", "!",
                            "filesink", "location=" + hasil], check=True)
            for lain in nama[1:]:
                tautan = os.path.join(stereo, lain + ".oga")
                if os.path.lexists(tautan):
                    os.remove(tautan)
                os.symlink(nama[0] + ".oga", tautan)
            print("  " + ", ".join(nama))
    with open(os.path.join(tema, "index.theme"), "w") as f:
        f.write("[Sound Theme]\nName=IGOS Nusantara\nComment=Suara IGOS Nusantara\n"
                "Inherits=freedesktop\nDirectories=stereo\n\n[stereo]\nOutputProfile=stereo\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
