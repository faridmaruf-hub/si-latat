"use strict";

const $ = (id) => document.getElementById(id);
const COLORS = ["#1f6feb", "#2da44e", "#bf3989", "#d4790b", "#8250df", "#0a8a8a",
                "#cf222e", "#6e7781", "#9a6700", "#1b7c83", "#a475f9", "#57606a"];
const CHUNK = 1600; // 100 ms pada 16 kHz

const st = {
  sid: null, ws: null, ctx: null, stream: null,
  buf: new Float32Array(CHUNK), bufLen: 0, samplesSent: 0,
  participants: [], speakers: [], segments: new Map(), recording: false,
  live: { speaking: false, speaker_id: null }, pending: undefined, // undefined = tidak ada
  canUndo: false, toastTimer: null,
  // mode impor: "file" = pratinjau rekaman yang sudah jadi
  mode: "live", duration: 0, peaks: null, view0: 0, segList: [], segVersion: 0,
  playingSeg: null, waveCache: null,
  kind: "rapat", info: {}, roles: {},
};

// ------------------------------------------------------------------ util
const fmt = (sec) => {
  sec = Math.max(0, Math.floor(sec));
  const p = (n) => String(n).padStart(2, "0");
  return `${p(Math.floor(sec / 3600))}:${p(Math.floor(sec % 3600 / 60))}:${p(sec % 60)}`;
};
const fmtShort = (sec) => {
  sec = Math.floor(sec);
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
};
const color = (id) => (id == null ? "#6e7781" : COLORS[(id - 1) % COLORS.length]);
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  kids.forEach((k) => e.append(k));
  return e;
};
const send = (obj) => st.ws && st.ws.readyState === 1 && st.ws.send(JSON.stringify(obj));
const typing = () => ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);

// ------------------------------------------------------------------ tema
function applyThemeLabel() {
  const dark = document.documentElement.dataset.theme === "malam";
  $("btn-theme").textContent = dark ? "☀ Siang" : "☾ Malam";
}
$("btn-theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "malam" ? "siang" : "malam";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("tema", next);
  applyThemeLabel();
});
applyThemeLabel();

// ------------------------------------------------------------------ dialog Tentang
$("btn-tentang").addEventListener("click", async () => {
  $("tentang").showModal();
  $("tentang").focus();  // fokus ke kotak, bukan tombol tutup (cincin fokus tidak perlu)
  if ($("tentang-versi").textContent === "…") {
    try { $("tentang-versi").textContent = (await (await fetch("/api/tentang")).json()).version; }
    catch { $("tentang-versi").textContent = "?"; }
  }
});
$("tentang-tutup").addEventListener("click", () => $("tentang").close());

// ------------------------------------------------------------------ pembaruan
// Tampilkan hasil pengecekan; titik merah di tombol ⓘ bila ada versi baru.
function showUpdate(r) {
  $("pb-titik").hidden = !r.ada;
  $("btn-tentang").title = r.ada ? `Si Latat ${r.terbaru} tersedia` : "Tentang Si Latat";
  if (r.galat) return ($("pb-status").textContent = r.galat);
  $("pb-status").textContent = r.ada
    ? `Versi ${r.terbaru} tersedia (Anda memakai ${r.sekarang}). Rekaman, transkrip, kop surat, dan pengaturan tidak tersentuh.`
    : `Si Latat sudah versi terbaru (${r.sekarang}).`;
  $("pb-catatan").textContent = r.catatan || "";
  $("pb-catatan").hidden = !r.catatan;
  const b = $("btn-perbarui");
  b.hidden = !r.ada;
  if (r.perbarui_url) {
    b.href = r.perbarui_url;          // aplikasi desktop: kembali ke layar pembuka, lalu memperbarui
    b.textContent = "Perbarui sekarang";
    b.removeAttribute("target");
  } else {
    b.href = r.halaman;               // browser biasa / versi portable: halaman unduhan
    b.textContent = "Buka halaman unduhan";
    b.target = "_blank";
  }
}
async function checkUpdate(force = false) {
  try { showUpdate(await (await fetch(`/api/pembaruan${force ? "?paksa=true" : ""}`)).json()); } catch {}
}
$("btn-cek-pb").addEventListener("click", async () => {
  $("btn-cek-pb").disabled = true;
  $("pb-status").textContent = "Memeriksa…";
  await checkUpdate(true);
  $("btn-cek-pb").disabled = false;
});
$("btn-perbarui").addEventListener("click", async (e) => {
  if (!$("btn-perbarui").href.includes("perbarui=1")) return;   // halaman unduhan: biarkan
  e.preventDefault();
  const r = await (await fetch("/api/pembaruan")).json();
  if (r.merekam) {
    $("pb-status").textContent = "Ada rekaman yang sedang berjalan (di jendela ini atau jendela lain). " +
      "Memperbarui akan menutup Si Latat, jadi hentikan rekaman dulu.";
    return;
  }
  location.href = $("btn-perbarui").href;
});
// Diam-diam: 30 dtk setelah dibuka, lalu tiap 6 jam (server menyimpan hasilnya sejam).
setTimeout(checkUpdate, 30000);
setInterval(checkUpdate, 6 * 3600 * 1000);
// Klik di luar kotak (pada latar gelap) menutup dialog; Esc sudah ditangani <dialog>.
$("tentang").addEventListener("click", (e) => { if (e.target === $("tentang")) $("tentang").close(); });

// -------------------------------------------------------------- persiapan
$("in-threshold").addEventListener("input", (e) => {
  $("th-value").textContent = Number(e.target.value).toFixed(2);
});

function setSource(file) {
  $("tab-live").classList.toggle("active", !file);
  $("tab-file").classList.toggle("active", file);
  $("import-source").hidden = !file;
  $("live-source").hidden = file;
  $("title-hint").hidden = !file;
  $("btn-start").hidden = file;
  $("btn-import").hidden = !file;
  $("setup-error").hidden = true;
}
$("tab-live").addEventListener("click", () => setSource(false));
$("tab-file").addEventListener("click", () => setSource(true));
$("in-file").addEventListener("change", () => { if ($("in-file").files.length) $("in-url").value = ""; });
$("in-url").addEventListener("input", () => { if ($("in-url").value) $("in-file").value = ""; });

// ------------------------------------------------------- data kegiatan
// Baris peserta: "Nama | Jabatan" (rapat) atau "Nama | Jabatan | Bagian acara" (acara).
const peopleLines = () => $("in-participants").value.split("\n")
  .map((line) => line.split("|").map((x) => x.trim()))
  .filter((parts) => parts[0]);
const readParticipants = () => peopleLines().map((p) => p[0]);
const readRoles = () => Object.fromEntries(peopleLines()
  .filter((p) => p[1] || p[2]).map((p) => [p[0], { jabatan: p[1] || "", bagian: p[2] || "" }]));
const readInfo = () => ({
  kind: st.kind, date: $("in-date").value, place: $("in-place").value.trim(),
  organizer: $("in-organizer").value.trim(),
  ...(st.kind === "rapat" ? { leader: $("in-leader").value.trim(), scribe: $("in-scribe").value.trim(),
                              agenda: $("in-agenda").value.trim() } : {}),
});
const sessionBody = () => ({
  title: $("in-title").value, participants: readParticipants(), roles: readRoles(),
  info: readInfo(), threshold: Number($("in-threshold").value),
});
// Transkripsi sambil merekam: pilihan diingat di komputer ini.
$("in-pra").checked = localStorage.getItem("pra") !== "0";
$("in-pra-model").value = localStorage.getItem("pra-model") || "large-v3-turbo";
$("in-pra-model").disabled = !$("in-pra").checked;
$("in-pra").addEventListener("change", () => {
  localStorage.setItem("pra", $("in-pra").checked ? "1" : "0");
  $("in-pra-model").disabled = !$("in-pra").checked;
});
$("in-pra-model").addEventListener("change", () => localStorage.setItem("pra-model", $("in-pra-model").value));
const praBody = () => ($("in-pra").checked
  ? { pratranskripsi: { model: $("in-pra-model").value, language: "auto" } } : {});

