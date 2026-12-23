"""개울을 건너는 통나무 다리를 Blender 스크립트로 만들어 GLB로 내보낸다. (#18, #19)

쓰는 법:
    python3 pipeline/structures/bridge.py <out_dir>

만드는 것 (<out_dir>):
- bridge.glb: 1 = 1 m, 위가 +Y, 다리의 길이가 +X를 따른다. 원점은 서쪽 끝의 바닥(걷는 면) 가운데다. 재질은 비워 두고(이름 wood),
  게임이 롱하우스의 나무 재질을 입힌다. 그래서 텍스처를 두 번 넣지 않는다.
- bridge.blend, bridge.json: 확인용 파일, 삼각형 수와 크기.

모양 (Claude가 정한 결정): 굵은 통나무 셋을 건너지르고, 그 위에 반으로 쪼갠 널을 가로로 깐다. 널의 폭, 길이, 놓인 각도가
조금씩 다르다. 널의 양 끝을 가는 통나무로 눌러 고정하고, 양쪽에 난간을 단다(처음에는 물이
내려오는 쪽에만 달았다. 개울을 걸어서 건널 수 있게 하면서, 다리의 옆으로 떨어지지 않는 까닭이 보이게 아래쪽에도 달았다). 가운데는 물에 선 버팀 기둥이 받친다.
길이는 pipeline/terrain/fjord.py의 BRIDGE에서 읽는다.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "terrain"))
import fjord as F  # noqa: E402
import longhouse as lh  # noqa: E402
from longhouse import Part, box, log, rnd  # noqa: E402

HALF = 1.06  # 널의 길이의 반. 걸을 수 있는 폭은 F.BRIDGE_HALF의 두 배다


def build():
    lh.R.seed(1902)
    L = math.dist(*F.BRIDGE)
    p = Part("bridge", "wood")

    def c(t, warm=1.0):
        return (t * 1.03 * warm, t, t * 0.95 / warm, 1.0)

    # 건너지른 통나무: 물 위로 조금 휘어 올라갔다. 양 끝은 둑에 묻힌다
    for y in (-0.72, 0.0, 0.70):
        log(p, (-0.55, y, -0.235), (L + 0.55, y, -0.225), rnd(0.145, 0.165), rnd(0.135, 0.155), c(rnd(0.55, 0.68)), sides=8, segs=4, caps=(True, True))
    # 양 끝의 받침목
    for x in (-0.05, L + 0.05):
        log(p, (x, -1.15, -0.30), (x + rnd(-0.03, 0.03), 1.15, -0.30), 0.13, 0.12, c(0.5), sides=7, segs=1)
    # 가운데의 버팀: 가로대 하나와 물에 선 기둥 둘
    xm = L * 0.52
    log(p, (xm, -1.12, -0.46), (xm + 0.03, 1.12, -0.45), 0.10, 0.09, c(0.5), sides=7, segs=1)
    for y in (-0.92, 0.92):
        log(p, (xm + rnd(-0.04, 0.04), y * 1.12, -1.35), (xm, y, -0.36), 0.105, 0.09, lambda t: c(0.24 + 0.34 * t), sides=7, segs=2)
    # 깔린 널: 반으로 쪼갠 통나무의 평평한 면이 위로 온다
    x = -0.12
    n = 0
    while x < L + 0.06:
        w = rnd(0.155, 0.245)
        yaw = rnd(-0.018, 0.018)
        hl = HALF + rnd(-0.07, 0.08)
        off = rnd(-0.05, 0.05)
        t = 0.034
        top = rnd(-0.007, 0.003)
        d = Vector((math.sin(yaw), math.cos(yaw), 0))
        s = Vector((math.cos(yaw), -math.sin(yaw), rnd(-0.012, 0.012)))
        # 가운데는 발에 밟혀 밝고 닳았고, 판자마다 바랜 정도가 다르다
        k = rnd(0.80, 1.12)
        box(p, (x + w / 2, off, top - t), s * (w / 2 - 0.006), d * hl, Vector((0, 0, t)), c(k, rnd(0.97, 1.03)), grain=1)
        x += w
        n += 1
    # 널의 끝을 누르는 가는 통나무와 나무못
    for y in (-0.98, 0.98):
        log(p, (-0.25, y, 0.045), (L + 0.2, y + rnd(-0.02, 0.02), 0.05), 0.058, 0.046, c(0.78), sides=6, segs=4, bow=0.012)
    # 난간: 물이 내려오는 북쪽(+Y)과 내려가는 쪽. 기둥의 자리는 서로 조금 어긋난다
    for side, posts in ((1, [0.35, L * 0.36, L * 0.68, L - 0.4]), (-1, [0.42, L * 0.33, L * 0.66, L - 0.35])):
        tops = []
        for x_ in posts:
            lean = rnd(-0.03, 0.03)
            h = rnd(0.92, 1.0)
            log(p, (x_, side * 1.02, -0.42), (x_ + lean, side * (1.07 + rnd(-0.02, 0.02)), h), 0.052, 0.040, c(rnd(0.7, 0.85)), sides=6, segs=1)
            tops.append((x_ + lean, side * 1.07, h - 0.07))
        for a, b in zip(tops[:-1], tops[1:]):
            ext = Vector(b) - Vector(a)
            e = ext.normalized() * 0.16
            log(p, Vector(a) - e + Vector((0, -0.05 * side, rnd(-0.015, 0.015))), Vector(b) + e + Vector((0, -0.05 * side, rnd(-0.015, 0.015))),
                0.036, 0.030, c(rnd(0.78, 0.95)), sides=6, segs=2, bow=0.02)
    return p, L, n


def main(out):
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    p, L, n = build()
    m = bpy.data.materials.new("wood")
    m.use_nodes = True
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    ob = lh.to_object(p, m)
    ob.select_set(True)
    path = os.path.join(out, "bridge.glb")
    # 탄젠트는 Godot이 불러들일 때 만든다
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_normals=True, export_tangents=False)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "bridge.blend"))
    info = {"length": round(L, 3), "half_walk": F.BRIDGE_HALF, "planks": n, "tris": sum(len(f[0]) - 2 for f in p.F),
            "glb_kb": round(os.path.getsize(path) / 1e3, 1)}
    json.dump(info, open(os.path.join(out, "bridge.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
