"""Jendela utama: Beranda yang menerapkan semuanya, dan halaman rinci untuk tiap bagian."""
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

import efek  # noqa: E402
import inti  # noqa: E402
import suara  # noqa: E402
import tema  # noqa: E402
import versi  # noqa: E402
from efek import device_info  # noqa: E402
from halaman_efek import PanelEfek  # noqa: E402
from halaman_masukan import PanelMasukan  # noqa: E402
from halaman_tidur import HalamanTidur  # noqa: E402

JUDUL = "Nusantara Tweaks"
NAMA_SUARA = {"masuk": "Saat masuk", "notifikasi": "Notifikasi", "daya": "Pengisi daya dipasang atau dilepas",
              "perangkat": "Perangkat dipasang atau dilepas", "sampah": "Sampah", "layar": "Tangkapan layar"}
NAMA_BUNYI = {"service-login": "Saat masuk", "message-new-instant": "Notifikasi biasa", "bell": "Notifikasi genting",
              "power-plug": "Pengisi daya dipasang", "power-unplug": "Pengisi daya dilepas",
              "device-added": "Perangkat dipasang", "device-removed": "Perangkat dilepas",
              "file-trash": "Berkas dibuang ke Sampah", "trash-empty": "Sampah dikosongkan", "screen-capture": "Rana"}


def tanpa_bayu(app):
    w = Adw.ApplicationWindow(application=app, title=JUDUL, default_width=480, default_height=360)
    isi = Adw.ToolbarView(content=Adw.StatusPage(
        icon_name="dialog-warning-symbolic", title="Desktop Bayu tidak ditemukan",
        description="Nusantara Tweaks bekerja di desktop Bayu, IGOS Nusantara 26."))
    isi.add_top_bar(Adw.HeaderBar())
    w.set_content(isi)
    return w


