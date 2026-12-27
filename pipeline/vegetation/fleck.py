"""먼 나무의 그림(impostor-color.png)에 잎 한 줌만 한 크기의 명암을 넣는다.

멀리서는 밉맵이 잎마다의 밝기를 섞어서, 갓이 한 색의 매끈한 덩어리로 보인다(독립 평가자 둘이 "납작한 덩어리"라고 했다, #28).
셰이더에서 칸마다 밝기를 달리하면 벽돌 무늬가 보이고 화소마다 셈이 는다. 그래서 그림에 미리 넣는다. 게임이 하는 일은 늘지 않는다.
흰 줄기와 붉은 줄기, 투명한 곳은 그대로 둔다. 같은 그림에 두 번 넣지 않게 impostor.json에 적어 둔다.

쓰는 법: python3 pipeline/vegetation/fleck.py [impostor-color.png이 있는 폴더] [--out=다른 폴더]
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

PX = 7.0                                   # 칸의 크기 (텍셀. 38.5텍셀이 1 m이므로 18 cm)
AMP = {"birch": 0.62, "pine": 0.42, "spruce": 0.36}  # 칸마다의 밝기의 차이 (가장 밝은 칸과 가장 어두운 칸)


def cells(h, w, px, seed):
    """들쭉날쭉한 칸(보로노이)마다 0~1의 무작위 값. 네모 칸은 벽돌로 보인다"""
    rng = np.random.default_rng(seed)
    gh, gw = int(h / px) + 3, int(w / px) + 3
    jx, jy, val = rng.random((gh, gw)), rng.random((gh, gw)), rng.random((gh, gw))
    y, x = np.mgrid[0:h, 0:w] / px + 1.0
    iy, ix = y.astype(int), x.astype(int)
    best, out = np.full((h, w), 9e9), np.zeros((h, w))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cy, cx = iy + dy, ix + dx
            d = (cx + jx[cy, cx] - x) ** 2 + (cy + jy[cy, cx] - y) ** 2
            m = d < best
            best[m] = d[m]
            out[m] = val[cy, cx][m]
    return out


def apply(rgb, alpha, meta, seed=11):
    """rgb: 선형 (H, W, 3). 칸마다 종을 보고 명암을 넣어 돌려준다"""
    h, w = alpha.shape
    big, small = cells(h, w, PX * 2.2, seed), cells(h, w, PX, seed + 1)
    n = gaussian_filter(big * 0.4 + small * 0.6, 0.8) - 0.5
    n /= 0.29 * np.hypot(0.4, 0.6) * 3.46  # 고른 분포의 폭으로 맞춘다
    sat = rgb.max(-1) - rgb.min(-1)
    lum = rgb @ np.array([0.3, 0.55, 0.15])

    def ss(a, b, x):
        t = np.clip((x - a) / (b - a), 0, 1)
        return t * t * (3 - 2 * t)
    trunk = np.maximum(ss(0.10, 0.04, sat) * ss(0.22, 0.40, lum), ss(0.015, 0.09, rgb[..., 0] - rgb[..., 1]))
    amp = np.zeros((h, w))
    for c in meta["cells"]:
        x0, y0, x1, y1 = c["uv"]
        amp[round(y0 * h):round(y1 * h), round(x0 * w):round(x1 * w)] = AMP[c["species"]]
    k = np.clip(1.0 + amp * n * 1.0 * (1.0 - trunk), 0.35, 1.8)
    out = rgb * k[..., None]
    warm = np.clip(k - 1.0, 0, 1)[..., None]
    return np.clip(out * (1.0 + warm * np.array([0.25, 0.05, -0.35])), 0, 1)  # 볕을 받은 잎은 조금 누렇다


def main():
    arg = [a for a in sys.argv[1:] if not a.startswith("--")]
    here = arg[0] if arg else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "vegetation")
    out = next((a[6:] for a in sys.argv[1:] if a.startswith("--out=")), here)
    meta = json.load(open(os.path.join(here, "impostor.json")))
    if meta["color"].get("fleck"):
        sys.exit("이 그림에는 이미 잎의 명암이 들어 있다. impostor.py로 다시 구운 뒤에 넣는다.")
    im = np.asarray(Image.open(os.path.join(here, "impostor-color.png")).convert("RGBA")).astype(np.float64) / 255
    s = im[..., :3]
    lin = np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)
    lin = apply(lin, im[..., 3], meta)
    s2 = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    os.makedirs(out, exist_ok=True)
    Image.fromarray(np.concatenate([s2, im[..., 3:]], -1).__mul__(255).round().clip(0, 255).astype(np.uint8), "RGBA").save(
        os.path.join(out, "impostor-color.png"), optimize=True)
    meta["color"]["fleck"] = {"px": PX, "amp": AMP}
    json.dump(meta, open(os.path.join(out, "impostor.json"), "w"), ensure_ascii=False, indent=1)
    print("잎의 명암을 넣음:", os.path.join(out, "impostor-color.png"))


if __name__ == "__main__":
    main()
