"""head.py: 0.1.102의 게임 파일(results/lady/work/head-base.glb. 게임의 lady-day.glb는 속눈썹 등을 고치며 바뀌므로 따로 보관한다)에서 다시 쓰는 머리를 꺼낸다.

- 살(skin): 머리와 목의 윗부분(새 몸에서 0.1.102와 점의 자리가 같은 곳), 눈과 입속. 살 아틀라스(lady-skin.png)의 UV와 정점 색(눈과 입이 열리는 정도)을 그대로 쓴다.
- 머리카락(hair), 머리카락 가닥(strand), 속눈썹(lash): 그대로 쓴다. 뼈는 이름으로 새 뼈대에 잇는다.
머리, 목, 눈꺼풀, 머리카락 뼈의 쉬는 자세가 0.1.102와 같아서(bones.py) 점의 자리를 바꾸지 않아도 된다.

head_parts(): 위의 것들과, 살과 몸의 그림(limb)이 만나는 경계의 점을 낸다.
"""
import json, os, struct, sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(__file__))
import common as C
import skull as SK

G2B = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])                   # glTF (x, y 위, z 앞) → 모형 (x, -y 앞, z 위)
COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n])
    m = struct.unpack("<I", b[20 + n:24 + n])[0]; binary = b[28 + n:28 + n + m]
    return g, binary


def accessor(g, binary, i):
    a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; k = NCOMP[a["type"]]; dt = COMP[a["componentType"]]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0); stride = v.get("byteStride", 0); item = np.dtype(dt).itemsize * k
    if stride and stride != item:
        raw = np.frombuffer(binary, np.uint8, count=stride * (a["count"] - 1) + item, offset=off)
        arr = np.stack([np.frombuffer(raw[j * stride:j * stride + item].tobytes(), dt) for j in range(a["count"])])
    else:
        arr = np.frombuffer(binary, dt, count=a["count"] * k, offset=off).reshape(a["count"], k) if k > 1 else np.frombuffer(binary, dt, count=a["count"], offset=off)
    if a.get("normalized"): arr = arr.astype(np.float32) / np.iinfo(dt).max
    return np.array(arr)


def HD_primitives(path):
    return primitives(path)


def primitives(path):
    """재질의 이름마다: 점(모형 좌표), 법선, UV, 정점 색, 뼈의 이름(점마다 4개), 무게, 삼각형"""
    g, binary = read_glb(path); skin = g["skins"][0]; jn = [g["nodes"][j]["name"] for j in skin["joints"]]
    out = {}
    for mesh in g["meshes"]:
        for p in mesh["primitives"]:
            a = p["attributes"]; name = g["materials"][p["material"]]["name"]
            d = {"pos": accessor(g, binary, a["POSITION"]) @ G2B.T, "nrm": accessor(g, binary, a["NORMAL"]) @ G2B.T, "uv": accessor(g, binary, a["TEXCOORD_0"]),
                 "tri": accessor(g, binary, p["indices"]).reshape(-1, 3).astype(np.int64), "mesh": mesh["name"]}
            if "COLOR_0" in a: d["color"] = accessor(g, binary, a["COLOR_0"])
            j = accessor(g, binary, a["JOINTS_0"]); d["joints"] = np.array(jn, dtype=object)[j]; d["weights"] = accessor(g, binary, a["WEIGHTS_0"]).astype(np.float32)
            out[name] = d
    return out


def point_tri(p, T):
    """점 p에서 삼각형 T(3, 3)까지의 거리"""
    a, b, c = T; ab, ac, ap = b - a, c - a, p - a; n = np.cross(ab, ac); nn = n @ n
    if nn < 1e-18: return np.inf
    u = np.cross(ap, ac) @ n / nn; v = np.cross(ab, ap) @ n / nn
    if u >= 0 and v >= 0 and u + v <= 1: return abs(ap @ n) / np.sqrt(nn)
    def seg(x, y):
        t = np.clip((p - x) @ (y - x) / max((y - x) @ (y - x), 1e-18), 0, 1); return np.linalg.norm(x + t * (y - x) - p)
    return min(seg(a, b), seg(b, c), seg(c, a))


