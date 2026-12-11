//! Si Latat (desktop): jendela Tauri + server Python lokal.
//!
//! Alur:
//! 1. Layar pembuka (`ui/index.html`) memanggil `status`: memeriksa komponen yang
//!    dibutuhkan (Python, pustaka, model suara) dan ruang disk.
//! 2. Jika ada yang belum terpasang, layar menampilkan peringatan dan tombol
//!    **Pasang sekarang** → `pasang` menjalankan `uv` (dibundel) untuk memasang
//!    Python 3.12 + pustaka ke folder data pengguna, lalu mengunduh model suara.
//!    Kemajuan dikirim lewat event `pasang-log` / `pasang-langkah` / `pasang-selesai`.
//! 3. `mulai` menyalakan `run.py` (server hanya di 127.0.0.1), menunggu sampai siap,
//!    lalu jendela berpindah ke halaman aplikasi.
//!
//! Semua proses anak dimasukkan ke Job Object Windows: jika aplikasi ditutup (atau
//! berhenti mendadak), server Python ikut berhenti.
//!
//! Pembaruan: sebelum menyalakan server, layar pembuka memanggil `cek_pembaruan`
//! (latest.json di rilis GitHub terbaru, batas waktu singkat agar tetap cepat saat
//! offline). Bila ada versi baru, pengguna ditawari; `pasang_pembaruan` mengunduh
//! installer, memeriksa tanda tangannya dengan kunci publik di tauri.conf.json, lalu
//! memasangnya. Versi portable hanya diberi tautan unduhan.

use std::{
  fs,
  io::{BufRead, BufReader, Read},
  net::{SocketAddr, TcpListener, TcpStream},
  path::{Path, PathBuf},
  process::{Child, Command, Stdio},
  sync::{
    atomic::{AtomicBool, AtomicUsize, Ordering},
    Mutex,
  },
  thread,
  time::{Duration, Instant},
};

use serde::Serialize;
use tauri::{
  webview::NewWindowResponse, AppHandle, Emitter, Manager, RunEvent, Url, WebviewUrl,
  WebviewWindowBuilder,
};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::UpdaterExt;

const PYTHON_VERSI: &str = "3.12";
/// Port tetap (bukan acak) agar penyimpanan browser (nama notulis, unit) bertahan
/// antar sesi. 8765 sengaja dihindari: dipakai saat menjalankan `run.py` langsung.
const PORT_AWAL: u16 = 8770;
const RUANG_MINIMUM_GB: f64 = 3.0;
const HALAMAN_RILIS: &str = "https://github.com/faridmaruf-hub/si-latat/releases/latest";
/// Batas waktu pengecekan pembaruan: tanpa internet aplikasi tetap terbuka cepat.
const BATAS_CEK_PEMBARUAN: Duration = Duration::from_secs(5);

// ------------------------------------------------------------------ lokasi

struct Lokasi {
  /// Kode Python yang dibundel (resources/app). Bisa hanya-baca (Program Files).
  sumber: PathBuf,
  uv: Option<PathBuf>,
  /// %LOCALAPPDATA%\Si Latat: runtime Python, model, log.
  data: PathBuf,
  runtime: PathBuf,
  venv: PathBuf,
  model: PathBuf,
  /// Dokumen\Si Latat: rekaman & transkrip (mudah ditemukan pengguna).
  rekaman: PathBuf,
}

/// `resource_dir()` di Windows memberi jalur `\\?\C:\...`; Python dan banyak alat
/// lain kurang akrab dengan awalan itu.
fn tanpa_awalan(p: PathBuf) -> PathBuf {
  let s = p.to_string_lossy();
  match s.strip_prefix(r"\\?\") {
    Some(rest) if !rest.starts_with("UNC\\") => PathBuf::from(rest),
    _ => p,
  }
}

fn cari_di_path(nama: &str) -> Option<PathBuf> {
  let path = std::env::var_os("PATH")?;
  std::env::split_paths(&path).map(|d| d.join(nama)).find(|p| p.is_file())
}

