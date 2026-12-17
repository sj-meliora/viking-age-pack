"""어깨선을 팔을 내린 앞모습 사진과 견준다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/shoulder_eval.py <모델.blend> [동작:프레임,프레임,...] [결과.json] [사진]

동작을 주지 않으면 서 있기(idle)의 여섯 프레임을 쓴다. 동작 이름 rest는 쉬는 자세이고, 그때는 A 자세의 사진
(hero-body-a.png)과 견주는 것이 맞다. 사진을 주지 않으면 팔을 내린 앞모습(inputs/people/hero-body.png)을 쓴다.

모델을 앞에서 정사영으로 그린 윤곽을 사진의 윤곽과 같은 배율(발에서 머리끝까지의 키)로 겹친다. 가로는 목의 가장
좁은 줄의 가운데를 맞춘다(서 있기에서는 골반이 디딘 다리 쪽으로 옮겨 가서 몸통의 가운데는 사진과 어긋난다).
두 값을 잰다.
- 어깨선: 목의 가운데에서 가로 6~26 cm의 자리마다 윤곽의 위쪽 끝의 높이. 모델이 사진보다 높으면 +이다.
  어깨를 으쓱하거나 승모근이 들리면 바깥쪽(18~24 cm)이 높아진다.
- 바깥 윤곽: 높이 1.24~1.56 m의 줄마다 목의 가운데에서 바깥 끝까지의 가로 거리. 모델이 넓으면 +이다.
  어깨 꼭대기(1.48~1.56 m)가 넓으면 어깨에 심을 넣은 것처럼 보인다.
결과 그림은 사진에 겹친 마지막 프레임의 윤곽이다. 빨강은 사진에만 있는 곳, 파랑은 모델에만 있는 곳이다.
"""
import json
import os
import sys

import bpy
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
blend = argv[0]
spec = argv[1] if len(argv) > 1 else "idle:1,20,40,60,80,100"
out_json = argv[2] if len(argv) > 2 else None
photo = argv[3] if len(argv) > 3 else os.path.join(ROOT, "inputs", "people", "hero-body.png")
action, frames = spec.split(":") if ":" in spec else (spec, "1")
frames = [int(f) for f in frames.split(",")]

bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig)
ad = rig.animation_data
if ad:
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = None
if action == "rest":
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
else:
    act = bpy.data.actions[action]
    ad.action = act
    if len(act.slots):
        ad.action_slot = act.slots[0]

H = rig.get("height", 1.9)
v = A.View(photo, H)
me = body.data
me.calc_loop_triangles()
T = np.array([t.vertices[:] for t in me.loop_triangles])


def verts():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    m = ev.to_mesh()
    c = np.empty(len(m.vertices) * 3)
    m.vertices.foreach_get("co", c)
    ev.to_mesh_clear()
    return c.reshape(-1, 3)


def silhouette(V, cx):
    px = cx + V[:, 0] * v.S
    py = v.bot - (V[:, 2] - V[:, 2].min()) * v.S
    im = Image.new("L", (v.mask.shape[1], v.mask.shape[0]), 0)
    d = ImageDraw.Draw(im)
    for a, b, c in T:
        d.polygon([(px[a], py[a]), (px[b], py[b]), (px[c], py[c])], fill=255)
    return np.asarray(im) > 0


def neck_center(m):
    best = None
    for row in range(int(v.row(1.66)), int(v.row(1.55))):
        cols = np.where(m[row])[0]
        if len(cols):
            w = cols.max() - cols.min()
            if best is None or w < best[0]:
                best = (w, (cols.max() + cols.min()) / 2)
    return best[1]


XS = np.round(np.arange(0.06, 0.27, 0.02), 3)
ZS = np.round(np.arange(1.56, 1.23, -0.02), 3)


