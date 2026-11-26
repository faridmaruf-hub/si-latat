import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

proj = Path(sys.argv[1])
synth = Path(sys.argv[2])
threshold = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
sys.path.insert(0, str(proj))
from tukang_catat.session import Models, Session, SAMPLE_RATE  # noqa: E402

truth_names = ["Andika", "Zira", "David", "Andika", "Paul", "Zira", "David", "Andika"]
rng = np.random.default_rng(0)
parts, truth = [], []
t = 0.0
for i, name in enumerate(truth_names, 1):
    with wave.open(str(synth / f"{i:02d}.wav")) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
    sil = np.zeros(int(1.0 * SAMPLE_RATE), dtype=np.float32)
    parts += [sil, a]
    t += 1.0
    truth.append((t, t + a.size / SAMPLE_RATE, name))
    t += a.size / SAMPLE_RATE
audio = np.concatenate(parts + [np.zeros(SAMPLE_RATE, dtype=np.float32)])
audio += rng.normal(0, 0.002, audio.size).astype(np.float32)  # sedikit derau ruangan
with wave.open(str(synth / "rapat.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SAMPLE_RATE)
    w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())

models = Models(proj / "models")
sess = Session("uji", Path(tempfile.mkdtemp()), models, threshold=threshold)


def truth_at(t0, t1):
    mid = (t0 + t1) / 2
    for a, b, n in truth:
        if a - 0.3 <= mid <= b + 0.3:
            return n
    return "?"


asked = 0
chunk = SAMPLE_RATE // 10
events = []
for i in range(0, audio.size, chunk):
    events += sess.feed(audio[i : i + chunk])
events += sess.stop()
for ev in events:
    if ev["type"] == "new_speaker":
        asked += 1
        name = truth_at(ev["start"], ev["end"])
        print(f"  TANYA 'Siapa ini?' @ {ev['start']:6.1f}s -> pencatat jawab: {name}")
        sess.label(ev["speaker_id"], name)

ok = 0
print("\n  potongan  waktu            terdeteksi  sebenarnya  skor")
for seg in sess.state()["segments"]:
    real = truth_at(seg["start"], seg["end"])
    good = seg["speaker"] == real
    ok += good
    print(f"  #{seg['id']:<3} {seg['start']:6.1f}-{seg['end']:6.1f}s   {seg['speaker']:<10}  {real:<10}  {seg['score']:.2f} {'OK' if good else 'SALAH'}")
n = len(sess.segments)
print(f"\nPertanyaan 'Siapa ini?': {asked} (ideal: 4)")
print(f"Akurasi label: {ok}/{n}")
