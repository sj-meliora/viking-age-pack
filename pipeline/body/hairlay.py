"""hairlay.py: 등으로 흘러내린 머리카락을 등 위에 얹고, 옆에서 본 두께를 원본에 맞춘다. 다 만든 GLB에서 glb.py가 부른다

    python3 pipeline/body/hairlay.py <설정.json> <glb> <나갈 glb>

원본의 옆모습에서는 머리카락이 어깨 아래에서도 등에 닿아 있고 두께가 5 cm쯤이다. 게임의 머리카락은 등에서 떠 있고 3 cm쯤이라, 어깨 높이에서 한 번 묶은 것처럼 꺾여 보였다(12-30).
머리카락은 뼈로 움직이므로 쉬는 자세가 아니라 서 있기의 평균 자세에서 잰다: 가로와 높이마다 등의 뒤 끝과 머리카락의 앞면, 뒷면을 재서 앞면은 등에 gap만 남기고 붙이고, 뒷면은 옆에서 본 가장 뒤가 rear에 오게 민다.
앞면과 뒷면은 법선으로 나누고(깊이로 나누면 물결진 뒷면이 구겨진다), 옮긴 거리를 점마다 뼈의 회전으로 되돌려 쉬는 자세에 적는다.
설정 hair.lay: gap(m), on [이 높이부터 아래로, 다 붙이는 높이](m), end [앞면을 두는 높이, 이 위로는 다 붙이는 높이](m), near 앞으로 미는 한도(m), rear [[높이, 뒤 끝의 자리(뒤가 +)], ...](m), most 뒤로 미는 한도(m), small 이보다 삼각형이 적은 조각은 통째로 앞이나 뒤로 옮긴다
설정 hair.lay.roll: 귀 뒤에서 말려 내려오는 뭉치의 끝을 모은다. from [모으기 시작하는 높이, 다 모으는 높이](m), size [뭉치로 볼 삼각형의 수, 부터, 까지], with 이 거리 안의 잔머리는 함께 옮긴다(m)
"""
import json, os, struct, sys
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.interpolate import RegularGridInterpolator
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from shoulderfit import view, step

HX, HY = np.arange(-.2, .2001, .0125), np.arange(1.0, 1.5001, .0125)


def scatter(X, T, n=260000):
    """삼각형 위에 고르게 뿌린 점"""
    q = X[T]; q = q[(np.abs(q[..., 0]).min(1) < .2) & (q[..., 1].max(1) > .98) & (q[..., 1].min(1) < 1.52)]; a = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1); g = np.random.default_rng(0)
    i = g.choice(len(q), n, p=a / a.sum()); r = g.random((n, 2)); s = r.sum(1) > 1; r[s] = 1 - r[s]; return (q[i] * np.c_[1 - r.sum(1), r][..., None]).sum(1)


def surface(P, far):
    """가로와 높이의 칸마다 가장 뒤(far=True)나 가장 앞의 자리(뒤가 +). 없는 칸은 nan"""
    i, j = (np.round((P[:, k] - g[0]) / .0125).astype(int) for k, g in ((0, HX), (1, HY))); ok = (i >= 0) & (i < len(HX)) & (j >= 0) & (j < len(HY)); o = np.full((len(HX), len(HY)), -np.inf); np.maximum.at(o, (i[ok], j[ok]), (-P[ok, 2] if far else P[ok, 2]))
    o[np.isinf(o)] = np.nan; return o if far else -o


def smooth(A, s=1.2):
    k = np.isfinite(A); return np.where(k, gaussian_filter(np.where(k, A, 0), s) / np.maximum(gaussian_filter(k.astype(float), s), 1e-6), np.nan)


def weld(p, unit=1e4): return np.unique(np.round(p["pos"] * unit).astype(int), axis=0, return_inverse=True)[1].ravel()


def normal(X, p):
    """점마다 앞뒤를 보는 정도(앞이 +)"""
    k = weld(p); T = p["tri"]; f = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); N = np.zeros((k.max() + 1, 3)); [np.add.at(N, k[T[:, i]], f) for i in range(3)]; return (N[:, 2] / np.maximum(np.linalg.norm(N, axis=1), 1e-12))[k]


def neighbours(p):
    """메시에서 이웃한 점끼리 고르게 하는 함수: 뒷면은 뒷면끼리 고르므로 물결이 구겨지지 않는다"""
    k = weld(p); T = k[p["tri"]]; e = np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]; e = np.r_[e, e[:, ::-1]]; m = k.max() + 1; A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (m, m)).tocsr(); A.data[:] = 1; A = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A

    def run(v, n):
        x = np.zeros(m); x[k] = v
        for _ in range(n): x = .5 * x + .5 * (A @ x)
        return x[k]
    return run


