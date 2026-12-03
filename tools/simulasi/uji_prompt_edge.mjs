// Uji alur lengkap sampai prompt untuk Claude di Edge headless:
// persiapan (jenis Acara, pembicara + jabatan + bagian acara) -> impor berkas
// -> beri nama -> transkripsi (model small) -> panel "Dokumen untuk Claude"
// -> salin prompt. Server uji harus di port 8766.
//   node tools/simulasi/uji_prompt_edge.mjs EDGE_EXE BERKAS_AUDIO OUTDIR
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";

const [, , EDGE, FILE, OUT] = process.argv;
mkdirSync(OUT, { recursive: true });
const PORT = 9336;
const edge = spawn(EDGE, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${OUT}/profile`,
  "--window-size=1440,1000", "--no-first-run", "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
for (let i = 0; i < 40 && !target; i++) {
  await sleep(250);
  try { target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find((t) => t.type === "page"); } catch {}
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const waiting = new Map(); const logs = [];
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") logs.push("EXCEPTION " + JSON.stringify(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
};
const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const js = async (expr) => (await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true, userGesture: true })).result?.result?.value;
const shot = async (name, full = false) => {
  const opts = { format: "png" };
  if (full) {
    const h = await js("document.documentElement.scrollHeight");
    opts.clip = { x: 0, y: 0, width: 1440, height: h, scale: 1 };
    opts.captureBeyondViewport = true;
  }
  const r = await cdp("Page.captureScreenshot", opts);
  writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64"));
  console.log("screenshot", name);
};
const waitFor = async (expr, ms = 120000) => {
  const t = Date.now();
  while (Date.now() - t < ms) { if (await js(expr)) return true; await sleep(500); }
  return false;
};

await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("DOM.enable");
await cdp("Emulation.setFocusEmulationEnabled", { enabled: true });
await cdp("Browser.grantPermissions", { origin: "http://127.0.0.1:8766", permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"] }).catch(() => {});
await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await cdp("Page.navigate", { url: "http://127.0.0.1:8766/" });
await sleep(1500);

await js(`document.getElementById("tab-file").click(); document.getElementById("kind-acara").click();
  document.getElementById("in-title").value = "Seminar Nasional Uji";
  document.getElementById("in-place").value = "Auditorium Kampus";
  document.getElementById("in-participants").value =
    "Andika | Ketua Panitia | Laporan panitia\\nZira | Narasumber | Paparan materi\\nDavid | Moderator | Moderator\\nPaul | Rektor | Sambutan Rektor";`);
const doc = await cdp("DOM.getDocument");
const node = await cdp("DOM.querySelector", { nodeId: doc.result.root.nodeId, selector: "#in-file" });
await cdp("DOM.setFileInputFiles", { nodeId: node.result.nodeId, files: [FILE] });
await shot("1-persiapan-acara", true);
await js(`document.getElementById("btn-import").click()`);
if (!await waitFor(`!document.getElementById("player").hidden`)) console.log("GAGAL: pratinjau tidak muncul");
await sleep(1000);

for (const name of ["Andika", "Zira", "Paul"]) {
  await js(`(() => { const cs = [...document.querySelectorAll(".qcard")]; const c = cs[cs.length - 1];
            if (!c) return; c.querySelector("input").value = ${JSON.stringify(name)};
            c.querySelector(".btn.primary").click(); })()`);
  await sleep(400);
}
await shot("2-konsol-dengan-jabatan");

await js(`document.getElementById("in-model").value = "small"; document.getElementById("btn-transcribe").click()`);
if (!await waitFor(`!document.getElementById("prompt-panel").hidden`, 300000)) console.log("GAGAL: transkripsi");
await sleep(500);
await js(`(() => { const row = [...document.querySelectorAll("#prompt-form .person")].find((r) => r.dataset.name === "Andika");
  if (row) row.querySelector("input").value = "Ketua Panitia Seminar";
  document.getElementById("p-notes").value = "Fokus pada pesan narasumber."; })()`);
await shot("3-panel-prompt", true);
await js(`document.getElementById("btn-prompt").click()`);
await sleep(1500);
console.log("pesan:", await js(`document.getElementById("prompt-msg").textContent`));
console.log("clipboard:", await js(`navigator.clipboard.readText().then((t) => t.length + " karakter", (e) => "tidak terbaca: " + e.message)`));
const prompt = await js(`fetch(document.getElementById("dl-prompt").href).then((r) => r.text())`);
console.log("---- prompt-claude.md (awal) ----\n" + prompt.split("\n").slice(0, 40).join("\n"));
await shot("4-prompt-tersalin", true);
console.log("log browser:", logs.length ? logs.join("\n") : "(bersih)");
edge.kill();
process.exit(0);
