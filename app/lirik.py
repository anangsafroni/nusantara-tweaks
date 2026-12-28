"""Lirik untuk lagu yang sedang diputar: dicari di sini, dibaca dan digambar compositor.

Berkas .lrc di samping lagunya atau di folder lirik pengguna dipakai lebih dulu. Selain itu judul dan artis lagu
dikirim ke sumber yang dipilih (lrclib.net, music.163.com), hanya selama "Lirik melayang" dinyalakan. Hasilnya
disimpan supaya tidak diminta dua kali.
"""
import hashlib
import http.client
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from gi.repository import Gio, GLib

import tema

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nusantara-tahoe"
HASIL = CACHE / "lirik.lrc"  # sama dengan yang dibaca lyrics_window.cpp
SIMPAN = CACHE / "lirik"
CARI = os.environ.get("NUSANTARA_TAHOE_LIRIK") or "https://lrclib.net/api/search"
CARI_NETEASE = os.environ.get("NUSANTARA_TAHOE_NETEASE") or "https://music.163.com/api"
SUMBER = {"lrclib": ("lrclib",), "semua": ("lrclib", "netease"), "netease": ("netease",), "berkas": ()}
WAKTU = re.compile(r"^\[\d+:\d+(\.\d+)?\]", re.M)
# Tambahan pada judul video yang bukan bagian dari judul lagunya.
HIASAN = re.compile(r"\s*[(\[|][^)\]|]*\b(official|video|audio|lyrics?|lirik|visuali[sz]er|mv|m/v|hd|hq|4k|karaoke|live|cover|"
                    r"remaster(ed)?)\b[^)\]|]*[)\]]?", re.I)
MAKS_SIMPAN = 500


class LirikError(Exception):
    pass


def bersihkan(judul, artis, url=""):
    """(judul, artis) seperti di katalog lagu, dari judul video seperti “Artis - Lagu (Official Video)”."""
    judul = HIASAN.sub("", judul).strip(" -–—|") or judul
    artis = re.sub(r"\s*(- Topic|VEVO|Official)$", "", artis.split(", ")[0], flags=re.I).strip()
    m = re.match(r"(.+?)\s+[-–—]\s+(.+)", judul)
    if m and url.startswith("https://open.spotify.com/"):
        judul = m[1]  # di Spotify yang di belakang garis itu versinya: “Lagu - Remastered 2009”
    elif m:
        artis, judul = m[1], m[2]
    return judul.strip(), artis.strip()


def _json(alamat, **isi):
    alamat = f"{alamat}?{urllib.parse.urlencode({k: v for k, v in isi.items() if v})}"
    try:
        with urllib.request.urlopen(urllib.request.Request(alamat, headers={"User-Agent": "lyrics-client/1.0"}), timeout=15) as j:
            return json.loads(j.read(4 << 20))
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise LirikError(f"{urllib.parse.urlparse(alamat).hostname} tidak terjangkau: {getattr(e, 'reason', e)}") from e


def _minta(**isi):
    hasil = _json(CARI, **isi)
    return [h for h in hasil if isinstance(h, dict)] if isinstance(hasil, list) else []


def pilih(hasil, detik):
    """Lirik berwaktu yang panjang lagunya paling cocok; beda jauh berarti rekaman lain dan waktunya meleset."""
    calon = []
    for h in hasil:
        teks, panjang = h.get("syncedLyrics"), h.get("duration")
        if isinstance(teks, str) and WAKTU.search(teks):
            beda = abs(panjang - detik) if detik and isinstance(panjang, (int, float)) else 0
            calon.append((beda, len(calon), teks))
    return min(calon)[2] if calon and min(calon)[0] <= 6 else ""


def polos(teks):
    """Untuk membandingkan nama: tanpa aksen, tanda baca, dan huruf besar."""
    teks = unicodedata.normalize("NFKD", teks).casefold()
    return " ".join(re.sub(r"[^\w\s]|_", " ", "".join(c for c in teks if not unicodedata.combining(c))).split())


def _isi(berkas):
    try:
        if berkas.stat().st_size < 200_000 and WAKTU.search(teks := berkas.read_text(errors="replace")):
            return teks
    except (OSError, ValueError):
        pass
    return ""


