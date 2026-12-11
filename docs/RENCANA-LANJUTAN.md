# Rencana Lanjutan Tukang Catat

Disepakati dengan pemilik proyek pada 26 November 2026. Dokumen ini adalah
pijakan untuk sesi pengembangan berikutnya.

## Status saat ini (sudah jadi)

- Rekam langsung dari mikrofon di browser, server lokal FastAPI + WebSocket.
- Deteksi pembicara otomatis (VAD + sidik suara) dengan kartu "Siapa ini?" yang
  tidak bertanya dua kali untuk orang yang sama.
- **Konsol peserta ala mixer FOH**: channel strip per peserta (LED sedang bicara,
  meter waktu bicara), tombol pintas `1`–`9`, `N` orang baru, `P` tambah peserta,
  `Ctrl+Z` batalkan.
- **Override dengan "mundur sedikit"**: channel menyala seketika, analisis
  ditunda 2 dtk lalu mundur hingga 20 dtk mencari titik pergantian; channel
  yang ditekan tetap terbuka; sidik suara dibangun ulang dari koreksi.
- Tambah peserta di tengah rapat. Tema siang/malam.
- Transkripsi faster-whisper per giliran yang dikemas per bahasa (default
  `large-v3-turbo`, ~30 mnt per 1 jam rapat di CPU laptop pengembangan).
- Output saat ini: `transkrip.md` / `transkrip.json` berlabel pembicara.
- `docs/USE-CASE.md`: empat skenario, contoh output, simulasi penggunaan
  (3 Desember 2026).
- **Mode impor** (3 Desember 2026): berkas rekaman (mp3/m4a/wav/video) atau link
  YouTube → WAV 16 kHz → analisis pembicara sekali jalan (±2,5% durasi) →
  pratinjau ala Audition (gelombang berwarna per pembicara, jalur pembicara,
  zoom, kecepatan, `Spasi`/`←`/`→`) atau langsung transkripsi. Koreksi dari
  playhead hanya memindahkan giliran yang sedang diputar. Uji: rapat sintetis
  14/14 label benar setelah 2 koreksi; video YouTube publik terunduh & tertranskripsi.
- **Sumber "Audio tab / layar"** untuk rekam langsung (3 Desember 2026): siaran
  live di tab browser (YouTube, Facebook, Zoom/Meet web) atau seluruh layar +
  audio sistem (Windows, untuk aplikasi Zoom desktop) masuk ke konsol yang sama.
  Stereo digabung jadi mono; "Berhenti berbagi" di bar browser ikut menghentikan
  rekaman. Uji Edge headless: tab pemutar rapat sintetis tertangkap dan berlabel benar.
- **Data kegiatan & prompt untuk Claude** (3 Desember 2026): jenis Rapat/Acara,
  tanggal, tempat, penyelenggara, pimpinan rapat, notulis, agenda; peserta ditulis
  `Nama | Jabatan | Bagian acara` (jabatan tampil di channel). Setelah transkripsi,
  panel "Dokumen untuk Claude": centang output (default per jenis), lengkapi
  jabatan, catatan, lalu "Salin prompt" (juga disimpan sebagai `prompt-claude.md`).
  Prompt memuat aturan ketelitian sendiri agar tetap aman walau skill belum terpasang.
- **Daftar hadir .docx** (5 Desember 2026): di "Sesi baru", sebelum rapat. Lembar A4
  NO. | NAMA | JABATAN | TANDA TANGAN, selalu 20 baris per halaman (tiap halaman berdiri
  sendiri dengan judul & identitas kegiatan), nama/jabatan dari daftar peserta bila diisi,
  minimal 5 baris kosong untuk peserta tambahan, kolom tanda tangan dua kotak (ganjil kiri,
  genap kanan; rancangan pemilik). Jumlah halaman dipilih di samping tombol unduh.
  Kop bawaan UMBJM dikemas ke installer (tidak di repo publik); pengguna bisa mengganti
  templat kop dari aplikasi. Diperiksa di Word: judul/agenda pendek & panjang, berkop & polos, 1–3 halaman: 20 baris selalu tetap di halamannya.