function setKind(kind) {
  st.kind = kind;
  const acara = kind === "acara";
  $("kind-rapat").classList.toggle("active", !acara);
  $("kind-acara").classList.toggle("active", acara);
  $("rapat-fields").hidden = acara;
  $("title-label").textContent = acara ? "Nama acara" : "Judul rapat";
  $("in-title").placeholder = acara ? "mis. Wisuda Periode II Tahun 2026" : "mis. Rapat Evaluasi Kuartal III";
  $("people-label").textContent = acara ? "Pembicara (urut sesuai rundown)" : "Daftar peserta";
  $("people-hint").innerHTML = acara
    ? "(opsional) Satu orang per baris: <b>Nama | Jabatan | Bagian acara</b>. Urutan baris = urutan channel di konsol."
    : "(opsional) Satu orang per baris, jabatan setelah tanda <b>|</b>. Tiap orang menjadi satu channel di konsol; peserta bisa ditambah di tengah rapat.";
  $("in-participants").placeholder = acara
    ? "Rina Kartika | MC | Pembawa acara\nProf. Dr. Lukman Hakim | Rektor | Sambutan Rektor\nNadia Putri | Wisudawan terbaik | Sambutan wisudawan"
    : "Dr. Hana Pratiwi | Dekan\nArif Setiawan, M.Pd. | Wakil Dekan I\nSiti Aminah | Kaprodi Keperawatan";
}
$("kind-rapat").addEventListener("click", () => setKind("rapat"));
$("kind-acara").addEventListener("click", () => setKind("acara"));
$("in-participants").addEventListener("input", () => {
  $("names-setup").replaceChildren(...readParticipants().map((n) => el("option", { value: n })));
});
{
  const d = new Date();
  $("in-date").value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  // Nama notulis & unit biasanya sama dari sesi ke sesi.
  for (const [id, keyName] of [["in-scribe", "notulis"], ["in-organizer", "unit"]]) {
    $(id).value = localStorage.getItem(keyName) || "";
    $(id).addEventListener("change", () => localStorage.setItem(keyName, $(id).value.trim()));
  }
}

// ---------------------------------------------- daftar hadir & templat kop
const KOP_LABEL = { kustom: "templat Anda", bawaan: "templat bawaan", polos: "tanpa kop (A4 polos)" };
function showKop(s) {
  $("kop-name").textContent = KOP_LABEL[s.sumber];
  $("kop-name").title = s.nama || "";
  $("kop-reset-wrap").hidden = s.sumber !== "kustom";
}
function attendMsg(text, isError = false) {
  $("attend-msg").textContent = text;
  $("attend-msg").className = isError ? "error" : "hint";
  $("attend-msg").hidden = !text;
}
fetch("/api/templat-kop").then((r) => r.json()).then(showKop).catch(() => {});

// Jumlah halaman (20 baris/halaman, sama dengan daftar_hadir.py): terisi otomatis dari
// daftar peserta (+ minimal 5 baris kosong) sampai notulis mengubahnya sendiri; tidak
// bisa di bawah jumlah yang dibutuhkan untuk memuat semua nama.
const ROWS_PER_PAGE = 20, MIN_BLANK = 5, MAX_PAGES = 20;
let pagesTouched = false;
function syncPages() {
  const n = readParticipants().length;
  const min = Math.max(1, Math.ceil(n / ROWS_PER_PAGE));
  const auto = Math.max(1, Math.ceil((n + MIN_BLANK) / ROWS_PER_PAGE));
  const inp = $("in-pages");
  inp.min = min;
  inp.max = Math.max(MAX_PAGES, min);
  let v = pagesTouched ? Number(inp.value) || auto : auto;
  v = Math.min(Math.max(Math.round(v), min), Number(inp.max));
  inp.value = v;
  $("pages-range").textContent = `nomor 1–${v * ROWS_PER_PAGE}`;
  return v;
}
$("in-participants").addEventListener("input", syncPages);
$("in-pages").addEventListener("input", () => { pagesTouched = true; });
$("in-pages").addEventListener("change", () => { pagesTouched = true; syncPages(); });
syncPages();

$("btn-attendance").addEventListener("click", async () => {
  const btn = $("btn-attendance");
  btn.disabled = true;
  try {
    const { title, participants, roles, info } = sessionBody();
    const pages = syncPages();
    const res = await fetch("/api/daftar-hadir", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, participants, roles, info, pages }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    const out = await res.json();
    showKop(out);
    const a = el("a", { href: out.url, download: "" });
    document.body.append(a);
    a.click();
    a.remove();
    const n = participants.length;
    const hal = `${pages} halaman (nomor 1–${pages * ROWS_PER_PAGE})`;
    attendMsg(n ? `Daftar hadir dibuat: ${hal}, ${n} nama terisi, sisanya baris kosong.`
                : `Daftar hadir kosong dibuat: ${hal}.`);
  } catch (err) {
    attendMsg("Gagal membuat daftar hadir: " + err.message, true);
  } finally {
    btn.disabled = false;
  }
});
$("kop-change").addEventListener("click", (e) => { e.preventDefault(); $("in-kop").click(); });
$("in-kop").addEventListener("change", async () => {
  const file = $("in-kop").files[0];
  $("in-kop").value = "";
  if (!file) return;
  try {
    const res = await fetch("/api/templat-kop", { method: "PUT", body: file });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    showKop(await res.json());
    attendMsg(`Templat kop diganti dengan "${file.name}". Kop dan footer-nya dipakai untuk daftar hadir berikutnya.`);
  } catch (err) {
    attendMsg("Templat tidak bisa dipakai: " + err.message, true);
  }
});
$("kop-reset").addEventListener("click", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/templat-kop", { method: "DELETE" });
  showKop(await res.json());
  attendMsg("Kembali memakai templat kop bawaan.");
});

function setupError(text) {
  $("setup-error").textContent = text;
  $("setup-error").hidden = false;
}

$("btn-import").addEventListener("click", async () => {
  const file = $("in-file").files[0];
  const url = $("in-url").value.trim();
  if (!file && !url) return setupError("Pilih berkas rekaman atau tempel link YouTube dulu.");
  const btn = $("btn-import");
  btn.disabled = true;
  $("setup-error").hidden = true;
  $("import-progress").hidden = false;
  const show = (p, msg) => {
    $("import-fill").style.width = Math.round(p * 100) + "%";
    $("import-msg").textContent = msg;
  };
  try {
    st.participants = readParticipants();
    const res = await fetch("/api/imports", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...sessionBody(),
                             kind: file ? "file" : "youtube", url, filename: file ? file.name : "" }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    st.sid = (await res.json()).sid;
    if (file) await uploadFile(file, (p) => show(p * 0.05, `Membaca berkas… ${Math.round(p * 100)}%`));
    // Tunggu unduh / ubah format / analisis selesai.
    for (;;) {
      const job = await (await fetch(`/api/imports/${st.sid}`)).json();
      if (job.status === "error") throw new Error(job.error);
      show(file ? 0.05 + job.progress * 0.95 : job.progress, job.message || "Menyiapkan…");
      if (job.status === "done") break;
      await new Promise((r) => setTimeout(r, 700));
    }
    await enterFileMode();
  } catch (err) {
    setupError("Gagal: " + err.message);
    $("import-progress").hidden = true;
    btn.disabled = false;
  }
});

