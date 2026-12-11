# CLAUDE.md: Si Latat (dahulu Tukang Catat)

Aplikasi pencatat notula rapat/acara: gratis, offline, lintas platform. Repo
publik: https://github.com/faridmaruf-hub/si-latat (lisensi MIT).

**Mulai sesi baru dengan membaca `docs/RENCANA-LANJUTAN.md`**: berisi status,
urutan kerja yang sudah disepakati, dan masukan yang ditunggu dari pemilik.

Nama aplikasi (tampilan, installer, jendela): **Si Latat** (Sistem Penyusun Laporan,
Pencatat, dan Penulis Surat), ditetapkan pemilik 4 Desember 2026, untuk penggunaan pribadi
& internal. Repo: `si-latat` (diganti 4 Desember 2026). Nama teknis tetap: paket `tukang_catat`, env
`TUKANG_CATAT_*`. Skill Claude juga berganti nama: `skill/si-latat/` (name: si-latat).
Kredit pembuat (wajib tampil di aplikasi): Farid Ma'ruf | faridmaruf.com |
https://github.com/faridmaruf-hub, di dialog **Tentang** (tombol ⓘ kanan atas) dan metadata
installer. Layar pembuka desktop cukup "© Farid Ma'ruf" (keputusan pemilik 11 Desember 2026).
Dialog Tentang: "Untuk" = Biro Sekretariat Universitas · Universitas Muhammadiyah Banjarmasin
(umbjm.ac.id); "Hak" menyebut lisensi MIT (repo publik), bukan "hak cipta dilindungi".

## Prinsip yang disepakati (jangan dilanggar tanpa bertanya)
- **Gratis & privat**: tanpa API berbayar, tanpa hosting cloud; audio tidak
  meninggalkan komputer. Server hanya di `127.0.0.1`.
- **Tiga tahap terpisah**: (1) rekam + kenali pembicara (real-time, ringan),
  (2) transkripsi Whisper setelah rekaman selesai, (3) penulisan dokumen oleh
  Claude + skill, lewat prompt yang disalin pengguna ke claude.ai.
- **Manusia memegang kendali**: mesin membedakan suara, notulis memberi nama
  dan mengoreksi. UI dimodelkan sebagai **konsol mixer FOH** (pemilik paham
  audio console dan menyukai metafora ini).
- Aplikasi web lokal (Python server + browser) agar jalan di Windows & Mac.
- Bahasa UI, dokumen, komentar kode, dan pesan commit: **Indonesia**.
- Harus jalan di komputer dengan spesifikasi beragam (lihat
  `docs/KEBUTUHAN-HARDWARE.md`, `tools/cek_hardware.py`).

## Struktur
- `run.py`: jalankan server (port 8765) + buka browser. `Jalankan Si Latat.bat`
  untuk Windows (klik dua kali; memasang venv saat pertama kali).
- `tukang_catat/session.py`: inti sesi: VAD (sherpa-onnx Silero), sidik suara
  (WeSpeaker ResNet34), `AudioRing` 60 dtk, override + mundur (`find_change_point`),
  channel lengket (`_sticky`), batal, LED live.
- Tahan putus: `session.json` tiap 10 dtk saat merekam, `sidik.npz` (sidik suara) tiap 60 dtk;
  `FileSession.restore` membuka sesi apa pun dari disk (daftar "Rekaman tersimpan",
  `/api/riwayat`, `/api/sessions/{sid}/buka`); transkripsi berlanjut dari `transkrip-sementara.json`.
- `tukang_catat/file_session.py`: `FileSession` untuk mode impor: analisis seluruh
  file sekali jalan (`analyze`), `FullAudio` menggantikan `AudioRing`, koreksi dari
  posisi playhead hanya untuk giliran yang sedang diputar (`_run_at`, `_forward_end`).
- `tukang_catat/impor.py`: berkas → WAV 16 kHz (PyAV), audio YouTube (yt-dlp, tanpa
  ffmpeg), puncak gelombang `peaks.bin` (20/dtk).
- `tukang_catat/speakers.py`: `SpeakerTracker` (centroid, ambang, gabung, rebuild).
- `tukang_catat/antrean.py`: antrean transkripsi (satu per satu, proses terpisah, batal); server
  naik ke AboveNormal selama rekam langsung. Satu rekam langsung pada satu waktu; "＋ Jendela baru"
  membuka jendela Si Latat lain (sesi paralel).