## Urutan kerja yang disepakati

### 1. ✅ `docs/USE-CASE.md`: use case, output, dan simulasi penggunaan
Alur langkah demi langkah + contoh output untuk tiga skenario:
1. **Rapat** (rekam langsung) → notula resmi, berita acara opsional.
2. **Acara dengan pidato/sambutan** (wisuda, seminar, pelantikan; rekam
   langsung) → rilis berita, Facebook, Instagram, utas X/Threads, ringkasan
   sambutan, berita acara opsional.
3. **Seminar dari rekaman smartphone** (impor file) → transkrip saja, atau
   lengkap dengan penandaan pembicara lalu output publikasi.

### 2. ✅ Mode impor file + jendela pratinjau (ala Audition/Premiere)
- Muat file rekaman (mp3/m4a/wav/dll.). Baca dengan PyAV yang sudah
  terpasang bersama faster-whisper (jangan pakai `decode_audio` bawaan
  faster-whisper karena ada ketidakcocokan dengan PyAV 19; pakai `av` langsung),
  lalu ubah ke WAV 16 kHz mono di folder sesi.
- Deteksi pembicara dijalankan sekali di awal (lebih cepat dari real-time,
  ~3% durasi), dengan progress bar.
- Dua jalan: **langsung Transkripsi**, atau **buka pratinjau**:
  ```
   ▶ ❚❚  00:12:34 / 01:58:10   [-5s] [+5s]  kecepatan 1x ▾
   ┌─────────────────────────────────────────────────────┐
   │ ▁▃▅▇▅▃▁ ▂▅▇▆▃ ▁▁ ▃▆▇▅▂▁ ▂▄▆▅▃  (gelombang suara)    │ ← klik untuk lompat
   │ [Andika ████][Zira ███][? ██][Andika ██████]         │ ← jalur pembicara berwarna
   └──────────────────────│──────────────────────────────┘
                         playhead
   [1 Andika] [2 Zira] [3 David] [N Orang baru] [P Tambah]   ← konsol yang sama
  ```
  - Klik gelombang = lompat; `Spasi` putar/jeda; panah kiri/kanan ±5 dtk.
  - Klik blok di jalur pembicara = dengar & ganti nama.
  - Tekan channel saat pemutaran = override dengan mundur-otomatis dihitung dari
    **posisi playhead** (tanpa jeda dengar 2 dtk, karena audio sudah utuh).
  - Tidak wajib diputar sampai habis; sisanya memakai deteksi otomatis.
- Rancangan teknis: `Session` perlu sumber audio yang tidak real-time. Pisahkan
  "analisis file" (VAD + embedding seluruh file) dari "koreksi pada waktu t".
  Untuk mode file, `AudioRing` diganti akses ke seluruh audio.
- **Sumber kedua: link YouTube** (disepakati 3 Desember 2026). Di samping
  "Pilih file" ada kolom "Tempel link YouTube". Server mengunduh **audio saja**
  dengan `yt-dlp` (pustaka Python gratis), lalu jalurnya sama persis dengan
  impor file. Berlaku untuk video biasa dan siaran live yang sudah selesai
  (YouTube menyimpannya sebagai video).
  - Tampilkan progress unduhan; simpan judul & URL video di metadata sesi.
  - `yt-dlp` perlu diperbarui berkala karena YouTube sering berubah: peluncur
    `.bat` memperbaruinya otomatis.
  - Video publik & *unlisted* langsung bisa; video privat/khusus anggota butuh
    cookies browser (opsional, belakangan).
  - Panduan pengguna: pakai untuk video kegiatan sendiri atau keperluan notula
    internal (hak cipta).
  - Subtitle otomatis YouTube tidak dipakai: tanpa label pembicara dan kurang
    akurat untuk bahasa Indonesia.

