"""바이킹 시대 농장의 롱하우스를 Blender 스크립트로 만들어 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/structures/longhouse.py <out_dir> [설정.json 또는 dict 문자열]

만드는 것 (<out_dir>):
- longhouse.glb: 게임과 묶음에 쓰는 모델. 1 = 1 m, 위가 +Y, 앞(문이 있는 긴 벽)이 +Z, 원점은 바닥의 가운데다.
- longhouse.blend: 그림을 굽고 평가하는 데 쓰는 Blender 파일.
- longhouse.json: 치수, 재질별 삼각형 수, 게임이 쓰는 충돌 정보(벽의 사각형, 버팀목의 자리).
- tex/: textures.py가 그린 텍스처.

방법 (Claude가 정한 결정, pipeline/structures/README.md에 이유를 적었다):
- 크기: 길이 13 m, 폭 5 m, 처마 2.2 m, 지붕 기울기 50도. 참고 그림의 문과 사람의 키에서 잰 비율(벽 높이에 대한
  폭과 지붕 높이)에 맞췄다.
- 판자: 판자를 하나씩 메시로 만든다. 폭(20~32 cm), 바깥으로 나온 정도, 비틀림, 아래 끝이 판자마다 다르고, 판자마다
  판자 텍스처의 다른 곳을 쓴다. 판자 사이의 틈 뒤에는 어두운 안벽을 둔다. 그래서 텍스처가 되풀이되어 보이지 않는다.
- 꼭짓점 색: 판자마다 밝기와 색조를 조금 바꾸고, 벽의 아래쪽(젖은 흙이 튀는 곳)과 처마 밑을 어둡게 한다. glTF의
  COLOR_0으로 내보내서 텍스처의 색에 곱한다.
- 지붕: 지붕널 위에 뗏장을 얹는다. 뗏장의 윗면은 노이즈로 울퉁불퉁하고, 용마루는 둥글고, 가운데가 조금 처진다.
  처마에는 뗏장을 받치는 통나무를 두고, 지붕 위와 처마 끝에는 알파로 오린 풀 다발 카드를 세우고 늘어뜨린다.
- 박공: 지붕 끝을 덮는 넓은 널(바람막이 널) 두 장이 용마루 위에서 엇갈리고, 끝을 짐승 머리 모양으로 깎는다.
- 버팀목: 긴 벽마다 통나무 여섯 개, 박공마다 두 개를 처마 밑에 비스듬히 기댄다.
- 연기 구멍: 용마루에 지붕을 씌운 작은 판자 상자를 둔다.
- 삼각형은 묶음의 구조물 예산(2,000~5,000) 안에 둔다.
"""
import ast
import json
import math
import os
import random
import sys

import bpy
import bmesh  # noqa: F401
import numpy as np
from mathutils import Vector, noise as mnoise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import textures  # noqa: E402

P = {
    "seed": 3,
    "length": 13.0,
    "width": 5.0,
    "eave": 2.2,  # 벽의 윗면 (도리의 아랫면)
    "plate_h": 0.18,  # 도리의 높이
    "pitch": 50.0,
    "overhang_side": 0.45,  # 긴 벽 밖으로 나온 지붕
    "overhang_gable": 0.30,  # 박공 밖으로 나온 지붕
    "board": 0.04,  # 지붕널의 두께
    "turf": 0.26,  # 뗏장의 두께
    "sill_h": 0.24,
    "plank_w": [0.20, 0.32],
    "plank_gap": 0.014,
    "door_x": -2.4,
    "door_w": 0.95,
    "door_top": 1.92,
    "windows_front": [-4.4, 0.6, 3.9],
    "windows_back": [-2.0, 2.6],
    "window": [0.34, 0.30, 1.42],  # 폭, 높이, 아랫변의 높이
    "louver_x": -3.4,
    "posts_long": 6,
    "wood_tex": [2.0, 4.0],
    "turf_tex": [4.0, 4.0],
    "tufts_per_m2": 1.0,
    # textures.DEFAULT를 덮어쓰는 텍스처 설정. 비우면 참고 그림에 맞춘 기본값을 쓴다.
    "tex": {},
}


def lin(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


class Part:
    """한 재질의 메시를 모은다. 꼭짓점은 부품 안에서만 나눠 쓴다."""

    def __init__(self, name):
        self.name = name
        self.V = []
        self.F = []  # (꼭짓점 번호, uv 목록, 색 목록)
        self.N = {}  # 면 번호 -> 꼭짓점별 노멀 (풀 카드)

    def v(self, p):
        self.V.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.V) - 1

    def face(self, idx, uvs, cols, normals=None):
        self.F.append((tuple(idx), [tuple(u) for u in uvs], [tuple(c) for c in cols]))
        if normals is not None:
            self.N[len(self.F) - 1] = normals


R = random.Random(P["seed"])


def rnd(a, b):
    return R.uniform(a, b)


def tint(base=1.0, var=0.08, warm=0.03):
    """판자마다 조금씩 다른 밝기와 색조 (꼭짓점 색, 선형)."""
    b = base * (1 + rnd(-var, var))
    w = rnd(-warm, warm)
    return (b * (1 + w), b, b * (1 - w * 1.5))


def mul(c, k):
    return (c[0] * k, c[1] * k, c[2] * k, 1.0)


# ---------------------------------------------------------------- 기본 도형