class Beranda(Adw.Bin):
    def __init__(self, jendela, i):
        super().__init__()
        self.jendela, self.inti, self.notch_kini = jendela, i, None
        p = inti.pilihan()
        hal = Adw.PreferencesPage()

        foto = Gtk.Box(spacing=12, homogeneous=True)
        for nama in ("day", "night"):
            g = Gtk.Picture.new_for_filename(str(tema.WALLPAPER / f"{nama}.jpg"))
            g.set_content_fit(Gtk.ContentFit.COVER)
            g.set_size_request(-1, 140)
            g.set_can_shrink(True)
            g.add_css_class("card")
            g.set_overflow(Gtk.Overflow.HIDDEN)
            foto.append(g)
        atas = Adw.PreferencesGroup()
        atas.add(foto)
        hal.add(atas)

        self.sesi = Adw.ActionRow()
        self.tombol_sesi = Gtk.Button(label="Pilihkan", valign=Gtk.Align.CENTER, tooltip_text="Meminta sandi administrator")
        self.tombol_sesi.connect("clicked", self.pilih_sesi)
        self.sesi.add_suffix(self.tombol_sesi)
        grup = Adw.PreferencesGroup()
        grup.add(self.sesi)
        hal.add(grup)

        self.daftar = {}
        gaya = Adw.PreferencesGroup(title="Gaya")
        for kunci, judul, isi in (
                ("gaya", "Versi macOS", {k: g["nama"] for k, g in tema.GAYA.items()}),
                ("mode", "Mode", {"ikut": "Seperti sekarang", "terang": "Terang", "gelap": "Gelap"}),
                ("ikon", "Ikon", {"tahoe": "MacTahoe", "nusantara": "Kaca Nusantara"}),
                ("notch", "Notch", {"none": "Tidak ada", "notch": "Menempel di tepi", "island": "Pulau"})):
            baris = Adw.ComboRow(title=judul, model=Gtk.StringList.new(list(isi.values())),
                                 selected=list(isi).index(p[kunci]))
            self.daftar[kunci] = (baris, lambda b=baris, k=list(isi): k[b.get_selected()])
            gaya.add(baris)
        hal.add(gaya)

        bagian = Adw.PreferencesGroup(title="Yang diterapkan")
        for kunci, judul, ket in (
                ("wallpaper", "Wallpaper dinamis", "Berganti pagi, siang, sore, dan malam"),
                ("kaca", "Kaca (Liquid Glass)", "Kabur dan pembiasan di Dock dan menu. Lebih berat bagi kartu grafis."),
                ("tombol", "Tombol jendela di kiri", "Merah, kuning, hijau"),
                ("logo", "Logo Apple di bilah atas", "Hitam atau putih, mengikuti terang wallpaper di belakangnya"),
                ("efek", "Efek Genie dan Zoom", "Saat jendela dikecilkan dan dibuka. Bila mati, tanpa efek."),
                ("dock", "Dock di bawah, selalu tampil", "Jendela yang dikecilkan masuk ke ikon aplikasinya, tanpa gambar kecil"),
                ("masukan", "Keyboard dan touchpad ala Mac", "⌘C, ⌘Tab, gulir alami. Cocok untuk keyboard Apple."),
                ("suara", "Suara sistem", "Bunyi masuk, notifikasi, sampah, dan pengisi daya")):
            baris = Adw.SwitchRow(title=judul, subtitle=ket, active=p[kunci])
            self.daftar[kunci] = (baris, baris.get_active)
            bagian.add(baris)
        self.daftar["masukan"][0].set_sensitive(i.ada_masukan())
        hal.add(bagian)

        self.balik = Gtk.Button(label="Kembalikan Semula", css_classes=["pill"])
        self.balik.connect("clicked", self.tanya_kembali)
        self.pakai = Gtk.Button(label="Terapkan", css_classes=["pill", "suggested-action"])
        self.pakai.connect("clicked", self.terapkan)
        self.kemajuan = Gtk.Label(css_classes=["dim-label"], ellipsize=3)
        bar = Gtk.ActionBar()
        bar.pack_start(self.kemajuan)
        bar.pack_end(self.pakai)
        bar.pack_end(self.balik)
        self.toast = Adw.ToastOverlay(child=hal)  # di atas bilah tombol, bukan menutupinya
        isi = Adw.ToolbarView(content=self.toast)
        isi.add_bottom_bar(bar)
        self.set_child(isi)
        self.refresh()

    def refresh(self):
        keadaan = self.inti.efek.compositor()
        judul, ket = {
            "aktif": ("Sesi Nusantara Tweaks aktif", "Kaca, notch, efek, dan tombol di kiri berlaku penuh."),
            "terpasang": ("Tinggal masuk lewat sesi “Nusantara Tweaks”",
                          "Kaca, notch, efek Genie, dan logo butuh sesi itu. Pilih di layar masuk, atau biarkan "
                          "aplikasi ini memilihkannya."),
            "belum": ("Sesi Nusantara Tweaks belum terpasang",
                      "Ikon, wallpaper, Dock, dan suara tetap bisa dipakai. Sisanya butuh paket RPM-nya.")}[keadaan]
        self.sesi.set_title(judul)
        self.sesi.set_subtitle(ket)
        self.tombol_sesi.set_visible(keadaan == "terpasang")
        self.balik.set_sensitive(self.inti.ada_cadangan())
        # Notch juga bisa diganti di halamannya sendiri; "Terapkan" di sini jangan membatalkannya.
        notch = self.inti.efek.tweaks()["Notch/Shape"]
        if notch != self.notch_kini:
            if self.notch_kini is not None or inti.PILIHAN.exists():
                self.daftar["notch"][0].set_selected(efek.TWEAKS["Notch/Shape"][1].index(notch))
            self.notch_kini = notch

    def pilih_sesi(self, tombol):
        tombol.set_sensitive(False)

        def selesai(galat):
            tombol.set_sensitive(True)
            self.jendela.pesan(f"Belum dipilih: {galat}" if galat else
                               "Sesi dipilih. Keluar lalu masuk lagi untuk memakainya.")

        def kerja():
            try:
                galat = inti.pilih_sesi()
            except OSError as e:
                galat = str(e)
            GLib.idle_add(selesai, galat)
        threading.Thread(target=kerja, daemon=True).start()

    def terapkan(self, _):
        if self.jendela.efek.backend.staged:
            self.jendela.pesan("Ada perubahan di halaman rinci yang belum diterapkan atau dibuang.")
            return
        p = {k: baca() for k, (_, baca) in self.daftar.items()}
        self.jalankan(self.inti.langkah(p), "Tampilan diterapkan. Keluar lalu masuk lagi agar Dock dan bilah atas ikut berubah.")

    def tanya_kembali(self, _):
        d = Adw.AlertDialog(heading="Kembalikan tampilan semula?",
                            body="Semua setelan kembali ke keadaan sebelum Nusantara Tweaks pertama kali dipakai.",
                            default_response="batal", close_response="batal")
        d.add_response("batal", "Batal")
        d.add_response("ya", "Kembalikan")
        d.set_response_appearance("ya", Adw.ResponseAppearance.DESTRUCTIVE)

        def jawab(_, r):
            if r == "ya":
                self.jendela.efek.backend.discard()
                self.jendela.efek.backend.keep()
                self.jalankan(self.inti.langkah_kembali(), "Tampilan semula dikembalikan. Dock ikut kembali setelah masuk lagi.")
        d.connect("response", jawab)
        d.present(self)

    def jalankan(self, langkah, berhasil):
        """Di utas terpisah, supaya jendela tidak membeku."""
        self.set_sensitive(False)

        def selesai(masalah):
            self.set_sensitive(True)
            self.kemajuan.set_label("")
            self.refresh()
            self.jendela.segarkan()
            if not masalah:
                return self.jendela.pesan(berhasil)
            d = Adw.AlertDialog(heading="Sebagian tidak berhasil", body="\n".join(masalah))
            d.add_response("ok", "Tutup")
            d.present(self)

        def kerja():
            try:
                masalah = self.inti.jalankan(langkah, lambda n: GLib.idle_add(self.kemajuan.set_label, n + "…"))
            except Exception as e:  # jangan sampai jendela terkunci
                masalah = [f"{type(e).__name__}: {e}"]
            GLib.idle_add(selesai, masalah)
        threading.Thread(target=kerja, daemon=True).start()


