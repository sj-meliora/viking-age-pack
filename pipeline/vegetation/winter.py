"""겨울의 자작나무: 잎이 진 잔가지 카드와, 그 카드로 구운 먼 나무의 그림을 만든다 (#33).

쓰는 법:
    python3 pipeline/vegetation/winter.py pipeline/results/vegetation          # 1분쯤

만드는 것:
- birch-winter-color.png (1024 × 1024, RGBA): 잎 카드(birch-leaves-color.png)와 칸의 자리가 같다. 게임은 겨울에 이 그림만 바꿔 끼운다.
- impostor-birch-winter.png: 아틀라스(impostor-color.png)에서 자작나무 여섯 칸이 든 띠만 겨울 모습으로 구운 것. 띠의 자리는
  impostor.json의 "birch_winter"에 적는다. 노멀은 여름의 것을 그대로 쓴다.

방법 (Claude가 정한 결정):
- 잔가지는 여름의 카드와 같은 곳(위의 가로 가지)에서 늘어지지만, 난수는 따로 쓴다. 여름의 그림은 바뀌지 않는다.
- 자작나무의 잔가지는 붉은 갈색이고, 겨울에는 윗면에 서리와 눈이 가늘게 얹힌다.
- 먼 나무의 그림은 1 m가 50 px쯤이라 실제 굵기(2~5 mm)로 그리면 사라진다. 굵기를 두 배쯤으로 그린 카드로 굽는다.
"""
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tree_tex as T

TWIG = [(112, 92, 82), (98, 80, 72), (126, 104, 90)]
FROST = (206, 212, 220)


def bare_twigs(cv, rng, variant, thick):
    """가는 잔가지의 다발. 큰 가지에서 갈라지고, 끝으로 갈수록 가늘고 촘촘하다."""
    top = np.array([0.0, 0.47, 0.0])
    span = [0.3, 0.36, 0.26, 0.33][variant]
    ntw = [7, 8, 6, 7][variant]  # 카드가 잎의 수만큼 겹쳐서, 한 장은 성기게 그려야 하늘이 비친다
    shade = lambda p: 0.70 + 0.30 * T.smooth(-0.25, 0.2, p[2])

    def twig(p, d, L, w0, w1, level):
        nseg = 12 if level == 0 else 6
        pts = [p]
        c = T.col(TWIG[rng.integers(3)])
        for i in range(nseg):
            # 바깥으로 뻗다가 제 무게로 처진다
            d = d + np.array([rng.normal(0, 0.10), -0.10 if level == 0 else -0.05, rng.normal(0, 0.10)])
            d /= np.linalg.norm(d)
            q = pts[-1] + d * (L / nseg)
            if abs(q[0]) > 0.46:
                d[0] = -d[0] * 0.4
                q = pts[-1] + d * (L / nseg)
            if not -0.465 < q[1] < 0.49:
                break
            pts.append(q)
        nseg = len(pts) - 1
        for i in range(nseg):
            w = (w0 + (w1 - w0) * i / nseg) * thick
            cv.segment(pts[i], pts[i + 1], w, c * shade(pts[i]))
            # 누운 자리의 윗면에 얇은 눈
            dd = pts[i + 1] - pts[i]
            if abs(dd[1]) < 0.62 * np.linalg.norm(dd) and rng.random() < 0.6:
                up = np.array([0.0, w * 0.6, 0.004])
                cv.segment(pts[i] + up, pts[i + 1] + up, w * 0.8, T.col(FROST))
        if level < 2:
            for i in range(1, nseg):
                if rng.random() < (0.80 if level == 0 else 0.45):
                    s = rng.choice([-1, 1])
                    base = pts[i + 1] - pts[i]
                    base /= np.linalg.norm(base) + 1e-9
                    side = np.array([-base[1], base[0], 0.0]) * s
                    nd = base * 0.8 + side * rng.uniform(0.5, 1.0) + np.array([0, 0, rng.uniform(-0.5, 0.5)])
                    nd /= np.linalg.norm(nd)
                    twig(pts[i], nd, L * rng.uniform(0.22, 0.42), w1 * 1.1, w1 * 0.7, level + 1)

    # 가운데에서 양쪽으로 휘어 처지는 활 모양의 가로 가지. 잔가지는 그 위에서 시작한다
    dl, dr = rng.uniform(0.05, 0.16), rng.uniform(0.05, 0.16)
    bow = lambda f: top + np.array([f * span, -(dl if f < 0 else dr) * abs(f) ** 1.7 - 0.012 * abs(math.sin(f * 7.0)), 0.0])
    fs = np.linspace(-1, 1, 11)
    for f0, f1 in zip(fs[:-1], fs[1:]):
        cv.segment(bow(f0), bow(f1), (0.0060 - 0.002 * max(abs(f0), abs(f1))) * thick, T.col(TWIG[1]))
    for k in range(ntw):
        f = -1 + 2 * (k + rng.uniform(0.1, 0.9)) / ntw
        p = bow(f)
        a0 = math.radians(rng.uniform(-35, 35) + 25 * f)
        d = np.array([math.sin(a0), -math.cos(a0), rng.uniform(-0.3, 0.3)])
        twig(p, d / np.linalg.norm(d), rng.uniform(0.45, 0.85), 0.0046, 0.0020, 0)


