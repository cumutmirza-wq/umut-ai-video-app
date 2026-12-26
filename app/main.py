"""Umut AI Video — FastAPI uygulama sunucusu."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import jobs
from .services import assembler, env, images, narration, tts
# music (numpy ~40 MB) yalnızca müzik istendiğinde yüklenir — bulutta bellek

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = env.WORK_DIR / "uploads"

app = FastAPI(title="Umut AI Video", version="1.0")

for d in (env.OUTPUT_DIR, env.WORK_DIR, UPLOAD_DIR, images.PREVIEW_DIR, env.VOICES_DIR):
    d.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def _no_stale_ui(request, call_next):
    """Arayüz hiçbir zaman önbellekte eski kalmasın — her açılış taze gelsin."""
    resp = await call_next(request)
    if request.url.path.endswith((".html", ".js", ".css", ".json")) or request.url.path == "/":
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


# ---------------------------------------------------------------------------
# Sayfa
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


# PWA dosyaları kök yoldan servis edilir (manifest, servis çalışanı, ikonlar)
_PWA_FILES = {
    "manifest.json": "application/manifest+json",
    "sw.js": "text/javascript; charset=utf-8",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
    "icon-maskable-512.png": "image/png",
    "apple-touch-icon.png": "image/png",
}


@app.get("/{name}")
def pwa_file(name: str):
    """Yalnızca izin verilen PWA dosyalarını kök yoldan sunar."""
    if name not in _PWA_FILES:
        raise HTTPException(404, "Bulunamadı")
    path = STATIC_DIR / name
    if not path.exists():
        raise HTTPException(404, "Bulunamadı")
    headers = {"Service-Worker-Allowed": "/"} if name == "sw.js" else None
    return FileResponse(path, media_type=_PWA_FILES[name], headers=headers)


# ---------------------------------------------------------------------------
# Sistem durumu
# ---------------------------------------------------------------------------

@app.get("/api/status")
def status():
    st = env.system_status()
    try:
        st["mem_mb"] = _rss_mb()
        st["mem_available_mb"] = _mem_available_mb()
    except Exception:
        pass
    return st


def _rss_mb() -> float | None:
    try:
        with open("/proc/self/status", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except Exception:
        return None
    return None


def _mem_available_mb() -> float | None:
    try:
        with open("/proc/meminfo", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Anlatım metni üretimi
# ---------------------------------------------------------------------------

@app.post("/api/narration")
def create_narration(payload: dict):
    topic = (payload.get("topic") or "").strip()
    if not topic:
        raise HTTPException(400, "Konu boş olamaz")
    result = narration.generate(
        topic=topic,
        seconds=int(payload.get("seconds") or 60),
        tone=payload.get("tone") or "bilgilendirici",
        keywords=payload.get("keywords") or "",
        allow_ollama=bool(payload.get("allow_ollama", True)),
    )
    return result


# ---------------------------------------------------------------------------
# Görsel arama
# ---------------------------------------------------------------------------

@app.post("/api/images/search")
def search_images(payload: dict):
    query = (payload.get("query") or "").strip()
    limit = max(1, min(int(payload.get("limit") or 12), 24))
    if not query:
        raise HTTPException(400, "Arama sorgusu boş olamaz")
    source = payload.get("source") or "ai"          # internet | ai | hepsi
    fmt = payload.get("fmt") or "16:9"
    t0 = time.time()
    items = images.collect_images(query, limit=limit, source=source, fmt=fmt)
    return {"items": items, "count": len(items), "took": round(time.time() - t0, 1),
            "source": source}


@app.get("/api/preview/{name}")
def preview(name: str):
    safe = re.sub(r"[^A-Za-z0-9._-]", "", name)
    path = (images.PREVIEW_DIR / safe).resolve()
    if not str(path).startswith(str(images.PREVIEW_DIR.resolve())) or not path.exists():
        raise HTTPException(404, "Görsel bulunamadı")
    return FileResponse(path, media_type="image/jpeg")


# ---------------------------------------------------------------------------
# Metin parçalama
# ---------------------------------------------------------------------------

def split_paragraphs(text: str) -> list[str]:
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) == 1:
        # Tek blok uzunsa cümlelerden böl
        sents = re.split(r"(?<=[.!?…])\s+", blocks[0])
        chunks: list[str] = []
        cur: list[str] = []
        for s in sents:
            cur.append(s)
            if sum(len(x.split()) for x in cur) >= 45:
                chunks.append(" ".join(cur))
                cur = []
        if cur:
            chunks.append(" ".join(cur))
        blocks = chunks
    # Çok uzun paragrafları böl (slayt dengesi için)
    final: list[str] = []
    for b in blocks:
        if len(b.split()) <= 90:
            final.append(b)
            continue
        sents = re.split(r"(?<=[.!?…])\s+", b)
        cur = []
        for s in sents:
            cur.append(s)
            if sum(len(x.split()) for x in cur) >= 55:
                final.append(" ".join(cur))
                cur = []
        if cur:
            final.append(" ".join(cur))
    return final


# ---------------------------------------------------------------------------
# Video oluşturma işi
# ---------------------------------------------------------------------------

def _run_job_impl(job: jobs.Job, params: dict):
    def cb(progress: int, step: str):
        job.set(progress, step)

    def log(msg: str):
        job.log(msg)

    paragraphs = params["paragraphs"]

    # 1) Metin yoksa üret
    if not paragraphs and params.get("topic") and params.get("mode") == "text":
        job.set(2, "Anlatım metni üretiliyor")
        gen = narration.generate(params["topic"], params["seconds"],
                                 params.get("tone", "bilgilendirici"),
                                 params.get("keywords", ""))
        paragraphs = gen["paragraphs"]
        params["paragraphs"] = paragraphs
        log(f"Anlatım üretildi ({gen['generator']}, {gen['words']} kelime)")

    # 2) Görseller
    if not params["image_paths"]:
        query = params.get("topic") or (paragraphs[0][:60] if paragraphs else "doğa")
        need = max(8, min(14, len(paragraphs) if paragraphs else 12))
        source = params.get("image_source", "ai")
        if source == "ai":
            # Ücretsiz AI limiti (45 sn/görsel): süre kısaysa az görsel yeter.
            # 20 sn → 3 görsel (~1.5 dk), 60 sn → 4, uzun video → 6 (~4 dk)
            if params.get("seconds", 60) <= 30:
                base = 3
            elif params.get("seconds", 60) <= 75:
                base = 4
            else:
                base = 6
            need = max(3, min(base, len(paragraphs) or base))
            dk = (need - 1) * 45 // 60 + 1
            job.set(4, f"Yapay zekâ görselleri üretiliyor: {query} (~{dk} dk)")
        else:
            job.set(4, f"Görseller aranıyor: {query}")
        found = images.collect_images(query, limit=need, source=source,
                                      fmt=params.get("fmt", "16:9"), log=log)
        if not found:
            # alternatif sorgu dene (yalnızca internet araması)
            found = images.collect_images(
                query.split()[0] if query.split() else query,
                limit=need, source=source if source != "ai" else "internet",
                fmt=params.get("fmt", "16:9"), log=log)
        if not found:
            raise RuntimeError(
                "Görsel bulunamadı. Bağlantınızı kontrol edin, kaynak olarak "
                "“Yapay zekâ”yı deneyin veya kendi fotoğraflarınızı yükleyin."
            )
        params["image_paths"] = [str(images.PREVIEW_DIR / f"{f['id']}.jpg") for f in found]
        kaynak = " + ".join(sorted({f["source"] for f in found}))
        log(f"{len(params['image_paths'])} görsel hazır ({kaynak})")

    # 3) Müzik
    if params.get("music_mode") == "uretilen":
        job.set(47, "Arka plan müziği üretiliyor")
        from .services import music  # numpy ağırlıkta: geç yükle
        mpath = env.WORK_DIR / "music" / "ambient.wav"
        if not mpath.exists():
            music.generate_ambient(mpath, seconds=120)
        params["music_path"] = str(mpath)
        log("Yerel arka plan müziği hazırlandı")
    elif params.get("music_mode") == "dosya" and params.get("music_path"):
        pass  # yüklenen dosya zaten kaydedildi
    else:
        params["music_path"] = None

    # 4) Video
    result = assembler.render(params, cb=cb, log=log)
    job.result = result


@app.post("/api/jobs")
async def create_job(
    mode: str = Form("text"),
    topic: str = Form(""),
    text: str = Form(""),
    fmt: str = Form("16:9"),
    res: str = Form("720"),
    seconds: str = Form("60"),
    tone: str = Form("bilgilendirici"),
    keywords: str = Form(""),
    tts: str = Form("auto"),
    voice: str = Form("kadin"),
    speed: str = Form("normal"),
    encoder: str = Form("auto"),
    music_mode: str = Form("uretilen"),
    music_volume: str = Form("0.22"),
    image_selection: str = Form("[]"),
    image_source: str = Form("ai"),
    music_file: UploadFile | None = File(None),
    photos: list[UploadFile] = File(default=[]),
):
    if fmt not in assembler.FORMATS:
        raise HTTPException(400, "Geçersiz format")
    res_i = 1080 if res == "1080" else 720
    seconds_i = max(15, min(int(seconds or 60), 600))

    # Yüklenen dosyaları kaydet
    photo_paths: list[str] = []
    for f in photos or []:
        if not f.filename:
            continue
        data = await f.read()
        p = images.prepare_uploaded(data, UPLOAD_DIR, f.filename)
        if p:
            photo_paths.append(p)

    music_path = None
    if music_mode == "dosya" and music_file and music_file.filename:
        data = await music_file.read()
        dest = UPLOAD_DIR / ("muzik_" + re.sub(r"[^A-Za-z0-9._-]", "_", music_file.filename))
        dest.write_bytes(data)
        music_path = str(dest)

    # Seçilen önizleme görselleri
    try:
        selection = json.loads(image_selection or "[]")
    except Exception:
        selection = []
    selected_paths = images.resolve_ids([s for s in selection if isinstance(s, str)])

    image_paths = photo_paths or selected_paths

    paragraphs = split_paragraphs(text) if text.strip() else []
    if mode == "text" and not paragraphs and not topic.strip():
        raise HTTPException(400, "Konu veya anlatım metni gerekli")
    # Fotoğraf yoksa sorun değil: _run_job konuya göre internette görsel arar.
    if not image_paths and not topic.strip() and not paragraphs:
        raise HTTPException(400, "Fotoğraf, konu veya anlatım metninden en az biri gerekli")

    speed_map = {"yavas": 1.15, "normal": 1.0, "hizli": 0.9}
    params = {
        "mode": mode,
        "topic": topic.strip(),
        "paragraphs": paragraphs,
        "image_paths": image_paths,
        "image_source": image_source if image_source in ("internet", "ai", "hepsi") else "ai",
        "fmt": fmt,
        "res": res_i,
        "seconds": seconds_i,
        "tone": tone,
        "keywords": keywords,
        "tts": tts if tts in ("auto", "piper", "edge", "sapi") else "auto",
        "voice": voice if voice in ("kadin", "erkek") else "kadin",
        "speed": speed_map.get(speed, 1.0),
        "encoder": encoder if encoder in ("auto", "qsv", "x264") else "auto",
        "music_mode": music_mode if music_mode in ("uretilen", "dosya", "yok") else "uretilen",
        "music_path": music_path,
        "music_volume": max(0.0, min(float(music_volume or 0.22), 1.0)),
        "target_seconds": seconds_i,
        "out_dir": str(env.OUTPUT_DIR),
        "work_dir": "",
    }

    job = jobs.start(lambda j: _run_job_with_workdir(j, params))
    return {"job_id": job.id}


# Bulutta bellek yetersiz (512 MB): aynı anda tek video kodlansın
_RENDER_LOCK = threading.Lock()


def _run_job(job: jobs.Job, params: dict):
    if assembler._safe_memory():
        job.set(1, "Sırada bekliyor — bulutta aynı anda tek video kodlanır")
        with _RENDER_LOCK:
            _run_job_impl(job, params)
    else:
        _run_job_impl(job, params)


def _run_job_with_workdir(job: jobs.Job, params: dict):
    work = env.WORK_DIR / job.id
    work.mkdir(parents=True, exist_ok=True)
    params["work_dir"] = str(work)
    _run_job(job, params)


# ---------------------------------------------------------------------------
# İş durumu ve çıktılar
# ---------------------------------------------------------------------------

@app.get("/api/jobs")
def all_jobs():
    return {"jobs": [j.to_dict() for j in jobs.list_jobs(30)]}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "İş bulunamadı")
    return job.to_dict()


@app.get("/api/jobs/{job_id}/download")
def job_download(job_id: str):
    job = jobs.get(job_id)
    if not job or not job.result:
        raise HTTPException(404, "Video henüz hazır değil")
    path = Path(job.result["path"])
    if not path.exists():
        raise HTTPException(404, "Dosya bulunamadı")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.get("/api/outputs")
def list_outputs():
    items = []
    for p in sorted(env.OUTPUT_DIR.glob("*.mp4"), key=lambda x: x.stat().st_mtime,
                    reverse=True):
        st = p.stat()
        items.append({
            "name": p.name,
            "size": st.st_size,
            "mtime": st.st_mtime,
            "url": f"/api/outputs/{p.name}",
        })
    return {"items": items}


@app.get("/api/outputs/{name}")
def output_file(name: str):
    safe = re.sub(r"[^A-Za-z0-9._-]", "", name)
    path = (env.OUTPUT_DIR / safe).resolve()
    if not str(path).startswith(str(env.OUTPUT_DIR.resolve())) or not path.exists():
        raise HTTPException(404, "Dosya bulunamadı")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.delete("/api/outputs/{name}")
def delete_output(name: str):
    safe = re.sub(r"[^A-Za-z0-9._-]", "", name)
    path = (env.OUTPUT_DIR / safe).resolve()
    if not str(path).startswith(str(env.OUTPUT_DIR.resolve())) or not path.exists():
        raise HTTPException(404, "Dosya bulunamadı")
    path.unlink()
    return JSONResponse({"ok": True})


def main():
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8420, log_level="warning")


if __name__ == "__main__":
    main()
