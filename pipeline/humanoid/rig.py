"""해부학의 관절 자리에 뼈대를 넣고 가중치를 다시 계산한다. (3단계: 뼈대)

실행: python3 pipeline/humanoid/rig.py pipeline/characters/hero.json <출력 폴더> body

build.py와 texture.py가 만든 <출력 폴더>/<이름>.blend를 읽어서, build.py의 뼈 17개를 아래의 뼈대로 바꾸고
같은 파일에 다시 저장한다. 모델은 T 자세로 만든 것이어야 한다. 텍스처는 UV에 있으므로 자세를 바꿔도 그대로다.

1. 관절의 자리: 윤곽에서 잰 팔과 다리의 축(build.py가 analysis.json에 적은 joints)과 해부학의 비율로 놓고,
   팔다리의 관절은 그 높이의 단면의 가운데로, 척추는 몸통의 뒤쪽으로 옮긴다.
2. 가중치: Blender의 열 확산(bone heat)으로 구한다. 팔다리가 몸에서 떨어진 T 자세라서 이 방법에 가장 알맞다.
   머리카락과 수염, 묶은 머리는 머리뼈에 묶는다.
3. 쉬는 자세: 설정의 rig.rest가 "A"이면 팔을 45도로 내린 A 자세를 쉬는 자세로 삼는다.
   - 팔을 내리는 각도는 어깨 리듬(위팔뼈와 어깨뼈가 2:1로 움직인다)을 따라 빗장뼈와 위팔에 나눈다.
   - 이때만 부피를 지키는 변형(dual quaternion)과 어깨 둘레의 고른 다듬기(corrective smooth)를 써서 굽고,
     그 모양을 새 쉬는 자세로 삼는다. 게임에서의 변형(linear blend)은 A 자세에서 시작하므로 팔을 옆에
     붙일 때에도 어깨가 덜 무너진다.
   - T 자세에서 잰 뼈의 방향은 rig 오브젝트의 "t_pose"에 남긴다. 모션을 옮길 때(motion.py) 기준이 된다.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
RC = cfg.get("rig", {})
NAME = cfg["name"]
H = cfg["height"]
info = json.load(open(os.path.join(OUT, "analysis.json")))
J = info["joints"]
blend = os.path.join(OUT, NAME + ".blend")
bpy.ops.wm.open_mainfile(filepath=blend)
body = bpy.data.objects[NAME]
me = body.data
co = np.empty(len(me.vertices) * 3)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3)
V = lambda *a: np.array(a, float)


# ---------------------------------------------------------------- 어깨를 넓힌다 (rig.shoulder_widen)
# 광배근은 T 자세의 그림에서 팔을 들어 넓게 펴진 모양으로 만들어졌는데, 어깨관절은 해부학의 비율(gh_half_width)에
# 놓인다. 팔을 내리면 광배근이 어깨보다 넓어 보여서, 몸통이 어깨에서 겨드랑이로 넓어졌다가 허리로 좁아지는 마름모가
# 된다(사용자의 판정). 팔 전체와 어깨띠(빗장뼈와 어깨뼈가 덮는 곳)를 바깥으로 dx만큼 옮겨서 뼈대와 어깨의 폭을
# 넓힌다. 겨드랑이 아래의 광배근과 옆구리는 아래로 갈수록 덜 옮겨서(z_from_armpit에서 z_soft의 폭으로 0이 된다)
# 허리의 폭은 그대로 둔다. 팔과 손가락의 관절도 함께 옮긴다. (Claude가 정한 방법)
SW = RC.get("shoulder_widen")
SW_DX = 0.0
if SW:
    import copy
    import scipy.sparse as sp
    SW_DX = SW.get("dx", 0.03)
    J = copy.deepcopy(J)  # analysis.json에는 사진에서 잰 관절을 그대로 남긴다.
    z_sh0, z_ap0, _ = J["torso_tl"]
    nv = len(co)
    gname = {g.index: g.name for g in body.vertex_groups}
    w_arm = np.zeros(nv)
    for v in me.vertices:
        for ge in v.groups:
            if gname.get(ge.group, "").split(".")[0] in ("upper_arm", "forearm", "hand"):
                w_arm[v.index] += ge.weight
    w_arm = np.clip(w_arm, 0, 1)
    ax = np.abs(co[:, 0])
    x0, x1 = SW.get("x_in", 0.07), RC.get("gh_half_width", 0.111) * H
    sm = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))
    zlo, zsoft = z_ap0 + SW.get("z_from_armpit", 0.0), SW.get("z_soft", 0.06)
    gz = sm((co[:, 2] - (zlo - zsoft)) / zsoft)
    FR = SW.get("front")
    if FR:
        # 겨드랑이의 앞(대흉근의 바깥쪽)은 위팔에 붙으므로 겨드랑이보다 아래까지 함께 옮긴다. 옆과 뒤(광배근)는
        # 겨드랑이에서 짧게 끊어서 넓히지 않는다. 앞뒤는 팔의 축(y_arm)보다 앞쪽에서 front.y_soft의 폭으로 나눈다.
        zlo_f, zsoft_f = z_ap0 + FR.get("z_from_armpit", -0.04), FR.get("z_soft", 0.16)
        y_arm = float(np.mean([c[1] for sd in "LR" for c in J["arms"][sd]["centers"][:5]]))
        fy = sm((y_arm - FR.get("y_from_arm", 0.02) - co[:, 1]) / FR.get("y_soft", 0.04))
        gz = fy * sm((co[:, 2] - (zlo_f - zsoft_f)) / zsoft_f) + (1 - fy) * gz
    girdle = sm((ax - x0) / (x1 - x0)) * gz * sm((z_sh0 + SW.get("z_above_top", 0.05) - co[:, 2]) / 0.04)
    w = np.maximum(w_arm, girdle)
    ev = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    Adj = sp.coo_matrix((np.ones(len(ev) * 2), (np.r_[ev[:, 0], ev[:, 1]], np.r_[ev[:, 1], ev[:, 0]])),
                        shape=(nv, nv)).tocsr()
    deg = np.maximum(np.asarray(Adj.sum(1)).ravel(), 1)
    rigid = w_arm > 0.97
    for _ in range(SW.get("smooth_iterations", 25)):
        w = 0.5 * w + 0.5 * (Adj @ w) / deg
        w[rigid] = 1.0
    # 바깥으로만 옮기면 어깨 끝이 그 높이 그대로 바깥에 놓여서 어깨선의 바깥쪽이 올라간다(어깨에 심을 넣은 것처럼
    # 보인다). 목에서 어깨 끝으로 내려가는 비탈을 따라 drop(옮긴 거리에 대한 비율)만큼 함께 내린다.
    SW_DZ = -SW.get("drop", 0.0) * SW_DX
    co[:, 0] += np.sign(co[:, 0]) * SW_DX * w
    co[:, 2] += SW_DZ * w
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    for sd, sg in (("L", 1), ("R", -1)):
        a = J["arms"][sd]
        a["centers"] = [[c[0] + sg * SW_DX, c[1], c[2] + SW_DZ] for c in a["centers"]]
        fj = J["fingers"][sd]
        for f in fj:
            if f == "palm":
                fj[f]["wrist"][0] += sg * SW_DX
                fj[f]["wrist"][2] += SW_DZ
            else:
                for q in fj[f][:-1]:
                    q[0] += sg * SW_DX
                    q[2] += SW_DZ
    print(f"어깨를 넓힘: 바깥으로 {SW_DX * 100:.1f} cm, 옮긴 꼭짓점 {(w > 0.01).sum()}개 (팔 전체 {rigid.sum()}개)")


# ---------------------------------------------------------------- 단면
def section(p, axis, half=0.006, reach=0.12):
    """p를 지나고 axis에 수직인 얇은 판 안에 있는, p에서 reach 안의 꼭짓점들."""
    axis = axis / np.linalg.norm(axis)
    d = co - p
    t = d @ axis
    perp = d - np.outer(t, axis)
    m = (np.abs(t) < half) & (np.linalg.norm(perp, axis=1) < reach)
    return co[m]


def centered(p, axis, reach=0.12, keep_axis=True):
    """p를 그 자리의 단면의 가운데로 옮긴다. 단면의 둘레의 가운데(최대와 최소의 가운데)를 쓴다."""
    pts = section(p, axis, reach=reach)
    if len(pts) < 8:
        return p
    c = (pts.min(0) + pts.max(0)) / 2
    axis = axis / np.linalg.norm(axis)
    if keep_axis:  # 축 방향의 자리는 그대로 둔다.
        c = c - axis * ((c - p) @ axis)
    return c


def depth_at(z, x=0.0, xw=0.05):
    """높이 z에서 몸의 가운데(x 둘레)의 앞쪽 끝과 뒤쪽 끝의 y."""
    m = (np.abs(co[:, 2] - z) < 0.006) & (np.abs(co[:, 0] - x) < xw)
    ys = co[m, 1]
    return float(ys.min()), float(ys.max())


def spine_point(z, frac):
    """척추의 자리: 몸통의 뒤쪽 끝에서 두께의 frac만큼 앞. 척추뼈의 몸통은 몸의 가운데가 아니라 등 쪽에 있다."""
    yf, yb = depth_at(z)
    return V(0.0, yb - frac * (yb - yf), z)


# ---------------------------------------------------------------- 관절의 자리 (T 자세)
z_sh, z_ap, z_cr = J["torso_tl"]  # 어깨의 꼭대기, 겨드랑이, 가랑이
# 엉덩관절의 가운데: 가랑이보다 키의 4%쯤 위, 가운데에서 키의 4.8%쯤 바깥. (넙다리뼈머리의 자리)
z_hjc = z_cr + RC.get("hip_above_crotch", 0.040) * H
x_hjc = RC.get("hip_half_width", 0.048) * H
# 일곱째 목뼈(목의 뿌리): 어깨의 꼭대기보다 조금 위.
z_c7 = z_sh + 0.008 * H
span = z_c7 - z_hjc
joints = {}
yf_h, yb_h = depth_at(z_hjc, xw=0.03)
joints["hips"] = V(0.0, (yf_h + yb_h) / 2, z_hjc)
# 척추: 허리뼈(L4), 등뼈의 아래(T12), 등뼈의 가운데(T6), 일곱째 목뼈. 허리에서는 두께의 38%, 가슴에서는 28%만큼
# 뒤쪽 끝에서 앞으로 들어간 자리에 척추뼈의 몸통이 있다.
for nm, t, frac in (("spine", 0.13, 0.38), ("chest", 0.42, 0.33), ("upper_chest", 0.68, 0.28), ("neck", 1.0, 0.36)):
    joints[nm] = spine_point(z_hjc + t * span, frac)
# 고리뼈와 뒤통수뼈의 관절: 턱의 아래 끝보다 조금 위, 귓불의 높이. 머리의 두께의 가운데보다 조금 뒤.
z_ao = J["z_head_bot"] + RC.get("ao_above_jaw", 0.065) * H
yf, yb = depth_at(z_ao, xw=0.03)
joints["head"] = V(0.0, yf + 0.58 * (yb - yf), z_ao)
joints["head_end"] = V(0.0, joints["head"][1], H)

arm_bones = {}
for sd, sg in (("L", 1), ("R", -1)):
    a = J["arms"][sd]
    c = np.array(a["centers"])
    el, wr = c[a["elbow"]], c[a["wrist"]]
    tip = c[-1]
    d_arm = (el - c[a["shoulder"]])
    d_arm /= np.linalg.norm(d_arm)
    # 어깨관절(위팔뼈머리의 가운데): 겨드랑이의 주름 위, 팔의 축을 몸 쪽으로 이은 자리.
    x_gh = sg * (RC.get("gh_half_width", 0.111) * H + SW_DX)
    gh = el + d_arm * ((x_gh - el[0]) / d_arm[0])
    gh = centered(gh, V(1, 0, 0), reach=0.09)
    gh[0] = x_gh
    # 복장빗장관절: 목아래 패인 곳의 바로 옆. 가슴의 앞면에서 조금 들어간 자리.
    z_sc = z_sh - 0.012 * H
    yf, yb = depth_at(z_sc, xw=0.04)
    sc = V(sg * 0.012 * H, yf + 0.025, z_sc)
    el = centered(el, d_arm, reach=0.08)
    wr = centered(wr, d_arm, reach=0.06)
    mid = el + 0.5 * (wr - el)
    arm_bones[sd] = dict(sc=sc, gh=gh, el=el, mid=mid, wr=wr, tip=tip)

leg_bones = {}
for sd, sg in (("L", 1), ("R", -1)):
    lg = J["legs"][sd]
    rings = np.array(lg["rings"])  # [x, z, 반폭]
    xi = lambda z: float(np.interp(z, rings[::-1, 1], rings[::-1, 0]))
    hip = V(sg * x_hjc, joints["hips"][1], z_hjc)
    hip = centered(hip, V(0, 0, 1), reach=0.03)
    hip[0], hip[2] = sg * x_hjc, z_hjc
    # 무릎의 굽히는 축은 무릎뼈의 가운데보다 조금 아래, 단면의 가운데보다 조금 뒤에 있다.
    zk = lg["z_knee"] - 0.006 * H
    kn = centered(V(xi(zk), 0, zk), V(0, 0, 1), reach=0.10)
    yf, yb = kn[1] - 0.06, kn[1] + 0.06
    pts = section(kn, V(0, 0, 1), reach=0.10)
    if len(pts):
        yf, yb = pts[:, 1].min(), pts[:, 1].max()
        kn[1] = yf + 0.55 * (yb - yf)
    # 발목관절(목말뼈 위의 관절): 복사뼈의 높이. 단면의 가운데.
    za = RC.get("ankle_height", 0.046) * H
    ft = J["feet"][sd]
    heel, toe = V(*ft["heel"]), V(*ft["toe"])
    an = centered(V(xi(0.06 * H), ft["ankle_y"], za), V(0, 0, 1), reach=0.07)
    an[2] = za
    # 발허리발가락관절(발볼): 발꿈치에서 발끝까지의 72%.
    ball = heel + 0.72 * (toe - heel)
    ball[2] = 0.012 * H
    tp = toe.copy()
    tp[2] = 0.010 * H
    leg_bones[sd] = dict(hip=hip, knee=kn, ankle=an, ball=ball, toe=tp)

# ---------------------------------------------------------------- 뼈의 목록
FWD = Vector((0, -1, 0))
UPV = Vector((0, 0, 1))
BONES = []  # (이름, 머리, 꼬리, 부모, roll을 맞출 Z축 방향, 변형에 쓰는가)
BONES.append(("root", V(0, 0, 0), V(0, -0.15 * H, 0), None, UPV, False))
BONES.append(("hips", joints["hips"], joints["spine"], "root", FWD, True))
BONES.append(("spine", joints["spine"], joints["chest"], "hips", FWD, True))
BONES.append(("chest", joints["chest"], joints["upper_chest"], "spine", FWD, True))
BONES.append(("upper_chest", joints["upper_chest"], joints["neck"], "chest", FWD, True))
BONES.append(("neck", joints["neck"], joints["head"], "upper_chest", FWD, True))
BONES.append(("head", joints["head"], joints["head_end"], "neck", FWD, True))
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
for sd in "LR":
    b = arm_bones[sd]
    BONES += [("shoulder." + sd, b["sc"], b["gh"], "upper_chest", UPV, True),
              ("upper_arm." + sd, b["gh"], b["el"], "shoulder." + sd, FWD, True),
              ("forearm." + sd, b["el"], b["mid"], "upper_arm." + sd, FWD, True),
              ("forearm_twist." + sd, b["mid"], b["wr"], "forearm." + sd, FWD, True)]
    if RC.get("upper_arm_twist"):
        # 위팔의 비틀림 뼈: 위팔뼈의 축 위에서 head(비율)부터 팔꿈치까지. 위팔의 자식이고 축과 roll이 같다.
        # 가중치는 열 확산 대신 위팔의 가중치를 축을 따라 나누어 준다(아래).
        hk = RC["upper_arm_twist"].get("head", 0.4)
        BONES.append(("upper_arm_twist." + sd, b["gh"] + hk * (b["el"] - b["gh"]), b["el"], "upper_arm." + sd, FWD, True))
    fj = J["fingers"][sd]
    palm_n = Vector(fj["palm"]["normal"])
    mcp_mid = V(*fj["middle"][0])
    BONES.append(("hand." + sd, b["wr"], mcp_mid, "forearm_twist." + sd, palm_n, True))
    for f in FINGERS:
        pts = [V(*q) for q in fj[f][:-1]]  # 마지막은 손바닥의 법선
        n = Vector(fj[f][-1])
        parent = "hand." + sd
        for k in range(3):
            nm = f"{f}.0{k + 1}.{sd}"
            BONES.append((nm, pts[k], pts[k + 1], parent, n, True))
            parent = nm
    lb = leg_bones[sd]
    BONES += [("thigh." + sd, lb["hip"], lb["knee"], "hips", FWD, True),
              ("shin." + sd, lb["knee"], lb["ankle"], "thigh." + sd, FWD, True),
              ("foot." + sd, lb["ankle"], lb["ball"], "shin." + sd, UPV, True),
              ("toe." + sd, lb["ball"], lb["toe"], "foot." + sd, UPV, True)]

# 묶은 머리: 관의 끈(묶은 자리)에서 끝까지를 같은 길이의 뼈 몇 개로 나눈다. 머리뼈의 자식이다.
# 흔들림은 motion.py가 동작마다 머리의 움직임에서 진자로 풀어서 넣는다. 가중치는 열 확산 대신 관의 줄기까지의
# 거리로 직접 준다(아래). 열 확산에 맡기면 끝에 가까운 뒷목과 등의 살이 묶은 머리를 따라 움직인다.
PT = []
PT_CFG = RC.get("ponytail")
PT_PART = next((p for p in A.parts_of(cfg, "ponytail") if "tube" in p), None)
if PT_CFG and PT_PART:
    PT_TUBE = np.array(PT_PART["tube"], float)[PT_CFG.get("from", 1):]
    PT_SEG = np.linalg.norm(np.diff(PT_TUBE[:, :3], axis=0), axis=1)
    PT_S = np.r_[0, np.cumsum(PT_SEG)]  # 줄기를 따라 묶은 자리에서 잰 길이
    nb = PT_CFG.get("bones", 3)
    PT_SK = np.linspace(0, PT_S[-1], nb + 1)
    pk = np.stack([np.interp(PT_SK, PT_S, PT_TUBE[:, c]) for c in range(3)], 1)
    parent = "head"
    for k in range(nb):
        nm = f"ponytail.0{k + 1}"
        BONES.append((nm, pk[k], pk[k + 1], parent, FWD, True))
        PT.append(nm)
        parent = nm

# ---------------------------------------------------------------- 뼈대를 바꾼다
old = bpy.data.objects.get("rig")
for m in list(body.modifiers):
    if m.type == "ARMATURE":
        body.modifiers.remove(m)
body.parent = None
if old:
    bpy.data.objects.remove(old)
for g in list(body.vertex_groups):
    body.vertex_groups.remove(g)
arm = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", arm)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for nm, h, t, parent, zdir, deform in BONES:
    eb = arm.edit_bones.new(nm)
    eb.head, eb.tail = Vector(h), Vector(t)
    eb.align_roll(zdir)
    eb.use_deform = deform and nm not in PT and not nm.startswith("upper_arm_twist")  # 묶은 머리와 비틀림 뼈는 열 확산에서 뺀다
    if parent:
        eb.parent = arm.edit_bones[parent]
        eb.use_connect = (arm.edit_bones[parent].tail - Vector(h)).length < 1e-5
bpy.ops.object.mode_set(mode="OBJECT")
print(f"뼈 {len(BONES)}개 (변형에 쓰는 뼈 {sum(b[5] for b in BONES)}개)")

# ---------------------------------------------------------------- 가중치: 열 확산
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
TW = [b[0] for b in BONES if b[0].startswith("upper_arm_twist")]
for nm in PT + TW:
    arm.bones[nm].use_deform = True
    body.vertex_groups.new(name=nm)
names = [g.name for g in body.vertex_groups]
W = np.zeros((len(me.vertices), len(names)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
empty = W.sum(1) < 1e-6
print(f"열 확산으로 가중치를 얻지 못한 꼭짓점: {int(empty.sum())}개")

# 이웃 관계
ed = np.empty(len(me.edges) * 2, np.int32)
me.edges.foreach_get("vertices", ed)
ed = ed.reshape(-1, 2)
from scipy import sparse  # noqa: E402

ADJ = sparse.coo_matrix((np.ones(len(ed) * 2), (np.r_[ed[:, 0], ed[:, 1]], np.r_[ed[:, 1], ed[:, 0]])),
                        shape=(len(co), len(co))).tocsr()
DEG = np.maximum(np.asarray(ADJ.sum(1)).ravel(), 1)
# 가중치가 비어 있는 꼭짓점은 이웃의 가중치로 채운다.
for _ in range(200):
    if not empty.any():
        break
    nb = (ADJ @ W) / DEG[:, None]
    fill = empty & (nb.sum(1) > 1e-6)
    W[fill] = nb[fill]
    empty &= ~fill

# 머리: 두개골과 얼굴은 한 덩어리로 머리뼈를 따라간다. 열 확산에 맡기면 턱과 귀 아래가 목뼈와 섞여서,
# 고개를 돌리면 얼굴과 수염(따로 얹은 껍질)이 갈라진다. 턱의 아래 끝에서 고리뼈의 높이까지 목으로 넘어간다.
hi, ni = names.index("head"), names.index("neck")
z_jaw = J["z_head_bot"]
in_head = (np.abs(co[:, 0]) < 0.075 * H)
kh = np.clip((co[:, 2] - (z_jaw - 0.012 * H)) / (0.035 * H), 0, 1)
kh = kh * kh * (3 - 2 * kh) * in_head
# 머리카락과 수염, 묶은 머리는 머리뼈를 따라간다. 목이나 등뼈에 묶이면 고개를 돌릴 때 묶은 머리가 늘어난다.
if "hair" in me.attributes:
    hair = np.empty(len(me.vertices))
    me.attributes["hair"].data.foreach_get("value", hair)
    kh = np.maximum(kh, np.clip((hair - 0.3) / 0.4, 0, 1))
# 목의 앞쪽(수염 밑의 살)은 수염보다 먼저 움직이지 않도록 머리 쪽에 더 싣는다.
W *= (1 - kh)[:, None]
W[:, hi] += kh

# 묶은 머리: 관의 줄기에 가까운 머리카락의 꼭짓점을 줄기의 길이(s)를 따라 뼈에 나눈다. 뼈의 가운데 사이에서는
# 곧게 섞어서 묶은 머리가 마디 없이 휘게 한다. 묶은 자리에서 root_blend만큼은 머리뼈와 섞는다.
if PT:
    a_, d_ = PT_TUBE[:-1, :3], np.diff(PT_TUBE[:, :3], axis=0)
    tt = np.clip(np.einsum("nkc,kc->nk", co[:, None, :] - a_[None], d_) / (d_ ** 2).sum(1), 0, 1)
    dist = np.linalg.norm(co[:, None, :] - (a_[None] + tt[..., None] * d_[None]), axis=2)
    j = dist.argmin(1)
    ar = np.arange(len(co))
    tj, dmin = tt[ar, j], dist[ar, j]
    s_v = PT_S[j] + tj * PT_SEG[j]
    r_t = PT_TUBE[:, 3:5].max(1)
    r_v = r_t[j] * (1 - tj) + r_t[j + 1] * tj
    hair_k = np.clip((hair - 0.3) / 0.4, 0, 1) if "hair" in me.attributes else np.ones(len(co))
    mem = np.clip((r_v * 1.3 + 0.004 - dmin) / 0.004, 0, 1) * hair_k
    rb = np.clip(s_v / PT_CFG.get("root_blend", 0.015), 0, 1)
    w_t = rb * rb * (3 - 2 * rb) * mem
    cen = (PT_SK[:-1] + PT_SK[1:]) / 2
    pix = [names.index(nm) for nm in PT]
    W *= (1 - w_t)[:, None]
    for k, ix in enumerate(pix):
        W[:, ix] += w_t * np.interp(s_v, cen, np.eye(len(PT))[k])
    print(f"묶은 머리: 뼈 {len(PT)}개, 가중치를 받은 꼭짓점 {int((w_t > 0.01).sum())}개")

# 겨드랑이 아래의 옆구리: 열 확산은 팔과 빗장뼈의 가중치를 갈비뼈의 옆면까지 번지게 한다. 갈비뼈를 덮는 살은
# 팔을 따라가지 않으므로, 겨드랑이에서 키의 5%만큼 아래까지 그 몫을 줄여서 몸통의 뼈에 돌려준다.
# 줄이지 않으면 팔을 내릴 때 옆구리가 팔에 끌려서 가슴의 아래 높이에 들쭉날쭉한 흠이 생긴다.
torso_ix = [names.index(n) for n in ("chest", "upper_chest", "spine") if n in names]
for sd, sg in (("L", 1), ("R", -1)):
    aix = [names.index(n) for n in names if n.endswith("." + sd) and n.split(".")[0] in
           ("shoulder", "upper_arm", "forearm", "forearm_twist", "hand")]
    x_root = abs(arm_bones[sd]["gh"][0]) + 0.02 * H
    t = np.clip((co[:, 2] - (z_ap - RC.get("armpit_falloff", 0.05) * H)) / (RC.get("armpit_falloff", 0.05) * H), 0, 1)
    keep = t * t * (3 - 2 * t)
    m = (co[:, 0] * sg > 0) & (np.abs(co[:, 0]) < x_root) & (co[:, 2] < z_ap)
    moved = W[m][:, aix].sum(1) * (1 - keep[m])
    W[np.ix_(m, aix)] *= keep[m][:, None]
    tw = W[m][:, torso_ix]
    share = np.where(tw.sum(1, keepdims=True) > 1e-6, tw / np.maximum(tw.sum(1, keepdims=True), 1e-9),
                     np.eye(len(torso_ix))[0][None])
    W[np.ix_(m, torso_ix)] += share * moved[:, None]

# 가슴과 어깨의 가중치를 고르게 다듬는다. 열 확산은 꼭짓점에서 뼈가 보이는지를 따지므로, 대흉근 아래의 골처럼
# 오목한 곳에서는 팔의 가중치가 꼭짓점마다 들쭉날쭉하다. 팔을 내리면(A 자세) 그 차이가 골을 따라 톱니로 드러난다.
# 이웃의 평균으로 여러 번 다듬는다. 뼈마다의 합은 1로 남는다.
if RC.get("pec_release", 0):
    # 대흉근의 안쪽(복장뼈 쪽)은 팔을 따라가지 않는다. 팔과 빗장뼈의 몫을 가슴의 앞쪽 안쪽에서 줄여서 몸통의 뼈에
    # 돌려준다. 줄이지 않으면 팔을 내릴 때 대흉근이 통째로 내려와서 아래쪽 경계가 배 위로 접힌다.
    for sd, sg in (("L", 1), ("R", -1)):
        aix = [names.index(n) for n in names if n.endswith("." + sd) and n.split(".")[0] in
               ("shoulder", "upper_arm", "forearm", "forearm_twist", "hand")]
        xg = abs(arm_bones[sd]["gh"][0])
        s = np.abs(co[:, 0]) / xg
        lo, hi = RC.get("pec_release_span", [0.45, 0.95])
        keep = np.clip((s - lo) / (hi - lo), 0, 1)
        keep = keep * keep * (3 - 2 * keep)
        zc = (z_ap - 0.12 * H, z_sh + 0.02 * H)
        soft = RC.get("pec_release_soft", 0)
        if soft:
            # 구역의 앞뒤와 위아래 경계를 soft(m)의 폭으로 흐리게 한다. 범위를 위팔뼈 머리보다 바깥까지 넓히면 끊긴
            # 경계가 삼각근의 앞쪽 윗면을 지나며 가중치의 단을 만들어서, 서 있기에서도 그 줄을 따라 면이 접혔다.
            # (삼각근에서 줄이기를 거두는 것도 시험했지만, 가중치가 더 급하게 바뀌어서 접힌 면이 늘었다.)
            sm = lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))
            gate = sm((arm_bones[sd]["gh"][1] - co[:, 1]) / soft + 0.5) \
                * sm((co[:, 2] - zc[0]) / soft + 0.5) * sm((zc[1] - co[:, 2]) / soft + 0.5)
            m = (co[:, 0] * sg > 0) & (gate > 0)
            k = 1 - RC["pec_release"] * (1 - keep[m]) * gate[m]
        else:
            inz = (co[:, 2] > zc[0]) & (co[:, 2] < zc[1])
            front_ = co[:, 1] < arm_bones[sd]["gh"][1]
            m = (co[:, 0] * sg > 0) & inz & front_
            k = 1 - RC["pec_release"] * (1 - keep[m])
        moved = W[m][:, aix].sum(1) * (1 - k)
        W[np.ix_(m, aix)] *= k[:, None]
        tw = W[m][:, torso_ix]
        share = np.where(tw.sum(1, keepdims=True) > 1e-6, tw / np.maximum(tw.sum(1, keepdims=True), 1e-9),
                         np.eye(len(torso_ix))[0][None])
        W[np.ix_(m, torso_ix)] += share * moved[:, None]

if RC.get("torso_weight_smooth", 0):
    xr = max(abs(arm_bones[sd]["gh"][0]) for sd in "LR")
    zone = np.clip((z_sh + 0.03 * H - co[:, 2]) / (0.02 * H), 0, 1) \
        * np.clip((co[:, 2] - (z_ap - 0.14 * H)) / (0.03 * H), 0, 1) \
        * np.clip((xr - np.abs(co[:, 0])) / (0.02 * H), 0, 1)
    a = 0.5 * zone[:, None]
    for _ in range(int(RC["torso_weight_smooth"])):
        W = W * (1 - a) + ((ADJ @ W) / DEG[:, None]) * a

# 복장뼈의 위 끝과 목의 앞 (Claude가 정한 결정). 열 확산과 위의 다듬기를 거치면 목의 오목한 곳(복장뼈의 위 끝)과
# 그 아래의 앞가슴이 가슴 가운데의 뼈(chest)를 60~90% 따라갔다. 복장뼈의 위 끝은 위쪽 갈비뼈에 붙어 있어서 위
# 가슴의 뼈(upper_chest)와 함께 움직여야 한다. 걷기와 뛰기에서 등뼈가 굽으면 이 살이 아래로 끌려 내려가서, 목의
# 오목한 곳에서 일곱째 목뼈까지가 서 있기의 12.1 cm에서 걷기 13.7, 뛰기 14.5 cm로 늘어나 목이 길어 보였다.
# 목의 앞쪽에서 chest와 spine의 몫을, 목의 오목한 곳보다 아래는 upper_chest로, 위(목의 앞)는 목뼈로 옮긴다.
ST = RC.get("sternum")
if ST:
    sm = lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))
    z_notch = z_sh - 0.012 * H + ST.get("notch_above_sc", 0.009) * H
    zg = np.arange(co[:, 2].min(), co[:, 2].max(), 0.005)
    yc = np.array([np.mean(depth_at(z, xw=0.04)) if ((np.abs(co[:, 2] - z) < 0.006) & (np.abs(co[:, 0]) < 0.04)).any()
                   else np.nan for z in zg])
    ok = ~np.isnan(yc)
    y_mid = np.interp(co[:, 2], zg[ok], yc[ok])  # 그 높이에서 몸의 앞뒤 두께의 가운데
    xs, ys = ST.get("x_half", 0.045) * H, ST.get("soft", 0.015) * H
    lat = sm((xs - np.abs(co[:, 0])) / ys + 0.5)
    front = sm((y_mid - co[:, 1]) / ys + 0.5)
    lo, fade = ST.get("below", 0.06) * H, ST.get("fade", 0.03) * H
    up = sm((co[:, 2] - (z_notch - lo)) / fade)
    top = sm((J["z_head_bot"] + 0.02 * H - co[:, 2]) / (0.02 * H))  # 턱 밑부터는 머리의 규칙이 맡는다
    to_neck = sm((co[:, 2] - (z_notch + ST.get("neck_from", -0.005) * H)) / (ST.get("neck_fade", 0.02) * H))
    k = ST.get("share", 1.0) * lat * front * up * top
    src = [names.index(n) for n in ("chest", "spine") if n in names]
    moved = W[:, src].sum(1) * k
    W[:, src] *= (1 - k)[:, None]
    W[:, names.index("upper_chest")] += moved * (1 - to_neck)
    W[:, names.index("neck")] += moved * to_neck
    print(f"복장뼈의 위 끝과 목의 앞: 꼭짓점 {int((moved > 0.01).sum())}개에서 가슴 가운데의 몫을 위 가슴과 목으로 옮김 "
          f"(목의 오목한 곳 {z_notch:.3f} m)")

# 위팔의 비틀림을 나눈다 (Claude가 정한 결정). 모션 캡처의 위팔뼈는 쉬는 자세보다 자기 축 둘레로 크게 비틀린다
# (뛰기에서 42~59도, 서 있기의 왼팔도 19~28도). 위팔의 뼈 하나가 비틀림을 모두 받으면, 위팔을 따라가는 어깨와
# 겨드랑이, 대흉근의 바깥쪽 살이 축 둘레로 함께 돌아서 몸통의 살과 만나는 곳이 구겨진다. 위팔의 가중치를 위팔뼈의
# 축을 따라 위팔(어깨 쪽)과 비틀림 뼈(팔꿈치 쪽)에 나눈다. motion.py가 비틀림의 대부분을 비틀림 뼈에 싣는다.
if TW:
    UT = RC["upper_arm_twist"]
    for sd in "LR":
        ui, ti = names.index("upper_arm." + sd), names.index("upper_arm_twist." + sd)
        g_, e_ = np.array(arm_bones[sd]["gh"]), np.array(arm_bones[sd]["el"])
        t = ((co - g_) @ (e_ - g_)) / ((e_ - g_) @ (e_ - g_))
        s_ = np.clip((t - UT.get("from", 0.15)) / (UT.get("to", 0.8) - UT.get("from", 0.15)), 0, 1)
        s_ = s_ * s_ * (3 - 2 * s_)
        W[:, ti] = W[:, ui] * s_
        W[:, ui] *= 1 - s_
    print(f"위팔의 비틀림 뼈: 위팔뼈 축의 {UT.get('from', 0.15)}~{UT.get('to', 0.8)}에서 가중치를 넘김")

# 손가락이 서로 닿는 곳에서 옆 손가락의 뼈가 섞이지 않게, 손가락의 가중치는 가장 큰 손가락 하나로 모은다.
for sd in "LR":
    fidx = {f: [names.index(f"{f}.0{k}.{sd}") for k in (1, 2, 3)] for f in FINGERS}
    tot = np.stack([W[:, ix].sum(1) for ix in fidx.values()], 1)
    best = tot.argmax(1)
    for j, (f, ix) in enumerate(fidx.items()):
        lose = (best != j) & (tot.sum(1) > 0.05)
        moved = W[lose][:, ix].sum(1)
        W[np.ix_(lose, ix)] = 0
        W[lose, names.index("hand." + sd)] += moved

# 한 꼭짓점에 영향을 주는 뼈는 4개까지. (게임 엔진의 흔한 한도)
MAXI = RC.get("max_influences", 4)
order = np.argsort(-W, axis=1)
cut = np.zeros_like(W, bool)
np.put_along_axis(cut, order[:, MAXI:], True, axis=1)
W[cut] = 0
W[W < 0.01] = 0
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
for g in body.vertex_groups:
    g.remove(list(range(len(co))))
for j, nm in enumerate(names):
    g = body.vertex_groups[nm]
    nz = np.nonzero(W[:, j])[0]
    for i in nz:
        g.add([int(i)], float(W[i, j]), "REPLACE")

# ---------------------------------------------------------------- T 자세의 기록
bpy.context.view_layer.update()
tpose = {b.name: [list(r) for r in b.matrix_local] for b in arm.bones}
rig["t_pose"] = json.dumps(tpose)
rig["height"] = H


# ---------------------------------------------------------------- A 자세를 쉬는 자세로
def rotate_world(pb, axis, deg, pivot=None):
    """포즈 뼈를 세계의 축으로 돌린다. pivot을 주지 않으면 뼈의 머리를 축으로 삼는다."""
    bpy.context.view_layer.update()
    m = pb.matrix.copy()
    loc = Vector(pivot) if pivot is not None else m.to_translation()
    pb.matrix = Matrix.Translation(loc) @ Matrix.Rotation(math.radians(deg), 4, axis) @ Matrix.Translation(-loc) @ m
    bpy.context.view_layer.update()


rest = RC.get("rest", "T")
if rest == "A":
    total = RC.get("arm_drop", 45.0)       # 팔을 내리는 각도 (T 자세의 수평에서)
    clav = RC.get("clavicle_share", 0.2)   # 그중 빗장뼈가 맡는 몫. 어깨 리듬에서 어깨뼈와 빗장뼈의 몫.
    for sd, sg in (("L", 1), ("R", -1)):
        rotate_world(rig.pose.bones["shoulder." + sd], "Y", sg * total * clav)
        rotate_world(rig.pose.bones["upper_arm." + sd], "Y", sg * total * (1 - clav))
    # 굽힌 모양을 부피를 지키는 변형으로 구워서 새 쉬는 자세의 모양으로 삼는다.
    mod = body.modifiers["Armature"] if "Armature" in body.modifiers else body.modifiers[0]
    mod.use_deform_preserve_volume = not os.environ.get("RIG_LBS")
    # 어깨와 겨드랑이 둘레만 고르게 다듬는다. (corrective smooth: 원래 모양의 잔굴곡은 지키고 찌그러짐만 편다)
    sh = np.zeros(len(co))
    for sd in "LR":
        g = arm_bones[sd]["gh"]
        sh = np.maximum(sh, np.clip(1.4 * (1 - np.linalg.norm(co - g, axis=1) / (0.09 * H)), 0, 1))
    vg = body.vertex_groups.new(name="_shoulder_smooth")
    for i in np.nonzero(sh > 0.01)[0]:
        vg.add([int(i)], float(min(1.0, sh[i])), "REPLACE")
    cs = body.modifiers.new("cs", "CORRECTIVE_SMOOTH")
    cs.show_viewport = cs.show_render = not os.environ.get("RIG_NO_CS")
    cs.vertex_group = "_shoulder_smooth"
    cs.iterations = RC.get("shoulder_smooth_iterations", 12)
    cs.rest_source = "ORCO"
    cs.smooth_type = "LENGTH_WEIGHTED"
    dg = bpy.context.evaluated_depsgraph_get()
    newme = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
    nco = np.empty(len(newme.vertices) * 3)
    newme.vertices.foreach_get("co", nco)
    DR = RC.get("deltoid_relax")
    if DR:
        # 삼각근을 늦춘다. T 자세에서는 팔을 90도 벌리느라 삼각근이 줄어들어 어깨 끝에 뭉쳐 있다. 팔을 내리면
        # 삼각근은 늘어나며 납작해지는데, 뼈대로 팔을 돌리기만 하면 뭉친 두께가 그대로 남아서 어깨가 공처럼
        # 바깥으로 튀어나온다. A 자세의 앞모습 사진과 견주면 어깨 끝에서 위팔의 위쪽 3분의 1까지 바깥쪽이
        # 1.2~2.3 cm 더 나왔다. 위팔의 축에서 잰 바깥쪽(팔의 축과 위를 잇는 평면에서 몸의 바깥 위쪽) 면을
        # 축 쪽으로 당겨서 납작하게 한다. 당기는 양은 축을 따라 어깨 끝에서 가장 크고, 위팔의 위쪽 3분의 1을
        # 지나며 줄어든다(삼각근은 위팔의 가운데에 붙는다). (Claude가 정한 결정)
        bpy.context.view_layer.update()
        P = np.array(nco).reshape(-1, 3)
        D0 = DR.get("depth", 0.02)
        tk = DR.get("axis_knots", [-0.10, 0.0, 0.07, 0.12])  # 위팔뼈 머리에서 위팔의 축을 따라 잰 거리 (m)
        tv = DR.get("axis_values", [0.0, 1.0, 1.0, 0.0])
        bmax = DR.get("around_deg", 75)
        DISP = np.zeros_like(P)
        for sd in "LR":
            pb = rig.pose.bones["upper_arm." + sd]
            g = np.array(rig.matrix_world @ pb.head)
            a = np.array(rig.matrix_world @ pb.tail) - g
            a /= np.linalg.norm(a)
            u = np.array([0.0, 0.0, 1.0]) - a[2] * a
            u /= np.linalg.norm(u)
            nrm = np.cross(a, u)
            d = P - g
            t = d @ a
            rp = d - np.outer(t, a)
            rl = np.linalg.norm(rp, axis=1)
            beta = np.degrees(np.arctan2(rp @ nrm, rp @ u))
            w_b = np.cos(np.clip(beta / bmax, -1, 1) * np.pi / 2) ** 2
            prof = np.interp(t, tk, tv, left=0.0, right=0.0)
            prof = prof * prof * (3 - 2 * prof)
            w_r = np.clip((0.11 - rl) / 0.03, 0, 1)
            amt = D0 * prof * w_b * w_r
            DISP -= rp / np.maximum(rl, 1e-6)[:, None] * amt[:, None]
        # 옮기는 양을 메시의 이웃끼리 고르게 퍼뜨린다. 그대로 옮기면 원래 면의 작은 굴곡이 커져서 잔주름이 생긴다.
        import scipy.sparse as sp
        ev = np.empty(len(me.edges) * 2, np.int64)
        me.edges.foreach_get("vertices", ev)
        ev = ev.reshape(-1, 2)
        nv = len(P)
        Adj = sp.coo_matrix((np.ones(len(ev) * 2), (np.r_[ev[:, 0], ev[:, 1]], np.r_[ev[:, 1], ev[:, 0]])), shape=(nv, nv)).tocsr()
        deg = np.asarray(Adj.sum(1)).ravel()
        for _ in range(DR.get("smooth_iterations", 12)):
            DISP = 0.5 * DISP + 0.5 * (Adj @ DISP) / np.maximum(deg, 1)[:, None]
        P = P + DISP
        mv = np.linalg.norm(DISP, axis=1)
        # 납작하게 하면 면이 좁아져서 원래 면의 작은 굴곡이 접힌다. 옮긴 자리만 면을 다듬는다.
        ws = np.clip(mv / DR.get("smooth_full_mm", 4.0) * 1000, 0, 1)[:, None] * 0.5
        for _ in range(DR.get("surface_smooth", 8)):
            P = P + ws * ((Adj @ P) / np.maximum(deg, 1)[:, None] - P)
        print(f"삼각근을 늦춤: 꼭짓점 {(mv > 0.001).sum()}개, 가장 많이 옮긴 거리 {mv.max() * 1000:.1f} mm")
        nco = P.ravel()
    me.vertices.foreach_set("co", nco)
    me.update()
    bpy.data.meshes.remove(newme)
    body.modifiers.remove(cs)
    body.vertex_groups.remove(vg)
    mod.use_deform_preserve_volume = False
    # 뼈대의 쉬는 자세를 지금의 자세로 바꾼다.
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"쉬는 자세를 A 자세로 바꿈: 팔을 {total}도 내림 (빗장뼈 {total * clav:.0f}도, 위팔 {total * (1 - clav):.0f}도)")
rig["rest"] = rest
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"


# ---------------------------------------------------------------- 눈 깜빡임 (모양 키)
def add_blink(BL):
    """눈을 감은 모양을 모양 키("blink")로 넣는다.

    눈은 따로 된 눈알이 아니라 얼굴의 겉면에 사진의 색으로 그려져 있다. 감은 모양은 윗눈꺼풀의 살(눈꺼풀의
    주름에서 속눈썹까지)을 아래로 늘여서 눈의 틈을 덮고, 틈은 두 눈꺼풀이 만나는 선으로 접는 것이다. 아랫눈꺼풀도
    조금 올라온다. 움직인 꼭짓점은 원래 겉면의 깊이에 놓아서 눈꺼풀이 얼굴 속으로 들어가지 않게 한다.
    눈 둘레의 면은 3.8 mm쯤이라 눈의 틈(높이 7 mm)에 두 줄밖에 걸치지 않으므로, 먼저 그 둘레만 잘게 나눈다.
    눈의 자리와 크기는 Claude가 앞모습 사진에 격자를 그려서 잰 값이다(설정의 rig.blink).
    """
    import bmesh
    from scipy.interpolate import griddata

    a, hu, hl = BL["half_width"], BL["upper"], BL["lower"]
    top, bot_, meet = BL.get("lid_top", 0.0095), BL.get("lid_bottom", 0.004), BL.get("meet", 0.3)
    eyes = [np.array(e, float) for e in BL["eyes"]]

    def near(p, pad):
        return p[1] < BL.get("y_max", -0.08) and any(
            abs(p[0] - e[0]) < a + pad and e[1] - hl - bot_ - pad < p[2] < e[1] + top + pad for e in eyes)

    bm = bmesh.new()
    bm.from_mesh(me)
    faces = [f for f in bm.faces if any(near(v.co, 0.004) for v in f.verts)]
    edges = list({e for f in faces for e in f.edges})
    n0 = len(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=BL.get("cuts", 2), use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me)
    bm.free()
    me.update()
    V0 = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V0)
    V0 = V0.reshape(-1, 3)
    V1 = V0.copy()
    for e in eyes:
        reg = (np.abs(V0[:, 0] - e[0]) < a + 0.006) & (V0[:, 2] > e[1] - hl - bot_ - 0.006) \
            & (V0[:, 2] < e[1] + top + 0.006) & (V0[:, 1] < BL.get("y_max", -0.08))
        x, z = V0[reg, 0], V0[reg, 2]
        prof = np.sqrt(np.clip(1 - ((x - e[0]) / a) ** 2, 0, 1))
        zu, zl = e[1] + hu * prof, e[1] - hl * prof
        zm = zl + meet * (zu - zl)
        zt, zb = e[1] + top, e[1] - hl - bot_
        zn = z.copy()
        m = (z >= zl) & (z <= zu)  # 눈의 틈: 만나는 선으로 접는다
        zn[m] = zm[m] - 0.0003 * (zu[m] - z[m]) / np.maximum(zu[m] - zl[m], 1e-6)
        m = (z > zu) & (z < zt)  # 윗눈꺼풀의 살: 아래로 늘인다
        zn[m] = zm[m] + (z[m] - zu[m]) / (zt - zu[m]) * (zt - zm[m])
        m = (z > zb) & (z < zl)  # 아랫눈꺼풀의 살: 조금 올린다
        zn[m] = zb + (z[m] - zb) / (zl[m] - zb) * (zm[m] - zb)
        # 깊이: 옮긴 자리에서의 원래 겉면의 깊이. 감은 눈꺼풀은 눈알 위에 얹히므로 조금 앞으로 낸다.
        y_new = griddata(np.stack([x, z], 1), V0[reg, 1], np.stack([x, zn], 1), method="linear")
        y_new = np.where(np.isnan(y_new), V0[reg, 1], y_new)
        moved = np.clip(np.abs(zn - z) / 0.002, 0, 1)
        V1[reg, 1] = y_new - BL.get("lid_lift", 0.0008) * moved
        V1[reg, 2] = zn
    body.shape_key_add(name="Basis", from_mix=False)
    kb = body.shape_key_add(name="blink", from_mix=False)
    kb.data.foreach_set("co", V1.ravel())
    me.update()
    print(f"눈 깜빡임: 눈 둘레를 나눔 (꼭짓점 {n0} → {len(me.vertices)}), 움직이는 꼭짓점 "
          f"{int((np.linalg.norm(V1 - V0, axis=1) > 1e-5).sum())}개")


if RC.get("blink"):
    add_blink(RC["blink"])
bpy.ops.wm.save_as_mainfile(filepath=blend)
info["rig"] = dict(bones=len(BONES), deform=sum(b[5] for b in BONES), rest=rest,
                   joints={k: [round(float(x), 4) for x in v] for k, v in joints.items()})
json.dump(info, open(os.path.join(OUT, "analysis.json"), "w"), indent=1)
