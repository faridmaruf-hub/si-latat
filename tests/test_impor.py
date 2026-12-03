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
