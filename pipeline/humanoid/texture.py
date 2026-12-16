"""build.py가 만든 모델에 입력 그림을 비추어 텍스처를 입힌다. (2단계: 텍스처)

실행: python3 pipeline/humanoid/texture.py pipeline/characters/father.json <출력 폴더> [복장]

<출력 폴더>의 모델(.blend)을 읽어서 UV를 펴고, 텍스처를 구워서 같은 파일에 다시 저장한다.
텍스처는 <출력 폴더>/<이름>-texture.png로도 저장한다.

방법:
1. UV를 편다(Smart UV Project). 텍스처의 칸마다 그 칸이 놓인 표면의 위치와 방향을 구한다.
2. 그림마다(앞, 뒤, 왼쪽, 왼쪽을 뒤집은 오른쪽) 표면이 그 그림을 향하는 정도와, 그 방향에서 가려지지
   않는지를 따져서 그림의 색을 섞는다. 어느 그림에서도 보이지 않는 칸은 가까운 칸의 색으로 채운다.
3. 그림과 모델의 자세가 다른 곳은 따로 다룬다.
   - 팔: 모델의 팔은 그림보다 길고(arm_scale) 손은 그림에서 재지 않았다. 팔의 축을 따라 그림의 팔로 옮긴다.
   - 옆모습: 그림은 팔을 앞으로 뻗었다. 팔에는 옆모습을 쓰지 않고, 가려짐은 팔을 뺀 몸으로 따진다.
   - 팔의 바깥쪽 면과 손등: 팔을 내린 옆모습의 그림(left_arms)이 있으면, 설정에 적은 팔의 축(left_arms_axis)을
     따라 그 그림의 팔을 옮겨서 입힌다. 없으면 옆모습의 뻗은 팔에서 잔무늬만 옮겨 온다.
   - 머리카락: 맨몸의 뒷모습은 민 머리뿐이다. 머리카락인 곳(build.py가 적은 표시)의 뒷면은
     머리카락이 있는 다른 뒷모습 그림(back_hair)에서 가져온다.
"""
import json
import math
import os
import sys

import bpy
import bmesh  # noqa: E402  (bpy를 먼저 불러야 한다)
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image
from scipy import ndimage, sparse
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
T = cfg["texture"]
SIZE = int(os.environ.get("TEX", T.get("size", 2048)))
H = cfg["height"]
info = json.load(open(os.path.join(OUT, "analysis.json")))
blend = os.path.join(OUT, cfg["name"] + ".blend")
bpy.ops.wm.open_mainfile(filepath=blend)
obj = bpy.data.objects[cfg["name"]]
me = obj.data

# ---------------------------------------------------------------- UV
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
# 몸의 부분(머리, 몸통, 두 팔, 두 다리)마다 따로 편다. 한꺼번에 펴면 A 자세의 앞모습 전체가 한 섬이 되어서
# 텍스처의 빈 곳이 많아진다. 머리는 얼굴이 가장 눈에 띄므로 칸을 더 촘촘하게 준다.
if not me.uv_layers:
    me.uv_layers.new(name="UVMap")
PARTS = {"head": ("head", "neck"), "torso": ("hips", "spine", "chest"),
         "arm.L": ("upper_arm.L", "forearm.L", "hand.L"), "arm.R": ("upper_arm.R", "forearm.R", "hand.R"),
         "leg.L": ("thigh.L", "shin.L", "foot.L"), "leg.R": ("thigh.R", "shin.R", "foot.R")}
gname = {g.index: g.name for g in obj.vertex_groups}
part_of = {b: k for k, bs in PARTS.items() for b in bs}
vw = np.zeros((len(me.vertices), len(PARTS)))
keys = list(PARTS)
for v in me.vertices:
    for g in v.groups:
        k = part_of.get(gname[g.group])
        if k:
            vw[v.index, keys.index(k)] += g.weight
face_part = np.array([int(np.argmax(vw[list(p.vertices)].sum(0))) for p in me.polygons])
# 묶은 머리는 따로 편다. 머리와 함께 펴면 뒤통수를 거쳐 뒷목과 한 섬이 되고, 뒤에서 본 투영에서 묶은 머리가
# 뒷목 위에 겹친다. 그러면 묶은 머리의 칸을 목의 세모꼴이 차지해서 살색의 얼룩이 된다.
if "hair" in me.attributes:
    _hv = np.zeros(len(me.vertices))
    me.attributes["hair"].data.foreach_get("value", _hv)
    keys.append("hair")
    face_part[np.array([_hv[list(p.vertices)].mean() > 0.5 for p in me.polygons])] = len(keys) - 1
scale_of = {"head": T.get("head_density", 1.5), "hair": T.get("head_density", 1.5)}
# 면의 선택은 편집 모드 안에서 bmesh로 정한다. 물체 모드에서 면의 표시만 바꾸면 편집 모드에 들어갈 때 꼭짓점의
# 선택으로 다시 계산되어서, 부분마다 따로 펴지 않고 이웃한 부분까지 함께 펴졌다.
bpy.ops.object.mode_set(mode="EDIT")
bpy.context.tool_settings.mesh_select_mode = (False, False, True)
bm_e = bmesh.from_edit_mesh(me)
bm_e.faces.ensure_lookup_table()
for i, k in enumerate(keys):
    if not (face_part == i).any():
        continue
    for f in bm_e.faces:
        f.select_set(False)
    for fi in np.nonzero(face_part == i)[0]:
        bm_e.faces[int(fi)].select_set(True)
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.smart_project(angle_limit=math.radians(T.get("uv_angle", 66)), island_margin=0.0,
                             area_weight=0.0, scale_to_bounds=False)
bpy.ops.object.mode_set(mode="OBJECT")
# 섬마다 크기를 표면의 넓이에 맞추고(머리는 더 크게), 한 장에 다시 채워 넣는다.
me.polygons.foreach_set("select", [True] * len(me.polygons))
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.average_islands_scale()
bpy.ops.object.mode_set(mode="OBJECT")
_uv = np.empty(len(me.loops) * 2)
me.uv_layers.active.data.foreach_get("uv", _uv)
_uv = _uv.reshape(-1, 2)
for p in me.polygons:
    f = scale_of.get(keys[face_part[p.index]], 1.0)
    if f != 1.0:
        _uv[list(p.loop_indices)] *= f  # 섬마다 원점에서 늘려도 다시 채워 넣을 때 자리가 정해진다
me.uv_layers.active.data.foreach_set("uv", _uv.ravel())
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, scale=True, margin=T.get("uv_margin", 0.0015),
                        shape_method=T.get("uv_pack_shape", "CONCAVE"))
bpy.ops.object.mode_set(mode="OBJECT")

nv = len(me.vertices)
co = np.empty(nv * 3)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3)
vn = np.array([n.vector[:] for n in me.vertex_normals])
me.calc_loop_triangles()
nt = len(me.loop_triangles)
tv = np.empty(nt * 3, np.int32)
tl = np.empty(nt * 3, np.int32)
me.loop_triangles.foreach_get("vertices", tv)
me.loop_triangles.foreach_get("loops", tl)
tv, tl = tv.reshape(-1, 3), tl.reshape(-1, 3)
uv = np.empty(len(me.loops) * 2)
me.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)


def group(name):
    w = np.zeros(nv)
    if name in obj.vertex_groups:
        gi = obj.vertex_groups[name].index
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    w[v.index] = g.weight
    return w


ARM = {sd: group("upper_arm." + sd) + group("forearm." + sd) + group("hand." + sd) for sd in "LR"}
HAND = {sd: group("hand." + sd) for sd in "LR"}
LEG = {sd: group("thigh." + sd) + group("shin." + sd) + group("foot." + sd) for sd in "LR"}
HAIR = np.zeros(nv)
if "hair" in me.attributes:
    me.attributes["hair"].data.foreach_get("value", HAIR)

# ---------------------------------------------------------------- 텍스처의 칸마다 표면의 점을 찾는다
tri_id = np.full((SIZE, SIZE), -1, np.int32)
bary = np.zeros((SIZE, SIZE, 3), np.float32)
P = uv[tl] * SIZE - 0.5  # 칸의 중심이 정수 좌표가 되게 한다
for t in range(nt):
    (x0, y0), (x1, y1), (x2, y2) = P[t]
    den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(den) < 1e-9:
        continue
    xa, xb = max(0, int(math.floor(min(x0, x1, x2)))), min(SIZE - 1, int(math.ceil(max(x0, x1, x2))))
    ya, yb = max(0, int(math.floor(min(y0, y1, y2)))), min(SIZE - 1, int(math.ceil(max(y0, y1, y2))))
    if xb < xa or yb < ya:
        continue
    gx, gy = np.meshgrid(np.arange(xa, xb + 1), np.arange(ya, yb + 1))
    a = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
    b = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
    c = 1 - a - b
    ok = (a >= -0.02) & (b >= -0.02) & (c >= -0.02)  # 가장자리의 칸이 비지 않도록 조금 넉넉하게 덮는다
    if not ok.any():
        continue
    sub = tri_id[ya:yb + 1, xa:xb + 1]
    sub[ok] = t
    bary[ya:yb + 1, xa:xb + 1][ok] = np.stack([a[ok], b[ok], c[ok]], 1)
ty, tx = np.nonzero(tri_id >= 0)
tid = tri_id[ty, tx]
bw = bary[ty, tx].astype(np.float64)
bw = np.clip(bw, 0, None)
bw /= bw.sum(1, keepdims=True)
vid = tv[tid]


def interp(a):
    a = np.asarray(a)
    if a.ndim == 1:
        return (a[vid] * bw).sum(1)
    return (a[vid] * bw[:, :, None]).sum(1)


pos = interp(co)
n_tex = len(pos)

