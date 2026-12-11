# Use Case Tukang Catat

Dokumen ini menggambarkan **untuk apa** Tukang Catat dipakai, **bagaimana**
notulis memakainya langkah demi langkah, dan **apa** yang dihasilkan. Dokumen ini
menjadi acuan saat membangun langkah 2–5 di `RENCANA-LANJUTAN.md`.

Bagian bertanda 🔜 belum dibangun. Semua nama orang, angka, dan isi pada contoh
adalah **fiktif**. Template resmi UMBJM (kop, penomoran, susunan) masih ditunggu
dari pemilik proyek. Sampai template itu datang, contoh output di sini hanya
menunjukkan *isi* yang diharapkan, bukan bentuk akhirnya.

## Gambaran besar

Semua skenario melewati tiga tahap yang sama. Yang berbeda hanya **sumber
audio** dan **output** yang diminta.

```
 SUMBER AUDIO                 TAHAP 1                 TAHAP 2            TAHAP 3
 ─────────────                ──────────────          ───────────        ─────────────────
 Mikrofon laptop     ─┐                                                   Notula resmi
 Line-out mixer FOH  ─┤──▶  Kenali pembicara  ──▶  Transkripsi    ──▶   Berita acara
 Audio tab browser    ─┘     (konsol peserta)       Whisper              Rilis berita
                                                    (di laptop)          Facebook / Instagram
 File rekaman HP      ─┐──▶  Analisis file +                              Utas X / Threads
 Link YouTube         ─┘     pratinjau (opsional)                         Ringkasan sambutan
                                                                         (Claude + skill)
```

- **Tahap 1 dan 2** berjalan di laptop. Audio tidak dikirim ke mana pun.
- **Tahap 3** berjalan di claude.ai. Yang dikirim hanya **teks** transkrip lewat
  prompt yang disalin notulis, bukan audio.
- Di setiap tahap, **manusia yang memutuskan**: notulis memberi nama pembicara,
  memeriksa transkrip, dan menyetujui dokumen sebelum dipakai atau diterbitkan.

## Peta skenario

| # | Skenario | Sumber | Penandaan pembicara | Output utama |
|---|---|---|---|---|
| 1 | Rapat | Mikrofon laptop | Langsung, saat rapat | Notula resmi |
| 2 | Acara dengan sambutan | Line-out mixer FOH | Langsung, mengikuti rundown | Rilis berita + media sosial |
| 3 | Seminar dari rekaman HP | File (mp3/m4a/wav) | Sesudahnya, di pratinjau (opsional) | Transkrip, atau publikasi |
| 4 | Kegiatan di YouTube | Link YouTube atau audio tab | Sesudahnya (video) atau langsung (live) | Sama dengan skenario 2 atau 3 |

---

## Skenario 1: Rapat

**Situasi.** Rapat pimpinan fakultas, 6 orang, 75 menit, di ruang rapat. Notulis
membawa laptop dan meletakkannya di tengah meja.

### Alur

**Sebelum rapat (±2 menit)**
1. Klik dua kali `Jalankan Si Latat.bat`. Browser terbuka di layar persiapan.
2. Pilih **jenis kegiatan: Rapat**.
3. Isi judul ("Rapat Pimpinan Fakultas Desember 2026") serta tempat dan tanggal.
4. Isi daftar peserta, satu per baris. Jabatan boleh diisi setelah tanda `|` (berguna untuk notula):
   ```
   Dr. Hana Pratiwi | Dekan
   Arif Setiawan, M.Pd. | Wakil Dekan I
   Siti Aminah, M.Kes. | Kaprodi Keperawatan
   ...
   ```
5. Klik **● Mulai Rekam** dan izinkan mikrofon.

**Selama rapat**
6. Konsol menampilkan satu channel per peserta. LED channel menyala saat
   aplikasi mengenali suara orang itu.
7. Saat seseorang bicara untuk pertama kali, kartu **"Siapa ini?"** muncul.
   Notulis cukup menekan channel orang itu (atau angkanya, mis. `3`).
   Aplikasi tidak bertanya lagi untuk orang yang sama.
8. Kalau LED menyala di channel yang salah, notulis menekan channel yang benar.
   Aplikasi mundur sendiri mencari awal kalimat orang itu, jadi notulis tidak
   perlu tepat waktu.
