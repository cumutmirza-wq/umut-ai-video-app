"""Uygulama penceresini açar.

Sunucunun hazır olmasını bekler, sonra arayüzü Chrome/Edge'in ``--app``
modunda (adres çubuğu olmayan masaüstü uygulaması penceresi) açar.
Tarayıcı bulunamazsa normal sekme olarak açar.
"""
from __future__ import annotations

import os
import sys
import time
import urllib.request
import webbrowser

URL = "http://127.0.0.1:8420"

BROWSERS = [
    os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
    os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
    os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
]


def wait_for_server(timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(URL, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def _app_window_opened() -> bool:
    """`--app` penceresinin gerçekten açılıp açılmadığını kontrol eder."""
    try:
        import subprocess
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
             "Where-Object { $_.CommandLine -match 'app=' }) -ne $null"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "True" in (out.stdout or "")
    except Exception:
        return False


def open_app_window() -> None:
    # Chrome zaten çalışırken --app isteği mevcut süreçte kaybolur ve pencere
    # açılmaz. Bu yüzden uygulamaya özel bir profil dizini kullanılır; böylece
    # masaüstü kısayolu her koşulda kendi penceresini açar.
    profile = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                           "UmutAIVideo", "Profile")
    for path in BROWSERS:
        if os.path.exists(path):
            try:
                import subprocess
                subprocess.Popen(
                    [path, f"--app={URL}", f"--user-data-dir={profile}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                # Chrome bazı durumlarda --app penceresi açmaz: 4 sn bekle,
                # açılmadıysa normal pencere olarak aç (yine de uygulama görünsün).
                for _ in range(8):
                    time.sleep(0.5)
                    if _app_window_opened():
                        return
                webbrowser.open(URL)
                return
            except Exception:
                continue
    webbrowser.open(URL)


def main() -> int:
    if "--check" in sys.argv:
        ok = wait_for_server(timeout=5)
        print("sunucu-hazir" if ok else "sunucu-bekleniyor")
        return 0 if ok else 1

    if not wait_for_server():
        print("[UYARI] Sunucuya ulasilamadi; arayuz normal tarayicida acilacak.")
        open_app_window()
        return 1

    open_app_window()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
