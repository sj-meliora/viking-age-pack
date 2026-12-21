"""물가로 뛰는 장면(--test=shore-run)의 프레임에서 깜박임을 잰다.

물의 띠와, 같은 높이만큼 수평선 위에 있는 산의 띠에서 화소마다 시간에 따른 2차 차분(가속)을 구한다.
2차 차분이 0.04(밝기 10/255)를 넘는 화소의 비율을 "깜박임"으로 센다. 고르게 움직이는 그림은 2차 차분이 작고,
화소의 경계를 넘나들며 켜졌다 꺼지는 잔무늬는 크다. 주인공이 지나는 가운데 칸은 뺀다.

쓰는 법:
  tools/godot.sh --resolution 1280x576 --fixed-fps 30 -- --test=shore-run --n=60 --out=/tmp/run --quality=high
  python3 tools/flicker.py /tmp/run 60

수평선의 행(기본 199)과 띠의 높이(기본 66)는 1280 × 576에서 처음 카메라(높이각 0.14)의 값이다.
(Claude가 정한 결정, game/README.md)
"""
import json
import sys

import numpy as np
from PIL import Image


def main():
    d = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 72
    hz = int(sys.argv[3]) if len(sys.argv) > 3 else 199
    band = int(sys.argv[4]) if len(sys.argv) > 4 else 66
    fr = np.stack([np.asarray(Image.open(f"{d}/%03d.png" % i).convert("L")).astype(float) / 255 for i in range(n)])
    cols = np.r_[0:520, 760:1280]
    water = fr[:, hz + 3:hz + 3 + band][:, :, cols]
    mount = fr[:, hz - 3 - band:hz - 3][:, :, cols]

    def measure(a):
        d1 = np.abs(np.diff(a, 1, axis=0)).mean()
        d2 = np.abs(np.diff(a, 2, axis=0))
        return d1, d2.mean(), (d2 > 0.04).mean()

    w1, w2, wf = measure(water)
    m1, m2, mf = measure(mount)
    r = {"water_d1": w1, "water_d2": w2, "water_flicker": wf, "mount_d1": m1, "mount_d2": m2, "mount_flicker": mf}
    print(json.dumps({k: round(float(v), 5) for k, v in r.items()}))


if __name__ == "__main__":
    main()
