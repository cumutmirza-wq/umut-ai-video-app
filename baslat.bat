@echo off
chcp 65001 >nul
title Umut AI Video
cd /d "%~dp0"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" -c "import uvicorn" >nul 2>nul
if errorlevel 1 (
  echo [HATA] Baglantilar kurulu degil. Once "kurulum.bat" dosyasini calistirin.
  pause
  exit /b 1
)

rem Sunucu zaten calisiyorsa sadece uygulama penceresini ac
netstat -ano | findstr ":8420" | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo   Sunucu zaten calisiyor, uygulama penceresi aciliyor...
  start "" "%PY%" -m app.open_ui
  exit /b 0
)

echo.
echo   Umut AI Video baslatiliyor...
echo   Uygulama penceresi birkac saniye icinde acilacak.
echo   Sunucuyu kapatmak icin bu pencereyi kapatin.
echo.

rem Arayuzu masaustu uygulamasi penceresinde acar (sunucu hazir olunca)
start "" "%PY%" -m app.open_ui

"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8420 --log-level warning
pause