fn lokasi(app: &AppHandle) -> Result<Lokasi, String> {
  let res = tanpa_awalan(app.path().resource_dir().map_err(|e| e.to_string())?).join("resources");
  let uv_nama = if cfg!(windows) { "uv.exe" } else { "uv" };
  let uv_bundel = res.join("bin").join(uv_nama);
  let uv = if uv_bundel.is_file() { Some(uv_bundel) } else { cari_di_path(uv_nama) };
  let data = app.path().local_data_dir().map_err(|e| e.to_string())?.join("Si Latat");
  let runtime = data.join("runtime");
  Ok(Lokasi {
    sumber: res.join("app"),
    uv,
    venv: runtime.join("venv"),
    model: data.join("models"),
    rekaman: app.path().document_dir().map_err(|e| e.to_string())?.join("Si Latat"),
    runtime,
    data,
  })
}

impl Lokasi {
  fn python(&self) -> PathBuf {
    if cfg!(windows) {
      self.venv.join("Scripts").join("python.exe")
    } else {
      self.venv.join("bin").join("python")
    }
  }
  fn req(&self) -> PathBuf {
    self.sumber.join("requirements.txt")
  }
  /// Salinan requirements.txt saat pemasangan terakhir berhasil. Jika isinya
  /// berbeda dengan versi aplikasi sekarang, pustaka perlu diperbarui.
  fn req_terpasang(&self) -> PathBuf {
    self.runtime.join("requirements.terpasang.txt")
  }
  fn log_server(&self) -> PathBuf {
    self.data.join("server.log")
  }
  fn env_uv(&self, cmd: &mut Command) {
    cmd
      .env("UV_PYTHON_INSTALL_DIR", self.runtime.join("python"))
      .env("UV_CACHE_DIR", self.runtime.join("cache"))
      .env("UV_NO_PROGRESS", "1")
      .env("NO_COLOR", "1");
  }
  fn env_python(&self, cmd: &mut Command) {
    cmd
      .env("TUKANG_CATAT_DATA", &self.rekaman)
      .env("TUKANG_CATAT_MODELS", &self.model)
      .env("PYTHONUTF8", "1")
      .env("PYTHONUNBUFFERED", "1")
      .env("PYTHONDONTWRITEBYTECODE", "1");
  }
}

// ------------------------------------------------------------------ proses anak

#[cfg(windows)]
mod job {
  use std::os::windows::io::AsRawHandle;
  use std::process::Child;
  use windows::core::PCWSTR;
  use windows::Win32::Foundation::HANDLE;
  use windows::Win32::System::JobObjects::{
    AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
    SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
  };

  /// Job Object yang mematikan semua anggotanya saat handle terakhir ditutup,
  /// yaitu saat proses Si Latat berakhir (normal maupun mendadak).
  pub struct Job(HANDLE);
  unsafe impl Send for Job {}
  unsafe impl Sync for Job {}

  impl Job {
    pub fn baru() -> Option<Job> {
      unsafe {
        let h = CreateJobObjectW(None, PCWSTR::null()).ok()?;
        let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        SetInformationJobObject(
          h,
          JobObjectExtendedLimitInformation,
          &info as *const _ as *const core::ffi::c_void,
          std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        )
        .ok()?;
        Some(Job(h))
      }
    }
    pub fn tambah(&self, child: &Child) {
      unsafe {
        let _ = AssignProcessToJobObject(self.0, HANDLE(child.as_raw_handle()));
      }
    }
  }
}

fn tanpa_jendela(cmd: &mut Command) {
  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }
  #[cfg(not(windows))]
  let _ = cmd;
}

struct Kondisi {
  server: Mutex<Option<(Child, String)>>,
  memasang: AtomicBool,
  keluar: AtomicBool,
  /// URL layar pembuka, untuk kembali ke sana jika server berhenti mendadak.
  asal: Mutex<Option<Url>>,
  #[cfg(windows)]
  job: Option<job::Job>,
}

impl Kondisi {
  fn daftarkan(&self, child: &Child) {
    #[cfg(windows)]
    if let Some(j) = &self.job {
      j.tambah(child);
    }
    #[cfg(not(windows))]
    let _ = child;
  }
  fn hentikan_server(&self) {
    if let Some((mut child, _)) = self.server.lock().unwrap().take() {
      let _ = child.kill();
      let _ = child.wait();
    }
  }
}

// ------------------------------------------------------------------ status

#[derive(Serialize)]
struct Komponen {
  id: &'static str,
  nama: &'static str,
  ada: bool,
  keterangan: String,
}

