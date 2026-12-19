"""옷 입은 주인공을 게임용 GLB로 내보낸다. 튜닉, 허리띠, 바지와 각반, 신발의 텍스처도 여기서 만든다.

쓰는 법:
    python3 pipeline/humanoid/outfit_export.py <옷.blend> <out.glb> [설정]

<옷.blend>는 belt_strap.py(가린 몸, 튜닉, 허리띠, 뼈 68개), legwear.py(바지와 각반을 더함), shoes.py(신발을
더함) 가운데 하나가 만든 파일이다. 파일에 있는 옷만 내보낸다. 바지와 신발은 그 파일 옆의 `<이름>-legwear.json`,
`<이름>-shoes.json`을 함께 읽는다. 설정은 JSON 파일이나 dict 문자열로 주고, 아래 C의 값을 덮어쓴다.
원래의 blend는 바꾸지 않는다.

방법 (Claude가 정한 결정):
1. 튜닉 (높은 튜닉에서 낮은 튜닉으로 굽는다)
   - 붉은 띠: 목둘레와 두 소맷부리의 가장자리(메시의 열린 경계)에서 떨어진 거리를 꼭짓점마다 재서(d_trim),
     그 거리가 band보다 가까운 곳을 붉은 띠로 칠한다. 거리는 경계를 0.5 mm 간격으로 나눈 점까지의 직선 거리다.
     띠의 바깥 끝에는 꿰맨 자리의 옅은 골을, 열린 가장자리에는 접힌 단의 어두운 선을 둔다.
   - 천의 결: 옷 그림의 축융한 양모처럼 2 mm쯤의 잔 얼룩과 2 cm쯤의 큰 얼룩, 밝고 짧은 올을 3차원 노이즈로 만든다.
     잔 얼룩은 아주 얕은 굴곡(bump)으로도 넣는다. 반사는 약하게 둔다(spec).
   - 색: 옷 그림의 중앙값을 그대로 쓴다. 맨몸의 텍스처도 그림의 색을 그대로 쓰므로, 살과 옷의 밝기의 비가
     그림과 같아진다.
   - 주변광의 가림(AO): 높은 튜닉의 꼭짓점마다 반구로 빛살을 쏴서, 2.5 cm 안에서 튜닉과 허리띠에 가리는 몫을
     잰다. 몸과 팔은 넣지 않는다(움직이면 바뀌는 가림은 게임의 SSAO가 맡는다). glTF의 occlusion으로 내보낸다.
   - 낮은 튜닉: 높은 튜닉을 tunic_tris까지 줄이고, 가중치를 4개로 자르고, UV를 새로 편다. 높은 튜닉의 색,
     굴곡(주름과 천의 결과 띠의 두께), AO를 그 UV에 굽는다.
2. 허리띠 (제 메시에 굽는다. 꼭짓점이 1,700개쯤이라 줄이지 않는다)
   - 가죽: 그림의 가죽 색에 잔 결과 얼룩을 넣는다. 그림처럼 버클의 오른쪽(인물의 왼쪽) 겹친 끝에 구멍 셋,
     버클의 왼쪽 띠에 구멍 하나를 뚫는다(색과 굴곡).
   - 놋쇠: 얼룩진 녹(patina)과, 늘어진 끝의 끝장식에 새긴 무늬(보로노이의 경계를 판 골)를 넣는다.
3. 몸: body_tris를 주면 export.py와 같은 방법으로 줄이고 색과 굴곡을 굽는다. 0이면 원래의 UV와 텍스처를 쓴다.
4. 바지와 각반 (높은 바지에서 낮은 바지로 굽는다)
   - 색: 바지의 갈색과 각반의 회색은, 그림과 같은 빛에서 구운 모델의 중앙값이 그림과 맞도록 정했다(wool).
     천의 결은 튜닉과 같은 방법의 잔 얼룩과 큰 얼룩이다.
   - 각반의 띠: legwear.py가 꼭짓점마다 남긴 감은 띠의 자리(한 바퀴 안의 위치)로, 띠의 아래 끝 밑을 어둡게,
     아래 끝을 조금 밝게 칠한다. 띠의 턱은 형태에 들어 있어서 노멀 맵으로 구워진다. 위 끝의 접힌 단은 조금 갈색이다.
   - AO는 바지 자신만으로 잰다(2 cm 안). 낮은 바지는 trousers_tris까지 줄여서 색, 굴곡, AO를 굽는다.
5. 신발 (높은 신발에서 낮은 신발로 굽는다)
   - 가죽: 그림의 색에 잔결과 큰 얼룩, 넓은 색의 얼룩, 기름이 밴 어두운 얼룩을 넣는다. 바닥에서 sole_h까지는
     어두운 밑창, 그 위에는 어두운 테를 칠하고, 발등의 터진 곳과 끈 구멍을 어둡게 칠한다.
   - 길든 가죽: 발볼(발이 접히는 곳) 위의 넓고 얕은 접힘과 드문드문한 가는 줄, 발목 앞의 비스듬한 접힘,
     목의 얕은 접힘, 겉면의 잔 굴곡을 굴곡에 넣는다. 앞코와 뒤축은 닳아서 밝고 덜 거칠게, 위를 향한 발등은
     조금 밝게, 밑창 위의 1.6 cm는 흙이 묻어 어둡고 거칠게 한다. 자리는 신발마다 바닥의 꼭짓점에서 구한
     발의 축(발꿈치에서 앞코까지 0~1)으로 정한다.
   - 거칠기: 무광의 가죽(0.72)에 결과 얼룩, 주름, 닳음, 흙을 더해 텍스처(shoes-rough)로 굽는다. 처음 판은
     거칠기 0.4로 고르게 두어서 매끈한 유광 가죽처럼 보였다(사용자의 판정). 게임은 반사를 0.3으로 둔다(hero.gd).
   - 끈: shoes.py가 만든 끈의 메시를 높은 신발에 함께 두고 색과 굴곡을 낮은 신발에 굽는다. 끈의 메시는 내보내지 않는다.
   - 낮은 신발은 shoes_tris까지 줄여서 색, 굴곡, AO, 거칠기를 굽는다. 재질은 양면으로 그린다(열린 위 끝의 안쪽이 보인다).
"""
import ast
import json
import math
import os
import sys
import time

import bpy
import bmesh  # noqa: E402  (bpy를 먼저 불러야 한다)
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, out = argv[0], argv[1]

