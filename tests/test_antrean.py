"""Antrean transkripsi: satu per satu, bisa dibatalkan, galat terbaca. Whisper diganti skrip palsu."""

import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tukang_catat.antrean import AntreanTranskripsi

PALSU = r"""
import json, sys, time
from pathlib import Path
d, mode = Path(sys.argv[1]), sys.argv[2]
with open(d.parent / "urutan.txt", "a") as f:
    f.write(f"mulai {d.name} {time.time()}\n")
for i in range(5):
    print(json.dumps({"p": i / 5, "m": f"bagian {i}"}), flush=True)
    time.sleep(1.0 if mode == "lama" else 0.1)
if mode == "gagal":
    sys.stderr.write("RuntimeError: model rusak\n")
    sys.exit(3)
with open(d.parent / "urutan.txt", "a") as f:
    f.write(f"selesai {d.name} {time.time()}\n")
"""


def perintah_palsu(d, model, language, ikuti=False):
    return [sys.executable, "-c", PALSU, str(d), "lama" if ikuti else model]


def tunggu(antrean, sid, status, batas=20.0):
    t = time.time()
    while time.time() - t < batas:
        job = antrean.status(sid)
        if job and job["status"] in status:
            return job
        time.sleep(0.05)
    raise AssertionError(f"{sid} tidak mencapai {status}: {antrean.status(sid)}")


class TestAntrean(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.q = AntreanTranskripsi(self.root, perintah_palsu)

    def sesi(self, nama):
        d = self.root / nama
        d.mkdir()
        return d

    def test_satu_per_satu_dengan_posisi(self):
        a, b, c = (self.sesi(n) for n in "abc")
        self.q.tambah("a", a, "biasa", "id")
        self.q.tambah("b", b, "biasa", "id")
        self.q.tambah("c", c, "biasa", "id")
        tunggu(self.q, "a", ("running",))
        self.assertEqual(self.q.status("b")["position"], 1)   # langsung, tanpa menunggu proses mulai
        self.assertEqual(self.q.status("c")["position"], 2)
        self.assertIn("2 transkripsi lain", self.q.status("c")["message"])
        # Menambah lagi pekerjaan yang sedang antre tidak menggandakannya.
        self.assertEqual(self.q.tambah("c", c, "biasa", "id")["status"], "queued")
        for s in "abc":
            tunggu(self.q, s, ("done",))
        baris = (self.root / "urutan.txt").read_text().split("\n")
        urut = [b.split()[:2] for b in baris if b]
        self.assertEqual(urut, [["mulai", "a"], ["selesai", "a"], ["mulai", "b"], ["selesai", "b"],
                                ["mulai", "c"], ["selesai", "c"]])
        self.assertEqual(self.q.status("a")["progress"], 1.0)
        self.assertFalse(self.q.sibuk())

    def test_batal_yang_berjalan_dan_yang_antre(self):
        a, b = self.sesi("a"), self.sesi("b")
        self.q.tambah("a", a, "lama", "id")
        self.q.tambah("b", b, "lama", "id")
        tunggu(self.q, "a", ("running",))
        self.assertEqual(self.q.batal("b")["status"], "cancelled")   # belum mulai
        self.q.batal("a")                                            # sedang berjalan
        job = tunggu(self.q, "a", ("cancelled",), batas=10)
        self.assertIn("bisa dilanjutkan", job["message"])
        urutan = self.root / "urutan.txt"
        self.assertNotIn("selesai", urutan.read_text() if urutan.exists() else "")
        # Setelah dibatalkan, boleh diantrekan lagi.
        self.assertEqual(self.q.tambah("a", a, "biasa", "id")["status"], "queued")
        tunggu(self.q, "a", ("done",))

    def test_transkripsi_biasa_menggantikan_ikuti(self):
        a, b = self.sesi("a"), self.sesi("b")
        self.q.tambah("a", a, "biasa", "id", ikuti=True)       # sambil merekam rapat A
        tunggu(self.q, "a", ("running",))
        self.q.tambah("b", b, "biasa", "id")                   # rapat B antre di belakangnya
        self.assertEqual(self.q.tambah("a", a, "biasa", "id", ikuti=True)["status"], "running")
        job = self.q.tambah("a", a, "biasa", "id")             # rekaman A selesai: transkripsi penuh
        self.assertFalse(job["ikuti"])
        self.assertEqual(job["status"], "queued")
        self.assertEqual(self.q._antre[0], "a")                # didahulukan dari B
        tunggu(self.q, "a", ("done",))
        tunggu(self.q, "b", ("done",))
        baris = [x.split()[:2] for x in (self.root / "urutan.txt").read_text().split("\n") if x]
        self.assertEqual(baris[-4:], [["mulai", "a"], ["selesai", "a"], ["mulai", "b"], ["selesai", "b"]])

    def test_galat_terbaca(self):
        a = self.sesi("a")
        self.q.tambah("a", a, "gagal", "id")
        job = tunggu(self.q, "a", ("error",))
        self.assertIn("model rusak", job["error"])
        self.assertEqual(job["progress"], 0.8)   # kemajuan terakhir tetap terlihat


if __name__ == "__main__":
    unittest.main()