# ---------------------------------------------------------------- 가려짐
ed = np.empty(len(me.edges) * 2, np.int32)
me.edges.foreach_get("vertices", ed)
ed = ed.reshape(-1, 2)
ADJ = sparse.coo_matrix((np.ones(len(ed) * 2), (np.r_[ed[:, 0], ed[:, 1]], np.r_[ed[:, 1], ed[:, 0]])),
                        shape=(nv, nv)).tocsr()
DEG = np.maximum(np.asarray(ADJ.sum(1)).ravel(), 1)


def smooth_verts(a, n):
    """꼭짓점의 값을 이웃과 n번 고르게 섞는다."""
    for _ in range(n):
        nbr = ADJ @ a
        a = 0.5 * a + 0.5 * nbr / (DEG if a.ndim == 1 else DEG[:, None])
    return a


# 어느 그림을 쓸지는 표면의 큰 방향으로 정한다. 실제 방향을 그대로 쓰면 머리카락의 경계에 진 단이나
# 근육의 골처럼 좁게 꺾인 곳이 다른 그림으로 넘어가서, 얼굴에 띠 모양의 얼룩이 생긴다.
vn_s = smooth_verts(vn.copy(), int(T.get("normal_smooth", 24)))
vn_s /= np.linalg.norm(vn_s, axis=1, keepdims=True) + 1e-12
nrm = interp(vn_s)
nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12


def visibility(direction, skip=None):
    """꼭짓점마다 그 방향의 카메라에서 보이면 1. 가려진 곳의 경계는 조금 안쪽으로 줄인다.

    그림과 모델이 조금씩 어긋나므로, 경계 바로 옆의 칸은 가린 물체(턱 밑의 수염)의 색을 받기 쉽다.
    skip: 이 값이 0.5를 넘는 꼭짓점의 면은 없는 것으로 본다. (옆모습에서 팔)
    """
    tris = tv if skip is None else tv[(skip[tv] < 0.5).all(1)]
    tree = BVHTree.FromPolygons([Vector(p) for p in co], [tuple(int(i) for i in t) for t in tris])
    d = Vector(direction)
    vis = np.zeros(nv)
    for i in range(nv):
        if float(np.dot(vn[i], direction)) <= -0.3:
            continue
        hit = tree.ray_cast(Vector(co[i]) + Vector(vn[i]) * 0.002 + d * 0.001, d)
        vis[i] = 0.0 if hit[0] is not None else 1.0
    return np.clip((smooth_verts(vis, 2) - 0.5) * 2, 0, 1)


# ---------------------------------------------------------------- 그림
class Picture:
    """그림 한 장과, 인물의 안쪽에서만 색을 뽑는 방법."""

    def __init__(self, path, keep=None, erode=None, thin_lines=None):
        self.view = A.View(os.path.join(ROOT, path), H)
        self.rgb = self.view.rgb.astype(np.float32)
        if thin_lines:
            # 인물을 오려 낸 그림에는 겹친 두 다리의 경계에 옅은 테두리가 남아 있다(옆모습에서 앞으로 나온 건너편
            # 정강이와 이쪽 정강이 사이). 윤곽의 안쪽이라서 가장자리를 깎아도 남고, 모델에 찍히면 정강이에 옅은 줄이
            # 된다. 정해진 높이 아래에서, 가로로 좁고(width 픽셀보다 좁고) 옆보다 밝은 세로 줄을 옆의 색으로 바꾼다.
            # 다리의 털은 어두운 줄이라서 그대로 남는다.
            r0 = int(max(0, self.view.row(thin_lines["z_max"])))
            wd = int(thin_lines.get("width", 7))
            reg = self.rgb[r0:]
            lum = reg.mean(2)
            opened = ndimage.grey_opening(lum, size=(1, wd))
            bright = (lum - opened > thin_lines.get("threshold", 10)) & self.view.mask[r0:]
            bright = ndimage.binary_dilation(bright, structure=np.ones((1, 3), bool))
            for k in range(3):
                ch = reg[:, :, k]
                ch[bright] = ndimage.grey_opening(ch, size=(1, wd + 2))[bright]
            print(f"{os.path.basename(path)}: 높이 {thin_lines['z_max']} m 아래의 옅은 세로 줄 {int(bright.sum())}픽셀을 옆의 색으로 바꿈")
        # View의 윤곽은 인물의 안쪽에 갇힌 흰 곳(목과 묶은 머리 사이의 틈)도 인물로 친다. 색은 거기에서 뽑지 않는다.
        white = self.rgb.min(2) >= T.get("white_level", 215)
        # 흰 배경이 가는 머리카락 사이로 비치는 곳은 옅은 회색이다. 흰 곳에서 가까운 옅은 무채색도 배경으로 본다.
        pale = (self.rgb.min(2) > 135) & (self.rgb.max(2) - self.rgb.min(2) < 35)
        white = ndimage.binary_dilation(white, iterations=int(T.get("halo", 10)), mask=white | pale)
        inside = self.view.mask & ~white
        if keep is not None:
            inside &= keep(self.rgb)
        # 윤곽의 가장자리에는 흰 배경이 번져 있다. 안쪽으로 조금 들어간 곳에서만 색을 뽑고,
        # 그 밖을 가리키는 칸은 가장 가까운 안쪽 점의 색을 받는다.
        inside = ndimage.binary_erosion(inside, iterations=int(erode or T.get("edge_erode", 5)))
        self.inside = inside
        self.dist, self.near = ndimage.distance_transform_edt(~inside, return_indices=True)

    def sample(self, px, py):
        """돌려주는 값: 색, 그리고 그 색을 믿는 정도(0~1).

        인물의 밖을 가리키는 칸은 가장 가까운 안쪽 점의 색을 받지만, 멀리 벗어날수록 믿지 않는다.
        모델이 그림보다 굵은 곳(묶은 머리)이나 그림에서 비어 있는 곳(목과 묶은 머리 사이의 틈)이 그렇다.
        믿지 못하는 칸은 다른 그림이나 가까운 칸의 색으로 채워진다.
        """
        h, w = self.inside.shape
        xi = np.clip(np.round(px).astype(int), 0, w - 1)
        yi = np.clip(np.round(py).astype(int), 0, h - 1)
        out = ~self.inside[yi, xi]
        px = np.where(out, self.near[1][yi, xi], px)
        py = np.where(out, self.near[0][yi, xi], py)
        conf = np.clip(1 - self.dist[yi, xi] / T.get("edge_reach", 12), 0, 1)
        return np.stack([ndimage.map_coordinates(self.rgb[:, :, k], [py, px], order=1, mode="nearest")
                         for k in range(3)], 1), conf


def arm_frames(view, F, k_scale):
    """그림에서 잰 팔의 틀: 어깨, 손목, 손끝의 점(픽셀). 모델의 팔은 어깨에서 k_scale배로 늘어나 있다."""
    out = {}
    for sd in "LR":
        a = F["arms"][sd]
        c = np.array(a["centers"])[:, :2]
        out[sd] = dict(p0=c[a["shoulder"]], pw=c[a["wrist"]], pt=c[-1])
    return out


def frame_coords(q, p0, p1):
    u = (p1 - p0) / np.linalg.norm(p1 - p0)
    n = np.array([u[1], -u[0]])
    return (q - p0) @ u, (q - p0) @ n, u, n


def warp_arm(q, m, p, w_arm):
    """모델의 팔 위의 점(그림의 좌표로 옮긴 것)을 그림의 팔 위의 점으로 옮긴다.

    m, p: 모델과 그림의 팔의 틀(p0 어깨, pw 손목, pt 손끝). 축을 따라 어깨에서 손목까지의 비율과,
    손목에서 손끝까지의 비율을 맞춘다. 축에서 떨어진 거리는 팔에서는 그대로 두고 손에서는 손의 길이에 맞춘다.
    """
    s, d, _, _ = frame_coords(q, m["p0"], m["pw"])
    lm, lp = np.linalg.norm(m["pw"] - m["p0"]), np.linalg.norm(p["pw"] - p["p0"])
    hm, hp = np.linalg.norm(m["pt"] - m["pw"]), np.linalg.norm(p["pt"] - p["pw"])
    _, _, up, npv = frame_coords(q, p["p0"], p["pw"])
    arm = p["p0"] + np.outer(np.where(s > 0, s * lp / lm, s), up) + np.outer(d, npv)
    uh = (p["pt"] - p["pw"]) / hp
    nh = np.array([uh[1], -uh[0]])
    r = hp / hm
    hand = p["pw"] + np.outer((s - lm) * r, uh) + np.outer(d * r, nh)
    t = np.clip((s - lm) / (0.3 * hm), 0, 1)
    t = (t * t * (3 - 2 * t))[:, None]
    warped = arm * (1 - t) + hand * t
    return q + (warped - q) * np.clip(w_arm, 0, 1)[:, None]


