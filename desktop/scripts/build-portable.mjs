// Build portable: exe + folder resources/ tanpa installer, lalu di-zip.
// Pola sama dengan MIG Hub: resource_dir() di Windows = folder tempat exe berada,
// jadi resources/ di samping exe berperilaku sama dengan versi terpasang.
// Sumber daya disalin langsung dari src-tauri/resources (bukan target/release/resources
// yang terbukti kadang tidak memperbarui berkas baru pada build bertahap).
import { execFileSync, execSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const conf = JSON.parse(readFileSync(path.join(root, "src-tauri/tauri.conf.json"), "utf8"));
const name = conf.productName;
const version = conf.version;

console.log("> tauri build --no-bundle");
execSync("npx tauri build --no-bundle", { cwd: root, stdio: "inherit" });

const exe = path.join(root, "src-tauri/target/release", `${name}.exe`);
if (!existsSync(exe)) throw new Error(`exe tidak ditemukan: ${exe}`);

const outDir = path.join(root, "dist-portable", `${name} ${version} (portable)`);
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
cpSync(exe, path.join(outDir, `${name}.exe`));
cpSync(path.join(root, "src-tauri/resources"), path.join(outDir, "resources"), { recursive: true });
// Penanda: versi portable tidak memasang pembaruan sendiri (hanya diberi tautan unduhan).
writeFileSync(path.join(outDir, "resources", "PORTABLE"), "");
console.log(`\nPortable siap:\n  ${outDir}`);

const zip = `${outDir}.zip`;
rmSync(zip, { force: true });
// Jalur dikirim lewat variabel lingkungan: tanda petik di jalur (mis. "MA'RUF")
// merusak string PowerShell jika disisipkan langsung ke perintah.
execFileSync("powershell", ["-NoProfile", "-Command",
  "Compress-Archive -Path (Join-Path $env:TC_SRC '*') -DestinationPath $env:TC_ZIP -Force"],
  { stdio: "inherit", env: { ...process.env, TC_SRC: outDir, TC_ZIP: zip } });
console.log(`Zip:\n  ${zip}`);
