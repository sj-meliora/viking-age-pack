"""소나무(구주소나무), 가문비나무(독일가문비), 자작나무(은자작)를 Blender의 스크립트로 만들어 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/vegetation/trees.py <out_dir> [--species pine,spruce,birch] [--tex-scale 0.5] [--skip-tex]

만드는 것 (<out_dir> 아래):
- tex/<종>-*.jpg/png: tree_tex.py가 그리는 껍질과 잎의 텍스처
- <종>.glb: 가까이에서 보는 나무 세 그루(a, b, c). 그루마다 노드 하나(이름 "<종>-a" 등)이고, 메시 하나에 재질 둘
  (껍질, 잎)이 들어 있다. 메시의 원점은 줄기의 밑동(땅의 높이)이고, 위가 +Y, 1 = 1 m다. 노드는 보기 좋게
  x로 12 m씩 떨어뜨려 두었다. 게임에서는 노드의 자리를 쓰지 말고 메시만 쓴다.
- trees.json: 그루마다 키, 수관의 폭, 삼각형 수, 노드 이름, 경계 상자(glTF의 축, m)

나무의 모양은 씨앗(seed)으로 정해진다. VARIANTS의 앞의 셋(a, b, c)이 GLB로 나가고, 뒤의 셋(d, e, f)은
먼 나무의 그림(impostor.py)에만 쓴다.

방법 (Claude가 정한 결정):
- 줄기와 굵은 가지는 각진 관(줄기 7~8면, 가지 4~5면)이다. 껍질 텍스처의 띠(A, T, B, Br)를 높이에 따라 나눠 쓴다.
- 잎은 알파로 오린 카드다. 카드마다 앞면과 뒷면을 따로 두고(한 면만 그리는 재질), 노멀은 카드의 면이 아니라
  수관(또는 뭉치)의 가운데에서 바깥으로 향하게 둔다. 그래서 카드가 모여 하나의 덩어리처럼 빛을 받는다.
- 꼭짓점 색(COLOR_0)에 수관 안쪽과 아래쪽의 그늘(앰비언트 오클루전의 어림)과 카드마다의 작은 색 차이를 넣는다.
"""
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tree_tex as TT  # noqa: E402

UP = np.array([0.0, 0.0, 1.0])

