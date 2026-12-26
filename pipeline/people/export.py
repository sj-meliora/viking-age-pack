#!/usr/bin/env python3
"""skin.npz와 motion.npz를 게임에 넣는 GLB 하나로 내보낸다. 텍스처는 GLB에 넣지 않고 옆에 PNG로 둔다.

실행: python3 pipeline/people/export.py <설정.json> <출력 폴더> <GLB를 둘 폴더> [이름]

- 면 줄이기는 meshoptimizer(pip install meshoptimizer)로 한다. 새 정점을 만들지 않고 있던 정점만 골라 쓰므로 가중치와
  무늬 좌표가 그대로 남고, 무늬의 이음매도 지켜진다. 부품마다의 목표는 설정의 export.faces에 있다.
- 재질은 셋이다: 0 살(얼굴, 목, 손, 눈), 1 머리카락(투명한 끝), 2 옷. 밤 옷에는 셋이 더 있다: 3 팔다리, 4 신에 가리는 발, 5 신. 6은 속눈썹이다.
  발과 신은 따로 된 메시(`<이름>_feet`, `<이름>_shoes`)라서, 게임이 신을 신길 때와 벗길 때 하나만 보이게 한다.
- 밤 옷은 살과 머리카락의 텍스처를 낮 옷과 함께 쓰므로, 옷과 팔다리의 텍스처만 새로 적는다.
- 좌표는 glTF의 규칙(Y가 위, 앞이 +Z)으로 바꾼다.
"""
import json
import os
import shutil
import struct
import sys

import numpy as np
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conf  # noqa: E402
import occlude  # noqa: E402
import posed  # noqa: E402

C = np.array([[1, 0, 0], [0, 0, 1], [0, -1.0, 0]])            # (왼쪽, 뒤, 위) -> (왼쪽, 위, 앞)
MATS = ("skin", "hair", "cloth", "limb", "feet", "shoes", "lash", "strand")
APART = ("feet", "shoes", "lash")


def split(M):
    """무늬 좌표의 이음매에서 정점을 나눈다: (정점, 결, 무늬 좌표, 뼈, 몫, 삼각형, 재질, 부품)."""
    off = np.cumsum([0] + [len(M.r[k + ".v"]) for k in M.keys]); f = M.T.reshape(-1); uv = M.UV.reshape(-1, 2)
    q = np.round(uv * 16384).astype(np.int64); key = f.astype(np.int64) << 34 | (q[:, 0] + 8192) << 17 | (q[:, 1] + 8192)
    _, i, inv = np.unique(key, return_index=True, return_inverse=True)
    part = np.searchsorted(off, f[::3], "right") - 1
    return M.v[f[i]], M.n0[f[i]], uv[i], M.j[f[i]], M.w[f[i]], inv.reshape(-1, 3), M.K.astype(int), part


def reduce(v, n, uv, t, target, lock=None, err=0.02):
    import ctypes as ct
    from meshoptimizer._loader import lib
    fn = lib.meshopt_simplifyWithAttributes; F, U, Z = ct.POINTER(ct.c_float), ct.POINTER(ct.c_uint), ct.c_size_t
    fn.argtypes = [U, U, Z, F, Z, Z, F, Z, F, Z, ct.c_void_p, Z, ct.c_float, ct.c_uint, F]; fn.restype = Z   # 파이썬 묶음은 인자의 형을 정해 두지 않았다
    use = np.unique(t); mp = np.zeros(len(v), np.uint32); mp[use] = np.arange(len(use))
    p = v[use].astype("f4"); at = np.concatenate([n[use], uv[use]], 1).astype("f4"); idx = mp[t].astype(np.uint32).ravel(); dst = np.zeros_like(idx)
    L = np.zeros(len(use), np.uint8) if lock is None else lock[use].astype(np.uint8); r = ct.c_float(0); aw = np.array([0.02, 0.02, 0.02, 0.15, 0.15], "f4")
    fp = lambda a: a.ctypes.data_as(F)
    k = fn(dst.ctypes.data_as(U), idx.ctypes.data_as(U), len(idx), fp(p), len(p), 12, fp(at), 20, fp(aw), 5, L.ctypes.data, int(target) * 3, err, 0, ct.byref(r))
    return use[dst[:k].reshape(-1, 3)], float(r.value)


def trs(G, par):
    """뼈마다의 자리(뼈대 좌표)에서 부모에 대한 이동과 회전."""
    from scipy.spatial.transform import Rotation as Ro
    L = G if par is None else np.linalg.inv(par) @ G
    U, _, Vt = np.linalg.svd(L[..., :3, :3]); q = Ro.from_matrix((U @ Vt).reshape(-1, 3, 3)).as_quat().reshape(*L.shape[:-2], 4)
    if q.ndim == 2:
        for i in range(1, len(q)):
            if q[i] @ q[i - 1] < 0:
                q[i] *= -1
    return L[..., :3, 3], q


