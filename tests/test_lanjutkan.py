"""Tahan putus: sesi dibuka ulang dari disk, transkripsi dilanjutkan dari checkpoint."""

import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np

from tukang_catat.file_session import FileSession
from tukang_catat.session import EMBS_FILE
from tukang_catat.transcribe import CHECKPOINT, OUTPUT_MD, read_checkpoint, transcribe_session
from tests.test_impor import FakeModels, tulis_wav


class HitungEmbed(FakeModels):
    def __init__(self):
        self.calls = 0

    def embed(self, samples):
        self.calls += 1
        return super().embed(samples)


def folder_sesi(root: Path, sid: str = "20261211-090000", **meta) -> Path:
    d = root / sid
    d.mkdir(parents=True)
    tulis_wav(d / "audio.wav", 120)
    data = {
        "sid": sid, "title": "Rapat Uji", "recording": False, "mode": "live",
        "started_at": "2026-12-11T09:00:00", "threshold": 0.7, "info": {"kind": "rapat"},
        "roles": {}, "participants": ["Bu Rina", "Pak Budi"],
        "speakers": [{"id": 1, "name": "Bu Rina"}, {"id": 2, "name": "Pak Budi"},
                     {"id": 3, "name": None}],
        # 12 giliran bergantian, masing-masing 8 dtk dengan jeda 2 dtk
        "segments": [{"id": i + 1, "start": i * 10.0, "end": i * 10.0 + 8.0,
                      "speaker_id": [1, 2, 3][i % 3], "speaker": ["Bu Rina", "Pak Budi", "?"][i % 3],
                      "score": 0.9, "manual": i == 4}
                     for i in range(12)],
    }
    data.update(meta)
    (d / "session.json").write_text(json.dumps(data), encoding="utf-8")
    return d