def box(part, c, ax, ay, az, col, grain=None, tex=(2.0, 4.0), skip=(), uvoff=None):
    """중심 c, 반축 벡터 ax, ay, az인 상자. grain(0,1,2)은 결이 나는 축이다(텍스처의 v). skip은 뺄 면의 이름."""
    c = Vector(c)
    ax, ay, az = Vector(ax), Vector(ay), Vector(az)
    axes = [ax, ay, az]
    if grain is None:
        grain = max(range(3), key=lambda i: axes[i].length)
    if uvoff is None:
        uvoff = (rnd(0, 1), rnd(0, 1))
    idx = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                idx[(sx, sy, sz)] = part.v(c + ax * sx + ay * sy + az * sz)
    faces = {
        "-x": [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)],
        "+x": [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)],
        "-y": [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)],
        "+y": [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)],
        "-z": [(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)],
        "+z": [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)],
    }
    cols = col if isinstance(col, dict) else None
    for name, keys in faces.items():
        if name in skip:
            continue
        fa = "xyz".index(name[1])
        # 면 안의 두 축: 결의 축은 v, 나머지는 u
        inplane = [i for i in range(3) if i != fa]
        va = grain if grain in inplane else inplane[1]
        ua = [i for i in inplane if i != va][0]
        uvs = []
        for k in keys:
            u = k[ua] * axes[ua].length / tex[0] + uvoff[0]
            v = k[va] * axes[va].length / tex[1] + uvoff[1]
            uvs.append((u, v))
        cc = [cols[name] if cols else col] * 4
        part.face([idx[k] for k in keys], uvs, cc)