#[derive(Serialize)]
struct Status {
  versi: String,
  siap: bool,
  sedang_memasang: bool,
  komponen: Vec<Komponen>,
  uv_ada: bool,
  ruang_kosong_gb: Option<f64>,
  ruang_cukup: bool,
  folder_rekaman: String,
  folder_data: String,
  perintah_manual: String,
}

fn ruang_kosong_gb(p: &Path) -> Option<f64> {
  #[cfg(windows)]
  {
    use windows::core::HSTRING;
    use windows::Win32::Storage::FileSystem::GetDiskFreeSpaceExW;
    let mut cek = p.to_path_buf();
    while !cek.exists() {
      cek = cek.parent()?.to_path_buf();
    }
    let mut bebas: u64 = 0;
    unsafe {
      GetDiskFreeSpaceExW(&HSTRING::from(cek.as_os_str()), Some(&mut bebas), None, None).ok()?;
    }
    Some(bebas as f64 / 1e9)
  }
  #[cfg(not(windows))]
  {
    let _ = p;
    None
  }
}

fn kutip(p: &Path) -> String {
  format!("\"{}\"", p.display())
}

#[tauri::command]
fn status(app: AppHandle) -> Result<Status, String> {
  let l = lokasi(&app)?;
  let st = app.state::<Kondisi>();
  let py_ada = l.python().is_file();
  let req_sekarang = fs::read_to_string(l.req()).unwrap_or_default();
  let req_lama = fs::read_to_string(l.req_terpasang()).ok();
  let pustaka_ada = py_ada && req_lama.as_deref() == Some(req_sekarang.as_str());
  let model_ada = ["silero_vad.onnx", "speaker_embedding.onnx"]
    .iter()
    .all(|n| l.model.join(n).metadata().map(|m| m.len() > 0).unwrap_or(false));

  let komponen = vec![
    Komponen {
      id: "python",
      nama: "Python 3.12",
      ada: py_ada,
      keterangan: "Dipasang khusus untuk Si Latat (±30 MB). Tidak mengubah Python lain di komputer ini.".into(),
    },
    Komponen {
      id: "pustaka",
      nama: "Pustaka pengolah suara",
      ada: pustaka_ada,
      keterangan: if py_ada && req_lama.is_some() && !pustaka_ada {
        "Perlu diperbarui untuk versi aplikasi ini.".into()
      } else {
        "FastAPI, sherpa-onnx, faster-whisper, yt-dlp, dan lainnya (±400 MB unduhan).".into()
      },
    },
    Komponen {
      id: "model",
      nama: "Model pembeda suara",
      ada: model_ada,
      keterangan: "Deteksi suara (Silero VAD) dan sidik suara pembicara (WeSpeaker), ±26 MB.".into(),
    },
  ];
  let siap = komponen.iter().all(|k| k.ada);
  let ruang = ruang_kosong_gb(&l.data);

  let uv = l.uv.clone().unwrap_or_else(|| PathBuf::from("uv"));
  let perintah_manual = format!(
    "set UV_PYTHON_INSTALL_DIR={}\n\
     {} python install {PYTHON_VERSI}\n\
     {} venv --python {PYTHON_VERSI} --python-preference only-managed {}\n\
     {} pip install --python {} -r {}\n\
     set TUKANG_CATAT_MODELS={}\n\
     {} {}",
    l.runtime.join("python").display(),
    kutip(&uv),
    kutip(&uv),
    kutip(&l.venv),
    kutip(&uv),
    kutip(&l.python()),
    kutip(&l.req()),
    l.model.display(),
    kutip(&l.python()),
    kutip(&l.sumber.join("tools").join("unduh_model.py")),
  );

  Ok(Status {
    versi: app.package_info().version.to_string(),
    siap,
    sedang_memasang: st.memasang.load(Ordering::SeqCst),
    komponen,
    uv_ada: l.uv.is_some(),
    ruang_kosong_gb: ruang,
    ruang_cukup: ruang.map(|g| g >= RUANG_MINIMUM_GB).unwrap_or(true),
    folder_rekaman: l.rekaman.display().to_string(),
    folder_data: l.data.display().to_string(),
    perintah_manual,
  })
}

// ------------------------------------------------------------------ pemasangan

#[derive(Clone, Serialize)]
struct Langkah {
  ke: usize,
  dari: usize,
  judul: String,
}