# 종마다 씨앗 여섯. 앞의 셋이 GLB(a, b, c), 뒤의 셋은 먼 나무의 그림에만 쓴다.
VARIANTS = {
    "pine": [101, 102, 103, 104, 105, 106],
    "spruce": [201, 202, 203, 204, 205, 206],
    "birch": [301, 302, 303, 304, 305, 306],
}
LETTERS = "abcdef"
NEAR = 3
# 숲에서 자란 꼴(수관이 깊고 좁다). 나머지는 트인 곳에서 자란 꼴(수관이 넓고 얕다). 가문비나무는 하나뿐이다.
FOREST = {
    "pine": [False, False, True, False, True, True],
    "spruce": [False] * 6,
    "birch": [False, False, True, False, True, True],
}


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def smooth(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def any_perp(a):
    t = UP if abs(a[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    return unit(np.cross(a, t))


def rot(v, axis, ang):
    axis = unit(axis)
    return v * math.cos(ang) + np.cross(axis, v) * math.sin(ang) + axis * np.dot(axis, v) * (1 - math.cos(ang))


class Mesh:
    """나무 한 그루. 면마다 (꼭짓점 번호, uv, 색, 노멀, 재질 번호)를 모은다."""

    def __init__(self):
        self.V = []
        self.F = []

    def add(self, pts, uvs, cols, nrms, mat):
        base = len(self.V)
        self.V.extend([tuple(map(float, p)) for p in pts])
        self.F.append((tuple(range(base, base + len(pts))), [tuple(map(float, u)) for u in uvs],
                       [tuple(map(float, c)) for c in cols], [tuple(map(float, unit(n))) for n in nrms], mat))

    def tris(self, mat=None):
        return sum(len(f[0]) - 2 for f in self.F if mat is None or f[4] == mat)


# ---------------------------------------------------------------- 관 (줄기와 가지)

def frames(pts):
    pts = np.asarray(pts, float)
    n = len(pts)
    T = np.zeros_like(pts)
    for i in range(n):
        a = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        T[i] = unit(a)
    N = [any_perp(T[0])]
    for i in range(1, n):
        v = N[-1] - T[i] * np.dot(N[-1], T[i])
        N.append(unit(v))
    N = np.array(N)
    B = np.cross(T, N)
    return T, N, B


def tube(m, pts, radii, sides, ucol, cols, v_start=None, v_end=None, aspect=TT.BARK_ASPECT, twist=0.0):
    """관을 만든다. ucol=(u0, u1)은 껍질 텍스처의 띠다. v는 길이를 따라 둘레에 비례해서 늘어난다.
    v_start나 v_end 가운데 하나를 준다. 돌려주는 값은 (처음 v, 끝 v)."""
    pts = np.asarray(pts, float)
    T, N, B = frames(pts)
    u0, u1 = ucol[0] + 0.002, ucol[1] - 0.002
    vs = [0.0]
    for i in range(1, len(pts)):
        circ = 2 * math.pi * 0.5 * (radii[i] + radii[i - 1])
        vs.append(vs[-1] + np.linalg.norm(pts[i] - pts[i - 1]) / (aspect * max(circ, 0.02)))
    vs = np.array(vs)
    vs = vs - vs[-1] + v_end if v_end is not None else vs + (v_start or 0.0)
    rings = []
    for i, p in enumerate(pts):
        ring = []
        for k in range(sides + 1):
            a = 2 * math.pi * k / sides + twist
            d = N[i] * math.cos(a) + B[i] * math.sin(a)
            ring.append((p + d * radii[i], d, (u0 + (u1 - u0) * k / sides, vs[i])))
        rings.append(ring)
    for i in range(len(pts) - 1):
        for k in range(sides):
            q = [rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]]
            cc = [cols[i], cols[i], cols[i + 1], cols[i + 1]]
            m.add([x[0] for x in q], [x[2] for x in q], cc, [x[1] for x in q], 0)
    return vs[0], vs[-1]


def arc(p0, az, elev_fn, L, n):
    """p0에서 방위각 az로 길이 L만큼 뻗는 곡선. elev_fn(s)는 0~1의 자리에서의 올려본각(라디안)."""
    pts = [np.asarray(p0, float)]
    for i in range(n):
        s = (i + 0.5) / n
        e = elev_fn(s)
        d = np.array([math.cos(e) * math.cos(az), math.cos(e) * math.sin(az), math.sin(e)])
        pts.append(pts[-1] + d * (L / n))
    return np.array(pts)


def trunk_path(rng, H, top, wobble, lean, nseg):
    zs = np.concatenate([[-0.4, 0.0, 0.35, 0.9], np.linspace(1.8, top, nseg)])
    ph = rng.uniform(0, 2 * math.pi, 4)
    lam = rng.uniform(0.45, 0.75, 2) * H
    pts = []
    for z in zs:
        t = max(z, 0) / H
        amp = wobble * t ** 1.4
        x = lean[0] * max(z, 0) + amp * math.sin(2 * math.pi * z / lam[0] + ph[0])
        y = lean[1] * max(z, 0) + amp * math.sin(2 * math.pi * z / lam[1] + ph[1])
        pts.append((x, y, z))
    return np.array(pts)


def trunk_at(path, z):
    zs = path[:, 2]
    i = int(np.clip(np.searchsorted(zs, z) - 1, 0, len(zs) - 2))
    t = (z - zs[i]) / (zs[i + 1] - zs[i])
    return path[i] + (path[i + 1] - path[i]) * t


def split_zones(path, radii, cols, zone_z):
    """줄기를 A(아래), T(넘어가는 띠), B(위)로 나눈다. 경계에 고리를 하나씩 끼워 넣는다."""
    zs = path[:, 2]

    def insert(path, radii, cols, z):
        zs = path[:, 2]
        if np.any(np.abs(zs - z) < 1e-3):
            return path, radii, cols
        i = int(np.searchsorted(zs, z))
        t = (z - zs[i - 1]) / (zs[i] - zs[i - 1])
        p = path[i - 1] + (path[i] - path[i - 1]) * t
        r = radii[i - 1] + (radii[i] - radii[i - 1]) * t
        c = cols[i - 1] + (cols[i] - cols[i - 1]) * t
        return np.insert(path, i, p, 0), np.insert(radii, i, r), np.insert(cols, i, c, 0)

    for z in zone_z:
        path, radii, cols = insert(path, radii, cols, z)
    zs = path[:, 2]
    out = []
    bounds = [-1e9] + list(zone_z) + [1e9]
    for j in range(3):
        sel = np.where((zs >= bounds[j] - 1e-3) & (zs <= bounds[j + 1] + 1e-3))[0]
        out.append((path[sel], radii[sel], cols[sel]))
    return out


def build_trunk(m, path, radii, cols, sides, z_a, t_len):
    """껍질의 띠를 나눠 줄기를 만든다. T의 길이는 t_len(m)이다."""
    (pa, ra, ca), (pt, rt, ct), (pb, rb, cb) = split_zones(path, radii, cols, [z_a, z_a + t_len])
    C = TT.BARK_COLS
    tube(m, pa, ra, sides, C["A"], ca, v_end=0.0)
    # T: v는 0에서 1까지 꼭 한 번
    vs = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pt, axis=0), axis=1))])
    vs = vs / vs[-1]
    T, N, B = frames(pt)
    u0, u1 = C["T"][0] + 0.002, C["T"][1] - 0.002
    rings = []
    for i, p in enumerate(pt):
        ring = []
        for k in range(sides + 1):
            a = 2 * math.pi * k / sides
            d = N[i] * math.cos(a) + B[i] * math.sin(a)
            ring.append((p + d * rt[i], d, (u0 + (u1 - u0) * k / sides, vs[i])))
        rings.append(ring)
    for i in range(len(pt) - 1):
        for k in range(sides):
            q = [rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]]
            m.add([x[0] for x in q], [x[2] for x in q], [ct[i], ct[i], ct[i + 1], ct[i + 1]], [x[1] for x in q], 0)
    tube(m, pb, rb, sides, C["B"], cb, v_start=1.0)


