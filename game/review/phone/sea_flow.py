"""솟는 물의 번쩍임을 잰다 (#75, Claude가 정한 결정).

원해의 물결은 무늬가 빠르게 나아간다. 이웃한 장을 그대로 견주면 나아가는 물결까지 번쩍임으로 센다(발밑에서 22~24%).
그래서 두 장 사이의 흐름(DIS optical flow)을 찾아 앞 장을 그만큼 옮긴 뒤, 그래도 밝기가 0.04 넘게 다른 화소만 센다.

쓰는 법: python3 sea_flow.py <sea.sh의 출력 폴더>      (opencv-python-headless가 있어야 한다)
"""
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

BANDS = ((.33, .37, "먼 물"), (.37, .45, "가운데"), (.45, .65, "가까운 물"), (.65, 1., "발밑"))


def pair(names):
    p, q = [cv2.resize(cv2.imread(x, 0), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA) for x in names]
    f = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(q, p, None)
    h, w = p.shape
    x, y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    moved = cv2.remap(p, x + f[..., 0], y + f[..., 1], cv2.INTER_LINEAR)
    q = q.astype(np.float32)
    return np.abs(q - moved) / 255, np.abs(q - p) / 255, np.hypot(f[..., 0], f[..., 1]) * 2


def main():
    for d in sorted(glob.glob(sys.argv[1] + "/*/")):
        names = sorted(glob.glob(d + "s*.png"))
        with ProcessPoolExecutor(4) as ex:
            left, plain, step = [np.stack(x) for x in zip(*ex.map(pair, list(zip(names[:-1], names[1:]))))]
        h, w = left.shape[1:]
        side = np.ones(w, bool)
        side[int(w * .30):int(w * .70)] = False  # 배와 노
        out = []
        for a, b, nm in BANDS:
            c = lambda z: z[:, int(h * a):int(h * b)][:, :, side]
            out.append("%s %.2f%% → %.2f%% (%.1f화소)" % (nm, 100 * (c(plain) > .04).mean(), 100 * (c(left) > .04).mean(), np.median(c(step))))
        print("%-6s 그대로 → 움직임을 맞춘 뒤 (한 장에 움직인 거리): %s" % (os.path.basename(d[:-1]), " | ".join(out)))


if __name__ == "__main__":
    main()
