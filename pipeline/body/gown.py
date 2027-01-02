"""gown.py: 새 드레스(9세기 프랑크 튜닉)의 형태를 그림 세 장과 다 만든 몸에서 짓는다.

    python3 pipeline/body/gown.py <설정.json> <작업 폴더> <몸 glb> <나갈 npz>

윗옷과 소매는 원본 그림과 같은 T 자세의 몸에서 짓는다. 다 만든 몸(glb)을 T 자세로 옮기고, 살을 바깥으로 여유(ease)만큼 띄운 면을 만든다. 천은 몸의 골(가슴 밑, 등뼈)을 따라
들어가지 않고 건너가므로 몸통을 반지름 close의 공으로 메운 뒤에 띄운다. 목선과 소매 끝과 허리에서 자르고, 살의 자리마다 도는 정도(Move)로 묶는 자세(팔 내림)에 옮긴다.
옮긴 뒤에는 겨드랑이의 접힌 천을 다듬고, 몸과 몸통에 파묻힌 천을 밖으로 민다(settle).
치마는 허리띠에서 밑단까지 고리를 쌓아 만든다. 폭은 앞과 뒤 그림, 앞뒤 두께는 옆 그림에서 잰 값이고, 다리를 늘인 만큼(legs_map) 함께 늘인다.

좌표는 glb의 것이다: x 인물의 왼쪽, y 위, z 앞. 단위는 m(파일의 축척). 설정은 gown
"""
import json, os, sys
import numpy as np
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J


def step(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def dense(P, N, T, gap):
    """삼각형 위에 gap보다 촘촘한 점과 법선, 점마다의 꼭짓점 번호와 몫"""
    e = np.linalg.norm(P[T] - P[T[:, [1, 2, 0]]], axis=2).max(1); out = []
    for n in range(1, 40):
        t = T[(np.ceil(e / gap).clip(1, 39) == n)]
        if not len(t): continue
        b = np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)]) / n
        out.append((np.einsum("bk,tkc->tbc", b, P[t]).reshape(-1, 3), np.einsum("bk,tkc->tbc", b, N[t]).reshape(-1, 3), np.repeat(t, len(b), 0), np.tile(b, (len(t), 1))))
    X, Y, I, B = (np.concatenate(q) for q in zip(*out)); return X, Y / np.maximum(np.linalg.norm(Y, axis=1), 1e-9)[:, None], I, B


def normals(P, T):
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); n = np.zeros_like(P); [np.add.at(n, T[:, k], f) for k in range(3)]
    key = np.round(P * 1e5).astype(np.int64); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); m = np.zeros((inv.max() + 1, 3)); np.add.at(m, inv, n); n = m[inv]
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


class Grid:
    def __init__(self, lo, hi, s): self.lo = np.array(lo, float); self.s = s; self.n = np.ceil((np.array(hi) - lo) / s).astype(int) + 1; self.ax = [self.lo[k] + np.arange(self.n[k]) * s for k in range(3)]
    def points(self): return np.stack(np.meshgrid(*self.ax, indexing="ij"), -1).reshape(-1, 3)


def closed_distance(inside, s, r):
    """안쪽을 반지름 r의 공으로 메운 부피의 부호 있는 거리(바깥이 +)"""
    if r > 0:
        k = int(np.ceil(r / s)) + 3; box = np.pad(inside, k); near = nd.distance_transform_edt(~box, sampling=s) <= r; inside = (nd.distance_transform_edt(near, sampling=s) > r)[k:-k, k:-k, k:-k] | inside      # 격자의 가장자리에 닿으면 바깥까지 메워지므로 넉넉히 넓혀서 메운다
    return np.where(inside, -nd.distance_transform_edt(inside, sampling=s) + s / 2, nd.distance_transform_edt(~inside, sampling=s) - s / 2)


def table(v, x): v = np.array(v, float); return np.interp(x, v[:, 0], v[:, 1])


def neck(D, x, y, z, edge):
    """목선의 자름: 0보다 크면 잘려 나가는 쪽. 앞은 U 모양, 뒤는 목덜미 밑을 얕게 지나고, 어깨 위에서 만난다. edge는 inner(살과의 경계) 또는 outer(띠와 붉은 천의 경계)"""
    a = np.abs(x); f, b = table(D["front"][edge], a), table(D["back"][edge], a); w = step((z - D["turn"][0]) / (D["turn"][1] - D["turn"][0])); return y - (b + (f - b) * w)


ARM = ("upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand", "thumb", "index", "middle", "ring", "pinky")
YUP = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)


def turns(A, B):
    """바탕 메시의 두 자세(A, B)에서 점마다 살이 도는 정도(3x3)"""
    _, k = cKDTree(A).query(A, k=20, workers=4); a, b = A[k] - A[k].mean(1, keepdims=True), B[k] - B[k].mean(1, keepdims=True); U, _, Vt = np.linalg.svd(np.einsum("nki,nkj->nij", a, b)); S = np.ones((len(A), 3)); S[:, 2] = np.sign(np.linalg.det(U @ Vt))
    return np.einsum("nji,nj,nkj->nik", Vt, S, U)


