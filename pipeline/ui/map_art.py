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
GEO = {"farm": ((2400, 1360), (160, 140, 2080, 1080)), "town": ((2400, 1360), (160, 140, 2080, 1080)), "sea": ((1424, 1360), (140, 108, 1144, 1144))}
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
         "rack", "sail", "pin"]
SEALS = {"home", "ship", "boat", "tour", "sail"}  # 누르면 물어보는 것은 붉은 밀랍 도장으로 그린다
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


def border(amp, wide, step):
    """틀의 네 변을 따라 도는 꼰 무늬의 높이와, 변의 가운데 줄에서 벗어난 거리."""
    x0, y0, w, h = WIN
    cx, cy = x0 / 2, y0 / 2
    top = np.minimum(YY, H - 1 - YY) - cy
    side = np.minimum(XX, W - 1 - XX) - cx
    lx, ly = W - 2 * x0, H - 2 * y0
    a = np.where((XX > x0) & (XX < W - x0), braid(XX - x0, top, lx, amp, wide, round(lx / step)), 0)
    b = np.where((YY > y0) & (YY < H - y0), braid(YY - y0, side, ly, amp, wide, round(ly / step)), 0)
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


def frame_sea(out):
    use("sea")
    shape = (H, W)
    c = paper(shape)
    r = np.random.default_rng(5)
    # 찢긴 가장자리: 네 변이 따로 울퉁불퉁하고, 군데군데 깊이 찢겼다
    edge = np.full(shape, 1e4, np.float32)
    for i, (d, t, n) in enumerate(((YY, XX, W), (H - 1 - YY, XX, W), (XX, YY, H), (W - 1 - XX, YY, H))):
        w = 26 + 9 * noise(41 + i, (1, n), 90, 1)[0] + 4.5 * noise(51 + i, (1, n), 16, 1)[0] + 2.0 * noise(61 + i, (1, n), 4, 1)[0]
        for _ in range(4):
            x, dep, wid = r.uniform(0.12, 0.88) * n, r.uniform(16, 34), r.uniform(5, 13)
            u = np.arange(n) - x
            w = w + dep * np.clip(1 - np.abs(u + 0.25 * np.abs(u)) / wid, 0, 1) ** 0.8
        edge = np.minimum(edge, d - (w[None, :] if n == W and i < 2 else w[:, None]))
    # 울고 접힌 자리: 높이를 만들어 비춘다
    hgt = 26 * fbm(70, shape, 150, 4) + 7 * noise(75, shape, 90, 22) + 7 * noise(76, shape, 22, 90)
    for d in (XX - W * 0.36 - 5 * np.sin(YY / 120), XX - W * 0.69 + 4 * np.sin(YY / 90), YY - H * 0.47 - 5 * np.sin(XX / 110)):
        hgt -= 6 * np.exp(-(d / 5) ** 2)
        c *= (1 - 0.10 * np.exp(-(d / 3) ** 2))[..., None]
    hgt += 9 * ss(26, 0, edge) * (1 + 0.5 * noise(77, shape, 30, 30))  # 가장자리가 들렸다
    c *= np.clip(light(hgt, 0.34), 0.62, 1.32)[..., None]
    # 물에 번진 얼룩: 안보다 테두리가 짙다
    for x, y, q in ((0.06, 0.80, 120), (0.93, 0.16, 90), (0.62, 0.985, 110), (0.25, 0.02, 80)):
        d = np.hypot(XX - x * W, (YY - y * H) * 1.1) + 9 * noise(int(q), shape, 26, 26)
        c *= (1 - 0.09 * ss(q, q - 14, d) - 0.17 * np.exp(-((d - q) / 5) ** 2))[..., None] ** np.array([0.7, 1.0, 1.4])
    # 그을음
    burn = np.maximum(edge, 0) * (1 + 0.35 * noise(80, shape, 45, 45))
    burn = np.maximum(burn, 0)
    c *= np.maximum(1 - 0.72 * np.exp(-burn / 7) - 0.26 * np.exp(-burn / 34), 0.02)[..., None] ** np.array([0.75, 1.0, 1.3])
    # 지도 둘레의 잉크 눈금. 손으로 그은 듯 조금 흔들린다
    ink = np.array([58, 36, 22], np.float32)
    win = window()
    shake = win + 0.9 * noise(90, shape, 40, 40)
    wear = np.clip(0.88 + 0.20 * fbm(60, shape, 26, 3), 0.35, 1)

    def line(at, w, k):
        nonlocal c
        g = np.clip(w / 2 + 0.5 - np.abs(shake - at), 0, 1) * k * wear
        c = c * (1 - g[..., None]) + ink * g[..., None]

    line(4, 5, 0.92)
    line(20, 2.5, 0.8)
    line(25, 3.5, 0.85)
    x0, y0, w, h = WIN
    along = np.where((XX > x0 - 3) & (XX < x0 + w + 3), (XX - x0) / (w / 26), (YY - y0) / (h / 26))
    corner = ((XX < x0) | (XX > x0 + w)) & ((YY < y0) | (YY > y0 + h))
    g = ((np.floor(along) % 2 == 0) & (shake > 7) & (shake < 18.5) & ~corner) * 0.78 * wear
    c = c * (1 - g[..., None]) + ink * g[..., None]
    # 귀퉁이의 매듭: 고리 넷을 엮은 무늬
    im = Image.new("L", (W * 2, H * 2), 0)
    d = ImageDraw.Draw(im)
    for cx in (x0 - 13, x0 + w + 13):
        for cy in (y0 - 13, y0 + h + 13):
            for a in range(4):
                qx, qy = cx + 8 * math.cos(math.pi * (a / 2 + 0.25)), cy + 8 * math.sin(math.pi * (a / 2 + 0.25))
                d.ellipse([(qx - 8) * 2, (qy - 8) * 2, (qx + 8) * 2, (qy + 8) * 2], outline=255, width=5)
    g = np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255 * 0.9
    c = c * (1 - g[..., None]) + ink * g[..., None]
    solid = np.clip(edge + 0.5, 0, 1)
    # 접힌 귀퉁이 (왼쪽 위, 오른쪽 아래): 뒷면이 넘어와 그늘을 드리운다
    for flip, size in ((False, 118), (True, 134)):
        x, y = (W - 1 - XX, H - 1 - YY) if flip else (XX, YY)
        s_ = x * 0.92 + y * 1.08 + 3.5 * noise(95, shape, 50, 50)
        off = np.abs(x * 1.08 - y * 0.92)
        flap = (s_ > size) & (s_ < size * 1.74 - 0.62 * off + 3 * noise(96, shape, 9, 9))
        c *= (1 - 0.42 * np.exp(-np.maximum(s_ - (size * 1.74 - 0.62 * off), 0) / 11) * ((s_ > size) & (off < size * 1.25)))[..., None]
        u = np.clip((s_ - size) / (size * 0.74), 0, 1)
        back = paper(shape, 33) * (np.array([0.93, 0.89, 0.82]) * (0.66 + 0.46 * np.maximum(np.sin(np.pi * np.clip(u * 1.25, 0, 1)), 0) ** 0.8)[..., None])
        rim = size * 1.74 - 0.62 * off - s_
        back *= (1 - 0.45 * np.exp(-np.maximum(rim, 0) / 5))[..., None]
        c = np.where(flap[..., None], back, c)
        solid = np.where(s_ < size, 0, np.where(flap, 1, solid))
    finish(c, solid, "frame-sea.png", out, 14.0, 0.30)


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
        col = np.array([116, 82, 50], np.float32) + g[..., None] * np.array([12, 10, 8]) + warp[..., None] * np.array([8, 7, 5])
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
    bed = ss(0, 5, 41 - off) * ss(0, 5, run)
    b = border(24, 11.5, 128) * bed
    hgt += -8 * bed + 13 * b
    lum = light(ndimage.gaussian_filter(hgt, 0.8), 0.55)
    c *= np.clip(lum, 0.35, 1.7)[..., None]
    c *= (1 - 0.50 * bed * (1 - ss(0.02, 0.3, b)))[..., None]                    # 파낸 바닥은 그을음이 껴 어둡다
    c *= (1 + 0.16 * bed * ss(0.3, 0.8, b))[..., None]
    c *= (1 - 0.5 * np.exp(-(seam / 3.0) ** 2))[..., None]
    # 귀퉁이의 쇠못
    r, _, dx, dy = corners()
    for ax, ay in ((-30, 0), (30, 0)):
        d = np.hypot(dx - ax, dy - ay)
        dome = np.sqrt(np.clip(1 - (d / 17) ** 2, 0, 1))
        iron = np.array([74, 72, 72], np.float32) * np.clip(light(dome * 15, 1.0) + 0.05 * noise(130, (H, W), 3, 3), 0.25, 2.2)[..., None]
        c *= (1 - 0.45 * np.exp(-np.maximum(np.hypot(dx - ax - 3, dy - ay - 5) - 16, 0) / 5))[..., None]
        c = np.where((d < 17)[..., None], iron, c)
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
    b = border(21, 8.0, 118)
    gold = ss(0.06, 0.16, b)
    for at, wd in ((12, 5), (21, 2.5)):
        gold = np.maximum(gold, np.clip(wd / 2 + 0.5 - np.abs(win - at), 0, 1))
        gold = np.maximum(gold, np.clip(wd / 2 + 0.5 - np.abs(d_out - at - 4), 0, 1))
    r, th, dx, dy = corners()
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
    c *= (1 - 0.5 * np.exp(-np.maximum(np.hypot(dx - 3, dy - 6) - 60, 0) / 7))[..., None]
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
        elif name == "person":
            el(50, 34, 10); poly((33, 76), (37, 52), (44, 47), (56, 47), (63, 52), (67, 76))  # noqa: E702
        elif name == "well":
            ln((33, 58), (33, 28), w=5); ln((67, 58), (67, 28), w=5); ln((28, 32), (72, 32), w=5); ln((50, 32), (50, 46), w=2.5); poly((44, 45), (56, 45), (54, 54), (46, 54))  # noqa: E702
            poly((27, 58), (73, 58), (69, 76), (31, 76)); ln((29, 67), (71, 67), w=2, f=0)  # noqa: E702
        elif name == "store":
            poly((25, 46), (50, 24), (75, 46)); poly((31, 49), (69, 49), (69, 68), (31, 68)); ln((36, 68), (36, 77), w=5); ln((64, 68), (64, 77), w=5); ln((44, 50), (44, 68), w=2, f=0); ln((56, 50), (56, 68), w=2, f=0)  # noqa: E702
        elif name == "bridge":
            ln((22, 58), (36, 47), (64, 47), (78, 58), w=7)
            for x in (30, 43, 57, 70): ln((x, 50), (x, 36), w=3.5)  # noqa: E701
            ln((25, 42), (38, 34), (62, 34), (75, 42), w=3.5); ln((26, 70), (37, 66), (48, 70), (59, 66), (74, 70), w=3.5)  # noqa: E702
        elif name == "grain":
            for x, t in ((50, 26), (35, 33), (65, 33)):
                ln((50 + (x - 50) * 0.25, 78), (x, t + 10), w=3)
                for i in range(4):
                    for s in (-1, 1): el(x + s * 4.2, t + 4 + i * 7.5, 3.6, 5)  # noqa: E701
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
            c = np.array([158, 32, 28], np.float32) * np.clip(light(ndimage.gaussian_filter(hgt, 2.5), 0.30), 0.4, 1.8)[..., None]
            c = c * (1 - 0.75 * g[..., None]) + np.array([250, 226, 190], np.float32) * 0.75 * g[..., None]
        else:     # 뼈로 깎은 패
            c = np.empty((N, N, 3), np.float32)
            c[:] = (238, 224, 192)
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