function uploadFile(file, onProgress) {
  // XHR (bukan fetch) agar kemajuan pengiriman berkas besar terlihat.
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", `/api/imports/${st.sid}/upload`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => (xhr.status < 300 ? resolve() :
      reject(new Error(JSON.parse(xhr.responseText || "{}").detail || xhr.statusText)));
    xhr.onerror = () => reject(new Error("Berkas gagal dikirim ke server lokal."));
    xhr.send(file);
  });
}

$("btn-start").addEventListener("click", async () => {
  const btn = $("btn-start");
  btn.disabled = true;
  $("setup-error").hidden = true;
  try {
    st.participants = readParticipants();
    const res = await fetch("/api/sessions", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...sessionBody(), ...praBody(),
                             source: liveSource() === "tab" ? { type: "tab" } : null }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    st.sid = (await res.json()).sid;
    await startAudio();
    openSocket();
    $("view-setup").hidden = true;
    $("view-live").hidden = false;
    $("rec-status").hidden = false;
    $("btn-stop").hidden = false;
    st.recording = true;
  } catch (err) {
    $("setup-error").textContent = "Gagal memulai: " + err.message;
    $("setup-error").hidden = false;
    btn.disabled = false;
  }
});

const liveSource = () => document.querySelector('input[name="src"]:checked').value;
$("btn-start").textContent = "● Mulai Rekam";
document.querySelectorAll('input[name="src"]').forEach((r) => r.addEventListener("change", () => {
  $("btn-start").textContent = liveSource() === "tab" ? "● Pilih tab & mulai rekam" : "● Mulai Rekam";
}));

async function startAudio() {
  st.stream = liveSource() === "tab" ? await captureTab() : await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true },
  });
  st.ctx = new AudioContext();
  await st.ctx.audioWorklet.addModule("/static/recorder-worklet.js");
  const src = st.ctx.createMediaStreamSource(st.stream);
  const node = new AudioWorkletNode(st.ctx, "recorder-processor");
  node.port.onmessage = ({ data }) => {
    const level = Math.min(100, Math.sqrt(data.rms) * 180);
    $("vu-fill").style.width = (100 - level) + "%";
    pushSamples(data.samples);
  };
  src.connect(node);
}

async function captureTab() {
  // Tangkap audio tab / layar. Browser mewajibkan video ikut diminta; videonya
  // langsung dihentikan karena hanya suaranya yang dipakai.
  if (!navigator.mediaDevices.getDisplayMedia)
    throw new Error("Browser ini tidak bisa menangkap audio tab. Pakai Chrome atau Edge versi terbaru.");
  let stream;
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({
      video: true,
      // Suara siaran apa adanya: tanpa peredam derau / penguat otomatis.
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false,
               suppressLocalAudioPlayback: false },
      systemAudio: "include", selfBrowserSurface: "exclude", surfaceSwitching: "include",
      preferCurrentTab: false,
    });
  } catch (err) {
    if (err.name === "NotAllowedError") throw new Error("Pemilihan tab dibatalkan.");
    throw err;
  }
  if (!stream.getAudioTracks().length) {
    stream.getTracks().forEach((t) => t.stop());
    throw new Error('Tab yang dipilih tidak membagikan suara. Ulangi dan centang "Bagikan audio tab" ' +
                    "(atau \"Bagikan audio sistem\" untuk seluruh layar).");
  }
  stream.getVideoTracks().forEach((t) => t.stop());
  // Notulis menekan "Berhenti berbagi" di bar browser = rekaman berhenti.
  stream.getAudioTracks()[0].addEventListener("ended", () => {
    if (!st.recording) return;
    $("btn-stop").click();
    toast("Berbagi tab dihentikan, rekaman ikut berhenti. Hasilnya tetap tersimpan.");
  });
  return stream;
}

function pushSamples(samples) {
  let i = 0;
  while (i < samples.length) {
    const n = Math.min(CHUNK - st.bufLen, samples.length - i);
    st.buf.set(samples.subarray(i, i + n), st.bufLen);
    st.bufLen += n;
    i += n;
    if (st.bufLen === CHUNK) {
      if (st.ws && st.ws.readyState === 1 && st.recording) {
        st.ws.send(st.buf.slice().buffer);
        st.samplesSent += CHUNK;
        $("timer").textContent = fmt(st.samplesSent / 16000);
      }
      st.bufLen = 0;
    }
  }
}

function openSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  st.ws = new WebSocket(`${proto}://${location.host}/ws/${st.sid}`);
  st.ws.onmessage = ({ data }) => handle(JSON.parse(data));
  st.ws.onclose = () => {
    if (st.recording) toast("Koneksi ke server terputus. Rekaman yang sudah masuk tetap tersimpan.");
  };
}

// ------------------------------------------------------------ event server
function handle(msg) {
  switch (msg.type) {
    case "state":
      st.speakers = msg.speakers;
      st.info = msg.info || {};
      st.roles = msg.roles || {};
      st.pra = msg.pratranskripsi || null;
      st.kind = st.info.kind || st.kind;
      st.participants = msg.participants;
      st.canUndo = msg.can_undo;
      st.segments = new Map(msg.segments.map((s) => [s.id, s]));
      st.duration = msg.duration;
      if (msg.mode === "file") {
        $("player-title").textContent = msg.title;
        refreshBlock();
      }
      segmentsChanged();
      renderTimeline();
      renderConsole();
      renderQuestions();
      updateNames();
      break;
    case "segment":
      st.segments.set(msg.segment.id, msg.segment);
      segmentsChanged();
      upsertRow(msg.segment);
      renderConsole();
      break;
    case "live":
      st.live = { speaking: msg.speaking, speaker_id: msg.speaker_id };
      renderConsole();
      break;
    case "new_speaker":
      if (!st.speakers.find((s) => s.id === msg.speaker_id)) {
        st.speakers.push({ id: msg.speaker_id, name: null, label: `Pembicara ${msg.speaker_id}`,
                           count: 0, talk_sec: 0 });
      }
      renderConsole();
      renderQuestions(msg);
      break;
    case "override_pending":
      st.pending = msg.speaker_id; // null = orang baru
      renderConsole();
      toast("Mendengarkan sebentar untuk mencari awal kalimatnya…");
      break;
    case "override":
      st.pending = undefined;
      renderConsole();
      flashSince(msg.from, msg.until);
      toast(msg.until != null
        ? `✓ ${msg.label}: ${fmt(msg.from)}–${fmt(msg.until)} (${msg.moved_sec} dtk dipindahkan)`
        : `✓ ${msg.label}: sejak ${fmt(msg.from)} (${msg.moved_sec} dtk dipindahkan)`, true);
      break;
  }
}

// ------------------------------------------------------------------ konsol
function talkTimes() {
  const t = {};
  for (const s of st.segments.values())
    if (s.speaker_id != null) t[s.speaker_id] = (t[s.speaker_id] || 0) + (s.end - s.start);
  return t;
}

