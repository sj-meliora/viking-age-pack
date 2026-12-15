"""아버지 모델을 Blender에서 처음부터 만드는 스크립트.

입력 그림(inputs/people/father.png)의 윤곽을 재서 몸의 각 부분을 고리 모양의
관으로 만들고, 같은 그림을 앞에서 비추어 텍스처로 입힌다. 뼈대와 가중치도
스크립트가 직접 넣는다.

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
SRC = os.path.join(HERE, "..", "..", "inputs", "people", "father.png")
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
    # 윤곽의 가장자리에는 배경이 섞인 밝은 테가 있으므로, 안쪽으로 깎은 뒤에 번지게 한다.
    core = np.asarray(Image.fromarray(MASK).filter(ImageFilter.MinFilter(13)))
    front = bleed(img, core, 70)
    back = front.copy()
    # 뒷면: 목둘레의 장식과 늘어진 허리띠 끈을 옷감으로 덮는다.
    clone(back, (720, 470, 1040, 730), 0, 255)
    clone(back, (838, 1085, 930, 1400), 95, 0)
    clone(back, (838, 1380, 930, 1500), -100, 0)
    # 뒷면: 머리는 정수리의 머리카락 무늬로 채운다.
    # 빗어 넘긴 머리카락의 결이 세로로 이어지도록 정수리의 띠를 아래로 늘인다.
    y0, y1, x0, x1 = 100, 500, 700, 1060
    patch = Image.fromarray(np.clip(front[160:212, 790:966], 0, 255).astype(np.uint8))
    patch = patch.resize((x1 - x0, y1 - y0), Image.BICUBIC)
    hair = np.asarray(patch).astype(np.float32)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    a = np.clip((y1 - yy) / 30.0, 0, 1)[..., None]
    back[y0:y1, x0:x1] = back[y0:y1, x0:x1] * (1 - a) + hair * a
    half = ATLAS // 2
    out = Image.new("RGB", (ATLAS, ATLAS))
    for i, a in enumerate((front, back)):
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        im = im.crop((BX0, BY0, BX1, BY1)).resize((half, ATLAS), Image.LANCZOS)
        out.paste(im, (i * half, 0))
    path = os.path.join(OUT, "father_atlas.png")
    out.save(path)
    return path


# ---------------------------------------------------------------- 메시 조립
bm = bmesh.new()
uv_px = {}      # 꼭짓점 → 그림 좌표(직접 지정한 경우)
only_back = set()  # 텍스처의 뒷면 쪽만 쓰는 꼭짓점
weights = {}    # 꼭짓점 → {뼈 이름: 가중치}


def add_ring(c, a, b, ra, rb, n, w, px_fn=None):
    vs = []
    for k in range(n):
        t = 2 * math.pi * k / n
        v = bm.verts.new(c + a * (ra * math.cos(t)) + b * (rb * math.sin(t)))
        weights[v] = w(v.co) if callable(w) else dict(w)
        if px_fn:
            uv_px[v] = px_fn(t, v.co)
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


# 몸통(튜닉). 표: (그림의 y, 앞뒤 반지름 m, 중심의 앞뒤 위치 m)
TORSO_DEPTH = [(500, 0.070, 0.00), (560, 0.105, 0.00), (700, 0.130, -0.005),
               (900, 0.140, -0.015), (1065, 0.135, -0.015), (1200, 0.150, -0.010),
               (1400, 0.170, 0.0), (1490, 0.165, 0.0)]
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
        rb, yc = table(TORSO_DEPTH, y)
        c = to3d((a + b) / 2, y, yc)
        rings.append(add_ring(c, XAX, FRONT, (b - a) / 2 / S, rb, n, torso_w))
    skin(rings)


# 머리. 표: (그림의 y, 앞뒤 반지름, 중심의 앞뒤 위치)
HEAD_DEPTH = [(150, 0.035, 0.01), (170, 0.075, 0.01), (225, 0.105, 0.01),
              (305, 0.112, 0.005), (385, 0.100, -0.005), (430, 0.088, -0.015),
              (470, 0.075, -0.025), (495, 0.050, -0.030)]


def build_head(n=12):
    rings = []
    for y in (152, 170, 195, 225, 265, 305, 345, 385, 425, 462, 492):
        a, b = span(y, CX)
        if y > 480:
            a, b = max(a, CX - 80), min(b, CX + 80)
        rb, yc = table(HEAD_DEPTH, y)
        c = to3d((a + b) / 2, y, yc)
        ring = add_ring(c, XAX, FRONT, (b - a) / 2 / S, rb, n, {"head": 1})
        if 300 <= y <= 350:  # 코
            ring[n // 4].co.y -= 0.022
        rings.append(ring)
    skin(rings)
    # 목
    rings = []
    for y, r in ((440, 0.058), (490, 0.062), (535, 0.068)):
        w = {"neck": 1} if y < 500 else {"neck": 0.5, "chest": 0.5}
        rings.append(add_ring(to3d(CX, y, 0.015), XAX, FRONT, r, r, 8, w))
    skin(rings)
    # 뒤로 묶은 머리
    rings = []
    for z, y, r in ((1.615, 0.085, 0.012), (1.595, 0.105, 0.028), (1.56, 0.115, 0.034),
                    (1.50, 0.110, 0.030), (1.44, 0.105, 0.024), (1.39, 0.125, 0.016),
                    (1.36, 0.135, 0.006)):
        c = Vector((0, y, z))
        px = (lambda t, co: (CX + co.x * S * 1.5, 190 + (1.62 - co.z) * S * 0.9))
        ring = add_ring(c, XAX, FRONT, r, r * 0.8, 8, {"head": 1}, px)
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

    rings = []
    a0, b0 = span(1548, mx(748))
    r0 = (b0 - a0) / 2
    c0 = (a0 + b0) / 2
    for y in (1330, 1440):  # 튜닉에 가려진 부분은 아래쪽의 굵기를 그대로 쓴다.
        rings.append(add_ring(to3d(c0, y), XAX, FRONT, r0 * 0.97 / S, r0 * 1.05 / S, n, w))
    for y in (1548, 1605, 1665, 1745, 1825, 1905, 1985, 2060):
        a, b = span(y, float(np.interp(y, [1545, 2065], [mx(748), mx(692)])))
        r = (b - a) / 2 / S
        rings.append(add_ring(to3d((a + b) / 2, y), XAX, FRONT, r, r * 1.05, n, w))
    a, b = span(2060, mx(692))
    r = (b - a) / 2 / S
    for y, k in ((2130, 0.92), (2200, 0.85)):
        rings.append(add_ring(to3d((a + b) / 2, y), XAX, FRONT, r * k, r * k, n, w))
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

        rings.append(add_ring(c, sidev, Vector((0, 0, 1)), hw, h / 2, 8, {ft: 1}, px))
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
    half = 0 if f.normal.y < 0 else 1
    if all(v in only_back for v in f.verts):
        half = 1
    for lp in f.loops:
        v = lp.vert
        if v in uv_px:
            px, py = uv_px[v]
        else:
            px, py = CX + v.co.x * S, Y_BOT - v.co.z * S
        u = (px - BX0) / (BX1 - BX0)
        u = min(0.998, max(0.002, u))
        lp[uvl].uv = ((u + half) * 0.5, 1 - (py - BY0) / (BY1 - BY0))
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
