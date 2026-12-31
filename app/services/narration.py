"""Türkçe anlatım metni üretimi.

Üç ücretsiz yol sunar (sırasıyla denenir):
1) Ücretsiz, anahtarsız metin servisi (Pollinations) — en kaliteli anlatım
2) Bilgisayarda kurulu Ollama (açık kaynak, yerel LLM) varsa onu kullanır.
3) Yoksa; konu, ton ve anahtar kelimelerden Türkçe cümle şablonlarıyla anlatım üretir.

Üretilen metin video oluşturulmadan önce arayüzde düzenlenebilir.
"""
from __future__ import annotations

import random
import re
import time

# ---------------------------------------------------------------------------
# Türkçe şablonlar
# ---------------------------------------------------------------------------

INTRO = {
    "bilgilendirici": [
        "Merhaba! Bu videoda {topic} konusunu adım adım inceleyeceğiz.",
        "{topic}, günümüzün en çok merak edilen başlıklarından biri. Gelin, bu konuya birlikte bakalım.",
        "Bugün sizlerle {topic} hakkında kısa ama kapsamlı bir anlatım paylaşacağız.",
        "{topic} nedir, neden önemlidir ve bizi neler bekliyor? Hepsi bu videoda.",
    ],
    "motivasyonel": [
        "Merhaba! Bugün {topic} konusunda sizi ilham verecek bir yolculuğa çıkarıyoruz.",
        "{topic} hakkında konuşurken aklınıza tek bir cümle gelsin: hiç vazgeçmeyin. Hadi başlayalım!",
        "Bu videoda {topic} üzerinden yeni bir bakış açısı kazanacaksınız. Hazırsanız başlıyoruz.",
    ],
    "hikaye": [
        "Her büyük hikâye küçük bir merakla başlar; bizimki de {topic} ile başladı.",
        "Hayalinizde bir sahne canlandırın: karşınızda {topic} ve ona dair bilinmeyenlerle dolu bir kapı.",
        "Size {topic} konusunda anlatılacak kısa bir hikâyemiz var. Kulak verin, başlıyoruz.",
    ],
    "enerjik": [
        "Hızlı başlıyoruz: {topic} konusunu hiç uzatmadan, öz ve enerjik biçimde ele alıyoruz!",
        "Süre dar, bilgi bol! {topic} dünyasına dalıyoruz, beklemeyelim!",
    ],
}

