"""만든 모델의 윤곽을 입력 그림의 윤곽과 견주어 점수를 낸다.

실행: python3 pipeline/humanoid/evaluate.py pipeline/characters/father.json <출력 폴더> [복장]

사람이 보지 않아도 고친 결과가 나아졌는지 알 수 있게 하려는 것이다.
점수는 IoU(두 윤곽이 겹친 넓이 ÷ 두 윤곽을 합친 넓이)이며 1에 가까울수록 좋다.
결과는 <출력 폴더>/scores.json과 overlay.png에 적는다.
texture.py로 텍스처를 입힌 모델이면 색의 차이(tex_*)와, 그림과 나란히 놓은 texture-compare.png도 낸다.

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

tinfo = os.path.join(OUT, "texture.json")
if cfg.get("texture") and os.path.exists(tinfo) and obj.data.materials and obj.data.uv_layers:
    # 2단계의 점수: 텍스처를 입힌 모델을 그림과 같은 방향에서 굽고, 그림과의 색의 차이를 잰다.
    # 값은 모델과 그림의 윤곽이 겹치는 곳에서 잰 RGB 차이의 평균(0~255)이며 작을수록 좋다.
    # 그림의 팔과 모델의 팔은 자세가 달라서, 겹치는 곳에는 팔의 일부만 들어간다.
    from mathutils import Vector
    K = 2  # 그림의 절반 크기로 굽는다
    sc = bpy.context.scene
    mat = obj.data.materials[0]
    nt = mat.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    em = nt.nodes.new("ShaderNodeEmission")  # 빛의 영향을 빼고 텍스처의 색만 굽는다
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = True
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    tex_panels = []
    for name, reg in json.load(open(tinfo))["views"].items():
        v = A.View(os.path.join(ROOT, cfg["texture"]["views"][name]), cfg["height"])
        h, w = v.mask.shape
        sc.render.resolution_x, sc.render.resolution_y = w // K, h // K
        cam.data.ortho_scale = max(w, h) / reg["S"]
        back = Vector((0, -reg["sign"], 0)) if reg["axis"] == "x" else Vector((reg["sign"], 0, 0))
        right = Vector((0, 0, 1)).cross(back)
        cam.location = right * ((w / 2 - reg["c"]) / reg["S"]) + Vector((0, 0, (reg["bot"] - h / 2) / reg["S"])) + back * 10
        cam.rotation_euler = (-back).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, f"texture-{name}.png")
        bpy.ops.render.render(write_still=True)
        shot = np.asarray(Image.open(sc.render.filepath).convert("RGBA")).astype(np.int32)
        pic = np.asarray(Image.fromarray(v.rgb.astype(np.uint8)).resize((w // K, h // K), Image.LANCZOS)).astype(np.int32)
        both = (shot[:, :, 3] > 250) & np.asarray(Image.fromarray(v.mask).resize((w // K, h // K)))
        both = np.asarray(Image.fromarray(both).filter(ImageFilter.MinFilter(5)))  # 윤곽의 가장자리는 뺀다
        scores["tex_" + name] = round(float(np.abs(shot[:, :, :3] - pic)[both].mean()), 2)
        ys, xs = np.where(both)
        box = (max(0, xs.min() - 20), max(0, ys.min() - 20), xs.max() + 20, ys.max() + 20)
        white = np.full_like(pic, 255)
        white[shot[:, :, 3] > 0] = shot[:, :, :3][shot[:, :, 3] > 0]
        pair = np.concatenate([pic, white], 1).astype(np.uint8)
        tex_panels.append(Image.fromarray(pair).crop((box[0], box[1], box[2] + w // K, box[3])))
        os.remove(sc.render.filepath)
    scores["tex_total"] = round(float(np.mean([scores[k] for k in scores if k.startswith("tex_")])), 2)
    hh = 900
    tex_panels = [p.resize((int(p.width * hh / p.height), hh), Image.LANCZOS) for p in tex_panels]
    sheet = Image.new("RGB", (sum(p.width for p in tex_panels), hh), "white")
    x = 0
    for p in tex_panels:
        sheet.paste(p, (x, 0))
        x += p.width
    sheet.save(os.path.join(OUT, "texture-compare.png"))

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