def write(path, name, prims, names, parent, rest, clips, uv2={}):
    buf, views, acc = bytearray(), [], []

    def add(a, ct, typ, target=None, mm=False, norm=False):
        while len(buf) % 4:
            buf.append(0)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes, **({"target": target} if target else {})}); buf.extend(a.tobytes())
        x = {"bufferView": len(views) - 1, "componentType": ct, "count": len(a), "type": typ, **({"normalized": True} if norm else {})}
        if mm:
            b = a.reshape(len(a), -1); x["min"], x["max"] = b.min(0).tolist(), b.max(0).tolist()
        acc.append(x); return len(acc) - 1
    P = {"": []}
    for k, (v, n, uv, j, w, t, col) in prims.items():
        wq = np.floor(w * 255 + 0.5).astype(int); wq[:, 0] += 255 - wq.sum(1)
        P.setdefault("_" + k if k in APART else "", []).append({"attributes": {"POSITION": add((v @ C.T).astype("<f4"), 5126, "VEC3", 34962, True), "NORMAL": add((n @ C.T).astype("<f4"), 5126, "VEC3", 34962),
                                 "TEXCOORD_0": add(uv.astype("<f4"), 5126, "VEC2", 34962), "JOINTS_0": add(np.where(wq > 0, j, 0).astype("u1"), 5121, "VEC4", 34962),
                                 "WEIGHTS_0": add(wq.astype("u1"), 5121, "VEC4", 34962, norm=True),
                                 **({} if col is None else {"COLOR_0": add(col, 5121, "VEC4", 34962, norm=True)}), **({"TEXCOORD_1": add(uv2[k].astype("<f4"), 5126, "VEC2", 34962)} if k in uv2 else {})},
                  "indices": add(t.astype("<u2").reshape(-1), 5123, "SCALAR", 34963), "material": list(prims).index(k)})
    K = np.eye(4); K[:3, :3] = C; G0 = K @ rest; n = len(names); nodes = []
    for i in range(n):
        p, q = trs(G0[i], G0[parent[i]] if parent[i] >= 0 else None)
        nd = {"name": names[i], "translation": p.tolist(), "rotation": q.tolist()}; ch = [c for c in range(n) if parent[c] == i]
        if ch:
            nd["children"] = ch
        nodes.append(nd)
    nodes += [{"name": name + a, "mesh": i, "skin": 0} for i, a in enumerate(P)]; nodes.append({"name": name + "_rig", "children": [i for i in range(n) if parent[i] < 0] + list(range(n, len(nodes)))})
    an = []
    for nm, D in clips.items():
        D = np.concatenate([D, D[:1]]); G = K @ D @ rest; ti = add((np.arange(len(D)) / 30).astype("<f4"), 5126, "SCALAR", None, True); sm, ch = [], []
        for i in range(n):
            p, q = trs(G[:, i], G[:, parent[i]] if parent[i] >= 0 else None); p0, q0 = trs(G0[i], G0[parent[i]] if parent[i] >= 0 else None)
            for path_, a, b, tol, typ in (("rotation", q, q0, 2e-4, "VEC4"), ("translation", p, p0, 2e-4, "VEC3")):
                if min(np.abs(a - b).max(), np.abs(a + b).max() if typ == "VEC4" else 9) < tol:
                    continue
                sm.append({"input": ti, "output": add(a.astype("<f4"), 5126, typ), "interpolation": "LINEAR"}); ch.append({"sampler": len(sm) - 1, "target": {"node": i, "path": path_}})
        an.append({"name": nm, "samplers": sm, "channels": ch})
    ibm = np.linalg.inv(G0).transpose(0, 2, 1).astype("<f4").reshape(-1, 16)
    js = {"asset": {"version": "2.0", "generator": "viking-age-pack people/export.py"}, "scene": 0, "scenes": [{"nodes": [len(nodes) - 1]}], "nodes": nodes,
          "meshes": [{"name": name + a, "primitives": b} for a, b in P.items()],
          "materials": [{"name": m, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.8}, "doubleSided": m in ("hair", "cloth", "shoes", "lash", "strand")} for m in prims],
          "skins": [{"joints": list(range(n)), "inverseBindMatrices": add(ibm, 5126, "MAT4")}], "animations": an, "accessors": acc, "bufferViews": views}
    while len(buf) % 4:
        buf.append(0)
    js["buffers"] = [{"byteLength": len(buf)}]; j = json.dumps(js, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(buf)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


def bleed(cfg, path):
    """조각 사이의 빈 곳을 가장 가까운 조각의 색으로 채운다. 비워 두면 줄어든 그림(밉맵)에서 옷의 이음매에 흰 줄이 생긴다."""
    from PIL import Image
    a = np.asarray(Image.open(path) if isinstance(path, str) else path); m = np.zeros(a.shape[:2], bool)
    for q in cfg["atlas"]["cloth"].values():
        if isinstance(q, list) and len(q) == 4: x, y, w, h = q; m[y:y + h, x:x + w] = True
    i = nd.distance_transform_edt(~m, return_distances=False, return_indices=True); return Image.fromarray(a[i[0], i[1]])


def inset(cfg, uv, px=5):
    """천의 무늬 좌표를 조각의 가장자리에서 조금 안으로 들인다. 이음매에서 옆 조각의 색이 섞이지 않게 한다."""
    W, H = cfg["atlas"]["cloth"]["size"]; p = uv * [W, H]; o = p.copy()
    for q in cfg["atlas"]["cloth"].values():
        if isinstance(q, list) and len(q) == 4 and min(q[2:]) > 100:
            x, y, w, h = q; b = (p[:, 0] >= x - 1) & (p[:, 0] <= x + w + 1) & (p[:, 1] >= y - 1) & (p[:, 1] <= y + h + 1)
            o[b] = [x + px, y + 2] + (p[b] - [x, y]) * [(w - 2 * px) / w, (h - 4) / h]
    return o / [W, H]


def silver(raw, o, box, q):
    """가슴의 은빛 띠. 밝은 색을 누르는 단계(soft)를 거치면 무늬가 바래므로, 띠의 자리만 원래의 대비로 되돌린다. 뒤와 옆의 그림에서 온 도막은
    바탕의 줄이 검고 테두리가 주황빛이라, 앞과 같은 남색과 은빛으로 맞춘다. q = [띠의 평균 밝기, 대비, 테두리의 채도, 이 행까지 찾는다, 옆과 뒤의 밝기를 앞에 맞추는 몫]"""
    x, y, w, h = box; n = int(q[3]); c = raw[y:y + n, x:x + w].copy(); l = c @ [0.2126, 0.7152, 0.0722]; on = nd.binary_opening((l > .13) & (c[..., 0] > .8 * c[..., 2]), np.ones((1, 3))); has = on.any(0)
    top, low = np.argmax(on, 0).astype(float), n - 1 - np.argmax(on[::-1], 0).astype(float); k = np.arange(w)
    top, low = (nd.gaussian_filter1d(nd.median_filter(np.interp(k, k[has], v[has]), 15, mode="wrap"), 1.5, mode="wrap") for v in (top, low)); r = np.arange(n)[:, None]; m = (np.clip(r - top + 1, 0, 1) * np.clip(low - r + 1, 0, 1))[..., None]
    warm = np.clip((c[..., 0] / np.maximum(c[..., 2], 1e-3) - 1.5) / .6, 0, 1)[..., None]; l_ = l[..., None]; c = c * (1 - warm) + (l_ + (c - l_) * q[2]) * warm
    dark = np.clip((.12 - l) / .08, 0, 1)[..., None]; c = c * (1 - dark) + l_ * np.array([.47, .94, 3.14]) * dark
    one = nd.gaussian_filter1d((l * m[..., 0]).sum(0) / np.maximum(m.sum(0)[:, 0], 1), 14, mode="wrap"); even = (one[w // 2 - 40:w // 2 + 40].mean() / one) ** q[4]; l_ = l_ * even[:, None]; c = c * even[:, None]      # 옆과 뒤의 그림은 앞보다 어둡다
    mid = np.median(l_[m > .5]); c = c * (np.maximum(l_, .004) / mid) ** (q[1] - 1); c = np.clip(c * q[0] / (c @ [0.2126, 0.7152, 0.0722])[m[..., 0] > .5].mean(), 0, 1); o = o.copy(); b = o[y:y + n, x:x + w]; b[:] = b * (1 - m) + c * m; return o


def tone(cfg, out, dst, tc):
    """그림에서 읽은 색에는 스튜디오의 빛이 섞여 있어서 게임의 해 아래에서는 하얗게 날아간다. 주인공의 살과 천에 맞춰 빛의 몫을 뺀다.
    값은 [밝기의 배율, 채도의 배율]이고, 선형의 색에 곱한다."""
    from PIL import Image
    lin = lambda a: np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    srgb = lambda a: np.where(a <= 0.0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, 1) ** (1 / 2.4) - 0.055)
    def f(c, k):
        l = (c @ [0.2126, 0.7152, 0.0722])[..., None]; return np.clip((l + (c - l) * k[1]) * k[0], 0, 1)
    def soft(c, k):                                          # 밝은 무늬가 해 아래에서 하얗게 날아가지 않게, k[0]보다 밝은 몫을 k[1]배로 누른다
        l = np.maximum(c @ [0.2126, 0.7152, 0.0722], 1e-5); return c * (np.where(l > k[0], k[0] + (l - k[0]) * k[1], l) / l)[..., None]
    for nm in ("skin", "hair", "cloth") if cfg["outfit"] == "day" else ("cloth", "limb"):
        a = np.asarray(Image.open(os.path.join(out, nm + ".png"))).astype(float) / 255
        if nm == "hair" and os.path.exists(os.path.join(out, "slide.npz")):        # 줄인 그물에 맞춰 옮겨 그린다
            D = np.load(os.path.join(out, "slide.npz"))["D"].astype("f4"); n = a.shape[0]; D = nd.zoom(D, (n / D.shape[0], n / D.shape[1], 1), order=1) * n; y, x = np.mgrid[:n, :n]; on = np.abs(D).max(-1) > .02; to = [y[on] + D[on][:, 1], x[on] + D[on][:, 0]]; b = a.copy(); b[on] = np.stack([nd.map_coordinates(a[..., i], to, order=1, mode="nearest") for i in range(a.shape[2])], 1); a = b
        c = lin(a[..., :3]); raw_l = c @ [0.2126, 0.7152, 0.0722]
        if nm == "cloth":
            A = cfg["atlas"]["cloth"]; o = f(c, tc["other"])
            for q, k in tc["cloth"].items():
                x, y, w, h = A[q]; b = f(c[y:y + h, x:x + w], k)
                if q in tc.get("calm", {}):                  # 올은 weave.png가 그리므로, 뭉개진 결은 지우고 넓은 주름만 남긴다. 금빛 띠의 둘레는 그대로 둔다
                    z = c[y:y + h, x:x + w]; g = nd.binary_dilation((z[..., 1] > .28 * z[..., 0]) & (z[..., 2] < .62 * z[..., 0]) & (z[..., 0] > .12), iterations=3).astype(float); r = tc["calm"][q]; m = nd.gaussian_filter(1 - g, r); s_ = np.stack([nd.gaussian_filter(b[..., e] * (1 - g), r) for e in range(3)], -1) / np.maximum(m, 1e-3)[..., None]; g = nd.gaussian_filter(g, 1.5)[..., None]; b = b * g + s_ * (1 - g)
                if len(k) > 2: # 그림의 주름 그늘이 무늬처럼 보여서 넓은 얼룩만 옅게 한다
                    l = b.mean(2); b = np.clip(b * ((l.mean() / np.clip(nd.gaussian_filter(l, k[3] if len(k) > 3 else 9, mode="nearest"), 1e-3, 1)) ** k[2])[..., None], 0, 1)
                b = soft(b, tc["soft"][q]) if q in tc.get("soft", {}) else b
                if "gold" in tc and q in tc["gold"][0]:      # 드레스의 채도를 낮출 때 금빛 띠까지 바래지 않게, 노란 자리는 따로 맞춘다
                    z = c[y:y + h, x:x + w]; g = nd.gaussian_filter(((z[..., 1] > .28 * z[..., 0]) & (z[..., 2] < .62 * z[..., 0]) & (z[..., 0] > .12)).astype(float), .7)[..., None]; b = b * (1 - g) + f(z, tc["gold"][1]) * g
                o[y:y + h, x:x + w] = b
            if "band" in tc: o = silver(c, o, A["dress"], tc["band"])
            if "coin" in tc:                                 # 은화는 매끈해서 해를 받으면 하얗게 뜬다. 원의 안쪽만 어둡게 하고 새긴 무늬의 대비를 올린다: [밝기의 배율, 대비]
                E = cfg["cloth"]["beads"]; x0, y0, x1, y1 = E["crop"]; x, y, w, h = A["beads"]; Y, X = np.mgrid[y:y + h, x:x + w]; z = o[y:y + h, x:x + w]
                for cx, cy, r in E["coins"]:
                    d = np.hypot((X + .5 - x) / w * (x1 - x0) + x0 - cx, (Y + .5 - y) / h * (y1 - y0) + y0 - cy) / r; m = np.clip((1.12 - d) / .06, 0, 1)[..., None]; l = z @ [0.2126, 0.7152, 0.0722]; g = np.clip((l / np.median(l[d < .9])) ** (tc["coin"][1] - 1), .4, 1.8)[..., None]
                    z[:] = z * (1 - m) + np.clip(z * tc["coin"][0] * g, 0, 1) * m
            c = o
        else:
            raw = c; c = f(c, tc["skin" if nm == "limb" else nm])
            if nm == "skin" and "rosy" in tc:                    # 붉은 자리(볼, 입술)일수록 채도와 밝기를 따로: 붉은 정도(빨강 − 초록, 밝기에 대한 몫)의 눈금, 채도, 밝기
                l = raw @ [0.2126, 0.7152, 0.0722]; r = nd.gaussian_filter((raw[..., 0] - raw[..., 1]) / np.maximum(l, 0.02), 2); q = tc["rosy"]
                c = np.clip((l[..., None] + (raw - l[..., None]) * np.interp(r, q[0], q[1])[..., None]) * (tc["skin"][0] * np.interp(r, q[0], q[2]))[..., None], 0, 1)
            if nm == "skin" and "ear" in tc:                     # 귀에는 얕은 그늘이 많아서, 붉은 정도마다 채도를 바꾸면 주황색 테가 생긴다. 귀는 한 값으로 맞춘다: [밝기, 채도, 가장자리를 섞는 폭]. 자리는 look.ear
                q, e = tc["ear"], cfg["look"]["ear"]; n = c.shape[0]; y, x = np.mgrid[:n, :n] / n; low = y > .5; r = np.hypot((x - e[0] - np.where(low, cfg["look"].get("ear_other", 0), 0)) / e[2], (np.minimum(y, 1 - y) - e[1]) / e[3])
                m = np.clip((1.1 - r) / q[2], 0, 1)[..., None]; c = c * (1 - m) + f(raw, q[:2]) * m
            if nm == "skin" and "tint" in tc:                    # 해가 노란 만큼 살의 색조를 되돌린다. 흰자는 살이 아니므로 따로 맞춘다(white: 채도와 색조)
                ey = c[tuple(slice(p, p + cfg["atlas"]["skin"]["eye"][2]) for p in cfg["atlas"]["skin"]["eye"][1::-1])].copy(); c = np.clip(c * tc["tint"], 0, 1)
                if "white" in tc: ex, ey_, ew = cfg["atlas"]["skin"]["eye"][:3]; c[ey_:ey_ + ew, ex:ex + ew] = np.clip(f(ey, [1.0, tc["white"][0]]) * tc["white"][1], 0, 1)
            if nm == "skin" and "temple" in tc:                  # 살에 그린 이마 둘레의 머리카락. 게임이 밝은 색을 눌러서 살과 잘 나뉘지 않으므로 짙게 한다
                q = tc["temple"]; l = nd.gaussian_filter(raw @ [0.2126, 0.7152, 0.0722], 1); d = nd.distance_transform_edt(a[..., 3] < 0.78); y = np.abs(np.arange(l.shape[0]) - q["mid"])[:, None]
                reach = np.interp(y, q["row"], q["reach"]); near = np.clip((reach - d) / (0.3 * reach), 0, 1) * (d > 0) * (a[..., 3] > 0.45)
                skin = nd.gaussian_filter(nd.percentile_filter(l[::8, ::8], 85, 21), 6).repeat(8, 0).repeat(8, 1)[:l.shape[0], :l.shape[1]]
                h = np.clip(((skin - l) / np.maximum(skin, 0.02) - q["diff"][0]) / (q["diff"][1] - q["diff"][0]), 0, 1); h = h * near; c = c * (1 - q.get("dark", 0) * h[..., None])
                if "hair" in q:                                  # 살에 그린 머리카락은 머리카락의 색조와 빛으로 그린다. 투명도에 머리카락의 몫을 적어서 셰이더가 잇는다
                    h = nd.gaussian_filter(np.maximum(h, np.clip((a[..., 3] - .5) * 2, 0, 1)), .8); c = c * (1 - h[..., None]) + np.clip(f(raw, q["hair"]), 0, 1) * h[..., None]; a[..., 3] = np.where(a[..., 3] > .45, np.maximum(.502, .5 + .5 * h), a[..., 3])
            if nm == "skin" and "wisp" in tc:                    # 살로 표시된 가는 잔머리(이마의 가장자리, 귀 앞). 화면이 어두운 살을 주황빛으로 짙게 해서 주황색 선이 된다. 둘레보다 어두운 가닥만 채도와 색조를 머리카락 쪽으로 옮긴다
                q = tc["wisp"]; l = raw @ [0.2126, 0.7152, 0.0722]; m = np.zeros(l.shape, "f4")
                for x0, y0, x1, y1 in q["at"]: m[y0:y1, x0:x1] = 1
                m = nd.gaussian_filter(m, 6) * np.clip(1 - np.abs(a[..., 3] - .5) * 2, 0, 1) * (a[..., 3] > .45); base = nd.gaussian_filter(nd.percentile_filter(l[::4, ::4], 75, 15), 4).repeat(4, 0).repeat(4, 1)[:l.shape[0], :l.shape[1]]
                h = np.clip((1 - nd.gaussian_filter(l, .7) / np.maximum(base, .02) - q["diff"][0]) / (q["diff"][1] - q["diff"][0]), 0, 1) * m; c = c * (1 - h[..., None]) + np.clip(f(c, [1, q["satur"]]) * q["tint"], 0, 1) * h[..., None]
            if nm == "skin" and "lips" in tc:                    # 입술이 맞닿는 선. 그물의 입꼬리가 사진보다 조금 안쪽이라 그 자리에 밝은 살이 찍혀 흰 줄이 된다. 입안에서 reach px 안의 밝은 살을 짙은 입술색으로 바꾸고, 입술의 색조를 맞춘다
                q = tc["lips"]; x0, y0, x1, y1 = q["box"]; b = np.s_[y0:y1, x0:x1]; z = raw[b]; l = z @ [0.2126, 0.7152, 0.0722]; r = nd.gaussian_filter((z[..., 0] - z[..., 1]) / np.maximum(l, .02), 1.5); hole = nd.binary_opening(l < q["hole"], iterations=2); full = nd.binary_closing(np.pad(hole, 9), iterations=q.get("close", 1))[9:-9, 9:-9]; c[b][full & ~hole] = np.median(c[b][hole], 0); hole = full; d = nd.distance_transform_edt(~hole)
                lip = np.clip((r - q["red"][0]) / (q["red"][1] - q["red"][0]), 0, 1) * (l > q["hole"]); to = np.median(c[b][(lip > .9) & (d < 30)], 0); near = np.clip(1 - d / q["reach"], 0, 1) ** .6 * ~hole; t = c[b] * (1 - lip[..., None] * (1 - np.array(q["tint"])))
                k = near * np.clip((t @ [0.2126, 0.7152, 0.0722]) / max(to @ [0.2126, 0.7152, 0.0722] * q["dark"], 1e-3) - 1, 0, 1); k = nd.gaussian_filter(k, .8) * ~hole; Y, X = np.mgrid[y0:y1, x0:x1]
                for cx, cy, rx, ry in q.get("corner", []): k = np.maximum(k, np.exp(-((X - cx) / rx) ** 2 - ((Y - cy) / ry) ** 2) * np.clip((t @ [0.2126, 0.7152, 0.0722]) / (to @ [0.2126, 0.7152, 0.0722] * q["dark"]) - 1, 0, 1) * ~hole)      # 입꼬리
                c[b] = t * (1 - k[..., None]) + to * q["dark"] * k[..., None]
                mid = (X * hole).sum(1) / np.maximum(hole.sum(1), 1); on = hole.any(1); mid = np.where(on, mid, np.median(mid[on])); on = np.clip(1.5 - nd.distance_transform_edt(~on) / 3, 0, 1)[:, None]; seam = b, np.clip(1 - (d * np.where(X > mid[:, None], q["seam"][4], 1) - q["seam"][0]) / q["seam"][1], 0, 1) * on if "seam" in q else None
            if nm == "skin" and "iris_scale" in tc:              # 눈동자의 크기: [홍채의 반지름(눈 그림의 폭에 대한 몫), 줄이는 비]. 흰자는 바깥으로 갈수록 덜 옮긴다
                r1, s_ = tc["iris_scale"]; e = cfg["atlas"]["skin"]["eye"]; b = np.s_[e[1]:e[1] + e[2], e[0]:e[0] + e[2]]; y, x = np.mgrid[:e[2], :e[2]]; X, Y = x + .5 - e[2] / 2, y + .5 - e[2] / 2; d = np.hypot(X, Y) / e[2]; k = np.interp(d, [0, r1 * s_, r1 * 1.6, 1], [0, r1, r1 * 1.6, 1]) / np.maximum(d, 1e-6); to = np.stack([Y * k + e[2] / 2 - .5, X * k + e[2] / 2 - .5]); q = c[b].copy(); c[b] = np.stack([nd.map_coordinates(q[..., i], to, order=1, mode="nearest") for i in range(3)], -1)
            if nm == "skin" and "iris" in tc:                    # 게임은 눈꺼풀의 그늘을 한 번 더 곱하고 해가 노랗다. 눈동자의 고리만 밝히고 푸른 쪽으로 옮긴다: 안쪽과 바깥쪽 반지름(눈 그림의 폭에 대한 몫), 밝기, 채도, 색조
                r0, r1, m, st, tint, *more = tc["iris"]; e = cfg["atlas"]["skin"]["eye"]; y, x = np.mgrid[:c.shape[0], :c.shape[1]]
                if more:                                         # [동공의 지금 반지름, 새 반지름, 테를 어둡게 하는 몫]: 낮은 해상도에서는 동공이 번져서 사진보다 크게 보인다
                    p0, p1, rim = more[0]; X, Y = x + .5 - e[0] - e[2] / 2, y + .5 - e[1] - e[2] / 2; d = np.hypot(X, Y) / e[2]; k = np.interp(d, [0, p1, r1], [0, p0, r1]) / np.maximum(d, 1e-6); on = d < r1
                    to = np.stack([Y[on] * k[on] + e[1] + e[2] / 2 - .5, X[on] * k[on] + e[0] + e[2] / 2 - .5]); c[on] = np.stack([nd.map_coordinates(c[..., i], to, order=1) for i in range(3)], 1); c = c * (1 - rim * np.exp(-((d - r1 + .010) / .016) ** 2) * (d < .4))[..., None]
                d = np.hypot(x + .5 - e[0] - e[2] / 2, y + .5 - e[1] - e[2] / 2) / e[2]; w = (np.clip((d - r0) / .03, 0, 1) * np.clip((r1 - d) / .012, 0, 1))[..., None]; c = c * (1 - w) + np.clip(f(c, [m, st]) * tint, 0, 1) * w
            if nm == "hair" and "hair_tint" in tc:               # 하늘의 푸른빛에 머리카락의 붉은 기가 씻겨 나간 만큼 되돌린다. 머리띠의 자리(px)는 뺀다
                k, (x0, y0, x1, y1) = tc["hair_tint"]; band = c[y0:y1, x0:x1].copy(); c = np.clip(c * k, 0, 1)
                if "band_satur" in tc: lb = (band[..., :3] @ np.array([.2126, .7152, .0722], band.dtype))[..., None]; band[..., :3] = lb + (band[..., :3] - lb) * tc["band_satur"]      # 게임의 빛에서 남색이 영상보다 두 배 짙은 파랑으로 나왔다
                c[y0:y1, x0:x1] = band
            for x0, y0, x1, y1, m, st, k0, k1, *g in tc.get("parts", {}).get(nm, []):      # 조각마다 따로: 자리(px), 밝기, 채도, 누르기 시작하는 밝기, 남기는 몫, (무늬의 대비)
                b = np.s_[y0:y1, x0:x1]; q = f(c[b], [m, st])
                if g: l = np.maximum(q @ [0.2126, 0.7152, 0.0722], 1e-4); l0 = np.exp(np.log(l).mean()); q = np.clip(q * ((l / l0) ** (g[0] - 1))[..., None], 0, 1)
                c[b] = soft(q, [k0, k1])
            if "gain" in tc and nm in ("skin", "hair"):          # 게임 화면을 영상과 견주어 쌓은 배율(turn/ingame.py)
                g = os.path.join(HERE, "..", "..", tc["gain"])
                if os.path.exists(g):
                    z = {q: v.astype("f4") / 60 for q, v in np.load(g).items() if "." not in q}; n = c.shape[0]; k = nd.zoom(z[nm], (n / z[nm].shape[0], n / z[nm].shape[1], 1), order=1); c = np.clip(c * 2 ** k, 0, 1)
                    if nm + ".knot" in np.load(g).files:     # 밝기의 단계마다 곱할 값. 따로 다루는 네모(머리띠, 땋은 머리)와 눈알에는 쓰지 않는다
                        w = np.load(g); u = np.stack([np.interp(np.log2(raw_l + 1e-3), w[nm + ".knot"], w[nm + ".curve"][:, i]) for i in range(3)], -1); keep = cfg["turn"]["ingame"].get("apart", []) if nm == "hair" else [[q / 2 for q in (cfg["atlas"]["skin"]["eye"][0], cfg["atlas"]["skin"]["eye"][1], cfg["atlas"]["skin"]["size"], cfg["atlas"]["skin"]["size"])]]
                        for kb in ([keep] if keep and not isinstance(keep[0], list) else keep): x0, y0, x1, y1 = [int(q * n / 1024) for q in kb[:4]]; u[y0:y1, x0:x1] = 0
                        c = np.clip(c * 2 ** u, 0, 1)
                    for zone, q in cfg["turn"].get("rankcurve", {}).items():      # 땋은 머리와 머리띠: 밝기의 단계마다 맞춘 곡선으로(turn/rankcurve.py)
                        if q["tex"] != nm or "box" not in q or zone + ".knot" not in np.load(g).files: continue
                        w = np.load(g); x0, y0, x1, y1 = [int(v * n / 1024) for v in q["box"]]; b = np.s_[y0:y1, x0:x1]; c[b] = np.clip(c[b] * 2 ** np.stack([np.interp(np.log2(raw_l[b] + 1e-3), w[zone + ".knot"], w[zone + ".curve"][:, i]) for i in range(3)], -1), 0, 1)
                    if nm == "skin" and "ear.knot" in np.load(g).files:      # 귀는 밝기의 단계마다 맞춘 곡선으로(turn/rankcurve.py)
                        w = np.load(g); e = cfg["look"]["ear"]; y, x = np.mgrid[:n, :n] / n; low = y > .5; m = np.clip((1.1 - np.hypot((x - e[0] - np.where(low, cfg["look"].get("ear_other", 0), 0)) / e[2], (np.minimum(y, 1 - y) - e[1]) / e[3])) / .25, 0, 1)[..., None]
                        c = np.clip(c * 2 ** (m * np.stack([np.interp(np.log2(raw_l + 1e-3), w["ear.knot"], w["ear.curve"][:, i]) for i in range(3)], -1)), 0, 1)
                    if nm == "skin":
                        e = cfg["atlas"]["skin"]["eye"]; y, x = np.mgrid[:e[2], :e[2]]; d = np.hypot(x + .5 - e[2] / 2, y + .5 - e[2] / 2) / e[2]; m = np.linspace(0, .5, 26); m = (m[1:] + m[:-1]) / 2; b = np.s_[e[1]:e[1] + e[2], e[0]:e[0] + e[2]]
                        c[b] = np.clip(c[b] / 2 ** k[b] * 2 ** np.stack([z["eye"][np.digitize(d, np.linspace(0, .5, 26)[1:-1]), i] if "eye" in cfg["turn"].get("ingame", {}) else np.interp(d, m, z["eye"][:, i]) for i in range(3)], -1), 0, 1)
        if nm == "skin" and "sclera" in tc:                      # 흰자만의 밝기: [이 반지름(눈 그림의 폭에 대한 몫)에서 시작해 이 반지름부터 다, 곱하는 색]
            r0, r1, k = tc["sclera"]; e = cfg["atlas"]["skin"]["eye"]; y, x = np.mgrid[:e[2], :e[2]]; w = np.clip((np.hypot(x + .5 - e[2] / 2, y + .5 - e[2] / 2) / e[2] - r0) / (r1 - r0), 0, 1)[..., None]; c[e[1]:e[1] + e[2], e[0]:e[0] + e[2]] *= 1 - w * (1 - np.array(k))
        if nm == "skin" and "fine" in tc:                        # 입처럼 좁은 자리를 화소마다 맞춘 배율(turn/fine.py)
            g = os.path.join(HERE, "..", "..", tc["fine"])
            if os.path.exists(g):
                g = np.load(g)
                for i, (x0, y0, x1, y1) in enumerate(cfg["turn"]["fine"]["box"]): q, k = c[y0:y1, x0:x1], g["k%d" % i]; dark = np.clip((q.mean(-1, keepdims=True) - 0.02) / 0.03, 0, 1); c[y0:y1, x0:x1] = np.clip(q * 2 ** np.where(k > 0, k * dark, k), 0, 1)      # 입 안의 어두운 틈은 밝히지 않는다
                for j, o in enumerate(cfg["turn"]["fine"].get("side", [])):      # 비스듬한 장면에서 맞춘 가는 결. 오른쪽은 뒤집어서 짝이 되는 자리에 옮긴다
                    if "s%d" % j not in g: continue
                    (x0, y0, x1, y1), k, n, (dx, dy, blur) = o["box"], g["s%d" % j], c.shape[0], o["flip"]; c[y0:y1, x0:x1] = np.clip(c[y0:y1, x0:x1] * 2 ** k, 0, 1); b = np.s_[n - y1 + dy:n - y0 + dy, x0 + dx:x1 + dx]; c[b] = np.clip(c[b] * 2 ** np.stack([nd.gaussian_filter(k[::-1, :, v], blur) for v in range(3)], -1), 0, 1)
        if nm == "skin" and "edge" in tc.get("temple", {}):      # 이마의 머리카락 자리의 경계를 서서히 옅게: [넓히는 폭, 번지는 굵기(화소), 행의 처음, 끝, 열의 처음, 끝]. 경계가 끊기면 셰이더가 바깥의 잔머리를 살로 보고 밝혀서 덩어리로 보인다
            q = tc["temple"]["edge"]; h = np.clip((a[..., 3] - .5) * 2, 0, 1); r, k = np.mgrid[:h.shape[0], :h.shape[1]]; box = np.clip(np.minimum(np.minimum(r - q[2], q[3] - r), np.minimum(k - q[4], q[5] - k)) / 30, 0, 1); far = nd.distance_transform_edt(h < .5); g = nd.gaussian_filter(np.clip(1 - far / (2 * q[0]), 0, 1), q[1]); a[..., 3] = np.where(a[..., 3] > .45, np.maximum(a[..., 3], .5 + .5 * g * box), a[..., 3])
        if nm == "skin" and "seam" in tc.get("lips", {}):         # 두 입술이 맞닿는 안쪽의 띠: [입안에서 이 화소까지 다, 그 밖으로 사라지는 폭, 가장 밝은 정도, 색조, 아랫입술 쪽에서 좁히는 비]. 배율이 푸르게 밝혀 놓으면 고개를 돌릴 때 잿빛 틈으로 보인다
            b, w = seam; q = c[b]; l = (q @ [0.2126, 0.7152, 0.0722])[..., None]; tint = np.array(tc["lips"]["seam"][3]); c[b] = q * (1 - w[..., None]) + np.minimum(l, tc["lips"]["seam"][2]) * tint / (tint @ [0.2126, 0.7152, 0.0722]) * w[..., None]
        a = np.dstack([srgb(c), a[..., 3:]])
        if nm == "skin" and "hand" in tc:                    # 손은 영상에 없어서 되먹임을 받지 못한다. 화면에서 잰 손과 얼굴의 색의 비가 사진과 같아지게 세 색에 곱한다: [칸 x0, y0, x1, y1], [빨강, 초록, 파랑], 결의 배율
            (x0, y0, x1, y1), q, k = tc["hand"]; b = np.s_[y0:y1, x0:x1]; h = lin(a[b][..., :3]); m = np.stack([nd.gaussian_filter(h[..., e], 24, mode="nearest") for e in range(3)], -1); a[b][..., :3] = srgb(np.clip(m * (np.maximum(h, 1e-4) / np.maximum(m, 1e-4)) ** k * q, 0, 1))
        if nm == "skin" and "lid" in tc:                     # 눈꺼풀의 테두리와 접힌 선은 되먹임이 색을 밀어 올려 주황빛 실선이 되었다. 원본의 눈가에서 잰 채도의 위 끝을 넘는 몫만 줄인다. 눈꺼풀 안쪽 면은 거꾸로 눈알의 푸른빛을 받아서, 살의 색조(a, b)에 아래 한도를 둔다. 칸마다 [칸 x0, y0, x1, y1], [밝기 0에서의 한도, 밝기 1마다 더하는 값], 넘는 몫을 남기는 비율, [a의 아래 한도, b의 아래 한도]
            for (x0, y0, x1, y1), q, k, w in tc["lid"]:
                b = np.s_[y0:y1, x0:x1]; h = lin(a[b][..., :3]) @ np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]]).T / np.array([.9505, 1, 1.089]); t = np.where(h > .008856, np.cbrt(h), 7.787 * h + 16 / 116); l_, a_, b_ = 116 * t[..., 1] - 16, 500 * (t[..., 0] - t[..., 1]), 200 * (t[..., 1] - t[..., 2])
                r = np.hypot(a_, b_); g = np.minimum(1, (np.minimum(r, q[0] + q[1] * l_) + k * np.maximum(r - q[0] - q[1] * l_, 0)) / np.maximum(r, 1e-6)); yy, xx = np.mgrid[0:y1 - y0, 0:x1 - x0]; e = np.clip(np.minimum(np.minimum(yy, y1 - y0 - 1 - yy), np.minimum(xx, x1 - x0 - 1 - xx)) / 24, 0, 1); g = 1 + (g - 1) * e
                d = np.minimum(1, l_ / 45) * e; a_, b_ = a_ * g, b_ * g; a_, b_ = a_ + np.maximum(w[0] - a_, 0) * d, b_ + np.maximum(w[1] - b_, 0) * d; t = np.stack([t[..., 1] + a_ / 500, t[..., 1], t[..., 1] - b_ / 200], -1); h = np.where(t > .2069, t ** 3, (t - 16 / 116) / 7.787) * np.array([.9505, 1, 1.089]); a[b][..., :3] = srgb(np.clip(h @ np.linalg.inv(np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]])).T, 0, 1))
        if nm == "skin" and "corner" in tc:                  # 입꼬리: 깊이 접힌 자리라 갈색 점이 흩어졌다. 둘레의 색으로 번지게 하고 색조를 살에 맞춘다: [x, y, 가로와 세로의 반지름], 번짐(px), 색조(a*, b*), 바꾸는 몫. 입 안(가장 어두운 곳)은 섞지 않는다
            from skimage.color import lab2rgb, rgb2lab
            for cx, cy, rx, ry, r, hue, k in tc["corner"]:
                b = np.s_[int(cy - 2 * ry - 9):int(cy + 2 * ry + 10), int(cx - 2 * rx - 9):int(cx + 2 * rx + 10)]; yy, xx = np.mgrid[b]; q = rgb2lab(np.clip(a[b][..., :3], 0, 1)); on = (q[..., 0] > 18).astype(float); d = np.maximum(nd.gaussian_filter(on, r), 1e-3)
                e = (np.clip(1.5 - np.hypot((xx - cx) / rx, (yy - cy) / ry), 0, .5) * 2) * k * nd.gaussian_filter(on, .7) * on; m = np.stack([nd.gaussian_filter(q[..., i] * on, r) / d for i in range(3)], -1); m[..., 1:] = m[..., 1:] * .4 + np.array(hue) * .6
                q = q * (1 - e[..., None]) + m * e[..., None]; a[b][..., :3] = np.clip(lab2rgb(q), 0, 1)
        if nm == "skin" and "bib" in tc:                     # 깃 위의 살: 넓은 색 얼룩(연보라, 주황)을 한 가지 살의 색조로 고르고, 턱 밑과 가슴의 밝기를 사진에 맞춘다: [칸], 색조(a*, b*), 바꾸는 몫, 번짐(px), 높이마다의 밝기
            (x0, y0, x1, y1), hue, k, r, rows = tc["bib"]; b = np.s_[y0:y1, x0:x1]; from skimage.color import lab2rgb, rgb2lab
            q = rgb2lab(np.clip(a[b][..., :3], 0, 1)); yy, xx = np.mgrid[y0:y1, x0:x1]; e = nd.gaussian_filter((a[b][..., 3] < .75).astype(float), 3) * np.clip(np.minimum(np.minimum(xx - x0, x1 - 1 - xx), np.minimum(yy - y0, y1 - 1 - yy)) / 16, 0, 1)
            for i in (1, 2): low = nd.gaussian_filter(q[..., i], r); q[..., i] += (hue[i - 1] * q[..., 0] / 60 - low) * k * e
            a[b][..., :3] = srgb(np.clip(lin(np.clip(lab2rgb(q), 0, 1)) * (1 + (np.interp(yy, *zip(*rows)) - 1) * e)[..., None], 0, 1))
        if "twin" in tc and nm in ("skin", "hair") and os.path.exists(os.path.join(HERE, "..", "..", tc["twin"])):      # 영상에 찍히지 않은 오른쪽은 다 맞춘 왼쪽을 뒤집어 옮긴다(turn/twin.py)
            sys.path.append(os.path.join(HERE, "turn")); import twin
            a = twin.apply(a, np.load(os.path.join(HERE, "..", "..", tc["twin"])), nm)
        if nm == "hair" and "mane" in tc and os.path.exists(os.path.join(HERE, "..", "..", tc["mane"]["map"])):                  # 뒤를 향한 머리카락의 채도를 뒷모습 사진에 맞춘다(turn/mane.py): a*와 b*의 배율
            from skimage.color import lab2rgb, rgb2lab
            z = np.load(os.path.join(HERE, "..", "..", tc["mane"]["map"])); big = lambda w: nd.zoom(w / 255, a.shape[0] / w.shape[0], order=1)
            w = big(z["w"]); b = w > .004; q = rgb2lab(np.clip(a[..., :3][b], 0, 1)); q[:, 1:] *= 1 + (np.array(tc["mane"]["gain"]) - 1) * w[b][:, None]; a[..., :3][b] = np.clip(lab2rgb(q), 0, 1)
            w = big(z["braid"]); b = w > .004; q = rgb2lab(np.clip(a[..., :3][b], 0, 1)); lo, part, *hue = tc["mane"]["braid"]; up = part * 4 * np.log1p(np.exp((lo - q[:, 0]) / 4)); q[:, 0] += w[b] * up; q[:, 1:] += (np.array(hue) - q[:, 1:]) * (w[b] * .7)[:, None]; a[..., :3][b] = np.clip(lab2rgb(q), 0, 1)      # 땋은 관의 뒤쪽 면: 어두운 틈이 검은 조각으로 보였다. [이 밝기보다 어두운 곳을, 이 몫만큼 올린다, 맞추는 색조 a*, b*]
        if nm == "skin" and "flush" in tc:                   # 정면에서 사진보다 밝고 창백한 자리(이마, 콧등, 턱)의 색을 옮긴다: [x, y, 가로와 세로의 반지름], 더하는 밝기와 색조(L*, a*, b*). 눈썹과 머리카락처럼 어두운 곳은 덜 바꾼다
            from skimage.color import lab2rgb, rgb2lab
            for cx, cy, rx, ry, *add in tc["flush"]:
                b = np.s_[max(0, int(cy - 2.4 * ry)):int(cy + 2.4 * ry), max(0, int(cx - 2.4 * rx)):int(cx + 2.4 * rx)]; yy, xx = np.mgrid[b]; q = rgb2lab(np.clip(a[b][..., :3], 0, 1)); r = np.hypot((xx - cx) / rx, (yy - cy) / ry)
                e = np.exp(-r ** 4 * .7) * np.clip((q[..., 0] - 35) / 20, 0, 1); a[b][..., :3] = np.clip(lab2rgb(q + e[..., None] * np.array(add)), 0, 1)
        if nm == "skin" and "tear" in tc:                    # 눈머리: 사진에서는 분홍빛인 살이 검은 점으로 찍혔다. 어두운 곳만 끌어올리고 색조를 맞춘다: [x, y, 가로와 세로의 반지름], 밝기의 아래 한도, 색조(a*, b*)
            from skimage.color import lab2rgb, rgb2lab
            for cx, cy, rx, ry in tc["tear"]["at"]:
                lo, hue = tc["tear"]["low"], tc["tear"]["hue"]; b = np.s_[int(cy - 2 * ry):int(cy + 2 * ry), int(cx - 2 * rx):int(cx + 2 * rx)]; yy, xx = np.mgrid[b]; q = rgb2lab(np.clip(a[b][..., :3], 0, 1)); e = np.exp(-np.hypot((xx - cx) / rx, (yy - cy) / ry) ** 4 * .7)
                up = 3 * np.log1p(np.exp((lo - q[..., 0]) / 3)); k = e * np.clip(up / 5, 0, 1); q[..., 0] += up * e; q[..., 1:] += (np.array(hue) - q[..., 1:]) * k[..., None]; a[b][..., :3] = np.clip(lab2rgb(q), 0, 1)
        if nm == "skin" and "nostril" in tc:                 # 콧구멍: 안쪽에 밝은 점이 흩어지고 분홍 테가 둘러 있어서, 옆에서 주황빛 틈으로 보였다. 안은 고른 짙은 색으로, 둘레는 살색으로 칠한다: [x, y, 가로와 세로의 반지름], 안의 색(L*, a*, b*), 둘레의 색조(a*, b*), 테를 고치는 폭(반지름의 배수)
            from skimage.color import lab2rgb, rgb2lab
            o = tc["nostril"]
            for cx, cy, rx, ry in o["at"]:
                b = np.s_[int(cy - 4 * ry):int(cy + 4 * ry), int(cx - 4 * rx):int(cx + 4 * rx)]; yy, xx = np.mgrid[b]; q = rgb2lab(np.clip(a[b][..., :3], 0, 1)); r = np.hypot((xx - cx) / rx, (yy - cy) / ry)
                on = ((r > 1.35) & (q[..., 0] > 30)).astype(float); d = np.maximum(nd.gaussian_filter(on, 3.5), 1e-3); m = np.stack([nd.gaussian_filter(q[..., i] * on, 3.5) / d for i in range(3)], -1); m[..., 1:] = m[..., 1:] * .5 + np.array(o["hue"]) * .5; m[..., 0] *= 1 - .2 * np.exp(-((r - 1) / .4) ** 2)
                e = (np.clip((o["reach"] - r) / .6, 0, 1) * .9)[..., None]; q = q * (1 - e) + m * e; e = np.clip((1.15 - r) / .35, 0, 1)[..., None]; q = q * (1 - e) + np.array(o["in"]) * e; a[b][..., :3] = np.clip(lab2rgb(q), 0, 1)
        if "plate" in tc and nm == "hair" and os.path.exists(os.path.join(HERE, "..", "..", tc["plate"])):                      # 옆머리의 윤곽을 맡은 반투명한 판의 색(turn/plate.py)
            o = cfg["turn"]["plate"]; g = np.load(os.path.join(HERE, "..", "..", tc["plate"]))["gain"]; n = a.shape[0]; v0, v1, v2 = (int(round(q * n)) for q in o["rows"]); u = np.clip(((np.arange(n) + .5) / n - o["cols"][0]) / (o["cols"][1] - o["cols"][0]) * o["bins"] - .5, 0, o["bins"] - 1); x0 = int((o["cols"][0] - .003) * n)
            for i, (r0, r1) in enumerate(((v0, v1), (v1, v2))): a[r0:r1, x0:, :3] = srgb(np.clip(lin(a[r0:r1, x0:, :3]) * 2 ** np.stack([np.interp(u[x0:], np.arange(o["bins"]), g[i, :, e]) for e in range(3)], 1), 0, 1))
        if nm == "hair" and "under" in tc:                       # 안쪽 머리카락의 아래 끝은 사진에서 어깨에 가려 살색이 찍혔다. 머리카락이 찍힌 자리를 뒤집어 잇는다: 이 열부터 옆으로, 목 쪽의 선 위는 아래에서
            q = tc["under"]; x0 = q["from"]; xs = np.arange(q["line"][0][0], x0); top = np.round(np.interp(xs, *zip(*q["line"]))).astype(int); n = np.arange(x0, a.shape[1])
            for r0, r1 in q["rows"]:
                for x, k in zip(xs, top): r = np.arange(k); w = min((x - xs[0]) / 12, 1); a[r0 + r, x, :3] = a[r0 + r, x, :3] * (1 - w) + a[np.minimum(r0 + 2 * k - r, r1 - 1), x, :3] * w
                a[r0:r1, x0:, :3] = a[r0:r1, np.round(x0 - 1 - (n - x0) * q["pace"]).astype(int), :3] * np.interp(n, [x0, a.shape[1] - 1], [1, q["dim"]])[:, None]
        for (x0, y0, x1, y1), (u0, u1), (v0, v1), k in tc.get("shade", {}).get(nm, []):      # 귀 뒤와 땋은 머리 밑에서 시작하는 머리카락의 그늘: [칸], 가로로 u0에서는 다 드리우고 u1에서 사라진다, 세로로 v0과 v1도 같다, 남기는 빛의 몫
            b = np.s_[y0:y1, x0:x1]; yy, xx = np.mgrid[y0:y1, x0:x1]; st = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); m = st((u1 - xx) / (u1 - u0)) * st((v1 - yy) / (v1 - v0)); a[b][..., :3] = srgb(lin(a[b][..., :3]) * (1 - (1 - k) * m)[..., None])
        if "right" in tc and nm in ("skin", "hair") and os.path.exists(os.path.join(HERE, "..", "..", tc["right"])):      # 오른쪽 영상에서 가져온 머리띠의 무늬와 머릿결(turn/right.py)
            sys.path.append(os.path.join(HERE, "turn")); import right
            a = right.apply(a, np.load(os.path.join(HERE, "..", "..", tc["right"])), nm)
        if nm == "skin" and "clear" in tc: a[..., :3] = clear(a, tc["clear"])
        a = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype("u1"))
        if nm == "cloth": a = bleed(cfg, a)
        if nm == "cloth" and "ribbon" in cfg:
            import ribbon
            a = Image.fromarray(ribbon.stamp(cfg, np.asarray(a), nm))
        a.convert("RGB" if nm == "limb" else a.mode).save(os.path.join(dst, tex_name(cfg, nm)), optimize=True)


