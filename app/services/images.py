"""İnternetten ücretsiz görsel arama ve indirme.

Kaynaklar (anahtarsız, ücretsiz):
1) Türkçe Wikipedia     : konunun Wikipedia sayfasındaki görseller (en alakalı)
2) Wikimedia Commons    : geniş içerik deposu
3) Openverse            : açık kaynak lisanslı görseller (CC)

İndirilen görseller PIL ile doğrulanır, EXIF döndürmesi düzeltilir ve
birleştirilmeye hazır JPEG'e dönüştürülür.
"""
from __future__ import annotations

import hashlib
import io
import random
import time
from pathlib import Path
from urllib.parse import quote

import httpx
from PIL import Image, ImageOps

from . import env

# Wikimedia politikası User-Agent içinde iletişim bilgisi/URL ister.
# Kendi iletişim bilginizi yazmak isterseniz app/services/images.py içinde
# bu satırı güncelleyebilirsiniz.
UA = {"User-Agent": "UmutAIVideo/1.0 (yerel video uretim araci; iletisim: umut.ai.video@example.com)"}
PREVIEW_DIR = env.WORK_DIR / "previews"
MIN_SIDE = 500
MAX_SIDE = 2000        # tek görsel için azami kenar (bellek güvenliği)
MAX_BYTES = 12 * 1024 * 1024   # indirilecek azami dosya boyutu


def _normalize_image(data: bytes, dest: Path) -> tuple[bool, str]:
    """Görseli doğrula ve JPEG'e çevir. (başarı, hata) döner.

    Bellek notu (Render 512 MB sınırı): büyük bir fotoğrafın tam çözünürlükte
    çözülmesi + kopyaları tek başına 400-600 MB yiyordu ve instance'ı
    öldürüyordu. Bu yüzden önce `draft()` ile JPEG çözünürlüğü sınırlanır,
    en sonda tampondan kurtulmak için `gc.collect()` çağrılır.
    """
    import gc
    try:
        img = Image.open(io.BytesIO(data))
        # Başlıktan okunan boyut sınırı: JPEG olmayan dev görseller tam çözülür,
        # bu yüzden onları daha katı ele al (PNG 8000x6000 = 192 MB çözünme)
        hw, hh = img.size
        is_jpeg = str(getattr(img, "format", "")).upper() in ("JPEG", "JPG")
        max_mp = 60_000_000 if is_jpeg else 25_000_000
        if hw * hh > max_mp:
            return False, "görsel çok yüksek çözünürlüklü"
        # JPEG ise çözünürlüğü ilk aşamada sınırla: belleği ~10 kat azaltır
        try:
            img.draft("RGB", (MAX_SIDE, MAX_SIDE))
        except Exception:
            pass
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            base = Image.new("RGB", img.size, (255, 255, 255))
            base.paste(img, mask=img.split()[-1])
            img = base
        else:
            img = ImageOps.exif_transpose(img).convert("RGB")
        w, h = img.size
        if min(w, h) < MIN_SIDE:
            del img
            gc.collect()
            return False, "çok küçük"
        if max(img.size) > MAX_SIDE:
            img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, "JPEG", quality=88, optimize=True)
        del img
        gc.collect()
        return True, ""
    except Exception as exc:
        gc.collect()
        return False, str(exc)[:120]


def _download(url: str, dest: Path) -> tuple[bool, str]:
    for attempt in range(2):
        try:
            with httpx.Client(follow_redirects=True, timeout=30, headers=UA) as client:
                # Bellek güvenliği: gövdeyi tek seferde değil, parça parça oku
                with client.stream("GET", url) as r:
                    if r.status_code in (403, 429) and attempt == 0:
                        time.sleep(1.5)  # sunucu hız sınırlaması olabilir
                        continue
                    if r.status_code != 200:
                        return False, f"HTTP {r.status_code}"
                    limit = int(r.headers.get("content-length") or 0)
                    if limit and limit > MAX_BYTES:
                        return False, "dosya çok büyük"
                    buf = bytearray()
                    for chunk in r.iter_bytes(chunk_size=65536):
                        buf.extend(chunk)
                        if len(buf) > MAX_BYTES:
                            return False, "dosya çok büyük"
                    data = bytes(buf)
                if len(data) < 5000:
                    return False, "boş görsel"
                return _normalize_image(data, dest)
        except Exception as exc:
            if attempt == 0:
                time.sleep(1.0)
                continue
            return False, str(exc)[:120]
    return False, "HTTP 403"


# Genel kitleye uygunluk için dar bir süzgeç (başlıklarda geçen açık içerik)
_BAD_WORDS = (
    "sex", "nude", "naked", "porn", "erotic", "hentai", "fetish",
    "gore", "behead", "execut", "torture",
)


