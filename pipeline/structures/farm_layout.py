"""농장의 배치: 바자울, 문, 길의 자리를 정해서 게임이 읽을 자료로 내보낸다. (#18)

쓰는 법:
    python3 pipeline/structures/farm_layout.py <out_dir>

만드는 것 (<out_dir>):
- farm.json: 울타리의 칸, 말뚝, 문, 길. 좌표는 게임의 (x 동쪽, z 남쪽)이다. 높이는 게임이 땅에서 찾는다.
- farm_ground.png: 땅에 칠할 그림 (0.25 m/화소, 땅의 층 splat과 같은 범위).
  R 길: 1 - (길 가운데에서의 거리 / 길의 반폭) / 3. 가운데가 1, 길의 가장자리가 2/3이다.
  G 갈아엎거나 짐승이 밟은 흙 (텃밭, 돼지우리, 밭).
  B 울타리 밑: 1 - 울타리까지의 거리 / 1.5 m.
- farm_crops.png: 밭의 그림 (0.25 m/화소, 같은 범위). R 보리, G 귀리, B 밭의 가장자리에서 안쪽으로의 거리 / 2 m.
- farm_layout.png: 위에서 본 확인용 그림. 바위와 나무, 걸을 수 있는 테두리를 함께 그린다.

배치는 game/design/farm_map.py의 초안(사용자가 판정함)을 따르고, 실제 땅에 맞춰 두 곳을 옮겼다 (Claude가 정한 결정):
- 동쪽 울타리를 1~2.5 m 안으로 들였다. 초안의 줄이 개울가의 나무 세 그루에 붙어 있었고, 남동쪽 모서리와 걸을 수
  있는 테두리 사이가 1.6 m뿐이었다.
- 밭은 모두 개울 건너에 둔다 (사용자가 정했다: 다섯 식구가 먹을 곡식의 크기, 집 옆의 밭은 뺀다). 안쪽 울타리의 동쪽에 문을
  하나 더 내고, 길이 통나무 다리를 건너 동쪽 울타리의 문으로 이어진다. 밭과 다리의 자리는 pipeline/terrain/fjord.py와 같다.
- 텃밭을 남서쪽으로 4 m 옮겼다. 처음 자리(-10, 5)가 초안의 텃밭 울타리에서 0.5 m였다.
"""
import json
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "terrain"))
import fjord as F  # noqa: E402

PANEL = 2.4  # wattle.py의 칸의 길이
GATE_CLEAR = 1.95  # 문기둥의 가운데 사이. 기둥을 빼면 1.8 m가 열린다

