"""longhouse.blend를 흐린 날의 빛에서 그린다. 참고 그림과 견주는 그림과 회색 형태 확인에 쓴다.

쓰는 법:
    python3 pipeline/structures/render.py <longhouse.blend> <out_prefix> [--grey] [--views a,b,...] [--size 960x540]
        [--samples 48] [--mask]

시점 (Claude가 정한 결정): 참고 그림의 롱하우스와 비슷한 각도에서 본다.
- front34: 앞 왼쪽 위에서 (봄, 가을 그림과 같은 쪽: 가까운 박공과 문이 있는 긴 벽)
- side: 긴 벽을 정면에서 (사람 눈높이)
- gable: 박공을 정면에서
- back34: 뒤 오른쪽 위에서
- eye: 문 앞에서 사람 눈높이로 (게임에서 주인공 뒤의 카메라와 비슷하다)
- inside: 문 쪽 끝에서 집 안을 길게 (실내)
- inside-door: 화덕 너머에서 문 쪽을 (실내, 문으로 들어오는 빛)
- inside-roof: 화덕 옆에서 지붕 밑을 올려다본다 (실내)
실내의 빛: 화덕에 따뜻한 점광원을 둔다. 바깥의 빛은 문과 창으로만 들어온다.

빛: 흐린 날. 하늘에서 고르게 오는 빛에, 구름 너머의 해를 약하고 넓게 더한다. 땅은 짙은 흙색의 큰 판이다.
"""
import math
import sys

import bpy
from mathutils import Vector

VIEWS = {
    # 이름: (카메라 위치, 바라볼 곳, 초점 거리 mm)
    "front34": ((-16.0, -17.5, 8.5), (0.5, 0.0, 2.2), 35),
    "side": ((0.0, -20.0, 1.7), (0.0, 0.0, 2.6), 35),
    "gable": ((-20.0, 0.0, 1.7), (0.0, 0.0, 2.7), 40),
    "back34": ((16.5, 17.0, 7.5), (0.0, 0.0, 2.2), 35),
    "eye": ((-5.6, -8.5, 1.65), (-3.0, 0.0, 2.2), 28),
    "head": ((-12.5, -6.2, 5.8), (-8.3, 0.0, 5.2), 45),
    "inside": ((-7.2, 1.2, 1.75), (4.0, -0.4, 1.3), 16),
    "inside-door": ((4.4, 0.7, 1.8), (-4.2, -2.9, 1.0), 18),
    "inside-roof": ((2.6, -2.2, 1.4), (-1.0, 0.8, 4.6), 16),
}


def setup(grey, size, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    w, h = size
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.5
    world = bpy.data.worlds.new("overcast")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    # 위는 밝은 회청색, 지평선은 조금 어둡다
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "LINEAR"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.32, 0.34, 0.36, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.62, 0.66, 0.72, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.6
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 1.2
    sun.angle = math.radians(25)
    sun.color = (1.0, 0.96, 0.9)
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = (math.radians(50), 0, math.radians(-35))
    sc.collection.objects.link(so)
    # 땅
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, 0))
    gp = bpy.context.active_object
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.05, 0.035, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
    gp.data.materials.append(gm)
    # 화덕의 불 (실내만 비춘다: 벽과 지붕에 가려진다)
    if "interior_ember" in bpy.data.objects:
        e = bpy.data.objects["interior_ember"]
        vs = [e.matrix_world @ v.co for v in e.data.vertices]
        c = sum(vs, Vector()) / len(vs)
        pl = bpy.data.lights.new("hearth", "POINT")
        pl.energy = 400
        pl.color = (1.0, 0.55, 0.25)
        pl.shadow_soft_size = 0.35
        po = bpy.data.objects.new("hearth", pl)
        po.location = (c.x, c.y, c.z + 0.45)
        sc.collection.objects.link(po)
    # 풀 카드는 그림자를 드리우지 않는다 (게임과 같다: 카드의 그림자가 뗏장에 구멍처럼 보인다)
    if "grass" in bpy.data.objects:
        bpy.data.objects["grass"].visible_shadow = False
    if grey:
        gm2 = bpy.data.materials.new("grey")
        gm2.use_nodes = True
        b = gm2.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.42, 0.42, 0.42, 1)
        b.inputs["Roughness"].default_value = 0.8
        for ob in sc.objects:
            if ob.type == "MESH" and ob is not gp:
                if ob.name == "grass":
                    ob.hide_render = True
                    continue
                ob.data.materials.clear()
                ob.data.materials.append(gm2)


MASK = {"wood": (1, 0, 0), "turf": (0, 1, 0), "grass": (0, 0, 1), "stone": (1, 1, 0)}


def mask_materials():
    """재질마다 다른 색으로 스스로 빛나게 바꾼다. 그림의 재질별 중앙값을 잴 때 쓴다."""
    sc = bpy.context.scene
    sc.cycles.samples = 1
    sc.cycles.use_denoising = False
    sc.render.filter_size = 0.01
    sc.view_settings.view_transform = "Standard"
    for ob in sc.objects:
        if ob.type != "MESH":
            continue
        col = MASK.get(ob.name, (0, 0, 0))
        for slot in ob.material_slots:
            m = slot.material
            if m is None:
                continue
            nt = m.node_tree
            out = nt.nodes["Material Output"]
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = (*col, 1)
            em.inputs["Strength"].default_value = 1.0
            if ob.name == "grass":
                # 알파로 오린 모양은 그대로 둔다
                bsdf = nt.nodes["Principled BSDF"]
                tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                mixs = nt.nodes.new("ShaderNodeMixShader")
                src = bsdf.inputs["Alpha"].links[0].from_socket
                nt.links.new(src, mixs.inputs[0])
                nt.links.new(tr.outputs[0], mixs.inputs[1])
                nt.links.new(em.outputs[0], mixs.inputs[2])
                nt.links.new(mixs.outputs[0], out.inputs["Surface"])
            else:
                nt.links.new(em.outputs[0], out.inputs["Surface"])
    w = bpy.data.worlds["overcast"]
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0


def render(prefix, views, size):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("cam")
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    outs = []
    for v in views:
        pos, tgt, lens = VIEWS[v]
        co.location = pos
        d = Vector(tgt) - Vector(pos)
        co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.lens = lens
        sc.render.filepath = f"{prefix}-{v}.png"
        bpy.ops.render.render(write_still=True)
        outs.append(sc.render.filepath)
    return outs


if __name__ == "__main__":
    blend, prefix = sys.argv[1], sys.argv[2]
    args = sys.argv[3:]
    grey = "--grey" in args
    views = ["front34", "side", "gable"]
    size = (960, 540)
    samples = 48
    for i, a in enumerate(args):
        if a == "--views":
            views = args[i + 1].split(",")
        if a == "--size":
            size = tuple(int(x) for x in args[i + 1].split("x"))
        if a == "--samples":
            samples = int(args[i + 1])
    bpy.ops.wm.open_mainfile(filepath=blend)
    setup(grey, size, samples)
    for o in render(prefix, views, size):
        print("saved", o)
    if "--mask" in args:
        mask_materials()
        bpy.data.objects["sun"].hide_render = True
        for o in render(prefix + "-mask", views, size):
            print("saved", o)
