"""upperback.py: 어깨뼈 높이의 윗등이 뒤로 모나게 튀어나온 것을, 목덜미에서 등으로 이어지는 완만한 선으로 들인다. glb.py가 부른다

등을 원본의 옆모습만큼 뒤로 민 자리(shape.fit.skin_back)가 1.33 m에서 끝나고 그 위 6 cm 안에서 0으로 줄어서, 1.36 m에 2 cm마다 1.4 cm씩 꺾이는 턱이 생겼다.
그 위에 어깨뼈의 능선(fine.reliefs.scap_spine)이 2~3 mm 더 얹혀 모서리가 섰다. 긴 머리카락에 가려 있다가 옆머리를 뒤로 물리자 드러났다(사용자, 12-30).

fair는 다 만든 GLB에서 glb.py가 부른다(설정 upper_back.fair). 서 있기의 평균 자세에서 목덜미부터 어깨뼈 밑까지의 뒤쪽 선을 재고, 휘는 정도가 고르게 바뀌는 한 번의 곡선으로 잇는다.
머리와 몸을 이은 자리에 깊이 6~8 mm의 가로 홈이 있고 그 바로 아래(147 cm)와 윗등(140 cm)이 따로 튀어나와서, 옆에서 두 번 꺾여 보였다(사용자, 12-30: "뒷목 아래도 좀 튀어나왔는데 어색해보여").
설정 upper_back: in [[높이, 들이는 거리], ...](m), across [[가운데에서의 거리, 몫], ...], front 이보다 앞의 점은 두는 자리(y, m)
설정 upper_back.fair: z [아래 끝, 위 끝](서 있는 자세의 높이, m), keep 원래 선을 따르는 정도(작을수록 완만하다), across [다 옮기는 폭, 0이 되는 폭](m), most [들이는 한도, 내미는 한도](m), front 이보다 앞의 점은 두는 자리(뒤가 +, m), skin 머리 메시의 아래 끝도 옮길지, again 한 번 더 할 때 바꿀 설정
"""
import json, os, struct, sys
import numpy as np
from scipy.interpolate import PchipInterpolator, RegularGridInterpolator
from scipy.ndimage import gaussian_filter