9. Ada yang datang terlambat? Tekan `P` untuk menambah peserta. Suara yang belum
   dikenal bisa ditandai `N` (orang baru).
10. Salah tekan? `Ctrl+Z`.

**Sesudah rapat (±25–35 menit, sebagian besar menunggu)**
11. Klik **■ Berhenti**. Periksa garis waktu; klik nama di baris yang salah untuk
    memperbaikinya.
12. Klik **Mulai Transkripsi**. Laptop bekerja ±30 menit untuk rapat 1 jam
    (`large-v3-turbo` di CPU). Notulis boleh mengerjakan hal lain.
13. Di panel **Dokumen untuk Claude**, **Notula resmi** sudah tercentang. Centang **Berita
    acara** kalau diperlukan.
14. Klik **Salin prompt untuk Claude**, buka claude.ai, tempel, kirim.
15. Claude menulis notula dengan skill Tukang Catat 🔜. Notulis memeriksa bagian
    bertanda `[cek]`, memperbaiki, lalu menyalin ke Word / Google Docs dengan
    kop resmi.

### Contoh potongan transkrip (`transkrip.md`, sudah ada)

```markdown
# Transkrip: Rapat Pimpinan Fakultas Desember 2026

- Tanggal: 2026-12-10 09:02:15
- Durasi: 01:14:38
- Pembicara: Arif Setiawan, M.Pd., Dr. Hana Pratiwi, Siti Aminah, M.Kes.
- Dibuat oleh: Tukang Catat (Whisper `large-v3-turbo`)
- Catatan: label `?` berarti pembicara tidak dapat dipastikan.

---

**[00:00:12] Dr. Hana Pratiwi:** Assalamualaikum warahmatullahi wabarakatuh.
Baik, kita mulai rapat pagi ini. Agenda pertama evaluasi pelaksanaan UTS...

**[00:03:47] Arif Setiawan, M.Pd.:** Terima kasih, Bu. Dari 42 mata kuliah,
38 sudah mengunggah nilai. Empat sisanya kami minta selesai paling lambat
tanggal 15...

**[00:05:02] Siti Aminah, M.Kes.:** Izin menambahkan, dua dari empat itu mata
kuliah praktik yang ujiannya memang mundur karena jadwal lab...
```

### Contoh output: notula (isi, bukan bentuk akhir)

```markdown
NOTULA RAPAT                                    [kop & nomor sesuai template UMBJM]

Hari/Tanggal : Kamis, 10 Desember 2026
Waktu        : 09.02 – 10.17 WITA
Tempat       : Ruang Rapat Dekanat
Pimpinan     : Dr. Hana Pratiwi (Dekan)
Notulis      : [diisi]
Hadir        : 6 orang (daftar terlampir)

AGENDA
1. Evaluasi pelaksanaan UTS
2. Persiapan akreditasi Prodi Keperawatan

PEMBAHASAN
1. Evaluasi pelaksanaan UTS
   - 38 dari 42 mata kuliah sudah mengunggah nilai (Wakil Dekan I).
   - Dua mata kuliah praktik terlambat karena jadwal lab mundur (Kaprodi
     Keperawatan).
   ...

KEPUTUSAN DAN TINDAK LANJUT
| No | Keputusan / tindak lanjut                 | Penanggung jawab | Tenggat     |
|----|-------------------------------------------|------------------|-------------|
| 1  | Nilai UTS yang tersisa diunggah           | Wakil Dekan I    | 15 Des 2026 |
| 2  | Jadwal lab semester depan dikunci di awal | Kaprodi [cek]    | [cek]       |
```

Catatan: `[cek]` muncul karena transkrip tidak menyebut tegas siapa penanggung
jawab dan tenggatnya. Claude **tidak boleh menebak**.

---

## Skenario 2: Acara dengan sambutan

**Situasi.** Wisuda di auditorium, ±3 jam, sound system lengkap. Humas perlu
rilis berita di website dan unggahan media sosial **di hari yang sama**.

### Alur

**Sebelum acara (±10 menit)**
1. **Sambungkan laptop ke line-out / aux mixer FOH** (kabel 3,5 mm atau USB
   audio interface). Jangan merekam suara speaker dari udara: semua suara jadi
   mirip (terukur 95–97% pada simulasi) dan transkripsi kurang akurat.