def side_arm_frame(pic, reg):
    """옆모습의 그림에서 앞으로 뻗은 팔의 축을 찾는다. 팔을 뻗지 않은 그림이면 None."""
    v = pic.view
    fwd = -int(reg["sign"])  # 화면에서 몸의 앞쪽 방향
    body = co[(ARM["L"] + ARM["R"]) < 0.05]
    band = body[(body[:, 2] > info["landmarks"]["z_chest"] - 0.05 * H) & (body[:, 2] < info["landmarks"]["z_neck"])]
    x_chest = reg["c"] + reg["sign"] * band[:, 1].min() * reg["S"]  # 가슴의 앞쪽 끝
    cols = np.where(v.mask.any(0))[0]
    x_tip = cols.min() if fwd < 0 else cols.max()
    if abs(x_tip - x_chest) < 0.25 * H * reg["S"]:
        return None
    r0, r1 = int(v.row(info["landmarks"]["z_neck"] + 0.03 * H)), int(v.row(info["landmarks"]["z_chest"] - 0.15 * H))
    # 두 팔이 위아래로 조금 어긋나게 겹쳐 보인다. 카메라에 가까운 팔이 위에 있다고 보고, 윤곽의 위쪽 선에서
    # 팔의 반지름(앞모습에서 잰 것)만큼 내려서 축을 잡는다.
    a = Ff["arms"]["L"]
    rad = np.array(a["radii"])[a["shoulder"]:]
    xs, ys = [], []
    lo, hi = int(min(x_tip, x_chest)), int(max(x_tip, x_chest))
    for x in range(lo + 8, hi - int(0.03 * H * reg["S"])):
        rows = np.where(v.mask[r0:r1, x])[0]
        f = abs(x - x_chest) / (hi - lo)  # 어깨에서 0, 손끝에서 1
        if len(rows) and 0.15 < f < 0.85:
            xs.append(x)
            ys.append(r0 + rows.min() + float(np.interp(f, np.linspace(0, 1, len(rad)), rad)))
    k, b = np.polyfit(xs, ys, 1)
    u = np.array([fwd, fwd * k]) / math.hypot(1, k)
    return dict(k=k, b=b, u=u, tip=np.array([x_tip, k * x_tip + b]))


def arm_ramp(sd):
    """팔의 축을 따라 어깨에서 0, 위팔에서 1. 어깨의 둥근 끝(삼각근)은 팔을 들어도 제자리에 있으므로
    몸통과 함께 옆모습을 그대로 입히고, 그 아래의 팔만 그림의 뻗은 팔에서 옮겨 온다."""
    rig = bpy.data.objects["rig"].data
    sh = np.array(rig.bones["upper_arm." + sd].head_local)
    wr = np.array(rig.bones["hand." + sd].head_local)
    s = (pos - sh) @ (wr - sh) / np.linalg.norm(wr - sh) ** 2
    t = np.clip(s / 0.10, 0, 1)
    return t * t * (3 - 2 * t)


def warp_side_arm(sd, fr, reg):
    """모델의 팔(A 자세) 위의 점을 옆모습 그림의 팔(앞으로 뻗음) 위의 점으로 옮긴다.

    팔을 앞으로 들면 팔의 앞면(이두근)이 위를, 뒷면(삼두근)이 아래를 향한다. 그래서 모델에서 팔의 축보다
    앞에 있는 점은 그림에서 축의 위쪽에, 뒤에 있는 점은 아래쪽에 놓는다.
    """
    rig = bpy.data.objects["rig"].data
    sh = np.array(rig.bones["upper_arm." + sd].head_local)
    wr = np.array(rig.bones["hand." + sd].head_local)
    u3 = (wr - sh) / np.linalg.norm(wr - sh)
    lm = np.linalg.norm(wr - sh)
    hm = ((co[HAND[sd] > 0.5] - sh) @ u3).max() - lm
    s = (pos - sh) @ u3
    hp = np.linalg.norm(pic_arm_f[sd]["pt"] - pic_arm_f[sd]["pw"])  # 손의 길이는 앞모습의 그림에서 잰 것
    x0 = reg["c"] + reg["sign"] * sh[1] * reg["S"]
    p0 = np.array([x0, fr["k"] * x0 + fr["b"]])
    lp = np.linalg.norm(fr["tip"] - p0) - hp
    along = np.where(s < lm, s * lp / lm, lp + (s - lm) * hp / hm)
    nd = np.array([-fr["u"][1], fr["u"][0]])
    nd = nd if nd[1] > 0 else -nd  # 화면의 아래쪽
    # 어깨의 안쪽(축의 시작보다 몸 쪽)은 그림에서 목과 묶은 머리가 있는 자리다. 거기에는 쓰지 않는다.
    on_arm = arm_ramp(sd)
    along = np.maximum(along, -0.03 * lm * reg["S"])
    # 축에서 떨어진 거리는 팔의 굵기(앞모습에서 잰 것) 안에 둔다. 넘으면 팔 아래의 가슴이나 반대쪽 팔의 색을 받는다.
    a = Ff["arms"][sd]
    rad = np.array(a["radii"])[a["shoulder"]:]
    r = np.interp(np.clip(along / (lp + hp), 0, 1), np.linspace(0, 1, len(rad)), rad)
    # 그림에서 든 팔의 아랫면은 그늘지고 겨드랑이의 털이 보인다. 그 색이 팔의 뒷면에 줄로 남으므로,
    # 축의 아래쪽은 좁게만 쓴다. 팔의 뒷면은 뒷모습의 그림이 덮는다.
    across = (pos[:, 1] - sh[1]) * reg["S"]
    across = np.clip(np.where(across > 0, 0.4 * across, across), -0.75 * r, 0.3 * r)
    return p0 + np.outer(along, fr["u"]) + np.outer(across, nd), on_arm


def shoulder_region(sd, top=0.055, fade=0.03):
    """어깨의 둥근 끝에서 팔꿈치까지, 팔의 축 둘레에서 1. 팔의 뼈에 묶인 정도로는 삼각근의 위쪽이 빠진다."""
    rig = bpy.data.objects["rig"].data
    sh = np.array(rig.bones["upper_arm." + sd].head_local)
    el = np.array(rig.bones["forearm." + sd].head_local)
    wr = np.array(rig.bones["hand." + sd].head_local)
    u3 = (wr - sh) / np.linalg.norm(wr - sh)
    a = (pos - sh) @ u3
    d = np.linalg.norm((pos - sh) - np.outer(a, u3), axis=1)
    le = (el - sh) @ u3
    r = np.clip((a + top * H) / (fade * H), 0, 1) * np.clip((1.1 * le - a) / (0.3 * le), 0, 1)
    return r * np.clip((0.085 * H - d) / (0.02 * H), 0, 1)


def hanging_arm(sd, pic, ax):
    """모델의 팔(A 자세) 위의 점을, 팔을 내린 옆모습 그림의 팔 위의 점으로 옮긴다.

    옆에서 보면 A 자세의 팔도 내린 팔도 아래로 뻗은 띠로 보인다. 팔의 축을 따라 간 비율(어깨 0, 손목 1,
    손끝 2)과, 축에서 앞뒤로 벗어난 정도(팔의 굵기에 대한 비율)를 맞춘다.
    ax: 그림에서 잰 팔의 축. 이름 -> [x, y, 반지름] (픽셀). 돌려주는 값: 그림의 좌표, 믿는 정도, 바깥을 향하는 방향.
    """
    rig = bpy.data.objects["rig"].data
    sh = np.array(rig.bones["upper_arm." + sd].head_local)
    el = np.array(rig.bones["forearm." + sd].head_local)
    wr = np.array(rig.bones["hand." + sd].head_local)
    u3 = (wr - sh) / np.linalg.norm(wr - sh)
    lm = np.linalg.norm(wr - sh)
    limb = (ARM[sd] + HAND[sd]) > 0.5
    hm = ((co[limb] - sh) @ u3).max() - lm

    def param(p):
        a = (p - sh) @ u3
        return np.where(a < lm, a / lm, 1 + (a - lm) / hm)

    # 모델의 팔이 앞뒤(y)로 차지하는 범위를 축을 따라 잰다.
    tb = np.linspace(-0.3, 2.0, 47)
    tm, yv = param(co[limb]), co[limb][:, 1]
    bi = np.digitize(tm, tb)
    ok = [i for i in range(1, len(tb)) if (bi == i).sum() > 3]
    tc = np.array([(tb[i - 1] + tb[i]) / 2 for i in ok])
    y0 = ndimage.gaussian_filter1d(np.array([yv[bi == i].min() for i in ok]), 1.0, mode="nearest")
    y1 = ndimage.gaussian_filter1d(np.array([yv[bi == i].max() for i in ok]), 1.0, mode="nearest")
    # 그림의 축: 어깨, 팔꿈치, 손목, 손끝은 모델의 같은 곳에 맞추고, 그 사이의 점은 길이의 비율로 놓는다.
    names = [n for n in ("shoulder", "upper", "elbow", "forearm", "wrist", "knuckle", "tip") if n in ax]
    P = np.array([ax[n] for n in names], float)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[:, :2], axis=0), axis=1))]
    fixed = {"shoulder": 0.0, "elbow": float((el - sh) @ u3 / lm), "wrist": 1.0, "tip": 2.0}
    kn = [i for i, n in enumerate(names) if n in fixed]
    tp = np.interp(arc, arc[kn], [fixed[names[i]] for i in kn])
    # 어깨의 둥근 끝(삼각근)은 축의 시작보다 위에 있다. 축을 위로 곧게 이어서 거기까지 덮는다.
    up = (P[0, :2] - P[1, :2]) / np.linalg.norm(P[0, :2] - P[1, :2])
    P = np.r_[[np.r_[P[0, :2] + up * 0.3 * (arc[1] - arc[0]) / (tp[1] - tp[0]), 0.5 * P[0, 2]]], P]  # 위로 갈수록 좁게: 뒤쪽에는 묶은 머리가 있다
    tp = np.r_[-0.3, tp]
    td = np.linspace(tp[0], tp[-1], 460)
    D = np.stack([np.interp(td, tp, P[:, k]) for k in range(3)], 1)
    D = ndimage.gaussian_filter1d(D, 8, axis=0, mode="nearest")
    tan = np.gradient(D[:, :2], axis=0)
    tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    back = np.stack([tan[:, 1], -tan[:, 0]], 1)  # 축에 수직인 방향 가운데 몸의 뒤쪽(화면의 오른쪽)
    back *= np.sign(back[:, :1])
    t = np.clip(param(pos), td[0], td[-1])
    yc, yr = (np.interp(t, tc, y0) + np.interp(t, tc, y1)) / 2, (np.interp(t, tc, y1) - np.interp(t, tc, y0)) / 2
    a = (pos[:, 1] - yc) / np.maximum(yr, 1e-4)
    lim = T.get("arm_edge", 0.9)  # 팔의 가장자리 밖은 몸통이나 배경이므로 뽑지 않는다.
    conf = np.clip((1.25 - np.abs(a)) / 0.25, 0, 1)
    a = np.clip(a, -lim, lim)
    q = np.stack([np.interp(t, td, D[:, k]) + a * np.interp(t, td, D[:, 2]) * np.interp(t, td, back[:, k])
                  for k in range(2)], 1)
    # 바깥을 향하는 방향: 팔과 앞뒤 축에 수직이고, 몸에서 멀어지며 위를 향하는 쪽. 팔을 옆으로 곧게 뻗은
    # T 자세에서는 이 방향의 x 성분이 0이라서 x만으로는 부호를 정할 수 없다. (어깨 쪽의 x, 위)와 같은 쪽으로 맞춘다.
    out = np.cross([0.0, 1.0, 0.0], u3)
    out = out / np.linalg.norm(out)
    out = out * np.sign(out @ np.array([np.sign(sh[0]), 0.0, 1.0]))
    return q, conf, out