def di_folder(folder, judul, artis):
    """“Artis - Judul.lrc”, “Judul - Artis.lrc”, atau “Judul.lrc” di folder pengguna, juga di dalam subfoldernya."""
    if not folder or not polos(judul):
        return ""
    cocok = [polos(f"{artis} {judul}"), polos(f"{judul} {artis}"), polos(judul)]
    calon = []
    for n, (akar, _, nama) in enumerate(os.walk(folder)):
        calon += [(cocok.index(p), akar, b) for b in nama if b.lower().endswith(".lrc") and (p := polos(b[:-4])) in cocok]
        if n >= 2000:  # folder yang keliru dipilih, misalnya seluruh home
            break
    return next((t for _, akar, b in sorted(calon) if (t := _isi(Path(akar, b)))), "")


def dari_lrclib(judul, artis, detik):
    return pilih(_minta(track_name=judul, artist_name=artis), detik) or pilih(_minta(q=f"{artis} {judul}"), detik)


def dari_netease(judul, artis, detik):
    """Pencariannya longgar, jadi judul dan artisnya harus benar-benar cocok."""
    hasil = _json(f"{CARI_NETEASE}/search/get", type=1, limit=10, s=f"{artis} {judul}")
    calon = []
    try:
        for n, h in enumerate(hasil["result"].get("songs") or []):
            nama, beda = polos(bersihkan(h["name"], "")[0]), abs(h["duration"] / 1000 - detik)
            if beda <= 6 and polos(judul) in (nama, polos(h["name"])) and polos(artis) in [polos(a["name"]) for a in h["artists"]]:
                calon.append((beda, n, int(h["id"])))
        for _, _, nomor in sorted(calon)[:3]:
            teks = (_json(f"{CARI_NETEASE}/song/lyric", id=nomor, lv=1).get("lrc") or {}).get("lyric") or ""
            # Baris pencipta dan penata musik bukan bagian lagunya.
            teks = "\n".join(b for b in teks.splitlines() if not re.match(r"(\[[\d:.]+\])+\s*[^\]:：]{0,12}[作编制混录][^\]:：]{0,12}[:：]", b))
            if WAKTU.search(teks):
                return teks
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise LirikError(f"jawaban music.163.com tidak dikenal: {e!r}") from e
    return ""


def di_samping(url):
    """Isi berkas .lrc di sebelah berkas lagunya."""
    if url.startswith("file://"):
        try:
            return _isi(Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).with_suffix(".lrc"))
        except ValueError:
            pass
    return ""


def mungkin_lagu(lagu):
    """Tanpa artis atau dengan panjang yang bukan lagu (iklan, film, rapat): tidak ada yang dikirim."""
    return all(bersihkan(lagu["judul"], lagu["artis"], lagu["url"])) and 45 <= lagu["detik"] <= 900


def cari(lagu, sumber="lrclib", folder=""):
    """Lirik berwaktu, atau "" bila tidak ada. Memakai jaringan; panggil dari utas lain."""
    judul, artis = bersihkan(lagu["judul"], lagu["artis"], lagu["url"])
    if teks := di_samping(lagu["url"]) or di_folder(folder, judul, artis):
        return teks
    if not mungkin_lagu(lagu):
        return ""
    galat = None
    for nama in SUMBER[sumber]:
        try:
            if teks := _daring(nama, judul, artis, lagu["detik"]):
                return teks
        except LirikError as e:  # yang berikutnya mungkin masih terjangkau
            galat = e
    if galat:
        raise galat
    return ""


def _daring(nama, judul, artis, detik):
    """Dari satu sumber di internet, atau simpanannya."""
    kunci = f"{judul}\0{artis}\0{detik // 5}" + ("" if nama == "lrclib" else f"\0{nama}")
    simpan = SIMPAN / hashlib.sha256(kunci.casefold().encode()).hexdigest()[:32]
    try:
        teks = simpan.read_text()
        if teks or time.time() - simpan.stat().st_mtime < 86400:  # yang belum ada dicoba lagi besok
            return teks
    except OSError:
        pass
    teks = {"lrclib": dari_lrclib, "netease": dari_netease}[nama](judul, artis, detik)
    tema.tulis(simpan, teks)
    lama = sorted(SIMPAN.iterdir(), key=lambda p: p.stat().st_mtime)[:-MAKS_SIMPAN]
    for p in lama:
        p.unlink(missing_ok=True)
    return teks


def tulis(judul, teks):
    baris = [b for b in teks.splitlines() if not re.match(r"\[[a-z#]+:", b, re.I)]
    satu = " ".join(judul.split("\n"))
    tema.tulis(HASIL, f"[ti:{satu}]\n" + "\n".join(baris) + "\n" if teks else "")


def pesan(teks, detik):
    """Keterangan sebagai “lirik” yang hilang beberapa detik setelah posisi lagu sekarang."""
    habis = int(detik) + 6
    return f"[00:00.00]{teks}\n[{habis // 60:02}:{habis % 60:02}.00]"


