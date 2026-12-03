"""Sesi dari rekaman yang sudah jadi (file atau YouTube).

Bedanya dengan rekam langsung:
- Audio sudah utuh, jadi deteksi pembicara dijalankan sekali untuk seluruh file
  (lebih cepat dari real-time), lalu notulis memperbaikinya di pratinjau.
- Koreksi dihitung dari **posisi playhead**, bukan "sekarang". Tidak perlu jeda
  dengar 2 dtk: audio sesudah playhead sudah tersedia.
- Koreksi hanya memindahkan **giliran yang sedang diputar** (sampai mesin
  mendengar orang lain atau ada jeda panjang), tidak seluruh sisa file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from .impor import PEAK_HOP, compute_peaks, read_wav_int16
from .session import CLIP_MAX_SEC, REFINE_SEC, SAMPLE_RATE, VAD_WINDOW, Models, Session

ANALYZE_CHUNK_SEC = 30.0
TURN_GAP_SEC = 3.0   # jeda lebih panjang dari ini = giliran dianggap selesai


class FullAudio:
    """Pengganti AudioRing untuk mode file: seluruh rekaman bisa dialamatkan."""

    start_sec = 0.0

    def __init__(self, path: Path):
        self.data = read_wav_int16(path)

    @property
    def duration(self) -> float:
        return self.data.size / SAMPLE_RATE

    def get(self, t0: float, t1: float) -> np.ndarray:
        a = max(0, int(t0 * SAMPLE_RATE))
        b = max(a, min(self.data.size, int(t1 * SAMPLE_RATE)))
        return self.data[a:b].astype(np.float32) / 32768.0


class FileSession(Session):
    def __init__(self, sid: str, root: Path, models: Models, title: str = "",
                 participants: list[str] | None = None, threshold: float = 0.5,
                 source: dict | None = None, info: dict | None = None,
                 roles: dict[str, dict] | None = None):
        super().__init__(sid, root, models, title, participants, threshold, live=False,
                         info=info, roles=roles)
        self.source = source or {}
        self.analyzed = False
        self._clicks: list[float] = []

    @property
    def wav_path(self) -> Path:
        return self.dir / "audio.wav"

    # --------------------------------------------------------------- analisis
    def analyze(self, progress: Callable[[float, str], None] = lambda p, m: None) -> None:
        """VAD + sidik suara untuk seluruh file, memakai logika yang sama dengan
        rekam langsung (potongan diproses berurutan), lalu satu putaran
        pencocokan ulang dengan sidik suara akhir."""
        self.ring = FullAudio(self.wav_path)
        total = self.ring.data.size
        self.total_samples = total
        chunk = int(ANALYZE_CHUNK_SEC * SAMPLE_RATE)
        for pos in range(0, total, chunk):
            x = self.ring.get(pos / SAMPLE_RATE, (pos + chunk) / SAMPLE_RATE)
            n_full = (x.size // VAD_WINDOW) * VAD_WINDOW
            for i in range(0, n_full, VAD_WINDOW):
                self.vad.accept_waveform(x[i:i + VAD_WINDOW])
            if n_full < x.size:  # sisa di ujung file
                self.vad.accept_waveform(np.pad(x[n_full:], (0, VAD_WINDOW - (x.size - n_full))))
            self._drain()
            progress(min(pos + chunk, total) / total * 0.95,
                     f"Mengenali pembicara... {_mmss(min(pos + chunk, total) / SAMPLE_RATE)}"
                     f" / {_mmss(total / SAMPLE_RATE)}")
        self.vad.flush()
        self._drain()
        progress(0.96, "Mencocokkan ulang dengan sidik suara akhir...")
        self._rematch()
        progress(0.98, "Menyiapkan gambar gelombang...")
        (self.dir / "peaks.bin").write_bytes(compute_peaks(self.wav_path))
        self._save_clips()
        self.analyzed = True
        self.save()
        progress(1.0, "Selesai")

    def _rematch(self) -> None:
        """Potongan awal dikenali saat sidik suara masih 'muda'. Setelah seluruh
        file didengar, cocokkan ulang setiap potongan dengan sidik suara akhir."""
        th = self.tracker.threshold
        for seg in self.segments:
            if seg["manual"]:
                continue
            best, score = self.tracker.best_match(self._embs[seg["id"]][0])
            if best is not None and score >= th:
                seg["speaker_id"], seg["score"] = best, round(score, 3)
                self._unresolved.discard(seg["id"])
        self._rebuild_all()

    def _save_clips(self) -> None:
        """Contoh suara tiap pembicara: potongan terpanjang miliknya (lebih jelas
        daripada potongan pertama yang kebetulan terdeteksi)."""
        best: dict[int, dict] = {}
        for s in self.segments:
            sid = s["speaker_id"]
            if sid is not None and (sid not in best or
                                    s["end"] - s["start"] > best[sid]["end"] - best[sid]["start"]):
                best[sid] = s
        for sid, s in best.items():
            self.clips[sid] = self.ring.get(s["start"], min(s["end"], s["start"] + CLIP_MAX_SEC))

    # -------------------------------------------------- koreksi dari playhead
    def override(self, target, t: float | None = None) -> list[dict]:  # type: ignore[override]
        """Notulis menekan channel saat pemutaran: "yang bicara di posisi
        playhead `t` adalah orang ini"."""
        if not self.analyzed or t is None:
            return []
        t = min(max(float(t), 0.0), self.ring.duration)
        if isinstance(target, int) and target not in self.tracker.speakers:
            return []
        if isinstance(target, str):
            self._remember_participant(target)
            target = self.tracker.ensure_named(target)

        self._save_undo()
        is_new = target is None
        tid = self.tracker.new_speaker() if is_new else target
        run = self._run_at(t)
        if run:
            old_spk = run[0]["speaker_id"]
            # Mundur hanya di dalam giliran ini (mesin mungkin menggabungkan dua
            # orang dalam satu giliran) dan tidak melewati koreksi sebelumnya.
            earlier = [c for c in self._clicks if c < t - 0.5]
            self._last_click_t = max(max(earlier, default=-1e9), run[0]["start"] - 1.0)
            change_t = self.find_change_point(t, min(t + REFINE_SEC, self.ring.duration))
            change_t = max(change_t, run[0]["start"])
            until = self._forward_end(run, t, change_t, old_spk)
        else:  # playhead di jeda: tidak ada yang bisa dipindahkan
            change_t, until = t, t
        moved_sec, moved_n = self._move_since(change_t, tid, until)
        self._clicks.append(t)
        self._rebuild_all(keep={tid})

        events = []
        if is_new:
            self.clips[tid] = self.ring.get(change_t, min(until, change_t + CLIP_MAX_SEC))
            events.append({"type": "new_speaker", "speaker_id": tid,
                           "start": round(change_t, 2), "end": round(until, 2)})
        events.append(self.state())
        events.append({"type": "override", "speaker_id": tid,
                       "label": self.tracker.speakers[tid].label,
                       "from": round(change_t, 2), "until": round(until, 2),
                       "moved_sec": round(moved_sec, 1), "segments": moved_n})
        self.save()
        return events

    def _run_at(self, t: float) -> list[dict]:
        """Giliran di posisi `t`: potongan berurutan berlabel sama tanpa jeda
        panjang. Jika playhead baru saja lewat ujung potongan (jeda pendek),
        giliran sebelumnya yang dimaksud."""
        segs = self.segments
        idx = next((i for i, s in enumerate(segs) if s["end"] > t), len(segs))
        if idx < len(segs) and segs[idx]["start"] <= t:
            pass  # playhead di dalam potongan
        elif idx > 0 and t - segs[idx - 1]["end"] <= TURN_GAP_SEC:
            idx -= 1
        elif idx < len(segs) and segs[idx]["start"] - t <= 1.0:
            pass  # sesaat sebelum potongan berikutnya mulai
        else:
            return []
        spk = segs[idx]["speaker_id"]
        lo = hi = idx
        while (lo > 0 and segs[lo - 1]["speaker_id"] == spk
               and segs[lo]["start"] - segs[lo - 1]["end"] <= TURN_GAP_SEC):
            lo -= 1
        while (hi + 1 < len(segs) and segs[hi + 1]["speaker_id"] == spk
               and segs[hi + 1]["start"] - segs[hi]["end"] <= TURN_GAP_SEC):
            hi += 1
        return segs[lo:hi + 1]

    def _forward_end(self, run: list[dict], t: float, change_t: float, old_spk) -> float:
        """Sampai mana koreksi berlaku ke depan. Potongan berikutnya dalam giliran
        ikut dipindahkan selama suaranya lebih mirip suara di playhead daripada
        sidik suara lama (dihitung dari potongan di luar giliran ini)."""
        here = [s for s in run if s["start"] <= max(t, change_t) + 0.05]
        end = max(here[-1]["end"] if here else t, t + 0.05)
        later = [s for s in run if s["start"] >= end - 0.05]
        if not later:
            return end
        run_ids = {s["id"] for s in run}
        outside = [self._embs[s["id"]] for s in self.segments
                   if s["speaker_id"] == old_spk and s["id"] not in run_ids]
        outside = [e * w for e, w in outside if w > 0]
        if old_spk is None or not outside:
            return later[-1]["end"]
        old_c = np.sum(outside, axis=0)
        old_c /= np.linalg.norm(old_c)
        cur = self.models.embed(self.ring.get(change_t, end))
        for s in later:
            e = self._embs[s["id"]][0]
            if float(np.dot(e, cur)) < float(np.dot(e, old_c)):
                break
            end = s["end"]
        return end

    def undo(self) -> list[dict]:
        if self._undo and self._clicks:
            self._clicks.pop()
        return super().undo()


def _mmss(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


__all__ = ["FileSession", "FullAudio", "PEAK_HOP"]
