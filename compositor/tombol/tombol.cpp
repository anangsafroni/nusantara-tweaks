// Tombol jendela di kiri, bergaya lampu lalu lintas, untuk aplikasi Bayu.
//
// Pustaka ini duduk di depan libbayu-toolkit.so.1 (lewat LD_LIBRARY_PATH sesi Bayu Tweak) dan
// memuat yang asli sebagai kebergantungannya. Hanya simbol di bawah yang ditimpa; sisanya, dan
// semuanya bila [Window] ButtonsLeft di tweak.conf tidak true, tetap milik toolkit asli.
// Dibangun dengan -fno-access-control: anggota privat dibaca lewat header toolkit yang terpasang.
#include <dlfcn.h>
#include <elf.h>
#include <errno.h>
#include <link.h>
#include <pwd.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>

#include "ui/header_button.h"
#include "ui/label.h"
#include "ui/painter.h"
#include "ui/path.h"
#include "ui/theme.h"
#include "ui/view.h"
#include "ui/window.h"
#include "ui/window_header.h"

namespace bayu::ui {
namespace {

constexpr double kLampu = 14;   // garis tengah lampu
constexpr double kSel = 22;     // jarak antarlampu, sekaligus lebar daerah kliknya
constexpr double kTinggi = 32;  // tinggi tombol Bayu, supaya garis tengahnya sama
constexpr double kMulai = 9;
constexpr double kAkhir = kMulai + 3 * kSel + 6;  // isi header boleh mulai di sini

bool bacaSetelan()
{
    std::string dasar;
    if (const char* konfigurasi = std::getenv("XDG_CONFIG_HOME"); konfigurasi && *konfigurasi)
        dasar = konfigurasi;
    else if (const passwd* orang = getpwuid(getuid()); orang && orang->pw_dir)
        dasar = std::string(orang->pw_dir) + "/.config";
    std::ifstream berkas(dasar + "/bayu/tweak.conf");
    bool bagian = false;
    for (std::string baris; std::getline(berkas, baris);) {
        std::erase_if(baris, [](unsigned char c) { return std::isspace(c); });
        if (baris.starts_with('['))
            bagian = baris == "[Window]";
        else if (bagian && baris.starts_with("ButtonsLeft="))
            return baris == "ButtonsLeft=true";
    }
    return false;
}

// Fungsi asli berikutnya di urutan pustaka. `this` adalah argumen pertama pada ABI Itanium.
template<typename Hasil, typename... Argumen>
auto asli(const char* simbol)
{
    void* alamat = dlsym(RTLD_NEXT, simbol);
    if (!alamat)
        std::abort();
    return reinterpret_cast<Hasil (*)(Argumen...)>(alamat);
}

// Anggota privat hanya boleh disentuh pada toolkit yang dipakai saat membangun. Setelah Bayu
// diperbarui, sidiknya (build ID) berbeda dan pustaka ini meneruskan semuanya ke yang asli.
bool toolkitCocok()
{
    struct Cari { ElfW(Addr) alamat; bool cocok; } cari {
        reinterpret_cast<ElfW(Addr)>(dlsym(RTLD_NEXT, "_ZN4bayu2ui12WindowHeader6layoutEv")), false};
    dl_iterate_phdr([](dl_phdr_info* info, size_t, void* data) {
        auto* cari = static_cast<Cari*>(data);
        const auto* awal = info->dlpi_phdr;
        const auto* akhir = awal + info->dlpi_phnum;
        if (std::none_of(awal, akhir, [&](const ElfW(Phdr)& p) {
                const ElfW(Addr) mulai = info->dlpi_addr + p.p_vaddr;
                return p.p_type == PT_LOAD && cari->alamat >= mulai && cari->alamat < mulai + p.p_memsz;
            }))
            return 0;
        for (const auto* p = awal; p != akhir; ++p) {
            if (p->p_type != PT_NOTE)
                continue;
            const char* di = reinterpret_cast<const char*>(info->dlpi_addr + p->p_vaddr);
            const char* ujung = di + p->p_memsz;
            const size_t rata = p->p_align == 8 ? 8 : 4;
            while (di + sizeof(ElfW(Nhdr)) <= ujung) {
                const auto* catatan = reinterpret_cast<const ElfW(Nhdr)*>(di);
                const auto* nama = di + sizeof(*catatan);
                const auto isi = (sizeof(*catatan) + catatan->n_namesz + rata - 1) / rata * rata;
                if (catatan->n_type == NT_GNU_BUILD_ID && catatan->n_namesz == 4 && !std::memcmp(nama, "GNU", 4)) {
                    std::string sidik;
                    for (size_t i = 0; i < catatan->n_descsz; ++i) {
                        const auto bita = static_cast<unsigned char>(di[isi + i]);
                        sidik += "0123456789abcdef"[bita >> 4];
                        sidik += "0123456789abcdef"[bita & 15];
                    }
                    cari->cocok = sidik == TOOLKIT_ID;
                    return 1;
                }
                di += (isi + catatan->n_descsz + rata - 1) / rata * rata;
            }
        }
        return 1;
    }, &cari);
    return cari.cocok;
}

bool aktif()
{
    // Compositor menggambar tombolnya sendiri.
    static const bool nilai = !std::string(program_invocation_short_name).starts_with("bayu-compositor")
            && bacaSetelan() && toolkitCocok();
    return nilai;
}

std::array<HeaderButton*, 3> urutan(const WindowHeader* header)
{
    return {header->m_close, header->m_minimize, header->m_maximize};
}

// Dialog hanya punya tombol tutup, dan judulnya di kiri: tombolnya tetap di kanan.
bool diKiri(const WindowHeader* header)
{
    return header->m_minimize->isVisible() || header->m_maximize->isVisible();
}

WindowHeader* headerDari(const HeaderButton* tombol)
{
    auto* header = dynamic_cast<WindowHeader*>(tombol->parent());
    if (!header)
        return nullptr;
    const auto semua = urutan(header);
    return std::find(semua.begin(), semua.end(), tombol) == semua.end() ? nullptr : header;
}

// Tombol tutup milik dialog yang menata tombolnya sendiri.
bool tutupDialog(const HeaderButton* tombol)
{
    return tombol->m_artwork == "close" && tombol->m_size == 32;
}

// Isi yang menata diri menurut lebar bilah sisi: tetap mulai dari tepi jendela.
bool isiBerbilahSisi(const View* isi)
{
    for (const auto& anak : isi->children()) {
        const std::string& nama = anak->name();
        if (nama == "backButton" || nama == "applicationTitle")
            return true;
        for (const auto& cucu : anak->children()) {
            if (cucu->name() == "back")
                return true;
        }
    }
    return false;
}

WindowHeader* headerJendela(const Window* jendela)
{
    const View* akar = jendela ? jendela->contentView() : nullptr;
    if (!akar)
        return nullptr;
    for (const auto& anak : akar->children()) {
        if (auto* header = dynamic_cast<WindowHeader*>(anak.get()); header && header->isVisible() && diKiri(header))
            return header;
    }
    return nullptr;
}

void gambarLampu(Painter& painter, const HeaderButton* tombol, bool tunjuk, bool redup)
{
    const std::string nama = tombol->currentArtwork();
    const bool tutup = nama == "close", kecil = nama == "minimize";
    Color warna = tutup ? Color::rgb(0xFF5F57) : kecil ? Color::rgb(0xFEBC2E) : Color::rgb(0x28C840);
    if (tombol->m_pressed)
        warna = tutup ? Color::rgb(0xD9453E) : kecil ? Color::rgb(0xD99A1C) : Color::rgb(0x1F9D32);
    else if (redup && !tunjuk)
        warna = Color::rgb(0x8E8E93).withAlpha(.55);
    const RectF tepi = tombol->localRect();
    // Pusatnya di piksel perangkat, supaya ketiganya sama tajam.
    const double skala = painter.scale();
    const double x = std::round((tepi.width - kLampu) / 2 * skala) / skala;
    const double y = std::round((tepi.height - kLampu) / 2 * skala) / skala;
    painter.drawSmoothRectangle({x, y, kLampu, kLampu}, kLampu / 2, warna, 1, Color::rgb(0x000000).withAlpha(.14));
    if (!tunjuk)
        return;
    const Color tinta = Color::rgb(0x000000).withAlpha(.6);
    const double cx = x + kLampu / 2, cy = y + kLampu / 2;
    const auto garis = [&](double x1, double y1, double x2, double y2) {
        painter.drawLine({cx + x1, cy + y1}, {cx + x2, cy + y2}, tinta, 1.4 * skala);
    };
    if (tutup) {
        garis(-2.6, -2.6, 2.6, 2.6);
        garis(-2.6, 2.6, 2.6, -2.6);
    } else if (kecil) {
        garis(-3.4, 0, 3.4, 0);
    } else {
        // Dua segitiga: menjauh untuk membesarkan, bertemu untuk memulihkan.
        const bool pulih = nama == "restore";
        for (const double s : {-1.0, 1.0}) {
            const double sudut = pulih ? .5 * s : 3.2 * s, lengan = pulih ? 3.6 * s : -4.2 * s;
            Path segitiga;
            segitiga.moveTo({cx + sudut, cy + sudut});
            segitiga.lineTo({cx + sudut + lengan, cy + sudut});
            segitiga.lineTo({cx + sudut, cy + sudut + lengan});
            segitiga.close();
            painter.fillPath(segitiga, tinta);
        }
    }
}

void gambarUlangKelompok(HeaderButton* tombol)
{
    if (WindowHeader* header = headerDari(tombol)) {
        for (HeaderButton* satu : urutan(header))
            satu->requestPaint();
    }
    tombol->requestPaint();
}

} // namespace

void WindowHeader::layout()
{
    static const auto semula = asli<void, WindowHeader*>("_ZN4bayu2ui12WindowHeader6layoutEv");
    if (!aktif() || !diKiri(this)) {
        semula(this);
        return;
    }
    const bool berbilahSisi = m_content && isiBerbilahSisi(m_content);
    // Isi yang digeser ke samping tombol ditata di tengah header, jadi tombolnya juga.
    const double atas = m_buttonsCentered || (m_content && !berbilahSisi)
            ? std::floor((geometry().height - kTinggi) / 2) : m_buttonMargin;
    double x = kMulai;
    for (HeaderButton* tombol : urutan(this)) {
        if (!tombol->isVisible())
            continue;
        tombol->setGeometry({x, atas, kSel, kTinggi});
        x += kSel;
    }
    if (!m_content)
        return;
    const double mulai = berbilahSisi ? 0 : x + 6;
    m_content->setGeometry({mulai, 0, std::max(0.0, geometry().width - 8 - mulai), geometry().height});
}

void HeaderButton::paint(Painter& painter)
{
    static const auto semula = asli<void, HeaderButton*, Painter&>("_ZN4bayu2ui12HeaderButton5paintERNS0_7PainterE");
    WindowHeader* header = aktif() ? headerDari(this) : nullptr;
    if (!header && !(aktif() && tutupDialog(this))) {
        semula(this, painter);
        return;
    }
    bool tunjuk = m_hovered || m_pressed;
    if (header) {
        for (const HeaderButton* satu : urutan(header))
            tunjuk = tunjuk || (satu->isVisible() && satu->m_hovered);
    }
    const Window* jendela = window();
    gambarLampu(painter, this, tunjuk, jendela && !jendela->isActive());
}

void HeaderButton::pointerEnter()
{
    static const auto semula = asli<void, HeaderButton*>("_ZN4bayu2ui12HeaderButton12pointerEnterEv");
    semula(this);
    if (aktif())
        gambarUlangKelompok(this);
}

void HeaderButton::pointerLeave()
{
    static const auto semula = asli<void, HeaderButton*>("_ZN4bayu2ui12HeaderButton12pointerLeaveEv");
    semula(this);
    if (aktif())
        gambarUlangKelompok(this);
}

// Nama aplikasi di pojok kiri atas memberi tempat kepada tombol, seperti di macOS.
void Label::paint(Painter& painter)
{
    static const auto semula = asli<void, Label*, Painter&>("_ZN4bayu2ui5Label5paintERNS0_7PainterE");
    if (aktif()) {
        const PointF sudut = mapToWindow({0, 0});
        if (sudut.x >= 0 && sudut.x < kAkhir && sudut.y >= 0 && sudut.y < 48) {
            const WindowHeader* header = headerJendela(window());
            if (header && sudut.y + geometry().height / 2 < header->geometry().height)
                return;
        }
    }
    semula(this, painter);
}

void View::setGeometry(const RectF& tujuan)
{
    static const auto semula = asli<void, View*, const RectF&>("_ZN4bayu2ui4View11setGeometryERKNS0_5RectFE");
    if (aktif() && m_parent && !m_name.empty()) {
        RectF baru = tujuan;
        if (m_name == "title" && m_parent->name() == "headerContent") {
            // Terminal: judulnya di tengah jendela, padahal isinya kini mulai setelah tombol.
            baru.x = std::max(4.0, baru.x - m_parent->geometry().x);
        } else if (m_name == "sidebarButton" && baru.x < kAkhir) {
            baru.x = kAkhir;  // Kalender tanpa bilah sisi
        } else if (m_name == "viewSwitch") {
            baru.x = std::max(baru.x, kAkhir + 32 + 12);
        }
        semula(this, baru);
        return;
    }
    semula(this, tujuan);
}

} // namespace bayu::ui