# 아래의 좌표는 초안과 같은 (x 동쪽, y 북쪽)이다.
FENCES = {
    "infield": dict(closed=True, wobble=0.35, pts=[(-46, -14), (-47, 31), (-20, 32), (10, 32), (30, 31.5), (42.5, 30.5), (42.8, 18),
                                                   (43.5, -12), (30, -16), (12, -17), (4, -17)]),
    "garden": dict(closed=True, wobble=0.08, pts=[(-23, -6.5), (-23, 1.5), (-11, 1.5), (-11, -6.5)]),
    "pigsty": dict(closed=True, wobble=0.08, pts=[(-30, 10), (-30, 18), (-20, 18), (-20, 10)]),
    "fields": dict(closed=True, wobble=0.30, pts=F.EAST_FARM),
}
# 문: 울타리, 가운데, 문짝을 여는 쪽(울타리의 안쪽이면 1), 여는 각도(닫힌 자리에서)
GATES = [
    dict(name="beach", fence="infield", at=(6.5, -17.0), swing=1, angle=100),
    dict(name="pasture", fence="infield", at=(-6.0, 32.0), swing=1, angle=95),
    dict(name="garden", fence="garden", at=(-13.5, 1.5), swing=1, angle=100),
    dict(name="pigsty", fence="pigsty", at=(-20.0, 12.2), swing=1, angle=0),
    dict(name="stream", fence="infield", at=(43.02, 8.25), swing=1, angle=98),
    dict(name="fields", fence="fields", at=(68.5, 13.45), swing=1, angle=96),
]
# 길: 폭(m)과 지나는 점. 문 앞에서 마당까지는 게임이 풀을 성기게 하는 자리(world.gd의 house_path)와 같은 점을 지난다.
PATHS = [
    dict(name="jetty", width=1.6, pts=[(-4.2, 10.8), (-3.6, 6.9), (0.4, 1.4), (3.6, -4.0), (6.2, -10.5), (6.5, -17.0), (6.9, -22.5), (7.0, -26.5)]),
    dict(name="stream", width=1.2, blunt=True, pts=[(0.4, 1.4), (8, 2.3), (15, 1.8), (24, 3.2), (34, 5.9), (43.02, 8.25), (50.0, 9.5), F.BRIDGE[0]]),
    dict(name="fields", width=1.2, pts=[F.BRIDGE[1], (68.5, 13.45), (72.5, 16.5), (76.5, 25), (85, 30.2), (98.3, 31), (123.2, 32.2), (146, 33.5), (166, 34.6)]),
    dict(name="pigsty", width=1.1, pts=[(-3.6, 6.9), (-10, 8.4), (-15.5, 9.6), (-19.2, 12.0)]),
    dict(name="garden", width=0.8, pts=[(-9.5, 8.3), (-12.2, 5.4), (-13.4, 2.4), (-13.6, 0.6)]),
    # 방목지로 나가는 길은 짐승이 흩어지는 곳이라, 9 m에 걸쳐 풀 속으로 사라진다. 2.5 m 안에서 끊으면 널빤지를 놓은 것처럼 보였다 (Claude가 정한 결정)
    dict(name="pasture", width=1.2, tail=9.0, pts=[(-9.8, 8.4), (-11.4, 13), (-11, 20), (-8.2, 26.5), (-6.0, 32.0), (-5, 41)]),
    dict(name="racks", width=0.9, pts=[(6.7, -19.3), (0, -21.7), (-8, -22.3)]),
    dict(name="smokehouse", width=0.9, pts=[(15, 1.8), (17.2, -4.5), (18, -7.4)]),
    dict(name="training", width=0.9, pts=[(16.2, 1.9), (18.6, 4.4), (20.9, 8.6)]),
    dict(name="storehouse", width=0.9, pts=[(-9.8, 8.4), (-10.6, 11), (-10.4, 19.2), (-2, 20.6), (7, 18.9), (12.6, 19)]),
]
# 밭 (x 동쪽, y 북쪽). 밭 사이의 1.6 m는 갈지 않고 풀을 남긴 두둑이고, 울타리와는 1.3 m쯤 떨어진다. 밭길에서는 0.95 m 떨어진다.
FIELDS = [
    ("barley", [(70, 3.2), (97.4, 4.6), (97.8, 59), (84, 59.6), (70, 56.2)]),
    ("barley", [(99, 4.8), (122.4, 6.4), (122.8, 59.8), (99.4, 59)]),
    ("barley", [(124, 6.6), (145, 8.6), (145.4, 61), (124.4, 59.9)]),
    ("oats", [(146.6, 8.8), (169, 12.8), (181.2, 23), (182.2, 49), (171, 61), (147, 61)]),
]
PLOTS = [("garden", (-23, -6.5, -11, 1.5)), ("pigsty", (-30, 10, -20, 18))]
# 텃밭의 이랑 (작물, y 북쪽, x 시작, x 끝, 포기 사이). 땅의 셰이더가 그리는 이랑이 0.7 m마다 있어서 그 마루에 맞춘다.
# 문(-13.5, 1.5)에서 가운데까지는 사람이 다니게 비우고, 가운데의 한 줄도 비운다.
_R = lambda k: round(-(0.175 + 0.7 * k), 3)
GARDEN = ([("onion", _R(k), -22.4, -14.9, 0.17) for k in (-2, -1)] + [("bean", _R(k), -22.3, -14.9, 0.30) for k in (0, 1)]
          + [("cabbage", _R(k), -22.2, -11.7, 0.56) for k in (3, 4, 5, 6, 7)] + [("onion", _R(8), -22.4, -11.6, 0.17)])