C = {
    "body_tris": 0,        # 0이면 몸을 줄이지 않는다
    "tunic_tris": 20000,
    "tunic_size": 2048,
    "body_size": 2048,
    "belt_size": 1024,
    "cage": 0.02, "ray": 0.06,
    "cloth": {
        "blue": [29, 49, 75],      # 옷의 파랑 (sRGB). 다섯 그림의 가슴의 중앙값은 (35, 53, 77)인데, 올과 얼룩이
                                   # 평균을 밝히므로 조금 어둡게 두어, 그림과 같은 빛에서 구운 중앙값이 그림과 맞게 했다
        "rust": [127, 70, 58],     # 목깃과 소맷부리의 붉은 띠 (sRGB, A 자세 앞모습의 중앙값)
        "band": 0.022,             # 띠의 폭 (그림에서 2.0~2.3 cm)
        "aa": 0.0006,              # 띠의 경계를 부드럽게 하는 폭
        "edge_w": 0.003, "edge_dark": 0.72,    # 열린 가장자리의 접힌 단
        "seam_off": 0.0012, "seam_w": 0.0016, "seam_dark": 0.80, "seam_depth": 0.0004,  # 띠를 꿰맨 자리
        "fine": {"scale": 420.0, "amp": 1.2},   # 잔 얼룩 (2 mm쯤)
        "mid": {"scale": 55.0, "amp": 0.6},     # 큰 얼룩 (2 cm쯤)
        # 양모의 올: 노이즈의 등고선(0.5)을 가는 선으로 뽑고, 다른 노이즈로 토막 내서 짧은 올로 만든다.
        "fiber": {"scales": [170.0, 240.0, 330.0], "w": 0.045, "cut": 120.0, "keep": [0.46, 0.55], "amp": 0.6},
        "bump_band": 0.0007, "bump_fine": 0.00012,
        "rough": 0.92,
        "spec": 0.15,              # 반사의 세기 (Principled의 Specular IOR Level). 0.5면 어두운 파랑 위에 회색이 끼었다
    },
    "ao": {"on": True, "dist": 0.025, "rays": 24, "seed": 3},
    # 바지와 각반 (legwear.py가 만든 파일에 trousers가 있을 때)
    "trousers_tris": 14000,
    "trousers_size": 2048,
    "wool": {
        # 색은 그림과 같은 빛(garment_photo.py)에서 구운 모델의 앞모습 중앙값이 그림(바지 74, 51, 38, 각반 54)과
        # 맞도록 정했다. 처음 값(70, 47, 34와 48)에서는 모델이 (64, 45, 36)과 50으로 어두웠다.
        "brown": [81, 54, 37],     # 바지
        "grey": [53, 53, 53],      # 각반
        "top": [60, 55, 49],       # 각반의 위 끝에 접혀 넘어간 단 (그림의 옆모습에서 조금 갈색이 돈다)
        "top_w": 0.012,
        "edge_w": 0.12, "edge_dark": 0.78,   # 띠의 아래 끝 밑(앞 띠가 덮인 곳)의 그늘: 한 바퀴에 대한 폭과 밝기
        "rim_w": 0.05, "rim_light": 1.08,    # 띠의 아래 끝의 밝은 테
        "fine": {"scale": 380.0, "amp": 1.2}, "mid": {"scale": 45.0, "amp": 0.5},
        "bump_fine": 0.00012, "rough": 0.93, "spec": 0.15, "ao_dist": 0.02,
    },
    # 신발 (shoes.py가 만든 파일에 shoes가 있을 때). 끈은 낮은 신발의 텍스처(색과 굴곡)에 구워 넣고, 끈의 메시는 내보내지 않는다.
    "shoes_tris": 6000,
    "shoes_size": 1024,
    "shoe": {
        # 신발의 가죽 (sRGB). 그림과 같은 빛(garment_photo.py)에서 구운 모델의 중앙값이 그림과 맞도록 정했다.
        # 유광이던 처음 판은 (88, 53, 40)이었다. 무광으로 바꾸자 흰 반사가 빠져서 모델이 그림보다 붉고 진해져서
        # (채도 0.38~0.41 대 그림 0.33~0.36) 다시 맞췄다.
        "color": [90, 59, 47],
        "sole": [38, 27, 22], "sole_h": 0.004, "aa": 0.0004,   # 밑창과 그 높이 (바닥에서)
        "welt_w": 0.0012, "welt_dark": 0.55,                    # 밑창 위의 어두운 테
        "slit_w": 0.0008, "slit_dark": 0.35,                    # 끈을 꿴 터진 곳
        "eyelet_r": 0.0017, "eyelet_dark": 0.4,                 # 끈 구멍
        "lace": [58, 37, 29],                                   # 끈
        "grain": {"scale": 700.0, "amp": 0.15}, "mottle": {"scale": 30.0, "amp": 0.35},   # 잔결이 0.3이면 가까이서 모래처럼 보였다
        # 아래의 얼룩과 굴곡은 노이즈를 -1~1로 넓혀서 쓴다(Blender의 노이즈는 대부분 0.3~0.7에 모여서, 그대로 쓰면 거의 보이지 않았다)
        "tone": {"scale": 6.0, "amp": 0.15},     # 넓은 색의 얼룩
        "oil": {"scale": 11.0, "cut": [0.52, 0.64], "dark": 0.16, "rough": -0.06},   # 기름이 밴 어두운 얼룩 (노이즈가 cut을 넘는 곳)
        "pebble": {"scale": 160.0, "amp": 0.00004},   # 가죽 겉면의 잔 굴곡 (매끈한 플라스틱처럼 보이지 않게)
        "bump_grain": 0.00003,
        # 거칠기 (Claude가 정한 결정). 처음에는 0.4로 고르게 두어서 매끈한 유광 가죽처럼 보였다(사용자의 판정).
        "rough": 0.72, "rough_range": [0.5, 0.92], "rough_grain": 0.05, "rough_mottle": 0.05,
        "sole_rough": 0.85, "lace_rough": 0.8,
        "spec": 0.3, "ao_dist": 0.02,
        # 주름. 자리(u)는 발꿈치에서 앞코까지를 0~1로 잰 값이다.
        # 첫 판은 0.9 cm 간격의 가는 줄을 고르게 새겨서 홈을 판 것처럼 보였다. 넓고 얕은 접힘에 드문드문 가는 줄을 얹는다.
        "crease": {"vamp": [0.63, 0.77], "vamp_period": 0.017, "vamp_arc": 10.0,   # 발볼(발이 접히는 곳) 위의 넓은 접힘 (가운데가 앞코 쪽으로 휜다)
                   "fine_period": 0.0065, "fine_depth": 0.00006,                # 그 위의 가는 줄
                   "instep": [0.34, 0.52], "instep_period": 0.014, "instep_tilt": 35.0,   # 발목 앞의 비스듬한 접힘
                   "shaft_period": 0.016,                                # 목의 얕은 가로 접힘
                   "depth": 0.0005, "shaft_depth": 0.00015, "dark": 0.1, "rough": 0.06},
        "wear": {"toe": [0.76, 0.95], "heel": [0.10, 0.02], "heel_z": 0.06, "light": 0.16, "rough": -0.12},   # 닳아서 밝고 덜 거친 곳
        "rub": {"nz": [0.45, 0.85], "light": 0.06},              # 위를 향한 발등이 조금 밝다
        "dirt": {"h": 0.016, "dark": 0.22, "rough": 0.1},
    },
    "leather": {
        "color": [56, 38, 32],     # 그림의 가죽 (sRGB 중앙값)
        "grain": {"scale": 650.0, "amp": 0.5}, "mottle": {"scale": 38.0, "amp": 0.45},
        "bump_grain": 0.00008, "rough": 0.6,
    },
    "holes": {"r": 0.0027, "aa": 0.0003, "depth": 0.0015, "color": [14, 9, 8],
              "at": [["band", -0.046], ["tongue", 0.025], ["tongue", 0.050], ["tongue", 0.075]]},
    "brass": {"color": [0.32, 0.21, 0.075], "patina": 0.3, "patina_scale": 60.0, "rough": 0.42,
              "engrave": {"scale": 110.0, "w": 0.05, "dark": 0.45, "depth": 0.00012}},
}


def deep_update(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            deep_update(a[k], v)
        else:
            a[k] = v


if len(argv) > 2:
    deep_update(C, json.load(open(argv[2])) if os.path.exists(argv[2]) else ast.literal_eval(argv[2]))


def lin(c):
    """sRGB 0~255를 선형으로"""
    c = np.asarray(c, float) / 255.0
    return tuple(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))


t_start = time.time()
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 1
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = bpy.data.objects["hero-body"]
tunic = bpy.data.objects["tunic"]
belt = bpy.data.objects["belt"]
trousers = bpy.data.objects.get("trousers")
LGW = json.load(open(src.replace(".blend", "-legwear.json"))) if trousers else None
shoes = bpy.data.objects.get("shoes")
SHJ = json.load(open(src.replace(".blend", "-shoes.json"))) if shoes else None
parts = np.load(src.replace(".blend", "-belt-parts.npy"))

# 쉬는 자세로 둔다. 굽는 동안에는 NLA의 동작을 끄고, 내보내기 직전에 다시 켠다.
for t in rig.animation_data.nla_tracks:
    t.mute = True
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
bpy.context.view_layer.update()


def select_only(*objs, active=None):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[-1]


# ---- 노드를 만드는 도움 함수
def node(nt, typ, **props):
    n = nt.nodes.new(typ)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def put(sock, v):
    """입력에 값이나 다른 노드의 출력을 넣는다"""
    if isinstance(v, bpy.types.NodeSocket):
        sock.id_data.links.new(v, sock)
    else:
        sock.default_value = v


def enabled(socks, name):
    return next(s for s in socks if s.name == name and s.enabled)


