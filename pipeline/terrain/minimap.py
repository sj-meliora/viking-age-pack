"""집의 맵을 위에서 내려다본 지도 그림으로 굽는다. 게임의 미니맵이 쓴다 (#90).

쓰는 법: python3 pipeline/terrain/minimap.py [out_dir]   (기본: pipeline/results/terrain)

만드는 것:
- home-map.png, home-map-winter.png  지도 그림 (위쪽이 북쪽, 1 m에 3화소). 겨울은 눈 덮인 색이다
- home-map.json                      그림이 덮는 범위 (게임의 좌표: x 동쪽, z 남쪽)

손으로 그리지 않고 게임이 읽는 자료(terrain.json, terrain.bin, farm.json, longhouse.json, yard.json, beach.json)로 그린다. 땅이나
농장을 다시 구우면 이 스크립트도 다시 돌린다. 글자는 넣지 않는다. 작은 화면에서 읽히도록 길과 울타리, 건물은 실제보다 굵게 그리되,
자리와 방향은 그대로 둔다. (모양과 수치는 Claude가 정한 결정이다)
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fjord as F  # noqa: E402

RES = os.path.join(HERE, "..", "results")
# 덮는 범위: 걸을 수 있는 땅(x -48~185)과 낚싯배가 다니는 물(물가에서 130 m)에, 미니맵이 가장자리에서 비지 않을 여유를 더한 것
X0, Z0, X1, Z1 = -180.0, -120.0, 250.0, 230.0
PX = 3   # 1 m의 화소 수
SS = 2   # 이만큼 크게 그려서 줄인다

PAL = {
    "summer": dict(grass=(139, 150, 92), high=(118, 126, 88), forest=(82, 102, 66), gravel=(186, 176, 152), rock=(138, 134, 124),
                   soil=(120, 100, 74), path=(214, 194, 150), barley=(214, 184, 98), oats=(196, 190, 122), furrow=(170, 146, 82),
                   garden=(112, 88, 60), bed=(108, 140, 72), sty=(128, 104, 78), mud=(92, 72, 54),
                   pine=(58, 82, 54), leaf=(98, 126, 62), hay=(222, 192, 104)),
    "winter": dict(grass=(226, 230, 232), high=(212, 218, 222), forest=(172, 184, 184), gravel=(198, 198, 194), rock=(150, 150, 150),
                   soil=(190, 190, 188), path=(196, 188, 176), barley=(236, 236, 230), oats=(230, 232, 230), furrow=(208, 208, 202),
                   garden=(206, 202, 196), bed=(224, 226, 226), sty=(196, 188, 178), mud=(150, 138, 126),
                   pine=(92, 112, 104), leaf=(150, 152, 146), hay=(222, 214, 186)),
}
ROOF, ROOF_LIT, INK, WOOD, FENCE = (134, 78, 48), (166, 102, 62), (52, 38, 28), (150, 112, 72), (98, 74, 50)
SHALLOW, DEEP = (140, 186, 194), (48, 88, 118)  # 원해의 지도(offshore.py의 paint)와 같은 물빛


def load():
    j = lambda *p: json.load(open(os.path.join(RES, *p)))  # noqa: E731
    t = j("terrain", "terrain.json")
    blob = open(os.path.join(RES, "terrain", "terrain.bin"), "rb").read()
    n, s, f = t["near"], t["splat"], t["forest"]
    near = np.frombuffer(blob, np.float32, n["nx"] * n["nz"], n["off"]).reshape(n["nz"], n["nx"])
    splat = np.frombuffer(blob, np.uint8, s["px"][0] * s["px"][1] * 4, s["off"]).reshape(s["px"][1], s["px"][0], 4) / 255.0
    trees = np.frombuffer(blob, np.float32, f["n"] * f["stride"], f["off"]).reshape(-1, f["stride"])
    return t, j("farm", "farm.json"), j("farm", "yard.json"), j("farm", "beach.json"), j("longhouse", "longhouse.json")["game"], near, splat, trees


def mix(a, b, k):
    return a * (1 - k[..., None]) + np.asarray(b, float) * k[..., None]


def ground(t, near, splat, pal):
    """땅과 물의 색. 가까운 땅은 게임이 읽는 격자를, 그 밖은 같은 높이 함수를 쓴다."""
    w, h = int((X1 - X0) * PX), int((Z1 - Z0) * PX)
    x, z = np.meshgrid(X0 + (np.arange(w) + 0.5) / PX, Z0 + (np.arange(h) + 0.5) / PX)
    n, s = t["near"], t["splat"]
    q = np.concatenate([F.ground(x[j:j + 64], -z[j:j + 64]) for j in range(0, h, 64)])
    fx, fz = (x - n["x0"]) / n["step"], (z - n["z0"]) / n["step"]
    inside = (fx >= 0) & (fz >= 0) & (fx <= n["nx"] - 1) & (fz <= n["nz"] - 1)
    q = np.where(inside, ndimage.map_coordinates(near.astype(float), [fz, fx], order=1, mode="nearest"), q)
    sc = s["px"][0] / s["w"]
    lay = [np.where(inside, ndimage.map_coordinates(splat[..., k], [(z - s["z0"]) * sc - 0.5, (x - s["x0"]) * sc - 0.5], order=1, mode="nearest"), 0) for k in range(4)]
    smooth = ndimage.gaussian_filter(q, PX * 0.8)
    gz, gx = np.gradient(smooth, 1.0 / PX)
    slope = np.hypot(gx, gz)
    ss = lambda a, b, v: (lambda k: k * k * (3 - 2 * k))(np.clip((v - a) / (b - a), 0, 1))  # noqa: E731
    c = np.empty((h, w, 3))
    c[:] = pal["grass"]
    c = mix(c, pal["high"], ss(3.5, 8, q))
    # 가까운 격자의 가장자리 8 m에서 두 자료를 섞는다. 바로 바꾸면 지도에 네모난 이음매가 보인다
    rim = np.minimum(np.minimum(fx, n["nx"] - 1 - fx), np.minimum(fz, n["nz"] - 1 - fz)) * n["step"]
    away = 1 - ss(0, 8, rim)
    lay = [a * (1 - away) for a in lay]
    c = mix(c, pal["forest"], np.maximum(lay[3], ss(8, 14, q) * away))
    c = mix(c, pal["rock"], np.maximum(lay[1] * (1 - 0.75 * ss(-58, -66, z)), ss(1.6, 2.6, slope) * away))
    c = mix(c, pal["gravel"], np.maximum(lay[0], ss(1.0, 0.4, q) * away))
    c = mix(c, pal["soil"], lay[2])
    lit = (gx * 0.62 + gz * 0.5 + 0.8) / np.sqrt(gx ** 2 + gz ** 2 + 1)  # 북서쪽에서 비추는 볕 (gz는 남쪽으로 오르는 기울기)
    c *= (0.70 + 0.375 * np.clip(lit, 0.35, 1.25))[..., None]
    d = np.clip(-q / 14.0, 0, 1) ** 0.6
    sea = mix(np.broadcast_to(np.array(SHALLOW, float), c.shape), DEEP, d)
    wet = np.clip(-q / 0.06 + 0.5, 0, 1)  # 물가의 선이 톱니로 보이지 않게 한다
    c = c * (1 - wet[..., None]) + sea * wet[..., None]
    edge = np.exp(-((q + 0.05) / 0.12) ** 2) * 0.5
    return mix(c, (236, 238, 228), edge)


def paint(season, data):
    t, farm, yard, beach, house, near, splat, trees = data
    pal = PAL[season]
    base = Image.fromarray(ground(t, near, splat, pal).clip(0, 255).astype(np.uint8))
    K = PX * SS
    im = base.resize((base.width * SS, base.height * SS), Image.BICUBIC)
    d = ImageDraw.Draw(im)
    p = lambda x, z: ((x - X0) * K, (z - Z0) * K)  # noqa: E731

    def line(pts, w, col):
        q = [p(*a) for a in pts]
        d.line(q, fill=col, width=max(1, round(w * K)), joint="curve")
        for a in (q[0], q[-1]):
            dot(a, w / 2, col, raw=True)

    def dot(a, r, col, raw=False, edge=None):
        x, y = a if raw else p(*a)
        r *= K
        d.ellipse([x - r, y - r, x + r, y + r], fill=col, outline=edge, width=max(1, round(0.25 * K)) if edge else 0)

    def turned(o, pts):
        """물건의 좌표를 게임의 좌표로 옮긴다 (Godot의 y축 회전)."""
        c, s = math.cos(o["yaw"]), math.sin(o["yaw"])
        return [(o["x"] + a * c + b * s, o["z"] - a * s + b * c) for a, b in pts]

    def building(o, hw, hd):
        """지붕: 용마루에서 한쪽은 밝고 한쪽은 어둡게 칠해, 작아도 집으로 읽히게 한다."""
        box = lambda x0, z0, x1, z1: [p(*a) for a in turned(o, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)])]  # noqa: E731
        e = 0.45
        d.polygon(box(-hw - e, -hd - e, hw + e, hd + e), fill=INK)
        if hw >= hd:
            d.polygon(box(-hw, -hd, hw, 0), fill=ROOF_LIT)
            d.polygon(box(-hw, 0, hw, hd), fill=ROOF)
        else:
            d.polygon(box(-hw, -hd, 0, hd), fill=ROOF_LIT)
            d.polygon(box(0, -hd, hw, hd), fill=ROOF)

    # 밭과 텃밭, 돼지우리
    for f in farm["fields"]:
        poly = [p(*a) for a in f["poly"]]
        d.polygon(poly, fill=pal[f["kind"]])
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).polygon(poly, fill=150)
        rows = Image.new("L", im.size, 0)
        rd = ImageDraw.Draw(rows)
        x0, x1 = min(a[0] for a in poly), max(a[0] for a in poly)
        for i in range(int((x1 - x0) / (3.0 * K)) + 1):
            x = x0 + (i + 0.5) * 3.0 * K
            rd.line([x, 0, x, im.height], fill=255, width=round(0.8 * K))
        im.paste(pal["furrow"], (0, 0), Image.fromarray(np.minimum(np.asarray(mask), np.asarray(rows))))
        d.line(poly + poly[:1], fill=pal["furrow"], width=round(0.6 * K))
    for q in farm["plots"]:
        x0, z0, x1, z1 = q["rect"]
        d.rectangle([*p(x0, z0), *p(x1, z1)], fill=pal["garden" if q["name"] == "garden" else "sty"])
        if q["name"] == "garden":
            for i in range(4):
                z = z0 + 1.3 + i * (z1 - z0 - 2.0) / 3.3
                line([(x0 + 1.2, z), (x1 - 1.2, z)], 0.9, pal["bed"])
    dot(farm["wallow"][:2], farm["wallow"][2], pal["mud"])
    # 개울: [x, z, 물의 높이, 폭]
    st = [a for a in t["stream"] if a[2] > -0.2]
    line([(a[0], a[1]) for a in st], 2.6, (104, 156, 172))
    # 길
    for q in farm["paths"]:
        line(q["pts"], q["width"] + 0.5, pal["path"])
    # 다리와 선착장
    b = t["bridge"]
    line([b["a"], b["b"]], b["half"] * 2 + 1.0, INK)
    line([b["a"], b["b"]], b["half"] * 2 + 0.2, WOOD)
    b = t["jetty"]
    line([b["a"], b["b"]], b["half"] * 2 + 1.4, INK)
    line([b["a"], b["b"]], b["half"] * 2 + 0.6, WOOD)
    # 울타리
    for q in farm["panels"]:
        line([q[0:2], q[2:4]], 0.7, FENCE)
    # 나무
    r = np.random.default_rng(7)
    m = (trees[:, 0] > X0 - 5) & (trees[:, 0] < X1 + 5) & (trees[:, 2] > Z0 - 5) & (trees[:, 2] < Z1 + 5)
    all_trees = [(a[0], a[2], int(a[3]) // 6 < 2) for a in trees[m]] + [(a[0], a[1], not a[2]) for a in t["trees"]]
    for x, z, dark in sorted(all_trees, key=lambda a: a[1]):
        col = np.array(pal["pine" if dark else "leaf"]) * r.uniform(0.9, 1.1)
        dot((x + 0.35, z + 0.45), 1.75, tuple((col * 0.72).astype(int)))
        dot((x, z), 1.6, tuple(col.astype(int)))
    for a in t["rocks"]:
        if a[2] >= 0.9:
            dot(a[:2], a[2] * 0.9, pal["rock"], edge=(92, 90, 84))
    for a in farm["haystacks"]:
        dot((a["x"], a["z"]), 1.5, pal["hay"], edge=(130, 104, 56))
    # 마당과 해변의 것
    for a in farm["yard"] + farm["beach"]:
        n = a["name"]
        if n == "well":
            dot((a["x"], a["z"]), 1.5, (206, 204, 196), edge=INK)
            dot((a["x"], a["z"]), 0.7, (70, 110, 130))
        elif n == "storehouse":
            building(a, *yard[n]["roof"]["half"])
        elif n == "smokehouse":
            building(a, *beach[n]["roof"]["half"])
        elif n == "sty":
            building(a, 2.2, 1.3)
        elif n.startswith("rack"):
            line(turned(a, [(-1.72, 0), (1.72, 0)]), 0.8, INK)
        elif n == "woodpile":
            line(turned(a, [(-1.1, 0), (1.1, 0)]), 0.9, WOOD)
    # 묶어 둔 배는 움직이는 것이라 게임이 기호로 그린다
    hp = t["house"]
    building({"x": hp["pos"][0], "z": hp["pos"][2], "yaw": hp["yaw"]}, house["rect"][0] / 2, house["rect"][1] / 2)
    return im.resize(base.size, Image.LANCZOS)


def main(out):
    data = load()
    for season, name in (("summer", "home-map.png"), ("winter", "home-map-winter.png")):
        im = paint(season, data)
        im.save(os.path.join(out, name), optimize=True)
        print(name, im.size, "%.2f MB" % (os.path.getsize(os.path.join(out, name)) / 1e6))
    json.dump({"note": "pipeline/terrain/minimap.py가 만든다. 게임의 좌표(x 동쪽, z 남쪽)다.", "x0": X0, "z0": Z0, "w": X1 - X0, "h": Z1 - Z0, "px": PX},
              open(os.path.join(out, "home-map.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(RES, "terrain"))