function consoleSpeakers() {
  // Peserta bernama dulu (urutan daftar), lalu suara tanpa nama yang terdeteksi.
  return st.speakers.slice().sort((a, b) => (a.name ? 0 : 1) - (b.name ? 0 : 1) || a.id - b.id);
}

function renderConsole() {
  const box = $("console");
  // Jangan gambar ulang saat notulis sedang mengetik nama di salah satu channel.
  if (box.querySelector("input:focus:not(#in-add)")) return;
  const talk = talkTimes();
  const total = Math.max(1, ...Object.values(talk));
  const list = consoleSpeakers();
  const focused = document.activeElement && document.activeElement.id === "in-add" ?
    document.activeElement.value : null;

  const strips = list.map((spk, i) => {
    const sec = talk[spk.id] || 0;
    const fill = el("div");
    fill.style.height = Math.round((sec / total) * 100) + "%";
    fill.style.background = color(spk.id);
    const name = el("div", { className: "scribble" + (spk.name ? "" : " unnamed"),
                             textContent: spk.label, title: spk.label });
    name.style.background = color(spk.id);
    const edit = el("button", { className: "edit", textContent: "✎", title: "Ganti nama" });
    edit.onclick = (e) => { e.stopPropagation(); renameSpeaker(spk, name); };
    // div (bukan <button>) karena di dalamnya ada tombol ✎
    const strip = el("div", { className: "strip", tabIndex: 0, role: "button",
                              title: `Sekarang yang bicara: ${spk.label}` },
      el("span", { className: "key", textContent: i < 9 ? String(i + 1) : "" }), edit,
      el("div", { className: "led" }),
      el("div", { className: "meter" }, fill),
      el("div", { className: "talk mono", textContent: fmtShort(sec) }),
      name);
    const role = st.roles[spk.label];
    if (role && (role.bagian || role.jabatan))
      strip.append(el("div", { className: "role", textContent: role.bagian || role.jabatan,
                               title: [role.jabatan, role.bagian].filter(Boolean).join(" · ") }));
    if (st.live.speaking && st.live.speaker_id === spk.id) strip.classList.add("live");
    if (st.pending === spk.id) strip.classList.add("pending");
    strip.onclick = () => pressChannel(spk.id);
    return strip;
  });

  const newStrip = el("button", { className: "strip new-person",
                                  title: "Orang lain yang belum dikenal sedang bicara (N)" },
    el("span", { className: "key", textContent: "N" }),
    el("div", { className: "led" }),
    el("div", { className: "plus", textContent: "+" }),
    el("div", { className: "lbl", textContent: "Orang baru" }));
  if (st.pending === null) newStrip.classList.add("pending");
  newStrip.onclick = () => pressChannel(null);

  const input = el("input", { id: "in-add", placeholder: "Nama…" });
  input.setAttribute("list", "names");
  const addBtn = el("button", { className: "btn", textContent: "Tambah" });
  const add = () => {
    const v = input.value.trim();
    if (v) send({ type: "add_participant", name: v });
    input.value = "";
    input.blur();
  };
  addBtn.onclick = add;
  input.onkeydown = (e) => {
    if (e.key === "Enter") add();
    if (e.key === "Escape") input.blur();
  };
  const addStrip = el("div", { className: "strip add" },
    el("span", { className: "key", textContent: "P" }), input, addBtn,
    el("div", { className: "lbl", textContent: "Tambah peserta" }));

  box.replaceChildren(...strips, newStrip, addStrip);
  if (focused !== null) { input.value = focused; input.focus(); }
}

function pressChannel(target) {
  if (st.mode === "file") {
    send({ type: "override", target, t: $("audio").currentTime });
    st.pending = target;
    renderConsole();
    return;
  }
  if (!st.recording) return;
  send({ type: "override", target });
  st.pending = target;
  renderConsole();
}

function renameSpeaker(spk, anchor) {
  editInline(anchor, spk.name || "", (name) => send({ type: "label", speaker_id: spk.id, name }));
}

// --------------------------------------------------------------- keyboard
document.addEventListener("keydown", (e) => {
  if (!st.sid || typing() || $("tentang").open) return;
  if (st.mode === "file" && !e.ctrlKey && !e.metaKey && !e.altKey) {
    if (e.key === " ") { e.preventDefault(); togglePlay(); return; }
    if (e.key === "ArrowLeft") { e.preventDefault(); seek($("audio").currentTime - 5); return; }
    if (e.key === "ArrowRight") { e.preventDefault(); seek($("audio").currentTime + 5); return; }
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    doUndo();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (/^[1-9]$/.test(e.key)) {
    const spk = consoleSpeakers()[Number(e.key) - 1];
    if (spk) { e.preventDefault(); pressChannel(spk.id); }
  } else if (e.key.toLowerCase() === "n") {
    e.preventDefault();
    pressChannel(null);
  } else if (e.key.toLowerCase() === "p") {
    e.preventDefault();
    $("in-add")?.focus();
  }
});

function doUndo() {
  if (!st.canUndo) return toast("Tidak ada koreksi untuk dibatalkan.");
  send({ type: "undo" });
  toast("Koreksi terakhir dibatalkan.");
}

function toast(text, withUndo = false) {
  const t = $("toast");
  t.replaceChildren(el("span", { textContent: text }));
  if (withUndo) {
    const b = el("button", { className: "btn", textContent: "Batalkan (Ctrl+Z)" });
    b.onclick = doUndo;
    t.append(b);
  }
  t.hidden = false;
  clearTimeout(st.toastTimer);
  st.toastTimer = setTimeout(() => (t.hidden = true), withUndo ? 9000 : 4000);
}

// ----------------------------------------------------------- garis waktu
function renderTimeline() {
  const ol = $("timeline");
  const atBottom = ol.scrollTop + ol.clientHeight >= ol.scrollHeight - 30;
  ol.replaceChildren(...[...st.segments.values()].sort((a, b) => a.start - b.start).map(rowFor));
  if (atBottom) ol.scrollTop = ol.scrollHeight;
}

function rowFor(seg) {
  const spk = st.speakers.find((s) => s.id === seg.speaker_id);
  const chip = el("button", { className: "chip", textContent: seg.speaker,
                              title: "Klik untuk mengoreksi pembicara" });
  chip.style.background = color(seg.speaker_id);
  if (seg.speaker_id == null) chip.classList.add("unknown");
  else if (spk && !spk.name) chip.classList.add("unnamed");
  chip.onclick = () => editInline(chip, seg.speaker === "?" ? "" : seg.speaker, (name) =>
    send({ type: "reassign", segment_id: seg.id, name }));
  const who = el("span", {}, chip);
  if (seg.manual) who.append(el("span", { className: "manual", textContent: "✋",
                                          title: "Dikoreksi notulis" }));
  const tcell = el("span", { className: "t mono", textContent: fmt(seg.start) });
  if (st.mode === "file") {
    tcell.title = "Putar dari sini";
    tcell.onclick = () => { seek(seg.start); play(); showBlock(seg); };
  }
  const li = el("li", {}, tcell, who,
    el("span", { className: "dur", textContent: `${(seg.end - seg.start).toFixed(1)} dtk` }));
  li.dataset.id = seg.id;
  li.dataset.start = seg.start;
  if (st.playingSeg && st.playingSeg.id === seg.id) li.classList.add("playing");
  return li;
}

function upsertRow(seg) {
  const ol = $("timeline");
  const atBottom = ol.scrollTop + ol.clientHeight >= ol.scrollHeight - 30;
  const row = rowFor(seg);
  const old = ol.querySelector(`li[data-id="${seg.id}"]`);
  if (old) old.replaceWith(row);
  else {
    const after = [...ol.children].find((li) => Number(li.dataset.start) > seg.start);
    ol.insertBefore(row, after || null);
  }
  if (atBottom) ol.scrollTop = ol.scrollHeight;
}

function flashSince(t, until = Infinity) {
  $("timeline").querySelectorAll("li").forEach((li) => {
    const s = Number(li.dataset.start);
    if (s >= t - 0.05 && s < until - 0.05) {
      li.classList.remove("flash");
      void li.offsetWidth;
      li.classList.add("flash");
    }
  });
}

function editInline(anchor, value, onSave) {
  const input = el("input", { value, placeholder: "Nama pembicara" });
  input.setAttribute("list", "names");
  input.style.cssText = "display:inline-block;width:160px;margin:0;padding:3px 8px";
  input.onclick = (e) => e.stopPropagation();
  anchor.replaceWith(input);
  input.focus();
  input.select();
  let done = false;
  const finish = (save) => {
    if (done) return;
    done = true;
    if (save && input.value.trim()) onSave(input.value.trim());
    else input.replaceWith(anchor);
  };
  input.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === "Enter") finish(true);
    if (e.key === "Escape") finish(false);
  };
  input.onblur = () => finish(true);
}

