"""앉은 튜닉의 뒷자락: 의자 위에 깔리는 모양을 모양 키 두 개(lap.L, lap.R)로 만든다. (#47)

실행: python3 pipeline/humanoid/lap.py <옷 입은.blend> <앉기의 동작이 든.blend> <출력.npz>

튜닉의 치마는 걷기와 뛰기에 맞춘 가중치라서, 앉으면 뒷자락이 의자를 6 cm쯤 뚫고 내려가 의자 밑으로 보인다. 가중치를 바꾸면
사용자가 판정한 걷기와 뛰기가 달라지므로, 앉은 자세에서만 켜는 모양을 따로 더한다. 앞자락은 넓적다리를 따라 그 위에 얹히므로
그대로 둔다.

1. 앉은 자세(sit의 첫 프레임)에서, 앉는 면보다 낮은 뒷자락을 면의 높이로 올린다.
2. 그 자리를 원래의 가중치로 거꾸로 돌려서, 쉬는 자세에 더할 어긋남(delta)으로 바꾼다. 왼쪽과 오른쪽을 나눠 두 다리를
   따로 들 때(침대에 오를 때)에도 쓴다.
출력: rest(튜닉의 쉬는 자세의 꼭짓점), dL, dR(어긋남), nL, nR(법선의 어긋남). glb_lap.py가 게임용 모델의 튜닉에 옮긴다.
"""
import json
import os
import sys

import bpy
import numpy as np

src, use, out = sys.argv[1:4]
C = dict(belt_z=1.005, ramp=0.10, seat_gap=-0.004, mid=0.05)
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]; ad = rig.animation_data
with bpy.data.libraries.load(use) as (h, t):
    t.actions = ["sit"]
for tr in ad.nla_tracks:
    tr.mute = True
act = t.actions[0]; ad.action = act; ad.action_slot = act.slots[0]; sc.frame_set(1); bpy.context.view_layer.update()
names = [b.name for b in rig.data.bones]; ix = {n: i for i, n in enumerate(names)}
D = np.array([np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()) for n in names])
seat = json.load(open(os.path.join(os.path.dirname(use), "furniture-motion.json")))["seat"]


def mesh(o):
    m = o.data; m.calc_loop_triangles()
    v = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
    M = np.array(o.matrix_world); v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty(len(m.loop_triangles) * 3, np.int64); m.loop_triangles.foreach_get("vertices", f)
    W = np.zeros((len(v), len(names)), np.float32); gm = {g.index: ix[g.name] for g in o.vertex_groups if g.name in ix}
    for x in m.vertices:
        for g in x.groups:
            if g.group in gm: W[x.index, gm[g.group]] += g.weight
    W /= W.sum(1, keepdims=True) + 1e-9
    return v, f.reshape(-1, 3), W


def blend(W):
    return np.einsum("vb,bij->vij", W, D)


def apply(M, v):
    return np.einsum("vij,vj->vi", M[:, :3, :3], v) + M[:, :3, 3]


def normals(v, f):
    n = np.zeros_like(v); c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for k in range(3): np.add.at(n, f[:, k], c)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


sst = lambda a: (lambda t: t * t * (3 - 2 * t))(np.clip(a, 0, 1))
v, f, W = mesh(bpy.data.objects["tunic"]); M0 = blend(W)
p_old = apply(M0, v); n_rest = normals(v, f); n_old = normals(p_old, f)
below = sst((C["belt_z"] - v[:, 2]) / C["ramp"])                                     # 허리띠 아래로 갈수록 1
arm = W[:, [ix[n] for n in names if n.split(".")[0] in ("forearm", "hand", "forearm_twist", "upper_arm", "upper_arm_twist", "shoulder")]].sum(1) > 0.2
below[arm] = 0
left = sst((v[:, 0] + C["mid"]) / (2 * C["mid"]))
seatz = seat["height"]; sy = seat["center"][1]
p = p_old.copy()
# 앉는 면 위(앞 가장자리에서 4 cm에 걸쳐 풀린다)의 천은 면보다 낮아지지 않는다. 가장자리 앞의 천은 그대로 드리워진다
on = sst((p[:, 1] - (sy - 0.16 - 0.02)) / 0.04)
low = np.maximum(seatz + C["seat_gap"] - p[:, 2], 0) * on * below
p[:, 2] += low
print(f"앉은 튜닉: 앉는 면 위로 올린 꼭짓점 {int((low > 1e-4).sum())}, 가장 큰 옮김 {100 * low.max():.1f} cm")
n_new = normals(p, f)
Mi = np.linalg.inv(M0[:, :3, :3])
delta = np.einsum("vij,vj->vi", Mi, p - p_old)
dn = np.einsum("vji,vj->vi", M0[:, :3, :3], n_new); dn /= np.linalg.norm(dn, axis=1, keepdims=True) + 1e-9
dn0 = np.einsum("vji,vj->vi", M0[:, :3, :3], n_old); dn0 /= np.linalg.norm(dn0, axis=1, keepdims=True) + 1e-9
nd = (dn - dn0) * (below > 0.02)[:, None]
np.savez_compressed(out, rest=v.astype(np.float32), dL=(delta * left[:, None]).astype(np.float32), dR=(delta * (1 - left)[:, None]).astype(np.float32),
                    nL=(nd * left[:, None]).astype(np.float32), nR=(nd * (1 - left)[:, None]).astype(np.float32))
print("가장 큰 어긋남(쉬는 자세, cm)", round(100 * float(np.linalg.norm(delta, axis=1).max()), 1))
if len(sys.argv) > 4:                                          # 확인용: 모양 키를 넣은 blend
    o = bpy.data.objects["tunic"]; o.shape_key_add(name="Basis"); Mw = np.linalg.inv(np.array(o.matrix_world)[:3, :3])
    for nm, d in (("lap.L", delta * left[:, None]), ("lap.R", delta * (1 - left)[:, None])):
        kb = o.shape_key_add(name=nm); co = np.array([x.co for x in o.data.vertices]) + d @ Mw.T; kb.data.foreach_set("co", co.ravel()); kb.value = 0
    ad.action = None
    bpy.ops.wm.save_as_mainfile(filepath=sys.argv[4])
