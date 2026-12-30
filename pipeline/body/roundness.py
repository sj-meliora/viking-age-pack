"""roundness.py: 어깨와 윗등의 잔굴곡을 없애서 둥근 어깨로 만든다. glb.py가 몸의 형태를 다 만든 뒤, 머리카락을 얹기 전에 부른다

사용자가 0.1.223을 폰에서 보고 "어깨와 등 부분의 굴곡, 툭 튀어나온 부분이 아직도 있어. … 앞쪽은 쇄골이 마치 어깨까지 연장된거같아", "이번에는 어께쪽 굴곡을 완전히 없애서 동글동글한 여성형 몸이 되도록 하자.
쇄골은 남기되 적당히"라고 했다(12-30). 빗장뼈의 능선이 어깨 끝까지 이어지고, 어깨를 만든 단계들(승모, 삼각근, 팔, 윗등)이 저마다 남긴 턱이 겹쳐 있었다.
방법: 면이 휘는 정도의 변화를 가장 작게 하는 면을 푼다(∫(크기⁴ |ΔX|² + |X − 처음|²)). 크기(size, m)보다 작은 굴곡은 사라지고, 어깨와 팔의 큰 둥근 꼴과 부피는 남는다.
설정 shoulder_round: size 없앨 굴곡의 크기(m), z [0이 되는 아래, 다 펴는 아래](m), rim 머리와 만나는 경계에서 [0, 다 펴는 거리](m),
  front 가슴 쪽에서 펴지 않는 자리 [[높이 아래, 높이 위], [가운데에서의 거리 안쪽, 바깥쪽], [앞, 뒤]](m), keep [{at [x, y, z], r [덜 펴는 반지름, 다 펴는 반지름], least 가운데에서 곱하는 몫}],
  top {line [[가운데에서의 거리, 높이], …] 목 옆에서 어깨로 내려오는 윗선(원본에서 잼), depth 이 깊이까지 함께 옮긴다(m)}: 펴면 목과 어깨 사이의 오목한 곳이 메워져 승모가 두꺼워지므로 윗선을 되돌린다,
  clavicle {line [[x, y, z], …], height, sigma, ends, groove {off 능선에서 위로 떨어진 거리, depth, sigma}}: 다 편 살에 빗장뼈의 능선 하나만 새로 얹는다. 바탕의 잔주름까지 남지 않는다
"""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
from fine import curve, smoothstep


def cotan(V, T):
    """코탄젠트 라플라시안과 점의 넓이"""
    n = len(V); L = sp.csr_matrix((n, n)); a = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1); A = np.bincount(T.ravel(), np.repeat(a / 6, 3), n)
    for k in range(3):
        i, j, o = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]; u, v = V[i] - V[o], V[j] - V[o]; c = np.clip((u * v).sum(1) / np.maximum(a, 1e-12), 0, 20) / 2; L = L + sp.csr_matrix((c, (i, j)), (n, n))
    L = L + L.T; return sp.diags(np.asarray(L.sum(1)).ravel()) - L, np.maximum(A, 1e-10)


def size_at(V, rim, R):
    """점마다 없앨 굴곡의 크기(m). 0이면 그대로 둔다"""
    q = V.copy(); q[:, 0] = np.abs(q[:, 0]); s = smoothstep((q[:, 2] - R["z"][0]) / (R["z"][1] - R["z"][0]))
    if len(rim): s *= smoothstep((cKDTree(rim).query(V)[0] - R["rim"][0]) / (R["rim"][1] - R["rim"][0]))
    (z0, z1), (x0, x1), (y0, y1) = R["front"]; s *= 1 - smoothstep((z1 - q[:, 2]) / (z1 - z0)) * smoothstep((x1 - q[:, 0]) / (x1 - x0)) * smoothstep((y1 - q[:, 1]) / (y1 - y0))
    for k in R.get("keep", []): s *= smoothstep((np.linalg.norm(q - k["at"], axis=1) - k["r"][0]) / (k["r"][1] - k["r"][0])) * (1 - k.get("least", 0)) + k.get("least", 0)
    return R["size"] * s


