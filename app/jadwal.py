"""Jadwal di notch. Acaranya disimpan di Kalender Bayu, jadi tampil juga di sana dan diingatkan oleh pengingatnya.

    nusantara-tweaks --jadwal                                     yang akan datang
    nusantara-tweaks --jadwal tambah judul=Rapat mulai="2026-12-29 14:00" [ingat=10] [lama=60]
    nusantara-tweaks --jadwal hapus kunci=KALENDER/BERKAS.ics

Mulai boleh juga berupa detik sejak 1970; ingat dalam menit sebelum mulai (-1: tanpa pengingat). Daftar untuk notch
ditulis ke ~/.cache/nusantara-tahoe/jadwal.conf setiap kali perintah ini dijalankan.
"""
import fcntl
import math
import os
import sys
import time
import uuid
from pathlib import Path

import gi

gi.require_version("ICalGLib", "3.0")
from gi.repository import Gio, GLib, ICalGLib as IG  # noqa: E402

import cuaca  # noqa: E402
import efek  # noqa: E402

AKAR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "bayu-calendar/calendars"
HASIL = cuaca.HASIL.with_name("jadwal.conf")
HARI, MAKS = 14, 4  # sampai dua minggu ke depan; MAKS sama dengan kMaxEvents di notch_window.cpp
PAKAI = __doc__.split("\n\n")[1]


class JadwalError(Exception):
    pass


def kalender():
    """[(folder, hanya-baca)], urut nama."""
    def nama(f):
        try:
            return (f / "displayname").read_text(errors="replace").strip()
        except OSError:
            return f.name
    ada = [f for f in AKAR.glob("*") if f.is_dir() and not f.name.startswith(".")] if AKAR.is_dir() else []
    return [(f, (f / "subscription").exists()) for f in sorted(ada, key=lambda f: (nama(f).casefold(), f.name))]


def komponen(induk, jenis):
    c = induk.get_first_component(jenis)
    while c:
        yield c
        c = induk.get_next_component(jenis)


def _detik(waktu):
    """Waktu iCalendar sebagai detik; yang mengambang berarti jam di komputer ini."""
    if waktu.get_timezone() or waktu.is_utc():
        return waktu.as_timet_with_zone(waktu.get_timezone() or IG.Timezone.get_utc_timezone())
    return time.mktime((waktu.get_year(), waktu.get_month(), waktu.get_day(), waktu.get_hour(), waktu.get_minute(),
                        waktu.get_second(), 0, 0, -1))


def kejadian(berkas, dari, sampai):
    """[(mulai, selesai, judul, seharian, berulang)] dari satu berkas acara dalam rentang itu."""
    induk = IG.Component.new_from_string(berkas.read_text(errors="replace"))
    if not induk:
        return []
    acara = list(komponen(induk, IG.ComponentKind.VEVENT_COMPONENT))
    diganti = {_detik(a.get_recurrenceid()) for a in acara if a.get_first_property(IG.PropertyKind.RECURRENCEID_PROPERTY)}
    hasil = []
    for a in acara:
        status = a.get_first_property(IG.PropertyKind.STATUS_PROPERTY)
        if status and status.get_status() == IG.PropertyStatus.CANCELLED:
            continue
        mulai = a.get_dtstart()
        if not mulai or mulai.is_null_time():
            continue
        judul, seharian = (a.get_summary() or "").strip() or "Tanpa judul", mulai.is_date()
        ulang = any(a.get_first_property(p) for p in (IG.PropertyKind.RRULE_PROPERTY, IG.PropertyKind.RDATE_PROPERTY))
        sendiri = bool(a.get_first_property(IG.PropertyKind.RECURRENCEID_PROPERTY))
        lama = max(0, _detik(a.get_dtend()) - _detik(mulai)) if a.get_dtend() and not a.get_dtend().is_null_time() else 0
        if not ulang or sendiri:
            m = _detik(mulai)
            if m < sampai and m + max(lama, 1) > dari:
                hasil.append((m, m + lama, judul, seharian, bool(diganti)))
            continue
        ambang = not (mulai.get_timezone() or mulai.is_utc())

        def satu(_k, rentang, *_):
            m = rentang.get_start()
            if ambang:  # pustakanya menghitung jam mengambang sebagai UTC
                m = time.mktime((*time.gmtime(m)[:6], 0, 0, -1))
            if m not in diganti and m < sampai and m + max(lama, 1) > dari:
                hasil.append((m, m + lama, judul, seharian, True))
        utc = IG.Timezone.get_utc_timezone()
        a.foreach_recurrence(IG.Time.new_from_timet_with_zone(int(dari - lama) - 86400, 0, utc),
                             IG.Time.new_from_timet_with_zone(int(sampai) + 86400, 0, utc), satu)
    return hasil


def mendatang(kini=None, hari=HARI):
    """Acara yang belum selesai, terdekat dulu: (mulai, selesai, judul, seharian, kunci, bisa dihapus)."""
    kini, hasil = kini or time.time(), []
    for folder, terkunci in kalender():
        for berkas in folder.glob("*.ics"):
            if berkas.name.startswith("."):
                continue
            try:
                for m, s, judul, seharian, ulang in kejadian(berkas, kini, kini + hari * 86400):
                    hasil.append((m, s, judul, seharian, f"{folder.name}/{berkas.name}", not (terkunci or ulang)))
            except (OSError, GLib.Error, TypeError, ValueError, OverflowError) as e:  # TypeError: bukan iCalendar
                print(f"dilewati: {berkas.name}: {e}", file=sys.stderr)
    return sorted(hasil, key=lambda x: (x[0], x[2]))