BODY = {
    "bilgilendirici": [
        "{topic} denince ilk akla gelen başlıca nokta {kw}. Bu başlık, konunun bütününü anlamak için çıkış noktası sayılabilir.",
        "{kw} ekseninde düşünüldüğünde, {topic} tek bir fikirden ibaret değil; birbirine bağlı birçok katmanı olan bütünsel bir konudur.",
        "{topic} kapsamında üzerinde durulması gereken bir diğer nokta ise {kw}. Detaylara indiğinizde tablo daha da netleşir.",
        "Bir başka açıdan baktığımızda {kw}, {topic} hikâyesinin vazgeçilmez parçalarından biri olarak karşımıza çıkıyor.",
        "{topic} ile {kw} arasındaki ilişkiyi kavradığınızda, konuya dair genel bakışınız büyük ölçüde şekillenir.",
        "Uzmanlar {topic} ele alınırken {kw} gibi temel başlıkların ihmal edilmemesi gerektiğini vurguluyor.",
        "Kısaca özetlemek gerekirse: {topic}, {kw} ve benzeri birçok öğenin bir araya gelmesiyle anlam kazanıyor.",
        "{topic} dünyasında {kw}, çoğu zaman görmezden gelinen ama belirleyici rolü olan bir detaydır.",
        "Şunu unutmayalım: {topic} hakkında konuşurken {kw} ayrı ele alınırsa, bütünsel resim eksik kalır.",
        "{topic} bağlamında {kw}, sorularımızın yanıtlarını bulmamıza yardımcı olan önemli bir ipucudur.",
    ],
    "motivasyonel": [
        "{topic} konusunda atacağınız her küçük adım, {kw} üzerinden bile olsa sizi hedefinize biraz daha yaklaştırır.",
        "Unutmayın: {topic} büyük işler, küçük ama istikrarlı adımlarla başlar. İşte {kw} tam da bu noktada devreye giriyor.",
        "{kw} ile başladığınızda, {topic} yolculuğunuzun ne kadar hızlı ilerlediğine siz bile şaşıracaksınız.",
        "Bugün {topic} için ayıracağınız birkaç dakika, yarın {kw} konusunda kazanacağınız farkı doğurabilir.",
        "Kendinize inanın: {topic} gibi kapsamlı bir konu bile, {kw} gibi doğru bir başlıkla aşılabilir.",
        "Her uzman bir zamanlar acemiydi; {topic} alanında ustalaşmanın sırrı {kw} konusunda pes etmemekten geçiyor.",
        "{topic} hedefinizi gözünüzde canlandırın ve {kw} ile ilk adımı bugün atın.",
        "İlerleme lineer değildir; {topic} yolculuğunda {kw} bazen yavaşlasanız bile sizi ileri taşır.",
    ],
    "hikaye": [
        "Hikâyemizin kahramanı bir gün {kw} ile karşılaşır ve {topic} konusunda yola çıkmaya karar verir.",
        "Anlatılara göre {topic}, {kw} etrafında dönen sırlarla doludur; kahramanımız bu sırları çözmeye niyetlenir.",
        "Yol uzundur ama {kw} umudunu hiç kaybetmez; {topic} konusunda öğrendikçe hedefe yaklaşır.",
        "Bir sabah, {topic} üzerine düşünürken {kw} birden bütün tabloyu değiştirir.",
        "Ve böylece {kw} sayesinde {topic} konusunda bilinenler yeniden yazılmaya başlar.",
        "Masalın sonunda kahramanımız şunu anlar: {topic} aslında {kw} ile başlayan bir keşif yolculuğudur.",
        "O gün bu gün, {kw} uğruna verilen emeğin {topic} hikâyesine yazıldığı söylenir.",
    ],
    "enerjik": [
        "Dur yok! {kw} üzerinden {topic} konusunu hızlıca parçalara ayırıyoruz.",
        "Dikkat: {kw}, {topic} içindeki en dinamik başlıklardan biri; kaçırmayın!",
        "Bir sonraki durak: {kw}. {topic} yolculuğumuz hız kesmeden devam ediyor.",
        "Kısa ve net: {topic} dersek, ilk akla gelen {kw} olur. Devam!",
        "{kw} varsa, {topic} konusunda işler hep bir adım ileridir. Hadi, sıradaki detaya geçelim!",
        "Nefes bile almadan: {topic} ve {kw} birbirini besleyen iki güçlü başlık.",
    ],
}

OUTRO = {
    "bilgilendirici": [
        "{topic} hakkında paylaştıklarımızın size faydalı olduğunu umuyoruz. Görüşlerinizi yorumlara yazmayı unutmayın.",
        "Bugün {topic} konusunu birlikte keşfettik. Sorularınızı yorumlarda bekliyoruz.",
        "{topic} yolculuğumuzun sonuna geldik. Yeni videolarda görüşmek üzere!",
    ],
    "motivasyonel": [
        "{topic} hedefinize ulaşacağınıza inanıyoruz. İlk adımı bugün atın, gerisi kendiliğinden gelecek!",
        "Unutmayın: {topic} konusunda gelişmek sizin elinizde. Pes etmeyin, devam edin!",
        "Bugün {topic} için attığınız adım, yarının büyük başarısının başlangıcı olsun. Kendinize güvenin!",
    ],
    "hikaye": [
        "Ve {topic} hikâyesi burada bitmiyor; bir sonraki bölümde yeniden buluşmak üzere.",
        "Masalımızın sonuna geldik. {topic} ve {kw} yolculuğunda yeni hikâyelerde görüşmek üzere!",
        "{topic} hikâyesini dinlediğiniz için teşekkürler. Perde kapanıyor ama merak hep canlı kalsın!",
    ],
    "enerjik": [
        "Ve işte {topic} turumuz bu kadar! Beğendiyseniz beğenmeyi, abone olmayı unutmayın!",
        "Hızlı tur tamam! {topic} konusunda yeni içerikler için takipte kalın. Görüşürüz!",
        "Kısa, öz, dolu dolu! {topic} anlatımızın sonuna geldik. Sonraki videoda görüşmek üzere!",
    ],
}

