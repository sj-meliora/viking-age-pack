"""밀려온 해초의 그림을 만든다 (game/godot/assets/ground/wrack.png, 1024x512).

물이 높을 때 닿는 줄에는 물결이 밀어 올린 해초가 띄엄띄엄 끊긴 줄로 남아 마른다. 노르웨이 서부의 바위 해변에 가장 흔한
모자반 무리(블래더랙, 매듭말)는 납작한 띠가 두 갈래로 거듭 갈라지고 공기주머니가 붙어 있다. 젖으면 올리브빛 갈색, 마르면 검은 갈색이다.
위에서 내려다본 무더기 여덟 가지(2줄 4칸, 한 칸이 가로 1.0 m, 세로 1.0 m)를 담는다. scripts/wrack.gd가 땅에 눕혀 놓는다.
(Claude가 정한 결정, #32)

쓰는 법: python3 game/godot/tools/make_wrack.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

CELL, SS = 256, 4
DRY = ((52, 38, 24), (40, 30, 20), (66, 48, 28), (34, 27, 20))
WET = ((78, 66, 30), (92, 74, 34), (70, 54, 28))
STRAW = ((150, 128, 84), (128, 106, 68))


def shade(c, k):
    return tuple(int(np.clip(v * k, 0, 255)) for v in c)


class Pad:
    def __init__(self):
        n = CELL * SS
        self.n = n
        self.im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.sh = Image.new("L", (n, n), 0) # 무더기가 돌에 드리우는 그늘
        self.ds = ImageDraw.Draw(self.sh)

    def xy(self, x, y):
        return (0.5 + x) * self.n, (0.5 + y) * self.n

    def strip(self, xs, ys, w, c, edge):
        """굽은 띠: 가장자리는 짙고 가운데의 잎맥은 밝다"""
        dx, dy = np.gradient(xs), np.gradient(ys)
        L = np.hypot(dx, dy) + 1e-9
        nx, ny = -dy / L, dx / L
        def poly(k, col, ox=0.0, oy=0.0, d=self.d):
            a = [self.xy(x + n * h * k + ox, y + m * h * k + oy) for x, y, n, m, h in zip(xs, ys, nx, ny, w)]
            b = [self.xy(x - n * h * k + ox, y - m * h * k + oy) for x, y, n, m, h in zip(xs, ys, nx, ny, w)]
            d.polygon(a + b[::-1], fill=col)
        poly(1.0, 255, 0.004, 0.006, self.ds)
        poly(1.0, (*edge, 255))
        poly(0.72, (*c, 255))
        poly(0.16, (*shade(c, 1.35), 255))

    def frond(self, r, x, y, a, L, w, cols, depth):
        n = 8
        t = np.linspace(0, 1, n)
        bend = r.normal(0, 0.9)
        an = a + bend * t
        xs = x + np.concatenate([[0], np.cumsum(np.cos(an[1:]) * L / (n - 1))])
        ys = y + np.concatenate([[0], np.cumsum(np.sin(an[1:]) * L / (n - 1))])
        c = shade(cols[int(r.integers(len(cols)))], r.uniform(0.8, 1.25))
        ww = w * (0.85 + 0.15 * np.sin(t * np.pi)) * (np.where(t > 0.85, 0.7, 1.0) if depth == 0 else 1.0)
        self.strip(xs, ys, ww, c, shade(c, 0.45))
        if r.random() < 0.45: # 공기주머니
            k = int(r.integers(2, n - 1))
            for s in (-1, 1):
                bx, by = self.xy(xs[k] - np.sin(an[k]) * w * 0.8 * s, ys[k] + np.cos(an[k]) * w * 0.8 * s)
                q = w * self.n * 0.75
                self.d.ellipse([bx - q, by - q, bx + q, by + q], fill=(*shade(c, 0.55), 255))
                self.d.ellipse([bx - q * 0.6, by - q * 0.75, bx + q * 0.4, by + q * 0.25], fill=(*shade(c, 1.5), 255))
        if depth > 0:
            for s in (-1, 1):
                self.frond(r, xs[-1], ys[-1], an[-1] + s * r.uniform(0.25, 0.6), L * r.uniform(0.65, 0.95), w * 0.86, cols, depth - 1)


def heap(r, n, sx, sy, cols):
    """물결이 밀어 놓은 무더기: 가운데가 촘촘하고, 줄을 따라(가로) 길다"""
    p = Pad()
    for i in range(n):
        x, y = r.normal(0, sx), r.normal(0, sy)
        a = r.normal(0, 0.6) + (np.pi if r.random() < 0.5 else 0.0) # 물결에 쓸려 줄을 따라 눕는다
        L = r.uniform(0.05, 0.09)
        lim = 0.36
        p.frond(r, np.clip(x, -lim, lim), np.clip(y, -0.24, 0.24), a, L, r.uniform(0.0045, 0.0075), cols, int(r.integers(1, 4)))
        if i % 5 == 0: # 함께 밀려온 마른 풀줄기
            q = r.normal(0, 0.7)
            u = r.uniform(0.06, 0.16)
            x0, y0 = np.clip(r.normal(0, sx), -0.33, 0.33), np.clip(r.normal(0, sy), -0.24, 0.24)
            c = shade(STRAW[int(r.integers(2))], r.uniform(0.7, 1.1))
            p.d.line([p.xy(x0, y0), p.xy(x0 + np.cos(q) * u, y0 + np.sin(q) * u)], fill=(*c, 255), width=int(0.0035 * p.n))
    return p


def finish(p):
    sh = p.sh.filter(ImageFilter.GaussianBlur(3.0 * SS))
    base = Image.new("RGBA", p.im.size, (14, 12, 10, 0))
    base.putalpha(sh.point(lambda v: int(v * 0.55)))
    a = np.asarray(p.im).astype(float) / 255.0
    b = np.asarray(base).astype(float) / 255.0
    al = a[..., 3:] + b[..., 3:] * (1 - a[..., 3:])
    pre = a[..., :3] * a[..., 3:] + b[..., :3] * b[..., 3:] * (1 - a[..., 3:])
    # 가장자리에서 0으로: 칸의 경계에서 잘리지 않게 한다
    n = p.n
    u = np.abs((np.arange(n) + 0.5) / n - 0.5)
    e = np.clip((0.5 - u) / 0.05, 0, 1)
    m = (e[:, None] * e[None, :])[..., None]
    al, pre = al * m, pre * m
    f = lambda z: z.reshape(CELL, SS, CELL, SS, -1).mean((1, 3))
    al, pre = f(al), f(pre)
    rgb = np.where(al > 1e-3, pre / np.maximum(al, 1e-3), np.array(DRY[0]) / 255.0)
    return np.concatenate([rgb, al], -1)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "assets/ground")
    kinds = [(52, 0.20, 0.10, DRY), (38, 0.17, 0.07, DRY + WET[:1]), (64, 0.22, 0.11, DRY), (30, 0.20, 0.05, DRY + WET),
             (16, 0.20, 0.06, DRY), (12, 0.12, 0.08, DRY + WET), (20, 0.24, 0.05, DRY), (9, 0.22, 0.08, DRY)]
    im = np.zeros((CELL * 2, CELL * 4, 4))
    for i, (n, sx, sy, cols) in enumerate(kinds):
        c = finish(heap(np.random.default_rng(300 + i), n, sx, sy, cols))
        im[(i // 4) * CELL:(i // 4 + 1) * CELL, (i % 4) * CELL:(i % 4 + 1) * CELL] = c
    Image.fromarray((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(out / "wrack.png", optimize=True)


if __name__ == "__main__":
    main()