# 풀밭의 건초더미 (x, y, 방향, 크기, 모양)와 낫으로 벤 자리 (가운데 x, y, 반지름 x, y)
HAYSTACKS = [(-41.6, 22.2, 0.4, 1.0, "a"), (-36.9, 25.8, 2.1, 0.92, "b"), (-34.4, 20.9, 4.0, 1.06, "a")]
MEADOW = (-38.2, 23.2, 8.2, 6.6)
# 마당 둘레의 물체 (yard.py, #20): 이름, x, y, 앞이 보는 쪽(남쪽에서 동쪽으로 도는 각도, 라디안)
YARD = [("well", 7.5, 5.0, 0.5), ("woodpile", 8.52, 14.0, math.pi / 2), ("storehouse", 17.0, 19.0, -math.pi / 2),
        ("sty", -27.2, 16.15, 0.0), ("trough", -23.3, 16.7, 0.06)]
# 해변의 물체 (beach.py, #21). 선착장과 배는 물의 높이에서, 나머지는 땅에서 잰다. 덕장은 물가의 바위를 비켜 놓는다
BEACH = [("jetty", *F.JETTY[0], 0.0), ("boat", *F.BOAT), ("rack1", -3.9, -23.7, 0.05), ("rack2", -13.0, -23.4, -0.06), ("rack3", -12.2, -26.3, 0.04),
         ("tubs", -8.7, -23.9, 0.5), ("barrels", 4.3, -25.9, 0.35), ("smokehouse", 18.1, -10.2, math.pi - 0.12)]
# 수련장의 물체 (training.py, #22). 초안의 자리(21, 4)는 개울로 가는 길이 지나가서 길의 북쪽으로 옮겼다. 활은 서쪽에서 동쪽으로 쏘고,
# 과녁 뒤는 빈 풀밭과 울타리다. 도끼 과녁은 길에서 보이게 남쪽을 본다 (Claude가 정한 결정)
TRAINING = [("butt", 30.6, 10.4, -math.pi / 2 + 0.06), ("axe_log", 27.2, 13.9, 0.12), ("pell", 22.6, 11.2, -0.5), ("pell_small", 24.5, 9.5, 0.2),
            ("bench", 20.0, 9.7, 1.25 - math.pi), ("chop", 21.6, 14.2, 0.5)]
# 밟혀서 흙이 드러난 자리: 가운데 x, y, 반지름 x, y (우물 둘레, 모탕 둘레, 창고의 밑과 문 앞, 훈제막 앞, 수련장)
TROD = [(7.5, 4.6, 1.9, 1.7), (10.3, 13.6, 1.7, 2.1), (17.2, 19.0, 3.8, 2.9), (11.9, 19.0, 1.7, 1.3), (18.0, -7.2, 1.5, 1.1),
        (23.4, 10.6, 2.9, 2.0), (21.0, 12.0, 1.7, 2.4), (27.0, 11.9, 1.6, 1.9), (25.6, 10.4, 3.2, 1.1)]