// ------------------------------------------------------------- pertanyaan
function renderQuestions(newEv) {
  const box = $("questions");
  const pending = st.speakers.filter((s) => !s.name &&
    (s.count > 0 || s.talk_sec > 0 || (newEv && newEv.speaker_id === s.id) ||
     box.querySelector(`[data-sid="${s.id}"]`)));
  box.querySelectorAll(".qcard").forEach((card) => {
    if (!pending.find((s) => String(s.id) === card.dataset.sid)) card.remove();
  });
  pending.forEach((spk) => {
    if (box.querySelector(`[data-sid="${spk.id}"]`)) return;
    const start = newEv && newEv.speaker_id === spk.id ? newEv.start : firstSeen(spk.id);
    const input = el("input", { placeholder: "Ketik atau pilih nama" });
    input.setAttribute("list", "names");
    const save = () => input.value.trim() &&
      send({ type: "label", speaker_id: spk.id, name: input.value.trim() });
    input.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") save(); };
    const card = el("div", { className: "qcard" },
      el("div", { className: "q-title",
                  textContent: `Suara baru (${fmt(start ?? 0)}), sementara "${spk.label}"` }),
      el("audio", { controls: true, preload: "none",
                    src: `/api/sessions/${st.sid}/clip/${spk.id}?v=${Date.now()}` }),
      el("div", { className: "row" }, input,
         el("button", { className: "btn primary", textContent: "Simpan", onclick: save })),
      el("span", { className: "hint",
                   textContent: "Jika ini orang yang sudah dikenal, pilih namanya: keduanya akan digabung." }));
    card.dataset.sid = spk.id;
    box.prepend(card);
  });
  const n = box.querySelectorAll(".qcard").length;
  box.querySelector(".empty").hidden = n > 0;
  $("q-count").textContent = n;
  $("q-count").className = "badge" + (n ? "" : " zero");
}

function firstSeen(spkId) {
  for (const s of [...st.segments.values()].sort((a, b) => a.start - b.start))
    if (s.speaker_id === spkId) return s.start;
  return null;
}

function updateNames() {
  const names = new Set([...st.participants, ...st.speakers.filter((s) => s.name).map((s) => s.name)]);
  $("names").replaceChildren(...[...names].map((n) => el("option", { value: n })));
}

// ------------------------------------------------------------------ stop
$("btn-stop").addEventListener("click", () => {
  if (!st.recording) return;
  st.recording = false;
  if (st.bufLen && st.ws && st.ws.readyState === 1) st.ws.send(st.buf.slice(0, st.bufLen).buffer);
  send({ type: "stop" });
  st.stream.getTracks().forEach((t) => t.stop());
  st.ctx.close();
  st.live = { speaking: false, speaker_id: null };
  st.pending = undefined;
  renderConsole();
  $("rec-status").classList.add("stopped");
  $("btn-stop").hidden = true;
  $("vu-fill").style.width = "100%";
  $("transcribe-panel").hidden = false;
  if (st.pra) {
    const m = $("in-model");
    if ([...m.options].some((o) => o.value === st.pra.model)) m.value = st.pra.model;
    // Proses latar menyelesaikan jendela yang sedang dikerjakan; status dibaca sesaat kemudian.
    setTimeout(restoreTranscribeState, 1500);
  }
});

// ------------------------------------------------------------ transkripsi
$("btn-transcribe").addEventListener("click", async () => {
  const unnamed = st.speakers.filter((s) => !s.name && (talkTimes()[s.id] || 0) > 0).length;
  $("btn-transcribe").disabled = true;
  $("progress").hidden = false;
  $("progress-msg").textContent = unnamed
    ? `${unnamed} pembicara belum diberi nama dan akan ditulis sebagai "Pembicara N".` : "Memulai...";
  const res = await fetch(`/api/sessions/${st.sid}/transcribe`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: $("in-model").value, language: $("in-lang").value }),
  });
  if (!res.ok) {
    $("progress-msg").textContent = "Gagal: " + ((await res.json()).detail || res.statusText);
    $("btn-transcribe").disabled = false;
    return;
  }
  poll();
});

async function poll() {
  const job = await (await fetch(`/api/sessions/${st.sid}/transcribe`)).json();
  $("progress-fill").style.width = Math.round((job.progress || 0) * 100) + "%";
  $("progress-msg").textContent = job.message || "";
  const busy = job.status === "running" || job.status === "queued";
  $("btn-cancel-tr").hidden = !busy;
  if (busy) {
    if (job.status === "queued") $("progress-msg").textContent = job.message +
      " Jendela ini boleh ditutup; transkripsi tetap berjalan, lihat \"Rekaman tersimpan\".";
    return setTimeout(poll, 1000);
  }
  if (job.status === "error") {
    $("progress-msg").textContent = "Gagal: " + job.error;
    $("btn-transcribe").disabled = false;
    return;
  }
  if (job.status === "idle") {   // dibatalkan
    $("btn-transcribe").disabled = false;
    if (job.partial) $("btn-transcribe").textContent = "Lanjutkan transkripsi";
    $("progress-msg").textContent = job.message || "Transkripsi dibatalkan.";
    return;
  }
  showTranscriptDone("Transkrip selesai. Lanjutkan di panel \"Dokumen untuk Claude\" di bawah.");
}

$("btn-cancel-tr").addEventListener("click", async () => {
  $("btn-cancel-tr").disabled = true;
  await fetch(`/api/sessions/${st.sid}/transcribe/batal`, { method: "POST" });
  $("btn-cancel-tr").disabled = false;
});

// Jendela baru = sesi lain berjalan sendiri (aplikasi desktop membukanya sebagai jendela Si Latat).
$("btn-window").addEventListener("click", () => window.open(location.origin + "/", "_blank"));

function showTranscriptDone(message) {
  $("progress-msg").textContent = message;
  $("dl-md").href = `/api/sessions/${st.sid}/files/transkrip.md`;
  $("dl-wav").href = `/api/sessions/${st.sid}/files/audio.wav`;
  $("downloads").hidden = false;
  showPromptPanel();
  $("btn-transcribe").disabled = false;
  $("btn-transcribe").textContent = "Transkripsi ulang";
}

