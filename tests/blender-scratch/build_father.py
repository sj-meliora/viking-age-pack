"""아버지 모델을 Blender에서 처음부터 만드는 스크립트.

입력 그림 세 장(앞, 뒤, 왼쪽 옆)의 윤곽을 재서 몸의 각 부분을 고리 모양의
관으로 만들고, 같은 그림들을 각 방향에서 비추어 텍스처로 입힌다. 뼈대와
가중치도 스크립트가 직접 넣는다.

실행: python3 tests/blender-scratch/build_father.py [출력 폴더]
필요한 것: pip install bpy pillow numpy
"""
import math
import os
import sys

import bpy
import bmesh  # bpy를 먼저 불러와야 한다.
import numpy as np
from mathutils import Vector
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
PEOPLE = os.path.join(HERE, "..", "..", "inputs", "people")
SRC = os.path.join(PEOPLE, "father.png")
SRC_BACK = os.path.join(PEOPLE, "father-back.png")
SRC_SIDE = os.path.join(PEOPLE, "father-left.png")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

HEIGHT_M = 1.75
ATLAS = 2048

# ---------------------------------------------------------------- 그림 분석
img = np.asarray(Image.open(SRC).convert("RGB")).astype(np.int32)
MASK = (255 - img.min(axis=2)) > 28
_ys = np.where(MASK.any(1))[0]
_xs = np.where(MASK.any(0))[0]
Y_TOP, Y_BOT = int(_ys[0]), int(_ys[-1])
S = (Y_BOT - Y_TOP) / HEIGHT_M  # 1 m에 해당하는 픽셀 수
CX = 878.0  # 몸의 중심선
BX0, BX1 = int(_xs[0]) - 24, int(_xs[-1]) + 24
BY0, BY1 = Y_TOP - 24, Y_BOT + 24

# 뒷모습과 옆모습. 세 그림은 머리 꼭대기와 발끝의 높이가 같아서 줄을 그대로 맞춘다.
img_back = np.asarray(Image.open(SRC_BACK).convert("RGB")).astype(np.int32)
img_side = np.asarray(Image.open(SRC_SIDE).convert("RGB")).astype(np.int32)
MASK_BACK = (255 - img_back.min(axis=2)) > 28
MASK_SIDE = (255 - img_side.min(axis=2)) > 28
CXS = 915.0  # 옆모습에서 몸의 앞뒤 중심(y = 0)에 해당하는 x. 화면의 왼쪽이 몸의 앞이다.
_sx = np.where(MASK_SIDE.any(0))[0]
SX0, SX1 = int(_sx[0]) - 24, int(_sx[-1]) + 24
COLS = (0.0, 800 / 2048, 1600 / 2048, 1.0)  # 텍스처의 칸: 앞, 뒤, 옆


def side_span(y, xguess):
    """옆모습의 가로 주사선 y에서 xguess를 포함하는 구간."""
    row = MASK_SIDE[int(y)]
    a = b = int(xguess)
    while row[a - 1]:
        a -= 1
    while row[b + 1]:
        b += 1
    return a, b


def to3d(px, py, y=0.0):
    return Vector(((px - CX) / S, y, (Y_BOT - py) / S))


def walk(p, n, maxr, outermost=False):
    """p에서 n 방향으로 윤곽의 끝까지의 거리. maxr에 닿으면 None."""
    last = 0
    for d in range(int(maxr)):
        x, y = int(round(p[0] + n[0] * d)), int(round(p[1] + n[1] * d))
        inside = 0 <= y < MASK.shape[0] and 0 <= x < MASK.shape[1] and MASK[y, x]
        if inside:
            last = d
        elif not outermost:
            return d
    return last if outermost else None


def span(y, xguess):
    """가로 주사선 y에서 xguess를 포함하는 구간."""
    row = MASK[int(y)]
    x = int(xguess)
    if not row[x]:
        idx = np.where(row)[0]
        x = int(idx[np.argmin(np.abs(idx - x))])
    a = b = x
    while row[a - 1]:
        a -= 1
    while row[b + 1]:
        b += 1
    return a, b