### 3. ✅ Ikuti siaran live (tangkap audio tab)
- Notulis memakai konsol seperti saat rapat, tetapi sumbernya audio siaran,
  bukan mikrofon. Cara utama: browser menangkap **audio tab** ("bagikan tab +
  audio" di Chrome/Edge, `getDisplayMedia`), lalu masuk ke jalur rekam langsung
  yang sudah ada. Berlaku untuk situs apa pun (YouTube, Zoom web, Facebook Live).
- Alternatif: `yt-dlp` membaca aliran live YouTube dan meneruskannya ke server.
  (Belum dibuat; audio tab sudah mencakup kebutuhan ini dan berlaku untuk situs apa pun.)
- Dikerjakan setelah mode impor + link YouTube selesai.

### 4. ✅ Jenis kegiatan, jabatan, daftar output, dan prompt untuk Claude
- Di layar persiapan: **jenis kegiatan** = Rapat / Acara (+ data acara: nama,
  tempat, tanggal, penyelenggara).
- Mode acara: setiap channel berisi **nama + jabatan** (penting untuk rilis).
  Opsional: urutan channel mengikuti **rundown** (MC, pembaca ayat suci,
  sambutan ketua panitia, sambutan rektor, ...).
- Di layar akhir: **daftar centang output** dengan default sesuai jenis kegiatan:

  | | Rapat | Acara |
  |---|---|---|
  | Notula resmi | ✅ utama | – |
  | Berita acara | ☑️ opsional | ☑️ opsional |
  | Ringkasan isi sambutan | – | ✅ |
  | Rilis berita umbjm.ac.id | ☑️ jarang | ✅ utama |
  | Facebook / Instagram / X | – | ✅ |

- Tombol **"Salin prompt untuk Claude"**: prompt berisi hanya bagian yang
  *berubah* (jenis kegiatan, data acara, pembicara + jabatan, output yang
  dicentang, transkrip) dan memanggil skill. Simpan juga sebagai berkas.

### 5. 🟡 Skill Claude "Tukang Catat" (disetujui; tinggal uji di claude.ai)
Draf di `skill/si-latat/` (dahulu `skill/tukang-catat/`) (3 Desember 2026): berita acara mengikuti templat
resmi UMBJM (Rapat & Senat); notula dirancang baru selaras gaya surat UMBJM
(identitas, A Pembukaan, B Pembahasan per agenda, C Keputusan & tindak lanjut
dalam tabel, D Penutup, tanda tangan pimpinan + notulis); rilis mengikuti pola
4 artikel terbaru umbjm.ac.id; aturan media sosial; ringkasan sambutan.
Rancangan notula disetujui pemilik. Templat Word berkop disalin ke `assets/`
(pribadi, tidak di-commit) dan diisi oleh `scripts/buat_docx.py`.
Uji pertama di claude.ai (4 Desember 2026, video YouTube Sosialisasi KKN, 1 jam 3 menit):
ketujuh draf jadi, notula & berita acara keluar sebagai `.docx` berkop, `[cek]` dan
daftar periksa tertib. Perbaikan dari uji itu: tanda tangan sempat tertinggal sendirian
di halaman akhir (sekarang paragraf penutup diikat ke tanda tangan), dan tagar
#UMBJMBerdampak untuk kegiatan bertema dampak ditambahkan.
11 Desember 2026 (keputusan pemilik, opsi A): **utas X dan Threads dipisah** di
`references/media-sosial.md`. X tetap bernomor ≤280 karakter dengan tagar. Threads mengikuti
aturan Threads UMBJM yang baru: tanpa nomor, tanpa tagar (connector menolak `#`; cukup satu
topic tag), satu bagian = satu paragraf ≤500 karakter, pembuka berupa klaim/sudut menarik,
penutup pertanyaan/renungan, bukan rangkuman "Jadi, …". Bila skill umbjm-socials terpasang,
Threads mengikuti "Gaya tutur Threads" di sana. Gaya tutur lengkap sengaja tidak ditanam di
Si Latat (bisa dipakai di luar Humas UMBJM).
Skill **umbjm-socials** (milik tim Humas) hanya berisi cara memakai connector Meta, tanpa
templat; posting bergambar dan Planner harus dari Claude Code/Desktop + Claude in Chrome.

- Berisi bagian yang *tetap*: template notula & berita acara resmi UMBJM,
  gaya rilis berita website, aturan panjang tiap media sosial, hashtag resmi,
  aturan ketelitian.
- **Aturan ketelitian** (konten publik): kutipan langsung hanya dari transkrip,
  nama/jabatan/angka yang meragukan ditandai `[cek]`, tidak boleh mengarang;
  semua output diperiksa manusia sebelum terbit.
- Ide lanjutan (opsional): setelah caption jadi, Claude menyiapkan draf
  postingan Facebook/Instagram lewat konektor **UMBJM Socials** yang sudah ada
  di akun Claude pengguna; tayang hanya setelah disetujui pengguna.

### 6. 🟡 Aplikasi desktop Windows (Tauri): installer EXE, MSI, portable
Dibuat 3 Desember 2026 di `desktop/` (lihat `docs/APLIKASI-DESKTOP.md`). Layar pembuka
memeriksa komponen (Python 3.12, pustaka, model suara, ruang disk), memberi peringatan
dan tombol **Pasang sekarang** (uv dibundel), lalu menyalakan server di port 8770.
Teruji: pemasangan bersih ±35 dtk di komputer pengembang, server ikut mati saat
aplikasi dimatikan paksa. Belum: uji pemilik di jendela aplikasi (izin mikrofon WebView2,
audio tab/layar lewat getDisplayMedia, unduhan berkas), uji di komputer lain.

## Pembaruan setelah distribusi internal (disepakati 11 Desember 2026)

Si Latat sudah dipakai rekan di Biro Sekretariat Universitas. Keluhan utama: transkripsi
sangat lama di komputer yang tertinggal hardware-nya. Urutan kerja yang disetujui pemilik:

1. ✅ **Dialog Tentang** (tombol ⓘ kanan atas, meniru dialog About MIG Hub): versi (dari
   `tukang_catat.__version__`, dijaga sama dengan versi installer oleh `tests/test_versi.py`),
   deskripsi, dibuat oleh, untuk (Biro Sekretariat Universitas · UMBJM · umbjm.ac.id), hak
   (lisensi MIT), dibuat dengan. Kredit di kaki halaman dihapus; layar pembuka desktop cukup
   "© Farid Ma'ruf".
2. ✅ **Resume / tahan putus** (11 Desember 2026). Koreksi atas dugaan awal: `audio.wav` selalu
   utuh walau aplikasi mati paksa (modul `wave` memperbarui kepala berkas di setiap penulisan;
   diuji). Yang hilang dulu: `session.json` baru ditulis saat ada koreksi atau saat rekaman
   dihentikan, sesi hanya di memori server, dan transkripsi tidak menyimpan kemajuan. Sekarang:
   - Rekam langsung menulis `session.json` saat dimulai dan tiap 10 dtk audio (`AUTOSAVE_SEC`),
     sidik suara ke `sidik.npz` tiap 60 dtk dan saat berhenti.
   - Layar Sesi baru: daftar **Rekaman tersimpan** (`GET /api/riwayat`) dengan status (selesai,
     transkripsi terhenti x%, rekaman terputus, belum ditranskripsi). **Buka** (`POST
     /api/sessions/{sid}/buka`) memuat sesi sebagai `FileSession.restore`: rekam langsung pun
     tampil di pratinjau ala Audition dan bisa dikoreksi dari playhead. Rekaman terputus: bagian
     sesudah simpanan terakhir dianalisis ulang. Tanpa `session.json`: analisis penuh.
   - Transkripsi menyimpan `transkrip-sementara.json` per jendela (kunci: batas giliran + bahasa
     + model) dan deteksi bahasa per giliran. Dilanjutkan dari jendela terakhir; ganti nama
     pembicara lalu transkripsi ulang = instan; setelah koreksi hanya jendela yang berubah.
   - Selama transkripsi, Windows tidak tidur karena idle (`SetThreadExecutionState`). Menutup
     layar laptop tetap menidurkannya; itu sebabnya ada checkpoint.
   Uji nyata (model sungguhan): server dimatikan paksa di detik 38 rekam langsung → audio 38,0 dtk
   utuh, pembicara tersimpan s.d. 27,2 dtk, setelah dibuka dipulihkan s.d. 37,5 dtk. Transkripsi
   rekaman 12 menit dimatikan di 45% (bagian 11/28) → dilanjutkan dari bagian 12. Uji unit:
   `tests/test_lanjutkan.py` (Whisper palsu yang "mati" di tengah jalan).
2b. 🟡 **Pembaruan otomatis** (11 Desember 2026, disetujui; menunggu kunci tanda tangan pemilik).
   Jalur GitHub Releases (pemilik setuju aplikasi menghubungi GitHub hanya untuk cek versi).
   Layar pembuka menawarkan versi baru; paket diperiksa tanda tangannya (uji: paket diubah 1 byte
   ditolak). Satu rilis, dua installer: publik tanpa kop (GitHub, portofolio, sumber pembaruan) dan
   biro berkop untuk pemasangan pertama; kop disalin ke Dokumen\Si Latat sehingga bertahan
   setelah diperbarui (usul diterima pemilik). Rincian: `docs/APLIKASI-DESKTOP.md`, "Rilis &
   pembaruan otomatis". Rilis 0.2.0 = rilis pertama berpembaru, dipasang manual sekali.
   Kunci dibuat pemilik 11 Desember 2026 (`%USERPROFILE%\.tauri\si-latat.key`, kunci publik di
   `tauri.conf.json`). Rilis v0.2.0 dan v0.2.1 terbit 11 Desember 2026 (build oleh pemilik,
   `npm run rilis`). **Uji pembaruan nyata pertama berhasil** (komputer pengembang, 11 Desember
   2026): 0.2.0 terpasang → tawaran 0.2.1 di layar pembuka → Perbarui sekarang → aplikasi menutup,
   memasang, terbuka lagi sendiri; versi 0.2.1, kop tetap, 3 rekaman tersimpan utuh, tanpa
   peringatan SmartScreen/antivirus. Belum: uji di komputer lain (Pak Alfi, menunggu waktunya),
   terutama untuk antivirus dan jaringan kantor. Rekan biro dipasangi installer biro 0.2.1.
   Temuan: pemasang NSIS tidak menghapus berkas lama yang tak ada di versi baru (kop-bawaan.docx
   dari installer biro tetap tertinggal di folder aplikasi), jadi cadangan kop di Dokumen belum
   benar-benar teruji lewat pembaruan. **Diperbaiki untuk 0.2.2** (11 Desember 2026): kait NSIS
   `desktop/src-tauri/windows/hooks.nsh` mengosongkan `resources\app` dan `resources\bin` sebelum
   memasang (setelah memastikan aplikasi tertutup). Diuji dengan installer debug tanpa kop di atas
   instalasi 0.2.1: berkas usang & kop lama hilang, runtime/model utuh, daftar hadir tetap berkop dari
   cadangan Dokumen (pertama kali jalur itu benar-benar dipakai). Lalu dipulihkan ke biro 0.2.1.
3. ✅ **Multitasking: jendela baru + antrean transkripsi** (11 Desember 2026).
   - Tombol **＋ Jendela baru** di bar atas: aplikasi desktop membuka jendela Si Latat lain
     (`window.open` ke alamat lokal → `buat_jendela` di lib.rs), di browser biasa jadi tab baru.
     Setiap jendela satu sesi, berjalan sendiri. Daftar "Rekaman tersimpan" menyegarkan diri tiap
     4 dtk (status antre / ditranskripsi x% / selesai dari jendela lain).
   - Rekam langsung hanya satu pada satu waktu (409 dengan judul rekaman yang sedang berjalan);
     sesi rekam yang jendelanya tak pernah tersambung dihentikan agar tidak menghalangi.
   - Transkripsi lewat antrean (`tukang_catat/antrean.py`): satu per satu, di proses terpisah
     (`python -m tukang_catat.transcribe --progress-json`), bisa dibatalkan (kemajuan tetap di
     checkpoint, tombol jadi "Lanjutkan transkripsi"). Selama ada rekam langsung, proses server naik
     ke AboveNormal sehingga perekaman didahulukan di atas Whisper. Whisper sendiri Normal: diukur,
     BelowNormal 629 dtk vs Normal 550 dtk (laptop di baterai, aplikasi lain ±40% CPU), karena
     prioritas rendah mengalah ke semua aplikasi.
   - Uji nyata: dua transkripsi diantrekan (satu jalan, satu antre), rekam 53 dtk waktu-nyata
     sambil transkripsi (keterlambatan maks 0,09 dtk, 14 potongan), rekaman kedua ditolak,
     pembatalan; build debug desktop: jendela kedua terbuka, tautan luar tetap ke browser.
   - Catatan: di baterai, transkripsi jauh lebih lambat (uji 12 menit rekaman: ±250 dtk saat
     dicolok vs 550 dtk di baterai, kondisi lain tidak sama persis). Sarankan notulis mencolok charger.
4. ✅ **Transkripsi sambil merekam** (11 Desember 2026, masuk 0.2.1). Pilihan di layar Sesi baru
   (bawaan menyala, model diingat). Saat rekam langsung dimulai, antrean menjalankan pekerjaan
   "ikuti" (`transcribe --ikuti`, `follow_session`): tiap 15 dtk, jendela yang seluruh gilirannya
   final ditranskripsi ke checkpoint dengan model yang tetap termuat. Final = usul pemilik (10
   potongan baru) ATAU 2 menit, dan selalu >= 25 dtk (`final_cutoff`); giliran & jendela terakhir
   ditinggal karena masih bisa berubah. Setelah berhenti, "Mulai Transkripsi" menghentikan pekerjaan
   ikuti (didahulukan di antrean) dan memakai ulang semua jendela itu. Audio kini dibaca per potongan
   (`WavAudio`), tidak dimuat utuh. Uji nyata (6 menit audio, dipercepat 3x, model small): sisa
   setelah rapat 45 dtk vs 67 dtk dari nol, teks 15/15 giliran identik. Pada waktu nyata, sisa
   tinggal ekor beberapa menit terakhir.
   Tambahan 0.2.1: tombol **Periksa pembaruan** + titik merah di ⓘ (lihat APLIKASI-DESKTOP.md).
5. **Komputer server biro** (masih ide; anggaran pembelian disetujui, spesifikasi belum diketahui,
   katanya tidak terlalu kuat tapi bisa di-upgrade). **Use case diubah pemilik (11 Desember 2026):**
   server dibuka lewat browser di jaringan kantor dan hanya untuk pekerjaan tanpa rekaman (impor
   berkas/YouTube, transkripsi, prompt); perekaman tetap di laptop masing-masing (jadi masalah izin
   mikrofon hilang). Saat server mati, tampil pesan "Si Latat sedang tidur: mungkin sedang bukan jam
   kerja, mati lampu, atau sekadar ingin istirahat". Karena halaman dari server yang mati tidak bisa
   tampil, pintu masuknya di Si Latat lokal (tombol "Si Latat Biro" yang memeriksa server dulu).
   Perlu dirancang: pemisahan sesi antarpengguna (cukup nama), antrean, unggah berkas besar. Melonggarkan prinsip `127.0.0.1`: perlu
   keputusan pemilik. Catatan penting: browser hanya mengizinkan mikrofon di `localhost`/HTTPS,
   jadi klien tidak bisa sekadar membuka `http://<ip-server>`. Rancangan hibrida: tiap laptop
   tetap merekam & mengoreksi sendiri, hanya transkripsi dikirim ke antrean server; server mati =
   kembali ke transkripsi lokal. Saat komputernya datang, pemilik memberi spesifikasi lengkap dan
   Claude menyusun rekomendasi rencana upgrade.

## Masukan dari pemilik proyek
- **Notula & berita acara**: pemilik tidak punya contoh resmi dan meminta Claude
  **merancang** template-nya (3 Desember 2026). Rancangan diajukan ke pemilik
  untuk disetujui sebelum masuk skill.
- **Rilis berita**: contoh gaya diambil dari rilis yang sudah terbit di website
  umbjm.ac.id (dibaca saat mengerjakan langkah 5).
- **Tagar**: #UMBJM selalu; #UMBJMBerdampak untuk kegiatan bertema dampak (aturan tim
  Humas, disetujui 4 Desember 2026); ditambah tagar topik.

