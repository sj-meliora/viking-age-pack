#!/usr/bin/env python3
"""입력 그림(앞, 왼쪽, 뒤)에서 사람의 윤곽을 뽑는다.

실행: python3 pipeline/people/measure.py <설정.json> <출력 폴더>

흰 배경의 색을 가장자리에서 2차 면으로 맞추고, 그 면과 다른 화소를 사람으로 본다. 앞모습과 뒷모습은 좌우를 뒤집은 것과
평균을 내서 대칭으로 만든다(사람은 좌우가 같고, 그림의 좌우 차이는 그린 도구의 흔들림이다).
결과: mask-front.png, mask-left.png, mask-back.png (그림과 같은 크기)
"""
import os
import sys

import numpy as np

import conf  # 이 폴더의 conf.py
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))


def silhouette(path, skip, thr=22.0):
    a = np.asarray(Image.open(path).convert("RGB")).astype(float)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    u, v = xx / w, yy / h
    X = np.stack([np.ones_like(u), u, v, u * u, v * v, u * v], -1)
    m = np.zeros((h, w), bool)
    m[:, :w // 19] = m[:, -w // 19:] = m[:h // 29] = True
    if skip:
        m[int(skip[0] * h):int(skip[1] * h)] = False
    d = np.zeros((h, w))
    for c in range(3):
        k = np.linalg.lstsq(X[m][::50], a[..., c][m][::50], rcond=None)[0]
        d = np.maximum(d, np.abs(a[..., c] - X @ k))
    M = nd.binary_fill_holes(nd.binary_closing(d > thr, iterations=3))
    lab, n = nd.label(M)
    M = lab == 1 + np.argmax(nd.sum(M, lab, range(1, n + 1)))
    return nd.binary_opening(M, iterations=2)


def signed(m):
    return nd.distance_transform_edt(m) - nd.distance_transform_edt(~m)


def main():
    cfg = conf.load(sys.argv[1])
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for view, name in cfg["images"].items():
        if view not in ("front", "left", "back"):
            continue
        m = silhouette(os.path.join(ROOT, name), (0.32, 0.44) if view != "left" else None)
        if view != "left":
            s = signed(m)
            m = (s + s[:, ::-1]) / 2 > 0
        Image.fromarray((m * 255).astype("uint8")).save(os.path.join(out, "mask-%s.png" % view))
        ys = np.flatnonzero(m.any(1))
        print(view, "위 %.4f 아래 %.4f (높이의 비율)" % (ys[0] / m.shape[0], ys[-1] / m.shape[0]))


if __name__ == "__main__":
    main()
