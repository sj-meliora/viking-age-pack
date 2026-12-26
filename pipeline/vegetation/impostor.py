"""먼 나무(40 m ~ 3 km)에 쓰는 그림(임포스터 아틀라스)을 굽는다.

쓰는 법:
    python3 pipeline/vegetation/impostor.py <tex_dir> <out_dir> [--size 2048] [--normal-size 1024] [--samples 24]
    python3 pipeline/vegetation/preview.py sheet <out_dir> <out.jpg>     # 사람이 보는 한 장

만드는 것 (<out_dir> 아래):
- impostor-color.png (2048 × 2048, RGBA, 곧은 알파): 나무마다 옆에서 직교 카메라로 본 바탕색. 빛은 넣지 않았다.
  꼭짓점 색에 든 그늘(수관 안쪽과 아래쪽이 어둡다)만 들어 있다. 투명한 곳의 색은 가까운 잎의 색으로 채웠다.
- impostor-normal.png (1024 × 1024, RGB): 같은 칸의 노멀. 카메라를 마주 보는 판의 접선 공간이다
  (+x 오른쪽, +y 위, +z 보는 사람 쪽, OpenGL 방식). 판을 해의 방향으로 비출 때 쓴다.
- impostor.json: 칸마다 종, 번호, uv 사각형, 실제 크기(m), 밑동의 자리. 형식은 README.md에 있다.

보는 방향: GLB의 나무를 +Z 쪽(glTF, 위가 +Y)에서 -Z 쪽으로 본 모습이다. 칸의 오른쪽이 +X다.

방법 (Claude가 정한 결정):
- 종마다 여섯 그루(a~f)를 굽는다. a~c는 GLB와 같은 나무이고, d~f는 씨앗만 다른 먼 나무 전용이다.
- 모든 칸의 1 m가 같은 px이 되게 한다(크기를 맞추기 쉽다). 아틀라스에 다 들어가는 가장 큰 배율을 찾는다.
- Cycles의 빛 없이 재질을 스스로 빛나게(emission) 바꿔서 굽는다. 바탕색 = 텍스처 × 꼭짓점 색,
  노멀 = 노멀 맵을 적용한 면의 노멀을 카메라 공간으로 옮긴 것.
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

GUTTER = 8  # 칸 사이의 빈틈(px): 밉맵에서 이웃 칸의 색이 번지지 않게
MARGIN = 0.12  # 나무의 둘레에 두는 여백(m)
BELOW = 0.3  # 밑동 아래로 남기는 줄기(m): 비탈에서 판이 떠 보이지 않게


def pack(sizes, S):
    """스카이라인 쌓기. sizes: [(w, h)]. 높은 것부터, 윗변이 가장 낮아지는 자리에 놓는다. 들어가지 않으면 None."""
    from scipy.ndimage import maximum_filter1d
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0]))
    sky = np.zeros(S, int)  # 열마다 쌓인 높이
    pos = [None] * len(sizes)
    g = GUTTER
    for i in order:
        w, h = sizes[i][0] + g, sizes[i][1] + g
        if w > S:
            return None
        # 자리 x에서 [x, x + w)의 가장 높은 값
        mx = maximum_filter1d(sky, size=w, origin=-(w // 2), mode="nearest")[: S - w + 1]
        x = int(np.argmin(mx))
        y = int(mx[x])
        if y + h > S:
            return None
        sky[x:x + w] = y + h
        pos[i] = (x + g // 2, y + g // 2)
    return pos


def cell_sizes(rects, ppm):
    return [(int(math.ceil((r[1] - r[0]) * ppm)), int(math.ceil((r[3] - r[2]) * ppm))) for r in rects]


def emission_materials(src):
    """원래 재질(src)에서 바탕색과 노멀을 내는 재질 둘을 만든다."""
    import bpy
    nt0 = src.node_tree
    imgs = [n for n in nt0.nodes if n.type == "TEX_IMAGE"]
    col_img = [n.image for n in imgs if n.image.colorspace_settings.name != "Non-Color"][0]
    nrm_img = [n.image for n in imgs if n.image.colorspace_settings.name == "Non-Color"][0]
    alpha = src.name.endswith("-leaves")
    out = {}
    for kind in ("albedo", "normal"):
        m = bpy.data.materials.new(f"{src.name}-{kind}")
        m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        mo = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0
        ci = nt.nodes.new("ShaderNodeTexImage")
        ci.image = col_img
        if kind == "albedo":
            vc = nt.nodes.new("ShaderNodeVertexColor")
            vc.layer_name = "Col"
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            nt.links.new(ci.outputs["Color"], mix.inputs[6])
            nt.links.new(vc.outputs["Color"], mix.inputs[7])
            nt.links.new(mix.outputs[2], em.inputs["Color"])
        else:
            ni = nt.nodes.new("ShaderNodeTexImage")
            ni.image = nrm_img
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.uv_map = "UVMap"
            nt.links.new(ni.outputs["Color"], nm.inputs["Color"])
            vt = nt.nodes.new("ShaderNodeVectorTransform")
            vt.vector_type = "NORMAL"
            vt.convert_from = "WORLD"
            vt.convert_to = "CAMERA"
            nt.links.new(nm.outputs["Normal"], vt.inputs["Vector"])
            ma = nt.nodes.new("ShaderNodeVectorMath")
            ma.operation = "MULTIPLY_ADD"
            # Cycles의 카메라 공간은 +z가 앞(보는 방향)이다. 보는 사람 쪽을 +z로 뒤집는다.
            ma.inputs[1].default_value = (0.5, 0.5, -0.5)
            ma.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(vt.outputs["Vector"], ma.inputs[0])
            nt.links.new(ma.outputs["Vector"], em.inputs["Color"])
        if alpha:
            gt = nt.nodes.new("ShaderNodeMath")
            gt.operation = "GREATER_THAN"
            gt.inputs[1].default_value = 0.5
            nt.links.new(ci.outputs["Alpha"], gt.inputs[0])
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            inv = nt.nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            nt.links.new(geo.outputs["Backfacing"], inv.inputs[1])
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            nt.links.new(gt.outputs[0], mul.inputs[0])
            nt.links.new(inv.outputs[0], mul.inputs[1])
            tr = nt.nodes.new("ShaderNodeBsdfTransparent")
            mx = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mul.outputs[0], mx.inputs[0])
            nt.links.new(tr.outputs[0], mx.inputs[1])
            nt.links.new(em.outputs[0], mx.inputs[2])
            nt.links.new(mx.outputs[0], mo.inputs["Surface"])
        else:
            nt.links.new(em.outputs[0], mo.inputs["Surface"])
        out[kind] = m
    return out


def dilate_rgb(rgb, alpha, thr=0.02):
    empty = alpha <= thr
    if not empty.any():
        return rgb
    dist, (iy, ix) = distance_transform_edt(empty, return_indices=True)
    fill = rgb[iy, ix]
    blur = np.stack([gaussian_filter(fill[..., k], 4) for k in range(fill.shape[-1])], -1)
    far = np.clip(dist / 8.0, 0, 1)[..., None]
    fill = fill * (1 - far) + blur * far
    return np.where(empty[..., None], fill, rgb)


def bake(tex_dir, out_dir, S=2048, NS=1024, samples=24):
    import bpy
    import trees
    os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    sc.cycles.transparent_max_bounces = 96
    sc.render.film_transparent = True
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.color_depth = "8"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    world = bpy.data.worlds.new("none")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    sc.world = world

    built = []
    for sp in ("pine", "spruce", "birch"):
        for i in range(len(trees.VARIANTS[sp])):
            ob, info = trees.build(sp, i, tex_dir)
            built.append((ob, info))
    emats = {m.name: emission_materials(m) for m in list(bpy.data.materials) if m.name.endswith(("-bark", "-leaves"))}
    # 옆에서 본 사각형 (x0, x1, z0, z1), m
    rects = []
    for ob, info in built:
        (x0, _, _), (x1, _, z1) = info["bbox"]
        rects.append((x0 - MARGIN, x1 + MARGIN, -BELOW, z1 + MARGIN))
    lo, hi = 5.0, 200.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if pack(cell_sizes(rects, mid), S):
            lo = mid
        else:
            hi = mid
    ppm = math.floor(lo * 100) / 100
    sizes = cell_sizes(rects, ppm)
    pos = pack(sizes, S)

    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    co.rotation_euler = (math.radians(90), 0, 0)  # +Y를 본다 (glTF의 +Z 쪽에서 -Z 쪽으로)

    color = np.zeros((S, S, 4))
    normal = np.zeros((S, S, 4))
    cells = []
    tmp = os.path.join(out_dir, "_cell.png")
    for k, (ob, info) in enumerate(built):
        for o2, _ in built:
            o2.hide_render = o2 is not ob
        w, h = sizes[k]
        x0, _, z0, _ = rects[k]
        wm, hm = w / ppm, h / ppm
        z1 = z0 + hm
        sc.render.resolution_x, sc.render.resolution_y = w, h
        cam.ortho_scale = max(wm, hm)
        co.location = (x0 + wm / 2, -200.0, z0 + hm / 2)
        cam.clip_end = 400
        for kind in ("albedo", "normal"):
            for slot in ob.material_slots:
                base = slot.material.name.rsplit("-", 1)[0] if slot.material.name.endswith(("-albedo", "-normal")) else slot.material.name
                slot.material = emats[base][kind]
            sc.view_settings.view_transform = "Standard" if kind == "albedo" else "Raw"
            sc.cycles.samples = samples if kind == "albedo" else max(8, samples // 2)
            sc.render.filepath = tmp
            bpy.ops.render.render(write_still=True)
            im = np.asarray(Image.open(tmp).convert("RGBA"), float) / 255.0
            px, py = pos[k]
            tgt = color if kind == "albedo" else normal
            tgt[py:py + h, px:px + w] = im[:h, :w]
        px, py = pos[k]
        cells.append({
            "name": info["name"], "species": info["species"], "variant": info["variant"],
            "near_glb": f"{info['species']}.glb" if "abc".find(info["variant"]) >= 0 else None,
            "uv": [round(px / S, 6), round(py / S, 6), round((px + w) / S, 6), round((py + h) / S, 6)],
            "px": [px, py, w, h],
            "size_m": [round(wm, 4), round(hm, 4)],
            "pivot": [round((0 - x0) / wm, 5), round((z1 - 0) / hm, 5)],
            "height_m": round(info["height"], 3),
            "crown_width_m": round(info["crown_width"], 3),
        })
        print(json.dumps(cells[-1]))
    os.remove(tmp)

    a = color[..., 3]
    rgb = dilate_rgb(color[..., :3], a)
    Image.fromarray(np.concatenate([rgb, a[..., None]], -1).__mul__(255).round().clip(0, 255).astype(np.uint8), "RGBA").save(
        os.path.join(out_dir, "impostor-color.png"), optimize=True)
    # 노멀: 알파로 가중해 줄이고, 투명한 곳은 채운 뒤 정면(0, 0, 1) 쪽으로 기운다
    n = normal[..., :3] * 2 - 1
    na = normal[..., 3]
    f = S // NS
    if f > 1:
        wsum = na.reshape(NS, f, NS, f).sum((1, 3))
        n = (n * na[..., None]).reshape(NS, f, NS, f, 3).sum((1, 3)) / np.maximum(wsum[..., None], 1e-6)
        na = wsum / (f * f)
    n = n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9)
    n = dilate_rgb(n, na)
    n = n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9)
    Image.fromarray(((n * 0.5 + 0.5) * 255).round().clip(0, 255).astype(np.uint8), "RGB").save(
        os.path.join(out_dir, "impostor-normal.png"), optimize=True)
    meta = {
        "format": "viking-age-pack tree impostor atlas 1",
        "uv_origin": "top-left: uv = [x0, y0, x1, y1], 0~1, x는 오른쪽, y는 아래로 늘어난다",
        "view": "GLB의 나무를 +Z(glTF, 위가 +Y)에서 -Z 쪽으로 본 옆모습, 직교 카메라. 칸의 오른쪽이 +X, 위가 +Y",
        "color": {"file": "impostor-color.png", "size": [S, S], "alpha": "곧은 알파(곱하지 않음). 투명한 곳의 색은 번져 있다",
                  "lighting": "없음. 바탕색 × 꼭짓점 색(수관 안쪽과 아래쪽의 그늘)"},
        "normal": {"file": "impostor-normal.png", "size": [NS, NS],
                   "space": "판의 접선 공간: +x 오른쪽, +y 위, +z 보는 사람 쪽 (OpenGL, 초록이 위). uv는 색과 같다"},
        "px_per_m": ppm,
        "below_ground_m": BELOW,
        "cells": cells,
    }
    with open(os.path.join(out_dir, "impostor.json"), "w") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=1)
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fleck.py"), out_dir], check=True)  # 잎의 명암 (#28)
    print("ppm", ppm)


# ---------------------------------------------------------------- 사람이 보는 한 장

def _font(size):
    from PIL import ImageFont
    return ImageFont.truetype("/usr/share/fonts/opentype/unifont/unifont.otf", size)


def _lit(rgb, a, n, L=(-0.45, 0.55, 0.7), amb=0.5, sun=0.85):
    """바탕색(sRGB 0~1)을 노멀로 비춘다. L은 판의 공간(+x 오른쪽, +y 위, +z 보는 쪽)."""
    L = np.asarray(L, float)
    L /= np.linalg.norm(L)
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    d = np.clip((n * L).sum(-1), 0, 1)
    out = lin * (amb + sun * d)[..., None] * np.array([1.0, 0.97, 0.9])
    out = np.clip(out, 0, 1)
    return np.where(out <= 0.0031308, out * 12.92, 1.055 * out ** (1 / 2.4) - 0.055)


def sheet(out_dir, out_path):
    from PIL import ImageDraw
    meta = json.load(open(os.path.join(out_dir, "impostor.json")))
    col = np.asarray(Image.open(os.path.join(out_dir, meta["color"]["file"])).convert("RGBA"), float) / 255.0
    nrm = np.asarray(Image.open(os.path.join(out_dir, meta["normal"]["file"])).convert("RGB"), float) / 255.0 * 2 - 1
    S = col.shape[0]
    nrm_full = np.asarray(Image.fromarray(((nrm * 0.5 + 0.5) * 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
                          float) / 255.0 * 2 - 1
    rgb, a = col[..., :3], col[..., 3]
    sky = np.array([0.62, 0.7, 0.8])
    W = 1024

    def comp(img_rgb, alpha, bg):
        return img_rgb * alpha[..., None] + bg * (1 - alpha[..., None])

    p1 = Image.fromarray((comp(rgb, a, sky) * 255).astype(np.uint8)).resize((W, W), Image.LANCZOS)
    p2 = Image.fromarray(((nrm * 0.5 + 0.5) * 255).astype(np.uint8)).resize((W, W), Image.LANCZOS)
    lit = _lit(rgb, a, nrm_full)
    p3 = Image.fromarray((comp(lit, a, sky) * 255).astype(np.uint8)).resize((W, W), Image.LANCZOS)
    # 먼 모습: 칸마다 키가 64, 40, 24 px이 되게 줄인 것 (해를 비춘 그림)
    far = Image.new("RGB", (W, W), tuple(int(v * 255) for v in sky))
    d = ImageDraw.Draw(far)
    hill = np.array([0.33, 0.4, 0.22])
    y = 30
    for th in (96, 64, 40, 24):
        x = 10
        d.text((10, y - 24), f"칸의 높이 {th} px", font=_font(16), fill=(0, 0, 0))
        band = Image.new("RGB", (W, th + 8), tuple(int(v * 255) for v in hill))
        far.paste(band, (0, y + th - 6))
        for c in meta["cells"]:
            px, py, w, h = c["px"]
            sub = lit[py:py + h, px:px + w]
            sa = a[py:py + h, px:px + w]
            k = th / h
            tw = max(1, int(round(w * k)))
            pre = Image.fromarray((np.concatenate([sub * sa[..., None], sa[..., None]], -1) * 255).astype(np.uint8), "RGBa")
            small = pre.resize((tw, th), Image.LANCZOS).convert("RGBA")
            # 밑동이 띠 위에 서게 한다
            far.paste(small, (x, y + th - int(round(th * c["pivot"][1]))), small)
            x += tw + 4
            if x > W - 60:
                break
        y += th + 50
    # 숲: 비탈에 수백 그루를 놓고 먼 곳의 크기로 본다
    forest = make_forest(meta, lit, a, W, 2400)
    sheet_img = Image.new("RGB", (W * 2 + 12, W * 2 + 12), (24, 24, 24))
    for i, p in enumerate((p1, p2, p3, far)):
        sheet_img.paste(p, ((i % 2) * (W + 12), (i // 2) * (W + 12)))
    dd = ImageDraw.Draw(sheet_img)
    for i, t in enumerate(("바탕색 (빛 없음)", "노멀 (판의 접선 공간)", "노멀로 해를 비춘 모습", "작게 줄인 모습 (해를 비춤)")):
        dd.text(((i % 2) * (W + 12) + 10, (i // 2) * (W + 12) + W - 30), t, font=_font(22), fill=(255, 255, 255))
    sheet_img.save(out_path, quality=88)
    fpath = out_path.replace(".jpg", "-forest.jpg")
    ref = os.path.join(HERE, "..", "..", "references", "farm-summer.jpg")
    if os.path.exists(ref):
        # 참고 그림의 숲 비탈(왼쪽 위)을 같은 높이로 잘라 옆에 둔다
        r = Image.open(ref).convert("RGB")
        rw, rh = r.size
        crop = r.crop((0, int(rh * 0.04), int(rw * 0.42), int(rh * 0.34)))
        crop = crop.resize((int(crop.width * forest.height / crop.height), forest.height), Image.LANCZOS)
        both = Image.new("RGB", (forest.width + crop.width + 8, forest.height), (24, 24, 24))
        both.paste(forest, (0, 0))
        both.paste(crop, (forest.width + 8, 0))
        dd = ImageDraw.Draw(both)
        dd.text((10, 8), "먼 나무의 판 2,400개 (해를 비춤)", font=_font(20), fill=(255, 255, 255))
        dd.text((forest.width + 18, 8), "참고 그림 (farm-summer.jpg)", font=_font(20), fill=(255, 255, 255))
        forest = both
    forest.save(fpath, quality=88)
    print("saved", out_path, fpath)


def make_forest(meta, lit, a, W, n, seed=3):
    """먼 비탈의 숲을 2차원으로 그린다: 위로 갈수록 멀고 작다. 나무는 노멀로 비춘 판이다."""
    from PIL import ImageDraw
    rng = np.random.default_rng(seed)
    H = int(W * 0.56)
    img = Image.new("RGB", (W, H), (150, 170, 196))
    d = ImageDraw.Draw(img)
    # 비탈: 아래쪽이 가깝다
    d.polygon([(0, H * 0.18), (W * 0.45, H * 0.08), (W, H * 0.22), (W, H), (0, H)], fill=(52, 60, 38))
    spots = []
    for _ in range(n):
        u = rng.uniform(0, 1)
        v = rng.uniform(0.12, 1.0) ** 0.8
        spots.append((v, u))
    spots.sort()
    cells = meta["cells"]
    # 참고 그림처럼 바늘잎나무가 많고 자작나무는 적게 섞는다 (가문비 45%, 소나무 40%, 자작 15%)
    by = {sp: [c for c in cells if c["species"] == sp] for sp in ("pine", "spruce", "birch")}
    for v, u in spots:
        r = rng.random()
        pool = by["spruce"] if r < 0.45 else (by["pine"] if r < 0.85 else by["birch"])
        c = pool[int(rng.integers(len(pool)))]
        px, py, w, h = c["px"]
        th = int(10 + 60 * v ** 1.6 * rng.uniform(0.8, 1.2))
        k = th / h
        tw = max(1, int(round(w * k)))
        sub = lit[py:py + h, px:px + w]
        sa = a[py:py + h, px:px + w]
        pre = Image.fromarray((np.concatenate([sub * sa[..., None], sa[..., None]], -1) * 255).astype(np.uint8), "RGBa")
        small = pre.resize((tw, th), Image.LANCZOS).convert("RGBA")
        gx = int(u * W - tw * c["pivot"][0])
        gy = int(H * (0.12 + 0.88 * v) - th * c["pivot"][1])
        img.paste(small, (gx, gy), small)
    return img


if __name__ == "__main__":
    args = sys.argv[1:]
    S, NS, samples = 2048, 1024, 24
    pos_args = []
    i = 0
    while i < len(args):
        if args[i] == "--size":
            S = int(args[i + 1])
            i += 2
        elif args[i] == "--normal-size":
            NS = int(args[i + 1])
            i += 2
        elif args[i] == "--samples":
            samples = int(args[i + 1])
            i += 2
        else:
            pos_args.append(args[i])
            i += 1
    bake(pos_args[0], pos_args[1], S, NS, samples)
