"""가을의 밭에 세우는 보릿단 무더기를 만든다. (#19, #33)

쓰는 법:
    python3 pipeline/structures/sheaves.py <out_dir>

만드는 것 (<out_dir>):
- sheaves.glb: 메시 둘(stook_a, stook_b). 재질의 이름은 hay(garden.py의 hay_col.png)와 ears(crops.py의 crops.png)이고, 게임이 입힌다.
- sheaves.json: 크기와 삼각형 수.

모양 (Claude가 정한 결정): 기준은 references/farm-autumn.jpg의 밭에 선 무더기다. 허리를 묶은 단 여덟을 이삭이 위로 가게
서로 기대 세운다. 높이 1.35 m, 밑의 지름 1.5 m쯤이다. 밑동은 벌어지고 묶은 허리는 잘록하고, 이삭 쪽이 다시 부챗살로 퍼진다.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import longhouse as lh  # noqa: E402
from longhouse import Part  # noqa: E402

SEG = 7
# 단의 단면: (발에서 이삭 밑까지의 자리 0~1, 반지름 m)
PROF = [(0.0, 0.185), (0.22, 0.150), (0.50, 0.100), (0.56, 0.092), (0.62, 0.104), (0.84, 0.150), (1.0, 0.135)]


def sheaf(body, ears, foot, top, seed, k):
    """허리를 묶은 단 하나. foot에서 top까지 기울어 선다. k는 단마다의 밝기."""
    rng = random.Random(seed)
    ax = (top - foot).normalized()
    s = ax.cross(Vector((0, 0, 1)))
    s = s.normalized() if s.length > 1e-3 else Vector((1, 0, 0))
    t = ax.cross(s)
    L = (top - foot).length
    ph = rng.uniform(0, 6.28)
    out = Vector((foot.x, foot.y, 0)).normalized()

    def rad(r, a):
        return r * (1 + 0.10 * math.sin(2 * a + ph) + 0.07 * math.sin(3 * a - ph * 1.7))

    rows = []
    for u, r in PROF:
        rows.append([body.v(foot + ax * (L * u) + (s * math.cos(math.tau * i / SEG) + t * math.sin(math.tau * i / SEG)) * rad(r, math.tau * i / SEG)
                            + Vector((0, 0, rng.uniform(-0.02, 0.02) if u in (0.0, 1.0) else 0))) for i in range(SEG)])
    uo = rng.random()
    for q in range(len(PROF) - 1):
        for i in range(SEG):
            j = (i + 1) % SEG
            uv, col, nn = [], [], []
            for (kk, ii) in ((q, i), (q, i + 1), (q + 1, i + 1), (q + 1, i)):
                u, r = PROF[kk]
                a = math.tau * ii / SEG
                n = s * math.cos(a) + t * math.sin(a)
                # 줄기는 허리로 모이므로 그림도 둘레를 같은 수로 감는다
                uv.append((uo + ii / SEG * 1.2, u * L * 0.9))
                # 무더기의 속을 보는 쪽과 밑동은 그늘지고, 묶은 허리는 끈의 그늘로 짙다
                sh = (0.62 + 0.38 * max(0.0, min(1.0, 0.5 + 0.9 * n.dot(out)))) * (0.55 + 0.45 * min(1.0, u / 0.25))
                sh *= 0.52 if kk == 3 else 1.0
                col.append((sh * k,) * 3 + (1,))
                nn.append((n + Vector((0, 0, 0.15))).normalized())
            body.face([rows[q][i], rows[q][j], rows[q + 1][j], rows[q + 1][i]], uv, col, nn)
    # 이삭: 단의 끝에서 부챗살로 벌어진 판. 바깥쪽에 셋, 가운데에 하나
    for c in range(4):
        a = math.atan2(out.dot(t), out.dot(s)) + (c - 1) * 1.15 + rng.uniform(-0.2, 0.2)
        d = (s * math.cos(a) + t * math.sin(a)) if c < 3 else Vector((0, 0, 0))
        side = ax.cross(d).normalized() if c < 3 else s
        lo = foot + ax * (L * 0.80) + d * 0.10
        hi = foot + ax * (L * 1.0 + rng.uniform(0.24, 0.32)) + d * rng.uniform(0.20, 0.30)
        w = rng.uniform(0.21, 0.25)
        v = [ears.v(lo - side * w * 0.72), ears.v(lo + side * w * 0.72), ears.v(hi + side * w), ears.v(hi - side * w)]
        cell = rng.randrange(2) * 0.25  # crops.png의 보리 두 칸. 이삭이 있는 위쪽 42%만 쓴다
        u0, u1 = (cell + 0.01, cell + 0.24) if rng.random() < 0.5 else (cell + 0.24, cell + 0.01)
        n = (d + Vector((0, 0, 0.7))).normalized()
        kk = k * rng.uniform(0.9, 1.1)
        ears.face(v, [(u0, 0.58), (u1, 0.58), (u1, 0.99), (u0, 0.99)], [(0.72 * kk,) * 3 + (1,)] * 2 + [(1.0 * kk,) * 3 + (1,)] * 2, [n] * 4)


def stook(name, seed, n):
    rng = random.Random(seed)
    body, ears = Part(name, "hay"), Part(name + "_ears", "ears")
    for i in range(n):
        a = math.tau * (i + rng.uniform(-0.16, 0.16)) / n
        r = rng.uniform(0.50, 0.62)
        foot = Vector((r * math.cos(a), r * math.sin(a), -0.03))
        top = Vector((0.13 * math.cos(a) + rng.uniform(-0.04, 0.04), 0.13 * math.sin(a) + rng.uniform(-0.04, 0.04), rng.uniform(0.98, 1.10)))
        sheaf(body, ears, foot, top, seed * 100 + i, rng.uniform(0.88, 1.10))
    return [(body, "hay"), (ears, "ears")]


def main(out):
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for m in ("hay", "ears"):
        mm = mats[m] = bpy.data.materials.new(m)
        mm.use_nodes = True
        vc = mm.node_tree.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Col"
        mm.node_tree.links.new(vc.outputs["Color"], mm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    info = {"tris": {}, "radius": 0.72, "height": 1.35}
    for name, parts in {"stook_a": stook("stook_a", 61, 8), "stook_b": stook("stook_b", 62, 7)}.items():
        info["tris"][name] = sum(len(f[0]) - 2 for p, _ in parts for f in p.F)
        bpy.ops.object.select_all(action="DESELECT")
        obs = [lh.to_object(p, mats[m]) for p, m in parts]
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name
    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(out, "sheaves.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_normals=True, export_tangents=False)
    info["glb_kb"] = round(os.path.getsize(path) / 1e3, 1)
    json.dump(info, open(os.path.join(out, "sheaves.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
