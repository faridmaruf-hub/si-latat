import sys, tempfile, wave
from pathlib import Path
import numpy as np

proj, synth = Path(sys.argv[1]), Path(sys.argv[2])
threshold = float(sys.argv[3]); delay = float(sys.argv[4]); tv = sys.argv[5] == "tv"
notulis = sys.argv[6] == "ya" if len(sys.argv) > 6 else True
sys.path.insert(0, str(proj))
from tukang_catat.session import Models, Session, SAMPLE_RATE as SR

names = ["Andika", "Zira", "David", "Andika", "Paul", "Zira", "David", "Andika"]
rng = np.random.default_rng(1)
parts, truth, t = [], [], 0.0
for i, n in enumerate(names, 1):
    with wave.open(str(synth / f"{i:02d}.wav")) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
    gap = 0.25  # jeda antar-giliran dibuat pendek (seperti diskusi TV yang cepat)
    parts += [np.zeros(int(gap * SR), np.float32), a]
    t += gap
    truth.append((t, t + a.size / SR, n)); t += a.size / SR
audio = np.concatenate(parts + [np.zeros(SR, np.float32)])

if tv:  # "jalur speaker TV": pita 300-3400 Hz, gema ruangan, derau
    F = np.fft.rfft(audio); f = np.fft.rfftfreq(audio.size, 1 / SR)
    F[(f < 300) | (f > 3400)] = 0
    audio = np.fft.irfft(F, audio.size).astype(np.float32)
    ir = rng.normal(size=int(0.35 * SR)) * np.exp(-np.arange(int(0.35 * SR)) / (0.06 * SR))
    ir[0] = 8.0
    audio = np.convolve(audio, ir / np.abs(ir).sum() * 3)[: audio.size].astype(np.float32)
    audio = audio / np.sqrt(np.mean(audio ** 2)) * 0.06       # volume TV wajar
    audio = (np.tanh(audio * 4) / 4).astype(np.float32)       # kompresi siaran
    audio += rng.normal(0, 0.004, audio.size).astype(np.float32)  # derau ruangan

sess = Session("uji", Path(tempfile.mkdtemp()), Models(proj / "models"), threshold=threshold)
truth_at = lambda m: next((n for a, b, n in truth if a - 0.15 <= m <= b + 0.15), "?")

# notulis menekan tombol `delay` detik setelah setiap pergantian pembicara
# realistis: notulis menekan selagi orang itu MASIH bicara (paling lambat 1 dtk sebelum selesai)
clicks = [(min(a + delay, b - 1.0), n) for i, (a, b, n) in enumerate(truth) if i == 0 or names[i - 1] != n]
import os, tukang_catat.session as TS
TS.REFINE_SEC = float(os.environ.get("REFINE", "2.0"))
known, log, ov_ids, queue = set(), [], {}, []
ci = 0
for i in range(0, audio.size, 1600):
    evs = sess.feed(audio[i:i + 1600])
    while notulis and ci < len(clicks) and sess.now >= clicks[ci][0]:
        at, n = clicks[ci]; ci += 1
        target = None if n not in known else n
        queue.append((at, n))
        evs += sess.override(target)
        known.add(n)
    for ev in [e for e in evs if e["type"] == "override"]:
        at, n = queue.pop(0)
        ov_ids[ev["speaker_id"]] = n
        real_start = [a for a, b, nn in truth if a <= at][-1]
        log.append(f"  klik '{n}' @ {at:5.1f}s -> mundur ke {ev['from']:5.1f}s "
                   f"(sebenarnya {real_start:5.1f}s, selisih {ev['from'] - real_start:+.1f}s)")
    for ev in evs:
        if ev["type"] == "new_speaker":
            sid = ev["speaker_id"]
            n = truth_at((ev["start"] + ev["end"]) / 2)
            n = ov_ids.get(sid, n)  # orang baru dari klik: namanya dari klik itu
            sess.label(sid, n); known.add(n)
for ev in sess.stop():
    pass
print("\n".join(log))
# akurasi atas SELURUH waktu bicara sebenarnya (yang tak terdeteksi = salah)
def label_at(q):
    for sg in sess.segments:
        if sg["start"] <= q < sg["end"]:
            return sess._speaker_label(sg["speaker_id"])
    return None
ok = tot = cov = 0
for a, b, n in truth:
    for q in np.arange(a + 0.2, b - 0.2, 0.1):
        l = label_at(q)
        tot += 1
        if l is not None:
            cov += 1; ok += l == n
labels = sorted({sess._speaker_label(s["speaker_id"]) for s in sess.segments})
print(f"jalur={'TV' if tv else 'langsung'} ambang={threshold} notulis={'ya' if notulis else 'tidak'} "
      f"terlambat={delay}s refine={TS.REFINE_SEC} -> label benar {ok / max(cov,1) * 100:3.0f}% (cakupan VAD {cov / tot * 100:.0f}%)  label: {labels}")