def head_parts(cfg, out):
    """다시 쓰는 머리의 부분들과 경계.
    머리가 맡는 곳: 새 몸에서 네 점의 자리가 0.1.102와 같은 사각형 가운데 정수리와 이어진 것에서, 경계를 한 칸 안으로 줄인 곳.
    몸의 그림(limb)이 맡는 곳: 그 밖의 사각형과, 경계 안쪽의 한 칸(ring). ring의 안쪽 점은 살 밑으로 조금 넣어서(sink), 살과 몸이 만나는 곳에 틈이 보이지 않게 한다.
    0.1.102의 목은 잘게 나뉜 메시라서 새 몸의 사각형과 같은 변이 없다. 그래서 변을 잇지 않고 겹친다."""
    from shape import Template
    tp = Template.of(cfg); dn = np.load(os.path.join(out, "down.npz")); H = cfg["head_reuse"]
    old = np.load(C.at(H["rig"])); P = HD_primitives(C.at(H["glb"])); V = dn["v"]; Vo = old["body.v"]
    F = SK.field(cfg); same = np.linalg.norm((Vo if F is None else Vo + F[0]) - V, axis=1) < 1e-6      # 두개골을 손봤으면(skull.py) 손본 자리와 견준다
    f = tp.f; qa = [q[q >= 0] for q in f]; isbody = tp.body[np.maximum(f, 0)].all(1)
    fixed = isbody & np.array([same[q].all() for q in qa])
    vq = {}
    for qi, q in enumerate(qa):
        for v in q: vq.setdefault(int(v), []).append(qi)
    def nbr(qi): return set(x for v in qa[qi] for x in vq[int(v)]) - {qi}
    top = max(np.nonzero(fixed)[0], key=lambda qi: V[qa[qi], 2].mean()); head = {top}; todo = [top]
    while todo:                                                                   # 정수리에서 자리가 같은 사각형을 따라 퍼진다
        qi = todo.pop()
        for x in nbr(qi):
            if fixed[x] and x not in head: head.add(x); todo.append(x)
    for _ in range(H["shrink"]):                                                  # 경계를 안으로 줄인다
        head = set(qi for qi in head if all(x in head for x in nbr(qi) if isbody[x]))
    hq = np.zeros(len(f), bool); hq[list(head)] = True
    ring = np.array([hq[qi] and any(isbody[x] and not hq[x] for x in nbr(qi)) for qi in range(len(f))])
    limb_q = np.nonzero(isbody & (~hq | ring))[0]
    # 몸의 그림은 몸통과 이어진 한 덩어리만 맡는다 (입속처럼 머리 안에 떨어진 조각은 0.1.102의 살이 이미 덮는다)
    inl = set(limb_q.tolist()); seen = set(); comps = []
    for s0 in limb_q:
        if s0 in seen: continue
        comp = [s0]; seen.add(s0); todo = [s0]
        while todo:
            qi = todo.pop()
            for x in nbr(qi):
                if x in inl and x not in seen: seen.add(x); comp.append(x); todo.append(x)
        comps.append(comp)
    limb_q = np.array(sorted(max(comps, key=len)))
    outer = np.zeros(len(V), bool); outer[np.unique(np.concatenate([qa[qi] for qi in np.nonzero(isbody & ~hq)[0]]))] = True
    sink = np.zeros(len(V), bool); sink[np.unique(np.concatenate([qa[qi] for qi in np.nonzero(ring)[0]]))] = True; sink &= ~outer
    # 0.1.102의 살의 삼각형마다 어느 사각형 위에 있는지(무게중심에서 가장 가까운 사각형). 눈과 입속은 몸의 면에서 멀다
    sk = P["skin"]; d, k = cKDTree(Vo).query(sk["pos"]); body_of = np.where(d < 1e-5, k, -1); bt = body_of[sk["tri"]]
    qc = np.array([Vo[q].mean(0) for q in qa]); cen = sk["pos"][sk["tri"]].mean(1); _, cand = cKDTree(qc).query(cen, k=8)
    owner = np.full(len(cen), -1); gap = np.full(len(cen), np.inf)
    for i, c in enumerate(cen):
        b = [int(v) for v in bt[i] if v >= 0]
        cs = set.intersection(*[set(vq.get(v, [])) for v in b]) if b else set(cand[i].tolist())
        for qi in cs:
            q = qa[qi]
            for tri in ((0, 1, 2), (0, 2, 3)) if len(q) == 4 else ((0, 1, 2),):
                dd = point_tri(c, Vo[q[list(tri)]])
                if dd < gap[i]: gap[i], owner[i] = dd, qi
    helper = gap > H["helper_gap"]
    aid = np.array([not tp.body[t[t >= 0]].any() for t in bt])                  # 눈알, 이, 혀 (바탕 메시의 도우미 메시이거나 0.1.102가 더한 것)
    keep = np.array([(aid[i] and (helper[i] or (bt[i] >= 0).any())) or (owner[i] >= 0 and hq[owner[i]]) for i in range(len(bt))])
    keep &= np.array([same[t[t >= 0]].all() for t in bt])
    # 눈알은 몸의 면과 이어지지 않은 조각이다. 눈꺼풀에 가까운 삼각형만 "몸의 면 위의 살"로 잘못 읽혀 빠지면 흰자에 구멍이 나므로, 그런 조각은 통째로 남긴다
    _, w = np.unique(np.round(sk["pos"], 6), axis=0, return_inverse=True); w = w.ravel()[sk["tri"]]; n = w.max() + 1
    _, part = connected_components(csr_matrix((np.ones(2 * len(w)), (np.r_[w[:, 0], w[:, 1]], np.r_[w[:, 1], w[:, 2]])), (n, n)), directed=False); part = part[w[:, 0]]
    whole = np.array([aid[part == c].all() for c in range(part.max() + 1)])[part]; print("눈알처럼 몸과 떨어진 조각에서 되살린 삼각형: %d개" % (whole & ~keep).sum()); keep |= whole
    if F is not None:
        n = SK.move_skin(cfg, sk, body_of)
        for k in ("hair", "strand"): P[k]["pos"] = SK.lift_hair(cfg, P[k]["pos"]).astype(P[k]["pos"].dtype)
        print("두개골을 손본 만큼 살의 점 %d개를 옮기고, 새 두피에 닿는 머리카락을 밖으로 밀었다" % n)
    return {"parts": P, "skin_keep": keep, "skin_body": body_of, "limb_quads": limb_q, "head_quads": hq, "ring": ring, "sink": sink, "same": same}


def seam_colors(cfg, hp):
    """경계의 점마다 살 아틀라스의 색 (경계의 점이 glb에서 가진 UV에서 조금 흐려 읽는다)"""
    from PIL import Image
    from scipy import ndimage as nd
    atlas = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32); Ha, Wa = atlas.shape[:2]
    atlas = np.stack([nd.gaussian_filter(atlas[..., c], 3) for c in range(3)], -1)
    sk = hp["parts"]["skin"]; cols = []
    for v in hp["seam"]:
        uv = sk["uv"][hp["skin_body"] == v]
        c = np.mean([atlas[int(np.clip(t * Ha, 0, Ha - 1)), int(np.clip(s * Wa, 0, Wa - 1))] for s, t in uv], 0); cols.append(c)
    return np.array(cols)


