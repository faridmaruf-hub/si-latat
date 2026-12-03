@echo off
rem Klik dua kali file ini untuk menjalankan Tukang Catat.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Instalasi pertama kali, mohon tunggu beberapa menit...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)

rem Pasang paket yang baru ditambahkan (mis. setelah pembaruan aplikasi), lalu
rem perbarui yt-dlp: YouTube sering berubah. Tanpa internet langkah ini dilewati.
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check --upgrade yt-dlp >nul 2>&1

".venv\Scripts\python.exe" run.py
pause
exit /b

:error
echo.
echo Gagal menyiapkan Tukang Catat. Pastikan Python 3.10+ sudah terpasang.
pause