def to_t(cfg, A, B, pos, uv):
    """다 만든 몸(자세 B)을 바탕의 T 자세(A)로 옮긴다. 바탕의 어느 자리인지는 UV로 찾으므로, 겨드랑이처럼 다른 살이 가까이 있는 곳도 섞이지 않는다"""
    import common as C
    z = np.load(C.at(cfg["shape"]["template"])); q = z["group"] == 0; f, ft = z["f"][q], z["ft"][q]; tri = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]]); tt = np.concatenate([ft[:, [0, 1, 2]], ft[:, [0, 2, 3]]]); k = tri[:, 1] != tri[:, 2]; tri, tt = tri[k], tt[k]
    u = np.c_[z["uv"][:, 0], 1 - z["uv"][:, 1], np.zeros(len(z["uv"]))]; X, _, I, w = dense(u, np.tile([0, 0, 1.], (len(u), 1)), tt, .002)
    V = np.full(len(u), -1); V[tt.ravel()] = tri.ravel(); I = V[I]; R = turns(A, B); d, i = cKDTree(X[:, :2]).query(uv, workers=4); I, w = I[i], w[i]; mix = np.einsum("nk,nkij->nij", w, R[I]); U, _, Vt = np.linalg.svd(mix); M = U @ Vt
    return np.einsum("nk,nkc->nc", w, A[I]) + np.einsum("nji,nj->ni", M, pos - np.einsum("nk,nkc->nc", w, B[I])), M


class Move:
    """같은 메시의 두 자세(A, B)를 보고, 살에 가까운 점을 A에서 B로 옮긴다"""
    def __init__(self, A, B, T, R, gap=.008):
        X, _, I, w = dense(A, normals(A, T), T, gap); self.X = X; self.Y = np.einsum("nk,nkc->nc", w, B[I]); self.R = np.einsum("nk,nkij->nij", w, R[I]); self.tree = cKDTree(X)

    def __call__(self, Q, soft, k=60):
        d, i = self.tree.query(Q, k=k, workers=4); s = soft + .5 * d[:, :1]; w = np.exp(-.5 * ((d - d[:, :1]) / s) ** 2); w /= w.sum(1, keepdims=True); U, _, Vt = np.linalg.svd(np.einsum("nk,nkij->nij", w, self.R[i])); R = U @ Vt
        return np.einsum("nij,nj->ni", R, Q - np.einsum("nk,nkc->nc", w, self.X[i])) + np.einsum("nk,nkc->nc", w, self.Y[i])


def surface(P, T, gap=.005):
    """몸의 겉면까지의 부호 있는 거리(바깥이 +)와 법선, 가장 가까운 자리까지의 거리를 주는 함수"""
    X, N, _, _ = dense(P, normals(P, T), T, gap); tree = cKDTree(X)
    def f(Q): r, i = tree.query(Q, workers=4); return ((Q - X[i]) * N[i]).sum(1), N[i], r
    return f


def hang(F, g, lo, hi, share):
    """가슴 밑의 천: 앞면의 줄(x)마다 허리띠(lo)에서 가슴 위(hi)까지 볼록한 껍질로 이어, 천이 가슴 밑으로 말려 들어가지 않고 곧게 늘어지게 한다. share는 껍질까지 나가는 몫"""
    nx, ny, nz = F.shape; z = g.ax[2]; ys = np.nonzero((g.ax[1] >= lo) & (g.ax[1] <= hi))[0]; inside = F < 0; front = np.where(inside.any(2), z[nz - 1 - inside[:, :, ::-1].argmax(2)], np.nan); push = np.zeros((nx, ny))
    for i in range(nx):
        f = front[i, ys]
        if np.isnan(f).any(): continue
        h = []
        for k in range(len(ys)):
            while len(h) > 1 and (f[h[-1]] - f[h[-2]]) * (k - h[-2]) <= (f[k] - f[h[-2]]) * (h[-1] - h[-2]): h.pop()
            h.append(k)
        push[i, ys] = (np.interp(np.arange(len(ys)), h, f[h]) - f) * share
    push = nd.gaussian_filter(push, 2); far = np.where(np.isnan(front), -9, front + push); return np.where((push > 1e-4)[:, :, None] & (z[None, None] > .05), np.minimum(F, z[None, None] - far[:, :, None]), F)


