"""Halaman Baterai & Tidur: kesehatan baterai, Mode Daya Rendah, laporan tidur, dan setelan tidur sistem."""
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

import daya  # noqa: E402

NAMA_JAM = ["Tidak pernah"] + [f"Setelah {n} jam" for n in daya.JAM[1:]]


class HalamanTidur(Adw.Bin):
    def __init__(self):
        super().__init__()
        self.sibuk = self.mengisi = False
        self.hibernasi_bisa = daya.bisa_hibernasi()
        hal = Adw.PreferencesPage()

        self.baterai = Adw.PreferencesGroup(title="Baterai")
        self.sehat, self.siklus = Adw.ActionRow(title="Kesehatan"), Adw.ActionRow(title="Jumlah siklus")
        self.nilai, self.jumlah = Gtk.Label(css_classes=["dim-label"]), Gtk.Label(css_classes=["dim-label"])
        self.sehat.add_suffix(self.nilai)
        self.siklus.add_suffix(self.jumlah)
        self.hemat = Adw.ComboRow(title="Mode Daya Rendah", model=Gtk.StringList.new(list(daya.HEMAT.values())),
                                  subtitle="Memperlambat prosesor supaya baterai lebih awet. Berlaku langsung.")
        self.hemat.connect("notify::selected", self.pilih_hemat)
        for r in (self.sehat, self.siklus, self.hemat):
            self.baterai.add(r)
        hal.add(self.baterai)

        self.terakhir = Adw.PreferencesGroup(title="Tidur terakhir")
        self.catatan = []
        hal.add(self.terakhir)

        tutup = Adw.PreferencesGroup(title="Saat layar ditutup")
        self.saklar = {}

        def saklar(grup, kunci, judul, ket):
            r = Adw.SwitchRow(title=judul, subtitle=ket)
            r.connect("notify::active", self.berubah)
            self.saklar[kunci] = r
            grup.add(r)
        saklar(tutup, "tutup", "Selalu tidur", "Juga saat pengisi daya terpasang, di layar masuk, dan di desktop lain. "
               "Di sesi Bayu, desktopnya sendiri yang menidurkan laptop saat ditutup.")
        saklar(tutup, "luar", "Tetap bangun bila ada layar luar", "Seperti MacBook yang dipakai dengan monitor")
        hal.add(tutup)

        nyenyak = Adw.PreferencesGroup(title="Supaya tetap tidur di dalam tas")
        saklar(nyenyak, "deep", "Tidur dalam (deep, S3)", "")
        saklar(nyenyak, "jaga", "Hanya bangun saat dibuka", "Mengunci pemicu lain seperti Wi-Fi dan USB, dijaga setiap kali "
               "akan tidur. Mouse dan keyboard USB jadi tidak bisa membangunkan.")
        self.pemicu = Adw.ExpanderRow(title="Pemicu bangun")
        self.isi_pemicu, self.pemicu_kini = [], None
        nyenyak.add(self.pemicu)
        saklar(nyenyak, "nvme", "Bangun lebih cepat", "Untuk SSD MacBook Pro 2016 dan 2017 yang lambat bangun: dayanya tidak "
               "diputus penuh, jadi tidurnya bisa sedikit lebih boros. Nyalakan hanya bila bangunnya lama.")
        self.saklar["nvme"].set_visible(daya.mac_2016())
        hal.add(nyenyak)

        lama = Adw.PreferencesGroup(title="Tidur lama")
        self.jam = Adw.ComboRow(title="Hibernasi", model=Gtk.StringList.new(NAMA_JAM), sensitive=self.hibernasi_bisa,
                                subtitle="Isi memori disimpan ke SSD lalu laptop mati total, hanya saat memakai baterai. Simpan "
                                "pekerjaan dan coba dulu sekali: tidak semua laptop bisa bangun dari hibernasi."
                                if self.hibernasi_bisa else "Tidak didukung di pemasangan ini")
        self.jam.connect("notify::selected", self.berubah)
        lama.add(self.jam)
        hal.add(lama)

        self.balik = Gtk.Button(label="Kembalikan", css_classes=["pill"], tooltip_text="Hapus setelan tidur dari halaman ini")
        self.balik.connect("clicked", lambda _: self.kerjakan(daya.kembalikan, "Setelan tidur semula dikembalikan."))
        self.pakai = Gtk.Button(label="Terapkan", css_classes=["pill", "suggested-action"], tooltip_text="Meminta sandi administrator")
        self.pakai.connect("clicked", lambda _: self.kerjakan(lambda s=self.dipilih(): daya.terapkan(s), "Setelan tidur diterapkan."))
        self.ket = Gtk.Label(css_classes=["dim-label"], ellipsize=3, margin_start=6)
        bar = Gtk.ActionBar()
        bar.pack_start(self.ket)
        bar.pack_end(self.pakai)
        bar.pack_end(self.balik)
        self.toast = Adw.ToastOverlay(child=hal)
        isi = Adw.ToolbarView(content=self.toast)
        isi.add_bottom_bar(bar)
        self.set_child(isi)
        self.isi_setelan()
        self.segarkan()

    def isi_setelan(self):
        """Saklar menurut yang diterapkan, atau saran bila belum pernah."""
        s = daya.setelan() or daya.SARAN
        self.mengisi = True
        for k, r in self.saklar.items():
            r.set_active(s[k])
        self.jam.set_selected(daya.JAM.index(s["hibernasi"]) if s["hibernasi"] in daya.JAM else 0)
        self.mengisi = False

    def dipilih(self):
        return {k: r.get_active() for k, r in self.saklar.items()} | {"hibernasi": daya.JAM[self.jam.get_selected()]}

    def berubah(self, *_):
        if not self.mengisi:
            self.segarkan()

    def pilih_hemat(self, *_):
        if self.mengisi:
            return
        try:
            daya.pilih_hemat(list(daya.HEMAT)[self.hemat.get_selected()])
        except OSError as e:
            self.pesan(str(e))

    def pesan(self, teks):
        self.toast.add_toast(Adw.Toast(title=GLib.markup_escape_text(teks), timeout=6))

    def segarkan(self):
        b = daya.baterai()
        self.sehat.set_visible(bool(b))
        self.siklus.set_visible(bool(b and b["siklus"]))
        if b:
            sehat = b["kesehatan"]
            self.nilai.set_label("Tidak diketahui" if sehat is None else f"{sehat}%")
            self.sehat.set_subtitle(f"{daya.kondisi(sehat)}. Kapasitas penuh dibanding saat baru." if sehat is not None else "")
            self.jumlah.set_label(str(b["siklus"]))
        self.mengisi = True
        self.hemat.set_selected(list(daya.HEMAT).index(daya.hemat()))
        self.mengisi = False

        for r in self.catatan:
            self.terakhir.remove(r)
        self.catatan = [Adw.ActionRow(title=time.strftime("%d/%m, %H.%M", time.localtime(x["mulai"])), subtitle=daya.kalimat(x))
                        for x in daya.laporan()[:3]] or [Adw.ActionRow(
                            title="Belum ada catatan", subtitle="Muncul sesudah laptop tidur lebih dari satu menit.")]
        for r in self.catatan:
            self.terakhir.add(r)

        aktif, ada = daya.mode_tidur()
        self.saklar["deep"].set_sensitive("deep" in ada)
        self.saklar["deep"].set_subtitle("Memori tetap menyala, sisanya mati. " + (
            "Sudah dipakai perangkat ini; setelan ini menguncinya." if aktif == "deep" else
            f"Sekarang memakai {aktif}, yang lebih boros." if "deep" in ada else "Tidak didukung perangkat ini."))
        self.saklar["luar"].set_sensitive(self.saklar["tutup"].get_active())
        semua = daya.pemicu()
        if semua != self.pemicu_kini:  # yang sedang terbuka tidak berkedip tiap kali disegarkan
            for r in self.isi_pemicu:
                self.pemicu.remove(r)
            self.isi_pemicu, self.pemicu_kini = [], semua
            for nama, sebutan, nyala, wajib in semua:
                r = Adw.ActionRow(title=f"{sebutan} ({nama})", subtitle="Tidak pernah dikunci" if wajib else "")
                r.add_suffix(Gtk.Label(label="Bisa membangunkan" if nyala else "Terkunci", css_classes=["dim-label"]))
                self.pemicu.add_row(r)
                self.isi_pemicu.append(r)
        self.pemicu.set_visible(bool(semua))
        self.pemicu.set_subtitle(f"{sum(p[2] for p in semua)} dari {len(semua)} bisa membangunkan sekarang")

        kini = daya.setelan()
        beda = kini != self.dipilih()
        self.pakai.set_sensitive(beda and not self.sibuk)
        self.balik.set_sensitive(bool(kini) and not self.sibuk)
        self.ket.set_label("Belum diterapkan" if not kini else "Ada perubahan yang belum diterapkan" if beda else "")

    def kerjakan(self, fungsi, berhasil):
        """Di utas terpisah: pkexec menunggu sandi."""
        self.sibuk = True
        self.segarkan()

        def selesai(galat):
            self.sibuk = False
            if not galat:
                self.isi_setelan()
            self.segarkan()
            self.pesan(f"Belum diubah: {galat}" if galat else berhasil)

        def kerja():
            try:
                galat = fungsi()
            except Exception as e:  # tombolnya jangan sampai terkunci
                galat = str(e)
            GLib.idle_add(selesai, galat)
        threading.Thread(target=kerja, daemon=True).start()