def hair_warp(cfg, hp):
    """이마의 머리선을 원본의 자리로 옮긴다: hairline.py가 잰 짝(자리, 옮길 UV)을 점마다 섞어서 UV를 옮긴다.
    아틀라스는 다른 옷차림도 함께 쓰므로 칠하지 않는다. 튀는 짝은 둘레의 가운데 값으로 누르고, 머리선에서 멀어질수록 옅어져서 눈썹과 머리띠 밑은 그대로다."""
    S = cfg["head_reuse"].get("hairline")
    if not S or not S.get("on", True): return hp
    sk = hp["parts"]["skin"]; X = np.stack([sk["pos"][:, 0], sk["pos"][:, 2], -sk["pos"][:, 1]], 1) if S.get("z_up", True) else sk["pos"]; W = np.array(S["tex"], float); total = 0
    for f in S["maps"]:                                                           # 되풀이해 잰 것은 차례로 더한다
        z = np.load(C.at(f)); ok = z["face"] > S["face"]; P, D = z["pos"][ok].astype(float), z["shift"][ok].astype(float); t = cKDTree(P)
        for _ in range(2): D = np.median(D[t.query(P, k=S["near"])[1]], 1)
        d, i = t.query(X, k=min(60, len(P))); g = np.exp(-(d / S["soft"]) ** 2 / 2) + 1e-12; far = np.clip((S["reach"][1] - d[:, 0]) / (S["reach"][1] - S["reach"][0]), 0, 1); far = far * far * (3 - 2 * far) * np.clip((X[:, 2] - S["ear"][0]) / (S["ear"][1] - S["ear"][0]), 0, 1)      # 귀는 그대로 둔다
        m = far > 0; mv = (D[i] * g[..., None]).sum(1) / g.sum(1)[:, None] * far[:, None]; sk["uv"] = (sk["uv"] + mv * S["gain"]).astype(sk["uv"].dtype); total = np.linalg.norm(mv * W, axis=1).max()
        print("머리선을 옮김(%s): 점 %d개, 가장 많이 %.1f px" % (os.path.basename(f), m.sum(), total))
    return hp


def band_rim(cfg, hp):
    """머리띠의 천을 앞 두께면까지 이어 입힌다.
    머리카락 아틀라스에서 띠의 줄은 위와 아래의 몇 줄이 옆의 머리카락 색으로 늘어나 있다. 두께면의 점이 그 줄을 가리켜서, 게임에서는 띠의 앞 가장자리에 검은 털이 난 것처럼 보였고,
    무늬는 앞면에만 몰려서 원본보다 위로 올라가 있었다. 아틀라스는 다른 옷차림도 함께 쓰므로 칠하지 않고, 띠의 점의 v만 옮긴다.
    rows: 줄 안의 v를 옮기는 표([지금], [새 자리]). 두께면과 앞면의 길이(mm)에 맞춰서 천의 촘촘함이 고르다."""
    S = cfg["head_reuse"].get("band_rim")
    if not S or not S.get("on", True): return hp
    h = hp["parts"]["hair"]; uv = h["uv"].copy(); n = 0
    for v0 in S["strips"]:
        t = uv[:, 1] - v0; m = (uv[:, 0] > S["u"]) & (t > -1e-3) & (t < S["rows"][0][-1] + 1e-3); uv[m, 1] = v0 + np.interp(t[m], *S["rows"]); n += m.sum()
    if S.get("back"):                                                             # 앞 가장자리를 띠의 폭 방향으로 뒤로 조금 물린다: 두께면이 천으로 보이면서 띠가 원본보다 넓어졌다
        t = h["uv"][:, 1][:, None] - np.array(S["strips"]); on = h["uv"][:, 0] > S["u"]; e = S["rows"][0]; rim = on & ((t > -1e-3) & (t < e[2] + 1e-4)).any(1); body = on & ((t > .4 * e[3]) & (t < e[3])).any(1)
        P = h["pos"].astype(float); d, i = cKDTree(P[body]).query(P[rim], k=8); way = P[body][i].mean(1) - P[rim]; h["pos"] = h["pos"].copy(); h["pos"][rim] += (way / np.linalg.norm(way, axis=1)[:, None] * S["back"]).astype(h["pos"].dtype); print("머리띠의 앞 가장자리 점 %d개를 %.1f mm 물림" % (rim.sum(), S["back"] * 1000))
    h["uv"] = uv; print("머리띠의 천을 두께면까지 이어 입힘: 점 %d개" % n); return hp


def on_band(cfg, uv):
    """머리카락의 점 가운데 머리띠의 점. 머리카락의 앞끝을 뒤로 물리는 단계(hairopen.pull)가 띠의 끝까지 구기던 것을 막는다(12-31)"""
    R = cfg["head_reuse"].get("band_rim")
    if not R: return np.zeros(len(uv), bool)
    t = uv[:, 1][:, None] - np.array(R["strips"]); return (uv[:, 0] > R["u"]) & ((t > -4e-3) & (t < R["rows"][0][-1] + 3.5e-3)).any(1)


