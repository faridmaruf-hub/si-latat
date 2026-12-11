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

import json
from pathlib import Path
from typing import Callable

import numpy as np

from .impor import PEAK_HOP, compute_peaks, read_wav_int16
from .session import (CLIP_MAX_SEC, EMBS_FILE, REFINE_SEC, SAMPLE_RATE, VAD_WINDOW, Models,
                      Session)
from .speakers import Speaker

Progress = Callable[[float, str], None]

ANALYZE_CHUNK_SEC = 30.0
TURN_GAP_SEC = 3.0   # jeda lebih panjang dari ini = giliran dianggap selesai
# Pengelompokan ulang seluruh file (lihat _recluster). Ambangnya di ruang sidik suara
# yang sudah dinormalisasi jalur, jadi skalanya lain: ambang kepekaan - selisih ini.
RECLUSTER_OFFSET = 0.35
RECLUSTER_MIN_SEC = 1.5   # potongan lebih pendek tidak ikut membentuk kelompok
# Kelompok yang sidik suara aslinya semirip ini = orang yang sama. Uji siaran KKN:
# 0,80 menyatukan tiga orang berbeda; 0,91 memecah sambutan satu orang jadi 7; 0,88 seimbang.
# Lebih baik kelebihan label (notulis cukup memberi nama sama) daripada dua orang tergabung.
SAME_VOICE_RAW = 0.88
# "Pembicara" yang total bicaranya kurang dari 1% seluruh bicara (paling sedikit 3 dtk,
# paling banyak 10 dtk) dianggap salah dengar. Di rapat pendek satu kalimat tetap dihitung.
MIN_SPEAKER_SHARE, MIN_SPEAKER_LO, MIN_SPEAKER_HI = 0.01, 3.0, 10.0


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
        self.from_live = False   # rekam langsung yang dibuka ulang sebagai sesi berkas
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
        self.total_samples = self.ring.data.size
        self._scan(0.0, lambda p, m: progress(p * 0.95, m))
        progress(0.96, "Mengelompokkan ulang suara seluruh rekaman...")
        self._recluster()
        progress(0.98, "Menyiapkan gambar gelombang...")
        self._finish()
        progress(1.0, "Selesai")

    def _scan(self, start_sec: float, progress: Progress) -> None:
        """VAD + pengenalan berurutan dari detik `start_sec` sampai akhir rekaman."""
        total = self.ring.data.size
        first = min(total, int(start_sec * SAMPLE_RATE))
        self._vad_offset = first / SAMPLE_RATE
        chunk = int(ANALYZE_CHUNK_SEC * SAMPLE_RATE)
        for pos in range(first, total, chunk):
            x = self.ring.get(pos / SAMPLE_RATE, (pos + chunk) / SAMPLE_RATE)
            n_full = (x.size // VAD_WINDOW) * VAD_WINDOW
            for i in range(0, n_full, VAD_WINDOW):
                self.vad.accept_waveform(x[i:i + VAD_WINDOW])
            if n_full < x.size:  # sisa di ujung file
                self.vad.accept_waveform(np.pad(x[n_full:], (0, VAD_WINDOW - (x.size - n_full))))
            self._drain()
            done = min(pos + chunk, total)
            progress((done - first) / max(1, total - first),
                     f"Mengenali pembicara... {_mmss(done / SAMPLE_RATE)} / {_mmss(total / SAMPLE_RATE)}")
        self.vad.flush()
        self._drain()

    def _finish(self) -> None:
        if not (self.dir / "peaks.bin").exists() or not self.analyzed:
            (self.dir / "peaks.bin").write_bytes(compute_peaks(self.wav_path))
        self._save_clips()
        self.analyzed = True
        self.recording = False
        self.save()
        self.save_embs()

    def _extra_save(self) -> dict:
        return {"analyzed": self.analyzed, "rekam_langsung": self.from_live}

    # ------------------------------------------------------ buka sesi lama
    @classmethod
    def restore(cls, sid: str, root: Path, models: Models,
                progress: Progress = lambda p, m: None) -> "FileSession":
        """Buka ulang sesi dari folder rekamannya (setelah aplikasi ditutup atau mati).

        Rekam langsung pun dibuka sebagai sesi berkas: audionya sudah utuh, jadi bisa
        diputar di pratinjau dan dikoreksi dari playhead.
        - session.json tidak ada (aplikasi mati sebelum sempat menulisnya) atau impor
          yang belum selesai dianalisis: analisis seluruh rekaman dari awal.
        - Rekaman terputus (`recording` masih true): bagian yang sudah tercatat dipakai
          apa adanya, sisa rekaman sesudahnya dianalisis.
        Sidik suara dibaca dari sidik.npz; yang tidak ada dihitung ulang dari audio."""
        meta_path = root / sid / "session.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        sess = cls(sid, root, models, meta.get("title", ""), None,
                   threshold=float(meta.get("threshold", 0.65)),
                   source=meta.get("source") or {}, info=meta.get("info"), roles=meta.get("roles"))
        sess.started_at = meta.get("started_at", sess.started_at)
        sess.participants = [p for p in meta.get("participants", []) if str(p).strip()]
        sess.from_live = meta.get("mode") == "live" or bool(meta.get("rekam_langsung"))
        sess.pratranskripsi = meta.get("pratranskripsi")
        if not meta or (meta.get("mode") == "file" and not meta.get("analyzed")):
            sess.analyze(progress)
            return sess

        sess.ring = FullAudio(sess.wav_path)
        sess.total_samples = sess.ring.data.size
        for s in meta.get("speakers", []):
            sess.tracker.speakers[int(s["id"])] = Speaker(id=int(s["id"]), name=s.get("name"))
        sess.tracker._next_id = max(sess.tracker.speakers, default=0) + 1
        for s in meta.get("segments", []):
            spk = s.get("speaker_id")
            sess.segments.append({"id": int(s["id"]), "start": float(s["start"]),
                                  "end": float(s["end"]),
                                  "speaker_id": spk if spk in sess.tracker.speakers else None,
                                  "score": float(s.get("score", 0.0)),
                                  "manual": bool(s.get("manual", False))})
        sess.segments.sort(key=lambda s: s["start"])
        sess._next_seg = max((s["id"] for s in sess.segments), default=0) + 1
        sess._unresolved = {s["id"] for s in sess.segments if s["speaker_id"] is None}

        crashed = bool(meta.get("recording"))
        sess._load_embs(lambda p, m: progress(p * (0.5 if crashed else 0.9), m))
        sess._rebuild_all(keep=set(sess.tracker.speakers))
        if crashed:
            # Lanjutkan dari akhir potongan terakhir yang tercatat (paling lama AUTOSAVE_SEC).
            last_end = max((s["end"] for s in sess.segments), default=0.0)
            sess._scan(last_end, lambda p, m: progress(0.5 + p * 0.45, "Memulihkan rekaman yang "
                                                       "terputus: " + m))
        progress(0.96, "Menyiapkan gambar gelombang...")
        sess._finish()
        progress(1.0, "Selesai")
        return sess

    def _load_embs(self, progress: Progress) -> None:
        path = self.dir / EMBS_FILE
        if path.exists():
            try:
                with np.load(path) as z:
                    for i, e, w in zip(z["ids"], z["embs"], z["weights"]):
                        self._embs[int(i)] = (e.astype(np.float32), float(w))
            except (OSError, ValueError, KeyError):
                self._embs = {}   # berkas rusak: hitung ulang semuanya
        missing = [s for s in self.segments if s["id"] not in self._embs]
        for k, s in enumerate(missing, 1):
            dur = s["end"] - s["start"]
            emb = self.models.embed(self.ring.get(s["start"], s["end"]))
            self._embs[s["id"]] = (emb, min(dur, 10.0) if dur >= self.tracker.min_new_speaker_sec
                                   else 0.0)
            if k % 20 == 0 or k == len(missing):
                progress(k / len(missing), f"Membaca sidik suara {k}/{len(missing)}...")

    def _recluster(self) -> None:
        """Kelompokkan ulang semua potongan sekaligus, setelah seluruh file didengar.

        Pengenalan berurutan (seperti rekam langsung) memutuskan "orang baru" saat
        sidik suara seseorang masih muda, dan tidak pernah menggabungkannya kembali:
        pada uji siaran YouTube, satu sambutan terpecah ke enam label. Di sini:
        1. Normalisasi jalur: rata-rata sidik suara seluruh file (ciri mikrofon,
           ruangan, kompresi siaran yang sama pada semua orang) dikurangi dulu.
        2. Pengelompokan aglomeratif: dua kelompok paling mirip digabung terus
           selama kemiripannya >= ambang.
        3. Kelompok yang sidik suara aslinya masih sangat mirip digabung kembali.
        4. Kelompok yang terlalu sedikit bicaranya (lihat MIN_SPEAKER_*) dan potongan pendek
           ditempelkan ke kelompok besar yang paling mirip, atau '?' bila tidak ada.
        """
        segs = [s for s in self.segments if not s["manual"]]
        if len(segs) < 2:
            return self._rematch()
        dur = np.array([s["end"] - s["start"] for s in segs])
        E = np.stack([_unit(self._embs[s["id"]][0]) for s in segs])
        X = E - (E * dur[:, None]).sum(0) / dur.sum()
        X = X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
        th = self.tracker.threshold - RECLUSTER_OFFSET

        core = np.where(dur >= RECLUSTER_MIN_SEC)[0]
        if core.size == 0:
            return self._rematch()
        labels = _agglomerate(X[core], np.minimum(dur[core], 10.0), th)
        groups = {}
        for i, k in zip(core, labels):
            groups.setdefault(k, []).append(i)
        # Langkah 2: gabungkan kembali kelompok yang sidik suara ASLI-nya masih sangat
        # mirip. Bila rekaman didominasi satu orang (kuliah, sambutan), rata-rata yang
        # dikurangi di langkah 1 adalah suara orang itu sendiri, sehingga sisanya derau
        # dan ia terpecah-pecah (uji: sambutan 14 menit jadi 10 kelompok, 0,71–0,93 mirip).
        # Orang berbeda pada uji siaran KKN paling tinggi 0,76 mirip.
        glist = list(groups.values())
        w_core = np.minimum(dur, 10.0)
        sums = np.stack([(E[g] * w_core[g][:, None]).sum(0) for g in glist])
        norms = np.linalg.norm(sums, axis=1)
        merged = _agglomerate(sums / norms[:, None], norms, SAME_VOICE_RAW)
        groups = {}
        for g, k in zip(glist, merged):
            groups.setdefault(k, []).extend(g)
        min_sec = min(max(MIN_SPEAKER_SHARE * dur.sum(), MIN_SPEAKER_LO), MIN_SPEAKER_HI)
        big = [g for g in groups.values() if dur[g].sum() >= min_sec]
        if not big:
            big = [max(groups.values(), key=lambda g: dur[g].sum())]
        C = np.stack([_unit((X[g] * np.minimum(dur[g], 10.0)[:, None]).sum(0)) for g in big])
        sims = X @ C.T
        owner = np.full(len(segs), -1)
        for k, g in enumerate(big):
            owner[g] = k
        # Sisa (potongan pendek, kelompok kecil): cocokkan di ruang ternormalisasi, lalu
        # di ruang asli dengan ambang kepekaan (berguna bila rekaman didominasi satu orang).
        Craw = np.stack([_unit((E[g] * w_core[g][:, None]).sum(0)) for g in big])
        sims_raw = E @ Craw.T
        for i in np.where(owner < 0)[0]:
            if sims[i].max() >= th:
                owner[i] = int(sims[i].argmax())
            elif sims_raw[i].max() >= self.tracker.threshold:
                owner[i] = int(sims_raw[i].argmax())

        # Pembicara otomatis lama diganti; nama dari daftar peserta tetap ada.
        for sid in [sid for sid, sp in self.tracker.speakers.items() if not sp.name]:
            self.tracker.remove(sid)
        self.clips.clear()
        self.tracker._next_id = max(self.tracker.speakers, default=0) + 1
        new_id: dict[int, int] = {}
        for i in np.argsort([s["start"] for s in segs]):   # nomor urut sesuai kemunculan
            k = int(owner[i])
            if k >= 0 and k not in new_id:
                new_id[k] = self.tracker.new_speaker()
        self._unresolved.clear()
        for i, seg in enumerate(segs):
            k = int(owner[i])
            seg["speaker_id"] = new_id[k] if k >= 0 else None
            seg["score"] = round(float(sims[i, k]), 3) if k >= 0 else round(float(sims[i].max()), 3)
            if k < 0:
                self._unresolved.add(seg["id"])
        self._rebuild_all()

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


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def _agglomerate(X: np.ndarray, w: np.ndarray, th: float) -> np.ndarray:
    """Pengelompokan aglomeratif dengan centroid berbobot (bobot = durasi).
    X: vektor satuan (n, d). Kembalikan label kelompok untuk tiap baris."""
    n = len(X)
    sums = X * w[:, None]
    alive = np.ones(n, bool)
    members = [[i] for i in range(n)]
    C = X.copy()
    S = C @ C.T
    np.fill_diagonal(S, -np.inf)
    while alive.sum() > 1:
        i, j = np.unravel_index(np.argmax(S), S.shape)
        if S[i, j] < th:
            break
        sums[i] += sums[j]
        members[i] += members[j]
        members[j] = []
        alive[j] = False
        S[j, :] = S[:, j] = -np.inf
        C[i] = _unit(sums[i])
        row = C @ C[i]
        row[~alive] = -np.inf
        row[i] = -np.inf
        S[i, :] = S[:, i] = row
    labels = np.empty(n, int)
    for k, m in enumerate(members):
        labels[m] = k
    return labels


def _mmss(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


__all__ = ["FileSession", "FullAudio", "PEAK_HOP"]