# ---------------------------------------------------------------- 카드 (잎)

def card(m, rows, cell, nrm_fn, col_fn):
    """rows: [(점, 카드 안의 (x, y) m)...]의 줄들. cell은 tree_tex.FOLIAGE의 칸, 크기는 cell['_scale']로 맞춘다.
    앞면과 뒷면을 따로 만든다. 노멀과 색은 점마다 nrm_fn(p), col_fn(p)로 정한다."""
    u0, v0, u1, v1 = cell["uv"]
    sx, sy = cell["_size"]
    au, av = cell["anchor"]

    def uv(xy):
        u = au + xy[0] / sx
        v = av + xy[1] / sy
        return (u0 + (u1 - u0) * u, v0 + (v1 - v0) * v)

    for r in range(len(rows) - 1):
        a, b = rows[r], rows[r + 1]
        quad = [a[0], b[0], b[1], a[1]]
        pts = [q[0] for q in quad]
        uvs = [uv(q[1]) for q in quad]
        nrms = [nrm_fn(p) for p in pts]
        cols = [col_fn(p) for p in pts]
        m.add(pts, uvs, cols, nrms, 1)
        m.add(pts[::-1], uvs[::-1], cols[::-1], nrms[::-1], 1)


def flat_card(m, center, xaxis, yaxis, cell, scale, nrm_fn, col_fn):
    """평평한 카드. 칸의 붙는 점(anchor)이 center에 온다. scale은 칸의 실제 크기에 곱하는 배율."""
    c = dict(cell)
    sx, sy = cell["size"][0] * scale, cell["size"][1] * scale
    c["_size"] = (sx, sy)
    au, av = cell["anchor"]
    x0, x1 = -au * sx, (1 - au) * sx
    y0, y1 = -av * sy, (1 - av) * sy
    P = lambda x, y: center + xaxis * x + yaxis * y
    rows = [((P(x0, y0), (x0, y0)), (P(x1, y0), (x1, y0))), ((P(x0, y1), (x0, y1)), (P(x1, y1), (x1, y1)))]
    card(m, rows, c, nrm_fn, col_fn)


def jitter_col(rng, base, amt=0.06):
    k = 1 + rng.uniform(-amt, amt)
    w = rng.uniform(-amt, amt) * 0.6
    return np.array([base * k * (1 + w), base * k, base * k * (1 - w)])


# ---------------------------------------------------------------- 소나무