def upper(D, P, T, joints, shell):
    """T 자세의 몸 P 위에 윗옷과 두 소매를 한 장으로 짓는다. 나오는 것: 점, 삼각형, 점마다의 부위(0 붉은 천, 1 목선의 띠, 2 소맷단의 띠)와 소매를 따라간 정도(어깨 0, 팔꿈치 1, 몸통은 -1)"""
    from skimage.measure import marching_cubes
    s = D["grid"]; S = D["sleeve"]; P = P.copy(); keep = (np.abs(P[T][:, :, 0]).min(1) < .42) & (P[T][:, :, 1].max(1) > D["waist"] - .1) & (P[T][:, :, 1].min(1) < 1.5); X, Y, _, _ = dense(P, normals(P, T), T[keep], .004)
    g = Grid((-.38, D["waist"] - .03, -.18), (.38, 1.47, .24), s); Q = g.points(); d, i = cKDTree(X).query(Q, workers=4); ins = ((Q - X[i]) * Y[i]).sum(1) < 0; sh = tuple(g.n); x, y, z = Q.T; ins &= shell(Q)[0] < D["shell"]; lab, n = nd.label(ins.reshape(sh)); ins = (lab == np.bincount(lab.ravel())[1:].argmax() + 1).reshape(-1)      # 다 만든 몸은 목에서 열려 있어서, 닫힌 바탕 몸에서 멀리 벗어난 자리는 안쪽으로 보지 않는다
    whole = closed_distance(ins.reshape(sh), s, S["close"]).reshape(-1); trunk = closed_distance((ins & (np.abs(x) < D["trunk"])).reshape(sh), s, D["close"]).reshape(-1); k = step((y - D["bridge"][0]) / (D["bridge"][1] - D["bridge"][0])); trunk = trunk * (1 - k) + np.maximum(whole, trunk) * k; trunk = nd.gaussian_filter(trunk.reshape(sh), D["soft_trunk"] / s).reshape(-1)      # 큰 공은 목과 어깨 사이까지 메우므로 가슴 위에서는 쓰지 않는다
    E = D["ease"]; r = np.hypot(x, z - .02) + 1e-9; cx, cz = np.abs(x) / r, (z - .02) / r; es, ef, eb = (table(E[k], y) for k in ("side", "front", "back")); body = es * cx ** 2 + np.where(cz > 0, ef, eb) * cz ** 2
    along = np.full(len(Q), -1.0); L = 1.0
    for sd, sg in (("L", 1), ("R", -1)):
        p0, p1 = joints[sd]; ax = p1 - p0; L = np.linalg.norm(ax); ax /= L; t = ((Q - p0) @ ax) / L; m = x * sg > .02; f = (Q - p0) - (t * L)[:, None] * ax; f /= np.maximum(np.linalg.norm(f, axis=1), 1e-9)[:, None]; e = table(S["ease"], t) + table(S["under"], t) * np.clip(-f[:, 1], 0, 1) ** 1.5
        w = step((t - S["blend"][0]) / (S["blend"][1] - S["blend"][0])); body = np.where(m, body * (1 - w) + e * w, body); along = np.where(m, t, along)
    F = (np.minimum(np.where(along < S["blend"][1], trunk, 1.0), whole) - body).reshape(sh); F = nd.gaussian_filter(hang(F, g, D["waist"], *D["hang"]), D["soft"] / s).reshape(-1); reach = D["neck"]["front"]["inner"][-1][0] + .03
    o = D["neck"].get("open", 1); cut = np.maximum(np.maximum(np.where(np.abs(x) < reach, neck(D["neck"], x / o, y, z, "inner") - (1 - o) * .05, -1), D["waist"] - y), (along - S["end"]) * L - (.012 if o < 1 else 0))      # 목선은 팔을 내린 자세에서 다시 자르므로, 여기서는 작게만 연다
    V, Tn, _, _ = marching_cubes(np.maximum(F, cut).reshape(sh), 0, spacing=(s,) * 3); V = V + g.lo; Tn = Tn[:, ::-1]; at = lambda f, V: nd.map_coordinates(f.reshape(sh), ((V - g.lo) / s).T, order=1); c = V[Tn].mean(1); Tn = Tn[at(cut, c) < at(F, c) + s * .15]
    use, inv = np.unique(Tn, return_inverse=True); V, Tn = V[use], inv.reshape(-1, 3); G = np.stack([at(q.reshape(-1), V) for q in np.gradient(F.reshape(sh), s)], 1); fn = np.cross(V[Tn[:, 1]] - V[Tn[:, 0]], V[Tn[:, 2]] - V[Tn[:, 0]])
    if (np.einsum("ij,ij->i", fn, G[Tn].mean(1)) > 0).mean() < .5: Tn = Tn[:, ::-1]
    al = at(along, V); part = np.where((al - S["end"]) * L + S["band"] > 0, 2, 0); part[(neck(D["neck"], *V.T, "outer") > 0) & (np.abs(V[:, 0]) < D["neck"]["front"]["outer"][-1][0] + .02)] = 1; edge = np.maximum((al - S["end"]) * L + S["band"], np.where(np.abs(V[:, 0]) < D["neck"]["front"]["outer"][-1][0] + .02, neck(D["neck"], *V.T, "outer"), -1)); return V, Tn, part, al, edge