#[derive(Clone, Serialize)]
struct Selesai {
  ok: bool,
  pesan: String,
}

/// Menjalankan satu perintah; setiap baris keluarannya dikirim ke layar.
fn jalankan(app: &AppHandle, mut cmd: Command) -> Result<(), String> {
  cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
  tanpa_jendela(&mut cmd);
  let mut child = cmd.spawn().map_err(|e| format!("tidak dapat menjalankan perintah: {e}"))?;
  app.state::<Kondisi>().daftarkan(&child);

  let alirkan = |r: Box<dyn Read + Send>, app: AppHandle| {
    thread::spawn(move || {
      let mut rd = BufReader::new(r);
      let mut buf = Vec::new();
      while rd.read_until(b'\n', &mut buf).map(|n| n > 0).unwrap_or(false) {
        for baris in String::from_utf8_lossy(&buf).split('\r') {
          let baris = baris.trim_end();
          if !baris.is_empty() {
            let _ = app.emit("pasang-log", baris.to_string());
          }
        }
        buf.clear();
      }
    })
  };
  let t1 = alirkan(Box::new(child.stdout.take().unwrap()), app.clone());
  let t2 = alirkan(Box::new(child.stderr.take().unwrap()), app.clone());
  let hasil = child.wait().map_err(|e| e.to_string())?;
  let _ = (t1.join(), t2.join());
  if hasil.success() {
    Ok(())
  } else {
    Err(format!("perintah berhenti dengan kode {}", hasil.code().unwrap_or(-1)))
  }
}

fn proses_pemasangan(app: &AppHandle) -> Result<(), String> {
  let l = lokasi(app)?;
  let uv = l.uv.clone().ok_or(
    "Pemasang uv tidak ditemukan. Pasang uv (https://docs.astral.sh/uv/) lalu coba lagi.",
  )?;
  fs::create_dir_all(&l.runtime).map_err(|e| e.to_string())?;

  let langkah: Vec<(&str, Box<dyn Fn() -> Command>)> = vec![
    ("Memasang Python 3.12", {
      let (uv, l) = (uv.clone(), lokasi(app)?);
      Box::new(move || {
        let mut c = Command::new(&uv);
        c.args(["python", "install", PYTHON_VERSI]);
        l.env_uv(&mut c);
        c
      })
    }),
    ("Menyiapkan lingkungan Python", {
      let (uv, l) = (uv.clone(), lokasi(app)?);
      Box::new(move || {
        let mut c = Command::new(&uv);
        c.args(["venv", "--allow-existing", "--python", PYTHON_VERSI, "--python-preference", "only-managed"])
          .arg(&l.venv);
        l.env_uv(&mut c);
        c
      })
    }),
    ("Mengunduh & memasang pustaka (±400 MB, beberapa menit)", {
      let (uv, l) = (uv.clone(), lokasi(app)?);
      Box::new(move || {
        let mut c = Command::new(&uv);
        c.args(["pip", "install", "--python"]).arg(l.python()).arg("-r").arg(l.req());
        l.env_uv(&mut c);
        c
      })
    }),
    ("Mengunduh model pembeda suara", {
      let l = lokasi(app)?;
      Box::new(move || {
        let mut c = Command::new(l.python());
        c.arg(l.sumber.join("tools").join("unduh_model.py")).current_dir(&l.sumber);
        l.env_python(&mut c);
        c
      })
    }),
  ];

  let dari = langkah.len();
  for (i, (judul, buat)) in langkah.iter().enumerate() {
    let _ = app.emit("pasang-langkah", Langkah { ke: i + 1, dari, judul: judul.to_string() });
    jalankan(app, buat()).map_err(|e| format!("{judul}: {e}"))?;
  }
  fs::copy(l.req(), l.req_terpasang()).map_err(|e| e.to_string())?;
  Ok(())
}

#[tauri::command]
fn pasang(app: AppHandle) -> Result<(), String> {
  let st = app.state::<Kondisi>();
  if st.memasang.swap(true, Ordering::SeqCst) {
    return Err("Pemasangan sedang berjalan.".into());
  }
  thread::spawn(move || {
    let hasil = proses_pemasangan(&app);
    app.state::<Kondisi>().memasang.store(false, Ordering::SeqCst);
    let _ = app.emit(
      "pasang-selesai",
      match hasil {
        Ok(()) => Selesai { ok: true, pesan: "Semua komponen terpasang.".into() },
        Err(e) => Selesai { ok: false, pesan: e },
      },
    );
  });
  Ok(())
}

