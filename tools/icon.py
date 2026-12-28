"""FacetDeck's offset layer mark. Draw in high resolution for small taskbar sizes."""

from pathlib import Path

from PIL import Image, ImageDraw

scale = 4
symbol = Image.new("RGBA", (256 * scale, 256 * scale))
draw = ImageDraw.Draw(symbol)


def box(x, y, w, h):
    return tuple(round(n * scale) for n in (x - w / 2, y - h / 2, x + w / 2, y + h / 2))


# Sections of a tapering, asymmetric sleeve. An off-axis bore follows the curve.
for x, y, w, h, depth, tone, side in [
    (109, 185, 158, 76, 21, "#ef8251", "#bf5738"),
    (125, 132, 192, 88, 22, "#ffab70", "#e47943"),
    (141, 72, 212, 100, 24, "#ffdab1", "#ffa669"),
]:
    for k in range(depth, 0, -1):
        draw.ellipse(box(x, y + k, w, h), side)
    draw.ellipse(box(x, y, w, h), tone)
    if y == 72:
        draw.ellipse(box(x + 15, y - 2, 96, 44), "#8c432d")
        draw.ellipse(box(x + 15, y + 6, 91, 29), "#1d1e23")

symbol = symbol.rotate(22, resample=Image.Resampling.BICUBIC)
symbol = symbol.resize((256, 256), Image.Resampling.LANCZOS)
symbol.save(
    Path(__file__).resolve().parents[1] / "facetdeck" / "assets" / "FacetDeck.ico",
    sizes=[(s, s) for s in [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]],
)
