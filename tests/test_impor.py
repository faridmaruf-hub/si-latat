"""Uji mode impor tanpa model (cepat):  python -m unittest discover tests"""

import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from tukang_catat.file_session import FileSession, FullAudio
from tukang_catat.impor import compute_peaks, is_youtube


class FakeModels:
    """Pengganti model ONNX: semua suara bersidik sama, jadi koreksi tidak
    menemukan "pergantian" di dalam potongan dan memakai batas potongan."""

    class _Vad:  # analisis sudah selesai: tidak ada kalimat yang sedang berlangsung
        def is_speech_detected(self):
            return False

    def new_vad(self):
        return self._Vad()

    def embed(self, samples):
        return np.ones(16, dtype=np.float32) / 4


def tulis_wav(path: Path, seconds: float) -> None:
    x = (np.sin(np.arange(int(seconds * 16000)) / 5) * 8000).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(x.tobytes())


def sesi_dengan(segmen):
    """FileSession dengan potongan bicara siap pakai: [(mulai, akhir, id_pembicara)]."""
    root = Path(tempfile.mkdtemp())
    s = FileSession("uji", root, FakeModels())
    tulis_wav(s.wav_path, 60)
    s.ring = FullAudio(s.wav_path)
    for spk in {p for _, _, p in segmen if p is not None}:
        while spk not in s.tracker.speakers:
            s.tracker.new_speaker()
    for a, b, p in segmen:
        s._new_seg(a, b, p, 0.9, np.ones(16, dtype=np.float32) / 4)
    s.analyzed = True
    return s


class TestGiliranDiPlayhead(unittest.TestCase):
    def test_giliran_berhenti_di_orang_lain(self):
        s = sesi_dengan([(0, 4, 1), (4.5, 8, 1), (9, 12, 2), (12.5, 15, 1)])
        run = s._run_at(5.0)
        self.assertEqual([(g["start"], g["end"]) for g in run], [(0, 4), (4.5, 8)])

    def test_giliran_berhenti_di_jeda_panjang(self):
        s = sesi_dengan([(0, 4, 1), (10, 14, 1)])
        self.assertEqual([g["start"] for g in s._run_at(2.0)], [0])

    def test_playhead_sesaat_setelah_potongan(self):
        s = sesi_dengan([(0, 4, 1), (20, 24, 2)])
        self.assertEqual([g["start"] for g in s._run_at(5.0)], [0])
        self.assertEqual(s._run_at(12.0), [])  # di tengah hening panjang

    def test_koreksi_hanya_giliran_yang_diputar(self):
        s = sesi_dengan([(0, 4, 1), (5, 9, 2), (10, 14, 1), (15, 19, 2)])
        s.override(2, 11.0)  # notulis: yang di detik 11 adalah pembicara 2
        self.assertEqual([g["speaker_id"] for g in s.segments], [1, 2, 2, 2])
        self.assertTrue(s.segments[2]["manual"])
        s.undo()
        self.assertEqual([g["speaker_id"] for g in s.segments], [1, 2, 1, 2])

    def test_koreksi_di_hening_tidak_memindahkan_apa_pun(self):
        s = sesi_dengan([(0, 4, 1), (30, 34, 2)])
        ev = s.override(2, 15.0)
        o = [e for e in ev if e["type"] == "override"][0]
        self.assertEqual(o["segments"], 0)
        self.assertEqual([g["speaker_id"] for g in s.segments], [1, 2])

    def test_audio_penuh_bisa_dialamatkan(self):
        s = sesi_dengan([])
        self.assertAlmostEqual(s.ring.duration, 60.0)
        self.assertEqual(s.ring.get(10, 11).size, 16000)
        self.assertEqual(s.ring.get(59.5, 70).size, 8000)


def suara(seed, jalur, noise=0.25, gaya=0.0, rng=np.random.default_rng(7)):
    """Sidik suara buatan: ciri orang + ciri jalur (mikrofon/siaran) yang sama untuk semua
    (+ gaya: perubahan kecil, mis. jarak ke mikrofon)."""
    v = np.random.default_rng(seed).normal(size=64) + jalur + gaya + rng.normal(scale=noise, size=64)
    return (v / np.linalg.norm(v)).astype(np.float32)


