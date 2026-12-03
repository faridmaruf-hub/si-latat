"""Impor rekaman: file (mp3/m4a/wav/video...) atau link YouTube -> WAV 16 kHz mono.

File dibaca dengan PyAV (`av`) langsung. Jangan pakai `faster_whisper.decode_audio`:
tidak cocok dengan PyAV 19. Audio YouTube diunduh dengan yt-dlp (audio saja,
tanpa ffmpeg), lalu dibaca dengan cara yang sama.
"""

from __future__ import annotations

import re
import wave
from pathlib import Path
from typing import Callable

import numpy as np

SAMPLE_RATE = 16000
PEAK_HOP = 800  # satu titik gelombang per 50 ms

Progress = Callable[[float, str], None]

YOUTUBE_RE = re.compile(
    r"^(https?://)?((www|m|music)\.)?(youtube\.com|youtu\.be)/", re.IGNORECASE)


class ImporGagal(Exception):
    """Kesalahan yang pesannya layak ditampilkan ke pengguna."""


def is_youtube(url: str) -> bool:
    return bool(YOUTUBE_RE.match(url.strip()))


# ------------------------------------------------------------------ dekode
def decode_to_wav(src: Path, dst: Path, progress: Progress = lambda p, m: None) -> float:
    """Ubah berkas audio/video apa pun ke WAV 16 kHz mono 16-bit. Kembalikan durasi (dtk)."""
    import av

    try:
        container = av.open(str(src))
    except Exception as e:  # noqa: BLE001
        raise ImporGagal(f"Berkas tidak bisa dibaca sebagai audio ({e}).") from e
    with container:
        if not container.streams.audio:
            raise ImporGagal("Berkas ini tidak berisi suara.")
        stream = container.streams.audio[0]
        total = float(container.duration / av.time_base) if container.duration else 0.0
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        written = 0
        last_report = 0.0
        with wave.open(str(dst), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(SAMPLE_RATE)

            def write(frames) -> None:
                nonlocal written
                for f in frames:
                    data = f.to_ndarray().reshape(-1).astype("<i2")
                    out.writeframes(data.tobytes())
                    written += data.size

            try:
                for frame in container.decode(stream):
                    write(resampler.resample(frame))
                    sec = written / SAMPLE_RATE
                    if total and sec - last_report >= 30:
                        last_report = sec
                        progress(min(sec / total, 1.0), "Mengubah ke WAV 16 kHz...")
            except av.error.InvalidDataError:
                pass  # ekor berkas rusak (umum pada rekaman HP yang terpotong): pakai yang sudah terbaca
            write(resampler.resample(None))
    if written < SAMPLE_RATE:
        raise ImporGagal("Rekaman terlalu pendek atau kosong.")
    return written / SAMPLE_RATE


# ---------------------------------------------------------------- YouTube
def download_youtube(url: str, workdir: Path, progress: Progress = lambda p, m: None) -> tuple[Path, dict]:
    """Unduh audio saja dari YouTube. Kembalikan (path berkas, info ringkas)."""
    try:
        import yt_dlp
    except ImportError as e:
        raise ImporGagal("yt-dlp belum terpasang. Tutup aplikasi lalu jalankan ulang "
                         "'Jalankan Tukang Catat.bat' agar dipasang otomatis.") from e

    def hook(d: dict) -> None:
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            got = d.get("downloaded_bytes") or 0
            mb = got / 1e6
            if total:
                progress(got / total, f"Mengunduh audio YouTube: {mb:.0f} / {total / 1e6:.0f} MB")
            else:
                progress(0.0, f"Mengunduh audio YouTube: {mb:.0f} MB")

    opts = {
        # Audio saja, tanpa konversi (tidak butuh ffmpeg); m4a paling mudah dibaca.
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": str(workdir / "sumber.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
    }
    progress(0.0, "Membaca informasi video...")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist":
                raise ImporGagal("Link ini daftar putar. Tempel link satu video saja.")
            if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
                raise ImporGagal("Siaran ini masih berlangsung atau belum dimulai. Tunggu "
                                 "siaran selesai, lalu tempel link-nya lagi.")
            info = ydl.process_ie_result(info, download=True)
            path = Path(ydl.prepare_filename(info))
    except ImporGagal:
        raise
    except Exception as e:  # noqa: BLE001
        raise ImporGagal(_pesan_ytdlp(str(e))) from e
    if not path.exists():
        found = sorted(workdir.glob("sumber.*"))
        if not found:
            raise ImporGagal("Audio YouTube tidak berhasil diunduh.")
        path = found[0]
    meta = {
        "title": info.get("title") or "",
        "channel": info.get("channel") or info.get("uploader") or "",
        "upload_date": info.get("upload_date") or "",
        "duration": info.get("duration") or 0,
        "url": info.get("webpage_url") or url,
    }
    return path, meta


def _pesan_ytdlp(err: str) -> str:
    low = err.lower()
    if "private" in low or "sign in" in low or "members" in low:
        return "Video ini privat atau perlu login. Saat ini hanya video publik/unlisted yang didukung."
    if "unavailable" in low or "removed" in low:
        return "Video tidak tersedia (dihapus atau dibatasi wilayah)."
    if "getaddrinfo" in low or "network" in low or "timed out" in low or "connection" in low:
        return "Tidak bisa terhubung ke YouTube. Periksa koneksi internet."
    return ("Gagal mengambil audio YouTube. Jika sebelumnya berhasil, mungkin yt-dlp perlu "
            f"diperbarui (jalankan ulang 'Jalankan Tukang Catat.bat'). Rincian: {err[:300]}")


# --------------------------------------------------------------- gelombang
def compute_peaks(wav_path: Path, hop: int = PEAK_HOP) -> bytes:
    """Puncak gelombang (0-255) tiap `hop` sampel, untuk digambar di pratinjau."""
    data = read_wav_int16(wav_path)
    n = data.size // hop
    if n == 0:
        return b""
    blocks = np.abs(data[: n * hop].reshape(n, hop).astype(np.int32)).max(axis=1)
    # Skala akar agar suara pelan tetap terlihat.
    peaks = np.sqrt(blocks / 32768.0) * 255
    return np.clip(peaks, 0, 255).astype(np.uint8).tobytes()


def read_wav_int16(path: Path) -> np.ndarray:
    """WAV 16-bit mono sebagai memmap (tidak memuat seluruh file ke memori)."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError("WAV harus mono 16-bit")
        n = w.getnframes()
    size = path.stat().st_size
    offset = size - n * 2  # header WAV ada di depan
    return np.memmap(path, dtype="<i2", mode="r", offset=offset, shape=(n,))
