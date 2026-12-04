"""Isi templat Word berkop UMBJM dengan dokumen (notula, berita acara, dll.).

Kop (header) dan alamat kampus (footer) diambil utuh dari templat; isi badan
dokumen diganti dengan blok-blok dari berkas JSON. Hanya pustaka standar Python.

    python scripts/buat_docx.py dokumen.json

dokumen.json:
{
  "template": "assets/templat-kop-umbjm.docx",   (relatif terhadap folder skill)
  "output": "/mnt/user-data/outputs/Notula Rapat Pimpinan.docx",
  "blocks": [
    {"type": "title", "text": "NOTULA RAPAT"},              tengah, tebal, bergaris bawah
    {"type": "center", "text": "Nomor: [cek]"},             tengah
    {"type": "paragraph", "text": "Isi... **tebal** ..."},  rata kanan-kiri; **...** = tebal
    {"type": "paragraph", "text": "Bismillahirrahmanirrahim.", "italic": true},
    {"type": "blank"},
    {"type": "fields", "items": [["Hari, tanggal", "Kamis, 10 Desember 2026"],
                                 ["Agenda", ["1. Evaluasi UTS", "2. Akreditasi"]]]},
    {"type": "heading", "text": "A. PEMBUKAAN"},            tebal, tetap bersama paragraf berikutnya
    {"type": "item", "marker": "1.", "text": "...", "level": 0, "bold": false},
                                                            level 0 = 1., 2. / level 1 = a., b.
    {"type": "table", "header": ["No", "Keputusan / tindak lanjut", "Penanggung jawab", "Tenggat"],
                      "rows": [["1", "...", "...", "..."]], "widths": [6, 50, 24, 20]},
    {"type": "signature", "place_date": "Barito Kuala, 10 Desember 2026",
                          "signers": [{"title": "Pimpinan Rapat,", "name": "Dr. ...", "id": ""},
                                      {"title": "Notulis,", "name": "...", "id": ""}]},
                                                            1 penanda tangan = kanan; 2 = kiri & kanan
    {"type": "pagebreak"}
  ]
}
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

TEXT_W = 9636          # lebar isi A4 dengan margin kiri/kanan 2 cm (twip)
FIELD_TAB = 2410       # posisi titik dua pada baris identitas
SIGN_LEFT = 5245       # indentasi blok tanda tangan kanan (seperti templat UMBJM)


def runs(text: str, bold=False, italic=False, underline=False) -> str:
    """Teks -> <w:r>; **...** menjadi tebal, \\t menjadi tab."""
    out = []
    for k, part in enumerate(re.split(r"(\*\*.+?\*\*)", text)):
        b = bold
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            part, b = part[2:-2], True
        rpr = ("<w:b/><w:bCs/>" if b else "") + ("<w:i/><w:iCs/>" if italic else "") + \
              ('<w:u w:val="single"/>' if underline else "")
        for j, piece in enumerate(part.split("\t")):
            if j:
                out.append(f"<w:r><w:rPr>{rpr}</w:rPr><w:tab/></w:r>")
            if piece:
                out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(piece)}</w:t></w:r>')
    return "".join(out)


def para(content: str, jc="both", left=0, hanging=0, after=0, tabs=(), keep=False) -> str:
    tab_xml = "".join(f'<w:tab w:val="left" w:pos="{t}"/>' for t in tabs)
    ind = f'<w:ind w:left="{left}" w:hanging="{hanging}"/>' if (left or hanging) else ""
    return (f'<w:p><w:pPr>{"<w:keepNext/>" if keep else ""}'
            f'{"<w:tabs>" + tab_xml + "</w:tabs>" if tabs else ""}'
            f'<w:spacing w:after="{after}" w:line="240" w:lineRule="auto"/>{ind}'
            f'<w:jc w:val="{jc}"/></w:pPr>{content}</w:p>')


def table(header, rows, widths=None, borders=True) -> str:
    ncol = len(header or rows[0])
    widths = widths or [1] * ncol
    tw = [round(TEXT_W * w / sum(widths)) for w in widths]
    tw[-1] = TEXT_W - sum(tw[:-1])
    edge = ('<w:{} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' if borders
            else '<w:{} w:val="nil"/>')
    bxml = "".join(edge.format(s) for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = [f'<w:tbl><w:tblPr><w:tblW w:w="{TEXT_W}" w:type="dxa"/><w:tblBorders>{bxml}</w:tblBorders>'
           '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="80" w:type="dxa"/>'
           '<w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{w}"/>' for w in tw) + "</w:tblGrid>"]
    all_rows = ([("h", header)] if header else []) + [("r", r) for r in rows]
    for kind, row in all_rows:
        cells = []
        for c, val in enumerate(row):
            if isinstance(val, str) and val.startswith("<w:p>"):
                body = val
            else:
                center = kind == "h" or (c == 0 and ncol > 2 and len(str(val)) <= 4)
                body = para(runs(str(val), bold=kind == "h"), jc="center" if center else "left")
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="E7E6E6"/>' if kind == "h" and borders else ""
            cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{tw[c]}" w:type="dxa"/>{shade}</w:tcPr>{body}</w:tc>')
        trpr = "<w:tblHeader/>" if kind == "h" else "<w:cantSplit/>"
        xml.append(f"<w:tr><w:trPr>{trpr}</w:trPr>{''.join(cells)}</w:tr>")
    xml.append("</w:tbl>")
    return "".join(xml)


def blank() -> str:
    return para("")


def signer_block(s: dict, place_date: str | None) -> str:
    out = [para(runs(place_date), jc="center")] if place_date is not None else []
    out.append(para(runs(s.get("title", "")), jc="center"))
    out += [blank(), blank(), blank()]
    out.append(para(runs(s.get("name", ""), bold=True, underline=True), jc="center"))
    if s.get("id"):
        out.append(para(runs(s["id"]), jc="center"))
    return "".join(out)


def render(block: dict) -> str:
    t = block.get("type")
    text = block.get("text", "")
    keep = block.get("keep", False)
    if t == "title":
        return para(runs(text, bold=True, underline=True), jc="center")
    if t == "center":
        return para(runs(text, bold=block.get("bold", False)), jc="center", keep=keep)
    if t == "paragraph":
        return para(runs(text, italic=block.get("italic", False)), after=block.get("after", 0), keep=keep)
    if t == "blank":
        return para("", keep=keep)
    if t == "heading":
        return para(runs(text, bold=True), keep=True)
    if t == "item":
        lvl = int(block.get("level", 0))
        left = 360 * (lvl + 1)
        return para(runs(f"{block.get('marker', '')}\t{text}", bold=block.get("bold", False)),
                    left=left, hanging=360, tabs=(left,), keep=block.get("bold", False))
    if t == "fields":
        out = []
        tabs = (FIELD_TAB, FIELD_TAB + 280)
        for label, value in block["items"]:
            values = value if isinstance(value, list) else [value]
            for k, v in enumerate(values):
                line = f"{label}\t:\t{v}" if k == 0 else f"\t\t{v}"
                out.append(para(runs(line), tabs=tabs, left=FIELD_TAB + 280, hanging=FIELD_TAB + 280))
        return "".join(out)
    if t == "table":
        return table(block.get("header"), block["rows"], block.get("widths"))
    if t == "signature":
        signers = block["signers"]
        pd = block.get("place_date")
        if len(signers) == 1:
            s = signers[0]
            parts = ([pd] if pd else []) + [s.get("title", "")]
            has_id = bool(s.get("id"))
            # Semua baris tanda tangan diikat (keepNext) agar tidak terbelah halaman.
            out = [para(runs(x), jc="center", left=SIGN_LEFT, keep=True) for x in parts]
            out += [para("", left=SIGN_LEFT, keep=True)] * 3
            out.append(para(runs(s.get("name", ""), bold=True, underline=True), jc="center",
                            left=SIGN_LEFT, keep=has_id))
            if has_id:
                out.append(para(runs(s["id"]), jc="center", left=SIGN_LEFT))
            return "".join(out)
        # dua penanda tangan: tempat/tanggal di atas kolom kanan
        left = (blank() if pd else "") + signer_block(signers[0], None)
        right = signer_block(signers[1], pd)
        return table(None, [[left, right]], [1, 1], borders=False)
    if t == "pagebreak":
        return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
    raise ValueError(f"Jenis blok tidak dikenal: {t}")


def build(spec: dict, base: Path) -> Path:
    tpl = Path(spec["template"])
    if not tpl.is_absolute():
        tpl = base / tpl
    out = Path(spec["output"])
    with zipfile.ZipFile(tpl) as z:
        files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    doc = files["word/document.xml"].decode("utf-8")
    a = doc.index("<w:body>") + len("<w:body>")
    b = doc.rindex("<w:sectPr")
    blocks = [dict(bl) for bl in spec["blocks"]]
    # Paragraf penutup (dan baris kosong) tepat sebelum tanda tangan ikut pindah halaman
    # bersama tanda tangan, supaya tanda tangan tidak tertinggal sendirian di halaman akhir.
    for i, bl in enumerate(blocks):
        if bl.get("type") != "signature":
            continue
        j, n_par = i - 1, 0
        while j >= 0 and blocks[j].get("type") in ("blank", "paragraph", "center") and n_par < 1:
            blocks[j]["keep"] = True
            n_par += blocks[j]["type"] != "blank"
            j -= 1
    body = "".join(render(bl) for bl in blocks)
    files["word/document.xml"] = (doc[:a] + body + doc[b:]).encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    return out


if __name__ == "__main__":
    spec_path = Path(sys.argv[1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    print(build(spec, Path(__file__).resolve().parent.parent))
