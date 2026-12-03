"""Prompt untuk Claude (tahap 3).

Prompt hanya membawa bagian yang BERUBAH tiap kegiatan: data kegiatan,
pembicara + jabatan, dokumen yang diminta, dan transkrip. Bagian yang TETAP
(template notula, gaya rilis, aturan media sosial) ada di skill "Tukang Catat".
Aturan ketelitian ikut ditulis di prompt supaya tetap berlaku walau skill belum
terpasang.
"""

from __future__ import annotations

from datetime import date

OUTPUT_PROMPT = "prompt-claude.md"

# Urutan = urutan di daftar centang dan di prompt.
OUTPUTS: dict[str, str] = {
    "notula": "Notula resmi",
    "berita_acara": "Berita acara",
    "ringkasan": "Ringkasan isi sambutan / paparan",
    "rilis": "Rilis berita untuk website",
    "facebook": "Unggahan Facebook",
    "instagram": "Caption Instagram",
    "x_threads": "Utas X / Threads",
}

DEFAULT_OUTPUTS = {
    "rapat": ["notula"],
    "acara": ["ringkasan", "rilis", "facebook", "instagram", "x_threads"],
}

INFO_FIELDS = ("kind", "date", "place", "organizer", "leader", "scribe", "agenda")

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]


def tanggal_indonesia(iso: str) -> str:
    """'2026-12-10' -> 'Rabu, 10 Desember 2026'. Teks lain dikembalikan apa adanya."""
    try:
        d = date.fromisoformat(iso[:10])
    except (TypeError, ValueError):
        return iso or ""
    return f"{HARI[d.weekday()]}, {d.day} {BULAN[d.month - 1]} {d.year}"


def _cell(text: str) -> str:
    return (text or "").replace("|", "/").replace("\n", " ").strip() or "-"


def transcript_body(md: str) -> str:
    """Isi transkrip.md tanpa kepala (bagian sesudah garis '---' pertama)."""
    head, sep, body = md.partition("\n---\n")
    return body.strip() if sep else md.strip()


def build_prompt(session: dict, transcript_md: str, outputs: list[str], notes: str = "") -> str:
    info = session.get("info") or {}
    kind = info.get("kind") if info.get("kind") in DEFAULT_OUTPUTS else "rapat"
    acara = kind == "acara"
    src = session.get("source") or {}
    roles = session.get("roles") or {}
    chosen = [o for o in OUTPUTS if o in outputs] or DEFAULT_OUTPUTS[kind]

    # Tanggal: isian notulis; jika kosong, tanggal unggah YouTube atau tanggal rekam langsung.
    when = info.get("date") or ""
    if not when and src.get("type") == "youtube" and len(src.get("upload_date") or "") == 8:
        d = src["upload_date"]
        when = f"{d[:4]}-{d[4:6]}-{d[6:]}"
    if not when and src.get("type") not in ("file", "youtube"):
        when = (session.get("started_at") or "")[:10]

    L = ["Gunakan skill **Tukang Catat** untuk menyusun dokumen dari transkrip di bawah.", ""]

    L += ["## Kegiatan", f"- Jenis: {'Acara' if acara else 'Rapat'}",
          f"- {'Nama acara' if acara else 'Judul rapat'}: {session.get('title') or '[cek]'}",
          f"- Hari/tanggal: {tanggal_indonesia(when) if when else '[cek]'}",
          f"- Tempat: {info.get('place') or '[cek]'}"]
    if info.get("organizer"):
        L.append(f"- Penyelenggara / unit: {info['organizer']}")
    if not acara:
        L.append(f"- Pimpinan rapat: {info.get('leader') or '[cek]'}")
        if info.get("scribe"):
            L.append(f"- Notulis: {info['scribe']}")
    if info.get("agenda"):
        L.append("- Agenda (dari notulis):")
        L += [f"  {i}. {a.strip()}" for i, a in
              enumerate([a for a in info["agenda"].splitlines() if a.strip()], 1)]
    if src.get("type") == "youtube":
        L.append(f"- Sumber rekaman: video YouTube \"{src.get('title', '')}\" ({src.get('url', '')})")
    elif src.get("type") == "file":
        L.append(f"- Sumber rekaman: berkas {src.get('name', '')}")
    elif src.get("type") == "tab":
        L.append("- Sumber rekaman: audio siaran (direkam dari tab browser)")
    L.append(f"- Durasi rekaman: {_durasi(session.get('duration') or 0)}")
    L.append("")

    # Pembicara: yang benar-benar bicara di transkrip dulu, lalu peserta lain.
    spoken = [s["label"] for s in session.get("speakers", [])
              if s.get("talk_sec", 0) > 0]
    others = [p for p in session.get("participants", []) if p not in spoken]
    L += ["## Pembicara", "Nama di kolom pertama sama persis dengan label di transkrip.", ""]
    if acara:
        L += ["| Nama di transkrip | Jabatan | Bagian acara |", "|---|---|---|"]
    else:
        L += ["| Nama di transkrip | Jabatan |", "|---|---|"]
    for name in spoken:
        r = roles.get(name, {})
        jab = r.get("jabatan") or ("[belum diberi nama oleh notulis]" if _unnamed(name) else "[cek]")
        L.append(f"| {_cell(name)} | {_cell(jab)} |" + (f" {_cell(r.get('bagian', ''))} |" if acara else ""))
    if others:
        L += ["", "Peserta lain yang tercatat hadir tetapi tidak terdengar bicara: " +
              ", ".join(f"{p} ({roles[p]['jabatan']})" if roles.get(p, {}).get("jabatan") else p
                        for p in others) + "."]
    L.append("")

    L += ["## Dokumen yang diminta"]
    L += [f"{i}. {OUTPUTS[o]}" for i, o in enumerate(chosen, 1)]
    L.append("")

    if notes.strip():
        L += ["## Catatan dari notulis", notes.strip(), ""]

    L += ["## Aturan (tetap berlaku walau skill tidak tersedia)",
          "- Kutipan langsung hanya kalimat yang benar-benar ada di transkrip. Boleh dipendekkan "
          "dengan \"…\", tetapi tidak boleh diubah maknanya atau diperhalus.",
          "- Jangan mengarang nama, jabatan, angka, tanggal, tempat, atau keputusan. Yang tidak "
          "ada atau meragukan ditandai `[cek]`.",
          "- Transkrip dibuat mesin: nama orang dan istilah bisa salah dengar. Label `?` atau "
          "\"Pembicara N\" berarti pembicaranya belum pasti; jangan menebak siapa.",
          "- Semua hasil adalah **draf** yang akan diperiksa manusia sebelum dipakai atau diterbitkan.",
          "- Di akhir, buat daftar singkat semua tanda `[cek]` beserta alasannya.",
          ""]

    L += ["## Transkrip", "", transcript_body(transcript_md), ""]
    return "\n".join(L)


def _unnamed(label: str) -> bool:
    return label == "?" or label.startswith("Pembicara ")


def _durasi(sec: float) -> str:
    sec = int(round(sec))
    h, m = sec // 3600, sec % 3600 // 60
    if h:
        return f"{h} jam {m} menit"
    return f"{m} menit" if m else f"{sec} detik"