# 짐승의 무리 (#23, pipeline/animals): 있는 범위(x0, y0, x1, y1)와 한 마리마다 (x, y, 방향, 크기, 색). 방향은 남쪽에서 동쪽으로 도는 각도다.
# 북유럽의 옛 양은 흰색, 잿빛, 갈색이 섞여 있어서 한 마리는 짙은 갈색, 한 마리는 잿빛으로 둔다. 색은 텍스처에 곱하는 값이고, 게임의 밝은 햇빛에서 털이 하얗게 날아가지 않게 0.7 아래로 둔다. 새끼 둘은 어미(바로 앞에 적은 양) 가까이에 둔다.
# 양은 집 쪽에서 보이게 울타리 가까이에 둔다. keep은 들어가지 않는 원이다: 방목지의 문 앞. (Claude가 정한 결정)
HERDS = [
    dict(kind="pig", rect=(-29.6, 10.4, -20.4, 17.6), keep=[],
         animals=[(-25.4, 11.6, 0.9, 1.0, (1.12, 1.02, 0.92)), (-22.3, 14.3, -2.2, 0.93, (1.22, 1.13, 1.03)), (-28.2, 12.6, 2.4, 0.86, (0.86, 0.85, 0.85))]),
    dict(kind="sheep", rect=(-26.0, 33.2, 24.0, 49.5), keep=[(-6.0, 32.5, 3.2)],
         animals=[(1.8, 36.2, 2.2, 1.0, (0.66, 0.65, 0.63)), (3.2, 37.6, 1.2, 0.66, (0.72, 0.71, 0.69)), (6.6, 35.4, -1.1, 0.96, (0.62, 0.60, 0.57)),
                  (9.6, 38.6, 2.9, 1.04, (0.17, 0.140, 0.125)), (8.4, 39.8, 1.8, 0.68, (0.25, 0.205, 0.18)), (13.4, 36.4, 0.6, 0.98, (0.68, 0.67, 0.65)),
                  (-12.6, 37.0, -0.7, 1.02, (0.33, 0.33, 0.335)), (-14.8, 39.4, 2.0, 0.95, (0.60, 0.585, 0.55))]),
]
WALLOW = (-24.6, 12.5, 1.9)  # 돼지우리의 진흙 웅덩이: 가운데 x, y, 반지름


def smooth(pts, step=0.4):
    """점을 지나는 부드러운 곡선 (Catmull-Rom)."""
    P = [np.array(p, float) for p in pts]
    P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1:i + 3]
        n = max(2, int(np.linalg.norm(p2 - p1) / step))
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return np.array(out)


def seg_dist(px, py, a, b):
    ab = b - a
    t = np.clip(((px - a[0]) * ab[0] + (py - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
    return np.hypot(a[0] + ab[0] * t - px, a[1] + ab[1] * t - py)


def build():
    rng = random.Random(1818)
    panels, posts, gates, wall = [], [], [], []
    vi = 0
    for name, f in FENCES.items():
        pts = [np.array(p, float) for p in f["pts"]]
        area = sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts)))
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            L = np.linalg.norm(b - a)
            d = (b - a) / L
            inward = np.array([-d[1], d[0]]) * (1 if area > 0 else -1)
            posts.append((*a, "corner"))
            cuts = [(0.0, L)]
            for g in GATES:
                if g["fence"] != name:
                    continue
                t = float((np.array(g["at"]) - a) @ d)
                off = abs(float((np.array(g["at"]) - a) @ inward))
                if off < 0.6 and GATE_CLEAR < t < L - GATE_CLEAR:
                    t0, t1 = t - GATE_CLEAR / 2, t + GATE_CLEAR / 2
                    cuts = [(0.0, t0), (t1, L)]
                    hinge, latch = a + d * t0, a + d * t1
                    ang = math.radians(g["angle"])
                    leaf = d * math.cos(ang) + inward * g["swing"] * math.sin(ang)
                    posts += [(*hinge, "gate"), (*latch, "gate")]
                    gates.append(dict(name=g["name"], hinge=hinge, latch=latch, leaf=leaf, center=(hinge + latch) / 2, inward=inward,
                                      open=g["angle"] > 45))
            for t0, t1 in cuts:
                k = max(1, round((t1 - t0) / PANEL))
                ph = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
                row = []
                for m in range(k + 1):
                    t = t0 + (t1 - t0) * m / k
                    # 손으로 세운 울타리는 곧지 않다: 모서리와 문에서 0이고 가운데에서 느리게 휜다
                    env = min(1.0, (t - t0) / 6.0, (t1 - t) / 6.0)
                    w = f["wobble"] * env * (math.sin(t * 0.21 + ph[0]) * 0.7 + math.sin(t * 0.53 + ph[1]) * 0.3)
                    row.append(a + d * t + inward * w)
                for m in range(k):
                    panels.append((row[m], row[m + 1], vi % 4, rng.random() < 0.5))
                    wall.append((row[m], row[m + 1]))
                    vi += rng.choice((1, 1, 2, 3))
    return panels, posts, gates, wall


