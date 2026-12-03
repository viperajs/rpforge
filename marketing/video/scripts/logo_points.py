"""Points on the anvil mark (public/brand/logo-mark.png) for the reveal: the
sparks fly to these and become the logo. Writes src/data/logo-points.json as
[x, y] in the mark's own 0..1 box (2:1), every point inside the drawing."""
import json
import random
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
im = Image.open(HERE / "public" / "brand" / "logo-mark.png").convert("RGBA")
w, h = im.size
rng = random.Random(7)
inside = [(x, y) for y in range(0, h, 3) for x in range(0, w, 3) if im.getpixel((x, y))[3] > 200]
rng.shuffle(inside)
points = [[round((x + rng.random() * 2) / w, 4), round((y + rng.random() * 2) / h, 4)] for x, y in inside[:460]]
(HERE / "src" / "data" / "logo-points.json").write_text(json.dumps(points) + "\n", encoding="utf-8")
print(len(inside), "inside,", len(points), "kept")
