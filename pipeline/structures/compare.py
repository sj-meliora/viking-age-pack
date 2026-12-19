"""그린 롱하우스와 참고 그림의 색을 재질별로 견준다.

쓰는 법:
    python3 pipeline/structures/compare.py <그림.png> <재질 가림 그림.png> [참고 그림 이름 ...]

- 모델: render.py --mask가 만든 가림 그림으로 판자(빨강), 뗏장(초록), 풀 카드(파랑), 돌(노랑)의 자리를 고르고,
  그 자리의 sRGB 중앙값과 채도를 잰다. 지붕은 뗏장과 풀 카드를 합친 값이다.
- 참고 그림: 아래 REF의 사각형(참고 그림에서 롱하우스를 오린 그림의 좌표)에서 잰다. 사각형은 사람이나 버팀목이
  덜 들어간 곳으로 Claude가 골랐다.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
K = 2720 / 2576  # 참고 그림의 표시 좌표를 원래 좌표로

# 참고 그림에서 롱하우스를 오린 사각형(표시 좌표)과, 그 안에서 잴 곳(오린 그림의 좌표)
REF = {
    "spring": {"crop": (330, 400, 1420, 970),
               "wall": [(110, 330, 230, 470), (350, 200, 440, 290), (780, 300, 835, 440), (1035, 300, 1080, 410)],
               "roof": [(560, 120, 1000, 250)]},
    "autumn": {"crop": (1320, 660, 2360, 1320),
               "wall": [(110, 240, 250, 330), (390, 410, 470, 560), (740, 380, 800, 510), (900, 330, 960, 470)],
               "roof": [(520, 160, 950, 330)]},
}


def stats(px):
    m = np.median(px.reshape(-1, 3), 0)
    sat = (m.max() - m.min()) / max(m.max(), 1e-6)
    return [int(round(v)) for v in m], round(float(sat), 2)


def ref_stats(name):
    r = REF[name]
    im = Image.open(os.path.join(ROOT, "references", f"farm-{name}.jpg")).convert("RGB")
    c = im.crop(tuple(int(v * K) for v in r["crop"]))
    a = np.asarray(c).astype(float)
    out = {}
    for k in ("wall", "roof"):
        px = np.concatenate([a[y0:y1, x0:x1].reshape(-1, 3) for x0, y0, x1, y1 in r[k]])
        out[k] = stats(px)
    return out


def model_stats(img, mask):
    a = np.asarray(Image.open(img).convert("RGB")).astype(float)
    m = np.asarray(Image.open(mask).convert("RGB")).astype(float) / 255
    wood = (m[..., 0] > 0.5) & (m[..., 1] < 0.5) & (m[..., 2] < 0.5)
    turf = (m[..., 1] > 0.5) & (m[..., 0] < 0.5) & (m[..., 2] < 0.5)
    grass = (m[..., 2] > 0.5) & (m[..., 0] < 0.5)
    out = {}
    if wood.any():
        out["wall"] = stats(a[wood])
    if (turf | grass).any():
        out["roof"] = stats(a[turf | grass])
    return out


if __name__ == "__main__":
    img, mask = sys.argv[1], sys.argv[2]
    names = sys.argv[3:] or list(REF)
    res = {"model": model_stats(img, mask)}
    for n in names:
        res[n] = ref_stats(n)
    print(json.dumps(res, ensure_ascii=False))
