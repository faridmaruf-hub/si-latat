"""Transkripsi setelah rapat: Whisper + giliran bicara -> transkrip berlabel.

Karena saat rapat kita sudah tahu KAPAN dan SIAPA yang bicara:
1. Bahasa tiap giliran dideteksi dengan model `tiny` (murah), sehingga rapat
   campuran Indonesia-Inggris tidak "diterjemahkan" ke satu bahasa.
2. Giliran berurutan yang berbahasa sama DIKEMAS ke satu jendela <= 28 detik,
   dipisah jeda hening buatan. Whisper selalu membayar biaya jendela 30 detik,
   jadi pengemasan ini jauh lebih cepat daripada satu panggilan per giliran.
3. Kata hasil transkripsi dikembalikan ke giliran asalnya berdasarkan posisi
   waktunya di dalam jendela; jeda hening membuat batas giliran jelas.

Kemajuan disimpan ke `transkrip-sementara.json` setiap satu jendela selesai. Bila
aplikasi ditutup atau laptop mati di tengah jalan, transkripsi berikutnya melompati
jendela yang sudah jadi. Kuncinya adalah batas waktu giliran + bahasa + model, jadi
mengganti nama pembicara tidak membuat transkripsi diulang, dan setelah koreksi hanya
jendela yang batasnya berubah yang ditranskripsi lagi.

Bisa juga dijalankan langsung dari terminal:
    python -m tukang_catat.transcribe recordings/<sesi> --model medium
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import wave
from pathlib import Path
from typing import Callable

import numpy as np

SAMPLE_RATE = 16000
OUTPUT_MD = "transkrip.md"
OUTPUT_JSON = "transkrip.json"
CHECKPOINT = "transkrip-sementara.json"
MERGE_GAP_SEC = 1.5   # potongan berurutan dari orang yang sama digabung
MAX_TURN_SEC = 28.0   # sedikit di bawah jendela 30 detik Whisper
PAD_SEC = 0.15        # sedikit audio di kiri-kanan tiap giliran
SEP_SEC = 0.8         # jeda hening buatan antar-giliran di dalam satu jendela
LANG_MODEL = "tiny"
# Bahasa selain bahasa utama rekaman hanya dipakai bila deteksinya yakin. Uji siaran
# YouTube (audio pelan): 43 giliran terdeteksi Sinhala, Tamil, Spanyol, dll. dengan
# keyakinan < 0,8 dan Whisper lalu menulis teks dalam bahasa itu; tidak satu pun
# deteksi "bukan Indonesia" yang keyakinannya >= 0,8.
LANG_MIN_PROB = 0.8
SILENT_DB = -60.0     # giliran lebih senyap dari ini dilewati (Whisper mengarang teks)


def fmt_time(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def load_wav(path: Path) -> np.ndarray:
    """Baca WAV 16 kHz mono hasil rekaman sebagai float32. Dengan membacanya
    sendiri, kita tidak bergantung pada pembaca audio bawaan faster-whisper (PyAV)."""
    with wave.open(str(path)) as w:
        if w.getframerate() != SAMPLE_RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError("audio.wav harus 16 kHz, mono, 16-bit")
        data = w.readframes(w.getnframes())
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


def pick_device() -> tuple[str, str]:
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:  # noqa: BLE001
        pass
    return "cpu", "int8"


def group_turns(segments: list[dict]) -> list[dict]:
    """Gabungkan potongan VAD berurutan dari pembicara yang sama menjadi giliran."""
    turns: list[dict] = []
    for s in sorted(segments, key=lambda s: s["start"]):
        last = turns[-1] if turns else None
        if (last and last["speaker"] == s["speaker"]
                and s["start"] - last["end"] <= MERGE_GAP_SEC
                and s["end"] - last["start"] <= MAX_TURN_SEC):
            last["end"] = s["end"]
        else:
            turns.append({"speaker": s["speaker"], "start": s["start"], "end": s["end"]})
    return turns


def _level_db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)) if x.size else -240.0


def resolve_languages(turns: list[dict], detected: list[tuple[str, float]],
                      min_prob: float = LANG_MIN_PROB) -> list[str]:
    """Bahasa akhir tiap giliran. Bahasa utama = bahasa dengan total durasi terbesar;
    giliran berbahasa lain tetap pada bahasanya hanya bila deteksinya yakin."""
    total: dict[str, float] = {}
    for t, (lang, _) in zip(turns, detected):
        total[lang] = total.get(lang, 0.0) + t["end"] - t["start"]
    main = max(total, key=total.get) if total else "id"
    return [lang if lang == main or prob >= min_prob else main for lang, prob in detected]


def _clip(audio: np.ndarray, turn: dict) -> np.ndarray:
    a = max(0, int((turn["start"] - PAD_SEC) * SAMPLE_RATE))
    b = min(audio.size, int((turn["end"] + PAD_SEC) * SAMPLE_RATE))
    return audio[a:b]


def pack_windows(turns: list[dict], clips: list[np.ndarray],
                 max_sec: float = MAX_TURN_SEC) -> list[dict]:
    """Kemas giliran berurutan yang berbahasa sama ke jendela <= max_sec.

    Setiap jendela berisi audio gabungan dan fungsi `locate(detik)` yang
    mengembalikan indeks giliran pemilik detik tersebut di dalam jendela."""
    sep = np.zeros(int(SEP_SEC * SAMPLE_RATE), dtype=np.float32)
    groups: list[list[int]] = []
    for i, (t, c) in enumerate(zip(turns, clips)):
        if groups:
            g = groups[-1]
            used = sum(clips[j].size for j in g) + sep.size * len(g)
            if (turns[g[-1]]["language"] == t["language"]
                    and (used + c.size) / SAMPLE_RATE <= max_sec):
                g.append(i)
                continue
        groups.append([i])

    windows = []
    for g in groups:
        parts, spans, pos = [], [], 0
        for k, j in enumerate(g):
            if k:
                parts.append(sep)
                pos += sep.size
            parts.append(clips[j])
            spans.append((pos / SAMPLE_RATE, (pos + clips[j].size) / SAMPLE_RATE, j))
            pos += clips[j].size

        def locate(sec: float, spans=spans) -> int:
            # giliran yang memuat detik ini, atau yang terdekat (di dalam jeda)
            return min(spans, key=lambda s: 0 if s[0] <= sec <= s[1]
                       else min(abs(sec - s[0]), abs(sec - s[1])))[2]

        windows.append({"audio": np.concatenate(parts), "language": turns[g[0]]["language"],
                        "locate": locate, "turns": g})
    return windows


def turn_key(turn: dict) -> str:
    return f"{turn['start']:.2f}-{turn['end']:.2f}"


def window_key(win: dict, turns: list[dict], model: str) -> str:
    """Jendela yang sama persis (giliran, bahasa, model) = hasil yang sama."""
    return f"{model}|{win['language']}|" + ",".join(turn_key(turns[j]) for j in win["turns"])


class Checkpoint:
    """Hasil sementara di disk: bahasa per giliran dan teks per jendela."""

    def __init__(self, path: Path):
        self.path = path
        data = {}
        if path.exists():
            with contextlib.suppress(OSError, ValueError):
                data = json.loads(path.read_text(encoding="utf-8"))
        self.languages: dict[str, list] = data.get("bahasa", {})
        self.windows: dict[str, list[str]] = data.get("jendela", {})
        self.model: str = data.get("model", "")
        self.progress: float = float(data.get("kemajuan", 0.0))

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"model": self.model, "kemajuan": round(self.progress, 3),
                                   "bahasa": self.languages, "jendela": self.windows},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)


def read_checkpoint(session_dir: Path) -> dict | None:
    """Ringkasan transkripsi yang terhenti (untuk tombol "Lanjutkan"), atau None."""
    path = session_dir / CHECKPOINT
    if not path.exists():
        return None
    cp = Checkpoint(path)
    return {"model": cp.model, "progress": cp.progress} if cp.windows and cp.progress < 1 else None


@contextlib.contextmanager
def keep_awake():
    """Cegah Windows tidur karena tidak ada aktivitas selama transkripsi berjalan.
    Menutup layar laptop tetap menidurkannya; untuk itu ada checkpoint."""
    if sys.platform != "win32":
        yield
        return
    import ctypes
    es_continuous, es_system_required = 0x80000000, 0x00000001
    kernel = ctypes.windll.kernel32
    kernel.SetThreadExecutionState(es_continuous | es_system_required)
    try:
        yield
    finally:
        kernel.SetThreadExecutionState(es_continuous)


def render_markdown(session: dict, turns: list[dict], model: str, duration: float) -> str:
    speakers = sorted({t["speaker"] for t in turns if t["speaker"] != "?"})
    src = session.get("source") or {}
    lines = [f"# Transkrip: {session.get('title', 'Rapat')}", ""]
    if src.get("type") == "youtube":
        lines.append(f"- Sumber: YouTube, \"{src.get('title', '')}\""
                     + (f" ({src['channel']})" if src.get("channel") else ""))
        lines.append(f"- Link: {src.get('url', '-')}")
        d = src.get("upload_date") or ""
        if len(d) == 8:
            lines.append(f"- Tanggal unggah: {d[:4]}-{d[4:6]}-{d[6:]}")
    elif src.get("type") == "file":
        lines.append(f"- Sumber: berkas `{src.get('name', '-')}`")
    else:
        if src.get("type") == "tab":
            lines.append("- Sumber: audio siaran / tab browser (direkam langsung)")
        lines.append(f"- Tanggal: {session.get('started_at', '-').replace('T', ' ')}")
    lines += [
        f"- Durasi: {fmt_time(duration)}",
        f"- Pembicara: {', '.join(speakers) or '-'}",
    ]
    if session.get("participants"):
        lines.append(f"- Daftar peserta: {', '.join(session['participants'])}")
    lines += [
        f"- Dibuat oleh: Si Latat (Whisper `{model}`)",
        "- Catatan: label `?` berarti pembicara tidak dapat dipastikan.",
        "",
        "---",
        "",
    ]
    # Giliran berurutan dari orang yang sama ditampilkan sebagai satu paragraf.
    prev = None
    for t in turns:
        if prev and prev["speaker"] == t["speaker"]:
            lines[-2] += " " + t["text"]
        else:
            lines.append(f"**[{fmt_time(t['start'])}] {t['speaker']}:** {t['text']}")
            lines.append("")
        prev = t
    return "\n".join(lines)


def transcribe_session(
    session_dir: Path,
    model_size: str = "large-v3-turbo",
    language: str | None = "id",
    progress: Callable[[float, str], None] = lambda p, msg: None,
) -> Path:
    with keep_awake():
        return _transcribe(session_dir, model_size, language, progress)


def _transcribe(session_dir: Path, model_size: str, language: str | None,
                progress: Callable[[float, str], None]) -> Path:
    from faster_whisper import WhisperModel

    cp = Checkpoint(session_dir / CHECKPOINT)
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    audio = load_wav(session_dir / "audio.wav")
    duration = audio.size / SAMPLE_RATE
    turns = group_turns(session.get("segments", []))
    total = sum(t["end"] - t["start"] for t in turns) or 1.0

    device, compute_type = pick_device()
    # Giliran yang praktis hening (mis. siaran putus) tidak ditranskripsi.
    keep = [i for i, t in enumerate(turns) if _level_db(_clip(audio, t)) > SILENT_DB]
    turns = [turns[i] for i in keep]
    clips = [_clip(audio, t) for t in turns]

    # 1. Bahasa per giliran
    if language:
        for t in turns:
            t["language"] = language
    else:
        progress(0.0, "Mendeteksi bahasa tiap giliran...")
        detector = None
        detected = []
        for i, (t, c) in enumerate(zip(turns, clips), 1):
            known = cp.languages.get(turn_key(t))
            if known:
                detected.append((known[0], float(known[1])))
                continue
            if detector is None:
                detector = WhisperModel(LANG_MODEL, device=device, compute_type=compute_type)
            lang, prob, _ = detector.detect_language(c)
            detected.append((lang, prob))
            cp.languages[turn_key(t)] = [lang, round(float(prob), 3)]
            if i % 25 == 0:
                cp.save()
            progress(0.1 * i / len(turns), f"Mendeteksi bahasa {i}/{len(turns)}")
        del detector
        cp.save()
        for t, lang in zip(turns, resolve_languages(turns, detected)):
            t["language"] = lang

    # 2-3. Kemas, transkripsi, kembalikan kata ke gilirannya
    windows = pack_windows(turns, clips)
    for t in turns:
        t["text"] = ""
    keys = [window_key(w, turns, model_size) for w in windows]
    done = sum(k in cp.windows for k in keys)
    cp.model = model_size
    cp.progress = 0.1 + 0.89 * done / max(1, len(windows))   # < 1: "terhenti" bila putus di sini
    cp.save()
    model = None
    for w_i, (win, key) in enumerate(zip(windows, keys), 1):
        cached = cp.windows.get(key)
        if cached is not None and len(cached) == len(win["turns"]):
            for j, text in zip(win["turns"], cached):
                turns[j]["text"] += text
            continue
        if model is None:
            note = f" Melanjutkan: {done} dari {len(windows)} bagian sudah selesai sebelumnya." \
                if done else " Pertama kali: model diunduh dulu..."
            progress(0.1 + 0.89 * done / len(windows), f"Memuat model {model_size} ({device}).{note}")
            model = WhisperModel(model_size, device=device, compute_type=compute_type)
        before = {j: turns[j]["text"] for j in win["turns"]}
        segs, _ = model.transcribe(
            win["audio"],
            language=win["language"],
            beam_size=5,
            word_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=False,  # sudah dipotong oleh VAD saat rapat
        )
        words = [w for s in segs for w in (s.words or [])]
        for w in words:
            idx = win["locate"]((w.start + w.end) / 2)
            turns[idx]["text"] += w.word
        cp.windows[key] = [turns[j]["text"][len(before[j]):] for j in win["turns"]]
        cp.progress = 0.1 + 0.89 * w_i / len(windows)
        cp.save()
        progress(cp.progress, f"Mentranskripsi bagian {w_i}/{len(windows)}")

    # Selesai: buang hasil jendela lama (sebelum koreksi) agar berkasnya tidak terus membesar.
    cp.windows = {k: cp.windows[k] for k in keys if k in cp.windows}
    cp.progress = 1.0
    cp.save()
    for t in turns:
        t["text"] = t["text"].strip()
    turns = [t for t in turns if t["text"]]
    md = render_markdown(session, turns, model_size, duration)
    out = session_dir / OUTPUT_MD
    out.write_text(md, encoding="utf-8")
    (session_dir / OUTPUT_JSON).write_text(
        json.dumps({"title": session.get("title"), "started_at": session.get("started_at"),
                    "model": model_size, "turns": turns}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    progress(1.0, "Selesai")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Transkripsi sesi Si Latat")
    ap.add_argument("session_dir", type=Path)
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--language", default="auto", help="kode bahasa, atau 'auto'")
    ap.add_argument("--progress-json", action="store_true",
                    help="kemajuan sebagai baris JSON (dipakai antrean transkripsi di server)")
    args = ap.parse_args()
    lang = None if args.language == "auto" else args.language

    def progress(p: float, msg: str) -> None:
        if args.progress_json:
            print(json.dumps({"p": round(p, 4), "m": msg}, ensure_ascii=False), flush=True)
        else:
            print(f"[{p:5.0%}] {msg}")

    out = transcribe_session(args.session_dir, args.model, lang, progress=progress)
    if not args.progress_json:
        print(f"Transkrip tersimpan: {out}")


if __name__ == "__main__":
    main()