class TestKelompokUlang(unittest.TestCase):
    def setUp(self):
        # Jalur bersama membuat dua orang ±0,7 mirip (seperti siaran KKN: 0,24–0,76).
        self.jalur = np.random.default_rng(99).normal(size=64) * 1.5

    def sesi(self, urutan, threshold=0.65):
        """urutan: [(orang, durasi, label_awal)]; potongan berurutan dengan jeda 0,5 dtk."""
        s = sesi_dengan([])
        s.tracker.threshold = threshold
        t = 0.0
        for orang, d, label in urutan:
            while label is not None and label not in s.tracker.speakers:
                s.tracker.new_speaker()
            s._new_seg(t, t + d, label, 0.7, suara(orang, self.jalur))
            t += d + 0.5
        return s

    def test_satu_orang_terpecah_digabung_kembali(self):
        # Orang 1 terpecah ke label 1, 2, 3 (seperti sambutan di uji YouTube), orang 2 berlabel 4.
        urutan = [(1, 4, 1), (1, 4, 2), (1, 4, 1), (1, 3, 3), (1, 4, 2), (1, 4, 1),
                  (2, 4, 4), (2, 4, 4), (2, 4, 4), (2, 4, 4)]
        s = self.sesi(urutan)
        s._recluster()
        ids = [g["speaker_id"] for g in s.segments]
        self.assertEqual(ids, [1] * 6 + [2] * 4)
        self.assertEqual(sorted(s.tracker.speakers), [1, 2])

    def test_kelompok_kecil_ditempel_atau_tanda_tanya(self):
        # Orang 3 hanya 1,6 dtk dari ±60 dtk: terlalu sedikit untuk jadi pembicara sendiri.
        urutan = [(1, 5, 1)] * 6 + [(3, 1.6, 2)] + [(2, 5, 3)] * 6
        s = self.sesi(urutan)
        s._recluster()
        self.assertEqual(len(s.tracker.speakers), 2)
        self.assertEqual({g["speaker_id"] for g in s.segments} - {None}, {1, 2})

    def test_rekaman_satu_orang_tidak_dipecah(self):
        # Sambutan/kuliah: satu orang, dua "gaya" (dekat & jauh dari mikrofon).
        gaya = np.random.default_rng(5).normal(size=64) * 0.6
        s = sesi_dengan([])
        for k in range(20):
            v = suara(1, self.jalur, gaya=gaya if k % 3 == 0 else 0.0)
            s._new_seg(k * 5.0, k * 5.0 + 4, None, 0.7, v)
        s._recluster()
        self.assertEqual(len(s.tracker.speakers), 1)
        self.assertTrue(all(g["speaker_id"] == 1 for g in s.segments))

    def test_nama_peserta_dipertahankan(self):
        s = self.sesi([(1, 4, None), (2, 4, None)] * 3)
        s.tracker.ensure_named("Bu Rina")
        s._recluster()
        names = [sp.name for sp in s.tracker.speakers.values()]
        self.assertIn("Bu Rina", names)
        self.assertEqual(len(s.tracker.speakers), 3)  # Bu Rina + 2 orang dari rekaman


class TestBahasa(unittest.TestCase):
    def test_deteksi_ragu_memakai_bahasa_utama(self):
        from tukang_catat.transcribe import resolve_languages
        turns = [{"start": 0, "end": 60}, {"start": 60, "end": 63}, {"start": 63, "end": 70},
                 {"start": 70, "end": 80}]
        detected = [("id", 0.99), ("si", 0.22), ("en", 0.95), ("es", 0.6)]
        self.assertEqual(resolve_languages(turns, detected), ["id", "id", "en", "id"])


class TestImpor(unittest.TestCase):
    def test_kenali_link_youtube(self):
        for url in ["https://www.youtube.com/watch?v=abc", "youtu.be/abc",
                    "https://m.youtube.com/live/abc", "http://youtube.com/watch?v=x"]:
            self.assertTrue(is_youtube(url), url)
        for url in ["https://example.com/youtube.com/", "https://vimeo.com/1", ""]:
            self.assertFalse(is_youtube(url), url)

    def test_puncak_gelombang_20_per_detik(self):
        path = Path(tempfile.mkdtemp()) / "a.wav"
        tulis_wav(path, 3)
        peaks = compute_peaks(path)
        self.assertEqual(len(peaks), 60)
        self.assertGreater(min(peaks), 100)  # sinus keras -> puncak tinggi


if __name__ == "__main__":
    unittest.main()
