"""lashes.py: 게임 모델(GLB)의 속눈썹 메시를 원본의 길이와 휘어짐으로 다시 만든다.

    python3 pipeline/body/lashes.py <설정.json> <모델.glb> <나갈 glb>

지금 가닥의 뿌리(눈꺼풀의 가장자리에 놓인 자리)와 눈꺼풀을 따라가는 가중치만 쓰고, 가닥은 새로 그린다. 0.1.102의 가닥은 4 mm라서 옆에서 보면 눈꺼풀 밖으로 거의 나오지 않았다.
원본의 45~60도 장에서는 반대쪽 눈의 속눈썹이 얼굴의 윤곽 밖으로 8~9 mm 뻗으며 위로 말려 있다.

설정(lashes): upper, lower 각각 {count 눈마다 가닥의 수, length 가장 긴 가닥(mm), grow [[눈머리에서의 몫, 길이의 배], ...], rise [뿌리, 끝](도, 수평에서 위로), width 뿌리의 폭(mm), tip 끝의 폭의 배, fan 눈의 가운데에서 바깥으로 벌어지는 배, vary 길이와 각도의 흩어짐,
clump [몇 올씩, 끝이 모이는 몫], from, to 눈머리와 눈꼬리에서 비우는 자리, inset 뿌리를 눈꺼풀 안으로 넣는 거리(mm)}, liner 눈꺼풀을 따라 이어지는 선의 폭의 배
"""
import json, os, struct, sys
import numpy as np

TYPES, SIZE = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}, {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read(path):
    f = open(path, "rb").read(); n = struct.unpack("<I", f[12:16])[0]; return json.loads(f[20:20 + n]), bytearray(f[28 + n:])


def get(j, b, i):
    a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t, c = TYPES[a["componentType"]], SIZE[a["type"]]; at = v.get("byteOffset", 0) + a.get("byteOffset", 0); step = v.get("byteStride", 0) or c * t().itemsize
    return np.stack([np.frombuffer(b, t, c, at + k * step) for k in range(a["count"])]) if step != c * t().itemsize else np.frombuffer(bytes(b[at:at + a["count"] * step]), t).reshape(-1, c)


def put(j, b, i, x):
    while len(b) % 4: b.append(0)
    a = j["accessors"][i]; x = np.ascontiguousarray(x, TYPES[a["componentType"]]); old = j["bufferViews"][a["bufferView"]]; j["bufferViews"].append({"buffer": 0, "byteOffset": len(b), "byteLength": x.nbytes, **({"target": old["target"]} if "target" in old else {})})
    a.update(bufferView=len(j["bufferViews"]) - 1, count=len(x)); a.pop("byteOffset", None); b += x.tobytes()
    for k, f in (("min", np.min), ("max", np.max)):
        if k in a: a[k] = [float(v) if x.dtype.kind == "f" else int(v) for v in f(x, 0)]


def pack(path):
    """put이 남긴 옛 자료를 걷어 내고 다시 저장한다. 값은 바꾸지 않는다"""
    j, b = read(path); used = sorted({a["bufferView"] for a in j["accessors"] if "bufferView" in a} | {i["bufferView"] for i in j.get("images", []) if "bufferView" in i}); o = bytearray(); V = []
    for i in used:
        v = dict(j["bufferViews"][i]); at = v.get("byteOffset", 0); o += b"\0" * (-len(o) % 4); v["byteOffset"] = len(o); o += b[at:at + v["byteLength"]]; V.append(v)
    to = {i: k for k, i in enumerate(used)}; was = len(b)
    for a in j["accessors"] + j.get("images", []):
        if "bufferView" in a: a["bufferView"] = to[a["bufferView"]]
    j["bufferViews"] = V; o += b"\0" * (-len(o) % 4); j["buffers"][0]["byteLength"] = len(o); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(o), 0x004E4942) + bytes(o)
    open(path, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); print("쓰지 않는 자료를 걷어 냄: %d → %d 바이트" % (was, len(o)))


def curve(P, s):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return np.stack([np.interp(np.asarray(s) * d[-1], d, P[:, k]) for k in range(P.shape[1])], -1)


