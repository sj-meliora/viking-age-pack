"""생성 도구가 내놓은 세밀한 모델을 로우폴리 에셋으로 바꾼다.

하는 일:
  1. GLB를 불러와서 메시를 하나로 합친다.
  2. 복사본의 면을 목표한 삼각형 수까지 줄인다.
  3. 줄인 모델의 UV를 새로 펴고, 원본의 색과 굴곡(노멀), 거칠기를 텍스처로 옮겨 굽는다.
  4. 크기를 미터 단위로 맞추고, 원점을 바닥의 가운데에 둔다.
  5. GLB로 내보내고, 수치를 JSON으로 적는다.

쓰는 법:
  python tools/lowpoly.py <입력.glb> <결과.glb> --tris 5000 --height 1.75
  python tools/lowpoly.py <입력.glb> <결과.glb> --tris 6000 --length 12 --texture 2048

bpy(Blender의 파이썬 모듈)가 설치된 파이썬으로 돌린다.
"""
import argparse
import json
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector


def parse():
    p = argparse.ArgumentParser()
    p.add_argument('src')
    p.add_argument('dst')
    p.add_argument('--tris', type=int, required=True, help='목표 삼각형 수')
    p.add_argument('--height', type=float, help='모델의 높이(m)')
    p.add_argument('--length', type=float, help='가로로 가장 긴 쪽의 길이(m)')
    p.add_argument('--texture', type=int, default=2048, help='텍스처 한 변의 픽셀 수')
    p.add_argument('--no-normal', action='store_true', help='노멀 맵을 굽지 않는다')
    return p.parse_args()


def tri_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def only(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        sys.exit('메시가 없다: ' + path)
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    high = bpy.context.view_layer.objects.active
    # 부모의 변환을 메시에 굳힌다.
    world = high.matrix_world.copy()
    high.parent = None
    high.matrix_world = world
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.context.scene.objects):
        if o is not high:
            bpy.data.objects.remove(o)
    high.name = 'high'
    return high


def bounds(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector((min(p[i] for p in pts) for i in range(3)))
    hi = Vector((max(p[i] for p in pts) for i in range(3)))
    return lo, hi


def make_low(high, tris):
    only(high)
    bpy.ops.object.duplicate()
    low = bpy.context.view_layer.objects.active
    low.name = 'low'
    low.data.materials.clear()
    # 생성 도구의 메시는 같은 자리에 정점이 겹쳐 있는 일이 많다.
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.object.mode_set(mode='OBJECT')
    before = tri_count(low)
    if before > tris:
        mod = low.modifiers.new('decimate', 'DECIMATE')
        mod.ratio = tris / before
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.shade_smooth()
    return low


def new_image(name, size, colorspace):
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.colorspace_settings.name = colorspace
    return img


def bake_material(low, size, with_normal):
    mat = bpy.data.materials.new('baked')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Metallic'].default_value = 0.0
    images = {'color': new_image('color', size, 'sRGB'),
              'rough': new_image('rough', size, 'Non-Color')}
    if with_normal:
        images['normal'] = new_image('normal', size, 'Non-Color')
    tex = {}
    for key, img in images.items():
        n = nodes.new('ShaderNodeTexImage')
        n.image = img
        tex[key] = n
    low.data.materials.append(mat)
    return mat, bsdf, tex, images


def color_as_emission(high):
    """원본 재질의 바탕색을 빛으로 내보내게 바꾼다. 조명과 금속성에 영향을 받지 않고 색만 굽기 위해서다."""
    for mat in high.data.materials:
        if not mat or not mat.use_nodes:
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        out = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
        bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not out or not bsdf:
            continue
        emit = nodes.new('ShaderNodeEmission')
        base = bsdf.inputs['Base Color']
        if base.is_linked:
            links.new(base.links[0].from_socket, emit.inputs['Color'])
        else:
            emit.inputs['Color'].default_value = base.default_value
        links.new(emit.outputs['Emission'], out.inputs['Surface'])


def bake(high, low, mat, tex, size):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 4
    lo, hi = bounds(high)
    reach = (hi - lo).length * 0.02
    bpy.ops.object.select_all(action='DESELECT')
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    nodes = mat.node_tree.nodes

    def run(key, kind):
        for n in nodes:
            n.select = False
        tex[key].select = True
        nodes.active = tex[key]
        bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=reach,
                            max_ray_distance=reach * 2, margin=max(4, size // 256))

    if 'normal' in tex:
        run('normal', 'NORMAL')
    run('rough', 'ROUGHNESS')
    color_as_emission(high)
    run('color', 'EMIT')


def connect(mat, bsdf, tex):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    links.new(tex['color'].outputs['Color'], bsdf.inputs['Base Color'])
    links.new(tex['rough'].outputs['Color'], bsdf.inputs['Roughness'])
    if 'normal' in tex:
        nm = nodes.new('ShaderNodeNormalMap')
        links.new(tex['normal'].outputs['Color'], nm.inputs['Color'])
        links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])


def place(low, height, length):
    lo, hi = bounds(low)
    size = hi - lo
    scale = 1.0
    if height:
        scale = height / size.z
    elif length:
        scale = length / max(size.x, size.y)
    low.scale = (scale,) * 3
    bpy.context.view_layer.update()
    lo, hi = bounds(low)
    low.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    only(low)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = bounds(low)
    return hi - lo


def main():
    a = parse()
    high = load(os.path.abspath(a.src))
    src_tris = tri_count(high)
    low = make_low(high, a.tris)
    mat, bsdf, tex, images = bake_material(low, a.texture, not a.no_normal)
    bake(high, low, mat, tex, a.texture)
    connect(mat, bsdf, tex)
    tmp = tempfile.mkdtemp()
    for key, img in images.items():
        img.filepath_raw = os.path.join(tmp, key + '.png')
        img.file_format = 'PNG'
        img.save()
        img.pack()
    bpy.data.objects.remove(high)
    size = place(low, a.height, a.length)
    low.name = os.path.splitext(os.path.basename(a.dst))[0]
    dst = os.path.abspath(a.dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    only(low)
    bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', use_selection=True,
                              export_image_format='JPEG', export_jpeg_quality=90)
    info = {
        'source': os.path.basename(a.src),
        'source_triangles': src_tris,
        'triangles': tri_count(low),
        'vertices': len(low.data.vertices),
        'size_m': [round(v, 3) for v in size],
        'texture': a.texture,
        'maps': sorted(images),
        'bytes': os.path.getsize(dst),
    }
    with open(os.path.splitext(dst)[0] + '.json', 'w') as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(info, ensure_ascii=False))


if __name__ == '__main__':
    main()
