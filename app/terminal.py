"""Terminal mini di notch: shell, pty, dan emulator VT, sebagai proses terpisah dari compositor.

Dijalankan compositor (terminal_view.cpp). Perintah masuk lewat stdin, satu per baris; layar keluar lewat deskriptor 3.

  masuk   ukuran BARIS KOLOM | tampil 0/1 | tombol KEYSYM MODIFIER TEKS-HEX | tempel HEX | gulir N
          pilih BARIS KOLOM JUMLAH-KLIK | seret BARIS KOLOM | salin
  keluar  R baris  lalu tiap potongan: US warna RS latar RS sifat RS kolom RS teks
          K baris kolom tampak gulir    kursor; baris -1 bila di luar layar
          C HEX                         teks yang disalin
          F                             akhir satu gambar

Proses ini berhenti bersama shellnya, atau saat stdin ditutup (shellnya mendapat SIGHUP).
"""
import codecs
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time
import unicodedata

RIWAYAT = 3000
MAKS_BARIS, MAKS_KOLOM = 200, 400
JEDA = 1 / 60
US, RS = "\x1f", "\x1e"
TEBAL, MIRING, GARIS, CORET, LEBAR, GUGUS = 1, 2, 4, 8, 16, 32  # sifat potongan, sama dengan terminal_view.cpp
REDUP, BALIK, SEMBUNYI = 64, 128, 256  # diselesaikan di sini
DASAR = ("1d1d1f", "ff6961", "4cd964", "ffd60a", "4da3ff", "da8fff", "5ac8fa", "d8d8dc",
         "7c7c82", "ff8a84", "7ee890", "ffe566", "85c1ff", "e8b5ff", "90dcff", "ffffff")
TEKS, LATAR, SOROT = "f2f2f7", "000000", "2f5d9b"
GARIS_DEC = dict(zip("`abcdefghijklmnopqrstuvwxyz{|}~", "◆▒␉␌␍␊°±␤␋┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·"))
POLOS = re.compile("[^\x00-\x1f\x7f-\x9f]+")
KOSONG = (" ", None, None, 0)  # teks, warna, latar, sifat; teks "" adalah belahan kanan huruf lebar


