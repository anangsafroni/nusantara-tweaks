# Nusantara Tweaks

Dulu bernama Nusantara Tahoe (sampai 1.5.0). Paket ini menggantikannya, dan setelannya terbawa.

Satu aplikasi untuk mengubah desktop Bayu di IGOS Nusantara 26 menjadi bergaya macOS Tahoe (26) atau Golden Gate (27),
ditambah fitur ala MacBook: kesehatan baterai, Mode Daya Rendah, tidur di dalam tas, menu berlogo ala macOS, serta notch
yang memuat notifikasi, terminal, perekam suara, dan jadwal.
Paketnya sudah lengkap: tidak mengunduh atau membangun apa pun di komputer tujuan.

## Memasang di IGOS Nusantara 26

    sudo dnf install ./nusantara-tweaks-2.1.0-1.el10.x86_64.rpm

1. Buka **Nusantara Tweaks** dari peluncur, pilih gayanya, lalu tekan **Terapkan**.
2. Di baris sesi, tekan **Pilihkan** (atau pilih sendiri sesi “Nusantara Tweaks” di layar masuk).
3. Keluar, lalu masuk lagi.

**Kembalikan Semula** mengembalikan semua setelan ke keadaan sebelum aplikasi pertama dipakai. Lakukan itu dulu sebelum
menghapus paketnya: `sudo dnf remove nusantara-tweaks`.

## Dari terminal

    nusantara-tweaks --terapkan [--gaya tahoe|golden-gate] [--mode ikut|terang|gelap] [--ikon tahoe|nusantara]
                    [--notch none|notch|island] [--kaca] [--efek] [--no-wallpaper] [--no-tombol] [--no-logo]
                    [--no-dock] [--masukan] [--no-bunyi]
    nusantara-tweaks --status | --kembalikan
    nusantara-tweaks --suara --coba          # dengarkan bunyi sistem
    nusantara-tweaks --suara --ganti bell ~/Musik/ting.mp3   # suara sendiri; --bawaan bell untuk kembali
    nusantara-tweaks --penata --susun abjad  # tata letak launcher
    nusantara-tweaks --lirik nyala|mati|tukar # lirik melayang di desktop
    nusantara-tweaks --teleprompter nyala berkas=~/naskah.txt kecepatan=130 ukuran=30 warna=#ffd60a
    nusantara-tweaks --cermin melayang ukuran=150 x=100 y=0 folder=~/Rekaman   # atau: menempel
    nusantara-tweaks --tidur                # baterai, pemicu bangun, dan tidur terakhir
    nusantara-tweaks --tidur atur jaga=ya deep=ya tutup=ya hibernasi=0   # atau: kembalikan; meminta sandi
    nusantara-tweaks --jadwal tambah judul="Rapat" mulai="2026-12-29 14:00" ingat=10   # atau: hapus kunci=…
    nusantara-tweaks --terbaru [hapus]       # Item Terbaru di menu logo
    nusantara-tweaks --paksa-keluar          # jendela Paksa Keluar Aplikasi

## Batasan

- Kaca, notch, efek Genie, logo, dan tombol di kiri untuk aplikasi Bayu butuh sesi “Nusantara Tweaks”. Compositor-nya
  dibangun untuk versi Bayu di `compositor/hasil/versi`. Pada versi lain sesi itu otomatis menjalankan Bayu asli;
  ikon, kursor, font, wallpaper, Dock, keyboard, dan suara tetap berlaku. Bangun ulang paketnya untuk versi baru.
- Dock dan bilah atas membaca ikon dan font hanya saat masuk.
- Teks, ikon, dan logo di bilah atas putih di atas wallpaper gelap dan hitam di atas yang terang, tanpa kabur atau
  gradasi. Yang dinilai warna rata-rata wallpaper tepat di belakang bilah, bukan modenya.
- Cuaca di notch dari Open-Meteo.com (CC BY 4.0). Yang dikirim hanya nama kota yang dicari dan koordinat kota
  pilihan; tanpa kota, tidak ada permintaan. Compositor hanya membaca `~/.cache/nusantara-tahoe/cuaca.conf`.
- Lirik melayang mati sejak awal. Bila dinyalakan, judul, artis, dan panjang lagu (juga video musik di browser)
  dipakai mencari di lrclib.net; judul dan artisnya dikirim ke sana. Ukuran, posisi, warna, font, dan sumbernya diatur
  di halaman Notch. NetEase (music.163.com) hanya dipakai bila dipilih; jalurnya tidak resmi dan bisa berhenti bekerja.
  Berkas `.lrc` di samping lagunya, lalu `Artis - Judul.lrc` di folder lirik sendiri, dipakai lebih dulu. Hasil dari
  internet disimpan di `~/.cache/nusantara-tahoe/lirik`.
  Tidak semua lagu ada di sana; bila tidak ada, layar menampilkan “Lirik lagu ini belum tersedia” beberapa detik.
- Cermin menyalakan kamera hanya selama tabnya dibuka. Yang disimpan hanya foto dan video yang diminta, di
  `Gambar/Kamera` (JPEG) dan `Video/Kamera` atau folder pilihan (WebM: VP8 dan Opus, karena enkoder H.264 tidak ada di sistem ini).
  Hasilnya tidak dicerminkan. Selama merekam atau naskah berjalan, notch tidak menutup saat kursor pergi; layar terkunci
  atau kamera dimatikan mengakhiri rekaman dan videonya tetap disimpan. Tanpa mikrofon, video direkam tanpa suara.