def segarkan(galat=""):
    def teks(t):
        t = " ".join(t.split())
        return efek.ini_text([("@" if t.startswith("@") else "") + t])
    isi = [f"[Umum]\nWaktu={time.time():.0f}\nGalat={teks(galat) if galat else ''}\n"]
    for n, (m, _, judul, seharian, kunci, bisa) in enumerate(mendatang()[:MAKS], 1):
        isi.append(f"[Jadwal{n}]\nJudul={teks(judul)}\nMulai={m:.0f}\nSeharian={str(seharian).lower()}\n"
                   f"Kunci={teks(kunci)}\nHapus={str(bisa).lower()}\n")
    efek._write(HASIL, "".join(isi))


def tujuan():
    """Kalender “Jadwal”, atau kalender pertama yang bisa ditulisi; dibuat bila belum ada satu pun."""
    bisa = [f for f, terkunci in kalender() if not terkunci]
    for f in bisa:
        try:
            if (f / "displayname").read_text().strip() == "Jadwal":
                return f
        except OSError:
            pass
    if bisa:
        return bisa[0]
    f = AKAR / str(uuid.uuid4())
    f.mkdir(parents=True)
    (f / "displayname").write_text("Jadwal\n")
    (f / "color").write_text("#ff453a\n")
    return f


def tambah(judul, mulai, ingat=10, lama=60):
    judul = " ".join("".join(c if c.isprintable() else " " for c in judul).split())[:200]
    if not judul:
        raise JadwalError("Judulnya masih kosong")
    if mulai < time.time() - 60:
        raise JadwalError("Waktunya sudah lewat")
    acara = IG.Component.new_vevent()
    kini = IG.Time.new_from_timet_with_zone(int(time.time()), 0, IG.Timezone.get_utc_timezone())
    nomor = str(uuid.uuid4())
    acara.add_property(IG.Property.new_uid(nomor))
    for buat in (IG.Property.new_dtstamp, IG.Property.new_created, IG.Property.new_lastmodified):
        acara.add_property(buat(kini))

    def waktu(d):  # mengambang: jam yang tertulis tetap jamnya
        return IG.Time.new_from_string(time.strftime("%Y%m%dT%H%M%S", time.localtime(d)))
    acara.add_property(IG.Property.new_dtstart(waktu(mulai)))
    acara.add_property(IG.Property.new_dtend(waktu(mulai + lama * 60)))
    acara.add_property(IG.Property.new_summary(judul))
    if ingat >= 0:
        lonceng = IG.Component.new_valarm()
        lonceng.add_property(IG.Property.new_action(IG.PropertyAction.DISPLAY))
        lonceng.add_property(IG.Property.new_description(judul))
        lonceng.add_property(IG.Property.new_from_string(f"TRIGGER:-PT{ingat}M"))
        acara.add_component(lonceng)
    induk = IG.Component.new_vcalendar()
    induk.add_property(IG.Property.new_version("2.0"))
    induk.add_property(IG.Property.new_prodid("-//Nusantara Tweaks//Notch//ID"))
    induk.add_component(acara)
    folder = tujuan()
    berkas = folder / f"{nomor}.ics"
    tmp = folder / f".{nomor}.tmp"
    tmp.write_text(induk.as_ical_string(), newline="")
    tmp.replace(berkas)
    return f"{folder.name}/{berkas.name}"


def hapus(kunci):
    """Ke Sampah. Hanya acara tunggal di kalender sendiri; yang berulang dihapus dari Kalender."""
    folder, _, nama = kunci.partition("/")
    sah = {f.name: f for f, terkunci in kalender() if not terkunci}
    berkas = sah.get(folder, AKAR) / nama
    if folder not in sah or "/" in nama or not nama.endswith(".ics") or not berkas.is_file():
        raise JadwalError("Jadwal itu tidak ditemukan")
    Gio.File.new_for_path(str(berkas)).trash(None)


def _waktu(teks):
    for pola in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H.%M", "%Y-%m-%dT%H:%M"):
        try:
            return time.mktime((*time.strptime(teks, pola)[:6], 0, 0, -1))
        except (ValueError, OverflowError):
            pass
    nilai = float(teks)
    if not math.isfinite(nilai):
        raise ValueError
    return nilai


def main(argv):
    # Dua klik beruntun: daftarnya ditulis oleh yang terakhir melihat isinya.
    HASIL.parent.mkdir(parents=True, exist_ok=True)
    with open(HASIL.with_suffix(".kunci"), "w") as kunci:
        fcntl.flock(kunci, fcntl.LOCK_EX)
        return jalankan(argv)


def jalankan(argv):
    galat = ""
    if argv:
        isi = dict(a.partition("=")[::2] for a in argv[1:])
        try:
            if argv[0] == "tambah" and {"judul", "mulai"} <= isi.keys() <= {"judul", "mulai", "ingat", "lama"}:
                tambah(isi["judul"], _waktu(isi["mulai"]), min(int(isi.get("ingat", 10)), 40320),
                       min(max(int(isi.get("lama", 60)), 1), 10080))
            elif argv[0] == "hapus" and isi.keys() == {"kunci"}:
                hapus(isi["kunci"])
            elif argv != ["segarkan"]:
                sys.exit(PAKAI)
        except (JadwalError, OSError, GLib.Error, OverflowError) as e:
            galat = getattr(e, "message", None) or str(e)
        except ValueError:
            sys.exit(PAKAI)
    segarkan(galat)
    if galat:
        sys.exit(galat)
    if argv != ["segarkan"]:
        for m, _, judul, seharian, kunci, _ in mendatang():
            print(time.strftime("%Y-%m-%d", time.localtime(m)), "seharian" if seharian else time.strftime("%H:%M   ", time.localtime(m)),
                  judul, f"({kunci})")
    return 0
