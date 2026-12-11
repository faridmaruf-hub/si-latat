"""Uji lembar daftar hadir .docx (cepat, tanpa model dan tanpa Word)."""

import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from tukang_catat import daftar_hadir as dh


def dokumen(data: bytes) -> str:
    with zipfile.ZipFile(BytesIO(data)) as z:
        return z.read("word/document.xml").decode("utf-8")


INFO = {"kind": "rapat", "date": "2026-12-10", "place": "Ruang Rapat Dekanat",
        "agenda": "Evaluasi UTS\nPersiapan akreditasi"}


class TestBaris(unittest.TestCase):
    def test_kosong_tetap_satu_halaman_penuh(self):
        rows = dh.daftar_baris([], {})
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(not nama for _, nama, _ in rows))

    def test_nama_di_atas_lalu_baris_kosong(self):
        rows = dh.daftar_baris(["Bu Rina", "Pak Ahmad"], {"Bu Rina": {"jabatan": "Dekan"}})
        self.assertEqual(rows[0], (1, "Bu Rina", "Dekan"))
        self.assertEqual(rows[1], (2, "Pak Ahmad", ""))
        self.assertEqual(rows[2], (3, "", ""))
        self.assertEqual(len(rows), 20)

    def test_halaman_bawaan_menyisakan_baris_kosong(self):
        self.assertEqual(len(dh.daftar_baris([f"P{i}" for i in range(15)], {})), 20)
        # 16 nama + minimal 5 kosong tidak muat satu halaman -> dua halaman penuh
        self.assertEqual(len(dh.daftar_baris([f"P{i}" for i in range(16)], {})), 40)
        self.assertEqual(len(dh.daftar_baris([f"P{i}" for i in range(20)], {})), 40)

    def test_jumlah_halaman_pilihan(self):
        rows = dh.daftar_baris(["A"], {}, halaman=3)
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[-1][0], 60)
        # tidak bisa di bawah yang dibutuhkan untuk memuat semua nama
        self.assertEqual(len(dh.daftar_baris([f"P{i}" for i in range(25)], {}, halaman=1)), 40)
        self.assertEqual(len(dh.daftar_baris([], {}, halaman=0)), 20)
        self.assertEqual(len(dh.daftar_baris([], {}, halaman=999)), 20 * dh.MAKS_HALAMAN)


class TestIsi(unittest.TestCase):
    def test_judul(self):
        self.assertEqual(dh.judul_kegiatan("Evaluasi Kuartal III", "rapat"), "RAPAT EVALUASI KUARTAL III")
        self.assertEqual(dh.judul_kegiatan("Rapat Pimpinan", "rapat"), "RAPAT PIMPINAN")
        self.assertTrue(dh.judul_kegiatan("", "rapat").startswith("RAPAT ...."))
        self.assertEqual(dh.judul_kegiatan("Wisuda Periode II", "acara"), "WISUDA PERIODE II")

    def test_identitas_rapat_dan_acara(self):
        rapat = dict(dh.identitas(INFO))
        self.assertEqual(rapat["Hari, tanggal"], ["Kamis, 10 Desember 2026"])
        self.assertEqual(rapat["Agenda"], ["Evaluasi UTS", "Persiapan akreditasi"])
        acara = dict(dh.identitas({"kind": "acara"}))
        self.assertNotIn("Agenda", acara)
        self.assertTrue(acara["Tempat"][0].startswith("...."))

    def test_docx_polos_berisi_tabel_dan_nama(self):
        xml = dokumen(dh.buat_daftar_hadir("Evaluasi Kuartal III", INFO, ["Bu Rina & Co"],
                                           {"Bu Rina & Co": {"jabatan": "Dekan"}}, None))
        self.assertIn("DAFTAR HADIR", xml)
        self.assertIn("RAPAT EVALUASI KUARTAL III", xml)
        self.assertIn("TANDA TANGAN", xml)
        self.assertIn("Bu Rina &amp; Co", xml)
        self.assertEqual(xml.count("<w:tbl>"), 1)
        self.assertEqual(xml.count("<w:tr>"), 21)          # kepala + 20 baris
        self.assertIn('<w:gridSpan w:val="2"/>', xml)       # TANDA TANGAN membawahi dua kotak
        self.assertEqual(xml.count("<w:gridCol "), 5)
        self.assertIn('w:w="11906" w:h="16838"', xml)       # A4

    def test_halaman_kedua_berdiri_sendiri(self):
        xml = dokumen(dh.buat_daftar_hadir("X", INFO, [f"P{i}" for i in range(30)], {}, None))
        self.assertEqual(xml.count("<w:tbl>"), 2)
        self.assertEqual(xml.count("DAFTAR HADIR"), 2)
        self.assertEqual(xml.count("<w:pageBreakBefore/>"), 1)
        self.assertIn(">40.<", xml)
        xml = dokumen(dh.buat_daftar_hadir("X", INFO, [], {}, None, halaman=4))
        self.assertEqual(xml.count("<w:tbl>"), 4)
        self.assertIn(">80.<", xml)

    def test_nomor_tanda_tangan_zigzag(self):
        import re
        xml = dokumen(dh.buat_daftar_hadir("X", INFO, [], {}, None))
        rows = re.findall(r"<w:tr>.*?</w:tr>", xml)[1:]
        def ttd(row):   # isi dua sel terakhir (kotak kiri, kanan)
            cells = re.findall(r"<w:tc>.*?</w:tc>", row)[-2:]
            return ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", c)) for c in cells]
        self.assertEqual(ttd(rows[0]), ["1.", ""])
        self.assertEqual(ttd(rows[1]), ["", "2."])
        self.assertEqual(ttd(rows[19]), ["", "20."])

    def test_nama_berkas(self):
        self.assertEqual(dh.nama_berkas("Rapat: Pimpinan?", INFO),
                         "Daftar Hadir - Rapat Pimpinan - 2026-12-10.docx")
        self.assertEqual(dh.nama_berkas("", {"kind": "acara"}), "Daftar Hadir - Acara.docx")


