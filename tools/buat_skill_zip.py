"""Kemas skill "Tukang Catat" menjadi .zip untuk diunggah ke claude.ai.

    python tools/buat_skill_zip.py            ->  dist/tukang-catat.zip

Isi folder skill/tukang-catat/ ikut dikemas, termasuk assets/ (templat Word
pribadi, tidak disimpan di repo publik) jika ada.
"""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skill" / "tukang-catat"
OUT = ROOT / "dist" / "tukang-catat.zip"


def main() -> None:
    if not (SKILL / "SKILL.md").exists():
        raise SystemExit(f"SKILL.md tidak ditemukan di {SKILL}")
    OUT.parent.mkdir(exist_ok=True)
    files = sorted(p for p in SKILL.rglob("*") if p.is_file() and not p.name.startswith("~$")
                   and "__pycache__" not in p.parts and p.suffix != ".pyc")
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, Path("tukang-catat") / p.relative_to(SKILL))
    print(f"{OUT}  ({len(files)} berkas)")
    for p in files:
        print("  ", p.relative_to(SKILL))


if __name__ == "__main__":
    main()
