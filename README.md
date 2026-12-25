# 🎬 Umut AI Video

**Türkçe video üretim stüdyosu** — metinden ve fotoğraflardan, Türkçe anlatımlı MP4
videolar oluşturan modern, mobil uyumlu bir masaüstü/web uygulaması.

> Tüm araçlar **ücretsiz ve açık kaynaklıdır**. Ücretli API anahtarı, abonelik veya
> bulut bağımlılığı **gerektirmez**. Videolarınız yalnızca kendi bilgisayarınızda üretilir.

---

## ✨ Özellikler

| Özellik | Durum |
|---|---|
| 📝 Metinden video oluşturma | ✅ |
| 🖼️ Fotoğraflardan video oluşturma (sıralı, sürükle-bıraklı) | ✅ |
| 🔍 Konuya uygun fotoğrafı internetten bulma (Wikipedia · Wikimedia Commons · Openverse) | ✅ |
| 🧠 Türkçe yapay zekâ anlatım metni hazırlama (yerel Ollama varsa; yoksa Türkçe şablon motoru) | ✅ |
| 🎙️ Türkçe seslendirme (Piper yerel · Edge TTS · Windows seslendirme) | ✅ |
| 🎵 Fotoğraf + anlatım + müziği birleştirme (Ken Burns hareketi, geçişler) | ✅ |
| 📐 16:9 · 9:16 · 1:1 formatları | ✅ |
| 🖥️ 720p ve 1080p çıktı | ✅ |
| ⏱️ 10 dakikaya kadar video | ✅ |
| 💾 MP4 dışa aktarma (H.264 + AAC, hızlı oynatma etiketli) | ✅ |
| 📱 Modern, Türkçe, mobil uyumlu arayüz | ✅ |
| ⚡ Intel GPU donanım hızlandırma (QSV) | ✅ |

Ek olarak: üretilen metni düzenleme, görsel seçimi, kendi müziğini yükleme,
üretilen telifsiz arka plan müziği, ses/hız kontrolü, üretim günlüğü ve
video arşivi (indir/sil).

---

## 🖥️ Intel Arc B570 uyumluluk araştırması

Araştırma, Intel'in resmî veri sayfası (ARK), Wikipedia ve bu bilgisayardaki
**gerçek donanım testleri** ile doğrulandı.

### Donanım özellikleri (Intel ARK, SKU 241676)

| Özellik | Değer |
|---|---|
| Mimari | Xe2 (Battlemage), 18 Xe çekirdeği, 144 XMX motoru |
| Yapay zekâ performansı | 203 TOPS (INT8) |
| Bellek | 10 GB GDDR6, 160 bit, 380 GB/s |
| **Donanım kodlama** | **H.264 ✓ · H.265/HEVC ✓ · AV1 ✓ (encode + decode)** |
| Desteklenen teknolojiler | OpenVINO ✓ · Intel IPEX (PyTorch) ✓ · oneAPI ✓ · XeSS ✓ |
| Arayüzler | Vulkan 1.3 · OpenCL 3.0 · DirectX 12 Ultimate |

*Kaynak: intel.com/products/sku/241676 (Intel ARK — Arc B570 Graphics Specifications),
Intel Arc – Wikipedia (Battlemage masaüstü tablosu).*

### Bu uygulamada doğrulanan testler (bu makinede)

```
GPU:               Intel(R) Arc(TM) B570 Graphics
ffmpeg QSV testi:  h264_qsv ✓   hevc_qsv ✓   av1_qsv ✓
Video üretimi:     Intel QSV (donanım) ile kodlandı → 1280x720 H.264 + AAC
```

- **Video kodlama:** Uygulama, kurulu ffmpeg'in `h264_qsv` kodlayıcısını otomatik
  algılar ve Arc B570 üzerinde **donanım hızlandırmasıyla** kodlar. QSV çalışmazsa
  sessizce `libx264` (yazılım) kodlayıcısına düşer — üretim hiçbir zaman durmaz.
  Kodlayıcıyı Video Ayarları ekranından siz de seçebilirsiniz.
- **Yapay zekâ metin üretimi:** Arc B570'in XMX motorları OpenVINO/IPEX ile
  kullanılabilir. Bu uygulama metin üretimini yerel bir LLM'e bırakır: **Ollama**
  kurulu ve çalışıyorsa (llama.cpp SYCL/OpenVINO destekli modeller Arc ile çalışır)
  metinler onunla üretilir; kurulu değilse yerleşik Türkçe şablon motoru devreye
  girer. Her iki yol da ücretsizdir.
