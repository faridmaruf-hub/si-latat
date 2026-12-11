"""Antrean transkripsi: satu transkripsi pada satu waktu, di proses terpisah.

Kenapa satu per satu: dua Whisper bersamaan di laptop lemah sama-sama melambat dan masing-masing
memakan ±2 GB RAM. Kenapa proses terpisah: notulis boleh merekam rapat berikutnya sementara
transkripsi rapat sebelumnya berjalan. Selama ada rekam langsung, proses server dinaikkan ke
prioritas di atas normal (`prioritas_rekam`), jadi Windows mendahulukan perekaman (VAD + sidik
suara real-time) di atas Whisper. Whisper sendiri tetap berprioritas normal: uji 11 Desember 2026
(laptop di baterai, aplikasi lain ±40% prosesor) memberi BelowNormal 629 dtk vs Normal 550 dtk,
karena prioritas rendah mengalah ke SEMUA aplikasi, bukan hanya ke perekaman. Bonus proses
terpisah: membatalkan = mematikan prosesnya (kemajuan tetap tersimpan di checkpoint), dan memori
model dilepas setelah selesai.

Status pekerjaan: queued (menunggu giliran) → running → done | error | cancelled.

Pekerjaan "ikuti" (transkripsi sambil merekam) menempati giliran selama rekaman berjalan dan
mengisi checkpoint. Bila transkripsi biasa diminta untuk sesi yang sama, pekerjaan ikuti
dihentikan (paling banyak satu jendela terbuang) dan transkripsi biasa didahulukan.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

LOG = "transkripsi.log"
Perintah = Callable[[Path, str, str, bool], list[str]]


def perintah_whisper(session_dir: Path, model: str, language: str, ikuti: bool = False) -> list[str]:
    return [sys.executable, "-m", "tukang_catat.transcribe", str(session_dir),
            "--model", model, "--language", language, "--progress-json",
            *(["--ikuti"] if ikuti else [])]


def _tanpa_jendela() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def prioritas_rekam(aktif: bool) -> None:
    """Naikkan prioritas proses ini selama rekam langsung berjalan (Windows)."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    above_normal, normal = 0x8000, 0x20
    k = ctypes.windll.kernel32
    # Handle harus 64-bit; tanpa restype ctypes memotongnya jadi int 32-bit (galat 6).
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k.SetPriorityClass(k.GetCurrentProcess(), above_normal if aktif else normal)


class AntreanTranskripsi:
    def __init__(self, cwd: Path, perintah: Perintah = perintah_whisper):
        self.cwd = cwd
        self.perintah = perintah
        self.jobs: dict[str, dict] = {}
        self._antre: list[str] = []
        self._proses: dict[str, subprocess.Popen] = {}
        self._berjalan: str | None = None   # sid yang sedang dikerjakan (sejak diambil dari antrean)
        self._kunci = threading.Condition()
        self._pekerja: threading.Thread | None = None

    # ------------------------------------------------------------ dipakai server
    def tambah(self, sid: str, session_dir: Path, model: str, language: str,
               ikuti: bool = False) -> dict:
        with self._kunci:
            job = self.jobs.get(sid)
            depan = False
            if job and job["status"] in ("queued", "running"):
                if ikuti or not job.get("ikuti"):
                    return self.status(sid)
                # Transkripsi biasa menggantikan "ikuti" yang masih berjalan / antre.
                if job["status"] == "queued":
                    self._antre.remove(sid)
                else:
                    job["batal"] = True
                    proc = self._proses.get(sid)
                    if proc and proc.poll() is None:
                        proc.terminate()
                    depan = True
            self.jobs[sid] = {"status": "queued", "progress": 0.0, "message": "", "error": None,
                              "dir": session_dir, "model": model, "language": language,
                              "ikuti": ikuti}
            if depan:
                self._antre.insert(0, sid)
            else:
                self._antre.append(sid)
            if self._pekerja is None:
                self._pekerja = threading.Thread(target=self._kerja, daemon=True)
                self._pekerja.start()
            self._kunci.notify()
            return self.status(sid)

    def status(self, sid: str) -> dict | None:
        with self._kunci:
            job = self.jobs.get(sid)
            if job is None:
                return None
            out = {k: v for k, v in job.items() if k not in ("dir", "language", "batal")}
            if job["status"] == "queued":
                depan = self._antre.index(sid) if sid in self._antre else 0
                berjalan = 1 if self._berjalan else 0
                out["position"] = depan + berjalan
                out["message"] = (f"Menunggu giliran: {depan + berjalan} transkripsi lain di depan."
                                  if depan + berjalan else "Menyiapkan...")
            return out

    def batal(self, sid: str) -> dict | None:
        with self._kunci:
            job = self.jobs.get(sid)
            if job is None:
                return None
            if job["status"] == "queued":
                self._antre.remove(sid)
                job.update(status="cancelled", message="Dibatalkan sebelum dimulai.")
            elif job["status"] == "running":
                job["batal"] = True
                proc = self._proses.get(sid)
                if proc and proc.poll() is None:
                    proc.terminate()
        return self.status(sid)

    def hentikan_semua(self) -> None:
        """Server ditutup: hentikan proses transkripsi (kemajuannya tersimpan di checkpoint).
        Di aplikasi desktop, Job Object Windows juga mematikannya bila server mati mendadak."""
        with self._kunci:
            self._antre.clear()
            for proc in self._proses.values():
                if proc.poll() is None:
                    proc.terminate()

    def sibuk(self) -> bool:
        with self._kunci:
            return bool(self._antre or self._berjalan)

    # ------------------------------------------------------------- pekerja
    def _kerja(self) -> None:
        while True:
            with self._kunci:
                while not self._antre:
                    self._kunci.wait()
                sid = self._antre.pop(0)
                self._berjalan = sid
                job = self.jobs[sid]
                job.update(status="running", message="Menyiapkan...")
            try:
                self._jalankan(sid, job)
            except Exception as e:  # noqa: BLE001
                job.update(status="error", error=f"Transkripsi tidak bisa dijalankan: {e}")
            finally:
                with self._kunci:
                    self._proses.pop(sid, None)
                    self._berjalan = None

    def _jalankan(self, sid: str, job: dict) -> None:
        d: Path = job["dir"]
        with open(d / LOG, "w", encoding="utf-8") as log:
            proc = subprocess.Popen(
                self.perintah(d, job["model"], job["language"], job["ikuti"]), cwd=self.cwd,
                stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", errors="replace",
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
                **_tanpa_jendela())
            with self._kunci:
                self._proses[sid] = proc
                if job.get("batal"):
                    proc.terminate()
            with proc.stdout:
                for line in proc.stdout:
                    try:
                        msg = json.loads(line)
                        job["progress"], job["message"] = float(msg["p"]), str(msg["m"])
                    except (ValueError, KeyError, TypeError):
                        pass
            code = proc.wait()
        if job.pop("batal", False):
            job.update(status="cancelled",
                       message="Dibatalkan. Bagian yang sudah selesai tersimpan; bisa dilanjutkan nanti.")
        elif code == 0:
            job.update(status="done", progress=1.0, message="Selesai")
        else:
            ekor = (d / LOG).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]
            job.update(status="error", error=" ".join(ekor) or f"proses berhenti (kode {code})")