def clip(T, f, *attr):
    """점마다의 값 f가 0보다 큰 쪽을 선을 따라 잘라 낸다. 나오는 것: 삼각형과, 새 점까지 넣은 attr들. 쓰지 않는 점은 뺀다"""
    f = np.where(np.abs(f) < 1e-7, -1e-7, f); out = f > 0; n = out[T].sum(1); keep = T[n == 0]; new = {}; A, B, W = [], [], []; tris = []
    def cross(i, j):
        k = (min(i, j), max(i, j))
        if k not in new: new[k] = len(f) + len(A); A.append(k[0]); B.append(k[1]); W.append(f[k[0]] / (f[k[0]] - f[k[1]]))
        return new[k]
    for t in T[(n > 0) & (n < 3)]:
        while out[t[0]] == out[t[1]] or out[t[0]] == out[t[2]]: t = np.roll(t, -1)            # 혼자 다른 쪽에 있는 점을 앞으로
        a, b, c = t; p, q = cross(a, b), cross(a, c); tris += [[p, b, c], [p, c, q]] if out[a] else [[a, p, q]]
    T = np.concatenate([keep, np.array(tris, int).reshape(-1, 3)]); A, B, W = np.array(A, int), np.array(B, int), np.array(W); use, inv = np.unique(T, return_inverse=True); r = []
    for a in attr: w = W.reshape((-1,) + (1,) * (a.ndim - 1)); r.append(np.concatenate([a, a[A] * (1 - w) + a[B] * w])[use] if len(A) else a[use])
    return inv.reshape(-1, 3), r


def relax(V, T, k, times, w=None):
    """이웃의 평균으로 다듬는다(w: 점마다의 몫)"""
    import scipy.sparse as sp
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); M = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(V),) * 2).tocsr(); M = ((M + M.T) > 0).astype(float); M = sp.diags(1 / np.maximum(np.asarray(M.sum(1)).ravel(), 1)) @ M; w = np.full(len(V), k) if w is None else w * k
    for _ in range(times): V = V + (M @ V - V) * w[:, None]
    return V


def hem_even(V, T, times):
    """열린 가장자리(목선, 소매 끝)의 점을 가장자리를 따라 이웃과 고르게 해서 잔톱니를 없앤다"""
    import scipy.sparse as sp
    e, k = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0, return_counts=True); e = e[k == 1]; M = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(V),) * 2).tocsr(); M = ((M + M.T) > 0).astype(float); n = np.asarray(M.sum(1)).ravel(); on = (n == 2)[:, None]; M = sp.diags(1 / np.maximum(n, 1)) @ M
    for r in range(times): V = np.where(on, V + .5 * (M @ V - V), V); V = np.where(on, V - .52 * (M @ V - V), V)
    return V


def nd_smooth(T, f, times):
    """점마다의 값을 이웃과 고르게 한다"""
    return relax(f[:, None], T, .5, times)[:, 0]


def ring(V, c, n, lo, hi, wide=.06):
    """높이 lo~hi의 천을 둘레의 n방향으로 나눠 가장 바깥의 반지름을 잰다"""
    th = np.arange(n) * 2 * np.pi / n; q = V[(V[:, 1] > lo) & (V[:, 1] < hi)][:, [0, 2]] - np.array([0, c]); a = np.arctan2(q[:, 0], q[:, 1]) % (2 * np.pi); r = np.linalg.norm(q, axis=1)
    return nd.gaussian_filter1d(np.array([r[np.abs((a - t + np.pi) % (2 * np.pi) - np.pi) < wide].max() for t in th]), 2, mode="wrap")


def press(D, X):
    """팔에 눌리는 치마: 서 있을 때 팔이 지나는 자리 X보다 치마가 바깥에 있으면 그만큼 안으로 들인다. 둘레와 높이로 넓게 펴서, 눌린 자국이 아니라 천이 밀려난 모양이 되게 한다"""
    K = D["skirt"]["press"]
    def f(th, y, rr):
        m, n = rr.shape; u = np.stack([np.sin(th), np.cos(th)], -1); lim = np.full((m, n), 9.0); c0 = np.array([0, D["skirt"]["center"]])
        for i in range(m):
            q = X[np.abs(X[:, 1] - y[i]) < .012]
            if not len(q): continue
            r = q[:, [0, 2]] - c0; al = r @ u[i].T; off = np.abs(r[:, :1] * u[i][:, 1] - r[:, 1:] * u[i][:, 0]); lim[i] = np.where((al > 0) & (off < .008), al, 9.0).min(0) - K["gap"]
        over = np.maximum(rr - lim, 0); soft = nd.gaussian_filter(nd.maximum_filter(over, (3, 5), mode=("nearest", "wrap")), K["spread"], mode=("nearest", "wrap")); hit = over > 1e-4; soft = soft * max(1.0, min(K["most"], (over[hit] / np.maximum(soft[hit], 1e-5)).max() if hit.any() else 1)); i, k = np.unravel_index(over.argmax(), over.shape)
        if hit.any(): print("팔에 눌린 깊이: 필요한 만큼 %.1f mm(높이 %.2f m, %d도), 들인 만큼 %.1f mm, 모자란 만큼 %.1f mm" % (over.max() * 1000, y[i], np.degrees(th[i, k]) % 360, soft.max() * 1000, (over - soft).max() * 1000))
        return rr - soft
    return f