# ---------------------------------------------------------------- 텍스처
def bleed(rgb, mask, n):
    """윤곽 밖으로 가장자리의 색을 번지게 해서 흰 테두리를 없앤다."""
    rgb = rgb.astype(np.float32).copy()
    filled = mask.copy()
    for _ in range(n):
        acc = np.zeros_like(rgb)
        cnt = np.zeros(filled.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            f = np.roll(filled, (dy, dx), (0, 1))
            acc += np.roll(rgb, (dy, dx), (0, 1)) * f[..., None]
            cnt += f
        new = (~filled) & (cnt > 0)
        rgb[new] = acc[new] / cnt[new][:, None]
        filled |= new
    return rgb


def clone(dst, box, dx, dy, feather=14):
    """box 영역을 (dx, dy)만큼 떨어진 곳의 그림으로 덮는다."""
    x0, y0, x1, y1 = box
    src = dst[y0 + dy:y1 + dy, x0 + dx:x1 + dx].copy()
    h, w = y1 - y0, x1 - x0
    ay = np.minimum(np.arange(h), np.arange(h)[::-1]) / feather
    ax = np.minimum(np.arange(w), np.arange(w)[::-1]) / feather
    a = np.clip(np.minimum.outer(ay, ax), 0, 1)[..., None]
    dst[y0:y1, x0:x1] = dst[y0:y1, x0:x1] * (1 - a) + src * a


def make_atlas():
    def clean(rgb, mask):
        # 윤곽의 가장자리에는 배경이 섞인 밝은 테가 있으므로, 안쪽으로 깎은 뒤에 번지게 한다.
        core = np.asarray(Image.fromarray(mask).filter(ImageFilter.MinFilter(13)))
        return bleed(rgb, core, 70)

    side = img_side.astype(np.float32)
    # 옆모습: 몸통을 가린 팔뚝과 손을 소매의 옷감으로 덮고, 팔찌에 가린 허리띠를 잇는다.
    clone(side, (790, 890, 990, 1052), 0, -290)
    clone(side, (780, 1095, 990, 1335), 0, -505)
    clone(side, (850, 1050, 940, 1100), 115, 0, feather=6)
    out = Image.new("RGB", (ATLAS, ATLAS))
    parts = ((clean(img, MASK), (BX0, BY0, BX1, BY1)),
             (clean(img_back, MASK_BACK), (BX0, BY0, BX1, BY1)),
             (clean(side, MASK_SIDE), (SX0, BY0, SX1, BY1)))
    for i, (a, box) in enumerate(parts):
        x0, x1 = round(COLS[i] * ATLAS), round(COLS[i + 1] * ATLAS)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        im = im.crop(box).resize((x1 - x0, ATLAS), Image.LANCZOS)
        out.paste(im, (x0, 0))
    path = os.path.join(OUT, "father_atlas.png")
    out.save(path)
    return path


# ---------------------------------------------------------------- 메시 조립
bm = bmesh.new()
uv_px = {}      # 꼭짓점 → 그림 좌표(직접 지정한 경우)
only_back = set()  # 텍스처의 앞면 쪽을 쓰지 않는 꼭짓점
side_px = {}    # 꼭짓점 → 옆모습 그림의 좌표(직접 지정한 경우)
no_side = set()  # 옆모습 그림을 쓰지 않는 꼭짓점(팔)
weights = {}    # 꼭짓점 → {뼈 이름: 가중치}


def add_ring(c, a, b, ra, rb, n, w, px_fn=None, side=None):
    """side: (옆모습에서 고리의 중심 x, 반폭 px, 줄). b가 몸의 앞쪽일 때에만 쓴다."""
    vs = []
    for k in range(n):
        t = 2 * math.pi * k / n
        v = bm.verts.new(c + a * (ra * math.cos(t)) + b * (rb * math.sin(t)))
        weights[v] = w(v.co) if callable(w) else dict(w)
        if px_fn:
            uv_px[v] = px_fn(t, v.co)
        if side:
            side_px[v] = (side[0] - math.sin(t) * side[1], side[2])
        vs.append(v)
    return vs


def skin(rings, cap_start=True, cap_end=True):
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for k in range(n):
            bm.faces.new((r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]))
    if cap_start:
        bm.faces.new(rings[0])
    if cap_end:
        bm.faces.new(rings[-1])


