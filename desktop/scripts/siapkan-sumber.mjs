// Menyiapkan sumber daya yang ikut dibundel ke aplikasi desktop:
//   src-tauri/resources/app/  kode Python Si Latat (hanya berkas yang dilacak git:
//                             tanpa __pycache__, rekaman, model, atau .venv)
//   src-tauri/resources/bin/  uv.exe: pemasang Python & pustaka (gratis, MIT/Apache)
// Dijalankan otomatis sebelum `tauri build` / `tauri dev` (beforeBuildCommand).
//
// uv.exe diambil dari desktop/.cache/uv.exe. Jika belum ada, skrip berhenti dan
// memberi tahu cara mengunduhnya (rilis resmi astral-sh/uv di GitHub).
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const desktop = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const repo = path.dirname(desktop);
const res = path.join(desktop, "src-tauri", "resources");

// ---- 1. kode Python
const appDir = path.join(res, "app");
rmSync(appDir, { recursive: true, force: true });
const files = execFileSync("git", ["ls-files", "tukang_catat", "run.py", "requirements.txt",
  "tools/unduh_model.py", "LICENSE"], { cwd: repo, encoding: "utf8" })
  .split("\n").filter(Boolean);
for (const f of files) {
  const dst = path.join(appDir, f);
  mkdirSync(path.dirname(dst), { recursive: true });
  cpSync(path.join(repo, f), dst);
}
// Kop bawaan untuk daftar hadir: templat Word berkop pribadi (tidak ada di repo publik).
// Ikut dikemas bila ada di komputer build; tanpa itu daftar hadir dibuat A4 polos dan
// pengguna tetap bisa memasang kop sendiri dari aplikasi.
// SI_LATAT_TANPA_KOP=1: build untuk rilis publik (GitHub, pembaruan otomatis), tanpa kop.
const kop = path.join(repo, "skill", "si-latat", "assets", "templat-kop-umbjm.docx");
if (process.env.SI_LATAT_TANPA_KOP === "1") {
  console.log("kop bawaan: tidak dikemas (build publik)");
} else if (existsSync(kop)) {
  const dst = path.join(appDir, "tukang_catat", "templat", "kop-bawaan.docx");
  mkdirSync(path.dirname(dst), { recursive: true });
  cpSync(kop, dst);
  console.log(`kop bawaan: ${kop}`);
} else {
  console.warn(`PERINGATAN: ${kop} tidak ada; daftar hadir di aplikasi ini tanpa kop bawaan.`);
}
const conf = JSON.parse(readFileSync(path.join(desktop, "src-tauri", "tauri.conf.json"), "utf8"));
writeFileSync(path.join(appDir, "VERSI"), conf.version + "\n");
console.log(`kode Python: ${files.length} berkas -> ${appDir}`);

// ---- 2. uv (Windows)
if (process.platform === "win32") {
  const uvCache = path.join(desktop, ".cache", "uv.exe");
  if (!existsSync(uvCache)) {
    console.error(`
uv.exe belum ada di ${uvCache}
Unduh sekali dari rilis resmi:
  https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip
lalu ekstrak uv.exe ke folder desktop/.cache/`);
    process.exit(1);
  }
  mkdirSync(path.join(res, "bin"), { recursive: true });
  cpSync(uvCache, path.join(res, "bin", "uv.exe"));
  console.log(`uv: ${uvCache}`);
}