def clear(a, o, turn=2):
    """살의 작은 점을 지운다. 둘레의 가운데값보다 어둡거나 붉고, 작고 둥근 자리만 둘레의 색으로 메운다. 가는 털과 살결은 둥글지 않거나 옅어서 남는다. 눈과 코, 입, 귀(keep의 타원)와 머리카락은 둔다. (사용자의 결정: 점과 주근깨를 넣지 않는다)"""
    from skimage.color import lab2rgb, rgb2lab
    q = rgb2lab(np.clip(a[..., :3], 0, 1)); w = np.zeros(a.shape[:2], bool)
    for x0, y0, x1, y1 in o["boxes"]: w[y0:y1, x0:x1] = True
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    for cx, cy, rx, ry in o["keep"]: w &= np.hypot((xx - cx) / rx, (yy - cy) / ry) > 1
    m = np.stack([nd.median_filter(q[..., i], o["size"]) for i in range(3)], -1); e = nd.gaussian_filter(m[..., 0] - q[..., 0], .7) + o["red"] * nd.gaussian_filter(q[..., 1] - m[..., 1], .7)
    w &= (a[..., 3] < o["hair"]) | (m[..., 0] > o["bright"])        # 이마와 관자놀이의 살은 머리카락 칸에 들어 있기도 해서 둘레의 밝기로 가린다
    lab, _ = nd.label(w & (e > o["edge"])); k = np.zeros(a.shape[:2]); n = 0
    for i, s in enumerate(nd.find_objects(lab), 1):
        b = lab[s] == i; h, l = b.shape
        if e[s][b].max() < o["peak"]: continue
        if max(h, l) > o["most"] or b.sum() < .45 * h * l or max(h, l) > 2.2 * min(h, l) + 1:      # 옅은 얼룩과 이어진 점은 진한 가운데만 떼어서 다시 본다
            b = b & (e[s] > .6 * e[s][b].max()); y, x = np.where(b); h, l = np.ptp(y) + 1, np.ptp(x) + 1
            if max(h, l) > o["most"] * .6 or b.sum() < .5 * h * l or max(h, l) > 1.8 * min(h, l) + 1: continue
        k[s] = np.maximum(k[s], b); n += 1
    k = np.clip(nd.gaussian_filter(nd.binary_dilation(k > 0, iterations=3).astype(float), 1.2), 0, 1); print("지운 점 %d개" % n); b = np.clip(lab2rgb(q + (m - q) * k[..., None]), 0, 1)
    return clear(np.dstack([b, a[..., 3]]), o, turn - 1) if turn > 1 else b