FRONT = Vector((0, -1, 0))
XAX = Vector((1, 0, 0))


def lerp(a, b, t):
    return a + (b - a) * t


def table(tab, y):
    """(y, 값) 표에서 y에 해당하는 값을 선형으로 보간한다."""
    ys = [r[0] for r in tab]
    return tuple(float(np.interp(y, ys, [r[i] for r in tab])) for i in range(1, len(tab[0])))


# 몸통(튜닉). 표: (그림의 y, 옆모습에서 잰 앞쪽 끝 x, 뒤쪽 끝 x)
# 손과 주머니가 윤곽을 가린 높이는 위아래의 값을 이어서 적었다.
TORSO_SIDE = [(500, 810, 1050), (522, 800, 1075), (560, 778, 1094), (620, 740, 1108),
              (700, 716, 1113), (780, 700, 1110), (830, 697, 1105), (905, 687, 1104),
              (985, 678, 1092), (1065, 676, 1056), (1110, 679, 1085), (1185, 684, 1105),
              (1265, 687, 1115), (1345, 678, 1128), (1398, 672, 1132), (1440, 672, 1120),
              (1488, 695, 1060)]
DEPTH_K = 0.9  # 옆모습의 몸이 카메라 쪽으로 조금 틀어져 있어서 두께를 줄인다. (Claude가 정한 결정)
Z_HIP, Z_SPINE, Z_CHEST, Z_NECK, Z_HEAD = 0.86, 1.02, 1.24, 1.44, 1.52


def torso_w(co):
    z = co.z
    if z >= Z_CHEST:
        return {"chest": 1}
    if z >= Z_SPINE:
        t = (z - Z_SPINE) / (Z_CHEST - Z_SPINE)
        return {"chest": t, "spine": 1 - t}
    if z >= Z_HIP:
        t = (z - Z_HIP) / (Z_SPINE - Z_HIP)
        return {"spine": t, "hips": 1 - t}
    # 치맛자락: 아래로 갈수록 허벅지를 따라간다.
    t = min(1.0, (Z_HIP - z) / 0.30) * 0.75
    left = min(1.0, max(0.0, 0.5 + co.x / 0.12))
    return {"hips": 1 - t, "thigh.L": t * left, "thigh.R": t * (1 - left)}


def build_torso(n=16):
    rings = []
    for y in (500, 522, 560, 620, 700, 780, 830, 905, 985, 1065, 1110, 1185,
              1265, 1345, 1398, 1440, 1488):
        a, b = span(y, CX)
        lim = float(np.interp(y, [500, 560, 830], [200, 268, 256]))
        if y < 830:
            a, b = max(a, CX - lim), min(b, CX + lim)
        f, bk = table(TORSO_SIDE, y)
        cpx, hpx = (f + bk) / 2, (bk - f) / 2
        c = to3d((a + b) / 2, y, (cpx - CXS) / S)
        rings.append(add_ring(c, XAX, FRONT, (b - a) / 2 / S, hpx * DEPTH_K / S, n, torso_w,
                              side=(cpx, hpx, y)))
    skin(rings)


# 머리. 뒤통수의 윤곽에서 묶은 머리를 빼려고 뒤쪽 끝의 한계를 적는다: (그림의 y, x)
HEAD_BACK = [(150, 1000), (300, 992), (372, 985), (444, 962), (492, 945)]


