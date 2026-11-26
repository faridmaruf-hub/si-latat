param([string]$OutDir)
Add-Type -AssemblyName System.Speech
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$turns = @(
  @("Microsoft Andika", "Selamat pagi semuanya. Baik, kita mulai rapat evaluasi program kuartal tiga. Agenda pertama adalah laporan anggaran."),
  @("Microsoft Zira",   "Thank you. For the budget, we have used about seventy percent so far, and the remaining funds are planned for the training program."),
  @("Microsoft David",  "I would like to add that the training vendor has confirmed the schedule for the second week of December."),
  @("Microsoft Andika", "Terima kasih. Jadi keputusan kita, pelatihan tetap dilaksanakan pada minggu kedua Desember."),
  @("Microsoft Paul",   "Pour la logistique, nous devons réserver la salle avant la fin du mois."),
  @("Microsoft Zira",   "Agreed. I will send the room booking request by Friday."),
  @("Microsoft David",  "And I will prepare the participant list."),
  @("Microsoft Andika", "Baik, kalau begitu rapat kita tutup. Terima kasih atas kehadirannya.")
)
$i = 0
foreach ($t in $turns) {
  $i++
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice($t[0])
  $s.SetOutputToWaveFile((Join-Path $OutDir ("{0:D2}.wav" -f $i)), $fmt)
  $s.Speak($t[1])
  $s.Dispose()
  "{0:D2} {1}" -f $i, $t[0]
}
