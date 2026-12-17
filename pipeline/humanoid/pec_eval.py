"""대흉근 아래 경계의 골을 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/pec_eval.py <모델.blend> [결과.json]

쉬는 자세(A 자세)에서 가슴 앞면을 세로로 자른 단면을 가운데에서 5, 7, 9, 11, 13 cm 떨어진 곳에서 좌우로 잰다.
높이 1.20~1.43 m에서 5 mm마다 가장 앞쪽 면의 깊이를 구한다.
- 골의 깊이: 위아래로 3 cm 떨어진 두 점을 이은 선보다 면이 들어간 가장 큰 깊이(mm). 대흉근의 아래 경계가
  턱과 골로 만들어져 있으면 커진다. 근육이 큰 사람의 대흉근 밑에도 그늘이 지므로 0이 목표는 아니다.
- 기울기의 꺾임: 1 cm 간격으로 잰 면의 기울기가 바뀐 가장 큰 각도(도). 경계가 날카로운 턱이면 커진다.
사용자가 게임에서 젖꼭지 높이의 가로 주름을 짚었을 때 만든 지표다. 그림으로 함께 확인해야 한다.
"""
import json
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
bpy.ops.wm.open_mainfile(filepath=argv[0])
rig = bpy.data.objects["rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig)
ad = rig.animation_data
if ad:
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
m = body.evaluated_get(dg).to_mesh()
c = np.empty(len(m.vertices) * 3)
m.vertices.foreach_get("co", c)
c = c.reshape(-1, 3)

rows = []
zs = np.arange(1.20, 1.43, 0.005)
K = 6  # 3 cm
for x in (0.05, 0.07, 0.09, 0.11, 0.13):
    for sd, sg in (("L", 1), ("R", -1)):
        p = c[(np.abs(c[:, 0] - sg * x) < 0.006) & (c[:, 2] > 1.18) & (c[:, 2] < 1.45) & (c[:, 1] < 0)]
        ys = np.array([p[np.abs(p[:, 2] - z) < 0.004][:, 1].min() if (np.abs(p[:, 2] - z) < 0.004).any()
                       else np.nan for z in zs])
        dep = ys[K:-K] - 0.5 * (ys[:-2 * K] + ys[2 * K:])  # 앞이 -y이므로 y가 크면 들어간 것
        g = np.degrees(np.arctan(np.gradient(ys, zs)))
        kink = np.abs(g[2:] - g[:-2])[10:-4]
        i = int(np.nanargmax(dep))
        rows.append(dict(x=x, side=sd, depth_mm=round(float(dep[i]) * 1000, 1), z=round(float(zs[K + i]), 3),
                         kink_deg=round(float(np.nanmax(kink)), 1)))
        print(f"가운데에서 {x * 100:.0f} cm {sd}: 골 깊이 {rows[-1]['depth_mm']:.1f} mm (높이 {rows[-1]['z']:.3f} m),"
              f" 기울기의 꺾임 {rows[-1]['kink_deg']:.0f}도")
d = np.array([r["depth_mm"] for r in rows])
k = np.array([r["kink_deg"] for r in rows])
res = dict(depth_mean_mm=round(float(d.mean()), 2), depth_max_mm=round(float(d.max()), 2),
           kink_mean_deg=round(float(k.mean()), 1), kink_max_deg=round(float(k.max()), 1), rows=rows)
print(f"골 깊이: 평균 {res['depth_mean_mm']} mm, 가장 깊은 곳 {res['depth_max_mm']} mm."
      f" 기울기의 꺾임: 평균 {res['kink_mean_deg']}도, 가장 큰 값 {res['kink_max_deg']}도")
if len(argv) > 1:
    json.dump(res, open(argv[1], "w"), indent=1, ensure_ascii=False)
