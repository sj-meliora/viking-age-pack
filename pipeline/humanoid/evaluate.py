"""만든 모델의 윤곽을 입력 그림의 윤곽과 견주어 점수를 낸다.

실행: python3 pipeline/humanoid/evaluate.py pipeline/characters/father.json <출력 폴더> [복장]

사람이 보지 않아도 고친 결과가 나아졌는지 알 수 있게 하려는 것이다.
점수는 IoU(두 윤곽이 겹친 넓이 ÷ 두 윤곽을 합친 넓이)이며 1에 가까울수록 좋다.
결과는 <출력 폴더>/scores.json과 overlay.png에 적는다.

옆모습의 그림은 팔을 내리고 다리를 앞뒤로 벌린 자세라서 모델(A 자세)과 다르다.
그래서 옆모습은 머리만 따로 잰 점수를 함께 낸다.
"""
import json
import os
import sys

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
info = json.load(open(os.path.join(OUT, "analysis.json")))
bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, cfg["name"] + ".blend"))
obj = bpy.data.objects[cfg["name"]]
me = obj.data
me.calc_loop_triangles()
V = np.array([obj.matrix_world @ v.co for v in me.vertices])
T = np.array([t.vertices[:] for t in me.loop_triangles])


def silhouette(reg, shape):
    px = reg["c"] + reg["sign"] * V[:, 0 if reg["axis"] == "x" else 1] * reg["S"]
    py = reg["bot"] - V[:, 2] * reg["S"]
    im = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(im)
    for a, b, c in T:
        d.polygon([(px[a], py[a]), (px[b], py[b]), (px[c], py[c])], fill=255)
    return np.asarray(im) > 0


def iou(a, b):
    return float((a & b).sum() / max(1, (a | b).sum()))


def edge(m, w=5):
    im = Image.fromarray((m * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.MaxFilter(w))) != np.asarray(im.filter(ImageFilter.MinFilter(w)))


scores, panels = {}, []
for name, reg in info["views"].items():
    v = A.View(os.path.join(ROOT, cfg["views"][name]), cfg["height"])
    sil = silhouette(reg, v.mask.shape)
    scores[name] = round(iou(sil, v.mask), 4)
    if reg["axis"] == "y":
        r = int(v.row(info["landmarks"]["z_neck"]))
        scores[name + "_head"] = round(iou(sil[:r], v.mask[:r]), 4)
    # 겹쳐 보는 그림: 흐리게 한 입력 그림 위에 모델의 윤곽선(하늘색)을 그린다.
    rgb = (v.rgb * 0.55 + 255 * 0.45).astype(np.uint8)
    rgb[edge(sil)] = (0, 170, 255)
    ys, xs = np.where(sil | v.mask)
    box = (max(0, xs.min() - 30), max(0, ys.min() - 30), xs.max() + 30, ys.max() + 30)
    panels.append(Image.fromarray(rgb).crop(box))

key = [scores[k] for k in ("front", "back") if k in scores] + [scores[k] for k in scores if k.endswith("_head")]
scores["total"] = round(float(np.mean(key)), 4)
scores["tris"] = info["tris"]
json.dump(scores, open(os.path.join(OUT, "scores.json"), "w"), indent=1)
h = 900
panels = [p.resize((int(p.width * h / p.height), h), Image.LANCZOS) for p in panels]
sheet = Image.new("RGB", (sum(p.width for p in panels), h), "white")
x = 0
for p in panels:
    sheet.paste(p, (x, 0))
    x += p.width
sheet.save(os.path.join(OUT, "overlay.png"))
print(json.dumps(scores, ensure_ascii=False))