// Sesi yang dibuka ulang: tampilkan keadaan transkripsinya (berjalan, terhenti, selesai).
async function restoreTranscribeState() {
  const job = await (await fetch(`/api/sessions/${st.sid}/transcribe`)).json();
  if (job.status === "running" || job.status === "queued") {
    $("btn-transcribe").disabled = true;
    $("progress").hidden = false;
    return poll();
  }
  if (job.partial) {
    const m = $("in-model");
    if ([...m.options].some((o) => o.value === job.partial.model)) m.value = job.partial.model;
    $("btn-transcribe").textContent = "Lanjutkan transkripsi";
    $("progress").hidden = false;
    $("progress-fill").style.width = Math.round(job.partial.progress * 100) + "%";
    $("progress-msg").textContent = st.pra
      ? `Selama rekaman, sekitar ${Math.round(job.partial.progress * 100)}% sudah ditranskripsi ` +
        `(model ${job.partial.model}). Tekan tombol di atas untuk menyelesaikan sisanya.`
      : `Transkripsi sebelumnya terhenti di ${Math.round(job.partial.progress * 100)}% ` +
        `(model ${job.partial.model}). Bagian yang sudah selesai tidak diulang.`;
  }
  if (job.has_transcript && !job.partial) {
    showTranscriptDone("Transkrip sudah ada. Transkripsi ulang hanya memproses bagian yang berubah.");
  }
}

// ======================================================= rekaman tersimpan
// Sesi lama dibaca dari folder rekaman: bisa dibuka lagi setelah aplikasi ditutup,
// laptop mati, atau rekaman terputus di tengah rapat.
const SAVED_SHOW = 6;
const pct = (p) => `${Math.round((p || 0) * 100)}%`;
const SAVED_STATUS = {
  "selesai": (s) => ["Transkrip selesai", "ok"],
  "transkripsi terhenti": (s) => [`Transkripsi belum selesai ${pct(s.progress)}`, "warn"],
  "terputus": (s) => ["Rekaman terputus", "warn"],
  "belum dianalisis": (s) => ["Belum dianalisis", "warn"],
  "belum ditranskripsi": (s) => ["Belum ditranskripsi", ""],
  "ditranskripsi": (s) => [`Sedang ditranskripsi ${pct(s.progress)}`, ""],
  "antre": (s) => ["Menunggu giliran transkripsi", ""],
  "dianalisis": (s) => [`Sedang dianalisis ${pct(s.progress)}`, ""],
};

function savedDate(s) {
  const iso = /^\d{8}-\d{6}/.test(s.started_at)
    ? s.started_at.replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d).*/, "$1-$2-$3T$4:$5:$6") : s.started_at;
  const d = new Date(iso);
  return isNaN(d) ? s.started_at : d.toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

async function loadSaved(all = false) {
  let list;
  try { list = await (await fetch("/api/riwayat")).json(); } catch { return; }
  list = list.filter((s) => s.status !== "merekam");
  $("saved").hidden = !list.length;
  $("saved-more").hidden = all || list.length <= SAVED_SHOW;
  $("saved-list").replaceChildren(...(all ? list : list.slice(0, SAVED_SHOW)).map(savedRow));
}

function savedRow(s) {
  const [label, cls] = (SAVED_STATUS[s.status] || (() => [s.status, ""]))(s);
  const msg = el("div", { className: "saved-meta" });
  const btn = el("button", { className: "btn", textContent: "Buka" });
  btn.onclick = () => openSaved(s.sid, btn, msg);
  return el("li", { className: "saved-row" },
    el("div", { className: "saved-main" },
      el("div", { className: "saved-title", textContent: s.title, title: s.title }),
      el("div", { className: "saved-meta",
                  textContent: `${savedDate(s)} · ${fmt(s.duration)} · ${s.mode === "file" ? "impor" : "rekam langsung"}` }),
      msg),
    el("span", { className: "saved-status " + cls, textContent: label }),
    btn);
}

async function openSaved(sid, btn, msg) {
  document.querySelectorAll(".saved-row .btn").forEach((b) => (b.disabled = true));
  msg.textContent = "Membuka…";
  try {
    const res = await fetch(`/api/sessions/${sid}/buka`, { method: "POST" });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    for (;;) {
      const job = await (await fetch(`/api/imports/${sid}`)).json();
      if (job.status === "error") throw new Error(job.error);
      if (job.status === "done") break;
      msg.textContent = `${job.message || "Membuka…"} (${pct(job.progress)})`;
      await new Promise((r) => setTimeout(r, 700));
    }
    st.sid = sid;
    await enterFileMode();
    await restoreTranscribeState();
  } catch (err) {
    msg.textContent = "Gagal: " + err.message;
    document.querySelectorAll(".saved-row .btn").forEach((b) => (b.disabled = false));
  }
}
let savedAll = false;
$("saved-more").addEventListener("click", () => { savedAll = true; loadSaved(true); });
loadSaved();
// Status rekaman lain (ditranskripsi di jendela lain, antre, selesai) diperbarui sendiri
// selama layar Sesi baru terbuka. Tidak menyegarkan saat tombol Buka sedang bekerja.
setInterval(() => {
  if (!$("view-setup").hidden && !document.querySelector(".saved-row .btn:disabled")) loadSaved(savedAll);
}, 4000);

$("btn-copy").addEventListener("click", async () => {
  const text = await (await fetch(`/api/sessions/${st.sid}/files/transkrip.md`)).text();
  await navigator.clipboard.writeText(text);
  $("btn-copy").textContent = "Tersalin ✓";
  setTimeout(() => ($("btn-copy").textContent = "Salin transkrip"), 2000);
});

// ======================================================= pratinjau rekaman
// Mode impor: rekaman sudah utuh. Notulis memutar, melihat gelombang + jalur
// pembicara berwarna, dan menekan channel saat orang itu terdengar.
const PEAKS_PER_SEC = 20; // sesuai PEAK_HOP 800 sampel di server
const LANE_H = 30;

async function enterFileMode() {
  st.mode = "file";
  const audio = $("audio");
  audio.src = `/api/sessions/${st.sid}/audio`;
  const res = await fetch(`/api/sessions/${st.sid}/peaks`);
  st.peaks = res.ok ? new Uint8Array(await res.arrayBuffer()) : null;
  openSocket();
  $("view-setup").hidden = true;
  $("view-live").hidden = false;
  $("player").hidden = false;
  $("console-hint-live").hidden = true;
  $("console-hint-file").hidden = false;
  $("timeline").classList.add("seekable");
  $("transcribe-panel").hidden = false;
  $("transcribe-hint").textContent =
    "Bisa langsung ditranskripsi: pembicara tanpa nama ditulis \"Pembicara N\". " +
    "Atau putar rekaman dan beri nama pembicara dulu.";
  requestAnimationFrame(tick);
}

function segmentsChanged() {
  st.segList = [...st.segments.values()].sort((a, b) => a.start - b.start);
  st.segVersion++;
}

function segAt(t) {
  // Pencarian biner pada potongan terurut.
  const L = st.segList;
  let lo = 0, hi = L.length - 1;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (L[m].end <= t) lo = m + 1;
    else if (L[m].start > t) hi = m - 1;
    else return L[m];
  }
  return null;
}

const audioDur = () => st.duration || $("audio").duration || 0;

function seek(t) {
  const a = $("audio");
  a.currentTime = Math.min(Math.max(0, t), Math.max(0, audioDur() - 0.05));
  followPlayhead(true);
}
function play() { $("audio").play(); }
function togglePlay() { const a = $("audio"); a.paused ? a.play() : a.pause(); }