reg_f = info["views"]["front"]
front_pic = Picture(T["views"]["front"])
Ff = A.analyze_front(front_pic.view, find_hems=False)
k_arm = cfg.get("arm_scale", 1.0)
arm_w = {sd: interp(ARM[sd]) for sd in "LR"}
hair_t = np.clip(interp(HAIR), 0, 1)
hair_t = hair_t * hair_t * (3 - 2 * hair_t)

# 모델의 팔의 틀(앞모습 그림의 좌표): 어깨는 그림과 같고, 손목은 arm_scale만큼 멀고, 손끝은 모델에서 잰다.
pic_arm_f = arm_frames(front_pic.view, Ff, k_arm)
model_arm_f = {}
for sd in "LR":
    p = pic_arm_f[sd]
    pw = p["p0"] + (p["pw"] - p["p0"]) * k_arm
    hv = co[HAND[sd] > 0.5]
    q = np.stack([reg_f["c"] + hv[:, 0] * reg_f["S"], reg_f["bot"] - hv[:, 2] * reg_f["S"]], 1)
    s, _, u, _ = frame_coords(q, p["p0"], pw)
    model_arm_f[sd] = dict(p0=p["p0"], pw=pw, pt=p["p0"] + u * s.max())

L = {}  # 이름 -> (가중치, 색)
# 평가 스크립트가 쓸 수 있도록, 그림마다 모델의 좌표를 그림의 좌표로 옮기는 방법을 적어 둔다.
REGS = {k: info["views"][k] for k in ("front", "left") if k in T["views"] and k in info["views"]}


def stain_of(rgb):
    """머리카락이 아닌 색의 정도(0~1): 살색(r-g가 큼)과 흰 배경. 이 사진들의 머리카락은 r-g가 20~40, 살은 65~77이다."""
    s_ = np.clip((rgb[:, 0] - rgb[:, 1] - T.get("hair_skin_red", 42)) / 12, 0, 1)
    return np.maximum(s_, np.clip((rgb.min(1) - 175) / 30, 0, 1))


def add_layer(name, w, rgb):
    # 묶은 머리: 그림의 묶은 머리는 끝으로 갈수록 가닥이 성글어서 사이로 목의 살과 흰 배경이 비친다. 그 그림이
    # 머리카락으로 표시한 칸에 살색이나 흰색을 내놓으면 그 칸에서는 그 그림을 쓰지 않는다. (Claude가 정한 결정)
    if T.get("hair_stain_fix", True):
        w = w * (1 - hair_t * stain_of(rgb))
    L[name] = (w, rgb)
    print(f"{name}: 칸의 {100 * (w > 0.05).mean():.0f}%를 덮는다")


def facing(direction, power=2.0, floor=0.02):
    f = np.clip((nrm @ np.array(direction, float) - floor) / (1 - floor), 0, 1)
    return f ** power


hand_t = np.clip(2 * (interp(HAND["L"] + HAND["R"]) - 0.25), 0, 1)


# 앞모습
vis = interp(visibility((0, -1, 0)))
q = np.stack([reg_f["c"] + pos[:, 0] * reg_f["S"], reg_f["bot"] - pos[:, 2] * reg_f["S"]], 1)
for sd in "LR":
    q = warp_arm(q, model_arm_f[sd], pic_arm_f[sd], arm_w[sd])
rgb, conf = front_pic.sample(q[:, 0], q[:, 1])
add_layer("front", facing((0, -1, 0)) * vis * conf, rgb)
# 그림을 향하고 있는데도 다른 부분에 가려서 보이지 않는 정도. 그런 곳은 틈이나 접힌 자리다.
hidden = facing((0, -1, 0)) * (1 - vis)


def to_view(pt_front, reg):
    """앞모습 그림의 좌표를, 같은 모델을 뒤에서 본 그림의 좌표로 옮긴다."""
    x = (pt_front[0] - reg_f["c"]) / reg_f["S"]
    z = (reg_f["bot"] - pt_front[1]) / reg_f["S"]
    return np.array([reg["c"] - x * reg["S"], reg["bot"] - z * reg["S"]])


# 뒷모습: 맨몸의 그림. 머리카락인 곳에는 쓰지 않는다.
vis_back = interp(visibility((0, 1, 0)))
hidden = np.maximum(hidden, facing((0, 1, 0)) * (1 - vis_back))
if "back" in T["views"]:
    pic = Picture(T["views"]["back"])
    Fb = A.analyze_front(pic.view, find_hems=False)
    # 민 머리의 그림은 머리카락의 두께만큼 키가 작다. 배율은 앞모습의 것을 쓴다.
    reg = dict(axis="x", sign=-1, c=Fb["cx"], S=reg_f["S"], bot=pic.view.bot)
    REGS["back"] = reg
    q = np.stack([reg["c"] - pos[:, 0] * reg["S"], reg["bot"] - pos[:, 2] * reg["S"]], 1)
    pa = arm_frames(pic.view, Fb, k_arm)
    for sd, other in (("L", "R"), ("R", "L")):  # 뒤에서 보면 인물의 왼팔이 화면의 왼쪽에 있다.
        m = {k: to_view(v, reg) for k, v in model_arm_f[sd].items()}
        q = warp_arm(q, m, pa[other], arm_w[sd])
    rgb, conf = pic.sample(q[:, 0], q[:, 1])
    # 뒷모습의 그림에 머리카락이 그대로 있으면(back_has_hair) 머리카락에도 쓴다. 아버지의 뒷모습은 민 머리라서
    # 머리카락을 따로 그린 그림(back_hair)을 쓴다.
    keep = np.ones(n_tex) if T.get("back_has_hair") else 1 - hair_t
    add_layer("back", facing((0, 1, 0)) * vis_back * keep * conf, rgb)

# 머리카락의 뒷면: 머리카락이 있는 뒷모습 그림. 머리의 폭과 정수리를 맞추고, 머리카락의 색인 곳에서만 뽑는다.
if "back_hair" in T["views"]:
    def hair_like(rgb):
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        m = (r - g < T.get("hair_max_red", 30)) & (r - b < 90) & (rgb.max(2) < 215)
        # 밝은 가닥과 어두운 가닥이 섞여 있어서 색만으로 고르면 머리카락에 구멍이 난다. 구멍을 메운다.
        m = ndimage.binary_opening(m, iterations=2)
        return ndimage.binary_fill_holes(ndimage.binary_closing(m, iterations=8))
    # 모델의 묶은 머리는 그림의 것보다 굵다. 그림의 머리카락 가장자리에는 흰 배경이 비치는 밝은 잔머리가 있어서,
    # 가장자리에서 넉넉히 들어간 곳에서만 색을 뽑는다.
    pic = Picture(T["views"]["back_hair"], keep=hair_like, erode=T.get("hair_erode", 7))
    Fh = A.analyze_front(pic.view, find_hems=False)
    Sh = reg_f["S"] * Fh["head_width"] / Ff["head_width"]
    z_top = (reg_f["bot"] - front_pic.view.top) / reg_f["S"]
    px = Fh["cx"] - pos[:, 0] * Sh
    py = pic.view.top + (z_top - pos[:, 2]) * Sh
    rgb, conf = pic.sample(px, py)
    add_layer("back_hair", facing((0, 1, 0), floor=0.0) * vis_back * hair_t * conf, rgb)

