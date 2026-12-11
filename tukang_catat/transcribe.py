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
import time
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
# Transkripsi sambil merekam (follow_session): sebuah potongan dianggap final, dan boleh
# ditranskripsi, bila sudah lewat FINAL_SEGMEN potongan baru ATAU FINAL_DETIK detik (usul
# pemilik: setelah sekian potongan, notulis hampir pasti tidak lagi meng-override), dan selalu
# minimal FINAL_MIN_DETIK detik: lebih jauh dari jangkauan "mundur" override (20 dtk + 2 dtk dengar).
# Waktu dibutuhkan karena sambutan 15 menit = beberapa potongan saja; jumlah potongan karena
# tanya-jawab cepat bisa 10 potongan dalam 30 detik.
FINAL_SEGMEN = 10
FINAL_DETIK = 120.0
FINAL_MIN_DETIK = 25.0
IKUTI_SELANG = 15.0   # detik antar-pemeriksaan selama rekaman
IKUTI_BASI = 120.0    # session.json tak diperbarui selama ini = server mati: berhenti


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


class WavAudio:
    """Potongan audio.wav dibaca seperlunya, tanpa memuat seluruh rekaman (2 jam = ±460 MB
    float32, berat untuk laptop lemah). Aman dibuka saat rekaman masih ditulis: panjangnya
    diambil dari kepala berkas saat dibuka (modul wave memperbaruinya di setiap penulisan)."""

    def __init__(self, path: Path):
        self._w = wave.open(str(path))
        if (self._w.getframerate() != SAMPLE_RATE or self._w.getnchannels() != 1
                or self._w.getsampwidth() != 2):
            self._w.close()
            raise ValueError("audio.wav harus 16 kHz, mono, 16-bit")
        self.size = self._w.getnframes()

    def get(self, a: int, b: int) -> np.ndarray:
        self._w.setpos(a)
        data = self._w.readframes(max(0, b - a))
        return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0

    def close(self) -> None:
        self._w.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _bounds(size: int, turn: dict) -> tuple[int, int]:
    a = max(0, int((turn["start"] - PAD_SEC) * SAMPLE_RATE))
    b = min(size, int((turn["end"] + PAD_SEC) * SAMPLE_RATE))
    return a, max(a, b)


def _clip(audio, turn: dict) -> np.ndarray:
    a, b = _bounds(audio.size, turn)
    return audio[a:b] if isinstance(audio, np.ndarray) else audio.get(a, b)


def plan_windows(turns: list[dict], sizes: list[int], max_sec: float = MAX_TURN_SEC) -> list[list[int]]:
    """Kelompokkan giliran berurutan yang berbahasa sama ke jendela <= max_sec (rakus dari awal).
    Kelompok ke-k hanya bergantung pada giliran sampai giliran sesudahnya, jadi perencanaan
    atas sebagian awal rekaman sama dengan perencanaan atas rekaman utuh, kecuali kelompok
    terakhirnya (yang mungkin masih bertambah)."""
    sep = int(SEP_SEC * SAMPLE_RATE)
    groups: list[list[int]] = []
    for i, t in enumerate(turns):
        if groups:
            g = groups[-1]
            used = sum(sizes[j] for j in g) + sep * len(g)
            if turns[g[-1]]["language"] == t["language"] and (used + sizes[i]) / SAMPLE_RATE <= max_sec:
                g.append(i)
                continue
        groups.append([i])
    return groups


def build_window(turns: list[dict], g: list[int], clip) -> dict:
    """Audio gabungan satu jendela + `locate(detik)` -> indeks giliran pemilik detik itu."""
    sep = np.zeros(int(SEP_SEC * SAMPLE_RATE), dtype=np.float32)
    parts, spans, pos = [], [], 0
    for k, j in enumerate(g):
        c = clip(j)
        if k:
            parts.append(sep)
            pos += sep.size
        parts.append(c)
        spans.append((pos / SAMPLE_RATE, (pos + c.size) / SAMPLE_RATE, j))
        pos += c.size

    def locate(sec: float) -> int:
        # giliran yang memuat detik ini, atau yang terdekat (di dalam jeda)
        return min(spans, key=lambda s: 0 if s[0] <= sec <= s[1]
                   else min(abs(sec - s[0]), abs(sec - s[1])))[2]

    return {"audio": np.concatenate(parts), "language": turns[g[0]]["language"],
            "locate": locate, "turns": g}


