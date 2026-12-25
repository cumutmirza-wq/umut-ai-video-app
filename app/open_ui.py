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


def open_app_window() -> None:
    for path in BROWSERS:
        if os.path.exists(path):
            try:
                import subprocess
                subprocess.Popen([path, f"--app={URL}"],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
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
