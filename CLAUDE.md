# CLAUDE.md: Tukang Catat

Aplikasi pencatat notula rapat/acara: gratis, offline, lintas platform. Repo
publik: https://github.com/faridmaruf-hub/tukang-catat (lisensi MIT).

**Mulai sesi baru dengan membaca `docs/RENCANA-LANJUTAN.md`**: berisi status,
urutan kerja yang sudah disepakati, dan masukan yang ditunggu dari pemilik.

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
- `run.py`: jalankan server (port 8765) + buka browser. `Jalankan Tukang Catat.bat`
  untuk Windows (klik dua kali; memasang venv saat pertama kali).
- `tukang_catat/session.py`: inti sesi: VAD (sherpa-onnx Silero), sidik suara
  (WeSpeaker ResNet34), `AudioRing` 60 dtk, override + mundur (`find_change_point`),
  channel lengket (`_sticky`), batal, LED live.
- `tukang_catat/speakers.py`: `SpeakerTracker` (centroid, ambang, gabung, rebuild).
- `tukang_catat/transcribe.py`: deteksi bahasa per giliran (Whisper `tiny`),
  kemas giliran berbahasa sama ke jendela ≤28 dtk, kata dikembalikan ke giliran.
- `tukang_catat/app.py`: FastAPI + WebSocket (pesan: biner audio float32 16 kHz;
  JSON `override`, `undo`, `label`, `reassign`, `add_participant`, `stop`).
- `tukang_catat/web/`: HTML/CSS/JS tanpa build; `recorder-worklet.js` downsample ke 16 kHz.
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
- Pengguna sering menjalankan aplikasinya sendiri di port 8765: jangan matikan
  prosesnya; ingatkan untuk menutup & membuka ulang setelah pembaruan.