def soften(limb, U):
    """뒤쪽 반만 앞으로 옮긴다. 몸의 가운데 두께에서 0이고 뒤 끝에서 다 옮긴다"""
    P = limb["pos"]; key, one, back = np.unique(np.round(P * 1e4).astype(int), axis=0, return_index=True, return_inverse=True); back = back.ravel(); z, x = P[:, 2], np.abs(P[:, 0])
    f = lambda k, v: PchipInterpolator(*np.array(sorted(U[k]), float).T, extrapolate=False)(np.clip(v, min(a[0] for a in U[k]), max(a[0] for a in U[k])))
    r = f("in", z) * f("across", x); G = np.arange(1.1, 1.5, .01); near = [(np.abs(z - h) < .015) & (x < .13) for h in G]; rear = np.array([P[m, 1].max() if m.any() else 0 for m in near])      # 높이마다 등의 뒤 끝
    t = np.clip((P[:, 1] - U["front"]) / np.maximum(np.interp(z, G, rear) - U["front"], .02), 0, 1); d = r * t * t * (3 - 2 * t); Q = P.copy(); Q[:, 1] -= d
    T = back[limb["tri"]]; V = Q[one]; n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); N = np.zeros_like(V); [np.add.at(N, T[:, k], n) for k in range(3)]; N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    out = dict(limb); out["pos"] = Q; out["nrm"] = np.where(d[:, None] > 1e-5, N[back], limb["nrm"]).astype(limb["nrm"].dtype); print("윗등을 들임: 가장 많이 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (d.max() * 1000, (d > .001).sum())); return out


def rear(tri, X, Z):
    """가로와 높이의 칸마다 살의 가장 뒤 자리(뒤가 +). 없는 칸은 nan"""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]; D = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); D = np.where(np.abs(D) < 1e-12, 1e-12, D); Y = np.full((len(X), len(Z)), np.nan)
    for i, x in enumerate(X):
        for j, z in enumerate(Z):
            u = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (z - a[:, 1]) * (c[:, 0] - a[:, 0])) / D; w = ((b[:, 0] - a[:, 0]) * (z - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x - a[:, 0])) / D; k = (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
            if k.any(): Y[i, j] = -(a[k, 2] + u[k] * (b[k, 2] - a[k, 2]) + w[k] * (c[k, 2] - a[k, 2])).min()
    return Y


def fair(src, dst, F):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import judge as J; from shoulderfit import view, step
    gl = J.Glb(src); b = bytearray(gl.b); W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); prim = {p["name"]: p for p in gl.prims}
    A = {n: np.einsum("nk,nkij->nij", prim[n]["w"] / prim[n]["w"].sum(1, keepdims=True), B[prim[n]["j"]]) for n in ("limb", "skin")}; V = {n: np.einsum("nij,nj->ni", A[n][:, :3], np.c_[prim[n]["pos"], np.ones(len(prim[n]["pos"]))]) for n in A}
    dz = .005; X = np.arange(-.15, .1501, .01); Z = np.arange(F["z"][0] - .05, F["z"][1] + .0301, dz); q = np.concatenate([V[n][prim[n]["tri"]] for n in V]); q = q[(np.abs(q[..., 0]).min(1) < .16) & (q[..., 1].max(1) > Z[0]) & (q[..., 1].min(1) < Z[-1])]; Y = rear(q, X, Z)
    E = np.diff(np.eye(len(Z)), 3, axis=0); hold = np.where((Z < F["z"][0]) | (Z > F["z"][1]), 1e3, F["keep"]); M = np.zeros_like(Y)
    for i in range(len(X)):
        ok = np.isfinite(Y[i]) & (Y[i] > F["front"]); w = np.where(ok, hold, 0); s = np.linalg.solve(np.diag(w) + E.T @ E * 1e2 + np.eye(len(Z)) * 1e-9, w * np.where(ok, Y[i], 0)); M[i] = np.where(ok, np.clip(Y[i] - s, -F["most"][1], F["most"][0]), 0)
    M = gaussian_filter(M, (2.2, .8)); G = gaussian_filter(np.where(np.isfinite(Y), Y, F["front"] + .02), .8); at = lambda g, P: RegularGridInterpolator((X, Z), g, bounds_error=False, fill_value=0)(P[:, :2])
    most = [0, 0]
    for nm in ("limb", "skin") if F.get("skin") else ("limb",):          # 머리 메시의 아래 끝도 함께 옮겨야 몸과 이어지는 자리에 홈이 남지 않는다
        P = V[nm]; t = np.clip((-P[:, 2] - F["front"]) / np.maximum(at(G, P) - F["front"], .015), 0, 1); d = at(M, P) * step(t) * step((F["across"][1] - np.abs(P[:, 0])) / (F["across"][1] - F["across"][0])); most = [max(most[0], d.max()), max(most[1], -d.min())]
        R = np.linalg.inv(A[nm][:, :3, :3]); new = prim[nm]["pos"] + np.einsum("nij,nj->ni", R, np.c_[np.zeros((len(d), 2)), d]); T = prim[nm]["tri"]; key = np.unique(np.round(prim[nm]["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel()
        f = np.cross(new[T[:, 1]] - new[T[:, 0]], new[T[:, 2]] - new[T[:, 0]]); N = np.zeros((key.max() + 1, 3)); [np.add.at(N, key[T[:, k]], f) for k in range(3)]; N = (N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12))[key]
        for me in gl.g["meshes"]:
            for q in me["primitives"]:
                if gl.g["materials"][q["material"]]["name"] != nm: continue
                i = q["attributes"]["POSITION"]; v = view(gl, b, i); v[:] = new; a = gl.g["accessors"][i]; n = view(gl, b, q["attributes"]["NORMAL"]); k = np.clip(np.abs(d) / .001, 0, 1)[:, None]; m = n * (1 - k) + N * k; n[:] = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)
                if "min" in a: a["min"], a["max"] = v.min(0).tolist(), v.max(0).tolist()
    print("목덜미부터 어깨뼈 밑까지를 한 곡선으로 이음: 들임 %.1f mm, 메움 %.1f mm까지" % (most[0] * 1000, most[1] * 1000)); j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b))
    if F.get("again"): fair(dst, dst, {**F, "again": None, **F["again"]})          # 목과 등이 이어지는 자리의 좁은 홈만 한 번 더 고른다
