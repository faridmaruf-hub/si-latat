"""Server lokal Si Latat (FastAPI). Hanya mendengarkan di 127.0.0.1."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import numpy as np
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .antrean import AntreanTranskripsi, prioritas_rekam
from .daftar_hadir import (KOP_KUSTOM, TemplatTidakSah, buat_daftar_hadir, cari_templat,
                           nama_berkas, periksa_templat)
from .file_session import FileSession
from .impor import ImporGagal, decode_to_wav, download_youtube, is_youtube
from .session import Models, Session
from .prompt import INFO_FIELDS, OUTPUT_PROMPT, OUTPUTS, build_prompt
from .transcribe import OUTPUT_JSON, OUTPUT_MD, read_checkpoint

ROOT = Path(__file__).resolve().parent.parent
WEB = Path(__file__).resolve().parent / "web"
RECORDINGS = Path(os.environ.get("TUKANG_CATAT_DATA", ROOT / "recordings"))
# Aplikasi desktop menaruh model di folder pengguna (folder instalasi bisa hanya-baca).
MODELS_DIR = Path(os.environ.get("TUKANG_CATAT_MODELS", ROOT / "models"))
DOWNLOADABLE = {OUTPUT_MD, OUTPUT_JSON, OUTPUT_PROMPT, "audio.wav", "session.json"}

app = FastAPI(title="Si Latat")
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def no_stale_ui(request: Request, call_next):
    """Tampilan (HTML/CSS/JS) selalu diperiksa ulang ke server (ETag, murah).

    Tanpa ini WebView2 di aplikasi desktop menyimpan halaman lama dengan cache heuristik,
    sehingga setelah pembaruan aplikasi tombol baru tidak muncul sampai Ctrl+F5.
    """
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response

_models: Models | None = None
SESSIONS: dict[str, Session] = {}
ANTREAN = AntreanTranskripsi(ROOT)   # transkripsi satu per satu, proses terpisah prioritas rendah
app.router.on_shutdown.append(ANTREAN.hentikan_semua)
WS_AKTIF: dict[str, int] = {}        # sid -> jumlah jendela yang tersambung
IMPORTS: dict[str, dict] = {}


def models() -> Models:
    global _models
    if _models is None:
        _models = Models(MODELS_DIR)
    return _models


def get_session(sid: str) -> Session:
    sess = SESSIONS.get(sid)
    if sess is None:
        raise HTTPException(404, "Sesi tidak ditemukan")
    return sess


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/api/tentang")
def tentang() -> dict:
    """Versi aplikasi untuk dialog Tentang."""
    return {"version": __version__}


# Sama dengan endpoint pembaru aplikasi desktop (tauri.conf.json); bisa diganti untuk uji.
PEMBARUAN_URL = os.environ.get(
    "TUKANG_CATAT_PEMBARUAN_URL",
    "https://github.com/faridmaruf-hub/si-latat/releases/latest/download/latest.json")
LAYAR_PEMBUKA = os.environ.get("TUKANG_CATAT_LAYAR_PEMBUKA", "")   # diisi aplikasi desktop
_PEMBARUAN: dict = {"t": 0.0, "data": None}


def _versi(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


@app.get("/api/pembaruan")
def cek_pembaruan(paksa: bool = False) -> dict:
    """Apakah ada versi baru di rilis GitHub? Hanya membaca latest.json (tanpa data apa pun
    dari komputer ini). Hasil disimpan sejam agar pengecekan berkala tidak membebani."""
    import time
    import urllib.request

    if paksa or time.time() - _PEMBARUAN["t"] > 3600 or _PEMBARUAN["data"] is None:
        try:
            req = urllib.request.Request(PEMBARUAN_URL, headers={"User-Agent": "Si-Latat"})
            with urllib.request.urlopen(req, timeout=6) as r:
                rilis = json.loads(r.read())
            _PEMBARUAN["data"] = {"terbaru": str(rilis["version"]), "catatan": rilis.get("notes", "")}
            _PEMBARUAN["t"] = time.time()
        except Exception:  # noqa: BLE001
            return {"sekarang": __version__, "ada": False, "galat": "Tidak bisa menghubungi server "
                    "pembaruan. Periksa sambungan internet."}
    d = _PEMBARUAN["data"]
    ada = _versi(d["terbaru"]) > _versi(__version__)
    return {"sekarang": __version__, "terbaru": d["terbaru"], "ada": ada,
            "catatan": d["catatan"] if ada else "",
            "perbarui_url": f"{LAYAR_PEMBUKA}?perbarui=1" if ada and LAYAR_PEMBUKA else None,
            "halaman": "https://github.com/faridmaruf-hub/si-latat/releases/latest",
            # Memperbarui menutup aplikasi: jangan selama ada rekaman di jendela mana pun.
            "merekam": any(s.live and s.recording and WS_AKTIF.get(k) for k, s in SESSIONS.items())}


class NewSession(BaseModel):
    title: str = ""
    participants: list[str] = []
    threshold: float = 0.65
    source: dict | None = None   # rekam langsung: None = mikrofon, {"type": "tab"} = audio tab
    info: dict = {}              # jenis kegiatan, tanggal, tempat, penyelenggara, ...
    pratranskripsi: dict | None = None   # rekam langsung: {"model", "language"} = sambil merekam
    roles: dict[str, dict] = {}  # nama -> {"jabatan", "bagian"}


def new_sid() -> str:
    sid = datetime.now().strftime("%Y%m%d-%H%M%S")
    n = 2
    while sid in SESSIONS or (RECORDINGS / sid).exists():
        sid = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{n}"
        n += 1
    return sid


def clamp_threshold(v: float) -> float:
    return min(max(v, 0.3), 0.95)


def clean_info(info: dict) -> dict:
    out = {k: str(info[k]).strip() for k in INFO_FIELDS if info.get(k) is not None}
    if out.get("kind") not in ("rapat", "acara"):
        out["kind"] = "rapat"
    return out


def clean_roles(roles: dict) -> dict:
    out = {}
    for name, r in roles.items():
        r = {k: str(r.get(k, "")).strip() for k in ("jabatan", "bagian")}
        if name.strip() and any(r.values()):
            out[name.strip()] = r
    return out


def _rekaman_berjalan() -> Session | None:
    """Rekam langsung yang masih berjalan di jendela lain. Sesi rekam yang jendelanya tidak
    pernah tersambung (mis. izin mikrofon ditolak) dihentikan saja agar tidak menghalangi."""
    for sid, s in list(SESSIONS.items()):
        if s.live and s.recording:
            if WS_AKTIF.get(sid):
                return s
            s.stop()
    return None


def _pulihkan_prioritas() -> None:
    if not any(s.live and s.recording for s in SESSIONS.values()):
        prioritas_rekam(False)


@app.post("/api/sessions")
def create_session(body: NewSession) -> dict:
    # Satu mikrofon, satu rekaman: rekaman kedua bersamaan hanya membebani laptop.
    other = _rekaman_berjalan()
    if other is not None:
        raise HTTPException(409, f"Sedang ada rekaman berjalan di jendela lain (\"{other.title}\"). "
                                 "Hentikan rekaman itu dulu.")
    sid = new_sid()
    sess = Session(sid, RECORDINGS, models(), body.title, body.participants,
                   threshold=clamp_threshold(body.threshold),
                   info=clean_info(body.info), roles=clean_roles(body.roles))
    if body.source and body.source.get("type") == "tab":
        sess.source = {"type": "tab"}
    pra = body.pratranskripsi or {}
    if pra.get("model") in MODELS_WHISPER:
        lang = str(pra.get("language", "auto"))
        sess.pratranskripsi = {"model": pra["model"],
                               "language": lang if re.fullmatch(r"auto|[a-z]{2,3}", lang) else "auto"}
        sess.save()
        # Mulai mengikuti rekaman: menunggu giliran bila ada transkripsi lain yang sedang berjalan.
        ANTREAN.tambah(sid, sess.dir, sess.pratranskripsi["model"],
                       sess.pratranskripsi["language"], ikuti=True)
    SESSIONS[sid] = sess
    return {"sid": sid}


# ------------------------------------------------------- impor file / YouTube
class NewImport(NewSession):
    kind: str = "file"        # "file" atau "youtube"
    url: str = ""
    filename: str = ""


@app.post("/api/imports")
def create_import(body: NewImport) -> dict:
    if body.kind == "youtube":
        if not is_youtube(body.url):
            raise HTTPException(400, "Itu bukan link YouTube. Contoh: https://www.youtube.com/watch?v=...")
        source = {"type": "youtube", "url": body.url.strip()}
    elif body.kind == "file":
        if not body.filename:
            raise HTTPException(400, "Nama berkas kosong")
        source = {"type": "file", "name": Path(body.filename).name}
    else:
        raise HTTPException(400, "Jenis impor tidak dikenal")
    sid = new_sid()
    sess = FileSession(sid, RECORDINGS, models(), body.title, body.participants,
                       threshold=clamp_threshold(body.threshold), source=source,
                       info=clean_info(body.info), roles=clean_roles(body.roles))
    sess.title_auto = not body.title.strip()   # judul diambil dari video / nama berkas
    sess.save()   # tercatat di disk sejak awal (bisa dibuka ulang bila aplikasi mati saat impor)
    SESSIONS[sid] = sess
    IMPORTS[sid] = {"status": "waiting", "progress": 0.0, "message": "", "error": None}
    if body.kind == "youtube":
        _start_import(sess, None)
    return {"sid": sid}


@app.put("/api/imports/{sid}/upload")
async def upload_import(sid: str, request: Request) -> dict:
    """Berkas dikirim apa adanya di badan permintaan (tanpa multipart)."""
    sess = get_session(sid)
    job = IMPORTS.get(sid)
    if not isinstance(sess, FileSession) or not job or job["status"] != "waiting":
        raise HTTPException(409, "Sesi ini tidak menunggu berkas")
    job.update(status="running", message="Menerima berkas...")
    src = sess.dir / ("sumber" + Path(sess.source.get("name", "")).suffix.lower())
    with open(src, "wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
    _start_import(sess, src)
    return job


def _start_import(sess: FileSession, src: Path | None) -> None:
    job = IMPORTS[sess.sid]
    job.update(status="running", progress=0.0, message="Menyiapkan...")

    def stage(lo: float, hi: float):
        def report(p: float, message: str) -> None:
            job["progress"], job["message"] = round(lo + (hi - lo) * p, 3), message
        return report

    def work() -> None:
        nonlocal src
        try:
            youtube = src is None
            if youtube:
                src, meta = download_youtube(sess.source["url"], sess.dir, stage(0.0, 0.25))
                sess.source.update(meta)
                if sess.title_auto and meta["title"]:
                    sess.title = meta["title"]
            elif sess.title_auto:
                sess.title = Path(sess.source["name"]).stem
            sess.save()
            lo = 0.25 if youtube else 0.0
            decode_to_wav(src, sess.wav_path, stage(lo, lo + 0.1))
            src.unlink(missing_ok=True)  # cukup simpan WAV-nya
            sess.analyze(stage(lo + 0.1, 1.0))
            job.update(status="done", progress=1.0, message="Selesai")
        except ImporGagal as e:
            job.update(status="error", error=str(e))
        except Exception as e:  # noqa: BLE001
            job.update(status="error", error=f"Kesalahan tak terduga: {e}")

    threading.Thread(target=work, daemon=True).start()


@app.get("/api/imports/{sid}")
def import_status(sid: str) -> dict:
    job = IMPORTS.get(sid)
    if job is None:
        raise HTTPException(404, "Impor tidak ditemukan")
    return job


@app.websocket("/ws/{sid}")
async def ws_session(ws: WebSocket, sid: str) -> None:
    await ws.accept()
    sess = SESSIONS.get(sid)
    if sess is None:
        await ws.close(code=4404)
        return
    WS_AKTIF[sid] = WS_AKTIF.get(sid, 0) + 1
    if sess.recording:
        prioritas_rekam(True)
    await ws.send_json(sess.state())
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                samples = np.frombuffer(msg["bytes"], dtype="<f4")
                for ev in await asyncio.to_thread(sess.feed, samples):
                    await ws.send_json(ev)
                continue
            data = json.loads(msg.get("text") or "{}")
            kind = data.get("type")
            if kind in ("override", "undo"):
                # Tombol channel ditekan / batalkan koreksi terakhir.
                if kind == "override":
                    target = data.get("target")
                    target = int(target) if isinstance(target, int) else (
                        str(target) if target else None)
                    if isinstance(sess, FileSession):  # koreksi dari posisi playhead
                        events = await asyncio.to_thread(sess.override, target, data.get("t"))
                    else:
                        events = await asyncio.to_thread(sess.override, target)
                else:
                    events = await asyncio.to_thread(sess.undo)
                for ev in events:
                    await ws.send_json(ev)
                continue
            if kind == "add_participant":
                sess.add_participant(str(data.get("name", "")))
            elif kind == "label":
                sess.label(int(data["speaker_id"]), str(data["name"]))
            elif kind == "reassign":
                sess.reassign(int(data["segment_id"]), str(data["name"]))
            elif kind == "threshold":
                sess.tracker.threshold = min(max(float(data["value"]), 0.3), 0.95)
            elif kind == "stop":
                await asyncio.to_thread(sess.stop)
                _pulihkan_prioritas()
            await ws.send_json(sess.state())
    except WebSocketDisconnect:
        pass
    finally:
        WS_AKTIF[sid] = WS_AKTIF.get(sid, 1) - 1
        # Jika browser tertutup di tengah rapat, simpan apa yang sudah terekam.
        if sess.recording:
            await asyncio.to_thread(sess.stop)
        _pulihkan_prioritas()


@app.get("/api/sessions/{sid}/clip/{speaker_id}")
def speaker_clip(sid: str, speaker_id: int) -> Response:
    data = get_session(sid).clip_wav(speaker_id)
    if data is None:
        raise HTTPException(404, "Tidak ada contoh suara")
    return Response(data, media_type="audio/wav")


MODELS_WHISPER = {"tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"}


class TranscribeRequest(BaseModel):
    model: str = "large-v3-turbo"
    language: str = "auto"


@app.post("/api/sessions/{sid}/transcribe")
def start_transcribe(sid: str, body: TranscribeRequest) -> dict:
    sess = get_session(sid)
    if sess.recording:
        raise HTTPException(409, "Hentikan rekaman dulu")
    if isinstance(sess, FileSession) and not sess.analyzed:
        raise HTTPException(409, "Rekaman belum selesai dianalisis")
    if body.model not in MODELS_WHISPER:
        raise HTTPException(400, "Model tidak dikenal")
    if body.language != "auto" and not re.fullmatch(r"[a-z]{2,3}", body.language):
        raise HTTPException(400, "Kode bahasa tidak sah")
    return ANTREAN.tambah(sid, sess.dir, body.model, body.language)


@app.post("/api/sessions/{sid}/transcribe/batal")
def cancel_transcribe(sid: str) -> dict:
    return ANTREAN.batal(sid) or {"status": "idle"}


class PromptRequest(BaseModel):
    info: dict = {}
    roles: dict[str, dict] = {}
    outputs: list[str] = []
    notes: str = ""


@app.post("/api/sessions/{sid}/prompt")
def make_prompt(sid: str, body: PromptRequest) -> dict:
    """Simpan data kegiatan & jabatan terbaru, lalu susun prompt untuk Claude."""
    sess = get_session(sid)
    md = sess.dir / OUTPUT_MD
    if not md.exists():
        raise HTTPException(409, "Transkripsi belum selesai")
    sess.info.update(clean_info({**sess.info, **body.info}))
    sess.roles = clean_roles(body.roles) if body.roles else sess.roles
    sess.info["outputs"] = ",".join(o for o in body.outputs if o in OUTPUTS)
    sess.info["notes"] = body.notes.strip()
    sess.save()
    text = build_prompt(json.loads((sess.dir / "session.json").read_text(encoding="utf-8")),
                        md.read_text(encoding="utf-8"), body.outputs, body.notes)
    (sess.dir / OUTPUT_PROMPT).write_text(text, encoding="utf-8")
    return {"prompt": text, "words": len(text.split())}


@app.get("/api/sessions/{sid}/transcribe")
def transcribe_status(sid: str) -> dict:
    job = ANTREAN.status(sid)
    if job and job.get("ikuti"):
        job = None   # transkripsi sambil merekam: bagi pengguna, transkripsinya belum dimulai
    if job and job["status"] in ("queued", "running"):
        return job
    d = get_session(sid).dir
    # Transkripsi yang terhenti (aplikasi ditutup / laptop mati / dibatalkan) bisa dilanjutkan.
    base = job if job and job["status"] in ("done", "error") else {"status": "idle"}
    if job and job["status"] == "cancelled":
        base = {**base, "message": job["message"]}
    return {**base, "has_transcript": (d / OUTPUT_MD).exists(),
            "partial": None if base["status"] == "done" else read_checkpoint(d)}


# --------------------------------------------------- rekaman tersimpan (buka ulang)
SID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}(-[0-9]+)?$")


def _wav_seconds(path: Path) -> float:
    try:
        return max(0.0, (path.stat().st_size - 44) / 32000)   # 16 kHz, 16 bit, mono
    except OSError:
        return 0.0


def _session_status(sid: str, d: Path, meta: dict) -> tuple[str, float | None]:
    sess, job, imp = SESSIONS.get(sid), ANTREAN.status(sid), IMPORTS.get(sid)
    if job and job.get("ikuti"):
        job = None
    if sess is not None and sess.recording:
        return "merekam", None
    if imp and imp["status"] == "running":
        return "dianalisis", imp["progress"]
    if job and job["status"] == "running":
        return "ditranskripsi", job["progress"]
    if job and job["status"] == "queued":
        return "antre", None
    partial = read_checkpoint(d)
    if partial:
        return "transkripsi terhenti", partial["progress"]
    if (d / OUTPUT_MD).exists():
        return "selesai", None
    if not meta or meta.get("recording"):
        return "terputus", None
    if meta.get("mode") == "file" and not meta.get("analyzed"):
        return "belum dianalisis", None
    return "belum ditranskripsi", None


@app.get("/api/riwayat")
def riwayat() -> list[dict]:
    """Semua sesi di folder rekaman, terbaru dulu (juga yang dibuat sebelum aplikasi dibuka)."""
    out = []
    if not RECORDINGS.exists():
        return out
    for d in sorted(RECORDINGS.iterdir(), reverse=True):
        if not d.is_dir() or not SID_RE.match(d.name) or not (d / "audio.wav").exists():
            continue
        meta = {}
        with contextlib.suppress(OSError, ValueError):
            meta = json.loads((d / "session.json").read_text(encoding="utf-8"))
        status, progress = _session_status(d.name, d, meta)
        out.append({"sid": d.name, "title": meta.get("title") or "Rekaman tanpa judul",
                    "started_at": meta.get("started_at") or d.name,
                    "mode": "live" if meta.get("mode", "live") == "live" or meta.get("rekam_langsung")
                    else "file", "duration": round(_wav_seconds(d / "audio.wav")),
                    "status": status, "progress": progress})
    return out


@app.post("/api/sessions/{sid}/buka")
def open_saved(sid: str) -> dict:
    """Buka sesi dari disk sebagai sesi berkas (pratinjau + koreksi + transkripsi).
    Kemajuan dipantau lewat GET /api/imports/{sid}, sama dengan impor."""
    if not SID_RE.match(sid) or not (RECORDINGS / sid / "audio.wav").exists():
        raise HTTPException(404, "Rekaman tidak ditemukan")
    sess = SESSIONS.get(sid)
    if sess is not None and sess.recording:
        raise HTTPException(409, "Sesi ini sedang merekam")
    imp = IMPORTS.get(sid)
    if imp and imp["status"] == "running":
        return imp
    if isinstance(sess, FileSession) and sess.analyzed:
        IMPORTS[sid] = {"status": "done", "progress": 1.0, "message": "Selesai", "error": None}
        return IMPORTS[sid]
    job = {"status": "running", "progress": 0.0, "message": "Membuka rekaman...", "error": None}
    IMPORTS[sid] = job

    def report(p: float, message: str) -> None:
        job["progress"], job["message"] = round(p, 3), message

    def work() -> None:
        try:
            SESSIONS[sid] = FileSession.restore(sid, RECORDINGS, models(), report)
            job.update(status="done", progress=1.0, message="Selesai")
        except Exception as e:  # noqa: BLE001
            job.update(status="error", error=f"Rekaman tidak bisa dibuka: {e}")

    threading.Thread(target=work, daemon=True).start()
    return job


@app.get("/api/sessions/{sid}/audio")
def session_audio(sid: str) -> FileResponse:
    """Audio untuk pemutar pratinjau (tanpa header unduhan; mendukung Range untuk lompat)."""
    path = get_session(sid).dir / "audio.wav"
    if not path.exists():
        raise HTTPException(404, "Audio belum ada")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/sessions/{sid}/peaks")
def session_peaks(sid: str) -> Response:
    """Puncak gelombang (uint8, 20 per detik). Disajikan langsung, bukan sebagai
    berkas unduhan: Edge memblokir unduhan .bin yang diambil lewat fetch."""
    path = get_session(sid).dir / "peaks.bin"
    if not path.exists():
        raise HTTPException(404, "Gelombang belum ada")
    return Response(path.read_bytes(), media_type="application/octet-stream")


# ------------------------------------------- daftar hadir & templat kop (.docx)
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ATTENDANCE: dict[str, tuple[str, bytes]] = {}   # token -> (nama berkas, isi); disimpan di memori


class AttendanceRequest(BaseModel):
    title: str = ""
    participants: list[str] = []
    info: dict = {}
    roles: dict[str, dict] = {}
    pages: int | None = None     # jumlah halaman (20 baris/halaman); None = otomatis


def kop_status() -> dict:
    path, sumber = cari_templat(RECORDINGS)
    return {"sumber": sumber, "nama": path.name if path else ""}


@app.post("/api/daftar-hadir")
def make_attendance(body: AttendanceRequest) -> dict:
    info = clean_info(body.info)
    tpl, _ = cari_templat(RECORDINGS)
    data = buat_daftar_hadir(body.title, info, body.participants, clean_roles(body.roles), tpl,
                             body.pages)
    token = secrets.token_urlsafe(12)
    if len(ATTENDANCE) > 20:
        ATTENDANCE.pop(next(iter(ATTENDANCE)))
    ATTENDANCE[token] = (nama_berkas(body.title, info), data)
    return {"url": f"/api/daftar-hadir/{token}", **kop_status()}


@app.get("/api/daftar-hadir/{token}")
def download_attendance(token: str) -> Response:
    if token not in ATTENDANCE:
        raise HTTPException(404, "Daftar hadir sudah kedaluwarsa; buat ulang")
    name, data = ATTENDANCE[token]
    disp = f"attachment; filename=\"Daftar-Hadir.docx\"; filename*=UTF-8''{quote(name)}"
    return Response(data, media_type=DOCX, headers={"Content-Disposition": disp})


@app.get("/api/templat-kop")
def get_kop() -> dict:
    return kop_status()


@app.put("/api/templat-kop")
async def put_kop(request: Request) -> dict:
    """Templat Word pengguna (berkas mentah di badan permintaan) menggantikan kop bawaan."""
    data = await request.body()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "Templat terlalu besar (maksimal 20 MB)")
    try:
        periksa_templat(data)
    except TemplatTidakSah as e:
        raise HTTPException(400, str(e)) from None
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    (RECORDINGS / KOP_KUSTOM).write_bytes(data)
    return kop_status()


@app.delete("/api/templat-kop")
def reset_kop() -> dict:
    (RECORDINGS / KOP_KUSTOM).unlink(missing_ok=True)
    return kop_status()


@app.get("/api/sessions/{sid}/files/{name}")
def download(sid: str, name: str) -> FileResponse:
    if name not in DOWNLOADABLE:
        raise HTTPException(404)
    path = RECORDINGS / get_session(sid).sid / name
    if not path.exists():
        raise HTTPException(404, "Berkas belum ada")
    return FileResponse(path, filename=f"{sid}-{name}")