$("btn-play").addEventListener("click", (e) => { togglePlay(); e.currentTarget.blur(); });
$("btn-back").addEventListener("click", (e) => { seek($("audio").currentTime - 5); e.currentTarget.blur(); });
$("btn-fwd").addEventListener("click", (e) => { seek($("audio").currentTime + 5); e.currentTarget.blur(); });
$("in-rate").addEventListener("change", (e) => { $("audio").playbackRate = Number(e.target.value); e.target.blur(); });
$("in-zoom").addEventListener("change", (e) => { followPlayhead(true); e.target.blur(); });
$("audio").addEventListener("play", () => ($("btn-play").textContent = "❚❚"));
$("audio").addEventListener("pause", () => ($("btn-play").textContent = "▶"));
window.addEventListener("resize", () => (st.waveCache = null));

function viewRange() {
  const dur = audioDur();
  const z = Number($("in-zoom").value);
  if (!z || z >= dur) return [0, dur || 1];
  return [st.view0, st.view0 + z];
}

function followPlayhead(center = false) {
  // Seperti DAW: tampilan "membalik halaman" saat playhead keluar dari layar.
  const z = Number($("in-zoom").value), dur = audioDur();
  if (!z || z >= dur) { st.view0 = 0; return; }
  const t = $("audio").currentTime;
  if (center || t < st.view0 || t > st.view0 + z * 0.97) {
    st.view0 = Math.max(0, Math.min(t - z * (center ? 0.3 : 0.05), dur - z));
  }
}

function tick() {
  if (st.mode !== "file") return;
  const a = $("audio");
  if (!a.paused) followPlayhead();
  $("pos").textContent = `${fmt(a.currentTime)} / ${fmt(audioDur())}`;
  // Lampu channel mengikuti siapa yang sedang terdengar di playhead.
  const seg = segAt(a.currentTime);
  const live = { speaking: !!seg && !a.paused, speaker_id: seg ? seg.speaker_id : null };
  if (live.speaking !== st.live.speaking || live.speaker_id !== st.live.speaker_id) {
    st.live = live;
    renderConsole();
  }
  if ((seg && seg.id) !== (st.playingSeg && st.playingSeg.id)) markPlaying(seg, !a.paused);
  drawWave();
  requestAnimationFrame(tick);
}

function markPlaying(seg, scroll) {
  st.playingSeg = seg;
  const ol = $("timeline");
  ol.querySelectorAll("li.playing").forEach((li) => li.classList.remove("playing"));
  if (!seg) return;
  const li = ol.querySelector(`li[data-id="${seg.id}"]`);
  if (li) {
    li.classList.add("playing");
    // Gulung daftarnya saja, bukan seluruh halaman.
    if (scroll && (li.offsetTop < ol.scrollTop || li.offsetTop + li.offsetHeight > ol.scrollTop + ol.clientHeight))
      ol.scrollTop = li.offsetTop - ol.clientHeight / 3;
  }
}

function drawWave() {
  const c = $("wave");
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (!w || !h) return;
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
    st.waveCache = null;
  }
  const [a, b] = viewRange();
  const key = [a, b, w, h, st.segVersion, document.documentElement.dataset.theme].join("|");
  if (!st.waveCache || st.waveCache.key !== key) st.waveCache = { key, img: renderWaveLayer(w, h, a, b, dpr) };
  const g = c.getContext("2d");
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, c.width, c.height);
  g.drawImage(st.waveCache.img, 0, 0);
  // playhead
  const t = $("audio").currentTime;
  if (t >= a && t <= b) {
    const x = Math.round((t - a) / (b - a) * w * dpr);
    g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--danger");
    g.fillRect(x - Math.round(dpr), 0, Math.round(2 * dpr), h * dpr);
  }
}

function renderWaveLayer(w, h, a, b, dpr) {
  const off = document.createElement("canvas");
  off.width = Math.round(w * dpr);
  off.height = Math.round(h * dpr);
  const g = off.getContext("2d");
  g.scale(dpr, dpr);
  const css = getComputedStyle(document.documentElement);
  const muted = css.getPropertyValue("--led-off").trim();
  const span = b - a || 1;
  const laneTop = h - LANE_H, waveH = laneTop - 8, mid = 4 + waveH / 2;

  // Gelombang: bagian bicara diwarnai sesuai pembicaranya.
  const L = st.segList;
  let k = 0;
  for (let px = 0; px < w; px++) {
    const t0 = a + (px / w) * span, t1 = a + ((px + 1) / w) * span;
    let m = 0;
    if (st.peaks) {
      const i1 = Math.min(st.peaks.length, Math.max(Math.floor(t0 * PEAKS_PER_SEC) + 1,
                                                    Math.ceil(t1 * PEAKS_PER_SEC)));
      for (let i = Math.floor(t0 * PEAKS_PER_SEC); i < i1; i++) if (st.peaks[i] > m) m = st.peaks[i];
    }
    const tm = (t0 + t1) / 2;
    while (k < L.length && L[k].end < tm) k++;
    const seg = k < L.length && L[k].start <= tm ? L[k] : null;
    g.fillStyle = seg ? color(seg.speaker_id) : muted;
    const hh = Math.max(0.5, (m / 255) * (waveH / 2));
    g.fillRect(px, mid - hh, 1, hh * 2);
  }

  // Jalur pembicara.
  g.font = "600 12px system-ui, sans-serif";
  g.textBaseline = "middle";
  for (const seg of L) {
    if (seg.end < a || seg.start > b) continue;
    const x0 = Math.max(0, ((seg.start - a) / span) * w);
    const x1 = Math.min(w, ((seg.end - a) / span) * w);
    g.fillStyle = color(seg.speaker_id);
    g.fillRect(x0, laneTop + 3, Math.max(1, x1 - x0 - 1), LANE_H - 6);
    if (x1 - x0 > 40) {
      g.save();
      g.beginPath();
      g.rect(x0, laneTop, x1 - x0 - 3, LANE_H);
      g.clip();
      g.fillStyle = "#fff";
      g.fillText((seg.manual ? "✋ " : "") + seg.speaker, x0 + 5, laneTop + LANE_H / 2);
      g.restore();
    }
  }
  return off;
}

$("wave").addEventListener("mousedown", (e) => {
  const c = $("wave"), r = c.getBoundingClientRect();
  const [a, b] = viewRange();
  const t = a + ((e.clientX - r.left) / r.width) * (b - a);
  if (e.clientY - r.top >= r.height - LANE_H) {
    const seg = segAt(t);
    if (seg) { $("audio").currentTime = seg.start; play(); showBlock(seg); return; }
  }
  $("audio").currentTime = Math.min(Math.max(0, t), audioDur());
});

function refreshBlock() {
  // Setelah koreksi, panel blok menampilkan pembicara terbaru (atau ditutup).
  if ($("block-info").hidden || st.blockSeg == null) return;
  const seg = st.segments.get(st.blockSeg);
  if (seg) showBlock(seg); else $("block-info").hidden = true;
}

