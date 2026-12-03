# Skrip simulasi & uji

Alat bantu untuk menguji Tukang Catat tanpa rapat sungguhan. Suara uji dibuat
dengan text-to-speech Windows (suara Andika id-ID, Zira, David, Paul), jadi
skrip `.ps1` hanya jalan di Windows.

Semua perintah dijalankan dari folder proyek, dengan `SIM` = folder kerja
sementara (mis. folder scratchpad), bukan di dalam repo.

| Skrip | Fungsi |
|---|---|
| `buat_rapat_sintetis.ps1 -OutDir SIM` | 8 giliran bicara (`01.wav`..`08.wav`), 4 suara: Andika, Zira, David, Andika, Paul, Zira, David, Andika |
| `buat_monolog_id.ps1 -Out SIM\rapat_id.wav` | Monolog bahasa Indonesia ~2,7 menit (untuk uji kecepatan & akurasi transkripsi) |
| `uji_pengenalan.py PROYEK SIM [ambang]` | Gabung 8 giliran (jeda 1 dtk) → cek jumlah "Siapa ini?" (ideal 4) & akurasi label |
| `uji_override.py PROYEK SIM ambang terlambat langsung\|tv ya\|tidak` | Simulasi notulis menekan channel X detik terlambat; `tv` = audio dilewatkan "jalur speaker TV". Env `REFINE` mengatur jeda dengar |
| `ekspor_wav_tv.py PROYEK SIM 0.65 3 tv ya` | Simpan audio simulasi TV ke `SIM/rapat_tv.wav` (+1 dtk hening awal) |
| `bench_transkripsi.py PROYEK WAV model...` | Ukur waktu proses live & transkripsi per model |
| `uji_e2e_websocket.py WAV model` | Uji server lewat WebSocket seperti browser (server di port 8765) |
| `uji_impor_edge.mjs EDGE_EXE BERKAS OUTDIR` | Mode impor di Edge headless: pilih berkas, analisis, jawab "Siapa ini?", klik blok di jalur pembicara, tekan channel dari playhead, cetak garis waktu + screenshot. Server di port **8766** |
| `uji_tab_edge.mjs EDGE_EXE WAV OUTDIR` | Sumber "Audio tab / layar": satu tab memutar WAV (pura-pura siaran), Tukang Catat menangkap audionya (`--auto-select-tab-capture-source-by-title`), tekan channel, cetak garis waktu. Server di port **8766** |
| `uji_prompt_edge.mjs EDGE_EXE BERKAS OUTDIR` | Alur lengkap: persiapan jenis Acara + jabatan, impor, transkripsi `small`, panel "Dokumen untuk Claude", salin prompt (cek clipboard). Server di port **8766** |
| `uji_browser_edge.mjs EDGE_EXE WAV OUTDIR` | Jalankan UI di Edge headless dengan mikrofon palsu (file WAV), tekan tombol konsol, ambil screenshot. Server harus di port **8766** |

Catatan:
- Jalankan `.ps1` dengan `pwsh` (PowerShell 7). Di Windows PowerShell 5.1 suara
  Andika/Paul tidak tersedia.
- `PROYEK` = path folder proyek gaya Windows, mis. `$(pwd -W)` di Git Bash.
- Port 8765 sering dipakai aplikasi yang sedang dibuka pengguna; jalankan
  server uji di port lain: `python run.py --no-browser --port 8766`.
- Data uji ke folder sementara: set env `TUKANG_CATAT_DATA=<folder>`.