def _acceptable(title: str) -> bool:
    low = title.lower()
    return not any(w in low for w in _BAD_WORDS)


def _token(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]


def _get(client: httpx.Client, url: str, params: dict | None = None,
         retries: int = 3) -> httpx.Response | None:
    """Geçici hatalar (429/503/meşgul gövde) için geri denemeli GET."""
    for attempt in range(retries + 1):
        try:
            r = client.get(url, params=params)
            if r.status_code in (429, 503) and attempt < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json"):
                try:
                    body = r.json()
                    # Wikimedia "search too busy" gibi gövde içi hataları
                    if isinstance(body, dict) and body.get("error") and attempt < retries:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                except Exception:
                    pass
            return r
        except Exception:
            if attempt < retries:
                time.sleep(1.0)
                continue
            return None
    return None


def _imageinfo_titles(client: httpx.Client, titles: list[str]) -> list[dict]:
    """Dosya başlıklarını (File:...) Commons görsel bilgilerine çevirir."""
    out: list[dict] = []
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        r = _get(client, "https://commons.wikimedia.org/w/api.php", {
            "action": "query", "format": "json",
            "titles": "|".join(chunk), "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920,
        })
        if not r or r.status_code != 200:
            continue
        pages = (r.json().get("query") or {}).get("pages") or {}
        for page in pages.values():
            info = (page.get("imageinfo") or [None])[0]
            if not info or "image" not in info.get("mime", ""):
                continue
            if info.get("mime") == "image/svg+xml":  # şemalar/çizimler yerine fotoğraf
                continue
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            meta = info.get("extmetadata") or {}
            out.append({
                "url": url,
                "title": (page.get("title") or "").replace("File:", "")[:120],
                "source": "Wikimedia Commons",
                "license": (meta.get("LicenseShortName") or {}).get("value", ""),
                "page": info.get("descriptionurl", ""),
            })
    return out


def _wikipedia_candidates(query: str) -> list[dict]:
    """Konunun Wikipedia sayfasındaki görseller (en alakalı sonuç)."""
    try:
        with httpx.Client(timeout=25, headers=UA, follow_redirects=True) as client:
            title = quote(query.strip().replace(" ", "_"), safe="")
            r = _get(client, f"https://tr.wikipedia.org/api/rest_v1/page/media-list/{title}")
            if not r or r.status_code != 200:
                r = _get(client, f"https://en.wikipedia.org/api/rest_v1/page/media-list/{title}")
            if not r or r.status_code != 200:
                return []
            file_titles = []
            for it in r.json().get("items", []):
                title = str(it.get("title", ""))
                if it.get("type") == "image" and title.startswith(("File:", "Dosya:")):
                    # Yerelleştirilmiş ad alanı (tr: Dosya:) → kanonik (File:)
                    file_titles.append("File:" + title.split(":", 1)[1])
                if len(file_titles) >= 24:
                    break
            if not file_titles:
                return []
            time.sleep(0.2)
            items = _imageinfo_titles(client, file_titles)
            for m in items:
                m["source"] = "Wikipedia"
            return items
    except Exception:
        return []


def _wikimedia_candidates(query: str) -> list[dict]:
    try:
        with httpx.Client(timeout=25, headers=UA) as client:
            r = _get(client, "https://commons.wikimedia.org/w/api.php", {
                "action": "query", "format": "json", "generator": "search",
                "gsrnamespace": 6, "gsrsearch": f"filetype:bitmap {query}",
                "gsrlimit": 40, "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920,
            })
            if not r or r.status_code != 200:
                return []
            body = r.json()
            if "error" in body or "query" not in body:
                return []
            pages = (body.get("query") or {}).get("pages") or {}
            items = []
            for page in pages.values():
                info = (page.get("imageinfo") or [{}])[0]
                if not info or "image" not in info.get("mime", ""):
                    continue
                if info.get("mime") == "image/svg+xml":
                    continue
                url = info.get("thumburl") or info.get("url")
                if not url:
                    continue
                meta = info.get("extmetadata") or {}
                items.append({
                    "url": url,
                    "title": (page.get("title") or query).replace("File:", "")[:120],
                    "source": "Wikimedia Commons",
                    "license": (meta.get("LicenseShortName") or {}).get("value", ""),
                    "page": info.get("descriptionurl", ""),
                })
            return items
    except Exception:
        return []


def _openverse_candidates(query: str) -> list[dict]:
    """Openverse — anonim günlük arama limiti vardır; son çare olarak denenir."""
    try:
        with httpx.Client(timeout=25, headers=UA) as client:
            r = _get(client, "https://api.openverse.org/v1/images/", {
                # Anonim isteklerde page_size en fazla 20 olabilir
                "q": query, "page_size": 20, "license_type": "commercial",
                "mature": "false",
            })
            if not r or r.status_code != 200:
                return []
            items = []
            for it in r.json().get("results", []):
                url = it.get("url")
                if not url:
                    continue
                items.append({
                    "url": url,
                    "title": (it.get("title") or query)[:120],
                    "source": "Openverse",
                    "license": f"{it.get('license', '')} {it.get('license_version', '')}".strip(),
                    "page": it.get("foreign_landing_url") or "",
                })
            return items
    except Exception:
        return []


