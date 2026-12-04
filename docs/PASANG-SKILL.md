# Memasang skill "Si Latat" di claude.ai

Skill berisi bagian yang **tetap**: bentuk notula & berita acara UMBJM, gaya rilis
umbjm.ac.id, aturan media sosial, dan aturan ketelitian. Prompt dari aplikasi
(tombol **Salin prompt untuk Claude**) hanya membawa bagian yang berubah.

## Langkah

1. Buat paket skill:
   ```bash
   .venv/Scripts/python tools/buat_skill_zip.py
   ```
   Hasilnya `dist/si-latat.zip`.
2. Di claude.ai buka **Settings → Capabilities**. Pastikan *Code execution and file
   creation* aktif (skill membutuhkannya).
3. Di bagian **Skills**, pilih unggah skill, lalu pilih `dist/si-latat.zip`.
4. Aktifkan skill **si-latat**.

Setelah skill diperbarui (mis. aturan atau templat berubah), buat ulang zip dan
unggah lagi.

## Templat Word pribadi (opsional)

Agar Claude bisa membuat berkas `.docx` lengkap dengan kop resmi, salin templat Word
UMBJM ke `skill/si-latat/assets/` sebelum membuat zip. Folder itu **tidak
ikut ke repo** (lihat `.gitignore`) karena berisi kop resmi lembaga.

## Tanpa skill

Prompt tetap bisa dipakai tanpa skill: aturan ketelitian ikut tertulis di prompt.
Bentuk dokumennya saja yang kurang seragam.


Skill ini dahulu bernama **tukang-catat**. Jika versi lama masih terpasang di claude.ai,
hapus dulu lalu unggah `dist/si-latat.zip`, supaya Claude tidak memilih skill yang lama.
