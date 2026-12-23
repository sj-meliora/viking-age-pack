"""바자울(말뚝 사이에 가는 가지를 엮은 울타리)과 문을 Blender 스크립트로 만들어 GLB 하나로 내보낸다. (#18)

쓰는 법:
    python3 pipeline/structures/wattle.py <out_dir>

만드는 것 (<out_dir>):
- wattle.glb: 메시 여럿. 1 = 1 m, 위가 +Y, 울타리의 길이가 X를 따른다. 원점은 땅에 닿는 선의 가운데다.
  - panel_a ~ panel_d: 길이 2.4 m인 한 칸. 가지 하나하나가 메시다 (가까이에서 본다).
  - far_a ~ far_d: 같은 칸을 옆에서 구운 그림 한 장과, 그림 위로 나온 말뚝 끝 (멀리서 본다).
  - post_end: 울타리가 끝나거나 꺾이는 자리의 굵은 말뚝.
  - gate_leaf: 살을 세로로 댄 문짝. 원점이 돌쩌귀 쪽의 아래 끝이고, 문짝이 +X로 뻗는다.
- wattle.blend, wattle.json: 그림을 굽는 데 쓰는 파일, 메시마다의 삼각형 수와 크기.
- tex/: 가지의 텍스처(withy)와, 먼 칸의 그림(wattle_far).

모양의 기준은 references/work-livestock.jpg와 farm-summer.jpg다 (Claude가 정한 결정).
- 엮은 높이 약 0.88 m, 말뚝은 그 위로 8~18 cm 나온다. 말뚝 사이는 0.6 m다.
- 가지 열여덟 줄이 말뚝의 앞과 뒤로 번갈아 지나간다. 이웃한 줄은 서로 반대쪽으로 지나간다.
- 윗줄 둘은 새로 얹은 가지라서 더 밝다. 아래쪽은 흙이 튀고 젖어서 어둡다.
- 칸의 양 끝에서는 줄마다 높이, 굵기, 색이 네 칸 모두 같다. 그래서 어느 칸을 이어도 이음매가 보이지 않는다.
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import longhouse as lh  # noqa: E402
import textures as tx  # noqa: E402
from longhouse import Part, box  # noqa: E402

LEN = 2.4
SPACING = 0.6
POST_X = [-0.9, -0.3, 0.3, 0.9]
RODS = 18
Z0, DZ = 0.06, 0.0475  # 맨 아랫줄의 높이, 줄 사이
POST_R = 0.036
TEX = (0.12, 0.6)  # 가지 텍스처 한 장이 덮는 둘레와 길이 (m)
WARM = (1.06, 1.0, 0.92)


def ends():
    """칸의 끝에서 줄마다의 (높이, 굵기, 밝기). 네 칸이 함께 쓴다."""
    r = random.Random(18)
    out = []
    for k in range(RODS):
        top = k >= RODS - 2
        out.append((Z0 + DZ * k + r.uniform(-0.006, 0.006), r.uniform(0.0145, 0.0215) + (0.002 if top else 0.0),
                    r.uniform(0.8, 1.1) + (0.45 if top else 0.0)))
    return out


ENDS = ends()


def shade_z(z):
    """땅에 가까울수록 젖고 흙이 튀어 어둡다."""
    return 0.62 + 0.38 * min(max((z - 0.02) / 0.28, 0.0), 1.0)


def tube(part, pts, rads, tones, uo, vo, ao=0.42, close=(False, False)):
    """점 pts를 따라가는 네모꼴 관. 노멀은 둥글게 준다. 앞뒤(±y)는 밝고, 이웃한 줄에 가린 위아래는 어둡다."""
    rings = []
    s = 0.0
    n = len(pts)
    for i, p in enumerate(pts):
        a, b = Vector(pts[max(i - 1, 0)]), Vector(pts[min(i + 1, n - 1)])
        d = (b - a).normalized()
        up = Vector((0, 0, 1))
        side = d.cross(up).normalized()  # 앞(-y) 또는 뒤
        up = side.cross(d).normalized()
        if i:
            s += (Vector(p) - Vector(pts[i - 1])).length
        ring = []
        for k, (v, dark) in enumerate(((side, 1.0), (up, ao), (-side, 1.0), (-up, ao * 0.8))):
            ring.append((part.v(Vector(p) + v * rads[i]), v, tones[i] * dark, k / 4))
        rings.append((ring, s))
    for i in range(n - 1):
        (ra, sa), (rb, sb) = rings[i], rings[i + 1]
        for k in range(4):
            j = (k + 1) % 4
            q = [ra[k], rb[k], rb[j], ra[j]]
            us = [uo + (k + dk) / 4 * 0.9 for dk in (0, 0, 1, 1)]
            vs = [vo + sv / TEX[1] for sv in (sa, sb, sb, sa)]
            cols = [(t * WARM[0], t * WARM[1], t * WARM[2], 1.0) for t in (x[2] for x in q)]
            part.face([x[0] for x in q], list(zip(us, vs)), cols, [x[1] for x in q])
    for at, flag in ((0, close[0]), (n - 1, close[1])):
        if not flag:
            continue
        ring = [x[0] for x in rings[at][0]]
        if at != 0:
            ring = ring[::-1]
        t = tones[at] * 1.5  # 잘린 끝은 속살이 보여 밝다
        d = (Vector(pts[at]) - Vector(pts[1 if at == 0 else at - 1])).normalized()
        part.face(ring, [(0.5, 0.5)] * 4, [(t * 1.1, t, t * 0.85, 1.0)] * 4, [d] * 4)


def post(part, x, z0, z1, r, tone, rng, sides=6, lean=0.012):
    """세로 말뚝. 위 끝은 비스듬히 잘려 속살이 밝다."""
    lo, hi = [], []
    tw = rng.uniform(0, math.tau)
    dx, dy = rng.uniform(-lean, lean), rng.uniform(-lean, lean)
    uo, vo = rng.random(), rng.random()
    for k in range(sides):
        a = tw + math.tau * k / sides
        n = Vector((math.cos(a), math.sin(a), 0))
        rr = r * rng.uniform(0.92, 1.06)
        lo.append((part.v((x + n.x * rr * 1.05, n.y * rr * 1.05, z0)), n))
        hi.append((part.v((x + dx + n.x * rr * 0.92, dy + n.y * rr * 0.92, z1 + n.x * r * 0.35)), n))
    for k in range(sides):
        j = (k + 1) % sides
        q = [lo[k], lo[j], hi[j], hi[k]]
        us = [uo + k / sides * 2, uo + (k + 1) / sides * 2, uo + (k + 1) / sides * 2, uo + k / sides * 2]
        vs = [vo, vo, vo + (z1 - z0) / TEX[1], vo + (z1 - z0) / TEX[1]]
        cs = [(tone * f * 1.04, tone * f, tone * f * 0.94, 1.0) for f in (shade_z(z0) * 0.8,) * 2 + (shade_z(z1),) * 2]
        part.face([x[0] for x in q], list(zip(us, vs)), cs, [x[1] for x in q])
    t = tone * 1.55
    part.face([x[0] for x in hi], [(0.3, 0.3)] * sides, [(t * 1.08, t, t * 0.86, 1.0)] * sides, [Vector((0.2, 0, 1))] * sides)


def panel(seed):
    """한 칸: 말뚝 넷과 가지 열여덟 줄, 끝이 튀어나온 짧은 가지 몇 개."""
    rng = random.Random(seed)
    part = Part("panel", "withy")
    tops = []
    for x in POST_X:
        z1 = 0.90 + rng.uniform(0.06, 0.18)
        tops.append(z1)
        post(part, x + rng.uniform(-0.02, 0.02), -0.12, z1, POST_R * rng.uniform(0.9, 1.15), rng.uniform(0.75, 1.0), rng)
    sag = rng.uniform(-0.02, 0.02)
    for k in range(RODS):
        ze, re, te = ENDS[k]
        mid = rng.uniform(0.62, 1.18) + (0.4 if k >= RODS - 2 else 0.0)
        pts, rads, tones = [], [], []
        xs = [-LEN / 2] + POST_X + [LEN / 2]
        for i, x in enumerate(xs):
            if i in (0, len(xs) - 1):
                y, z, r, t = 0.0, ze, re, te
            else:
                side = 1 if (i + k) % 2 else -1
                r = re * rng.uniform(0.85, 1.12)
                y = side * (POST_R * 0.95 + r * 0.8)
                z = ze + rng.uniform(-0.014, 0.014) + sag * math.sin(math.pi * (x / LEN + 0.5)) * k / RODS
                t = mid * rng.uniform(0.92, 1.08)
            pts.append((x, y, z))
            rads.append(r)
            tones.append(t * shade_z(z))
        open_top = 0.75 if k == RODS - 1 else 0.42
        tube(part, pts, rads, tones, rng.random(), rng.random(), ao=open_top)
    # 새로 끼운 짧은 가지: 말뚝 하나나 둘을 감고 끝이 비스듬히 튀어나온다
    for _ in range(4):
        k = rng.randrange(2, RODS - 1)
        i = rng.randrange(0, 2)
        side = rng.choice((-1, 1))
        z = Z0 + DZ * (k + 0.5)
        r = rng.uniform(0.008, 0.012)
        x0, x1 = POST_X[i], POST_X[i + 2]
        t = rng.uniform(0.8, 1.35)
        o = POST_R + 0.03
        pts = [(x0 - rng.uniform(0.08, 0.16), side * (o + 0.02), z + rng.uniform(-0.03, 0.03)), (x0, side * o, z),
               (POST_X[i + 1], -side * o, z + rng.uniform(-0.01, 0.01)), (x1, side * o, z),
               (x1 + rng.uniform(0.05, 0.14), side * (o + 0.03), z + rng.uniform(-0.02, 0.05))]
        tube(part, pts, [r * 1.15, r, r, r, r * 0.7], [t] * 5, rng.random(), rng.random(), ao=0.6, close=(True, True))
    return part, tops


FAR_H = 0.94  # 먼 칸의 그림이 덮는 높이 (m). 그 위로 나온 말뚝 끝은 메시로 둔다


def far_panel(i, tops):
    """먼 칸: 그림 한 장(앞뒤가 보인다)과 말뚝 끝."""
    card = Part("card", "wattle_far")
    v0, v1 = 1 - (i + 1) / 4, 1 - i / 4
    ids = [card.v((-LEN / 2, 0, 0)), card.v((LEN / 2, 0, 0)), card.v((LEN / 2, 0, FAR_H)), card.v((-LEN / 2, 0, FAR_H))]
    uv = [(0, v0), (1, v0), (1, v1), (0, v1)]
    n = Vector((0, -1, 0))
    card.face(ids, uv, [(1, 1, 1, 1)] * 4, [n] * 4)
    ids = [card.v((-LEN / 2, 0, 0)), card.v((LEN / 2, 0, 0)), card.v((LEN / 2, 0, FAR_H)), card.v((-LEN / 2, 0, FAR_H))]
    card.face(ids[::-1], uv[::-1], [(1, 1, 1, 1)] * 4, [-n] * 4)
    tip = Part("tip", "withy")
    rng = random.Random(i)
    for x, z1 in zip(POST_X, tops):
        post(tip, x, 0.80, z1, POST_R, 0.95, rng, sides=4, lean=0.0)
    return card, tip


def post_end():
    part = Part("post_end", "withy")
    post(part, 0.0, -0.2, 1.22, 0.075, 0.85, random.Random(3), sides=8, lean=0.01)
    return part


GATE_W, GATE_H = 1.75, 0.98


def gate_leaf():
    """살문: 세로 기둥 둘, 가로대 둘, 빗장 하나, 세로 살 일곱. 나무는 쪼갠 널이다."""
    part = Part("gate_leaf", "withy")
    rng = random.Random(9)
    lh.R.seed(9)

    def c(t):
        return (t * 1.04, t, t * 0.94, 1.0)

    def slat(p0, p1, hw, ht, t):
        a, b = Vector(p0), Vector(p1)
        d = (b - a) / 2
        s = d.normalized().cross(Vector((0, 1, 0))) * hw
        box(part, (a + b) / 2, d, s, Vector((0, ht, 0)), c(t), grain=0, tex=TEX)

    for x in (0.04, GATE_W - 0.04):
        slat((x, 0, 0.05), (x, 0, GATE_H + 0.08), 0.04, 0.028, rng.uniform(0.8, 0.95))
    for z in (0.24, 0.78):
        slat((0.02, 0.03, z), (GATE_W - 0.02, 0.03, z + 0.01), 0.038, 0.014, rng.uniform(0.75, 0.95))
    slat((0.08, 0.05, 0.27), (GATE_W - 0.08, 0.05, 0.76), 0.034, 0.013, 0.8)
    for i in range(7):
        x = 0.24 + (GATE_W - 0.48) * i / 6 + rng.uniform(-0.012, 0.012)
        slat((x, 0.0, 0.08 + rng.uniform(-0.02, 0.02)), (x + rng.uniform(-0.012, 0.012), 0.0, GATE_H + rng.uniform(-0.05, 0.05)),
             0.024, 0.014, rng.uniform(0.75, 1.1))
    return part


# ---------------------------------------------------------------- 텍스처

def withy_tex(out):
    """껍질이 붙은 가는 가지: 길이를 따라 갈라진 결, 가로로 난 숨구멍, 드문 옹이. 위아래와 좌우가 이어진다."""
    os.makedirs(out, exist_ok=True)
    H, W = 512, 128
    rng = np.random.default_rng(180)
    fib = tx.tnoise(rng, H, W, (3, 26), 4)
    broad = tx.tnoise(rng, H, W, (5, 3), 3)
    dots = tx.tnoise(rng, H, W, (90, 12), 2)
    n = lambda a: (a - a.min()) / (a.max() - a.min())
    fib, broad, dots = n(fib), n(broad), n(dots)
    crack = np.clip((0.36 - fib) / 0.12, 0, 1)
    pore = np.clip((dots - 0.72) / 0.1, 0, 1)
    h = fib * 0.55 + broad * 0.35 - crack * 0.5 + pore * 0.12
    base = np.array([134, 116, 92.0])
    grey = np.array([150, 141, 126.0])
    red = np.array([112, 86, 62.0])
    col = base + (grey - base) * np.clip((broad - 0.45) * 2.2, 0, 1)[..., None]
    col = col + (red - col) * np.clip((0.42 - broad) * 2.2, 0, 1)[..., None]
    col = col * (0.72 + 0.42 * fib)[..., None] * (1 - 0.5 * crack)[..., None]
    col = col + (np.array([176, 164, 142.0]) - col) * (pore * 0.4)[..., None]
    from PIL import Image
    Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).save(os.path.join(out, "withy_col.png"))
    nm = tx.normal_from_height(h, 2.2)
    Image.fromarray(nm if nm.dtype == np.uint8 else (np.clip(nm, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out, "withy_nrm.png"))


FAR_W_PX, FAR_H_PX = 512, 256


def bake_far(obs, out):
    """가까운 칸 넷을 옆에서 정사영으로 구워 한 장으로 모은다: 색(투명도 포함)과 노멀."""
    from PIL import Image
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Raw"
    sc.render.resolution_x, sc.render.resolution_y = FAR_W_PX, FAR_H_PX
    sc.render.pixel_aspect_x = 1.0
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    cam = bpy.data.objects.new("bake", bpy.data.cameras.new("bake"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = LEN
    cam.data.clip_end = 20
    # 그림의 가로는 2.4 m, 세로는 1.2 m다. 아래에서 FAR_H까지만 쓰고 나머지는 잘라낸다.
    cam.location = (0, -5, 0.6)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    colm = bpy.data.materials.new("bake_col")
    nrmm = bpy.data.materials.new("bake_nrm")
    for m in (colm, nrmm):
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        e = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(e.outputs[0], o.inputs[0])
        if m is colm:
            img = nt.nodes.new("ShaderNodeTexImage")
            img.image = bpy.data.images.load(os.path.join(out, "withy_col.png"))
            vc = nt.nodes.new("ShaderNodeVertexColor")
            vc.layer_name = "Col"
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MULTIPLY"
            mx.inputs["Factor"].default_value = 1.0
            nt.links.new(img.outputs["Color"], mx.inputs[6])
            nt.links.new(vc.outputs["Color"], mx.inputs[7])
            nt.links.new(mx.outputs[2], e.inputs[0])
        else:
            g = nt.nodes.new("ShaderNodeNewGeometry")
            va = nt.nodes.new("ShaderNodeVectorMath")
            va.operation = "MULTIPLY_ADD"
            va.inputs[1].default_value = (0.5, -0.5, 0.5)
            va.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(g.outputs["Normal"], va.inputs[0])
            nt.links.new(va.outputs[0], e.inputs[0])
    keep = int(round(FAR_H_PX * FAR_H / 1.2))
    cols, nrms = [], []
    for ob in obs:
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = o is not ob
        old = ob.data.materials[0]
        for m, lst, name in ((colm, cols, "c"), (nrmm, nrms, "n")):
            ob.data.materials[0] = m
            sc.render.filepath = os.path.join(out, f"_bake_{name}.png")
            bpy.ops.render.render(write_still=True)
            a = np.asarray(Image.open(sc.render.filepath).convert("RGBA")).astype(float) / 255
            a = a[FAR_H_PX - keep:]
            lst.append(np.asarray([np.asarray(Image.fromarray((a[..., k] * 255).astype(np.uint8)).resize((FAR_W_PX, 256), Image.LANCZOS)) for k in range(4)]).transpose(1, 2, 0).astype(float) / 255)
            os.remove(sc.render.filepath)
        ob.data.materials[0] = old
    for o in bpy.data.objects:
        o.hide_render = False
    C, N = np.concatenate(cols), np.concatenate(nrms)
    al = C[..., 3]
    rgb = tx.lin_to_srgb(np.clip(C[..., :3], 0, 1))
    # 투명한 자리를 둘레의 색으로 채운다. 멀리서 흐린 그림을 읽을 때 가장자리에 검은 테가 생기지 않게 한다.
    from scipy import ndimage
    rgb = rgb / 255 if rgb.max() > 2 else rgb
    fill = [ndimage.gaussian_filter(rgb[..., k] * al, 6, mode="wrap") / np.maximum(ndimage.gaussian_filter(al, 6, mode="wrap"), 1e-3) for k in range(3)]
    rgb = rgb * al[..., None] + np.stack(fill, -1) * (1 - al[..., None])
    Image.fromarray((np.clip(np.dstack([rgb, al]), 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(out, "wattle_far_col.png"))
    # Blender의 노멀(x 오른쪽, y 뒤, z 위)을 접선 공간(x 오른쪽, y 위, z 앞)으로
    nx = N[..., 0] * al + 0.5 * (1 - al)
    ny = N[..., 2] * al + 0.5 * (1 - al)
    nz = N[..., 1] * al + 1.0 * (1 - al)
    Image.fromarray((np.clip(np.dstack([nx, ny, nz]), 0, 1) * 255).astype(np.uint8)).save(os.path.join(out, "wattle_far_nrm.png"))
    bpy.data.objects.remove(cam)


def main(out):
    os.makedirs(out, exist_ok=True)
    tex = os.path.join(out, "tex")
    withy_tex(tex)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    withy = lh.material("withy", tex, "withy_col.png", "withy_nrm.png", rough=0.9, spec=0.25)
    built = [panel(100 + i) for i in range(4)]
    info = {"length": LEN, "gate": [GATE_W, GATE_H], "tris": {}}
    near = []

    def put(name, parts_mats):
        obs = []
        for p, m in parts_mats:
            p.name = name if len(parts_mats) == 1 else f"{name}_{p.name}"
            obs.append(lh.to_object(p, m))
        info["tris"][name] = sum(len(f[0]) - 2 for p, _ in parts_mats for f in p.F)
        return obs

    for i, (p, _) in enumerate(built):
        near += put(f"panel_{'abcd'[i]}", [(p, withy)])
    bake_far(near, tex)
    farm = lh.material("wattle_far", tex, "wattle_far_col.png", "wattle_far_nrm.png", rough=0.9, spec=0.25, alpha=True, two_sided=False)
    for i, (_, tops) in enumerate(built):
        card, tip = far_panel(i, tops)
        obs = put(f"far_{'abcd'[i]}", [(card, farm), (tip, withy)])
        bpy.ops.object.select_all(action="DESELECT")
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        obs[0].name = obs[0].data.name = f"far_{'abcd'[i]}"
    put("post_end", [(post_end(), withy)])
    put("gate_leaf", [(gate_leaf(), withy)])
    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(out, "wattle.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_image_format="AUTO", export_vertex_color="ACTIVE", export_normals=True, export_tangents=True)
    info["glb_mb"] = round(os.path.getsize(path) / 1e6, 2)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "wattle.blend"))
    json.dump(info, open(os.path.join(out, "wattle.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
