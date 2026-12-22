#!/usr/bin/env python3
"""그림의 색을 참고 그림과 견준다 (wiki/insights/improvements.md의 1번).

쓰는 법: python3 game/review/color_stats.py 그림 [그림 ...]
  참고 그림(references/farm-*.jpg)을 먼저 재고, 이어서 준 그림을 잰다.

값 (가로 640으로 줄여서 잰다):
  S50, S90  HSV 채도의 중앙값과 90번째 백분위. S90이 크면 진한 쪽의 색이 지나치게 진하다.
  C50, C90  OKLab 색도(×100)의 중앙값과 90번째 백분위
  L50       OKLab 밝기(×100)의 중앙값
한계: 화면 전체를 재므로 하늘과 물이 차지하는 넓이에 따라 값이 달라진다. 비슷한 구도끼리 견준다.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REF = Path(__file__).resolve().parents[2] / "references"
M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
               [0.2119034982, 0.6806995451, 0.1073969566],
               [0.0883024619, 0.2817188376, 0.6299787005]])
M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
               [1.9779984951, -2.4285922050, 0.4505937099],
               [0.0259040371, 0.7827717662, -0.8086757660]])


def stats(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im.resize((640, round(640 * im.height / im.width))), float) / 255
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    lab = np.cbrt(lin @ M1.T) @ M2.T
    c = np.hypot(lab[..., 1], lab[..., 2]) * 100
    s = (a.max(-1) - a.min(-1)) / np.maximum(a.max(-1), 1e-4)
    return (np.median(s), np.percentile(s, 90), np.median(c), np.percentile(c, 90),
            np.median(lab[..., 0]) * 100)


def main():
    print(f"{'그림':<40s}   S50   S90   C50   C90  L50")
    for p in sorted(REF.glob("farm-*.jpg")) + [Path(x) for x in sys.argv[1:]]:
        v = stats(p)
        name = "/".join(p.parts[-2:])
        print(f"{name:<40s}  {v[0]:.2f}  {v[1]:.2f}  {v[2]:4.1f}  {v[3]:4.1f}  {v[4]:3.0f}")


if __name__ == "__main__":
    main()