def pine(seed, forest=False):
    rng = np.random.default_rng(seed)
    m = Mesh()
    H = rng.uniform(14, 20)
    r0 = 0.012 * H + rng.uniform(0.06, 0.1)
    cb = H * (rng.uniform(0.44, 0.54) if forest else rng.uniform(0.5, 0.64))  # 수관의 아래 끝
    reach = 0.68 if forest else 1.0
    top = H * 0.965
    lean = rng.normal(0, 0.025, 2)
    path = trunk_path(rng, H, top, rng.uniform(0.25, 0.5), lean, 9)
    zs = path[:, 2]
    radii = np.array([r0 * (1 - 0.86 * (max(z, 0) / H) ** 0.85) * (1 + 0.5 * math.exp(-max(z, 0) / 0.4)) for z in zs])
    radii[0] *= 1.1
    cols = np.array([[1, 1, 1] * np.array([1.0, 1.0, 1.0]) * (0.7 + 0.3 * smooth(0, 1.5, z)) * (1 - 0.12 * smooth(cb - 2, cb + 2, z))
                     for z in zs])
    z_a = H * rng.uniform(0.28, 0.36)
    t_len = TT.BARK_ASPECT * 2 * math.pi * r0 * (1 - 0.86 * (z_a / H) ** 0.85) * 1.1
    build_trunk(m, path, radii, cols, 8, z_a, t_len)

    pads = []  # (가운데, 반지름, 높이의 비율)
    branches = []
    nb = int(rng.integers(15, 19)) if forest else int(rng.integers(10, 14))
    for j in range(nb):
        t = (j + rng.uniform(0, 0.8)) / nb
        h = cb + (H * 0.93 - cb) * t ** 0.85
        az = j * 2.39996 + rng.uniform(-0.4, 0.4)
        L = H * rng.uniform(0.15, 0.2) * (0.5 + 0.5 * (1 - t) ** 0.6) * rng.uniform(0.85, 1.15) * reach
        e0 = math.radians(rng.uniform(-8, 22) - 10 * t)
        e1 = e0 + math.radians(rng.uniform(12, 38))
        p0 = trunk_at(path, h)
        bp = arc(p0, az, lambda s: e0 + (e1 - e0) * s ** 1.3, L, 3)
        rb = 0.02 + L * 0.02
        branches.append((bp, rb))
        pads.append((bp[-1] + np.array([0, 0, 0.12]), float(np.clip(0.7 + 0.27 * L, 0.95, 1.75) * rng.uniform(0.85, 1.15)), t))
        if L > 2.0:
            mid = bp[2]
            pads.append((mid + np.array([0, 0, 0.25]), pads[-1][1] * 0.75, t))
        if rng.random() < 0.65:
            s0 = 0.5 + rng.uniform(0, 0.15)
            q = bp[1] + (bp[2] - bp[1]) * (s0 * 3 - 1)
            az2 = az + rng.choice([-1, 1]) * rng.uniform(0.45, 0.85)
            L2 = L * rng.uniform(0.4, 0.55)
            fp = arc(q, az2, lambda s: e1 * 0.8 + 0.2 * s, L2, 2)
            branches.append((fp, rb * 0.55))
            pads.append((fp[-1] + np.array([0, 0, 0.1]), pads[-1][1] * 0.8, t))
    # 줄기를 감싸는 뭉치: 수관의 가운데가 비어 보이지 않게
    for z in np.linspace(cb + (H - cb) * (0.15 if forest else 0.35), H * 0.85, 4 if forest else 2):
        pads.append((trunk_at(path, z) + rng.normal(0, 0.25, 3), rng.uniform(0.9, 1.15), (z - cb) / (H - cb)))
    tp = trunk_at(path, top)
    pads.append((tp + np.array([0, 0, 0.1]), rng.uniform(1.1, 1.45), 1.0))
    pads.append((tp + np.array([rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), -0.8]), 1.1, 0.95))
    for bp, rb in branches:
        n = len(bp)
        rr = [rb * (1 - 0.75 * i / (n - 1)) for i in range(n)]
        cc = [np.array([0.92, 0.92, 0.92])] * n
        tube(m, bp, rr, 4, TT.BARK_COLS["Br"], cc, v_start=rng.uniform(0, 1))
    # 수관 아래의 말라 죽은 가지 그루터기
    for k in range(int(rng.integers(4, 9))):
        h = rng.uniform(2.0, cb - 0.5)
        az = rng.uniform(0, 2 * math.pi)
        p0 = trunk_at(path, h)
        L = rng.uniform(0.25, 0.8)
        e = math.radians(rng.uniform(-15, 20))
        sp = arc(p0, az, lambda s: e, L, 1)
        tube(m, sp, [0.03, 0.012], 3, TT.BARK_COLS["Br"], [np.array([0.62, 0.6, 0.6])] * 2, v_start=0)

    # 바늘잎 뭉치: 납작한 구름. 카드는 위로 기운 채 뭉치 안에 흩어진다.
    cells = TT.FOLIAGE["pine"]
    for c, pr, t in pads:
        flat = 0.5
        nc = int(5 + 6 * pr)
        depth = 0.78 + 0.22 * t

        def nrm_fn(p, c=c, pr=pr):
            d = (p - c) / np.array([pr, pr, pr * flat])
            return unit(unit(d) + UP * 0.7)

        for i in range(nc):
            d = unit(rng.normal(0, 1, 3) + np.array([0, 0, 0.3]))
            frac = rng.uniform(0.1, 0.6)
            pos = c + np.array([d[0] * pr, d[1] * pr, d[2] * pr * flat]) * frac
            n = unit(d * 0.9 + UP * 0.45 + rng.normal(0, 0.5, 3))
            xa = rot(any_perp(n), n, rng.uniform(0, 2 * math.pi))
            ya = np.cross(n, xa)
            base = jitter_col(rng, 1.0, 0.07)

            def col_fn(p, c=c, pr=pr, base=base, depth=depth):
                k = 0.6 + 0.4 * smooth(-0.9, 0.7, (p[2] - c[2]) / (pr * flat))
                return base * k * depth

            flat_card(m, pos, xa, ya, cells[int(rng.integers(4))], pr * rng.uniform(0.85, 1.15) * 1.0, nrm_fn, col_fn)
    return m, {"height": float(H), "crown_base": float(cb)}