- Transkripsi sambil merekam: `transcribe.follow_session` (pekerjaan "ikuti" di antrean) mengisi
  checkpoint selama rapat; aturan potongan final di `final_cutoff` (FINAL_SEGMEN/DETIK/MIN_DETIK).
- `tukang_catat/transcribe.py`: deteksi bahasa per giliran (Whisper `tiny`),
  kemas giliran berbahasa sama ke jendela ≤28 dtk, kata dikembalikan ke giliran.
- `tukang_catat/prompt.py`: susun prompt untuk Claude (data kegiatan, pembicara +
  jabatan, dokumen yang diminta, aturan ketelitian, transkrip) → `prompt-claude.md`.
- `tukang_catat/daftar_hadir.py`: lembar daftar hadir .docx (A4, 20 baris/halaman setinggi 1 cm, tiap
  halaman berdiri sendiri, TANDA TANGAN = dua kotak ganjil/genap, jumlah halaman dipilih di UI;
  tinggi baris menyusut bila identitas panjang, dikalibrasi dengan Word) dari data "Sesi baru". Kop: `<data>/templat-kop.docx`
  (kustom, `PUT/DELETE /api/templat-kop`) → `tukang_catat/templat/kop-bawaan.docx` (dikemas saat
  build desktop, gitignored) atau templat skill → A4 polos. `POST /api/daftar-hadir` → url unduhan.
- `tukang_catat/app.py`: FastAPI + WebSocket (pesan: biner audio float32 16 kHz;
  JSON `override` (+ `t` playhead di mode impor), `undo`, `label`, `reassign`,
  `add_participant`, `stop`). Impor: `POST /api/imports`, `PUT /api/imports/{sid}/upload`
  (berkas mentah, tanpa multipart), `GET /api/imports/{sid}` (kemajuan).
- `tukang_catat/web/`: HTML/CSS/JS tanpa build; `recorder-worklet.js` gabung kanal ke mono
  + downsample ke 16 kHz. Sumber rekam langsung: mikrofon (`getUserMedia`) atau audio
  tab/layar (`getDisplayMedia`, video langsung dihentikan).
- `skill/si-latat/`: skill Claude (SKILL.md + `references/` per jenis dokumen).
  Kemas dengan `tools/buat_skill_zip.py` → `dist/si-latat.zip`; cara pasang di
  `docs/PASANG-SKILL.md`. `assets/` (templat Word berkop) pribadi, tidak di-commit.
- `desktop/`: aplikasi Windows (Tauri): layar pembuka memeriksa & memasang komponen
  (Python 3.12 + pustaka lewat `uv` yang dibundel, model suara) ke `%LOCALAPPDATA%\Si Latat`,
  lalu menyalakan `run.py` di port 8770 (`TUKANG_CATAT_MODELS`, `TUKANG_CATAT_DATA` =
  Dokumen\Si Latat). Build NSIS/MSI/portable: lihat `docs/APLIKASI-DESKTOP.md`.
  Pembaruan otomatis (tauri-plugin-updater, latest.json di rilis GitHub, installer bertanda tangan):
  `npm run rilis` membuat rilis publik tanpa kop + installer biro berkop. Kunci rahasia hanya
  dipegang pemilik; jangan pernah meminta atau menyimpannya.
- `tools/simulasi/`: skrip uji dengan suara TTS Windows (lihat README di sana).
- Data sesi: `recordings/<tanggal-jam>/` (gitignored), atau env `TUKANG_CATAT_DATA`.

## Perintah
```bash
.venv/Scripts/python run.py                    # jalankan aplikasi
.venv/Scripts/python run.py --no-browser --port 8766   # server uji (8765 sering dipakai pengguna)
.venv/Scripts/python -m unittest discover tests        # uji unit (cepat, tanpa model)
.venv/Scripts/python -m tukang_catat.transcribe recordings/<sesi> --model small
node --check tukang_catat/web/app.js
```

## Pelajaran teknis (sudah dibuktikan, jangan diulang)
- `faster_whisper.decode_audio` gagal dengan PyAV 19 (`metadata_errors`).
  Baca WAV sendiri (`load_wav`) atau pakai `av` langsung.