// ------------------------------------------------------------------ server

fn pilih_port() -> Result<u16, String> {
  (PORT_AWAL..PORT_AWAL + 30)
    .find(|p| TcpListener::bind(("127.0.0.1", *p)).is_ok())
    .ok_or_else(|| "Tidak ada port kosong untuk server lokal.".into())
}

fn ekor_log(p: &Path, n: usize) -> String {
  let isi = fs::read(p).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
  let baris: Vec<&str> = isi.lines().collect();
  baris[baris.len().saturating_sub(n)..].join("\n")
}

/// Perbarui yt-dlp diam-diam di latar belakang (YouTube sering berubah).
/// Tanpa internet langkah ini gagal tanpa mengganggu.
fn perbarui_ytdlp(app: &AppHandle, l: &Lokasi) {
  let Some(uv) = l.uv.clone() else { return };
  let mut c = Command::new(uv);
  c.args(["pip", "install", "--upgrade", "yt-dlp", "--python"]).arg(l.python());
  l.env_uv(&mut c);
  c.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
  tanpa_jendela(&mut c);
  if let Ok(child) = c.spawn() {
    app.state::<Kondisi>().daftarkan(&child);
    thread::spawn(move || {
      let mut child = child;
      let _ = child.wait();
    });
  }
}

fn awasi_server(app: AppHandle) {
  thread::spawn(move || loop {
    thread::sleep(Duration::from_secs(1));
    let st = app.state::<Kondisi>();
    if st.keluar.load(Ordering::SeqCst) {
      return;
    }
    let mut g = st.server.lock().unwrap();
    let berhenti = match g.as_mut() {
      Some((child, _)) => !matches!(child.try_wait(), Ok(None)),
      None => return,
    };
    if berhenti {
      g.take();
      drop(g);
      // Satu jendela menampilkan layar "Nyalakan lagi"; jendela lain (sesi tambahan) ditutup,
      // karena halamannya bergantung pada server yang sudah mati.
      let mut semua = app.webview_windows();
      let utama = semua.remove("main").or_else(|| {
        let k = semua.keys().next().cloned()?;
        semua.remove(&k)
      });
      for w in semua.into_values() {
        let _ = w.close();
      }
      if let (Some(w), Some(mut asal)) = (utama, st.asal.lock().unwrap().clone()) {
        asal.set_query(Some("berhenti=1"));
        let _ = w.navigate(asal);
      }
      return;
    }
  });
}

#[tauri::command(async)]
fn mulai(app: AppHandle) -> Result<String, String> {
  let st = app.state::<Kondisi>();
  if st.memasang.load(Ordering::SeqCst) {
    return Err("Tunggu pemasangan selesai.".into());
  }
  {
    let mut g = st.server.lock().unwrap();
    if let Some((child, url)) = g.as_mut() {
      if matches!(child.try_wait(), Ok(None)) {
        return Ok(url.clone());
      }
      g.take();
    }
  }
  let l = lokasi(&app)?;
  if !l.python().is_file() {
    return Err("Python belum terpasang.".into());
  }
  fs::create_dir_all(&l.rekaman).map_err(|e| e.to_string())?;
  fs::create_dir_all(&l.data).map_err(|e| e.to_string())?;
  let port = pilih_port()?;
  let log = fs::File::create(l.log_server()).map_err(|e| e.to_string())?;

  // Alamat layar pembuka: tombol "Perbarui sekarang" di halaman aplikasi kembali ke sini.
  let asal = app.get_webview_window("main").and_then(|w| w.url().ok());
  let mut cmd = Command::new(l.python());
  if let Some(mut u) = asal.clone() {
    u.set_query(None);
    cmd.env("TUKANG_CATAT_LAYAR_PEMBUKA", u.as_str());
  }
  cmd
    .arg(l.sumber.join("run.py"))
    .args(["--no-browser", "--port", &port.to_string()])
    .current_dir(&l.sumber)
    .stdin(Stdio::null())
    .stdout(log.try_clone().map_err(|e| e.to_string())?)
    .stderr(log);
  l.env_python(&mut cmd);
  tanpa_jendela(&mut cmd);
  let mut child = cmd.spawn().map_err(|e| format!("Gagal menyalakan server: {e}"))?;
  st.daftarkan(&child);

  let addr = SocketAddr::from(([127, 0, 0, 1], port));
  let t0 = Instant::now();
  loop {
    if TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok() {
      break;
    }
    if let Ok(Some(s)) = child.try_wait() {
      return Err(format!(
        "Server berhenti saat dinyalakan (kode {}).\n\n{}",
        s.code().unwrap_or(-1),
        ekor_log(&l.log_server(), 30)
      ));
    }
    if t0.elapsed() > Duration::from_secs(120) {
      let _ = child.kill();
      return Err(format!(
        "Server tidak merespons dalam 2 menit.\n\n{}",
        ekor_log(&l.log_server(), 30)
      ));
    }
    thread::sleep(Duration::from_millis(300));
  }

  let url = format!("http://127.0.0.1:{port}/");
  if asal.is_some() {
    *st.asal.lock().unwrap() = asal;
  }
  *st.server.lock().unwrap() = Some((child, url.clone()));
  perbarui_ytdlp(&app, &l);
  awasi_server(app.clone());
  Ok(url)
}