def top_line(m, c):
    r0, r1 = int(v.row(1.66)), int(v.row(1.30))
    out = []
    for x in XS:
        z2 = []
        for col in (int(round(c + x * v.S)), int(round(c - x * v.S))):
            rows = np.where(m[r0:r1, col])[0]
            z2.append(v.z(r0 + rows[0]) if len(rows) else np.nan)
        out.append(z2)
    return np.array(out)  # [:, 0] 인물의 왼쪽(+X, 그림의 오른쪽), [:, 1] 오른쪽


def outer(m, c):
    out = []
    for z in ZS:
        cols = np.where(m[int(v.row(z))])[0]
        out.append(((cols.max() - c) / v.S, (c - cols.min()) / v.S) if len(cols) else (np.nan, np.nan))
    return np.array(out)


pc = neck_center(v.mask)
P_top, P_out = top_line(v.mask, pc), outer(v.mask, pc)
tops, outs = [], []
for f in frames:
    sc.frame_set(f)
    V = verts()
    w2 = v.mask.shape[1] / 2
    s = silhouette(V, w2)
    s = silhouette(V, w2 + pc - neck_center(s))
    tops.append(top_line(s, pc))
    outs.append(outer(s, pc))
M_top, M_out = np.nanmean(tops, axis=0), np.nanmean(outs, axis=0)
d_top, d_out = 100 * (M_top - P_top), 100 * (M_out - P_out)
lat = XS >= 0.18
top_band = (ZS >= 1.48)
res = dict(
    blend=os.path.basename(os.path.dirname(os.path.abspath(blend))), action=action, frames=frames,
    photo=os.path.relpath(photo, ROOT),
    shoulder_line_cm=dict(mean=round(float(np.nanmean(d_top)), 2), mean_abs=round(float(np.nanmean(np.abs(d_top))), 2),
                          lateral_mean=round(float(np.nanmean(d_top[lat])), 2)),
    shoulder_top_width_cm=dict(mean=round(float(np.nanmean(d_out[top_band])), 2),
                               max=round(float(np.nanmax(d_out[top_band])), 2)),
    line=dict(x_m=XS.tolist(), photo_m=np.round(P_top, 3).tolist(), model_m=np.round(M_top, 3).tolist()),
    width=dict(z_m=ZS.tolist(), photo_m=np.round(P_out, 3).tolist(), model_m=np.round(M_out, 3).tolist()))
print(f"어깨선의 높이(모델 - 사진, cm): 평균 {res['shoulder_line_cm']['mean']:+.2f}, "
      f"절댓값 평균 {res['shoulder_line_cm']['mean_abs']:.2f}, 바깥쪽(18 cm~) 평균 {res['shoulder_line_cm']['lateral_mean']:+.2f}")
print(f"어깨 꼭대기(1.48~1.56 m)의 바깥 윤곽(모델 - 사진, cm): 평균 {res['shoulder_top_width_cm']['mean']:+.2f}, "
      f"가장 큰 값 {res['shoulder_top_width_cm']['max']:+.2f}")
for i, x in enumerate(XS):
    print(f"  가로 {x:.2f} m  어깨선 차 왼 {d_top[i, 0]:+5.1f}  오른 {d_top[i, 1]:+5.1f} cm")
for i, z in enumerate(ZS):
    print(f"  높이 {z:.2f} m  바깥 윤곽 차 왼 {d_out[i, 0]:+5.1f}  오른 {d_out[i, 1]:+5.1f} cm")
if out_json:
    json.dump(res, open(out_json, "w"), ensure_ascii=False, indent=1)
    rgb = (v.rgb * 0.5 + 127).astype(np.uint8)
    rgb[v.mask & ~s] = (220, 40, 40)
    rgb[s & ~v.mask] = (40, 80, 220)
    r0, r1 = int(v.row(1.95)), int(v.row(1.05))
    c0, c1 = int(pc - 0.42 * v.S), int(pc + 0.42 * v.S)
    Image.fromarray(rgb[r0:r1, c0:c1]).save(os.path.splitext(out_json)[0] + ".jpg", quality=88)
