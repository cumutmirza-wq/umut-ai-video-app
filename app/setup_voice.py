"""Kurulum betiği: Türkçe ses modelini indirir ve sistem kontrolü yapar."""
from __future__ import annotations

import shutil
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
VOICES = BASE / "data" / "voices"
VOICE_URLS = [
    ("https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx",
     "tr_TR-dfki-medium.onnx"),
    ("https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx.json",
     "tr_TR-dfki-medium.onnx.json"),
]


def main() -> int:
    print("== Umut AI Video kurulum kontrolü ==\n")

    # 1) Python
    print(f"[1/4] Python {sys.version.split()[0]} ... OK")

    # 2) ffmpeg
    ff = shutil.which("ffmpeg")
    if ff:
        print(f"[2/4] ffmpeg bulundu: {ff}")
    else:
        print("[2/4] ffmpeg BULUNAMADI!")
        print("      Windows:  winget install Gyan.FFmpeg")
        print("      macOS  :  brew install ffmpeg")
        print("      Linux  :  sudo apt install ffmpeg")
        return 1

    # 3) Bağımlılıklar
    try:
        import fastapi, uvicorn, httpx, numpy, PIL  # noqa: F401
        try:
            import piper_tts  # noqa: F401
        except ImportError:
            import piper  # noqa: F401  (eski paket adı)
        print("[3/4] Python bağımlılıkları kurulu ... OK")
    except ImportError as exc:
        print(f"[3/4] Eksik bağımlılık: {exc.name}")
        print("      Kur:  pip install -r requirements.txt")
        return 1

    # 4) Türkçe ses modeli (Piper)
    VOICES.mkdir(parents=True, exist_ok=True)
    model = VOICES / "tr_TR-dfki-medium.onnx"
    if model.exists() and model.stat().st_size > 1_000_000:
        print("[4/4] Türkçe ses modeli zaten kurulu ... OK")
    else:
        print("[4/4] Türkçe ses modeli indiriliyor (63 MB)...")
        for url, name in VOICE_URLS:
            dest = VOICES / name
            if dest.exists() and dest.stat().st_size > 1000:
                continue
            try:
                urllib.request.urlretrieve(url, dest)
                print(f"      indirildi: {name}")
            except Exception as exc:
                print(f"      HATA: {name} indirilemedi ({exc})")
                print("      İnternet bağlantınızı kontrol edin; model olmadan")
                print("      Edge TTS veya Windows seslendirmesi kullanılabilir.")
                break

    print("\nKurulum tamamlandı. Uygulamayı başlatmak için: baslat.bat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