def seam_shift(name, w_ref, rgb_ref, w_new, sample_at):
    """새 그림을 세로로 얼마나 밀어야 이미 입힌 그림과 맞는지를 높이별로 구한다.

    그림들은 따로 만든 것이라서 속옷의 허리선과 단의 높이가 그림마다 조금씩 다르다. 그대로 섞으면 두 그림이
    만나는 모서리에서 선이 어긋나거나 번진다. 두 그림이 함께 덮는 칸에서 높이에 따른 색의 변화를 견주어,
    색이 가장 잘 맞는 이동량을 찾는다. 무늬가 없는 살에서는 이동량을 알 수 없으므로 0에 가깝게 둔다.
    sample_at(dz): 새 그림을 dz(m)만큼 위의 줄에서 뽑은 색. 돌려주는 값: 높이 z에서의 이동량을 주는 함수.
    """
    # 다리와 몸통에서만 맞춘다. 그 위는 그림마다 팔의 자세가 다르고, 머리는 윤곽으로 이미 맞춰져 있다.
    z_lo, z_hi = 0.08 * H, info["landmarks"]["z_chest"]
    m = (w_ref > 0.08) & (w_new > 0.08) & (pos[:, 2] > z_lo) & (pos[:, 2] < z_hi)
    if m.sum() < 2000:
        return lambda z: np.zeros_like(z)
    dz = 0.002 * H
    edges = np.arange(z_lo, z_hi + dz, dz)
    bi = np.clip(np.digitize(pos[m, 2], edges) - 1, 0, len(edges) - 1)
    cnt = np.bincount(bi, minlength=len(edges)).astype(float)

    def profile(rgb):
        out = np.stack([np.bincount(bi, weights=rgb[:, k], minlength=len(edges)) for k in range(3)], 1)
        return out / np.maximum(cnt, 1)[:, None]

    ref = profile(rgb_ref[m])
    shifts = np.arange(-10, 11) * dz
    cand = np.stack([profile(sample_at(d, m)) for d in shifts])           # (이동, 높이, 3)
    err = np.abs(cand - ref[None]).mean(2) * (cnt > 5)                     # (이동, 높이)
    zc = edges + dz / 2
    # 높이마다 이동량을 하나씩 고르되, 이웃한 높이와 한 단계 넘게 달라지지 못하게 하고(동적 계획법),
    # 이동량이 클수록 벌점을 준다. 무늬가 없는 살에서는 색의 차이가 이동량에 따라 거의 변하지 않으므로
    # 벌점 때문에 0에 머물고, 속옷의 선처럼 뚜렷한 경계에서만 움직인다.
    cost = err + T.get("align_prior", 0.12) * 1000 * np.abs(shifts)[:, None]
    step = T.get("align_step_cost", 3.0)
    ns, nz = cost.shape
    acc = cost[:, 0].copy()
    back = np.zeros((ns, nz), np.int8)
    for i in range(1, nz):
        opts = np.stack([np.r_[np.inf, acc[:-1]] + step, acc, np.r_[acc[1:], np.inf] + step])
        k = np.argmin(opts, 0)
        back[:, i] = k - 1
        acc = opts[k, np.arange(ns)] + cost[:, i]
    j = int(np.argmin(acc))
    path = np.zeros(nz, int)
    for i in range(nz - 1, -1, -1):
        path[i] = j
        j += back[j, i]
    shift = ndimage.gaussian_filter1d(shifts[path], 0.01 * H / dz)
    fade = np.clip((z_hi - zc) / (0.05 * H), 0, 1) * np.clip((zc - z_lo) / (0.05 * H), 0, 1)
    shift = shift * fade
    big = np.abs(shift) > 0.002 * H
    if big.any():
        print(f"{name}: 세로로 최대 {1000 * np.abs(shift).max():.0f} mm 밀어서 맞춤 "
              f"(높이 {zc[big].min():.2f}~{zc[big].max():.2f} m)")
    return lambda z: np.interp(z, zc, shift)


# 옆모습: 왼쪽 그림을 왼쪽에, 뒤집어서 오른쪽에 쓴다. 팔에는 쓰지 않는다.
if "left" in T["views"]:
    keep_side = None
    if T.get("left_exclude"):
        # 옆모습의 그림에서 팔과 손이 몸통을 가린 자리. 모델의 몸통에 팔의 색이 찍히지 않도록 쓰지 않는다.
        # 그 자리의 칸은 앞모습과 뒷모습의 그림이나 가까운 칸의 색으로 채워진다.
        def keep_side(rgb):
            from PIL import Image, ImageDraw
            im = Image.new("L", (rgb.shape[1], rgb.shape[0]), 1)
            for poly in T["left_exclude"]:
                ImageDraw.Draw(im).polygon([tuple(q) for q in poly], fill=0)
            return np.asarray(im).astype(bool)
    pic = Picture(T["views"]["left"], keep=keep_side, thin_lines=T.get("left_thin_lines"))
    reg = info["views"]["left"]
    px = reg["c"] + reg["sign"] * pos[:, 1] * reg["S"]
    py = reg["bot"] - pos[:, 2] * reg["S"]
    arms = ARM["L"] + ARM["R"]
    # 팔을 양옆으로 벌린 옆모습에서는 팔이 카메라 쪽으로 뻗어서 팔의 면을 얻을 수 없다. 설정으로 끈다.
    side_arm = side_arm_frame(pic, reg) if T.get("side_arm", True) else None
    if "left_arms" in T["views"]:
        # 팔을 내린 그림이 있으면 삼각근까지 그 그림으로 덮는다. 팔을 뻗은 그림의 어깨는 팔을 들어서 모양과
        # 그늘이 다르고, 두 그림이 삼각근의 가운데에서 만나면 어두운 얼룩에 모서리가 진다. (사용자의 판정)
        limb_w = {sd: np.maximum(np.clip(1.5 * (arm_w[sd] + interp(HAND[sd])), 0, 1), shoulder_region(sd))
                  for sd in "LR"}
        no_arm = 1 - np.clip(limb_w["L"] + limb_w["R"], 0, 1)
    else:
        no_arm = 1 - sum(np.clip(1.5 * arm_w[sd], 0, 1) * (arm_ramp(sd) if side_arm else 1) for sd in "LR")
    body_y = pos[no_arm > 0.5][:, 1]
    y_lo, y_hi = np.percentile(body_y, 5), np.percentile(body_y, 95)
    t_back = np.clip((pos[:, 1] - y_lo) / (y_hi - y_lo), 0, 1)  # 몸의 앞쪽 끝에서 0, 뒤쪽 끝에서 1
    for name, d, sd in (("left", (1, 0, 0), "L"), ("right", (-1, 0, 0), "R")):
        # 다리의 안쪽 면은 옆에서 보면 반대쪽 다리에 가려서 어느 그림에도 없다. 반대쪽 다리가 없는 것으로
        # 치고, 반대쪽에서 본 그림(다리의 바깥쪽 면)을 입힌다. 속옷의 단이 다리를 한 바퀴 돌아 이어진다.
        v_all = visibility(d, skip=arms)
        v_l = visibility(d, skip=arms + LEG["R"])
        v_r = visibility(d, skip=arms + LEG["L"])
        # 가랑이 위에서는 하지 않는다. 두 다리가 만나는 가운데에 옆모습의 색이 세로 줄로 비친다.
        low = co[:, 2] < (reg_f["bot"] - info["landmarks"]["crotch"]) / reg_f["S"] - 0.04 * H
        v_side = np.where(low & (LEG["L"] > 0.5), v_l, np.where(low & (LEG["R"] > 0.5), v_r, v_all))
        w = facing(d) * interp(v_side) * no_arm
        hidden = np.maximum(hidden, facing(d) * (1 - interp(v_side)) * no_arm)
        at = lambda dz, m: pic.sample(px[m], py[m] - dz * reg["S"])[0]
        shift = 0.0
        if T.get("align_seams", True):
            # 앞쪽 모서리는 앞모습에, 뒤쪽 모서리는 뒷모습에 맞추고, 그 사이는 앞뒤의 위치에 따라 잇는다.
            sf = seam_shift(name + "/front", L["front"][0], L["front"][1], w, at)
            sb = seam_shift(name + "/back", L["back"][0], L["back"][1], w, at) if "back" in L else sf
            shift = sf(pos[:, 2]) * (1 - t_back) + sb(pos[:, 2]) * t_back
        rgb, conf = pic.sample(px, py - shift * reg["S"])
        add_layer(name, w * conf, rgb)
        if "left_arms" in T["views"]:
            # 팔의 바깥쪽 면과 손등: 팔을 내린 옆모습의 그림을 팔의 축을 따라 옮겨서 쓴다.
            # 그림의 손은 속옷 앞에 있고 손가락이 모델보다 짧고 벌어져 있다. 살의 색인 곳에서만 뽑아서,
            # 손가락 사이와 끝에 속옷의 어두운 색이 묻지 않게 한다. 살을 벗어난 칸은 가장 가까운 살의 색을 받는다.
            arm_pic = Picture(T["views"]["left_arms"], keep=lambda c: (c.max(2) > 105) & (c[:, :, 0] - c[:, :, 2] > 18))
            q, conf, out = hanging_arm(sd, arm_pic, T["left_arms_axis"])
            rgb, _ = arm_pic.sample(q[:, 0], q[:, 1])
            w_arm = facing(out) * interp(visibility(out)) * limb_w[sd] * conf
            yld = T.get("left_arms_yield")
            if yld:
                # 앞이나 뒤의 그림이 잘 보는 면(어깨의 윗면, 팔의 앞뒤)에서는 팔을 내린 그림이 물러난다. 앞뒤의 그림은
                # 모델과 자세가 같아서 자리가 정확하다. 팔을 내린 그림은 앞뒤의 그림이 보지 못하는 면(T 자세에서
                # 팔의 윗면과 손등)을 채운다.
                seen_fb = np.maximum(L["front"][0], L["back"][0] if "back" in L else 0)
                w_arm = w_arm * np.clip(1 - seen_fb / yld, 0, 1)
            add_layer(name + "_arm", w_arm, rgb)
        elif side_arm:
            # 팔의 바깥쪽 면: 옆모습의 그림에서 앞으로 뻗은 팔을 모델의 팔(A 자세)로 옮겨서 쓴다.
            q, on_arm = warp_side_arm(sd, side_arm, reg)
            rgb, conf = pic.sample(q[:, 0], q[:, 1])
            add_layer(name + "_arm", facing(d) * interp(visibility(d)) * np.clip(1.5 * arm_w[sd], 0, 1) * on_arm * conf, rgb)