def log(part, p0, p1, r0, r1, col, sides=6, segs=2, bow=0.0, tex=(2.0, 4.0), caps=(True, True), twist=None):
    """p0에서 p1까지의 통나무. bow는 가운데가 휜 거리(m)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    Ln = d.length
    z = d.normalized()
    x = z.orthogonal().normalized()
    y = z.cross(x)
    if twist is None:
        twist = rnd(0, math.tau)
    bowdir = (x * math.cos(twist) + y * math.sin(twist))
    uo, vo = rnd(0, 1), rnd(0, 1)
    rings = []
    for s in range(segs + 1):
        t = s / segs
        ctr = p0 + d * t + bowdir * bow * math.sin(math.pi * t)
        r = r0 + (r1 - r0) * t
        ring = []
        for k in range(sides + 1):
            a = math.tau * k / sides + twist
            if k == sides:
                ring.append(ring[0])
                continue
            rr = r * (1 + 0.06 * math.sin(3 * a + s))
            ring.append(part.v(ctr + (x * math.cos(a) + y * math.sin(a)) * rr))
        rings.append((ring, t))
    circ = math.tau * (r0 + r1) / 2
    for s in range(segs):
        (ra, ta), (rb, tb) = rings[s], rings[s + 1]
        for k in range(sides):
            u0 = uo + circ * k / sides / tex[0]
            u1 = uo + circ * (k + 1) / sides / tex[0]
            va, vb = vo + Ln * ta / tex[1], vo + Ln * tb / tex[1]
            ca = col(ta) if callable(col) else col
            cb = col(tb) if callable(col) else col
            part.face([ra[k], ra[k + 1], rb[k + 1], rb[k]], [(u0, va), (u1, va), (u1, vb), (u0, vb)], [ca, ca, cb, cb])
    # 마구리: 잘린 면은 조금 밝고 따뜻하다
    for (ring, t), cap, flip in ((rings[0], caps[0], True), (rings[-1], caps[1], False)):
        if not cap:
            continue
        ids = ring[:sides]
        if flip:
            ids = ids[::-1]
        cc = col(t) if callable(col) else col
        cc = (cc[0] * 1.15, cc[1] * 1.08, cc[2] * 0.98, 1)
        uvs = [(0.5 + 0.4 * math.cos(math.tau * k / sides), 0.5 + 0.4 * math.sin(math.tau * k / sides)) for k in range(sides)]
        part.face(ids, uvs, [cc] * sides)


def plate(part, outline, origin, su, sn, out_dir, thick, col, tex=(2.0, 4.0)):
    """반시계 방향의 2차원 윤곽(s, n)을 origin + s*su + n*sn 평면에 놓고, out_dir 쪽으로 thick만큼 두께를 준다.
    결은 s를 따른다."""
    origin, su, sn, out_dir = Vector(origin), Vector(su), Vector(sn), Vector(out_dir).normalized()
    w = out_dir * thick
    flip = su.cross(sn).dot(out_dir) < 0  # 윤곽의 노멀(su × sn)이 바깥과 반대이면 감는 방향을 뒤집는다
    uo, vo = rnd(0, 1), rnd(0, 1)
    front = [part.v(origin + su * s + sn * n) for s, n in outline]
    back = [part.v(origin + su * s + sn * n + w) for s, n in outline]
    m = len(outline)
    uv = [(uo + n / tex[0], vo + s / tex[1]) for s, n in outline]

    def add(ids, uvs, cols, rev):
        if rev:
            ids, uvs, cols = ids[::-1], uvs[::-1], cols[::-1]
        part.face(ids, uvs, cols)

    add(back, uv, [col] * m, flip)  # 바깥 면
    add(front, uv, [col] * m, not flip)  # 안쪽 면
    for i in range(m):
        j = (i + 1) % m
        s0, n0 = outline[i]
        s1, n1 = outline[j]
        el = math.hypot(s1 - s0, n1 - n0)
        add([front[i], front[j], back[j], back[i]],
            [(uo, vo), (uo, vo + el / tex[1]), (uo + thick / tex[0], vo + el / tex[1]), (uo + thick / tex[0], vo)],
            [mul(col, 0.9)] * 4, flip)


def rock(part, c, rx, ry, rz, col, sides=6, seed=0):
    """낮은 돌: 아래 고리, 위 고리, 윗면의 가운데 점. 땅에 반쯤 묻는다."""
    c = Vector(c)
    rr = random.Random(seed)
    lo, hi = [], []
    for k in range(sides):
        a = math.tau * k / sides + rr.uniform(-0.2, 0.2)
        s = rr.uniform(0.85, 1.1)
        lo.append(part.v(c + Vector((math.cos(a) * rx * s, math.sin(a) * ry * s, -rz * 0.6))))
        hi.append(part.v(c + Vector((math.cos(a) * rx * s * 0.82, math.sin(a) * ry * s * 0.82, rz * rr.uniform(0.6, 1.0)))))
    top = part.v(c + Vector((rr.uniform(-0.05, 0.05), rr.uniform(-0.05, 0.05), rz * 1.15)))
    for k in range(sides):
        j = (k + 1) % sides
        a0, a1 = math.tau * k / sides, math.tau * j / sides
        part.face([lo[k], lo[j], hi[j], hi[k]],
                  [(k / sides, 0), ((k + 1) / sides, 0), ((k + 1) / sides, 0.4), (k / sides, 0.4)], [mul(col, 0.8)] * 2 + [col] * 2)
        part.face([hi[k], hi[j], top], [(0.5 + 0.45 * math.cos(a0), 0.5 + 0.45 * math.sin(a0)),
                                        (0.5 + 0.45 * math.cos(a1), 0.5 + 0.45 * math.sin(a1)), (0.5, 0.5)], [col] * 3)


# ---------------------------------------------------------------- 롱하우스

def build(P):
    L, W = P["length"], P["width"]
    hl, hw = L / 2, W / 2
    EAVE, PLATE = P["eave"], P["plate_h"]
    T = math.tan(math.radians(P["pitch"]))
    cosp = math.cos(math.radians(P["pitch"]))
    ZB = EAVE + PLATE  # 벽선에서 지붕널 아랫면의 높이
    OHs, OHg = P["overhang_side"], P["overhang_gable"]
    BOARD, TURF = P["board"], P["turf"]
    SILL = P["sill_h"]
    wt = P["wood_tex"]

    def roof_z(y):
        return ZB + (hw - abs(y)) * T

    wood, turf, grass, stone = Part("wood"), Part("turf"), Part("grass"), Part("stone")
    dark = (0.05, 0.045, 0.04, 1.0)
    info = {"posts": [], "rect": None}

    def wall_shade(z, top):
        """벽의 아래쪽(흙이 튀고 젖는 곳)과 처마 밑을 어둡게 한다."""
        k = 1.0
        k *= 0.62 + 0.38 * min(1.0, max(0.0, (z - SILL) / 0.55)) ** 0.7
        k *= 1.0 - 0.18 * min(1.0, max(0.0, (z - (top - 0.5)) / 0.5))
        return k

    # 문지방과 바닥 돌 위의 밑둥 (굵은 각재)
    sill_col = mul(tint(0.82), 0.72)
    for sy in (-1, 1):
        box(wood, (0, sy * hw, SILL / 2), (hl + 0.08, 0, 0), (0, 0.11, 0), (0, 0, SILL / 2), sill_col, grain=0, tex=wt)
    for sx in (-1, 1):
        box(wood, (sx * hl, 0, SILL / 2), (0.11, 0, 0), (0, hw - 0.11, 0), (0, 0, SILL / 2), sill_col, grain=1, tex=wt)
    # 모서리 기둥
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = tint(0.85)
            box(wood, (sx * hl, sy * hw, (ZB) / 2), (0.12, 0, 0), (0, 0.12, 0), (0, 0, ZB / 2),
                {f: mul(c, 0.9) for f in ("-x", "+x", "-y", "+y", "-z", "+z")}, grain=2, tex=wt)
    # 도리 (긴 벽의 윗면)
    for sy in (-1, 1):
        c = mul(tint(0.8), 0.85)
        box(wood, (0, sy * (hw + 0.02), EAVE + PLATE / 2), (hl + 0.18, 0, 0), (0, 0.11, 0), (0, 0, PLATE / 2), c, grain=0, tex=wt)

    # ------------------------------------------------ 판자벽
    def planks_between(x0, x1):
        """x0~x1을 폭이 고르지 않은 판자로 나눈다. 끝이 x1에 정확히 맞게 폭을 늘이거나 줄인다."""
        ws = []
        while sum(ws) < (x1 - x0):
            ws.append(rnd(*P["plank_w"]))
        if len(ws) > 1 and sum(ws) - (x1 - x0) > ws[-1] / 2:
            ws.pop()
        k = (x1 - x0) / sum(ws)
        out, x = [], x0
        for w in ws:
            out.append((x, x + w * k))
            x += w * k
        return out

    def plank(side, axis, a0, a1, zb, zt_fn, rows_extra=(), shade_top=EAVE):
        """판자 하나. axis=0이면 긴 벽(x를 따라 늘어선다), 1이면 박공벽(y를 따라). side는 바깥쪽의 부호."""
        g = P["plank_gap"] / 2
        a0, a1 = a0 + g, a1 - g
        out = rnd(0.0, 0.014)
        tw0, tw1 = rnd(-0.006, 0.006), rnd(-0.006, 0.006)
        zb0 = zb + rnd(0.0, 0.025)
        uo, vo = rnd(0, 1), rnd(0, 1)
        col = tint(0.9, 0.1)
        zts = (zt_fn(a0), zt_fn(a1))
        # 위아래로 꼭짓점 줄: 아래 끝, 젖은 띠의 끝, (추가 줄), 위 끝
        def rowz(zt):
            zs = [zb0, zb0 + 0.45] + [z for z in rows_extra if zb0 + 0.5 < z < zt - 0.1] + [zt]
            return sorted(set(round(z, 4) for z in zs if z <= zt))
        z0s, z1s = rowz(zts[0]), rowz(zts[1])
        n = max(len(z0s), len(z1s))
        # 두 옆선의 줄 수를 맞춘다 (박공벽의 비스듬한 윗변)
        def resample(zs):
            if len(zs) == n:
                return zs
            t = np.linspace(0, 1, n)
            return list(np.interp(t, np.linspace(0, 1, len(zs)), zs))
        z0s, z1s = resample(z0s), resample(z1s)
        ids0, ids1 = [], []
        for zs, a, tw, ids in ((z0s, a0, tw0, ids0), (z1s, a1, tw1, ids1)):
            for z in zs:
                d = side * (out + tw)
                if axis == 0:
                    ids.append(wood.v((a, side * (hw + 0.005) + d, z)))
                else:
                    ids.append(wood.v((side * (hl + 0.005) + d, a, z)))
        wpl = abs(a1 - a0)
        for i in range(n - 1):
            qa = [ids0[i], ids1[i], ids1[i + 1], ids0[i + 1]]
            za = [z0s[i], z1s[i], z1s[i + 1], z0s[i + 1]]
            ua = [uo, uo + wpl / wt[0], uo + wpl / wt[0], uo]
            # 바깥에서 볼 때 반시계가 되도록 감는 방향을 맞춘다
            flip = (axis == 0 and side > 0) or (axis == 1 and side < 0)
            cols = [mul(col, wall_shade(z, shade_top)) for z in za]
            uvs = [(ua[k], vo + za[k] / wt[1]) for k in range(4)]
            if flip:
                qa, uvs, cols = qa[::-1], uvs[::-1], cols[::-1]
            wood.face(qa, uvs, cols)

    def backing(side, axis, a0, a1, z0, z1, z0b=None, z1b=None):
        """판자 틈으로 보이는 어두운 안벽."""
        z0b = z0 if z0b is None else z0b
        z1b = z1 if z1b is None else z1b
        inset = 0.035
        if axis == 0:
            p = [(a0, side * (hw - inset), z0), (a1, side * (hw - inset), z0b), (a1, side * (hw - inset), z1b), (a0, side * (hw - inset), z1)]
        else:
            p = [(side * (hl - inset), a0, z0), (side * (hl - inset), a1, z0b), (side * (hl - inset), a1, z1b), (side * (hl - inset), a0, z1)]
        ids = [wood.v(q) for q in p]
        flip = (axis == 0 and side > 0) or (axis == 1 and side < 0)
        uvs = [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)]
        cols = [dark] * 4
        if flip:
            ids, uvs = ids[::-1], uvs[::-1]
        wood.face(ids, uvs, cols)

    def opening_recess(side, x0, x1, z0, z1, depth):
        """문과 창의 어두운 속: 안쪽을 향한 다섯 면."""
        yo, yi = side * (hw - 0.03), side * (hw - depth)
        q = {
            "back": [(x0, yi, z0), (x1, yi, z0), (x1, yi, z1), (x0, yi, z1)],
            "floor": [(x0, yo, z0), (x1, yo, z0), (x1, yi, z0), (x0, yi, z0)],
            "ceil": [(x0, yi, z1), (x1, yi, z1), (x1, yo, z1), (x0, yo, z1)],
            "l": [(x0, yo, z0), (x0, yi, z0), (x0, yi, z1), (x0, yo, z1)],
            "r": [(x1, yi, z0), (x1, yo, z0), (x1, yo, z1), (x1, yi, z1)],
        }
        for k, pts in q.items():
            ids = [wood.v(p) for p in pts]
            uvs = [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]
            cols = [(0.03, 0.027, 0.024, 1)] * 4
            if k == "floor":
                cols = [(0.06, 0.05, 0.04, 1)] * 2 + [(0.02, 0.018, 0.016, 1)] * 2
            if side > 0:
                ids, uvs, cols = ids[::-1], uvs[::-1], cols[::-1]
            wood.face(ids, uvs, cols)

    def frame(side, x0, x1, z0, z1, t=0.07, depth=0.12):
        c = mul(tint(0.85), 0.9)
        y = side * (hw + 0.02)
        box(wood, ((x0 - t / 2), y, (z0 + z1) / 2), (t / 2, 0, 0), (0, depth / 2, 0), (0, 0, (z1 - z0) / 2 + t), c, grain=2, tex=wt)
        box(wood, ((x1 + t / 2), y, (z0 + z1) / 2), (t / 2, 0, 0), (0, depth / 2, 0), (0, 0, (z1 - z0) / 2 + t), c, grain=2, tex=wt)
        box(wood, ((x0 + x1) / 2, y, z1 + t / 2), ((x1 - x0) / 2 + t * 1.6, 0, 0), (0, depth / 2, 0), (0, 0, t / 2), c, grain=0, tex=wt)

    win_w, win_h, win_z = P["window"]
    for side in (-1, 1):
        # 열린 곳: (x0, x1, z0, z1)
        opens = []
        if side < 0:
            dx, dw = P["door_x"], P["door_w"]
            opens.append((dx - dw / 2, dx + dw / 2, SILL, P["door_top"], "door"))
            for wx in P["windows_front"]:
                opens.append((wx - win_w / 2, wx + win_w / 2, win_z, win_z + win_h, "win"))
        else:
            for wx in P["windows_back"]:
                opens.append((wx - win_w / 2, wx + win_w / 2, win_z, win_z + win_h, "win"))
        opens.sort()
        xs = -hl + 0.12
        segs = []
        for o in opens:
            segs.append((xs, o[0], None))
            segs.append((o[0], o[1], o))
            xs = o[1]
        segs.append((xs, hl - 0.12, None))
        for a, b, o in segs:
            if b - a < 0.02:
                continue
            if o is None:
                for p0, p1 in planks_between(a, b):
                    plank(side, 0, p0, p1, SILL - 0.01, lambda _: EAVE + 0.03)
                backing(side, 0, a, b, SILL, EAVE)
            else:
                x0, x1, z0, z1, kind = o
                # 열린 곳 위아래의 짧은 판자
                for p0, p1 in planks_between(a, b):
                    if z0 > SILL + 0.05:
                        plank(side, 0, p0, p1, SILL - 0.01, lambda _, z0=z0: z0)
                    plank(side, 0, p0, p1, z1, lambda _: EAVE + 0.03)
                if z0 > SILL + 0.05:
                    backing(side, 0, a, b, SILL, z0)
                backing(side, 0, a, b, z1, EAVE)
                opening_recess(side, x0, x1, z0, z1, 1.1 if kind == "door" else 0.25)
                frame(side, x0, x1, z0, z1, t=0.1 if kind == "door" else 0.06)
                if kind == "door":
                    # 안으로 열어 둔 문짝: 경첩은 x0 쪽, 안벽을 따라 놓인다
                    c = mul(tint(0.8), 0.55)
                    dw2 = (x1 - x0) * 0.98
                    box(wood, (x0 + 0.04, side * (hw - 0.06 - dw2 / 2), (z0 + z1) / 2 - 0.01),
                        (0.025, 0, 0), (0, dw2 / 2, 0), (0, 0, (z1 - z0) / 2 - 0.03), c, grain=2, tex=wt)
    # 박공벽: 가운데 기둥을 사이에 두고 양쪽에 판자
    for sx in (-1, 1):
        collar_z = ZB + 0.5 * hw * T
        for a, b in ((-hw + 0.12, -0.1), (0.1, hw - 0.12)):
            for p0, p1 in planks_between(a, b):
                plank(sx, 1, p0, p1, SILL - 0.01, lambda y: roof_z(y) + 0.02, rows_extra=(EAVE, collar_z), shade_top=10)
            backing(sx, 1, a, b, SILL, roof_z(a), SILL, roof_z(b))
        c = mul(tint(0.82), 0.85)
        x = sx * (hl + 0.06)
        # 가운데 기둥, 처마 높이의 가로보, 더 높은 가로보
        box(wood, (x, 0, (roof_z(0) + 0.1) / 2), (0.06, 0, 0), (0, 0.1, 0), (0, 0, (roof_z(0) + 0.1) / 2), c, grain=2, tex=wt)
        box(wood, (x + sx * 0.02, 0, EAVE + 0.09), (0.07, 0, 0), (0, hw + 0.05, 0), (0, 0, 0.1), c, grain=1, tex=wt)
        yc = hw - (collar_z - ZB) / T
        box(wood, (x + sx * 0.02, 0, collar_z), (0.06, 0, 0), (0, yc - 0.05, 0), (0, 0, 0.085), c, grain=1, tex=wt)

    # ------------------------------------------------ 지붕
    tt = P["turf_tex"]
    x_lo, x_hi = -hl - OHg, hl + OHg
    y_edge = hw + OHs
    nx, ny = 24, 8  # 길이 방향 칸, 한쪽 비탈의 칸
    # 지붕널 아랫면 (처마 밑과 박공 밖에서 보인다)
    for sy in (-1, 1):
        ids = [wood.v(p) for p in [(x_lo, sy * y_edge, roof_z(y_edge)), (x_hi, sy * y_edge, roof_z(y_edge)),
                                    (x_hi, 0, roof_z(0)), (x_lo, 0, roof_z(0))]]
        sl = y_edge / cosp
        uvs = [(0, 0), (0, (x_hi - x_lo) / wt[1]), (sl / wt[0], (x_hi - x_lo) / wt[1]), (sl / wt[0], 0)]
        cols = [mul(tint(0.7), 0.55)] * 2 + [mul(tint(0.7), 0.35)] * 2
        if sy < 0:
            ids, uvs, cols = ids[::-1], uvs[::-1], cols[::-1]
        wood.face(ids, uvs, cols)
    thick_v = (BOARD + TURF) / cosp

    def turf_top(x, y):
        """뗏장 윗면의 높이: 기본 면 + 울퉁불퉁함 + 둥근 용마루 + 가운데의 처짐."""
        z = roof_z(y) + thick_v
        z += 0.06 * mnoise.noise(Vector((x * 0.8, y * 0.8, 3.1))) + 0.04 * mnoise.noise(Vector((x * 2.2, y * 2.2, 7.3)))
        r = abs(y)
        if r < 0.6:
            z -= (0.6 - r) * T * 0.45  # 용마루의 뾰족함을 둥글게 깎는다
        z -= 0.06 * (1 - (2 * x / L) ** 2)
        return z

    ys = [-y_edge + y_edge * i / ny for i in range(ny)] + [0.0] + [y_edge * (i + 1) / ny for i in range(ny)]
    xs_ = [x_lo + (x_hi - x_lo) * i / nx for i in range(nx + 1)]
    grid = {}
    for i, x in enumerate(xs_):
        for j, y in enumerate(ys):
            grid[(i, j)] = turf.v((x, y, turf_top(x, y)))

    def turf_col(x, y, edge=False):
        n = mnoise.noise(Vector((x * 0.35, y * 0.35, 1.7)))
        k = 0.92 + 0.12 * n
        c = (k * (1.0 + 0.06 * n), k, k * (1.0 - 0.1 * n), 1.0)
        if edge:
            c = mul(c, 0.8)
        return c

    def turf_uv(x, y):
        # u: 길이 방향, v: 용마루에서 비탈을 따라 내려온 거리
        return (x / tt[0], abs(y) / cosp / tt[1] * (1 if y >= 0 else -1))

    for i in range(nx):
        for j in range(len(ys) - 1):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            pts = [(xs_[a], ys[b]) for a, b in q]
            turf.face([grid[k] for k in q], [turf_uv(*p) for p in pts], [turf_col(*p) for p in pts])
    # 처마 끝: 뗏장의 단면이 둥글게 내려와 지붕널 아래끝에 닿는다
    for sy in (-1, 1):
        j = 0 if sy < 0 else len(ys) - 1
        mid, bot = [], []
        zlog = roof_z(y_edge) + BOARD + 0.06
        for i, x in enumerate(xs_):
            zt = turf_top(x, sy * y_edge)
            mid.append(turf.v((x, sy * (y_edge + 0.06), (zt + zlog + 0.075) / 2 + 0.03)))
            bot.append(turf.v((x, sy * (y_edge - 0.01), zlog + 0.05)))
        for i in range(nx):
            a, b = xs_[i], xs_[i + 1]
            rows = [[grid[(i, j)], grid[(i + 1, j)]], [mid[i], mid[i + 1]], [bot[i], bot[i + 1]]]
            for r in range(2):
                ids = [rows[r][0], rows[r][1], rows[r + 1][1], rows[r + 1][0]]
                v0, v1 = y_edge / cosp / tt[1] + r * 0.06, y_edge / cosp / tt[1] + (r + 1) * 0.06
                uvs = [(a / tt[0], v0), (b / tt[0], v0), (b / tt[0], v1), (a / tt[0], v1)]
                cols = [turf_col(a, y_edge, True), turf_col(b, y_edge, True)] * 2
                cols = [mul(c, 0.8 - 0.2 * (r + (k >= 2))) for k, c in enumerate(cols)]
                if sy < 0:
                    ids, uvs, cols = ids[::-1], uvs[::-1], cols[::-1]
                turf.face(ids, uvs, cols)
    # 박공 쪽의 끝: 뗏장 윗면에서 지붕널 아랫면까지 막는다 (바람막이 널이 대부분 가린다)
    for sxi, sx in ((0, -1), (nx, 1)):
        x = xs_[sxi]
        top = [grid[(sxi, j)] for j in range(len(ys))]
        bot = [turf.v((x, y, roof_z(y) - 0.01)) for y in ys]
        for j in range(len(ys) - 1):
            ids = [top[j], top[j + 1], bot[j + 1], bot[j]]
            uvs = [(ys[j] / tt[0], 0), (ys[j + 1] / tt[0], 0), (ys[j + 1] / tt[0], 0.1), (ys[j] / tt[0], 0.1)]
            if sx > 0:
                ids, uvs = ids[::-1], uvs[::-1]
            turf.face(ids, uvs, [(0.45, 0.4, 0.35, 1)] * 4)
    # 처마의 뗏장 받침 통나무
    for sy in (-1, 1):
        y = sy * (y_edge + 0.01)
        z = roof_z(y_edge) + BOARD + 0.06
        log(wood, (x_lo - 0.05, y, z), (x_hi + 0.05, y, z), 0.075, 0.07, mul(tint(0.75), 0.8), sides=6, segs=6, bow=0.02, tex=wt)

    # ------------------------------------------------ 바람막이 널 (박공의 엇갈린 널)
    s_ridge = (y_edge + 0.12) / cosp  # 처마 끝에서 용마루까지 비탈의 길이
    # 짐승 머리: 엇갈린 널의 끝이 목처럼 휘어서 바깥 아래로 고개를 숙인다. 윗변에는 귀, 아랫변에는 벌린 입.
    # (s, n)은 널의 길이 방향과 그에 수직인 위쪽(m)이다. 목의 가운뎃줄을 따라 폭을 주어 윤곽을 만든다.
    hs = s_ridge + 0.32
    turn, nl = math.radians(75), 0.9
    cl = [(hs, 0.12, 0.0)]  # (s, n, 진행 각)
    steps = 9
    for i in range(1, steps + 1):
        t = i / steps
        th = -turn * (3 * t * t - 2 * t * t * t)
        s_, n_, _ = cl[-1]
        ds = nl / steps
        cl.append((s_ + math.cos(th) * ds, n_ + math.sin(th) * ds, th))

    def halfw(t):
        if t < 0.4:
            return 0.18 - 0.07 * t / 0.4
        if t < 0.72:
            return 0.11 + 0.05 * (t - 0.4) / 0.32
        return 0.16 - 0.1 * (t - 0.72) / 0.28

    lower, upper = [], []
    for i, (s_, n_, th) in enumerate(cl):
        t = i / steps
        w = halfw(t)
        nx_, ny_ = -math.sin(th), math.cos(th)  # 가운뎃줄의 위쪽 법선
        lw = w - (0.07 if 0.8 < t < 0.95 else 0.0)  # 벌린 입
        uw = w + (0.14 if abs(t - 0.62) < 0.06 else 0.0)  # 귀
        lower.append((s_ - nx_ * lw, n_ - ny_ * lw))
        upper.append((s_ + nx_ * uw, n_ + ny_ * uw))
    tip_s, tip_n, th = cl[-1]
    tip = (tip_s + math.cos(th) * 0.08, tip_n + math.sin(th) * 0.08)
    outline = [(-0.25, -0.06), (hs, -0.06)] + lower[1:] + [tip] + upper[::-1][:-1] + [(hs, 0.30), (-0.25, 0.30)]
    for sx in (-1, 1):
        for k, sy in enumerate((-1, 1)):
            x = sx * (x_hi + 0.01 + 0.05 * k)
            y0 = sy * (y_edge + 0.12)
            z0 = roof_z(y_edge + 0.12) - 0.05
            su = Vector((0, -sy * cosp, math.sin(math.radians(P["pitch"]))))
            sn = Vector((0, -sy * math.sin(math.radians(P["pitch"])), -cosp)) * -1
            # sn은 비탈에 수직이고 위를 향한다
            c = mul(tint(0.85), 0.9)
            plate(wood, outline, (x, y0, z0), su, sn, (sx, 0, 0), 0.045, c, tex=wt)

    # ------------------------------------------------ 버팀목
    pc = lambda t: mul(tint(0.82, 0.1), 0.62 + 0.3 * t)  # 밑동이 젖어 어둡다
    nposts = P["posts_long"]
    for sy in (-1, 1):
        xs_p = [(-hl + 0.9) + (L - 1.8) * i / (nposts - 1) for i in range(nposts)]
        for x in xs_p:
            x += rnd(-0.18, 0.18)
            if sy < 0 and abs(x - P["door_x"]) < 0.85:
                x = P["door_x"] + math.copysign(0.95, x - P["door_x"])
            g = (x + rnd(-0.1, 0.1), sy * (hw + rnd(1.05, 1.25)), -0.06)
            tp = (x, sy * (hw + 0.15), EAVE + 0.06)
            log(wood, g, tp, rnd(0.1, 0.115), rnd(0.08, 0.09), pc, sides=6, segs=2, bow=rnd(0.0, 0.035), tex=wt)
            info["posts"].append([g[0], g[1]])
    for sx in (-1, 1):
        for yy in (-1.3, 1.3):
            g = (sx * (hl + rnd(1.05, 1.2)), yy + rnd(-0.1, 0.1), -0.06)
            tp = (sx * (hl + 0.18), yy * 0.95, EAVE + 0.1)
            log(wood, g, tp, rnd(0.1, 0.115), rnd(0.08, 0.09), pc, sides=6, segs=2, bow=rnd(0.0, 0.035), tex=wt)
            info["posts"].append([g[0], g[1]])

    # ------------------------------------------------ 연기 구멍 (용마루의 작은 상자)
    lx = P["louver_x"]
    zr = turf_top(lx, 0) - 0.12
    bw, bd, bh = 0.42, 0.36, 0.62
    cl = mul(tint(0.85), 0.85)
    for sxx in (-1, 1):
        for syy in (-1, 1):
            box(wood, (lx + sxx * bw, syy * bd, zr + bh / 2 + 0.1), (0.035, 0, 0), (0, 0.035, 0), (0, 0, bh / 2 + 0.1), cl, grain=2, tex=wt)
    for syy in (-1, 1):
        box(wood, (lx, syy * bd, zr + 0.18), (bw, 0, 0), (0, 0.015, 0), (0, 0, 0.2), cl, grain=0, tex=wt)
    for sxx in (-1, 1):
        box(wood, (lx + sxx * bw, 0, zr + 0.18), (0.015, 0, 0), (0, bd, 0), (0, 0, 0.2), cl, grain=1, tex=wt)
    # 속 (어둡게)
    box(wood, (lx, 0, zr + 0.3), (bw - 0.03, 0, 0), (0, bd - 0.03, 0), (0, 0, 0.3), dark, grain=2, tex=wt, skip=("-z",))
    rp = math.radians(32)
    rl = (bd + 0.2) / math.cos(rp)
    ztop = zr + bh + 0.2
    half = bd + 0.2  # 용마루에서 처마 끝까지 (y)
    rise = half * math.tan(rp)
    for syy in (-1, 1):
        ctr = Vector((lx, syy * half / 2, ztop + rise / 2 + 0.02))
        ay = Vector((0, syy * math.cos(rp), -math.sin(rp))) * (rl / 2)
        az = Vector((0, syy * math.sin(rp), math.cos(rp))) * 0.02
        box(wood, ctr, (bw + 0.16, 0, 0), ay, az, mul(tint(0.85), 0.8), grain=1, tex=wt)

    # ------------------------------------------------ 돌: 모서리의 주춧돌과 문 앞의 디딤돌
    sc = (1, 1, 1, 1)
    k = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            rock(stone, (sx * (hl + 0.05), sy * (hw + 0.05), -0.03), 0.3, 0.28, 0.09, mul(sc, rnd(0.8, 0.95)), seed=k)
            k += 1
    for i, (dx, dy, s) in enumerate([(0.0, -0.45, 0.42), (-0.35, -1.0, 0.34), (0.3, -1.45, 0.3)]):
        rock(stone, (P["door_x"] + dx, -hw + dy, -0.02), s, s * 0.8, 0.06, mul(sc, rnd(0.85, 1.0)), seed=10 + i)

    # ------------------------------------------------ 풀 다발 카드
    def card(p0, p1, p2, p3, var, nrm, ct, root=0.6):
        """양면의 풀 카드. p0, p1은 뿌리 쪽, p2, p3은 잎 끝 쪽이다. 뒷면은 감는 방향을 뒤집은 면을 따로 둔다.
        (양면 재질은 엔진이 뒷면의 노멀을 뒤집어서 카드의 반이 어두워진다. 그래서 면을 둘 두고 노멀은 같게 한다.)"""
        u0, u1 = var / 4 + 0.004, (var + 1) / 4 - 0.004
        pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
        gn = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
        uvs = [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]
        cols = [(root * ct, root * ct, root * ct * 0.95, 1)] * 2 + [(ct, ct, ct, 1)] * 2
        for rev in (False, True):
            # 두 면을 2 mm 떼어서, 어느 쪽에서 보든 그쪽을 향한 면이 먼저 보이게 한다
            off = gn * (-0.002 if rev else 0.002)
            ids = [grass.v(q + off) for q in pts]
            if rev:
                grass.face(ids[::-1], uvs[::-1], cols[::-1], normals=[nrm] * 4)
            else:
                grass.face(ids, uvs, cols, normals=[nrm] * 4)

    sp, cp = math.sin(math.radians(P["pitch"])), cosp
    area = (x_hi - x_lo) * 2 * y_edge / cosp
    n_tuft = int(area * P["tufts_per_m2"])
    for _ in range(n_tuft):
        x = rnd(x_lo + 0.35, x_hi - 0.35)
        y = rnd(-y_edge + 0.1, y_edge - 0.25)
        if abs(x - lx) < bw + 0.35 and abs(y) < bd + 0.45:
            continue
        sy = 1 if y >= 0 else -1
        if abs(y) < 0.3:
            continue
        # 비탈을 따라 아래로 누운 풀: 뿌리는 뗏장에 묻고, 잎 끝은 비탈 아래와 바깥으로
        w = rnd(0.7, 1.1)
        lean, up = rnd(0.3, 0.55), rnd(0.07, 0.16)
        z = turf_top(x, y) - 0.04
        down = Vector((0, sy * cp, -sp))
        nout = Vector((0, sy * sp, cp))
        a = rnd(-0.25, 0.25)
        ex = Vector((math.cos(a), math.sin(a) * 0.3, 0)) * (w / 2)
        base = Vector((x, y, z))
        tip = base + down * lean + nout * up
        card(base - ex, base + ex, tip + ex, tip - ex, R.randrange(4), (0.0, sy * 0.45, 1.0), rnd(0.9, 1.0), root=0.9)
    # 용마루를 따라 선 풀 (엇갈린 두 장)
    x = x_lo + 0.35
    while x < x_hi - 0.35:
        if not abs(x - lx) < bw + 0.35:
            a = rnd(0, math.pi)
            h, w = rnd(0.35, 0.6), rnd(0.55, 0.85)
            z = turf_top(x, 0) - 0.05
            for q in range(2):
                aa = a + q * math.pi / 2
                ex = Vector((math.cos(aa), math.sin(aa), 0)) * (w / 2)
                base = Vector((x, rnd(-0.1, 0.1), z))
                top = base + Vector((rnd(-0.08, 0.08), rnd(-0.12, 0.12), h))
                card(base - ex, base + ex, top + ex, top - ex, R.randrange(4), (0, 0, 1), rnd(0.85, 1.0))
        x += rnd(0.45, 0.7)
    # 처마 끝에 늘어진 풀: 위가 뿌리, 아래가 잎 끝
    for sy in (-1, 1):
        x = x_lo + 0.25
        while x < x_hi - 0.25:
            w = rnd(0.6, 0.9)
            hgt = rnd(0.14, 0.28)
            ztop = turf_top(x, sy * y_edge) + 0.02
            yt = sy * (y_edge + 0.03)
            out_ = sy * rnd(0.12, 0.2)
            card((x - w / 2, yt, ztop), (x + w / 2, yt, ztop), (x + w / 2, yt + out_, ztop - hgt), (x - w / 2, yt + out_, ztop - hgt),
                 R.randrange(4), (0, sy * 0.6, 1.0), rnd(0.8, 0.95), root=0.75)
            x += rnd(0.38, 0.55)

    info["rect"] = [L + 0.24, W + 0.24]  # 벽과 모서리 기둥을 감싸는 사각형 (x, y)
    info["roof_edge"] = [x_hi - x_lo, 2 * y_edge, float(roof_z(y_edge))]
    info["ridge"] = float(turf_top(0, 0))
    return [wood, turf, grass, stone], info


# ---------------------------------------------------------------- Blender 객체와 재질

def to_object(part, mat):
    me = bpy.data.meshes.new(part.name)
    me.from_pydata(part.V, [], [f[0] for f in part.F])
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    col = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    li = 0
    for fi, poly in enumerate(me.polygons):
        _, uvs, cols = part.F[fi]
        for k, l in enumerate(poly.loop_indices):
            uv.data[l].uv = uvs[k]
            col.data[l].color = cols[k] if len(cols[k]) == 4 else (*cols[k], 1.0)
            li += 1
    me.color_attributes.active_color = col
    me.shade_smooth()
    if part.N:
        normals = []
        for fi, poly in enumerate(me.polygons):
            nn = part.N.get(fi)
            for k in range(poly.loop_total):
                normals.append(Vector(nn[k]).normalized() if nn else poly.normal)
        me.normals_split_custom_set(normals)
    else:
        me.set_sharp_from_angle(angle=math.radians(62))
    me.materials.append(mat)
    ob = bpy.data.objects.new(part.name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def material(name, tex_dir, color, normal=None, rough=0.9, alpha=False, spec=0.3, normal_strength=1.0, two_sided=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(tex_dir, color))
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
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if normal:
        nimg = nt.nodes.new("ShaderNodeTexImage")
        nimg.image = bpy.data.images.load(os.path.join(tex_dir, normal))
        nimg.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(nimg.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if alpha:
        # glTF의 alphaMode MASK로 내보내는 모양: 1 - (alpha < cutoff)
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = 0.45
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        sub.inputs[0].default_value = 1.0
        nt.links.new(img.outputs["Alpha"], lt.inputs[0])
        nt.links.new(lt.outputs[0], sub.inputs[1])
        nt.links.new(sub.outputs[0], bsdf.inputs["Alpha"])
        # 풀 카드는 앞뒤 두 면을 따로 두었으므로 한 면만 그린다 (glTF doubleSided = false)
        m.use_backface_culling = not two_sided
    else:
        m.use_backface_culling = True
    return m


def main(out, cfg):
    P.update(cfg)
    os.makedirs(out, exist_ok=True)
    tex_dir = os.path.join(out, "tex")
    tcfg = textures.make_all(tex_dir, P.get("tex"), P.get("tex_scale", 1.0))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts, info = build(P)
    mats = {
        "wood": material("wood", tex_dir, "wood-color.jpg", "wood-normal.png", rough=0.88, spec=0.25),
        "turf": material("turf", tex_dir, "turf-color.jpg", "turf-normal.jpg", rough=0.95, spec=0.2),
        "grass": material("grass", tex_dir, "grass-color.png", None, rough=0.9, alpha=True, spec=0.2, two_sided=False),
        "stone": material("stone", tex_dir, "stone-color.jpg", "stone-normal.png", rough=0.85, spec=0.3),
    }
    obs = []
    tris = {}
    for p in parts:
        ob = to_object(p, mats[p.name])
        obs.append(ob)
        tris[p.name] = sum(len(f[0]) - 2 for f in p.F)
    root = bpy.data.objects.new("longhouse", None)
    bpy.context.scene.collection.objects.link(root)
    for ob in obs:
        ob.parent = root
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "longhouse.blend"))
    for ob in bpy.context.scene.objects:
        ob.select_set(True)
    glb = os.path.join(out, "longhouse.glb")
    bpy.ops.export_scene.gltf(
        filepath=glb, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_image_format="AUTO", export_vertex_color="ACTIVE", export_normals=True, export_tangents=False,
    )
    xs = [v[0] for p in parts for v in p.V]
    ys = [v[1] for p in parts for v in p.V]
    zs = [v[2] for p in parts for v in p.V]
    # 게임(glTF, 위가 +Y)의 바닥 좌표 (x, z) = Blender의 (x, -y). 문은 +z 쪽 긴 벽에 있다.
    info["game"] = {
        "rect": info["rect"],
        "posts": [[round(x, 3), round(-y, 3)] for x, y in info["posts"]],
        "door": [P["door_x"], round(P["width"] / 2 + 0.12, 3)],
    }
    info.update({
        "tris": tris, "tris_total": sum(tris.values()),
        "bbox": [[min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]],
        "glb_mb": round(os.path.getsize(glb) / 1e6, 2),
        "params": {k: v for k, v in P.items() if k != "tex"}, "tex": tcfg,
    })
    with open(os.path.join(out, "longhouse.json"), "w") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: info[k] for k in ("tris", "tris_total", "bbox", "glb_mb", "ridge")}, ensure_ascii=False))


if __name__ == "__main__":
    out = sys.argv[1]
    cfg = {}
    if len(sys.argv) > 2:
        a = sys.argv[2]
        cfg = json.load(open(a)) if os.path.exists(a) else ast.literal_eval(a)
    main(out, cfg)