def math_op(nt, op, a, b=0.0, c=None, clamp=False):
    n = node(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    put(n.inputs[0], a)
    put(n.inputs[1], b)
    if c is not None:
        put(n.inputs[2], c)
    return n.outputs[0]


def vec_op(nt, op, a, b=None, scale=None):
    n = node(nt, "ShaderNodeVectorMath", operation=op)
    put(n.inputs[0], a)
    if b is not None:
        put(n.inputs[1], b)
    if scale is not None:
        put(n.inputs["Scale"], scale)
    return n.outputs["Value"] if op in ("DISTANCE", "LENGTH", "DOT_PRODUCT") else n.outputs["Vector"]


def lerp(nt, f, a, b):
    n = node(nt, "ShaderNodeMix", data_type="VECTOR")
    put(enabled(n.inputs, "Factor"), f)
    put(enabled(n.inputs, "A"), a)
    put(enabled(n.inputs, "B"), b)
    return enabled(n.outputs, "Result")


def smooth(nt, v, lo, hi, a=0.0, b=1.0):
    """v가 lo에서 hi로 갈 때 a에서 b로 부드럽게 바뀐다"""
    n = node(nt, "ShaderNodeMapRange", data_type="FLOAT", interpolation_type="SMOOTHSTEP", clamp=True)
    put(n.inputs["Value"], v)
    n.inputs["From Min"].default_value = lo
    n.inputs["From Max"].default_value = hi
    n.inputs["To Min"].default_value = a
    n.inputs["To Max"].default_value = b
    return n.outputs["Result"]


def noise(nt, vec, scale, detail=2.0, rough=0.55):
    n = node(nt, "ShaderNodeTexNoise", noise_dimensions="3D")
    put(n.inputs["Vector"], vec)
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    return n.outputs["Fac"]


def attr(nt, name):
    return node(nt, "ShaderNodeAttribute", attribute_name=name, attribute_type="GEOMETRY").outputs["Fac"]


def bake_material(name):
    """색은 Emission으로 굽고(type EMIT), 굴곡은 BSDF로 굽는다(type NORMAL). 두 출력을 갈아 끼운다."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    outn = node(nt, "ShaderNodeOutputMaterial")
    emit = node(nt, "ShaderNodeEmission")
    bsdf = node(nt, "ShaderNodeBsdfPrincipled")
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Distance"].default_value = 1.0
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    m["_nodes"] = 1
    return m, nt, dict(out=outn, emit=emit, bsdf=bsdf, bump=bump)


def set_mode(mat, mode):
    nt = mat.node_tree
    outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src_node = next(n for n in nt.nodes if n.type == ("EMISSION" if mode == "color" else "BSDF_PRINCIPLED"))
    nt.links.new(src_node.outputs[0], outn.inputs["Surface"])


# ---- 1. 튜닉의 붉은 띠: 열린 경계에서 떨어진 거리
def boundary_loops(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    edges = [(e.verts[0].index, e.verts[1].index) for e in bm.edges if e.is_boundary]
    bm.free()
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b in edges:
        parent[find(a)] = find(b)
    loops = {}
    for a, b in edges:
        loops.setdefault(find(a), []).append((a, b))
    return list(loops.values())


co_t = np.array([v.co for v in tunic.data.vertices])
loops = boundary_loops(tunic)
info = []
for lp in loops:
    vs = sorted({v for e in lp for v in e})
    c = co_t[vs].mean(0)
    info.append((lp, c))
neck = max(info, key=lambda x: x[1][2])
rest = [x for x in info if x is not neck]
hem = min(rest, key=lambda x: x[1][2])
rest = [x for x in rest if x is not hem]
cuffs = sorted(rest, key=lambda x: -abs(x[1][0]))[:2]
print("튜닉의 열린 경계: " + ", ".join(f"{len(lp)}변 ({c[0]:+.2f}, {c[1]:+.2f}, {c[2]:.2f})" for lp, c in info))
print(f"  목둘레 z {neck[1][2]:.3f}, 아랫단 z {hem[1][2]:.3f}, 소맷부리 x {cuffs[0][1][0]:+.3f}, {cuffs[1][1][0]:+.3f}")
pts = []
for lp, _ in [neck] + cuffs:
    for a, b in lp:
        p, q = co_t[a], co_t[b]
        n = max(2, int(np.linalg.norm(q - p) / 0.0005) + 1)
        pts.append(p + (q - p) * np.linspace(0, 1, n)[:, None])
d_trim, _ = cKDTree(np.concatenate(pts)).query(co_t)
a = tunic.data.attributes.new("d_trim", "FLOAT", "POINT")
a.data.foreach_set("value", d_trim.astype(np.float32))
print(f"  띠({C['cloth']['band'] * 100:.1f} cm) 안의 꼭짓점 {int((d_trim < C['cloth']['band']).sum())}")

# ---- AO: 꼭짓점마다 반구로 빛살을 쏜다
def vertex_ao(target, occluders, dist):
    t0 = time.time()
    verts, polys = [], []
    for ob in occluders:
        me = ob.data
        off = len(verts)
        mw = ob.matrix_world
        verts += [mw @ v.co for v in me.vertices]
        polys += [[off + i for i in p.vertices] for p in me.polygons]
    bvh = BVHTree.FromPolygons(verts, polys)
    mw = target.matrix_world
    nrm = np.array([(mw.to_3x3() @ v.normal).normalized() for v in target.data.vertices])
    pw = np.array([mw @ v.co for v in target.data.vertices])
    rng = np.random.default_rng(C["ao"]["seed"])
    R = C["ao"]["rays"]
    # 코사인 가중 반구의 방향 (꼭짓점마다 돌려서 줄무늬를 막는다)
    u1, u2 = rng.random((len(pw), R)), rng.random((len(pw), R))
    r = np.sqrt(u1)
    phi = 2 * np.pi * u2
    lx, ly, lz = r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - u1)
    helper = np.where(np.abs(nrm[:, 2:3]) < 0.9, [[0, 0, 1]], [[1, 0, 0]])
    tx = np.cross(helper, nrm)
    tx /= np.linalg.norm(tx, axis=1, keepdims=True)
    ty = np.cross(nrm, tx)
    hit = np.zeros(len(pw))
    for i in range(len(pw)):
        o = Vector(pw[i] + nrm[i] * 0.0006)
        hcount = 0
        for k in range(R):
            d = tx[i] * lx[i, k] + ty[i] * ly[i, k] + nrm[i] * lz[i, k]
            if bvh.ray_cast(o, Vector(d), dist)[0] is not None:
                hcount += 1
        hit[i] = hcount / R
    ao_ = 1.0 - hit
    # 꼭짓점 사이의 빛살 잡음을 이웃과 한 번 섞어 줄인다
    E = np.array([e.vertices for e in target.data.edges])
    s_ = np.zeros(len(ao_))
    cnt = np.zeros(len(ao_))
    np.add.at(s_, E[:, 0], ao_[E[:, 1]])
    np.add.at(s_, E[:, 1], ao_[E[:, 0]])
    np.add.at(cnt, E[:, 0], 1)
    np.add.at(cnt, E[:, 1], 1)
    ao_ = 0.5 * ao_ + 0.5 * s_ / np.maximum(cnt, 1)
    print(f"{target.name}의 AO: 평균 {ao_.mean():.3f}, 하위 5% {np.percentile(ao_, 5):.3f}, {time.time() - t0:.0f}초")
    return ao_


# 튜닉의 AO는 튜닉과 허리띠만 가림으로 넣는다 (움직이면 바뀌는 몸과 팔의 가림은 게임의 SSAO가 맡는다)
ao = vertex_ao(tunic, (tunic, belt), C["ao"]["dist"]) if C["ao"]["on"] else np.ones(len(co_t))
a = tunic.data.attributes.new("ao", "FLOAT", "POINT")
a.data.foreach_set("value", ao.astype(np.float32))


def cloth_material():
    cc = C["cloth"]
    m, nt, k = bake_material("tunic-procedural")
    pos = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    d = attr(nt, "d_trim")
    W, aa = cc["band"], cc["aa"]
    band = smooth(nt, d, W - aa, W + aa, 1.0, 0.0)
    edge = smooth(nt, d, cc["edge_w"] * 0.4, cc["edge_w"], cc["edge_dark"], 1.0)
    sd = math_op(nt, "ABSOLUTE", math_op(nt, "SUBTRACT", d, W + cc["seam_off"]))
    seam = smooth(nt, sd, cc["seam_w"] * 0.35, cc["seam_w"], cc["seam_dark"], 1.0)
    fine = noise(nt, pos, cc["fine"]["scale"], detail=3.0, rough=0.6)
    mid = noise(nt, pos, cc["mid"]["scale"], detail=2.0, rough=0.5)
    mot = math_op(nt, "ADD", math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", fine, 0.5), cc["fine"]["amp"], 1.0),
                  math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", mid, 0.5), cc["mid"]["amp"]))
    fc = cc["fiber"]
    fib = None
    for i, sc_ in enumerate(fc["scales"]):
        iso = math_op(nt, "ABSOLUTE", math_op(nt, "SUBTRACT", noise(nt, pos, sc_, detail=1.0, rough=0.5), 0.5))
        line = smooth(nt, iso, 0.0, fc["w"], 1.0, 0.0)
        cut = smooth(nt, noise(nt, vec_op(nt, "ADD", pos, (0.37 * (i + 1), 0.11, 0.53)), fc["cut"], detail=1.0), fc["keep"][0], fc["keep"][1])
        f_ = math_op(nt, "MULTIPLY", line, cut)
        fib = f_ if fib is None else math_op(nt, "MAXIMUM", fib, f_)
    mot = math_op(nt, "MULTIPLY", mot, math_op(nt, "MULTIPLY_ADD", fib, fc["amp"], 1.0))
    base = lerp(nt, band, lin(cc["blue"]), lin(cc["rust"]))
    col = vec_op(nt, "SCALE", base, scale=math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", mot, edge), seam))
    put(k["emit"].inputs["Color"], col)
    # 굴곡: 띠의 두께, 꿰맨 자리의 골, 천의 잔 결
    seam_groove = math_op(nt, "MULTIPLY", smooth(nt, sd, cc["seam_w"] * 0.35, cc["seam_w"], 1.0, 0.0), -cc["seam_depth"])
    h = math_op(nt, "ADD", math_op(nt, "MULTIPLY", band, cc["bump_band"]),
                math_op(nt, "ADD", seam_groove, math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", fine, 0.5), 2 * cc["bump_fine"])))
    put(k["bump"].inputs["Height"], h)
    put(k["bsdf"].inputs["Base Color"], col)
    k["bsdf"].inputs["Roughness"].default_value = cc["rough"]
    k["bsdf"].inputs["Specular IOR Level"].default_value = cc["spec"]
    # AO를 따로 굽는 출력
    ao_emit = node(nt, "ShaderNodeEmission", name="ao_emit")
    put(ao_emit.inputs["Color"], vec_op(nt, "SCALE", (1.0, 1.0, 1.0), scale=attr(nt, "ao")))
    return m


def set_ao_mode(mat, name="ao_emit"):
    nt = mat.node_tree
    outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    nt.links.new(nt.nodes[name].outputs[0], outn.inputs["Surface"])


# ---- 2. 허리띠의 재질
belt_me = belt.data
code = {"band": 0, "tongue": 1, "loop": 2, "buckle": 3, "strap": 4, "chape": 5}
a = belt_me.attributes.new("part", "FLOAT", "FACE")
a.data.foreach_set("value", np.array([code[p] for p in parts], np.float32))
co_b = np.array([v.co for v in belt_me.vertices])


def part_center(pname, x0):
    """부분 pname의 몸 앞쪽(y < 0)에서 x가 x0인 단면의 가운데"""
    vs = sorted({v for p in belt_me.polygons if parts[p.index] == pname for v in p.vertices})
    P = co_b[vs]
    P = P[P[:, 1] < 0]
    sel = P[np.abs(P[:, 0] - x0) < 0.004]
    if len(sel) == 0:
        raise SystemExit(f"구멍의 자리를 찾지 못함: {pname} x={x0}")
    return sel.mean(0)


holes = [part_center(p, x) for p, x in C["holes"]["at"]]
# 구멍은 띠를 꿰뚫는 원기둥이다. 축은 허리의 가운데에서 구멍으로 향하는 수평 방향(띠의 바깥 법선)이다.
waist_c = co_b[sorted({v for p in belt_me.polygons if parts[p.index] == "band" for v in p.vertices})].mean(0)
hole_axes = []
for h in holes:
    ax = np.array([h[0] - waist_c[0], h[1] - waist_c[1], 0.0])
    hole_axes.append(ax / np.linalg.norm(ax))
print("허리띠의 구멍: " + ", ".join(f"({h[0]:+.3f}, {h[1]:+.3f}, {h[2]:.3f})" for h in holes))


def leather_material():
    lc, hc = C["leather"], C["holes"]
    m, nt, k = bake_material("leather-procedural")
    pos = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    grain = noise(nt, pos, lc["grain"]["scale"], detail=4.0, rough=0.6)
    mottle = noise(nt, pos, lc["mottle"]["scale"], detail=3.0, rough=0.55)
    mot = math_op(nt, "ADD", math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", grain, 0.5), lc["grain"]["amp"], 1.0),
                  math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", mottle, 0.5), lc["mottle"]["amp"]))
    dmin = None
    for h, ax in zip(holes, hole_axes):
        v = vec_op(nt, "SUBTRACT", pos, tuple(h))
        along = vec_op(nt, "SCALE", tuple(ax), scale=vec_op(nt, "DOT_PRODUCT", v, tuple(ax)))
        dist = vec_op(nt, "LENGTH", vec_op(nt, "SUBTRACT", v, along))
        dmin = dist if dmin is None else math_op(nt, "MINIMUM", dmin, dist)
    hole = smooth(nt, dmin, hc["r"] - hc["aa"], hc["r"] + hc["aa"], 1.0, 0.0)
    col = lerp(nt, hole, vec_op(nt, "SCALE", lin(lc["color"]), scale=mot), lin(hc["color"]))
    put(k["emit"].inputs["Color"], col)
    h = math_op(nt, "ADD", math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", grain, 0.5), 2 * lc["bump_grain"]),
                math_op(nt, "MULTIPLY", hole, -hc["depth"]))
    put(k["bump"].inputs["Height"], h)
    put(k["bsdf"].inputs["Base Color"], col)
    k["bsdf"].inputs["Roughness"].default_value = lc["rough"]
    return m


def brass_material():
    bc = C["brass"]
    m, nt, k = bake_material("brass-procedural")
    pos = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    pat = smooth(nt, noise(nt, pos, bc["patina_scale"], detail=2.0, rough=0.5), 0.45, 0.7, 0.0, 1.0)
    chape = smooth(nt, attr(nt, "part"), 4.5, 4.6, 0.0, 1.0)
    vor = node(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", voronoi_dimensions="3D")
    put(vor.inputs["Vector"], pos)
    vor.inputs["Scale"].default_value = bc["engrave"]["scale"]
    groove = math_op(nt, "MULTIPLY", smooth(nt, vor.outputs["Distance"], bc["engrave"]["w"] * 0.4, bc["engrave"]["w"], 1.0, 0.0), chape)
    shade = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", pat, -bc["patina"], 1.0),
                    math_op(nt, "MULTIPLY_ADD", groove, -(1 - bc["engrave"]["dark"]), 1.0))
    col = vec_op(nt, "SCALE", tuple(bc["color"]), scale=shade)
    put(k["emit"].inputs["Color"], col)
    put(k["bump"].inputs["Height"], math_op(nt, "MULTIPLY", groove, -bc["engrave"]["depth"]))
    put(k["bsdf"].inputs["Base Color"], col)
    k["bsdf"].inputs["Roughness"].default_value = bc["rough"]
    k["bsdf"].inputs["Metallic"].default_value = 1.0
    return m


# ---- 굽기
def new_image(name, size, color_space):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = color_space
    return img


def target_node(mat, img):
    nt = mat.node_tree
    tex = nt.nodes.get("_bake_target") or node(nt, "ShaderNodeTexImage", name="_bake_target")
    tex.image = img
    for n in nt.nodes:
        n.select = False
    tex.select = True
    nt.nodes.active = tex


def do_bake(kind, mats_src, mats_dst, img, s2a, lowobj=None):
    for m in mats_src:
        if kind in ("ao", "rough"):
            set_ao_mode(m, kind + "_emit")
        else:
            set_mode(m, "color" if kind == "color" else "normal")
    for m in mats_dst:
        target_node(m, img)
    kw = dict(margin=8)
    if s2a:
        kw.update(use_selected_to_active=True, cage_extrusion=C["cage"], max_ray_distance=C["ray"])
    if kind in ("color", "ao", "rough"):
        bpy.ops.object.bake(type="EMIT", **kw)
    else:
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", **kw)
    img.pack()


def unwrap(ob, margin=0.003):
    me = ob.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    select_only(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.uv.pack_islands(rotate=True, margin=margin, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def reduce(ob, target):
    select_only(ob)
    tris0 = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if ob.data.shape_keys:
        ob.shape_key_clear()
    dec = ob.modifiers.new("decimate", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = target / tris0
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_move_to_index(modifier=dec.name, index=0)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    return tris0, sum(len(p.vertices) - 2 for p in ob.data.polygons)


def final_material(name, imgs, rough, metal=0.0, double=False, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = not double
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Specular IOR Level"].default_value = spec
    tc = node(nt, "ShaderNodeTexImage")
    tc.image = imgs["color"]
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    tn = node(nt, "ShaderNodeTexImage")
    tn.image = imgs["normal"]
    nm = node(nt, "ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if "rough" in imgs:
        # glTF의 metallicRoughness 텍스처는 G 채널을 거칠기로 읽는다
        tr = node(nt, "ShaderNodeTexImage")
        tr.image = imgs["rough"]
        sr = node(nt, "ShaderNodeSeparateColor")
        nt.links.new(tr.outputs["Color"], sr.inputs["Color"])
        nt.links.new(sr.outputs[1], bsdf.inputs["Roughness"])
    if "ao" in imgs:
        from io_scene_gltf2.blender.com.material_helpers import create_settings_group, get_gltf_node_name
        grp = bpy.data.node_groups.get(get_gltf_node_name()) or create_settings_group(get_gltf_node_name())
        g = node(nt, "ShaderNodeGroup")
        g.node_tree = grp
        ta = node(nt, "ShaderNodeTexImage")
        ta.image = imgs["ao"]
        sep = node(nt, "ShaderNodeSeparateColor")
        nt.links.new(ta.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs[0], g.inputs["Occlusion"])
    return m


# 원래의 재질은 이름을 바꿔 두어, 새로 만드는 재질이 같은 이름(tunic, leather, brass, hero-body)을 쓰게 한다.
for m in list(bpy.data.materials):
    if m.name in ("tunic", "leather", "brass", "trousers", "leggings", "shoes", "laces") or (m.name == "hero-body" and C["body_tris"]):
        m.name = m.name + "-src"

outdir = os.path.dirname(os.path.abspath(out))
stem = os.path.splitext(os.path.basename(out))[0]
os.makedirs(outdir, exist_ok=True)


def save_png(img, suffix):
    p = os.path.join(outdir, f"{stem}-{suffix}.png")
    img.filepath_raw = p
    img.file_format = "PNG"
    img.save()
    img.pack()


# 튜닉: 높은 튜닉을 복사해 두고 줄인다
t0 = time.time()
high = tunic.copy()
high.data = tunic.data.copy()
high.name = "tunic-high"
sc.collection.objects.link(high)
pm = cloth_material()
high.data.materials.clear()
high.data.materials.append(pm)
for p in high.data.polygons:
    p.use_smooth = True
tris0_t, tris_t = reduce(tunic, C["tunic_tris"])
for p in tunic.data.polygons:
    p.use_smooth = True
for a in ("d_trim", "ao"):
    if a in tunic.data.attributes:
        tunic.data.attributes.remove(tunic.data.attributes[a])
unwrap(tunic)
tmp = bpy.data.materials.new("tunic-bake")
tmp.use_nodes = True
tunic.data.materials.clear()
tunic.data.materials.append(tmp)
TS = C["tunic_size"]
timgs = {"color": new_image("tunic-color", TS, "sRGB"), "normal": new_image("tunic-normal", TS, "Non-Color"),
         "ao": new_image("tunic-ao", TS, "Non-Color")}
select_only(high, tunic, active=tunic)
for kind in ("color", "normal", "ao"):
    if kind == "ao" and not C["ao"]["on"]:
        timgs.pop("ao")
        continue
    do_bake(kind, [pm], [tmp], timgs[kind], True)
    save_png(timgs[kind], f"tunic-{kind}")
tunic.data.materials.clear()
tunic.data.materials.append(final_material("tunic", timgs, C["cloth"]["rough"], double=True, spec=C["cloth"]["spec"]))
bpy.data.objects.remove(high)
print(f"튜닉: 삼각형 {tris0_t} → {tris_t}, 그림 {TS} (색, 굴곡, AO), {time.time() - t0:.0f}초")

# 허리띠: 제 메시에 굽는다
t0 = time.time()
unwrap(belt, margin=0.006)
lm, bm_ = leather_material(), brass_material()
# materials.clear()는 면마다의 재질 번호(가죽 0, 놋쇠 1)도 0으로 되돌리므로, 저장했다가 다시 넣는다.
mat_idx = np.array([p.material_index for p in belt_me.polygons], np.int32)


def set_belt_materials(*mats):
    belt_me.materials.clear()
    for m in mats:
        belt_me.materials.append(m)
    belt_me.polygons.foreach_set("material_index", mat_idx)


set_belt_materials(lm, bm_)
BS = C["belt_size"]
bimgs = {"color": new_image("belt-color", BS, "sRGB"), "normal": new_image("belt-normal", BS, "Non-Color")}
select_only(belt)
for kind in ("color", "normal"):
    do_bake(kind, [lm, bm_], [lm, bm_], bimgs[kind], False)
    save_png(bimgs[kind], f"belt-{kind}")
set_belt_materials(final_material("leather", bimgs, C["leather"]["rough"]),
                   final_material("brass", bimgs, C["brass"]["rough"], metal=1.0))
print(f"허리띠의 면: 가죽 {int((mat_idx == 0).sum())}, 놋쇠 {int((mat_idx == 1).sum())}")
tris_b = sum(len(p.vertices) - 2 for p in belt_me.polygons)
print(f"허리띠: 삼각형 {tris_b}, 그림 {BS}, {time.time() - t0:.0f}초")

# 바지와 각반: 높은 바지를 복사해 두고 줄여서 굽는다
tris_tr = 0


def trousers_material():
    wc = C["wool"]
    m, nt, k = bake_material("trousers-procedural")
    pos = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    z = node(nt, "ShaderNodeSeparateXYZ")
    put(z.inputs[0], pos)
    zz = z.outputs["Z"]
    top = LGW["legging"]["top"]
    is_tr = smooth(nt, zz, top - 0.0008, top + 0.0008)               # 1: 바지, 0: 각반
    is_top = smooth(nt, zz, top - wc["top_w"] - 0.0015, top - wc["top_w"] + 0.0015)  # 각반의 위 끝의 단
    leg = lerp(nt, is_top, lin(wc["grey"]), lin(wc["top"]))
    base = lerp(nt, is_tr, leg, lin(wc["brown"]))
    # 띠의 위상 f (0: 띠의 아래 끝, 1로 갈수록 위로). 아래 끝 바로 밑(f가 1에 가까운 곳)은 그늘, 아래 끝은 밝은 테
    ang = math_op(nt, "ARCTAN2", attr(nt, "wrap_s"), attr(nt, "wrap_c"))
    f = math_op(nt, "FLOORED_MODULO", math_op(nt, "DIVIDE", ang, 2 * math.pi), 1.0)
    shade = math_op(nt, "MULTIPLY", smooth(nt, f, 1 - wc["edge_w"], 1.0, 1.0, wc["edge_dark"]),
                    smooth(nt, f, 0.0, wc["rim_w"], wc["rim_light"], 1.0))
    on_wrap = math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", 1.0, is_tr), math_op(nt, "SUBTRACT", 1.0, is_top))
    shade = math_op(nt, "ADD", 1.0, math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", shade, 1.0), on_wrap))
    fine = noise(nt, pos, wc["fine"]["scale"], detail=3.0, rough=0.6)
    mid = noise(nt, pos, wc["mid"]["scale"], detail=2.0, rough=0.5)
    mot = math_op(nt, "ADD", math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", fine, 0.5), wc["fine"]["amp"], 1.0),
                  math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", mid, 0.5), wc["mid"]["amp"]))
    col = vec_op(nt, "SCALE", base, scale=math_op(nt, "MULTIPLY", mot, shade))
    put(k["emit"].inputs["Color"], col)
    put(k["bump"].inputs["Height"], math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", fine, 0.5), 2 * wc["bump_fine"]))
    put(k["bsdf"].inputs["Base Color"], col)
    k["bsdf"].inputs["Roughness"].default_value = wc["rough"]
    k["bsdf"].inputs["Specular IOR Level"].default_value = wc["spec"]
    ao_emit = node(nt, "ShaderNodeEmission", name="ao_emit")
    put(ao_emit.inputs["Color"], vec_op(nt, "SCALE", (1.0, 1.0, 1.0), scale=attr(nt, "ao")))
    return m


if trousers is not None:
    t0 = time.time()
    aot = vertex_ao(trousers, (trousers,), C["wool"]["ao_dist"]) if C["ao"]["on"] else np.ones(len(trousers.data.vertices))
    a = trousers.data.attributes.new("ao", "FLOAT", "POINT")
    a.data.foreach_set("value", aot.astype(np.float32))
    thigh = trousers.copy()
    thigh.data = trousers.data.copy()
    thigh.name = "trousers-high"
    sc.collection.objects.link(thigh)
    tpm = trousers_material()
    thigh.data.materials.clear()
    thigh.data.materials.append(tpm)
    for p in thigh.data.polygons:
        p.use_smooth = True
    tris0_tr, tris_tr = reduce(trousers, C["trousers_tris"])
    for p in trousers.data.polygons:
        p.use_smooth = True
    for a_ in ("ao", "wrap_c", "wrap_s"):
        if a_ in trousers.data.attributes:
            trousers.data.attributes.remove(trousers.data.attributes[a_])
    unwrap(trousers)
    tmpt = bpy.data.materials.new("trousers-bake")
    tmpt.use_nodes = True
    trousers.data.materials.clear()
    trousers.data.materials.append(tmpt)
    RS = C["trousers_size"]
    trimgs = {"color": new_image("trousers-color", RS, "sRGB"), "normal": new_image("trousers-normal", RS, "Non-Color"),
              "ao": new_image("trousers-ao", RS, "Non-Color")}
    select_only(thigh, trousers, active=trousers)
    for kind in ("color", "normal", "ao"):
        if kind == "ao" and not C["ao"]["on"]:
            trimgs.pop("ao")
            continue
        do_bake(kind, [tpm], [tmpt], trimgs[kind], True)
        save_png(trimgs[kind], f"trousers-{kind}")
    trousers.data.materials.clear()
    trousers.data.materials.append(final_material("trousers", trimgs, C["wool"]["rough"], double=True, spec=C["wool"]["spec"]))
    bpy.data.objects.remove(thigh)
    print(f"바지: 삼각형 {tris0_tr} → {tris_tr}, 그림 {RS} (색, 굴곡, AO), {time.time() - t0:.0f}초")

# 신발: 높은 신발(끈 포함)을 복사해 두고, 끈을 뺀 신발을 줄여서 굽는다
tris_sh = 0


def shoe_frames(ob):
    """신발마다 발의 축. 바닥 가까이(3 cm 아래)의 꼭짓점의 주성분이 축이고, 앞(-Y)을 향하게 한다.
    heel은 축 위의 가장 뒤의 점, L은 발꿈치에서 앞코까지의 길이, lat은 바깥을 향한 가로 방향이다."""
    co = np.array([v.co for v in ob.data.vertices])
    out = {}
    for side, sg in (("L", 1), ("R", -1)):
        p_ = co[(sg * co[:, 0] > 0) & (co[:, 2] < 0.03)][:, :2]
        m_ = p_.mean(0)
        ax = np.linalg.eigh(np.cov((p_ - m_).T))[1][:, -1]
        if ax[1] > 0:
            ax = -ax
        lat = np.array([-ax[1], ax[0]])
        if sg * lat[0] < 0:
            lat = -lat
        t = (p_ - m_) @ ax
        out[side] = dict(heel=m_ + ax * t.min(), ax=ax, lat=lat, L=float(t.max() - t.min()))
    return out


def mixf(nt, f, a, b):
    """f가 0이면 a, 1이면 b (실수)"""
    return math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", b, a), f, a)


def window(nt, v, lo, hi, edge):
    """v가 lo에서 hi 사이일 때 1, 바깥으로 edge만큼 부드럽게 줄어든다"""
    return math_op(nt, "MULTIPLY", smooth(nt, v, lo - edge, lo + edge, 0.0, 1.0), smooth(nt, v, hi - edge, hi + edge, 1.0, 0.0))


def shoe_material():
    hc = C["shoe"]
    m, nt, k = bake_material("shoe-procedural")
    pos = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    xyz = node(nt, "ShaderNodeSeparateXYZ")
    put(xyz.inputs[0], pos)
    x, z = xyz.outputs["X"], xyz.outputs["Z"]
    grain = noise(nt, pos, hc["grain"]["scale"], detail=4.0, rough=0.6)
    mottle = noise(nt, pos, hc["mottle"]["scale"], detail=3.0, rough=0.55)
    mot = math_op(nt, "ADD", math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", grain, 0.5), hc["grain"]["amp"], 1.0),
                  math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", mottle, 0.5), hc["mottle"]["amp"]))
    def wide(scale, detail=2.0, rough=0.5, lo=0.3, hi=0.7):
        """노이즈를 -1~1로 넓힌다"""
        return smooth(nt, noise(nt, pos, scale, detail=detail, rough=rough), lo, hi, -1.0, 1.0)
    tone = wide(hc["tone"]["scale"])
    mot = math_op(nt, "MULTIPLY", mot, math_op(nt, "MULTIPLY_ADD", tone, hc["tone"]["amp"], 1.0))
    oc = hc["oil"]
    oil = smooth(nt, noise(nt, pos, oc["scale"], detail=3.0, rough=0.55), oc["cut"][0], oc["cut"][1], 0.0, 1.0)
    mot = math_op(nt, "MULTIPLY", mot, math_op(nt, "MULTIPLY_ADD", oil, -oc["dark"], 1.0))
    top = SHJ["sole_z"] + hc["sole_h"]
    is_sole = smooth(nt, z, top - hc["aa"], top + hc["aa"], 1.0, 0.0)
    welt = smooth(nt, math_op(nt, "ABSOLUTE", math_op(nt, "SUBTRACT", z, top + hc["welt_w"])), hc["welt_w"] * 0.4, hc["welt_w"], 1.0, 0.0)
    # 끈을 꿴 터진 곳: 발목의 가운데를 지나 끈의 방향(d)을 품은 수직면에 가까운 앞쪽의 가는 줄
    left = smooth(nt, x, -0.001, 0.001, 0.0, 1.0)
    line = None
    for side, info in SHJ["slit"].items():
        c, d = info["c"], info["d"]
        rel = vec_op(nt, "SUBTRACT", pos, (c[0], c[1], 0.0))
        across = math_op(nt, "ABSOLUTE", vec_op(nt, "DOT_PRODUCT", rel, (-d[1], d[0], 0.0)))
        front = smooth(nt, vec_op(nt, "DOT_PRODUCT", rel, (d[0], d[1], 0.0)), 0.005, 0.015, 0.0, 1.0)
        l_ = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", smooth(nt, across, hc["slit_w"] * 0.4, hc["slit_w"], 1.0, 0.0), front),
                     smooth(nt, z, info["z0"], info["z0"] + 0.003, 0.0, 1.0))
        l_ = math_op(nt, "MULTIPLY", l_, left if side == "L" else math_op(nt, "SUBTRACT", 1.0, left))
        line = l_ if line is None else math_op(nt, "ADD", line, l_)
    dmin = None
    for side, info in SHJ["slit"].items():
        for e in info["eyelets"]:
            dd = vec_op(nt, "LENGTH", vec_op(nt, "SUBTRACT", pos, tuple(e)))
            dmin = dd if dmin is None else math_op(nt, "MINIMUM", dmin, dd)
    eye = smooth(nt, dmin, hc["eyelet_r"] * 0.6, hc["eyelet_r"], 1.0, 0.0)
    shade = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", welt, -(1 - hc["welt_dark"]), 1.0),
                    math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", line, -(1 - hc["slit_dark"]), 1.0),
                            math_op(nt, "MULTIPLY_ADD", eye, -(1 - hc["eyelet_dark"]), 1.0)))
    # 길든 가죽: 발의 축으로 잰 자리(u, 발꿈치 0 ~ 앞코 1)에 주름, 닳음, 흙을 둔다
    FR = shoe_frames(shoes)
    nrm = node(nt, "ShaderNodeNewGeometry").outputs["Normal"]
    nxyz = node(nt, "ShaderNodeSeparateXYZ")
    put(nxyz.inputs[0], nrm)
    nz = nxyz.outputs["Z"]
    side_v = {}
    for side in ("L", "R"):
        f = FR[side]
        rel = vec_op(nt, "SUBTRACT", pos, (float(f["heel"][0]), float(f["heel"][1]), 0.0))
        side_v[side] = (math_op(nt, "MULTIPLY", vec_op(nt, "DOT_PRODUCT", rel, (float(f["ax"][0]), float(f["ax"][1]), 0.0)), 1.0 / f["L"]),
                        vec_op(nt, "DOT_PRODUCT", nrm, (float(f["ax"][0]), float(f["ax"][1]), 0.0)))
    u = mixf(nt, left, side_v["R"][0], side_v["L"][0])
    fwd = mixf(nt, left, side_v["R"][1], side_v["L"][1])
    Lm = 0.5 * (FR["L"]["L"] + FR["R"]["L"])
    cz = hc["crease"]

    def lines(phase, sharp):
        """sin의 꼭대기를 가는 줄로. sharp가 1에 가까울수록 가늘다."""
        return smooth(nt, math_op(nt, "SINE", phase), sharp, 1.0, 0.0, 1.0)

    def breakup(scale):
        return smooth(nt, noise(nt, pos, scale, detail=2.0, rough=0.5), 0.38, 0.62, 0.0, 1.0)

    def fade(scale):
        """주름의 세기를 자리마다 0.25~1로 바꾼다"""
        return smooth(nt, noise(nt, pos, scale, detail=2.0, rough=0.5), 0.35, 0.65, 0.25, 1.0)
    upper = math_op(nt, "SUBTRACT", 1.0, is_sole)
    # 발볼 위의 넓은 접힘: 위를 향한 면에서, 발의 축에 가로로. 가로로 벗어날수록 발꿈치 쪽으로 휜다.
    latv = {}
    for side in ("L", "R"):
        f = FR[side]
        rel = vec_op(nt, "SUBTRACT", pos, (float(f["heel"][0]), float(f["heel"][1]), 0.0))
        latv[side] = vec_op(nt, "DOT_PRODUCT", rel, (float(f["lat"][0]), float(f["lat"][1]), 0.0))
    lat_c = mixf(nt, left, latv["R"], latv["L"])
    arc = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", lat_c, lat_c), cz["vamp_arc"])
    along = math_op(nt, "ADD", math_op(nt, "MULTIPLY", u, Lm), arc)
    ph_v = math_op(nt, "ADD", math_op(nt, "MULTIPLY", along, 2 * math.pi / cz["vamp_period"]),
                   math_op(nt, "MULTIPLY", wide(9.0), 2.0))
    reg_v = math_op(nt, "MULTIPLY", window(nt, u, cz["vamp"][0], cz["vamp"][1], 0.05),
                    math_op(nt, "MULTIPLY", smooth(nt, nz, 0.2, 0.6), smooth(nt, z, 0.018, 0.035)))
    c_v = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", lines(ph_v, 0.25), reg_v), fade(15.0))
    # 그 위의 가는 줄: 드문드문 끊긴다
    ph_f = math_op(nt, "ADD", math_op(nt, "MULTIPLY", along, 2 * math.pi / cz["fine_period"]),
                   math_op(nt, "MULTIPLY", wide(30.0), 2.5))
    c_f = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", lines(ph_f, 0.75), reg_v), breakup(26.0))
    # 발목 앞의 비스듬한 주름: 앞을 향한 면에서
    tl = math.radians(cz["instep_tilt"])
    ph_i = math_op(nt, "ADD", math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", u, Lm * math.sin(tl), math_op(nt, "MULTIPLY", z, math.cos(tl))),
                                      2 * math.pi / cz["instep_period"]),
                   math_op(nt, "MULTIPLY", noise(nt, pos, 30.0, detail=2.0, rough=0.5), 3.0))
    reg_i = math_op(nt, "MULTIPLY", window(nt, u, cz["instep"][0], cz["instep"][1], 0.04),
                    math_op(nt, "MULTIPLY", window(nt, z, 0.055, 0.11, 0.012), smooth(nt, fwd, 0.05, 0.35)))
    c_i = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", lines(ph_i, 0.3), reg_i), fade(14.0))
    # 목의 얕은 가로 주름
    ph_s = math_op(nt, "ADD", math_op(nt, "MULTIPLY", z, 2 * math.pi / cz["shaft_period"]),
                   math_op(nt, "MULTIPLY", noise(nt, pos, 18.0, detail=2.0, rough=0.5), 4.0))
    reg_s = math_op(nt, "MULTIPLY", window(nt, z, 0.085, 0.15, 0.015), math_op(nt, "SUBTRACT", 1.0, reg_i))
    c_s = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", lines(ph_s, 0.2), reg_s), fade(10.0))
    crease = math_op(nt, "MULTIPLY", math_op(nt, "MINIMUM", math_op(nt, "ADD", c_v, c_i), 1.0), upper)
    shaft_c = math_op(nt, "MULTIPLY", c_s, upper)
    fine_c = math_op(nt, "MULTIPLY", c_f, upper)
    # 닳은 앞코와 뒤축
    wc = hc["wear"]
    patch = smooth(nt, noise(nt, pos, 14.0, detail=3.0, rough=0.55), 0.3, 0.7, 0.3, 1.0)
    w_toe = smooth(nt, u, wc["toe"][0], wc["toe"][1])
    w_heel = math_op(nt, "MULTIPLY", smooth(nt, u, wc["heel"][0], wc["heel"][1]), smooth(nt, z, wc["heel_z"], wc["heel_z"] * 0.5))
    wear = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", math_op(nt, "MAXIMUM", w_toe, math_op(nt, "MULTIPLY", w_heel, 0.6)), patch), upper)
    # 밑창 위의 흙
    dc = hc["dirt"]
    dirt = math_op(nt, "MULTIPLY", smooth(nt, z, top + dc["h"], top + dc["h"] * 0.3),
                   smooth(nt, noise(nt, pos, 20.0, detail=3.0, rough=0.6), 0.25, 0.75, 0.5, 1.0))
    rb = hc["rub"]
    rub = math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY", smooth(nt, nz, rb["nz"][0], rb["nz"][1]), smooth(nt, u, 0.45, 0.7)), upper)
    look = math_op(nt, "MULTIPLY_ADD", rub, rb["light"], 1.0)
    look = math_op(nt, "MULTIPLY", look, math_op(nt, "MULTIPLY_ADD", fine_c, -cz["dark"], 1.0))
    look = math_op(nt, "MULTIPLY", look, math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", crease, -cz["dark"], 1.0),
                                                 math_op(nt, "MULTIPLY_ADD", shaft_c, -0.5 * cz["dark"], 1.0)))
    look = math_op(nt, "MULTIPLY", look, math_op(nt, "MULTIPLY", math_op(nt, "MULTIPLY_ADD", wear, wc["light"], 1.0),
                                                 math_op(nt, "MULTIPLY_ADD", dirt, -dc["dark"], 1.0)))
    leather = lerp(nt, is_sole, vec_op(nt, "SCALE", lin(hc["color"]), scale=mot), vec_op(nt, "SCALE", lin(hc["sole"]), scale=mot))
    leather = vec_op(nt, "SCALE", leather, scale=math_op(nt, "MULTIPLY", shade, look))
    is_lace = smooth(nt, attr(nt, "part"), 0.4, 0.6, 0.0, 1.0)
    lace = vec_op(nt, "SCALE", lin(hc["lace"]), scale=math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", grain, 0.5), 0.3, 1.0))
    col = lerp(nt, is_lace, leather, lace)
    put(k["emit"].inputs["Color"], col)
    h = math_op(nt, "ADD", math_op(nt, "MULTIPLY", math_op(nt, "SUBTRACT", grain, 0.5), 2 * hc["bump_grain"]),
                math_op(nt, "MULTIPLY", math_op(nt, "ADD", line, eye), -0.0004))
    h = math_op(nt, "ADD", h, math_op(nt, "ADD", math_op(nt, "MULTIPLY", crease, -cz["depth"]),
                                      math_op(nt, "MULTIPLY", shaft_c, -cz["shaft_depth"])))
    h = math_op(nt, "ADD", h, math_op(nt, "ADD", math_op(nt, "MULTIPLY", fine_c, -cz["fine_depth"]),
                                      math_op(nt, "MULTIPLY", wide(hc["pebble"]["scale"], detail=3.0, rough=0.6), hc["pebble"]["amp"])))
    put(k["bump"].inputs["Height"], math_op(nt, "MULTIPLY", h, math_op(nt, "SUBTRACT", 1.0, is_lace)))
    put(k["bsdf"].inputs["Base Color"], col)
    # 거칠기: 무광의 가죽에 결, 얼룩, 주름(거칠게), 닳음(덜 거칠게), 흙(거칠게)
    r = math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", grain, 0.5), 2 * hc["rough_grain"], hc["rough"])
    r = math_op(nt, "MULTIPLY_ADD", math_op(nt, "SUBTRACT", mottle, 0.5), -2 * hc["rough_mottle"], r)
    r = math_op(nt, "MULTIPLY_ADD", math_op(nt, "ADD", crease, shaft_c), cz["rough"], r)
    r = math_op(nt, "MULTIPLY_ADD", wear, wc["rough"], r)
    r = math_op(nt, "MULTIPLY_ADD", dirt, dc["rough"], r)
    r = math_op(nt, "MULTIPLY_ADD", oil, oc["rough"], r)
    r = math_op(nt, "MINIMUM", math_op(nt, "MAXIMUM", r, hc["rough_range"][0]), hc["rough_range"][1])
    r = mixf(nt, is_sole, r, hc["sole_rough"])
    r = mixf(nt, is_lace, r, hc["lace_rough"])
    put(k["bsdf"].inputs["Roughness"], r)
    k["bsdf"].inputs["Specular IOR Level"].default_value = hc["spec"]
    rough_emit = node(nt, "ShaderNodeEmission", name="rough_emit")
    put(rough_emit.inputs["Color"], vec_op(nt, "SCALE", (1.0, 1.0, 1.0), scale=r))
    ao_emit = node(nt, "ShaderNodeEmission", name="ao_emit")
    put(ao_emit.inputs["Color"], vec_op(nt, "SCALE", (1.0, 1.0, 1.0), scale=attr(nt, "ao")))
    return m


if shoes is not None:
    t0 = time.time()
    shigh = shoes.copy()
    shigh.data = shoes.data.copy()
    shigh.name = "shoes-high"
    sc.collection.objects.link(shigh)
    aos = vertex_ao(shigh, (shigh,), C["shoe"]["ao_dist"]) if C["ao"]["on"] else np.ones(len(shigh.data.vertices))
    a = shigh.data.attributes.new("ao", "FLOAT", "POINT")
    a.data.foreach_set("value", aos.astype(np.float32))
    spm = shoe_material()
    shigh.data.materials.clear()
    shigh.data.materials.append(spm)
    # 낮은 신발: 끈의 면을 지우고 줄인다
    bm_s = bmesh.new()
    bm_s.from_mesh(shoes.data)
    bmesh.ops.delete(bm_s, geom=[f for f in bm_s.faces if f.material_index == 1], context="FACES")
    bmesh.ops.delete(bm_s, geom=[v for v in bm_s.verts if not v.link_faces], context="VERTS")
    bm_s.to_mesh(shoes.data)
    bm_s.free()
    if "part" in shoes.data.attributes:
        shoes.data.attributes.remove(shoes.data.attributes["part"])
    tris0_sh, tris_sh = reduce(shoes, C["shoes_tris"])
    for p in shoes.data.polygons:
        p.use_smooth = True
    unwrap(shoes)
    tmps = bpy.data.materials.new("shoes-bake")
    tmps.use_nodes = True
    shoes.data.materials.clear()
    shoes.data.materials.append(tmps)
    SS = C["shoes_size"]
    simgs = {"color": new_image("shoes-color", SS, "sRGB"), "normal": new_image("shoes-normal", SS, "Non-Color"),
             "ao": new_image("shoes-ao", SS, "Non-Color"), "rough": new_image("shoes-rough", SS, "Non-Color")}
    select_only(shigh, shoes, active=shoes)
    for kind in ("color", "normal", "ao", "rough"):
        if kind == "ao" and not C["ao"]["on"]:
            simgs.pop("ao")
            continue
        do_bake(kind, [spm], [tmps], simgs[kind], True)
        save_png(simgs[kind], f"shoes-{kind}")
    shoes.data.materials.clear()
    shoes.data.materials.append(final_material("shoes", simgs, C["shoe"]["rough"], double=True, spec=C["shoe"]["spec"]))
    bpy.data.objects.remove(shigh)
    print(f"신발: 삼각형 {tris0_sh} → {tris_sh} (끈은 텍스처로), 그림 {SS} (색, 굴곡, AO, 거칠기), {time.time() - t0:.0f}초")

# 몸
tris0_b = tris_body = sum(len(p.vertices) - 2 for p in body.data.polygons)
if C["body_tris"] and tris0_b > C["body_tris"]:
    t0 = time.time()
    bhigh = body.copy()
    bhigh.data = body.data.copy()
    bhigh.name = "body-high"
    sc.collection.objects.link(bhigh)
    tris0_b, tris_body = reduce(body, C["body_tris"])
    unwrap(body, margin=0.004)
    rough = bhigh.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
    tmpb = bpy.data.materials.new("body-bake")
    tmpb.use_nodes = True
    body.data.materials.clear()
    body.data.materials.append(tmpb)
    BZ = C["body_size"]
    bo = {"color": new_image("hero-body-color", BZ, "sRGB"), "normal": new_image("hero-body-normal", BZ, "Non-Color")}
    select_only(bhigh, body, active=body)
    for kind in ("color", "normal"):
        target_node(tmpb, bo[kind])
        if kind == "color":
            bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                                cage_extrusion=C["cage"], max_ray_distance=C["ray"], margin=8)
        else:
            bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", use_selected_to_active=True,
                                cage_extrusion=C["cage"], max_ray_distance=C["ray"], margin=8)
        bo[kind].pack()
    body.data.materials.clear()
    body.data.materials.append(final_material("hero-body", bo, rough))
    bpy.data.objects.remove(bhigh)
    print(f"몸: 삼각형 {tris0_b} → {tris_body}, 그림 {BZ}, {time.time() - t0:.0f}초")

if os.environ.get("SAVE_BLEND"):
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])

for t in rig.animation_data.nla_tracks:
    t.mute = False
select_only(*[o for o in (body, tunic, belt, trousers, shoes) if o is not None], rig, active=rig)
bpy.ops.export_scene.gltf(
    filepath=out,
    export_format="GLB",
    use_selection=True,
    export_apply=False,
    export_skins=True,
    export_all_influences=False,
    export_def_bones=False,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
    export_force_sampling=True,
    export_frame_range=False,
    export_anim_slide_to_zero=True,
    export_image_format="AUTO",
    export_yup=True,
)
size = os.path.getsize(out)
print(f"{out}: 몸 {tris_body}, 튜닉 {tris_t}, 허리띠 {tris_b}, 바지 {tris_tr}, 신발 {tris_sh} 삼각형 "
      f"(합 {tris_body + tris_t + tris_b + tris_tr + tris_sh}), "
      f"뼈 {len(rig.data.bones)}, 동작 {[t.name for t in rig.animation_data.nla_tracks]}, {size / 1e6:.2f} MB, "
      f"모두 {time.time() - t_start:.0f}초")
