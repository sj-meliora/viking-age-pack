"""움직이는 카메라에서 물에 비친 모양이 물결 때문에 얼마나 흔들리는지 잰다 (#27 넷째 판).
같은 카메라로 구운 두 판을 견준다: 시험하는 판과, 물결이 비친 그림을 밀지 않는 판(--wparam=disp_lod1:9,disp_lod2:9).
물의 칸(24화소)마다 두 판의 같은 프레임에서 비친 모양이 어긋난 거리(dx, dy)를 정규 상관으로 구하고, 그 시계열에서 1.5 Hz보다
빠른 몫의 RMS를 낸다. 두 판의 카메라가 같으므로 다가가면서 화면이 바뀌는 몫은 들어가지 않는다.
쓰는 법: sway.py <시험하는 판의 구간 폴더> <기준 판의 구간 폴더> [히트맵.png]
값은 폰 화면(가로 2340)의 화소다."""
import glob
import json
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion, uniform_filter

B, M = 24, 7


def load(d):
    fs = sorted(glob.glob(f"{d}/[0-9][0-9][0-9].png"))
    return np.stack([np.asarray(Image.open(f).convert("L").reduce(2), dtype=np.float32) for f in fs])


def water(d, shape):
    out = np.ones(shape, bool)
    for f in sorted(glob.glob(f"{d}/m[0-9][0-9][0-9].png")):
        m = np.asarray(Image.open(f).convert("RGB").resize(shape[::-1], Image.NEAREST))
        out &= (m[..., 0] < 40) & (m[..., 1] > 215) & (m[..., 2] > 215)
    return binary_erosion(out, iterations=3)


def shift(a, b):
    """b가 a에서 옆과 위아래로 어긋난 거리(칸마다)와 상관의 크기"""
    def stat(x):
        return uniform_filter(x, B)
    ma, va = stat(a), None
    va = stat(a * a) - ma * ma
    cs = np.arange(B // 2 + M, a.shape[0] - B // 2 - M, B), np.arange(B // 2 + M, a.shape[1] - B // 2 - M, B)
    g = np.ix_(*cs)
    c = np.zeros((5, 2 * M + 1, len(cs[0]), len(cs[1])), np.float32)
    for j, sy in enumerate(range(-2, 3)):
        for i, sx in enumerate(range(-M, M + 1)):
            q = np.roll(b, (-sy, -sx), (0, 1))
            mq = stat(q)
            vq = stat(q * q) - mq * mq
            c[j, i] = ((stat(a * q) - ma * mq) / np.sqrt(np.maximum(va, 1e-3) * np.maximum(vq, 1e-3)))[g]
    flat = c.reshape(-1, *c.shape[2:])
    k, pk = flat.argmax(0), flat.max(0)
    j, i = np.unravel_index(k, c.shape[:2])
    y, x = np.indices(k.shape)

    def sub(p, q, r):
        den = p - 2 * q + r
        return np.where(np.abs(den) > 1e-6, 0.5 * (p - r) / np.where(np.abs(den) > 1e-6, den, 1), 0.0)
    ii, jj = np.clip(i, 1, 2 * M - 1), np.clip(j, 1, 3)
    dx = i - M + np.where(i == ii, sub(c[jj, ii - 1, y, x], c[jj, ii, y, x], c[jj, ii + 1, y, x]), 0)
    dy = j - 2 + np.where(j == jj, sub(c[jj - 1, ii, y, x], c[jj, ii, y, x], c[jj + 1, ii, y, x]), 0)
    gx = uniform_filter(np.gradient(a, axis=1) ** 2, B)[g]
    return dx, dy, pk, gx, cs


def fast(D):
    n = len(D)
    t = np.arange(n) - (n - 1) / 2
    D = D - D.mean(0) - t[:, None] * (t @ D / (t @ t))
    w = np.hanning(n)[:, None]
    P = np.abs(np.fft.rfft(D * w, axis=0)) ** 2 / (w ** 2).sum()
    return np.sqrt(2 * P[np.fft.rfftfreq(n, 1 / 30.0) >= 1.5].sum(0) / n)


def main():
    a, b = load(sys.argv[2]), load(sys.argv[1])
    n = min(len(a), len(b))
    wat = water(sys.argv[2], a.shape[1:]) & water(sys.argv[1], a.shape[1:])
    r = [shift(a[t], b[t]) for t in range(n)]
    dx, dy, pk, gx = (np.stack([q[k] for q in r]) for k in range(4))
    cs = r[0][4]
    w = uniform_filter(wat.astype(np.float32), B)[np.ix_(*cs)] > 0.98
    good = w & ((pk > 0.6).mean(0) > 0.9) & (np.median(gx, 0) > 0.25)
    X, Y = dx[:, good], dy[:, good]
    ok = pk[:, good] > 0.6
    for D in (X, Y):  # 상관이 낮은 프레임은 그 칸의 가운데 값으로 채운다
        med = np.nanmedian(np.where(ok, D, np.nan), 0)
        D[~ok] = np.broadcast_to(med, D.shape)[~ok]
    fx, fy = fast(X) * 2, fast(Y) * 2
    print(json.dumps({"water_blocks": int(w.sum()), "blocks": int(good.sum()),
                      "sway_x_px": round(float(fx.mean()), 3), "sway_x_p90": round(float(np.percentile(fx, 90)), 3),
                      "sway_y_px": round(float(fy.mean()), 3)}))
    if len(sys.argv) > 3:
        im = np.stack([a[n // 2] * 0.55] * 3, -1)
        for v, (y, x) in zip(fx, zip(*np.nonzero(good))):
            s = np.s_[cs[0][y] - B // 2:cs[0][y] + B // 2, cs[1][x] - B // 2:cs[1][x] + B // 2, 0]
            im[s] += min(v / 4.0, 1) * 160
        Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(sys.argv[3])


main()
