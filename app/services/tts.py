"""Türkçe seslendirme (TTS).

Öncelik sırası (hepsi ücretsiz):
1) Piper  - tamamen yerel, açık kaynak, Türkçe ses modeli ile
2) Edge   - Microsoft'un ücretsiz çevrimiçi seslendirmesi (internet gerekir, anahtarsız)
3) SAPI   - Windows'un yerel seslendirme motoru (çevrimdışı)

Hiçbirinde ücretli API anahtarı gerekmez.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from . import env

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

EDGE_VOICES = {"kadin": "tr-TR-EmelNeural", "erkek": "tr-TR-AhmetNeural"}


def _run(cmd: list[str], timeout: int = 300, input_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          input=input_text, creationflags=_CREATE_NO_WINDOW)


def _piper_cmd() -> list[str] | None:
    exe = shutil.which("piper")
    if exe:
        return [exe]
    try:
        import piper  # noqa: F401
        return [sys.executable, "-m", "piper"]
    except Exception:
        return None


def normalize_wav(src: str | Path, dst: str | Path, sample_rate: int = 48000) -> None:
    """Ses dosyasını birleştirilebilir ortak biçime (48 kHz stereo PCM) çevirir."""
    ff = env.ffmpeg_path()
    if not ff:
        raise RuntimeError("ffmpeg bulunamadı")
    proc = _run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
                 "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le", str(dst)],
                timeout=180)
    if proc.returncode != 0 or not Path(dst).exists():
        raise RuntimeError(f"Ses normalleştirme başarısız: {proc.stderr[-400:]}")


def wav_duration(path: str | Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


# ---------------------------------------------------------------------------
# Arka uçlar
# ---------------------------------------------------------------------------

def _tts_piper(text: str, out_wav: Path, speed: float) -> None:
    cmd = _piper_cmd()
    model = env.piper_voice_path()
    if not cmd or not model:
        raise RuntimeError("Piper hazır değil")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8", dir=str(out_wav.parent)) as tf:
        tf.write(text)
        txt_path = tf.name
    try:
        proc = _run(cmd + ["-m", model, "-i", txt_path, "-f", str(out_wav),
                           "--sentence-silence", "0.4",
                           "--length-scale", f"{speed:.2f}"], timeout=300)
        if proc.returncode != 0 or not out_wav.exists():
            raise RuntimeError(f"Piper hatası: {(proc.stderr or '')[-300:]}")
    finally:
        try:
            os.unlink(txt_path)
        except OSError:
            pass


def _tts_edge(text: str, out_mp3: Path, voice_kind: str) -> None:
    import edge_tts

    voice = EDGE_VOICES.get(voice_kind, EDGE_VOICES["kadin"])

    async def _save():
        com = edge_tts.Communicate(text, voice=voice)
        await com.save(str(out_mp3))

    asyncio.run(_save())
    if not out_mp3.exists() or out_mp3.stat().st_size < 100:
        raise RuntimeError("Edge TTS çıktı üretmedi")


def _tts_sapi(text: str, out_wav: Path, voice_kind: str) -> None:
    import pyttsx3

    engine = pyttsx3.init()
    voices = engine.getProperty("voices") or []
    chosen = None
    for v in voices:
        blob = f"{getattr(v, 'name', '')} {' '.join(getattr(v, 'languages', []) or [])}".lower()
        if "tr" in blob or "türk" in blob or "turk" in blob:
            chosen = v
            break
    if chosen is not None:
        engine.setProperty("voice", chosen.id)
    engine.setProperty("rate", 165 if voice_kind != "yavas" else 140)
    engine.save_to_file(text, str(out_wav))
    engine.runAndWait()
    if not out_wav.exists() or out_wav.stat().st_size < 100:
        raise RuntimeError("Windows seslendirme çıktı üretmedi")


BACKEND_ORDER = ["piper", "edge", "sapi"]
BACKEND_LABELS = {
    "piper": "Piper (yerel, açık kaynak)",
    "edge": "Edge TTS (ücretsiz, çevrimiçi)",
    "sapi": "Windows yerel seslendirme",
}


def synthesize(text: str, work_dir: str | Path, backend: str = "auto",
               voice: str = "kadin", speed: float = 1.0, log=None) -> tuple[Path, str]:
    """Metni seslendirir, 48 kHz stereo WAV olarak kaydeder.

    Returns: (wav_path, kullanılan_arka_uç)
    """
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    text = " ".join((text or "").split())
    if not text:
        raise RuntimeError("Boş metin seslendirilemez")

    order = BACKEND_ORDER[:] if backend in ("auto", "", None) else [backend]
    # auto sıralamasında önce yerel olanlar
    if backend in ("auto", "", None):
        order = [b for b in BACKEND_ORDER]

    errors: list[str] = []
    for be in order:
        try:
            if be == "piper":
                raw = work_dir / "raw.wav"
                _tts_piper(text, raw, speed)
            elif be == "edge":
                raw = work_dir / "raw.mp3"
                _tts_edge(text, raw, voice)
            elif be == "sapi":
                raw = work_dir / "raw.wav"
                _tts_sapi(text, raw, voice)
            else:
                continue
            final = work_dir / "segment.wav"
            normalize_wav(raw, final)
            if wav_duration(final) < 0.2:
                raise RuntimeError("Seslendirme çok kısa geldi")
            if log:
                log(f"Seslendirme tamamlandı ({BACKEND_LABELS.get(be, be)})")
            return final, be
        except Exception as exc:  # sıradaki arka uca geç
            errors.append(f"{be}: {exc}")
            continue
    raise RuntimeError("Seslendirme başarısız oldu: " + " | ".join(errors))


def available_backends() -> list[str]:
    out = []
    if _piper_cmd() and env.piper_voice_path():
        out.append("piper")
    if env.edge_tts_available():
        out.append("edge")
    if env.pyttsx3_available():
        out.append("sapi")
    return out