def search_images(query: str, limit: int = 12, log=None) -> list[dict]:
    """Konuya uygun görselleri bulur, indirir ve önizleme kaydı olarak saklar."""
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    query = (query or "").strip()
    if not query:
        return []

    sources = [
        ("Wikipedia", _wikipedia_candidates),
        ("Wikimedia Commons", _wikimedia_candidates),
        ("Openverse", _openverse_candidates),
    ]
    candidates: list[dict] = []
    for name, fn in sources:
        if len(candidates) >= limit * 2:
            break
        found = fn(query)
        if log:
            log(f"{name}: {len(found)} aday")
        # Her çalıştırmada farklı alt küme seçilsin: aynı konuda hep aynı
        # fotoğraflar çıkmasın diye adaylar karıştırılır.
        if len(found) > 1:
            random.shuffle(found)
        candidates.extend(found)
        time.sleep(0.3)

    if not candidates and log:
        log("Görsel arama kaynaklarına ulaşılamadı (internet bağlantısı kontrol edin)")

    results: list[dict] = []
    seen: set[str] = set()
    tried = 0
    for cand in candidates:
        if len(results) >= limit:
            break
        if tried >= limit + 6:   # fazla deneme = fazla bellek ve zaman
            break
        if not _acceptable(cand["title"]):
            continue
        key = _token(cand["url"])
        if key in seen:
            continue
        seen.add(key)
        dest = PREVIEW_DIR / f"{key}.jpg"
        if not dest.exists():
            tried += 1
            ok, err = _download(cand["url"], dest)
            time.sleep(0.15)  # sunuculara karşı nazik ol
            if not ok:
                if log:
                    log(f"Atlanan görsel ({err}): {cand['title'][:50]}")
                continue
            # İndirme sonrası toplama: bellek birikimini engelle
            if tried % 3 == 0:
                import gc
                gc.collect()
        results.append({
            "id": key,
            "preview": f"/api/preview/{key}.jpg",
            "title": cand["title"],
            "source": cand["source"],
            "license": cand["license"],
            "page": cand["page"],
        })
    return results


# ---------------------------------------------------------------------------
# Yapay zekâ ile görsel üretimi (anahtarsız, ücretsiz)
# ---------------------------------------------------------------------------
# Not: Üretim, anahtarsız çalışan açık bir uç nokta (Pollinations/flux) ile
# yapılır. Google'ın "Nano Banana" (Gemini) modeli bir API anahtarı ile
# eklenebilir; anahtar gelene kadar varsayılan bu ücretsiz kaynaktır.
AI_ENDPOINT = "https://image.pollinations.ai/prompt/"
AI_MIN_INTERVAL = 46.0   # ücretsiz ağ limiti: 45 sn'de 1 görsel
AI_MAX_PER_CALL = 6      # tek çağrıda en fazla (≈4 dk)

_last_ai_at = 0.0

_AI_STYLES = [
    "cinematic photograph, dramatic lighting, ultra detailed, 35mm",
    "aerial drone view, wide angle, natural realistic colors",
    "close-up detail shot, shallow depth of field, soft light",
    "golden hour photograph, warm tones, atmospheric haze",
    "professional documentary photo, realistic, high detail",
    "wide establishing shot, epic composition, crisp focus",
]


def _ai_size(fmt: str) -> tuple[int, int]:
    if fmt == "9:16":
        return 768, 1344
    if fmt == "1:1":
        return 1024, 1024
    return 1280, 720


def _download_ai(url: str, dest: Path) -> tuple[bool, str, float]:
    """AI görseli indirir; 402'de `Retry-After` saniyesini döndürür.

    Ücretsiz uç nokta limit dolduğunda 402 + Retry-After başlığı gönderir.
    Böylece sabit 46 sn bekleme yerine sunucunun istediği kadar beklenir.
    """
    retry_after = 0.0
    for attempt in range(2):
        try:
            with httpx.Client(follow_redirects=True, timeout=90, headers=UA) as client:
                r = client.get(url)
                if r.status_code == 402:
                    try:
                        retry_after = float(r.headers.get("retry-after") or 0)
                    except Exception:
                        retry_after = 0.0
                    return False, "402", retry_after
                if r.status_code in (403, 429) and attempt == 0:
                    time.sleep(1.5)
                    continue
                if r.status_code != 200 or len(r.content) < 5000:
                    return False, f"HTTP {r.status_code}", 0.0
                ok, err = _normalize_image(r.content, dest)
                return ok, err, 0.0
        except Exception as exc:
            if attempt == 0:
                time.sleep(1.0)
                continue
            return False, str(exc)[:120], 0.0
    return False, "HTTP 403", 0.0


