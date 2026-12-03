// Uji sumber "Audio tab / layar" di Edge headless: satu tab memutar rekaman
// (pura-pura siaran live), Tukang Catat menangkap audio tab itu, notulis
// menekan channel, lalu rekaman dihentikan. Server uji harus di port 8766.
//   node tools/simulasi/uji_tab_edge.mjs EDGE_EXE WAV OUTDIR
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [, , EDGE, WAV, OUT] = process.argv;
mkdirSync(OUT, { recursive: true });
const TITLE = "Siaran Uji Tukang Catat";
const page = `${OUT}/siaran.html`;
writeFileSync(page, `<!doctype html><title>${TITLE}</title><h1>${TITLE}</h1>
<audio id="a" src="${pathToFileURL(WAV)}" controls></audio>`);

const PORT = 9335;
const edge = spawn(EDGE, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${OUT}/profile`,
  "--window-size=1440,1000", "--no-first-run", "--autoplay-policy=no-user-gesture-required",
  `--auto-select-tab-capture-source-by-title=${TITLE}`, "--allow-file-access-from-files",
  "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const targets = async () => (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).filter((t) => t.type === "page");
let first;
for (let i = 0; i < 40 && !first; i++) { await sleep(250); try { first = (await targets())[0]; } catch {} }

function connect(target) {
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0; const waiting = new Map(); const logs = [];
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); }
    if (d.method === "Runtime.consoleAPICalled") logs.push(d.params.args.map((a) => a.value).join(" "));
    if (d.method === "Runtime.exceptionThrown") logs.push("EXCEPTION " + JSON.stringify(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
  };
  const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const js = async (expr) => (await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true, userGesture: true })).result?.result?.value;
  return new Promise((r) => (ws.onopen = () => r({ ws, cdp, js, logs })));
}

// Tab 1: "siaran"
const siaran = await connect(first);
await siaran.cdp("Page.enable");
await siaran.cdp("Page.navigate", { url: pathToFileURL(page).href });
await sleep(1000);

// Tab 2: Tukang Catat
const created = await (await fetch(`http://127.0.0.1:${PORT}/json/new?http://127.0.0.1:8766/`, { method: "PUT" })).json();
const app = await connect(created);
await app.cdp("Runtime.enable"); await app.cdp("Page.enable");
await app.cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await sleep(1500);
const shot = async (name) => {
  const r = await app.cdp("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64"));
  console.log("screenshot", name);
};
await app.js(`document.querySelector('input[name="src"][value="tab"]').click();
  document.getElementById("in-title").value = "Uji audio tab";
  document.getElementById("in-participants").value = "Andika\\nZira\\nDavid\\nPaul";
  document.querySelector('input[name="src"][value="tab"]').dispatchEvent(new Event("change"));`);
await shot("1-persiapan-tab");

await app.js(`document.getElementById("btn-start").click()`);
await sleep(1500);
const err = await app.js(`document.getElementById("setup-error").hidden ? "" : document.getElementById("setup-error").textContent`);
if (err) console.log("GAGAL MULAI:", err);
// mulai "siaran"
await siaran.js(`document.getElementById("a").play().then(() => "putar").catch((e) => "gagal putar: " + e.message)`).then((r) => console.log("siaran:", r));
const t0 = Date.now();
const plan = [[3.0, "1"], [14.0, "2"], [23.5, "3"], [38.5, "4"], [44.0, "2"], [48.5, "3"], [53.0, "1"]];
let vuMin = 100;
for (const [t, k] of plan) {
  while ((Date.now() - t0) / 1000 < t) {
    await sleep(100);
    const w = parseFloat(await app.js(`document.getElementById("vu-fill").style.width`)) || 100;
    vuMin = Math.min(vuMin, w);
  }
  await app.js(`document.dispatchEvent(new KeyboardEvent("keydown", {key: ${JSON.stringify(k)}, bubbles: true}))`);
}
console.log("VU tertinggi (100 = diam):", (100 - vuMin).toFixed(0));
while ((Date.now() - t0) / 1000 < 60) await sleep(200);
await shot("2-konsol-tab");
// Berhenti lewat "Berhenti berbagi" (track berakhir) tidak bisa dipicu di headless; pakai tombol.
await app.js(`document.getElementById("btn-stop").click()`);
await sleep(2500);
const res = await app.js(`JSON.stringify({ timer: document.getElementById("timer").textContent,
  segs: [...document.querySelectorAll("#timeline li")].map((li) => li.querySelector(".t").textContent + " " + li.querySelector(".chip").textContent) })`);
console.log("hasil:", res);
await shot("3-akhir");
console.log("log browser:", app.logs.length ? app.logs.join("\n") : "(bersih)");
edge.kill();
process.exit(0);