## Catatan untuk panduan pengguna
- Untuk acara dengan sound system, **ambil audio dari line-out/aux mixer FOH**
  ke laptop, bukan merekam suara speaker dari udara: audio lewat speaker membuat
  semua suara mirip (terukur 95–97% mirip pada simulasi TV) dan transkripsi
  kurang akurat.

## Masalah terbuka
- **Ucapan yang terlewat VAD hilang dari transkrip.** Transkripsi hanya mencakup
  potongan yang dideteksi VAD. Pada audio sangat bising (uji: video YouTube luar
  ruangan) sebagian besar ucapan terlewat, bahkan dengan ambang 0.2. Usulan:
  untuk mode impor, transkripsi seluruh audio (Whisper dengan VAD-nya sendiri)
  lalu kata-kata dibagikan ke pembicara berdasarkan waktu; kata di luar potongan
  diberi label pembicara terdekat atau `?`. Perlu diuji dengan rekaman HP nyata.
- **Satu orang terpecah ke beberapa label pembicara** (uji video Sosialisasi KKN,
  4 Desember 2026): sebagian besar diperbaiki dengan pengelompokan ulang setelah
  analisis (`FileSession._recluster`): 9 label → 4, sambutan Ketua utuh. Sisa: Pak Ilyas
  dan pembawa acara penutup tetap satu label (sidik suaranya tidak bisa dibedakan);
  notulis memisahkannya dengan tombol channel. Rekam langsung masih memakai
  pengenalan berurutan (belum ada pengelompokan ulang saat rekaman dihentikan).
- Teks bahasa asing di transkrip (Sinhala, Tamil, Spanyol) dari deteksi bahasa yang
  ragu: diperbaiki dengan ambang keyakinan 0,8; giliran hening (siaran putus) dilewati.
- ~~Sesi hanya tersimpan di memori server~~: diperbaiki 11 Desember 2026 (Rekaman tersimpan).

## Penyetelan yang masih terbuka
- Ambang kepekaan default (0.65) belum dikalibrasi dengan rekaman rapat nyata.
- `REFINE_SEC = 2.0`, `SPLIT_GAIN`, `STICKY_*` di `tukang_catat/session.py`
  disetel dari simulasi 8 giliran saja; setel ulang dengan rekaman nyata.
- Pengguna sudah mencoba dengan tayangan diskusi TV: pengenalan otomatis lemah
  (sebelum konsol dibuat). Perlu uji ulang dengan versi konsol.