2. Pilih **jenis kegiatan: Acara**. Isi data acara: nama, tempat, tanggal,
   penyelenggara.
3. Isi channel sesuai **rundown**, dengan format `Nama | Jabatan | Bagian acara`:
   ```
   Rina Kartika | MC | Pembawa acara
   Ahmad Fauzi | Qari | Pembacaan ayat suci
   Dr. Budi Santoso | Ketua Panitia | Laporan panitia
   Prof. Dr. Lukman Hakim | Rektor | Sambutan Rektor
   Dr. Maya Sari | Kepala LLDIKTI Wilayah XI [cek] | Sambutan LLDIKTI
   Nadia Putri | Wisudawan terbaik | Sambutan perwakilan wisudawan
   ```
4. Klik **● Mulai Rekam**.

**Selama acara**
5. Acara berjalan sesuai rundown, jadi notulis cukup **menekan channel saat
   pembicara naik ke podium**. Pembicara acara biasanya bicara panjang dan
   bergantian jelas, jadi koreksinya jauh lebih sedikit daripada rapat.
6. Pembacaan nama wisudawan (bagian terpanjang) cukup ditandai sebagai MC atau
   dibiarkan. Isinya tidak dipakai untuk rilis.

**Sesudah acara**
7. Berhenti, lalu transkripsi. Acara 3 jam memakan waktu ±1,5 jam di CPU laptop.
   Tips: kalau rilis harus terbit cepat, pilih model `small` (lebih cepat) atau
   transkripsi hanya bagian sambutan 🔜 (gagasan, belum direncanakan).
8. Daftar output untuk Acara sudah tercentang: **Ringkasan sambutan, Rilis
   berita, Facebook, Instagram, X/Threads**. Berita acara opsional.
9. Salin prompt → claude.ai → periksa `[cek]` → terbitkan.

### Contoh output: rilis berita (isi, gaya menunggu contoh umbjm.ac.id)

```markdown
UMBJM Wisuda 812 Lulusan, Rektor Ajak Wisudawan Jadi Pembelajar Seumur Hidup

Banjarmasin – Universitas Muhammadiyah Banjarmasin (UMBJM) mewisuda 812 lulusan
[cek angka] pada Wisuda Periode II Tahun 2026 di Auditorium ..., Sabtu
(12/12/2026).

Dalam sambutannya, Rektor UMBJM Prof. Dr. Lukman Hakim mengatakan, "Gelar
hari ini bukan garis akhir. Dunia kerja berubah lebih cepat dari kurikulum
kita, dan yang akan bertahan adalah yang mau terus belajar."
...
```

Aturan ketelitian yang terlihat di contoh:
- **Kutipan langsung** diambil apa adanya dari transkrip, tidak dikarang atau
  diperhalus.
- Angka (812) ditandai `[cek]` karena hanya disebut sekali dan bisa salah dengar.
- Jabatan yang belum pasti ditandai `[cek jabatan]` sejak layar persiapan dan
  terbawa ke prompt.

### Contoh output: media sosial

**Instagram** (caption ≤ 2.200 karakter, hashtag resmi menunggu dari pemilik)
```
812 wisudawan resmi menyandang gelar hari ini 🎓

"Gelar hari ini bukan garis akhir," pesan Rektor Prof. Dr. Lukman Hakim...

#UMBJM #[hashtag resmi]
```

**Utas X / Threads** (X: bernomor, tiap bagian ≤ 280 karakter; Threads: teks
terpisah, tiap bagian satu paragraf ≤ 500 karakter, tanpa nomor dan tanpa tagar)
```
X        1/4 Hari ini UMBJM mewisuda 812 lulusan pada Wisuda Periode II 2026. 🧵
         2/4 Rektor Prof. Dr. Lukman Hakim: "Gelar hari ini bukan garis akhir..."
         ...
Threads  Gelar hari ini bukan garis akhir. Kalimat itu yang dibawa Rektor ke
         hadapan 812 wisudawan kami pagi ini, ...
         ...
```

**Ringkasan sambutan** (untuk arsip humas)
```
Sambutan Rektor (14 menit)
- Pesan utama: belajar sepanjang hayat, dunia kerja berubah cepat.
- Capaian yang disebut: akreditasi ..., kerja sama ... [cek]
- Kutipan yang layak dipakai: (3 kutipan, dengan cap waktu)
```