def main(out):
    os.makedirs(out, exist_ok=True)
    panels, posts, gates, wall = build()
    curves = [(p, smooth(p["pts"])) for p in PATHS]
    g = lambda p: [round(float(p[0]), 3), round(-float(p[1]), 3)]
    data = {
        "note": "pipeline/structures/farm_layout.py가 만든다. 좌표는 게임의 (x, z)다.",
        "panel": PANEL,
        "panels": [[*g(a), *g(b), v, int(fl)] for a, b, v, fl in panels],
        "posts": [[*g(p[:2]), p[2]] for p in posts],
        "gates": [dict(name=q["name"], hinge=g(q["hinge"]), latch=g(q["latch"]), center=g(q["center"]),
                       leaf=[round(float(q["leaf"][0]), 4), round(-float(q["leaf"][1]), 4)],
                       inward=[round(float(q["inward"][0]), 4), round(-float(q["inward"][1]), 4)], open=bool(q["open"])) for q in gates],
        "paths": [dict(name=p["name"], width=p["width"], pts=[g(q) for q in c[::3]]) for p, c in curves],
        "plots": [dict(name=n, rect=[r[0], -r[3], r[2], -r[1]]) for n, r in PLOTS],
        "garden": [dict(kind=k, z=-y, x0=x0, x1=x1, step=st) for k, y, x0, x1, st in GARDEN],
        "haystacks": [dict(x=x, z=-y, yaw=a, scale=s, kind=k) for x, y, a, s, k in HAYSTACKS],
        "meadow": [MEADOW[0], -MEADOW[1], MEADOW[2], MEADOW[3]],
        "yard": [dict(name=n, x=x, z=-y, yaw=round(a, 4)) for n, x, y, a in YARD],
        "beach": [dict(name=n, x=x, z=-y, yaw=round(a, 4)) for n, x, y, a in BEACH],
        "training": [dict(name=n, x=x, z=-y, yaw=round(a, 4)) for n, x, y, a in TRAINING],
        "herds": [dict(kind=h["kind"], rect=[h["rect"][0], -h["rect"][3], h["rect"][2], -h["rect"][1]], keep=[[x, -y, r] for x, y, r in h["keep"]],
                       animals=[dict(x=x, z=-y, yaw=yw, scale=s, tint=list(t), lamb=s < 0.8 and h["kind"] == "sheep") for x, y, yw, s, t in h["animals"]]) for h in HERDS],
        "wallow": [WALLOW[0], -WALLOW[1], WALLOW[2]],
    }

    # ---- 땅에 칠할 그림
    from PIL import Image, ImageDraw
    terr = json.load(open(os.path.join(ROOT, "pipeline/results/terrain/terrain.json")))
    sp = terr["splat"]
    w, h = sp["px"]
    xs = sp["x0"] + (np.arange(w) + 0.5) * sp["w"] / w
    ys = -(sp["z0"] + (np.arange(h) + 0.5) * sp["h"] / h)
    X, Y = np.meshgrid(xs, ys)
    u = np.full(X.shape, 3.0)
    for p, c in curves:
        hw = p["width"] / 2
        acc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))])
        for i in range(len(c) - 1):
            lo, hi = np.minimum(c[i], c[i + 1]) - 3.2, np.maximum(c[i], c[i + 1]) + 3.2
            m = (X >= lo[0]) & (X <= hi[0]) & (Y >= lo[1]) & (Y <= hi[1])
            # 폭이 길을 따라 조금씩 바뀌고, 문을 지날 때는 사람이 몰려 더 넓게 닳는다. 길의 끝은 점점 좁아진다.
            q = (c[i] + c[i + 1]) / 2
            near = min(math.dist(q, gt["center"]) for gt in gates)
            k = hw * (1 + 0.16 * math.sin(acc[i] * 0.55) + 0.10 * math.sin(acc[i] * 1.37 + 1)) * (1 + 0.45 * math.exp(-(near / 1.6) ** 2))
            left = (acc[-1] - acc[i]) / p.get("tail", 2.5)
            tail = 1.0 if p.get("blunt") else min(1.0, left + 0.25)
            thin = 0.75 * max(0.0, 1 - left) if "tail" in p else 0.0  # 폭만 줄이지 않고 흙도 성기게 한다
            u[m] = np.minimum(u[m], seg_dist(X[m], Y[m], c[i], c[i + 1]) / (k * tail) + thin)
    for cx, cy, rx, ry in TROD:
        u = np.minimum(u, np.hypot((X - cx) / rx, (Y - cy) / ry))
    plot = np.zeros(X.shape)
    for _, r in PLOTS:
        dx = np.minimum(X - r[0], r[2] - X)
        dy = np.minimum(Y - r[1], r[3] - Y)
        plot = np.maximum(plot, np.clip((np.minimum(dx, dy) - 0.1) / 0.5, 0, 1))
    fd = np.full(X.shape, 9.0)
    for a, b in wall:
        lo, hi = np.minimum(a, b) - 1.7, np.maximum(a, b) + 1.7
        m = (X >= lo[0]) & (X <= hi[0]) & (Y >= lo[1]) & (Y <= hi[1])
        fd[m] = np.minimum(fd[m], seg_dist(X[m], Y[m], a, b))
    img = np.dstack([1 - u / 3, plot, np.clip(1 - fd / 1.5, 0, 1)])

    # ---- 밭의 그림
    crop = np.zeros((*X.shape, 3))
    rng = np.random.default_rng(1919)
    from scipy import ndimage
    wob = ndimage.gaussian_filter(rng.normal(size=X.shape), 5.0)
    wob = wob / wob.std() * 0.16  # 밭의 가장자리는 곧지 않다 (m)
    lane = np.full(X.shape, 99.0)
    for p, c in curves:
        if p["name"] != "fields":
            continue
        for a, b in zip(c[:-1], c[1:]):
            lo, hi = np.minimum(a, b) - 4, np.maximum(a, b) + 4
            m = (X >= lo[0]) & (X <= hi[0]) & (Y >= lo[1]) & (Y <= hi[1])
            lane[m] = np.minimum(lane[m], seg_dist(X[m], Y[m], a, b))
    data["fields"] = []
    for kind, poly in FIELDS:
        P_ = [np.array(q, float) for q in poly]
        ed = np.full(X.shape, 99.0)
        for i in range(len(P_)):
            ed = np.minimum(ed, seg_dist(X, Y, P_[i - 1], P_[i]))
        ed = np.where(F.in_poly(X, Y, poly), ed, -ed)
        ed = np.minimum(ed, lane - 0.95) + wob
        crop[..., 0 if kind == "barley" else 1] = np.maximum(crop[..., 0 if kind == "barley" else 1], np.clip(ed / 0.5 + 0.5, 0, 1))
        crop[..., 2] = np.maximum(crop[..., 2], np.clip(ed / 2.0, 0, 1))
        data["fields"].append(dict(kind=kind, area=round(float((ed > 0).sum()) * (sp["w"] / w) ** 2), poly=[g(q) for q in poly]))
    Image.fromarray((crop * 255).round().astype(np.uint8)).save(os.path.join(out, "farm_crops.png"))
    img[..., 1] = np.maximum(img[..., 1], crop[..., 0] + crop[..., 1])  # 밭의 흙도 갈아엎은 흙이다
    Image.fromarray((np.clip(img, 0, 1) * 255).round().astype(np.uint8)).save(os.path.join(out, "farm_ground.png"))

    # ---- 겹침 확인: 울타리와 길이 바위, 나무, 집, 테두리와 얼마나 떨어져 있는지
    bnd = np.array(terr["boundary"]) * [1, -1]
    dmin = lambda x, y, segs: min(float(seg_dist(np.array(x), np.array(y), a, b)) for a, b in segs)
    pseg = [(c[i], c[i + 1]) for _, c in curves for i in range(len(c) - 1)]
    warn = []
    trees = [t for t in terr["trees"] if len(t) < 4]
    for nm, L in (("바위", terr["rocks"]), ("나무", trees)):
        for o in L:
            r = o[2] * 0.95 if nm == "바위" else 0.35
            f_, p_ = dmin(o[0], -o[1], wall), dmin(o[0], -o[1], pseg)
            if f_ < r + 0.5:
                warn.append(f"{nm} ({o[0]}, {-o[1]})가 울타리에서 {f_:.2f} m")
            if p_ < r + 0.6:
                warn.append(f"{nm} ({o[0]}, {-o[1]})가 길에서 {p_:.2f} m")
    bs = [(bnd[i], bnd[(i + 1) % len(bnd)]) for i in range(len(bnd))]
    data["stats"] = {
        "fence_m": round(sum(float(np.linalg.norm(b - a)) for a, b in wall), 1), "panels": len(panels),
        "panel_scale": [round(min(float(np.linalg.norm(b - a)) for a, b in wall) / PANEL, 2), round(max(float(np.linalg.norm(b - a)) for a, b in wall) / PANEL, 2)],
        "path_m": {p["name"]: round(float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum()), 1) for p, c in curves},
        "outside_gap_m": round(min(dmin(*a, bs) for a, _ in wall), 2), "warnings": warn}
    data["stats"]["field_m2"] = {k: sum(f["area"] for f in data["fields"] if f["kind"] == k) for k in ("barley", "oats")}
    json.dump(data, open(os.path.join(out, "farm.json"), "w"), ensure_ascii=False, indent=1)

    cr = crop[..., 0] + crop[..., 1]
    im = Image.fromarray((np.clip(np.dstack([img[..., 0] * 0.7 + 0.25 + cr * 0.45, np.full(X.shape, 0.45) + img[..., 0] * 0.3 - plot * 0.2 + cr * 0.15,
                                             np.full(X.shape, 0.2) + img[..., 0] * 0.2 + crop[..., 1] * 0.25]), 0, 1) * 255).astype(np.uint8)).resize((w * 2, h * 2))
    S = im.width / sp["w"]
    d = ImageDraw.Draw(im)
    pt = lambda p: ((p[0] - sp["x0"]) * S, (-p[1] - sp["z0"]) * S)
    d.line([pt(p) for p in bnd] + [pt(bnd[0])], fill=(255, 255, 255), width=1)
    d.rectangle([*pt((-8.12, 17.12)), *pt((8.12, 10.88))], fill=(90, 70, 55))
    for a, b, *_ in panels:
        d.line([pt(a), pt(b)], fill=(70, 40, 20), width=3)
    for q in gates:
        d.line([pt(q["hinge"]), pt(q["hinge"] + q["leaf"] * 1.75)], fill=(255, 60, 40), width=3)
    for o in terr["rocks"]:
        x, y = pt((o[0], -o[1])); r = o[2] * S; d.ellipse([x - r, y - r, x + r, y + r], fill=(170, 170, 170))
    for o in trees:
        x, y = pt((o[0], -o[1])); d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(20, 90, 30))
    x, y = pt((-10, 5)); d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 0, 0))
    im.save(os.path.join(out, "farm_layout.png"))
    print(json.dumps(data["stats"], ensure_ascii=False))
    print(json.dumps([(f["kind"], f["area"]) for f in data["fields"]]))
    print(json.dumps([(q["name"], q["center"]) for q in data["gates"]], ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
