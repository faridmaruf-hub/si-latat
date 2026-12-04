// Layar pembuka: periksa komponen → (pasang) → nyalakan server → pindah ke aplikasi.
const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const $ = (id) => document.getElementById(id);

function tampil(nama) {
  for (const v of ["v-tunggu", "v-berhenti", "v-komponen"]) $(v).hidden = v !== nama;
}

function tunggu(teks) {
  $("tunggu-teks").textContent = teks;
  tampil("v-tunggu");
}

function isiKaki(s) {
  $("versi").textContent = `v${s.versi}`;
  $("f-rekaman").textContent = s.folder_rekaman;
  $("f-data").textContent = s.folder_data;
}

function tampilkanKomponen(s) {
  const ul = $("daftar");
  ul.innerHTML = "";
  for (const k of s.komponen) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="tanda">${k.ada ? "✅" : "⚠️"}</span>
      <div><div class="nama"></div><div class="ket"></div></div>
      <span class="lbl ${k.ada ? "ada" : "belum"}">${k.ada ? "terpasang" : "belum terpasang"}</span>`;
    li.querySelector(".nama").textContent = k.nama;
    li.querySelector(".ket").textContent = k.keterangan;
    ul.append(li);
  }
  $("peringatan").hidden = s.siap;
  $("peringatan-uv").hidden = s.uv_ada;
  const disk = $("peringatan-disk");
  disk.hidden = s.ruang_cukup;
  if (!s.ruang_cukup) {
    disk.innerHTML = `<b>Ruang disk hampir penuh.</b> Tersisa ${s.ruang_kosong_gb.toFixed(1)} GB.
      Tukang Catat membutuhkan sekitar 3 GB (pustaka, model transkripsi, dan rekaman).`;
  }
  $("manual").textContent = s.perintah_manual;
  $("btn-pasang").disabled = !s.uv_ada || s.sedang_memasang;
  $("btn-pasang").textContent = s.komponen.some((k) => k.ada) ? "Lengkapi sekarang" : "Pasang sekarang";
  tampil("v-komponen");
}

async function periksa() {
  tunggu("Memeriksa komponen…");
  let s;
  try {
    s = await invoke("status");
  } catch (e) {
    $("hasil").hidden = false;
    $("hasil").className = "peringatan bahaya";
    $("hasil").innerHTML = `<b>Gagal memeriksa komponen.</b>${String(e)}`;
    tampil("v-komponen");
    return;
  }
  isiKaki(s);
  if (s.siap) return nyalakan();
  tampilkanKomponen(s);
}

async function nyalakan() {
  tunggu("Menyalakan mesin Tukang Catat… (pertama kali bisa sampai satu menit)");
  try {
    const url = await invoke("mulai");
    location.replace(url);
  } catch (e) {
    $("berhenti-log").textContent = String(e);
    tampil("v-berhenti");
  }
}

// ---- pemasangan
let jumlahLangkah = 4;
const log = $("log");
function tulisLog(baris) {
  log.textContent += baris + "\n";
  if (log.textContent.length > 60000) log.textContent = log.textContent.slice(-40000);
  log.scrollTop = log.scrollHeight;
}

listen("pasang-log", (e) => tulisLog(e.payload));
listen("pasang-langkah", (e) => {
  const { ke, dari, judul } = e.payload;
  jumlahLangkah = dari;
  $("langkah-judul").textContent = judul;
  $("langkah-ke").textContent = `langkah ${ke} dari ${dari}`;
  $("bar-isi").style.width = `${((ke - 1) / dari) * 100}%`;
  tulisLog(`\n=== ${judul} ===`);
});
listen("pasang-selesai", async (e) => {
  const { ok, pesan } = e.payload;
  $("btn-cek").disabled = false;
  if (ok) {
    $("bar-isi").style.width = "100%";
    await periksa();
    return;
  }
  $("btn-pasang").disabled = false;
  $("btn-pasang").textContent = "Coba lagi";
  const h = $("hasil");
  h.hidden = false;
  h.className = "peringatan bahaya";
  h.innerHTML = `<b>Pemasangan belum berhasil.</b><span></span><br>
    Periksa sambungan internet lalu klik <b>Coba lagi</b>. Jika tetap gagal, periksa apakah antivirus
    memblokir, atau gunakan cara manual di bawah.`;
  h.querySelector("span").textContent = pesan;
});

$("btn-pasang").addEventListener("click", async () => {
  $("btn-pasang").disabled = true;
  $("btn-cek").disabled = true;
  $("hasil").hidden = true;
  $("kemajuan").hidden = false;
  // Selama memasang, peringatan panjang diringkas agar kemajuan langsung terlihat.
  $("peringatan").hidden = true;
  $("kemajuan").scrollIntoView({ behavior: "smooth", block: "start" });
  log.textContent = "";
  try {
    await invoke("pasang");
  } catch (e) {
    tulisLog(String(e));
    $("btn-pasang").disabled = false;
    $("btn-cek").disabled = false;
  }
});
$("btn-cek").addEventListener("click", periksa);
$("btn-nyalakan").addEventListener("click", nyalakan);
$("btn-salin").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("manual").textContent);
  $("btn-salin").textContent = "Tersalin ✓";
  setTimeout(() => ($("btn-salin").textContent = "Salin perintah"), 1500);
});
$("f-rekaman").addEventListener("click", (e) => { e.preventDefault(); invoke("buka_folder", { jenis: "rekaman" }); });
$("f-data").addEventListener("click", (e) => { e.preventDefault(); invoke("buka_folder", { jenis: "data" }); });

// ---- mulai
if (new URLSearchParams(location.search).has("berhenti")) {
  invoke("status").then(isiKaki).catch(() => {});
  $("berhenti-log").textContent = "Lihat server.log di folder komponen & log untuk rinciannya.";
  tampil("v-berhenti");
} else {
  periksa();
}