def calm(v, t, head, b, c, times=4):
    """살의 원뿔을 이웃끼리 고르게 한다. 턱선처럼 원뿔이 갑자기 바뀌는 곳에서 삼각형의 모서리가 비스듬한 금으로 보였다."""
    if not len(t):
        return b, c
    _, at = np.unique(np.round(v, 5), axis=0, return_inverse=True); at = at.ravel(); k = at.max() + 1          # 이음매에서 갈라진 정점은 한 점으로 센다
    x = np.zeros((k, 5)); full = np.concatenate([b, c[:, None], np.ones((len(c), 1))], 1)
    np.add.at(x, at[head], full); x /= np.maximum(x[:, 4:], 1)
    e = np.concatenate([at[t[:, [0, 1]]], at[t[:, [1, 2]]], at[t[:, [2, 0]]]]); e = np.unique(np.sort(e, 1), axis=0); e = e[(x[e, 4] > 0).all(1) & (e[:, 0] != e[:, 1])]
    for _ in range(times):
        y = np.zeros((k, 4)); m = np.zeros(k)
        for i, j in ((0, 1), (1, 0)):
            np.add.at(y, e[:, i], x[e[:, j], :4]); np.add.at(m, e[:, i], 1)
        on = m > 0; x[on, :4] = 0.5 * x[on, :4] + 0.5 * y[on] / m[on, None]
    q = x[at[head]]; skin = np.isin(np.flatnonzero(head), np.unique(t))
    d = q[:, :3] / (np.linalg.norm(q[:, :3], axis=1, keepdims=True) + 1e-9)
    return np.where(skin[:, None], d, b), np.where(skin, q[:, 3], c)


