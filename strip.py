"""Ngolah foto jadi hitam putih dan nyusun strip photobooth."""
import io
from datetime import datetime

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HALF = (490, 560)      # ukuran satu foto (setengah baris)
BORDER, GAP, FOOTER = 44, 30, 130
MARGIN = 70            # latar di luar kertas
PAPER = (250, 249, 246)
BACKDROP = (226, 224, 220)
INK = (18, 18, 18)


def process_photo(data: bytes) -> bytes:
    """Validasi, crop, lalu kasih efek hitam putih ala photobooth."""
    img = Image.open(io.BytesIO(data), formats=["JPEG"])
    if img.width * img.height > 12_000_000:
        raise ValueError("foto kegedean")
    img = ImageOps.fit(ImageOps.exif_transpose(img).convert("L"), HALF)
    img = ImageOps.autocontrast(img, cutoff=1)

    x = np.asarray(img, dtype=np.float32) / 255
    x = x + 0.12 * np.sin((x - 0.5) * 2 * np.pi) / 2          # kontras
    x += np.random.default_rng().normal(0, 0.03, x.shape)     # grain
    img = Image.fromarray((x.clip(0, 1) * 255).astype(np.uint8))

    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def _font(size: int):
    for name in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _paper_mask(w: int, h: int) -> Image.Image:
    """Bentuk kertas dengan ujung atas dan bawah kayak disobek."""
    rng = np.random.default_rng(7)

    def edge(depth):
        coarse = np.interp(np.arange(w), np.arange(0, w + 40, 40),
                           rng.uniform(0, depth, len(np.arange(0, w + 40, 40))))
        return coarse + rng.uniform(0, 3, w)

    top, bottom = edge(9), h - 1 - edge(20)
    points = list(enumerate(top)) + list(enumerate(bottom))[::-1]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(0.7))


def compose(left: list, right: list, city_a: str = "", city_b: str = "") -> bytes:
    """left/right: masing-masing 4 foto (bytes JPEG). Hasil: strip JPEG."""
    w = BORDER * 2 + HALF[0] * 2
    h = BORDER + HALF[1] * 4 + GAP * 3 + FOOTER
    paper = Image.new("RGB", (w, h), PAPER)
    draw = ImageDraw.Draw(paper)

    for i, pair in enumerate(zip(left, right)):
        y = BORDER + i * (HALF[1] + GAP)
        for side, data in enumerate(pair):
            photo = Image.open(io.BytesIO(data)).convert("RGB")
            paper.paste(photo, (BORDER + side * HALF[0], y))

    base = h - FOOTER // 2 - 8
    cities = "  +  ".join(c.upper() for c in (city_a, city_b) if c)
    date = datetime.now().strftime("%d.%m.%Y")
    date_font = _font(30)
    room = w - BORDER * 2 - draw.textlength(date, font=date_font) - 40
    size = 40
    while size > 16 and draw.textlength(cities, font=_font(size)) > room:
        size -= 2
    # Font cadangan (server tanpa Arial/DejaVu) tipis, jadi ditebelin.
    stroke = 0 if "Bold" in date_font.getname()[1] else 1
    draw.text((BORDER, base), cities, font=_font(size), fill=INK, anchor="lm", stroke_width=stroke)
    draw.text((w - BORDER, base), date, font=date_font, fill=INK, anchor="rm", stroke_width=stroke)

    mask = _paper_mask(w, h)
    canvas = Image.new("RGB", (w + MARGIN * 2, h + MARGIN * 2), BACKDROP)
    shadow = Image.new("L", canvas.size, 0)
    shadow.paste(mask.point(lambda v: v * 0.35), (MARGIN + 4, MARGIN + 12))
    canvas.paste((40, 38, 36), (0, 0), shadow.filter(ImageFilter.GaussianBlur(16)))
    canvas.paste(paper, (MARGIN, MARGIN), mask)

    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=93)
    return out.getvalue()
