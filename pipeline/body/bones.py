"""bones.py: 맞춘 몸(shape.npz)에 게임의 뼈대를 세우고 가중치를 준다.

쓰는 법: python3 pipeline/body/bones.py pipeline/body/lady.json <작업 폴더>   (shape.py를 먼저 돌린다)
결과: <작업 폴더>/bones.npz (뼈의 이름, 부모, 쉬는 자세(세계 좌표의 4x4), 점마다 뼈 4개와 가중치, 머리카락과 속눈썹의 가중치),
      bones.jpg (T 자세에 뼈를 겹친 그림)

- 뼈의 이름과 부모: 게임과 머리카락이 이름으로 찾으므로 0.1.102의 것을 쓴다. 치마의 뼈는 옷이 없어서 뺀다.
- 몸의 뼈의 자리: 바탕 메시의 뼈 163개를 shape.py가 메시와 같은 변환으로 옮긴 머리와 꼬리에서 고른다 (BONES).
- 머리, 목, 눈꺼풀, 머리카락의 뼈: 0.1.102의 쉬는 자세를 그대로 쓴다 (머리카락과 얼굴의 가중치가 그 뼈에 묶여 있다).
- 가중치: 바탕 메시(MakeHuman)의 사람이 칠한 가중치를 게임의 뼈로 모은다 (WEIGHTS). 머리(얼굴)의 점은 0.1.102의 가중치를 쓰고,
  목과 몸 사이는 몇 고리에 걸쳐 고르게 잇는다.
- 뼈의 축: y는 머리에서 꼬리로, z는 앞(-y). 뼈가 앞뒤로 누우면(발, 발가락) z는 위.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import sparse

sys.path.insert(0, os.path.dirname(__file__))
import common as C
from shape import Template

# 게임의 뼈: (머리, 꼬리). 값은 바탕 메시의 뼈 이름과 "h"(머리) 또는 "t"(꼬리). Claude가 정했다
BONES = {
    "hips": (("spine05", "h"), ("spine04", "h")),
    "spine": (("spine04", "h"), ("spine02", "h")),
    "chest": (("spine02", "h"), ("spine01", "h")),
    "upper_chest": (("spine01", "h"), None),                     # 꼬리는 0.1.102의 목의 머리
    "shoulder.S": (("clavicle.S", "h"), ("upperarm01.S", "h")),
    "upper_arm.S": (("upperarm01.S", "h"), ("lowerarm01.S", "h")),
    "upper_arm_twist.S": (("upperarm02.S", "h"), ("lowerarm01.S", "h")),
    "forearm.S": (("lowerarm01.S", "h"), ("wrist.S", "h")),
    "forearm_twist.S": (("lowerarm02.S", "h"), ("wrist.S", "h")),
    "hand.S": (("wrist.S", "h"), ("finger3-1.S", "h")),
    "thigh.S": (("upperleg01.S", "h"), ("lowerleg01.S", "h")),
    "shin.S": (("lowerleg01.S", "h"), ("foot.S", "h")),
    "foot.S": (("foot.S", "h"), ("toe2-1.S", "h")),
    "toe.S": (("toe2-1.S", "h"), ("toe2-3.S", "t")),
}
for k, f in enumerate(("thumb", "index", "middle", "ring", "pinky")):
    for j in (1, 2, 3):
        BONES["%s.0%d.S" % (f, j)] = (("finger%d-%d.S" % (k + 1, j), "h"), ("finger%d-%d.S" % (k + 1, j), "t"))

# 바탕 메시의 뼈(이름의 앞부분) → 게임의 뼈. 위에서부터 처음 맞는 것. 어깨의 shoulder01은 빗장뼈와 위팔에 반씩 나눈다. Claude가 정했다
WEIGHTS = [
    ("shoulder01", {"shoulder": 0.5, "upper_arm": 0.5}), ("clavicle", {"shoulder": 1}), ("upperarm01", {"upper_arm": 1}),
    ("upperarm02", {"upper_arm_twist": 1}), ("lowerarm01", {"forearm": 1}), ("lowerarm02", {"forearm_twist": 1}),
    ("wrist", {"hand": 1}), ("metacarpal", {"hand": 1}),
    ("finger1-", {"thumb.0": 1}), ("finger2-", {"index.0": 1}), ("finger3-", {"middle.0": 1}), ("finger4-", {"ring.0": 1}), ("finger5-", {"pinky.0": 1}),
    ("upperleg", {"thigh": 1}), ("lowerleg", {"shin": 1}), ("foot", {"foot": 1}), ("toe", {"toe": 1}),
    ("breast", {"upper_chest": 1}), ("spine01", {"upper_chest": 1}), ("spine02", {"chest": 1}), ("spine03", {"spine": 1}), ("spine04", {"spine": 1}),
    ("spine05", {"hips": 1}), ("pelvis", {"hips": 1}), ("root", {"hips": 1}), ("neck", {"neck": 1}),
]
KEEP = ("head", "neck", "lid.L", "lid.R")                         # 0.1.102의 쉬는 자세를 그대로 쓰는 뼈 (hair.*도)
SEAM_RINGS = 3                                                     # 얼굴의 가중치와 몸의 가중치를 잇는 고리의 수


def side_name(pattern, s): return pattern.replace(".S", "." + s)


def frame(h, t, up_hint=None):
    """머리 h에서 꼬리 t로 y축, 앞(-y)을 z축으로 하는 4x4. 뼈가 앞뒤로 누우면 z는 위"""
    y = (t - h) / max(np.linalg.norm(t - h), 1e-9); f = np.array([0, -1.0, 0])
    if abs(y @ f) > 0.7: f = np.array([0, 0, 1.0])
    z = f - (f @ y) * y; z /= np.linalg.norm(z); x = np.cross(y, z)
    M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, y, z, h; return M


def skeleton(head, sh, tp):
    """게임의 뼈: 이름, 부모, 쉬는 자세(세계 좌표 4x4, 머리의 좌표계 m)"""
    keep = [i for i, n in enumerate(head.names) if not n.startswith("skirt.")]
    names = [head.names[i] for i in keep]; old = {head.names[i]: i for i in keep}
    parent = np.array([names.index(head.names[head.parent[old[n]]]) if head.parent[old[n]] >= 0 else -1 for n in names])
    H, T = sh["bone_heads"], sh["bone_tails"]; mh = {b: i for i, b in enumerate(tp.bones)}
    def pt(ref): return (H if ref[1] == "h" else T)[mh[ref[0]]]
    rest = np.zeros((len(names), 4, 4)); length = np.zeros(len(names))
    for i, n in enumerate(names):
        if n in KEEP or n.startswith("hair."):
            rest[i] = head.rest[old[n]]; continue
        if n == "root":
            rest[i] = np.eye(4); rest[i][:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]; rest[i][:3, 3] = [0, 0, float(sh["floor"])]; continue
        s = n[-1] if n[-2:] in (".L", ".R") else None
        key = n[:-2] + ".S" if s else n; a, b = BONES[key]
        h = pt((side_name(a[0], s), a[1])) if s else pt(a)
        t = head.rest[old["neck"]][:3, 3] if b is None else (pt((side_name(b[0], s), b[1])) if s else pt(b))
        rest[i] = frame(h, t)
    return names, parent, rest


def weights(names, tp, head, tris):
    """바탕 메시의 가중치를 게임의 뼈로 모으고, 얼굴은 0.1.102의 가중치로 둔다. 반환: 점마다 (뼈, 가중치)의 조밀한 행렬"""
    n = len(tp.v); W = np.zeros((n, len(names)))
    for i, b in enumerate(tp.bones):
        if not tp.W[:, i].any(): continue
        s = b[-2:] if b[-2:] in (".L", ".R") else ""
        rule = next((r for p, r in WEIGHTS if b.startswith(p)), {"head": 1})
        for g, f in rule.items():
            if g.endswith(".0"): g = g + b.split("-")[1][:1]      # finger2-3 → index.03
            W[:, names.index(g + s if g + s in names else g)] += f * tp.W[:, i]   # 가슴(breast.L)은 가운데 뼈로
    face = np.zeros(n, bool); face[np.unique(head.face_t[head.face_kind == 0])] = True; face |= ~tp.body
    Wh = np.zeros((n, len(names))); old = head.names
    j, w = head_weights(head)
    for k in range(4):
        cols = np.array([names.index(old[x]) if old[x] in names else -1 for x in j[:, k]])
        ok = cols >= 0; np.add.at(Wh, (np.nonzero(ok)[0], cols[ok]), w[ok, k])
    W[face] = Wh[face]
    # 얼굴과 몸 사이: 얼굴 쪽 고리부터 SEAM_RINGS 고리 동안 둘을 섞는다
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A = ((A + A.T) > 0).astype(float)
    ring = np.full(n, -1); ring[face] = 0; cur = face.copy()
    for r in range(1, SEAM_RINGS + 1):
        nxt = (A @ cur.astype(float) > 0) & (ring < 0); ring[nxt] = r; cur = nxt | cur
    for r in range(1, SEAM_RINGS + 1):
        m = ring == r; a = 1 - r / (SEAM_RINGS + 1)
        W[m] = a * Wh[m] + (1 - a) * W[m] if Wh[m].sum(1).min() > 0.5 else W[m]
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    return W, face


def head_weights(head):
    s = np.load(os.path.join(head.folder, "skin.npz")); return s["body.j"], s["body.w"]


def top4(W):
    j = np.argsort(-W, 1)[:, :4]; w = np.take_along_axis(W, j, 1); w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
    return j.astype(np.uint16), w.astype(np.float32)


def remap(head, names, part):
    """머리카락과 속눈썹의 가중치를 새 뼈의 번호로"""
    j, w = head.parts[part]["j"], head.parts[part]["w"]; lut = np.array([names.index(n) if n in names else 0 for n in head.names])
    return lut[j].astype(np.uint16), w.astype(np.float32)


def draw(V, tris, names, parent, rest, out):
    """T 자세의 앞과 옆에 뼈를 겹친 그림"""
    tiles = []
    for ax in (0, 1):
        im = C.shade(V, tris, ("front", "left")[ax], 900); d = ImageDraw.Draw(im); P = lambda p: C.shade_px(p, ("front", "left")[ax], 900)
        for i, n in enumerate(names):
            if parent[i] < 0 or n.startswith("hair."): continue
            a = P(rest[parent[i]][:3, 3]); b = P(rest[i][:3, 3]); d.line([tuple(a), tuple(b)], fill=(220, 40, 40), width=3)
            d.ellipse([b[0] - 4, b[1] - 4, b[0] + 4, b[1] + 4], fill=(30, 60, 200))
        tiles.append(im)
    o = Image.new("RGB", (sum(t.width for t in tiles), tiles[0].height), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    o.save(out, quality=88)


def main(cfg_path, out):
    cfg = C.config(cfg_path); sh = np.load(os.path.join(out, "shape.npz"))
    head = C.Head(C.at(cfg["head"]["from"])); tp = Template(C.at(cfg["shape"]["template"]))
    names, parent, rest = skeleton(head, sh, tp)
    W, face = weights(names, tp, head, sh["tris"])
    j, w = top4(W); lost = 1 - np.sort(W, 1)[:, -4:].sum(1)
    print("뼈 %d개, 가중치: 점마다 뼈 4개로 줄이며 버린 몫의 최대 %.3f, 얼굴의 점 %d개는 0.1.102의 가중치" % (len(names), lost.max(), face.sum()))
    parts = {p: remap(head, names, p) for p in C.HAIR_PARTS + ("lash",)}
    np.savez_compressed(os.path.join(out, "bones.npz"), names=np.array(names), parent=parent, rest=rest, j=j, w=w,
                        **{p + ".j": parts[p][0] for p in parts}, **{p + ".w": parts[p][1] for p in parts})
    draw(sh["v"], sh["tris"], names, parent, rest, os.path.join(out, "bones.jpg"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
