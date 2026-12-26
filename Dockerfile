# Umut AI Video — bulut sürümü (Hugging Face Spaces / Render.com)
# Ücretsiz katmanda CPU ile kodlama yapar: h264_qsv bulunamazsa libx264'e düşer.
FROM python:3.12-slim

# ffmpeg + Türkçe karakterleri doğru gösteren fontlar
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces konteynerini uid 1000 ile çalıştırır — yetki sorunu olmasın
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user
# pip --user kurulumu .local/bin içine yapar; çalıştırılabilirler PATH'te olmalı
ENV PATH=/home/user/.local/bin:$PATH
WORKDIR $HOME/app

COPY --chown=user requirements-cloud.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements-cloud.txt

COPY --chown=user app ./app

ENV PYTHONUNBUFFERED=1
# glibc bellek havuzlarını sınırla — 512 MB RAM'de taşmayı önler
ENV MALLOC_ARENA_MAX=2
# Bulut güvenli modu: düşük bellekli x264 + tek iş parçacığı + küçük ara boyut.
# Yoksa ffmpeg tek başına 466 MB'a çıkıp instance'ı öldürüyordu (52-58% takılma).
ENV UMUT_SAFE_MEMORY=1
EXPOSE 7860
# HF Spaces 7860, Render PORT değişkenini kullanır
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --log-level info