def shade(cfg, prims, v, n, uv, wall=0):
    """정점 색: 빛이 열린 쪽과 벌어진 각도 (occlude.py). 손은 팔과 함께 돌아서 쓰지 않으므로 0(방향 없음)으로 둔다."""
    head = (v[:, 2] > 1.05) & (np.abs(v[:, 0]) < 0.24); col = np.full((len(v), 4), 128, "u1")
    o = np.cumsum([0] + [len(q[0]) for q in prims.values()]); V, T = np.concatenate([q[0] for q in prims.values()]), np.concatenate([q[5] + i for q, i in zip(prims.values(), o)])
    b, c, f, e = occlude.cones(V, T, v[head], n[head], np.array([0, 0.03, 1.46]))
    if any(m in prims and len(prims[m][0]) == len(v) for m in ("hair", "strand")):
        # 흘러내린 머리의 안쪽 면: 그늘이 이미 그림에 칠해져 있다(turn/paint.py의 lining, turn/tips.py의 세로판). 원뿔로 또 가리면 목 옆이 새까만 판이 된다 (#55)
        i = uv[head]; q = (i[:, 0] > 0.754) & (i[:, 1] < 0.103); c = np.where(q, np.minimum(c, 0.2), c); q2 = (i[:, 0] > 0.754) & (i[:, 1] > 0.103) & (i[:, 1] < 0.235); c = np.where(q2, np.minimum(c, 0.5), c); q3 = (i[:, 0] < 0.545) & (i[:, 1] > 0.94) & ("tips" in cfg.get("turn", {})); c = np.where(q3, np.minimum(c, 0.35), c); print("안쪽 면의 정점 %d" % q.sum())
    b, c = calm(v, prims["skin"][5] if len(prims["skin"][0]) == len(v) else np.zeros((0, 3), int), head, b, c)
    col[head] = np.clip(np.round(np.concatenate([b @ C.T, c[:, None]], 1) * 127 + 128), 0, 255).astype("u1")
    x, y, w = np.array(cfg["atlas"]["skin"]["eye"]) / cfg["atlas"]["skin"]["size"]; e_ = (uv[:, 0] > x) & (uv[:, 1] > y) & (uv[:, 0] < x + w) & (uv[:, 1] < y + w) & (v[:, 2] > 1.4)
    if len(prims["skin"][0]) == len(v):
        # 눈알: R은 왼눈과 오른눈, G와 B와 A는 두 눈에 하나씩 있는 원뿔(열린 쪽의 x와 위, 각도의 코사인). 정점마다 다르게 두면 흰자에 얼룩이 진다
        i = np.flatnonzero(head); B = b @ C.T
        for s in (1, -1):
            q = e_ & (v[:, 0] * s > 0); own = np.arange(len(v)) < len(v) - wall; k = (q & own)[i] & (f > 0.12); d = (B[k] * f[k, None]).sum(0); d /= np.linalg.norm(d); a = float(np.average(c[k], weights=f[k]))
            m = np.tile([s, d[0], d[1], a], (q.sum(), 1))
            if "eye_ball" in cfg.get("look", {}): _, _, r, u = cfg["look"]["eye_ball"]; z = -v[q, 1] * 1e3; m[:, 0] = s * (.1 + .9 * np.clip((z - z[own[q]].max() + r + cfg["look"].get("eye_bulge", 1.5)) / u, 0, 1))      # 공의 가운데에서 앞으로 나온 깊이. skin.gdshader가 시선이 공에 닿는 자리를 셈한다
            col[q] = np.clip(np.round(m * 127 + 128), 0, 255).astype("u1"); print("눈의 원뿔: 방향 %s 코사인 %.2f" % (d.round(2), a))
    print("스스로 드리운 그늘: 정점 %d, 열린 몫의 중앙 %.2f, 원뿔의 어긋남(중앙, 90%%) %.2f %.2f" % (head.sum(), np.median(f), np.median(e), np.percentile(e, 90)))
    return col


