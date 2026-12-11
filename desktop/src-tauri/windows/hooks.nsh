; Kait pemasang NSIS Si Latat (bundle.windows.nsis.installerHooks di tauri.conf.json).
;
; Pemasang NSIS hanya menimpa berkas; berkas versi lama yang tidak ada lagi di versi baru
; tertinggal (uji 0.2.0 -> 0.2.1: kop-bawaan.docx dari installer biro tetap ada setelah
; diperbarui dari rilis publik). Karena itu kode Python yang dikemas dikosongkan dulu, sehingga
; isi folder aplikasi selalu persis sama dengan installer-nya, apa pun riwayat pemasangannya.
;
; Yang dihapus hanya resources\app (kode Python + __pycache__) dan resources\bin (uv.exe):
; keduanya selalu dipasang ulang utuh oleh installer. Tidak tersentuh: runtime\ (Python &
; pustaka), models\, log, dan Dokumen\Si Latat (rekaman, transkrip, kop; termasuk salinan
; kop bawaan yang dipakai bila kop tidak ikut dikemas, lihat daftar_hadir.simpan_kop_bawaan).

!macro NSIS_HOOK_PREINSTALL
  ; Kait ini berjalan SEBELUM pemasang memeriksa apakah Si Latat masih terbuka. Periksa dulu
  ; di sini: bila pengguna membatalkan karena aplikasi masih terbuka, jangan sampai kodenya
  ; sudah terhapus.
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  RMDir /r "$INSTDIR\resources\app"
  RMDir /r "$INSTDIR\resources\bin"
!macroend