def near(D, rr, TH, cup, Y, W, T, pa, pr, py):
    """허리띠 바로 밑의 치마. 고리가 성기면 치마가 한참 아래의 골반 폭까지 미리 벌어져 허리띠를 밖으로 민다. 그래서 첫 고리들을 버리고, 허리띠에 눌린 허리의 둘레에서 그 아래의 고리까지를 원본 그림에서 잰 곡선(open)으로 촘촘히 잇는다. 그 아래의 고리는 그대로다"""
    N = D["skirt"]["near"]; k = np.nonzero(Y < N["to"])[0][0]; low = D["belt"]["from"]; h = np.array(N["at"] + list(np.linspace(low, Y[k], N["rings"] + 1)[1:-1])); f = table(N["open"], np.clip((low - h) / (low - Y[k]), 0, 1))[:, None]; n = TH.shape[1]
    waist = ring(dense(W, W, T[(W[T][:, :, 1].min(1) < N["from"][1]) & (W[T][:, :, 1].max(1) > N["from"][0])], .002)[0], D["skirt"]["center"], 240, *N["from"], .02); r0 = np.interp(TH[0] % (2 * np.pi), np.arange(len(waist) + 1) * 2 * np.pi / len(waist), np.r_[waist, waist[0]]) + N["over"]; x = r0 * np.sin(TH[0]) * (1 - f) + rr[k] * np.sin(TH[k]) * f; z = r0 * np.cos(TH[0]) * (1 - f) + rr[k] * np.cos(TH[k]) * f; r, t = np.hypot(x, z), np.arctan2(x, z); need = np.zeros_like(r)
    for i, y in enumerate(h): q = np.abs(py - y) < .004; need[i] = np.where(np.abs((pa[q][None] - t[i][:, None] + np.pi) % (2 * np.pi) - np.pi) < .05, pr[q][None], 0).max(1) + N["clear"]
    grow = np.maximum(need - r, 0); print("허리띠 밑의 치마: 고리 %d줄을 %d줄로 바꿈, 몸 밖으로 민 거리 %.1f mm" % (k, len(h), grow.max() * 1000)); r = r + np.maximum(nd.gaussian_filter(grow, (.6, 2), mode=("nearest", "wrap")), grow)
    return np.r_[r, rr[k:]], np.r_[t, TH[k:]], np.r_[cup[k] * f, cup[k:]], np.r_[h, Y[k:]]