def pack_windows(turns: list[dict], clips: list[np.ndarray],
                 max_sec: float = MAX_TURN_SEC) -> list[dict]:
    """Kemas giliran (audio sudah dipotong) ke jendela; lihat plan_windows & build_window."""
    groups = plan_windows(turns, [c.size for c in clips], max_sec)
    return [build_window(turns, g, lambda j: clips[j]) for g in groups]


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
        self.levels: dict[str, float] = data.get("level", {})
        self.windows: dict[str, list[str]] = data.get("jendela", {})
        self.model: str = data.get("model", "")
        self.progress: float = float(data.get("kemajuan", 0.0))

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"model": self.model, "kemajuan": round(self.progress, 3),
                                   "bahasa": self.languages, "level": self.levels,
                                   "jendela": self.windows},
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


class _Lazy:
    """Model Whisper dimuat saat pertama dibutuhkan, lalu dipakai ulang."""

    def __init__(self, make):
        self._make, self.obj = make, None

    def __call__(self):
        if self.obj is None:
            self.obj = self._make()
        return self.obj


def final_cutoff(segments: list[dict], now: float) -> float | None:
    """Batas waktu potongan-potongan yang sudah final (lihat FINAL_*), atau None."""
    segs = sorted(segments, key=lambda s: s["start"])
    best = None
    for i, s in enumerate(segs):
        age = now - s["end"]
        if age >= FINAL_MIN_DETIK and (len(segs) - 1 - i >= FINAL_SEGMEN or age >= FINAL_DETIK):
            best = max(best or 0.0, s["end"])
    return best


def _prepare_turns(segments: list[dict], audio, cp: Checkpoint, language: str | None, detector,
                   progress, cutoff: float | None = None) -> list[dict]:
    """Giliran yang akan ditranskripsi, lengkap dengan bahasanya. Dengan `cutoff` (mode
    ikuti rekaman): hanya giliran yang selesai sebelum batas itu, tanpa giliran terakhirnya
    (potongan berikut dari orang yang sama masih bisa menyambungnya)."""
    turns = group_turns(segments)
    if cutoff is not None:
        turns = [t for t in turns if t["end"] <= cutoff][:-1]
    # Giliran yang praktis hening (mis. siaran putus) tidak ditranskripsi.
    keep = []
    for t in turns:
        k = turn_key(t)
        if k not in cp.levels:
            cp.levels[k] = round(_level_db(_clip(audio, t)), 1)
        if cp.levels[k] > SILENT_DB:
            keep.append(t)
    turns = keep

    if language:
        for t in turns:
            t["language"] = language
        return turns
    progress(0.0, "Mendeteksi bahasa tiap giliran...")
    detected = []
    for i, t in enumerate(turns, 1):
        known = cp.languages.get(turn_key(t))
        if known:
            detected.append((known[0], float(known[1])))
            continue
        lang, prob, _ = detector().detect_language(_clip(audio, t))
        detected.append((lang, prob))
        cp.languages[turn_key(t)] = [lang, round(float(prob), 3)]
        if i % 25 == 0:
            cp.save()
        progress(0.1 * i / len(turns), f"Mendeteksi bahasa {i}/{len(turns)}")
    cp.save()
    for t, lang in zip(turns, resolve_languages(turns, detected)):
        t["language"] = lang
    return turns


def _run_windows(turns: list[dict], groups: list[list[int]], audio, cp: Checkpoint,
                 model_size: str, model, progress, on_load=lambda: None) -> int:
    """Transkripsi setiap jendela yang belum ada di checkpoint; teks dimasukkan ke giliran.
    -> jumlah jendela yang benar-benar ditranskripsi."""
    for t in turns:
        t.setdefault("text", "")
    keys = [window_key({"language": turns[g[0]]["language"], "turns": g}, turns, model_size)
            for g in groups]
    new = 0
    for w_i, (g, key) in enumerate(zip(groups, keys), 1):
        cached = cp.windows.get(key)
        if cached is not None and len(cached) == len(g):
            for j, text in zip(g, cached):
                turns[j]["text"] += text
            continue
        if model.obj is None:
            on_load()
        win = build_window(turns, g, lambda j: _clip(audio, turns[j]))
        before = {j: turns[j]["text"] for j in g}
        segs, _ = model().transcribe(
            win["audio"],
            language=win["language"],
            beam_size=5,
            word_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=False,  # sudah dipotong oleh VAD saat rapat
        )
        for w in (w for s in segs for w in (s.words or [])):
            turns[win["locate"]((w.start + w.end) / 2)]["text"] += w.word
        cp.windows[key] = [turns[j]["text"][len(before[j]):] for j in g]
        new += 1
        progress(w_i / len(groups), f"Mentranskripsi bagian {w_i}/{len(groups)}")
    return new


def _models(model_size: str):
    from faster_whisper import WhisperModel

    device, compute_type = pick_device()
    return (device,
            _Lazy(lambda: WhisperModel(LANG_MODEL, device=device, compute_type=compute_type)),
            _Lazy(lambda: WhisperModel(model_size, device=device, compute_type=compute_type)))


