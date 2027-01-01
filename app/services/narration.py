"""Türkçe anlatım metni üretimi.

Ücretsiz kaynakları sırasıyla kullanır:
1) Wikipedia'dan konuyla ilgili gerçek bilgi çekilir (anahtarsız, ücretsiz)
2) Bu bilgi kaynak olarak ücretsiz metin servisine (Pollinations) verilir
3) Bilgisayarda kurulu Ollama varsa onu kullanır
4) İkisi de yoksa Wikipedia'nın gerçek bilgisiyle giriş/kapanış şablonları
   birleştirilir; hiçbiri yoksa yalnızca şablonlar kullanılır.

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

# Kullanıcı anahtar kelime verdiğinde kullanılan, {topic} ve {kw} birlikte
# geçen doğal cümleler (tondan bağımsız). {de} yerine "de/da" eki,
# kelimenin son seslisine göre _da_de() ile hesaplanır.
KW_BODIES = [
    "{topic} denince akla ilk gelen şey elbette {kw}.",
    "Söz konusu {topic} olduğunda {kw} hep ön planda durur.",
    "{kw}, {topic} konusunun en çok konuşulan yönlerinden biri.",
    "Bir de {kw} var: {topic} hikâyesinin vazgeçilmez bir parçası.",
    "{topic} ile {kw} arasındaki bağı görmek, konuyu tümüyle kavramanızı sağlar.",
    "Konuyu genişletirsek {kw} {de} devreye giriyor; {topic} böylece daha bir anlam kazanıyor.",
    "{kw} söz konusu olduğunda {topic} ayrı bir önem kazanıyor.",
    "Elbette {kw} {de} işin ayrılmaz bir parçası; ama tablo bununla sınırlı değil.",
    "{topic} bağlamında {kw}, en çok merak edilen başlıklardan biri.",
    "Detaylara indiğimizde {kw} ile {topic} arasında beklediğimizden güçlü bir bağ olduğunu görüyoruz.",
    "{topic} dünyasında {kw}, çoğu zaman fark edilmeyen ama belirleyici bir rol oynar.",
    "Kısaca: {topic} ve {kw} birbirini tamamlayan iki önemli başlık.",
]


def _da_de(word: str) -> str:
    """Kelimenin son seslisine göre 'de' veya 'da' eki döndürür."""
    word = (word or "").strip().lower()
    for ch in reversed(word):
        if ch in "aeıioöuü":
            return "da" if ch in "aıou" else "de"
    return "de"

# Anahtar kelime verilmediğinde kullanılan, yalnızca {topic} içeren
# cümleler. {topic} her zaman güvenli dilbilgisel konumda geçer (özne,
# "hakkında" sonrası vb.) — böylece anlamsız tekrarlar oluşmaz.
BODY_NO_KW = {
    "bilgilendirici": [
        "Geçmişten günümüze {topic} sürekli gelişen ve daha çok merak edilen bir konu haline geldi.",
        "{topic} hakkında bilinmesi gereken temel noktaları, sade ve anlaşılır bir dille ele alıyoruz.",
        "Önce en sık sorulan soruyla başlayalım: {topic} tam olarak nedir ve neden bu kadar gündemde?",
        "Konuyu farklı açılardan değerlendirdiğimizde {topic} hakkında pek çok ilginç detay ortaya çıkıyor.",
        "Detaylara indiğimizde {topic}, ilk bakışta göründüğünden çok daha geniş bir yelpazeye sahip olduğunu gösteriyor.",
        "{topic} hakkında en çok merak edilen noktaları bir araya getirdik; sıradaki bölümde bunları tek tek açıyoruz.",
        "Kısaca özetlemek gerekirse {topic}, günlük hayatımızla doğrudan ilişkili ve düşünülmesi değer bir konu.",
        "Sade bir dille anlatmak gerekirse {topic}, hayatımızın içinde sessiz ama etkili bir yer tutuyor.",
        "Şunu da ekleyelim: {topic} hakkında doğru bilgi sahibi olmak, kararlarımızı da doğrudan etkiliyor.",
        "Yol haritamız basit: önce {topic} nedir, ardından neden önemli, en sonda bizi neler bekliyor.",
        "Bugün {topic} konusunu baştan sona, hiç karmaşıklaştırmadan birlikte inceleyeceğiz.",
        "Aklınızdaki sorulara yanıt verebilmek için {topic} en çok konuşulan başlıklarından başladık.",
        "Unutulmaması gereken bir nokta daha var: {topic} herkesin ilgisini çeken, ortak bir merak konusu.",
        "{topic} üzerine düşünürken çoğu zaman görmezden geldiğimiz basit ama önemli ayrıntılar karşımıza çıkıyor.",
    ],
    "motivasyonel": [
        "{topic} konusunda ilk adım, merak etmek ve küçük de olsa harekete geçmektir.",
        "Bugün {topic} için ayıracağınız birkaç dakika, yarın karşınıza çıkacak büyük bir farkın başlangıcı olabilir.",
        "Unutmayın: her uzman bir zamanlar yeni başlıyor; {topic} gibi konular küçük ama kararlı adımlarla öğrenilir.",
        "{topic} hedefinizi gözünüzde canlandırın; inandığınız sürece ilk adım her zaman en zor ama en değerli olandır.",
        "İlerleme bazen yavaş olabilir ama {topic} yolculuğunda pes etmediğiniz her gün sizi bir adım öne taşır.",
        "Kendinize inanın: {topic} gibi kapsamlı bir konu bile, düzenli merak ve sabırla aşılır.",
        "Her büyük sonuç küçük bir başlangıçla olur; {topic} için bugün attığınız adım yarının temelini atar.",
        "{topic} konusunda olduğunuz yeri değil, ne kadar yol aldığınızı görün; gelişim ancak böyle görünür olur.",
        "Motivasyonunuzu canlı tutun: {topic} hakkında her yeni bilgi, hedefinize biraz daha yaklaşmanızı sağlar.",
        "Korkmayın; {topic} alanındaki en başarılı isimler de günün birinde ilk adımı attı.",
        "{topic} için gösterdiğiniz sabır, ileride en çok gurur duyacağınız hikâyeniz olacak.",
        "Hedefinize her yaklaştığınızda {topic} yolculuğunuzun ne kadar kısalacağını unutmayın.",
    ],
    "hikaye": [
        "Hikâyemiz bir soruyla başlar: {topic} hakkında bilinmeyen ne var?",
        "Bir sabah {topic} üzerine düşünürken aklına hiç düşünmediği bir fikir geldi ve her şey o gün başladı.",
        "İlk başta küçük bir meraktı; zamanla {topic} onun en tutkulu uğraşı hâline geldi.",
        "Yol boyunca zorluklar çıktı ama {topic} konusundaki merakı vazgeçmesine izin vermedi.",
        "Öğrendikçe {topic} hakkında daha çok şey öğrenmek istedi; her cevap yeni bir soru doğurdu.",
        "Ve böylece {topic} üzerine kurduğu hayalleri tek tek gerçekleştirmeye başladı.",
        "Masalın sonunda şunu anladık: {topic} aslında hiç bitmeyen bir keşif yolculuğu.",
        "O gün bu gün {topic} konusunda anlatılacak daha çok hikâye var; sıradaki bölümde yeniden buluşmak üzere.",
        "Kahramanımız bir şeyi öğrendi: {topic} ne kadar bilinirse bilinsin, merak hep bir sonraki kapıyı açıyor.",
        "Gece yarısı bile {topic} düşüncesinden uzaklaşamadı; hayalleri onu sabaha kadar yolculuğa çıkardı.",
        "Yıllar sonra geriye dönüp baktığında {topic} ile başlayan bu yolun, hayatını tamamen değiştirdiğini gördü.",
        "Ve o küçük merak, bir gün herkese ulaşan büyük bir hikâyeye dönüştü.",
    ],
    "enerjik": [
        "Dikkat: {topic} içindeki en merak edilen başlıkları kaçırmadan sırayla açıyoruz!",
        "Bir sonraki durak: {topic}. Yolculuğumuz hız kesmeden devam ediyor!",
        "Kısa ve net: {topic} dersek, akla ilk gelen şey detayların zenginliği olur. Devam!",
        "Nefes bile almadan: {topic} ve üzerine konuşulacaklar dolu dolu geliyor!",
        "Dur yok! {topic} konusunu parçalara ayırıp hızlıca üzerinden geçiyoruz.",
        "Hazırsanız {topic} turumuz başlıyor; gerisi kendiliğinden gelecek!",
        "Motorsuz motor: {topic} konusu açıldı mı, durmak imkânsız. Hadi, devam!",
        "Sıradaki konu güçlü: {topic}! Vakti iyi değerlendirelim, detaylara dalalım.",
        "Yavaşlamak yok: {topic} hakkında bilmeniz gereken her şeyi hızlı hızlı sıralıyoruz!",
        "Enerjiyi yükseltin: {topic} ile ilgili en çarpıcı noktalar şimdi geliyor!",
        "Pratik ve net: {topic} konusunu merak eden herkes için kısa bir tur hazırladık!",
        "Arka planda müzik hazır, konu net: {topic}! Hemen başlayalım!",
        "Tek tek değil, hep birlikte: {topic} dünyasına hızlı bir giriş yapıyoruz!",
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
        "Masalımızın sonuna geldik. {topic} yolculuğunda yeni hikâyelerde görüşmek üzere!",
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

# Son402 (limit) hatasının zamanı —10 dk soğukluk için
_text_fail_at = 0.0

# Wikipedia önbelleği (aynı konu tekrar sorulmasın diye)
_wiki_cache: dict[str, str | None] = {}

# Wikipedia robot politikası iletişim bilgisi içeren UA ister (403 önlemi)
_WIKI_UA = {
    "User-Agent": "UmutAIVideo/1.0 (https://github.com/cumutmirza-wq/"
                  "umut-ai-video; umutmirza@gmail.com)",
    "Accept": "application/json",
}


def _wikipedia(topic: str, max_chars: int = 5000) -> str | None:
    """Türkçe Wikipedia'dan konuyla ilgili gerçek bilgi metni çeker.

    Anahtar gerektirmez, ücretsiz ve açıktır. Sonuç önbelleğe alınır.
    """
    key = (topic or "").strip().lower()
    if not key:
        return None
    if key in _wiki_cache:
        return _wiki_cache[key]
    try:
        import httpx

        # Önce doğru makale başlığını ara
        r = httpx.get(
            "https://tr.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": topic,
                    "format": "json", "srlimit": 1, "utf8": 1},
            headers=_WIKI_UA, timeout=20,
        )
        hits = (r.json().get("query", {}).get("search") or [])
        if not hits:
            _wiki_cache[key] = None
            return None
        title = hits[0]["title"]

        # Makale özetini (düz metin) al
        r2 = httpx.get(
            "https://tr.wikipedia.org/w/api.php",
            params={"action": "query", "prop": "extracts", "explaintext": 1,
                    "exsectionformat": "plain", "titles": title,
                    "format": "json", "redirects": 1},
            headers=_WIKI_UA, timeout=20,
        )
        pages = r2.json().get("query", {}).get("pages") or {}
        text = next(iter(pages.values())).get("extract", "") if pages else ""
        # Bölüm başlıklarını ("== Tarih ==") temizle
        text = re.sub(r"^\s*=+[^=\n]+=+\s*$", "", text, flags=re.M)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        # Giriş paragrafı + ilk birkaç bölüm yeterli
        text = text[:max_chars].strip()
        out = text if len(text.split()) >= 30 else None
        _wiki_cache[key] = out
        if out:
            print(f"[ANLATIM] Wikipedia bilgisi alındı: {title} "
                  f"({len(out.split())} kelime)", flush=True)
        return out
    except Exception:
        _wiki_cache[key] = None
        return None


def _wiki_paragraphs(facts: str, target_words: int) -> list[str]:
    """Wikipedia metnini cümle bütünlüğü bozulmadan paragraflara böler."""
    # Cümlelere böl, tek kelimelik artıkları at
    plain = " ".join(facts.split())
    sents = re.split(r"(?<=[.!?…])\s+", plain)
    sents = [s.strip() for s in sents if len(s.split()) >= 5]
    if not sents:
        return []
    # Cümleleri ~35 kelimelik paragraflara grupla
    paras: list[str] = []
    buf: list[str] = []
    for s in sents:
        buf.append(s)
        if sum(len(x.split()) for x in buf) >= 35:
            paras.append(" ".join(buf))
            buf = []
    if buf:
        paras.append(" ".join(buf))
    # Hedef uzunluğa sığdır (fazlaysa sondan kırp — cümleler bütün kalır)
    limit = int(target_words * 1.3)
    out: list[str] = []
    total = 0
    for p in paras:
        if total + len(p.split()) > limit and out:
            break
        out.append(p)
        total += len(p.split())
    return out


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


def _fix_caps(paras: list[str], topic: str) -> list[str]:
    """Cümle başında geçen konunun ilk harfini büyütür (küçük yazılmışsa)."""
    if not topic:
        return paras
    try:
        pat = re.compile(rf"(^|[.!?…:;]\s+)({re.escape(topic)})",
                         re.IGNORECASE)
    except re.error:
        return paras

    def repl(m: re.Match) -> str:
        frag = m.group(2)
        return m.group(1) + frag[0].upper() + frag[1:]

    return [pat.sub(repl, p) for p in paras]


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
                      keywords: list[str], facts: str = "") -> list[str] | None:
    """Ücretsiz, anahtarsız metin servisi ile anlatım üretir.

    Aynı sağlayıcıdan görsel üretimi de kullandığımız (Pollinations) ücretsiz
    uç nokta metin de üretir; anahtar gerekmez.
    """
    try:
        import httpx

        # Soğukluk: sınır dolduysa10 dakika boyunca tekrar deneme —
        # böylece her üretimde uzun bekleme yaşanmaz
        if time.time() - _text_fail_at < 600:
            return None
        # Render (bulut) ortak IP'si sürekli limit dolu olduğu için orada
        # beklemeden tek deneme yapılır; yerelde bekleyerek denenir
        import os
        is_cloud = bool(os.environ.get("RENDER"))

        tone_desc = {
            "bilgilendirici": "bilgilendirici, açık ve akıcı",
            "motivasyonel": "motivasyonel, ilham verici",
            "hikaye": "hikâye anlatımında, sürükleyici",
            "enerjik": "enerjik, hızlı ve dinamik",
        }.get(tone, "bilgilendirici")
        kw_line = (f"Bu kelimeleri metinde doğal biçimde geçir: "
                   f"{', '.join(keywords[:6])}.\n" if keywords else "")
        # Wikipedia'dan çekilen gerçek bilgi varsa onu kaynak olarak ver
        fact_line = ""
        if facts:
            fact_line = ("Aşağıdaki Wikipedia bilgilerini kaynak olarak kullan, "
                         "yalnızca buradaki gerçekleri yaz:\n"
                         f"{facts[:2600]}\n\n")
        prompt = (
            f"Konu: {topic}\n"
            + fact_line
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
            max_attempts = 1 if is_cloud else 3
            for attempt in range(max_attempts):
                r = httpx.post("https://text.pollinations.ai/", json=p,
                               timeout=90,
                               headers={"User-Agent": "UmutAIVideo/1.0"})
                print(f"[ANLATIM] metin servisi: durum {r.status_code} "
                      f"(deneme {attempt + 1}/{max_attempts})", flush=True)
                if r.status_code == 402:
                    if attempt < max_attempts - 1 and not is_cloud:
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
                    globals()["_text_fail_at"] = time.time()
                    return None
                if r.status_code != 200:
                    return None
                break
            else:
                globals()["_text_fail_at"] = time.time()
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


def _try_ollama(topic: str, target_words: int, tone: str, keywords: list[str],
                facts: str = "") -> list[str] | None:
    """Yerel Ollama LLM ile anlatım üretir; bulunamazsa None döner."""
    try:
        from .env import ollama_status
        status = ollama_status()
        if not status["available"]:
            return None
        import httpx

        fact_line = (f"Aşağıdaki Wikipedia bilgilerini kaynak olarak kullan:\n"
                     f"{facts[:2600]}\n\n") if facts else ""
        prompt = (
            "Sen profesyonel bir Türkçe video senaristisin. "
            f"Aşağıdaki konuda yaklaşık {target_words} kelimelik, {tone} tonda bir video anlatımı yaz.\n"
            f"Konu: {topic}\n"
            + fact_line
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
    explicit_kw = bool(kw_list)  # kullanıcı gerçekten anahtar kelime verdi mi?
    if not kw_list:
        kw_list = _keywords_from_topic(topic)

    target_words = int(seconds * 2.15)  # Türkçe seslendirmede ~2.15 kelime/sn

    # 0) Wikipedia'dan gerçek bilgi çek (ücretsiz, anahtarsız) —
    #    hem yapay zekâya kaynak olur hem de şablon yerine gerçek bilgi verir
    facts = _wikipedia(topic)

    # 1) Ücretsiz çevrimiçi anlatım (anahtarsız) — en doğal sonuç
    if allow_ollama:
        paras = _try_pollinations(topic, target_words, tone, kw_list, facts)
        if paras:
            paras = _fix_caps(_fit_length(paras, target_words), topic)
            text = "\n\n".join(paras)
            return {"text": text, "paragraphs": paras, "generator": "ai",
                    "words": sum(len(p.split()) for p in paras)}

    # 2) Yerel Ollama (kuruluysa)
    if allow_ollama:
        paras = _try_ollama(topic, target_words, tone, kw_list, facts)
        if paras:
            paras = _fix_caps(_fit_length(paras, target_words), topic)
            text = "\n\n".join(paras)
            return {"text": text, "paragraphs": paras, "generator": "ollama",
                    "words": sum(len(p.split()) for p in paras)}

    rng = random.Random(f"{topic}|{tone}|{seconds}")

    # 3) Wikipedia gerçek bilgisi varsa: giriş/gelişme kendi cümlelerimiz,
    #    gelişme paragrafları Wikipedia'nın gerçek bilgileri
    if facts:
        wiki_body = _wiki_paragraphs(facts, target_words)
        if len(wiki_body) >= 2:
            paragraphs = [rng.choice(INTRO[tone]).format(topic=topic)]
            paragraphs += wiki_body
            paragraphs.append(_fix_caps([rng.choice(OUTRO[tone]).format(
                topic=topic, kw=kw_list[-1])], topic)[0])
            paragraphs = _fix_caps(paragraphs, topic)
            text = "\n\n".join(paragraphs)
            return {"text": text, "paragraphs": paragraphs,
                    "generator": "wikipedia",
                    "words": sum(len(p.split()) for p in paragraphs)}

    # 4) Şablonlar (çevrimdışı son çare): cümleler sırayla, tekrarsız kullanılır
    rng = random.Random(f"{topic}|{tone}|{seconds}")
    intros = INTRO[tone]
    # Anahtar kelime verildiyse {kw} içeren, verilmediyse yalnızca {topic}
    # içeren cümleler kullanılır (anlamsız tekrarlar önlenir)
    bodies = KW_BODIES if explicit_kw else BODY_NO_KW[tone]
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
        para = template.format(topic=topic, kw=kw, de=_da_de(kw))
        if para in paragraphs[-2:]:
            continue
        paragraphs.append(para)

    # Cümle başındaki konu ve anahtar kelimelerin ilk harfi büyütülür
    paragraphs = _fix_caps(paragraphs, topic)
    if explicit_kw:
        for term in kw_list:
            paragraphs = _fix_caps(paragraphs, term)
    paragraphs.append(_fix_caps([rng.choice(outros).format(topic=topic,
                                                            kw=kw_list[-1])],
                                topic)[0])

    # Çok kısa konularda giriş tekrarını engelle
    text = "\n\n".join(paragraphs)
    return {"text": text, "paragraphs": paragraphs, "generator": "sablon",
            "words": sum(len(p.split()) for p in paragraphs)}
