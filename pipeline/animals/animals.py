"""돼지와 양의 모델, 뼈대, 텍스처, 동작을 처음부터 만든다. (#23)

쓰는 법:
    python3 pipeline/animals/animals.py <out_dir> [sheep|pig]     # pipeline/results/animals

만드는 것 (<out_dir>):
- sheep.glb, pig.glb: 메시 하나와 뼈대, 동작 넷(idle 서 있기, walk 걷기, graze 풀 뜯기, graze_walk 고개를 숙이고 걷기). 텍스처는 넣지 않는다.
- sheep_col.png, sheep_nrm.png, pig_col.png, pig_nrm.png: 색(sRGB)과 노멀(OpenGL) 텍스처
- animals.json: 크기, 삼각형 수, 동작의 길이와 걷는 빠르기

방법: 몸을 부드럽게 이은 거리 함수(SDF)로 빚고, 그 겉면을 메시로 떠서 줄인다. 뼈의 가중치는 부위마다의 거리에서, 텍스처의 털과 곱슬은
펼친 텍셀의 3차원 자리에서 셈한다. 다른 사람의 모델이나 사진은 쓰지 않는다. 모양과 크기의 기준은 references/work-livestock.jpg다.
좌표는 glTF와 같다: x 왼쪽, y 위, z 앞. (Claude가 정한 결정)
"""
import json
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec  # noqa: E402

V = lambda *a: np.array(a, np.float32)


# ---------------------------------------------------------------- 거리 함수

def round_cone(p, a, b, r1, r2):
    a, b = V(*a), V(*b)
    ba = b - a
    l2 = float(ba @ ba)
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1 / l2
    pa = p - a
    y = pa @ ba
    z = y - l2
    q = pa * l2 - y[..., None] * ba
    x2 = (q * q).sum(-1)
    y2, z2 = y * y * l2, z * z * l2
    k = np.sign(rr) * rr * rr * x2
    d = (np.sqrt(np.maximum(x2 * a2 * il2, 0)) + y * rr) * il2 - r1
    c1 = np.sign(z) * a2 * z2 > k
    c2 = np.sign(y) * a2 * y2 < k
    d = np.where(c2, np.sqrt(np.maximum(x2 + y2, 0)) * il2 - r1, d)
    return np.where(c1, np.sqrt(np.maximum(x2 + z2, 0)) * il2 - r2, d).astype(np.float32)


def ellipsoid(p, c, r, axes=None):
    q = p - V(*c)
    if axes is not None:
        q = q @ np.asarray(axes, np.float32).T
    r = V(*r)
    k0 = np.sqrt(((q / r) ** 2).sum(-1))
    k1 = np.sqrt(((q / (r * r)) ** 2).sum(-1)) + 1e-9
    return (k0 * (k0 - 1) / k1).astype(np.float32)


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def part_sdf(pt, q):
    if pt["kind"] == "cone":
        return round_cone(q, pt["a"], pt["b"], pt["r1"], pt["r2"])
    return ellipsoid(q, pt["c"], pt["r"], pt.get("axes"))


def field(sp, p, parts=False):
    """p에서의 거리. parts이면 부위마다의 거리도 돌려준다. 좌우가 같아서 |x|로 접는다."""
    q = p.copy()
    q[..., 0] = np.abs(q[..., 0])
    acc, ds = None, []
    for pt in sp["parts"]:
        d = part_sdf(pt, q)
        ds.append(d)
        acc = d if acc is None else (smax(acc, -d, pt["k"]) if pt.get("cut") else smin(acc, d, pt["k"]))
    acc = smax(acc, -p[..., 1], 0.006)  # 발바닥은 평평하다
    return (acc, ds) if parts else acc


def grad(sp, p, e=0.002):
    g = np.stack([field(sp, p + V(*(e if i == j else 0 for j in range(3)))) - field(sp, p - V(*(e if i == j else 0 for j in range(3)))) for i in range(3)], -1)
    return g / np.maximum(np.linalg.norm(g, axis=-1, keepdims=True), 1e-9)


# ---------------------------------------------------------------- 노이즈

def _hash(i, seed):
    h = (i[..., 0].astype(np.int64) * 73856093) ^ (i[..., 1].astype(np.int64) * 19349663) ^ (i[..., 2].astype(np.int64) * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h ^ (h >> 16)) & 0xFFFFFF).astype(np.float32) / 0xFFFFFF


