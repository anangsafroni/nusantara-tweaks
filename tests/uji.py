"""Uji menyeluruh di pemasangan baru tiruan; dijalankan oleh run.sh."""
import http.server
import importlib.util
import importlib.machinery
import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.parse
import wave
from pathlib import Path


class Langit(http.server.BaseHTTPRequestHandler):
    """Tiruan Open-Meteo, supaya uji tidak menyentuh internet."""
    diminta, rusak = [], False

    def do_GET(self):
        Langit.diminta.append(self.path)
        hari = [f"2026-12-{27 + n}" for n in range(5)] + ["2027-01-01"]
        isi = {"results": [{"name": "Jakarta", "latitude": -6.21462, "longitude": 106.84513, "admin1": "Jakarta",
                            "country": "Indonesia"}]} if "/cari" in self.path else {"apa": 1} if Langit.rusak else {
            "current": {"temperature_2m": 26.6, "relative_humidity_2m": 87, "apparent_temperature": 31.4, "is_day": 1,
                        "weather_code": 61, "wind_speed_10m": 9.9},
            "daily": {"time": hari, "weather_code": [61, 53, 3, 95, 2, 0], "temperature_2m_max": [30.4] * 6,
                      "temperature_2m_min": [24.6] * 6}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(isi).encode())

    def log_message(self, *_):
        pass


class Syair(http.server.BaseHTTPRequestHandler):
    """Tiruan LRCLIB."""
    diminta = []

    def do_GET(self):
        Syair.diminta.append(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
        lagu = [{"duration": 300.0, "syncedLyrics": "[00:01.00]rekaman lain"}, {"duration": 201.0, "syncedLyrics": None},
                {"duration": 199.0, "syncedLyrics": "[ar:X]\n[00:01.00]Betapa hatiku\n[00:05.20]takkan pilu"}]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(lagu if "Gugur Bunga" in str(Syair.diminta[-1]) else []).encode())

    log_message = Langit.log_message


class Awan(http.server.BaseHTTPRequestHandler):
    """Tiruan NetEase."""
    def do_GET(self):
        def lagu(nomor, nama, artis, ms):
            return {"id": nomor, "name": nama, "artists": [{"name": artis}], "duration": ms}
        isi = {"lrc": {"lyric": "[00:00.00] 作词 : X\n[00:01.00]dari awan" + self.path.split("id=")[1][0]}} if "/lyric" in self.path else {
            "result": {"songs": [lagu(1, "Lagu Awan", "Orang Lain", 200000), lagu(2, "Lagu Awan (Live)", "Siápa", 290000),
                                 lagu(3, "Lagu Awan (Remastered)", "Siápa", 201000)]}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(isi).encode())

    log_message = Langit.log_message


awan = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Awan)
threading.Thread(target=awan.serve_forever, daemon=True).start()
os.environ["NUSANTARA_TAHOE_NETEASE"] = f"http://127.0.0.1:{awan.server_port}"
syair = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Syair)
threading.Thread(target=syair.serve_forever, daemon=True).start()
os.environ["NUSANTARA_TAHOE_LIRIK"] = f"http://127.0.0.1:{syair.server_port}/cari"
langit = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Langit)
threading.Thread(target=langit.serve_forever, daemon=True).start()
os.environ["NUSANTARA_TAHOE_CUACA"] = f"http://127.0.0.1:{langit.server_port}/ramal"
os.environ["NUSANTARA_TAHOE_CARI_KOTA"] = f"http://127.0.0.1:{langit.server_port}/cari"

sys.path.insert(0, "/usr/share/nusantara-tahoe/app")
import cuaca  # noqa: E402
import efek  # noqa: E402
import inti  # noqa: E402
import lirik  # noqa: E402
import suara  # noqa: E402
import tema  # noqa: E402

RUMAH = Path.home()


def potret(i):
    e = i.efek
    k = i.tema.keadaan()
    return {"tampilan": {n: k[n] for n in tema.PROPERTI} | {"wall": k["dynamicWallpaper"]}, "efek": e.effects(), "tweak": e.tweaks(),
            "shell": {n: efek.Backend().get(n) for n in efek.SHELL}, "masukan": i.masukan.snapshot(),
            "letak": tema.letak_gtk(), "suara": inti._tema_suara().get_string("theme-name"),
            "css": {g: tema.baca(tema.CONFIG / g / "gtk.css") or "" for g in ("gtk-3.0", "gtk-4.0")}}


def tunggu(syarat, detik=6):
    akhir = time.monotonic() + detik
    while time.monotonic() < akhir:
        if syarat():
            return True
        time.sleep(.1)
    return False


