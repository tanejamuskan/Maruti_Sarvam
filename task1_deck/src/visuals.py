"""Small raster visuals (Harvey balls) drawn with PIL, cached as PNGs."""
import os

from PIL import Image, ImageDraw
from pptx.util import Inches

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "out", "img")


def harvey(level, color=(0x06, 0x1E, 0x79)):
    """level in quarters: 0 to 4."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"harvey_{level}.png")
    if not os.path.exists(path):
        n = 300
        im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pad = 12
        box = [pad, pad, n - pad, n - pad]
        d.ellipse(box, fill=(255, 255, 255, 255), outline=color, width=14)
        if level:
            d.pieslice(box, start=-90, end=-90 + 90 * level, fill=color)
            d.ellipse(box, outline=color, width=14)
        im.save(path)
    return path


def add_harvey(slide, level, x, y, size=0.26):
    return slide.shapes.add_picture(harvey(level), Inches(x), Inches(y), Inches(size), Inches(size))