def skirt(D, lift, P, waist, arms, cloth):
    """치마. 줄은 높이의 고리, 칸은 둘레다. 칸은 주름의 자리(phase)를 따라 놓아서, 골이 늘 점의 줄에 놓인다. 세로로 이어 붙인 폭(골과 골 사이)이 원본의 무늬가 잘리는 자리다.
    나오는 것: 점, 삼각형, 부위(0 붉은 천, 3 밑단의 띠, 4 속 드레스), 점마다의 [CF에서 잰 둘레의 길이, 폭의 가운데에서 잰 길이, 밑단에서 잰 길이, 골의 깊이(0 마루 ~ 1 골)], 치마와 속 드레스의 [고리 수, 칸 수]"""
    K = D["skirt"]; F = K["fold"]; way = PchipInterpolator(np.radians([q[0] for q in F["valley"]]), np.pi * np.array([q[1] for q in F["valley"]], float)); last = F["valley"][-1][1]; fine = np.linspace(0, np.pi, 4001)
    ph = np.linspace(0, np.pi * last, int(last) * K["step"] + 1); half = np.interp(ph, way(fine), fine); t = np.concatenate([half, -half[1:-1][::-1]]); ph = np.concatenate([ph, -ph[1:-1][::-1]]); n = len(t); base = 0; V_, T_, C_, A_, size = [], [], [], [], []
    for lo, hi, m, kind, inset in ((K["hem"], D["waist"] + .02, K["rings"], 0, 0.0), (K["under"], K["hem"] + .06, K["under_rings"], 4, K["inset"])):
        ys = hi + (lo - hi) * np.linspace(0, 1, m) ** (1.0 if kind else K["bias"])
        rr, TH, cup = np.zeros((m, n)), np.zeros((m, n)), np.zeros((m, n))
        if kind == 0: k = np.abs(ys - (K["hem"] + K["band"])).argmin(); ys[k] = K["hem"] + K["band"]
        for i, y in enumerate(ys):
            a, e = table(K["side"], y), table(K["round"], y); b = np.where(np.abs(t) < np.pi / 2, table(K["front"], y), table(K["back"], y)); th = np.arctan2(a * np.sin(t), b * np.cos(t)); rad = 1 / ((np.abs(np.sin(th)) / a) ** e + (np.abs(np.cos(th)) / b) ** e) ** (1 / e)
            w = step((y - K["join"]) / (D["waist"] - K["join"])); rad = rad * (1 - w) + np.interp(th % (2 * np.pi), np.arange(len(waist) + 1) * 2 * np.pi / len(waist), np.r_[waist, waist[0]]) * w
            cup[i] = 1 - np.abs(np.cos(ph / 2)) ** F["sharp"]; rr[i] = rad - inset + table(F["crest"], y) - table(F["deep"], y) * (1 + F["vary"] * np.cos(2 * t + .6 * np.sign(t)) * np.cos(5 * t)) * cup[i]; TH[i] = th
        Y = lift(ys); c0 = np.array([0, K["center"]]); d = P[:, [0, 2]] - c0; pa = np.arctan2(d[:, 0], d[:, 1]); pr = np.linalg.norm(d, axis=1); need = np.zeros((m, n))
        for i in range(m):
            q = (P[:, 1] < Y[max(i - 1, 0)] + .006) & (P[:, 1] > Y[min(i + 1, m - 1)] - .006)      # 이웃한 두 고리 사이에서 몸이 가장 나온 만큼
            if q.any(): dd = np.abs((pa[q][None] - TH[i][:, None] + np.pi) % (2 * np.pi) - np.pi); need[i] = np.where(dd < .1, pr[q][None], 0).max(1) + K["clear"] - inset * .6
        grow = nd.gaussian_filter(np.maximum(need - rr, 0), (2, 6), mode=("nearest", "wrap")); hit = need > rr + 1e-5; grow = grow * np.clip((need - rr)[hit].max() / max(grow[hit].max(), 1e-6) if hit.any() else 0, 0, K["grow"]); print("치마를 몸 밖으로 민 거리: 가장 많이 %.1f mm" % (grow.max() * 1000)); rr = np.maximum(arms(TH, Y, rr + grow), .01)
        if kind == 0 and "near" in K: rr, TH, cup, Y = near(D, rr, TH, cup, Y, *cloth, pa, pr, P[:, 1]); m = len(Y)
        V = np.stack([rr * np.sin(TH), np.repeat(Y[:, None], n, 1), c0[1] + rr * np.cos(TH)], -1); along = np.linalg.norm(np.diff(np.concatenate([V, V[:, :1]], 1), axis=1), axis=2); s = np.concatenate([np.zeros((m, 1)), np.cumsum(along, 1)], 1); s = np.where(t >= 0, s[:, :n], s[:, :n] - s[:, n:]); wide = np.round((np.abs(ph) / np.pi) / 2).astype(int) * 2; mid = np.array([np.nonzero((np.abs(np.abs(ph) - w_ * np.pi) < 1e-6) & ((ph >= 0) == (g_ >= 0)))[0][0] if w_ not in (0, last) else (0 if w_ == 0 else np.nonzero(np.abs(ph - np.pi * last) < 1e-6)[0][0]) for w_, g_ in zip(wide, ph)])
        local = s - np.where((wide == last) & (ph < 0), s[:, mid] - s[:, :1] * 0 - 2 * s[:, mid], s[:, mid]); down = np.concatenate([np.cumsum(np.linalg.norm(np.diff(V, axis=0), axis=2)[::-1], 0)[::-1], np.zeros((1, n))]); V_.append(V.reshape(-1, 3)); A_.append(np.stack([s, local, down, cup], -1).reshape(-1, 4))
        i = np.arange(m - 1)[:, None] * n + np.arange(n)[None]; r = np.roll(np.arange(n), -1)[None] + np.arange(m - 1)[:, None] * n; T_.append(np.concatenate([np.stack([i, i + n, r], -1).reshape(-1, 3), np.stack([r, i + n, r + n], -1).reshape(-1, 3)]) + base); base += m * n; C_.append(np.repeat(np.where(ys < K["hem"] + K["band"] - 1e-6, 3, 0) if kind == 0 else np.full(m, 4), n)); size += [m, n]
    return np.concatenate(V_), np.concatenate(T_), np.concatenate(C_), np.concatenate(A_), size


def cinch(D, W, al):
    """허리띠가 윗옷을 조이는 만큼 옆폭을 들인다. 높이 to까지는 그대로 줄이고 그 위로 서서히 풀어서, 허리띠의 위 가장자리에 계단이 생기지 않게 한다"""
    N = D.get("cinch")
    if not N: return W
    W = W.copy(); W[:, 0] *= 1 - N["share"] * (1 - step((W[:, 1] - N["to"]) / N["fade"])) * (al < 0)
    return W