def build_head(n=12):
    rings = []
    for y in (152, 170, 195, 225, 265, 305, 345, 385, 425, 462, 492):
        a, b = span(y, CX)
        if y > 480:
            a, b = max(a, CX - 80), min(b, CX + 80)
        f, bk = side_span(y, 860)
        bk = min(bk, table(HEAD_BACK, y)[0])
        cpx, hpx = (f + bk) / 2, (bk - f) / 2
        c = to3d((a + b) / 2, y, (cpx - CXS) / S)
        rings.append(add_ring(c, XAX, FRONT, (b - a) / 2 / S, hpx / S, n, {"head": 1},
                              side=(cpx, hpx, y)))
    skin(rings)
    # 목
    rings = []
    for y, r in ((440, 0.058), (490, 0.062), (535, 0.068)):
        w = {"neck": 1} if y < 500 else {"neck": 0.5, "chest": 0.5}
        rings.append(add_ring(to3d(CX, y, -0.01), XAX, FRONT, r, r, 8, w))
    skin(rings)
    # 뒤로 묶은 머리. 위치는 옆모습에서 쟀다.
    rings = []
    for z, y, r in ((1.615, 0.060, 0.018), (1.575, 0.085, 0.034), (1.51, 0.095, 0.036),
                    (1.45, 0.104, 0.034), (1.41, 0.112, 0.026), (1.385, 0.118, 0.012)):
        ring = add_ring(Vector((0, y, z)), XAX, FRONT, r, r * 0.9, 8, {"head": 1})
        only_back.update(ring)
        rings.append(ring)
    skin(rings)


def polyline(pts, s):
    i = min(int(s), len(pts) - 2)
    t = s - i
    p = np.array(pts[i]) * (1 - t) + np.array(pts[i + 1]) * t
    d = np.array(pts[i + 1]) - np.array(pts[i])
    if abs(t) < 1e-6 and i > 0:  # 관절에서는 두 마디의 방향을 평균한다.
        d0 = np.array(pts[i]) - np.array(pts[i - 1])
        d = d / np.linalg.norm(d) + d0 / np.linalg.norm(d0)
    return p, d / np.linalg.norm(d)


def build_arm(side, n=10):
    sg = 1 if side == "L" else -1
    mx = lambda x: CX + sg * (CX - x)  # 그림의 왼쪽 팔을 기준으로 적는다.
    pts = [(mx(650), 640), (mx(444), 905), (mx(290), 1062), (mx(208), 1272)]
    up, fo, ha = "upper_arm." + side, "forearm." + side, "hand." + side
    specs = [  # (위치, 최대 반지름 px, 앞뒤 비율, 가중치)
        (0.00, 120, 0.95, {up: 0.5, "chest": 0.5}), (0.22, 125, 0.95, {up: 0.8, "chest": 0.2}),
        (0.45, 130, 0.95, {up: 1}), (0.70, 130, 0.95, {up: 1}),
        (0.90, 130, 0.95, {up: 0.75, fo: 0.25}), (1.00, 130, 0.95, {up: 0.5, fo: 0.5}),
        (1.12, 120, 0.95, {up: 0.25, fo: 0.75}), (1.32, 90, 0.9, {fo: 1}),
        (1.62, 80, 0.9, {fo: 1}), (1.88, 70, 0.85, {fo: 0.7, ha: 0.3}),
        (2.00, 70, 0.8, {fo: 0.4, ha: 0.6}), (2.20, 80, 0.5, {ha: 1}),
        (2.45, 80, 0.42, {ha: 1}), (2.72, 80, 0.38, {ha: 1}), (2.93, 70, 0.34, {ha: 1}),
    ]
    rings = []
    for s, maxr, ratio, w in specs:
        p, d = polyline(pts, s)
        nrm = np.array([d[1], -d[0]]) * (1 if side == "R" else -1)  # 몸의 바깥쪽
        hand = s > 2.05
        do = walk(p, nrm, maxr, hand)
        di = walk(p, -nrm, maxr, hand)
        if do is None:
            do = maxr
        if di is None or di > do * 1.6:
            di = do
        if hand:
            do, di = max(do, 18), max(di, 18)
        c2 = p + nrm * (do - di) / 2
        r = (do + di) / 2 / S
        a = Vector((nrm[0], 0, -nrm[1]))
        rings.append(add_ring(to3d(c2[0], c2[1], 0.0), a, FRONT, r, r * ratio, n, w))
        no_side.update(rings[-1])  # 옆모습의 팔은 자세가 달라서 맞출 수 없다.
    skin(rings)


Z_KNEE, Z_ANKLE = 0.47, 0.09