def strands(o, hem, eye, side, rng):
    """hem: 눈꺼풀의 가장자리(눈머리에서 눈꼬리로), eye: 눈알의 가운데. 가닥마다 뿌리에서 끝까지 다섯 마디"""
    k = o["count"]; s = o["from"] + (o["to"] - o["from"]) * (np.arange(k) + .5 + rng.uniform(-.3, .3, k)) / k; R = curve(hem, s); L = o["length"] * np.interp(s, *zip(*o["grow"])) * (1 + o["vary"] * rng.uniform(-1, .5, k)) / 1000
    out = (R - eye) * [1, 0, 1]; x = out[:, 0] * o["fan"]; z = np.maximum(out[:, 2], 1e-4); a = np.arctan2(x, z)
    c = np.arange(k) // o["clump"][0]; mean = np.array([a[c == v].mean() for v in c]); a = a + rng.normal(0, .04, k)
    n = 5; P = np.zeros((k, n, 3)); P[:, 0] = R - np.stack([np.sin(a), 0 * a, np.cos(a)], -1) * o["inset"] / 1000; e0, e1 = np.radians(o["rise"][0]), np.radians(o["rise"][1]) * (1 + .25 * rng.uniform(-1, 1, k))
    for i in range(1, n): u = (i - .5) / (n - 1); e = e0 + (e1 - e0) * u ** 1.3; b = a + (mean - a) * o["clump"][1] * u * 2; P[:, i] = P[:, i - 1] + np.stack([np.sin(b) * np.cos(e), np.sin(e) * np.ones(k), np.cos(b) * np.cos(e)], -1) * (L / (n - 1))[:, None]
    t = curve(hem, np.clip(s + .02, 0, 1)) - curve(hem, np.clip(s - .02, 0, 1)); t /= np.linalg.norm(t, axis=1)[:, None]; w = o["width"] / 2000 * np.linspace(1, o["tip"], n)
    d = np.gradient(P, axis=1); d /= np.linalg.norm(d, axis=2)[..., None]; h = np.cross(d, t[:, None]); h /= np.linalg.norm(h, axis=2)[..., None]; w = w[None, :, None]      # 폭이 눈꺼풀을 따라 누운 띠와 그에 선 띠를 십자로 겹친다. 누운 띠만 있으면 옆에서 볼 때 선이 끊긴다
    V = np.concatenate([np.stack([P - e * w, P + e * w], 2).reshape(k, 2 * n, 3) for e in (np.broadcast_to(t[:, None], P.shape), h)], 1); q = np.arange(n - 1)[:, None] * 2; T = np.concatenate([q + [0, 1, 3], q + [0, 3, 2]]); T = np.concatenate([T, T + 2 * n])
    return V, T, R, np.linalg.norm(np.diff(P, axis=1), axis=2).sum(1)