class Layanan:
    """Mengikuti pemutar yang sedang berbunyi, hanya selama liriknya memang bisa tampil."""
    AWALAN, JALUR = "org.mpris.MediaPlayer2.", "/org/mpris/MediaPlayer2"

    def __init__(self, backend, bus):
        self.efek, self.bus, self.lagu, self.nomor, self.tunda = backend, bus, None, 0, 0
        self.asal = ()  # sumber dan folder liriknya
        self.mulai = 0  # saat lagunya di detik ke-0, menurut time.monotonic()
        bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged", self.JALUR, None,
                             Gio.DBusSignalFlags.NONE, self.berubah)
        self.pantau = Gio.File.new_for_path(str(tema.TWEAK)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.pantau.connect("changed", self.berubah)
        self.berubah()

    def perlu(self):
        t = self.efek.tweaks()
        return t["Notch/Lyrics"] and t["Notch/Music"] and t["Notch/Shape"] != "none"

    def berubah(self, *_):
        # Pemutar mengirim beberapa perubahan beruntun setiap ganti lagu.
        if not self.tunda:
            self.tunda = GLib.timeout_add(400, self.periksa)

    def tanya(self, nama, jalur, antarmuka, metode, args=None):
        return self.bus.call_sync(nama, jalur, antarmuka, metode, args, None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()

    def diputar(self):
        """Lagu di pemutar yang berbunyi, atau None."""
        for nama in self.tanya("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0]:
            if not nama.startswith(self.AWALAN):
                continue
            try:
                p, = self.tanya(nama, self.JALUR, "org.freedesktop.DBus.Properties", "GetAll",
                                GLib.Variant("(s)", ("org.mpris.MediaPlayer2.Player",)))
            except GLib.Error:
                continue
            m = p.get("Metadata") or {}
            artis = m.get("xesam:artist") or ""
            if p.get("PlaybackStatus") == "Playing" and m.get("xesam:title"):
                panjang, posisi = m.get("mpris:length") or 0, p.get("Position") or 0
                self.mulai = time.monotonic() - (posisi / 1_000_000 if isinstance(posisi, (int, float)) else 0)
                return {"judul": str(m["xesam:title"]), "artis": artis if isinstance(artis, str) else ", ".join(artis),
                        "detik": int(panjang) // 1_000_000 if isinstance(panjang, (int, float)) else 0,
                        "url": str(m.get("xesam:url") or "")}
        return None

    def periksa(self):
        self.tunda = 0
        try:
            lagu = self.diputar() if self.perlu() else None
        except GLib.Error as e:
            print("lirik:", e.message, file=sys.stderr, flush=True)
            return False
        t = self.efek.tweaks()
        asal = t["Notch/LyricsSource"], t["Notch/LyricsFolder"]
        if lagu and (lagu, asal) != (self.lagu, self.asal):  # yang dijeda tetap diingat
            self.lagu, self.asal = lagu, asal
            self.nomor += 1
            threading.Thread(target=self.kerja, args=(self.nomor, lagu, *asal), daemon=True).start()
        elif not self.perlu():
            self.lagu = None
        return False

    def kerja(self, nomor, lagu, *asal):
        try:
            teks, kabar = cari(lagu, *asal), "Lirik lagu ini belum tersedia"
        except (LirikError, OSError) as e:
            print("lirik:", e, file=sys.stderr, flush=True)
            teks, kabar = "", "Lirik tidak dapat diambil. Periksa internet"
        if not teks and mungkin_lagu(lagu):  # tanpa kabar, notch tampak rusak
            teks = pesan(kabar, max(0, time.monotonic() - self.mulai))
        GLib.idle_add(self.selesai, nomor, lagu, teks)

    def selesai(self, nomor, lagu, teks):
        if nomor == self.nomor:  # lagunya bisa sudah berganti selama menunggu
            tulis(lagu["judul"], teks)
        return False


def main(argv):
    """nusantara-tweaks --lirik nyala|mati|tukar"""
    import efek
    b = efek.Backend()
    if len(argv) != 1 or argv[0] not in ("nyala", "mati", "tukar"):
        sys.exit("Pakai: nusantara-tweaks --lirik nyala|mati|tukar")
    nyala = not b.tweaks()["Notch/Lyrics"] if argv[0] == "tukar" else argv[0] == "nyala"
    b.set_tweak("Notch/Lyrics", nyala)
    print("Lirik melayang", "nyala" if nyala else "mati")
    return 0