# ---------------------------------------------------------------- 가문비나무

def spruce(seed, forest=False):
    rng = np.random.default_rng(seed)
    m = Mesh()
    H = rng.uniform(12, 22)
    r0 = 0.011 * H + rng.uniform(0.05, 0.08)
    Rmax = H * rng.uniform(0.13, 0.16)
    hb = rng.uniform(0.25, 0.6)
    top = H - 0.3
    path = trunk_path(rng, H, top, rng.uniform(0.04, 0.1), rng.normal(0, 0.008, 2), 8)
    zs = path[:, 2]
    radii = np.array([max(0.025, r0 * (1 - 0.95 * (max(z, 0) / H)) * (1 + 0.45 * math.exp(-max(z, 0) / 0.35))) for z in zs])
    # 빽빽한 수관 안의 줄기는 그늘이 져서 어둡다
    cols = np.array([np.ones(3) * (0.65 + 0.25 * smooth(0, 1.5, z)) * (1 - 0.4 * smooth(hb + 1.0, hb + 4.0, z)) for z in zs])
    z_a = H * 0.12
    t_len = TT.BARK_ASPECT * 2 * math.pi * r0 * 0.9
    build_trunk(m, path, radii, cols, 7, z_a, t_len)

    cells = TT.FOLIAGE["spruce"]
    nw = int(rng.integers(38, 43))
    span = top - 0.4 - hb
    z = hb
    w = 0
    while z < top - 0.35:
        t = (z - hb) / (H - hb)
        R = Rmax * (1 - t) ** 0.92 + 0.12
        if t < 0.12:
            R *= 0.88 + t
        nbw = 4 if t < 0.8 else 3
        az0 = w * 2.39996 + rng.uniform(-0.3, 0.3)
        p0 = trunk_at(path, z)
        for k in range(nbw):
            az = az0 + 2 * math.pi * k / nbw + rng.uniform(-0.35, 0.35)
            e0 = math.radians(-26 + 50 * smooth(0.3, 0.95, t) + rng.uniform(-8, 8))
            etip = e0 + math.radians(rng.uniform(12, 26))
            droop = math.radians(10 * (1 - t))
            L = R * rng.uniform(0.85, 1.12) / max(0.6, math.cos(e0))
            nseg = 2 if L > 1.5 else 1
            bp = arc(p0, az, lambda s: e0 + (etip - e0) * s ** 1.6 - droop * math.sin(math.pi * s), L, nseg)
            tan = unit(bp[-1] - bp[0])
            upp = unit(UP - tan * np.dot(UP, tan))
            hdir = np.array([math.cos(az), math.sin(az), 0.0])
            # 가지마다 카드 둘을 가지의 축을 따라 엇갈려 세운다 (위로 본 X자)
            r0_ = math.radians(rng.uniform(22, 48))
            for roll in (r0_, -r0_ - math.radians(rng.uniform(-8, 8))):
                wdir = rot(upp, tan, roll)
                cell = dict(cells[int(rng.integers(len(cells)))])
                sx = L / 0.98
                sy = max(sx * cell["size"][1] / cell["size"][0], 0.5)
                cell["_size"] = (sx, sy)
                au, av = cell["anchor"]
                rows = []
                acc = 0.0
                for i, p in enumerate(bp):
                    if i > 0:
                        acc += np.linalg.norm(bp[i] - bp[i - 1])
                    ti = unit(bp[min(i + 1, len(bp) - 1)] - bp[max(i - 1, 0)])
                    wi = unit(wdir - ti * np.dot(wdir, ti))
                    ytop, ybot = (1 - av) * sy, -av * sy
                    rows.append(((p + wi * ybot, (acc, ybot)), (p + wi * ytop, (acc, ytop))))
                base = jitter_col(rng, 1.0, 0.06)

                def nrm_fn(p, hdir=hdir):
                    return unit(hdir * 0.85 + UP * 0.55)

                def col_fn(p, p0=p0, L=L, base=base, t=t):
                    s = np.linalg.norm((p - p0)[:2]) / max(L, 0.3)
                    return base * (0.5 + 0.5 * smooth(0.0, 0.9, s)) * (0.75 + 0.25 * t)

                card(m, rows, cell, nrm_fn, col_fn)
        z += span / nw * rng.uniform(0.85, 1.15) * (1.1 - 0.2 * t)
        w += 1
    # 꼭대기의 곧은 순: 가지 카드 둘을 세로로 엇갈려 세운다
    tp = trunk_at(path, top)
    for k in range(2):
        a = rng.uniform(0, math.pi) + k * math.pi / 2
        xa = np.array([math.cos(a), math.sin(a), 0.0])
        cell = cells[int(rng.integers(len(cells)))]

        def nrm_fn(p):
            return UP

        flat_card(m, tp - UP * 0.6, UP, np.cross(xa, UP) * -1, cell, 0.32, nrm_fn, lambda p: np.ones(3) * 0.95)
    return m, {"height": float(H), "crown_base": float(hb)}