class Uji(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.i = inti.Inti()
        time.sleep(.5)

    def test_bolak_balik(self):
        i, awal = self.i, potret(self.i)
        self.assertEqual(i.efek.compositor(), "aktif")
        p = inti.bawaan() | {"mode": "gelap", "masukan": True, "notch": "notch"}
        self.assertEqual(i.jalankan(i.langkah(p)), [])
        s, t = i.tema.keadaan(), i.efek.tweaks()
        self.assertEqual((s["iconTheme"], s["cursorTheme"], s["systemFont"], s["isDarkMode"]),
                         ("NusantaraTahoe-dark", "MacTahoe-cursors", "Inter", True))
        self.assertEqual(s["dynamicWallpaper"], "/usr/share/nusantara-tahoe/wallpaper")
        self.assertEqual((t["Compositor/CornerRadius"], t["Compositor/Blur"], t["Window/ButtonsLeft"], t["Notch/Shape"]),
                         (26, False, True, "notch"))
        self.assertEqual({k: i.efek.effects()[k] for k in ("Minimize", "Open")}, {"Minimize": "none", "Open": "none"})
        self.assertIs(i.efek.get("dock-minimized"), False)
        # Efek pilihan sendiri bertahan; milik "Efek Genie dan Zoom" dilepas saat dimatikan.
        i.efek.set_effect("Minimize", "suck")
        i._efek(p)
        self.assertEqual(i.efek.effects()["Minimize"], "suck")
        i._efek(p | {"efek": True})
        self.assertEqual((i.efek.effects()["Minimize"], i.efek.effects()["Open"]), ("genie", "zoom"))
        i._efek(p)
        self.assertEqual((i.efek.effects()["Minimize"], i.efek.effects()["Open"]), ("none", "none"))
        self.assertEqual(Path(t["Logo/Bar"]).name, "putih.png")
        self.assertTrue((tema.LOGO.parent / "putih-gelap.png").is_file())  # dipakai compositor di atas wallpaper terang
        self.assertTrue(i.masukan.is_mac())
        self.assertEqual(tema.letak_gtk(), tema.LETAK_KIRI)
        self.assertIn("border-radius: 26px", (tema.CONFIG / "gtk-4.0/nusantara-tahoe.css").read_text())
        self.assertTrue(tunggu(lambda: inti.KUNCI.exists() and inti.KUNCI.read_text()), "layanan jalan")
        time.sleep(1)

        # Mode diganti dari luar: ikonnya ikut. Logo hitam dari versi 1.0 diganti yang mengikuti wallpaper.
        i.efek.set_tweak("Logo/Bar", str(tema.LOGO_LAMA))
        i.tema.mode(False)
        self.assertTrue(tunggu(lambda: i.efek.tweaks()["Logo/Bar"] == str(tema.LOGO)))
        self.assertEqual(i.tema.keadaan()["iconTheme"], "NusantaraTahoe")
        # Bayu menulis ulang letak tombol: dikembalikan ke kiri.
        tema.setel_letak_gtk("menu:minimize,maximize,close")
        self.assertTrue(tunggu(lambda: subprocess.run(["gsettings", "get", *tema.LETAK], capture_output=True, text=True)
                               .stdout.strip() == f"'{tema.LETAK_KIRI}'"))
        # Logo pilihan sendiri tidak ditimpa.
        i.efek.set_logo("Logo/Bar", tema.LOGO)
        sendiri = i.efek.tweaks()["Logo/Bar"]
        i.tema.mode(True)
        time.sleep(1)
        self.assertEqual(i.efek.tweaks()["Logo/Bar"], sendiri)

        # Gaya lain di atasnya; cadangan pertama tetap dipakai.
        p = inti.pilihan() | {"gaya": "golden-gate", "ikon": "nusantara", "mode": "terang", "tombol": False, "suara": False,
                              "kaca": True}
        self.assertEqual(i.jalankan(i.langkah(p)), [])
        self.assertEqual(i.tema.keadaan()["iconTheme"], "NusantaraMac")
        self.assertEqual(i.efek.tweaks()["Compositor/CornerRadius"], 16)
        self.assertTrue(i.efek.tweaks()["Compositor/Blur"])
        self.assertEqual(tema.letak_gtk(), awal["letak"])
        self.assertEqual(inti.pilihan(), p)

        # Layanan mengambil cuaca kota pilihan sendiri selama tabnya bisa tampil.
        i.efek.set_tweak("Notch/Shape", "notch")
        cuaca.pilih({"nama": "Jakarta", "lat": -6.215, "lon": 106.845, "wilayah": "Indonesia"})
        inti.mulai_layanan()
        self.assertTrue(tunggu(cuaca.HASIL.exists))

        time.sleep(.5)
        self.assertEqual(i.jalankan(i.langkah_kembali()), [])
        self.assertFalse(cuaca.KOTA.exists() or cuaca.HASIL.exists())
        time.sleep(1)
        self.assertEqual(potret(inti.Inti()), awal)
        self.assertFalse(i.ada_cadangan())
        self.assertFalse(inti.OTOMATIS.exists())
        self.assertFalse(inti.PW_PLAY.exists())
        self.assertFalse(inti.RANA.is_symlink())
        pid = int(inti.KUNCI.read_text())
        self.assertFalse(Path(f"/proc/{pid}/cmdline").exists() and b"--layanan" in Path(f"/proc/{pid}/cmdline").read_bytes())

    def test_pilihan_rusak(self):
        inti.PILIHAN.parent.mkdir(parents=True, exist_ok=True)
        inti.PILIHAN.write_text(json.dumps({"gaya": "x", "kaca": "ya", "asing": True, "notch": "island"}))
        self.assertEqual(inti.pilihan(), inti.bawaan() | {"notch": "island"})
        inti.PILIHAN.unlink()

    def test_pembantu_sesi(self):
        muat = importlib.machinery.SourceFileLoader("sesi", "/usr/libexec/nusantara-tahoe-sesi")
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("sesi", muat))
        muat.exec_module(m)
        u = m.ubah
        self.assertEqual(u("", "ani", "nusantara-tahoe"), "[Sessions]\nani=nusantara-tahoe\n")
        lama = "[Last]\nUser=budi\n\n[Sessions]\nani=gnome\nbudi=bayu-wayland\n"
        self.assertEqual(u(lama, "ani", "nusantara-tahoe"), lama.replace("ani=gnome", "ani=nusantara-tahoe"))
        self.assertEqual(u(lama, "cici", "nusantara-tahoe"), lama + "cici=nusantara-tahoe\n")

    def test_ikon(self):
        """Ikon Dock dan folder ketemu lewat tema kita, bukan ikon kosong."""
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
        for nama in ("NusantaraTahoe", "NusantaraTahoe-dark", "NusantaraMac", "NusantaraMac-dark"):
            t = Gtk.IconTheme(theme_name=nama)
            for ikon in ("folder", "user-trash", "system-file-manager", "utilities-terminal", "preferences-system",
                         "firefox", "view-app-grid", "accessories-calculator"):
                f = t.lookup_icon(ikon, None, 64, 1, 0, 0).get_file()
                self.assertTrue(f and any(x in f.get_path() for x in ("Nusantara", "MacTahoe")), (nama, ikon, f and f.get_path()))
        self.assertTrue(t.has_icon("id.igos.NusantaraTahoe"))

    def test_cuaca(self):
        self.assertEqual(cuaca.cari("jakarta"), [{"nama": "Jakarta", "lat": -6.215, "lon": 106.845, "wilayah": "Indonesia"}])
        sebelum = len(Langit.diminta)
        cuaca.ambil()  # tanpa kota: tidak ada yang diminta
        self.assertEqual((len(Langit.diminta), cuaca.terakhir()), (sebelum, None))
        cuaca.pilih({"nama": 'Kota "A", B', "lat": 1.5, "lon": 2.5, "wilayah": ""})
        cuaca.ambil()
        self.assertIn("latitude=1.5&longitude=2.5", Langit.diminta[-1])
        c = cuaca.terakhir()
        self.assertEqual((efek.ini_list(c["Kota"]), c["Suhu"], c["Teks"], c["Siang"]), (['Kota "A", B'], "27", "Hujan ringan", "true"))
        hari = efek._ini(cuaca.HASIL)
        self.assertEqual([hari[f"Hari{n}"]["Nama"] for n in range(1, 6)], ["Sen", "Sel", "Rab", "Kam", "Jum"])
        self.assertEqual(hari["Hari3"]["Kode"], "95")
        self.assertFalse(cuaca.basi())
        Langit.rusak = True
        lama = cuaca.HASIL.read_text()
        self.assertRaises(cuaca.CuacaError, cuaca.ambil)
        Langit.rusak = False
        self.assertEqual(cuaca.HASIL.read_text(), lama)
        cuaca.pilih(None)
        self.assertEqual((cuaca.kota(), cuaca.terakhir()), (None, None))

    def test_tab_notch(self):
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        for isi, mau in (("", ("utama", "cuaca", "kontrol", "suara", "cermin", "terminal", "rekam", "jadwal")), ("[Notch]\nTabs=pintasan, x, utama, pintasan\n", ("pintasan", "utama")),
                         ("[Notch]\nTabs=@Invalid()\n", ("utama",))):
            tema.tulis(berkas, isi)
            self.assertEqual(self.i.efek.tweaks()["Notch/Tabs"], mau)
        berkas.unlink() if semula is None else tema.tulis(berkas, semula)

    def test_tab_baru_sekali(self):
        import layanan
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        def tanda(*ada):
            for t in layanan.TAB_BARU:
                tema.tulis(tema.STATE / t, "") if t in ada else (tema.STATE / t).unlink(missing_ok=True)
        for ada, mau in (((), ("pintasan", "utama", "suara", "cermin", "terminal", "rekam", "jadwal")), (("tab-1.2", "tab-2.0"), ("pintasan", "utama", "rekam", "jadwal"))):
            tanda(*ada)
            tema.tulis(berkas, "[Notch]\nTabs=pintasan, utama\n")
            layanan.tambah_tab()
            self.assertEqual(self.i.efek.tweaks()["Notch/Tabs"], mau)
        self.i.efek.set_tweak("Notch/Tabs", ("utama",))  # dimatikan pengguna: tidak kembali lagi
        layanan.tambah_tab()
        self.assertEqual(self.i.efek.tweaks()["Notch/Tabs"], ("utama",))
        berkas.unlink() if semula is None else tema.tulis(berkas, semula)

    def test_judul_lirik(self):
        for judul, artis, mau in (("Gugur Bunga", "Ismail Marzuki, X", ("Gugur Bunga", "Ismail Marzuki")),
                                  ("Dewa 19 - Kangen (Official Music Video) [HD]", "Aquarius Musikindo", ("Kangen", "Dewa 19")),
                                  ("Kangen | Official Audio", "Dewa 19 - Topic", ("Kangen", "Dewa 19")),
                                  ("Lagu (Bagian Dua)", "A", ("Lagu (Bagian Dua)", "A"))):
            self.assertEqual(lirik.bersihkan(judul, artis), mau)
        self.assertEqual(lirik.bersihkan("Let It Be - Remastered 2009", "The Beatles", "https://open.spotify.com/album/x"),
                         ("Let It Be", "The Beatles"))

    def test_kabar_lirik(self):
        """Lagu yang tidak ada di katalog diberi kabar; yang bukan lagu tidak."""
        layanan = lirik.Layanan.__new__(lirik.Layanan)
        layanan.nomor, layanan.mulai = 1, time.monotonic() - 70
        lagu = {"judul": "Tidak Terdaftar", "artis": "Siapa", "detik": 262, "url": ""}
        for ubah, mau in (({}, "[ti:Tidak Terdaftar]\n[00:00.00]Lirik lagu ini belum tersedia\n[01:16.00]\n"), ({"detik": 4000}, "")):
            layanan.kerja(1, lagu | ubah)
            while lirik.GLib.MainContext.default().iteration(False):
                pass
            self.assertEqual(lirik.HASIL.read_text(), mau)

    def test_cari_lirik(self):
        lagu = {"judul": "Gugur Bunga (Official Video)", "artis": "Ismail Marzuki", "detik": 200, "url": ""}
        Syair.diminta.clear()
        self.assertIn("Betapa hatiku", lirik.cari(lagu))
        self.assertEqual(Syair.diminta, [{"track_name": ["Gugur Bunga"], "artist_name": ["Ismail Marzuki"]}])
        self.assertIn("Betapa hatiku", lirik.cari(lagu))  # dari simpanan
        self.assertEqual(len(Syair.diminta), 1)
        # Bukan lagu: tidak ada yang dikirim.
        for beda in ({"detik": 4000}, {"detik": 0}, {"artis": ""}):
            self.assertEqual(lirik.cari(lagu | {"judul": "Rapat"} | beda), "")
        self.assertEqual(len(Syair.diminta), 1)
        self.assertEqual(lirik.pilih([{"duration": 300, "syncedLyrics": "[00:01.00]a"}, {"duration": "x"}], 200), "")
        berkas = RUMAH / "lagu saya.mp3"
        berkas.with_suffix(".lrc").write_text("[00:02.00]dari samping")
        self.assertEqual(lirik.cari(lagu | {"url": berkas.as_uri()}), "[00:02.00]dari samping")
        lirik.tulis("A\nB", "[ti:lain]\n[00:02.00]x")
        self.assertEqual(lirik.HASIL.read_text(), "[ti:A B]\n[00:02.00]x\n")

    def test_sumber_lirik(self):
        lagu = {"judul": "Lagu Awan", "artis": "Siapa", "detik": 200, "url": ""}
        self.assertEqual(lirik.cari(lagu), "")
        self.assertEqual(lirik.cari(lagu, "semua"), "[00:01.00]dari awan3")
        self.assertEqual(lirik.cari(lagu | {"artis": "Bukan"}, "netease"), "")
        folder = RUMAH / "Lirik"
        (folder / "dalam").mkdir(parents=True)
        (folder / "dalam/SIAPA - Lagu, Awan!.lrc").write_text("[00:03.00]milik sendiri")
        (folder / "Lagu Awan.lrc").write_text("[00:03.00]artisnya tidak disebut")
        self.assertEqual(lirik.cari(lagu, "berkas", str(folder)), "[00:03.00]milik sendiri")
        # Tanpa internet memang tidak ada yang diminta.
        n = len(Syair.diminta)
        self.assertEqual(lirik.cari(lagu | {"judul": "Gugur Bunga"}, "berkas", str(folder)), "")
        self.assertEqual(len(Syair.diminta), n)
        # Satu sumber mati: yang lain tetap dipakai.
        asli, lirik.CARI = lirik.CARI, "http://127.0.0.1:1/x"
        self.addCleanup(setattr, lirik, "CARI", asli)
        self.assertEqual(lirik.cari(lagu | {"detik": 197}, "semua"), "[00:01.00]dari awan3")

    def test_setelan_lirik(self):
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        self.addCleanup(lambda: berkas.unlink() if semula is None else tema.tulis(berkas, semula))
        ubah = {"Size": 40, "X": 0, "Y": 25, "Color": "#ffcc00", "Font": "Noto Serif", "Source": "semua", "Folder": str(RUMAH)}
        for k, v in ubah.items():
            self.i.efek.set_tweak(f"Notch/Lyrics{k}", v)
        t = efek.Backend().tweaks()
        self.assertEqual({k: t[f"Notch/Lyrics{k}"] for k in ubah}, ubah)
        tema.tulis(berkas, "[Notch]\nLyricsSize=900\nLyricsColor=merah\nLyricsSource=x\nLyricsFolder=/tidak/ada\n")
        t = efek.Backend().tweaks()
        self.assertEqual([t[f"Notch/Lyrics{k}"] for k in ("Size", "Color", "Source", "Folder")], [60, "#ffffff", "lrclib", ""])

    def test_teleprompter(self):
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        self.addCleanup(lambda: berkas.unlink() if semula is None else tema.tulis(berkas, semula))
        naskah = RUMAH / 'Pidato, "Madiun"; 1.txt'
        naskah.write_text("Selamat pagi semuanya")

        def jalan(*a):
            return subprocess.run(["nusantara-tweaks", "--teleprompter", *a], capture_output=True, text=True)
        r = jalan("nyala", f"berkas={naskah}", "kecepatan=999", "ukuran=33", "warna=#ffd60a")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = efek.Backend().tweaks()
        mau = [True, str(naskah), 300, 33, "#ffd60a"]
        kunci = ["Notch/Prompter" + k for k in ("", "File", "Speed", "Size", "Color")]
        self.assertEqual([t[k] for k in kunci], mau)
        self.i.efek.set_tweak("Notch/Width", 150)  # setelan lain tidak merusak jalurnya
        self.assertEqual([efek.Backend().tweaks()[k] for k in kunci], mau)
        for salah in ("warna=merah", "ukuran=x", "berkas=/tidak/ada", "apa"):
            self.assertNotEqual(jalan(salah).returncode, 0, salah)
        self.assertEqual(jalan("tukar").stdout.splitlines()[0], "Teleprompter mati")
        import halaman_teleprompter as h
        self.assertEqual(h.baca(str(naskah)), "Selamat pagi semuanya")
        naskah.write_bytes(b"caf\xe9")
        self.assertEqual(h.baca(str(naskah)), "café")
        naskah.write_bytes(b"a\0b")
        self.assertIsNone(h.baca(str(naskah)))

    def test_cermin(self):
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        self.addCleanup(lambda: berkas.unlink() if semula is None else tema.tulis(berkas, semula))
        import cermin
        folder = RUMAH / 'Rekaman, "saya"; 1'
        folder.mkdir()

        def jalan(*a):
            return subprocess.run(["nusantara-tweaks", "--cermin", *a], capture_output=True, text=True)
        kunci = ["Notch/" + k for k in ("MirrorFloat", "MirrorSize", "MirrorX", "MirrorY", "VideoFolder")]
        r = jalan("melayang", "ukuran=999", "x=12.5", "y=-3", f"folder={folder}")
        self.assertEqual(r.returncode, 0, r.stderr)
        mau = [True, 300, 12.5, 0.0, str(folder)]
        self.assertEqual([efek.Backend().tweaks()[k] for k in kunci], mau)
        self.i.efek.set_tweak("Notch/Width", 150)  # setelan lain tidak merusak jalurnya
        self.assertEqual([efek.Backend().tweaks()[k] for k in kunci], mau)
        self.assertEqual(cermin.folder_video(), folder)
        for salah in ("ukuran=x", "x=nan", "folder=/tidak/ada", "apa"):
            self.assertNotEqual(jalan(salah).returncode, 0, salah)
        # Panggilan dari notch: keduanya sekaligus.
        self.assertEqual(jalan("menempel", "x=40.0", "y=5.5", "--teleprompter", "nyala", "ukuran=30").returncode, 0)
        t = efek.Backend().tweaks()
        self.assertEqual([t[k] for k in ("Notch/MirrorFloat", "Notch/MirrorX", "Notch/Prompter", "Notch/PrompterSize")],
                         [False, 40.0, True, 30])
        # Flashdisk dicabut: ke Video/Kamera dulu, pilihannya tetap tersimpan.
        folder.rmdir()
        self.assertEqual(cermin.folder_video(), cermin.folder_bawaan())
        self.assertEqual(efek.Backend().tweaks()["Notch/VideoFolder"], str(folder))
        self.assertEqual(jalan("folder=").returncode, 0)
        self.assertEqual(cermin.pilihan_folder(), "")

    def test_kamera_besar_ke_folder_pilihan(self):
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        self.addCleanup(lambda: berkas.unlink() if semula is None else tema.tulis(berkas, semula))
        folder = RUMAH / "Hasil, rekaman"
        folder.mkdir()
        self.i.efek.set_tweak("Notch/VideoFolder", str(folder))
        r, w = os.pipe()
        p = subprocess.Popen(["bash", "-c", 'exec python3 "$@" 3>&"$0"', str(w), "/usr/share/nusantara-tahoe/app/kamera.py",
                              "--besar", "videotestsrc", "is-live=true", "!", "video/x-raw,width=1280,height=720,framerate=30/1"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, pass_fds=(w,))
        os.close(w)
        gambar = 1280 * 720 * 4
        with open(r, "rb") as f:
            self.assertEqual(len(f.read(gambar * 2)), gambar * 2)
            buang = threading.Thread(target=lambda: [None for _ in iter(lambda: f.read(gambar), b"")], daemon=True)
            buang.start()
            p.stdin.write("rekam\n")
            p.stdin.flush()
            self.assertEqual(p.stdout.readline(), "mulai\n")
            time.sleep(1.5)
            p.stdin.close()
            kata, _, jalur = p.stdout.readline().rstrip("\n").partition(" ")
            self.assertEqual((kata, Path(jalur).parent), ("video", folder))
            self.assertGreater(Path(jalur).stat().st_size, 1000)
            self.assertEqual(p.wait(10), 0)
            buang.join(5)
        p.stdout.close()

    def test_kamera(self):
        """Foto dan video dari gambar buatan; mikrofon tidak ada di sini, jadi videonya tanpa suara."""
        r, w = os.pipe()
        p = subprocess.Popen(["bash", "-c", 'exec python3 "$@" 3>&"$0"', str(w), "/usr/share/nusantara-tahoe/app/kamera.py",
                              "videotestsrc", "is-live=true", "!", "video/x-raw,width=1280,height=720,framerate=30/1"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, pass_fds=(w,))
        os.close(w)
        gambar = 640 * 360 * 4
        with open(r, "rb") as f:
            self.assertEqual(len(f.read(gambar * 3)), gambar * 3)
            buang = threading.Thread(target=lambda: [None for _ in iter(lambda: f.read(gambar), b"")], daemon=True)
            buang.start()
            jawab = []
            for perintah in ("foto", "rekam", None, "berhenti"):
                if perintah is None:
                    time.sleep(1.5)
                    continue
                p.stdin.write(perintah + "\n")
                p.stdin.flush()
                jawab.append(p.stdout.readline().rstrip("\n").partition(" "))
                if perintah == "rekam":
                    self.assertEqual(jawab.pop()[0], "mulai")
            self.assertEqual([j[0] for j in jawab], ["foto", "video"])
            for _, _, jalur in jawab:
                self.assertGreater(Path(jalur).stat().st_size, 1000)
            p.stdin.close()  # compositor hilang: selesai sendiri
            self.assertEqual(p.wait(10), 0)
            buang.join(5)
        p.stdout.close()

    def test_layanan_lirik(self):
        """Layanan yang sebenarnya, dengan pemutar tiruan di bus."""
        pemutar = subprocess.Popen([sys.executable, str(Path(os.environ["SINI"]) / "mock_pemutar.py")])
        self.addCleanup(pemutar.wait)
        self.addCleanup(pemutar.kill)
        berkas = efek.config_dir() / "tweak.conf"
        semula = tema.baca(berkas)
        lirik.HASIL.unlink(missing_ok=True)
        inti.mulai_layanan()
        self.addCleanup(inti.hentikan_layanan)
        time.sleep(1.5)
        self.assertFalse(lirik.HASIL.exists())  # belum dinyalakan
        self.i.efek.set_tweak("Notch/Shape", "notch")
        r = subprocess.run(["nusantara-tweaks", "--lirik", "tukar"], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "Lirik melayang nyala", r.stderr)
        self.assertTrue(tunggu(lambda: (tema.baca(lirik.HASIL) or "").startswith("[ti:Gugur Bunga]\n[00:01.00]")))
        berkas.unlink() if semula is None else tema.tulis(berkas, semula)

    def test_suara_sendiri(self):
        def rekam(nama, detik):
            with wave.open(str(RUMAH / nama), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(b"\0\1" * (8000 * detik))
            return str(RUMAH / nama)
        s = suara.Setelan()
        asli = rekam("Ting 100% baru.WAV", 1)
        s.ganti("bell", asli)
        Path(asli).unlink()
        s = suara.Setelan()
        self.assertEqual((Path(s.berkas("bell")).name, s.judul("bell")), ("bell.wav", "Ting 100% baru.WAV"))
        self.assertTrue(s.berkas("service-login").startswith(suara.TEMA))
        with self.assertRaises(suara.SuaraError):
            s.ganti("bell", rekam("panjang.wav", 40))
        (RUMAH / "bukan.mp3").write_text("bukan suara")
        with self.assertRaises(suara.SuaraError):
            s.ganti("bell", str(RUMAH / "bukan.mp3"))
        self.assertTrue(Path(s.berkas("bell")).is_file())
        s.bawaan("bell")
        self.assertEqual(suara.Setelan().berkas("bell"), f"{suara.TEMA}/bell.oga")
        self.assertEqual(list(Path(suara.SENDIRI).iterdir()), [])
        r = subprocess.run(["nusantara-tweaks", "--suara", "--ganti", "bell", rekam("t.wav", 1)], capture_output=True, text=True)
        self.assertEqual((r.returncode, suara.Setelan().judul("bell")), (0, "t.wav"), r.stderr)
        r = subprocess.run(["nusantara-tweaks", "--suara", "--coba", "bell"], capture_output=True, text=True, timeout=20)
        self.assertNotIn("Gagal", r.stderr)
        subprocess.run(["nusantara-tweaks", "--suara", "--bawaan", "bell"], check=True)

    def test_ambil_alih(self):
        """Layanan suara versi terpisah dihentikan dan tidak dimulai lagi; layanan kita sendiri tidak dianggap lama."""
        self.assertFalse(suara.alat_lama())
        palsu = RUMAH / "suara-nusantara"
        palsu.write_text("import time; time.sleep(60)")
        p = subprocess.Popen([sys.executable, str(palsu), "--layanan"])
        Path(suara.KUNCI).write_text(str(p.pid))
        os.makedirs(os.path.dirname(suara.AUTO_LAMA), exist_ok=True)
        Path(suara.AUTO_LAMA).write_text("[Desktop Entry]\n")
        threading.Thread(target=p.wait, daemon=True).start()
        self.assertTrue(suara.alat_lama())
        suara.ambil_alih()
        self.assertTrue(tunggu(lambda: p.poll() is not None))
        self.assertFalse(suara.alat_lama())

    def test_nama_dan_pembantu(self):
        self.assertEqual(os.path.realpath("/usr/bin/nusantara-tweaks"), os.path.realpath("/usr/bin/nusantara-tahoe"))
        aturan = Path("/usr/share/polkit-1/actions/id.igos.NusantaraTahoe.policy").read_text()
        import daya
        for p in (inti.PEMBANTU, daya.PEMBANTU):
            self.assertIn(f">{p}<", aturan)
            self.assertTrue(os.access(p, os.X_OK), p)
        self.assertIn(f"ExecStart={daya.PEMBANTU} jaga\n", Path("/usr/lib/systemd/system/nusantara-tidur.service").read_text())
        r = subprocess.run(["nusantara-tweaks", "--tidur"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("belum diterapkan", r.stdout)
        r = subprocess.run([daya.PEMBANTU, "atur", "jaga=1"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(daya.SIMPANAN.exists())

    def test_jadwal(self):
        import jadwal

        def jalan(*a):
            return subprocess.run(["nusantara-tweaks", "--jadwal", *a], capture_output=True, text=True)
        besok = int(time.time()) // 3600 * 3600 + 90000
        r = jalan("tambah", "judul=Rapat, RTIK; @kantor", f"mulai={besok}", "ingat=30")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Rapat, RTIK; @kantor", r.stdout)
        (folder,) = jadwal.AKAR.iterdir()
        self.assertTrue((folder / "displayname").read_text() and (folder / "color").read_text())
        (berkas,) = folder.glob("*.ics")
        self.assertIn("TRIGGER:-PT30M", berkas.read_text())
        # Berulang, sehari penuh, dibatalkan, rusak, dan kalender langganan.
        acara = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:{0}\r\nSUMMARY:{0}\r\n{1}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        (folder / "u.ics").write_text(acara.format("Senam", "DTSTART:20260101T070000\r\nRRULE:FREQ=WEEKLY"))
        (folder / "b.ics").write_text(acara.format("Batal", time.strftime("DTSTART:%Y%m%dT%H%M%S", time.localtime(besok)) + "\r\nSTATUS:CANCELLED"))
        (folder / "r.ics").write_text("bukan kalender")
        lain = jadwal.AKAR / "langganan"
        lain.mkdir()
        (lain / "subscription").write_text("https://contoh.invalid")
        (lain / "l.ics").write_text(acara.format("Libur", time.strftime("DTSTART;VALUE=DATE:%Y%m%d", time.localtime(besok + 86400))))
        isi = {x[2]: x for x in jadwal.mendatang()}
        self.assertEqual(set(isi), {"Rapat, RTIK; @kantor", "Senam", "Libur"})
        self.assertEqual({k: v[5] for k, v in isi.items()}, {"Rapat, RTIK; @kantor": True, "Senam": False, "Libur": False})
        self.assertEqual(isi["Rapat, RTIK; @kantor"][0], besok)
        self.assertEqual(time.localtime(isi["Senam"][0])[3:5], (7, 0))
        self.assertTrue(isi["Libur"][3])
        # Yang salah ditolak, dan notch diberi tahu.
        self.assertNotEqual(jalan("tambah", "judul=Lama", "mulai=1000").returncode, 0)
        self.assertIn("Galat=Waktunya sudah lewat", jadwal.HASIL.read_text())
        for kunci in ("langganan/l.ics", "../x.ics", f"{folder.name}/../langganan/l.ics", f"{folder.name}/tidak.ics"):
            self.assertNotEqual(jalan("hapus", "kunci=" + kunci).returncode, 0, kunci)
        self.assertTrue((lain / "l.ics").exists())
        self.assertEqual(jalan("hapus", f"kunci={folder.name}/{berkas.name}").returncode, 0)
        self.assertFalse(berkas.exists())
        self.assertNotIn("RTIK", jadwal.HASIL.read_text())

    def test_perekam(self):
        skrip = "/usr/share/nusantara-tahoe/app/perekam.py"
        import perekam

        def rekam(akhir):
            p = subprocess.Popen(["python3", skrip, "audiotestsrc", "is-live=true"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            self.assertEqual(p.stdout.readline(), "mulai\n")
            time.sleep(1.4)
            akhir(p)
            sisa = p.stdout.read().splitlines()
            self.assertEqual(p.wait(10), 0)
            p.stdout.close()
            self.assertTrue(sisa[0].startswith("kuat 0."))
            kata, _, jalur = sisa[-1].partition(" ")
            self.assertEqual(kata, "berkas")
            self.assertEqual(perekam.lama(jalur), 1)
            return jalur
        # Disuruh, compositor-nya hilang, atau sesinya berakhir: berkasnya tetap utuh.
        hasil = [rekam(lambda p: (p.stdin.write("berhenti\n"), p.stdin.close())), rekam(lambda p: p.stdin.close()), rekam(lambda p: p.terminate())]
        self.assertEqual(len(set(hasil)), 3)
        self.assertIn("Jumlah=3", perekam.DAFTAR.read_text())
        r = subprocess.run(["python3", skrip, "--putar", hasil[0]], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run(["python3", skrip], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)  # tanpa mikrofon
        self.assertTrue(r.stdout.startswith("gagal "), r.stdout)

    def test_terbaru(self):
        import terbaru
        from gi.repository import Gio, GLib
        dokumen = RUMAH / 'Laporan, "akhir".pdf'
        dokumen.write_text("x")
        rahasia = RUMAH / ".rahasia"
        rahasia.write_text("x")
        self.assertEqual(terbaru.dari_perintah(["app", "/etc/passwd", str(rahasia), dokumen.as_uri(), "--x"]), [str(dokumen)])
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                      GLib.Variant("(su)", ("org.bayu.AppRuntime", 4)), None, 0, -1, None)
        terbaru.BERKAS.unlink(missing_ok=True)
        layanan = terbaru.Layanan(bus)
        app = RUMAH / ".local/share/applications/uji-terbaru.desktop"
        app.parent.mkdir(parents=True, exist_ok=True)
        app.write_text("[Desktop Entry]\nType=Application\nName=Uji\nExec=sleep %f\n")
        p = subprocess.Popen(["python3", "-c", "import time; time.sleep(5)", str(dokumen)])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

        def jalan(detik):
            putaran = GLib.MainLoop()
            GLib.timeout_add(int(detik * 1000), putaran.quit)
            putaran.run()
        jalan(.3)
        bus.emit_signal(None, "/AppRuntime", "org.bayu.AppRuntime", "applicationLaunched", GLib.Variant("(su)", ("uji-terbaru", p.pid)))
        jalan(.6)
        self.assertEqual(terbaru.baca()[:2], (["uji-terbaru"], [str(dokumen)]))
        self.assertEqual(terbaru.BERKAS.stat().st_mode & 0o777, 0o600)
        self.assertEqual(subprocess.run(["nusantara-tweaks", "--terbaru", "hapus"], capture_output=True).returncode, 0)
        self.assertEqual(terbaru.baca()[:2], ([], []))
        del layanan

    def test_paksa_keluar(self):
        import paksa_keluar as pk
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        kode = ("import gi; gi.require_version('Gtk','4.0'); from gi.repository import Gtk\n"
                "a=Gtk.Application(application_id='id.uji.Macet'); a.connect('activate', lambda a: Gtk.ApplicationWindow(application=a, title='Macet').present()); a.run()")
        p = subprocess.Popen([sys.executable, "-c", kode])

        def ada():
            return pk.saring(json.loads(pk.panggil(bus, pk.JENDELA, "ListWindows")))
        self.assertTrue(tunggu(lambda: p.pid in (ada() or {})), "jendelanya tidak terdaftar dengan nomor prosesnya")
        self.assertEqual(ada()[p.pid], ("id.uji.Macet", "Macet"))
        pk.akhiri(bus, p.pid, "bukan ini", "id.uji.Macet")  # nomornya sudah dipakai proses lain
        self.assertIsNone(p.poll())
        pk.akhiri(bus, p.pid, pk.mulai(p.pid), "id.uji.Macet")
        self.assertEqual(p.wait(5), -9)
        self.assertIsNone(pk.saring([{"role": "normal"}]))  # compositor lama

    def test_versi(self):
        r = subprocess.run(["nusantara-tweaks", "--versi"], capture_output=True, text=True)
        self.assertRegex(r.stdout, r"^Nusantara Tweaks \d+\.\d+\.\d+, oleh Anang Safroni$")

    def test_suara(self):
        r = subprocess.run(["nusantara-tweaks", "--suara", "--coba", "masuk"], capture_output=True, text=True, timeout=20)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "service-login"), r.stderr)
        self.assertNotIn("Gagal", r.stderr)


if __name__ == "__main__":
    unittest.main()