def slide(cfg, v, uv, full, less, nm, rect):
    """면을 줄이면 무늬가 그물을 따라 밀려서 머리카락의 결이 잘게 꺾인다. 줄인 그물의 화소마다 원래 그물에서 같은 자리의 무늬 좌표를 찾아, 그만큼 그림을 옮겨 그릴 지도를 만든다.
    full, less: 줄이기 전과 뒤의 삼각형, rect: 그림에서의 조각(크기 1024일 때의 화소). 결과: 화소가 읽을 자리의 어긋남 (n, n, 2)"""
    from scipy.spatial import cKDTree
    n = 1024; x0, y0, w, h = rect

    def bake(t):
        q = uv[t] * n; c = q.mean(1); q = q[(c[:, 0] > x0) & (c[:, 0] < x0 + w) & (c[:, 1] > y0) & (c[:, 1] < y0 + h)]; t = t[(c[:, 0] > x0) & (c[:, 0] < x0 + w) & (c[:, 1] > y0) & (c[:, 1] < y0 + h)]; X = np.full((n, n, 3), np.nan)
        for a, f in zip(q, t):
            lo, hi = np.floor(a.min(0) - 1).astype(int).clip(0, n - 1), np.ceil(a.max(0) + 1).astype(int).clip(0, n - 1); gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1)); d = (a[1, 0] - a[0, 0]) * (a[2, 1] - a[0, 1]) - (a[2, 0] - a[0, 0]) * (a[1, 1] - a[0, 1])
            if abs(d) < 1e-9: continue
            px, py = gx + .5 - a[0, 0], gy + .5 - a[0, 1]; b1 = (px * (a[2, 1] - a[0, 1]) - py * (a[2, 0] - a[0, 0])) / d; b2 = (py * (a[1, 0] - a[0, 0]) - px * (a[1, 1] - a[0, 1])) / d; i = (b1 > -.02) & (b2 > -.02) & (b1 + b2 < 1.02)
            X[gy[i], gx[i]] = v[f[0]] + b1[i][:, None] * (v[f[1]] - v[f[0]]) + b2[i][:, None] * (v[f[2]] - v[f[0]])
        return X
    A, B = bake(full), bake(less); on, to = ~np.isnan(A[..., 0]), ~np.isnan(B[..., 0]); ya, xa = np.nonzero(on); yb, xb = np.nonzero(to); d, i = cKDTree(A[on]).query(B[to], k=6, workers=-1); k = 1 / (d ** 2 + 1e-9); k /= k.sum(1, keepdims=True); D = np.zeros((n, n, 2), "f4")
    s = np.stack([(xa[i] * k).sum(1) - xb, (ya[i] * k).sum(1) - yb], 1); far = (np.abs(np.stack([xa[i] - xb[:, None], ya[i] - yb[:, None]], -1)).max((1, 2)) > 40) | (d[:, 0] > .012); s[far] = 0; D[yb, xb] = s; m = nd.gaussian_filter(to.astype("f4"), 1.0); D = np.where((m > .05)[..., None], nd.gaussian_filter(D, (1, 1, 0)) / np.maximum(m, .05)[..., None], 0)
    print("%s: 줄인 그물에 맞춰 그림을 옮긴 거리(화소) 중앙 %.2f, 99%% %.2f, 못 찾은 몫 %.3f" % (nm, *np.percentile(np.linalg.norm(s, axis=1), [50, 99]), far.mean())); return D / n