- **Seslendirme:** Piper (ONNX modeli, CPU'da çalışır) Arc'a bağlı olsa da
  zorunlu değildir; tamamen yereldir.
- **Sistem gereksinimleri:** Arc B570 için güncel **Intel Arc Graphics sürücüsü**
  (Windows) kurulmuş olmalıdır. Linux'ta `xe` sürücüsü + oneVPL gerekir.

---

## 📦 Kurulum

### Gereksinimler

- **Python 3.10+** (3.12 test edildi)
- **ffmpeg** (QSV destekli sürüm önerilir — Windows'ta `winget install Gyan.FFmpeg`
  QSV/oneVPL içerir)
- İnternet bağlantısı (görsel arama ve isteğe bağlı Edge TTS için; Piper çevrimdışı çalışır)

### Windows (önerilen — çift tıklama)

1. Python'u kurun: <https://www.python.org/downloads/> (kurulumda *“Add Python to PATH”* işaretli olsun)
2. ffmpeg kurun (PowerShell):
   ```powershell
   winget install Gyan.FFmpeg
   ```
   > ffmpeg'i elle kurduysanız `ffmpeg.exe` dosyasının bulunduğu klasörün PATH'te
   > olduğundan emin olun (Kurulum kontrolü bunu doğrular).
3. **`kurulum.bat`** dosyasına çift tıklayın — sanal ortamı kurar, bağımlılıkları
   yükler ve ~63 MB boyutundaki **Türkçe Piper ses modelini** indirir.
4. **`baslat.bat`** dosyasına çift tıklayın — uygulama
   **http://127.0.0.1:8420** adresinde açılır.

### macOS / Linux (terminal)

```bash
cd umut-ai-video
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.setup_voice        # Türkçe ses modelini indirir
python -m uvicorn app.main:app --host 127.0.0.1 --port 8420
# tarayıcıda: http://127.0.0.1:8420
```

ffmpeg yoksa: macOS `brew install ffmpeg` · Debian/Ubuntu `sudo apt install ffmpeg`.

---

## 🚀 Kullanım

> **Otomatik mod:** Konuyu yazmanız yeterli — anlatım metni, konuya uygun
> görseller ve arka plan müziği uygulama tarafından kendiliğinden hazırlanır.
> Hiçbir adımı elle yapmak zorunda değilsiniz; her şeyi düzenleyebilirsiniz.

### Metinden Video
1. **Konu** yazın (örn. *“Van Gölü'nün oluşumu”*).
   - Görseller **yazdığınız anda otomatik** bulunur ve seçilir (Wikipedia ·
     Wikimedia Commons · Openverse). Beğenmediğiniz görselleri seçimden
     çıkarabilir, “🔍 İnternette Görsel Ara” ile yenileyebilir veya kendi
     fotoğrafınızı yükleyebilirsiniz (yüklenen fotoğraflar önceliklidir).
   - *“✨ Anlatım Metnini Oluştur”* ile Türkçe anlatımı ürettirin —
     istediğiniz gibi düzenleyin. Metni hiç elle yazmayacaksanız bunu da
     atlayabilirsiniz; iş başlatıldığında metin kendiliğinden üretilir.
2. Format (16:9 / 9:16 / 1:1), çözünürlük (720p / 1080p), ses, hız ve müziği seçin.
3. **“Videoyu Oluştur”** — ilerlemeyi ve günlüğü canlı izleyin, sonra MP4'ü indirin.

### Fotoğraflardan Video
1. İsterseniz fotoğrafları sürükleyip bırakın (**↑ ↓** ile sıralayın).
   **Fotoğraf eklemezseniz de olur:** konuyu yazın, görselleri uygulama
   internette kendisi bulsun.
2. İsterseniz anlatım metni ekleyin (boş bırakırsanız sadece müzikli slayt gösterisi olur).
3. Ayarları seçip oluşturun.

### Videolarım
Üretilen tüm videolar burada listelenir; izleyebilir, indirebilir, silebilirsiniz.

---

## 🧩 Kullanılan araçlar (hepsi ücretsiz / açık kaynak)

| Görev | Araç | Lisans |
|---|---|---|
| Arka uç | Python · FastAPI · Uvicorn | MIT |
| Video birleştirme | **ffmpeg** (zoompan, concat, amix) | GPL |
| Donanım kodlama | **Intel QSV / oneVPL** (`h264_qsv`) | — |
| Türkçe seslendirme | **Piper** (`tr_TR-dfki-medium`) | MIT |
| Yedek seslendirme | Edge TTS (ücretsiz, anahtarsız) · Windows SAPI | — |
| Görsel arama | **Wikipedia** · **Wikimedia Commons** · **Openverse** (CC) | API'si ücretsiz |
| Arka plan müziği | Yerel sentezleyici (NumPy) — telifsiz, dosya üretilir | — |
| İsteğe bağlı LLM | **Ollama** (yerel metin üretimi) | MIT |
| Arayüz | El yazımı HTML/CSS/JS (Türkçe, duyarlı) | — |

---

## ❓ Sık sorulanlar

**Seslendirme çalışmıyor / “Seslendirme başarısız” hatası**
Kurulum sırasında `python -m app.setup_voice` çalıştırıldı mı? Piper modeli
`data/voices/` altında olmalı. Model yoksa uygulama otomatik olarak Edge TTS'e
(ücretsiz, internet gerekir), o da yoksa Windows seslendirmesine düşer.

**Görsel bulunamadı**
İnternet bağlantısını kontrol edin. Kaynaklar anahtarsızdır; Wikimedia geçici
olarak “meşgul” yanıt verebilir — birkaç saniye sonra tekrar deneyin. Ayrıca
arama sonucu çıkmazsa kendi fotoğraflarınızı yükleyebilirsiniz.

**Ollama ile daha iyi metin üretimi**
<https://ollama.com> adresinden Ollama'yı kurun ve bir model indirin
(`ollama pull llama3.2`). Uygulama sunucuyu otomatik algılar; arayüzde
“Yerel LLM” çipi görünür.

**Arc B570'im kullanılıyor mu?**
Üst çipte “⚡ Intel QSV hazır” görmelisiniz. Kodlayıcı seçimini
*Video Ayarları → Kodlayıcı* bölümünden “Intel GPU hızlandırma (QSV)” yapabilirsiniz.

**Videolar nerede saklanıyor?**
`outputs/` klasörü; geçici dosyalar `work/` altında.

**Ücretli API anahtarı gerekiyor mu?**
Hayır. Hiçbir özellik için ödeme, anahtar veya abonelik gerekmez.

---

## 🗂️ Proje yapısı

```
umut-ai-video/
├── kurulum.bat            # Windows kurulum (venv + bağımlılık + ses modeli)
├── baslat.bat             # Windows başlat
├── requirements.txt
├── app/
│   ├── main.py            # FastAPI uçları
│   ├── jobs.py            # arka plan iş yöneticisi
│   ├── setup_voice.py     # Türkçe ses modeli indirici
│   ├── services/
│   │   ├── assembler.py   # ffmpeg birleştirme + QSV/libx264 kodlama
│   │   ├── tts.py         # Piper / Edge / SAPI seslendirme
│   │   ├── narration.py   # Türkçe anlatım üretimi (şablon + Ollama)
│   │   ├── images.py      # Wikipedia / Commons / Openverse görsel arama
│   │   ├── music.py       # telifsiz arka plan müziği sentezi
│   │   └── env.py         # ffmpeg, QSV, GPU, sistem durumu
│   └── static/            # arayüz (index.html, style.css, app.js)
├── data/voices/           # Türkçe Piper ses modeli
├── outputs/               # üretilen MP4'ler
└── work/                  # geçici dosyalar, önizlemeler
```

---

## 📄 API özeti

| Uç | Açıklama |
|---|---|
| `GET /api/status` | ffmpeg · QSV · GPU · TTS · Ollama durumu |
| `POST /api/narration` | Türkçe anlatım metni üretir |
| `POST /api/images/search` | Konuya uygun görselleri bulur |
| `POST /api/jobs` | Video üretim işini başlatır (multipart) |
| `GET /api/jobs/{id}` | İlerleme + günlük |
| `GET /api/jobs/{id}/download` | MP4 indirme |
| `GET /api/outputs` · `DELETE /api/outputs/{ad}` | Video arşivi |

---

*Lisans: Bu uygulamanın kodu özgür yazılımdır. Üretilen videolarda kullanılan
görsellerin lisansları kaynak sayfalarında belirtilmiştir (CC BY-SA vb.);
ticari kullanımda atıf gerekliliğini görsel listesindeki lisans etiketinden
kontrol edebilirsiniz.*
