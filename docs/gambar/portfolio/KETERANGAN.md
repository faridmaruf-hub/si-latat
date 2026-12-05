# Tangkapan layar untuk portofolio

Diambil 5 Desember 2026 dari aplikasi sungguhan (server lokal, Edge headless, lebar 1440 px;
layar desktop 1280 px). Semua suara adalah **rapat simulasi** dari TTS Windows
(`tools/simulasi/buat_rapat_sintetis.ps1`): Andika, Zira, David, dan Paul adalah nama suara
TTS, bukan orang sungguhan. Rapatnya tiga bahasa (Indonesia, Inggris, Prancis). Tidak ada
data pribadi di gambar mana pun. Gambar 09–11 (daftar hadir) ditambahkan setelah fitur itu
jadi, dengan data rapat yang sama.

| Berkas | Isi |
|---|---|
| `01-persiapan-rapat.png` | Layar "Sesi baru": sumber suara (mikrofon atau audio tab/layar), jenis kegiatan Rapat, data kegiatan, agenda, daftar peserta `Nama \| Jabatan` (tiap orang jadi satu channel). Tema malam, halaman penuh. |
| `02-konsol-siapa-ini.png` | Rekam langsung detik ke-24: konsol peserta ala mixer FOH (channel strip, meter waktu bicara, LED kuning = sedang mendengarkan untuk mencari awal kalimat), garis waktu, dan kartu "Siapa ini?" untuk suara yang belum dikenali. Tema malam. |
| `03-konsol-rekam-akhir.png` | Rekam langsung menjelang akhir: semua giliran berlabel benar; ✋ = dikoreksi notulis; bar "✓ Andika: sejak 00:00:51 (2.4 dtk dipindahkan)" dengan tombol Batalkan. Tema malam. |
| `04-transkrip-dan-prompt-claude.png` | Setelah transkripsi (Whisper `small`): unduhan transkrip, dan panel "Dokumen untuk Claude" (jenis kegiatan, dokumen yang dibuat, pembicara & jabatan, tombol "Salin prompt untuk Claude"). Tema siang, halaman penuh. |
| `05-impor-sebelum-koreksi.png` | Mode impor: gelombang berwarna per pembicara ala Audition. Giliran Prancis di 00:00:36 (Paul) tertebak sebagai Zira oleh mesin. Pasangan dengan gambar 06. Tema malam. |
| `06-impor-setelah-koreksi.png` | Notulis mengklik blok itu lalu menekan channel Paul: hanya giliran yang sedang diputar yang pindah (✋ Paul, oranye). Tema malam. |
| `07-impor-pratinjau-siang.png` | Pratinjau impor yang sama dalam tema siang. |
| `08-desktop-layar-pembuka.png` | Layar pembuka aplikasi desktop Windows (Tauri) saat komponen belum terpasang. Data status ditiru (komputer ini sudah terpasang lengkap), jalur folder generik `C:\Users\pengguna\...`; tampilan dan teksnya asli dari aplikasi. |
| `09-daftar-hadir-sesi-baru.png` | Kotak "Daftar hadir" di layar Sesi baru, sesudah tombol **Unduh daftar hadir (.docx)** diklik: kop yang dipakai, tautan ganti templat kop, pesan "4 nama terisi, sisanya baris kosong". Data rapat sama dengan gambar 01. Tema malam. |
| `10-lembar-daftar-hadir-berkop.png` | Lembar yang diunduh dari gambar 09, dicetak ke PDF lewat Word lalu jadi gambar: kop dan footer **UMBJM** dari templat bawaan, 4 nama + jabatan, 16 baris kosong (20 baris setinggi ±1 cm), kolom TANDA TANGAN dibelah dua kotak: nomor ganjil di kiri, genap di kanan. |
| `11-lembar-daftar-hadir-polos.png` | Lembar yang sama tanpa kop (A4 polos): yang didapat pengguna dari build repo publik sebelum memasang kop sendiri. Pakai ini bila kop UMBJM tidak ingin ditampilkan. |

`contoh-transkrip.md`: transkrip asli dari rapat simulasi yang sama (gambar 01–04). Bisa dikutip di
postingan sebagai contoh keluaran: deteksi bahasa per giliran menuliskan bahasa Indonesia, Inggris,
dan Prancis masing-masing dalam bahasanya.

Catatan jujur untuk penulisan: pada rapat simulasi ini mesin sempat mengira giliran kedua Andika
sebagai orang baru (kartu "Siapa ini?" di gambar 02), lalu notulis menjawab "Andika" dan keduanya
digabung. Itu perilaku nyata aplikasi dan memang inti desainnya: mesin membedakan, manusia memutuskan.
