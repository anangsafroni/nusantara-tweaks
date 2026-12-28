// Alat uji (LD_PRELOAD): potret isi tiap jendela aplikasi Bayu dari dalam prosesnya, lalu keluar.
#include <cstdio>
#include <cstdlib>
#include <dlfcn.h>
#include <string>

#include "base/event_loop.h"
#include "base/timer.h"
#include "ui/application.h"
#include "ui/bitmap.h"
#include "ui/header_button.h"
#include "ui/view.h"
#include "ui/window.h"

using namespace bayu;

// POTRET_TUNJUK: seolah penunjuk ada di atas tombol tutup.
static void tunjuk(ui::View* view)
{
    if (auto* tombol = dynamic_cast<ui::HeaderButton*>(view); tombol && tombol->m_artwork == "close")
        tombol->m_hovered = true;
    for (const auto& anak : view->children())
        tunjuk(anak.get());
}

// Proses anak, seperti shell di Terminal, tidak ikut memuat alat ini.
__attribute__((constructor)) static void lepas() { unsetenv("LD_PRELOAD"); }

int ui::Application::run()
{
    auto semula = reinterpret_cast<int (*)(ui::Application*)>(dlsym(RTLD_NEXT, "_ZN4bayu2ui11Application3runEv"));
    static base::Timer jeda;
    jeda.setSingleShot(true);
    jeda.onTimeout = [this] {
        int nomor = 0;
        for (ui::Window* jendela : windows()) {
            if (ui::View* isi = jendela->contentView()) {
                if (const char* lebar = std::getenv("POTRET_LEBAR")) {
                    jendela->m_size = {std::atof(lebar), 600};
                    isi->setGeometry({0, 0, std::atof(lebar), 600});
                }
                if (std::getenv("POTRET_TUNJUK"))
                    tunjuk(isi);
                const std::string nama = std::string(std::getenv("POTRET")) + "-" + std::to_string(nomor++) + ".png";
                std::printf("%s %d\n", nama.c_str(), int(isi->grab(1.5).savePng(nama)));
            }
        }
        std::fflush(stdout);
        std::_Exit(0);
    };
    jeda.start(std::chrono::milliseconds(3500));
    return semula(this);
}