STOPWORDS = {
    "ve", "ile", "için", "bir", "bu", "da", "de", "ki", "mi", "mu", "mı", "mü",
    "olarak", "daha", "çok", "en", "ama", "fakat", "gibi", "kadar", "sonra",
    "önce", "her", "ise", "diye", "olan", "olur", "the", "and", "of", "in",
}


def _keywords_from_topic(topic: str) -> list[str]:
    words = re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü0-9]+", topic.lower())
    kws = [w for w in words if w not in STOPWORDS and len(w) > 2]
    if not kws:
        kws = [w for w in words if w not in STOPWORDS] or ["konu"]
    # 2-3 kelimelik anahtar ifadeler de üret
    if len(kws) >= 2:
        kws.append(f"{kws[0]} {kws[1]}")
    return kws


def _split_paragraphs(raw: str, min_words: int = 0) -> list[str] | None:
    """LLM çıktısını temiz paragraflara böler; yetersizse None döner."""
    raw = (raw or "").strip()
    if not raw:
        return None
    # kod bloğu, başlık, madde imi gibi biçim artıklarını temizle
    raw = re.sub(r"```[a-zA-Z]*", "", raw)
    raw = re.sub(r"^\s{0,3}#{1,6}\s*", "", raw, flags=re.M)
    raw = re.sub(r"^\s*[-*•]\s+", "", raw, flags=re.M)
    raw = re.sub(r"\*\*|__|`", "", raw)
    parts = re.split(r"\n\s*\n|\n", raw)
    paras: list[str] = []
    for p in parts:
        p = " ".join(p.split())
        if len(p.split()) >= 5:
            paras.append(p)
    if len(paras) == 1 and len(paras[0].split()) > 40:
        # tek uzun paragrafı cümle noktalarından böl
        sents = re.split(r"(?<=[.!?…])\s+", paras[0])
        chunk, out = "", []
        for s in sents:
            chunk = (chunk + " " + s).strip()
            if len(chunk.split()) >= 35:
                out.append(chunk)
                chunk = ""
        if chunk:
            out.append(chunk)
        paras = out or paras
    if len(paras) < 2:
        return None
    if min_words and sum(len(p.split()) for p in paras) < min_words:
        return None
    return paras


