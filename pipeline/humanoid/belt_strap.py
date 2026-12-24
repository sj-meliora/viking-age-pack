"""허리띠의 늘어진 끝에 뼈를 넣고, 프레임마다 튜닉의 겉면을 따라 늘어뜨려서 동작에 굽는다.

실행: python3 pipeline/humanoid/belt_strap.py <belt.py가 만든 blend> <출력.blend> [설정.json]

belt.py는 늘어진 끝에 바로 밑의 천의 가중치를 준다. 그러면 넓적다리를 들 때 늘어진 끝이 천과 함께 접혀서
길이가 24 cm에서 7 cm까지 줄어든다. 가죽은 길이가 변하지 않으므로, 여기서는 늘어진 끝을 뼈 여덟 개(n_bones)의 사슬로 바꾼다.
뼈대에는 belt_strap.01~.08이 더해져서, 뼈가 60개에서 68개가 된다.
- 뼈의 사슬은 고리 밑에 매달리고, 쉬는 자세에서는 늘어진 끝의 가운데 선을 따른다.
- 프레임마다 움직인 튜닉에서, 고리를 지나는 세로 평면 안의 천의 앞 윤곽을 잰다. 고리에서 늘어진 끝의 길이만큼,
  줄이 장애물에 걸려 늘어지듯 윤곽의 볼록 껍질을 따라 내려가는 선을 찾는다. 앞으로 튀어나온 천(들어 올린 넓적다리)이
  있으면 그 위를 타고 넘고, 없으면 곧게 매달린다. 그 선에 뼈를 맞춰 키프레임으로 굽는다.
- 끝장식은 마지막 뼈 하나만 따라서 휘지 않는다. 위쪽 top_blend 동안은 고리의 가중치에서 뼈로 넘어간다.
같은 쉬는 자세에서 시작하는 동작이면, 마지막 프레임이 첫 프레임과 같은 자세일 때 늘어진 끝도 같은 자리에 온다.
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

src, out = sys.argv[1:3]
C = {
    "n_bones": 8,          # 늘어진 끝의 뼈 수. 뼈 사이의 곧은 마디가 볼록한 천 속으로 파고들지 않을 만큼
    "gap": 0.0035,         # 튜닉의 겉면과 늘어진 끝의 안쪽 면 사이 (쉬는 자세의 1.5 mm에, 곧은 마디가 휜 천에서 뜨는 몫을 더함)
    "t": 0.004,            # 가죽의 두께 (belt.py와 같게)
    "w": 0.034,            # 늘어진 끝의 너비 (belt.py와 같게)
    "step": 0.003,         # 천의 앞 윤곽을 재는 높이 간격
    "n_lat": 7,            # 천의 앞 윤곽을 재는 가로 점의 수 (늘어진 끝의 너비 안). 허리띠 밑의 주름 마루를 놓치지 않을 만큼
    "joint_blend": 0.012,  # 이웃한 뼈 사이에서 가중치가 넘어가는 길이
    "top_blend": 0.012,    # 고리의 가중치에서 첫 뼈로 넘어가는 길이
    "parent": "hips",
    "actions": ["idle", "walk", "run"],
    "append": None,        # 다른 blend의 동작을 가져온다 (furniture_motion.py가 만든 앉기와 눕기)
    "lap": None,           # lap.py가 만든 앉은 튜닉의 모양. 넓적다리를 든 만큼 켠 천 위에 늘어진 끝을 얹는다
    "lap_deg": [35.0, 85.0],  # 게임(hero.gd의 LAP)과 같은 값
    "flat": [35.0, 65.0],  # 골반이 이만큼(도) 눕는 동안, 늘어뜨리는 대신 쉬는 자세 그대로 배와 넓적다리에 얹는다
}
if len(sys.argv) > 3:
    C.update(json.load(open(sys.argv[3])))

bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
belt = bpy.data.objects["belt"]
tun = bpy.data.objects["tunic"]
parts = np.load(src.replace(".blend", "-belt-parts.npy"))
ad = rig.animation_data
for tr in ad.nla_tracks:
    tr.mute = True
if C["append"]:
    for tr in list(ad.nla_tracks):          # 가져온 동작만 남긴다
        ad.nla_tracks.remove(tr)
    with bpy.data.libraries.load(C["append"]) as (have, take):
        take.actions = [a for a in have.actions if a in C["actions"]]
    for a in C["actions"]:
        tr = ad.nla_tracks.new()
        tr.name = a
        tr.strips.new(a, 1, bpy.data.actions[a])
        tr.mute = True

gidx = {g.name: g.index for g in belt.vertex_groups}
gname = {g.index: g.name for g in belt.vertex_groups}
BV = np.array([v.co for v in belt.data.vertices])
strap_v = sorted({v for p in belt.data.polygons if parts[p.index] == "strap" for v in p.vertices})
chape_v = sorted({v for p in belt.data.polygons if parts[p.index] == "chape" for v in p.vertices})

# ---- 쉬는 자세의 가운데 선: 늘어진 끝은 높이마다 네 꼭짓점(앞뒤, 좌우)의 단면이다
rows = {}
for v in strap_v:
    rows.setdefault(round(float(BV[v, 2]), 4), []).append(v)
zs = sorted(rows, reverse=True)
centre = np.array([BV[rows[z]].mean(0) for z in zs])
seg = np.linalg.norm(np.diff(centre, axis=0), axis=1)
s_row = np.concatenate([[0.0], np.cumsum(seg)])
L = float(s_row[-1])
nb = C["n_bones"]
Lb = L / nb


def at_s(s):
    s = min(max(s, 0.0), L)
    return np.array([np.interp(s, s_row, centre[:, k]) for k in range(3)])


P = [at_s(k * Lb) for k in range(nb + 1)]
top_row = rows[zs[0]]
w_loop = {}
for v in top_row:
    for g in belt.data.vertices[v].groups:
        w_loop[g.group] = w_loop.get(g.group, 0.0) + g.weight / len(top_row)
print(f"늘어진 끝: 길이 {L * 100:.1f} cm, 뼈 {nb}개 ({Lb * 100:.1f} cm씩)")

# ---- 뼈를 넣는다
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
names = []
for k in range(nb):
    eb = rig.data.edit_bones.new(f"belt_strap.{k + 1:02d}")
    eb.head = Vector(P[k])
    eb.tail = Vector(P[k + 1])
    eb.align_roll(Vector((0.0, 1.0, 0.0)))  # 뼈의 z축이 몸 쪽(+y)을 향한다
    eb.parent = rig.data.edit_bones[C["parent"]] if k == 0 else rig.data.edit_bones[names[-1]]
    eb.use_connect = False
    eb.use_deform = True
    names.append(eb.name)
bpy.ops.object.mode_set(mode="OBJECT")
for n in names:
    rig.pose.bones[n].rotation_mode = "QUATERNION"
    belt.vertex_groups.new(name=n)
gidx = {g.name: g.index for g in belt.vertex_groups}


# ---- 가중치: 늘어진 끝은 길이 방향의 자리로 뼈를 고르고, 끝장식은 마지막 뼈만 따른다
def chain_w(s):
    """길이 s에서 뼈마다의 가중치. 이웃한 뼈 사이에서 joint_blend 동안 넘어간다"""
    w = np.zeros(nb)
    k = min(int(s // Lb), nb - 1)
    w[k] = 1.0
    jb = C["joint_blend"] / 2
    for j in range(1, nb):
        d = s - j * Lb
        if abs(d) < jb:
            a = 0.5 + 0.5 * d / jb  # 0이면 앞 뼈, 1이면 뒤 뼈
            w[:] = 0.0
            w[j - 1] = 1 - a
            w[j] = a
    return w


def set_weights(v, wd):
    for g in list(belt.data.vertices[v].groups):
        belt.vertex_groups[g.group].remove([v])
    for gi, wt in wd.items():
        if wt > 1e-4:
            belt.vertex_groups[gi].add([v], float(wt), "REPLACE")


for z, s in zip(zs, s_row):
    b = min(1.0, s / C["top_blend"])
    b = 0.5 - 0.5 * math.cos(math.pi * b)
    cw = chain_w(s)
    wd = {gi: (1 - b) * w for gi, w in w_loop.items()}
    for k in range(nb):
        if cw[k] > 0:
            wd[gidx[names[k]]] = wd.get(gidx[names[k]], 0.0) + b * cw[k]
    # 뼈 넷까지만: 작은 것을 버리고 다시 맞춘다
    top = sorted(wd.items(), key=lambda kv: -kv[1])[:4]
    tot = sum(w for _, w in top)
    for v in rows[z]:
        set_weights(v, {gi: w / tot for gi, w in top})
for v in chape_v:
    set_weights(v, {gidx[names[-1]]: 1.0})

# ---- 프레임마다 겉면을 따라 늘어뜨린다
TF = [tuple(p.vertices) for p in tun.data.polygons]
rest_mat = {b.name: b.matrix_local.copy() for b in rig.data.bones}
OFF = C["gap"] + C["t"] / 2
HALF = C["w"] / 2


def tunic_bvh():
    dg = bpy.context.evaluated_depsgraph_get()
    e = tun.evaluated_get(dg)
    m = e.to_mesh()
    V = [tuple(v.co) for v in m.vertices]
    e.to_mesh_clear()
    return BVHTree.FromPolygons(V, TF)


def lap_on():
    """넓적다리를 든 각도만큼 앉은 튜닉의 모양을 켠다 (게임의 hero.gd와 같은 식)"""
    down = lambda n: ((rig.pose.bones[n].matrix @ rest_mat[n].inverted()).to_3x3() @ Vector((0, 0, -1))).normalized()
    h = down("hips")
    for s in "LR":
        x = max(0.0, min(1.0, (math.degrees(h.angle(down("thigh." + s))) - C["lap_deg"][0]) / (C["lap_deg"][1] - C["lap_deg"][0])))
        tun.data.shape_keys.key_blocks["lap." + s].value = x * x * (3 - 2 * x)


if C["lap"]:
    z = np.load(C["lap"]); tun.shape_key_add(name="Basis"); co = np.empty(len(tun.data.vertices) * 3); tun.data.vertices.foreach_get("co", co)
    assert len(z["rest"]) == len(tun.data.vertices), "lap.py를 돌린 튜닉과 꼭짓점 수가 다르다"
    Mi = np.linalg.inv(np.array(tun.matrix_world)[:3, :3])
    for s in "LR":
        kb = tun.shape_key_add(name="lap." + s); kb.data.foreach_set("co", (co.reshape(-1, 3) + z["d" + s] @ Mi.T).ravel()); kb.value = 0.0


def lbs(p, w):
    acc = Vector((0.0, 0.0, 0.0))
    for gi, wt in w.items():
        n = gname[gi]
        M = rig.pose.bones[n].matrix @ rest_mat[n].inverted()
        acc += wt * (M @ Vector(p))
    return acc


def frame_axes(w):
    """고리의 가중치로 옮긴 앞(-y)과 옆(+x) 방향. 늘어진 끝은 중력 방향과 앞 방향이 이루는 세로 평면 안에 매달린다"""
    R = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
    for gi, wt in w.items():
        n = gname[gi]
        M = (rig.pose.bones[n].matrix @ rest_mat[n].inverted()).to_3x3()
        for r in range(3):
            for c in range(3):
                R[r][c] += wt * M[r][c]
    f = R @ Vector((0.0, -1.0, 0.0))
    f.z = 0.0
    f.normalize()
    lat = Vector((0.0, 0.0, 1.0)).cross(f).normalized() * -1.0  # 인물의 왼쪽(+x)
    return f, lat


def drape(bvh, A):
    """A에 매달린 늘어진 끝이 중력으로 늘어진 선.
    세로 평면 안에서 천의 앞 윤곽(늘어진 끝의 너비 안에서 가장 앞)을 높이마다 재고, A에서부터 줄이 장애물에 걸리듯
    윤곽의 볼록 껍질을 따라 내려간다. 앞으로 튀어나온 곳이 없으면 곧게 매달린다."""
    f, lat = frame_axes(w_loop)
    dz = C["step"]
    prof = []  # (높이 v, 앞으로 나온 거리 u): A를 원점으로
    v = -dz
    while v > -(L + 0.05):
        best = None
        for e in np.linspace(-HALF, HALF, C["n_lat"]):
            o = A + lat * float(e) + Vector((0, 0, v)) + f * 0.4
            loc, n, fi, d = bvh.ray_cast(o, -f, 0.8)
            if loc is not None:
                u = (loc - A).dot(f) + OFF
                best = u if best is None else max(best, u)
        if best is not None:
            prof.append((v, best))
        v -= dz
    # 줄의 선: 지금 점에서 아래쪽 장애물 가운데 수직선보다 가장 앞으로 기운 점으로 곧게 간다
    pts = [(0.0, 0.0)]
    pv, pu = 0.0, 0.0
    s = 0.0
    while s < L:
        best, bi = 0.0, None
        for i, (v, u) in enumerate(prof):
            if v < pv - 1e-6 and u > pu + 1e-6:
                slope = (u - pu) / (pv - v)
                if slope > best:
                    best, bi = slope, i
        if bi is None:
            pts.append((pv - (L - s) - 0.01, pu))
            break
        v, u = prof[bi]
        seg = math.hypot(pv - v, u - pu)
        if s + seg > L:
            a = (L - s) / seg
            pts.append((pv + a * (v - pv), pu + a * (u - pu)))
            s = L
            break
        pts.append((v, u))
        pv, pu = v, u
        s += seg
        prof = prof[bi + 1:]
    world = [A + Vector((0, 0, v)) + f * u for v, u in pts]
    return world, f


def resample(pts):
    P_ = np.array([tuple(p) for p in pts])
    sl = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P_, axis=0), axis=1))])
    return [Vector([np.interp(min(k * Lb, sl[-1]), sl, P_[:, j]) for j in range(3)]) for k in range(nb + 1)]


def chain_mats(A, Q, f):
    """사슬의 뼈마다 아마추어 공간의 자세 행렬. 뼈의 z축은 몸 쪽(-f)을 향한다"""
    mats = []
    head = A.copy()
    for k in range(nb):
        y = (Q[k + 1] - head).normalized()  # 다음 점을 겨눠서 사슬이 선에서 벗어나 쌓이지 않게
        z = -f
        z = (z - z.dot(y) * y).normalized()
        x = y.cross(z).normalized()
        M = Matrix.Identity(4)
        for r in range(3):
            M[r][0], M[r][1], M[r][2], M[r][3] = x[r], y[r], z[r], head[r]
        mats.append(M)
        head = head + Lb * y
    return mats


total = 0
for an in C["actions"]:
    act = bpy.data.actions.get(an)
    if act is None:
        continue
    ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        if C["lap"]:
            lap_on()
            bpy.context.view_layer.update()
        bvh = tunic_bvh()
        A = lbs(P[0], w_loop)
        pts, f_dir = drape(bvh, A)
        Q = resample(pts)
        mats = chain_mats(A, Q, f_dir)
        parent_pose = rig.pose.bones[C["parent"]].matrix.copy()
        parent_rest = rest_mat[C["parent"]]
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, (parent_pose @ parent_rest.inverted()).to_3x3()[2][2]))))
        lie = max(0.0, min(1.0, (tilt - C["flat"][0]) / (C["flat"][1] - C["flat"][0])))
        for k, n in enumerate(names):
            pb = rig.pose.bones[n]
            # 자세 행렬 = 부모의 자세 @ (부모의 쉬는 행렬⁻¹ @ 쉬는 행렬) @ basis
            basis = rest_mat[n].inverted() @ parent_rest @ parent_pose.inverted() @ mats[k]
            loc, rot, _ = basis.decompose()
            if lie > 0:
                loc, rot = loc.lerp(Vector((0, 0, 0)), lie), rot.slerp(rot.__class__((1, 0, 0, 0)), lie)
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.scale = (1.0, 1.0, 1.0)
            pb.keyframe_insert("location", frame=f)
            pb.keyframe_insert("rotation_quaternion", frame=f)
            parent_pose, parent_rest = mats[k], rest_mat[n]
        total += 1
    print(f"{an}: {f1 - f0 + 1} 프레임을 구움")
for pb in rig.pose.bones:
    if pb.name in names:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
np.save(out.replace(".blend", "-belt-parts.npy"), parts)
bpy.ops.wm.save_as_mainfile(filepath=out)
print(f"늘어진 끝의 뼈 {nb}개를 넣고 {total} 프레임을 구움: {out}")
