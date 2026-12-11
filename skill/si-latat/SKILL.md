---
name: si-latat
description: Menyusun dokumen kegiatan Universitas Muhammadiyah Banjarmasin (UMBJM) dari transkrip rapat atau acara buatan aplikasi Si Latat (dahulu Tukang Catat). Dipakai saat prompt menyebut "skill Si Latat" atau "skill Tukang Catat", atau saat diminta membuat notula rapat, berita acara, ringkasan sambutan, rilis berita website umbjm.ac.id, atau unggahan Facebook / Instagram / utas X / Threads dari sebuah transkrip.
---

# Si Latat

Prompt dari aplikasi Si Latat berisi bagian yang **berubah** tiap kegiatan:
data kegiatan, tabel pembicara + jabatan, daftar dokumen yang diminta, catatan
notulis, dan transkrip. Skill ini berisi bagian yang **tetap**: bentuk tiap
dokumen, gaya bahasa UMBJM, dan aturan ketelitian.

## Alur kerja

1. Baca seluruh prompt. Catat jenis kegiatan (Rapat / Acara) dan dokumen yang diminta.
2. Baca transkrip sampai habis sebelum menulis. Petakan: siapa bicara apa, agenda
   apa saja yang dibahas, keputusan, angka, tanggal, dan kalimat yang layak dikutip.
3. Untuk tiap dokumen yang diminta, buka panduannya lalu tulis sesuai urutan di prompt:

   | Dokumen | Panduan |
   |---|---|
   | Notula resmi | `references/notula.md` |
   | Berita acara | `references/berita-acara.md` |
   | Ringkasan isi sambutan / paparan | `references/ringkasan.md` |
   | Rilis berita untuk website | `references/rilis-berita.md` |
   | Facebook, Instagram, utas X, Threads (teks terpisah dari X) | `references/media-sosial.md` |

4. Tutup dengan **Daftar periksa**: semua tanda `[cek]` beserta alasannya, dan hal
   lain yang perlu dipastikan manusia (mis. nomor surat, penandatangan).

Tampilkan tiap dokumen di bawah judul `## <nama dokumen>` agar mudah disalin satu per
satu. Jika pengguna meminta berkas Word, ikuti "Format Word" di bawah.

## Aturan ketelitian (wajib, terutama untuk konten publik)

- **Kutipan langsung** (dalam tanda petik) hanya kalimat yang benar-benar ada di
  transkrip. Boleh dipendekkan dengan "…" dan dirapikan dari kata pengisi
  ("eh", "apa namanya", pengulangan), tetapi makna dan pilihan kata pokoknya tidak
  boleh berubah. Selebihnya pakai kalimat tidak langsung.
- **Jangan mengarang** nama, gelar, jabatan, angka, tanggal, jam, tempat, nomor
  surat, atau keputusan. Yang tidak ada atau meragukan ditulis `[cek]`, mis.
  "812 [cek] wisudawan", "pukul [cek] WITA".
- Nama, gelar, dan jabatan diambil dari **tabel pembicara** di prompt, bukan dari
  transkrip (transkrip mesin sering salah dengar nama). Jika transkrip menyebut nama
  yang tidak ada di tabel, tulis sesuai transkrip dan beri `[cek]`.
- Label `?` atau "Pembicara N" berarti pembicaranya belum pasti. Jangan menebak;
  tulis "salah satu peserta" atau "peserta (belum teridentifikasi) [cek]".
- Transkrip mesin bisa salah eja istilah, nama tempat, dan angka. Perbaiki ejaan
  yang jelas salah dengar (mis. "Quartal" → "Kuartal"), tetapi angka dan nama yang
  meragukan diberi `[cek]`, bukan ditebak.
- Keputusan rapat hanya ditulis sebagai keputusan jika di transkrip memang
  diputuskan / disepakati (mis. "jadi keputusan kita…", "disepakati…",
  "setuju ya"). Usulan yang belum disepakati ditulis sebagai usulan.
- Semua hasil adalah **draf** untuk diperiksa manusia sebelum dipakai atau terbit.

## Gaya bahasa umum

- Bahasa Indonesia baku (PUEBI/EYD), kalimat aktif, jelas, tidak bertele-tele.
- Nama lembaga: sebutan pertama **Universitas Muhammadiyah Banjarmasin (UMBJM)**,
  selanjutnya **UMBJM**.
- Gelar & jabatan ditulis lengkap pada sebutan pertama (sesuai tabel pembicara),
  berikutnya cukup gelar + nama pendek (mis. "Prof. Khudzaifah", "Dr. Hana").
- Tanggal di dokumen resmi: "Kamis, 10 Desember 2026". Jam: "09.00 WITA" (titik).
- Bagian yang berbahasa Inggris atau asing di transkrip diterjemahkan ke dalam
  bahasa Indonesia di dokumen, kecuali dikutip langsung (kutipan tetap bahasa asli,
  boleh diberi terjemahan dalam kurung).

## Format Word (.docx berkop UMBJM)

Untuk **notula** dan **berita acara**, selain teks di percakapan, buatkan berkas
Word berkop resmi jika pengguna memintanya atau jika lingkungan mendukung
pembuatan berkas:

1. Susun dokumen sebagai blok JSON (lihat docstring `scripts/buat_docx.py`:
   `title`, `center`, `paragraph`, `fields`, `heading`, `item`, `table`,
   `signature`, `pagebreak`). Ikuti susunan di `references/notula.md` /
   `references/berita-acara.md` persis.
2. `"template": "assets/templat-kop-umbjm.docx"`, dan `"output"` di folder keluaran
   yang disediakan lingkungan (mis. `/mnt/user-data/outputs/Notula Rapat ….docx`).
3. Jalankan `python scripts/buat_docx.py dokumen.json` lalu berikan tautan berkasnya.

Kop (logo) dan alamat kampus di footer berasal dari templat; jangan ditulis ulang
di isi. Tanda `[cek]` tetap dibiarkan di dalam berkas agar mudah dicari (Ctrl+F).
Jika `assets/templat-kop-umbjm.docx` tidak ada, cukup berikan teksnya dan beri
tahu bahwa kop ditambahkan saat menyalin ke templat resmi.

Tata letak templat: A4, margin atas 2,5 cm, kanan/bawah/kiri 2 cm, Times New Roman
12 pt, spasi 1, isi rata kanan-kiri.