def _fit_length(paras: list[str], target_words: int) -> list[str]:
    """Metni hedef uzunluğa sığdırır; fazlaysa ortadan paragraf çıkarır.

    Bütün cümleler korunur, yalnızca tüm paragraflar atılır — böylece
    giriş ve kapanış dahil hiçbir cümle yarıda kesilmez.
    """
    limit = int(target_words * 1.35)
    out = list(paras)
    while len(out) > 3 and sum(len(p.split()) for p in out) > limit:
        out.pop(len(out) // 2)
    return out


def _try_pollinations(topic: str, target_words: int, tone: str,
                      keywords: list[str]) -> list[str] | None:
    """Ücretsiz, anahtarsız metin servisi ile anlatım üretir.

    Aynı sağlayıcıdan görsel üretimi de kullandığımız (Pollinations) ücretsiz
    uç nokta metin de üretir; anahtar gerekmez.
    """
    try:
        import httpx

        tone_desc = {
            "bilgilendirici": "bilgilendirici, açık ve akıcı",
            "motivasyonel": "motivasyonel, ilham verici",
            "hikaye": "hikâye anlatımında, sürükleyici",
            "enerjik": "enerjik, hızlı ve dinamik",
        }.get(tone, "bilgilendirici")
        kw_line = (f"Bu kelimeleri metinde doğal biçimde geçir: "
                   f"{', '.join(keywords[:6])}.\n" if keywords else "")
        prompt = (
            f"Konu: {topic}\n"
            + kw_line
            + f"Bu konuda yaklaşık {target_words} kelimelik (en fazla "
            f"{int(target_words * 1.4)} kelimelik), {tone_desc} tonunda "
            "bir video anlatımı yaz.\n"
            "Kurallar:\n"
            "- Giriş, gelişme ve kapanış şeklinde 4-8 paragraf yaz.\n"
            "- Her paragraf 2-5 cümle olsun, boş satırla ayır.\n"
            "- Konuyu her cümlede tekrar etme; zamir ve farklı ifadeler kullan.\n"
            "- Yalnızca Türkçe yaz; hiçbir İngilizce kelime veya cümle kullanma.\n"
            "- Sağlam, gerçekçi ve spesifik bilgi ver; genel geçer laf kalabalığı yapma.\n"
            "- Yazım kurallarına dikkat et; uydurma kelime kullanma.\n"
            "- Başlık, madde imi, tırnak, emoji veya yorum ekleme.\n"
            "- Yalnızca anlatı metnini yaz."
        )
        payload = {
            "model": "openai",
            "messages": [
                {"role": "system",
                 "content": "Sen deneyimli bir Türkçe video senaristisin. "
                            "Doğal, akıcı, bilgilendirici, tekrara düşmeyen ve "
                            "tamamen Türkçe yazarsın."},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "temperature": 0.7,
        }
        # İlk deneme; yetmezse kelime sayısı vurgusuyla bir kez daha
        for emph in (False, True):
            p = dict(payload)
            if emph:
                p = {**payload, "messages": payload["messages"][:1] + [
                    {"role": "user",
                     "content": prompt + f"\nToplam en az {target_words} kelime yaz."}]}
            # Ücretsiz limit: ağ başına 45 sn'de 1 yanıt — doluysa bekleyip dene
            for attempt in range(3):
                r = httpx.post("https://text.pollinations.ai/", json=p,
                               timeout=90,
                               headers={"User-Agent": "UmutAIVideo/1.0"})
                print(f"[ANLATIM] metin servisi: durum {r.status_code} "
                      f"(deneme {attempt + 1}/3)", flush=True)
                if r.status_code == 402:
                    if attempt < 2:
                        wait = 45.0
                        try:
                            wait = float(r.headers.get("retry-after") or 0) or wait
                        except Exception:
                            pass
                        m = re.search(r"wait (\d+) seconds", r.text or "")
                        if m:
                            wait = float(m.group(1))
                        wait = max(5.0, min(wait, 55.0))
                        time.sleep(wait)
                        continue
                    return None
                if r.status_code != 200:
                    return None
                break
            else:
                return None
            print(f"[ANLATIM] metin alındı: {len(r.text.split())} kelime",
                  flush=True)
            need = int(target_words * 0.6) if not emph else int(target_words * 0.45)
            paras = _split_paragraphs(r.text, min_words=max(40, need))
            if paras:
                return paras
        return None
    except Exception:
        return None


def _try_ollama(topic: str, target_words: int, tone: str, keywords: list[str]) -> list[str] | None:
    """Yerel Ollama LLM ile anlatım üretir; bulunamazsa None döner."""
    try:
        from .env import ollama_status
        status = ollama_status()
        if not status["available"]:
            return None
        import httpx

        prompt = (
            "Sen profesyonel bir Türkçe video senaristisin. "
            f"Aşağıdaki konuda yaklaşık {target_words} kelimelik, {tone} tonda bir video anlatımı yaz.\n"
            f"Konu: {topic}\n"
            + (f"Anahtar kelimeler: {', '.join(keywords)}\n" if keywords else "")
            + "Yazıyı giriş, gelişme ve kapanış olmak üzere 5-8 paragrafa böl. "
            "Her paragrafı boş satırla ayır. Başlık, madde imi veya tırnak kullanma. "
            "Yalnızca anlatı metnini yaz."
        )
        model = status["models"][0]
        r = httpx.post(
            "http://127.0.0.1:11434/api/generate",
            json={"model": model, "prompt": prompt, "stream": False,
                  "options": {"temperature": 0.8}},
            timeout=180,
        )
        if r.status_code != 200:
            return None
        raw = r.json().get("response", "").strip()
        if not raw:
            return None
        paras = [re.sub(r"^\s*[-*•]\s*", "", p).strip()
                 for p in re.split(r"\n\s*\n|\n", raw)]
        paras = [p for p in paras if len(p.split()) >= 4]
        if len(paras) < 2:
            return None
        return paras
    except Exception:
        return None


def generate(topic: str, seconds: int = 60, tone: str = "bilgilendirici",
             keywords: str = "", allow_ollama: bool = True) -> dict:
    """Türkçe anlatım metni üretir. {text, paragraphs, generator, words} döner."""
    topic = (topic or "").strip() or "Bu konu"
    tone = tone if tone in INTRO else "bilgilendirici"
    seconds = max(15, min(int(seconds), 600))

    kw_list = [k.strip() for k in re.split(r"[,;]", keywords) if k.strip()]
    if not kw_list:
        kw_list = _keywords_from_topic(topic)

    target_words = int(seconds * 2.15)  # Türkçe seslendirmede ~2.15 kelime/sn

    # 1) Ücretsiz çevrimiçi anlatım (anahtarsız) — en doğal sonuç
    if allow_ollama:
        paras = _try_pollinations(topic, target_words, tone, kw_list)
        if paras:
            paras = _fit_length(paras, target_words)
            text = "\n\n".join(paras)
            return {"text": text, "paragraphs": paras, "generator": "ai",
                    "words": sum(len(p.split()) for p in paras)}

    # 2) Yerel Ollama (kuruluysa)
    if allow_ollama:
        paras = _try_ollama(topic, target_words, tone, kw_list)
        if paras:
            paras = _fit_length(paras, target_words)
            text = "\n\n".join(paras)
            return {"text": text, "paragraphs": paras, "generator": "ollama",
                    "words": sum(len(p.split()) for p in paras)}

    # 3) Şablonlar (çevrimdışı son çare): cümleler sırayla, tekrarsız kullanılır
    rng = random.Random(f"{topic}|{tone}|{seconds}")
    intros = INTRO[tone]
    bodies = BODY[tone]
    outros = OUTRO[tone]

    paragraphs: list[str] = [rng.choice(intros).format(topic=topic)]
    used_kw = 0
    guard = 0
    deck: list[str] = []
    while True:
        total_words = sum(len(p.split()) for p in paragraphs)
        if total_words >= target_words * 0.92 or len(paragraphs) >= 38:
            break
        guard += 1
        if guard > 80:
            break
        if not deck:  # desteyi bitirince karıştırıp yeniden kullan
            deck = bodies[:]
            rng.shuffle(deck)
        template = deck.pop()
        kw = kw_list[used_kw % len(kw_list)]
        used_kw += 1
        para = template.format(topic=topic, kw=kw)
        if para in paragraphs[-2:]:
            continue
        paragraphs.append(para)

    paragraphs.append(rng.choice(outros).format(topic=topic, kw=kw_list[-1]))

    # Çok kısa konularda giriş tekrarını engelle
    text = "\n\n".join(paragraphs)
    return {"text": text, "paragraphs": paragraphs, "generator": "sablon",
            "words": sum(len(p.split()) for p in paragraphs)}