def band_tuck(cfg, skin, hair):
    """머리띠의 끝을 귓바퀴 뒤로 넣는다. 귀를 안으로 들이고 뒤로 물리면서(ear_set) 띠의 끝은 두피 위에 떠 있게 했더니, 오른쪽에서 띠의 끝이 귀의 윗부분을 덮었다(사용자 12-30: "오른쪽 귀가 머리띠에 짤려").
    below: 이 높이(m) 아래의 띠의 점만 본다. 옆에서 보아 그 자리에 귀의 살이 있으면, 살의 바깥 면보다 under(m)만큼 안쪽에 놓는다. sides: 고칠 쪽(R은 인물의 오른쪽). 왼쪽은 띠의 끝이 이미 귀 뒤에 있다. 띠가 귀의 위 가장자리에서 귀 뒤로 사라져 보인다."""
    S = cfg["head_reuse"].get("band_tuck"); R = cfg["head_reuse"].get("band_rim")
    if not S or not S.get("on", True): return hair
    P = hair["pos"].astype(float); t = hair["uv"][:, 1][:, None] - np.array(R["strips"]); on = (hair["uv"][:, 0] > R["u"]) & ((t > -1e-3) & (t < R["rows"][0][-1] + 3.5e-3)).any(1) & (P[:, 2] < S["below"]); K = skin["pos"].astype(float); T = skin["tri"]; far = []
    for side in [{"R": -1, "L": 1}[n] for n in S["sides"]]:
        q = K[T]; q = q[((q[:, :, 0] * side > .05) & (q[:, :, 2] > 1.5)).all(1)]; a, b, c = q[:, 0], q[:, 1], q[:, 2]; den = (b[:, 1] - a[:, 1]) * (c[:, 2] - a[:, 2]) - (c[:, 1] - a[:, 1]) * (b[:, 2] - a[:, 2]); ok = np.abs(den) > 1e-12; a, b, c, den = a[ok], b[ok], c[ok], den[ok]
        for i in np.nonzero(on & (P[:, 0] * side > .05))[0]:
            y, z = P[i, 1], P[i, 2]; u = ((y - a[:, 1]) * (c[:, 2] - a[:, 2]) - (c[:, 1] - a[:, 1]) * (z - a[:, 2])) / den; v = ((b[:, 1] - a[:, 1]) * (z - a[:, 2]) - (y - a[:, 1]) * (b[:, 2] - a[:, 2])) / den; hit = (u >= 0) & (v >= 0) & (u + v <= 1)
            if not hit.any(): continue
            x = ((a[:, 0] + u * (b[:, 0] - a[:, 0]) + v * (c[:, 0] - a[:, 0])) * side)[hit].max() - S["under"]
            if P[i, 0] * side > x: far.append((side, P[i, 0] * side - x)); P[i, 0] = x * side
    hair["pos"] = P.astype(hair["pos"].dtype); print("머리띠의 끝을 귀 뒤로 넣음: " + ", ".join("%s 점 %d개, 가장 많이 %.1f mm" % (n, len(d), max(d) * 1e3) for n, d in (("오른쪽", [v for s, v in far if s < 0]), ("왼쪽", [v for s, v in far if s > 0])) if d)); return hair


def temple(cfg, hp):
    """관자놀이부터 뒤쪽의 머리(살, 귀, 띠, 머리카락)를 가운데로 좌우 똑같이 조금 좁힌다.
    정면에서 띠와 관자놀이가 원본보다 양쪽 평균으로 3~5 mm 바깥에 있어서 이마가 넓어 보였다(사용자 12-28: "헤어라인이 살짝 더 넓고 이게 인상에 미치는 영향이 크네").
    머리선은 y -0.09~-0.08 m에 있다. 띠만 들이고 머리선을 두면 그 사이의 옆머리가 얇아져서 이마가 더 넓어 보이므로, 머리선을 띠보다 조금 더 들인다.
    narrow: 앞뒤 자리(m)마다 좁히는 비율 [[y, 비율]…], mid: 얼굴의 가운데(m), z: 높이로 [시작, 다 좁히는 곳], parts: 옮길 부분(띠와 땋은 머리는 hair)"""
    S = cfg["head_reuse"].get("temple")
    if not S or not S.get("on", True): return hp
    st = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1)); far = 0; N = np.array(S["narrow"], float); by = lambda y: PchipInterpolator(*N.T)(np.clip(y, *N[[0, -1], 0]))
    for k in S.get("parts", ["skin", "hair", "strand", "lash"]):
        p = hp["parts"][k]["pos"]; q = p.astype(float).copy(); d = (q[:, 0] - S["mid"]) * by(q[:, 1]) * st(q[:, 2], *S["z"]); q[:, 0] -= d; hp["parts"][k]["pos"] = q.astype(p.dtype); far = max(far, np.abs(d).max())
    print("관자놀이부터 뒤를 좁힘: 가장 많이 들어간 곳 %.1f mm" % (far * 1000)); return hp


def uv_patch(cfg, hp):
    """살 아틀라스의 한 구역에 잘못 묻은 색을 가린다: 그 구역에서 정한 밝기를 넘는 점을 다른 화소(to)를 가리키게 한다. 아틀라스는 칠하지 않는다. 두 귀는 위아래가 거울이라 함께 고친다."""
    from PIL import Image
    S = cfg["head_reuse"].get("uv_patch")
    if not S or not S.get("on", True): return hp
    im = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32).mean(-1); H, W = im.shape; sk = hp["parts"]["skin"]; tri = sk["tri"].copy(); kept = np.nonzero(hp["skin_keep"])[0]; T = tri[kept]; n0 = len(sk["uv"]); add, nuv = [], []
    for o in S["areas"]:
        for side in (0, 1):
            u = sk["uv"] * [W, H]; v = u[:, 1] if side == 0 else H - u[:, 1]; b = o["box"]; near = (u[:, 0] > b[0]) & (u[:, 0] < b[1]) & (v > b[2]) & (v < b[3]); c = u[T].mean(1); lum = im[np.clip(c[:, 1].astype(int), 0, H - 1), np.clip(c[:, 0].astype(int), 0, W - 1)]
            hit = np.nonzero(near[T].any(1) & (lum > o["bright"]))[0]; vs = np.unique(T[hit]); m = np.full(n0, -1); m[vs] = n0 + sum(map(len, add)) + np.arange(len(vs)); tri[kept[hit]] = m[T[hit]]
            q = np.array(o["to"], float) + (u[vs] - u[vs].mean(0)) * o.get("keep", .1) * [1, 1 if side == 0 else -1] if len(vs) else np.zeros((0, 2)); add.append(vs); nuv.append(np.stack([q[:, 0] / W, (q[:, 1] if side == 0 else H - q[:, 1]) / H], 1)); print("잘못 묻은 색을 가림, %s(%s): 삼각형 %d개" % (o["name"], "오른쪽" if side == 0 else "왼쪽", len(hit)))
    vs = np.concatenate(add)
    for k, v in list(sk.items()):
        if isinstance(v, np.ndarray) and len(v) == n0 and k != "tri": sk[k] = np.concatenate([v, v[vs] if k != "uv" else np.concatenate(nuv).astype(v.dtype)])
    sk["tri"] = tri; hp["skin_body"] = np.concatenate([hp["skin_body"], hp["skin_body"][vs]]); return hp


