# Si Latat

**Si Latat** (Sistem Penyusun Laporan, Pencatat, dan Penulis Surat), dahulu bernama *Tukang Catat*: aplikasi pencatat notula rapat yang cerdas, gratis, dan berjalan **offline di komputer sendiri**. Nama ini untuk penggunaan pribadi dan internal; repo dan skill Claude bernama `si-latat`; nama paket kode tetap `tukang_catat`.

Dibuat oleh **Farid Ma'ruf** · [faridmaruf.com](https://faridmaruf.com) · [github.com/faridmaruf-hub](https://github.com/faridmaruf-hub)

Si Latat merekam rapat, mengenali **siapa yang sedang berbicara** dengan bantuan pencatat notula (manusia), lalu menghasilkan **transkrip berlabel pembicara**. Transkrip ini kemudian diolah menjadi notula, berita acara, ringkasan sambutan, rilis berita, dan unggahan media sosial menggunakan Claude dan *skill* khusus "Si Latat".

> Status: **v0.2.1** (Desember 2026), dipakai di lingkungan internal. Rekam langsung, impor rekaman/YouTube, pengenalan pembicara, transkripsi (juga sambil merekam), daftar hadir, prompt dan skill untuk Claude, serta aplikasi desktop Windows dengan pembaruan otomatis sudah berjalan.

## Unduh aplikasi Windows

