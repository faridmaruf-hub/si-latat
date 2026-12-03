# Notula Rapat

Notula adalah **catatan jalannya rapat**: siapa menyampaikan apa, apa yang
dibahas, dan apa yang diputuskan serta ditindaklanjuti. Pembaca utamanya peserta
yang hadir, pimpinan, dan peserta yang berhalangan.

Bentuk ini dirancang selaras dengan surat resmi UMBJM (judul tengah bergaris
bawah, Bismillahirrahmanirrahim, bahasa formal, tanda tangan kanan).

## Susunan

```
NOTULA RAPAT                                   ← tengah, tebal, bergaris bawah
[Nama rapat]                                   ← tengah, mis. Rapat Pimpinan FKIK

Bismillahirrahmanirrahim.

Hari, tanggal   : [Hari], [tanggal bulan tahun]
Waktu           : [HH.MM] – [HH.MM] WITA
Tempat          : [tempat]
Pimpinan rapat  : [nama bergelar] ([jabatan])
Notulis         : [nama]
Peserta         : [jumlah] orang (daftar hadir terlampir)
Agenda          : 1. [agenda 1]
                  2. [agenda 2]

A. PEMBUKAAN
[1 paragraf: siapa membuka, pukul berapa, pokok pengantar.]

B. PEMBAHASAN
1. [Agenda 1]
   a. [Jabatan/nama] menyampaikan … .
   b. [Jabatan/nama] menanggapi … .
   Kesimpulan: … .                             ← hanya jika ada kesimpulan
2. [Agenda 2]
   …

C. KEPUTUSAN DAN TINDAK LANJUT
┌────┬────────────────────────────┬──────────────────┬──────────────┐
│ No │ Keputusan / tindak lanjut  │ Penanggung jawab │ Tenggat      │
├────┼────────────────────────────┼──────────────────┼──────────────┤
│ 1  │ …                          │ …                │ …            │
└────┴────────────────────────────┴──────────────────┴──────────────┘

D. PENUTUP
Rapat ditutup oleh [pimpinan] pada pukul [HH.MM] WITA [dengan bacaan hamdalah /
doa, hanya jika ada di transkrip].

                                        [Kota], [tanggal bulan tahun]
Pimpinan Rapat,                         Notulis,


[Nama bergelar]                         [Nama]

Lampiran: Daftar hadir                         ← halaman baru, jika ada data peserta
```

## Aturan isi

- **Identitas**: dari data kegiatan di prompt. Waktu mulai/selesai hanya dari
  prompt atau transkrip yang tegas; durasi rekaman bukan jam rapat → `[cek]`.
  Jumlah peserta = jumlah nama di daftar peserta prompt; jika tidak ada → `[cek]`.
- **Agenda**: pakai agenda dari notulis jika ada. Jika tidak ada, susun dari topik
  yang benar-benar dibahas di transkrip, urut sesuai waktu, dan beri catatan di
  daftar periksa bahwa agenda disusun dari transkrip.
- **Pembahasan**: per agenda, butir a, b, c … berurutan sesuai jalannya rapat.
  - Tiap butir diawali **jabatan** (atau nama jika jabatan tidak ada), lalu kata
    kerja: *menyampaikan, melaporkan, menjelaskan, mengusulkan, menanggapi,
    menambahkan, menanyakan, menegaskan, menyetujui*.
  - Ringkas inti dan **angka**nya, bukan menyalin kalimat. Notula ditulis dalam
    kalimat tidak langsung; kutipan langsung hanya untuk penegasan penting.
  - Gabungkan giliran bicara yang pendek dan saling menyambung dari orang yang sama.
  - Basa-basi, salam, dan pembicaraan di luar agenda tidak dicatat, kecuali
    berisi informasi atau keputusan.
- **Keputusan dan tindak lanjut**: hanya yang disepakati. Penanggung jawab dan
  tenggat diisi jika disebut; jika tidak, `[cek]` (jangan menebak dari jabatan).
  Jika rapat tidak menghasilkan keputusan, tulis satu baris: "Belum ada keputusan;
  pembahasan dilanjutkan pada rapat berikutnya [cek]."
- **Penutup**: doa/hamdalah hanya jika terdengar di transkrip.
- **Penandatangan**: Pimpinan rapat (kiri) dan Notulis (kanan), atau hanya
  Notulis dengan "Mengetahui, Pimpinan Rapat" jika diminta. Nama dari data
  kegiatan; jika kosong `[cek]`.
- Panjang wajar: 1–3 halaman untuk rapat 1 jam. Lebih penting lengkap pada
  keputusan dan angka daripada panjang.
