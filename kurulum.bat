@echo off
chcp 65001 >nul
title Umut AI Video - Kurulum
cd /d "%~dp0"

echo ============================================
echo   Umut AI Video  -  KURULUM
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [HATA] Python bulunamadı.
  echo        https://www.python.org/downloads/ adresinden Python 3.10+ kurun.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/4] Sanal ortam oluşturuluyor...
  python -m venv .venv
  if errorlevel 1 (
    echo [HATA] Sanal ortam oluşturulamadı.
    pause
    exit /b 1
  )
) else (
  echo [1/4] Sanal ortam hazır.
)

set "PY=.venv\Scripts\python.exe"

echo [2/4] Bağımlılıklar kuruluyor (ilk açılışta biraz sürebilir)...
"%PY%" -m pip install --upgrade pip -q
"%PY%" -m pip install -r requirements.txt -q
if errorlevel 1 (
  echo [HATA] Bağımlılıklar kurulamadı.
  pause
  exit /b 1
)

echo [3/4] Türkçe ses modeli ve sistem kontrolü...
"%PY%" -m app.setup_voice

echo [4/4] ffmpeg kontrol ediliyor...
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [UYARI] ffmpeg bulunamadı. Kurulumu yapın:
  echo         winget install Gyan.FFmpeg
) else (
  echo         ffmpeg hazır.
)

echo.
echo ============================================
echo   Kurulum tamamlandı! ^| Baslat.bat ile başlatın
echo ============================================
pause
