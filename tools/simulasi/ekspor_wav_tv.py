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



import wave, json
lead = np.zeros(int(1.0*SR), np.float32)  # 1 dtk hening di awal (browser butuh waktu memulai)
out = np.concatenate([lead, audio, np.zeros(SR*3, np.float32)])
with wave.open(str(synth/"rapat_tv.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(out,-1,1)*32767).astype("<i2").tobytes())
json.dump([(a+1.0, b+1.0, n) for a,b,n in truth], open(synth/"rapat_tv.json","w"))
print("durasi", out.size/SR)