def belt(D, V, T):
    """허리띠: 윗옷과 치마의 둘레를 두께만큼 감싸는 고리. 높이마다 그 높이의 둘레를 재서, 치마가 퍼지기 시작하는 아래 가장자리도 천에 묻히지 않는다"""
    B = D["belt"]; n = 96; th = np.arange(n) * 2 * np.pi / n; c = D["skirt"]["center"]; X = dense(V, normals(V, T), T[(V[T][:, :, 1].min(1) < B["to"] + .03) & (V[T][:, :, 1].max(1) > B["from"] - .03)], B.get("dense", .004))[0]; ys = np.linspace(B["from"], B["to"], 5); R = np.stack([nd.gaussian_filter1d(ring(X, c, n, y - B.get("span", .006), y + B.get("span", .006), B.get("wide", .06)), 2, mode="wrap") for y in ys]); R = np.maximum(R, ring(X, c, n, ys[0] - .004, ys[-1] + .004, B.get("wide", .06)) - B.get("cone", .004))
    prof = [(ys[0], R[0], 0)] + [(y, r, B["thick"]) for y, r in zip(ys, R)] + [(ys[-1], R[-1], 0)]; P = np.concatenate([np.stack([(r + o) * np.sin(th), np.full(n, y), c + (r + o) * np.cos(th)], 1) for y, r, o in prof]); m = len(prof) - 1; i = np.arange(m)[:, None] * n + np.arange(n)[None]; k = np.roll(np.arange(n), -1)[None] + np.arange(m)[:, None] * n
    return P, np.concatenate([np.stack([i, k, i + n], -1).reshape(-1, 3), np.stack([k, k + n, i + n], -1).reshape(-1, 3)]), np.full(len(P), 5)


def arms_out(g, W, deg):
    """동작 W(장면, 마디, 4, 4)에서 두 팔을 바깥으로 벌린다. deg는 {뼈: 도}이고 위팔, 아래팔, 손의 차례로 겹친다. 퍼지는 치마 곁에서 손이 천에 묻히지 않게 하는 드레스의 자세다"""
    from scipy.spatial.transform import Rotation as R
    W = W.copy(); kids = {i: [] for i in range(len(g.nodes))}; [kids[p].append(c) for c, p in g.parent.items()]
    for side, sg, bone, turn in [(a, b, n, t) for a, b in (("L", 1), ("R", -1)) for n, t in deg.items()]:
        i = g.joints[g.jname.index(bone + "." + side)]; todo = [i]; group = []
        while todo: k = todo.pop(); group.append(k); todo += kids[k]
        M = R.from_euler("z", sg * turn, degrees=True).as_matrix(); c = W[:, i, :3, 3].copy()
        for k in group: W[:, k, :3, 3] = np.einsum("ij,fj->fi", M, W[:, k, :3, 3] - c) + c; W[:, k, :3, :3] = np.einsum("ij,fjk->fik", M, W[:, k, :3, :3])
    return W


def limb_uv(g):
    import head as HD
    for m in g.g["meshes"]:
        for p in m["primitives"]:
            if g.g["materials"][p["material"]]["name"] == "limb": return HD.accessor(g.g, g.b, p["attributes"]["TEXCOORD_0"]).astype(float)


def bodice(cfg, D, g, q, sh, dn, jt, arm):
    """윗옷: T 자세에서 짓고 팔을 내린 자세로 옮긴 뒤 목선을 자른다"""
    lm = sh["legs_map"]; Tt = sh["tris"]
    A, B = YUP(sh["v"]), YUP(dn["v"])
    PT, M = to_t(cfg, A, B, q["pos"], limb_uv(g)); _, one, inv = np.unique(np.round(q["pos"] * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); PT = relax(PT[one], inv[q["tri"]], .5, D["calm"])[inv]                                 # 다 만든 몸을 T 자세로
    V, T, C, al, edge = upper(D, PT, q["tri"], jt, surface(A, Tt, .008)); print("윗옷: 점 %d, 삼각형 %d" % (len(V), len(T))); W = Move(PT, q["pos"], q["tri"], M)(V, D["soft_move"])                                          # 옷을 묶는 자세로
    at = arm[q["tri"]]; skin = surface(q["pos"], q["tri"]); trunk = surface(q["pos"], q["tri"][~at.any(1)]); sleeve = al > D["sleeve"]["blend"][1]
    calm = 1 - step((al + .15) / .15); W = V + relax(W - V, T, .5, D["even"], calm); collar = step((V[:, 1] - 1.37) / .02) * (al < .2)      # 몸통에서는 옮긴 거리를 고르게 해서 가슴 밑에 꺾인 선이 생기지 않게 한다
    w = step((al - .0) / .15) * (1 - step((al - .35) / .2)) * .8 + .2
    for r in range(D["settle"]):
        W = relax(W, T, .5, 2, w); d, n, _ = skin(W); W = W + n * (np.maximum(D["gap"] - d, 0) - np.maximum(d - D["lie"], 0) * collar * .7)[:, None]; d, n, far = trunk(W); W = W + n * (np.maximum(D["gap"] * 2 - d, 0) * sleeve * (far < .03))[:, None]      # 몸통은 팔을 뗀 자리에서 열려 있으므로 가까운 곳만 민다
    calm = D["back_calm"]; w = step((calm["z"] - W[:, 2]) / .02) * step((W[:, 1] - calm["y"][0]) / .03) * (1 - step((W[:, 1] - calm["y"][1]) / .03)) * (al < .05); e, k = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0, return_counts=True); w[e[k == 1].ravel()] = 0; W = relax(W, T, .5, calm["times"], w)      # 날개뼈와 등골의 얕은 자국: 천은 그 위를 곧게 지나간다
    for r in range(3): d, n, _ = skin(W); W = W + nd_smooth(T, np.maximum(D["gap"] - d, 0) * (w > .01), 4)[:, None] * n
    if D["neck"].get("open", 1) < 1:
        L = np.linalg.norm(jt["L"][1] - jt["L"][0]); T, (V, W, al, lab, edge) = clip(T, np.where(al > .3, (al - D["sleeve"]["end"]) * L, -1), V, W, al, (C == 2).astype(float), edge); C = np.where(lab > .5, 2, 0)
        top = (al < .6) & (W[:, 1] > 1.25); N = D["neck"]; inner = np.where(top, neck(N, *W.T, "inner"), -1); T, (V, W, al, lab, cf) = clip(T, inner, V, W, al, (C == 2).astype(float), edge); C = np.where(lab > .5, 2, 0); top = (al < .6) & (W[:, 1] > 1.25); outer = np.where(top, neck(N, *W.T, "outer"), -1); C[outer > 0] = 1; edge = np.maximum((al - D["sleeve"]["end"]) * L + D["sleeve"]["band"], outer)
        near = np.where(top, np.clip(1 + np.where(top, neck(N, *W.T, "inner"), -1) / N["settle"][0], 0, 1), 0)      # 목선의 가장자리는 살에 얹힌다
        for r in range(8): d, n, _ = skin(W); W = W - n * (near * np.maximum(d - N["settle"][1], 0) * .5)[:, None]; W = relax(W, T, .4, 1, np.where(near > 0, .6, 0)); d, n, _ = skin(W); W = W + n * (np.maximum(N["settle"][1] * .6 - d, 0) * (near > 0))[:, None]
        W = hem_even(W, T, 25)
    return dict(v=W, t=T, part=C, t_pose=V, body_t=PT, edge=edge, al=al)