def roll(gl, b, prim, R):
    """귀 뒤에서 말려 내려오는 머리 뭉치(양쪽에 하나씩)의 아래 끝을 큰 머리카락의 가장자리로 모은다. 그대로 두면 끝이 칼로 자른 듯 평평해서 걸을 때 어깨 뒤에 짙고 반듯한 조각으로 보인다(12-30)"""
    ref = {q_n: q for me in gl.g["meshes"] for q in me["primitives"] for q_n in [gl.g["materials"][q["material"]]["name"]]}; V = {n: view(gl, b, ref[n]["attributes"]["POSITION"]) for n in ("hair", "strand")}
    k = weld(prim["hair"], 1e5); T = k[prim["hair"]["tri"]]; c = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (k.max() + 1,) * 2), False)[1]; size = np.bincount(c[T[:, 0]], minlength=c.max() + 1); lab = c[k]; P = np.array(V["hair"]); big = lab == size.argmax()
    side = [l for l in np.nonzero((size >= R["size"][0]) & (size < R["size"][1]))[0] if P[lab == l, 1].min() < R["from"][1] + .03]; m = np.isin(lab, side); w = step((R["from"][0] - P[:, 1]) / (R["from"][0] - R["from"][1])); d, i = cKDTree(P[big]).query(P, k=12); g = 1 / (d + .004); to = (P[big][i] * (g / g.sum(1, keepdims=True))[..., None]).sum(1)
    D = np.where(m[:, None], (to - P) * w[:, None], 0); near = neighbours(prim["hair"]); D = np.stack([near(D[:, q], 6) for q in range(3)], 1) * m[:, None]; t = cKDTree(P[m]); small = ~m & (size[lab] < R["size"][0])
    for n, X, on in (("hair", P, small), ("strand", np.array(V["strand"]), np.ones(len(V["strand"]), bool))):   # 뭉치에 붙은 잔머리와 얇은 조각도 함께 옮긴다
        d, i = t.query(X[on], k=6); g = 1 / (d + .002); V[n][on] += ((D[m][i] * (g / g.sum(1, keepdims=True))[..., None]).sum(1) * step((R["with"] - d[:, 0]) / R["with"] * 1.5)[:, None]).astype(np.float32)
    V["hair"][m] += D[m].astype(np.float32); print("말린 머리 뭉치 %d개의 아래 끝을 큰 머리카락으로 모음: 가장 많이 %.0f mm" % (len(side), np.linalg.norm(D, axis=1).max() * 1000))
    for n in V:
        a = gl.g["accessors"][ref[n]["attributes"]["POSITION"]]
        if "min" in a: a["min"], a["max"] = V[n].min(0).tolist(), V[n].max(0).tolist()


def lay(src, dst, D):
    gl = J.Glb(src); b = bytearray(gl.b); W = gl.sample("idle")[1]; W = W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]]; B = (W[:, gl.joints] @ gl.ibm).mean(0); prim = {p["name"]: p for p in gl.prims}
    A = {n: np.einsum("nk,nkij->nij", prim[n]["w"] / prim[n]["w"].sum(1, keepdims=True), B[prim[n]["j"]]) for n in ("limb", "skin", "hair", "strand")}; X = {n: np.einsum("nij,nj->ni", A[n][:, :3], np.c_[prim[n]["pos"], np.ones(len(prim[n]["pos"]))]) for n in A}
    back = surface(scatter(X["limb"], prim["limb"]["tri"]), True); H = scatter(X["hair"], prim["hair"]["tri"]); fr, re = surface(H, False), surface(H, True); on = step((D["on"][0] - HY) / (D["on"][0] - D["on"][1]))
    pull = np.clip(np.nan_to_num(smooth(fr) - (smooth(back) + D["gap"])), 0, None); pull = gaussian_filter(np.minimum(pull, D["near"]), 2.0) * on * step((HY - D["end"][0]) / (D["end"][1] - D["end"][0])); far = np.array([np.nanmax(re[:, j]) if np.isfinite(re[:, j]).any() else np.nan for j in range(len(HY))]); K = np.array(sorted(D["rear"]), float)
    push = np.clip(np.nan_to_num(np.interp(HY, K[:, 0], K[:, 1], np.nan, np.nan) - far), 0, D["most"]); push = gaussian_filter(push, 2.5) * on; at = lambda G, P: RegularGridInterpolator((HX, HY), G)(np.c_[np.clip(P[:, 0], HX[0], HX[-1]), np.clip(P[:, 1], HY[0], HY[-1])])
    for me in gl.g["meshes"]:
        for q in me["primitives"]:
            n = gl.g["materials"][q["material"]]["name"]
            if n not in ("hair", "strand"): continue
            P = X[n]; near = neighbours(prim[n]); t = step((near(-normal(P, prim[n]), 6) + .35) / .7)
            if n == "hair":                                                                # 덧댄 얇은 조각은 조각마다 한 몫(앞면이나 뒷면)으로 움직인다. 점마다 나누면 조각이 찢기거나 등 위에 떨어져 보인다
                k = weld(prim[n]); T = k[prim[n]["tri"]]; c = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (k.max() + 1,) * 2), False)[1]; size = np.bincount(c[T[:, 0]], minlength=c.max() + 1); lab = c[k]; small = size[lab] < D["small"]
                u = t.copy(); u[small] = t[~small][cKDTree(P[~small]).query(P[small], k=6)[1]].mean(1); mean = np.bincount(lab, u, c.max() + 1) / np.maximum(np.bincount(lab, minlength=c.max() + 1), 1); t = np.where(small, mean[lab], t)
            m = near((t * np.interp(P[:, 1], HY, push) - (1 - t) * at(pull, P)) * ((P[:, 1] > HY[0]) & (P[:, 1] < D["on"][0])), 8)
            i = q["attributes"]["POSITION"]; V = view(gl, b, i); assert len(V) == len(P); V += np.einsum("nij,nj->ni", np.linalg.inv(A[n][:, :3, :3]), np.c_[np.zeros((len(m), 2)), -m]).astype(np.float32); a = gl.g["accessors"][i]
            if "min" in a: a["min"], a["max"] = V.min(0).tolist(), V.max(0).tolist()
            print("%s 등에 얹음: 앞으로 %.0f mm, 뒤로 %.0f mm까지" % ({"hair": "머리카락을", "strand": "잔머리를"}[n], -m.min() * 1000, m.max() * 1000))
    if "roll" in D: roll(gl, b, prim, D["roll"])
    j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b))


if __name__ == "__main__":
    lay(sys.argv[2], sys.argv[3], json.load(open(sys.argv[1]))["hair"]["lay"])
