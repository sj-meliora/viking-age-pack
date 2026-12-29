"""확대 지도의 그림: 맵마다 다른 테두리, 원해의 항해 지도, 표시자의 아이콘 (#93).

쓰는 법: python3 pipeline/ui/map_art.py [out_dir] [--only=frames,chart,icons] (frames,sea면 원해의 테두리만)   (기본: pipeline/results/ui)

만드는 것:
- frame-sea.png   낡은 양피지. 가장자리는 찢기고 그을렸고 두 귀퉁이가 접혔다. 지도의 둘레에 잉크로 눈금을 그렸다
- frame-farm.png  나무 널에 꼰 무늬를 새기고 쇠못을 박은 틀
- frame-town.png  금박 꼰 무늬를 넣은 붉은 가죽과 청동 귀퉁이 (대도시를 만들 때 쓴다)
- sea-chart.png   어장의 지도. 미니맵과 같은 색으로, offshore.py의 실제 높이 자료로 그린다
- map-icons.png   표시자의 아이콘 (한 칸 128화소, 차례는 ICONS)
- map-art.json    그림의 크기와 지도의 범위, 아이콘의 차례

모두 여기서 셈해 그린다. 다른 사람의 그림은 쓰지 않는다. 원해의 지도만 © Kartverket(CC BY 4.0)의 높이 자료가 든다.
바이킹이 이런 해도를 썼다는 기록은 없다. 펼친 항해 지도의 느낌은 사용자가 바란 것이다. (모양과 수치는 Claude가 정한 결정이다)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "terrain"))

# 테두리마다의 크기와 지도가 보이는 창 (x, y, 너비, 높이). 게임의 단위는 이것의 절반이다
_G = ((1424, 1360), (140, 108, 1144, 1144))
GEO = {"farm": _G, "town": _G, "sea": _G}  # 맵이 바뀌어도 같은 자리에 같은 크기로 열린다 (사용자가 정함)
W = H = 0
WIN = XX = YY = None


def use(name):
    global W, H, WIN, XX, YY
    (W, H), WIN = GEO[name]
    YY, XX = np.mgrid[:H, :W].astype(np.float32)


_J = json.load(open(HERE.parent / "results" / "terrain" / "offshore.json"))["range"]  # 어장: 가운데 x, z와 반지름 x, z (게임의 좌표)
_SIDE = max(_J[2], _J[3]) * 2 + 200.0   # 어장 전체와 둘레 100 m
SEA = dict(x0=_J[0] - _SIDE / 2, z0=_J[1] - _SIDE / 2, w=_SIDE, h=_SIDE)  # 원해의 지도가 덮는 범위 (정사각형)
ICONS = ["home", "house", "jetty", "ship", "boat", "tour", "fish", "person", "well", "store", "bridge", "grain", "leaf", "pig", "sheep", "smoke", "sword", "hay",
         "rack", "sail", "pin", "wife", "lady"]
PEOPLE = {"person", "wife", "lady"}  # 중요한 사람은 같은 패의 바탕만 금빛으로 한다
# 누르면 물어보는 것은 밀랍 도장으로 그린다. 붉은 것은 다른 맵으로 나가는 곳뿐이다 (사용자가 정함)
SEALS = {"home": (158, 32, 28), "sail": (158, 32, 28), "ship": (44, 74, 58), "boat": (44, 74, 58), "tour": (44, 74, 58)}
ss = lambda a, b, v: (lambda k: k * k * (3 - 2 * k))(np.clip((v - a) / (b - a), 0, 1))  # noqa: E731


def noise(seed, shape, sx, sy):
    """평균 0, 표준편차 1의 부드러운 무늬. sx, sy는 무늬의 크기(화소)."""
    k = max(1, int(min(sx, sy) / 3))  # 큰 무늬는 작게 만들어 키운다
    s = (shape[0] // k + 2, shape[1] // k + 2)
    a = ndimage.gaussian_filter(np.random.default_rng(seed).standard_normal(s).astype(np.float32), (sy / k, sx / k), mode="wrap")
    a = ndimage.zoom(a, k, order=1)[:shape[0], :shape[1]] if k > 1 else a[:shape[0], :shape[1]]
    return (a - a.mean()) / a.std()


def fbm(seed, shape, size, n=4):
    return sum(noise(seed + i, shape, size / 2 ** i, size / 2 ** i) * 0.55 ** i for i in range(n)) / 1.6


def light(h, k=1.0):
    """높이를 왼쪽 위에서 비춘 밝기 (평평하면 1)."""
    gy, gx = np.gradient(h)
    n = np.sqrt((gx * k) ** 2 + (gy * k) ** 2 + 1)
    return (0.45 * gx * k + 0.62 * gy * k + 0.64) / n / 0.64


def paper(shape, seed=11):
    """양피지의 색 (0~255)."""
    c = np.empty(shape + (3,), np.float32)
    c[:] = (224, 199, 151)
    m = fbm(seed, shape, 260)
    c += m[..., None] * np.array([9, 10, 12]) + noise(seed + 9, shape, 2.0, 2.0)[..., None] * 2.2 + noise(seed + 10, shape, 14, 1.6)[..., None] * 2.0
    spot = ss(1.7, 2.6, fbm(seed + 20, shape, 70, 3))
    return c * (1 - 0.16 * spot[..., None] * np.array([0.7, 1.0, 1.3]))


def braid(t, y, length, amp, wide, n):
    """세 가닥을 꼰 무늬의 높이 (0~1). t는 길이를 따라간 자리, y는 가운데에서 벗어난 거리."""
    p = length / n
    out = np.zeros_like(t)
    for k in range(3):
        a = 2 * np.pi * (t / p + k / 3)
        slope = amp * 2 * np.pi / p * np.cos(a)
        d = np.abs(y - amp * np.sin(a)) / np.sqrt(1 + slope ** 2)
        s = np.sqrt(np.clip(1 - (d / wide) ** 2, 0, 1))
        groove = 1 - 0.35 * np.exp(-(d / (wide * 0.16)) ** 2)  # 가닥 가운데의 골
        out = np.maximum(out, np.where(d < wide, (0.55 + 0.3 * np.sin(2 * a)) * s * groove + 0.12 * s, 0))
    return out


def border(amp, wide, step, hand=0.0):
    """틀의 네 변을 따라 도는 꼰 무늬의 높이. hand는 손으로 깎아 고르지 않은 정도."""
    wx, wy = (hand * 4.0 * noise(150 + k, (H, W), 34, 34) + hand * 0.8 * noise(152 + k, (H, W), 7, 7) for k in (0, 1))
    wy = wy * 0.5
    x0, y0, w, h = WIN
    cx, cy = x0 / 2, y0 / 2
    top = np.minimum(YY, H - 1 - YY) - cy
    side = np.minimum(XX, W - 1 - XX) - cx
    lx, ly = W - 2 * x0, H - 2 * y0
    a = np.where((XX > x0) & (XX < W - x0), braid(XX - x0 + wx, top + wy, lx, amp, wide, round(lx / step)), 0)
    b = np.where((YY > y0) & (YY < H - y0), braid(YY - y0 + wx, side + wy, ly, amp, wide, round(ly / step)), 0)
    return np.where((YY < y0) | (YY > H - y0), a, b)


def corners():
    """귀퉁이의 가운데에서 잰 거리와 각."""
    dx = np.minimum(XX, W - 1 - XX) - WIN[0] / 2
    dy = np.minimum(YY, H - 1 - YY) - WIN[1] / 2
    return np.hypot(dx, dy), np.arctan2(dy, dx), dx, dy


def window():
    """창의 밖이면 양수, 안이면 음수인 거리."""
    x0, y0, w, h = WIN
    return np.maximum(np.maximum(x0 - XX, XX - (x0 + w - 1)), np.maximum(y0 - YY, YY - (y0 + h - 1)))


def finish(c, solid, name, out, inner=26.0, dark=0.55):
    """창을 비우고 안쪽 가장자리와 바깥에 그늘을 넣어 저장한다."""
    win = window()
    a = solid * np.clip(win + 0.5, 0, 1)
    shade = np.where(win <= 0, dark * np.exp(win / inner), 0)  # 틀이 지도에 드리우는 그늘
    drop = ndimage.gaussian_filter(np.roll(solid, (12, 4), (0, 1)), 12) * 0.5 * (win > 0)
    s = np.maximum(shade, drop) * (1 - a)
    al = a + s
    rgb = c * (a / np.maximum(al, 1e-4))[..., None]
    im = Image.fromarray(np.dstack([rgb, al * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    im.save(out / name, optimize=True)
    print(name, im.size, "%.2f MB" % ((out / name).stat().st_size / 1e6))


def rough(seed, n, lo, hi, power=1.0):
    """길이 n의 거친 선: 파장 hi에서 lo까지, 파장이 짧을수록 낮다. 자연스러운 찢긴 가장자리에는 고른 파장이 없다."""
    out, wl, tot = np.zeros(n), hi, 0
    while wl >= lo:
        k = (wl / hi) ** power
        out += k * noise(seed + int(wl * 7), (1, n), wl / 3, 1)[0]
        tot += k * k
        wl /= 1.7
    return out / math.sqrt(tot)


def frame_sea(out):
    use("sea")
    shape = (H, W)
    r = np.random.default_rng(23)
    c = np.empty(shape + (3,), np.float32)
    c[:] = (211, 190, 150)
    # 가죽의 바탕: 큰 얼룩, 구름 같은 무늬, 잔 결과 털구멍
    c += fbm(11, shape, 330, 5)[..., None] * np.array([13, 14, 15]) + fbm(21, shape, 60, 4)[..., None] * np.array([5, 5.5, 6])
    c += noise(31, shape, 1.4, 1.4)[..., None] * 3.0 + noise(32, shape, 7, 1.8)[..., None] * 1.6 + noise(33, shape, 1.8, 7)[..., None] * 1.6
    pore = ss(2.3, 3.2, noise(34, shape, 1.5, 1.5)) * ss(-0.5, 1.2, fbm(35, shape, 120, 2))
    c *= (1 - 0.22 * pore)[..., None]
    vein = np.exp(-(fbm(36, shape, 130, 3) / 0.035) ** 2) * ss(0.2, 1.4, fbm(37, shape, 170, 2))
    c *= (1 - 0.07 * vein)[..., None] ** np.array([0.8, 1.0, 1.3])
    # 가장자리: 곧게 잘린 데와 닳아 해진 데가 섞인다. 찢긴 틈은 몇 군데뿐이고 크기와 방향이 다르다
    edge = np.full(shape, 1e4, np.float32)
    for i, (d, n) in enumerate(((YY, W), (H - 1 - YY, W), (XX, H), (W - 1 - XX, H))):
        worn = ss(-0.6, 1.4, rough(300 + i, n, 90, 500))
        w = 22 + 6.5 * rough(310 + i, n, 60, 700) + (0.8 + 4.2 * worn) * rough(320 + i, n, 3, 60, 0.75) + 5 * worn
        for _ in range((1, 2, 1, 2)[i]):
            x, dep = r.uniform(0.14, 0.86) * n, r.uniform(14, 40)
            u = np.arange(n) - x
            lean = r.uniform(1.6, 4.0)
            u = np.where(u > 0, u * lean, u) if r.random() < 0.5 else np.where(u < 0, u * lean, u)
            w = np.maximum(w, w + dep * np.clip(1 - np.abs(u) / (dep * r.uniform(0.35, 0.6)), 0, 1) ** 1.5)
        edge = np.minimum(edge, d - (w[None, :] if i < 2 else w[:, None]))
    # 네 귀퉁이는 닳아서 둥글다
    for sx in (0, 1):
        for sy in (0, 1):
            x, y = (W - 1 - XX if sx else XX) - 20, (H - 1 - YY if sy else YY) - 20
            q = (46, 30, 34, 58)[sx * 2 + sy]
            edge = np.where((x < q) & (y < q), np.minimum(edge, q - np.hypot(np.minimum(x - q, 0), np.minimum(y - q, 0)) + 3 * noise(340 + sx * 2 + sy, shape, 9, 9)), edge)
    # 살짝 운 종이와 접었던 자국. 접힌 데는 빛보다 닳은 색으로 보인다
    hgt = 30 * fbm(70, shape, 260, 3)
    crease = np.zeros(shape, np.float32)
    for k, d in enumerate((XX - W * 0.345 - 6 * noise(71, shape, 160, 160), XX - W * 0.668 - 5 * noise(72, shape, 190, 190), YY - H * 0.512 - 6 * noise(73, shape, 170, 170))):
        on = 0.45 + 0.55 * ss(-1.0, 1.0, fbm(74 + k, shape, 60, 3))
        crease = np.maximum(crease, np.exp(-(d / 1.8) ** 2) * on)
        hgt -= 3.0 * np.exp(-(d / 13) ** 2)
    c *= np.clip(light(hgt, 0.30), 0.80, 1.16)[..., None]
    c *= (1 - 0.20 * crease)[..., None] ** np.array([0.8, 1.0, 1.25])
    # 물에 번진 얼룩
    stain = np.zeros(shape, np.float32)
    for x, y, q in ((0.03, 0.83, 150), (0.99, 0.10, 120), (0.70, 1.0, 105), (0.17, 0.0, 95)):
        d = np.hypot(XX - x * W, YY - y * H) + 16 * fbm(int(q), shape, 60, 3)
        stain += 0.10 * ss(q, q - 60, d) + 0.13 * np.exp(-((d - q) / 4.5) ** 2) * ss(-0.8, 0.8, fbm(int(q) + 7, shape, 70, 2))
    c *= (1 - np.clip(stain, 0, 0.5))[..., None] ** np.array([0.75, 1.0, 1.35])
    # 손때와 그을음: 가장자리로 갈수록 짙어지되 곳마다 다르다
    grime = ss(-1.2, 1.6, fbm(80, shape, 200, 3))
    e = np.maximum(edge + 5 * fbm(81, shape, 24, 3), 0)
    c *= np.maximum(1 - (0.10 + 0.38 * grime) * np.exp(-e / 30) - (0.12 + 0.42 * grime ** 2) * np.exp(-e / 6), 0.05)[..., None] ** np.array([0.75, 1.0, 1.3])
    c *= (1 + 0.10 * np.exp(-((np.maximum(edge, 0) - 1.2) / 1.2) ** 2) * (1 - grime))[..., None]  # 해진 섬유의 밝은 단면
    # 지도 둘레의 잉크: 가늘고, 바래고, 끊긴다
    ink = np.array([84, 56, 36], np.float32)
    win = window()
    shake = win + 1.6 * noise(90, shape, 70, 70) + 0.5 * noise(92, shape, 9, 9)
    wear = np.clip(0.62 + 0.30 * fbm(91, shape, 70, 4), 0.12, 1)

    def draw(g):
        nonlocal c
        c = c * (1 - g[..., None]) + ink * g[..., None]

    for at, w in ((13, 1.6), (22, 2.6)):
        draw(np.clip(w / 2 + 0.6 - np.abs(shake - at), 0, 1) * 0.85 * wear)
    x0, y0, w, h = WIN
    side = (XX > x0 - 13) & (XX < x0 + w + 13)
    along = np.where(side, (XX - x0) / (w / 32), (YY - y0) / (h / 32))
    near = np.abs(along - np.round(along)) * (w / 32)
    mark = np.where(np.round(along) % 4 == 0, 22, 18)   # 눈금: 넷마다 하나가 길다
    corner = ((XX < x0 - 13) | (XX > x0 + w + 13)) & ((YY < y0 - 13) | (YY > y0 + h + 13))
    draw(np.clip(1.5 - near, 0, 1) * ((shake > 13) & (shake < mark) & ~corner) * 0.8 * wear)
    solid = np.clip(edge + 0.5, 0, 1)
    # 들려서 말린 귀퉁이 하나 (오른쪽 아래)
    x, y = W - 1 - XX, H - 1 - YY
    t = x * 0.80 + y * 1.17 + 5 * noise(95, shape, 90, 90)
    off = x * 1.17 - y * 0.80
    size, deep = 104.0, 52 - 0.0042 * (off + 6) ** 2 + 2.0 * noise(96, shape, 14, 14)
    flap = (t > size) & (t < size + deep)
    c *= (1 - 0.34 * np.exp(-np.maximum(t - size - np.maximum(deep, 0), 0) / 15) * ss(0, 30, deep) * (t > size))[..., None]
    u = np.clip((t - size) / np.maximum(deep, 1), 0, 1)
    back = (np.array([200, 176, 134], np.float32) + fbm(97, shape, 50, 3)[..., None] * 7 + noise(98, shape, 1.5, 1.5)[..., None] * 3) * (0.70 + 0.42 * np.sin(np.pi * np.clip(0.12 + 0.72 * u, 0, 1)))[..., None]
    back *= (1 - 0.30 * np.exp(-np.maximum(size + deep - t, 0) / 4))[..., None]
    c = np.where(flap[..., None], back, c)
    solid = np.where(t < size, 0, solid)
    # 안쪽: 물감이 종이에 스며 가장자리가 고르지 않고, 종이의 결과 접힌 자국이 지도 위에도 옅게 비친다
    bleed = win + 3.0 * fbm(99, shape, 34, 4) + 1.2 * noise(100, shape, 3, 3)
    over = ss(-9, 5, bleed)
    dim = np.clip(0.22 * crease + 0.05 * ss(-0.5, 2.0, fbm(21, shape, 60, 4)) + 0.10 * np.exp(np.minimum(win, 0) / 26), 0, 0.4)
    shade = ndimage.gaussian_filter(np.roll(solid, (12, 4), (0, 1)), 12) * 0.5 * (win > 0)
    a = solid * np.where(win > 5, 1, over)
    s_ = np.where(win <= 5, dim, shade) * (1 - a)
    al = a + s_
    rgb = c * (a / np.maximum(al, 1e-4))[..., None] + np.array([46, 30, 18]) * (s_ / np.maximum(al, 1e-4))[..., None] * (win <= 5)[..., None]
    im = Image.fromarray(np.dstack([rgb, al * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    im.save(out / "frame-sea.png", optimize=True)
    print("frame-sea.png", im.size, "%.2f MB" % ((out / "frame-sea.png").stat().st_size / 1e6))


def frame_farm(out):
    use("farm")
    # 널 넷: 위아래의 널이 옆의 널을 덮는다
    x0, y0, w, h = WIN
    flat = (YY < y0) | (YY > H - y0)
    c = np.empty((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    for k, (mask, sx, sy) in enumerate([(~flat, 1.5, 90), (flat, 90, 1.5)]):
        warp = noise(90 + k, (H, W), 240, 240) * 0.8
        g = noise(100 + k, (H, W), sx, sy) * 0.6 + noise(110 + k, (H, W), sx * 3, sy * 4) * 0.8 + 0.5 * np.sin((XX if k == 0 else YY) / 6.5 + warp * 5)
        col = np.array([104, 80, 56], np.float32) + g[..., None] * np.array([12, 10, 8]) + warp[..., None] * np.array([8, 7, 5])
        c = np.where(mask[..., None], col, c) if k else col
        hgt = np.where(mask, g * 0.55, hgt)
    out_d = np.minimum(np.minimum(XX, W - 1 - XX), np.minimum(YY, H - 1 - YY)) - 12 - 2.5 * noise(120, (H, W), 40, 40)
    win = window()
    hgt += 11 * ss(0, 14, out_d) + 9 * ss(0, 12, win)
    seam = np.where(flat, np.minimum(np.abs(YY - y0), np.abs(YY - (H - y0))), 99.0) * ((XX < x0) | (XX > x0 + w)) + 99 * ((XX >= x0) & (XX <= x0 + w))
    hgt -= 5 * np.exp(-(seam / 3.0) ** 2)
    # 새긴 꼰 무늬: 바탕을 파내고 가닥을 남긴다
    x_in = np.minimum(XX, W - 1 - XX) - x0 / 2
    y_in = np.minimum(YY, H - 1 - YY) - y0 / 2
    off = np.where(flat, np.abs(y_in), np.abs(x_in))
    run = np.where(flat, np.minimum(XX - x0 - 6, W - x0 - 6 - XX), np.minimum(YY - y0 - 18, H - y0 - 18 - YY))
    bed = ss(0, 6, 34 - off + 1.5 * noise(140, (H, W), 50, 50)) * ss(0, 5, run)
    b = border(20, 9.5, 112, 1.0) * bed
    crack = np.exp(-(noise(160, (H, W), 150, 5) / 0.022) ** 2) * flat + np.exp(-(noise(161, (H, W), 5, 150) / 0.022) ** 2) * ~flat
    crack *= ss(0.4, 1.5, fbm(162, (H, W), 170, 2)) * (win > 6)
    hgt += -5.5 * bed + 8.5 * b * (1 + 0.12 * noise(163, (H, W), 12, 12)) + 0.9 * noise(164, (H, W), 6, 6) - 3.5 * crack
    lum = light(ndimage.gaussian_filter(hgt, 0.8), 0.55)
    c *= np.clip(0.18 + 0.80 * lum, 0.35, 1.38)[..., None]
    c *= (1 - 0.45 * crack)[..., None]
    c *= np.clip(0.92 + 0.13 * fbm(165, (H, W), 140, 4), 0.6, 1.2)[..., None]  # 비바람에 바랜 얼룩
    c *= (1 - 0.30 * np.exp(-np.maximum(out_d, 0) / 9))[..., None]
    c *= (1 - 0.42 * bed * (1 - ss(0.02, 0.3, b)))[..., None]                    # 파낸 바닥은 그을음이 껴 어둡다
    c *= (1 + 0.08 * bed * ss(0.3, 0.8, b))[..., None]
    c *= (1 - 0.5 * np.exp(-(seam / 3.0) ** 2))[..., None]
    # 귀퉁이의 쇠못
    r, _, dx, dy = corners()
    for ax, ay in ((-26, 3), (28, -2)):
        d = np.hypot(dx - ax, dy - ay)
        dome = np.sqrt(np.clip(1 - (d / 13) ** 2, 0, 1))
        iron = (np.array([64, 58, 54], np.float32) + 14 * np.clip(noise(131, (H, W), 5, 5), 0, 3)[..., None] * np.array([1.0, 0.55, 0.3])) * np.clip(0.3 + 0.7 * light(dome * 9, 0.8) + 0.08 * noise(130, (H, W), 2.5, 2.5), 0.25, 1.6)[..., None]
        c *= (1 - 0.45 * np.exp(-np.maximum(np.hypot(dx - ax - 3, dy - ay - 5) - 12, 0) / 5))[..., None]
        c = np.where((d < 13)[..., None], iron, c)
    finish(c, np.clip(out_d + 0.5, 0, 1), "frame-farm.png", out, 20.0, 0.55)


def frame_town(out):
    use("town")
    shape = (H, W)
    cell = noise(200, shape, 3.2, 3.2) + 0.6 * noise(201, shape, 7, 7)
    c = np.empty(shape + (3,), np.float32)
    c[:] = (112, 30, 26)
    c += fbm(205, shape, 220)[..., None] * np.array([10, 4, 3])
    out_d = 12.0
    rad = 30
    qx = np.maximum(np.abs(XX - (W - 1) / 2) - ((W - 1) / 2 - out_d - rad), 0)
    qy = np.maximum(np.abs(YY - (H - 1) / 2) - ((H - 1) / 2 - out_d - rad), 0)
    d_out = np.where((qx > 0) & (qy > 0), rad - np.hypot(qx, qy), rad - np.maximum(qx, qy))
    win = window()
    hgt = cell * 0.35 + 12 * ss(0, 16, d_out) + 8 * ss(0, 10, win)
    b = border(17, 6.6, 98)
    gold = ss(0.06, 0.16, b)
    for at, wd in ((12, 5), (21, 2.5)):
        gold = np.maximum(gold, np.clip(wd / 2 + 0.5 - np.abs(win - at), 0, 1))
        gold = np.maximum(gold, np.clip(wd / 2 + 0.5 - np.abs(d_out - at - 4), 0, 1))
    r, th, dx, dy = corners()
    r = r / 0.80
    boss = r < 62
    gold *= ~(r < 66)
    hgt += 7 * b - 2.0 * gold
    lum = np.clip(light(ndimage.gaussian_filter(hgt, 0.7), 0.6), 0.35, 1.9)
    leaf = np.array([206, 160, 74], np.float32) * (1 + 0.10 * noise(210, shape, 5, 5) - 0.35 * ss(0.8, 2.2, noise(211, shape, 9, 9)))[..., None]
    c = c * (1 - gold[..., None]) + leaf * gold[..., None]
    c *= lum[..., None]
    # 청동 귀퉁이: 여덟 잎의 둥근 장식
    pet = 44 + 9 * np.cos(8 * th)
    dome = 20 * np.sqrt(np.clip(1 - (r / 64) ** 2, 0, 1)) + 6 * ss(4, -4, r - pet) + 9 * np.sqrt(np.clip(1 - (r / 19) ** 2, 0, 1))
    dome += 4 * np.exp(-((r - 56) / 3.5) ** 2)
    br = np.array([168, 118, 58], np.float32) * np.clip(light(dome, 0.9), 0.3, 2.1)[..., None] * (1 + 0.05 * noise(220, shape, 4, 4))[..., None]
    c *= (1 - 0.5 * np.exp(-np.maximum(np.hypot(dx - 3, dy - 6) - 48, 0) / 7))[..., None]
    c = np.where(boss[..., None], br, c)
    finish(c, np.clip(d_out + 0.5, 0, 1), "frame-town.png", out, 18.0, 0.55)


def chart(out):
    import offshore as O
    n = GEO["sea"][1][2]
    m = SEA["w"] / n
    im = O.paint(SEA["x0"], -SEA["z0"], m, n, n)  # 미니맵의 그림과 같은 함수라서 색이 이어진다
    im.save(out / "sea-chart.png", optimize=True)
    print("sea-chart.png", im.size, "%.2f m/화소, %.2f MB" % (m, (out / "sea-chart.png").stat().st_size / 1e6))


def icons(out):
    n, k = 128, 4
    N = n * k
    cols = 8
    sheet = Image.new("RGBA", (cols * n, math.ceil(len(ICONS) / cols) * n))
    U = N / 100.0

    def glyph(name):
        im = Image.new("L", (N, N), 0)
        d = ImageDraw.Draw(im)
        P = lambda *q: [(x * U, y * U) for x, y in q]  # noqa: E731
        poly = lambda *q, f=255: d.polygon(P(*q), fill=f)  # noqa: E731
        ln = lambda *q, w=5, f=255: d.line(P(*q), fill=f, width=round(w * U), joint="curve")  # noqa: E731
        el = lambda x, y, r, r2=None, f=255: d.ellipse([(x - r) * U, (y - (r2 or r)) * U, (x + r) * U, (y + (r2 or r)) * U], fill=f)  # noqa: E731
        if name in ("home", "house"):
            poly((24, 52), (50, 27), (76, 52), (70, 52), (70, 72), (30, 72), (30, 52))
            ln((44, 28), (56, 40), w=4); ln((56, 28), (44, 40), w=4)  # noqa: E702
            poly((44, 72), (44, 57), (56, 57), (56, 72), f=0)
        elif name in ("ship", "boat", "sail", "jetty"):
            top = 26 if name == "ship" else 30
            poly((24, 58), (32, 68), (68, 68), (76, 58), (74, 72), (64, 78), (36, 78), (26, 72))
            ln((25, 60), (21, 48), (26, 43), w=4); ln((75, 60), (79, 48), (74, 43), w=4)  # noqa: E702
            ln((50, 66), (50, top - 3), w=3.5)
            poly((31, top + 2), (69, top + 2), (66, 55), (34, 55))
            if name == "ship":
                for x in (38, 50, 62): poly((x - 3, top + 2), (x + 3, top + 2), (x + 2.6, 55), (x - 2.6, 55), f=0)  # noqa: E701
            if name == "boat": d.rectangle([28 * U, 22 * U, 72 * U, 57 * U], fill=0); ln((36, 70), (18, 40), w=4); ln((64, 70), (82, 40), w=4); el(50, 45, 8); poly((40, 66), (43, 53), (57, 53), (60, 66))  # noqa: E701,E702
        elif name == "tour":
            for i in range(8):
                a = math.pi * i / 4
                r = 29 if i % 2 == 0 else 17
                t = (50 + r * math.sin(a), 50 - r * math.cos(a))
                for s, f in ((-1, 255), (1, 120)):
                    b = a + s * math.pi / 8
                    poly((50, 50), t, (50 + 9 * math.sin(b), 50 - 9 * math.cos(b)), f=f)
        elif name == "fish":
            el(47, 50, 22, 12); poly((63, 50), (80, 37), (76, 50), (80, 63)); el(35, 47, 2.6, f=0); ln((45, 41), (48, 50), (45, 59), w=2.5, f=0)  # noqa: E702
        elif name in PEOPLE:
            # 가슴 위의 윤곽. 아내는 땋은 머리, 영주의 아내는 관과 푼 머리로 구분한다
            el(50, 41, 10, 11.5)
            sh = [(24, 77), (26, 67), (33, 60), (43, 56), (45, 50)]
            poly(*sh, *[(100 - x, y) for x, y in reversed(sh)])
            if name == "wife":
                el(50, 37, 12.5, 11)
                for s in (-1, 1):
                    for i in range(4): el(50 + s * (12.5 + i * 0.7), 43 + i * 6, 3.6, 4)  # noqa: E701
            if name == "lady":
                for s in (-1, 1):  # 어깨까지 푼 머리: 목의 양옆에 틈을 두어 얼굴이 둥글게 읽힌다
                    poly(*[(50 + s * (x - 50), y) for x, y in ((57, 32), (62.5, 36), (64.5, 46), (68, 56), (66, 61), (60, 60), (60.5, 50))])
                ln((38, 32.5), (62, 32.5), w=2.6, f=0)
                poly((38.5, 31), (36, 19.5), (43.5, 25), (50, 16.5), (56.5, 25), (64, 19.5), (61.5, 31))
        elif name == "well":
            ln((33, 58), (33, 28), w=5); ln((67, 58), (67, 28), w=5); ln((28, 32), (72, 32), w=5); ln((50, 32), (50, 46), w=2.5); poly((44, 45), (56, 45), (54, 54), (46, 54))  # noqa: E702
            poly((27, 58), (73, 58), (69, 76), (31, 76)); ln((29, 67), (71, 67), w=2, f=0)  # noqa: E702
        elif name == "store":
            poly((25, 46), (50, 24), (75, 46)); poly((31, 49), (69, 49), (69, 68), (31, 68)); ln((36, 68), (36, 77), w=5); ln((64, 68), (64, 77), w=5); ln((44, 50), (44, 68), w=2, f=0); ln((56, 50), (56, 68), w=2, f=0)  # noqa: E702
        elif name == "bridge":
            ln((22, 58), (36, 47), (64, 47), (78, 58), w=7)
            for x in (30, 43, 57, 70): ln((x, 50), (x, 36), w=3.5)  # noqa: E701
            ln((25, 42), (38, 34), (62, 34), (75, 42), w=3.5); ln((26, 70), (37, 66), (48, 70), (59, 66), (74, 70), w=3.5)  # noqa: E702
        elif name == "grain":  # 보리 이삭 하나: 두 줄로 붙은 낟알과 길게 뻗은 까끄라기
            ln((50, 83), (50, 60), w=3.6)
            for i in range(4):     # 까끄라기
                for s in (-1, 1):
                    ln((50 + s * 7, 60 - i * 9.5), (50 + s * (19 - i * 2.6), 37 - i * 6.5), w=2.0)
            ln((50, 30), (50, 12), w=2.0)

            def seed(x, y, k, f, g):  # 끝이 뾰족한 낟알
                t = np.linspace(0, math.pi, 14)
                q = [(3.9 * math.sin(v) ** 0.85, -7.4 * math.cos(v)) for v in t] + [(-3.9 * math.sin(v) ** 0.85, 7.4 * math.cos(v)) for v in t]
                poly(*[(x + g * (u * math.cos(k) - v * math.sin(k)), y + g * (u * math.sin(k) + v * math.cos(k))) for u, v in q], f=f)

            todo = [(50 + s * 5.2, 62 - i * 9.5, s * 0.50) for i in range(4) for s in (-1, 1)] + [(50, 26, 0.0)]
            for q in todo:         # 낟알 둘레를 비워 하나하나 떨어져 보이게 한다
                seed(*q, 0, 1.32)
                seed(*q, 255, 1.0)
        elif name == "leaf":
            for a in (-50, 0, 50):
                b = math.radians(a)
                q = [(50 + 36 * v * math.sin(b) + s * 9 * math.sin(math.pi * v) * math.cos(b), 72 - 42 * v * math.cos(b) + s * 9 * math.sin(math.pi * v) * math.sin(b)) for s, vs in ((1, np.linspace(0, 1, 12)), (-1, np.linspace(1, 0, 12))) for v in vs]
                poly(*q)
        elif name in ("pig", "sheep"):
            if name == "sheep":
                for x, y in ((36, 47), (46, 41), (57, 42), (64, 50), (56, 57), (44, 58), (35, 55), (50, 50)): el(x, y, 9)  # noqa: E701
                el(74, 45, 6.5, 8)
            else:
                el(47, 51, 22, 14); el(69, 49, 10); d.rectangle([76 * U, 47 * U, 82 * U, 54 * U], fill=255); poly((62, 42), (64, 32), (71, 39)); ln((26, 47), (20, 42), (24, 38), w=3)  # noqa: E702
            for x in (35, 42, 55, 62): ln((x, 58), (x, 73), w=5)  # noqa: E701
        elif name == "smoke":
            poly((28, 54), (50, 38), (72, 54)); poly((34, 55), (66, 55), (66, 76), (34, 76)); poly((45, 76), (45, 62), (55, 62), (55, 76), f=0); ln((50, 36), (45, 30), (54, 25), (48, 18), w=4)  # noqa: E702
        elif name == "sword":
            for s in (-1, 1):
                X = lambda x: 50 + s * (x - 50)  # noqa: E731,B023
                ln((X(30), 26), (X(64), 66), w=6); ln((X(68), 56), (X(54), 69), w=5); ln((X(62), 64), (X(71), 75), w=5)  # noqa: E702
        elif name == "hay":
            poly((26, 74), (30, 52), (40, 36), (50, 28), (60, 36), (70, 52), (74, 74)); ln((50, 30), (50, 20), w=4)  # noqa: E702
            for a, b in (((36, 68), (42, 50)), ((50, 70), (50, 46)), ((64, 68), (58, 50))): ln(a, b, w=2.4, f=0)  # noqa: E701
        elif name == "rack":
            ln((26, 34), (74, 34), w=4.5); ln((24, 76), (32, 28), (40, 76), w=4); ln((60, 76), (68, 28), (76, 76), w=4)  # noqa: E702
            for x in (42, 50, 58): el(x, 48, 3.6, 10); poly((x - 4, 62), (x, 55), (x + 4, 62))  # noqa: E701,E702
        elif name == "pin":
            el(50, 42, 17); poly((35, 50), (65, 50), (50, 77)); el(50, 42, 7, f=0)  # noqa: E702
        return im

    yy, xx = np.mgrid[:N, :N] / U
    r = np.hypot(xx - 50, yy - 50)
    for i, name in enumerate(ICONS):
        g = np.asarray(glyph(name), np.float32) / 255
        seal = name in SEALS
        th = np.arctan2(yy - 50, xx - 50)
        R = 43 + (1.3 * np.sin(3 * th + 1) + 0.9 * np.sin(5 * th) if seal else 0)
        a = np.clip((R - r) * U / 2 + 0.5, 0, 1)
        if seal:  # 밀랍: 가장자리가 두툼하고, 그림이 솟아 있다
            hgt = 60 * ss(0, 7, R - r) - 26 * ss(6.5, 9, R - r) + 26 * ndimage.gaussian_filter(g, 3)
            c = np.array(SEALS[name], np.float32) * np.clip(light(ndimage.gaussian_filter(hgt, 2.5), 0.30), 0.4, 1.8)[..., None]
            c = c * (1 - 0.75 * g[..., None]) + np.array([250, 226, 190], np.float32) * 0.75 * g[..., None]
        else:     # 뼈로 깎은 패
            c = np.empty((N, N, 3), np.float32)
            c[:] = (232, 180, 72) if name in PEOPLE else (238, 224, 192)
            c *= (1 - 0.18 * ss(30, 43, r))[..., None]
            ring = np.clip((r - 38.5) * U / 2, 0, 1)
            c = c * (1 - ring[..., None]) + np.array([62, 40, 26], np.float32) * ring[..., None]
            c = c * (1 - g[..., None]) + np.array([62, 40, 26], np.float32) * g[..., None]
        sh = ndimage.gaussian_filter(np.roll(a, (10, 4), (0, 1)), 12) * 0.55
        al = a + sh * (1 - a)
        cell = Image.fromarray(np.dstack([c * (a / np.maximum(al, 1e-4))[..., None], al * 255]).clip(0, 255).astype(np.uint8), "RGBA").resize((n, n), Image.LANCZOS)
        sheet.paste(cell, ((i % cols) * n, (i // cols) * n))
    sheet.save(out / "map-icons.png", optimize=True)
    print("map-icons.png", sheet.size)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = next((a[7:].split(",") for a in sys.argv if a.startswith("--only=")), ["frames", "chart", "icons"])
    out = Path(args[0]) if args else HERE.parent / "results" / "ui"
    out.mkdir(parents=True, exist_ok=True)
    if "frames" in only:
        for f in (frame_sea, frame_farm, frame_town):
            if "sea" not in only or f is frame_sea:
                f(out)
    if "chart" in only:
        chart(out)
    if "icons" in only:
        icons(out)
    json.dump(dict(note="pipeline/ui/map_art.py가 만든다", frames={k: dict(size=v[0], window=v[1]) for k, v in GEO.items()}, sea=SEA, icons=ICONS), open(out / "map-art.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