def tex_name(cfg, nm):
    return "%s-%s%s.png" % (cfg["name"], "" if cfg["outfit"] == "day" else cfg["outfit"] + "-", nm)


def blend_w(j, w, a, b):
    """두 정점의 뼈와 무게를 반씩 섞어 큰 것 넷만 남긴다."""
    J = np.concatenate([j[a], j[b]], 1).astype(int); W = np.concatenate([w[a], w[b]], 1).astype(float) * .5; same = J[:, :, None] == J[:, None, :]; first = same.argmax(2) == np.arange(8); W = (same * W[:, None, :]).sum(2) * first; o = np.argsort(-W, 1)[:, :4]; r = np.arange(len(J))[:, None]; W = W[r, o]; return J[r, o].astype(j.dtype), (W / W.sum(1, keepdims=True)).astype(w.dtype)


def refine(cfg, p):
    """긴 모서리의 가운데에 점을 더하고 둘레의 법선을 따라 둥글린다. 가까이에서 턱선이 각진 도막으로 보이지 않는다. 이어진 면은 같은 모서리를 똑같이 나누므로 틈이 생기지 않는다."""
    v, n, uv, j, w, t = p; o = cfg["export"]["refine"]
    for bx, by, z0, z1, longest in [[*o["box"], o["edge"]]] * o["times"] + o.get("fine", []):
        at = np.unique(np.round(v * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1); u, inv = np.unique(e, axis=0, return_inverse=True); inv = inv.ravel().reshape(3, -1).T
        a, b = u.T; m = (v[a] + v[b]) / 2; cut = (np.linalg.norm(v[a] - v[b], axis=1) > longest) & (np.abs(m[:, 0]) < bx) & (m[:, 1] < by) & (m[:, 2] > z0) & (m[:, 2] < z1)
        if not cut.any(): continue
        N = np.zeros((at.max() + 1, 3)); np.add.at(N, at, n); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9; na, nb = N[at[a]], N[at[b]]; q = m - .5 * na * ((m - v[a]) * na).sum(1, keepdims=True) - .5 * nb * ((m - v[b]) * nb).sum(1, keepdims=True); sharp = np.clip((na * nb).sum(1, keepdims=True) * 2 - .4, 0, 1); q = m + (q - m) * o["round"] * sharp
        k = np.flatnonzero(cut); new = np.full(len(u), -1); new[k] = len(v) + np.arange(len(k)); nn = n[a[k]] + n[b[k]]; J, W = blend_w(j, w, a[k], b[k]); v = np.concatenate([v, q[k].astype(v.dtype)]); n = np.concatenate([n, (nn / (np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9)).astype(n.dtype)]); uv = np.concatenate([uv, ((uv[a[k]] + uv[b[k]]) / 2).astype(uv.dtype)]); j = np.concatenate([j, J]); w = np.concatenate([w, W])
        out = []
        for (x, y, z), (xy, yz, zx) in zip(t.tolist(), new[inv].tolist()):
            c = (xy >= 0) + 2 * (yz >= 0) + 4 * (zx >= 0)
            if c == 0: out.append((x, y, z))
            elif c == 7: out += [(x, xy, zx), (xy, y, yz), (zx, yz, z), (xy, yz, zx)]
            elif c == 1: out += [(x, xy, z), (xy, y, z)]
            elif c == 2: out += [(x, y, yz), (x, yz, z)]
            elif c == 4: out += [(x, y, zx), (zx, y, z)]
            elif c == 3: out += [(xy, y, yz), (x, xy, yz), (x, yz, z)]
            elif c == 6: out += [(zx, yz, z), (x, y, yz), (x, yz, zx)]
            else: out += [(x, xy, zx), (xy, y, z), (xy, z, zx)]
        t = np.array(out)
    return v, n, uv, j, w, t


def plug(cfg, p):
    """입술 사이로 머리의 뒤가 비치지 않게, 입의 구멍을 안쪽으로 물린 어두운 면으로 막는다. plug = [물리는 깊이, 구멍을 찾는 가운데에서의 거리](m)"""
    v, n, uv, j, w, t = p; at = np.unique(np.round(v * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); e = at[np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])]; s = np.sort(e, 1); u, inv, c = np.unique(s, axis=0, return_inverse=True, return_counts=True); rim = e[c[inv.ravel()] == 1]; nxt = dict(rim.tolist()); back = {int(a): i for i, a in enumerate(at)}; best = None
    while nxt:
        a, b = nxt.popitem(); l = [a]
        while b != a and b in nxt: l.append(b); b = nxt.pop(b)
        q = v[[back[i] for i in l]]; m = q.mean(0)
        if len(l) > 7 and abs(m[0] - .004) < cfg["export"]["plug"][1] + .004 and .025 < np.ptp(q[:, 0]) < .075 and m[2] > 1.44 and (best is None or m[1] < best[0]): best = m[1], [back[i] for i in l], m
    if best is None: print("입의 구멍을 찾지 못했다"); return p
    l = np.array(best[1]); deep = v[l].copy(); deep[:, 1] += cfg["export"]["plug"][0]; mid = deep.mean(0); deep = np.concatenate([deep, mid[None]]).astype(v.dtype); k, z = len(l), len(v); hole = uv[l].mean(0); q = z + np.arange(k); r = np.roll(np.arange(k), -1); f = np.concatenate([np.stack([l, q, l[r]], 1), np.stack([l[r], q, q[r]], 1), np.stack([q, np.full(k, z + k), q[r]], 1)])
    print("입의 구멍을 막았다: 점 %d, 폭 %.1f mm, 높이 %.4f" % (k, 1e3 * np.ptp(v[l][:, 0]), best[2][2])); near = np.r_[l, l[0]]
    return np.concatenate([v, deep]), np.concatenate([n, np.tile(np.array([0, -1, 0], n.dtype), (k + 1, 1))]), np.concatenate([uv, np.tile(hole.astype(uv.dtype), (k + 1, 1))]), np.concatenate([j, j[near]]), np.concatenate([w, w[near]]), np.concatenate([t, f])


def lidwall(cfg, p):
    """눈꼬리에서 눈꺼풀과 눈알 사이를 흰자의 벽으로 막는다. 눈꺼풀의 가장자리는 눈알보다 앞에 떠 있어서, 반대쪽에서 비스듬히 보면 그 틈으로 머리의 안쪽이 갈색으로 비쳤다.
    lidwall: deep 눈알 쪽으로 들어가는 깊이(m), from 눈의 가운데에서 바깥으로 이만큼부터 막는다(m), full 여기부터 다 들어간다(m). 돌려주는 것: 조각, 더한 점의 수"""
    from scipy.spatial import cKDTree
    o = cfg["export"]["lidwall"]; v, n, uv, j, w, t = p; x, y, s = np.array(cfg["atlas"]["skin"]["eye"]) / cfg["atlas"]["skin"]["size"]; c = uv[t].mean(1)
    e = (c[:, 0] > x) & (c[:, 1] > y) & (c[:, 0] < x + s) & (c[:, 1] < y + s) & (v[t[:, 0], 2] > 1.4); f = t[~e]; at = np.unique(np.round(v * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); back = np.zeros(at.max() + 1, int); back[at[f.ravel()]] = f.ravel()
    g = at[np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])]; _, i, k = np.unique(np.sort(g, 1), axis=0, return_inverse=True, return_counts=True); g = back[g[k[i.ravel()] == 1]]; add = [[] for _ in range(6)]; m = len(v)
    for sd in (1, -1):
        q = np.unique(t[e]); q = q[v[q, 0] * sd > 0]; mid = v[q].mean(0); r = g[(np.linalg.norm(v[g].mean(1)[:, [0, 2]] - mid[[0, 2]], axis=1) < .021) & (v[g][:, :, 1].mean(1) < mid[1])]                      # 눈 둘레의 터진 변. 방향은 살의 면을 따른다
        l = np.unique(r); k = np.clip(((v[l, 0] - mid[0]) * sd - o["from"]) / (o["full"] - o["from"]), 0, 1); d = mid - v[l]; d /= np.linalg.norm(d, axis=1)[:, None]; d = d * .55 + [0, .835, 0]; deep = v[l] + d / np.linalg.norm(d, axis=1)[:, None] * (o["deep"] * k)[:, None]
        A = np.c_[v[q][:, [0, 2]], np.ones(len(q))]; fit = np.linalg.lstsq(A, uv[q], rcond=None)[0]; P = np.concatenate([v[l], deep]); u = np.clip(np.c_[P[:, [0, 2]], np.ones(len(P))] @ fit, [x + s * .015, y + s * .015], [x + s * .985, y + s * .985]); near = q[cKDTree(v[q]).query(deep)[1]]
        ix = {a: b for b, a in enumerate(l.tolist())}; z = len(l); r = np.array([[ix[a], ix[b]] for a, b in r.tolist() if k[ix[a]] + k[ix[b]] > 0]); print("눈꼬리의 벽 %s: 변 %d, 무늬 좌표의 어긋남 %.3f" % ("왼눈" if sd > 0 else "오른눈", len(r), np.abs(A @ fit - uv[q]).max() / s))
        for a, b in zip(add, (P, np.tile([0, -1, 0], (2 * z, 1)), u, np.concatenate([j[l], j[near]]), np.concatenate([w[l], w[near]]), np.concatenate([np.stack([r[:, 0], r[:, 0] + z, r[:, 1]], 1), np.stack([r[:, 1], r[:, 0] + z, r[:, 1] + z], 1)]) + m)): a.append(b)
        m += 2 * z
    return tuple(np.concatenate([a] + [b.astype(a.dtype) for b in c]) for a, c in zip(p, add)), m - len(v)


