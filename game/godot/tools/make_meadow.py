"""풀밭의 식물 그림을 만든다 (game/godot/assets/ground/meadow_plants.png).

풀밭이 한 가지 풀잎으로만 되어 있고, 풀잎이 끝나는 16~26 m 너머는 매끈한 초록 면이었다. 참고 그림(references/farm-summer.jpg)의
풀밭처럼 이삭이 팬 풀과 드문 들꽃을 세운다. 1024x512 한 장에 담는다(scripts/meadow.gd와 shaders/meadow_plant.gdshader가 읽는다).

- 위 두 줄 (128 화소씩): 먼 풀밭에 세우는 띠. 가로 6.4 m, 세로 0.8 m. 첫 줄은 이삭이 팬 풀, 둘째 줄은 꽃이 섞인 풀.
- 아래 줄 (128x256 여덟 칸): 가까운 포기. 한 칸이 가로 0.42 m, 세로 0.84 m.
  0 겨이삭(성긴 이삭), 1 뚝새풀(촘촘한 이삭), 2 미나리아재비, 3 데이지, 4 수영, 5 숲쥐손이풀, 6 톱풀, 7 붉은토끼풀

식물은 노르웨이 서부의 건초를 베는 풀밭에 나는 종으로 골랐다. (Claude가 정한 결정, #31, game/README.md)

쓰는 법: python3 game/godot/tools/make_meadow.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

SS = 4
GREEN = ((104, 116, 48), (122, 128, 56), (92, 108, 46), (134, 134, 66))
STRAW = ((134, 122, 66), (122, 114, 58), (146, 130, 76))


def shade(c, k):
    return tuple(int(np.clip(v * k, 0, 255)) for v in c)


class Pad:
    """미터로 그리는 도화지. 원점은 밑변의 가운데다."""

    def __init__(self, w, h, ppm):
        self.im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.k = ppm * SS
        self.w, self.h = w * SS, h * SS

    def xy(self, p):
        return (self.w / 2 + p[0] * self.k, self.h - p[1] * self.k)

    def poly(self, pts, c):
        self.d.polygon([self.xy(p) for p in pts], fill=(*c, 255))

    def blade(self, x, y, L, lean, w, c, bow=0.6, tip=0.12):
        """밑동 (x, y)에서 길이 L로 휘어 오르는 잎. lean은 곧게 선 방향에서 기운 각(라디안)"""
        t = np.linspace(0, 1, 9)
        a = lean * (1 - bow + 2 * bow * t)
        px = x + np.concatenate([[0], np.cumsum(np.sin(a[1:]) * L / 8)])
        py = y + np.concatenate([[0], np.cumsum(np.cos(a[1:]) * L / 8)])
        hw = w * 0.5 * np.maximum((1 - t) ** 0.6, tip)
        nx, ny = np.cos(a), -np.sin(a)
        self.poly(list(zip(px + nx * hw, py + ny * hw)) + list(zip(px - nx * hw, py - ny * hw))[::-1], c)
        return px[-1], py[-1], a[-1]

    def dot(self, x, y, rx, ry, c, a=0.0):
        th = np.linspace(0, 2 * np.pi, 14, endpoint=False)
        ex, ey = np.cos(th) * rx, np.sin(th) * ry
        self.poly(list(zip(x + ex * np.cos(a) + ey * np.sin(a), y - ex * np.sin(a) + ey * np.cos(a))), c)


def pick(r, cs):
    return shade(cs[int(r.integers(len(cs)))], r.uniform(0.85, 1.12))


def tuft(p, r, n, h, spread=0.07, w=0.0055):
    for _ in range(n):
        p.blade(r.normal(0, spread), 0, h * r.uniform(0.5, 1.0), r.normal(0, 0.33), w * r.uniform(0.8, 1.3), pick(r, GREEN))


def bent(p, r):
    tuft(p, r, 16, 0.30)
    for _ in range(6):
        c = pick(r, STRAW)
        x, y, a = p.blade(r.normal(0, 0.05), 0, r.uniform(0.38, 0.60), r.normal(0, 0.16), 0.0032, shade(c, 0.86), tip=0.7)
        L = r.uniform(0.13, 0.19)
        for q in np.linspace(0, 1, 9):
            bx, by = x + np.sin(a) * L * q, y + np.cos(a) * L * q
            for s in (-1, 1):
                b = (1 - q) * L * 0.30 * r.uniform(0.6, 1.1) + 0.005
                p.blade(bx, by, b, a + s * r.uniform(0.4, 0.8), 0.0018, c, tip=0.9)
                p.dot(bx + np.sin(a + s * 0.8) * b, by + np.cos(a + s * 0.8) * b, 0.0024, 0.0050, shade(c, r.uniform(0.9, 1.15)), a)
        p.blade(x, y, L, a, 0.003, c, tip=0.8)


def foxtail(p, r):
    tuft(p, r, 18, 0.33)
    for _ in range(6):
        c = pick(r, STRAW)
        x, y, a = p.blade(r.normal(0, 0.05), 0, r.uniform(0.40, 0.62), r.normal(0, 0.14), 0.0048, pick(r, GREEN), tip=0.8)
        L = r.uniform(0.055, 0.085)
        p.dot(x + np.sin(a) * L / 2, y + np.cos(a) * L / 2, 0.0065, L / 2, c, a)
        p.dot(x + np.sin(a) * L / 2 - 0.0022, y + np.cos(a) * L / 2, 0.0028, L * 0.42, shade(c, 1.18), a)


def buttercup(p, r):
    tuft(p, r, 14, 0.24)
    for _ in range(4):
        x, y, a = p.blade(r.normal(0, 0.05), 0, r.uniform(0.28, 0.42), r.normal(0, 0.18), 0.0050, pick(r, GREEN), tip=0.8)
        for _ in range(3):
            b = r.uniform(0.05, 0.13)
            aa = a + r.normal(0, 0.45)
            fx, fy, _ = p.blade(x, y - 0.02, b, aa, 0.0028, pick(r, GREEN), tip=0.9)
            c = shade((238, 198, 38), r.uniform(0.92, 1.05))
            p.dot(fx, fy, 0.0125, 0.0080, shade(c, 0.82))
            p.dot(fx, fy + 0.0022, 0.0110, 0.0052, c)
            p.dot(fx, fy + 0.0020, 0.0042, 0.0024, (206, 164, 30))


def daisy(p, r):
    tuft(p, r, 15, 0.24)
    for _ in range(7):
        x, y, a = p.blade(r.normal(0, 0.065), 0, r.uniform(0.28, 0.50), r.normal(0, 0.18), 0.0048, pick(r, GREEN), tip=0.8)
        R = r.uniform(0.017, 0.022)
        f = r.uniform(0.40, 0.75)
        for k in range(15):
            t = 2 * np.pi * k / 15 + r.normal(0, 0.05)
            p.dot(x + np.cos(t) * R * 0.62, y + np.sin(t) * R * 0.62 * f, R * 0.40 * abs(np.cos(t)) + 0.0028, R * 0.40 * f * abs(np.sin(t)) + 0.0024, shade((232, 230, 220), r.uniform(0.90, 1.05)))
        p.dot(x, y + 0.001, R * 0.36, R * 0.30 * f + 0.002, (222, 172, 40))


def sorrel(p, r):
    # 이삭을 가운데로 모아 아래를 넓게 그리면 멀리서 주황색 원뿔 표지처럼 보였다(독립 평가자 둘). 대를 벌리고, 짧고 성긴 이삭을 어둡게 그린다
    tuft(p, r, 16, 0.30)
    for k in range(4):
        x0 = r.normal(0, 0.03)
        c = pick(r, ((86, 60, 46), (96, 70, 50), (78, 56, 44)))
        L = r.uniform(0.40, 0.60)
        a = (k - 1.5) * 0.13 + r.normal(0, 0.05)
        p.blade(x0, 0, L, a, 0.0046, shade((104, 92, 52), r.uniform(0.9, 1.1)), bow=0.0, tip=0.7)
        for q in np.linspace(0.66, 1.0, 9):
            bx, by = x0 + np.sin(a) * L * q, np.cos(a) * L * q
            for s in (-1, 1):
                b = 0.011 * r.uniform(0.3, 1.3)
                p.dot(bx + s * b, by + b * 0.8, 0.0028, 0.0050, shade(c, r.uniform(0.82, 1.20)))


def cranesbill(p, r):
    tuft(p, r, 10, 0.22)
    for _ in range(7):
        x, y, a = p.blade(r.normal(0, 0.05), 0, r.uniform(0.14, 0.27), r.normal(0, 0.5), 0.0034, pick(r, GREEN), tip=0.8)
        for k in range(7):  # 손바닥처럼 갈라진 잎
            p.blade(x, y, 0.036, (k - 3) * 0.44, 0.011, pick(r, ((84, 104, 50), (96, 112, 54))), bow=0.0)
    for _ in range(5):
        x, y, a = p.blade(r.normal(0, 0.05), 0, r.uniform(0.32, 0.46), r.normal(0, 0.2), 0.0034, pick(r, GREEN), tip=0.8)
        for _ in range(2):
            fx, fy = x + r.normal(0, 0.028), y + r.uniform(0, 0.035)
            p.blade(x, y - 0.02, np.hypot(fx - x, fy - y + 0.02), np.arctan2(fx - x, fy - y + 0.02), 0.0024, pick(r, GREEN), bow=0.0, tip=0.9)
            c = shade((128, 92, 156), r.uniform(0.9, 1.12))
            for k in range(5):
                t = 2 * np.pi * k / 5 + 0.3
                p.dot(fx + np.cos(t) * 0.0070, fy + np.sin(t) * 0.0050, 0.0066, 0.0052, shade(c, r.uniform(0.9, 1.1)))
            p.dot(fx, fy, 0.0034, 0.0028, (214, 196, 214))


def yarrow(p, r):
    tuft(p, r, 14, 0.24)
    for _ in range(4):
        x, y, a = p.blade(r.normal(0, 0.055), 0, r.uniform(0.32, 0.50), r.normal(0, 0.12), 0.0046, shade((110, 116, 66), r.uniform(0.9, 1.1)), tip=0.8)
        W = r.uniform(0.032, 0.048)
        for _ in range(9):
            dx = r.uniform(-1, 1) * W
            top = y + 0.022 + 0.008 * (1 - (dx / W) ** 2)
            p.blade(x, y - 0.015, np.hypot(dx, top - y + 0.015), np.arctan2(dx, top - y + 0.015), 0.0022, (118, 122, 74), bow=0.0, tip=0.9)
            p.dot(x + dx, top, 0.0105, 0.0050, shade((220, 216, 202), r.uniform(0.86, 1.06)))


def clover(p, r):
    tuft(p, r, 14, 0.24)
    for _ in range(12):
        x, y, a = p.blade(r.normal(0, 0.07), 0, r.uniform(0.08, 0.19), r.normal(0, 0.4), 0.0028, pick(r, GREEN), tip=0.8)
        for k in (-1, 0, 1):
            p.dot(x + k * 0.010, y + 0.004 + (k == 0) * 0.007, 0.0085, 0.0100, pick(r, ((90, 116, 54), (104, 126, 62))), k * 0.7)
    for _ in range(5):
        x, y, a = p.blade(r.normal(0, 0.07), 0, r.uniform(0.17, 0.29), r.normal(0, 0.25), 0.0034, pick(r, GREEN), tip=0.8)
        c = shade((178, 92, 128), r.uniform(0.9, 1.1))
        p.dot(x, y + 0.006, 0.0125, 0.0125, shade(c, 0.84))
        for _ in range(14):
            t, q = r.uniform(0, 2 * np.pi), r.uniform(0.2, 1)
            p.dot(x + np.cos(t) * q * 0.0100, y + 0.008 + np.sin(t) * q * 0.0095, 0.0022, 0.0044, shade(c, r.uniform(0.95, 1.30)))


def strip(r, flowers):
    """먼 풀밭의 띠: 15 m 밖에서 화소 하나가 2~8 cm라서, 잎 한 올이 아니라 한 뼘 남짓한 무더기로 그린다."""
    W = 6.4
    p = Pad(1024, 128, 160)
    for layer in range(5):
        f = layer / 4  # 0 뒤, 1 앞
        for x0 in np.arange(-W / 2, W / 2, 0.16) + r.uniform(0, 0.16):
            x0 += r.normal(0, 0.05)
            h = (0.42 - 0.17 * f) * r.uniform(0.70, 1.15)
            straw = r.random() < 0.30 * (1 - f)
            base = pick(r, STRAW if straw else GREEN)
            base = shade(base, r.uniform(0.84, 1.12) * (1.06 - 0.16 * f))
            for off in (-W, 0, W):  # 양 끝을 잇는다
                rr = np.random.default_rng(int(abs(x0) * 1e5) + layer)
                for _ in range(12):
                    p.blade(x0 + off + rr.normal(0, 0.05), -0.02, h * rr.uniform(0.6, 1.0), rr.normal(0.05, 0.28), 0.020, shade(base, rr.uniform(0.88, 1.10)), tip=0.35)
                if straw:
                    for _ in range(4):
                        xx, yy, a = p.blade(x0 + off + rr.normal(0, 0.05), 0, h * rr.uniform(0.95, 1.25), rr.normal(0.04, 0.12), 0.010, shade(base, 0.95), tip=0.8)
                        p.dot(xx, yy + 0.01, 0.012, 0.040, shade(base, rr.uniform(0.95, 1.12)), a)
                if flowers and rr.random() < 0.38 and layer >= 1:
                    c = ((236, 196, 40), (236, 196, 40), (226, 224, 214), (136, 98, 62))[int(rr.integers(4))]
                    for _ in range(int(rr.integers(2, 6))):
                        p.dot(x0 + off + rr.normal(0, 0.07), h * rr.uniform(0.60, 0.92), 0.015, 0.012, shade(c, rr.uniform(0.9, 1.05)))
    return down(p)


def down(p):
    """선형 공간에서 줄인다. 투명한 곳은 둘레의 색으로 채워, 밉맵에서 가장자리가 검어지지 않게 한다."""
    a = np.asarray(p.im).astype(np.float64) / 255
    lin = a[..., :3] ** 2.2
    al = a[..., 3:]
    h, w = a.shape[0] // SS, a.shape[1] // SS
    box = lambda v: v.reshape(h, SS, w, SS, -1).mean((1, 3))
    pre, al = box(lin * al), box(al)
    col = pre / np.maximum(al, 1e-6)
    f, g = pre.copy(), al.copy()
    for s in (1.5, 4, 12, 40):
        bp = np.dstack([ndimage.gaussian_filter(pre[..., q], s) for q in range(3)])
        ba = ndimage.gaussian_filter(al[..., 0], s)[..., None]
        k = np.clip(1 - g / 0.02, 0, 1)
        f, g = f + bp * k, g + ba * k
    fill = f / np.maximum(g, 1e-6)
    out = np.where(al > 0.02, col, fill)
    return np.dstack([np.clip(out, 0, 1) ** (1 / 2.2), al])


def main(out):
    r = np.random.default_rng(845)
    rows = [strip(np.random.default_rng(1), False), strip(np.random.default_rng(2), True)]
    cells = []
    for i, fn in enumerate((bent, foxtail, buttercup, daisy, sorrel, cranesbill, yarrow, clover)):
        p = Pad(128, 256, 128 / 0.42)
        fn(p, r if i < 4 else np.random.default_rng((0, 0, 0, 0, 5, 36, 12, 23)[i]))  # 한 식물을 고쳐도 다른 식물이 바뀌지 않는다
        c = down(p)
        c[:, :2, 3] = c[:, -2:, 3] = 0
        c[:2, :, 3] = 0
        cells.append(c)
    im = np.concatenate([*rows, np.concatenate(cells, 1)], 0)
    f = Path(out) / "meadow_plants.png"
    Image.fromarray((im * 255).round().astype(np.uint8), "RGBA").save(f, optimize=True)
    print(f, f.stat().st_size // 1000, "KB", "덮은 몫", [round(float(c[..., 3].mean()), 3) for c in cells])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets/ground")
