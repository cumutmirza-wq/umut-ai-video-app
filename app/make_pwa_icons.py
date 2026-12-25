# PWA ikonları üretir: site/icon-192.png, icon-512.png, apple-touch-icon.png
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SITE = Path(__file__).resolve().parent.parent.parent / "umut-ai-video-site"
SITE.mkdir(parents=True, exist_ok=True)


def make(size: int, maskable: bool = False) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(grad)
    c1, c2 = (109, 94, 252), (34, 211, 238)
    for y in range(size):
        t = y / max(1, size - 1)
        gd.line([(0, y), (size, y)],
                fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)) + (255,))
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    r = 0 if maskable else size // 5
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=255)
    img.paste(grad, (0, 0), mask)

    font = None
    for p in ("C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            font = ImageFont.truetype(p, int(size * (0.42 if maskable else 0.55)))
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    d = ImageDraw.Draw(img)
    bb = d.textbbox((0, 0), "U", font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((size - tw) / 2 - bb[0], (size - th) / 2 - bb[1] - size * 0.02),
           "U", font=font, fill=(255, 255, 255, 255))
    return img


make(192).save(SITE / "icon-192.png")
make(512).save(SITE / "icon-512.png")
make(512, maskable=True).save(SITE / "icon-maskable-512.png")
make(180).save(SITE / "apple-touch-icon.png")
print("ikonlar hazir:", SITE)