# ---------------------------------------------------------------- 섞기
# 그림마다 빛과 색조가 조금씩 다르다. 앞모습을 기준으로, 두 그림이 함께 덮는 칸에서 색의 평균을 맞춘다.
ORDER = ("front", "left", "left_arm", "right", "right_arm", "back", "back_hair")
layers = [(n, *L[n]) for n in ORDER if n in L]
if T.get("match_colors", True):
    ref_w, ref_rgb = layers[0][1], layers[0][2]
    acc_w, acc_rgb = ref_w.copy(), ref_rgb * ref_w[:, None]
    fixed = [layers[0]]
    for name, w, rgb in layers[1:]:
        both = np.minimum(acc_w, w)
        # 머리카락의 뒷면은 다른 복장의 그림에서 왔고 다른 그림과 겹치는 곳이 좁아서 맞추지 않는다.
        if both.sum() > 500 and name != "back_hair":
            mine = (rgb * both[:, None]).sum(0) / both.sum()
            ref = (acc_rgb / np.maximum(acc_w, 1e-6)[:, None] * both[:, None]).sum(0) / both.sum()
            gain = np.clip(ref / np.maximum(mine, 1), 0.88, 1.14)
            # 맞추는 세기(0~1). 1이면 겹치는 칸의 평균을 앞모습에 그대로 맞춘다. 겹치는 칸은 두 그림 모두에서
            # 비스듬히 보이는 곳이라서 빛이 다르고, 다 맞추면 그 그림의 방향에서 본 색이 그림보다 밝거나 어두워진다.
            # 그림마다 줄 수 있다(예: {"left": 0, "back": 0}). 주지 않은 그림은 1이다.
            ms = T.get("match_strength", 1.0)
            gain = gain ** (ms.get(name, 1.0) if isinstance(ms, dict) else ms)
            print(f"{name}: 색의 배율 {np.round(gain, 3).tolist()}")
            rgb = np.clip(rgb * gain, 0, 255)
        fixed.append((name, w, rgb))
        acc_w = acc_w + w
        acc_rgb = acc_rgb + rgb * w[:, None]
    layers = fixed

feat = np.concatenate([pos, 0.15 * hair_t[:, None]], 1)
THR = T.get("seen_threshold", 0.0015)


def compose(layers):
    """그림들의 색을 가중치로 섞고, 보이지 않는 칸을 채운다. 돌려주는 값: 색, 가중치의 합."""
    W = np.stack([w for _, w, _ in layers], 1)
    # 가장 잘 보이는 그림에 무게를 더 실어서, 어긋난 두 그림이 겹쳐 흐려지는 폭을 줄인다.
    W = W ** T.get("blend_sharpness", 3.0)
    tot = W.sum(1)
    col = sum(rgb * W[:, i:i + 1] for i, (_, _, rgb) in enumerate(layers)) / np.maximum(tot, 1e-6)[:, None]
    seen = tot > THR
    # 보이지 않는 칸(정수리, 턱 밑, 겨드랑이, 가랑이, 발바닥, 손가락 사이)은 가까운 칸의 색으로 채운다.
    # 머리카락과 살이 서로 넘어가지 않도록 머리카락의 표시를 거리에 더한다.
    tree = cKDTree(feat[seen])
    kk = int(T.get("fill_neighbors", 24))
    dist, idx = tree.query(feat[~seen], k=kk)
    wk = 1 / (dist + 0.004) ** 2
    col[~seen] = (col[seen][idx] * wk[:, :, None]).sum(1) / wk.sum(1, keepdims=True)
    # 경계가 드러나지 않도록, 겨우 보이는 칸은 채운 색과 섞는다.
    weak = seen & (tot < 4 * THR)
    if weak.any():
        dist, idx = tree.query(feat[weak], k=kk)
        wk = 1 / (dist + 0.004) ** 2
        fill = (col[seen][idx] * wk[:, :, None]).sum(1) / wk.sum(1, keepdims=True)
        t = ((tot[weak] / THR) - 1) / 3
        col[weak] = fill * (1 - t[:, None]) + col[weak] * t[:, None]
    if T.get("skin_fill_smooth", 50):
        n_fill = int(T.get("skin_fill_smooth", 50))
        # 살인 칸이 넓게 가려진 곳(묶은 머리 밑의 목덜미, 뻗은 팔 밑의 옆구리)은 가장 가까운 칸의 색을 끌어오면
        # 경계에서 비스듬히 보이던 밝은 칸의 색이 퍼져서 밝은 얼룩이 된다. 잘 보이는 둘레의 살색을 표면을 따라
        # 넓게 고른 색으로 채운다. 머리카락은 결이 있어야 하므로 위의 방식을 그대로 쓴다.
        good = (tot >= 4 * THR) * (1 - hair_t)
        soft = low(col, good + 1e-6, n_fill)
        k = np.clip(1 - tot / (4 * THR), 0, 1) * (1 - hair_t)
        col = col * (1 - k[:, None]) + soft * k[:, None]
    return col, tot


def low(rgb, w, n):
    """표면을 따라 넓게 고른 색. w가 0인 칸은 빼고 고른다."""
    num, den = np.zeros((nv, 3)), np.zeros(nv)
    for k in range(3):
        np.add.at(num, vid[:, k], rgb * (w * bw[:, k])[:, None])
        np.add.at(den, vid[:, k], w * bw[:, k])
    return interp(smooth_verts(num, n)) / np.maximum(interp(smooth_verts(den, n)), 1e-9)[:, None]


arm_names = [n for n, _, _ in layers if n.endswith("_arm")]
ARM_DIRECT = "left_arms" in T["views"]  # 팔을 내린 그림이 있으면 그 그림을 그대로 입힌다.
if arm_names and (not ARM_DIRECT or T.get("arm_tone", False)):
    # 팔의 바깥쪽 면: 옆모습의 뻗은 팔은 빛을 받는 방향이 달라서 앞모습, 뒷모습의 팔과 색조와 밝기가 다르다.
    # 그대로 섞으면 팔의 바깥쪽이 얼룩져 보인다. (사용자의 판정) 넓은 범위의 색은 앞모습과 뒷모습만으로
    # 입힌 결과에서 가져오고, 옆모습에서는 잔무늬(핏줄, 털, 주름)만 가져온다.
    # 손에는 옆모습을 쓰지 않는다. 그림의 손은 손바닥을 아래로 뒤집고 있어서 모델의 손의 옆면과 맞지 않는다.
    base, _ = compose([l for l in layers if l[0] not in arm_names])
    n_low = int(T.get("arm_tone_smooth", 60))
    # 바탕의 색은 앞이나 뒤에서 잘 보이는 칸에서만 가져온다. 비스듬히 보이는 칸은 그림의 윤곽 가장자리의
    # 밝은 색을 받아서, 섞으면 팔의 바깥쪽에 밝은 줄이 남는다.
    well = np.maximum(L["front"][0], L["back"][0] if "back" in L else 0)
    base_low = low(base, well + 1e-4, n_low)
    keep_hand = 0 if ARM_DIRECT else 1  # 팔을 내린 그림은 손등에도 쓴다.
    layers = [(n, w * (1 - hand_t * keep_hand), np.clip(rgb - low(rgb, w + 1e-4, n_low) + base_low, 0, 255))
              if n in arm_names else (n, w, rgb) for n, w, rgb in layers]
if ARM_DIRECT and T.get("left_arms_hand_detail") is not None:
    # 손등: 팔을 내린 그림에서 손이 짧게 보이면(카메라 쪽으로 내려온 손), 모델의 손에 길게 늘여 입히면서
    # 손마디의 붉은 주름이 늘어나 얼룩처럼 보인다. 손에서는 잔무늬를 이 비율만 남기고, 넓은 범위의 색은 그대로 둔다.
    hk = ((1 - T["left_arms_hand_detail"]) * hand_t)[:, None]
    layers = [(n, w, rgb * (1 - hk) + low(rgb, w + 1e-4, int(T.get("left_arms_hand_smooth", 12))) * hk)
              if n in arm_names else (n, w, rgb) for n, w, rgb in layers]
col, tot = compose(layers)
if ARM_DIRECT and T.get("upper_arm_tone", True):
    # 위팔의 바깥쪽과 삼각근: 옆에서 본 그림들(팔을 내린 그림, 팔을 뻗은 그림)이 만나는 자리라서 앞뒤의 면보다
    # 어둡고 얼룩져 보인다. (사용자의 판정) 넓은 범위의 색만 앞모습과 뒷모습에서 잘 보이는 칸의 색에 맞추고,
    # 잔무늬(근육의 골, 핏줄, 털)는 그대로 둔다. 아래팔과 손에는 하지 않는다. 손가락이 어둡게 죽는다.
    n_low = int(T.get("upper_arm_tone_smooth", 40))
    well = np.maximum(L["front"][0], L["back"][0] if "back" in L else 0)
    target = low(col, well ** 2 + 1e-5, n_low)
    region = np.maximum(shoulder_region("L"), shoulder_region("R"))
    side = 1 - np.clip((well - 0.05) / 0.35, 0, 1)
    k = low((region * side)[:, None].repeat(3, 1), np.ones(n_tex), 6)[:, :1]
    col = np.clip(col + k * (target - low(col, np.ones(n_tex), n_low)), 0, 255)
print(f"어느 그림에서도 보이지 않는 칸: {100 * (tot <= THR).mean():.1f}%")

# 가려서 보이지 않던 칸(목과 묶은 머리 사이)은 그늘진 자리다. 가까운 칸의 색을 그대로
# 채우면 밝은 머리카락의 색이 틈 속에 들어가서 흰 얼룩으로 보인다. 그런 칸은 어둡게 한다.
unseen_k = 1 - np.clip(tot / (4 * THR), 0, 1)
# 머리카락에만 한다. 살에도 하면 묶은 머리 밑의 등에 모서리가 거친 그림자가 생긴다.
col *= (1 - T.get("crevice_shade", 0.45) * np.clip(hidden * 1.5, 0, 1) * unseen_k * hair_t)[:, None]

