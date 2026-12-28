"""Uji emulator terminal mini; tanpa layar dan tanpa RPM: python3 -B tests/uji_terminal.py"""
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import terminal as t  # noqa: E402


def isi(l):
    return ["".join(c[0] for c in b[:l.kolom]).rstrip() for b in l.isi]


class UjiLayar(unittest.TestCase):
    def layar(self, teks="", b=4, k=10):
        self.jawaban = bytearray()
        l = t.Layar(b, k, self.jawaban.extend)
        l.tulis(teks)
        return l

    def test_dasar(self):
        self.assertEqual(isi(self.layar("satu\r\ndua\ttab")), ["satu", "dua     ta", "b", ""])
        self.assertEqual(isi(self.layar("abc\b\bX")), ["aXc", "", "", ""])
        l = self.layar("0123456789")  # membungkus baru di huruf berikutnya
        self.assertEqual((l.y, l.x), (0, 9))
        l.tulis("\r\nx")
        self.assertEqual(isi(l)[1], "x")

    def test_potongan_sembarang(self):
        """Hasilnya sama walau datanya datang bita demi bita."""
        teks = "a\x1b[31mmerah\x1b[0m\x1b]0;judul\x07\x1b[2;3Hx\x1b(0qq\x1b(B\x1b[38;2;1;2;3mz\x1bP1$r\x1b\\!漢e\u0301"
        utuh, cicil = self.layar(teks), self.layar()
        for c in teks:
            cicil.tulis(c)
        self.assertEqual(utuh.isi, cicil.isi)
        self.assertEqual(isi(utuh)[1], "  x──z!漢e\u0301")

    def test_gulir_dan_riwayat(self):
        l = self.layar("".join(f"{i}\r\n" for i in range(8)))
        self.assertEqual((isi(l), len(l.riwayat)), (["5", "6", "7", ""], 5))
        l.geser(2)
        self.assertEqual("".join(c[0] for c in l.terlihat(0)), "3")
        l.tulis("baru\r\n")  # yang dibaca tetap di tempatnya
        self.assertEqual("".join(c[0] for c in l.terlihat(0)), "3")
        l = self.layar("a\r\nb\r\nc\r\nd\x1b[2;3r\x1b[3;1H\n")
        self.assertEqual((isi(l), l.riwayat), (["a", "c", "", "d"], []))
        l.tulis("\x1b[2;1H\x1bM")
        self.assertEqual(isi(l), ["a", "", "c", "d"])

    def test_sunting(self):
        self.assertEqual(isi(self.layar("abcdef\x1b[1;3H\x1b[2P"))[0], "abef")
        self.assertEqual(isi(self.layar("abcdef\x1b[1;3H\x1b[2@"))[0], "ab  cdef")
        self.assertEqual(isi(self.layar("abcdef\x1b[1;3H\x1b[K"))[0], "ab")
        self.assertEqual(isi(self.layar("abcdef\x1b[1;3H\x1b[1K"))[0], "   def")
        self.assertEqual(isi(self.layar("a\r\nb\r\nc\x1b[2;1H\x1b[L")), ["a", "", "b", "c"])
        self.assertEqual(isi(self.layar("a\r\nb\r\nc\x1b[1;1H\x1b[M")), ["b", "c", "", ""])
        self.assertEqual(isi(self.layar("漢字\x1b[1;2Hx"))[0], " x字")

    def test_layar_lain(self):
        l = self.layar("shell\x1b[?1049h\x1b[Hvim")
        self.assertEqual(isi(l)[0], "vim")
        l.ukuran(6, 20)
        l.ukuran(3, 8)
        l.tulis("\x1b[?1049l$")
        self.assertEqual(isi(l)[0], "shell$")

    def test_ukuran(self):
        l = self.layar("0123456789abc\r\nx\r\ny")
        l.ukuran(2, 5)
        self.assertEqual((isi(l), l.y), (["x", "y"], 1))
        l.ukuran(4, 10)
        self.assertEqual((isi(l), l.y), (["0123456789", "abc", "x", "y"], 3))

    def test_warna(self):
        l = self.layar("\x1b[1;31mA\x1b[0;7mB\x1b[0m \x1b[48;5;21mC\x1b[38:2::1:2:3mD\x1b[m漢")
        p = [x.split(t.RS) for x in l.gambar_baris(0).split(t.US)]
        self.assertEqual(p[0], [t.DASAR[9], "000000", "1", "0", "A"])
        self.assertEqual(p[1], ["000000", t.TEKS, "0", "1", "B"])
        self.assertEqual(p[2][:2] + p[2][3:], [t.TEKS, "0000ff", "3", "C"])
        self.assertEqual(p[3], ["010203", "0000ff", "0", "4", "D"])
        self.assertEqual(p[4], [t.TEKS, "000000", str(t.LEBAR), "5", "漢"])

    def test_jawaban(self):
        self.layar("ab\x1b[6n\x1b[c")
        self.assertEqual(bytes(self.jawaban), b"\x1b[1;3R\x1b[?62;22c")

    def test_pilih(self):
        l = self.layar("satu dua\r\ntiga")
        l.pilih(0, 6, 2)
        self.assertEqual(l.salin(), "dua")
        l.pilih(0, 5, 1)
        self.assertEqual(l.salin(), "")
        l.seret(1, 2)
        self.assertEqual(l.salin(), "dua\nti")
        l.pilih(1, 0, 3)
        self.assertEqual(l.salin(), "tiga")
        l.pilih(3, 9, 2)  # tempat kosong
        l.gambar_baris(3)

    def test_acak(self):
        """Data sembarang tidak pernah membuatnya jatuh, dan kursornya tetap di dalam."""
        import random
        r = random.Random(7)
        huruf = ["\x1b[", "\x1b", ";", "?", "1", "9", "99", "漢", "\u0301", "\n", "\r", "\t", "\b", "x", "\x1b]", "\x07", "\x9b", ":"] + list("ABCDEFGHJKLMPSTXZ@bcdfghlmnrsu78")
        l = self.layar()
        for _ in range(60000):
            l.tulis(r.choice(huruf))
            if r.random() < .002:
                l.ukuran(r.randint(2, 9), r.randint(8, 30))
            if r.random() < .01:
                l.pilih(r.randint(0, 9), r.randint(0, 30), r.randint(1, 3))
                l.seret(r.randint(0, 9), r.randint(0, 30))
                l.geser(r.randint(-3, 3))
                l.salin()
            self.assertEqual(len(l.isi), l.baris)
            self.assertTrue(0 <= l.y < l.baris and 0 <= l.x < l.kolom)
            if r.random() < .05:
                for k in range(l.baris):
                    l.gambar_baris(k)

    def test_tombol(self):
        for (k, m, x, *a), mau in (((0xff52, 0, ""), b"\x1b[A"), ((0xff52, 0, "", True), b"\x1bOA"), ((0xff51, t.CTRL, ""), b"\x1b[1;5D"),
                                   ((99, t.CTRL, "c"), b"\x03"), ((98, t.ALT, "b"), b"\x1bb"), ((0xff08, 0, ""), b"\x7f"),
                                   ((0xff0d, 0, ""), b"\r"), ((0xffff, 0, ""), b"\x1b[3~"), ((0xe9, 0, "é"), "é".encode()),
                                   ((0xffbe, 0, ""), b"\x1bOP"), ((0xffc2, 0, ""), b"\x1b[15~"), ((0xffc9, 0, ""), b"\x1b[24~"),
                                   ((0xffe1, t.SHIFT, ""), b""), ((99, t.SUPER, "c"), b"")):
            self.assertEqual(t.tombol(k, m, x, *a), mau, hex(k))


