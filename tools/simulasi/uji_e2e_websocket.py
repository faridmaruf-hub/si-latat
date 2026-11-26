import asyncio
import json
import sys
import time
import urllib.request
import wave

import numpy as np
import websockets

BASE = "http://127.0.0.1:8765"
WAV = sys.argv[1]
MODEL = sys.argv[2] if len(sys.argv) > 2 else "small"
NAMES = ["Pak Andika", "Bu Zira", "Mas David", "Monsieur Paul"]  # urutan kemunculan


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


def get(path):
    return urllib.request.urlopen(BASE + path).read()


async def main():
    for _ in range(30):
        try:
            get("/")
            break
        except Exception:
            await asyncio.sleep(1)
    sid = post("/api/sessions", {"title": "Rapat Uji Coba", "participants": NAMES, "threshold": 0.75})["sid"]
    with wave.open(WAV) as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
    asked = []
    async with websockets.connect(f"ws://127.0.0.1:8765/ws/{sid}", max_size=None) as ws:
        await ws.recv()  # state awal

        async def reader():
            async for raw in ws:
                ev = json.loads(raw)
                if ev["type"] == "new_speaker":
                    name = NAMES[len(asked)]
                    asked.append(name)
                    print(f"  TANYA 'Siapa ini?' @ {ev['start']:.1f}s -> jawab {name}")
                    clip = get(f"/api/sessions/{sid}/clip/{ev['speaker_id']}")
                    print(f"     (contoh suara tersedia: {len(clip)} byte)")
                    await ws.send(json.dumps({"type": "label", "speaker_id": ev["speaker_id"], "name": name}))
                elif ev["type"] == "state" and not ev["recording"]:
                    return ev

        task = asyncio.create_task(reader())
        for i in range(0, audio.size, 1600):
            await ws.send(audio[i:i + 1600].astype("<f4").tobytes())
            await asyncio.sleep(0.01)
        await ws.send(json.dumps({"type": "stop"}))
        state = await asyncio.wait_for(task, 60)
    print(f"\nPertanyaan: {len(asked)}; pembicara: {[s['label'] for s in state['speakers']]}")

    t0 = time.time()
    post(f"/api/sessions/{sid}/transcribe", {"model": MODEL, "language": "auto"})
    while True:
        job = json.loads(get(f"/api/sessions/{sid}/transcribe"))
        if job["status"] != "running":
            break
        await asyncio.sleep(2)
    print(f"Transkripsi: {job['status']} {job.get('error') or ''} ({time.time() - t0:.0f} dtk, model {MODEL})\n")
    if job["status"] == "done":
        print(get(f"/api/sessions/{sid}/files/transkrip.md").decode("utf-8"))


asyncio.run(main())