def lash_curl(cfg, hp):
    """윗속눈썹을 앞으로 뻗어 위로 말리는 가닥으로 다시 만든다. 뿌리와 뼈의 무게는 0.1.102의 가닥에서 그대로 가져온다.
    0.1.102의 가닥은 정면 사진에만 맞춰서 2~3 mm로 짧게 서 있었다. 원본을 옆에서 보면 앞으로 8 mm쯤 뻗어 말려 있고, 정면에서는 그 길이가 줄어 짧게 보인다.
    한 가닥은 세모난 대롱(turn 마디)이라 어느 쪽에서 봐도 폭이 있다. count: 눈마다 가닥 수, length/side: 눈머리에서 눈꼬리까지의 길이(m)와 바깥으로 벌어지는 몫, lift: 뿌리와 끝에서 위로 향하는 각(도),
    width: 뿌리의 폭(m), clump: 끝이 모이는 가닥 수와 모이는 몫, wild: 길이와 방향의 흩어짐"""
    S = cfg["head_reuse"].get("lash")
    if not S or not S.get("on", True) or "lash" not in hp["parts"]: return hp
    from scipy.sparse.csgraph import connected_components
    q = hp["parts"]["lash"]; P = q["pos"].astype(float); T = q["tri"]; n = len(P); lab = connected_components(csr_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (n, n)), directed=False)[1]
    size = np.bincount(lab)[lab]; old = size == 5; root = np.array([np.nonzero(lab == c)[0][:2] for c in np.unique(lab[old])]); R = P[root].mean(1); mid = R[:, 0].mean(); rng = np.random.default_rng(S.get("seed", 7)); K = S["turn"]; pos, nrm, tri, src = [], [], [], []; at = 0
    for side in (-1, 1):
        k = np.nonzero((R[:, 0] - mid) * side > 0)[0]; k = k[np.argsort(R[k, 0] * side)]; C0 = R[k]; u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C0, axis=0), axis=1))]; u /= u[-1]; N = S["count"]
        t = np.clip((np.arange(N) + .5 + rng.uniform(-.3, .3, N)) / N, 0, 1); base = np.stack([np.interp(t, u, C0[:, i]) for i in range(3)], 1); own = root[k[np.abs(u[None] - t[:, None]).argmin(1)], 0]
        length = np.interp(t, *S["length"]) * (1 + rng.uniform(-1, 1, N) * S["wild"][0]); out = np.interp(t, *S["side"]) + rng.uniform(-1, 1, N) * S["wild"][1]; g = np.arange(N) // S["clump"][0]; out += (np.array([out[g == x].mean() for x in g]) - out) * .5
        h = np.stack([out * side, -np.ones(N), np.zeros(N)], 1); h /= np.linalg.norm(h, axis=1)[:, None]; w = np.linspace(0, 1, 24); a = np.radians(S["lift"][0] + (S["lift"][1] - S["lift"][0]) * w ** S.get("bend", 1.2))
        fw, up = np.r_[0, np.cumsum((np.cos(a[1:]) + np.cos(a[:-1])) / 2 * np.diff(w))], np.r_[0, np.cumsum((np.sin(a[1:]) + np.sin(a[:-1])) / 2 * np.diff(w))]; z = np.linspace(0, 1, K + 1); fw, up = np.interp(z, w, fw), np.interp(z, w, up)
        line = base[:, None] + length[:, None, None] * (h[:, None] * fw[None, :, None] + np.array([0, 0, 1.0]) * up[None, :, None]); mean = np.stack([line[g == x].mean(0) for x in g]); line += (mean - line) * (S["clump"][1] * z ** 1.5)[None, :, None]
        rad = S["width"] / np.sqrt(3) * np.maximum(1 - z ** S.get("taper", 1.6), .0)
        for i in range(N):
            c = line[i]; d = np.gradient(c, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; b = np.cross(d, [0, 0, 1.0]); b /= np.linalg.norm(b, axis=1)[:, None]; e = np.cross(b, d)
            for f in (0, 2 * np.pi / 3, 4 * np.pi / 3): o = b * np.sin(f) + e * np.cos(f); pos.append(c[:-1] + o[:-1] * rad[:-1, None]); nrm.append(o[:-1])
            pos.append(c[-1:]); nrm.append(d[-1:]); m = 3 * K + 1; src += [own[i]] * m; ix = lambda r, j: at + r * K + j
            for r in range(3):
                r2 = (r + 1) % 3
                for j in range(K - 1): tri += [[ix(r, j), ix(r2, j), ix(r2, j + 1)], [ix(r, j), ix(r2, j + 1), ix(r, j + 1)]]
                tri.append([ix(r, K - 1), ix(r2, K - 1), at + 3 * K])
            at += m
    stay = np.nonzero(~old)[0]; new = np.full(n, -1); new[stay] = np.arange(len(stay)); keep = new[T[~old[T].any(1)]]; src = np.array(src); pos = np.concatenate(pos); nrm = np.concatenate(nrm)
    for key, v in list(q.items()):
        if isinstance(v, np.ndarray) and len(v) == n and key != "tri": q[key] = np.concatenate([v[stay], v[src]])
    q["pos"][len(stay):] = pos.astype(q["pos"].dtype); q["nrm"][len(stay):] = nrm.astype(q["nrm"].dtype); q["tri"] = np.concatenate([keep, np.array(tri) + len(stay)]).astype(T.dtype)
    print("윗속눈썹을 다시 만듦: 눈마다 %d가닥, 삼각형 %d → %d개" % (S["count"], len(T), len(q["tri"]))); return hp


def ear_twin(cfg, hp):
    """오른쪽 귀의 모양을 왼쪽 귀를 뒤집은 것으로 바꾼다. 살 아틀라스는 위아래가 거울처럼 같아서, UV를 뒤집으면 점마다 짝이 정해진다.
    0.1.102의 오른쪽 귀는 귓구멍 앞의 살이 귀 안쪽을 덮을 만큼 접혀 있어서, 오른쪽에서 보면 각진 옅은 조각이 보였다. 그림은 두 귀가 같으므로 모양만 옮긴다.
    uv: 귀의 가운데(아틀라스 화소, 오른쪽), r: 온전히 바꾸는 거리와 옮김이 사라지는 거리(화소), mid: 두 귀의 가운데 x(m), move: 뒤집은 다음 더 옮기는 양(m)"""
    S = cfg["head_reuse"].get("ear_twin")
    if not S or not S.get("on", True): return hp
    sk = hp["parts"]["skin"]; W = np.array(S["tex"], float); U = sk["uv"] * W; P = sk["pos"].astype(float); P0 = P.copy(); used = np.unique(sk["tri"][hp["skin_keep"]]); c = np.array(S["uv"], float)
    d = np.linalg.norm(U[used] - c, axis=1); R = used[d < S["r"][1]]; L = used[np.linalg.norm(U[used] * [1, -1] + [0, W[1]] - c, axis=1) < S["r"][1] + 2]
    e, i = cKDTree(U[L]).query(U[R] * [1, -1] + [0, W[1]]); ok = e < S.get("near", .5); R, J = R[ok], L[i[ok]]; k = np.clip((S["r"][1] - np.linalg.norm(U[R] - c, axis=1)) / (S["r"][1] - S["r"][0]), 0, 1); k = (k * k * (3 - 2 * k))[:, None]
    new = P[J] * [-1, 1, 1] + [2 * S["mid"], 0, 0] + np.array(S["move"], float); nn = sk["nrm"][J] * [-1, 1, 1]; to = P[R] * (1 - k) + new * k; print("오른쪽 귀를 왼쪽의 거울로: 점 %d개(짝 없는 점 %d개), 가장 많이 %.1f mm" % (len(R), (~ok).sum(), np.linalg.norm(to - P[R], axis=1).max() * 1e3))
    lone = used[d < S["r"][1]][~ok]                                               # 짝이 없는 점은 둘레의 짝이 움직인 만큼 함께 움직인다
    if len(lone): g, h = cKDTree(U[R]).query(U[lone], k=4); g = 1 / (g + .5); P[lone] += ((to - P[R])[h] * g[..., None]).sum(1) / g.sum(1)[:, None]; sk["pos"] = P.astype(sk["pos"].dtype)
    n = sk["nrm"][R] * (1 - k) + nn * k; sk["pos"] = sk["pos"].copy(); sk["nrm"] = sk["nrm"].copy(); sk["pos"][R] = to; sk["nrm"][R] = n / (np.linalg.norm(n, axis=1)[:, None] + 1e-20)
    _, w = np.unique(np.round(P0, 6), axis=0, return_inverse=True); w = w.ravel(); sum_, cnt = np.zeros((w.max() + 1, 3)), np.bincount(w); np.add.at(sum_, w, sk["pos"].astype(float)); q = np.unique(w[np.r_[R, lone]]); at = np.isin(w, q); sk["pos"][at] = (sum_ / cnt[:, None])[w[at]]      # 갈라진 UV의 같은 점은 함께 둔다
    return hp


def ear_set(cfg, hp):
    """두 귀를 원본의 자리에 맞춘다. 귀를 뒤집어 옮기고(ear_twin) 귓불을 펴는(smooth) 사이에, 정면에서 귀가 원본보다 바깥으로 벌어지고 귓불이 4 mm 위에서 끝났다. 귀가 짧으면 그 밑의 얼굴이 길어 보인다.
    uv: 귀의 가운데(아틀라스 화소, 인물의 왼쪽 귀), r: 온전히 옮기는 거리와 옮김이 사라지는 거리(화소), in, back, down: [인물의 오른쪽 귀, 왼쪽 귀]를 안으로 들이고, 뒤로 물리고, 귓불을 내리는 양(m). 안으로만 들이면 비스듬히 볼 때 귀가 앞으로 밀려 보여서 뒤로도 물린다. hinge: 귀가 붙은 자리의 y와 다 옮기는 y(m),
    z: [내리기 시작하는 높이, 다 내리는 높이, 귓불의 끝, 그 밑에서 그치는 높이](m), band {z: 띠의 끝을 들이기 시작하는 높이와 다 들이는 높이(m), more: 귀보다 더 들이는 양(m), float: 들인 뒤에도 두피 위에 떠 있을 높이(m)}"""
    S = cfg["head_reuse"].get("ear_set")
    if not S or not S.get("on", True): return hp
    sk = hp["parts"]["skin"]; W = np.array(S["tex"], float); U = sk["uv"] * W; P = sk["pos"].astype(float); c = np.array(S["uv"], float); up = lambda v, a, b: (lambda q: q * q * (3 - 2 * q))(np.clip((v - a) / (b - a), 0, 1))
    from scipy.spatial import cKDTree
    def above(q, P, full=False):                                                 # 살의 면에서 바깥으로 뜬 높이(가까운 점 넷의 평균)
        N = sk["nrm"].astype(float); d, i = cKDTree(P).query(q, k=4); w = 1 / (d + 1e-5); w /= w.sum(1, keepdims=True); n = (N[i] * w[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12; v = (((q[:, None] - P[i]) * N[i]).sum(-1) * w).sum(1); return (v, n) if full else v
    for side, mv, bk, dn in zip((-1, 1), S["in"], S["back"], S["down"]):
        d = np.linalg.norm(U * ([1, 1] if side > 0 else [1, -1]) + ([0, 0] if side > 0 else [0, W[1]]) - c, axis=1); k = (1 - up(d, *S["r"])) * up(P[:, 1], *S["hinge"]) * (P[:, 0] * side > 0)
        z = up(-P[:, 2], -S["z"][0], -S["z"][1]) * up(P[:, 2], S["z"][3], S["z"][2]); P[:, 0] -= side * mv * k; P[:, 1] += bk * k; P[:, 2] -= dn * k * z
        print("귀를 옮김(%s): 점 %d개, 안으로 %.1f mm, 뒤로 %.1f mm, 귓불을 %.1f mm 아래로" % ("인물의 왼쪽" if side > 0 else "인물의 오른쪽", (k > .01).sum(), mv * 1e3 * k.max(), bk * 1e3 * k.max(), dn * 1e3 * (k * z).max()))
        B, R = S.get("band"), cfg["head_reuse"].get("band_rim")                   # 귀 뒤로 들어가는 띠의 끝도 함께 들인다. 그대로 두면 띠의 끝이 귀 위로 튀어나온다
        if B and R:
            h = hp["parts"]["hair"]; t_ = h["uv"][:, 1][:, None] - np.array(R["strips"]); on = (h["uv"][:, 0] > R["u"]) & ((t_ > -1e-3) & (t_ < R["rows"][0][-1] + 1e-3)).any(1); q = h["pos"].astype(float); g = on * (q[:, 0] * side > 0) * up(-q[:, 2], -B["z"][0], -B["z"][1]); w0 = above(q, P); q[:, 0] -= side * (mv + B["more"]) * g; q[:, 1] += bk * g
            for it in range(3): w1, nn = above(q, P, True); q += nn * (np.maximum(np.minimum(w0, B.get("float", .0009)) - w1, 0) * (g > 0))[:, None]      # 두피보다 깊이 들이면 띠가 살에 잠겨 구멍이 보였다. 두피에서 float만큼은 떠 있게 한다
            h["pos"] = q.astype(h["pos"].dtype); print("  띠의 끝: 점 %d개, 두피 위의 높이 전 %.1f, 후 %.1f mm(가운데 값), 가장 낮은 곳 z %.3f" % ((g > .01).sum(), np.median(w0[g > .01]) * 1e3, np.median(above(q, P)[g > .01]) * 1e3, q[g > .01][:, 2].min() if (g > .01).any() else 0))
    sk["pos"] = P.astype(sk["pos"].dtype); return hp


def lid_down(cfg, hp):
    """윗눈꺼풀을 살짝 내린다. 눈을 감는 뼈(lid.L, lid.R)의 자리와 무게로 살과 속눈썹을 함께 돌려서, 깜박임과 같은 길로 내려온다.
    사용자: "원본은 눈동자 윗부분 일부는 눈꺼풀로 가려지는데 모델은 안구 전체가 가려지는 것이 없다보니 사백안에 가깝게 보이는게"(12-28). down: 도는 각도(rad, 눈을 다 감으면 0.62), at: 뼈의 자리(m, 모형 좌표)"""
    S = cfg["head_reuse"].get("lid")
    if not S or not S.get("on", True): return hp
    for part in ("skin", "lash"):
        q = hp["parts"].get(part)
        if q is None: continue
        for nm, at in S["at"].items():
            w = np.where(q["joints"] == nm, q["weights"], 0).sum(1)[:, None]; c, s = np.cos(S["down"]), np.sin(S["down"]); R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]); d = q["pos"].astype(float) - at; m = (d @ R.T - d) * w
            q["pos"] = (q["pos"] + m).astype(q["pos"].dtype); print("윗눈꺼풀을 내림(%s, %s): 점 %d개, 가장 많이 %.2f mm" % (part, nm, (w > 0).sum(), -m[:, 2].min() * 1e3))
    return hp


def smooth_spots(cfg, hp):
    """얼굴의 메시가 접히거나 톱니처럼 들쭉날쭉한 자리만 펴서 둥글게 한다(콧방울 밑, 귓불 끝). 텍스처의 자리는 그대로 둔다.
    spots: 이름, at 가운데(m, 모형 좌표), r 온전히 펴는 거리와 옮김이 사라지는 거리(m), open 접힌 것을 펴는 횟수, turns 부피를 지키며 고르는 횟수. mirror가 있으면 얼굴의 가운데 x에서 뒤집은 자리도 함께 한다."""
    S = cfg["head_reuse"].get("smooth")
    if not S or not S.get("on", True): return hp
    sk = hp["parts"]["skin"]; P0 = sk["pos"].astype(float); _, first, w = np.unique(np.round(P0, 6), axis=0, return_index=True, return_inverse=True); w = w.ravel(); X = P0[first]; T = w[sk["tri"][hp["skin_keep"]]]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]; n = len(X); e = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    A = csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)); deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]; Y = X.copy(); full = np.zeros(n)
    for o in S["spots"]:
        for c in [np.array(o["at"], float)] + ([np.array(o["at"], float) * [-1, 1, 1] + [2 * o["mirror"], 0, 0]] if "mirror" in o else []):
            d = np.linalg.norm((X - c) / np.array(o.get("shape", [1, 1, 1]), float), axis=1); k = np.clip((o["r"][1] - d) / (o["r"][1] - o["r"][0]), 0, 1); k = (k * k * (3 - 2 * k))[:, None]; full = np.maximum(full, k[:, 0])
            for q in [.5] * o.get("open", 0) + [.5, -.53] * o.get("turns", 0): Y += k * q * (A @ Y / deg - Y)
            print("메시를 폄(%s): 점 %d개, 가장 많이 %.1f mm" % (o["name"], (k > 0).sum(), np.linalg.norm(Y - X, axis=1)[k[:, 0] > 0].max() * 1e3))
    N = np.zeros((n, 3)); f = np.cross(Y[T[:, 1]] - Y[T[:, 0]], Y[T[:, 2]] - Y[T[:, 0]])
    for i in range(3): np.add.at(N, T[:, i], f)
    N /= np.linalg.norm(N, axis=1)[:, None] + 1e-20; on = full[w] > 0; g = np.minimum(full[w] * 2, 1)[:, None]; nn = sk["nrm"] * (1 - g) + N[w] * g * np.where((N[w] * sk["nrm"]).sum(1).mean() < 0, -1, 1); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-20
    sk["pos"] = np.where(on[:, None], Y[w], P0).astype(sk["pos"].dtype); sk["nrm"] = np.where(on[:, None], nn, sk["nrm"]).astype(sk["nrm"].dtype); return hp


