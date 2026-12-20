"""피요르드 농장의 배치 초안: 지형의 높이를 만들고, 위에서 내려다본 지도로 그린다.

좌표: x = 동쪽(m), y = 북쪽(m). 게임에서는 x는 그대로, z = -y다.
쓰는 법: python3 farm_map.py <out_dir>
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(OUT, exist_ok=True)

X0, X1, Y0, Y1 = -80.0, 80.0, -58.0, 72.0  # 지도의 범위 (m)
PX = 8  # 1 m = 8 px
W, H = int((X1 - X0) * PX), int((Y1 - Y0) * PX)


def ss(a, b, v):
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smooth_noise(seed, xs, ys, wl, amp):
    """좌표의 함수인 부드러운 노이즈: 방향이 다른 사인파 여섯 개의 합."""
    rng = np.random.default_rng(seed)
    z = np.zeros_like(xs, dtype=float)
    for _ in range(6):
        a = rng.uniform(0, math.pi)
        k = 2 * math.pi / (wl * rng.uniform(0.7, 1.3))
        z = z + np.sin(k * (xs * math.cos(a) + ys * math.sin(a)) + rng.uniform(0, 6.3))
    return z / math.sqrt(3) * amp


# ---------------------------------------------------------------- 지형

from scipy.interpolate import PchipInterpolator

def shore(x):
    """물가의 y: 얕은 만. 서쪽에는 바위 곶이 물로 내밀고, 동쪽에는 개울의 삼각주가 있다."""
    return (-31.0 + 2.5 * (x / 50.0) ** 2
            - 13.0 * np.exp(-((x + 64.0) / 11.0) ** 2)
            - 4.0 * np.exp(-((x - 60.0) / 7.0) ** 2))


def stream_x(y):
    """동쪽 개울의 가운뎃줄 x."""
    return 57.0 + 2.5 * np.sin(y / 13.0) + 0.04 * (y + 30)


HOUSE = dict(x=0.0, y=14.0, w=16.24, h=6.24, rot=0.0)
KNOLL = (-64.0, -33.0)
# 물가에서 북쪽으로 잰 거리 d에 따른 높이: 해변, 낮은 둔덕, 아래 단, 위 단, 방목지, 숲 비탈
PROFILE_D = [-60, -25, -10, -3, 0, 10, 26, 40, 54, 62, 80, 88, 98, 115, 160, 250, 400, 700]
PROFILE_H = [-30, -9, -2.2, -0.5, 0, 0.5, 1.7, 2.4, 2.8, 3.5, 5.0, 8.5, 17, 40, 105, 230, 480, 900]
PROFILE = PchipInterpolator(PROFILE_D, PROFILE_H, extrapolate=True)
WALK_D = 78.0  # 이보다 위는 숲 비탈 (가파름)


def heights(xs, ys, with_noise=True):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    d = ys - shore(xs)
    h = PROFILE(np.clip(d, -60, 700))
    # 동쪽 개울이 만든 부채꼴 땅: 조금 낮고 평평하다
    fan = ss(24, 50, xs) * (1 - ss(40, 75, d)) * ss(2, 14, d)
    h = h - 0.7 * fan
    # 서쪽: 바위 곶의 언덕과 그 북쪽의 바위 등성이 (벼랑)
    ang = np.arctan2(ys - KNOLL[1], xs - KNOLL[0])
    r = np.hypot(xs - KNOLL[0], ys - KNOLL[1]) * (1 + 0.12 * np.sin(3 * ang + 1.0) + 0.07 * np.sin(7 * ang))
    h = h + np.where((r < 13.0) & (d > -14), 11.0 * (1 - np.clip(r / 13.0, 0, 1) ** 2.5), 0.0)
    h = h + 15.0 * ss(-53.5, -62.0, xs) * ss(-26, -6, ys)
    # 개울 골짜기: 개울 바닥은 물보다 높고, 위로 갈수록 골이 깊다
    dx = np.abs(xs - stream_x(ys))
    dd = np.maximum(d, 0)
    bed = 0.15 + 0.03 * dd + 0.12 * np.maximum(dd - 60, 0)
    k = ss(1.5, 7.5, dx)
    h = np.where((d > -1) & (h > bed), bed + (h - bed) * k, h)
    # 개울 동쪽: 다시 오르는 비탈 (이웃의 땅)
    h = h + 4.0 * ss(64, 80, xs) * ss(0, 30, d)
    if with_noise:
        n = smooth_noise(3, xs, ys, 45, 0.18) + smooth_noise(5, xs, ys, 14, 0.05)
        h = h + n * ss(2, 10, d) * ss(1.0, 8.0, dx)
    h = np.where(d > 0.5, np.maximum(h, 0.1 + 0.02 * d), h)
    # 집터: 고르게 다진 단 (집 가운데의 높이로)
    hx, hy = xs - HOUSE["x"], ys - HOUSE["y"]
    pad = (1 - ss(10.0, 14.0, np.abs(hx))) * (1 - ss(5.0, 9.0, np.abs(hy)))
    hc = float(PROFILE(HOUSE["y"] - shore(np.array(HOUSE["x"]))))
    h = h * (1 - pad) + hc * pad
    return h, d


jj, ii = np.mgrid[0:H, 0:W]
XS = X0 + (ii + 0.5) / PX
YS = Y1 - (jj + 0.5) / PX
HH, DD = heights(XS, YS)
gy, gx = np.gradient(HH, 1.0 / PX)
SLOPE = np.degrees(np.arctan(np.hypot(gx, gy)))

# ---------------------------------------------------------------- 배치 (Claude가 정한 초안)

def rect(cx, cy, w, h, rot=0.0):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for ux, uy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        pts.append((cx + ux * c - uy * s, cy + ux * s + uy * c))
    return pts


ITEMS = [  # 번호, 이름, 가운데, 크기, 회전, 종류, 묶음 목록에 있는지
    (1, "롱하우스", (0, 14), (16.24, 6.24), 0, "house", "있음"),
    (2, "마당", (-1, 6.5), (20, 6), 0, "yard", ""),
    (3, "텃밭", (-13, 0.5), (12, 8), 0, "garden", "새로"),
    (4, "우물", (7.5, 4.5), (1.6, 1.6), 0, "well", "목록"),
    (5, "장작더미", (10.2, 14), (1.2, 4.5), 0, "wood", "목록"),
    (6, "창고", (16, 19), (4.5, 3.2), 0, "bldg", "목록"),
    (7, "돼지우리", (-25, 14), (10, 8), 0, "pen", "목록"),
    (8, "수련장", (21, 4), (9, 7), 0, "train", "새로"),
    (9, "훈제막", (18, -9), (3.2, 3.2), 0, "bldg", "목록"),
    (10, "보리밭", (36, 6), (20, 14), 4, "field", "새로"),
    (11, "귀리밭", (34, 24), (16, 10), 4, "field2", "새로"),
    (12, "풀밭과 건초더미", (-38, 24), (16, 12), 0, "hay", "목록"),
    (13, "해변 (자갈)", (-22, -27), None, 0, "label", ""),
    (14, "덕장", (-8, -23.5), (16, 1.2), 0, "racks", "목록"),
    (15, "선착장과 작은 배", (7, -33), (2.0, 13), 0, "jetty", "목록"),
    (16, "통", (2.5, -25.5), None, 0, "barrels", "목록"),
    (17, "양 방목지", (-10, 44), None, 0, "label", ""),
    (18, "고분 (곶 위, 나중에 열 곳)", (-64, -33), (8, 8), 0, "mound", "새로"),
]
NAMES = {it[0]: it[1] for it in ITEMS}
DESC = {
    1: "16 × 6 m. 지금의 집 그대로. 긴 쪽이 등고선을 따르고, 문은 남쪽(피요르드)을 본다",
    2: "다진 흙. 문 앞에서 곡식 자루와 통을 둔다",
    3: "12 × 8 m. 바자울로 두른 채소밭 (양배추, 콩, 파)",
    4: "집과 텃밭 사이",
    5: "집의 동쪽 박공 밑. 비를 피한다",
    6: "4.5 × 3.2 m. 돌 위에 띄운 곳간. 곡식과 연장",
    7: "10 × 8 m. 바자울 우리와 비가림 움막, 진흙 웅덩이. 우물과 문에서 떨어진 집의 서쪽",
    8: "9 × 7 m. 연습용 말뚝, 과녁, 장작 패는 받침",
    9: "3.2 × 3.2 m. 물가로 내려가는 길가. 연기가 집에서 멀다",
    10: "20 × 14 m. 개울이 만든 평평한 부채꼴 땅",
    11: "16 × 10 m. 보리밭 위의 둔덕",
    12: "겨울에 먹일 꼴을 베는 풀밭. 건초더미 셋",
    13: "물가에서 8~12 m. 잿빛 자갈과 바위",
    14: "A자 틀 셋, 길이 4 m씩. 물가 바람이 잘 드는 곳",
    15: "길이 13 m, 폭 2 m. 끝의 물 깊이 약 2 m. 배는 길이 6 m",
    16: "선착장 머리와 덕장 옆",
    17: "안쪽 울타리 밖. 양이 풀을 뜯는다. 위로 갈수록 가파르다",
    18: "곶 꼭대기의 무덤. 피요르드가 내려다보인다. 처음에는 벼랑에 막혀 못 간다",
}

INFIELD = [(-46, -14), (-47, 31), (-20, 32), (10, 32), (30, 31.5), (45, 31), (46, 18), (46, -12), (30, -16),
           (12, -17), (4, -17)]  # 안쪽 울타리 (바자울)
GATES = [(6.5, -16.8), (-6, 32)]
PATHS = [
    [(-4.2, 10.4), (-3, 7), (1, 2), (5, -6), (7, -12), (6.5, -18), (7, -24), (7, -26.5)],  # 문 → 선착장
    [(1, 2), (8, 2.5), (15, 2), (25, 3), (31, 5)],  # 마당 → 수련장 → 보리밭
    [(-3, 7), (-12, 7.5), (-19, 10)],  # 마당 → 돼지우리
    [(-9, 9), (-11, 18), (-9, 26), (-6, 32), (-5, 41)],  # 집 서쪽 → 방목지
    [(6.7, -19), (0, -21.5), (-8, -22.3)],  # 문 밖 → 덕장
    [(15, 2), (17, -5), (18, -7.4)],  # 수련장 → 훈제막
    [(8, 15), (12, 18.5), (13.8, 19)],  # 장작더미 → 창고
]
BOUNDARY = None  # 아래에서 지형으로 만든다
START = (-7.0, 5.0)
START_BEARING = 155.0  # 북쪽에서 시계 방향 (도)

# 나무: 숲(가파른 비탈 위)과 개울가, 띄엄띄엄 선 자작나무
rng = np.random.default_rng(7)
TREES = []
for _ in range(2600):
    x, y = rng.uniform(X0, X1), rng.uniform(Y0, Y1)
    h, d = heights(np.array([x]), np.array([y]), False)
    h, d = float(h[0]), float(d[0])
    if h < 0.5:
        continue
    dx = abs(x - float(stream_x(y)))
    p = 0.0
    if d > 83:
        p = 0.55 if h < 160 else 0.0
    if 2.5 < dx < 9 and d > 10:
        p = max(p, 0.5)
    if x > 62 and d > 20:
        p = max(p, 0.4)
    if x < -52 and d > 30:
        p = max(p, 0.35)
    if rng.random() < p:
        TREES.append((x, y, rng.uniform(1.6, 3.0), "pine" if rng.random() < 0.55 else "birch"))
for x, y in [(-12, 23), (-30, 30), (24, 30), (-44, 8), (44, 32), (-20, -12), (30, -14), (-34, -18), (40, -20),
             (52, 8), (-48, 40), (20, 44), (-28, 46)]:
    TREES.append((x, y, 2.6, "birch"))
SHEEP = [(-30, 40), (-26, 43), (-22, 38.5), (-14, 42), (2, 40), (6, 44), (16, 39), (28, 42), (-40, 42), (36, 44)]

# ---------------------------------------------------------------- 걸을 수 있는 범위

# 범위의 테두리: 격자에서 안쪽을 칠하고 윤곽을 딴다
GS = 0.5
gxs = np.arange(X0, X1, GS)
gys = np.arange(Y0, Y1, GS)
GX, GY = np.meshgrid(gxs, gys)
gh, gd = heights(GX, GY, False)
mask = (gd >= 0.6) & (GX <= stream_x(GY) - 8.0) & (gd <= WALK_D) & (GX >= -52.0) & ~(np.hypot(GX - KNOLL[0], GY - KNOLL[1]) < 15.0)
mask = ndimage.binary_opening(mask, iterations=2)
lab, n = ndimage.label(mask)
sizes = ndimage.sum(mask, lab, range(1, n + 1))
mask = lab == (1 + int(np.argmax(sizes)))
# 선착장도 걸을 수 있다
jx0, jx1, jy0, jy1 = 6.0, 8.0, -39.5, -26.0
mask |= (GX >= jx0) & (GX <= jx1) & (GY >= jy0) & (GY <= jy1)
WALK_AREA = float(mask.sum() * GS * GS)
ys_in, xs_in = np.nonzero(mask)
WALK_EXT = (float(gxs[xs_in.min()]), float(gxs[xs_in.max()]), float(gys[ys_in.min()]), float(gys[ys_in.max()]))
# 걸을 수 있는 곳의 비탈
gyy, gxx = np.gradient(gh, GS)
gslope = np.degrees(np.arctan(np.hypot(gxx, gyy)))
# 집터와 선착장은 평평하다
walk_slopes = gslope[mask & ~((GX >= jx0) & (GX <= jx1) & (GY < -26))]
SLOPE_STATS = {p: float(np.percentile(walk_slopes, p)) for p in (50, 90, 99)}
STEEP_SHARE = float((walk_slopes > 8).mean())

# ---------------------------------------------------------------- 그리기

def P(x, y):
    return ((x - X0) * PX, (Y1 - y) * PX)


def land_colour():
    h, d = HH, DD
    col = np.zeros((H, W, 3))
    deep = np.array([52, 68, 80.0])
    shallow = np.array([104, 124, 126.0])
    t = np.clip(-h / 6.0, 0, 1)[..., None]
    water = shallow * (1 - t) + deep * t
    beach = np.array([172, 164, 146.0])
    meadow = np.array([138, 150, 96.0])
    pasture = np.array([152, 154, 108.0])
    rock = np.array([138, 136, 130.0])
    forest = np.array([82, 98, 70.0])
    snow = np.array([226, 228, 230.0])
    col[:] = meadow
    col = np.where((d > 52)[..., None], pasture, col)
    col = np.where(((d > 78) & (HH < 140))[..., None], forest, col)
    col = np.where((HH >= 140)[..., None], rock, col)
    col = np.where((HH >= 420)[..., None], snow, col)
    col = np.where((SLOPE > 34)[..., None] & (HH > 1)[..., None], rock, col)
    col = np.where(((d >= 0) & (d < 11) & (HH < 1.6))[..., None], beach, col)
    # 개울 바닥
    dx = np.abs(XS - stream_x(YS))
    col = np.where(((dx < 3.5) & (d > 6) & (SLOPE > 12))[..., None], np.array([128, 124, 112.0]), col)
    col = np.where(((dx < 1.1) & (d > -2))[..., None], np.array([92, 118, 128.0]), col)
    col = np.where((HH < 0)[..., None], water, col)
    # 언덕 그늘 (북서쪽의 빛)
    az, alt = math.radians(315), math.radians(45)
    sx, sy = math.sin(az), math.cos(az)  # 빛이 오는 쪽 (북서)
    nx, ny, nz = -gx, gy, np.ones_like(gx)
    nl = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    shade = (nx * sx * math.cos(alt) + ny * sy * math.cos(alt) + nz * math.sin(alt)) / nl
    shade = np.where(HH < 0, 1.0, 0.55 + 0.6 * shade)
    col = col * shade[..., None]
    return np.clip(col, 0, 255).astype(np.uint8)


def contours(img):
    a = np.array(img).astype(float)
    for step, alpha, cond in ((1.0, 0.18, (HH > 0) & (HH < 20)), (5.0, 0.35, (HH > 0) & (HH < 40)),
                              (20.0, 0.30, HH >= 20)):
        lv = np.floor(HH / step)
        edge = (lv != np.roll(lv, 1, 0)) | (lv != np.roll(lv, 1, 1))
        e = edge & cond
        a[e] = a[e] * (1 - alpha) + np.array([60, 50, 40.0]) * alpha
    # 물가 선
    lv = HH < 0
    edge = (lv != np.roll(lv, 1, 0)) | (lv != np.roll(lv, 1, 1))
    a[edge] = a[edge] * 0.4 + np.array([40, 50, 60.0]) * 0.6
    return Image.fromarray(a.astype(np.uint8))


def draw_map():
    img = contours(Image.fromarray(land_colour()))
    d = ImageDraw.Draw(img, "RGBA")
    f = ImageFont.truetype(FONT, 15)
    fs = ImageFont.truetype(FONT, 12)
    fb = ImageFont.truetype(FONT, 17)

    def poly(pts, **kw):
        d.polygon([P(*p) for p in pts], **kw)

    def line(pts, **kw):
        d.line([P(*p) for p in pts], **kw)

    # 밭과 마당, 텃밭
    for num, name, (cx, cy), size, rot, kind, _ in ITEMS:
        if kind == "yard":
            poly(rect(cx, cy, *size, rot), fill=(150, 128, 98, 200))
            # 집 둘레의 다진 흙
            poly(rect(HOUSE["x"], HOUSE["y"], HOUSE["w"] + 3, HOUSE["h"] + 3, 0), fill=(140, 120, 92, 160))
        if kind in ("field", "field2", "garden"):
            pts = rect(cx, cy, *size, rot)
            fill = {"field": (196, 174, 112, 235), "field2": (178, 168, 112, 235), "garden": (96, 78, 60, 240)}[kind]
            poly(pts, fill=fill)
            # 밭이랑
            w, h = size
            c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            step = 1.0 if kind != "garden" else 0.9
            v = -h / 2 + step / 2
            while v < h / 2:
                a = (cx - w / 2 * c - v * s, cy - w / 2 * s + v * c)
                b = (cx + w / 2 * c - v * s, cy + w / 2 * s + v * c)
                line([a, b], fill=(120, 100, 64, 120) if kind != "garden" else (60, 110, 60, 200), width=1)
                v += step
            if kind == "garden":
                poly(pts, outline=(120, 96, 64, 255), width=3)
        if kind == "hay":
            for hx, hy in ((-42, 20), (-36, 27), (-33, 19)):
                d.ellipse([P(hx - 1.3, hy + 1.3), P(hx + 1.3, hy - 1.3)], fill=(196, 170, 96, 255),
                          outline=(110, 90, 50, 255))
        if kind == "train":
            poly(rect(cx, cy, *size, rot), fill=(150, 130, 100, 170))
            d.rectangle([P(cx - 2.2, cy + 0.3), P(cx - 1.6, cy - 0.3)], fill=(80, 60, 40, 255))  # 말뚝
            d.ellipse([P(cx + 2.4, cy + 1.6), P(cx + 3.6, cy + 0.4)], fill=(190, 160, 100, 255),
                      outline=(150, 40, 30, 255), width=2)  # 과녁
            d.ellipse([P(cx - 0.3, cy - 2.0), P(cx + 0.7, cy - 3.0)], fill=(120, 90, 60, 255))  # 받침
        if kind == "pen":
            poly(rect(cx, cy, *size, rot), fill=(110, 92, 70, 230))
            poly(rect(cx - 3.2, cy + 2.4, 3.2, 2.6, rot), fill=(108, 104, 96, 255), outline=(60, 50, 40, 255))
            for px_, py_ in ((-24, 12.5), (-22, 15), (-27, 11.5)):
                d.ellipse([P(px_ - 0.6, py_ + 0.35), P(px_ + 0.6, py_ - 0.35)], fill=(170, 130, 120, 255))
        if kind == "mound":
            d.ellipse([P(cx - 4.5, cy + 4.5), P(cx + 4.5, cy - 4.5)], fill=(128, 140, 92, 220),
                      outline=(80, 80, 60, 255), width=2)

    # 길
    for pth in PATHS:
        line(pth, fill=(206, 190, 160, 230), width=int(1.6 * PX), joint="curve")
        line(pth, fill=(176, 156, 122, 255), width=2, joint="curve")

    # 안쪽 울타리 (바자울)
    pts = INFIELD + [INFIELD[0]]  # 닫힌 울타리, 문은 GATES
    for a, b in zip(pts[:-1], pts[1:]):
        L = math.dist(a, b)
        n = max(1, int(L / 1.2))
        for k in range(n):
            t0, t1 = k / n, (k + 0.6) / n
            pa = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            pb = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            gate = any(math.dist(pa, g) < 2.0 for g in GATES)
            if not gate:
                line([pa, pb], fill=(104, 78, 48, 255), width=3)
    for num, name, (cx, cy), size, rot, kind, _ in ITEMS:
        if kind in ("pen", "garden"):
            pts = rect(cx, cy, *size, rot)
            for a, b in zip(pts, pts[1:] + pts[:1]):
                line([a, b], fill=(104, 78, 48, 255), width=3)

    # 건물
    for num, name, (cx, cy), size, rot, kind, _ in ITEMS:
        if kind == "house":
            pts = rect(cx, cy, *size, rot)
            poly(pts, fill=(118, 132, 74, 255), outline=(60, 54, 44, 255), width=3)  # 뗏장 지붕
            line([(cx - size[0] / 2, cy), (cx + size[0] / 2, cy)], fill=(80, 90, 50, 255), width=2)  # 용마루
            dx_ = -4.2
            d.rectangle([P(cx + dx_ - 0.6, cy - size[1] / 2 + 0.1), P(cx + dx_ + 0.6, cy - size[1] / 2 - 0.7)],
                        fill=(50, 36, 24, 255))  # 문
            d.ellipse([P(cx + 0.8 - 0.5, cy + 0.5), P(cx + 0.8 + 0.5, cy - 0.5)], fill=(90, 90, 90, 255))  # 연기 구멍
        if kind == "bldg":
            pts = rect(cx, cy, *size, rot)
            poly(pts, fill=(124, 136, 80, 255), outline=(60, 54, 44, 255), width=2)
        if kind == "well":
            d.ellipse([P(cx - 0.9, cy + 0.9), P(cx + 0.9, cy - 0.9)], fill=(90, 110, 120, 255),
                      outline=(110, 106, 100, 255), width=3)
        if kind == "wood":
            poly(rect(cx, cy, *size, rot), fill=(150, 104, 62, 255), outline=(90, 60, 36, 255))
        if kind == "racks":
            for k in range(3):
                x0 = cx - 6 + k * 6
                line([(x0 - 2, cy), (x0 + 2, cy)], fill=(80, 64, 46, 255), width=4)
                for xx in (x0 - 2, x0 + 2):
                    line([(xx, cy - 0.7), (xx, cy + 0.7)], fill=(80, 64, 46, 255), width=2)
        if kind == "jetty":
            pts = rect(cx, cy, *size, rot)
            poly(pts, fill=(150, 126, 92, 255), outline=(80, 64, 46, 255), width=2)
            for k in range(7):
                yy = cy - size[1] / 2 + k * size[1] / 6
                line([(cx - 1, yy), (cx + 1, yy)], fill=(110, 90, 66, 255), width=1)
            # 배
            bx, by = cx + 2.3, cy - 2.5
            boat = [(bx, by + 3.1), (bx + 0.8, by + 1.6), (bx + 0.85, by - 1.6), (bx, by - 3.1), (bx - 0.85, by - 1.6),
                    (bx - 0.8, by + 1.6)]
            poly(boat, fill=(120, 84, 52, 255), outline=(60, 40, 26, 255), width=2)
        if kind == "barrels":
            for bx, by in ((cx, cy), (cx + 1.0, cy + 0.4), (cx - 9.5, cy + 3.0), (cx - 8.6, cy + 2.6)):
                d.ellipse([P(bx - 0.4, by + 0.4), P(bx + 0.4, by - 0.4)], fill=(120, 88, 56, 255),
                          outline=(60, 44, 30, 255))

    # 나무와 양
    for x, y, r, kind in TREES:
        if not (X0 < x < X1 and Y0 < y < Y1):
            continue
        c = (58, 78, 56, 235) if kind == "pine" else (110, 130, 70, 235)
        d.ellipse([P(x - r, y + r), P(x + r, y - r)], fill=c, outline=(40, 52, 38, 200))
    for x, y in SHEEP:
        d.ellipse([P(x - 0.6, y + 0.4), P(x + 0.6, y - 0.4)], fill=(240, 236, 226, 255), outline=(90, 90, 80, 255))

    # 걸을 수 있는 범위의 테두리 (빨간 점선)
    edge = mask & ~ndimage.binary_erosion(mask)
    ey, ex = np.nonzero(edge)
    for k in range(0, len(ex)):
        x, y = gxs[ex[k]] + GS / 2, gys[ey[k]] + GS / 2
        if (int(x * 2) + int(y * 2)) % 4 < 2:
            px, py = P(x, y)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(200, 40, 40, 255))

    # 처음 자리와 보는 방향
    sx, sy = START
    b = math.radians(START_BEARING)
    fan = [(sx, sy)] + [(sx + 22 * math.sin(b + math.radians(t)), sy + 22 * math.cos(b + math.radians(t)))
                        for t in range(-44, 45, 4)]
    poly(fan, fill=(250, 230, 80, 70), outline=(200, 170, 30, 200))
    # 지금 게임의 범위 (지름 36.4 m의 원): 집과의 자리를 같게 놓았다
    ccx, ccy = HOUSE["x"] - 0.5, HOUSE["y"] - 10.0
    for k in range(0, 360, 6):
        a0, a1 = math.radians(k), math.radians(k + 3)
        line([(ccx + 18.2 * math.cos(a0), ccy + 18.2 * math.sin(a0)), (ccx + 18.2 * math.cos(a1), ccy + 18.2 * math.sin(a1))],
             fill=(30, 30, 30, 230), width=2)
    # 개울 어귀의 큰 바위와 물가의 바위
    for rx, ry, rr in ((49.5, -27.5, 1.4), (51.5, -25, 1.1), (50, -22.5, 1.3), (52.5, -20, 0.9), (48.5, -19.5, 1.0),
                       (-30, -31.5, 0.9), (-44, -33, 1.2), (24, -30.5, 0.8), (-49, -24, 1.4)):
        d.ellipse([P(rx - rr, ry + rr * 0.8), P(rx + rr, ry - rr * 0.8)], fill=(120, 118, 112, 255), outline=(70, 68, 64, 255))
    d.ellipse([P(sx - 1.1, sy + 1.1), P(sx + 1.1, sy - 1.1)], fill=(240, 220, 60, 255), outline=(60, 50, 20, 255),
              width=2)

    # 번호
    for num, name, (cx, cy), size, rot, kind, _ in ITEMS:
        ox, oy = {1: (0, 0), 2: (5, -1), 13: (0, 0), 17: (0, 0), 15: (-3.5, -2), 14: (0, 2.6), 16: (0, 2.0),
                  5: (2.2, 0), 4: (0, 1.9), 12: (0, -4)}.get(num, (0, 0))
        px, py = P(cx + ox, cy + oy)
        r = 11
        d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 235), outline=(30, 30, 30, 255), width=2)
        d.text((px, py), str(num), fill=(20, 20, 20), font=fs, anchor="mm")

    # 경계의 이름
    def tag(x, y, t, rot=0):
        px, py = P(x, y)
        d.text((px, py), t, fill=(150, 30, 30), font=fs, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255))

    tag(0, -44, "깊은 물 (피요르드)")
    tag(55, 42, "개울 골짜기")
    tag(5, 56, "가파른 비탈과 숲")
    tag(-64, 2, "바위 등성이 (벼랑)")
    tag(52, -33, "어귀의 큰 바위")
    px, py = P(sx, sy - 2.6)
    d.text((px, py), "처음 자리", fill=(60, 50, 10), font=fs, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 220))

    # 축척과 북쪽
    bx, by = 24, H - 30
    for k, m in enumerate((0, 10, 20, 30, 40, 50)):
        if k < 5:
            d.rectangle([bx + m * PX, by, bx + (m + 10) * PX, by + 8],
                        fill=(30, 30, 30) if k % 2 == 0 else (250, 250, 250), outline=(30, 30, 30))
        d.text((bx + m * PX, by - 4), f"{m}", fill=(20, 20, 20), font=fs, anchor="mb", stroke_width=2,
               stroke_fill=(255, 255, 255))
    d.text((bx + 50 * PX + 8, by + 4), "m", fill=(20, 20, 20), font=fs, anchor="lm", stroke_width=2,
           stroke_fill=(255, 255, 255))
    nx, ny = W - 40, 60
    d.ellipse([nx - 28, ny - 40, nx + 28, ny + 34], fill=(255, 255, 255, 210))
    d.polygon([(nx, ny - 30), (nx - 10, ny + 4), (nx, ny - 4), (nx + 10, ny + 4)], fill=(30, 30, 30))
    d.text((nx, ny + 18), "북", fill=(20, 20, 20), font=fb, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255))
    return img


def legend(d, x0, y0, LW):
    f = ImageFont.truetype(FONT, 15)
    fs = ImageFont.truetype(FONT, 13)
    y = y0
    d.text((x0, y), "번호", fill=(20, 15, 10), font=f)
    d.text((x0 + 44, y), "무엇", fill=(20, 15, 10), font=f)
    d.text((x0 + 250, y), "묶음 목록", fill=(20, 15, 10), font=f)
    y += 26
    for num, name, _, _, _, _, tagx in ITEMS:
        d.ellipse([x0 + 4, y - 1, x0 + 26, y + 21], outline=(30, 30, 30), width=2)
        d.text((x0 + 15, y + 10), str(num), fill=(20, 20, 20), font=fs, anchor="mm")
        d.text((x0 + 44, y), name, fill=(20, 15, 10), font=f)
        t = {"있음": "만들어 둠", "목록": "목록에 있음", "새로": "목록에 없음", "": ""}[tagx]
        d.text((x0 + 250, y + 1), t, fill=(30, 110, 50) if tagx == "있음" else ((90, 80, 70) if tagx == "목록" else (170, 90, 30)),
               font=fs)
        y += 19
        line_, lines = "", []
        for ch in DESC[num].split(" "):
            if d.textlength(line_ + " " + ch, font=fs) > LW - 70:
                lines.append(line_)
                line_ = ch
            else:
                line_ = (line_ + " " + ch).strip()
        lines.append(line_)
        for ln in lines:
            d.text((x0 + 44, y), ln, fill=(100, 90, 80), font=fs)
            y += 16
        y += 5
    y += 6
    items = [("길 (폭 1.6 m)", (206, 190, 160), "line"), ("안쪽 울타리 (바자울). 끊긴 곳은 문", (104, 78, 48), "dash"),
             ("처음에 걸을 수 있는 범위", (200, 40, 40), "dots"), ("지금 게임의 범위 (지름 36 m, 집과의 자리를 맞춤)", (30, 30, 30), "ring"),
             ("처음 자리와 처음 화면 (가로 화면의 시야 약 90도)", (240, 220, 60), "dot"),
             ("나무 (짙은 색 소나무, 옅은 색 자작나무)", (82, 98, 70), "dot"), ("양", (240, 236, 226), "dot"),
             ("바위", (120, 118, 112), "dot")]
    for name, c, kind in items:
        if kind == "line":
            d.line([(x0 + 4, y + 9), (x0 + 30, y + 9)], fill=c, width=8)
        elif kind == "dash":
            for k in range(3):
                d.line([(x0 + 4 + k * 10, y + 9), (x0 + 10 + k * 10, y + 9)], fill=c, width=3)
        elif kind == "dots":
            for k in range(4):
                d.ellipse([x0 + 4 + k * 8, y + 7, x0 + 8 + k * 8, y + 11], fill=c)
        elif kind == "ring":
            d.ellipse([x0 + 8, y + 1, x0 + 26, y + 17], outline=c, width=2)
        else:
            d.ellipse([x0 + 10, y + 2, x0 + 24, y + 16], fill=c, outline=(60, 60, 60))
        d.text((x0 + 44, y), name, fill=(20, 15, 10), font=fs)
        y += 21
    return y


# ---------------------------------------------------------------- 피요르드 전체 (작은 축척)

def y_north(x):
    w = ss(80, 220, np.abs(x))
    far = -40 + 55 * np.sin((x + 100) / 380) + 30 * np.sin(x / 150 + 2) * ss(200, 400, np.abs(x))
    return shore(np.clip(x, -90, 90)) * (1 - w) + far * w


def y_south(x):
    return -560 + 60 * np.sin((x - 300) / 450) + 25 * np.sin(x / 170)


WATERFALL_X = 230.0


def heights_far(xs, ys):
    dN = ys - y_north(xs)
    dS = y_south(xs) - ys
    near, _ = heights(np.clip(xs, -200, 200), ys, False)
    wf = (1 - ss(100, 200, np.abs(xs))) * (1 - ss(110, 200, dN))
    hN = 25 * ss(0, 30, dN) + 640 * ss(0, 520, dN) ** 1.3 + 380 * ss(400, 900, dN)
    hN = near * wf + hN * (1 - wf)
    # 개울이 내려오는 옆 골짜기 (북동쪽)
    vx = 57 + 0.5 * np.maximum(ys - 40, 0)
    vw = 22 + 0.22 * np.maximum(ys, 0)
    hN = hN - 320 * np.exp(-((xs - vx) / vw) ** 2) * ss(90, 420, dN)
    hS = 640 * ss(-5, 300, dS) ** 0.8 + 420 * ss(250, 700, dS)
    h = np.where(dN >= 0, hN, np.where(dS >= 0, hS, -np.minimum(-dN, -dS) * 0.6 - 2))
    ridge = smooth_noise(11, xs, ys, 420, 80) + smooth_noise(13, xs, ys, 160, 14)
    h = h + np.where(h > 40, ridge * ss(40, 200, h), 0)
    return h


def overview(Wo, Ho):
    ox0, ox1, oy0, oy1 = -1500.0, 1100.0, -1000.0, 800.0
    sc = Wo / (ox1 - ox0)
    jj_, ii_ = np.mgrid[0:Ho, 0:Wo]
    xs = ox0 + (ii_ + 0.5) / sc
    ys = oy1 - (jj_ + 0.5) / sc
    h = heights_far(xs, ys)
    gy_, gx_ = np.gradient(h, 1.0 / sc)
    slope = np.degrees(np.arctan(np.hypot(gx_, gy_)))
    col = np.zeros((Ho, Wo, 3))
    col[:] = (126, 142, 92)
    col = np.where(((h > 25) & (slope < 46))[..., None], np.array([78, 96, 68.0]), col)
    col = np.where(((slope >= 46) | (h > 460))[..., None], np.array([146, 142, 134.0]), col)
    col = np.where(((h > 820) & (slope < 42))[..., None], np.array([232, 234, 236.0]), col)
    t = np.clip(-h / 120, 0, 1)[..., None]
    col = np.where((h < 0)[..., None], np.array([92, 112, 118.0]) * (1 - t) + np.array([46, 62, 76.0]) * t, col)
    az = math.radians(315)
    sx, sy = math.sin(az), math.cos(az)
    nl = np.sqrt(gx_ ** 2 + gy_ ** 2 + 1)
    shade = (-gx_ * sx * 0.7 + gy_ * sy * 0.7 + 0.7) / nl
    col = col * np.where(h < 0, 1.0, np.clip(0.62 + 0.45 * shade, 0.45, 1.12))[..., None]
    img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, "RGBA")
    fs = ImageFont.truetype(FONT, 13)

    def Q(x, y):
        return ((x - ox0) * sc, (oy1 - y) * sc)

    # 폭포: 건너편 벽을 타고 내린다
    ys_w = y_south(np.array(WATERFALL_X))
    for k in range(40):
        yy = float(ys_w) - 6 - k * 9
        d.ellipse([Q(WATERFALL_X - 4, yy + 4), Q(WATERFALL_X + 4, yy - 4)], fill=(245, 248, 250, 230))
    # 농장의 범위와 처음 화면
    ex = WALK_EXT
    d.rectangle([Q(ex[0], ex[3]), Q(ex[1], ex[2])], outline=(200, 40, 40, 255), width=2)
    sx_, sy_ = START
    b = math.radians(START_BEARING)
    fan = [Q(sx_, sy_)] + [Q(sx_ + 640 * math.sin(b + math.radians(t_)), sy_ + 640 * math.cos(b + math.radians(t_)))
                           for t_ in range(-44, 45, 4)]
    d.polygon(fan, fill=(250, 230, 80, 45), outline=(200, 170, 30, 160))

    def tag(x, y, t, c=(20, 20, 20)):
        light = sum(c) > 600
        d.text(Q(x, y), t, fill=c, font=fs, anchor="mm", stroke_width=3,
               stroke_fill=(40, 52, 64) if light else (255, 255, 255))

    tag(0, 110, "농장 (빨간 네모)", (150, 30, 30))
    tag(WATERFALL_X + 70, float(ys_w) - 60, "폭포")
    tag(-1250, -250, "← 바다 쪽 (배가 드나든다)")
    tag(870, -330, "피요르드 안쪽 →")
    tag(330, 430, "개울의 골짜기")
    tag(-300, -330, "피요르드 (물 폭 약 500 m)", (240, 245, 250))
    tag(-450, -800, "건너편 벽 (높이 600~1,000 m, 눈 덮인 봉우리)")
    tag(-650, 520, "뒷산 (높이 600~1,000 m)")
    # 축척과 북쪽
    bx, by = 16, Ho - 24
    for k in range(5):
        d.rectangle([bx + k * 100 * sc, by, bx + (k + 1) * 100 * sc, by + 6],
                    fill=(30, 30, 30) if k % 2 == 0 else (250, 250, 250), outline=(30, 30, 30))
    d.text((bx, by - 3), "0", fill=(20, 20, 20), font=fs, anchor="mb", stroke_width=2, stroke_fill=(255, 255, 255))
    d.text((bx + 500 * sc, by - 3), "500 m", fill=(20, 20, 20), font=fs, anchor="mb", stroke_width=2,
           stroke_fill=(255, 255, 255))
    nx, ny = Wo - 26, 30
    d.ellipse([nx - 18, ny - 26, nx + 18, ny + 24], fill=(255, 255, 255, 210))
    d.polygon([(nx, ny - 20), (nx - 7, ny + 3), (nx, ny - 3), (nx + 7, ny + 3)], fill=(30, 30, 30))
    d.text((nx, ny + 13), "북", fill=(20, 20, 20), font=fs, anchor="mm")
    return img


# ---------------------------------------------------------------- 단면도

def section_farm(Ws, Hs):
    """집 가운데(x = 0)를 남북으로 자른 단면. 높이를 부풀리지 않았다."""
    y0, y1 = -48.0, 92.0
    z0, z1 = -6.0, 16.0
    sc = (Ws - 60) / (y1 - y0)
    img = Image.new("RGB", (Ws, Hs), (246, 243, 236))
    d = ImageDraw.Draw(img, "RGBA")
    fs = ImageFont.truetype(FONT, 13)
    f = ImageFont.truetype(FONT, 15)
    top = 34

    def Q(y, z):
        return (40 + (y - y0) * sc, top + (z1 - z) * sc)

    yy = np.linspace(y0, y1, 800)
    zz, dd = heights(np.zeros_like(yy), yy)
    zz = np.array(zz)
    ground = [Q(y, z) for y, z in zip(yy, zz)]
    d.polygon([Q(y0, 0)] + [Q(y, 0) for y in yy if True][:1] + [Q(y1, 0), Q(y0, 0)], fill=None)
    d.rectangle([Q(y0, 0), Q(float(yy[np.argmax(zz > 0)]), z0)], fill=(96, 118, 128))
    d.polygon(ground + [Q(y1, z0), Q(y0, z0)], fill=(150, 140, 110), outline=(80, 70, 56))
    for g0, g1 in zip(ground[:-1], ground[1:]):
        d.line([g0, g1], fill=(90, 120, 60), width=3)
    # 집 (16 × 6 m, 처마 2.4 m, 용마루 6.2 m)과 사람 (1.85 m)
    hy, hz = HOUSE["y"], float(heights(np.array([0.0]), np.array([HOUSE["y"]]))[0][0])
    d.polygon([Q(hy - 3.12, hz), Q(hy - 3.12, hz + 2.4), Q(hy, hz + 6.2), Q(hy + 3.12, hz + 2.4), Q(hy + 3.12, hz)],
              fill=(110, 104, 92), outline=(50, 44, 36))
    d.polygon([Q(hy - 3.6, hz + 2.1), Q(hy, hz + 6.4), Q(hy + 3.6, hz + 2.1)], outline=(80, 96, 50), width=3)
    for py_ in (-26.0, 5.0):
        pz = float(heights(np.array([0.0]), np.array([py_]))[0][0])
        d.line([Q(py_, pz), Q(py_, pz + 1.85)], fill=(40, 30, 20), width=3)
        d.ellipse([Q(py_ - 0.15, pz + 1.85 + 0.3), Q(py_ + 0.15, pz + 1.55)], fill=(40, 30, 20))
    # 구간마다의 비탈: 이름은 위에 한 줄로, 가는 선으로 땅을 가리킨다
    segs = [(-31, -21, "해변"), (-21, -5, "둔덕"), (-5, 9, "아래 단"), (9, 23, "집터"), (31, 47, "방목지"),
            (49, 58, "숲 비탈")]
    for a_, b_, name in segs:
        za = float(heights(np.array([0.0]), np.array([a_]), False)[0][0])
        zb = float(heights(np.array([0.0]), np.array([b_]), False)[0][0])
        deg = math.degrees(math.atan2(zb - za, b_ - a_))
        xm, zm = (a_ + b_) / 2, (za + zb) / 2
        lx = xm if name != "집터" else xm + 7
        d.line([Q(xm, zm + 0.3), Q(lx, 9.4)], fill=(150, 140, 128), width=1)
        d.text(Q(lx, 11.2), name, fill=(40, 34, 26), font=fs, anchor="mm")
        d.text(Q(lx, 10.0), f"{deg:.1f}도", fill=(150, 30, 30), font=fs, anchor="mm")
    d.text(Q(-41, 1.2), "물 (피요르드)", fill=(240, 244, 248), font=fs, anchor="mm", stroke_width=0)
    d.text(Q(-31, -3.5), "물가", fill=(240, 244, 248), font=fs, anchor="mm")
    d.text(Q(hy, hz + 7.4), "롱하우스", fill=(40, 34, 26), font=fs, anchor="mm")
    d.text(Q(5, 4.6), "주인공", fill=(40, 34, 26), font=fs, anchor="mm")
    # 걸을 수 있는 범위
    yb = 78.0 + float(shore(np.array(0.0)))
    for yv, lab in ((-30.4, ""), (yb, "")):
        d.line([Q(yv, z0), Q(yv, z1 - 1)], fill=(200, 40, 40), width=2)
    d.text(Q((yb - 30.4) / 2, 14.2), "← 처음에 걸을 수 있는 범위 (남북 약 77 m) →", fill=(150, 30, 30), font=fs, anchor="mm")
    # 눈금
    for zv in (0, 5, 10, 15):
        d.line([Q(y0, zv), Q(y0 + 1.5, zv)], fill=(60, 60, 60))
        d.text((Q(y0, zv)[0] - 6, Q(y0, zv)[1]), f"{zv} m", fill=(60, 60, 60), font=fs, anchor="rm")
    s0 = float(shore(np.array(0.0)))
    for dv in range(-10, 121, 20):
        d.line([Q(s0 + dv, z0), Q(s0 + dv, z0 + 0.6)], fill=(60, 60, 60))
        d.text((Q(s0 + dv, z0)[0], Q(s0 + dv, z0)[1] + 4), f"{dv}", fill=(90, 80, 70), font=fs, anchor="mt")
    d.text((Q(y1, z0)[0], Q(y1, z0)[1] + 20), "물가에서 잰 거리 (m)", fill=(90, 80, 70), font=fs, anchor="rt")
    d.text((10, 6), "단면 1: 집 가운데를 남북으로 자름 (가로와 세로의 축척이 같음)", fill=(20, 15, 10), font=f)
    return img


def section_fjord(Ws, Hs):
    """피요르드를 남북으로 자른 단면 (x = 0). 축척이 같다."""
    y0, y1 = -1350.0, 1350.0
    z0, z1 = -220.0, 1150.0
    sc = min((Ws - 70) / (y1 - y0), (Hs - 70) / (z1 - z0))
    img = Image.new("RGB", (Ws, Hs), (246, 243, 236))
    d = ImageDraw.Draw(img, "RGBA")
    fs = ImageFont.truetype(FONT, 13)
    f = ImageFont.truetype(FONT, 15)
    top = 34

    def Q(y, z):
        return (50 + (y - y0) * sc, top + (z1 - z) * sc)

    yy = np.linspace(y0, y1, 900)
    zz = heights_far(np.zeros_like(yy), yy)
    d.polygon([Q(y0, 0), Q(y1, 0), Q(y1, z0), Q(y0, z0)], fill=(96, 118, 128))
    d.polygon([Q(y, z) for y, z in zip(yy, zz)] + [Q(y1, z0), Q(y0, z0)], fill=(150, 140, 110), outline=(80, 70, 56))
    ys_ = float(y_south(np.array(0.0)))
    d.text(Q((ys_ - 31) / 2, 60), "피요르드", fill=(240, 244, 248), font=fs, anchor="mm")
    d.text(Q(ys_ - 260, 1000), "건너편 벽", fill=(40, 34, 26), font=fs, anchor="mm")
    d.text(Q(700, 1100), "뒷산", fill=(40, 34, 26), font=fs, anchor="mm")
    d.text(Q(ys_ / 2, -60), "깊이 100 m 남짓", fill=(240, 244, 248), font=fs, anchor="mm")
    hx = Q(14, 3)
    d.ellipse([hx[0] - 5, hx[1] - 5, hx[0] + 5, hx[1] + 5], outline=(200, 40, 40), width=2)
    d.text((hx[0] + 8, hx[1] - 26), "농장 (이 축척에서는 점)", fill=(150, 30, 30), font=fs, anchor="lm")
    for zv in (0, 500, 1000):
        d.text((Q(y0, zv)[0] - 6, Q(y0, zv)[1]), f"{zv} m", fill=(60, 60, 60), font=fs, anchor="rm")
    d.text((10, 6), "단면 2: 피요르드 전체를 남북으로 자름 (축척이 같음)", fill=(20, 15, 10), font=f)
    return img


if __name__ == "__main__":
    m = draw_map()
    LW = 640
    Wo, Ho = 980, 680
    out = Image.new("RGB", (W + LW, 90 + H + 40 + Ho + 20), (246, 243, 236))
    out.paste(m, (0, 90))
    d = ImageDraw.Draw(out)
    ft = ImageFont.truetype(FONT, 26)
    f = ImageFont.truetype(FONT, 15)
    d.text((20, 16), "피요르드 농장의 배치 초안 (Claude의 제안)", fill=(20, 15, 10), font=ft)
    ex = WALK_EXT
    d.text((20, 56), f"처음에 걸을 수 있는 범위(빨간 점선): 약 {ex[1] - ex[0]:.0f} × {ex[3] - ex[2]:.0f} m, 넓이 {WALK_AREA:,.0f} m²"
                     f" (지금 게임의 원의 약 {WALK_AREA / (math.pi * 18.2 ** 2):.1f}배)  ·  등고선 1 m (굵은 선 5 m)  ·  위가 북쪽",
           fill=(60, 50, 40), font=f)
    legend(d, W + 18, 100, LW)
    y2 = 90 + H + 40
    d.text((20, y2 - 30), "피요르드 전체에서 농장의 자리 (축척이 다름)", fill=(20, 15, 10), font=f)
    out.paste(overview(Wo, Ho), (0, y2))
    out.paste(section_farm(W + LW - Wo, Ho // 2), (Wo, y2 - 30))
    out.paste(section_fjord(W + LW - Wo, Ho // 2 + 30), (Wo, y2 - 30 + Ho // 2))
    out.save(os.path.join(OUT, "farm-map.jpg"), quality=90)
    stats = {"walk_area_m2": round(WALK_AREA), "walk_extent": WALK_EXT, "slope_deg": SLOPE_STATS,
             "steeper_than_8_deg": round(STEEP_SHARE, 3), "house_ground": float(heights(np.array([0.0]), np.array([14.0]))[0][0])}
    for name, (x, y) in {"beach": (-8, -26), "yard": (-1, 6.5), "field": (36, 6), "pasture": (0, 44),
                         "jetty_root": (7, -26), "start": START}.items():
        stats[f"h_{name}"] = round(float(heights(np.array([x]), np.array([y]))[0][0]), 2)
    json.dump(stats, open(os.path.join(OUT, "farm-map.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False))