def _transcribe(session_dir: Path, model_size: str, language: str | None,
                progress: Callable[[float, str], None]) -> Path:
    cp = Checkpoint(session_dir / CHECKPOINT)
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    device, detector, model = _models(model_size)
    with WavAudio(session_dir / "audio.wav") as audio:
        duration = audio.size / SAMPLE_RATE
        turns = _prepare_turns(session.get("segments", []), audio, cp, language, detector, progress)
        detector.obj = None   # lepaskan model deteksi bahasa sebelum memuat model besar
        groups = plan_windows(turns, [b - a for a, b in (_bounds(audio.size, t) for t in turns)])
        keys = [window_key({"language": turns[g[0]]["language"], "turns": g}, turns, model_size)
                for g in groups]
        done = sum(k in cp.windows for k in keys)
        cp.model = model_size
        cp.progress = 0.1 + 0.89 * done / max(1, len(groups))   # < 1: "terhenti" bila putus di sini
        cp.save()

        def on_load() -> None:
            note = (f" Melanjutkan: {done} dari {len(groups)} bagian sudah selesai sebelumnya."
                    if done else " Pertama kali: model diunduh dulu...")
            progress(cp.progress, f"Memuat model {model_size} ({device}).{note}")

        def step(p: float, msg: str) -> None:
            cp.progress = 0.1 + 0.89 * p
            cp.save()
            progress(cp.progress, msg)

        _run_windows(turns, groups, audio, cp, model_size, model, step, on_load)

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


def follow_session(session_dir: Path, model_size: str, language: str | None,
                   progress: Callable[[float, str], None] = lambda p, msg: None,
                   selang: float = IKUTI_SELANG, basi: float = IKUTI_BASI) -> int:
    """Transkripsi sambil merekam: setiap `selang` detik, jendela yang seluruh gilirannya sudah
    final ditranskripsi ke checkpoint (model tetap termuat). Berhenti saat rekaman dihentikan.
    Transkripsi biasa sesudahnya memakai ulang semua jendela itu. -> jumlah jendela."""
    cp = Checkpoint(session_dir / CHECKPOINT)
    _, detector, model = _models(model_size)
    total = 0
    with keep_awake():
        while True:
            meta_path = session_dir / "session.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            now = float(meta.get("duration", 0.0))
            cutoff = final_cutoff(meta.get("segments", []), now)
            if cutoff:
                with WavAudio(session_dir / "audio.wav") as audio:
                    turns = _prepare_turns(meta["segments"], audio, cp, language, detector,
                                           lambda p, m: None, cutoff)
                    sizes = [b - a for a, b in (_bounds(audio.size, t) for t in turns)]
                    groups = plan_windows(turns, sizes)[:-1]   # jendela terakhir bisa bertambah
                    cp.model = model_size
                    # Simpan tiap jendela: bila dihentikan (transkripsi biasa diminta), tak ada yang hilang.
                    n = _run_windows(turns, groups, audio, cp, model_size, model,
                                     lambda p, m: cp.save())
                total += n
                # Kemajuan = bagian rekaman yang sudah tercakup, terhadap panjang rekaman saat ini.
                covered = turns[groups[-1][-1]]["end"] if groups else 0.0
                cp.progress = min(0.99, 0.1 + 0.89 * covered / max(now, 1.0))
                cp.save()
                if n:
                    progress(cp.progress, f"Selama rekaman: {total} bagian sudah ditranskripsi "
                                          f"(sampai {fmt_time(covered)}).")
            if not meta.get("recording"):
                return total
            if time.time() - meta_path.stat().st_mtime > basi:
                return total   # server tidak lagi menyimpan sesi ini: jangan menunggu selamanya
            time.sleep(selang)


def main() -> None:
    ap = argparse.ArgumentParser(description="Transkripsi sesi Si Latat")
    ap.add_argument("session_dir", type=Path)
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--language", default="auto", help="kode bahasa, atau 'auto'")
    ap.add_argument("--ikuti", action="store_true",
                    help="transkripsi sambil merekam: ikuti sesi sampai rekaman dihentikan")
    ap.add_argument("--progress-json", action="store_true",
                    help="kemajuan sebagai baris JSON (dipakai antrean transkripsi di server)")
    args = ap.parse_args()
    lang = None if args.language == "auto" else args.language

    def progress(p: float, msg: str) -> None:
        if args.progress_json:
            print(json.dumps({"p": round(p, 4), "m": msg}, ensure_ascii=False), flush=True)
        else:
            print(f"[{p:5.0%}] {msg}")

    if args.ikuti:
        follow_session(args.session_dir, args.model, lang, progress)
        return
    out = transcribe_session(args.session_dir, args.model, lang, progress=progress)
    if not args.progress_json:
        print(f"Transkrip tersimpan: {out}")


if __name__ == "__main__":
    main()