def lobe_shade(cfg, hp):
    """귓불 밑에 구워진 검은 그늘을 덮는다.
    살 아틀라스는 머리카락이 드리운 그늘까지 그림에서 구웠다. 머리카락의 자리가 바뀌면(두개골을 손본 뒤) 그 그늘만 남아 구멍처럼 검게 보인다.
    아틀라스는 다른 옷차림의 모델도 함께 쓰므로 칠하지 않는다. 대신 어두운 점의 밝기를 턱, 귓불, 목의 밝기 사이에서 고르게 다시 정하고(조화 보간), 그 밝기를 가진
    깨끗한 살의 줄(ramp: 턱 밑에서 목으로 곧게 어두워지는 세로줄)을 가리키게 UV만 바꾼다. 바뀐 삼각형은 점을 따로 둬서 둘레의 UV가 끌려오지 않는다."""
    from PIL import Image
    from scipy import ndimage as nd
    S = cfg["head_reuse"].get("lobe")
    if not S or not S.get("on", True): return hp
    im = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32); lum = nd.gaussian_filter(im.mean(-1), 2)
    for L in S["areas"]: _cover(hp, L, lum)
    return hp


def _cover(hp, L, lum):
    """lobe_shade의 한 곳. L: 이름, box, dark, floor, ramp"""
    from scipy.sparse import diags
    from scipy.sparse.linalg import spsolve
    H, W = lum.shape; sk = hp["parts"]["skin"]; T0 = sk["tri"][hp["skin_keep"]]; uv = sk["uv"]; x, y = uv[:, 0] * W, uv[:, 1] * H; n = len(uv)
    own = lum[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]
    _, weld = np.unique(np.round(sk["pos"], 6), axis=0, return_inverse=True); weld = weld.ravel(); m = weld.max() + 1       # UV가 갈린 같은 자리의 점은 하나로 본다
    ru, r0, r1 = L["ramp"]; rows = np.arange(r0, r1 + 1); extra = []; tri = sk["tri"].copy(); kept = np.nonzero(hp["skin_keep"])[0]
    for side in (0, 1):                                                           # 아틀라스는 위아래가 두 귀다: 왼쪽은 세로를 뒤집어 본다
        yy = y if side == 0 else H - y; b = L["box"]
        inside = (x > b[0]) & (x < b[1]) & (yy > b[2]) & (yy < b[3]) & ((sk["pos"][:, 0] < 0) == (side == 0)); tin = inside[T0].any(1); t = weld[T0[tin]]
        val = np.full(m, -1.0); np.maximum.at(val, weld[T0[tin].ravel()], own[T0[tin].ravel()])      # 앞에서 덮은 곳과 맞닿은 점은 밝은 쪽을 따른다
        free = np.zeros(m, bool); free[weld[np.nonzero(inside)[0]]] = True; free &= (val >= 0) & (val < L["dark"])
        e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1); ue, cnt = np.unique(e, axis=0, return_counts=True)
        rim = np.zeros(m, bool); rim[ue[cnt == 1].ravel()] = True                 # 구역의 끝: 제 밝기를 지키되 목의 밝기(floor)보다 어둡게 두지 않는다
        val[rim & free] = np.maximum(val[rim & free], L["floor"]); solve = free & ~rim; idx = np.full(m, -1); idx[solve] = np.arange(solve.sum())
        A = csr_matrix((np.ones(2 * len(ue)), (np.r_[ue[:, 0], ue[:, 1]], np.r_[ue[:, 1], ue[:, 0]])), (m, m)); D = diags(np.asarray(A.sum(1)).ravel())
        fixed = (val >= 0) & ~solve; K = (D - A).tocsr()[np.nonzero(solve)[0]]; new = val.copy()
        new[solve] = np.maximum(spsolve(K[:, np.nonzero(solve)[0]].tocsc(), -K[:, np.nonzero(fixed)[0]] @ val[fixed]), val[solve])
        col = np.minimum.accumulate(lum[rows if side == 0 else H - rows, ru])       # 줄은 아래로 갈수록 어두워진다
        hit = np.nonzero(free[weld[T0]].any(1))[0]; vs = np.unique(T0[hit]); vv = np.interp(-new[weld[vs]], -col, rows)
        nu = np.stack([np.full(len(vs), ru / W), (vv if side == 0 else H - vv) / H], 1); m2 = np.full(n, -1); m2[vs] = n + sum(len(a[0]) for a in extra) + np.arange(len(vs))
        tri[kept[hit]] = m2[T0[hit]]; extra.append((vs, nu))
        print("구워진 그늘을 덮음, %s(%s): 삼각형 %d개, 가장 어두운 밝기 %.0f → %.0f" % (L["name"], "오른쪽" if side == 0 else "왼쪽", len(hit), val[free & ~rim].min() if (free & ~rim).any() else -1, new[free].min()))
    vs = np.concatenate([a[0] for a in extra])
    for k in ("pos", "nrm", "color", "joints", "weights"):
        if k in sk: sk[k] = np.concatenate([sk[k], sk[k][vs]])
    sk["uv"] = np.concatenate([uv, np.concatenate([a[1] for a in extra]).astype(uv.dtype)]); sk["tri"] = tri; hp["skin_body"] = np.concatenate([hp["skin_body"], hp["skin_body"][vs]])


if __name__ == "__main__":
    cfg = C.config(sys.argv[1]); hp = head_parts(cfg, sys.argv[2]); P = hp["parts"]
    print({k: (len(v["pos"]), len(v["tri"])) for k, v in P.items()})
    print("살에서 남긴 삼각형 %d / %d, 몸의 그림이 맡는 사각형 %d (그 가운데 살 밑에 깔리는 고리 %d), 살 밑으로 넣는 점 %d"
          % (hp["skin_keep"].sum(), len(hp["skin_keep"]), len(hp["limb_quads"]), hp["ring"].sum(), hp["sink"].sum()))
