"""Video birleştirme motoru.

Fotoğrafları Ken Burns (yavaş yakınlaşan) hareketiyle slaytlara çevirir,
slaytları Türkçe seslendirme ve müzikle eşleştirip MP4'e kodlar.

Kodlayıcı önceliği:
- Intel Quick Sync Video (QSV): Arc B570 gibi Intel GPU'larda donanım hızlandırma
- libx264: her sistemde çalışan yazılım kodlayıcı (otomatik yedek)
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from . import env

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

FPS = 30
MAX_SECONDS = 600  # 10 dakika

FORMATS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}


def dims(fmt: str, res: int) -> tuple[int, int]:
    """(genişlik, yükseklik) — 720/1080 kısa kenar kuralıyla."""
    res = 1080 if int(res) >= 1080 else 720
    w, h = FORMATS.get(fmt, FORMATS["16:9"])
    if w >= h:
        return (res * w // h, res)
    return (res, res * h // w)


def probe_duration(path: str | Path) -> float:
    fp = env.ffprobe_path()
    if not fp:
        return 0.0
    try:
        proc = subprocess.run(
            [fp, "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW,
        )
        return float((proc.stdout or "0").strip() or 0)
    except Exception:
        return 0.0


def _even(v: float) -> int:
    return int(round(v / 2.0)) * 2


def _safe_memory() -> bool:
    """Bulut güvenli modu: env değişkeni ya da düşük bellek tespiti.

    UMUT_SAFE_MEMORY=1 yoksa bile 1 GB altı boş RAM bulunan sunucularda
    (Render free = 512 MB) otomatik olarak devreye girer — böylece env
    unutulsa bile ffmpeg 466 MB'a çıkıp instance'ı öldüremez.
    """
    if os.environ.get("UMUT_SAFE_MEMORY") == "1":
        return True
    try:
        with open("/proc/meminfo", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) < 1_000_000  # kB → < ~1 GB
    except Exception:
        return False
    return False


def _encoder_args(kind: str, w: int, h: int) -> list[str]:
    big = w * h >= 1600 * 900
    if kind == "qsv":
        br = 8000 if big else 4000  # kbps
        return ["-c:v", "h264_qsv", "-preset", "medium",
                "-b:v", f"{br}k", "-maxrate", f"{int(br * 1.5)}k",
                "-bufsize", f"{br * 2}k"]
    if _safe_memory():
        # Bulut modu (0.1 CPU / 512 MB): en hızlı kodlama + minimum bellek
        return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                "-tune", "stillimage", "-threads", "1",
                "-x264-params", "rc-lookahead=5:sync-lookahead=0:sliced-threads=0:ref=1"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "21"]


def _choose_encoder(pref: str) -> str:
    if _safe_memory():
        return "x264"   # bulutta donanım kodlayıcı yok, sorgulamayı atla
    if pref == "x264":
        return "x264"
    qsv = env.probe_qsv()
    if pref == "qsv":
        return "qsv" if qsv.get("available") else "x264"
    return "qsv" if qsv.get("available") else "x264"


def render(params: dict, cb=None, log=None) -> dict:
    """Videoyu oluşturur.

    params:
        paragraphs   : anlatım paragrafları (boş olabilir)
        image_paths  : slayt görselleri (en az 1)
        fmt, res     : "16:9" | "9:16" | "1:1", 720 | 1080
        music_path   : arka plan müziği (None olabilir)
        music_volume : müziğin ses seviyesi (0..1)
        encoder      : "auto" | "qsv" | "x264"
        tts          : seslendirme arka ucu ("auto" | "piper" | "edge" | "sapi")
        voice        : "kadin" | "erkek"
        speed        : seslendirme hızı çarpanı
        target_seconds: anlatısız modda hedef süre
        out_dir      : çıktı klasörü
    """
    def cb_safe(p: int, step: str):
        if cb:
            cb(max(0, min(100, int(p))), step)

    def log_safe(msg: str):
        if log:
            log(msg)

    paragraphs: list[str] = [p.strip() for p in (params.get("paragraphs") or []) if p.strip()]
    image_paths: list[str] = list(params.get("image_paths") or [])
    if not image_paths:
        raise RuntimeError("En az bir görsel gerekli")

    fmt = params.get("fmt", "16:9")
    res = int(params.get("res", 720))
    w, h = dims(fmt, res)
    music_path = params.get("music_path")
    music_volume = float(params.get("music_volume", 0.22))
    out_dir = Path(params.get("out_dir") or env.OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    cb_safe(3, "Hazırlanıyor")

    # ---------------------------------------------------------------- 1) Seslendirme
    durations: list[float] = []        # slayt süreleri (video)
    para_durations: list[float] = []   # anlatım parçası dilimleri (ses)
    wavs: list[str] = []
    used_tts = None
    if paragraphs:
        from . import tts as tts_mod
        job_dir = Path(params["work_dir"])
        para_durs: list[float] = []
        for i, para in enumerate(paragraphs):
            pct = 6 + int(30 * (i / max(1, len(paragraphs))))
            cb_safe(pct, f"Seslendirme {i + 1}/{len(paragraphs)}")
            wav, used_tts = tts_mod.synthesize(
                para, job_dir / f"seg{i:03d}",
                backend=params.get("tts", "auto"),
                voice=params.get("voice", "kadin"),
                speed=float(params.get("speed", 1.0)),
                log=log_safe,
            )
            wavs.append(str(wav))
            para_durs.append(tts_mod.wav_duration(wav) + 0.6)

        # Kare tamına yuvarla ve 10 dakika sınırını uygula
        para_frames = [max(int(round(d * FPS)), 2 * FPS) for d in para_durs]
        while sum(para_frames) / FPS > MAX_SECONDS and len(para_frames) > 1:
            para_frames.pop()
            wavs.pop()
            paragraphs.pop()
            log_safe("Süre sınırı (10 dk) için son paragraflar çıkarıldı")
        if sum(para_frames) / FPS > MAX_SECONDS:
            para_frames = [int(MAX_SECONDS * FPS)]
            wavs = wavs[:1]
            paragraphs = paragraphs[:1]

        # Her fotoğrafın görünmesini sağla: paragrafları fotoğraflara dağıt
        A = len(para_frames)
        P = max(1, len(image_paths))
        if P > A:
            counts = [P // A + (1 if j < P % A else 0) for j in range(A)]
            min_slide = int(1.5 * FPS)  # alt slayt en az 1.5 sn
            grp_frames = [max(para_frames[j], counts[j] * min_slide) for j in range(A)]
            # 10 dk sınırını aşarsa fazla fotoğrafları bırak
            while sum(grp_frames) > MAX_SECONDS * FPS and max(counts) > 1:
                for j in range(A - 1, -1, -1):
                    if counts[j] > 1:
                        counts[j] -= 1
                        break
                grp_frames = [max(para_frames[j], counts[j] * min_slide) for j in range(A)]
                log_safe("Çok fazla fotoğraf vardı; bazıları süre sınırı için atlandı")
        else:
            counts = [1] * A
            grp_frames = para_frames

        for j in range(A):
            base, rem = divmod(grp_frames[j], counts[j])
            for s in range(counts[j]):
                durations.append((base + (1 if s < rem else 0)) / FPS)
            para_durations.append(grp_frames[j] / FPS)
    else:
        # Anlatısız mod: her fotoğrafa eşit süre
        n = max(1, len(image_paths))
        target = max(float(params.get("target_seconds", n * 4)), n * 2.5)
        target = min(target, MAX_SECONDS)
        per = target / n
        per = max(2.5, min(per, 15.0))
        durations = [round(per * FPS) / FPS] * n
        # kalan farkı son slayta yansıt
        diff = target - sum(durations)
        if abs(diff) >= 1.0 / FPS:
            durations[-1] = max(2.0, round((durations[-1] + diff) * FPS) / FPS)
        para_durations = []

    n_slides = len(durations)
    total_duration = sum(durations)
    log_safe(f"Toplam süre: {total_duration:.1f} sn, {n_slides} slayt, {w}x{h}")

    # ---------------------------------------------------------------- 2) Görselleri yerleştir
    cb_safe(40, "Görseller hazırlanıyor")
    from PIL import Image, ImageOps
    slide_images: list[str] = []
    work_dir = Path(params["work_dir"])
    prep_dir = work_dir / "slides"
    prep_dir.mkdir(parents=True, exist_ok=True)
    for i in range(n_slides):
        src = Path(image_paths[i % len(image_paths)])
        dest = prep_dir / f"slide_{i:03d}.jpg"
        if not dest.exists():
            try:
                img = Image.open(src)
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                if max(img.size) > (1600 if _safe_memory() else 2600):
                    lim = 1600 if _safe_memory() else 2600
                    img.thumbnail((lim, lim), Image.LANCZOS)
                img.save(dest, "JPEG", quality=90, optimize=True)
            except Exception as exc:
                raise RuntimeError(f"Görsel işlenemedi ({src.name}): {exc}") from exc
        slide_images.append(str(dest))

    # ---------------------------------------------------------------- 3) Müzik
    music_index = None
    inputs: list[list[str]] = []
    if music_path and Path(music_path).exists():
        cb_safe(46, "Müzik hazırlanıyor")
        inputs.append(["-stream_loop", "-1", "-i", str(music_path)])
        music_index = 0
        next_idx = 1
    else:
        next_idx = 0

    img_idx_start = next_idx
    for p in slide_images:
        inputs.append(["-i", p])
    next_idx += len(slide_images)

    audio_idx_start = next_idx
    for wp in wavs:
        inputs.append(["-i", wp])
    next_idx += len(wavs)

    # ---------------------------------------------------------------- 4) Filtre grafiği
    cb_safe(50, "Video akışı kuruluyor")
    parts: list[str] = []
    safe = _safe_memory()
    # Bulutta Bellek: zoom max 1.10 olduğu için 1.6x yerine 1.15x ara boyut yeterli
    zoom_mult = 1.15 if safe else 1.6
    fps_out = 24 if safe else FPS
    frames_list = [max(1, int(round(d * fps_out))) for d in durations]
    w2, h2 = _even(w * zoom_mult), _even(h * zoom_mult)

    for i, nfr in enumerate(frames_list):
        if i % 2 == 0:
            zexpr = f"min(1+0.10*on/{nfr},1.10)"
        else:
            zexpr = f"max(1.10-0.10*on/{nfr},1.0)"
        idx = img_idx_start + i
        parts.append(
            f"[{idx}:v]scale={w2}:{h2}:force_original_aspect_ratio=increase,"
            f"crop={w2}:{h2},"
            f"zoompan=z='{zexpr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={nfr}:s={w}x{h}:fps={fps_out},setsar=1,format=yuv420p[v{i}]"
        )
    parts.append("".join(f"[v{i}]" for i in range(n_slides)) +
                 f"concat=n={n_slides}:v=1:a=0[vout]")

    audio_label = None
    if wavs:
        for j, d in enumerate(para_durations):  # ses dilimleri slayt gruplarına eşittir
            idx = audio_idx_start + j
            parts.append(
                f"[{idx}:a]aresample=48000,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"apad=whole_dur={d:.3f},atrim=0:{d:.3f},asetpts=PTS-STARTPTS[a{j}]"
            )
        parts.append("".join(f"[a{j}]" for j in range(len(wavs))) +
                     f"concat=n={len(wavs)}:v=0:a=1[anar]")
        audio_label = "anar"

    if music_index is not None:
        parts.append(
            f"[{music_index}:a]aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS,"
            f"volume={music_volume:.3f}[mus]"
        )
        if audio_label:
            parts.append(f"[{audio_label}][mus]amix=inputs=2:duration=first:"
                         f"normalize=0,alimiter=limit=0.97[aout]")
        else:
            parts.append("[mus]anull[aout]")
        audio_label = "aout"

    # ---------------------------------------------------------------- 5) Kodlama
    encoder_pref = params.get("encoder", "auto")
    kind = _choose_encoder(encoder_pref)
    log_safe("Video hazırlanıyor")

    def build_cmd(enc: str) -> list[str]:
        ff = env.ffmpeg_path()
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
               "-progress", "pipe:1", "-nostats"]
        if _safe_memory():
            # Filtre grafikleri tek iş parçacığında: bellek ve CPU patlamasını önler
            cmd += ["-filter_threads", "1", "-filter_complex_threads", "1"]
            # ffmpeg'i düşük önceliğe al: uvicorn health-check'e zamanında yanıt versin
            # (Render 0.15 CPU bütçesinde ffmpeg sunucuyu boğup instance'ı öldürüyordu)
            import shutil
            nice = shutil.which("nice")
            if nice:
                cmd = [nice, "-n", "19"] + cmd
        for group in inputs:
            cmd += group
        cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
        if audio_label:
            cmd += ["-map", f"[{audio_label}]", "-c:a", "aac", "-b:a", "192k"]
        else:
            cmd += ["-an"]
        cmd += _encoder_args(enc, w, h)
        # Bulutta CPU kısıtlı: slayt videosu için 24 fps yeterli ve %20 daha hızlı
        fps = 24 if _safe_memory() else FPS
        cmd += ["-r", str(fps), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out_path)]
        return cmd

    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_fmt = fmt.replace(":", "x")
    out_path = out_dir / f"umut_{stamp}_{safe_fmt}_{res}p.mp4"

    cb_safe(52, "Video kodlanıyor")
    # Kodlama öncesinde belleği boşalt: PIL/numpy tamponları instance'ı öldürüyordu
    try:
        import gc
        gc.collect()
    except Exception:
        pass
    _b0 = _mem_mb()
    if _b0 is not None:
        print(f"[BELLEK] kodlama öncesi uygulama {_b0} MB · {n_slides} slayt", flush=True)
    err_log = Path(params["work_dir"]) / "ffmpeg_error.log"
    result = _run_ffmpeg(build_cmd(kind), total_duration, cb_safe, log_safe, err_log)
    if result != 0 and kind == "qsv":
        log_safe("Donanım hızlandırma kullanılamadı, standart yöntemle devam ediliyor...")
        kind = "x264"
        result = _run_ffmpeg(build_cmd(kind), total_duration, cb_safe, log_safe, err_log)
    if result != 0:
        tail = ""
        try:
            tail = err_log.read_text(encoding="utf-8", errors="replace")[-800:]
        except Exception:
            pass
        raise RuntimeError(f"Video oluşturulamadı (hata kodu {result}). {tail}")

    if not out_path.exists() or out_path.stat().st_size < 1000:
        raise RuntimeError("Çıktı dosyası oluşturulamadı")

    real = probe_duration(out_path)
    cb_safe(100, "Tamamlandı")
    log_safe(f"Video hazır: {out_path.name} ({real:.1f} sn)")
    return {
        "path": str(out_path),
        "name": out_path.name,
        "duration": round(real, 2),
        "size": out_path.stat().st_size,
        "resolution": f"{w}x{h}",
        "encoder": "qsv" if kind == "qsv" else "x264",
        "tts": used_tts,
        "slides": n_slides,
    }


def _mem_mb(pid: int | None = None) -> float | None:
    """Linux'ta süreç RSS'ini MB döndürür (Windows'ta None)."""
    try:
        path = f"/proc/{pid or 'self'}/status"
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 0)
    except Exception:
        return None
    return None