def build_leg(side, n=10):
    sg = 1 if side == "L" else -1
    mx = lambda x: CX + sg * (CX - x)
    th, sh, ft = "thigh." + side, "shin." + side, "foot." + side

    def w(co):
        z = co.z
        k = min(1.0, max(0.0, 0.5 + (z - Z_KNEE) / 0.14))
        f = min(1.0, max(0.0, (0.13 - z) / 0.10)) * 0.6
        return {th: k * (1 - f), sh: (1 - k) * (1 - f), ft: f}

    # 옆모습에서는 두 다리가 앞뒤로 겹쳐 보인다. 카메라 쪽 다리의 뒤쪽 끝을 기준으로 맞춘다.
    leg_back = [(1330, 1050), (1548, 1041), (1605, 1033), (1665, 1050), (1745, 1064),
                (1825, 1068), (1905, 1061), (1985, 1050), (2200, 1050)]

    def sd(y, rb):
        h = rb * S
        return (table(leg_back, y)[0] - h, h, min(y, 2040))

    rings = []
    a0, b0 = span(1548, mx(748))
    r0 = (b0 - a0) / 2
    c0 = (a0 + b0) / 2
    for y in (1330, 1440):  # 튜닉에 가려진 부분은 아래쪽의 굵기를 그대로 쓴다.
        rings.append(add_ring(to3d(c0, y), XAX, FRONT, r0 * 0.97 / S, r0 * 1.05 / S, n, w,
                              side=sd(y, r0 * 1.05 / S)))
    for y in (1548, 1605, 1665, 1745, 1825, 1905, 1985, 2060):
        a, b = span(y, float(np.interp(y, [1545, 2065], [mx(748), mx(692)])))
        r = (b - a) / 2 / S
        rings.append(add_ring(to3d((a + b) / 2, y), XAX, FRONT, r, r * 1.05, n, w,
                              side=sd(y, r * 1.05)))
    a, b = span(2060, mx(692))
    r = (b - a) / 2 / S
    for y, k in ((2130, 0.92), (2200, 0.85)):
        rings.append(add_ring(to3d((a + b) / 2, y), XAX, FRONT, r * k, r * k, n, w,
                              side=sd(y, r * k)))
    skin(rings)

    # 발: 앞쪽 바깥으로 뻗는 관. 텍스처는 그림의 신발을 위에서 덮듯이 입힌다.
    ax = (mx(692) - CX) / S
    heel = Vector((ax + sg * 0.005, 0.070, 0))
    toe = Vector((ax + sg * 0.060, -0.190, 0))
    fwd = (toe - heel).normalized()
    sidev = Vector((-fwd.y, fwd.x, 0)) * -1
    prof = [(0.00, 0.032, 0.075), (0.12, 0.048, 0.115), (0.32, 0.054, 0.120),
            (0.55, 0.056, 0.095), (0.78, 0.053, 0.074), (0.93, 0.044, 0.060),
            (1.00, 0.028, 0.042)]
    rings = []
    for t, hw, h in prof:
        c = heel.lerp(toe, t) + Vector((0, 0, h / 2))

        def px(ang, co, t=t, hw=hw):
            u = lerp(mx(690), mx(628), t) + sg * math.cos(ang) * hw * S * 1.05
            v = lerp(2105, 2248, t) - math.sin(ang) * 6
            return (u, v)

        ring = add_ring(c, sidev, Vector((0, 0, 1)), hw, h / 2, 8, {ft: 1}, px)
        for v in ring:  # 옆면에는 옆모습의 카메라 쪽 신발을 입힌다.
            side_px[v] = (lerp(1046, 748, t), 2256 - v.co.z * S * 1.15)
        rings.append(ring)
    skin(rings)


build_torso()
build_head()
for s_ in "LR":
    build_arm(s_)
    build_leg(s_)

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.verts.index_update()

