"""gowntex.py: 드레스의 회색 모형(gown.py의 npz)을 게임에 넣을 가벼운 메시로 바꾸고, 원본 그림의 무늬를 입힌다 (Claude가 정한 방법)

    python3 pipeline/body/gowntex.py <설정.json> <드레스 npz> <무늬 조각 npz(gowntile.py)> <나갈 폴더>

나오는 것: mesh.npz(점, 삼각형, 무늬 좌표, T 자세의 자리, 부위), lady-cloth.png(색), lady-cloth-n.png(올록볼록), lady-cloth-orm.png(초록 거칠기, 파랑 쇠붙이)

1. 윗옷을 옷본처럼 자른다. 가운데(x=0), 그리고 어깨 위와 소매 밑과 옆구리를 지나는 솔기에서 앞판과 뒤판으로 나눈다. 원본의 튜닉도 이렇게 재단한 옷이라, 무늬가 T 자세에서 똑바로 선다.
2. 왼쪽의 두 판을 구김이 가장 적게 평면에 편다(ARAP). 편 판 위에 고른 삼각형을 새로 놓고, 촘촘한 회색 모형에서 자리와 법선을 읽는다. 오른쪽은 왼쪽을 뒤집은 자리에서 읽어 같은 무늬 좌표를 쓴다.
3. 치마는 이미 격자라서 둘레와 높이를 그대로 편다. 폭(골과 골 사이)마다 무늬를 가운데에 맞춰, 원본처럼 솔기에서 무늬가 잘린다.
4. 무늬는 천의 좌표(m)에서 바로 그린다. 둥근 새 무늬와 꽃은 원본에서 뗀 조각이고, 진주와 금실 꼰 줄과 띠의 테두리는 잰 폭대로 식으로 그린다. 높이를 함께 만들어 올록볼록한 그림(normal)으로 바꾼다.

좌표는 glb의 것이다: x 인물의 왼쪽, y 위, z 앞. 설정은 gown.cloth
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gown import clip, dense, neck, normals, step

lin = lambda c: np.where(np.asarray(c, float) <= .04045, np.asarray(c, float) / 12.92, ((np.asarray(c, float) + .055) / 1.055) ** 2.4); srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)


def biggest(T):
    """가장 큰 조각의 삼각형만 남긴다"""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    n = T.max() + 1; e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]]]); c = connected_components(sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), directed=False)[1][T[:, 0]]; return T[c == np.bincount(c).argmax()]


def rim(T):
    """열린 가장자리를 차례로 잇는다"""
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); _, i, k = np.unique(np.sort(e, 1), axis=0, return_index=True, return_counts=True); go = dict(map(tuple, e[i[k == 1]])); loops = []
    while go:
        a = next(iter(go)); loop = [a]; b = go.pop(a)
        while b != a and b in go: loop.append(b); b = go.pop(b)
        loops.append(loop)
    return np.array(max(loops, key=len))


def arap(P, T, U, hold, times=40):
    """메시(P, T)를 평면에 편다. U 첫 자리, hold {점: u}는 가운데 줄(u=0)에 붙잡을 점"""
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu
    n = len(P); a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]; x = np.linalg.norm(b - a, axis=1); e = (b - a) / x[:, None]; px = ((c - a) * e).sum(1); py = np.linalg.norm(c - a - px[:, None] * e, axis=1); u0 = U[T]; py = py * np.sign(np.median((u0[:, 1] - u0[:, 0])[:, 0] * (u0[:, 2] - u0[:, 0])[:, 1] - (u0[:, 1] - u0[:, 0])[:, 1] * (u0[:, 2] - u0[:, 0])[:, 0])); L = np.stack([np.zeros((len(T), 2)), np.stack([x, 0 * x], 1), np.stack([px, py], 1)], 1)
    I, J, W, D = [], [], [], []
    for k in range(3):
        i, j, o = k, (k + 1) % 3, (k + 2) % 3; u, v = L[:, i] - L[:, o], L[:, j] - L[:, o]; cot = np.clip((u * v).sum(1) / np.maximum(np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]), 1e-12), .02, 20) / 2; I.append(T[:, i]); J.append(T[:, j]); W.append(cot); D.append(L[:, i] - L[:, j])
    A = sum(sp.coo_matrix((w, (i, j)), (n, n)) for i, j, w in zip(I, J, W)).tocsr(); A = A + A.T; G = sp.diags(np.asarray(A.sum(1)).ravel()) - A; pin = np.zeros(n); pin[hold] = 1e3; Gx, Gy = splu((G + sp.diags(pin)).tocsc()), splu((G + sp.diags(np.full(n, 1e-8))).tocsc())
    for r in range(times):
        S = sum(w[:, None, None] * np.einsum("ni,nj->nij", d, U[i] - U[j]) for i, j, w, d in zip(I, J, W, D)); t = np.arctan2(S[:, 0, 1] - S[:, 1, 0], S[:, 0, 0] + S[:, 1, 1]); co, si = np.cos(t), np.sin(t); B = np.zeros((n, 2))
        for i, j, w, d in zip(I, J, W, D): q = w[:, None] * np.stack([co * d[:, 0] - si * d[:, 1], si * d[:, 0] + co * d[:, 1]], 1); np.add.at(B, i, q); np.add.at(B, j, -q)
        U = np.stack([Gx.solve(B[:, 0]), Gy.solve(B[:, 1] + 1e-8 * U[:, 1])], 1)
    s = np.linalg.svd(np.einsum("nik,nkj->nij", np.stack([U[T[:, 1]] - U[T[:, 0]], U[T[:, 2]] - U[T[:, 0]]], 2), np.linalg.inv(np.stack([L[:, 1], L[:, 2]], 2))), compute_uv=False); return U, s


class Panel:
    """옷본 한 장(왼쪽 반의 앞판이나 뒤판, 오른쪽 반의 같은 판)"""
    def __init__(self, D, z, side, face):
        nu = int(z["upper"]); T = z["t"][(z["t"] < nu).all(1)]; V, P, al = z["v"][:nu], z["t_pose"], z["al"]; N = normals(V, T); S = D["seam"]; T, (V, P, al, N) = clip(T, -P[:, 0] * side, V, P, al, N)
        f = lambda P: (np.where(P[:, 1] < S["pit"], np.interp(P[:, 1], *np.array(S["side"]).T), S["arm"]) - P[:, 2]) * face; self.seam = f; T, (V, P, al, N) = clip(T, f(P), V, P, al, N); T = biggest(T); use, T = np.unique(T, return_inverse=True); T = T.reshape(-1, 3); V, P, al, N = V[use], P[use], al[use], N[use]; self.T, self.V, self.P, self.al, self.N = T, V, P, al, N / np.linalg.norm(N, axis=1, keepdims=True)
        loop = rim(T); q = P[loop]; kind = np.where(np.abs(q[:, 0]) < 1e-6, 0, np.where(np.abs(f(q)) < 1e-6, 2, np.where(al[loop] > .5, 3, np.where(q[:, 1] < 1.1, 5, 1)))); kind[(kind == 2) & (q[:, 1] < S["pit"] + .03) & True] = 4      # 0 가운데, 1 목선, 2 어깨와 소매 위의 솔기, 3 소매 끝, 4 소매 밑과 옆구리의 솔기, 5 허리
        k = np.nonzero((kind == 0) & (np.roll(kind, 1) != 0))[0][0]; loop, kind = np.roll(loop, -k), np.roll(kind, -k); self.part = {}
        if kind[np.nonzero(kind != 0)[0][0]] != 1: loop, kind = loop[::-1], kind[::-1]; k = np.nonzero((kind == 0) & (np.roll(kind, 1) != 0))[0][0]; loop, kind = np.roll(loop, -k), np.roll(kind, -k)
        cut = [0]
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5)): j = np.nonzero(kind == b)[0]; j = j[j > cut[-1]]; cut.append(j.min())
        for n in range(6): i = loop[cut[n]:(cut[n + 1] if n < 5 else len(loop)) + 1]; self.part[n] = i if n < 5 else np.r_[loop[cut[5]:], loop[0]]

    def flat(self, times): U = np.stack([np.abs(self.P[:, 0]), self.P[:, 1]], 1); self.U, s = arap(self.P, self.T, U, self.part[0], times); self.U[:, 0] = np.where(np.isin(np.arange(len(U)), self.part[0]), 0, self.U[:, 0]); return s

    def along(self, n, t):
        """가장자리 n을 몫 t(0~1)로 나눈 자리"""
        i = self.part[n]; d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.P[i], axis=0), axis=1))]; x = np.clip(t, 0, 1) * d[-1]; j = np.clip(np.searchsorted(d, x, side="right") - 1, 0, len(i) - 2); w = ((x - d[j]) / np.maximum(d[j + 1] - d[j], 1e-9))[:, None]; return lambda A: (A[i[j]] * (1 - w[:, 0]) + A[i[j + 1]] * w[:, 0]) if A.ndim == 1 else A[i[j]] * (1 - w) + A[i[j + 1]] * w

    def length(self, n): return np.linalg.norm(np.diff(self.P[self.part[n]], axis=0), axis=1).sum()


def find(Q, X, I, B, V2, T_, flat):
    """점 Q가 놓인 삼각형과 몫. flat이면 평면에서 정확히 다시 잰다"""
    _, i = cKDTree(X).query(Q, workers=4); return I[i], B[i]


def mesh_panels(D, z):
    """왼쪽의 두 판을 펴고 새 삼각형을 놓는다. 반환: 판마다 {U 무늬 좌표(m), T, L/R의 V, P, N, al}"""
    import bpy
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    out = []; gap = D["gap"]
    for face in (1, -1):
        L, R = Panel(D, z, 1, face), Panel(D, z, -1, face); s = L.flat(D["flat"]); print("%s판: 점 %d, 늘어난 정도 가운데값 %.3f, 가장 큰 5%% %.3f, 가장 작은 5%% %.3f" % ("앞" if face > 0 else "뒤", len(L.P), np.median(s), np.percentile(s[:, 0], 95), np.percentile(s[:, 1], 5)))
        pts, get = [], []
        for n in range(6):
            m = max(2, int(round(L.length(n) / (gap if n not in (1, 3) else gap * .7)))); t = np.arange(m) / m; get.append((n, t)); pts.append(L.along(n, t)(L.U))
        edge = np.concatenate(pts); ne = len(edge); lo, hi = edge.min(0), edge.max(0); g = D["inner"]; ys = np.arange(lo[1], hi[1], g * .866); G = np.array([(x + (k % 2) * g / 2, y) for k, y in enumerate(ys) for x in np.arange(g / 2, hi[0], g)]); d, _ = cKDTree(np.concatenate([edge, (edge + np.roll(edge, -1, 0)) / 2])).query(G)
        from matplotlib.path import Path
        G = G[Path(edge).contains_points(G) & (d > g * .6)]; Q = np.concatenate([edge, G]); r = delaunay_2d_cdt([Vector(q) for q in Q], [], [list(range(ne))], 1, 1e-7); T = np.array(r[2]); assert len(r[0]) == len(Q) and T.shape[1] == 3, (len(r[0]), len(Q))
        X, _, I, B = dense(np.c_[L.U, np.zeros(len(L.U))], np.tile([0, 0, 1.], (len(L.U), 1)), L.T, .0012); _, i = cKDTree(X[:, :2]).query(G, workers=4); t = I[i]; a, b, c = (L.U[t[:, k]] for k in range(3)); det = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]; w1 = ((G - a)[:, 0] * (c - a)[:, 1] - (G - a)[:, 1] * (c - a)[:, 0]) / det; w2 = ((b - a)[:, 0] * (G - a)[:, 1] - (b - a)[:, 1] * (G - a)[:, 0]) / det; w = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); w /= w.sum(1, keepdims=True); mix = lambda A, t=t, w=w: np.einsum("nk,nk->n", w, A[t]) if A.ndim == 1 else np.einsum("nk,nkc->nc", w, A[t])
        XR, _, IR, BR = dense(R.P, R.N, R.T, .002); _, i = cKDTree(XR).query(mix(L.P) * [-1, 1, 1], workers=4); tr, wr = IR[i], BR[i]; e = {}
        for key, H, inside in (("L", L, mix), ("R", R, lambda A: mix(A, tr, wr))): e[key] = {k: np.concatenate([H.along(n, t)(getattr(H, k)) for n, t in get] + [inside(getattr(H, k))]) for k in ("V", "P", "N", "al")}
        cum = np.r_[0, np.cumsum([len(t) for _, t in get])]; out.append(dict(U=Q, T=T, **e, edge=ne, rims={n: np.r_[np.arange(cum[n], cum[n + 1]), cum[n + 1] % ne] for n in range(6)}, fine={n: L.U[L.part[n]] for n in range(6)}))
    return out


# ---------- 무늬 (모두 m 단위의 천 좌표에서) ----------
class Paint:
    """화소마다의 색(선형), 높이(m), 거칠기, 쇠붙이를 모은다"""
    def __init__(self, shape, D): self.D = D; self.c = np.zeros(shape + (3,)); self.h = np.zeros(shape); self.r = np.full(shape, .6); self.m = np.zeros(shape)
    def lay(self, k, color, rough, metal=0.0, height=None):
        k = np.clip(k, 0, 1); self.c = self.c * (1 - k[..., None]) + np.asarray(color) * k[..., None]; self.r = self.r * (1 - k) + rough * k; self.m = self.m * (1 - k) + metal * k
        if height is not None: self.h = self.h * (1 - k) + height * k


def tile(t, size, x, y):
    """조각 t(가운데가 0, size는 m)를 자리 x(오른쪽), y(위)에서 읽는다"""
    h, w = t.shape; return nd.map_coordinates(t, [(.5 - y / size[1]) * h - .5, (x / size[0] + .5) * w - .5], order=1, mode="constant")


def near(v, pitch, at=0.0): return (v - at + pitch / 2) % pitch - pitch / 2


def silk(p, D, t, x, y):
    """붉은 비단: 둥근 새 무늬를 column x row마다 놓고, 네 무늬의 사이마다 꽃을 놓는다. x, y는 무늬의 가운데를 0으로 잰 거리"""
    S = D["silk"]; a, b = S["column"], S["row"]; m = np.maximum(tile(t["roundel"], t["roundel.size"], near(x, a), near(y, b)) * (np.hypot(near(x, a) / (S["round"][0]), near(y, b) / S["round"][1]) < 1), tile(t["rosette"], t["rosette.size"] * S["rose"], near(x, a, a / 2), near(y, b, b / 2)) * (np.hypot(near(x, a, a / 2), near(y, b, b / 2)) < S["rose_cut"])); m = nd.gaussian_filter(m, .5); p.lay(np.ones_like(x), lin(np.array(S["ground"]) / 255), S["rough"][0], 0, 0.0); p.lay(m, lin(np.array(S["line"]) / 255), S["rough"][1], 0, S["relief"])


def gold(D, k=1.0): return lin(np.array(D["gold"]["color"]) / 255) * k


def cord(p, D, s, d, at, w):
    """금실을 꼰 줄: 가운데가 at, 폭 w"""
    q = (d - at) / (w / 2); k = np.clip((1 - np.abs(q)) * 3, 0, 1); turn = .5 + .5 * np.cos(2 * np.pi * (s + (d - at) * .9) / D["gold"]["twist"]); p.lay(np.clip((1.35 - np.abs(q)) * 3, 0, 1) * .75, np.array([.006, .005, .006]), .8, 0, 0.0); p.lay(k, gold(D)[None, None] * (.45 + .75 * turn)[..., None], D["gold"]["rough"], D["gold"]["metal"], (np.sqrt(np.clip(1 - q * q, 0, 1)) * (.6 + .4 * turn)) * w * .4)


def pearls(p, D, s, d, at, size, pitch):
    """진주 한 줄"""
    x, y = near(s, pitch), d - at; q = np.hypot(x / (pitch * .49), y / (size / 2)); p.lay(np.clip((size * .62 - np.abs(y)) / .0008, 0, 1), np.array([.018, .008, .008]), .85, 0, 0.0); dome = np.sqrt(np.clip(1 - q * q, 0, 1)); p.lay(np.clip((1.02 - q) * 5, 0, 1), lin(np.array(D["pearl"]["color"]) / 255)[None, None] * (.55 + .5 * dome)[..., None], D["pearl"]["rough"], 0, dome * size * .5)


def beads(panel, xy, s, d, k):
    """k인 자리의 진주를 팔 내린 모양에서 둥글게 하려면 간격(s)과 크기(d)에 곱할 값. 목선의 천은 옷본에서 팔 내린 모양으로 가면서 늘거나 줄어서, 옷본의 길이대로 놓으면 진주가 눌린다"""
    from scipy.interpolate import LinearNDInterpolator
    hx, hy = np.abs(np.gradient(xy[..., 0], axis=1)).max(), np.abs(np.gradient(xy[..., 1], axis=0)).max(); f = LinearNDInterpolator(panel["U"], panel["L"]["V"]); q = xy[k]; e = .0015; J = np.stack([(f(q + [e, 0]) - f(q - [e, 0])) / (2 * e), (f(q + [0, e]) - f(q - [0, e])) / (2 * e)], 2)
    sg = np.sign(np.gradient(xy[..., 1], axis=0)).mean(); out = []
    for a in (s, d):
        g = np.stack([np.gradient(a, axis=1) / hx, np.gradient(a, axis=0) / hy * sg], -1)[k]; n2 = (g ** 2).sum(1); ok = (n2 > .05) & (n2 < 20) & ~np.isnan(J).any((1, 2)); w = np.einsum("nij,nj->ni", J[ok], g[ok] / n2[ok][:, None]); out.append(1 / float(np.median(np.linalg.norm(w, axis=1))) if ok.sum() > 50 else 1.0)
    print("진주의 간격 %.2f배, 크기 %.2f배 (화소 %d)" % (*out, k.sum())); return out


def trim(p, D, t, s, d, width, name, period, start, on, flip=1, pearl=(1, 1), fit=1.0, bead=((1.0, 1.0), (1.0, 1.0))):
    """수놓은 남색 띠. d는 띠의 한쪽 가장자리에서 잰 거리(0~width), s는 띠를 따라 잰 거리. 바깥부터 진주, 금실 줄, 남색 바탕의 무늬. name은 무늬 조각. bead는 두 가장자리에서 진주의 간격과 크기에 곱하는 값"""
    B = D["trim"]; c = width / 2; q = d - c; sub = Paint(s.shape, D); sub.lay(np.ones_like(s), lin(np.array(B["navy"]) / 255), B["rough"], 0, .0004); z = t[name + ".size"]; half = c - B["pearl"] - B["cord"] * 1.2; m = tile(t[name], z, near(s, period, start) * z[1 if name in B["tall"] else 0] / period * fit, q * flip) if name not in B["tall"] else tile(t[name], z, q, near(s, period, start) * z[1] / period * flip)
    m = m * (np.abs(q) < half); sub.lay(m, gold(D), D["gold"]["rough"], D["gold"]["metal"], .0011); [cord(sub, D, s, q, g * (c - B["pearl"] * r[1] - B["cord"] * r[1] / 2), B["cord"] * r[1]) for g, r in zip((-1, 1), bead)]; [pearls(sub, D, s, q, g * (c - B["pearl"] * r[1] / 2), B["pearl"] * r[1], B["pitch"] * r[0]) for g, o, r in zip((-1, 1), pearl, bead) if o]
    k = np.clip(on, 0, 1) * (np.abs(q) < c - (0.0 if pearl[0] else 0)); 
    for a in ("c", "h", "r", "m"): u, v = getattr(p, a), getattr(sub, a); w = k[..., None] if u.ndim == 3 else k; setattr(p, a, u * (1 - w) + v * w)


def strip_coords(line, shape, xy, side):
    """꺾은선 line(m)까지의 거리와, 선에서 off만큼 들어온 자리에서 잰 길이"""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]; n = int(d[-1] / .0003); u = np.linspace(0, d[-1], n); L = np.stack([np.interp(u, d, line[:, k]) for k in range(2)], 1); L[1:-1] = np.stack([nd.gaussian_filter1d(L[:, k], 12, mode="nearest") for k in range(2)], 1)[1:-1]
    t = np.gradient(L, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); nrm = np.stack([-t[:, 1], t[:, 0]], 1) * side; M = L + nrm * shape; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(M, axis=0), axis=1))]; r, i = cKDTree(L).query(xy.reshape(-1, 2), workers=4); q = ((xy.reshape(-1, 2) - L[i]) * nrm[i]).sum(1); ext = ((xy.reshape(-1, 2) - L[i]) * t[i]).sum(1)
    return np.where(q > 0, r, -r).reshape(xy.shape[:2]), (s[i] + ext).reshape(xy.shape[:2]), s[-1]


def across(G, panel, xy, d, wide):
    """목선의 띠를 가로지르는 몫(0 살 쪽 가장자리 ~ 1 붉은 천 쪽). 팔을 내린 모양에서 두 경계까지의 거리로 잰다.
    옷본의 거리로 재면, T 자세에서 접혀 있던 어깨 위의 천이 팔을 내릴 때 1.6배로 늘어나서 띠가 어깨 끝까지 번졌다"""
    from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
    k = d < wide; A = panel["L"]["V"]; V = LinearNDInterpolator(panel["U"], A)(xy[k]); bad = np.isnan(V[:, 0]); V[bad] = NearestNDInterpolator(panel["U"], A)(xy[k][bad]); f = neck(G, *V.T, "outer"); F = np.full(d.shape, np.nan); F[k] = f; P = np.zeros(d.shape + (3,)); P[k] = V; on = np.zeros(d.shape, bool)
    for ax in (0, 1): a, b = np.moveaxis(F, ax, 0)[:-1], np.moveaxis(F, ax, 0)[1:]; np.moveaxis(on, ax, 0)[:-1] |= (a > 0) != (b > 0)
    on &= ~np.isnan(F) & (d > .004); rim_ = A[panel["rims"][1]]; t = np.linspace(0, 1, 24)[:, None, None]; rim_ = (rim_[:-1] * (1 - t) + rim_[1:] * t).reshape(-1, 3); a, b = cKDTree(rim_).query(V, workers=4)[0], cKDTree(P[on]).query(V, workers=4)[0]; out = np.full(d.shape, 2.0); out[k] = np.where(f > 0, a / np.maximum(a + b, 1e-6), 1 + b / .05); w = nd.gaussian_filter(k.astype(float), 3); return np.where(k, nd.gaussian_filter(np.where(k, out, 0), 3) / np.maximum(w, 1e-6), 2.0)


def paint_panel(D, t, panel, face, lo, size, px, G):
    """판 한 장의 그림. lo 왼쪽 아래(m), size 화소"""
    w, h = size; X = lo[0] + (np.arange(w) + .5) / px; Y = lo[1] + (h - np.arange(h) - .5) / px; xy = np.stack(np.meshgrid(X, Y), -1); x, y = xy[..., 0], xy[..., 1]; p = Paint((h, w), D); S = D["silk"]; B = D["trim"]; silk(p, D, t, np.abs(x) - S["first"], y - S["level"])
    wn, ws = D["neck_band"], D["sleeve_band"]; nl, sl = panel["fine"][1], panel["fine"][3]; inner = panel["U"][panel["edge"]:]; sides = []
    for l in (nl, sl): k = len(l) // 2; e = l[k + 1] - l[k - 1]; q = inner[np.linalg.norm(inner - l[k], axis=1).argmin()] - l[k]; sides.append(1 if e[0] * q[1] - e[1] * q[0] > 0 else -1)
    d, s, L = strip_coords(nl, wn / 2, xy, sides[0]); de, se, Le = strip_coords(sl, ws / 2, xy, sides[1])
    if face > 0: per = B["period"]; trim(p, D, t, y, np.abs(x) + B["front"] / 2, B["front"], "hexa", per, D["front_start"], (np.abs(x) < B["front"] / 2) * 1.0, 1)
    k = L / (round(L / B["period"] - .5) + .5); d = across(G, panel, xy, np.where(d < -.004, -.004, d), wn * 2.2) * wn; trim(p, D, t, s, d, wn, "hexa", k, 0.0, (d < wn) * 1.0, 1, bead=[beads(panel, xy, s, d, np.abs(d - q) < .0025) for q in (.003, wn - .003)]); k = Le / max(1, round(Le / B["period"])); trim(p, D, t, se, de, ws, "hexa", k, k / 2, (de < ws) * 1.0, 1); return p, xy


def paint_skirt(D, t, z, px, K):
    """치마의 반. 반환: 그림, 격자 점의 무늬 좌표(화소), 화소의 [골의 깊이, 허리에서의 높이]"""
    m, n = int(z["grid"][0]), int(z["grid"][1]); A = z["sew"][:m * n].reshape(m, n, 4)[:, :n // 2 + 1].copy(); A[:, -1, 0] = np.abs(A[:, -1, 0]); s, local, down, cup = (A[..., k] for k in range(4)); wgt = 1 - D["skirt"]["squeeze"] * cup; ds = np.diff(s, axis=1); u = np.concatenate([np.zeros((m, 1)), np.cumsum(ds * (wgt[:, 1:] + wgt[:, :-1]) / 2, 1)], 1); v = down.mean(1); v = v[0] - v; W, H = int(u.max() * px) + 2, int(v[-1] * px) + 1
    F = K["fold"]["valley"]; step_ = K["step"]; wide = np.round(np.arange(n // 2 + 1) / step_ / 2).astype(int) * 2; mid = wide * step_; y = (np.arange(H) + .5) / px; r = np.interp(y, v, np.arange(m)); i = np.clip(r.astype(int), 0, m - 2); f = (r - i)[:, None]; row = lambda Q: Q[i] * (1 - f) + Q[i + 1] * f; ur, sr, dr, cr = row(u), row(s), row(down), row(cup); xs = (np.arange(W) + .5) / px; C = np.stack([np.interp(xs, ur[j], np.arange(n // 2 + 1)) for j in range(H)]); over = xs[None] > ur[:, -1:]; at = lambda Q: np.take_along_axis(Q, np.clip(C.astype(int), 0, n // 2 - 1), 1) * (1 - C % 1) + np.take_along_axis(Q, np.clip(C.astype(int), 0, n // 2 - 1) + 1, 1) * (C % 1)
    C = np.minimum(C, n // 2 - 1e-6); S_, Dn, Cu = at(sr), at(dr), at(cr); g = np.clip((C / step_ / 2 + .5).astype(int) * 2, 0, None); M = np.take_along_axis(sr, np.clip(g * step_, 0, n // 2), 1); loc = S_ - M; p = Paint((H, W), D); S = D["silk"]; B = D["trim"]
    a = S["column"]; off = np.where((g == 0) | (g * step_ >= n // 2), S["first"], 0.0); silk(p, D, t, np.where(g == 0, np.abs(loc) - S["first"], np.where(g * step_ >= n // 2, np.abs(loc) - a / 2, loc)), Dn - D["skirt"]["level"]); valley = np.abs(C / step_ - (np.floor(C / step_ / 2) * 2 + 1)) * step_; dist = np.abs(S_ - np.take_along_axis(sr, np.clip((np.floor(C / step_ / 2) * 2 + 1).astype(int) * step_, 0, n // 2), 1)); p.h -= np.clip(1 - dist / .0016, 0, 1) * .0008; p.c *= (1 - .45 * np.clip(1 - dist / .0014, 0, 1))[..., None]
    trim(p, D, t, Dn, S_ + B["front"] / 2, B["front"], "link", B["period"], D["skirt"]["front_start"], (np.abs(S_) < B["front"] / 2) * 1.0, 1); hb = D["skirt"]["hem"]; L = S_.max(); trim(p, D, t, S_, Dn, hb, "hem", B["hem_period"], 0.0, (Dn < hb) * 1.0, 1)
    return p, u * px, v * px, Cu, Dn, over


def metal_strip(D, w, h, px):
    """허리띠의 금빛 판: 테두리의 구슬 줄과 이어지는 소용돌이"""
    B = D["belt"]; x, y = np.meshgrid((np.arange(w) + .5) / px, ((h / 2) - np.arange(h) - .5) / px); p = Paint((h, w), D); H = h / px / 2; p.lay(np.ones_like(x), lin(np.array(B["color"]) / 255), B["rough"], B["metal"], 0.0); q = near(x, B["pitch"], B["pitch"] / 2); r = np.hypot(q, y); R = B["ring"]; ring = np.exp(-((r - R) / .0009) ** 2); a = np.arctan2(y, q); curl = np.exp(-((r - R * (.25 + .5 * ((a / (2 * np.pi)) % 1))) / .0007) ** 2) * (r < R * .8); dot = np.exp(-(r / .0016) ** 4); leaf = np.exp(-(near(x, B["pitch"]) / .0011) ** 2) * (np.abs(y) < R) * (np.abs(y) > R * .35); m = np.clip(ring + curl + dot + leaf * .8, 0, 1) * (np.abs(y) < H * .74); e = np.exp(-((np.abs(y) - H * .8) / .0006) ** 2); bead = np.clip(1 - np.hypot(near(x, .0024) / .0011, (np.abs(y) - H * .9) / .0011), 0, 1)
    k = np.clip(m + e + bead, 0, 1); p.c *= (.42 + .95 * k)[..., None]; p.h = k * .0011; return p


def jewel(D, t, name, n):
    """브로치와 죔쇠: 원본 그림의 조각을 그대로 쓰되, 가운데의 붉은 알은 새로 그린다"""
    c = np.asarray(Image.fromarray(t[name + ".color"]).resize(n, Image.LANCZOS)) / 255.; z = t[name + ".size"]; h, w = c.shape[:2]; x, y = np.meshgrid(((np.arange(w) + .5) / w - .5) * z[0], (.5 - (np.arange(h) + .5) / h) * z[1]); p = Paint((h, w), D); L = lin(c); g = L.mean(2); low = nd.gaussian_filter(g, w / 10); k = np.clip(g / np.maximum(low, 1e-4) - .55, 0, 1.6) / 1.1; p.lay(np.ones_like(x), gold(D)[None, None] * (.18 + 1.05 * k)[..., None], D["gold"]["rough"] * .85, D["belt"]["metal"], np.clip(k, 0, 1) * .0016); r = np.hypot(x, y); G = D["jewel"]["gem"]; p.lay(np.clip((G * 1.3 - r) / .0005, 0, 1), gold(D) * 1.1, .35, D["belt"]["metal"], .0022); dome = np.sqrt(np.clip(1 - (r / G) ** 2, 0, 1)); p.lay(np.clip((G - r) / .0004, 0, 1), lin(np.array(D["jewel"]["red"]) / 255) * (.5 + .8 * dome)[..., None], .16, 0, .0022 + dome * .003); return p


def bump(h, px):
    """높이(m)를 올록볼록한 그림으로"""
    gy, gx = np.gradient(h * px); n = np.stack([-gx, gy, np.ones_like(h)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def shade(V, N, T, D):
    """점마다 천끼리 가린 정도(0 막힘 ~ 1 트임). 팔은 넣지 않는다. 겨드랑이 둘레는 부르는 쪽에서 pit [가장 낮은 값, 가운데에서 이보다 바깥(m), 이보다 위(m)] 밑으로 내려가지 않게 한다(팔을 내린 모양에서 잰 겨드랑이의 그늘이, 팔을 흔들 때 검은 자국으로 드러난다)"""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    O = D["shade"]; tree = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T]); m = O["rays"]; i = np.arange(m) + .5; ph = np.pi * (1 + 5 ** .5) * i; ct = np.sqrt(1 - i / m); d = np.stack([np.sqrt(1 - ct ** 2) * np.cos(ph), np.sqrt(1 - ct ** 2) * np.sin(ph), ct], 1); out = np.ones(len(V)); up = np.abs(N[:, 1]) < .9; a = np.where(up[:, None], [0, 1., 0], [1., 0, 0]); a = np.cross(a, N); a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9); b = np.cross(N, a)
    for k in range(len(V)):
        o = Vector(V[k] + N[k] * .002); R = d[:, :1] * a[k] + d[:, 1:2] * b[k] + d[:, 2:] * N[k]; s = 0
        for q in R: hit = tree.ray_cast(o, Vector(q), O["reach"])[3]; s += 1 if hit is None else (hit / O["reach"]) ** .5
        out[k] = s / m
    return out


def main(cfg, gown, tiles, dst):
    G = json.load(open(cfg))["gown"]; D = G["cloth"]; z = dict(np.load(gown)); t = dict(np.load(tiles)); N_ = D["size"]; os.makedirs(dst, exist_ok=True); pan = mesh_panels(D["panel"], z); atlas = Paint((N_, N_), D); cover = np.zeros((N_, N_), bool); ao = np.ones((N_, N_)); normal = np.zeros((N_, N_, 3)); normal[..., 2] = 1; M = {k: [] for k in ("V", "P", "N", "UV", "T", "part", "al", "wv")}; base = 0
    def put(p, x0, y0, px, mask=None):
        h, w = p.h.shape; w, h = min(w, N_ - x0), min(h, N_ - y0); q = (slice(y0, y0 + h), slice(x0, x0 + w)); k = np.ones((h, w), bool) if mask is None else mask[:h, :w]; n = bump(p.h, px)[:h, :w]; atlas.c[q][k] = p.c[:h, :w][k]; atlas.r[q][k] = p.r[:h, :w][k]; atlas.m[q][k] = p.m[:h, :w][k]; normal[q][k] = n[k]; cover[q] |= k
    def add(V, P, N, UV, T, part, al, wv): nonlocal base; [M[k].append(v) for k, v in zip(("V", "P", "N", "UV", "part", "al", "wv"), (V, P, N, UV, np.full(len(V), part), al, wv))]; M["T"].append(T + base); base += len(V)
    px = D["skirt"]["px"]; p, u, v, cup, dn, over = paint_skirt(D, t, z, px, G["skirt"]); x0, y0 = D["skirt"]["at"]; edge = nd.binary_dilation(~over, iterations=8); put(p, x0, y0, px, edge); m, n = int(z["grid"][0]), int(z["grid"][1]); h_ = n // 2 + 1; S = z["v"][int(z["upper"]):][:m * n].reshape(m, n, 3); sN = normals(z["v"], z["t"])[int(z["upper"]):]; gN = sN[:m * n].reshape(m, n, 3); i = np.arange(m - 1)[:, None] * h_ + np.arange(h_ - 1)[None]; quad = np.concatenate([np.stack([i, i + h_, i + 1], -1).reshape(-1, 3), np.stack([i + 1, i + h_, i + h_ + 1], -1).reshape(-1, 3)]); uv = np.stack([(x0 + u) / N_, (y0 + np.repeat(v[:, None], h_, 1)) / N_], -1).reshape(-1, 2); cols = {1: np.arange(h_), -1: (-np.arange(h_)) % n}; sew = z["sew"][:m * n].reshape(m, n, 4)
    for sd in (1, -1): V = S[:, cols[sd]].reshape(-1, 3); add(V, V, gN[:, cols[sd]].reshape(-1, 3), uv, quad if sd > 0 else quad[:, ::-1], 0 if True else 0, np.full(len(V), -1.), np.stack([sew[:, cols[1], 0], sew[:, cols[1], 2]], -1).reshape(-1, 2))
    pw = D["panel"]["px"]
    for q, face, (ax, ay) in zip(pan, (1, -1), D["panel"]["at"]):
        lo, hi = q["U"].min(0), q["U"].max(0); pad = 8 / pw; w, h = int((hi[0] - lo[0]) * pw) + 16, int((hi[1] - lo[1]) * pw) + 16; p, xy = paint_panel(D, t, q, face, lo - pad, (w, h), pw, G["neck"])
        import cv2
        inside = np.zeros((h, w), np.uint8); poly = (q["U"][:q["edge"]] - (lo - pad)) * pw; poly[:, 1] = h - poly[:, 1]; cv2.fillPoly(inside, [np.round(poly).astype(np.int32)], 1); put(p, ax, ay, pw, nd.binary_dilation(inside > 0, iterations=7)); c = (q["U"] - (lo - pad)) * pw; uv = np.stack([(ax + c[:, 0]) / N_, (ay + h - c[:, 1]) / N_], 1); T = q["T"]; a = q["L"]["V"][T]; fn = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]); T = T if (fn * q["L"]["N"][T].mean(1)).sum(1).mean() > 0 else T[:, ::-1]
        for key, sd in (("L", 1), ("R", -1)): e = q[key]; add(e["V"], e["P"], e["N"], uv, T if sd > 0 else T[:, ::-1], 1, e["al"], q["U"])
    mu, nu_ = int(z["grid"][2]), int(z["grid"][3]); un = z["v"][int(z["upper"]) + m * n:][:mu * nu_].reshape(mu, nu_, 3); uN = sN[m * n:][:mu * nu_].reshape(mu, nu_, 3); ux, uy, uw, uh = D["under"]["at"]; p = Paint((uh, uw), D); p.lay(np.ones((uh, uw)), lin(np.array(D["under"]["color"]) / 255), .88); put(p, ux, uy, px); i = np.arange(mu - 1)[:, None] * h_ + np.arange(h_ - 1)[None]; quad = np.concatenate([np.stack([i, i + h_, i + 1], -1).reshape(-1, 3), np.stack([i + 1, i + h_, i + h_ + 1], -1).reshape(-1, 3)]); g = np.stack(np.meshgrid(np.linspace(.03, .97, h_), np.linspace(.1, .9, mu)), -1); uv = ((g * [uw, uh] + [ux, uy]) / N_).reshape(-1, 2); su = z["sew"][m * n:][:mu * nu_].reshape(mu, nu_, 4)
    for sd in (1, -1): add(un[:, cols[sd]].reshape(-1, 3), un[:, cols[sd]].reshape(-1, 3), uN[:, cols[sd]].reshape(-1, 3), uv, quad if sd > 0 else quad[:, ::-1], 4, np.full(mu * h_, -1.), np.stack([su[:, cols[1], 0], su[:, cols[1], 2]], -1).reshape(-1, 2))
    R = z["v"][int(z["upper"]) + int(z["skirt"]):]; nb = 96; mb = len(R) // nb; R = R.reshape(mb, nb, 3); bN = normals(z["v"], z["t"])[-mb * nb:].reshape(mb, nb, 3); hb = nb // 2 + 1; bx, by, bpx = D["belt"]["at"]; arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(R[mb // 2, :hb], axis=0), axis=1))]; hgt = np.r_[0, np.cumsum(np.linalg.norm(np.diff(R[:, 0], axis=0), axis=1))]; bw, bh = int(arc[-1] * bpx) + 4, int((R[-1, 0, 1] - R[0, 0, 1]) * bpx); put(metal_strip(D, bw, bh, bpx), bx, by, bpx); yy = (R[:, 0, 1] - R[0, 0, 1]) * bpx; i = np.arange(mb - 1)[:, None] * hb + np.arange(hb - 1)[None]; quad = np.concatenate([np.stack([i, i + 1, i + hb], -1).reshape(-1, 3), np.stack([i + 1, i + hb + 1, i + hb], -1).reshape(-1, 3)]); uv = np.stack(np.broadcast_arrays((bx + 2 + arc[None] * bpx) / N_, (by + bh - np.clip(yy, 1, bh - 1))[:, None] / N_), -1).reshape(-1, 2); cb = {1: np.arange(hb), -1: (-np.arange(hb)) % nb}
    for sd in (1, -1): add(R[:, cb[sd]].reshape(-1, 3), R[:, cb[sd]].reshape(-1, 3), bN[:, cb[sd]].reshape(-1, 3), uv, quad if sd > 0 else quad[:, ::-1], 5, np.full(mb * hb, -1.), np.zeros((mb * hb, 2)))
    for name, (jx, jy, jw, jh) in D["jewel"]["at"].items(): put(jewel(D, t, name, (jw, jh)), jx, jy, jw / t[name + ".size"][0])
    M = {k: np.concatenate(v) for k, v in M.items()}; front = M["part"] == 1; J = D["jewel"]
    def medal(name, c, nrm, up, rise):
        """살짝 솟은 둥근 판을 옷 위에 얹는다"""
        nonlocal M; w, h = t[name + ".size"] / 2; jx, jy, jw, jh = J["at"][name]; rr, aa = [0, .35, .7, .93, 1.0], 20; r_ = np.cross(up, nrm); V, UV = [c + nrm * rise], [(.5, .5)]
        for q in rr[1:]:
            for k in range(aa): a = 2 * np.pi * k / aa; x, y = np.sin(a) * w * q, np.cos(a) * h * q; V.append(c + r_ * x + up * y + nrm * (rise * (1 - (q ** 2) * .55) if q < 1 else -.002) - nrm * (x * x) * J["bend"][name]); UV.append((.5 + np.sin(a) * q * .5, .5 - np.cos(a) * q * .5))
        T = [(0, 1 + (k + 1) % aa, 1 + k) for k in range(aa)]
        for q in range(len(rr) - 2):
            for k in range(aa): a, b = 1 + q * aa + k, 1 + q * aa + (k + 1) % aa; T += [(a, b, a + aa), (b, b + aa, a + aa)]
        V, T = np.array(V), np.array(T); fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); T = T if (fn @ nrm).mean() > 0 else T[:, ::-1]; n = normals(V, T); M["T"] = np.concatenate([M["T"], T + len(M["V"])]); uv = (np.array(UV) * [jw, jh] + [jx, jy]) / N_
        for k, v in (("V", V), ("P", V), ("N", n), ("UV", uv), ("part", np.full(len(V), 6)), ("al", np.full(len(V), -1.)), ("wv", np.zeros((len(V), 2)))): M[k] = np.concatenate([M[k], v])
    f = pan[0]; nl = f["rims"][1]; a = f["L"]["V"][nl[0]]; cf = f["rims"][0]; line = f["L"]["V"][cf]; line = line[line[:, 1].argsort()]; y = a[1] - D["neck_band"] / 2; zc = np.interp(y, line[:, 1], line[:, 2]); za = np.interp([y - .02, y + .02], line[:, 1], line[:, 2]); up = np.array([0, .04, za[1] - za[0]]); up /= np.linalg.norm(up); nrm = np.cross([1., 0, 0], up); medal("brooch", np.array([0, y, zc]), nrm, up, J["rise"][0]); b = R[mb // 2, 0]; medal("clasp", np.array([0, (R[0, 0, 1] + R[-1, 0, 1]) / 2, R[:, 0, 2].max()]), np.array([0, 0, 1.]), np.array([0, 1., 0]), J["rise"][1])
    O = D["shade"]; sh = shade(M["V"], M["N"], M["T"], D); pit = O.get("pit", [0, 9, 9]); sh = np.where((M["part"] == 1) & (np.abs(M["V"][:, 0]) > pit[1]) & (M["V"][:, 1] > pit[2]), np.maximum(sh, pit[0]), sh); M["ao"] = sh; I = np.zeros((N_, N_)); W = np.zeros((N_, N_)); from bodypaint import texels
    left = (M["V"][M["T"]][:, :, 0].mean(1) > 0) | (M["part"][M["T"][:, 0]] == 6); (r, c), k, w = texels(M["UV"], M["T"][left], N_); I[r, c] = (sh[M["T"][left][k]] * w).sum(1); W[r, c] = 1; I = nd.gaussian_filter(I * W, 3) / np.maximum(nd.gaussian_filter(W, 3), 1e-6); ao = np.where(nd.gaussian_filter(W, 3) > 1e-3, I, 1); ao = 1 - O["share"] * (1 - np.clip((ao - O["range"][0]) / (O["range"][1] - O["range"][0]), 0, 1)); atlas.c *= (ao ** O["power"])[..., None]
    far = nd.distance_transform_edt(~cover, return_indices=True)[1]; take = lambda a: a[far[0], far[1]]; C = (srgb(np.clip(take(atlas.c), 0, 1)) * 255).round().astype(np.uint8); Image.fromarray(C).save(dst + "/lady-cloth.png"); Image.fromarray(((take(normal) * .5 + .5) * 255).round().astype(np.uint8)).save(dst + "/lady-cloth-n.png"); Image.fromarray((np.stack([np.ones((N_, N_)), take(atlas.r), take(atlas.m)], -1) * 255).round().clip(0, 255).astype(np.uint8)).save(dst + "/lady-cloth-orm.png")
    np.savez(dst + "/mesh.npz", **{k: v for k, v in M.items()}); print("드레스의 메시: 점 %d, 삼각형 %d (부위 %s)" % (len(M["V"]), len(M["T"]), {int(k): int((M["part"][M["T"][:, 0]] == k).sum()) for k in np.unique(M["part"])}))


if __name__ == "__main__": main(*sys.argv[1:5])