class UjiProses(unittest.TestCase):
    def setUp(self):
        self.r, w = os.pipe()
        self.p = subprocess.Popen(["bash", "-c", 'exec python3 -B "$1" 3>&"$0"', str(w), str(APP / "terminal.py")], stdin=subprocess.PIPE,
                                  pass_fds=[w], env=os.environ | {"SHELL": "/bin/bash", "HOME": "/tmp", "PS1": "$ "})
        os.close(w)
        os.set_blocking(self.r, False)
        self.data = b""
        self.addCleanup(self.selesai)

    def selesai(self):
        self.p.stdin.close()
        self.p.wait(5)
        os.close(self.r)

    def suruh(self, teks):
        self.p.stdin.write(teks.encode() + b"\n")
        self.p.stdin.flush()

    def ketik(self, teks):
        for c in teks:
            self.suruh(f"tombol {0xff0d if c == chr(10) else ord(c)} 0 {'' if c == chr(10) else c.encode().hex()}")

    def tunggu(self, pola, detik=6):
        akhir = time.monotonic() + detik
        while time.monotonic() < akhir:
            try:
                self.data += os.read(self.r, 1 << 20)
            except BlockingIOError:
                time.sleep(.02)
            if re.search(pola, self.data):
                return True
        return False

    def test_shell(self):
        self.suruh("ukuran 9 61")
        self.ketik("echo a$((40+2))b; stty size; echo $TERM\n")
        self.assertTrue(self.tunggu(rb"a42b"), self.data)
        self.assertTrue(self.tunggu(rb"9 61"))
        self.assertTrue(self.tunggu(rb"xterm-256color"))
        self.suruh("tempel " + "echo te\x1bmpel\n".encode().hex())
        self.assertTrue(self.tunggu(rb"tempel"))
        self.suruh("pilih 0 0 3")
        self.suruh("salin")
        self.assertTrue(self.tunggu(rb"C [0-9a-f]+\n"))
        # Yang tersembunyi tidak mengirim gambar, dan tidak ketinggalan saat tampil lagi.
        self.suruh("tampil 0")
        time.sleep(.3)
        self.tunggu(rb"$^", .2)
        self.data = b""
        self.ketik("echo sem$((1+1))unyi\n")
        self.assertFalse(self.tunggu(rb"sem2unyi", .8))
        self.suruh("tampil 1")
        self.assertTrue(self.tunggu(rb"sem2unyi"))
        self.suruh("ngawur 1 2")
        self.ketik("exit\n")
        self.assertEqual(self.p.wait(5), 0)

    def test_banyak(self):
        mulai = time.monotonic()
        self.ketik("seq 1 200000; echo sel$((2+3))ai\n")
        self.assertTrue(self.tunggu(rb"sel5ai", 30))
        print(f"\n1,3 MB dalam {time.monotonic() - mulai:.1f} detik")
        self.ketik("cat\n")
        time.sleep(.5)
        self.suruh("tombol 99 2 63")
        self.assertTrue(self.tunggu(rb"\^C"))
        time.sleep(.3)  # yang diketik sebelum shellnya siap bisa dibuang shell itu sendiri
        self.ketik("echo hi$((3+3))up\n")
        self.assertTrue(self.tunggu(rb"hi6up"))

    def test_ditutup(self):
        self.ketik("sleep 987\n")
        time.sleep(.5)
        anak = subprocess.run(["pgrep", "-P", str(self.p.pid)], capture_output=True, text=True).stdout.split()
        self.p.stdin.close()
        self.assertEqual(self.p.wait(5), 0)
        self.assertTrue(anak and not any(Path(f"/proc/{a}").exists() for a in anak))


if __name__ == "__main__":
    unittest.main()