Opsional di kemudian hari: setelah caption disetujui, Claude menyiapkan **draf**
unggahan lewat konektor UMBJM Socials. Tayang hanya setelah disetujui manusia.

---

## Skenario 3: Seminar dari rekaman HP

**Situasi.** Dosen merekam seminar nasional dengan HP di meja depan (file m4a,
2 jam, 3 narasumber + moderator + sesi tanya jawab). Ia minta "tolong jadikan
notula / berita" keesokan harinya. Tidak ada yang memakai konsol saat acara.

### Alur

1. Pilih **Impor file**, lalu pilih `seminar.m4a`. File diubah ke WAV 16 kHz di
   folder sesi.
2. Isi jenis kegiatan, data acara, dan daftar narasumber + jabatan (sama seperti
   skenario 2).
3. Aplikasi menganalisis seluruh file **sekali** (deteksi suara + sidik suara,
   ±3–4 menit untuk 2 jam) dengan progress bar. Hasilnya: pembicara otomatis
   berlabel "Pembicara A, B, C, ...".
4. Lalu ada dua pilihan:

**4a. Cukup transkrip.** Klik **Langsung Transkripsi**. Label tetap "Pembicara
A, B, ...". Notulis bisa mengganti nama di transkrip sendiri. Cocok kalau yang
dibutuhkan hanya teks.

**4b. Tandai pembicara dulu.** Klik **Buka pratinjau**:
```
 ▶ ❚❚  00:12:34 / 01:58:10   [-5s] [+5s]  kecepatan 1x ▾
 ┌─────────────────────────────────────────────────────┐
 │ ▁▃▅▇▅▃▁ ▂▅▇▆▃ ▁▁ ▃▆▇▅▂▁ ▂▄▆▅▃  (gelombang suara)    │
 │ [A ████][B ███][? ██][A ██████]                      │
 └──────────────────────│──────────────────────────────┘
 [1 Moderator] [2 Dr. Yusuf] [3 Dr. Lestari] [4 Ir. Hendra] [N] [P]
```
- Klik blok **A** → terdengar suara moderator → klik `1 Moderator`. Semua blok
  yang suaranya sama ikut berganti nama.
- Cukup memberi nama satu contoh per orang; tidak perlu memutar sampai habis.
- Kalau ada blok yang salah, lompat ke sana, putar, lalu tekan channel yang benar
  (mundur otomatis dihitung dari posisi playhead).
- Penanya di sesi tanya jawab cukup dibiarkan "?" atau ditandai `N` (Penanya 1,
  Penanya 2, ...).

5. Transkripsi → daftar output → salin prompt → Claude.

**Waktu kerja notulis** (perkiraan untuk 2 jam rekaman): ±5 menit mengisi data,
±10 menit memberi nama pembicara di pratinjau, lalu sisanya menunggu laptop.

**Batas yang perlu disampaikan ke pengguna:** HP di meja jauh dari pengeras
suara, sehingga suara penanya dari kursi peserta sering pelan. Transkrip bagian
tanya jawab bisa banyak `[tidak jelas]`.

---

## Skenario 4: Kegiatan di YouTube

**Situasi A (video).** Kuliah umum disiarkan live di kanal YouTube kampus
kemarin dan sekarang tersimpan sebagai video. Humas ingin berita dan ringkasan.

1. Pilih **Impor**, tempel link `https://www.youtube.com/watch?v=...`.
2. Aplikasi mengunduh **audio saja** (±60 MB untuk 2 jam) dengan progress bar,
   lalu mengambil judul video sebagai judul sesi (bisa diubah).
3. Selanjutnya **sama persis dengan skenario 3**: analisis, pratinjau
   (opsional), transkripsi, output.

Kelebihan dibanding rekaman HP: audio YouTube biasanya diambil langsung dari
mixer, sehingga suara jernih dan pembicara lebih mudah dibedakan.

**Situasi B (sedang live).** Notulis ingin mengikuti siaran yang sedang
berlangsung dan menandai pembicara saat itu juga.

1. Buka siaran di tab browser lain (YouTube, Zoom web, Facebook Live, dll.).
2. Di Tukang Catat pilih **Sumber: audio tab** → browser menanyakan tab mana →
   pilih tab siaran dan centang "bagikan audio tab".