class HalamanSuara(Adw.Bin):
    def __init__(self):
        super().__init__()
        s, self.pemutar, self.tunda, self.baris = suara.Setelan(), None, 0, {}
        hal = Adw.PreferencesPage()

        self.lama = Adw.PreferencesGroup()
        baris = Adw.ActionRow(title="Bunyi masih dimainkan alat lama, “Suara Nusantara”",
                              subtitle="Suara pilihan sendiri baru terdengar setelah aplikasi ini mengambil alih.")
        baris.add_prefix(Gtk.Image(icon_name="dialog-information-symbolic", pixel_size=24))
        alih = Gtk.Button(label="Ambil alih", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        alih.connect("clicked", self.ambil_alih)
        baris.add_suffix(alih)
        self.lama.add(baris)
        hal.add(self.lama)

        keras = Adw.ActionRow(title="Keras suara sistem", subtitle="Terpisah dari volume utama")
        self.skala = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        self.skala.set_value(s.volume)
        self.skala.set_size_request(220, -1)
        self.skala.set_valign(Gtk.Align.CENTER)
        self.skala.update_property([Gtk.AccessibleProperty.LABEL], ["Keras suara sistem"])
        self.skala.connect("value-changed", self.geser)
        keras.add_suffix(self.skala)
        atas = Adw.PreferencesGroup(description="Berlaku bila “Suara sistem” dinyalakan di Beranda.")
        atas.add(keras)
        hal.add(atas)

        bawah = Adw.PreferencesGroup(title="Bunyi", description="Buka satu baris untuk memakai suara sendiri, "
                                     f"paling lama {suara.TERPANJANG} detik.")
        for nama, judul in NAMA_SUARA.items():
            grup = Adw.ExpanderRow(title=judul, show_enable_switch=True, enable_expansion=s.nyala(nama), expanded=False)
            grup.connect("notify::enable-expansion", lambda b, _, n=nama:
                         suara.Setelan().simpan(n, "ya" if b.get_enable_expansion() else "tidak"))
            for bunyi in suara.KELOMPOK[nama]:
                grup.add_row(self.satu(bunyi))
            bawah.add(grup)
        hal.add(bawah)
        self.toast = Adw.ToastOverlay(child=hal)
        self.set_child(self.toast)
        self.segarkan()

    def pesan(self, teks):
        self.toast.add_toast(Adw.Toast(title=GLib.markup_escape_text(teks), timeout=6))

    def satu(self, bunyi):
        """Satu bunyi: dengarkan, ganti dengan berkas sendiri, atau kembali ke bawaan."""
        b = Adw.ActionRow(title=NAMA_BUNYI[bunyi])

        def tombol(aksi, **isi):
            t = Gtk.Button(valign=Gtk.Align.CENTER, **isi)
            t.connect("clicked", lambda _: aksi(bunyi))
            return t
        b.add_prefix(tombol(self.coba, icon_name="media-playback-start-symbolic", tooltip_text="Dengarkan", css_classes=["flat"]))
        balik = tombol(self.bawaan, icon_name="edit-undo-symbolic", tooltip_text="Pakai suara bawaan", css_classes=["flat"])
        b.add_suffix(balik)
        b.add_suffix(tombol(self.ganti, label="Ganti…"))
        self.baris[bunyi] = (b, balik)
        return b

    def segarkan(self):
        s = suara.Setelan()
        for bunyi, (b, balik) in self.baris.items():
            sendiri = s.sendiri(bunyi)
            b.set_subtitle(GLib.markup_escape_text(s.judul(bunyi)) if sendiri else "Bawaan")
            balik.set_visible(bool(sendiri))
        self.lama.set_visible(suara.alat_lama())

    def ganti(self, bunyi):
        jenis = Gtk.FileFilter(name="Suara")
        jenis.add_mime_type("audio/*")
        saring = Gio.ListStore.new(Gtk.FileFilter)
        saring.append(jenis)

        def dipilih(dialog, hasil):
            try:
                berkas = dialog.open_finish(hasil).get_path()
            except GLib.Error:  # dibatalkan
                return
            self.pakai(bunyi, berkas)
        Gtk.FileDialog(title=NAMA_BUNYI[bunyi], filters=saring).open(self.get_root(), None, dipilih)

    def pakai(self, bunyi, berkas):
        try:
            if not berkas:
                raise suara.SuaraError("Berkasnya harus ada di komputer ini")
            suara.Setelan().ganti(bunyi, berkas)
        except (suara.SuaraError, OSError) as e:
            self.pesan(str(e))
        else:
            self.coba(bunyi)
        self.segarkan()

    def bawaan(self, bunyi):
        try:
            suara.Setelan().bawaan(bunyi)
        except OSError as e:
            self.pesan(str(e))
        self.segarkan()

    def ambil_alih(self, _):
        try:
            suara.ambil_alih()
            inti.mulai_layanan()
        except OSError as e:
            self.pesan(str(e))
        self.segarkan()

    def geser(self, _):
        if self.tunda:
            GLib.source_remove(self.tunda)

        def simpan():
            self.tunda = 0
            suara.Setelan().simpan("volume", int(self.skala.get_value()))
            return False
        self.tunda = GLib.timeout_add(200, simpan)

    def coba(self, bunyi):
        self.pemutar = self.pemutar or suara.Pemutar()
        self.pemutar.putar(suara.Setelan().berkas(bunyi))


class HalamanTentang(Adw.Bin):
    def __init__(self):
        super().__init__()
        atas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=6)
        atas.append(Gtk.Image(icon_name="id.igos.NusantaraTahoe", pixel_size=112))
        atas.append(Gtk.Label(label=JUDUL, css_classes=["title-1"], margin_top=6))
        atas.append(Gtk.Label(label="Tampilan macOS dan fitur ala MacBook untuk IGOS Nusantara 26", css_classes=["dim-label"],
                              wrap=True, justify=Gtk.Justification.CENTER))
        hal = Adw.PreferencesPage()
        kepala = Adw.PreferencesGroup()
        kepala.add(atas)
        hal.add(kepala)
        for judul, isi in (
                ("", [("Versi", versi.VERSI), ("Pembuat", versi.PEMBUAT)]),
                ("Perangkat ini", device_info()),
                ("Bahan dan lisensi", [
                    ("Aplikasi", "GPL-3.0 atau lebih baru"), ("Compositor", "Ubahan atas Bayu, GPL-3.0 dan BSD"),
                    ("Ikon dan kursor", "MacTahoe oleh vinceliuice, GPL-3.0"), ("Font", "Inter, SIL Open Font License 1.1"),
                    ("Data cuaca", "Open-Meteo.com, CC BY 4.0"), ("Logo Apple", "Merek dagang Apple Inc.")])):
            grup = Adw.PreferencesGroup(title=judul)
            for k, v in isi:
                grup.add(Adw.ActionRow(title=GLib.markup_escape_text(k), subtitle=GLib.markup_escape_text(v),
                                       css_classes=["property"], subtitle_selectable=True))
            hal.add(grup)
        self.set_child(hal)


