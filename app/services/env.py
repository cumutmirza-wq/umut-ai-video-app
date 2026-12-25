"""Sistem durumu: ffmpeg, donanım hızlandırma (Intel QSV), TTS ve LLM kontrolü."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
VOICES_DIR = DATA_DIR / "voices"
OUTPUT_DIR = BASE_DIR / "outputs"
WORK_DIR = BASE_DIR / "work"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_qsv_lock = threading.Lock()
_qsv_cache: dict | None = None


def run(cmd: list[str], timeout: int = 30, input_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        input=input_text,
        creationflags=_NO_WINDOW,
    )


def ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def probe_qsv() -> dict:
    """Intel Quick Sync Video (QSV) donanım kodlayıcısını test eder.
    Arc B570 gibi Battlemage kartlarında oneVPL üzerinden çalışır."""
    global _qsv_cache
    with _qsv_lock:
        if _qsv_cache is not None:
            return dict(_qsv_cache)
        result = {"available": False, "encoders": [], "error": None}
        ff = ffmpeg_path()
        if not ff:
            result["error"] = "ffmpeg bulunamadı"
            _qsv_cache = result
            return dict(result)
        for enc in ("h264_qsv", "hevc_qsv", "av1_qsv"):
            try:
                proc = run(
                    [ff, "-hide_banner", "-f", "lavfi", "-i", "color=c=black:s=128x128:d=0.2",
                     "-frames:v", "3", "-c:v", enc, "-f", "null", "-"],
                    timeout=25,
                )
                if proc.returncode == 0:
                    result["encoders"].append(enc)
            except Exception:
                pass
        result["available"] = "h264_qsv" in result["encoders"]
        if not result["available"]:
            result["error"] = "QSV kodlayıcı denenemedi (sürücü/oneVPL eksik olabilir)"
        _qsv_cache = result
        return dict(result)


def detect_gpu_name() -> str | None:
    """Windows'ta ekran kartı adını okur (en iyi çaba)."""
    if os.name != "nt":
        return None
    try:
        proc = run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController | Select-Object -First 1).Name"],
            timeout=15,
        )
        name = (proc.stdout or "").strip()
        return name or None
    except Exception:
        return None


def piper_voice_path() -> str | None:
    for f in sorted(VOICES_DIR.glob("*.onnx")):
        if f.with_suffix(".onnx.json").exists() or Path(str(f) + ".json").exists():
            return str(f)
    return None


def piper_available() -> bool:
    try:
        import piper  # noqa: F401
        return piper_voice_path() is not None
    except Exception:
        return False


def edge_tts_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def pyttsx3_available() -> bool:
    try:
        import pyttsx3  # noqa: F401
        return True
    except Exception:
        return False


def ollama_status() -> dict:
    """Yerel (ücretsiz, açık kaynak) Ollama LLM var mı?"""
    try:
        import httpx
        r = httpx.get("http://127.0.0.1:11434/api/tags", timeout=2.0)
        if r.status_code == 200:
            models = [m.get("name") for m in r.json().get("models", [])]
            return {"available": bool(models), "models": models}
    except Exception:
        pass
    return {"available": False, "models": []}


def tts_backends() -> list[dict]:
    backends = []
    if piper_available():
        backends.append({"id": "piper", "label": "Piper (yerel, açık kaynak)",
                         "online": False, "ready": True})
    if edge_tts_available():
        backends.append({"id": "edge", "label": "Edge TTS (ücretsiz, internet gerekir)",
                         "online": True, "ready": True})
    if pyttsx3_available():
        backends.append({"id": "sapi", "label": "Windows seslendirme (yerel)",
                         "online": False, "ready": True})
    return backends


def system_status() -> dict:
    ff = ffmpeg_path()
    qsv = probe_qsv()
    gpu = detect_gpu_name()
    return {
        "ffmpeg": ff,
        "qsv": qsv,
        "gpu": gpu,
        "tts": tts_backends(),
        "ollama": ollama_status(),
        "voice": piper_voice_path(),
        "max_seconds": 600,
        "app": "Umut AI Video",
    }