def warna256(n):
    if n < 16:
        return DASAR[n]
    if n < 232:
        n -= 16
        return "".join(f"{v * 40 + 55 if v else 0:02x}" for v in (n // 36, n // 6 % 6, n % 6))
    return f"{(n - 232) * 10 + 8:02x}" * 3


def campur(a, b, bagian):
    return "".join(f"{round(int(a[i:i + 2], 16) * bagian + int(b[i:i + 2], 16) * (1 - bagian)):02x}" for i in (0, 2, 4))


def lebar(c):
    """0 untuk yang menumpang di huruf sebelumnya, 2 untuk huruf lebar."""
    if c < "\u0300":
        return 1
    if unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in "WF" else 1


class Layar:
    """Emulator secukupnya untuk xterm-256color. Baris boleh lebih panjang dari layar, supaya isinya
    kembali saat notch diperbesar lagi."""

    def __init__(self, baris, kolom, jawab=lambda b: None):
        self.baris, self.kolom, self.jawab = baris, kolom, jawab
        self.sisa = ""
        self.ulang()

    def ulang(self):
        self.isi = [[] for _ in range(self.baris)]
        self.riwayat, self.lain, self.gulir = [], None, 0
        self.y = self.x = 0
        self.pena, self.gantung = (None, None, 0), False
        self.atas, self.bawah = 0, self.baris - 1
        self.simpanan, self.set, self.g = None, 0, ["B", "B"]
        self.asal = self.sisip = False
        self.bungkus = self.kursor = True
        self.panah_aplikasi = self.tempel_kurung = False
        self.tab = set(range(0, MAKS_KOLOM, 8))
        self.jangkar = self.ujung = None
        self.akhir = " "
        self.kotor = True

    # --- Ukuran ---
    def ukuran(self, baris, kolom):
        if (baris, kolom) == (self.baris, self.kolom):
            return
        self.isi, self.y = self._tinggi(self.isi, self.y, baris, self.lain is None)
        if self.lain:
            isi, y, *sisa = self.lain
            self.lain = (*self._tinggi(isi, y, baris, True), *sisa)
        self.baris, self.kolom = baris, kolom
        self.x, self.gantung = min(self.x, kolom - 1), False
        self.atas, self.bawah = 0, baris - 1
        self.gulir = min(self.gulir, len(self.riwayat))
        self.jangkar = self.ujung = None
        self.kotor = True

    def _tinggi(self, isi, y, baris, utama):
        isi = list(isi)
        while len(isi) > baris:
            if y < len(isi) - 1 and not any(s != KOSONG for s in isi[-1]):
                isi.pop()  # yang kosong di bawah kursor dibuang dulu
            else:
                buang = isi.pop(0)
                y = max(0, y - 1)
                if utama:
                    self._simpan(buang)
        while len(isi) < baris:
            if utama and self.riwayat:
                isi.insert(0, self.riwayat.pop())
                y += 1
            else:
                isi.append([])
        return isi, min(y, baris - 1)

    def _simpan(self, baris):
        self.riwayat.append(baris)
        if self.gulir:  # yang sedang dibaca tidak bergeser
            self.gulir = min(self.gulir + 1, RIWAYAT)
        if len(self.riwayat) > RIWAYAT + 200:
            del self.riwayat[:200]
        self.gulir = min(self.gulir, len(self.riwayat))

    # --- Menulis ---
    def tulis(self, teks):
        teks, self.sisa = self.sisa + teks, ""
        i, n = 0, len(teks)
        self.kotor = True
        while i < n:
            m = POLOS.match(teks, i)
            if m:
                self._teks(m.group())
                i = m.end()
                continue
            c = teks[i]
            if c != "\x1b" and c != "\x9b":
                self._kendali(c)
                i += 1
                continue
            sesudah = self._lolos(teks, i)
            if sesudah < 0:  # belum lengkap; sisanya menyusul
                self.sisa = teks[i:] if n - i < 65536 else ""
                return
            i = sesudah

    def _teks(self, teks):
        if self.g[self.set] == "0":
            teks = "".join(GARIS_DEC.get(c, c) for c in teks)
        w, l, s = self.pena
        if not teks.isascii() or self.sisip:
            for c in teks:
                self._huruf(c, w, l, s)
            self.akhir = teks[-1]
            return
        self.akhir = teks[-1]
        i = 0
        while i < len(teks):
            if self.gantung:
                self._baris_baru()
            muat = self.kolom - self.x
            bagian = teks[i:i + muat]
            i += len(bagian)
            baris = self.isi[self.y]
            self._isi_sampai(baris, self.x)
            self._belah(baris, self.x)
            self._belah(baris, self.x + len(bagian))
            baris[self.x:self.x + len(bagian)] = [(c, w, l, s) for c in bagian]
            self.x += len(bagian)
            if self.x >= self.kolom:
                self.x = self.kolom - 1
                if self.bungkus:
                    self.gantung = True
                elif i < len(teks):
                    baris[self.x] = (teks[-1], w, l, s)
                    return

    def _huruf(self, c, w, l, s):
        n = lebar(c)
        if n == 0:
            x = self.x if self.gantung else self.x - 1
            baris = self.isi[self.y]
            if 0 < x < len(baris) and baris[x][0] == "":
                x -= 1
            if 0 <= x < len(baris) and len(baris[x][0]) < 8:
                lama = baris[x]
                baris[x] = (lama[0] + c, *lama[1:])
            return
        if self.gantung or (n == 2 and self.x == self.kolom - 1 and self.bungkus):
            self._baris_baru()
        baris = self.isi[self.y]
        self._isi_sampai(baris, self.x)
        if self.sisip:
            baris[self.x:self.x] = [KOSONG] * n
            del baris[self.kolom:]
        self._belah(baris, self.x)
        self._belah(baris, self.x + n)
        baris[self.x:self.x + n] = [(c, w, l, s), ("", w, l, s)][:n]
        self.x += n
        if self.x >= self.kolom:
            self.x, self.gantung = self.kolom - 1, self.bungkus

    @staticmethod
    def _isi_sampai(baris, x):
        if len(baris) < x:
            baris.extend([KOSONG] * (x - len(baris)))

    @staticmethod
    def _belah(baris, x):
        """Huruf lebar yang terpotong di x tidak meninggalkan setengahnya."""
        if 0 < x < len(baris) and baris[x][0] == "":
            baris[x - 1] = (" ", *baris[x - 1][1:])
            baris[x] = (" ", *baris[x][1:])

    def _baris_baru(self):
        self.x, self.gantung = 0, False
        self._turun()

    def _turun(self):
        if self.y == self.bawah:
            self._naikkan(1)
        elif self.y < self.baris - 1:
            self.y += 1

    def _kosong(self):
        """Baris baru memakai warna latar yang sedang berlaku."""
        return [(" ", None, self.pena[1], 0)] * self.kolom if self.pena[1] else []

    def _naikkan(self, n, atas=None):
        a = self.atas if atas is None else atas
        for _ in range(min(n, self.bawah - a + 1)):
            buang = self.isi.pop(a)
            if a == 0 and atas is None and self.lain is None:
                self._simpan(buang)
            self.isi.insert(self.bawah, self._kosong())
        self.jangkar = self.ujung = None

    def _turunkan(self, n, atas=None):
        a = self.atas if atas is None else atas
        for _ in range(min(n, self.bawah - a + 1)):
            self.isi.pop(self.bawah)
            self.isi.insert(a, self._kosong())
        self.jangkar = self.ujung = None

    def _kendali(self, c):
        if c == "\r":
            self.x, self.gantung = 0, False
        elif c in "\n\v\f":
            self.gantung = False
            self._turun()
        elif c == "\b":
            self.x, self.gantung = max(0, self.x - 1), False
        elif c == "\t":
            self.x = min(next((t for t in range(self.x + 1, self.kolom) if t in self.tab), self.kolom - 1), self.kolom - 1)
        elif c == "\x0e":
            self.set = 1
        elif c == "\x0f":
            self.set = 0

    # --- Urutan lolos ---
    def _lolos(self, t, i):
        """Kembalikan posisi sesudah urutannya, atau -1 bila belum lengkap."""
        if t[i] == "\x9b":
            return self._csi(t, i + 1)
        if i + 1 >= len(t):
            return -1
        c = t[i + 1]
        if c == "[":
            return self._csi(t, i + 2)
        if c in "]PX^_":  # OSC, DCS, dan sejenisnya: dilewati seluruhnya
            j = i + 2
            while j < len(t):
                if t[j] == "\x07" and c == "]" or t[j] == "\x9c":
                    return j + 1
                if t[j] == "\x1b":
                    if j + 1 >= len(t):
                        return -1
                    return j + 2 if t[j + 1] == "\\" else j
                j += 1
            return -1
        if c in "()*+#% ":
            if i + 2 >= len(t):
                return -1
            if c in "()":
                self.g["()".index(c)] = t[i + 2]
            elif c == "#" and t[i + 2] == "8":
                self.isi = [[("E", None, None, 0)] * self.kolom for _ in range(self.baris)]
            return i + 3
        if c == "7":
            self._simpan_kursor()
        elif c == "8":
            self._pulihkan_kursor()
        elif c == "D":
            self._turun()
        elif c == "E":
            self._baris_baru()
        elif c == "M":
            self.gantung = False
            if self.y == self.atas:
                self._turunkan(1)
            else:
                self.y = max(0, self.y - 1)
        elif c == "H":
            self.tab.add(self.x)
        elif c == "c":
            riwayat = self.riwayat
            self.ulang()
            self.riwayat = riwayat
        elif c == "\x1b":
            return i + 1
        return i + 2

    def _simpan_kursor(self):
        self.simpanan = (self.y, self.x, self.pena, self.set, list(self.g), self.asal, self.gantung)

    def _pulihkan_kursor(self):
        y, x, self.pena, self.set, g, self.asal, self.gantung = self.simpanan or (0, 0, (None, None, 0), 0, ["B", "B"], False, False)
        self.g = list(g)
        self.y, self.x = min(y, self.baris - 1), min(x, self.kolom - 1)

    CSI = re.compile("([<=>?]?)([0-9;:]*)([ -/]*)([@-~])")

    def _csi(self, t, i):
        m = self.CSI.match(t, i)
        if not m:
            j = i
            while j < len(t) and "\x20" <= t[j] <= "\x3f":
                j += 1
            if j >= len(t) and j - i < 256:
                return -1
            return j  # rusak: dilewati sampai yang tidak dikenal
        awalan, angka, tengah, akhir = m.groups()
        if akhir == "m" and not awalan and not tengah:
            self._sgr(angka)
        else:
            p = [min(int(a), 99999) if a.isdigit() else 0 for a in angka.replace(":", ";")[:200].split(";")]
            self._perintah(awalan, p, tengah, akhir)
        return m.end()

    def _perintah(self, awalan, p, tengah, c):
        n = max(1, p[0])
        if tengah:
            if tengah == "!" and c == "p":
                self.pena, self.asal, self.sisip, self.kursor, self.bungkus = (None, None, 0), False, False, True, True
                self.atas, self.bawah, self.panah_aplikasi = 0, self.baris - 1, False
            return
        if awalan:
            if awalan == "?" and c in "hl":
                for a in p:
                    self._mode(a, c == "h")
            elif awalan == ">" and c == "c":
                self.jawab(b"\x1b[>0;0;0c")
            elif awalan == "?" and c == "n" and p[0] == 6:
                self.jawab(b"\x1b[?%d;%dR" % (self.y + 1, self.x + 1))
            return
        y, x = self.y, self.x
        batas_atas = self.atas if y >= self.atas else 0
        batas_bawah = self.bawah if y <= self.bawah else self.baris - 1
        if c in "ABCDEFGHade`f":
            self.gantung = False
            if c == "A":
                self.y = max(batas_atas, y - n)
            elif c in "Be":
                self.y = min(batas_bawah, y + n)
            elif c in "Ca":
                self.x = min(self.kolom - 1, x + n)
            elif c == "D":
                self.x = max(0, x - n)
            elif c == "E":
                self.y, self.x = min(batas_bawah, y + n), 0
            elif c == "F":
                self.y, self.x = max(batas_atas, y - n), 0
            elif c in "G`":
                self.x = min(self.kolom, n) - 1
            else:
                dasar, akhir = (self.atas, self.bawah) if self.asal else (0, self.baris - 1)
                self.y = min(akhir, dasar + n - 1)
                if c in "Hf":
                    self.x = min(self.kolom, max(1, p[1] if len(p) > 1 else 1)) - 1
            return
        baris = self.isi[y]
        hapus = (" ", None, self.pena[1], 0)
        if c == "J":
            if p[0] == 3:
                self.riwayat.clear()
                self.gulir = 0
                return
            if p[0] == 2 and self.lain is None:  # "clear" tidak membuang yang sudah tampil
                terisi = max((k + 1 for k, b in enumerate(self.isi) if any(s != KOSONG for s in b)), default=0)
                for b in self.isi[:terisi]:
                    self._simpan(b)
                self.isi[:terisi] = [[] for _ in range(terisi)]
            for k in range(self.baris):
                if p[0] == 2 or p[0] == 0 and k > y or p[0] == 1 and k < y:
                    self.isi[k] = self._kosong()
            if p[0] in (0, 1):
                self._hapus(self.isi[y], x if p[0] == 0 else 0, None if p[0] == 0 else x + 1, hapus)
        elif c == "K":
            if p[0] in (0, 1, 2):
                self._hapus(baris, x if p[0] == 0 else 0, x + 1 if p[0] == 1 else None, hapus)
        elif c == "X":
            self._hapus(baris, x, min(self.kolom, x + n), hapus)
        elif c == "P":
            self._isi_sampai(baris, x)
            self._belah(baris, x)
            self._belah(baris, x + n)
            del baris[x:x + n]
            if self.pena[1]:
                self._isi_sampai(baris, self.kolom - n)
                baris.extend([hapus] * (self.kolom - len(baris)))
        elif c == "@":
            self._isi_sampai(baris, x)
            self._belah(baris, x)
            baris[x:x] = [hapus] * min(n, self.kolom - x)
            del baris[self.kolom:]
        elif c == "L" and self.atas <= y <= self.bawah:
            self._turunkan(n, y)
            self.x = 0
        elif c == "M" and self.atas <= y <= self.bawah:
            self._naikkan(n, y)
            self.x = 0
        elif c == "S":
            self._naikkan(n)
        elif c == "T" and len(p) == 1:
            self._turunkan(n)
        elif c == "b":
            self._teks(self.akhir * min(n, self.kolom * self.baris))
        elif c == "Z":
            for _ in range(min(n, self.kolom)):
                self.x = max((t for t in self.tab if t < self.x), default=0)
        elif c == "g":
            if p[0] == 3:
                self.tab.clear()
            else:
                self.tab.discard(x)
        elif c in "hl" and 4 in p:
            self.sisip = c == "h"
        elif c == "r":
            a, b = n - 1, min(self.baris, p[1] if len(p) > 1 and p[1] else self.baris) - 1
            if a < b:
                self.atas, self.bawah = a, b
                self.y, self.x, self.gantung = a if self.asal else 0, 0, False
        elif c == "s":
            self._simpan_kursor()
        elif c == "u":
            self._pulihkan_kursor()
        elif c == "n":
            if p[0] == 5:
                self.jawab(b"\x1b[0n")
            elif p[0] == 6:
                self.jawab(b"\x1b[%d;%dR" % (y - (self.atas if self.asal else 0) + 1, x + 1))
        elif c == "c" and p[0] == 0:
            self.jawab(b"\x1b[?62;22c")

    def _hapus(self, baris, dari, sampai, hapus):
        self.gantung = False
        self._isi_sampai(baris, dari)
        self._belah(baris, dari)
        if sampai is None:
            del baris[dari:]
            if hapus != KOSONG:
                baris.extend([hapus] * (self.kolom - dari))
        else:
            self._belah(baris, sampai)
            baris[dari:sampai] = [hapus] * (sampai - dari)

    def _mode(self, a, ya):
        if a == 1:
            self.panah_aplikasi = ya
        elif a == 6:
            self.asal = ya
            self.y, self.x = self.atas if ya else 0, 0
        elif a == 7:
            self.bungkus = ya
        elif a == 25:
            self.kursor = ya
        elif a == 2004:
            self.tempel_kurung = ya
        elif a in (47, 1047, 1049):
            if ya and self.lain is None:
                if a == 1049:
                    self._simpan_kursor()
                self.lain = (self.isi, self.y, self.x)
                self.isi = [[] for _ in range(self.baris)]
                self.gulir = 0
            elif not ya and self.lain is not None:
                self.isi, self.y, self.x = self.lain
                self.lain = None
                self.x = min(self.x, self.kolom - 1)
                if a == 1049:
                    y, x = self.y, self.x
                    self._pulihkan_kursor()
                    self.y, self.x = y, x  # sudah disesuaikan bila ukurannya berubah
            self.atas, self.bawah = 0, self.baris - 1
            self.jangkar = self.ujung = None

    def _sgr(self, angka):
        w, l, s = self.pena
        bagian = angka.split(";")[:64]
        i = 0
        while i < len(bagian):
            sub = bagian[i].split(":")
            a = int(sub[0]) if sub[0].isdigit() else 0
            i += 1
            if a in (38, 48, 58):
                if len(sub) > 1:
                    v = [int(k) for k in sub[1:] if k.isdigit()]
                    v = v[:1] + v[-3:] if v[:1] == [2] else v
                else:
                    v = [int(k) if k.isdigit() else 0 for k in bagian[i:i + 4]]
                    i += 4 if v[:1] == [2] else 2
                hasil = None
                if v[:1] == [5] and len(v) > 1:
                    hasil = warna256(min(v[1], 255))
                elif v[:1] == [2] and len(v) > 3:
                    hasil = "".join(f"{min(k, 255):02x}" for k in v[1:4])
                if hasil and a == 38:
                    w = hasil
                elif hasil and a == 48:
                    l = hasil
            elif a == 0:
                w, l, s = None, None, 0
            elif a in (1, 2, 3, 7, 8, 9):
                s |= {1: TEBAL, 2: REDUP, 3: MIRING, 7: BALIK, 8: SEMBUNYI, 9: CORET}[a]
            elif a == 4:
                s = s & ~GARIS if sub[1:2] == ["0"] else s | GARIS
            elif a == 21:
                s |= GARIS
            elif a in (22, 23, 24, 27, 28, 29):
                s &= ~{22: TEBAL | REDUP, 23: MIRING, 24: GARIS, 27: BALIK, 28: SEMBUNYI, 29: CORET}[a]
            elif 30 <= a <= 37:
                w = DASAR[a - 30]
            elif a == 39:
                w = None
            elif 40 <= a <= 47:
                l = DASAR[a - 40]
            elif a == 49:
                l = None
            elif 90 <= a <= 97:
                w = DASAR[a - 82]
            elif 100 <= a <= 107:
                l = DASAR[a - 92]
        self.pena = (w, l, s)

    # --- Yang terlihat, pilihan, dan riwayat ---
    def terlihat(self, k):
        """Baris ke-k di layar, dengan gulirannya."""
        k -= self.gulir
        return self.isi[k] if k >= 0 else self.riwayat[k]

    def geser(self, n):
        lama, self.gulir = self.gulir, max(0, min(len(self.riwayat), self.gulir + n))
        self.kotor |= lama != self.gulir

    def pilih(self, y, x, klik):
        """Letak pilihan dihitung dari baris pertama riwayat, supaya ikut bergulir."""
        y, x = self._letak(y, x)
        self.jangkar, self.ujung = ((y, x), (y, x)) if klik == 1 else (None, None)
        if klik > 1:
            baris = self._mutlak(y)
            if klik == 2:
                kata = [c[0] == "" or c[0][:1].isalnum() or c[0] in "_-./~:@%+=?&#" for c in baris]
                a = b = x
                if x < len(kata) and kata[x]:
                    while a > 0 and kata[a - 1]:
                        a -= 1
                    while b < len(kata) and kata[b]:
                        b += 1
                else:
                    b = x + 1
            else:
                a, b = 0, max(1, len(baris))
            self.jangkar, self.ujung = (y, a), (y, b)
        self.kotor = True

    def seret(self, y, x):
        if self.jangkar:
            self.ujung = self._letak(y, x)
            self.kotor = True

    def _letak(self, y, x):
        return len(self.riwayat) - self.gulir + max(0, min(self.baris - 1, y)), max(0, min(self.kolom, x))

    def _mutlak(self, y):
        n = len(self.riwayat)
        return self.riwayat[y] if y < n else self.isi[min(y - n, self.baris - 1)]

    def pilihan(self):
        if not self.jangkar or self.jangkar == self.ujung:
            return None
        return tuple(sorted((self.jangkar, self.ujung)))

    def salin(self):
        p = self.pilihan()
        if not p:
            return ""
        (a, dari), (b, sampai) = p
        hasil = []
        for y in range(a, b + 1):
            baris = self._mutlak(y)
            hasil.append("".join(c[0] for c in baris[dari if y == a else 0:sampai if y == b else None]).rstrip())
        return "\n".join(hasil)

    def gambar_baris(self, k):
        """Potongan satu baris sebagai teks untuk compositor."""
        baris = self.terlihat(k)[:self.kolom]
        y, p = len(self.riwayat) - self.gulir + k, self.pilihan()
        dari = sampai = -1
        if p and p[0][0] <= y <= p[1][0]:
            dari = p[0][1] if y == p[0][0] else 0
            sampai = p[1][1] if y == p[1][0] else self.kolom
            baris = baris + [KOSONG] * (min(sampai, self.kolom) - len(baris))
        potongan, kunci, mulai, teks = [], None, 0, []

        def tutup():
            if teks and (kunci[1] != LATAR or "".join(teks).strip() or kunci[2] & (GARIS | CORET)):
                potongan.append(RS.join((kunci[0], kunci[1], str(kunci[2]), str(mulai), "".join(teks))))
        for x, (c, w, l, s) in enumerate(baris):
            if not c:
                continue
            w, l = w or TEKS, l or LATAR
            if s & TEBAL and w in DASAR[:8]:
                w = DASAR[DASAR.index(w) + 8]
            if s & BALIK:
                w, l = l, w
            if s & REDUP:
                w = campur(w, l, .6)
            if s & SEMBUNYI:
                w = l
            if dari <= x < sampai:
                w, l = "ffffff", SOROT
            jenis = s & (TEBAL | MIRING | GARIS | CORET)
            if len(c) > 1:
                jenis |= GUGUS
            if x + 1 < len(baris) and baris[x + 1][0] == "":
                jenis |= LEBAR
            baru = (w, l, jenis)
            if baru != kunci or jenis & GUGUS:
                tutup()
                kunci, mulai, teks = baru, x, []
            teks.append(c)
        tutup()
        return US.join(potongan)


# --- Tombol ---------------------------------------------------------------
SHIFT, CTRL, ALT, SUPER = 1, 2, 4, 8
PANAH = {0xff52: "A", 0xff54: "B", 0xff53: "C", 0xff51: "D", 0xff50: "H", 0xff57: "F"}
TILDE = {0xff63: 2, 0xffff: 3, 0xff55: 5, 0xff56: 6} | dict(zip(range(0xffc2, 0xffca), (15, 17, 18, 19, 20, 21, 23, 24)))
FUNGSI = {0xffbe: "P", 0xffbf: "Q", 0xffc0: "R", 0xffc1: "S"}
# Tombol angka di keypad tanpa Num Lock.
KEYPAD = {0xff95: 0xff50, 0xff96: 0xff51, 0xff97: 0xff52, 0xff98: 0xff53, 0xff99: 0xff54, 0xff9a: 0xff55, 0xff9b: 0xff56,
          0xff9c: 0xff57, 0xff9e: 0xff63, 0xff9f: 0xffff, 0xff8d: 0xff0d}


def tombol(kunci, mod, teks, panah_aplikasi=False):
    """Bita untuk shell, seperti xterm; kosong bila tombolnya tidak berarti."""
    kunci = KEYPAD.get(kunci, kunci)
    if mod & SUPER:
        return b""
    m = 1 + (mod & SHIFT) + (2 if mod & ALT else 0) + (4 if mod & CTRL else 0)
    if kunci in PANAH:
        if m > 1:
            return f"\x1b[1;{m}{PANAH[kunci]}".encode()
        return f"\x1b{'O' if panah_aplikasi else '['}{PANAH[kunci]}".encode()
    if kunci in FUNGSI:
        return (f"\x1b[1;{m}{FUNGSI[kunci]}" if m > 1 else f"\x1bO{FUNGSI[kunci]}").encode()
    if kunci in TILDE:
        return (f"\x1b[{TILDE[kunci]};{m}~" if m > 1 else f"\x1b[{TILDE[kunci]}~").encode()
    depan = b"\x1b" if mod & ALT else b""
    if kunci == 0xff0d:
        return depan + b"\r"
    if kunci == 0xff08:
        return depan + (b"\x08" if mod & CTRL else b"\x7f")
    if kunci == 0xff09:
        return b"\x1b[Z" if mod & SHIFT else depan + b"\t"
    if kunci == 0xff1b:
        return depan + b"\x1b"
    if mod & CTRL:
        c = teks[:1].lower() or (chr(kunci) if 0x20 <= kunci < 0x7f else "")
        if "a" <= c <= "z":
            return depan + bytes([ord(c) - 96])
        khusus = {" ": 0, "@": 0, "2": 0, "[": 27, "3": 27, "\\": 28, "4": 28, "]": 29, "5": 29, "^": 30, "6": 30, "_": 31,
                  "-": 31, "/": 31, "7": 31, "8": 127, "?": 127}
        return depan + bytes([khusus[c]]) if c in khusus else b""
    return depan + teks.encode() if teks else b""


# --- Proses ---------------------------------------------------------------
class Terminal:
    def __init__(self, keluar=3):
        self.keluar, self.tampil, self.terkirim = keluar, True, {}
        self.masuk, self.antre = b"", bytearray()
        self.layar = Layar(12, 72, self.antre.extend)
        self.urai = codecs.getincrementaldecoder("utf-8")("replace")
        shell = os.environ.get("SHELL") or "/bin/bash"
        if not os.access(shell, os.X_OK):
            shell = "/bin/bash"
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            try:
                os.chdir(os.path.expanduser("~"))
            except OSError:
                pass
            for s in (signal.SIGPIPE, signal.SIGINT, signal.SIGTERM):
                signal.signal(s, signal.SIG_DFL)
            for k in ("WINDOWID", "VTE_VERSION", "LINES", "COLUMNS"):
                os.environ.pop(k, None)
            os.environ |= {"TERM": "xterm-256color", "COLORTERM": "truecolor", "TERM_PROGRAM": "nusantara-notch"}
            try:
                os.execl(shell, shell)
            finally:
                os._exit(127)
        os.set_blocking(self.fd, False)
        self._ukur()

    def _ukur(self):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", self.layar.baris, self.layar.kolom, 0, 0))

    def perintah(self, baris):
        kata = baris.split(" ")
        l = self.layar
        nama, p = kata[0], kata[1:]
        if nama == "ukuran":
            l.ukuran(max(2, min(MAKS_BARIS, int(p[0]))), max(8, min(MAKS_KOLOM, int(p[1]))))
            self._ukur()
            self.terkirim.clear()
        elif nama == "tampil":
            self.tampil = p[0] == "1"
            if self.tampil:
                self.terkirim.clear()
                l.kotor = True
        elif nama == "tombol":
            b = tombol(int(p[0]), int(p[1]), bytes.fromhex(p[2] if len(p) > 2 else "").decode("utf-8", "replace"), l.panah_aplikasi)
            if b:
                l.geser(-l.gulir)
                if l.jangkar:
                    l.jangkar = l.ujung = None
                    l.kotor = True
                self.antre += b
        elif nama == "tempel":
            teks = bytes.fromhex(p[0] if p else "").decode("utf-8", "replace")
            # Tanpa karakter kendali: teks tempelan tidak boleh keluar dari tanda kurungnya atau menekan tombol.
            teks = "".join(c for c in teks.replace("\r\n", "\r").replace("\n", "\r") if c in "\r\t" or c >= " " and not "\x7f" <= c <= "\x9f")
            l.geser(-l.gulir)
            self.antre += (f"\x1b[200~{teks}\x1b[201~" if l.tempel_kurung else teks).encode()
        elif nama == "gulir":
            n = int(p[0])
            if l.lain is None:
                l.geser(n)
            elif n:  # di vim, less, dan sejenisnya: seperti panah
                self.antre += tombol(0xff52 if n > 0 else 0xff54, 0, "", l.panah_aplikasi) * min(abs(n), 20)
        elif nama == "pilih":
            l.pilih(int(p[0]), int(p[1]), int(p[2]))
        elif nama == "seret":
            l.seret(int(p[0]), int(p[1]))
        elif nama == "salin":
            teks = l.salin()
            if teks:
                self.kirim(f"C {teks.encode().hex()}\n")

    def kirim(self, teks):
        data = memoryview(teks.encode("utf-8", "replace"))
        while data:
            data = data[os.write(self.keluar, data):]

    def gambar(self):
        l, hasil = self.layar, []
        l.kotor = False
        for k in range(l.baris):
            isi = l.gambar_baris(k)
            if self.terkirim.get(k) != isi:
                self.terkirim[k] = isi
                hasil.append(f"R {k}{US + isi if isi else ''}\n")
        y = l.y + l.gulir
        kursor = f"K {y if y < l.baris else -1} {l.x} {int(l.kursor)} {l.gulir}\n"
        if hasil or self.terkirim.get("k") != kursor:
            self.terkirim["k"] = kursor
            self.kirim("".join(hasil) + kursor + "F\n")

    def jalan(self):
        terakhir = 0.0
        while True:
            sisa = max(0, terakhir + JEDA - time.monotonic()) if self.tampil and self.layar.kotor else None
            baca, tulis, _ = select.select([0, self.fd], [self.fd] if self.antre else [], [], sisa)
            if 0 in baca:
                data = os.read(0, 65536)
                if not data:
                    return
                *baris, self.masuk = (self.masuk + data).split(b"\n")
                for b in baris:
                    try:
                        self.perintah(b.decode("ascii"))
                    except (ValueError, IndexError):
                        print("perintah tidak dikenal", file=sys.stderr)
            if self.fd in baca:
                try:
                    data = os.read(self.fd, 65536)
                except BlockingIOError:
                    data = None
                except OSError:  # shellnya selesai
                    data = b""
                if data == b"":
                    return
                if data:
                    self.layar.tulis(self.urai.decode(data))
            if tulis and self.antre:
                try:
                    del self.antre[:os.write(self.fd, self.antre)]
                except BlockingIOError:
                    pass
            if self.tampil and self.layar.kotor and time.monotonic() >= terakhir + JEDA:
                self.gambar()
                terakhir = time.monotonic()

    def tutup(self):
        os.close(self.fd)
        for s in (signal.SIGHUP, signal.SIGKILL):
            for _ in range(20):
                if os.waitpid(self.pid, os.WNOHANG)[0]:
                    return
                if _ == 0:
                    os.kill(self.pid, s)
                time.sleep(.05)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    t = Terminal()
    try:
        t.jalan()
    except BrokenPipeError:  # compositor sudah tidak ada
        pass
    finally:
        t.tutup()


if __name__ == "__main__":
    main()
