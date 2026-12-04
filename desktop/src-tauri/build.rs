fn main() {
  #[allow(unused_mut)]
  let mut attrs = tauri_build::Attributes::new();

  // rc.exe (pengompilasi resource Windows) gagal membaca jalur yang mengandung
  // tanda petik, mis. "...\FARID MA'RUF\...": tauri-winres menulisnya sebagai \'.
  // Dalam kasus itu ikon disalin dulu ke folder TEMP.
  #[cfg(windows)]
  {
    let ico = std::path::Path::new("icons/icon.ico");
    println!("cargo:rerun-if-changed=icons/icon.ico");
    let dir = std::env::current_dir().expect("current_dir");
    if dir.to_string_lossy().contains('\'') {
      let tmp = std::env::temp_dir().join("tukang-catat-build-icon.ico");
      std::fs::copy(ico, &tmp).expect("salin ikon ke TEMP");
      attrs = attrs.windows_attributes(tauri_build::WindowsAttributes::new().window_icon_path(tmp));
    }
  }

  tauri_build::try_build(attrs).expect("tauri-build gagal");
}