def wisps(cfg, p):
    """속눈썹의 가닥을 굽은 띠로 다시 짠다. 폭은 게임이 화면의 화소에 맞춰 벌린다(lash.gdshader). 가닥이 화소보다 가늘어서, 폭을 그대로 그리면 점으로 끊겼다.
    법선에는 가닥의 방향, 무늬 좌표에는 [왼쪽과 오른쪽, 뿌리에서 끝까지의 몫]을 넣는다. 눈꺼풀을 따라 이어지는 선은 그대로 두고 [가운데, 0]을 넣는다"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    v, n, uv, j, w, t = p; e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]]]); part = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(v), len(v))), False)[1]; k = cfg["export"]["wisps"]; res = [[] for _ in range(6)]; m = c = 0
    for g in range(part.max() + 1):
        i = np.flatnonzero(part == g)
        if len(i) == 5:                                      # lash.py의 가닥: 뿌리 둘, 가운데 둘, 끝 하나
            R, M, E = v[i[:2]].mean(0), v[i[2:4]].mean(0), v[i[4]]; B = 2 * M - (R + E) / 2; s = np.linspace(0, 1, k + 1)[:, None]; X = (1 - s) ** 2 * R + 2 * s * (1 - s) * B + s * s * E; D = 2 * (1 - s) * (B - R) + 2 * s * (E - B); D /= np.linalg.norm(D, axis=1)[:, None]; a = (v[i[1]] - v[i[0]]) * .05
            h = np.arange(k)[:, None] * 2; f = np.concatenate([h + [0, 1, 3], h + [0, 3, 2]]); z = 2 * k + 2; new = np.stack([X - a, X + a], 1).reshape(-1, 3), np.repeat(D, 2, 0), np.stack([np.tile([0, 1], k + 1), np.repeat(s[:, 0], 2)], 1), np.repeat(j[i[:1]], z, 0), np.repeat(w[i[:1]], z, 0), f; c += 1
        else: ix = np.full(len(v), -1); ix[i] = np.arange(len(i)); f = ix[t[part[t[:, 0]] == g]]; new = v[i], n[i], np.tile([.5, 0], (len(i), 1)), j[i], w[i], f
        for a, b in zip(res, new[:5] + (new[5] + m,)): a.append(b)
        m += len(new[0])
    print("속눈썹: 가닥 %d, 삼각형 %d" % (c, sum(len(f) for f in res[5]))); return tuple(np.concatenate(a).astype(b.dtype) for a, b in zip(res, p))


def main():
    from PIL import Image
    from scipy.spatial import cKDTree
    cfg = conf.load(sys.argv[1]); out, dst = sys.argv[2:4]; name = sys.argv[4] if len(sys.argv) > 4 else cfg["name"] + "-" + cfg["outfit"]; ec = cfg["export"]
    M = posed.Model(cfg, out, "all")
    # 소매 속의 손목처럼 무늬 좌표가 없는 살은 가장 가까운 살의 색을 쓴다
    bare, skin = np.flatnonzero(M.K < 0), np.flatnonzero(M.K == 0)
    if len(bare):
        a = cKDTree(M.v[M.T[skin]].mean(1)).query(M.v[M.T[bare]].mean(1))[1]; M.UV[bare] = M.UV[skin[a]].mean(1, keepdims=True); M.K[bare] = 0
    v, n, uv, j, w, t, k, part = split(M)
    keys, res, rep = M.keys, {m: [] for m in range(len(MATS))}, []
    # 밤 옷은 몸통과 윗부분, 팔과 손, 발과 신의 경계가 드러난다. 두 조각이 함께 쓰는 자리는 줄이지 않는다
    seam = np.zeros(len(v), bool)
    if k.max() > 2:
        at = np.unique(np.round(v * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); g = part * 8 + k; ps = np.unique(np.stack([at[t].ravel(), np.repeat(g, 3)], 1), axis=0)
        seam = (np.bincount(ps[:, 0], minlength=at.max() + 1) > 1)[at]
    if "front" in keys:                                      # 목 옆의 머리와 흘러내린 머리가 만나는 가장자리에 틈이 벌어지지 않게
        q = np.round(v * 1e5).astype(np.int64); a = {tuple(i) for i in q[np.unique(t[part == keys.index("front")])]}; f = np.unique(t[part == keys.index("fall")]); seam[f[[tuple(i) in a for i in q[f]]]] = True
        a = {tuple(i) for i in q[f]}; f = np.unique(t[part == keys.index("front")]); seam[f[[tuple(i) in a for i in q[f]]]] = True
    if "fringe" in keys and ec.get("strand"): k[part == keys.index("fringe")] = 7      # 머리카락의 바깥 가장자리는 반투명하게 섞어 그린다. 뚫고 막는 두 값으로만 그리면 잔머리가 각진 조각이 된다
    if "lash" in keys: k[part == keys.index("lash")] = 6      # 속눈썹은 따로 된 메시라서 게임이 먼 거리에서 그리지 않는다
    # 드레스에 가리는 속 드레스의 몸통은 뺀다
    c = v[t].mean(1); hide = np.array([keys[p] == "shift" for p in part]) & (c[:, 2] < ec["shift_from"]) & (np.abs(c[:, 0]) < ec["shift_inside"])
    for p in range(len(keys)):
        m = (part == p) & ~hide
        if not m.any():
            continue
        for q in np.unique(k[m]):
            f = t[m & (k == q)]; kind = keys[p]
            groups = [(kind, np.ones(len(f), bool))]
            if kind == "body":                               # 머리, 목, 손은 따로 줄인다
                cc = v[f].mean(1); hand = np.abs(cc[:, 0]) > 0.3; neck = ~hand & (cc[:, 2] < ec["neck_top"]); face = ~hand & ~neck & (cc[:, 1] < ec["face_front"])
                groups = [(a, b) for a, b in (("hand", hand), ("neck", neck), ("face", face), ("scalp", ~hand & ~neck & ~face)) if b.any()]
                if p in (2, 3):
                    groups = [("eye", np.ones(len(f), bool))]
                if q > 2:
                    groups = [(a, b) for a, b in (("arm", hand), ("foot" if q == 4 else "leg", ~hand)) if b.any()]
            for g, b in groups:
                goal = ec["faces"].get(g, 1.0); target = goal if goal > 1 else goal * b.sum()
                if g == "hand":
                    target *= 2
                # 다른 조각과 맞닿는 가장자리는 묶어 둔다
                lock = seam.copy()
                if len(groups) > 1:
                    lock[np.intersect1d(np.unique(f[b]), np.unique(f[~b]))] = True
                r, e = reduce(v, n, uv, f[b], target, lock, ec.get("error", 0.03)) if target < b.sum() * 0.98 else (f[b], 0.0)
                if g in ec.get("slide", {}): np.savez_compressed(os.path.join(out, "slide.npz"), D=slide(cfg, v, uv, f[b], r, g, cfg["atlas"]["hair"][ec["slide"][g]]).astype("f2"))
                res[q].append(r); rep.append("%s %d->%d" % (g, b.sum(), len(r)))
    prims = {}
    for q in range(len(MATS)):
        if not res[q]:
            continue
        f = np.concatenate(res[q]); u, inv = np.unique(f, return_inverse=True); prims[MATS[q]] = (v[u], n[u], inset(cfg, uv[u]) if q in (2, 5) else uv[u], j[u], w[u], inv.reshape(-1, 3))
    if "refine" in ec: prims["skin"] = refine(cfg, prims["skin"])
    if "plug" in ec: prims["skin"] = plug(cfg, prims["skin"])
    wall = 0
    if "lidwall" in ec: prims["skin"], wall = lidwall(cfg, prims["skin"])
    if "wisps" in ec: prims["lash"] = wisps(cfg, prims["lash"])
    if "ribbon" in cfg and "shift" in keys:                  # 깃의 금띠: 옷의 겉면 위에 두른 얇은 띠 (ribbon.py)
        import cloth
        import ribbon
        e = keys.index("shift"); o = int(sum(len(M.r[a + ".v"]) for a in keys[:e])); q = M.v[o:o + len(M.r["shift.v"])]; lp = max((l for l in cloth.boundary(M.r["shift.t"]) if np.abs(q[l][:, 0]).max() < .15), key=lambda l: q[l][:, 2].mean())
        b = prims["cloth"]; z = ribbon.around(cfg, b[0], b[5], b[1], b[3], b[4], q[lp]); prims["cloth"] = tuple(np.concatenate([x, y.astype(x.dtype)]) for x, y in zip(b[:5], z[:5])) + (np.concatenate([b[5], z[5] + len(b[0])]),)
    solid = {a: b for a, b in prims.items() if a != "lash"}; prims = {a: b + (shade(cfg, solid, *b[:3], wall=wall) if a in ("skin", "hair", "strand") else None,) for a, b in prims.items()}
    mz = np.load(os.path.join(out, "motion.npz")); names = [str(a) for a in M.r["names"]]
    os.makedirs(dst, exist_ok=True); path = os.path.join(dst, name + ".glb")
    uv2 = {}
    if "weave" in cfg:                                       # 옷감의 올: 실제 크기에 맞춘 둘째 무늬 좌표 (weave.py)
        import weave
        q = prims["cloth"]; uv2["cloth"] = weave.coords(cfg, q[0], q[2], q[5]); Image.fromarray((weave.tile(cfg) * 255 + .5).astype("u1")).save(os.path.join(dst, tex_name(cfg, "weave")), optimize=True)
    write(path, name, prims, names, [int(a) for a in M.r["parent"]], M.rest, {a: mz[a] for a in mz.files}, uv2)
    for f in ("cloth-orm.png", "cloth-n.png"):
        a = np.asarray(Image.open(os.path.join(out, f))).copy()
        if f == "cloth-n.png": # 소매는 좌우로 뒤집어 이은 그림이라 마름모무늬가 보인다. 결만 남기고 굴곡을 눕힌다
            x, y, w, h = cfg["atlas"]["cloth"]["sleeve"]; b = a[y:y + h, x:x + w].astype(float)
            a[y:y + h, x:x + w] = np.clip(b - ec["sleeve_calm"] * (nd.gaussian_filter(b, (4, 4, 0)) - [128, 128, 255][:b.shape[2]]), 0, 255)
        for q, r in ec["tone"].get("calm", {}).items():      # 뭉개진 결의 굴곡도 함께 지운다
            if f == "cloth-n.png": x, y, w, h = cfg["atlas"]["cloth"][q]; b = a[y:y + h, x:x + w].astype(float); a[y:y + h, x:x + w] = np.clip(nd.gaussian_filter(b, (r, r, 0), mode="nearest") + .5, 0, 255)
        a = bleed(cfg, Image.fromarray(a))
        if "ribbon" in cfg:
            import ribbon
            a = Image.fromarray(ribbon.stamp(cfg, np.asarray(a), f[:-4]))
        a.save(os.path.join(dst, tex_name(cfg, f[:-4])), optimize=True)
    tone(cfg, out, dst, ec["tone"])
    tri = {a: len(b[5]) for a, b in prims.items()}
    sp = json.load(open(os.path.join(out, "speed.json")))["speed"]
    A = cfg["atlas"]["skin"]; eye = [round(A["eye"][i] / A["size"], 5) for i in (0, 1, 2, 2)]      # 그림에서 눈알의 자리. 게임이 눈동자를 움직인다
    json.dump({"speeds": {a: b for a, b in sp.items() if b > 0}, "triangles": tri, "bones": len(names), "height": cfg["height"], "eye": eye, **({"look": conf.LOOK} if conf.LOOK else {}), **({"weave": cfg["weave"]["amount"]} if "weave" in cfg else {})}, open(os.path.join(dst, name + ".json"), "w"), indent=1)
    print(", ".join(rep)); print("삼각형 %d (%s), 정점 %d, 뼈 %d, %.1f MB" % (sum(tri.values()), tri, sum(len(b[0]) for b in prims.values()), len(names), os.path.getsize(path) / 1e6))


if __name__ == "__main__":
    main()
