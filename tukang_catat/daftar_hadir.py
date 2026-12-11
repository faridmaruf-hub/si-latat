"""Lembar daftar hadir (Word .docx, A4, siap cetak) yang dibuat sebelum rapat dimulai.

Kop (header) dan footer diambil utuh dari templat Word; isi badan dokumen diganti
dengan lembar daftar hadir. Hanya pustaka standar Python (tanpa python-docx).

Setiap halaman berdiri sendiri (judul, identitas kegiatan, tabel 20 baris), karena
lembar biasanya diedarkan terpisah selama rapat. Peserta yang diisi notulis mengisi
baris teratas; sisanya baris kosong untuk peserta tambahan (minimal `MIN_KOSONG`).

Urutan templat kop:
  1. kustom: `<folder data>/templat-kop.docx` (diganti pengguna dari aplikasi);
  2. bawaan: `tukang_catat/templat/kop-bawaan.docx` (ikut dikemas saat build aplikasi
     desktop untuk biro; tidak ada di repo publik), atau salinannya di
     `<folder data>/kop-bawaan.docx`, atau templat skill di komputer pengembang;
  3. polos: A4 tanpa kop.

Salinan di folder data dibuat otomatis saat kop bawaan yang dikemas ditemukan. Gunanya:
installer berkop hanya dipakai untuk pemasangan pertama di biro; pembaruan otomatis
datang dari rilis publik tanpa kop dan menimpa folder aplikasi, tetapi folder data
(Dokumen\Si Latat) tidak tersentuh, jadi kop tetap ada.
"""

from __future__ import annotations

import math
import re
import zipfile
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from .prompt import tanggal_indonesia

ROOT = Path(__file__).resolve().parent.parent
KOP_KUSTOM = "templat-kop.docx"
KOP_SIMPANAN = "kop-bawaan.docx"   # salinan kop bawaan di folder data (bertahan saat diperbarui)
KOP_BAWAAN = [
    Path(__file__).resolve().parent / "templat" / "kop-bawaan.docx",
    ROOT / "skill" / "si-latat" / "assets" / "templat-kop-umbjm.docx",
]

BARIS_PER_HALAMAN = 20
MIN_KOSONG = 5          # baris kosong minimal untuk peserta tambahan (jumlah halaman bawaan)
MAKS_HALAMAN = 20
# NO. | NAMA | JABATAN | TANDA TANGAN kiri | kanan (twip, dari lembar yang disetel pemilik)
LEBAR_KOLOM = (581, 2817, 2693, 1702, 1833)
TINGGI_BARIS = 567      # 1 cm: ruang tanda tangan; menyusut bila identitas kegiatan panjang
TINGGI_KEPALA = 416
TITIK = "." * 40

# A4 polos: margin 2 cm, seperti templat berkop.
_A4 = {"w": 11906, "h": 16838, "top": 1134, "bottom": 1134, "left": 1134, "right": 1134,
       "header": 720, "footer": 329}
_BARIS_TEKS = 276        # tinggi satu baris Times New Roman 12 pt, spasi 1 (twip)
_KOP_PERKIRAAN = 550     # tinggi kop di header di luar margin atas (dikalibrasi dengan Word)
_KAKI_PERKIRAAN = 850    # tinggi alamat di footer (±1,5 cm), bila templat punya footer
_RUANG_AMAN = 300        # cadangan; disetel dengan uji Word (berkop, polos, judul panjang)
_GARIS = 15              # tebal garis tabel 0,5 pt + pembulatan Word, per baris (twip)


class TemplatTidakSah(ValueError):
    pass


# ---------------------------------------------------------------- templat kop
def cari_templat(data_dir: Path) -> tuple[Path | None, str]:
    """-> (jalur templat atau None, sumber: 'kustom' | 'bawaan' | 'polos')."""
    kustom = Path(data_dir) / KOP_KUSTOM
    if kustom.is_file():
        return kustom, "kustom"
    simpanan = simpan_kop_bawaan(Path(data_dir))
    for p in [KOP_BAWAAN[0], simpanan, *KOP_BAWAAN[1:]]:
        if p.is_file():
            return p, "bawaan"
    return None, "polos"