class TestBukaUlang(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_sesi_rekam_langsung_dibuka_sebagai_sesi_berkas(self):
        d = folder_sesi(self.root)
        m = HitungEmbed()
        s = FileSession.restore(d.name, self.root, m)
        self.assertEqual(s.state()["mode"], "file")
        self.assertTrue(s.analyzed)
        self.assertEqual(s.title, "Rapat Uji")
        self.assertEqual(s.tracker.threshold, 0.7)
        self.assertEqual(len(s.segments), 12)
        self.assertEqual({sp.label for sp in s.tracker.speakers.values()},
                         {"Bu Rina", "Pak Budi", "Pembicara 3"})
        self.assertTrue(s.segments[4]["manual"])
        self.assertEqual(s._next_seg, 13)
        self.assertEqual(s.tracker._next_id, 4)
        self.assertEqual(m.calls, 12)            # sidik suara dihitung ulang dari audio
        self.assertTrue((d / EMBS_FILE).exists())  # ...lalu disimpan
        self.assertTrue((d / "peaks.bin").exists())
        self.assertIn(1, s.clips)

        # Dibuka kedua kali: sidik suara dibaca dari disk, tidak dihitung ulang.
        m2 = HitungEmbed()
        s2 = FileSession.restore(d.name, self.root, m2)
        self.assertEqual(m2.calls, 0)
        self.assertEqual(len(s2._embs), 12)
        saved = json.loads((d / "session.json").read_text(encoding="utf-8"))
        self.assertFalse(saved["recording"])
        self.assertTrue(saved["analyzed"])
        self.assertTrue(saved["rekam_langsung"])   # asal rekaman tetap diingat

    def test_sidik_rusak_dihitung_ulang(self):
        d = folder_sesi(self.root)
        (d / EMBS_FILE).write_bytes(b"bukan npz")
        m = HitungEmbed()
        FileSession.restore(d.name, self.root, m)
        self.assertEqual(m.calls, 12)

    def test_pembicara_tak_dikenal_jadi_tanda_tanya(self):
        d = folder_sesi(self.root)
        meta = json.loads((d / "session.json").read_text(encoding="utf-8"))
        meta["segments"][0]["speaker_id"] = 99
        (d / "session.json").write_text(json.dumps(meta), encoding="utf-8")
        s = FileSession.restore(d.name, self.root, FakeModels())
        self.assertIsNone(s.segments[0]["speaker_id"])
        self.assertIn(1, s._unresolved)


# ------------------------------------------------------------- Whisper palsu
class _Word:
    def __init__(self, start, end, word):
        self.start, self.end, self.word = start, end, word


class FakeWhisper:
    """Satu kata per giliran di jendela; bisa "mati" setelah sekian panggilan."""
    calls = 0
    die_after = None

    def __init__(self, *a, **k):
        pass

    def transcribe(self, audio, **k):
        if FakeWhisper.die_after is not None and FakeWhisper.calls >= FakeWhisper.die_after:
            raise KeyboardInterrupt("laptop ditutup")
        FakeWhisper.calls += 1
        # Giliran di jendela dipisah jeda 0,8 dtk; setiap giliran 8,3 dtk (dengan bantalan).
        words, t, n = [], 0.0, 0
        while t + 1 < audio.size / 16000:
            words.append(_Word(t + 1, t + 2, f" kata{FakeWhisper.calls}-{n}"))
            t += 8.3 + 0.8
            n += 1
        return [types.SimpleNamespace(words=words)], None

    def detect_language(self, clip):
        return "id", 0.99, None


class TestLanjutkanTranskripsi(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = FakeWhisper
        self._old = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        FakeWhisper.calls, FakeWhisper.die_after = 0, None

    def tearDown(self):
        if self._old is not None:
            sys.modules["faster_whisper"] = self._old
        else:
            sys.modules.pop("faster_whisper", None)

    def test_putus_lalu_lanjut_tanpa_mengulang(self):
        d = folder_sesi(self.root)
        FakeWhisper.die_after = 2
        with self.assertRaises(KeyboardInterrupt):
            transcribe_session(d, "small", "id")
        partial = read_checkpoint(d)
        self.assertIsNotNone(partial)
        self.assertEqual(partial["model"], "small")
        self.assertLess(partial["progress"], 1.0)
        self.assertFalse((d / OUTPUT_MD).exists())

        FakeWhisper.die_after = None
        FakeWhisper.calls = 0
        transcribe_session(d, "small", "id")
        total_windows = FakeWhisper.calls + 2
        self.assertGreater(FakeWhisper.calls, 0)
        self.assertTrue((d / OUTPUT_MD).exists())
        self.assertIsNone(read_checkpoint(d))   # selesai: tidak lagi "terhenti"
        turns = json.loads((d / "transkrip.json").read_text(encoding="utf-8"))["turns"]
        self.assertTrue(all(t["text"] for t in turns))
        self.assertEqual(len(turns), 12)

        # Ganti nama pembicara lalu transkripsi ulang: tidak ada jendela yang diulang.
        meta = json.loads((d / "session.json").read_text(encoding="utf-8"))
        for s in meta["segments"]:
            s["speaker"] = "Ibu Rina" if s["speaker_id"] == 1 else "Lainnya"
        (d / "session.json").write_text(json.dumps(meta), encoding="utf-8")
        FakeWhisper.calls = 0
        transcribe_session(d, "small", "id")
        self.assertEqual(FakeWhisper.calls, 0)

        # Model lain = hasil lain: semua jendela ditranskripsi lagi.
        transcribe_session(d, "medium", "id")
        self.assertEqual(FakeWhisper.calls, total_windows)

    def test_deteksi_bahasa_disimpan(self):
        d = folder_sesi(self.root)
        FakeWhisper.die_after = 0
        with self.assertRaises(KeyboardInterrupt):
            transcribe_session(d, "small", None)
        cp = json.loads((d / CHECKPOINT).read_text(encoding="utf-8"))
        self.assertEqual(len(cp["bahasa"]), 12)


if __name__ == "__main__":
    unittest.main()