# ---------------------------------------------------------------- 자작나무

def birch(seed, forest=False):
    rng = np.random.default_rng(seed)
    m = Mesh()
    H = rng.uniform(9, 15) * (1.12 if forest else 1.0)
    r0 = 0.011 * H + rng.uniform(0.04, 0.07)
    cb = H * (rng.uniform(0.45, 0.55) if forest else rng.uniform(0.3, 0.42))
    top = H * 0.9
    lean = rng.normal(0, 0.04, 2)
    path = trunk_path(rng, H, top, rng.uniform(0.2, 0.45), lean, 8)
    zs = path[:, 2]
    radii = np.array([max(0.03, r0 * (1 - 0.85 * (max(z, 0) / H) ** 0.9) * (1 + 0.4 * math.exp(-max(z, 0) / 0.35))) for z in zs])
    cols = np.array([np.ones(3) * (0.78 + 0.22 * smooth(0, 1.2, z)) for z in zs])
    build_trunk(m, path, radii, cols, 8, 0.3, TT.BARK_ASPECT * 2 * math.pi * r0 * 1.15)

    Rmax = H * (rng.uniform(0.13, 0.16) if forest else rng.uniform(0.17, 0.21))
    cz = cb + (H - cb) * 0.52
    hz = (H - cb) * 0.55
    attach = []  # (점, 바깥 방향)
    nb = int(rng.integers(11, 17))
    for j in range(nb):
        t = (j + rng.uniform(0, 0.8)) / nb
        h = cb + (top - 0.6 - cb) * t
        az = j * 2.39996 + rng.uniform(-0.45, 0.45)
        e0 = math.radians(rng.uniform(45, 65) + 10 * t)
        bend = math.radians(rng.uniform(40, 75))
        Rc = Rmax * math.sin(math.pi * (0.18 + 0.78 * t)) ** 0.7
        L = Rc / max(0.45, math.cos(e0 * 0.8)) * rng.uniform(0.85, 1.15)
        p0 = trunk_at(path, h)
        bp = arc(p0, az, lambda s: e0 - bend * s ** 1.6, L, 3)
        rb = 0.018 + 0.016 * L
        cc = [np.ones(3) * (0.9 - 0.25 * i / 3) for i in range(4)]
        tube(m, bp, [rb * (1 - 0.8 * i / 3) for i in range(4)], 4, TT.BARK_COLS["Br"], cc, v_start=rng.uniform(0, 1))
        out = np.array([math.cos(az), math.sin(az), 0.0])
        for s in np.arange(rng.uniform(0.25, 0.4), 1.0, rng.uniform(0.12, 0.18)):
            i = min(2, int(s * 3))
            q = bp[i] + (bp[i + 1] - bp[i]) * (s * 3 - i)
            attach.append((q, out))
        attach.append((bp[-1], out))
        for k in range(int(rng.integers(1, 3))):
            s0 = rng.uniform(0.35, 0.7)
            i = min(2, int(s0 * 3))
            q = bp[i] + (bp[i + 1] - bp[i]) * (s0 * 3 - i)
            az2 = az + rng.choice([-1, 1]) * rng.uniform(0.5, 1.0)
            L2 = L * rng.uniform(0.35, 0.55)
            e2 = e0 * 0.7
            sp = arc(q, az2, lambda s: e2 - bend * 1.2 * s ** 1.4, L2, 2)
            tube(m, sp, [rb * 0.45, rb * 0.28, rb * 0.12], 3, TT.BARK_COLS["Br"], [np.ones(3) * 0.62] * 3, v_start=0)
            o2 = np.array([math.cos(az2), math.sin(az2), 0.0])
            attach.append((sp[1], o2))
            attach.append((sp[-1], o2))
    tp = trunk_at(path, top)
    for k in range(4):
        a = rng.uniform(0, 2 * math.pi)
        attach.append((tp + np.array([math.cos(a) * 0.4, math.sin(a) * 0.4, 0.2]), np.array([math.cos(a), math.sin(a), 0])))

    cells = TT.FOLIAGE["birch"]
    radii_e = np.array([Rmax, Rmax, hz])
    center = np.array([path[-1][0] * 0.5, path[-1][1] * 0.5, cz])

    def nrm_fn(p):
        d = (p - center) / radii_e
        return unit(unit(d) + UP * 0.45)

    def ao_of(p):
        d = np.linalg.norm((p - center) / radii_e)
        k = 0.5 + 0.5 * smooth(0.2, 1.0, d)
        return k * (0.85 + 0.15 * smooth(-1, 1, (p[2] - cz) / hz))

    for q, out in attach:
        for k in range(int(rng.integers(2, 4))):
            hd = unit(np.array([0, 0, -1.0]) + out * rng.uniform(0.15, 0.55) + rng.normal(0, 0.18, 3))
            face_az = math.atan2(out[1], out[0]) + rng.uniform(-1.2, 1.2)
            fn = np.array([math.cos(face_az), math.sin(face_az), 0.0])
            xa = unit(np.cross(-hd, fn))
            if np.linalg.norm(xa) < 1e-3:
                xa = any_perp(hd)
            ya = -hd
            base = jitter_col(rng, 1.0, 0.07)
            sc = rng.uniform(1.0, 1.5)
            flat_card(m, q + rng.normal(0, 0.1, 3), xa, ya, cells[int(rng.integers(4))], sc, nrm_fn,
                      lambda p, base=base: base * ao_of(p))
    return m, {"height": float(H), "crown_base": float(cb)}