def main():
    """gown.py <설정> <작업 폴더> <몸 glb> <나갈 npz> [이미 지은 npz: 윗옷은 이것에서 가져오고 치마와 띠만 다시 짓는다]"""
    cfg = json.load(open(sys.argv[1])); work, glb, out = sys.argv[2:5]; D = cfg["gown"]; g = J.Glb(glb); q = next(p for p in g.prims if p["name"] == "limb"); sh = np.load(os.path.join(work, "shape.npz")); lm = sh["legs_map"]; dn = np.load(os.path.join(work, "down.npz"))
    arm = np.isin(q["j"][np.arange(len(q["w"])), q["w"].argmax(1)], [i for i, m in enumerate(g.jname) if m.split(".")[0] in ARM]); jt = {s: [YUP(sh["j.%s.%s" % (n, s)][None])[0] for n in ("shoulder", "elbow")] for s in "LR"}; at = arm[q["tri"]]
    if len(sys.argv) > 5: z = np.load(sys.argv[5]); nu = int(z["upper"]); U = {k: z[k][:nu] if k in ("v", "part") else z[k] for k in ("v", "part", "t_pose", "body_t", "edge", "al")}; U["t"] = z["t"][(z["t"] < nu).all(1)]
    else: U = bodice(cfg, D, g, q, sh, dn, jt, arm)
    W, T, C, al = U["v"], U["t"], U["part"], U["al"]; W = W if len(sys.argv) > 5 and "cinched" in z.files else cinch(D, W, al); clip_ = arms_out(g, g.sample("idle")[1][::10], D["arms"]); XA = np.concatenate([dense(P, normals(P, q["tri"]), q["tri"][at.all(1)], .006)[0] for P in g.skin(clip_, q)])      # 서 있는 동안 팔이 지나는 자리
    X = dense(q["pos"], normals(q["pos"], q["tri"]), q["tri"][~at.any(1)], .012)[0]; k = al[T].max(1) < .1; S = skirt(D, lambda y: np.interp(y, lm[0], lm[1]), X, ring(W[al < 0], D["skirt"]["center"], 240, D["waist"], D["waist"] + .012), press(D, XA), (W, T[k])); R = belt(D, np.concatenate([W, S[0]]), np.concatenate([T[k], S[1] + len(W)])); vs, ts, cs, b = [], [], [], 0
    for v, t, c in ((W, T, C), S[:3], R): vs.append(v); ts.append(t + b); cs.append(c); b += len(v)
    np.savez(out, v=np.concatenate(vs), t=np.concatenate(ts), part=np.concatenate(cs), upper=len(W), skirt=len(S[0]), t_pose=U["t_pose"], body_t=U["body_t"], edge=U["edge"], al=al, sew=S[3], grid=S[4], cinched=True); print("드레스: 점 %d, 삼각형 %d (윗옷 %d, 치마 %d, 띠 %d)" % (b, len(np.concatenate(ts)), len(T), len(S[1]), len(R[1])))


if __name__ == "__main__": main()