# ---------------------------------------------------------------- UV
uvl = bm.loops.layers.uv.new("UVMap")
for f in bm.faces:
    nx, ny, nz = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
    if nx >= ny and nx > nz and not any(v in no_side for v in f.verts):
        col = 2
    elif f.normal.y < 0 and not all(v in only_back for v in f.verts):
        col = 0
    else:
        col = 1
    for lp in f.loops:
        v = lp.vert
        if col == 2:
            px, py = side_px.get(v, (CXS + v.co.y * S, Y_BOT - v.co.z * S))
            u = (px - SX0) / (SX1 - SX0)
        else:
            px, py = uv_px.get(v, (CX + v.co.x * S, Y_BOT - v.co.z * S))
            if col == 1:  # 뒷모습 그림은 좌우가 뒤집혀 있다.
                px = 2 * CX - px
            u = (px - BX0) / (BX1 - BX0)
        u = min(0.997, max(0.003, u))
        lp[uvl].uv = (lerp(COLS[col], COLS[col + 1], u), 1 - (py - BY0) / (BY1 - BY0))
    f.smooth = True

# ---------------------------------------------------------------- 장면에 넣기
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("father")
wlist = [weights[v] for v in bm.verts]
bm.to_mesh(mesh)
ntri = sum(len(f.verts) - 2 for f in bm.faces)
bm.free()
obj = bpy.data.objects.new("father", mesh)
bpy.context.scene.collection.objects.link(obj)

atlas_path = make_atlas()
mat = bpy.data.materials.new("father")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(atlas_path)
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.9
mesh.materials.append(mat)

# ---------------------------------------------------------------- 뼈대
def J(px, py, y=0.0):
    return to3d(px, py, y)


def mirror(v):
    return Vector((-v.x, v.y, v.z))


sh_R, el_R, wr_R, tip_R = J(650, 640), J(444, 905), J(290, 1062), J(208, 1272)
hipx = (748 - CX) / S
ankx = (692 - CX) / S
BONES = [  # (이름, 머리, 꼬리, 부모)
    ("hips", Vector((0, 0, Z_HIP)), Vector((0, 0, Z_SPINE)), None),
    ("spine", Vector((0, 0, Z_SPINE)), Vector((0, 0, Z_CHEST)), "hips"),
    ("chest", Vector((0, 0, Z_CHEST)), Vector((0, 0, Z_NECK)), "spine"),
    ("neck", Vector((0, 0.01, Z_NECK)), Vector((0, 0.01, Z_HEAD)), "chest"),
    ("head", Vector((0, 0.01, Z_HEAD)), Vector((0, 0.01, 1.75)), "neck"),
]
for sd, f in (("R", lambda v: v), ("L", mirror)):
    BONES += [
        ("upper_arm." + sd, f(sh_R), f(el_R), "chest"),
        ("forearm." + sd, f(el_R), f(wr_R), "upper_arm." + sd),
        ("hand." + sd, f(wr_R), f(tip_R), "forearm." + sd),
        ("thigh." + sd, f(Vector((hipx, 0, Z_HIP))), f(Vector((hipx * 0.95, -0.01, Z_KNEE))), "hips"),
        ("shin." + sd, f(Vector((hipx * 0.95, -0.01, Z_KNEE))), f(Vector((ankx, 0.02, Z_ANKLE))), "thigh." + sd),
        ("foot." + sd, f(Vector((ankx, 0.02, Z_ANKLE))), f(Vector((ankx - 0.06, -0.20, 0.02))), "shin." + sd),
    ]

arm = bpy.data.armatures.new("father_rig")
rig = bpy.data.objects.new("father_rig", arm)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, h, t, parent in BONES:
    b = arm.edit_bones.new(name)
    b.head, b.tail = h, t
    if parent:
        b.parent = arm.edit_bones[parent]
        b.use_connect = (arm.edit_bones[parent].tail - h).length < 1e-4
bpy.ops.object.mode_set(mode="OBJECT")

for name, *_ in BONES:
    obj.vertex_groups.new(name=name)
for i, w in enumerate(wlist):
    tot = sum(w.values()) or 1.0
    for name, val in w.items():
        if val > 1e-4:
            obj.vertex_groups[name].add([i], val / tot, "REPLACE")
obj.parent = rig
obj.modifiers.new("Armature", "ARMATURE").object = rig

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "father.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "father.glb"), export_format="GLB")
print("삼각형 수:", ntri, "/ 꼭짓점 수:", len(mesh.vertices))
