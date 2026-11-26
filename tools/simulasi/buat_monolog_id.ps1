param([string]$Out)
Add-Type -AssemblyName System.Speech
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Andika")
$s.SetOutputToWaveFile($Out, $fmt)
$p = New-Object System.Speech.Synthesis.PromptBuilder([System.Globalization.CultureInfo]::GetCultureInfo("id-ID"))
$p.StartVoice("Microsoft Andika")
$kal = @(
 "Selamat siang bapak dan ibu sekalian, terima kasih sudah hadir pada rapat koordinasi hari ini.",
 "Rapat ini membahas tiga hal, yaitu persiapan acara wisuda, pembaruan sistem informasi akademik, dan rencana anggaran tahun depan.",
 "Untuk persiapan wisuda, panitia sudah menyusun jadwal gladi bersih pada hari Kamis pukul delapan pagi.",
 "Kami mohon setiap fakultas mengirimkan daftar wisudawan paling lambat hari Senin depan.",
 "Terkait sistem informasi akademik, tim teknologi informasi melaporkan bahwa migrasi data sudah mencapai delapan puluh persen.",
 "Masih ada kendala pada sinkronisasi nilai mahasiswa angkatan lama, dan tim sedang memperbaikinya.",
 "Untuk anggaran, setiap unit diminta menyerahkan rencana kegiatan beserta rincian biaya sebelum akhir bulan.",
 "Bagian keuangan akan melakukan verifikasi dan memberikan masukan dalam waktu dua minggu.",
 "Apakah ada pertanyaan atau tanggapan dari bapak dan ibu sekalian sebelum kita lanjutkan?",
 "Baik, jika tidak ada, kita sepakati bahwa batas pengumpulan rencana anggaran adalah tanggal tiga puluh."
)
for ($r = 0; $r -lt 2; $r++) { foreach ($k in $kal) { $p.AppendText($k); $p.AppendBreak([TimeSpan]::FromMilliseconds(700)) } }
$p.EndVoice()
$s.Speak($p)
$s.Dispose()