class TestTemplat(unittest.TestCase):
    def test_kop_dari_templat_dipertahankan(self):
        polos = dh.buat_daftar_hadir("", {}, [], {}, None)
        with tempfile.TemporaryDirectory() as d:
            # templat tiruan: dokumen polos + bagian header
            tpl = Path(d) / "kop.docx"
            with zipfile.ZipFile(BytesIO(polos)) as src, zipfile.ZipFile(tpl, "w") as z:
                for n in src.namelist():
                    data = src.read(n)
                    if n == "word/document.xml":
                        data = data.replace(b"<w:sectPr>", b'<w:sectPr><w:headerReference w:type="default" r:id="rId9"/>')
                    z.writestr(n, data)
                z.writestr("word/header1.xml", b"<kop/>")
            out = dh.buat_daftar_hadir("A", INFO, [], {}, tpl)
            with zipfile.ZipFile(BytesIO(out)) as z:
                self.assertEqual(z.read("word/header1.xml"), b"<kop/>")
                self.assertIn(b"headerReference", z.read("word/document.xml"))

    def test_urutan_templat(self):
        with tempfile.TemporaryDirectory() as d:
            kustom = Path(d) / dh.KOP_KUSTOM
            kustom.write_bytes(b"x")
            self.assertEqual(dh.cari_templat(Path(d)), (kustom, "kustom"))
            kustom.unlink()
            path, sumber = dh.cari_templat(Path(d))
            self.assertIn(sumber, ("bawaan", "polos"))

    def test_kop_bawaan_bertahan_setelah_pembaruan(self):
        """Installer biro membawa kop; pembaruan dari rilis publik tidak. Kop tetap dipakai."""
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dikemas = d / "app" / "kop-bawaan.docx"
            dikemas.parent.mkdir()
            dikemas.write_bytes(b"kop biro")
            data = d / "data"
            with mock.patch.object(dh, "KOP_BAWAAN", [dikemas]):
                self.assertEqual(dh.cari_templat(data), (dikemas, "bawaan"))   # pemasangan pertama
                self.assertEqual((data / dh.KOP_SIMPANAN).read_bytes(), b"kop biro")
                dikemas.unlink()                                               # diperbarui: kop hilang
                self.assertEqual(dh.cari_templat(data), (data / dh.KOP_SIMPANAN, "bawaan"))
                (data / dh.KOP_KUSTOM).write_bytes(b"kop lain")                # pengguna mengganti
                self.assertEqual(dh.cari_templat(data)[1], "kustom")
                (data / dh.KOP_KUSTOM).unlink()                                # "kembalikan bawaan"
                self.assertEqual(dh.cari_templat(data), (data / dh.KOP_SIMPANAN, "bawaan"))

    def test_periksa_templat(self):
        dh.periksa_templat(dh.buat_daftar_hadir("", {}, [], {}, None))
        with self.assertRaises(dh.TemplatTidakSah):
            dh.periksa_templat(b"bukan docx")


if __name__ == "__main__":
    unittest.main()
