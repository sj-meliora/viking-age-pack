"""게임의 피요르드와 실제 피요르드를 같은 빛의 지형 음영도로 나란히 그린다 (4.6 km 네모).
사용: python3 pipeline/terrain/glacial/hillshade.py <그림.jpg> <fjord.py의 경로>=<이름> [...]"""
import importlib.util
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from dem_load import mosaic
from planform import lateral
FONT = ImageFont.truetype("/usr/share/fonts/opentype/unifont/unifont.otf", 22)

def shade(h, res):
    gy, gx = np.gradient(h, res)
    sh = np.clip(0.55 + (-gx * 0.7 - gy * 0.7) / np.sqrt(1 + gx ** 2 + gy ** 2) * 0.6, 0, 1)
    rgb = np.stack([sh, sh, sh], -1)
    tint = np.clip(h / 1400, 0, 1)[..., None]
    rgb = rgb * (0.75 + 0.25 * np.concatenate([tint, tint * 0.9, tint * 0.7], -1))
    rgb[h <= 0.5] = [0.22, 0.36, 0.58]
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))

def model_grid(path, half=2300, res=10.0):
    spec = importlib.util.spec_from_file_location("fj", path)
    F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)
    xs = np.arange(-half, half, res)
    X, Y = np.meshgrid(xs, -xs)
    return F.heights_far(X, Y), res

def panel(h, res, label, size=480):
    im = shade(h, res).resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, size, 30], fill=(0, 0, 0))
    d.text((8, 4), label, font=FONT, fill=(255, 255, 255))
    return im

if __name__ == "__main__":
    out_path = sys.argv[1]
    models = sys.argv[2:]
    pans = []
    for m in models:
        path, label = m.split("=")
        h, res = model_grid(path)
        lat = lateral(h, res)
        print(label, lat)
        pans.append(panel(h, res, label))
    for name, label in (("geiranger", "실제: 게이랑에르"), ("naeroy", "실제: 네뢰위")):
        h, res = mosaic(name)
        n = int(4600 / res)
        c0 = (h.shape[0] - n) // 2
        pans.append(panel(h[c0:c0 + n, c0:c0 + n], res, label))
    W = 480 * len(pans)
    out = Image.new("RGB", (W, 480 + 30), (255, 255, 255))
    for k, p in enumerate(pans):
        out.paste(p, (k * 480, 0))
    ImageDraw.Draw(out).text((8, 486), "모두 4.6 km 네모, 같은 빛. 파란 곳은 물이다.", font=FONT, fill=(0, 0, 0))
    out.save(out_path, quality=88)
