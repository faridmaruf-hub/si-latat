// Uji mode impor di Edge headless: pilih berkas rekaman, analisis, beri nama
// pembicara lewat blok di jalur pembicara, koreksi dari playhead, lalu ambil
// tangkapan layar. Server uji harus berjalan di port 8766.
//   node tools/simulasi/uji_impor_edge.mjs EDGE_EXE BERKAS_AUDIO OUTDIR
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";

const [, , EDGE, FILE, OUT] = process.argv;
mkdirSync(OUT, { recursive: true });
const PORT = 9334;
const edge = spawn(EDGE, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${OUT}/profile`,
  "--window-size=1440,1000", "--no-first-run", "--autoplay-policy=no-user-gesture-required",
  "about:blank",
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

await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("DOM.enable");
await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await cdp("Page.navigate", { url: "http://127.0.0.1:8766/" });
await sleep(1500);

// 1. Persiapan: pilih sumber "Dari rekaman", isi peserta, pilih berkas.
await js(`document.getElementById("tab-file").click();
          document.getElementById("in-participants").value = "Andika\\nZira\\nDavid\\nPaul";`);
const doc = await cdp("DOM.getDocument");
const node = await cdp("DOM.querySelector", { nodeId: doc.result.root.nodeId, selector: "#in-file" });
await cdp("DOM.setFileInputFiles", { nodeId: node.result.nodeId, files: [FILE] });
await shot("1-persiapan-impor");
await js(`document.getElementById("btn-import").click()`);
await sleep(400);
await shot("2-analisis");
for (let i = 0; i < 120; i++) {
  if (await js(`!document.getElementById("player").hidden`)) break;
  const err = await js(`document.getElementById("setup-error").hidden ? "" : document.getElementById("setup-error").textContent`);
  if (err) { console.log("GAGAL:", err); break; }
  await sleep(500);
}
await sleep(1200);
await shot("3-pratinjau");
console.log("pratinjau:", await js(`JSON.stringify({ peaks: st.peaks && st.peaks.length,
  maxPeak: st.peaks && Math.max(...st.peaks), dur: st.duration, segs: st.segList.length,
  view: viewRange(), canvas: [document.getElementById("wave").width, document.getElementById("wave").clientWidth] })`));

// 2. Beri nama tiap pembicara terdeteksi lewat kartu "Siapa ini?" (jawaban
//    sesuai suara TTS: urutan kemunculan Andika, Zira, Paul).
const answers = ["Andika", "Zira", "Paul"];
const cards = await js(`[...document.querySelectorAll(".qcard")].map((c) => c.querySelector(".q-title").textContent)`);
console.log("kartu Siapa ini?:", cards);
for (const name of answers) {
  // kartu terbaru di atas; jawab dari yang paling awal muncul
  await js(`(() => { const cs = [...document.querySelectorAll(".qcard")]; const c = cs[cs.length - 1];
            if (!c) return; c.querySelector("input").value = ${JSON.stringify(name)};
            c.querySelector(".btn.primary").click(); })()`);
  await sleep(400);
}
await shot("4-setelah-nama");

// 3. Klik blok di jalur pembicara pada detik ~23 (David, dikira Andika), lalu
//    tekan channel David (angka sesuai urutan konsol).
await js(`document.getElementById("in-zoom").value = "0"; document.getElementById("in-zoom").dispatchEvent(new Event("change"));`);
await sleep(300);
const clickLane = async (t) => {
  const pos = await js(`(() => { const r = document.getElementById("wave").getBoundingClientRect();
    const dur = document.getElementById("audio").duration;
    return { x: r.left + (${t} / dur) * r.width, y: r.bottom - 12 }; })()`);
  for (const type of ["mousePressed", "mouseReleased"])
    await cdp("Input.dispatchMouseEvent", { type, x: pos.x, y: pos.y, button: "left", clickCount: 1 });
};
await clickLane(23);
await sleep(800);
await shot("5-blok-diklik");
const davidKey = await js(`(() => { const s = [...document.querySelectorAll("#console .strip .scribble")].map((e) => e.textContent);
  return String(s.indexOf("David") + 1); })()`);
console.log("tombol David =", davidKey);
await key(davidKey);
await sleep(1200);
await shot("6-setelah-koreksi");
await clickLane(48);
await sleep(600);
await key(davidKey);
await sleep(1200);
await key(" "); // jeda
const labels = await js(`[...document.querySelectorAll("#timeline li")].map((li) =>
  li.querySelector(".t").textContent + " " + li.querySelector(".chip").textContent)`);
console.log("garis waktu:\n  " + labels.join("\n  "));
await shot("7-akhir");

console.log("log browser:", logs.length ? logs.join("\n") : "(bersih)");
ws.close();
edge.kill();
process.exit(0);