class Jendela(Adw.ApplicationWindow):
    def __init__(self, app, i):
        super().__init__(application=app, title=JUDUL, default_width=1000, default_height=760)
        self.inti = i
        self.efek = PanelEfek(i.efek)
        self.masukan = PanelMasukan(i.masukan) if i.ada_masukan() else None
        self.beranda = Beranda(self, i)
        self.suara, self.tidur = HalamanSuara(), HalamanTidur()
        self.tumpuk = Gtk.Stack()
        for nama, isi in (("beranda", self.beranda), ("efek", self.efek), ("masukan", self.masukan),
                          ("suara", self.suara), ("tidur", self.tidur), ("tentang", HalamanTentang())):
            if isi:
                self.tumpuk.add_named(isi, nama)

        # (panel, halaman di dalamnya, judul, ikon)
        halaman = [("beranda", None, "Beranda", "go-home-symbolic")]
        for panel, isi in (("efek", self.efek), ("masukan", self.masukan)):
            if isi:
                for h in isi.stack.get_pages():
                    halaman.append((panel, h.get_name(), h.get_title(), h.get_icon_name()))
        halaman += [("suara", None, "Suara", "audio-volume-high-symbolic"),
                    ("tidur", None, "Baterai & Tidur", "battery-good-symbolic"),
                    ("tentang", None, "Tentang", "help-about-symbolic")]
        self.daftar = Gtk.ListBox(css_classes=["navigation-sidebar"])
        for h in halaman:
            kotak = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6)
            kotak.append(Gtk.Image(icon_name=h[3]))
            kotak.append(Gtk.Label(label=h[2], xalign=0))
            baris = Gtk.ListBoxRow(child=kotak)
            baris.halaman = h
            self.daftar.append(baris)
        kiri = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.daftar, hscrollbar_policy=Gtk.PolicyType.NEVER))
        kiri.add_top_bar(Adw.HeaderBar(show_title=False))  # tempatnya dipakai tombol jendela
        kanan = Adw.ToolbarView(content=self.tumpuk)
        kanan.add_top_bar(Adw.HeaderBar())
        self.kanan = Adw.NavigationPage(title="Beranda", child=kanan)
        self.belah = Adw.NavigationSplitView(sidebar=Adw.NavigationPage(title=JUDUL, child=kiri), content=self.kanan,
                                             min_sidebar_width=200, max_sidebar_width=230)
        self.set_content(self.belah)
        sempit = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        sempit.add_setter(self.belah, "collapsed", True)
        self.add_breakpoint(sempit)
        self.set_size_request(360, 400)
        self.daftar.connect("row-selected", self.pilih)
        self.daftar.connect("row-activated", lambda *_: self.belah.set_show_content(True))
        self.daftar.select_row(self.daftar.get_row_at_index(0))
        self.connect("close-request", self.tutup)
        self.connect("notify::is-active", lambda *_: self.is_active() and self.segarkan())

    def pilih(self, _, baris):
        if not baris:
            return
        panel, dalam, judul, _ = baris.halaman
        self.tumpuk.set_visible_child_name(panel)
        if dalam:
            self.tumpuk.get_visible_child().stack.set_visible_child_name(dalam)
        self.kanan.set_title(judul)

    def pesan(self, teks):
        self.beranda.toast.add_toast(Adw.Toast(title=GLib.markup_escape_text(teks), timeout=6))

    def segarkan(self):
        self.efek.refresh()
        if self.masukan:
            self.masukan.queue_refresh()
        self.beranda.refresh()
        self.suara.segarkan()
        self.tidur.segarkan()

    def tutup(self, *_):
        if self.efek.on_close():
            return True
        if self.masukan:
            self.masukan.on_close()
        return False