def normal(P, T):
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); N = np.zeros_like(P); [np.add.at(N, T[:, k], f) for k in range(3)]; return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def top_line(P, T, xs):
    """가운데에서의 거리마다 어깨 윗선의 높이(좌우 평균)"""
    H = []
    for g in (1, -1):
        a, b = np.concatenate([P[T[:, k]] for k in range(3)]), np.concatenate([P[T[:, (k + 1) % 3]] for k in range(3)]); xa, xb = a[:, 0] * g, b[:, 0] * g; row = []
        for x in xs: m = (xa - x) * (xb - x) <= 0; m &= np.abs(xa - xb) > 1e-9; u = (x - xa[m]) / (xb[m] - xa[m]); row.append((a[m, 2] + u * (b[m, 2] - a[m, 2])).max())
        H.append(row)
    return np.mean(H, 0)


def top(P, T, B):
    """어깨의 윗선을 line의 높이로 옮기는 거리. 윗선에서 depth만큼 내려가면 0이 된다"""
    L = np.array(B["line"], float); xs = np.arange(L[0, 0], L[-1, 0] + 1e-6, .005); h = top_line(P, T, xs); d = np.interp(xs, L[:, 0], L[:, 1]) - h; d = np.convolve(np.pad(d, 2, "edge"), [.1, .2, .4, .2, .1], "valid"); e = B.get("ends", [.015, .02])
    d *= smoothstep((xs - xs[0]) / e[0]) * smoothstep((xs[-1] - xs) / e[1]); a = np.abs(P[:, 0]); D = np.zeros_like(P); w = smoothstep(1 - (np.interp(a, xs, h) - P[:, 2]) / B["depth"]); D[:, 2] = np.interp(a, xs, d, 0, 0) * w; return D