def noise(p, seed=0):
    i = np.floor(p).astype(np.int64)
    f = (p - i).astype(np.float32)
    f = f * f * (3 - 2 * f)
    out = 0
    for c in range(8):
        o = np.array([c & 1, (c >> 1) & 1, c >> 2])
        w = np.prod(np.where(o, f, 1 - f), -1)
        out = out + w * _hash(i + o, seed)
    return out


def fbm(p, seed=0, octaves=4):
    s, a, t = 0, 1.0, 0
    for o in range(octaves):
        s = s + a * noise(p * 2 ** o, seed + o * 17)
        t += a
        a *= 0.5
    return s / t


def worley(p, seed=0):
    """가장 가까운 칸 점과의 거리, 그 칸의 난수."""
    i = np.floor(p).astype(np.int64)
    best = np.full(p.shape[:-1], 9.0, np.float32)
    rid = np.zeros(p.shape[:-1], np.float32)
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                j = i + np.array([x, y, z])
                c = j + np.stack([_hash(j, seed + s) for s in (1, 2, 3)], -1)
                d = np.sqrt(((p - c) ** 2).sum(-1)).astype(np.float32)
                m = d < best
                best = np.where(m, d, best)
                rid = np.where(m, _hash(j, seed + 4), rid)
    return best, rid


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- 메시

def make_mesh(sp):
    from skimage.measure import marching_cubes
    lo, hi, h = V(*sp["lo"]), V(*sp["hi"]), sp["voxel"]
    n = np.ceil((hi - lo) / h).astype(int)
    ax = [lo[i] + h * np.arange(n[i]) for i in range(3)]
    vol = np.empty(n, np.float32)
    for i in range(0, n[0], 16):
        g = np.stack(np.meshgrid(ax[0][i:i + 16], ax[1], ax[2], indexing="ij"), -1).astype(np.float32)
        d = field(sp, g)
        if sp.get("lumps"):
            a, s = sp["lumps"]  # 큰 뭉치는 겉모양에도 넣는다
            m = np.abs(d) < 0.05
            pp = g[m]
            d[m] -= a * (noise(pp / s, 91) - 0.5) * 2 * coat(sp, pp)
        vol[i:i + 16] = d
    v, f, _, _ = marching_cubes(vol, 0.0)
    v = (v * h + lo).astype(np.float32)
    return decimate(sp, v, f[:, ::-1] if sp.get("flip") else f)


def coat(sp, p):
    """털이 긴 부위(1)와 짧은 털의 부위(0). 부위의 표(wool)에 따라 거리로 섞는다."""
    q = p.copy()
    q[..., 0] = np.abs(q[..., 0])
    a = np.full(p.shape[:-1], 9.0, np.float32)
    b = a.copy()
    for pt in sp["parts"]:
        if pt.get("cut"):
            continue
        d = part_sdf(pt, q)
        if pt.get("wool"):
            a = np.minimum(a, d)
        else:
            b = np.minimum(b, d)
    return step(-0.012, 0.012, b - a)