Cara termudah: unduh installer dari **[halaman rilis](https://github.com/faridmaruf-hub/si-latat/releases/latest)** (`Si.Latat_<versi>_x64-setup.exe`), lalu klik dua kali. Tidak perlu hak admin. Saat pertama dibuka, Si Latat memasang Python, pustaka, dan model suara sendiri (±450 MB, sekali saja). Model Whisper diunduh saat transkripsi pertama; setelah itu merekam, mentranskripsi, dan membuat prompt bisa dilakukan tanpa internet. Ada juga versi portable (`.zip`) yang tidak perlu dipasang.

- **Pembaruan otomatis**: setiap kali dibuka, Si Latat memeriksa versi baru dan menawarkannya ("Perbarui sekarang" / "Nanti saja"); bisa juga diperiksa dari dialog **Tentang** (tombol ⓘ). Paket pembaruan diperiksa tanda tangan digitalnya sebelum dipasang. Pemeriksaan ini hanya mengirim permintaan versi terbaru ke GitHub; audio dan transkrip tidak ikut. Daftar lengkap koneksi internet ada di **Prinsip desain** di bawah.
- Memasang versi baru di atas versi lama (pembaruan atau klik dua kali installer) tidak menyentuh rekaman, transkrip, kop surat, dan pengaturan.
- Installer belum bertanda tangan digital Microsoft: Windows SmartScreen bisa menampilkan peringatan. Pilih "More info", lalu "Run anyway".
- Daftar hadir dari installer ini berupa A4 polos; pasang kop instansi Anda lewat **ganti templat kop…** di layar Sesi baru.

Rincian aplikasi desktop dan cara membangunnya: [docs/APLIKASI-DESKTOP.md](docs/APLIKASI-DESKTOP.md). Cara pasang skill Claude: [docs/PASANG-SKILL.md](docs/PASANG-SKILL.md).

---

## Cara kerja

```
┌───────────────────────── SAAT RAPAT (real-time) ──────────────────────────┐
│  [Rekam] → deteksi suara → kenali sidik suara pembicara                   │
│     ├─ suara sudah dikenal  → dilabeli otomatis                           │
│     └─ suara baru           → pencatat ditanya: "Siapa ini?"              │
│                               (tidak ditanya dua kali untuk orang sama)   │
└───────────────────────────────────────────────────────────────────────────┘
                                     ↓
┌──────────────── TRANSKRIPSI (sambil merekam, lalu sisanya) ───────────────┐
│  Whisper mentranskripsi per giliran bicara (bahasa dideteksi per giliran) │
│  di latar selama rapat; setelah rapat tinggal bagian terakhir             │
│  → transkrip berlabel pembicara + waktu (.md / .json)                     │
└───────────────────────────────────────────────────────────────────────────┘
                                     ↓
┌───────────────────────── PENULISAN DOKUMEN (terpisah) ────────────────────┐
│  "Salin prompt untuk Claude" → claude.ai + skill "si-latat"               │
│  → notula, berita acara, ringkasan sambutan, rilis, media sosial          │
└───────────────────────────────────────────────────────────────────────────┘
```

### Prinsip desain
- **Gratis**: semua komponen open source. Penulisan notula memakai langganan Claude yang sudah ada, bukan API berbayar.
- **Privat**: audio dan transkrip tidak pernah meninggalkan komputer. Server hanya mendengarkan di `127.0.0.1`. Internet hanya dipakai untuk: memeriksa dan mengunduh pembaruan dari GitHub; memperbarui yt-dlp diam-diam setiap aplikasi desktop dibuka; mengunduh model Whisper dari Hugging Face saat pertama dipakai (pustakanya juga bisa memeriksa versi model di sana selama ada internet); dan mengunduh video bila Anda mengimpor link YouTube. Tidak satu pun membawa audio atau transkrip, dan tanpa internet langkah-langkah ini dilewati tanpa mengganggu.
- **Manusia tetap memegang kendali**: mesin membedakan suara, manusia memberi nama.
- **Lintas platform**: aplikasi web lokal (server Python kecil + tampilan di browser), jadi bisa jalan di Windows, macOS, dan Linux.

## Instalasi dari kode sumber

Untuk Windows, lebih mudah memakai installer di atas. Dari kode sumber (Windows, macOS, Linux) butuh **Python 3.10+**. Periksa dulu kesiapan komputer:

```bash
python tools/cek_hardware.py
```

Lalu pasang:

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
python tools/unduh_model.py        # model deteksi suara & sidik suara (~27 MB)
```

Model Whisper (ratusan MB sampai ~3 GB) diunduh otomatis saat transkripsi pertama.

## Pemakaian

**Windows:** klik dua kali **`Jalankan Si Latat.bat`** di folder proyek. Saat pertama kali, file ini juga memasang semua kebutuhan.

Atau lewat terminal, dari dalam folder proyek:

```bash
python run.py
```

Browser terbuka di `http://127.0.0.1:8765`.

![Konsol peserta (tema malam)](docs/gambar/konsol-malam.png)

1. **Persiapan.** Isi judul rapat dan (opsional) daftar peserta, lalu klik **Mulai Rekam**. Izinkan akses mikrofon.
   - **Sumber suara**: mikrofon (atau kabel dari mixer), atau **audio tab / layar** untuk siaran live dan rapat Zoom/Meet.
   - **Dari rekaman / YouTube**: berkas rekaman (mp3, m4a, wav, video) atau link YouTube dianalisis sekali jalan, lalu dikoreksi di pratinjau gelombang berwarna per pembicara.
   - **Transkripsi sambil merekam** (bawaan menyala): bagian rapat yang sudah lewat ditranskripsi di latar selama rekaman berjalan. Rekaman selalu didahulukan; bila komputer kewalahan, transkripsi hanya tertinggal.
   - **Daftar hadir**: tombol **Unduh daftar hadir (.docx)** membuat lembar A4 siap cetak (NO. | NAMA | JABATAN | TANDA TANGAN, 20 baris setinggi 1 cm per halaman, kolom tanda tangan dibelah dua kotak: nomor ganjil di kiri, genap di kanan) untuk diedarkan sebelum atau selama rapat. Peserta yang diisi mengisi baris teratas, sisanya kosong untuk peserta tambahan. Isian **Halaman** terisi otomatis (semua nama + minimal 5 baris kosong) dan bisa dinaikkan; halaman 2 bernomor 21–40, dan seterusnya. Kop dan footer diambil dari templat Word; **ganti templat kop…** memakai templat instansi Anda sendiri (disimpan di folder data sebagai `templat-kop.docx`), **kembalikan bawaan** menghapusnya. Tanpa templat, lembar dibuat A4 polos.
2. **Saat rapat: konsol peserta.** Cara kerjanya mirip mengoperasikan mixer FOH. Setiap peserta adalah satu *channel strip* dengan lampu LED, meter waktu bicara, dan nama.
   - **LED hijau** menyala pada channel yang menurut aplikasi sedang bicara.
   - **Tekan channel seseorang** (atau tombol angkanya, `1`–`9`) saat dia bicara, kalau aplikasi keliru atau ragu. Channel berkedip kuning, lalu aplikasi **mendengarkan ~2 detik lagi dan mundur sendiri** (sampai 20 detik) untuk mencari awal kalimat orang itu. Jadi terlambat menekan beberapa detik tidak masalah.
   - Channel yang ditekan **tetap terbuka**: kalimat berikutnya tetap milik orang itu, kecuali ada suara lain yang jelas berbeda. Ini sangat membantu untuk audio lewat speaker (TV, peserta Zoom), di mana suara semua orang terdengar mirip.
   - **Orang baru** (`N`): ada yang bicara tapi belum punya channel. Aplikasi mencari awal suaranya dan memunculkan kartu **"Siapa ini?"**.
   - **Tambah peserta** (`P`): peserta yang datang terlambat atau belum terdaftar.
   - **Batalkan** (`Ctrl`+`Z`): membatalkan koreksi terakhir.
   - Aplikasi **belajar dari setiap koreksi**: sidik suara orang itu diperbarui dari potongan yang Anda tetapkan.
   - Kartu **"Siapa ini?"** tetap muncul untuk suara baru yang terdeteksi otomatis. Orang yang sama tidak ditanya lagi. Jika ternyata orang yang sudah dikenal, pilih namanya: keduanya digabung.
   - Klik nama pada garis waktu untuk mengoreksi satu potongan (tanda ✋ = dikoreksi notulis).
3. **Setelah rapat.** Klik **Berhenti**, lalu **Mulai Transkripsi** (atau **Lanjutkan transkripsi** bila sebagian sudah selesai selama rapat).
4. Panel **Dokumen untuk Claude**: lengkapi data kegiatan dan jabatan, centang dokumen yang dibutuhkan, lalu **Salin prompt untuk Claude** dan tempel di claude.ai.

**Beberapa sesi sekaligus.** Tombol **＋ Jendela baru** membuka sesi lain, misalnya merekam rapat berikutnya sementara transkripsi rapat sebelumnya berjalan. Transkripsi berjalan satu per satu lewat antrean dan bisa dibatalkan; hanya satu rekam langsung pada satu waktu.

**Tahan putus.** Layar Sesi baru menampilkan **Rekaman tersimpan**: rekaman sebelumnya bisa dibuka lagi untuk diputar, dikoreksi, atau ditranskripsi. Bila aplikasi tertutup atau laptop mati di tengah rapat, rekamannya dipulihkan; bila transkripsi terhenti, ia dilanjutkan dari bagian terakhir, tidak dari awal. Saran: colokkan charger saat transkripsi, karena di baterai prosesnya jauh lebih lambat.

Tombol **☾ Malam / ☀ Siang** di kanan atas mengganti tema tampilan. Pilihan Anda diingat browser.

Semua data tersimpan di `recordings/<tanggal-jam>/` (aplikasi desktop: `Dokumen\Si Latat\`): `audio.wav`, `session.json`, `transkrip.md`, `transkrip.json`, `prompt-claude.md`. Folder ini tidak ikut ter-commit ke git.

Transkripsi juga bisa dijalankan ulang dari terminal, misalnya dengan model lain:

```bash
python -m tukang_catat.transcribe recordings/20261125-140000 --model large-v3-turbo
```

### Mengatur kepekaan pembeda suara
Slider **Kepekaan pembeda suara** (default 0.65) menentukan seberapa mirip dua suara agar dianggap orang yang sama.
- **Terlalu sering bertanya** untuk orang yang sama? Turunkan.
- **Dua orang berbeda tergabung** jadi satu? Naikkan.

Lebih baik sedikit terlalu sering bertanya, karena itu mudah dikoreksi dengan memilih nama yang sudah ada. Sebaliknya, dua orang yang tergabung diam-diam tidak terlihat.

## Teknologi

| Fungsi | Teknologi |
|---|---|
| Deteksi suara (VAD) | Silero VAD via sherpa-onnx |
| Sidik suara pembicara | WeSpeaker ResNet34 (VoxCeleb) via sherpa-onnx |
| Speech-to-text | faster-whisper |
| Server lokal | FastAPI + WebSocket |
| Tampilan | HTML/JS biasa (tanpa build), AudioWorklet untuk mikrofon |
| Impor | PyAV (berkas), yt-dlp (YouTube) |
| Aplikasi desktop | Tauri (Windows), dengan pembaruan otomatis bertanda tangan |
| Penulisan dokumen | Claude (claude.ai) + skill `si-latat` |

## Kebutuhan hardware

| Tingkat | Spesifikasi | Model Whisper |
|---|---|---|
| Minimum | CPU 4 core, RAM 8 GB | `small` |
| Direkomendasikan | CPU 8+ core, RAM 16 GB | `large-v3-turbo` (~30 mnt per 1 jam rapat) |
| Optimal | GPU NVIDIA dengan VRAM 6 GB+ | `large-v3` |

Penjelasan lengkap, termasuk catatan untuk Mac: **[docs/KEBUTUHAN-HARDWARE.md](docs/KEBUTUHAN-HARDWARE.md)**.

## Keterbatasan
- **Audio lewat speaker** (TV, rekaman, peserta Zoom dari speaker laptop) membuat suara semua orang terdengar mirip, karena "jalur" suaranya sama. Pengenalan otomatis jadi lemah, dan di kondisi ini notulis perlu aktif menekan channel. Pada simulasi kondisi TV, ketepatan label naik dari 47% (otomatis) menjadi 76–93% dengan notulis yang menekan channel 1–5 detik terlambat.
- Dua orang yang bicara **bersamaan** dilabeli sebagai salah satu dari mereka.
- Ucapan sangat pendek (di bawah ~1,5 detik) dari suara yang belum dikenal dilabeli `?`. Label ini dicocokkan ulang otomatis setelah orangnya dikenali.
- Pergantian pembicara tanpa jeda sama sekali bisa masuk ke satu potongan, kecuali notulis menekan channel (potongan akan dibelah di titik pergantian).
- Pada audio yang sangat bising, deteksi suara bisa melewatkan ucapan, dan ucapan yang terlewat tidak masuk transkrip.
- Ambang kepekaan default belum dikalibrasi dengan rekaman rapat sungguhan.

## Pengembangan

```bash
python -m unittest discover tests
```

## Struktur repo

```
si-latat/
├── run.py                     # jalankan aplikasi
├── requirements.txt
├── tukang_catat/
│   ├── app.py                 # server FastAPI + WebSocket
│   ├── session.py             # sesi rekaman: VAD, sidik suara, penyimpanan berkala
│   ├── file_session.py        # impor rekaman/YouTube, buka ulang sesi lama
│   ├── speakers.py            # logika "kenali / tanya sekali"
│   ├── transcribe.py          # transkripsi Whisper per giliran (juga sambil merekam)
│   ├── antrean.py             # antrean transkripsi (satu per satu, bisa dibatalkan)
│   ├── prompt.py              # prompt untuk Claude
│   ├── daftar_hadir.py        # lembar daftar hadir .docx berkop (tanpa pustaka tambahan)
│   └── web/                   # tampilan (HTML/CSS/JS)
├── desktop/                   # aplikasi Windows (Tauri): pemasang komponen, pembaruan
├── skill/si-latat/            # skill Claude (notula, berita acara, rilis, media sosial)
├── tools/
│   ├── cek_hardware.py        # cek kesiapan komputer
│   └── unduh_model.py         # unduh model ONNX
├── tests/
└── docs/                      # use case, kebutuhan hardware, aplikasi desktop, skill
```

## Lisensi

[MIT](LICENSE)