def _run_ffmpeg(cmd: list[str], total: float, cb_safe, log_safe, err_log: Path) -> int:
    """ffmpeg'ı ilerleme çıktısıyla çalıştırır."""
    stderr_f = open(err_log, "w", encoding="utf-8", errors="replace")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=stderr_f,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        start = time.time()
        last_mark = -1
        last_mem = 0.0
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    us = int(line.split("=", 1)[1])
                except ValueError:
                    continue
                if total > 0 and us >= 0:
                    pct = min(us / 1e6 / total, 1.0)
                    cb_safe(52 + int(pct * 46), "Video kodlanıyor")
                    mark = int(pct * 4)   # her %25'te bir güven veren log
                    if mark > last_mark and mark > 0:
                        last_mark = mark
                        log_safe(f"Video kodlanıyor: %{min(int(pct * 100), 100)}")
                    # OOM teşhisi: her ~15 sn'de bir bellek kullanımı (stdout = Render logları)
                    now = time.time()
                    if now - last_mem > 15:
                        last_mem = now
                        py = _mem_mb()
                        ff = _mem_mb(proc.pid)
                        if py is not None or ff is not None:
                            # Yalnızca sunucu loguna (Render) — arayüzde gösterilmez
                            print(f"[BELLEK] uygulama {py or '?'} MB · ffmpeg {ff or '?'} MB",
                                  flush=True)
            elif line == "progress=end":
                cb_safe(97, "Video kodlanıyor")
        proc.wait(timeout=30)
        # Çok kısa işler için minimum bekleme
        if time.time() - start < 0:
            pass
        return proc.returncode
    finally:
        try:
            stderr_f.close()
        except Exception:
            pass