// --------------------------------------------------------------- pembaruan

#[derive(Serialize)]
struct InfoPembaruan {
  versi: String,
  sekarang: String,
  catatan: String,
  /// Versi portable tidak bisa memasang pembaruan sendiri: cukup tautan unduhan.
  portable: bool,
  halaman: String,
}

/// Build portable menaruh penanda `resources/PORTABLE` (lihat scripts/build-portable.mjs).
fn portable(app: &AppHandle) -> bool {
  lokasi(app)
    .ok()
    .and_then(|l| l.sumber.parent().map(|p| p.join("PORTABLE").is_file()))
    .unwrap_or(false)
}

fn pembaru(app: &AppHandle) -> Result<tauri_plugin_updater::Updater, String> {
  let mut b = app.updater_builder().timeout(BATAS_CEK_PEMBARUAN);
  // Untuk uji: arahkan ke latest.json lain (mis. server lokal). Tanda tangan tetap diperiksa.
  if let Ok(u) = std::env::var("TUKANG_CATAT_PEMBARUAN_URL") {
    let url = Url::parse(&u).map_err(|e| e.to_string())?;
    b = b.endpoints(vec![url]).map_err(|e| e.to_string())?;
  }
  b.build().map_err(|e| e.to_string())
}

#[tauri::command]
async fn cek_pembaruan(app: AppHandle) -> Result<Option<InfoPembaruan>, String> {
  let ada = pembaru(&app)?.check().await.map_err(|e| e.to_string())?;
  Ok(ada.map(|u| InfoPembaruan {
    versi: u.version.clone(),
    sekarang: u.current_version.clone(),
    catatan: u.body.clone().unwrap_or_default(),
    portable: portable(&app),
    halaman: HALAMAN_RILIS.into(),
  }))
}

#[tauri::command]
async fn pasang_pembaruan(app: AppHandle) -> Result<(), String> {
  let u = pembaru(&app)?
    .check()
    .await
    .map_err(|e| e.to_string())?
    .ok_or("Pembaruan tidak lagi tersedia.")?;
  let h = app.clone();
  let mut diunduh: u64 = 0;
  // download() juga memeriksa tanda tangan: installer yang tidak cocok ditolak di sini.
  let berkas = u
    .download(
      move |potong, total| {
        diunduh += potong as u64;
        let _ = h.emit("pembaruan-kemajuan", (diunduh, total));
      },
      || {},
    )
    .await
    .map_err(|e| {
      let s = e.to_string();
      if s.contains("signature") {
        "Tanda tangan paket pembaruan tidak cocok, jadi paket ditolak demi keamanan.".to_string()
      } else {
        format!("Unduhan pembaruan gagal (periksa internet): {s}")
      }
    })?;
  if std::env::var("TUKANG_CATAT_PEMBARUAN_UJI").is_ok() {
    return Err(format!("Uji: {} byte diunduh, tanda tangan cocok; pemasangan dilewati.", berkas.len()));
  }
  // Server Python dimatikan dulu: installer akan menimpa berkas aplikasinya.
  let st = app.state::<Kondisi>();
  st.keluar.store(true, Ordering::SeqCst);
  st.hentikan_server();
  u.install(berkas).map_err(|e| format!("Pemasangan pembaruan gagal: {e}"))?;
  // Windows: installer mengambil alih dan menutup aplikasi; setelah selesai, aplikasi dibuka lagi.
  app.restart()
}

