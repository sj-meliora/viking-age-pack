"""발끝이 바깥으로 벌어진 각도를 동작마다 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/foot_angle_eval.py <hero-body.blend> <analysis.json> <out.json>

- 발의 축: build.py가 적은 발꿈치에서 발끝으로 가는 선(heel→toe)을 발뼈를 따라 옮긴 것. 바깥(왼발은 +X, 오른발은 -X)이 +.
- 발목 축: 발뼈의 머리(발목)에서 꼬리(발볼)로 가는 선. 모션 캡처의 사람들을 잰 foot_angle_reference.py와 같은 정의다.
- 디딘 프레임: 발바닥이 평평하게 땅에 닿은 프레임. 발꿈치(발꿈치에서 발끝 쪽으로 5%)가 2.5 cm, 발볼(발가락뼈의 머리
  아래의 땅)이 3 cm 아래에 있다. motion.py의 aim_toes가 맞추는 값과 같은 정의다.
- 무릎: 정강이뼈의 Z축(쉬는 자세에서 앞)이 향하는 수평 각도. 발목의 비틀림 = 발의 축 - 무릎(넓적다리와 발의 각도에 가깝다).
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

blend, ana, out = sys.argv[1:4]
bpy.ops.wm.open_mainfile(filepath=blend)
A = json.load(open(ana))
FEET = A["joints"]["feet"]
arm = bpy.data.objects["rig"]
if arm.animation_data:
    for t in arm.animation_data.nla_tracks:
        t.mute = True


def yaw_of(d, sg):
    return math.degrees(math.atan2(sg * d.x, -d.y))


def m(a):
    return round(float(np.mean(a)), 2) if len(a) else None


res = {}
for act in ("REST", "idle", "walk", "run"):
    if act == "REST":
        arm.data.pose_position = "REST"
        frames = [0]
    else:
        if act not in bpy.data.actions:
            continue
        arm.data.pose_position = "POSE"
        ac = bpy.data.actions[act]
        arm.animation_data.action = ac
        frames = list(range(int(ac.frame_range[0]), int(ac.frame_range[1])))  # 고리의 마지막은 첫 프레임과 같다
    per = {}
    for sd, sg in (("L", 1), ("R", -1)):
        pf, ps = arm.pose.bones["foot." + sd], arm.pose.bones["shin." + sd]
        heel0, toe0 = Vector(FEET[sd]["heel"]), Vector(FEET[sd]["toe"])
        heel0.z = toe0.z = 0
        hs0 = heel0.lerp(toe0, 0.05)
        tb = arm.data.bones["toe." + sd].head_local
        ball0 = Vector((tb.x, tb.y, 0.0))
        rows = []
        for f in frames:
            if act != "REST":
                bpy.context.scene.frame_set(f)
            else:
                bpy.context.view_layer.update()
            M = arm.matrix_world @ pf.matrix @ pf.bone.matrix_local.inverted()
            h, t = M @ heel0, M @ toe0
            kz = (arm.matrix_world.to_3x3() @ ps.matrix.to_3x3()).col[2]
            bd = (arm.matrix_world @ pf.tail) - (arm.matrix_world @ pf.head)
            rows.append((yaw_of(t - h, sg), yaw_of(kz, sg), (M @ hs0).z, (M @ ball0).z, yaw_of(bd, sg),
                         math.degrees(math.asin(max(-1, min(1, (t - h).normalized().z))))))
        r = np.array(rows)
        st = (r[:, 2] < 0.025) & (r[:, 3] < 0.03) if act != "REST" else np.array([True])
        # 발이 떠 있는 프레임 가운데 발이 거의 수평인(30도 안으로 기운) 프레임: 발이 세워지면 수평 각도는 뜻이 없다.
        sw = ~st & (np.abs(r[:, 5]) < 30)
        per[sd] = dict(stance_toe_out=m(r[st, 0]), stance_ankle_axis=m(r[st, 4]), stance_knee=m(r[st, 1]),
                       stance_ankle_twist=m(r[st, 0] - r[st, 1]), stance_range=[round(float(r[st, 0].min()), 1),
                                                                                round(float(r[st, 0].max()), 1)],
                       swing_toe_out=m(r[sw, 0]), n_stance=int(st.sum()), n_swing_level=int(sw.sum()), n=len(r))
    res[act] = per
    print(act, {sd: {k: v for k, v in d.items() if k in ("stance_toe_out", "stance_ankle_axis", "stance_ankle_twist",
                                                          "swing_toe_out", "n_stance")} for sd, d in per.items()})
json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