def generate_ai_images(query: str, limit: int = 8, fmt: str = "16:9",
                       log=None) -> list[dict]:
    """Konuya özel görselleri yapay zekâ ile üretir (ücretsiz, API anahtarı yok).

    Ücretsiz uç nokta ağ başına 45 saniyede 1 görsel verir; bu yüzden
    istekler kuyruğa alınır ve sabırla sırayla çekilir.
    """
    global _last_ai_at
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    query = (query or "").strip()
    if not query:
        return []
    limit = max(1, min(int(limit), AI_MAX_PER_CALL))
    w, h = _ai_size(fmt)
    # Her çalıştırmada farklı görseller üretilsin (aynı konu, aynı video
    # tekrar üretildiğinde hep aynı AI görselleri çıkmasın)
    base_seed = random.randint(1, 99991)

    results: list[dict] = []
    for i in range(limit):
        style = _AI_STYLES[i % len(_AI_STYLES)]
        prompt = f"{query}, {style}"
        seed = base_seed + i * 977
        key = "ai_" + _token(f"{prompt}|{seed}|{w}x{h}")
        dest = PREVIEW_DIR / f"{key}.jpg"
        if not dest.exists():
            # Ücretsiz limit: ağ başına 45 sn'de 1 görsel — sırayla bekle
            wait = AI_MIN_INTERVAL - (time.time() - _last_ai_at)
            if wait > 0:
                if log:
                    log(f"Yapay zekâ limiti: sıradaki görsel {int(wait)} sn sonra "
                        f"({i + 1}/{limit})…")
                time.sleep(wait)
            url = (AI_ENDPOINT + quote(prompt, safe="")
                   + f"?width={w}&height={h}&nologo=true&seed={seed}")
            if log:
                log(f"Yapay zekâ görseli {i + 1}/{limit} üretiliyor…")
            _last_ai_at = time.time()
            ok, err, retry_after = _download_ai(url, dest)
            if not ok and err == "402":
                # Limit dolu: sunucunun istediği kadar bekle (varsayılan 45 sn)
                wait = max(5.0, min(retry_after or 45.0, 60.0))
                if log:
                    log(f"Görsel limiti: {int(wait)} sn bekleniyor "
                        f"({i + 1}/{limit})…")
                time.sleep(wait)
                _last_ai_at = time.time()
                ok, err, _ = _download_ai(url, dest)
            if not ok:
                if log:
                    log(f"Görsel üretilemedi ({err})")
                continue
        results.append({
            "id": key,
            "preview": f"/api/preview/{key}.jpg",
            "title": f"{query} — {style.split(',')[0]}",
            "source": "Yapay zekâ",
            "license": "AI üretimi",
            "page": "",
        })
    return results


def collect_images(query: str, limit: int = 8, source: str = "ai",
                   fmt: str = "16:9", log=None) -> list[dict]:
    """İstenen kaynağa göre görselleri toplar: internet, yapay zekâ veya ikisi."""
    source = source if source in ("internet", "ai", "hepsi") else "ai"
    out: list[dict] = []
    seen: set[str] = set()

    def _add(items: list[dict]):
        for it in items:
            if it["id"] not in seen and len(out) < limit:
                seen.add(it["id"])
                out.append(it)

    if source in ("internet", "hepsi"):
        _add(search_images(query, limit=limit, log=log))
    if source in ("ai", "hepsi") and len(out) < limit:
        need = limit if source == "ai" else limit - len(out)
        _add(generate_ai_images(query, limit=need, fmt=fmt, log=log))
    return out


def resolve_ids(ids: list[str]) -> list[str]:
    """Seçilen önizleme kimliklerini yerel dosya yollarına çevirir."""
    paths = []
    for i in ids:
        safe = "".join(c for c in i if c.isalnum() or c in "-_")
        p = PREVIEW_DIR / f"{safe}.jpg"
        if p.exists():
            paths.append(str(p))
    return paths


def prepare_uploaded(data: bytes, dest_dir: Path, name: str) -> str | None:
    """Kullanıcının yüklediği fotoğrafı doğrular ve JPEG'e çevirir."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(data).hexdigest()[:16]
    dest = dest_dir / f"photo_{digest}.jpg"
    if dest.exists():
        return str(dest)
    ok, _ = _normalize_image(data, dest)
    return str(dest) if ok else None


def prepare_path(src: str | Path, dest_dir: Path) -> str | None:
    try:
        data = Path(src).read_bytes()
        return prepare_uploaded(data, dest_dir, Path(src).name)
    except Exception:
        return None