#[tauri::command]
fn buka_halaman_rilis(app: AppHandle) -> Result<(), String> {
  app.opener().open_url(HALAMAN_RILIS, None::<&str>).map_err(|e| e.to_string())
}

#[tauri::command]
fn buka_folder(app: AppHandle, jenis: String) -> Result<(), String> {
  let l = lokasi(&app)?;
  let p = if jenis == "data" { l.data } else { l.rekaman };
  fs::create_dir_all(&p).map_err(|e| e.to_string())?;
  app.opener().open_path(p.to_string_lossy(), None::<&str>).map_err(|e| e.to_string())
}

// ------------------------------------------------------------------ jendela

/// Alamat milik aplikasi sendiri: layar pembuka (tauri.localhost) dan server lokal.
/// Jendela Si Latat: tautan keluar (claude.ai, YouTube, dll.) dibuka di browser biasa;
/// `window.open` ke alamat lokal (tombol "Jendela baru") membuka jendela Si Latat lain,
/// masing-masing sesi berjalan sendiri seperti tab browser.
fn buat_jendela(app: &AppHandle, label: &str, url: WebviewUrl, maks: bool) -> tauri::Result<()> {
  let h1 = app.clone();
  let h2 = app.clone();
  WebviewWindowBuilder::new(app, label, url)
    .title("Si Latat")
    .inner_size(1280.0, 860.0)
    .min_inner_size(900.0, 600.0)
    .maximized(maks)
    .on_navigation(move |u| {
      if alamat_lokal(u) {
        return true;
      }
      let _ = h1.opener().open_url(u.as_str(), None::<&str>);
      false
    })
    .on_new_window(move |u, _| {
      if !alamat_lokal(&u) {
        let _ = h2.opener().open_url(u.as_str(), None::<&str>);
      } else if matches!(u.scheme(), "http" | "https") {
        // Dibuat di utas lain: membuat jendela di dalam callback ini bisa macet di Windows.
        let h = h2.clone();
        thread::spawn(move || {
          let n = NOMOR_JENDELA.fetch_add(1, Ordering::SeqCst);
          let _ = buat_jendela(&h, &format!("jendela-{n}"), WebviewUrl::External(u), false);
        });
      }
      NewWindowResponse::Deny
    })
    .build()?;
  Ok(())
}

static NOMOR_JENDELA: AtomicUsize = AtomicUsize::new(2);

fn alamat_lokal(u: &Url) -> bool {
  match u.scheme() {
    "http" | "https" => matches!(u.host_str(), Some("127.0.0.1" | "localhost" | "tauri.localhost")),
    _ => true, // tauri:, about:, blob:, data:
  }
}

pub fn run() {
  tauri::Builder::default()
    // Peluncuran kedua (ikon desktop/Start) cukup memunculkan jendela yang ada.
    .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
      let w = app.get_webview_window("main").or_else(|| app.webview_windows().into_values().next());
      if let Some(w) = w {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
      }
    }))
    .plugin(tauri_plugin_opener::init())
    .plugin(tauri_plugin_updater::Builder::new().build())
    .manage(Kondisi {
      server: Mutex::new(None),
      memasang: AtomicBool::new(false),
      keluar: AtomicBool::new(false),
      asal: Mutex::new(None),
      #[cfg(windows)]
      job: job::Job::baru(),
    })
    .invoke_handler(tauri::generate_handler![
      status,
      pasang,
      mulai,
      buka_folder,
      cek_pembaruan,
      pasang_pembaruan,
      buka_halaman_rilis
    ])
    .setup(|app| {
      buat_jendela(app.handle(), "main", WebviewUrl::App("index.html".into()), true)?;
      Ok(())
    })
    .build(tauri::generate_context!())
    .expect("gagal menjalankan Si Latat")
    .run(|app, ev| {
      if let RunEvent::Exit = ev {
        let st = app.state::<Kondisi>();
        st.keluar.store(true, Ordering::SeqCst);
        st.hentikan_server();
      }
    });
}