def decimate(sp, v, f):
    """머리와 발은 덜 줄이고 몸통은 더 줄인다. UV도 여기에서 편다."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("a")
    me.from_pydata(v.tolist(), [], f.tolist())
    me.update()
    ob = bpy.data.objects.new("a", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    vg = ob.vertex_groups.new(name="d")
    keep = np.zeros(len(v))
    for c, r in sp["detail"]:
        q = v.copy()
        q[:, 0] = np.abs(q[:, 0])
        keep = np.maximum(keep, 1 - step(r * 0.8, r * 1.3, np.linalg.norm(q - V(*c), axis=1)))
    w = 1 - sp.get("keep", 0.70) * keep
    for lv in np.unique(np.round(w, 1)):
        vg.add(np.nonzero(np.round(w, 1) == lv)[0].tolist(), float(lv), "REPLACE")
    md = ob.modifiers.new("d", "DECIMATE")
    md.ratio = sp["tris"] / len(f)
    md.vertex_group = "d"
    md.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier="d")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.006, area_weight=0.2)
    bpy.ops.object.mode_set(mode="OBJECT")
    me = ob.data
    me.calc_loop_triangles()
    P = np.array([x.co for x in me.vertices], np.float32)
    uv = me.uv_layers.active.data
    keyd, pos, uvs, idx = {}, [], [], []
    for t in me.loop_triangles:
        for li, vi in zip(t.loops, t.vertices):
            u = uv[li].uv
            k = (vi, round(u[0], 5), round(u[1], 5))
            if k not in keyd:
                keyd[k] = len(pos)
                pos.append(P[vi])
                uvs.append((u[0], u[1]))
            idx.append(keyd[k])
    return np.array(pos, np.float32), np.array(idx, np.int32).reshape(-1, 3), np.array(uvs, np.float32)


# ---------------------------------------------------------------- 뼈의 가중치

def skin(sp, p):
    _, ds = field(sp, p, parts=True)
    names = [b["name"] for b in sp["bones"]]
    W = np.zeros((len(p), len(names)), np.float32)
    d = np.stack([x if not pt.get("cut") else np.full_like(x, 9) for x, pt in zip(ds, sp["parts"])], 1)
    dm = d.min(1, keepdims=True)
    for j, pt in enumerate(sp["parts"]):
        if pt.get("cut"):
            continue
        w = np.exp(-(d[:, j] - dm[:, 0]) / pt.get("sigma", 0.018))
        b = pt["bone"]
        if isinstance(b, tuple):  # 두 뼈 사이를 부위의 축을 따라 나눈다: (a쪽 뼈, b쪽 뼈, 시작, 끝)
            a0, a1 = V(*pt["a"]), V(*pt["b"])
            q = p.copy()
            q[:, 0] = np.abs(q[:, 0])
            t = step(b[2], b[3], ((q - a0) @ (a1 - a0)) / float((a1 - a0) @ (a1 - a0)))
            pairs = [(b[0], w * (1 - t)), (b[1], w * t)]
        else:
            pairs = [(b, w)]
        for nm, ww in pairs:
            if nm in names:
                W[:, names.index(nm)] += ww
            else:
                for s, sg in (("L", 1), ("R", -1)):
                    W[:, names.index(nm + s)] += ww * step(-0.02, 0.02, p[:, 0] * sg)
    o = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, o, 1)
    w[w < 0.03 * w[:, :1]] = 0
    return o.astype(np.uint8), (w / w.sum(1, keepdims=True)).astype(np.float32)


# ---------------------------------------------------------------- 텍스처

def rasterize(pos, nrm, idx, uv, N):
    P = np.zeros((N, N, 3), np.float32)
    M = np.zeros((N, N, 3), np.float32)
    T = np.zeros((N, N, 3), np.float32)
    S = np.ones((N, N), np.float32)
    ok = np.zeros((N, N), bool)
    for t in idx:
        a, b, c = uv[t] * N - 0.5
        x0, x1 = int(max(np.floor(min(a[0], b[0], c[0])) - 1, 0)), int(min(np.ceil(max(a[0], b[0], c[0])) + 1, N - 1))
        y0, y1 = int(max(np.floor(min(a[1], b[1], c[1])) - 1, 0)), int(min(np.ceil(max(a[1], b[1], c[1])) + 1, N - 1))
        if x1 < x0 or y1 < y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        de = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(de) < 1e-9:
            continue
        w1 = ((X - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (Y - a[1])) / de
        w2 = ((b[0] - a[0]) * (Y - a[1]) - (X - a[0]) * (b[1] - a[1])) / de
        w0 = 1 - w1 - w2
        e = 1.2 / max(math.sqrt(abs(de)), 1.0)
        m = (w0 >= -e) & (w1 >= -e) & (w2 >= -e)
        m &= ~ok[y0:y1 + 1, x0:x1 + 1] | ((w0 >= 0) & (w1 >= 0) & (w2 >= 0))
        if not m.any():
            continue
        W = np.stack([w0, w1, w2], -1)[m]
        yy, xx = Y[m], X[m]
        P[yy, xx] = W @ pos[t]
        M[yy, xx] = W @ nrm[t]
        e1, e2 = pos[t[1]] - pos[t[0]], pos[t[2]] - pos[t[0]]
        d1, d2 = uv[t[1]] - uv[t[0]], uv[t[2]] - uv[t[0]]
        dd = d1[0] * d2[1] - d2[0] * d1[1]
        if abs(dd) > 1e-12:
            T[yy, xx] = (e1 * d2[1] - e2 * d1[1]) / dd
            S[yy, xx] = np.sign(dd)
        ok[yy, xx] = True
    return P, M, T, S, ok


def bake(sp, pos, nrm, idx, uv, out):
    from PIL import Image
    from scipy.ndimage import distance_transform_edt
    N = sp["tex"]
    P, M, T, S, ok = rasterize(pos, nrm, idx, uv, N)
    p, n = P[ok], M[ok]
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    t = T[ok] - n * (T[ok] * n).sum(1, keepdims=True)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    b = np.cross(n, t) * S[ok][:, None]
    # 가려진 정도: 겉면에서 법선 쪽으로 나아가며 거리가 덜 늘어난 만큼 어둡다
    ao, f0 = 1.0, field(sp, p)
    for r, k in ((0.012, 0.25), (0.03, 0.3), (0.07, 0.35)):
        ao = ao - k * np.clip((r - (field(sp, p + n * r) - f0)) / r, 0, 1)
    col, _ = sp["paint"](sp, p, n)
    e = 0.0011
    H = lambda q: sp["paint"](sp, q, n)[1]
    h0 = H(p)
    dt, db = (H(p + t * e) - h0) / e, (H(p + b * e) - h0) / e
    tn = np.stack([-dt, -db, np.ones_like(dt)], -1)
    tn /= np.linalg.norm(tn, axis=1, keepdims=True)
    C = np.zeros((N, N, 3), np.float32)
    G = np.zeros((N, N, 3), np.float32)
    C[ok] = np.clip(col * np.clip(ao, 0.3, 1)[:, None] ** 0.8, 0, 1)
    G[ok] = tn * 0.5 + 0.5
    ii = distance_transform_edt(~ok, return_distances=False, return_indices=True)
    for A, nm in ((C, "col"), (G, "nrm")):
        A = A[ii[0], ii[1]]
        Image.fromarray((np.clip(A[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)).save(f"{out}/{sp['name']}_{nm}.png", optimize=True)
    return float(ok.mean())


# ---------------------------------------------------------------- glTF

def quat(ax, ay, az):
    """x, 그다음 y, 그다음 z로 돌리는 사원수 (x, y, z, w)."""
    def one(a, i):
        q = np.zeros(4)
        q[i], q[3] = math.sin(a / 2), math.cos(a / 2)
        return q

    def mul(a, b):
        x1, y1, z1, w1 = a
        x2, y2, z2, w2 = b
        return np.array([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                         w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2])
    return mul(one(az, 2), mul(one(ay, 1), one(ax, 0)))


def write_glb(path, sp, pos, nrm, uv, idx, joints, weights, clips):
    buf, views, acc = bytearray(), [], []

    def add(a, ctype, typ, target=None, mm=False):
        while len(buf) % 4:
            buf.append(0)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes, **({"target": target} if target else {})})
        buf.extend(a.tobytes())
        x = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(a), "type": typ}
        if mm:
            a2 = a.reshape(len(a), -1)
            x["min"], x["max"] = a2.min(0).tolist(), a2.max(0).tolist()
        acc.append(x)
        return len(acc) - 1

    uvf = uv.copy()
    uvf[:, 1] = 1 - uvf[:, 1]
    prim = {"attributes": {"POSITION": add(pos.astype("<f4"), 5126, "VEC3", 34962, True), "NORMAL": add(nrm.astype("<f4"), 5126, "VEC3", 34962),
                           "TEXCOORD_0": add(uvf.astype("<f4"), 5126, "VEC2", 34962), "JOINTS_0": add(joints.astype("u1"), 5121, "VEC4", 34962),
                           "WEIGHTS_0": add(weights.astype("<f4"), 5126, "VEC4", 34962)},
            "indices": add(idx.astype("<u2").reshape(-1), 5123, "SCALAR", 34963), "material": 0}
    B = sp["bones"]
    names = [b["name"] for b in B]
    heads = {b["name"]: np.array(b["head"], float) for b in B}
    nodes = []
    for b in B:
        o = heads[b["parent"]] if b["parent"] else np.zeros(3)
        nd = {"name": b["name"], "translation": (heads[b["name"]] - o).tolist()}
        ch = [names.index(c["name"]) for c in B if c["parent"] == b["name"]]
        if ch:
            nd["children"] = ch
        nodes.append(nd)
    ibm = np.tile(np.eye(4), (len(B), 1, 1))
    for i, b in enumerate(B):
        ibm[i, 3, :3] = -heads[b["name"]]  # 열 우선
    nodes.append({"name": sp["name"], "mesh": 0, "skin": 0})
    nodes.append({"name": sp["name"] + "_rig", "children": [0, len(B)]})
    anims = []
    for nm, c in clips.items():
        ti = add(c["t"].astype("<f4"), 5126, "SCALAR", None, True)
        sm, ch = [], []
        for bn, tr in c["bones"].items():
            for path_, a, typ in (("rotation", tr.get("q"), "VEC4"), ("translation", tr.get("p"), "VEC3")):
                if a is None:
                    continue
                sm.append({"input": ti, "output": add(np.asarray(a, "<f4"), 5126, typ), "interpolation": "LINEAR"})
                ch.append({"sampler": len(sm) - 1, "target": {"node": names.index(bn), "path": path_}})
        anims.append({"name": nm, "samplers": sm, "channels": ch})
    js = {"asset": {"version": "2.0", "generator": "viking-age-pack animals.py"}, "scene": 0, "scenes": [{"nodes": [len(B) + 1]}], "nodes": nodes,
          "meshes": [{"name": sp["name"], "primitives": [prim]}],
          "materials": [{"name": sp["name"], "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}}],
          "skins": [{"joints": list(range(len(B))), "skeleton": 0, "inverseBindMatrices": add(ibm.astype("<f4").reshape(-1, 16), 5126, "MAT4")}],
          "animations": anims, "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    while len(buf) % 4:
        buf.append(0)
    js["buffers"][0]["byteLength"] = len(buf)
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(buf)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


# ---------------------------------------------------------------- 동작

def bake_clip(sp, fn, T, fps=30):
    n = max(2, int(round(T * fps)))
    ts = np.arange(n + 1) * T / n
    rot = {b["name"]: [] for b in sp["bones"]}
    pos = []
    off = {k: [] for k in ('fupL', 'fupR', 'hupL', 'hupR')}
    for i in range(n + 1):
        po = fn(sp, (i % n) / n)
        for k in off:
            off[k].append((0.0, *po["off"].get(k, (0, 0))))
        for b in sp["bones"]:
            rot[b["name"]].append(quat(*po["rot"].get(b["name"], (0, 0, 0))))
        pos.append(np.array(sp["bones"][0]["head"], float) + po["root"])
    out = {}
    for k, q in rot.items():
        q = np.array(q)
        for i in range(1, len(q)):
            if q[i] @ q[i - 1] < 0:
                q[i] *= -1
        if np.abs(q - np.array([0, 0, 0, 1])).max() > 1e-5:
            out[k] = {"q": q}
    heads = {b["name"]: (np.array(b["head"], float), b["parent"]) for b in sp["bones"]}
    out.setdefault(sp["bones"][0]["name"], {})["p"] = np.array(pos)
    for k, o in off.items():
        out.setdefault(k, {})["p"] = np.array(o) + heads[k][0] - heads[heads[k][1]][0]
    return {"t": ts, "bones": out}


def main(out, only=None):
    os.makedirs(out, exist_ok=True)
    jp = f"{out}/animals.json"
    info = json.load(open(jp)) if os.path.exists(jp) else {}
    for nm in (only or ("sheep", "pig")):
        sp = spec.build(nm, sys.modules[__name__])
        pos, idx, uv = make_mesh(sp)
        nrm = grad(sp, pos)
        fn = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])
        if (fn * nrm[idx].mean(1)).sum() < 0:
            idx = idx[:, ::-1]
        j, w = skin(sp, pos)
        fill = bake(sp, pos, nrm, idx, uv, out)
        clips = {k: bake_clip(sp, c["fn"], c["T"]) for k, c in sp["clips"].items()}
        write_glb(f"{out}/{nm}.glb", sp, pos, nrm, uv, idx, j, w, clips)
        info[nm] = {"tris": len(idx), "size": [round(float(x), 3) for x in pos.max(0) - pos.min(0)], "bones": len(sp["bones"]), "tex": sp["tex"],
                    "clips": {k: {"seconds": c["T"], "speed": c.get("speed", 0.0)} for k, c in sp["clips"].items()}, "radius": sp["radius"]}
        print(nm, info[nm], f"텍스처를 채운 비율 {fill:.2f}", os.path.getsize(f"{out}/{nm}.glb") // 1024, "KB")
    json.dump(info, open(jp, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or None)