def simpan_kop_bawaan(data_dir: Path) -> Path:
    """Salin kop bawaan yang dikemas ke folder data (bila ada dan berbeda). -> jalur salinan."""
    dst = data_dir / KOP_SIMPANAN
    src = KOP_BAWAAN[0]
    try:
        if src.is_file() and (not dst.is_file() or dst.read_bytes() != src.read_bytes()):
            data_dir.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(".tmp")
            tmp.write_bytes(src.read_bytes())
            tmp.replace(dst)
    except OSError:
        pass   # folder data hanya-baca: tetap pakai kop yang dikemas
    return dst


def periksa_templat(data: bytes) -> None:
    """Tolak berkas yang bukan dokumen Word .docx."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            doc = z.read("word/document.xml").decode("utf-8")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError):
        raise TemplatTidakSah("Berkas bukan dokumen Word .docx.") from None
    if "<w:body>" not in doc or "<w:sectPr" not in doc:
        raise TemplatTidakSah("Dokumen Word ini tidak bisa dipakai sebagai templat.")


# ---------------------------------------------------------------- XML Word
def _runs(text: str, bold=False, underline=False, size: int | None = None) -> str:
    rpr = ("<w:b/><w:bCs/>" if bold else "") + ('<w:u w:val="single"/>' if underline else "") + \
          (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
    out = []
    for j, piece in enumerate(text.split("\t")):
        if j:
            out.append(f"<w:r><w:rPr>{rpr}</w:rPr><w:tab/></w:r>")
        if piece:
            out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(piece)}</w:t></w:r>')
    return "".join(out)


def _para(content: str, jc="left", left=0, hanging=0, tabs=(), break_before=False) -> str:
    tab_xml = "".join(f'<w:tab w:val="left" w:pos="{pos}"' + (f' w:leader="{leader}"' if leader else "")
                      + "/>" for pos, leader in tabs)
    ind = f'<w:ind w:left="{left}" w:hanging="{hanging}"/>' if (left or hanging) else ""
    return (f'<w:p><w:pPr>{"<w:pageBreakBefore/>" if break_before else ""}'
            f'{"<w:tabs>" + tab_xml + "</w:tabs>" if tabs else ""}'
            f'<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>{ind}'
            f'<w:jc w:val="{jc}"/></w:pPr>{content}</w:p>')


def _sel(width: int, body: str, fill: str = "", span: int = 1) -> str:
    shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
    grid = f'<w:gridSpan w:val="{span}"/>' if span > 1 else ""
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{grid}{shade}<w:vAlign w:val="center"/>'
            f"</w:tcPr>{body}</w:tc>")


def _tabel(baris: list[tuple[int, str, str]], text_w: int, tinggi: int) -> str:
    """Kolom TANDA TANGAN dibelah dua kotak: nomor ganjil di kotak kiri, genap di kanan,
    supaya tiap orang mendapat kotak tanda tangan selebar mungkin tanpa saling menimpa."""
    tw = [round(text_w * w / sum(LEBAR_KOLOM)) for w in LEBAR_KOLOM]
    tw[-1] = text_w - sum(tw[:-1])
    garis = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
                    for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = [f'<w:tbl><w:tblPr><w:tblW w:w="{text_w}" w:type="dxa"/><w:tblBorders>{garis}</w:tblBorders>'
           '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="80" w:type="dxa"/>'
           '<w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{w}"/>' for w in tw) + "</w:tblGrid>"]
    kepala = [_sel(tw[i], _para(_runs(k, bold=True), jc="center"), "E7E6E6")
              for i, k in enumerate(("NO.", "NAMA", "JABATAN"))]
    kepala.append(_sel(tw[3] + tw[4], _para(_runs("TANDA TANGAN", bold=True), jc="center"),
                       "E7E6E6", span=2))
    xml.append(f'<w:tr><w:trPr><w:tblHeader/><w:trHeight w:val="{TINGGI_KEPALA}" w:hRule="atLeast"/>'
               f'</w:trPr>{"".join(kepala)}</w:tr>')
    for no, nama, jabatan in baris:
        nomor = _para(_runs(f"{no}.", size=22))
        kiri, kanan = (nomor, _para("")) if no % 2 else (_para(""), nomor)
        xml.append(f'<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="{tinggi}" w:hRule="atLeast"/></w:trPr>'
                   + _sel(tw[0], _para(_runs(f"{no}.", size=22), jc="center"))
                   + _sel(tw[1], _para(_runs(nama, size=22)))
                   + _sel(tw[2], _para(_runs(jabatan, size=22)))
                   + _sel(tw[3], kiri) + _sel(tw[4], kanan) + "</w:tr>")
    xml.append("</w:tbl>")
    return "".join(xml)


# ---------------------------------------------------------------- isi lembar
def judul_kegiatan(title: str, kind: str) -> str:
    t = re.sub(r"\s+", " ", title or "").strip().upper()
    if kind == "acara":
        return t or "ACARA " + TITIK
    if not t:
        return "RAPAT " + TITIK
    return t if t.startswith("RAPAT") else f"RAPAT {t}"


def identitas(info: dict) -> list[tuple[str, list[str]]]:
    hari = tanggal_indonesia(info.get("date", "")) or TITIK
    out = [("Hari, tanggal", [hari]), ("Waktu", [TITIK]),
           ("Tempat", [info.get("place", "").strip() or TITIK])]
    if info.get("organizer", "").strip():
        out.append(("Penyelenggara", [info["organizer"].strip()]))
    if info.get("kind", "rapat") == "rapat":
        agenda = [a.strip() for a in info.get("agenda", "").splitlines() if a.strip()]
        out.append(("Agenda", agenda or [TITIK]))
    return out


def halaman_minimum(n_nama: int) -> int:
    """Halaman paling sedikit agar semua nama tertampung."""
    return max(1, math.ceil(n_nama / BARIS_PER_HALAMAN))


def halaman_bawaan(n_nama: int) -> int:
    """Jumlah halaman awal: semua nama + minimal `MIN_KOSONG` baris kosong."""
    return max(1, math.ceil((n_nama + MIN_KOSONG) / BARIS_PER_HALAMAN))


def daftar_baris(participants: list[str], roles: dict,
                 halaman: int | None = None) -> list[tuple[int, str, str]]:
    names = [p.strip() for p in participants if p.strip()]
    if halaman is None:
        halaman = halaman_bawaan(len(names))
    halaman = min(max(int(halaman), halaman_minimum(len(names))), max(MAKS_HALAMAN, halaman_minimum(len(names))))
    out = []
    for i in range(halaman * BARIS_PER_HALAMAN):
        nama = names[i] if i < len(names) else ""
        out.append((i + 1, nama, (roles.get(nama) or {}).get("jabatan", "") if nama else ""))
    return out


def _tata_letak(doc_xml: str, punya_kop: bool) -> dict:
    """Ukuran halaman dari sectPr templat (A4 polos bila tidak terbaca)."""
    sect = doc_xml[doc_xml.rindex("<w:sectPr"):]
    lay = dict(_A4)
    m = re.search(r"<w:pgSz\b[^>]*>", sect)
    if m:
        for k in ("w", "h"):
            v = re.search(rf'w:{k}="(\d+)"', m.group(0))
            if v:
                lay[k] = int(v.group(1))
    m = re.search(r"<w:pgMar\b[^>]*>", sect)
    if m:
        for k in ("top", "bottom", "left", "right", "header", "footer"):
            v = re.search(rf'w:{k}="(-?\d+)"', m.group(0))
            if v:
                lay[k] = abs(int(v.group(1)))
    lay["kop"] = punya_kop and "<w:headerReference" in sect
    lay["kaki"] = punya_kop and "<w:footerReference" in sect
    return lay


def isi_dokumen(title: str, info: dict, participants: list[str], roles: dict, lay: dict,
                halaman: int | None = None) -> str:
    text_w = lay["w"] - lay["left"] - lay["right"]
    atas = max(lay["top"], lay["header"] + _KOP_PERKIRAAN) if lay["kop"] else lay["top"]
    bawah = max(lay["bottom"], lay["footer"] + _KAKI_PERKIRAAN) if lay["kaki"] else lay["bottom"]
    tersedia = lay["h"] - atas - bawah

    kind = info.get("kind", "rapat")
    judul = judul_kegiatan(title, kind)
    fields = identitas(info)
    lebar_judul = len(judul.replace(".", "")) + 0.35 * judul.count(".")   # titik itu sempit
    baris_judul = 2 + math.ceil(lebar_judul / 42)
    baris_identitas = sum(len(v) for _, v in fields)
    blok = (baris_judul + baris_identitas + 1) * _BARIS_TEKS
    # Tinggi baris 1 cm bila muat; menyusut agar 20 baris selalu tetap di satu halaman.
    garis = (BARIS_PER_HALAMAN + 2) * _GARIS   # garis tabel ikut memakan tinggi
    tinggi = int((tersedia - blok - TINGGI_KEPALA - garis - _RUANG_AMAN) / BARIS_PER_HALAMAN)
    tinggi = max(400, min(tinggi, TINGGI_BARIS))

    tab = 2000
    semua = daftar_baris(participants, roles, halaman)
    out = []
    for h in range(0, len(semua), BARIS_PER_HALAMAN):
        out.append(_para(_runs("DAFTAR HADIR", bold=True, underline=True), jc="center",
                         break_before=h > 0))
        out.append(_para(_runs(judul, bold=True), jc="center"))
        out.append(_para(""))
        for label, values in fields:
            for k, v in enumerate(values):
                line = f"{label}\t:\t{v}" if k == 0 else f"\t\t{v}"
                out.append(_para(_runs(line), left=tab + 240, hanging=tab + 240,
                                 tabs=((tab, ""), (tab + 240, ""))))
        out.append(_para(""))
        out.append(_tabel(semua[h:h + BARIS_PER_HALAMAN], text_w, tinggi))
    # Word mewajibkan paragraf setelah tabel; dibuat sekecil mungkin agar tidak menambah halaman.
    out.append('<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>'
               '<w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>')
    return "".join(out)


def buat_daftar_hadir(title: str, info: dict, participants: list[str], roles: dict,
                      templat: Path | None, halaman: int | None = None) -> bytes:
    files = _baca_templat(templat) if templat else _docx_polos()
    doc = files["word/document.xml"].decode("utf-8")
    a = doc.index("<w:body>") + len("<w:body>")
    b = doc.rindex("<w:sectPr")
    body = isi_dokumen(title, info, participants, roles, _tata_letak(doc, templat is not None),
                       halaman)
    files["word/document.xml"] = (doc[:a] + body + doc[b:]).encode("utf-8")
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    return buf.getvalue()


def nama_berkas(title: str, info: dict) -> str:
    dasar = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|]+', " ", title or "")).strip() or \
        ("Acara" if info.get("kind") == "acara" else "Rapat")
    tgl = (info.get("date") or "")[:10]
    return f"Daftar Hadir - {dasar}{' - ' + tgl if tgl else ''}.docx"


def _baca_templat(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def _docx_polos() -> dict[str, bytes]:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    a = _A4
    return {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>').encode(),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/></Relationships>').encode(),
        "word/_rels/document.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/styles" Target="styles.xml"/></Relationships>').encode(),
        "word/styles.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {w}>'
            '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" '
            'w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'
            '<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="id-ID"/></w:rPr></w:rPrDefault>'
            '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
            '</w:pPrDefault></w:docDefaults></w:styles>').encode(),
        "word/document.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {w}><w:body>'
            f'<w:sectPr><w:pgSz w:w="{a["w"]}" w:h="{a["h"]}"/><w:pgMar w:top="{a["top"]}" '
            f'w:right="{a["right"]}" w:bottom="{a["bottom"]}" w:left="{a["left"]}" '
            f'w:header="{a["header"]}" w:footer="{a["footer"]}" w:gutter="0"/></w:sectPr>'
            '</w:body></w:document>').encode(),
    }