BUILDERS = {"pine": pine, "spruce": spruce, "birch": birch}


# ---------------------------------------------------------------- Blender

def material(name, tex_dir, color, normal, rough, alpha=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(tex_dir, color), check_existing=True)
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    mixn = nt.nodes.new("ShaderNodeMix")
    mixn.data_type = "RGBA"
    mixn.blend_type = "MULTIPLY"
    mixn.inputs["Factor"].default_value = 1.0
    nt.links.new(img.outputs["Color"], mixn.inputs[6])
    nt.links.new(vc.outputs["Color"], mixn.inputs[7])
    nt.links.new(mixn.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.3 if alpha else 0.2
    nimg = nt.nodes.new("ShaderNodeTexImage")
    nimg.image = bpy.data.images.load(os.path.join(tex_dir, normal), check_existing=True)
    nimg.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nimg.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if alpha:
        # glTF의 alphaMode MASK(알파 오리기)로 내보내는 모양: 1 - (alpha < cutoff)
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = 0.5
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        sub.inputs[0].default_value = 1.0
        nt.links.new(img.outputs["Alpha"], lt.inputs[0])
        nt.links.new(lt.outputs[0], sub.inputs[1])
        nt.links.new(sub.outputs[0], bsdf.inputs["Alpha"])
    # 카드는 앞뒤를 따로 두었으므로 한 면만 그린다 (glTF doubleSided = false)
    m.use_backface_culling = True
    return m


def materials(species, tex_dir):
    key = f"{species}-bark"
    if key in bpy.data.materials:
        return bpy.data.materials[key], bpy.data.materials[f"{species}-leaves"]
    bark = material(key, tex_dir, f"{species}-bark-color.jpg", f"{species}-bark-normal.jpg", 0.92)
    leaves = material(f"{species}-leaves", tex_dir, f"{species}-leaves-color.png", f"{species}-leaves-normal.jpg", 0.75, True)
    return bark, leaves


def to_object(name, mesh, mats):
    me = bpy.data.meshes.new(name)
    me.from_pydata(mesh.V, [], [f[0] for f in mesh.F])
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    colr = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    uvs = [u for f in mesh.F for u in f[1]]
    cols = [(*c, 1.0) for f in mesh.F for c in f[2]]
    nrms = [n for f in mesh.F for n in f[3]]
    # from_pydata는 면의 순서와 꼭짓점의 순서를 지킨다
    uv.data.foreach_set("uv", np.array(uvs, np.float32).ravel())
    colr.data.foreach_set("color", np.array(cols, np.float32).ravel())
    me.color_attributes.active_color = colr
    me.polygons.foreach_set("material_index", np.array([f[4] for f in mesh.F], np.int32))
    for mt in mats:
        me.materials.append(mt)
    me.shade_smooth()
    me.normals_split_custom_set([tuple(n) for n in nrms])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def build(species, idx, tex_dir):
    """종과 번호(0~5)로 나무 한 그루를 만들어 Blender 객체로 돌려준다."""
    seed = VARIANTS[species][idx]
    mesh, info = BUILDERS[species](seed, FOREST[species][idx])
    name = f"{species}-{LETTERS[idx]}"
    ob = to_object(name, mesh, materials(species, tex_dir))
    V = np.array(mesh.V)
    info["trunk_height"] = info.pop("height")
    info.update({
        "height": float(V[:, 2].max()),
        "name": name, "species": species, "variant": LETTERS[idx], "seed": seed, "forest_form": FOREST[species][idx],
        "tris": {"bark": mesh.tris(0), "leaves": mesh.tris(1), "total": mesh.tris()},
        "bbox": [V.min(0).round(3).tolist(), V.max(0).round(3).tolist()],
        "crown_width": float(max(V[:, 0].max() - V[:, 0].min(), V[:, 1].max() - V[:, 1].min())),
    })
    return ob, info


def main(out, species, tex_scale, skip_tex):
    os.makedirs(out, exist_ok=True)
    tex_dir = os.path.join(out, "tex")
    if not skip_tex:
        TT.make_all(tex_dir, species, tex_scale)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    allinfo = {}
    jpath = os.path.join(out, "trees.json")
    if os.path.exists(jpath):
        allinfo = json.load(open(jpath))
    for sp in species:
        for ob in list(bpy.context.scene.objects):
            bpy.data.objects.remove(ob)
        obs = []
        infos = []
        for i in range(NEAR):
            ob, info = build(sp, i, tex_dir)
            ob.location = (12.0 * i, 0, 0)
            obs.append(ob)
            infos.append(info)
        bpy.ops.object.select_all(action="DESELECT")
        for ob in obs:
            ob.select_set(True)
        glb = os.path.join(out, f"{sp}.glb")
        bpy.ops.export_scene.gltf(
            filepath=glb, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
            export_image_format="AUTO", export_vertex_color="ACTIVE", export_normals=True, export_tangents=False,
        )
        for info in infos:
            info["glb"] = f"{sp}.glb"
            info["node"] = info["name"]
            # 경계 상자를 glTF의 축(위가 +Y)으로 적는다: (x, y, z)_glTF = (x, z, -y)_Blender
            (x0, y0, z0), (x1, y1, z1) = info.pop("bbox")
            info["bbox_gltf"] = [[x0, z0, round(-y1, 3)], [x1, z1, round(-y0, 3)]]
            print(json.dumps({k: info[k] for k in ("name", "height", "crown_width", "tris")}))
        allinfo[sp] = {"glb": f"{sp}.glb", "glb_mb": round(os.path.getsize(glb) / 1e6, 2), "trees": infos}
    with open(jpath, "w") as f:
        json.dump(allinfo, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    out = sys.argv[1]
    args = sys.argv[2:]
    species = list(TT.SPECIES)
    tex_scale = 1.0
    for i, a in enumerate(args):
        if a == "--species":
            species = args[i + 1].split(",")
        if a == "--tex-scale":
            tex_scale = float(args[i + 1])
    main(out, species, tex_scale, "--skip-tex" in args)
