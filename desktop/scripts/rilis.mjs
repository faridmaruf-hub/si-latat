// Menyiapkan satu rilis Si Latat (lihat docs/APLIKASI-DESKTOP.md, bagian "Rilis & pembaruan otomatis").
//
//   node scripts/rilis.mjs              build semuanya ke dist-rilis/v<versi>/ (butuh kunci)
//   node scripts/rilis.mjs --terbitkan  unggah hasil build yang SUDAH ADA di publik/ ke rilis
//                                       GitHub (gh); tidak membangun ulang, tidak butuh kunci
//
// Hasil:
//   publik/  installer NSIS + MSI tanpa kop, bertanda tangan, latest.json, portable zip.
//            Inilah yang diunggah ke GitHub; aplikasi yang terpasang memperbarui diri dari sini.
//   biro/    installer NSIS berkop UMBJM untuk PEMASANGAN PERTAMA di komputer biro.
//            Tidak pernah diunggah. Kop disalin ke Dokumen\Si Latat saat pertama dibuka,
//            jadi tetap ada setelah diperbarui dari rilis publik.
//
// Perlu kunci tanda tangan (dibuat sekali, disimpan pemilik):
//   TAURI_SIGNING_PRIVATE_KEY           jalur berkas kunci rahasia (atau isinya)
//   TAURI_SIGNING_PRIVATE_KEY_PASSWORD  kata sandinya
// Catatan rilis: desktop/catatan-rilis/<versi>.md (tampil di layar "versi baru tersedia").
import { execFileSync, execSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const repo = path.dirname(root);
const conf = JSON.parse(readFileSync(path.join(root, "src-tauri/tauri.conf.json"), "utf8"));
const versi = conf.version;
const tag = `v${versi}`;
const REPO_GH = "faridmaruf-hub/si-latat";
const terbitkan = process.argv.includes("--terbitkan");

const gagal = (pesan) => { console.error(`\nBERHENTI: ${pesan}`); process.exit(1); };
const catatanBerkas = path.join(root, "catatan-rilis", `${versi}.md`);
const out = path.join(root, "dist-rilis", tag);
const publik = path.join(out, "publik");
const biro = path.join(out, "biro");

if (terbitkan) {
  if (!existsSync(path.join(publik, "latest.json"))) gagal(`belum ada build: ${publik}`);
  const terbit = JSON.parse(readFileSync(path.join(publik, "latest.json"), "utf8")).version;
  if (terbit !== versi) gagal(`latest.json versi ${terbit}, tauri.conf.json ${versi}`);
  const berkas = readdirSync(publik).map((f) => path.join(publik, f));
  console.log(`Menerbitkan ${tag} ke GitHub (${berkas.length} berkas)...`);
  execFileSync("gh", ["release", "create", tag, "--repo", REPO_GH, "--title", `Si Latat ${tag}`,
    "--notes-file", catatanBerkas, ...berkas], { stdio: "inherit" });
  process.exit(0);
}
if (!process.env.TAURI_SIGNING_PRIVATE_KEY) {
  gagal("TAURI_SIGNING_PRIVATE_KEY belum diisi (jalur kunci rahasia tanda tangan).");
}
if (!existsSync(catatanBerkas)) gagal(`catatan rilis belum ada: ${catatanBerkas}`);
const catatan = readFileSync(catatanBerkas, "utf8").trim();
const kop = path.join(repo, "skill", "si-latat", "assets", "templat-kop-umbjm.docx");
if (!existsSync(kop)) gagal(`kop UMBJM tidak ada (${kop}); installer biro butuh kop.`);
const pyVersi = readFileSync(path.join(repo, "tukang_catat", "__init__.py"), "utf8")
  .match(/__version__ = "([^"]+)"/)[1];
if (pyVersi !== versi) gagal(`tukang_catat.__version__ (${pyVersi}) ≠ tauri.conf.json (${versi}).`);

rmSync(out, { recursive: true, force: true });
mkdirSync(publik, { recursive: true });
mkdirSync(biro, { recursive: true });
const bundel = path.join(root, "src-tauri/target/release/bundle");
const nama = conf.productName;                 // "Si Latat"
const namaUnggah = nama.replace(/ /g, ".");    // GitHub mengganti spasi dengan titik

function build(env) {
  rmSync(bundel, { recursive: true, force: true });
  execSync("npx tauri build", { cwd: root, stdio: "inherit", env: { ...process.env, ...env } });
}
function ambil(sub, berkas, ke, namaBaru = berkas) {
  const src = path.join(bundel, sub, berkas);
  if (!existsSync(src)) gagal(`tidak ditemukan: ${src}`);
  cpSync(src, path.join(ke, namaBaru));
  return path.join(ke, namaBaru);
}

// ---- 1. publik (tanpa kop)
console.log(`\n=== 1/3 build publik ${tag} (tanpa kop, bertanda tangan)`);
build({ SI_LATAT_TANPA_KOP: "1" });
const exe = `${nama}_${versi}_x64-setup.exe`;
const msi = `${nama}_${versi}_x64_en-US.msi`;
const exeU = `${namaUnggah}_${versi}_x64-setup.exe`;
const msiU = `${namaUnggah}_${versi}_x64_en-US.msi`;
ambil("nsis", exe, publik, exeU);
ambil("msi", msi, publik, msiU);
const sigExe = readFileSync(ambil("nsis", `${exe}.sig`, publik, `${exeU}.sig`), "utf8").trim();
const sigMsi = readFileSync(ambil("msi", `${msi}.sig`, publik, `${msiU}.sig`), "utf8").trim();
const unduh = (f) => `https://github.com/${REPO_GH}/releases/download/${tag}/${f}`;
const nsisInfo = { signature: sigExe, url: unduh(exeU) };
writeFileSync(path.join(publik, "latest.json"), JSON.stringify({
  version: versi,
  notes: catatan,
  pub_date: new Date().toISOString(),
  platforms: {
    "windows-x86_64": nsisInfo,
    "windows-x86_64-nsis": nsisInfo,
    "windows-x86_64-msi": { signature: sigMsi, url: unduh(msiU) },
  },
}, null, 2) + "\n");

console.log(`\n=== 2/3 portable publik`);
execSync("node scripts/build-portable.mjs", { cwd: root, stdio: "inherit",
  env: { ...process.env, SI_LATAT_TANPA_KOP: "1" } });
const zip = path.join(root, "dist-portable", `${nama} ${versi} (portable).zip`);
cpSync(zip, path.join(publik, `${namaUnggah}_${versi}_portable.zip`));

// ---- 2. biro (berkop, untuk pemasangan pertama)
console.log(`\n=== 3/3 build biro ${tag} (berkop, tidak diunggah)`);
build({});
ambil("nsis", exe, biro, `${nama}_${versi}_x64-setup (UMBJM, berkop).exe`);

console.log(`\nSelesai: ${out}`);
for (const d of [publik, biro]) for (const f of readdirSync(d)) console.log(`  ${path.basename(d)}/${f}`);

console.log(`\nBelum diterbitkan. Setelah diperiksa: node scripts/rilis.mjs --terbitkan`);
