#!/bin/bash
# Membangun pustaka tombol jendela, di kontainer yang sama dengan compositor. Hasil: ../hasil/tombol/
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$here/hasil/tombol"
sidik=$(readelf -n /usr/lib64/libbayu-toolkit.so.1 | sed -n 's/.*Build ID: //p')
[ -n "$sidik" ]
podman run --rm -e SIDIK="$sidik" --security-opt label=disable --network none -v "$here:/k" \
  -v /usr/include/bayu-toolkit:/usr/include/bayu-toolkit:ro \
  $(for f in /usr/lib64/libbayu-toolkit*.so*; do echo "-v $f:$f:ro"; done) localhost/bayu-tweak-build bash -euc '
  opsi="-std=c++20 -O2 -fPIC -shared -fno-access-control -Wall -Wextra -I/usr/include/bayu-toolkit"
  batas="-Wl,--unresolved-symbols=ignore-all -Wl,-z,now"
  # Tanpa SONAME, dan yang asli dituju dengan jalur lengkap: dengan begitu keduanya bisa dimuat bersama.
  echo | g++ -shared -x c++ - -o /tmp/asli.so -Wl,-soname,/usr/lib64/libbayu-toolkit.so.1
  g++ $opsi "-DTOOLKIT_ID=\"$SIDIK\"" /k/tombol/tombol.cpp -o /k/hasil/tombol/libbayu-toolkit.so.1 $batas -Wl,--no-as-needed \
    /tmp/asli.so -ldl
  g++ $opsi /k/tombol/potret.cpp -o /k/hasil/potret.so -Wl,--unresolved-symbols=ignore-all -ldl'
readelf -d "$here/hasil/tombol/libbayu-toolkit.so.1" | grep -E 'NEEDED|SONAME'
