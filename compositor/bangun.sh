#!/bin/bash
# Membangun compositor Nusantara Tweaks dari sumber Bayu + efek.patch, di Podman, tanpa root.
# Hasil: compositor/hasil/{bayu-compositor,bayu-session,versi,tombol/}
# Pakai: bangun.sh [folder-kerja]   (UJI=1: bangun dan jalankan juga uji efek)
set -Eeuo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -m "${1:-$HOME/.cache/bayu-tweak}")
commit=48091074                       # sumber bayu-desktop 0.3.37
version=$(rpm -q --qf '%{VERSION}-%{RELEASE}' bayu-desktop)
case $version in 0.3.37-1.*) ;; *)
  echo "efek.patch dibuat untuk Bayu 0.3.37, yang terpasang $version." >&2; exit 1;; esac
mkdir -p "$work" "$here/hasil"
src=$work/bayu
if [ ! -d "$src/.git" ]; then
  git clone --branch v0.3.37 --depth 1 https://github.com/igos-nusantara/bayu.git "$src" ||
    git clone https://github.com/igos-nusantara/bayu.git "$src"
  git -C "$src" checkout --quiet --detach "$commit"
  git -C "$src" apply --index "$here/efek.patch"
fi
podman image exists localhost/bayu-tweak-build ||
  podman build -t localhost/bayu-tweak-build -f "$here/Containerfile" "$here"
# Pustaka dan header toolkit diambil dari Bayu yang terpasang, supaya ABI-nya pasti sama.
mounts=()
for p in /usr/include/bayu /usr/include/bayu-toolkit /usr/lib64/libbayu-*.so* \
         /usr/lib64/cmake/Bayu{Toolkit,Clients,Files}; do mounts+=(-v "$p:$p:ro"); done
targets=bayu-compositor
[ -z "${UJI:-}" ] || targets+=" effects_test effects_pixel_test window_animation_test motion_test shadow_pixel_test
  decoration_test tweaks_test launcher_test launcher_window_test menubar_test dock_test shell_components_test notch_test notification_view_test controlcenter_test wallpaper_test statusbar_view_test shadow_controller_test session_lock_test"
podman run --rm --security-opt label=disable --network none -e UJI="${UJI:-}" -e TARGETS="$targets" \
  -v "$work:/kerja" "${mounts[@]}" localhost/bayu-tweak-build bash -Eeuo pipefail -c '
  c=/kerja/bayu/components
  # Dari bayu-core hanya sesinya yang dipakai; sisanya butuh pustaka lain.
  mkdir -p /kerja/core && cp -a $c/bayu-core/. /kerja/core/
  sed -i -E "/^add_subdirectory\((appruntime|locales|privacy|screenrecorder|polkit-agent|bayu-services)\)/d" /kerja/core/CMakeLists.txt
  # libbayu-toolkit.so membawa pustakanya sendiri yang tidak ada di kontainer ini.
  opts="-G Ninja -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBEXECDIR=libexec -DCMAKE_BUILD_TYPE=Release
        -DCMAKE_EXE_LINKER_FLAGS=-Wl,--unresolved-symbols=ignore-in-shared-libs"
  testing=OFF; [ -z "$UJI" ] || testing=ON
  cmake -S /kerja/core -B /kerja/b-core $opts -DBUILD_TESTING=OFF > /kerja/core.log
  cmake -S $c/bayu-compositor -B /kerja/b-comp $opts -DBUILD_TESTING=$testing > /kerja/comp.log
  cmake --build /kerja/b-core --target bayu-session
  cmake --build /kerja/b-comp --target $TARGETS -- -k 0
  [ -z "$UJI" ] || cp -a /usr/lib64/libgtest*.so* /kerja/b-comp/'
if [ -n "${UJI:-}" ]; then  # dijalankan di sini, dengan pustaka Bayu yang sebenarnya
  # Terisolasi: ~/.config dan bus sesi yang asli tidak tersentuh. Gambarnya di folder-kerja/gambar.
  mkdir -p "$work/gambar" "$work/uji" "$HOME/.config" "$HOME/.cache"; rm -f "$work"/uji/*
  export work kamera=$here/../app/kamera.py terminal=$here/../app/terminal.py perekam=$here/../app/perekam.py
  # Yang paling lama, notch_test, dibagi tiga supaya jalan bersamaan.
  find "$work/b-comp" -name '*_test' -type f -perm -u+x | while read -r t; do
    n=1; [ "$(basename "$t")" != notch_test ] || n=6
    for ((i = 0; i < n; i++)); do echo "$t $i $n"; done
  done | sort -t' ' -k3nr | xargs -P4 -L1 bash -c '
    log=$work/uji/$(basename "$0")-$1
    timeout 300 bwrap --ro-bind / / --dev-bind /dev /dev --proc /proc --tmpfs /tmp \
      --tmpfs "$HOME/.config" --tmpfs "$HOME/.cache" --bind "$work" "$work" --unshare-pid --die-with-parent \
      --unsetenv DBUS_SESSION_BUS_ADDRESS --unsetenv WAYLAND_DISPLAY --unsetenv DISPLAY \
      --setenv LD_LIBRARY_PATH "$work/b-comp" --setenv LIBGL_ALWAYS_SOFTWARE 1 --setenv EGL_PLATFORM surfaceless \
      --setenv NUSANTARA_KAMERA "$kamera" --setenv NUSANTARA_TERMINAL "$terminal" --setenv NUSANTARA_PEREKAM "$perekam" --setenv GTEST_SHARD_INDEX "$1" --setenv GTEST_TOTAL_SHARDS "$2" \
      --setenv BAYU_EFFECTS_TEST_IMAGES "$work/gambar" dbus-run-session -- "$0" > "$log" 2>&1 &&
      echo "lulus  $(basename "$log"): $(grep -c "       OK " "$log")" || { echo "GAGAL  $(basename "$log")"; touch "$log.gagal"; }'
  ! compgen -G "$work/uji/*.gagal" > /dev/null || { echo "Ada uji yang gagal; lihat $work/uji" >&2; exit 1; }
fi
install -s -m755 "$(find "$work/b-comp" -name bayu-compositor -type f -perm -u+x | head -1)" "$here/hasil/bayu-compositor"
install -s -m755 "$(find "$work/b-core" -name bayu-session -type f -perm -u+x | head -1)" "$here/hasil/bayu-session"
"$here/tombol/bangun.sh"  # tombol jendela di kiri untuk aplikasi Bayu
echo "$version" > "$here/hasil/versi"
echo "Selesai: $here/hasil"
