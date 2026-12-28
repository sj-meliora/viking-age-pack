"""head.py: 0.1.102의 게임 파일(results/lady/lady-day.glb)에서 다시 쓰는 머리를 꺼낸다.

- 살(skin): 머리와 목의 윗부분(새 몸에서 0.1.102와 점의 자리가 같은 곳), 눈과 입속. 살 아틀라스(lady-skin.png)의 UV와 정점 색(눈과 입이 열리는 정도)을 그대로 쓴다.
- 머리카락(hair), 머리카락 가닥(strand), 속눈썹(lash): 그대로 쓴다. 뼈는 이름으로 새 뼈대에 잇는다.
머리, 목, 눈꺼풀, 머리카락 뼈의 쉬는 자세가 0.1.102와 같아서(bones.py) 점의 자리를 바꾸지 않아도 된다.

head_parts(): 위의 것들과, 살과 몸의 그림(limb)이 만나는 경계의 점을 낸다.
"""
import json, os, struct, sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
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
