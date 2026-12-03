"""Uji penyusun prompt untuk Claude (cepat, tanpa model)."""

import unittest

from tukang_catat.prompt import build_prompt, tanggal_indonesia, transcript_body

MD = """# Transkrip: Rapat Pimpinan

- Durasi: 00:10:00

---

**[00:00:12] Bu Rina:** Selamat pagi.

**[00:00:30] Pembicara 3:** Izin menambahkan.
"""


def sesi(kind="rapat", **info):
    return {
        "title": "Rapat Pimpinan", "started_at": "2026-12-10T09:00:00", "duration": 4500,
        "info": {"kind": kind, **info},
        "roles": {"Bu Rina": {"jabatan": "Dekan", "bagian": "Sambutan"},
                  "Pak Ahmad": {"jabatan": "Wakil Dekan I"}},
        "participants": ["Bu Rina", "Pak Ahmad"],
        "speakers": [{"label": "Bu Rina", "talk_sec": 40}, {"label": "Pembicara 3", "talk_sec": 5},
                     {"label": "Pak Ahmad", "talk_sec": 0}],
        "source": None,
    }


class TestPrompt(unittest.TestCase):
    def test_tanggal_indonesia(self):
        self.assertEqual(tanggal_indonesia("2026-12-10"), "Kamis, 10 Desember 2026")
        self.assertEqual(tanggal_indonesia("besok"), "besok")

    def test_isi_transkrip_tanpa_kepala(self):
        body = transcript_body(MD)
        self.assertTrue(body.startswith("**[00:00:12] Bu Rina:**"))
        self.assertNotIn("Durasi", body)

    def test_rapat(self):
        p = build_prompt(sesi(place="Ruang Dekanat", leader="Bu Rina"), MD, ["notula", "berita_acara"])
        self.assertIn("skill **Tukang Catat**", p)
        self.assertIn("- Jenis: Rapat", p)
        self.assertIn("Hari/tanggal: Kamis, 10 Desember 2026", p)  # dari waktu rekam
        self.assertIn("| Bu Rina | Dekan |", p)
        self.assertIn("| Pembicara 3 | [belum diberi nama oleh notulis] |", p)
        self.assertIn("tidak terdengar bicara: Pak Ahmad (Wakil Dekan I)", p)
        self.assertIn("1. Notula resmi\n2. Berita acara", p)
        self.assertNotIn("Bagian acara", p)
        self.assertTrue(p.rstrip().endswith("Izin menambahkan."))

    def test_acara_default_output_dan_kolom_bagian(self):
        p = build_prompt(sesi("acara"), MD, [])
        self.assertIn("- Nama acara: Rapat Pimpinan", p)
        self.assertIn("| Bu Rina | Dekan | Sambutan |", p)
        self.assertIn("2. Rilis berita untuk website", p)
        self.assertIn("Tempat: [cek]", p)
        self.assertNotIn("Pimpinan rapat", p)

    def test_tanggal_unggah_youtube(self):
        s = sesi()
        s["source"] = {"type": "youtube", "title": "Kuliah Umum", "url": "https://youtu.be/x",
                       "upload_date": "20261201"}
        p = build_prompt(s, MD, ["rilis"], notes="Fokus pada pesan rektor.")
        self.assertIn("Selasa, 1 Desember 2026", p)
        self.assertIn('video YouTube "Kuliah Umum"', p)
        self.assertIn("## Catatan dari notulis\nFokus pada pesan rektor.", p)

    def test_pipa_di_nama_tidak_merusak_tabel(self):
        s = sesi()
        s["roles"]["Bu Rina"]["jabatan"] = "Dekan | FKIP"
        self.assertIn("| Bu Rina | Dekan / FKIP |", build_prompt(s, MD, ["notula"]))


if __name__ == "__main__":
    unittest.main()
