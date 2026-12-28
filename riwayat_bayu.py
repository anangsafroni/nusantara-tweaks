#!/usr/bin/env python3
"""Susun riwayat Claude Code (sebelum -> sesudah) menjadi file Markdown.
Hanya membaca riwayat; tidak mengubah file proyek.
Pakai: python3 riwayat_bayu.py [kata-kunci-folder]
       python3 riwayat_bayu.py semua   (semua proyek)"""
import json, sys
from datetime import datetime
from pathlib import Path

kunci = sys.argv[1] if len(sys.argv) > 1 else "nusantara-tweaks"
akar = Path.home() / ".claude" / "projects"
semua = kunci == "semua"
hasil = Path.cwd() / ("RIWAYAT-SEMUA.md" if semua else "RIWAYAT-PERUBAHAN.md")
MAKS = 3000

def potong(s):
    s = str(s or "")
    return s if len(s) <= MAKS else s[:MAKS] + "\n... (dipotong)"

def blok(s):
    s = potong(s) or "(kosong)"
    pagar = "```"
    while pagar in s:
        pagar += "`"
    return f"{pagar}\n{s}\n{pagar}\n"

def waktu(t):
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "?"

files = [f for f in akar.rglob("*.jsonl") if semua or kunci in str(f.relative_to(akar).parts[0])] if akar.exists() else []
if not files:
    sys.exit(f"Tidak ada riwayat untuk '{kunci}' di {akar}")

sesi = []
for f in files:
    data = []
    for baris in f.open(encoding="utf-8", errors="replace"):
        try:
            d = json.loads(baris)
        except ValueError:
            continue
        if isinstance(d, dict):
            data.append(d)
    awal = min((d["timestamp"] for d in data if d.get("timestamp")), default="")
    sesi.append((awal, f, data))
sesi.sort(key=lambda x: (x[0], str(x[1])))

out = [f"# Riwayat perubahan: {kunci}\n"]
n = minta = 0
for awal, f, data in sesi:
    out.append(f"\n## Sesi {waktu(awal)} ({f.stem})\n\nProyek: `{f.relative_to(akar).parts[0]}`\n")
    # hasil tiap alat: gagal/tidak, dan isi file sebelum ditimpa
    gagal, asli = set(), {}
    for d in data:
        isi = (d.get("message") or {}).get("content")
        for b in isi if isinstance(isi, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                i = b.get("tool_use_id")
                if b.get("is_error"):
                    gagal.add(i)
                r = d.get("toolUseResult")
                if isinstance(r, dict) and r.get("originalFile"):
                    asli[i] = r["originalFile"]
    for d in data:
        isi, t = (d.get("message") or {}).get("content"), waktu(d.get("timestamp") or "")
        if isinstance(isi, str):
            isi = [{"type": "text", "text": isi}]
        for b in isi if isinstance(isi, list) else []:
            if not isinstance(b, dict):
                continue
            if d.get("type") == "user" and b.get("type") == "text" and not d.get("isMeta") and not d.get("isSidechain"):
                teks = b.get("text", "").strip()
                if teks and not teks.startswith("<"):
                    minta += 1
                    out.append(f"\n### Permintaan ({t})\n\n{blok(teks)}")
            elif d.get("type") == "assistant" and b.get("type") == "tool_use":
                x, nama, i = b.get("input") or {}, b.get("name"), b.get("id")
                st = " [GAGAL/DITOLAK]" if i in gagal else ""
                if nama in ("Edit", "MultiEdit"):
                    for e in x.get("edits") or [x]:
                        n += 1
                        out.append(f"\n#### Perubahan {n}: `{x.get('file_path')}` ({t}){st}\n\nSebelum:\n{blok(e.get('old_string'))}\nSesudah:\n{blok(e.get('new_string'))}")
                elif nama == "Write":
                    n += 1
                    sblm = asli.get(i) or "(file baru, atau isi lama tidak tercatat)"
                    out.append(f"\n#### Perubahan {n}: `{x.get('file_path')}` ditulis penuh ({t}){st}\n\nSebelum:\n{blok(sblm)}\nSesudah:\n{blok(x.get('content'))}")
                elif nama == "Bash":
                    out.append(f"\nPerintah ({t}){st}:\n{blok(x.get('command'))}")
hasil.write_text("\n".join(out), encoding="utf-8")
print(f"Selesai: {len(sesi)} file sesi, {minta} permintaan, {n} perubahan file -> {hasil}")