- Ukuran cermin (80–300%, paling besar seluas layar), posisinya, dan folder rekaman video diatur di halaman Notch.
  Ikon di kiri atas cermin melepasnya dari notch; yang melayang diseret pada gambarnya (saat teleprompter tampil, pada
  bagian hitamnya) dan tetap terbuka, dengan kamera menyala, sampai ditutup dengan tombol silang atau layar dikunci.
  Bila folder pilihan sedang tidak ada, rekaman disimpan di `Video/Kamera`. Foto selalu ke `Gambar/Kamera`.
- Terminal di notch menjalankan shell pengguna dalam proses terpisah (`app/terminal.py`). Keyboard baru dipakai setelah
  diklik, dan kembali ke jendela lain begitu jendela itu diklik. Menutup notch tidak menghentikan yang berjalan; `exit`
  atau keluar dari sesi menghentikannya. Mouse di dalam program (mis. vim) belum didukung, gulir dikirim sebagai panah.
- Tidur: di sesi Bayu, bayu-services memegang kunci tutup layar, jadi desktopnya sendiri yang mengunci layar dan menidurkan
  laptop. Aturan logind dari halaman ini berlaku di layar masuk dan desktop lain. Mode deep, pemicu bangun, dan
  hibernasi berlaku untuk semuanya. LID0 (tutup layar) dan keyboard bawaan tidak pernah dikunci.
- Hibernasi mati sejak awal. Swap harus cukup untuk isi memori yang dipakai; coba dulu sekali dengan pekerjaan tersimpan.
- Naskah teleprompter berupa berkas teks biasa, dibaca sampai 128 KiB; suntingan pada berkasnya langsung terlihat.
- AirPlay hanya untuk suara (RAOP dari PipeWire). Pencerminan layar ke Apple TV tidak ada; tab Suara membuka
  GNOME Network Displays (Miracast, Chromecast) bila terpasang. Firewall mungkin perlu dibuka:
  `sudo firewall-cmd --permanent --add-port=6001-6002/udp && sudo firewall-cmd --reload`.
- Semua notifikasi keluar dari notch, bergantian bila banyak; yang penting tetap tampil sampai ditutup. Yang tampil
  sebagai banner di pojok: saat layar penuh, atau selama notch terbuka untuk mengetik, merekam video, atau melayang.
  Bila “Semua notifikasi” dimatikan, WhatsApp bisa tetap lewat notch; ia dikenali dari nama aplikasinya, atau dari
  web.whatsapp.com di notifikasi browser.
- Perekam suara menyalakan mikrofon hanya selama merekam, juga saat notch ditutup (tanda mikrofon merah dan waktunya
  tetap terlihat). Hasilnya Ogg Opus di `Musik/Rekaman Suara`. Mikrofon yang dimatikan di Pusat Kendali tidak dipakai.
- Jadwal disimpan di Kalender Bayu (`~/.local/share/bayu-calendar`), yang juga mengingatkannya. Notch menampilkan
  empat yang terdekat dalam dua minggu. Tanda silang memindahkannya ke Sampah; acara berulang dihapus dari Kalender.
- Item Terbaru dicatat sejak versi 2.1.0 terpasang, hanya di komputer ini (`~/.local/state/nusantara-tahoe/terbaru.conf`).
  Dokumen dikenali dari berkas yang dibuka lewat peluncur atau pengelola berkas; yang dibuka dari dalam aplikasi hanya
  tercatat bila aplikasinya melapor ke daftar GTK.
- Transparansi menu diatur di halaman Kompositor. Menu yang digambar aplikasi sendiri (mis. GTK, browser) tidak ikut.
- Angka tiap gaya (sudut, kaca) adalah pendekatan, bukan ukuran resmi Apple; ada di `GAYA`, `app/tema.py`.

## Membangun ulang

    compositor/bangun.sh   # hanya bila Bayu berganti versi; butuh Podman
    paket/bangun.sh        # RPM ke rilis/
    tests/run.sh           # pasang tiruan di namespace terpisah, lalu uji
    python3 -B tests/uji_terminal.py; python3 -B tests/uji_tidur.py   # tanpa RPM
    HASIL=folder tests/run.sh python3 -B "$PWD/tests/tangkap.py"   # gambar tiap halaman

- `app/inti.py` urutan menerapkan dan mengembalikan; `tema.py`, `efek.py`, `masukan.py`, `suara.py` bagiannya.
- `app/layanan.py` satu proses latar sejak masuk: ikon ikut mode, tombol GTK tetap di kiri, cuaca, bunyi sistem, Mode Daya Rendah.
- `app/kamera.py` proses kamera yang dijalankan compositor selama tab Cermin dibuka.
- `app/cermin.py` ukuran, posisi, dan folder rekamannya; `halaman_cermin.py` setelannya.
- `app/terminal.py` emulator terminal notch; `terminal_view.cpp` di compositor hanya menggambar dan meneruskan tombol.
- `app/daya.py` baterai dan tidur; `paket/nusantara-tweaks-tidur` bagian root-nya, `nusantara-tidur.service` menjaganya.
- Folder, ID aplikasi, dan nama sesi di dalam tetap `nusantara-tahoe` supaya setelan dan cadangan versi 1 terbaca.
- `app/versi.py` satu-satunya tempat nomor versi.
- Cadangan dan pilihan ada di `~/.local/state/nusantara-tahoe`.

Lisensi: lihat `LISENSI.md`. Logo Apple adalah merek dagang; ganti `aset/logo` sebelum membagikan paket ke umum.
# nusantara-tweaks
