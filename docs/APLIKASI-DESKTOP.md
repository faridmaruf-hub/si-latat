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
npm run build            # installer NSIS + MSI (butuh kunci tanda tangan, lihat di bawah)
npm run build:portable   # dist-portable/Si Latat <versi> (portable).zip
npm run rilis            # rilis lengkap: publik + biro + latest.json (lihat "Rilis & pembaruan otomatis")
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

Versi dinaikkan di `desktop/src-tauri/tauri.conf.json`, `desktop/src-tauri/Cargo.toml`,
`desktop/package.json`, dan `tukang_catat/__init__.py` (ditampilkan di dialog Tentang;
`tests/test_versi.py` gagal bila keempatnya tidak sama).

## Rilis & pembaruan otomatis

Sejak 0.2.0, aplikasi yang terpasang memeriksa pembaruan setiap kali dibuka: layar pembuka
mengambil `latest.json` dari rilis GitHub terbaru (batas waktu 5 dtk; tanpa internet langsung
lanjut). Bila ada versi baru: **Perbarui sekarang** (unduh, periksa tanda tangan, pasang dengan
installer NSIS mode *passive*, buka lagi) atau **Nanti saja**. Versi portable (berpenanda
`resources/PORTABLE`) hanya diberi tombol ke halaman unduhan. Versi pertama yang membawa fitur
ini (0.2.0) harus dipasang manual sekali di setiap komputer.

Di halaman aplikasi, dialog **Tentang (ⓘ)** punya tombol **Periksa pembaruan** (server membaca
`latest.json` yang sama, `/api/pembaruan`, disimpan sejam) dan titik merah di tombol ⓘ bila ada
versi baru (dicek diam-diam 30 dtk setelah dibuka lalu tiap 6 jam). **Perbarui sekarang** membawa
jendela ke layar pembuka (`?perbarui=1`, alamatnya diteruskan Rust lewat
`TUKANG_CATAT_LAYAR_PEMBUKA`) yang menjalankan pembaruan yang sama; ditahan selama ada rekam
langsung di jendela mana pun, karena memperbarui menutup aplikasi.

**Kunci tanda tangan.** Installer diberi tanda tangan dengan kunci rahasia milik pemilik; kunci
publiknya ada di `tauri.conf.json` (`plugins.updater.pubkey`). Paket yang tanda tangannya tidak
cocok ditolak (diuji: paket yang diubah 1 byte ditolak). Kunci rahasia tidak pernah masuk repo
atau percakapan; simpan di dua tempat (pengelola kata sandi + cadangan). Hilang = tidak ada
pembaruan yang dikenali lagi (semua komputer dipasang ulang manual dengan kunci baru).
Saat build, isi:
```powershell
$env:TAURI_SIGNING_PRIVATE_KEY = "$env:USERPROFILE\.tauri\si-latat.key"
$env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD = "<kata sandi kunci>"
```

**Dua jenis installer dari satu versi** (`scripts/rilis.mjs` → `desktop/dist-rilis/v<versi>/`):
- `publik/`: tanpa kop, bertanda tangan, + `latest.json` + portable zip. Diunggah ke GitHub
  (`--terbitkan`); untuk portofolio dan sumber pembaruan otomatis.
- `biro/`: berkop UMBJM, hanya untuk **pemasangan pertama** di komputer biro, tidak diunggah.
  Saat pertama dibuka, kop disalin ke `Dokumen\Si Latat\kop-bawaan.docx`
  (`daftar_hadir.simpan_kop_bawaan`), jadi kop tetap ada setelah diperbarui dari rilis publik.

**Pemasangan di atas versi lama** (pembaruan otomatis maupun klik dua kali installer): tidak
perlu mencopot dulu. Kait `src-tauri/windows/hooks.nsh` mengosongkan kode yang dikemas
(`resources\app`, `resources\bin`) sebelum memasang, jadi isi folder aplikasi selalu sama dengan
installer-nya. Runtime Python, model, log, dan Dokumen\Si Latat tidak tersentuh. Klik dua kali
installer saat versi lama terpasang menampilkan halaman "Uninstall before installing" (disarankan
oleh templat Tauri) atau "Do not uninstall": keduanya aman, data tetap.

Langkah rilis: naikkan versi (empat berkas di atas), tulis `desktop/catatan-rilis/<versi>.md`
(tampil di layar "versi baru tersedia"), commit & push (skrip hanya mengemas berkas yang dilacak
git), lalu `npm run rilis`, periksa hasilnya, dan `node scripts/rilis.mjs --terbitkan`.

Uji tanpa menyentuh aplikasi terpasang: build debug lalu jalankan dengan
`TUKANG_CATAT_PEMBARUAN_URL=<latest.json lain>` dan `TUKANG_CATAT_PEMBARUAN_UJI=1` (unduh +
periksa tanda tangan, pemasangan dilewati).

## Catatan

- **Tanda petik di jalur folder** (`FARID MA'RUF`) membuat `rc.exe` gagal membaca ikon
  (`RC2135 file not found ... MA\'RUF`). `build.rs` menyalin ikon ke folder TEMP bila
  jalurnya mengandung tanda petik.
- Tutup Si Latat sebelum build ulang, kalau tidak penggantian exe gagal ("Access is denied").
- Mac: kode Tauri sudah lintas platform (uv dicari di PATH bila tidak dibundel), tetapi
  build Mac harus dibuat di Mac dan belum diuji.
