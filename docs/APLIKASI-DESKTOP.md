# Aplikasi desktop Si Latat (Tauri): installer EXE, MSI, dan portable

Folder `desktop/` membungkus Si Latat menjadi aplikasi Windows. Polanya sama
dengan MIG Hub: tiga keluaran tiap rilis, yaitu installer NSIS (`.exe`), installer MSI,
dan zip portable.

## Cara kerja

```
Si Latat.exe (Tauri, ±10 MB)
 ├─ layar pembuka (desktop/ui): periksa komponen → peringatan → [Pasang sekarang]
 ├─ resources/bin/uv.exe        pemasang Python & pustaka (dibundel)
 └─ resources/app/              kode Python Si Latat (salinan dari git)

%LOCALAPPDATA%\Si Latat\         dibuat saat pemasangan pertama
 ├─ runtime\python, runtime\venv  Python 3.12 + pustaka (±1 GB setelah terpasang)
 ├─ models\                       model VAD & sidik suara (26 MB)
 └─ server.log                    log server terakhir

Dokumen\Si Latat\                rekaman, transkrip, prompt (TUKANG_CATAT_DATA)
```

- Saat dibuka, aplikasi memeriksa tiga komponen: **Python 3.12**, **pustaka** (isi
  `requirements.txt` dibandingkan dengan yang terakhir terpasang, jadi pembaruan aplikasi
  yang menambah pustaka otomatis meminta "Lengkapi sekarang"), dan **model pembeda suara**.
  Ruang disk < 3 GB juga diperingatkan.
- Jika ada yang kurang, muncul peringatan ⚠, daftar komponen, tombol **Pasang sekarang**
  dengan kemajuan dan log, serta perintah manual (untuk kasus antivirus/proxy).
- Python dipasang oleh `uv` ke folder aplikasi sendiri: tidak perlu Python di komputer,
  tidak mengubah Python lain, tanpa hak admin.
- Setelah siap, `run.py` dinyalakan di `127.0.0.1:8770` (atau port kosong berikutnya;
  8765 dibiarkan untuk menjalankan `run.py` langsung), lalu jendela pindah ke aplikasi.
- Server Python masuk ke Job Object Windows: ikut berhenti saat aplikasi ditutup,
  termasuk jika aplikasi berhenti mendadak. Jika server berhenti sendiri, jendela kembali
  ke layar pembuka dengan tombol **Nyalakan lagi**.
- yt-dlp diperbarui diam-diam di latar setiap aplikasi dibuka (YouTube sering berubah).
- Tautan keluar (claude.ai, dll.) dibuka di browser biasa; unduhan berkas memakai
  pengelola unduhan WebView2 (masuk ke folder Unduhan).
- Model Whisper tetap diunduh otomatis oleh faster-whisper saat transkripsi pertama.

## Membuat build

Prasyarat (sekali): Rust (MSVC), Visual Studio Build Tools (C++), Node.js.
`uv.exe` diletakkan di `desktop/.cache/uv.exe`, diunduh sekali dari rilis resmi
https://github.com/astral-sh/uv/releases (berkas `uv-x86_64-pc-windows-msvc.zip`).

```bash
cd desktop
npm install
npm run build            # installer NSIS + MSI
npm run build:portable   # dist-portable/Si Latat <versi> (portable).zip
```

Hasil:
- `desktop/src-tauri/target/release/bundle/nsis/Si Latat_<versi>_x64-setup.exe`
- `desktop/src-tauri/target/release/bundle/msi/Si Latat_<versi>_x64_en-US.msi`
- `desktop/dist-portable/Si Latat <versi> (portable).zip`

`beforeBuildCommand` (`scripts/siapkan-sumber.mjs`) menyalin kode Python yang dilacak git
ke `src-tauri/resources/app/`, jadi perubahan yang belum di-commit sebagai berkas baru
tidak ikut (berkas lama yang diubah ikut dalam keadaan terkini).

Kop bawaan daftar hadir: bila `skill/si-latat/assets/templat-kop-umbjm.docx` ada di komputer
build, skrip yang sama menyalinnya ke `resources/app/tukang_catat/templat/kop-bawaan.docx`,
jadi setiap installer sudah berkop UMBJM. Templat itu tidak ada di repo publik; build dari
repo publik menghasilkan daftar hadir A4 polos, dan pengguna memasang kop sendiri lewat
**ganti templat kop…** (tersimpan sebagai `Dokumen\Si Latat\templat-kop.docx`).

Kop bawaan daftar hadir: bila `skill/si-latat/assets/templat-kop-umbjm.docx` ada di komputer
build, skrip yang sama menyalinnya ke `resources/app/tukang_catat/templat/kop-bawaan.docx`,
jadi setiap installer sudah berkop UMBJM. Templat itu tidak ada di repo publik; build dari
repo publik menghasilkan daftar hadir A4 polos, dan pengguna memasang kop sendiri lewat
**ganti templat kop…** (tersimpan di Dokumen\Si Latat	emplat-kop.docx).

Versi dinaikkan di `desktop/src-tauri/tauri.conf.json`, `desktop/src-tauri/Cargo.toml`,
dan `desktop/package.json`.

## Catatan

- **Tanda petik di jalur folder** (`FARID MA'RUF`) membuat `rc.exe` gagal membaca ikon
  (`RC2135 file not found ... MA\'RUF`). `build.rs` menyalin ikon ke folder TEMP bila
  jalurnya mengandung tanda petik.
- Tutup Si Latat sebelum build ulang, kalau tidak penggantian exe gagal ("Access is denied").
- Mac: kode Tauri sudah lintas platform (uv dicari di PATH bila tidak dibundel), tetapi
  build Mac harus dibuat di Mac dan belum diuji.
