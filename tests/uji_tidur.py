"""Uji setelan tidur dan baterai di akar tiruan; sistem aslinya tidak disentuh: python3 -B tests/uji_tidur.py"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SINI = Path(__file__).resolve().parent.parent
KOTAK = tempfile.TemporaryDirectory()
os.environ |= {"NUSANTARA_AKAR": KOTAK.name + "/akar", "XDG_STATE_HOME": KOTAK.name + "/state"}
sys.path.insert(0, str(SINI / "app"))
import daya  # noqa: E402

muat = importlib.machinery.SourceFileLoader("pembantu", str(SINI / "paket/nusantara-tweaks-tidur"))
t = importlib.util.module_from_spec(importlib.util.spec_from_loader("pembantu", muat))
muat.exec_module(t)
WAKEUP = """Device\tS-state\t  Status   Sysfs node
PEG0\t  S3\t*disabled
RP01\t  S3\t*enabled   pci:0000:00:1c.0
ARPT\t  S4\t*enabled   pci:0000:02:00.0
EC\t  S4\t*disabled  platform:PNP0C09:00
SPIT\t  S3\t*enabled   spi:spi-APP000D:00
XHC1\t  S3\t*enabled   pci:0000:00:14.0
LID0\t  S4\t*enabled   platform:PNP0C0D:00
"""


class Uji(unittest.TestCase):
    def setUp(self):
        self.k = tempfile.TemporaryDirectory(dir=KOTAK.name)
        self.akar = t.AKAR = daya.AKAR = Path(self.k.name)
        daya.SIMPANAN = self.akar / t.SIMPANAN
        for p, isi in (("proc/acpi/wakeup", WAKEUP), ("sys/power/mem_sleep", "s2idle [deep]\n"),
                       ("sys/bus/pci/devices/0000:01:00.0/class", "0x010802\n"), ("sys/bus/pci/devices/0000:01:00.0/d3cold_allowed", "1\n"),
                       ("sys/bus/pci/devices/0000:02:00.0/class", "0x028000\n"), ("sys/bus/pci/devices/0000:02:00.0/d3cold_allowed", "1\n"),
                       ("sys/class/dmi/id/product_name", "MacBookPro14,1\n"), ("run/x", ""), ("etc/x", "")):
            (self.akar / p).parent.mkdir(parents=True, exist_ok=True)
            (self.akar / p).write_text(isi)
        self.dibalik, self.sc = [], []

        def balik(nama):  # seperti kernel: menulis nama membalik statusnya
            self.dibalik.append(nama)
            f = self.akar / "proc/acpi/wakeup"
            f.write_text("\n".join(b.replace("*enabled", "*x").replace("*disabled", "*enabled").replace("*x", "*disabled")
                                   if b.startswith(nama + "\t") else b for b in f.read_text().split("\n")))
        t.balik, t.systemctl = balik, lambda *a: self.sc.append(a) or True

    def nyala(self):
        return {n for n, ya in t.pemicu().items() if ya}

    def isi(self, jalur):
        p = self.akar / jalur
        return p.read_text() if p.exists() else None

    def test_jaga_tidak_pernah_mematikan_lid(self):
        self.assertEqual(t.main(["atur", "jaga=ya"]), 0)
        self.assertEqual(self.nyala(), {"LID0", "SPIT"})
        self.assertEqual(self.dibalik, ["RP01", "ARPT", "XHC1"])
        t.main(["jaga"])  # berulang: tidak ada yang terbalik lagi
        self.assertEqual((self.nyala(), len(self.dibalik)), ({"LID0", "SPIT"}, 3))
        t.balik("XHC1")  # kernel menyalakannya lagi sesudah bangun
        t.main(["jaga"])
        self.assertEqual(self.nyala(), {"LID0", "SPIT"})
        self.assertIn(("enable", t.LAYANAN), self.sc)
        t.main(["atur", "jaga=tidak"])  # hanya yang dimatikan di sini yang dinyalakan lagi
        self.assertEqual(self.nyala(), {"RP01", "ARPT", "XHC1", "LID0", "SPIT"})
        self.assertIsNone(self.isi(t.CATATAN))
        for n in ("LID", "LID0", "LID1", "SPIT", "PWRB"):
            self.assertTrue(t.JANGAN.match(n) and n.startswith(daya.WAJIB), n)

    def test_berkas(self):
        t.main(["atur", "tutup=ya", "luar=ya", "deep=ya", "hibernasi=3"])
        self.assertIn("HandleLidSwitch=suspend\nHandleLidSwitchExternalPower=suspend\nHandleLidSwitchDocked=ignore\n", self.isi(t.LOGIND))
        self.assertIn("[Sleep]\nMemorySleepMode=deep\nHibernateDelaySec=3h\nHibernateOnACPower=no\n", self.isi(t.SLEEP))
        self.assertIn("ExecStart=\nExecStart=/usr/lib/systemd/systemd-sleep suspend-then-hibernate\n", self.isi(t.SUSPEND))
        self.assertEqual((self.akar / t.LOGIND).stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.dibalik, [])
        self.assertEqual(daya.setelan(), {"tutup": True, "luar": True, "deep": True, "jaga": False, "nvme": False, "hibernasi": 3})
        t.main(["atur", "luar=tidak", "hibernasi=0"])  # yang lain tetap
        self.assertIn("HandleLidSwitchDocked=suspend", self.isi(t.LOGIND))
        self.assertIn("deep", self.isi(t.SLEEP))
        self.assertNotIn("Hibernate", self.isi(t.SLEEP))
        self.assertIsNone(self.isi(t.SUSPEND))
        t.main(["kembalikan"])
        sisa = [str(p.relative_to(self.akar)) for p in (self.akar / "etc").rglob("*") if p.is_file()]
        self.assertEqual((sisa, daya.setelan()), (["etc/x"], None))

    def test_ssd(self):
        ssd, wifi = (self.akar / f"sys/bus/pci/devices/0000:0{n}:00.0/d3cold_allowed" for n in (1, 2))
        t.main(["atur", "nvme=ya"])
        self.assertEqual((ssd.read_text().strip(), wifi.read_text().strip()), ("0", "1"))
        t.main(["kembalikan"])
        self.assertEqual(ssd.read_text().strip(), "1")

    def test_ditolak(self):
        for a in ([], ["atur"], ["atur", "jaga"], ["atur", "jaga=1"], ["atur", "hibernasi=5"], ["atur", "x=ya"], ["atur", "jaga=ya\n"],
                  ["jaga", "x"], ["kembalikan", "x"], ["atur", "tutup=ya", "../x=ya"]):
            with self.assertRaises(SystemExit, msg=a):
                t.main(a)
        (self.akar / "sys/power/mem_sleep").write_text("[s2idle]\n")
        with self.assertRaises(SystemExit):
            t.main(["atur", "deep=ya"])
        self.assertIsNone(self.isi(t.SIMPANAN))
        (self.akar / "etc/nusantara-tweaks").mkdir()
        (self.akar / t.SIMPANAN).write_text('{"jaga": "ya", "hibernasi": 99, "tutup": 1, "deep": true, "apa": []}')
        self.assertEqual(t.setelan(), t.BAWAAN | {"deep": True})

    def test_cocok_dengan_aplikasi(self):
        self.assertEqual((set(daya.SARAN), daya.JAM), (set(t.SAH), tuple(t.JAM.values())))
        self.assertEqual(t.urai(daya.argumen(daya.SARAN)), daya.SARAN)

    def test_baterai(self):
        self.assertIsNone(daya.baterai())
        b = self.akar / "sys/class/power_supply/BAT0"
        b.mkdir(parents=True)
        for k, v in {"charge_now": 2000000, "charge_full": 2447000, "charge_full_design": 4790000, "cycle_count": 614, "status": "Discharging"}.items():
            (b / k).write_text(f"{v}\n")
        x = daya.baterai()
        self.assertEqual((x["kesehatan"], x["siklus"], daya.kondisi(x["kesehatan"])), (51, 614, "Servis disarankan"))
        self.assertEqual((daya.kondisi(80), daya.kondisi(None)), ("Normal", ""))
        self.assertTrue(daya.mac_2016())
        self.assertEqual([p[3] for p in daya.pemicu() if p[2]], [False, False, True, False, True])

    def test_catatan(self):
        def c(jam, mono, isi, status="Discharging"):
            return {"jam": jam, "boot": jam, "mono": mono, "baterai": {"isi": isi, "penuh": 2000, "status": status}}
        x = daya.catat(c(0, 0, 1000), c(8 * 3600 + 5, 5, 920))
        self.assertEqual((x["lama"], x["turun"], daya.kalimat(x)), (28800, 4.0, "8 jam, baterai turun 4% (0,5% per jam)"))
        self.assertIsNone(daya.catat(c(0, 0, 1000), c(30, 5, 1000)))
        self.assertEqual(daya.kalimat(daya.catat(c(0, 0, 1000, "Charging"), c(700, 0, 1100))), "12 menit, sambil diisi")
        daya.LAPORAN.parent.mkdir(parents=True, exist_ok=True)
        for rusak in ("", "{}", "[1, {}]"):
            daya.LAPORAN.write_text(rusak)
            self.assertEqual(daya.laporan(), [])

    def test_hemat(self):
        f = daya.langkah_hemat
        self.assertEqual(f("baterai", True, "performance", {}), ("power-saver", {"aktif": True, "semula": "performance"}))
        k = {"aktif": True, "semula": "performance"}
        self.assertEqual(f("baterai", True, "balanced", k), (None, k))  # diganti pengguna: dibiarkan
        self.assertEqual(f("baterai", False, "power-saver", k), ("performance", {}))
        self.assertEqual(f("baterai", False, "balanced", k), (None, {}))
        self.assertEqual(f("selalu", False, "power-saver", {}), (None, {"aktif": True, "semula": "power-saver"}))
        self.assertEqual(f("tidak", True, "balanced", {}), (None, {}))
        daya.pilih_hemat("baterai")
        self.assertEqual(daya.hemat(), "baterai")
        daya.PILIHAN.write_text(json.dumps({"hemat": "x"}))
        self.assertEqual(daya.hemat(), "tidak")


if __name__ == "__main__":
    unittest.main()
