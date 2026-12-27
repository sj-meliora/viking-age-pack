"""풀밭의 식물 그림을 만든다 (game/godot/assets/ground/meadow_plants.png).

풀밭이 한 가지 풀잎으로만 되어 있고, 풀잎이 끝나는 16~26 m 너머는 매끈한 초록 면이었다. 참고 그림(references/farm-summer.jpg)의
풀밭처럼 이삭이 팬 풀과 드문 들꽃을 세운다. 1024x512 한 장에 담는다(scripts/meadow.gd와 shaders/meadow_plant.gdshader가 읽는다).

- 위 두 줄 (128 화소씩): 먼 풀밭에 세우는 띠. 가로 6.4 m, 세로 0.8 m. 첫 줄은 이삭이 팬 풀, 둘째 줄은 꽃이 섞인 풀.
- 아래 줄 (128x256 여덟 칸): 가까운 포기. 한 칸이 가로 0.42 m, 세로 0.84 m.
  0 겨이삭(성긴 이삭), 1 뚝새풀(촘촘한 이삭), 2 미나리아재비, 3 데이지, 4 수영, 5 숲쥐손이풀, 6 톱풀, 7 붉은토끼풀

식물은 노르웨이 서부의 건초를 베는 풀밭에 나는 종으로 골랐다. (Claude가 정한 결정, #31, game/README.md)

봄의 꽃은 meadow_spring.png(1024x256)에 따로 담는다. 한 칸(128x256)이 가로 0.24 m, 세로 0.48 m다.
  0~2 숲바람꽃, 3~4 서양민들레, 5 앵초, 6 노루귀, 7 꽃냉이. 노르웨이 서부에서 4~5월에 피는 종으로 골랐다. (Claude가 정한 결정, #33)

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


FRESH = ((84, 106, 44), (96, 118, 50), (74, 98, 40), (104, 120, 56))


def petals(p, r, x, y, R, f, n, c, long=0.60, fat=0.44):
    """비스듬히 본 꽃잎 n장. f는 납작한 정도(1이면 바로 위, 0.3이면 거의 옆). 뒤쪽 꽃잎이 조금 어둡다"""
    t0 = r.uniform(0, 2 * np.pi)
    for k in sorted(range(n), key=lambda k: -np.sin(t0 + 2 * np.pi * k / n)):
        t = t0 + 2 * np.pi * k / n + r.normal(0, 0.06)
        ux, uy = np.cos(t), np.sin(t) * f
        L = R * long
        th = np.linspace(0, 2 * np.pi, 14, endpoint=False)
        ax, ay = np.cos(th) * R * (1 - long), np.sin(th) * R * fat
        # 꽃잎은 바깥으로 길쭉한 타원: 꽃의 평면에서 그린 뒤 세로만 납작하게 누른다
        px = np.cos(t) * (L + ax) - np.sin(t) * ay
        py = (np.sin(t) * (L + ax) + np.cos(t) * ay) * f
        k_ = r.uniform(0.95, 1.03) * (0.90 if uy > 0 else 1.0)
        p.poly(list(zip(x + px, y + py)), shade(c, k_))
        p.poly([(x, y), (x + ux * R * 0.8 + 0.0005, y + uy * R * 0.8), (x + ux * R * 0.8 - 0.0005, y + uy * R * 0.8)], shade(c, k_ * 0.88))


def anemone(p, r):
    """숲바람꽃: 갈라진 잎 세 장이 돌려난 위로 흰 꽃 한 송이가 선다"""
    tuft(p, r, 5, 0.14, 0.05, 0.004)
    for _ in range(int(r.integers(4, 7))):
        x, y, a = p.blade(r.normal(0, 0.045), 0, r.uniform(0.13, 0.25), r.normal(0, 0.20), 0.0030, shade((116, 104, 62), r.uniform(0.9, 1.1)), tip=0.9)
        for s in (-1, 0, 1):
            for q in (-0.35, 0.0, 0.35):
                p.blade(x, y, 0.030 * r.uniform(0.8, 1.15), s * 1.25 + q + r.normal(0, 0.06), 0.0085, pick(r, FRESH), bow=0.1)
        b = r.uniform(0.030, 0.055)
        fx, fy, _ = p.blade(x, y, b, r.normal(0, 0.35), 0.0022, (134, 112, 74), tip=0.9)
        R, f = r.uniform(0.0165, 0.0215), r.uniform(0.35, 0.85)
        petals(p, r, fx, fy, R, f, int(r.integers(6, 8)), (226, 226, 220))
        for _ in range(12):
            t, q = r.uniform(0, 2 * np.pi), r.uniform(0.5, 1)
            p.dot(fx + np.cos(t) * R * 0.30 * q, fy + np.sin(t) * R * 0.30 * q * f + 0.0008, 0.0011, 0.0011, (222, 190, 74))
        p.dot(fx, fy + 0.0006, R * 0.15, R * 0.15 * f + 0.0006, (150, 160, 62))


def dandelion(p, r):
    for _ in range(11):  # 땅에 붙은 톱니 잎
        a, L = r.uniform(-1.45, 1.45), r.uniform(0.07, 0.13)
        c = pick(r, FRESH)
        x, y, aa = p.blade(r.normal(0, 0.008), 0, L, a, 0.013, c, bow=0.25, tip=0.35)
        for q in (0.4, 0.6, 0.8):
            for s in (-1, 1):
                p.blade(np.sin(a) * L * q, np.cos(a) * L * q * 0.9, 0.013, a + s * 1.9, 0.007, c, bow=0.0)
    for _ in range(int(r.integers(2, 5))):
        x, y, a = p.blade(r.normal(0, 0.02), 0, r.uniform(0.12, 0.25), r.normal(0, 0.22), 0.0040, shade((146, 138, 78), r.uniform(0.9, 1.1)), tip=0.9)
        R, f = r.uniform(0.0165, 0.0205), r.uniform(0.40, 0.75)
        p.dot(x, y - 0.003, R * 0.45, 0.007, (96, 116, 48))
        for ring, k in ((1.0, 0.86), (0.72, 1.0), (0.42, 0.94)):
            n = int(26 * ring) + 6
            for j in range(n):
                t = 2 * np.pi * j / n + r.normal(0, 0.05)
                p.dot(x + np.cos(t) * R * ring * 0.72, y + np.sin(t) * R * ring * 0.72 * f + (1 - ring) * 0.003, 0.0011 + R * 0.26 * abs(np.cos(t)), 0.0011 + R * 0.26 * f * abs(np.sin(t)), shade((236, 186, 32), k * r.uniform(0.93, 1.05)))


def primrose(p, r):
    for _ in range(10):  # 주름진 넓은 잎
        a, L = r.uniform(-1.35, 1.35), r.uniform(0.06, 0.11)
        c = pick(r, FRESH)
        p.dot(np.sin(a) * L * 0.55, np.cos(a) * L * 0.45, 0.015, L * 0.5, c, a)
        p.blade(0, 0, L, a, 0.0018, shade(c, 1.25), bow=0.0, tip=0.7)
    for _ in range(8):
        x, y, a = p.blade(r.normal(0, 0.012), 0, r.uniform(0.09, 0.18), r.normal(0, 0.45), 0.0026, shade((150, 146, 92), r.uniform(0.9, 1.1)), tip=0.9)
        R, f = r.uniform(0.0145, 0.0180), r.uniform(0.45, 0.90)
        petals(p, r, x, y, R, f, 5, (232, 222, 148), long=0.56, fat=0.50)
        p.dot(x, y, R * 0.26, R * 0.26 * f, (222, 182, 62))


def hepatica(p, r):
    for _ in range(9):  # 세 갈래 잎
        a = r.uniform(-1.3, 1.3)
        x, y, _ = p.blade(r.normal(0, 0.03), 0, r.uniform(0.04, 0.08), a, 0.0022, (122, 98, 66), tip=0.9)
        for s in (-1, 0, 1):
            p.dot(x + s * 0.010, y + (s == 0) * 0.008, 0.0095, 0.0085, pick(r, ((84, 104, 50), (98, 116, 56))), s * 0.8)
    for _ in range(9):
        x, y, a = p.blade(r.normal(0, 0.045), 0, r.uniform(0.10, 0.18), r.normal(0, 0.28), 0.0024, shade((130, 98, 72), r.uniform(0.9, 1.1)), tip=0.9)
        R, f = r.uniform(0.0125, 0.0160), r.uniform(0.40, 0.90)
        petals(p, r, x, y, R, f, int(r.integers(6, 9)), shade((118, 118, 182), r.uniform(0.92, 1.08)))
        for _ in range(8):
            t = r.uniform(0, 2 * np.pi)
            p.dot(x + np.cos(t) * R * 0.28, y + np.sin(t) * R * 0.28 * f, 0.0010, 0.0010, (226, 222, 216))


def cuckooflower(p, r):
    """꽃냉이: 물기 있는 풀밭에서 옅은 연보라 꽃이 대 끝에 모여 핀다"""
    tuft(p, r, 7, 0.18, 0.05, 0.004)
    for _ in range(4):
        x0 = r.normal(0, 0.04)
        x, y, a = p.blade(x0, 0, r.uniform(0.24, 0.37), r.normal(0, 0.12), 0.0032, pick(r, FRESH), tip=0.8)
        for q in (0.35, 0.55, 0.75):
            for s in (-1, 1):
                p.blade(x0 + (x - x0) * q, y * q, 0.022, s * r.uniform(0.7, 1.1), 0.0030, pick(r, FRESH), bow=0.1, tip=0.5)
        for _ in range(9):
            dx, dy = r.uniform(-0.024, 0.024), r.uniform(-0.024, 0.016)
            p.blade(x, y - 0.03, np.hypot(dx, dy + 0.03), np.arctan2(dx, dy + 0.03), 0.0014, (126, 134, 78), bow=0.0, tip=0.9)
            petals(p, r, x + dx, y + dy, r.uniform(0.0085, 0.0105), r.uniform(0.45, 0.9), 4, shade((212, 194, 214), r.uniform(0.92, 1.04)), long=0.55, fat=0.46)
            p.dot(x + dx, y + dy, 0.0014, 0.0013, (206, 200, 96))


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


def spring(out):
    cells = []
    for i, fn in enumerate((anemone, anemone, anemone, dandelion, dandelion, primrose, hepatica, cuckooflower)):
        for seed in range(700 + i, 900, 8):  # 꽃이 칸의 가장자리에서 잘리지 않는 첫 그림을 쓴다
            p = Pad(128, 256, 128 / 0.24)
            fn(p, np.random.default_rng(seed))
            a = np.asarray(p.im)[..., 3]
            if not (a[:180 * SS, :3 * SS].any() or a[:180 * SS, -3 * SS:].any()): break
        c = down(p)
        c[:, :2, 3] = c[:, -2:, 3] = 0
        c[:2, :, 3] = 0
        cells.append(c)
    f = Path(out) / "meadow_spring.png"
    Image.fromarray((np.concatenate(cells, 1) * 255).round().astype(np.uint8), "RGBA").save(f, optimize=True)
    print(f, f.stat().st_size // 1000, "KB", "덮은 몫", [round(float(c[..., 3].mean()), 3) for c in cells])


if __name__ == "__main__":
    to = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets/ground"
    main(to)
    spring(to)