function showBlock(seg) {
  st.blockSeg = seg.id;
  // Panel kecil untuk blok yang diklik: ganti nama pembicaranya, atau pindahkan blok ini saja.
  const box = $("block-info");
  const chip = el("span", { className: "chip", textContent: seg.speaker });
  chip.style.background = color(seg.speaker_id);
  const parts = [chip, el("span", { className: "mono", textContent: `${fmt(seg.start)}–${fmt(seg.end)}` })];
  const field = (placeholder, value, label, onSave) => {
    const input = el("input", { placeholder, value });
    input.setAttribute("list", "names");
    const go = () => { const v = input.value.trim(); if (v) { onSave(v); box.hidden = true; } };
    input.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") go(); if (e.key === "Escape") box.hidden = true; };
    return [input, el("button", { className: "btn", textContent: label, onclick: go })];
  };
  const spk = st.speakers.find((s) => s.id === seg.speaker_id);
  if (seg.speaker_id != null) {
    parts.push(el("span", { className: "sep", textContent: "·" }),
      el("span", { textContent: "Nama orang ini:" }),
      ...field("Nama pembicara", spk && spk.name ? spk.name : "", "Simpan (semua bagiannya)",
               (name) => send({ type: "label", speaker_id: seg.speaker_id, name })));
  }
  parts.push(el("span", { className: "sep", textContent: "·" }),
    el("span", { textContent: "Bagian ini saja milik:" }),
    ...field("Nama", "", "Pindahkan", (name) => send({ type: "reassign", segment_id: seg.id, name })),
    el("button", { className: "btn ghost", textContent: "✕", title: "Tutup", onclick: () => (box.hidden = true) }));
  box.replaceChildren(...parts);
  box.hidden = false;
}

// ================================================== dokumen untuk Claude
// Panel terakhir: data kegiatan, jabatan pembicara, dokumen yang diminta.
// Prompt disusun server (tukang_catat/prompt.py) dan disalin ke clipboard.
const OUTPUTS = [
  ["notula", "Notula resmi"], ["berita_acara", "Berita acara"],
  ["ringkasan", "Ringkasan isi sambutan / paparan"], ["rilis", "Rilis berita website"],
  ["facebook", "Facebook"], ["instagram", "Instagram"], ["x_threads", "Utas X / Threads"],
];
const DEFAULT_OUTPUTS = {
  rapat: ["notula"],
  acara: ["ringkasan", "rilis", "facebook", "instagram", "x_threads"],
};

function showPromptPanel() {
  $("prompt-panel").hidden = false;
  renderPromptForm(st.info.outputs ? st.info.outputs.split(",") : DEFAULT_OUTPUTS[st.kind]);
}

function renderPromptForm(outputs) {
  const acara = st.kind === "acara";
  const info = st.info;
  const box = $("prompt-form");
  const field = (label, id, value, type = "text") =>
    el("label", { className: "compact" }, label, el("input", { id, value: value || "", type }));

  const kinds = el("div", { className: "tabs small" }, ...["rapat", "acara"].map((k) => {
    const b = el("button", { className: "tab" + (k === st.kind ? " active" : ""),
                             textContent: k === "rapat" ? "Rapat" : "Acara" });
    b.onclick = () => { readPromptForm(); st.kind = k; renderPromptForm(DEFAULT_OUTPUTS[k]); };
    return b;
  }));

  const checks = el("div", { className: "checks" }, ...OUTPUTS.map(([key, label]) =>
    el("label", {}, el("input", { type: "checkbox", value: key, checked: outputs.includes(key) }), label)));

  // Pembicara yang benar-benar terdengar, urut sesuai konsol.
  const talk = talkTimes();
  const people = consoleSpeakers().filter((s) => (talk[s.id] || 0) > 0);
  const rows = people.map((spk) => {
    const r = st.roles[spk.label] || {};
    const row = el("div", { className: "person" },
      el("span", { className: "chip", textContent: spk.label }),
      roleInput("jabatan", "Jabatan", r.jabatan));
    row.querySelector(".chip").style.background = color(spk.id);
    if (acara) row.append(roleInput("bagian", "Bagian acara (mis. Sambutan Rektor)", r.bagian));
    row.dataset.name = spk.label;
    if (!spk.name) row.append(el("span", { className: "hint",
      textContent: "Belum bernama: klik ✎ di channel-nya untuk memberi nama." }));
    return row;
  });

  box.replaceChildren(
    el("span", { className: "field-label", textContent: "Jenis kegiatan" }), kinds,
    el("div", { className: "grid2" }, field("Tanggal", "p-date", info.date, "date"),
                                      field("Tempat", "p-place", info.place)),
    field("Penyelenggara / unit", "p-organizer", info.organizer),
    ...(acara ? [] : [field("Pimpinan rapat", "p-leader", info.leader)]),
    el("span", { className: "field-label", textContent: "Dokumen yang dibuat" }), checks,
    el("span", { className: "field-label", textContent: "Pembicara & jabatan" }),
    ...(rows.length ? rows : [el("p", { className: "hint", textContent: "Belum ada pembicara." })]),
    el("label", { className: "compact" }, "Catatan untuk Claude ",
       el("span", { className: "hint", textContent: "(opsional, mis. \"fokus pada keputusan anggaran\")" }),
       el("textarea", { id: "p-notes", rows: 2, value: info.notes || "" })),
  );
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // Cadangan bila Clipboard API ditolak (mis. jendela tidak fokus).
    const ta = el("textarea", { value: text });
    ta.style.cssText = "position:fixed;opacity:0;top:0;left:0";
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    if (!ok) throw new Error("clipboard");
  }
}

function roleInput(fieldName, placeholder, value) {
  const i = el("input", { placeholder, value: value || "" });
  i.dataset.field = fieldName;  // dataset tidak bisa diisi lewat Object.assign
  return i;
}

function readPromptForm() {
  const v = (id) => ($(id) ? $(id).value.trim() : undefined);
  const info = { kind: st.kind, date: v("p-date"), place: v("p-place"), organizer: v("p-organizer") };
  if (st.kind === "rapat") info.leader = v("p-leader");
  const roles = { ...st.roles };
  $("prompt-form").querySelectorAll(".person").forEach((row) => {
    const r = { ...(roles[row.dataset.name] || {}) };
    row.querySelectorAll("input").forEach((i) => (r[i.dataset.field] = i.value.trim()));
    roles[row.dataset.name] = r;
  });
  const outputs = [...$("prompt-form").querySelectorAll(".checks input:checked")].map((i) => i.value);
  const notes = v("p-notes") || "";
  Object.assign(st.info, info, { outputs: outputs.join(","), notes });
  st.roles = roles;
  return { info, roles, outputs, notes };
}

$("btn-prompt").addEventListener("click", async () => {
  const body = readPromptForm();
  if (!body.outputs.length) {
    $("prompt-msg").textContent = "Centang minimal satu dokumen.";
    return;
  }
  const btn = $("btn-prompt");
  btn.disabled = true;
  try {
    const res = await fetch(`/api/sessions/${st.sid}/prompt`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    const { prompt, words } = await res.json();
    $("dl-prompt").href = `/api/sessions/${st.sid}/files/prompt-claude.md`;
    $("dl-prompt").hidden = false;
    try {
      await copyText(prompt);
      btn.textContent = "Tersalin ✓";
      $("prompt-msg").textContent = `Prompt tersalin (${words.toLocaleString("id-ID")} kata). ` +
        "Buka claude.ai, tempel (Ctrl+V), lalu kirim. Periksa semua tanda [cek] sebelum dipakai.";
    } catch {
      $("prompt-msg").textContent = "Gagal menyalin otomatis. Unduh prompt lalu salin isinya.";
    }
  } catch (err) {
    $("prompt-msg").textContent = "Gagal: " + err.message;
  } finally {
    btn.disabled = false;
    setTimeout(() => ($("btn-prompt").textContent = "Salin prompt untuk Claude"), 2500);
  }
});