def main(cfg, src, dest):
    S = json.load(open(cfg))["lashes"]; j, b = read(src); prim = lambda e: next(p for m in j["meshes"] for p in m["primitives"] if j["materials"][p["material"]]["name"] == e); L, K = prim("lash")["attributes"], prim("skin")["attributes"]; idx = prim("lash")["indices"]
    v, t = get(j, b, L["POSITION"]).astype(float), get(j, b, idx).reshape(-1, 3).astype(int); sv, su = get(j, b, K["POSITION"]).astype(float), get(j, b, K["TEXCOORD_0"]); A = json.load(open(cfg))["lashes"]["eye_uv"]; ball = (su[:, 0] > A[0]) & (su[:, 0] < A[2]) & (su[:, 1] > A[1]) & (su[:, 1] < A[3])
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components; from scipy.spatial import cKDTree
    lab = connected_components(coo_matrix((np.ones(3 * len(t)), (t.ravel(), t[:, [1, 2, 0]].ravel())), (len(v), len(v))), False)[1]; size = np.bincount(lab); V, T, near, m, eyes = [], [], [], 0, {}; skin = np.nonzero(~ball)[0]; tree = cKDTree(sv[skin])
    for side in (-1, 1):
        eye = eyes[side] = (sv[ball & (np.sign(sv[:, 0]) == side)].min(0) + sv[ball & (np.sign(sv[:, 0]) == side)].max(0)) / 2; rng = np.random.default_rng(23)      # 두 눈의 가닥을 같게
        band = [g for g in np.nonzero(size > 5)[0] if np.sign(v[lab == g, 0].mean()) == side]; line = v[lab == band[0]].copy(); inner = line[0::2]; order = 1 if abs(inner[0, 0]) < abs(inner[-1, 0]) else -1
        hem = inner[::order]; first = np.array([np.nonzero(lab == g)[0][0] for g in np.nonzero(size == 5)[0] if np.sign(v[lab == g, 0].mean()) == side]); roots = (v[first] + v[first + 1]) / 2; print("쪽 %d: 눈알의 가운데 %s, 눈꺼풀 선 %d점, 옛 뿌리 %d개, 선에서 %.1f mm" % (side, eye.round(4), len(hem), len(roots), 1000 * np.median(cKDTree(hem).query(roots)[0])))
        line[1::2] = line[0::2] + (line[1::2] - line[0::2]) * S["liner"]; V.append(line); T.append(t[lab[t[:, 0]] == band[0]] - np.nonzero(lab == band[0])[0][0] + m); near.append(("old", np.nonzero(lab == band[0])[0])); m += len(line)
        for part in ("upper", "lower"):
            o = S.get(part)
            if not o or not o["count"]: continue
            if part == "lower": low = low_hem(sv, get(j, b, prim("skin")["indices"]).reshape(-1, 3).astype(int), ball, eye, side)
            X, F, R, n = strands(o, hem if part == "upper" else low, eye, side, rng); V.append(X.reshape(-1, 3)); T.append((F[None] + np.arange(len(X))[:, None, None] * X.shape[1] + m).reshape(-1, 3)); near.append(("old", np.repeat(first[cKDTree(roots).query(R)[1]], X.shape[1])) if part == "upper" else ("skin", np.repeat(skin[tree.query(R)[1]], X.shape[1]))); m += X.shape[0] * X.shape[1]
            print("  %s 가닥 %d개, 길이 %.1f~%.1f mm, 눈꺼풀 밖 앞으로 %.1f mm, 위로 %.1f mm" % ("위" if part == "upper" else "아래", len(X), n.min() * 1000, n.max() * 1000, 1000 * np.median(X[:, 9, 2] - R[:, 2]), 1000 * np.median(X[:, 9, 1] - R[:, 1])))
    V, T = np.concatenate(V), np.concatenate(T); new = {}
    for a in L:
        if a == "POSITION": new[a] = V
        elif a == "NORMAL": n = V - np.where(V[:, :1] > 0, eyes[1], eyes[-1]); new[a] = n / np.linalg.norm(n, axis=1)[:, None]
        elif a == "TEXCOORD_0": new[a] = np.repeat(get(j, b, L[a])[:1], len(V), 0)
        else: old, sk = get(j, b, L[a]), get(j, b, K[a]) if a in K else None; new[a] = np.concatenate([old[i] if kind == "old" or sk is None else sk[i] for kind, i in near])
    for a, x in new.items(): put(j, b, L[a], x)
    put(j, b, idx, T.reshape(-1, 1)); j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); j_ = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b)
    open(dest, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(j_)) + j_); print("저장", dest, "점 %d개, 면 %d개" % (len(V), len(T)))


def low_hem(v, t, ball, eye, side):
    """아래 눈꺼풀의 가장자리: 살의 터진 테두리 가운데 눈 둘레의 아래쪽. 눈머리에서 눈꼬리로"""
    f = t[~ball[t].any(1)]; key = np.round(v * 1e5).astype(int); u, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); e = np.sort(np.concatenate([inv[f[:, [k, (k + 1) % 3]]] for k in range(3)]), 1); e, n = np.unique(e, axis=0, return_counts=True); rim = np.unique(e[n == 1]); P = u[rim] / 1e5
    P = P[(np.linalg.norm(P - eye, axis=1) < .02) & (np.sign(P[:, 0]) == side)]; x = np.abs(P[:, 0]); lo, hi = x.min(), x.max(); mid = P[(x < lo + .0015) | (x > hi - .0015)][:, 1].mean(); P = P[P[:, 1] < np.interp(np.abs(P[:, 0]), [lo, hi], [P[x.argmin(), 1], P[x.argmax(), 1]]) + 1e-5]; return P[np.abs(P[:, 0]).argsort()]


if __name__ == "__main__": main(*sys.argv[1:4])