3. Selanjutnya **sama dengan skenario 1 / 2**: konsol, kartu "Siapa ini?",
   koreksi dengan menekan channel.

Kalau notulis tidak sempat mengikuti siaran live, cukup tunggu siaran selesai
lalu pakai Situasi A.

**Aturan pakai:** untuk video kegiatan sendiri (kanal kampus) atau keperluan
notula internal. Video privat / khusus anggota belum didukung.

---

## Prompt untuk Claude (contoh bentuk)

Prompt hanya membawa bagian yang **berubah** tiap kegiatan. Aturan yang **tetap**
(template, gaya, panjang tiap media, hashtag, ketelitian) ada di skill.

```markdown
Gunakan skill **Si Latat**.

## Kegiatan
- Jenis: Acara
- Nama: Wisuda Periode II Tahun 2026
- Tempat: Auditorium ...
- Tanggal: Sabtu, 12 Desember 2026
- Penyelenggara: Universitas Muhammadiyah Banjarmasin

## Pembicara
| Channel | Nama | Jabatan |
|---|---|---|
| MC | Rina Kartika | MC |
| Sambutan rektor | Prof. Dr. Lukman Hakim | Rektor |
| Sambutan LLDIKTI | Dr. Maya Sari | Kepala LLDIKTI Wilayah XI [cek] |

## Output yang diminta
- [x] Ringkasan sambutan
- [x] Rilis berita website
- [x] Facebook
- [x] Instagram
- [x] Utas X / Threads
- [ ] Berita acara

## Transkrip
(isi transkrip.md)
```

Prompt juga disimpan sebagai `prompt-claude.md` di folder sesi.

**Batas panjang:** transkrip rapat 1 jam ±9.000–12.000 kata, dan acara 3 jam bisa
3x lipat. Ini masih muat di claude.ai, tetapi untuk acara panjang prompt
sebaiknya **hanya membawa bagian sambutan** (bagian MC dan pembacaan nama
dibuang) agar Claude fokus. Perlu diputuskan saat membangun langkah 4.

---

## Simulasi penggunaan: satu hari seorang notulis

| Waktu | Kegiatan | Yang dilakukan di Tukang Catat |
|---|---|---|
| 08.50 | Persiapan rapat pimpinan | Buka aplikasi, pilih Rapat, isi 6 peserta |
| 09.00–10.15 | Rapat | Menjawab 6 kartu "Siapa ini?", 4 kali koreksi channel |
| 10.15 | Rapat selesai | Berhenti, periksa garis waktu, mulai transkripsi |
| 10.15–10.50 | (laptop bekerja) | Notulis menyiapkan acara siang |
| 10.50 | Transkrip jadi | Salin prompt → Claude → notula draf |
| 11.10 | Notula dikirim ke pimpinan | Setelah memeriksa 3 tanda `[cek]` |
| 13.00–15.00 | Seminar (rekaman HP oleh dosen) | – |
| 15.30 | File m4a diterima lewat WhatsApp | Impor, analisis 3 menit, pratinjau 10 menit |
| 15.45–16.45 | (laptop bekerja) | – |
| 16.45 | Transkrip seminar jadi | Prompt → rilis berita + caption Instagram |
| 17.15 | Rilis dikirim ke humas | Setelah memeriksa nama narasumber dan angka |

Yang **tidak** dilakukan notulis: mengetik ulang rekaman, menebak siapa bicara
dari ingatan, menulis rilis dari nol.

## Pertanyaan terbuka untuk pemilik proyek

1. **Berita acara**: kapan biasanya dibutuhkan (rapat senat, serah terima,
   ujian)? Isinya beda dengan notula di bagian apa?
2. **Rilis untuk acara panjang**: humas biasanya butuh dalam berapa jam? Ini
   menentukan perlu tidaknya pilihan "transkripsi bagian sambutan saja".
3. **Rapat daring (Zoom/Meet)**: sering? Kalau ya, mode audio tab (skenario 4B)
   juga menjadi jalan untuk rapat daring, dan prioritasnya bisa dinaikkan.
4. **Siapa notulisnya**: staf yang sama untuk rapat dan acara, atau humas untuk
   acara? Ini memengaruhi bahasa di layar dan panduan pengguna.