# 묶은 머리의 남은 얼룩: 그림을 고를 때 걸러도(add_layer) 빈 칸을 이웃의 색으로 채우면서 살색이 다시 들어올
# 수 있다. 머리카락으로 표시한 칸에서 살색이나 흰색인 칸은 묶은 머리의 다른 칸에서 넓게 고른 색으로 바꾼다.
if T.get("hair_stain_fix", True) and (hair_t > 0.5).any():
    stain = stain_of(col)
    good = hair_t * (1 - stain)
    base = low(col, good + 1e-6, int(T.get("hair_stain_smooth", 12)))
    k = (hair_t * np.clip(low(stain[:, None].repeat(3, 1), hair_t + 1e-6, 2)[:, 0] * 1.5, 0, 1))[:, None]
    col = col * (1 - k) + base * k
    print(f"묶은 머리의 얼룩을 고친 칸: {int((k[:, 0] > 0.3).sum())}개")


def crown_fill(col, cr):
    """정수리를 뒤로 빗어 넘긴 머리카락의 결로 채운다.

    정수리는 앞, 옆, 뒤의 어느 그림에서도 잘 보이지 않아서, 가까운 칸의 색으로 채우면 넓은 갈색의 얼룩이 된다.
    위에서 내려다보는 화면에서는 이 얼룩이 크게 보인다. 이 인물의 머리카락은 이마의 머리선에서 묶은 자리까지
    뒤로 빗어 넘겼으므로, 머리선의 가운데(front)와 묶은 자리(back)를 잇는 축을 도는 평면이 머리를 자르는 선(경선)을
    가닥이 지나는 길로 본다. 경선마다 앞에서 보이는 끝의 색과 뒤에서 보이는 끝의 색을 길이를 따라 이어서 채우고,
    경선을 가로지르는 방향으로만 가는 결(밝고 어두운 가닥)을 더한다. (Claude가 정한 결정)
    """
    A_, B_ = np.array(cr["front"], float), np.array(cr["back"], float)
    ax = B_ - A_
    lab = np.linalg.norm(ax)
    ax /= lab
    rel = pos - A_
    t = rel @ ax / lab
    e1 = np.array([0, 0, 1.0]) - ax[2] * ax
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(ax, e1)
    u = np.degrees(np.arctan2(rel @ e2, rel @ e1))  # 0은 머리의 가운데 선, 옆으로 갈수록 커진다
    u_max = cr.get("u_max", 95)
    region = (np.abs(u) < u_max) & (t > 0) & (t < 1) & (hair_t < 0.5) & (pos[:, 2] > cr.get("z_min", 0))
    nu, nt = int(cr.get("u_bins", 160)), int(cr.get("t_bins", 120))
    iu = np.clip(((u + u_max) / (2 * u_max) * nu).astype(int), 0, nu - 1)
    it = np.clip((t * nt).astype(int), 0, nt - 1)
    # 칸의 색을 고르는 곳: 잘 보이는 머리카락(살색이 아닌 곳)
    src = region & (tot >= cr.get("seen_k", 6) * THR) & (stain_of(col) < 0.5)
    num = np.zeros((nu, nt, 3))
    den = np.zeros((nu, nt))
    np.add.at(num, (iu[src], it[src]), col[src])
    np.add.at(den, (iu[src], it[src]), 1)
    have = den > 0
    grid = num / np.maximum(den, 1)[..., None]
    # 경선마다 빈 칸을 앞뒤의 보이는 칸 사이에서 곧게 잇는다.
    tt = np.arange(nt)
    for a in range(nu):
        h = np.where(have[a])[0]
        if len(h) == 0:
            continue
        for c in range(3):
            grid[a, :, c] = np.interp(tt, h, grid[a, h, c])
    ok_u = have.any(1)
    if not ok_u.all():  # 보이는 칸이 하나도 없는 경선은 옆의 경선에서 가져온다
        ia = np.where(ok_u)[0]
        for b in np.where(~ok_u)[0]:
            grid[b] = grid[ia[np.argmin(np.abs(ia - b))]]
    # 경선을 가로질러 아주 조금 고른다(가닥이 한 칸에서 끊기지 않게).
    grid = ndimage.uniform_filter1d(grid, 3, axis=0, mode="nearest")
    # 가는 결: 경선을 가로지르는 방향으로만 바뀌는 밝기. 길이를 따라 아주 천천히 흔들리게 한다.
    rng = np.random.default_rng(7)
    fine = ndimage.gaussian_filter1d(rng.standard_normal(nu * 4), 1.2)
    fine /= fine.std()
    fk = (u + u_max) / (2 * u_max) * nu * 4 + 1.5 * np.sin(t * 4.0)
    fk = np.clip(fk, 0, nu * 4 - 1.001)
    k0 = np.floor(fk).astype(int)
    fine_u = fine[k0] * (k0 + 1 - fk) + fine[np.minimum(k0 + 1, nu * 4 - 1)] * (fk - k0)
    gain = 1 + cr.get("strand_contrast", 0.08) * fine_u
    fu = (u + u_max) / (2 * u_max) * nu - 0.5
    ft = t * nt - 0.5
    u0, t0 = np.clip(np.floor(fu).astype(int), 0, nu - 1), np.clip(np.floor(ft).astype(int), 0, nt - 1)
    u1, t1 = np.clip(u0 + 1, 0, nu - 1), np.clip(t0 + 1, 0, nt - 1)
    du, dt = np.clip(fu - u0, 0, 1)[:, None], np.clip(ft - t0, 0, 1)[:, None]
    val = ((grid[u0, t0] * (1 - du) + grid[u1, t0] * du) * (1 - dt)
           + (grid[u0, t1] * (1 - du) + grid[u1, t1] * du) * dt)
    val = np.clip(val * gain[:, None], 0, 255)
    # 잘 보이는 칸은 그대로 두고, 덜 보일수록 이 색을 쓴다. 영역의 가장자리는 부드럽게 넘어간다.
    k = 1 - np.clip(tot / (cr.get("blend_k", 10) * THR), 0, 1)
    edge = np.clip((u_max - np.abs(u)) / 12, 0, 1) * np.clip(t / 0.08, 0, 1) * np.clip((1 - t) / 0.08, 0, 1)
    k = (k * edge * region)[:, None]
    print(f"정수리를 머리카락의 결로 채운 칸: {int((k[:, 0] > 0.3).sum())}개 (경선 {int(ok_u.sum())}/{nu}개에 보이는 칸이 있음)")
    return col * (1 - k) + val * k


if T.get("crown_hair"):
    col = crown_fill(col, T["crown_hair"])


def nape_fill(col, nc):
    """묶은 머리에 가려 어느 그림에서도 보이지 않는 목덜미를, 같은 높이의 양옆에서 보이는 색을 이어서 채운다.

    가까운 칸의 색을 넓게 고르면(skin_fill_smooth) 목덜미가 밋밋하고 둘레보다 밝은 띠로 보인다. 목덜미의 색은
    높이에 따라 바뀐다(위는 머리선의 잔머리, 아래는 살). 그래서 높이마다 묶은 머리의 양옆에서 보이는 색을
    가로로 곧게 잇는다. (Claude가 정한 결정)
    """
    z0, z1 = nc["z"]
    xm = nc.get("x", 0.07)
    region = (pos[:, 2] > z0) & (pos[:, 2] < z1) & (np.abs(pos[:, 0]) < xm) & (pos[:, 1] > nc.get("y_min", 0.0)) \
        & (hair_t < 0.5)
    nx, nz = int(nc.get("x_bins", 70)), int(nc.get("z_bins", 80))
    ix = np.clip(((pos[:, 0] + xm) / (2 * xm) * nx).astype(int), 0, nx - 1)
    iz = np.clip(((pos[:, 2] - z0) / (z1 - z0) * nz).astype(int), 0, nz - 1)
    src = region & (tot >= nc.get("seen_k", 6) * THR)
    num = np.zeros((nz, nx, 3))
    den = np.zeros((nz, nx))
    np.add.at(num, (iz[src], ix[src]), col[src])
    np.add.at(den, (iz[src], ix[src]), 1)
    have = den > 0
    grid = num / np.maximum(den, 1)[..., None]
    xx = np.arange(nx)
    for a in range(nz):
        h = np.where(have[a])[0]
        if len(h) == 0:
            continue
        for c in range(3):
            grid[a, :, c] = np.interp(xx, h, grid[a, h, c])
    ok = have.any(1)
    if not ok.any():
        return col
    ia = np.where(ok)[0]
    for b in np.where(~ok)[0]:
        grid[b] = grid[ia[np.argmin(np.abs(ia - b))]]
    grid = ndimage.uniform_filter1d(grid, 3, axis=0, mode="nearest")
    fx = (pos[:, 0] + xm) / (2 * xm) * nx - 0.5
    fz = (pos[:, 2] - z0) / (z1 - z0) * nz - 0.5
    x0, zz0 = np.clip(np.floor(fx).astype(int), 0, nx - 1), np.clip(np.floor(fz).astype(int), 0, nz - 1)
    x1, zz1 = np.clip(x0 + 1, 0, nx - 1), np.clip(zz0 + 1, 0, nz - 1)
    dx, dz = np.clip(fx - x0, 0, 1)[:, None], np.clip(fz - zz0, 0, 1)[:, None]
    val = ((grid[zz0, x0] * (1 - dx) + grid[zz0, x1] * dx) * (1 - dz)
           + (grid[zz1, x0] * (1 - dx) + grid[zz1, x1] * dx) * dz)
    k = 1 - np.clip(tot / (nc.get("blend_k", 8) * THR), 0, 1)
    edge = np.clip((pos[:, 2] - z0) / 0.01, 0, 1) * np.clip((z1 - pos[:, 2]) / 0.01, 0, 1) \
        * np.clip((xm - np.abs(pos[:, 0])) / 0.01, 0, 1)
    k = (k * edge * region)[:, None]
    print(f"목덜미를 양옆의 색으로 채운 칸: {int((k[:, 0] > 0.3).sum())}개")
    return col * (1 - k) + val * k


