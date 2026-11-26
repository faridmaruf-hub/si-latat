// Menjalankan Tukang Catat di Edge headless dengan "mikrofon palsu" (file WAV),
// menekan tombol konsol seperti notulis, lalu mengambil tangkapan layar.
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";

const [, , EDGE, WAV, OUT] = process.argv;
mkdirSync(OUT, { recursive: true });
const PORT = 9333;
const edge = spawn(EDGE, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${OUT}/profile`,
  "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
  `--use-file-for-fake-audio-capture=${WAV}%noloop`, "--window-size=1440,1000",
  "--no-first-run", "--autoplay-policy=no-user-gesture-required", "about:blank",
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
  if (d.method === "Runtime.consoleAPICalled") logs.push(d.params.args.map((a) => a.value).join(" "));
  if (d.method === "Runtime.exceptionThrown") logs.push("EXCEPTION " + JSON.stringify(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
};
const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const js = async (expr) => (await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const shot = async (name) => {
  const r = await cdp("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64"));
  console.log("screenshot", name);
};
const key = (k) => js(`document.dispatchEvent(new KeyboardEvent("keydown", {key: ${JSON.stringify(k)}, bubbles: true}))`);

await cdp("Runtime.enable"); await cdp("Page.enable");
await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await cdp("Page.navigate", { url: "http://127.0.0.1:8766/" });
await sleep(1500);
await js(`localStorage.setItem("tema", "malam"); location.reload()`);
await sleep(1500);
await js(`document.getElementById("in-title").value = "Uji Konsol (simulasi TV)";
          document.getElementById("in-participants").value = "Andika\\nZira\\nDavid";`);
await shot("1-persiapan-malam");
await js(`document.getElementById("btn-start").click()`);
const t0 = Date.now();
// jadwal tekan tombol (detik di file WAV, sudah termasuk 1 dtk hening awal)
const plan = [[4.2, "1"], [14.5, "2"], [23.4, "3"], [29.3, "1"], [37.0, "N"], [41.5, "2"], [45.0, "3"], [49.3, "1"]];
let shotDone = false;
for (const [t, k] of plan) {
  while ((Date.now() - t0) / 1000 < t) await sleep(50);
  await key(k);
  console.log(`t=${((Date.now() - t0) / 1000).toFixed(1)} tekan ${k}`);
  if (k === "N") {
    await sleep(2600);
    await shot("2-konsol-malam-orang-baru");
    // jawab "Siapa ini?" untuk orang baru
    await js(`(() => { const c = document.querySelector(".qcard"); if (!c) return "tidak ada kartu";
              const i = c.querySelector("input"); i.value = "Paul";
              c.querySelector(".btn.primary").click(); return "dijawab"; })()`).then((r) => console.log("kartu:", r));
  }
}
while ((Date.now() - t0) / 1000 < 54) await sleep(100);
await shot("3-konsol-malam-akhir");
await js(`document.getElementById("btn-stop").click()`);
await sleep(1500);
await js(`document.getElementById("btn-theme").click()`);
await sleep(500);
await shot("4-selesai-siang");
const state = await js(`fetch("/api/sessions/" + st.sid + "/files/session.json").then(r => r.json())`);
writeFileSync(`${OUT}/session.json`, JSON.stringify(state, null, 1));
console.log("console logs:", logs.slice(-10));
ws.close(); edge.kill();
process.exit(0);
