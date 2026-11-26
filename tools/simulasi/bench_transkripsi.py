import sys, time, wave, tempfile
from pathlib import Path
import numpy as np
proj, wav = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(proj))
from tukang_catat.session import Models, Session
from tukang_catat.transcribe import transcribe_session

with wave.open(wav) as w:
    audio = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
sess = Session("bench", Path(tempfile.mkdtemp()), Models(proj / "models"), "Bench")
t = time.time()
for i in range(0, audio.size, 1600):
    sess.feed(audio[i:i + 1600])
sess.stop()
dur = audio.size / 16000
print(f"audio {dur:.0f}s, {len(sess.segments)} potongan; proses live: {time.time()-t:.1f}s ({(time.time()-t)/dur*100:.1f}% dari durasi)")
for m in sys.argv[3:]:
    t = time.time()
    transcribe_session(sess.dir, m, None)
    el = time.time() - t
    print(f"{m}: {el:.0f}s untuk {dur:.0f}s audio -> {el/dur:.2f}x durasi (~{el/dur*60:.0f} menit per 1 jam)")
print((sess.dir / "transkrip.md").read_text(encoding="utf-8")[-600:])