if T.get("nape_fill"):
    col = nape_fill(col, T["nape_fill"])

# 손: 앞과 뒤에서 본 면은 그림이 그대로 잘 맞는다. 손의 옆면(모델에서는 바깥을 향하는 손등과 허벅지를 향하는
# 손바닥)은 앞모습과 뒷모습의 그림에서 비스듬히만 보여서, 그림의 색이 길게 늘어나거나 손가락을 가로지른다.
# (사용자의 판정: 앞뒤는 괜찮고 옆이 문제) 옆면에서만 그림의 잔무늬를 버리고 고르게 다듬은 살색을 쓴다.
# 팔을 내린 옆모습의 그림이 있으면 손등은 그 그림이 덮으므로, 다듬는 곳은 손바닥과 손가락의 사이만 남는다.
if T.get("smooth_hands", True):
    fb = np.maximum(L["front"][0], L["back"][0] if "back" in L else 0)
    if ARM_DIRECT:
        fb = np.maximum.reduce([fb] + [L[n][0] for n in arm_names])
    t = np.clip((fb - 0.05) / 0.25, 0, 1)
    k = (hand_t * (1 - t * t * (3 - 2 * t)))[:, None]
    soft = low(col, fb + 1e-4, int(T.get("hand_smooth", 40)))
    if T.get("hand_tone_from_wrist", False):
        # 손등의 색조: T 자세의 그림에서 손은 손바닥을 아래로 하고 앞으로 뻗어서 빛을 위에서 받는다. 앞뒤의 그림에서
        # 비스듬히 보이는 손의 가장자리는 밝게 바래 있어서, 그 색을 고르면 손등이 팔보다 하얗게 뜬다.
        # 다듬는 손의 색의 평균을 손목 바로 위의 잘 보이는 살색의 평균에 맞춘다. (Claude가 정한 결정)
        for sd in "LR":
            hw = interp(HAND[sd])
            ring = (hw > 0.03) & (hw < 0.3) & (fb > 0.3)
            mine = (hw > 0.5) & (k[:, 0] > 0.3)
            if ring.sum() > 50 and mine.sum() > 50:
                shift = col[ring].mean(0) - soft[mine].mean(0)
                soft[hw > 0.2] += shift
                print(f"손({sd})의 다듬은 색을 손목의 살색에 맞춤: {np.round(shift, 1).tolist()}")
    col = col * (1 - k) + soft * k

if T.get("nails"):
    # 손톱. 입력 그림의 손은 작아서 손톱이 보이지 않고, 모델의 손가락 끝은 살색뿐이었다. 가까이 보면 손톱이 없는
    # 손가락이 눈에 띄어서, 끝 마디의 등쪽에 손톱을 칠한다(Claude가 정한 결정). 사람의 손톱판은 끝 마디의 등쪽에서
    # 손끝 쪽의 반 남짓을 덮고(start: 끝 마디에서 손톱이 시작하는 비율), 너비는 손가락의 4분의 3쯤이다(half_deg:
    # 손가락의 축에서 본 반각). 손톱판은 살보다 조금 밝고 분홍빛이고, 끝의 자유연은 희며, 손톱을 둘러싼 주름은 조금
    # 어둡다. 색은 그 자리의 살색에서 만든다. 엄지의 손톱은 손바닥에서 엄지 쪽으로 돌아가 있다(thumb_turn_deg).
    NC = T["nails"]
    fing = info["joints"]["fingers"]
    nail_w = np.zeros(n_tex)
    fold_w = np.zeros(n_tex)
    edge_w = np.zeros(n_tex)
    hand_any = interp(HAND["L"] + HAND["R"]) > 0.3
    for sd in "LR":
        F = fing[sd]
        npalm = np.array(F["palm"]["normal"])
        wv = np.array(F["palm"]["thumb_side"])
        for nm in ("thumb", "index", "middle", "ring", "pinky"):
            if nm not in F:
                continue
            q = [np.array(v) for v in F[nm]]
            if nm == "thumb":
                dip, tip = q[2], q[4]
                tt = math.radians(NC.get("thumb_turn_deg", 60))
                dor = -npalm * math.cos(tt) + wv * math.sin(tt)
            else:
                dip, tip = q[2], q[3]
                dor = -npalm
            ax = tip - dip
            Ls = np.linalg.norm(ax)
            ax = ax / Ls
            dor = dor - (dor @ ax) * ax
            dor /= np.linalg.norm(dor)
            lat = np.cross(ax, dor)
            d = pos - dip
            u = (d @ ax) / Ls
            rp = d - np.outer(d @ ax, ax)
            rr = np.linalg.norm(rp, axis=1)
            sel = hand_any & (u > 0.2) & (u < 1.25) & (rr < NC.get("max_r", 0.014))
            ang = np.degrees(np.arctan2(rp @ lat, rp @ dor))
            x = ang / NC.get("half_deg", 48)
            u0 = NC.get("start", 0.42)
            u1 = NC.get("end", 1.04)
            y = (u - u0) / (u1 - u0)
            # 손톱의 뿌리(큐티클)는 가운데가 몸쪽으로 둥글다: 옆으로 갈수록 손톱이 손끝 쪽에서 시작한다.
            yb = 0.18 * x * x
            sm = 0.07
            inside = (np.clip((1 - np.abs(x)) / sm, 0, 1) * np.clip((y - yb) / sm, 0, 1) * np.clip((1 - y) / sm, 0, 1))
            inside[~sel] = 0
            ring = (np.clip((1.25 - np.abs(x)) / 0.12, 0, 1) * np.clip((y - yb + 0.16) / 0.08, 0, 1)
                    * np.clip((1.02 - y) / 0.05, 0, 1))
            ring[~sel] = 0
            nail_w = np.maximum(nail_w, inside)
            fold_w = np.maximum(fold_w, ring * (1 - inside))
            edge_w = np.maximum(edge_w, inside * np.clip((y - NC.get("free_edge", 0.86)) / 0.05, 0, 1))
    if nail_w.max() > 0:
        base = col.copy()
        plate = base * np.array(NC.get("plate_mul", [1.03, 0.96, 0.98])) + np.array(NC.get("plate_add", [16, 10, 12]))
        free = base * 0.45 + np.array(NC.get("free_color", [232, 220, 205])) * 0.55
        col = base * (1 - fold_w[:, None] * NC.get("fold_dark", 0.12))
        col = col * (1 - nail_w[:, None]) + plate * nail_w[:, None]
        col = col * (1 - edge_w[:, None]) + free * edge_w[:, None]
        print(f"손톱을 칠함: 칸 {(nail_w > 0.5).sum()}개")

if os.environ.get("TEX_DEBUG"):
    # 어느 그림이 칸을 덮는지 색으로 칠한다 (점검용). 가장 무거운 그림의 색, 보이지 않는 칸은 검정.
    names = list(L)
    pal = np.array([[230, 60, 60], [60, 200, 60], [60, 90, 230], [240, 220, 40], [220, 60, 220], [40, 220, 220],
                    [250, 150, 40], [150, 90, 40], [120, 120, 120], [255, 255, 255]], float)
    Wd = np.stack([L[n][0] for n in names], 1)
    col = pal[np.argmax(Wd, 1) % len(pal)] * np.clip(Wd.max(1) / 0.3, 0.25, 1)[:, None]
    col[tot <= THR] = 0
    print("TEX_DEBUG:", {n: pal[i % len(pal)].astype(int).tolist() for i, n in enumerate(names)})

if os.environ.get("TEX_DEBUG_HAIR"):
    col = np.stack([255 * hair_t, 255.0 * (tot <= THR), 255 * stain_of(col)], 1)

# ---------------------------------------------------------------- 저장
tex = np.zeros((SIZE, SIZE, 3), np.float32)
tex[ty, tx] = col
filled = tri_id >= 0
near = ndimage.distance_transform_edt(~filled, return_distances=False, return_indices=True)
tex = tex[near[0], near[1]]  # 섬의 바깥은 가장 가까운 칸의 색으로 채워서 이음매에 빈 색이 비치지 않게 한다
png = os.path.join(OUT, cfg["name"] + "-texture.png")
Image.fromarray(np.clip(tex[::-1], 0, 255).astype(np.uint8)).save(png)

img = bpy.data.images.load(png)
img.pack()
mat = me.materials[0] if me.materials else bpy.data.materials.new(cfg["name"])
if not me.materials:
    me.materials.append(mat)
nt_ = mat.node_tree
bsdf = nt_.nodes.get("Principled BSDF")
node = nt_.nodes.new("ShaderNodeTexImage")
node.image = img
nt_.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 1.0
if "Specular IOR Level" in bsdf.inputs:
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
bpy.ops.wm.save_as_mainfile(filepath=blend)
json.dump(dict(size=SIZE, texels=int(n_tex), fill=round(float(filled.mean()), 3), views=REGS,
               unseen=round(float((tot <= THR).mean()), 4),
               cover={n: round(float((w > 0.05).mean()), 3) for n, w, _ in layers}),
          open(os.path.join(OUT, "texture.json"), "w"), indent=1)
print(f"텍스처 {SIZE} × {SIZE}, 칸의 {100 * filled.mean():.0f}%를 씀")
