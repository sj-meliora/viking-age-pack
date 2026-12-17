"""선형 스키닝이 만든 구겨짐을 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/deform_eval.py <모델.blend> [동작 이름들, 쉼표로] [결과.json]

면마다 두 법선을 견준다.
- 실제로 굽힌 뒤의 법선
- 쉬는 자세의 법선을, 그 면의 가중치로 뼈의 회전을 섞어서 돌린 것 (가중치가 고르게 바뀌면 둘이 거의 같다)
차이가 35도보다 큰 면은 이웃 꼭짓점의 가중치가 급하게 바뀌어서 접히거나 뒤집힌 면이다. 동작마다 2프레임 간격으로
그런 면의 넓이(cm², 쉬는 자세에서 잰 넓이)를 부위별로 더한다. 부위는 어깨(위팔뼈 머리에서 14 cm 안), 엉덩이
(넓적다리뼈 머리에서 14 cm 안), 그 밖(대부분 무릎과 팔꿈치의 안쪽 주름으로, 굽히면 실제로 접히는 곳)이다.
값이 작을수록 좋지만, 그림으로 확인해야 한다. 접힌 면이 겨드랑이 안쪽으로 옮겨 가면 값은 커져도 덜 보인다.
그래서 어깨 둘레 가운데 겨드랑이의 안쪽(몸통과 팔 사이, armpit_inner)을 따로도 센다.

환경 변수 BYBONE=<프레임,...>을 주면 그 프레임의 접힌 넓이를 가장 크게 묶인 뼈(와 두 번째 뼈)별로 나누어 보이고,
REGION=shoulder를 함께 주면 어깨 둘레만 센다.
"""
import json
import os
import sys
from collections import Counter

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
blend = argv[0]
acts = argv[1].split(",") if len(argv) > 1 else ["idle", "walk", "run"]
STEP = 2
LIMIT = 35.0  # 도
BYBONE = [int(x) for x in os.environ["BYBONE"].split(",")] if os.environ.get("BYBONE") else []

bpy.ops.wm.open_mainfile(filepath=blend)
rig = bpy.data.objects["rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig)
me = body.data
names = [g.name for g in body.vertex_groups]
W = np.zeros((len(me.vertices), len(names)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
me.calc_loop_triangles()
TRI = np.array([t.vertices[:] for t in me.loop_triangles])
FW = W[TRI].mean(1)
ad = rig.animation_data
for t in ad.nla_tracks:
    t.mute = True


def deformed():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    m = ev.to_mesh()
    c = np.empty(len(m.vertices) * 3)
    m.vertices.foreach_get("co", c)
    ev.to_mesh_clear()
    return c.reshape(-1, 3)


def normals(c):
    n = np.cross(c[TRI[:, 1]] - c[TRI[:, 0]], c[TRI[:, 2]] - c[TRI[:, 0]])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-12)[:, None], a / 2


ad.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
bpy.context.view_layer.update()
c0 = deformed()
n0, a0 = normals(c0)
cen = c0[TRI].mean(1)
near = {"shoulder": np.zeros(len(TRI), bool), "hip": np.zeros(len(TRI), bool)}
for sd in "LR":
    near["shoulder"] |= np.linalg.norm(cen - np.array(rig.data.bones["upper_arm." + sd].head_local), axis=1) < 0.14
    near["hip"] |= np.linalg.norm(cen - np.array(rig.data.bones["thigh." + sd].head_local), axis=1) < 0.14
other = ~near["shoulder"] & ~near["hip"]
# 어깨 둘레 가운데 겨드랑이의 안쪽: 몸통과 팔 사이(위팔뼈 머리보다 안쪽 8 cm 안, 위팔뼈 머리보다 아래). 팔이 옆구리를
# 덮어서 대부분의 방향에서 보이지 않는다. 어깨 둘레의 값에 들어 있고, 따로도 센다.
inner = np.zeros(len(TRI), bool)
for sd in "LR":
    gh = np.array(rig.data.bones["upper_arm." + sd].head_local)
    inner |= near["shoulder"] & (np.sign(cen[:, 0]) == np.sign(gh[0])) & (np.abs(cen[:, 0]) < abs(gh[0])) \
        & (np.abs(cen[:, 0]) > abs(gh[0]) - 0.08) & (cen[:, 2] < gh[2])
near["armpit_inner"] = inner

res = {}
for an in acts:
    act = bpy.data.actions[an]
    ad.action = act
    if len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    per = []
    for f in range(f0, f1 + 1, STEP):
        bpy.context.scene.frame_set(f)
        R = np.tile(np.eye(3), (len(names), 1, 1))
        for i, n in enumerate(names):
            pb = rig.pose.bones.get(n)
            if pb is not None:
                R[i] = (np.array(pb.matrix) @ np.linalg.inv(np.array(rig.data.bones[n].matrix_local)))[:3, :3]
        pred = np.einsum("fb,bij,fj->fi", FW, R, n0)
        pred /= np.maximum(np.linalg.norm(pred, axis=1), 1e-12)[:, None]
        n1, _ = normals(deformed())
        bad = np.degrees(np.arccos(np.clip((n1 * pred).sum(1), -1, 1))) > LIMIT
        per.append({"shoulder": float(a0[bad & near["shoulder"]].sum() * 1e4),
                    "armpit_inner": float(a0[bad & near["armpit_inner"]].sum() * 1e4),
                    "hip": float(a0[bad & near["hip"]].sum() * 1e4),
                    "other": float(a0[bad & other].sum() * 1e4), "frame": f})
        if f in BYBONE:
            order = np.argsort(-FW, 1)
            cnt = Counter()
            sel = bad & (near["shoulder"] if os.environ.get("REGION") == "shoulder" else True)
            for i in np.nonzero(sel)[0]:
                d, s = order[i, 0], order[i, 1]
                cnt[names[d] + ("/" + names[s] if FW[i, s] > 0.05 else "")] += a0[i] * 1e4
            print(an, f, [(k, round(v, 1)) for k, v in cnt.most_common(14)])
    res[an] = {}
    for k in ("shoulder", "armpit_inner", "hip", "other"):
        worst = max(per, key=lambda p: p[k])
        res[an][k] = dict(max=round(worst[k], 2), frame=worst["frame"] if worst[k] > 0 else None,
                          mean=round(float(np.mean([p[k] for p in per])), 2))
    print(an, "접힌 넓이 cm² (가장 큰 값과 그 프레임, 평균):",
          {k: (v["max"], v["frame"], v["mean"]) for k, v in res[an].items()})
if len(argv) > 2:
    json.dump(res, open(argv[2], "w"), indent=1, ensure_ascii=False)