def card(path, thick, seed=3317):
    rng = np.random.default_rng(seed)
    N = 1024
    rgb, al, nr = np.zeros((N, N, 3)), np.zeros((N, N)), np.zeros((N, N, 3))
    nr[..., 2] = 1
    for i, cell in enumerate(T.FOLIAGE["birch"]):
        u0, v0, u1, v1 = cell["uv"]
        x0, x1, y0, y1 = int(round(u0 * N)), int(round(u1 * N)), int(round((1 - v1) * N)), int(round((1 - v0) * N))
        cv = T.Canvas(x1 - x0, y1 - y0, cell["size"], cell["draw_at"], ss=3)
        bare_twigs(cv, rng, i, thick)
        c, a, n = cv.render()
        rgb[y0:y1, x0:x1], al[y0:y1, x0:x1], nr[y0:y1, x0:x1] = c, a, n
    c, _ = T.dilate(rgb, al, nr)
    Image.fromarray(np.concatenate([c.round().clip(0, 255), (al * 255).round()[..., None]], -1).astype(np.uint8), "RGBA").save(path, optimize=True)
    return float(al.mean())


def impostors(out_dir, tex_dir, samples=24):
    import bpy
    import impostor as I
    import trees
    meta = json.load(open(os.path.join(out_dir, "impostor.json")))
    cells = [c for c in meta["cells"] if c["species"] == "birch"]
    ppm = meta["px_per_m"]
    S = meta["color"]["size"][0]
    x0 = min(c["px"][0] for c in cells)
    y0 = min(c["px"][1] for c in cells)
    x1 = max(c["px"][0] + c["px"][2] for c in cells)
    y1 = max(c["px"][1] + c["px"][3] for c in cells)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    sc.cycles.transparent_max_bounces = 96
    sc.cycles.samples = samples
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("none")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    sc.world = w
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    cam.clip_end = 400
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    co.rotation_euler = (math.radians(90), 0, 0)
    out = np.zeros((y1 - y0, x1 - x0, 4))
    tmp = os.path.join(tex_dir, "_cell.png")
    built = [trees.build("birch", i, tex_dir) for i in range(len(cells))]
    emats = {m.name: I.emission_materials(m)["albedo"] for m in list(bpy.data.materials) if m.name.endswith(("-bark", "-leaves"))}
    for k, (ob, info) in enumerate(built):
        c = next(q for q in cells if q["variant"] == info["variant"])
        for o2, _ in built:
            o2.hide_render = o2 is not ob
        px, py, pw, ph = c["px"]
        wm, hm = pw / ppm, ph / ppm
        rx0 = -c["pivot"][0] * wm
        z0 = c["pivot"][1] * hm - hm
        sc.render.resolution_x, sc.render.resolution_y = pw, ph
        cam.ortho_scale = max(wm, hm)
        co.location = (rx0 + wm / 2, -200.0, z0 + hm / 2)
        for slot in ob.material_slots:
            slot.material = emats[slot.material.name]
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        out[py - y0:py - y0 + ph, px - x0:px - x0 + pw] = np.asarray(Image.open(tmp).convert("RGBA"), float)[:ph, :pw] / 255.0
    rgb = I.dilate_rgb(out[..., :3], out[..., 3])
    Image.fromarray((np.concatenate([rgb, out[..., 3:]], -1) * 255).round().clip(0, 255).astype(np.uint8), "RGBA").save(
        os.path.join(out_dir, "impostor-birch-winter.png"), optimize=True)
    meta["birch_winter"] = {"file": "impostor-birch-winter.png", "uv": [round(v / S, 6) for v in (x0, y0, x1, y1)]}
    with open(os.path.join(out_dir, "impostor.json"), "w") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=1)
    print("birch strip", (x1 - x0, y1 - y0), "alpha", float(out[..., 3].mean()))


if __name__ == "__main__":
    out = sys.argv[1]
    print("card", card(os.path.join(out, "birch-winter-color.png"), 1.25))
    if "--no-impostor" not in sys.argv:
        with tempfile.TemporaryDirectory() as td:
            for f in os.listdir(os.path.join(out, "tex")):
                if f.startswith("birch"):
                    shutil.copy(os.path.join(out, "tex", f), td)
            card(os.path.join(td, "birch-leaves-color.png"), 2.3)
            impostors(out, td)