def smooth(limb, R, log=print, rest=None):
    """rest: 자리를 정할 때 쓰는 쉬는 자세의 점(없으면 limb의 점). limb에 서 있는 자세를 주면, 펴는 일은 서 있는 자세에서 한다"""
    P = limb["pos"]; one, back = np.unique(np.round(P * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)[1:]; back = back.ravel(); V = P[one].astype(float); V_ = V if rest is None else rest[one].astype(float); T = back[limb["tri"]]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]; e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); edge = np.unique(u[c == 1]); rim = V_[edge][V_[edge][:, 2] > R["z"][0]]
    s = size_at(V_, rim, R); s[edge] = 0; use = V_[:, 2] > R["z"][0] - .06; idx = np.nonzero(use)[0]; at = -np.ones(len(V), int); at[idx] = np.arange(len(idx)); t = at[T[use[T].all(1)]]; X = V[idx]; s = s[idx]
    L, A = cotan(X, t); k = np.maximum(s, 1e-4) / R["size"]; w = np.minimum(k ** -4, 1e8); solve = splu((R["size"] ** 4 * (L.T @ sp.diags(1 / A) @ L) + sp.diags(w * A)).tocsc()).solve; V0 = X; X = np.zeros_like(X)
    for _ in range(R.get("times", 3)): X = X + solve((w * A)[:, None] * (V0 - X))          # 한 번만 풀면 어깨의 큰 둥근 꼴까지 낮아진다. 줄어든 몫을 되돌리며 풀어서 잔굴곡만 없앤다(사용자: "어깨를 아예 죽여버리면 안돼")
    if "top" in R: X = X + top(X, t, R["top"])
    if "clavicle" in R:
        c = R["clavicle"]; e = c["ends"]; n = normal(X, t); push = np.zeros(len(X))
        for g in (1, -1):                                                          # 왼쪽과 오른쪽의 선을 따로 서 있는 자세로 옮긴다. 함께 옮기면 서 있는 몸의 가운데가 옆으로 2~3 mm 옮겨 간 만큼 한쪽 쇄골이 안으로 밀린다
            L = np.array(c["line"], float) * [g, 1, 1]; dd, near = cKDTree(V_[idx]).query(L, 8); ww = 1 / (dd + .002); line = curve(L + ((X - V_[idx])[near] * ww[..., None]).sum(1) / ww.sum(1, keepdims=True))      # 둘레의 점이 옮겨 간 거리만 쓴다. 점의 자리를 평균하면 메시가 촘촘한 쪽으로 치우친다
            d, i = cKDTree(line).query(X); u = i / (len(line) - 1); push += c["height"] * np.exp(-.5 * (d / c["sigma"]) ** 2) * smoothstep(u / e[0]) * smoothstep((1 - u) / e[1])
            if "groove" in c:                                                      # 쇄골 바로 위의 얕은 골. 원본에서 쇄골이 어깨선까지 이어져 보이는 것은 이 골의 가는 그늘 때문이다
                q = c["groove"]; tan = np.gradient(line, axis=0); m = n[cKDTree(X).query(line)[1]]; up = np.cross(tan, m); up *= np.sign(up @ [0, .5, 1])[:, None]; up /= np.linalg.norm(up, axis=1, keepdims=True)
                d, i = cKDTree(line + up * q["off"]).query(X); u = i / (len(line) - 1); push -= q["depth"] * np.exp(-.5 * (d / q["sigma"]) ** 2) * smoothstep(u / e[0]) * smoothstep((1 - u) / e[1])
        W = sp.csr_matrix((np.ones(6 * len(t)), (np.concatenate([t[:, k] for k in (0, 1, 2, 1, 2, 0)]), np.concatenate([t[:, k] for k in (1, 2, 0, 0, 1, 2)]))), (len(X), len(X))); W.data[:] = 1; W = sp.diags(1 / np.maximum(np.asarray(W.sum(1)).ravel(), 1)) @ W
        for _ in range(c.get("soft", 4)): push = .5 * push + .5 * (W @ push)       # 메시의 결을 따라 자잘하게 접히지 않게 능선의 높이를 이웃과 고른다
        X = X + n * push[:, None]
    D = np.zeros_like(V); D[idx] = X - V[idx]; far = np.linalg.norm(D, axis=1); Q = V + D
    N = normal(Q, T)
    out = dict(limb); out["pos"] = Q[back].astype(P.dtype); m = np.clip(far / .0004, 0, 1)[back][:, None]; n = limb["nrm"] * (1 - m) + N[back] * m; out["nrm"] = (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)).astype(limb["nrm"].dtype)
    log("어깨를 둥글게 폄: 가장 많이 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (far.max() * 1000, (far > .001).sum())); return out


def fair(src, dst, R):
    """다 쓴 GLB에서, 서 있기의 평균 자세로 몸을 편 뒤 쉬는 자세로 되돌려 적는다. 쉬는 자세에서 펴면 팔을 내리고 어깨관절을 옮길 때 생기는 주름이 남는다"""
    import json, struct; import judge as J; from shoulderfit import view
    gl = J.Glb(src); b = bytearray(gl.b); W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); p = next(p for p in gl.prims if p["name"] == "limb")
    A = np.einsum("nk,nkij->nij", p["w"] / p["w"].sum(1, keepdims=True), B[p["j"]]); P = p["pos"].astype(float); V = np.einsum("nij,nj->ni", A[:, :3], np.c_[P, np.ones(len(P))]); work = lambda X: np.c_[X[:, 0], -X[:, 2], X[:, 1]]; game = lambda X: np.c_[X[:, 0], X[:, 2], -X[:, 1]]
    out = smooth({"pos": work(V), "nrm": work(p["nrm"] if "nrm" in p else P * 0), "tri": p["tri"]}, R, rest=work(P)); d = game(out["pos"]) - V; far = np.linalg.norm(d, axis=1); inv = np.linalg.inv(A[:, :3, :3]); new = P + np.einsum("nij,nj->ni", inv, d)
    T = p["tri"]; key = np.unique(np.round(P * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); f = np.cross(new[T[:, 1]] - new[T[:, 0]], new[T[:, 2]] - new[T[:, 0]]); N = np.zeros((key.max() + 1, 3)); [np.add.at(N, key[T[:, k]], f) for k in range(3)]; N = (N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12))[key]
    for me in gl.g["meshes"]:
        for q in me["primitives"]:
            if gl.g["materials"][q["material"]]["name"] != "limb": continue
            i = q["attributes"]["POSITION"]; v = view(gl, b, i); v[:] = new; a = gl.g["accessors"][i]; n = view(gl, b, q["attributes"]["NORMAL"]); k = np.clip(far / .0004, 0, 1)[:, None]; m = n * (1 - k) + N * k; n[:] = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)
            if "min" in a: a["min"], a["max"] = v.min(0).tolist(), v.max(0).tolist()
    j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b))
