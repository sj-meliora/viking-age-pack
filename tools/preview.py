"""GLB 여러 개를 같은 조명과 같은 각도에서 나란히 구워서 한 장의 그림으로 만든다.

조명은 구름 낀 날의 고른 빛이고, 각도는 landnam처럼 비스듬히 위에서 내려다본다.

쓰는 법:
  python tools/preview.py <결과.png> <모델1.glb> [<모델2.glb> ...] [--size 640]
"""
import argparse
import math
import os

import bpy
from mathutils import Vector


def parse():
    p = argparse.ArgumentParser()
    p.add_argument('dst')
    p.add_argument('models', nargs='+')
    p.add_argument('--size', type=int, default=640, help='모델 하나의 그림 한 변(픽셀)')
    p.add_argument('--samples', type=int, default=24)
    return p.parse_args()


def main():
    a = parse()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    groups = []
    for path in a.models:
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
        new = [o for o in scene.objects if o not in before]
        pts = [o.matrix_world @ Vector(c) for o in new if o.type == 'MESH' for c in o.bound_box]
        lo = Vector((min(p[i] for p in pts) for i in range(3)))
        hi = Vector((max(p[i] for p in pts) for i in range(3)))
        groups.append(([o for o in new if o.parent is None], lo, hi))
    span = max((hi - lo).length for _, lo, hi in groups)
    gap = span * 1.05
    for i, (roots, lo, hi) in enumerate(groups):
        shift = Vector((i * gap - (lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
        for o in roots:
            o.location += shift
    n = len(a.models)

    world = bpy.data.worlds.new('w')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.62, 0.66, 0.70, 1)
    bg.inputs['Strength'].default_value = 1.1
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy = 2.0
    sun.data.angle = math.radians(25)
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=span * (n + 6), location=(gap * (n - 1) / 2, 0, 0))
    ground = bpy.context.active_object
    gm = bpy.data.materials.new('ground')
    gm.use_nodes = True
    gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.30, 0.30, 0.29, 1)
    ground.data.materials.append(gm)

    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = gap * n
    target = Vector((gap * (n - 1) / 2, 0, span * 0.28))
    pitch, yaw = math.radians(55), math.radians(0)
    back = Vector((0, -math.sin(pitch), math.cos(pitch))) * span * 10
    cam.location = target + back
    cam.rotation_euler = (pitch, 0, yaw)
    scene.collection.objects.link(cam)
    scene.camera = cam

    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = a.samples
    scene.cycles.use_denoising = False
    scene.render.resolution_x = a.size * n
    scene.render.resolution_y = a.size
    scene.render.filepath = os.path.abspath(a.dst)
    scene.view_settings.view_transform = 'Standard'
    bpy.ops.render.render(write_still=True)
    print('saved', scene.render.filepath)


if __name__ == '__main__':
    main()
