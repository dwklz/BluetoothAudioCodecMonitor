"""Generate the application icon assets (run once; requires Pillow)."""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
SIZE = 1024


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def make_master() -> Image.Image:
    # Diagonal gradient background
    grad = Image.new("RGB", (SIZE, SIZE))
    pixels = grad.load()
    c0 = (0x2F, 0x6B, 0xFF)
    c1 = (0x25, 0x63, 0xEB)
    c2 = (0x0E, 0xA5, 0xE9)
    for y in range(SIZE):
        for x in range(SIZE):
            t = (x + y) / (2 * (SIZE - 1))
            if t < 0.55:
                k = t / 0.55
                color = tuple(int(lerp(c0[i], c1[i], k)) for i in range(3))
            else:
                k = (t - 0.55) / 0.45
                color = tuple(int(lerp(c1[i], c2[i], k)) for i in range(3))
            pixels[x, y] = color

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((24, 24, SIZE - 24, SIZE - 24), radius=270, fill=255)
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    image.paste(grad, (0, 0), mask)

    # Soft top-left highlight
    highlight = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    hd = ImageDraw.Draw(highlight)
    hd.ellipse((-260, -320, 760, 520), fill=(255, 255, 255, 58))
    highlight = highlight.filter(ImageFilter.GaussianBlur(90))
    clipped = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    clipped.paste(highlight, (0, 0), mask)
    image = Image.alpha_composite(image, clipped)

    # Bluetooth rune
    draw = ImageDraw.Draw(image)
    cx, cy = SIZE * 0.53, SIZE * 0.50
    span = SIZE * 0.56
    scale = span / 24.0
    width = int(SIZE * 0.076)

    def point(x: float, y: float) -> tuple[float, float]:
        return (cx + (x - 12.0) * scale, cy + (y - 12.0) * scale)

    segments = [
        ((12, 2.2), (12, 21.8)),
        ((12, 2.2), (18.4, 7.8)),
        ((18.4, 7.8), (5.6, 18.2)),
        ((12, 21.8), (18.4, 16.2)),
        ((18.4, 16.2), (5.6, 5.8)),
    ]
    for (x1, y1), (x2, y2) in segments:
        p1, p2 = point(x1, y1), point(x2, y2)
        draw.line([p1, p2], fill=(255, 255, 255, 255), width=width)
    radius = width / 2
    for (x, y) in [(12, 2.2), (12, 21.8), (18.4, 7.8), (5.6, 18.2),
                   (18.4, 16.2), (5.6, 5.8)]:
        px, py = point(x, y)
        draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill=(255, 255, 255, 255))
    return image


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    master = make_master()
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(os.path.join(ASSETS, "app.ico"), format="ICO", sizes=sizes)
    print("icon written to", os.path.join(ASSETS, "app.ico"))


if __name__ == "__main__":
    main()