- Whisper selalu membayar jendela 30 dtk per panggilan: transkripsi per giliran
  satu-satu ~3,5x lebih lambat. Karena itu giliran dikemas per bahasa.
- Bahasa "otomatis" Whisper mengunci bahasa pertama dan menerjemahkan sisanya;
  karena itu deteksi bahasa per giliran dengan model `tiny` (cepat & akurat).
- TTS Windows: `PromptBuilder` harus diberi kultur `id-ID`, kalau tidak suara
  Inggris yang membaca teks Indonesia.
- Audio lewat speaker (TV/PA): sidik suara semua orang 95–97% mirip. Normalisasi
  jalur (kurangi rata-rata embedding rentang) memisahkan kembali (diri 0,3–0,7
  vs lain ≤0,02). Dipakai di `find_change_point`.
- Metrik akurasi simulasi: hitung terhadap waktu bicara sebenarnya, pisahkan
  cakupan VAD dari ketepatan label (file TTS mengandung hening).
- Chrome extension mungkin tidak terhubung; uji UI pakai
  `tools/simulasi/uji_browser_edge.mjs` (Edge headless + mikrofon palsu). Jangan
  menyetujui izin mikrofon di browser pengguna.
- Edge mengembalikan 204 kosong untuk `fetch` berkas `.bin` yang disajikan sebagai
  unduhan (`Content-Disposition: attachment`). Data untuk halaman (gelombang, audio
  pratinjau) disajikan lewat endpoint tanpa header unduhan.
- Skrip TTS `.ps1` harus dijalankan dengan `pwsh` (PowerShell 7): di Windows
  PowerShell 5.1 suara Andika/Paul tidak terlihat oleh System.Speech.
- VAD (Silero, ambang 0.5) melewatkan ucapan di audio yang sangat bising (uji video
  YouTube luar ruangan: 2,6 dari 19 dtk tertangkap). Transkripsi hanya mencakup
  potongan VAD, jadi ucapan yang terlewat hilang dari transkrip. Belum diperbaiki.
- Mode impor: pengenalan berurutan memecah satu orang ke banyak label (uji siaran
  YouTube: sambutan 11 menit jadi 6 label; centroid 2 label itu 0,89 mirip). Setelah
  analisis, `FileSession._recluster`: (1) normalisasi jalur + aglomeratif, ambang =
  kepekaan − 0,35; (2) kelompok yang sidik suara ASLI-nya ≥ 0,88 mirip digabung lagi.
  Langkah 2 wajib: rekaman yang didominasi satu orang (kuliah, sambutan) membuat
  rata-rata jalur = suara orang itu, dan tanpa langkah 2 sambutan 14 menit jadi 10 label.
  0,80 menyatukan orang berbeda, 0,91 memecah monolog jadi 7. Hasil: KKN 9 label → 4,
  simulasi 4 suara 2 → 4. Dua orang lewat mikrofon/siaran sama kadang tetap tak
  terpisahkan (Pak Ilyas & MC penutup, 0,89 mirip); itu tugas notulis. Setiap
  mengubah angka ini, uji rekaman banyak orang DAN potongan satu orang.
- Deteksi bahasa Whisper `tiny` pada giliran pelan/pendek menghasilkan Sinhala, Tamil,
  Spanyol dst. dengan keyakinan < 0,8, lalu teks ditulis dalam bahasa itu. Bahasa
  selain bahasa utama hanya dipakai bila keyakinan >= 0,8 (`resolve_languages`).
  Menaikkan volume tidak membantu deteksi.
- Build Tauri di folder ber-tanda petik (`FARID MA'RUF`): `rc.exe` gagal membaca ikon
  (`RC2135 ... MA\'RUF`); `desktop/src-tauri/build.rs` menyalin ikon ke TEMP. `subst`
  tidak menolong (tauri-build meng-canonicalize jalur).
- WebView2 (aplikasi desktop) menyimpan HTML/JS lama dengan cache heuristik bila server
  tidak mengirim `Cache-Control`: setelah instal ulang, tombol baru tidak muncul sampai
  Ctrl+F5. Middleware `no_stale_ui` di `app.py` memberi `no-cache` (revalidasi ETag) untuk
  `/` dan `/static/`. Jangan dihapus.
- Pengguna sering menjalankan aplikasinya sendiri di port 8765: jangan matikan
  prosesnya; ingatkan untuk menutup & membuka ulang setelah pembaruan.
