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
    cut = np.maximum(np.maximum(np.where(np.abs(x) < reach, neck(D["neck"], x, y, z, "inner"), -1), D["waist"] - y), (along - S["end"]) * L)
    V, Tn, _, _ = marching_cubes(np.maximum(F, cut).reshape(sh), 0, spacing=(s,) * 3); V = V + g.lo; Tn = Tn[:, ::-1]; at = lambda f, V: nd.map_coordinates(f.reshape(sh), ((V - g.lo) / s).T, order=1); c = V[Tn].mean(1); Tn = Tn[at(cut, c) < at(F, c) + s * .15]
    use, inv = np.unique(Tn, return_inverse=True); V, Tn = V[use], inv.reshape(-1, 3); G = np.stack([at(q.reshape(-1), V) for q in np.gradient(F.reshape(sh), s)], 1); fn = np.cross(V[Tn[:, 1]] - V[Tn[:, 0]], V[Tn[:, 2]] - V[Tn[:, 0]])
    if (np.einsum("ij,ij->i", fn, G[Tn].mean(1)) > 0).mean() < .5: Tn = Tn[:, ::-1]
    al = at(along, V); part = np.where((al - S["end"]) * L + S["band"] > 0, 2, 0); part[(neck(D["neck"], *V.T, "outer") > 0) & (np.abs(V[:, 0]) < D["neck"]["front"]["outer"][-1][0] + .02)] = 1; edge = np.maximum((al - S["end"]) * L + S["band"], np.where(np.abs(V[:, 0]) < D["neck"]["front"]["outer"][-1][0] + .02, neck(D["neck"], *V.T, "outer"), -1)); return V, Tn, part, al, edge


def relax(V, T, k, times, w=None):
    """이웃의 평균으로 다듬는다(w: 점마다의 몫)"""
    import scipy.sparse as sp
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); M = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(V),) * 2).tocsr(); M = ((M + M.T) > 0).astype(float); M = sp.diags(1 / np.maximum(np.asarray(M.sum(1)).ravel(), 1)) @ M; w = np.full(len(V), k) if w is None else w * k
    for _ in range(times): V = V + (M @ V - V) * w[:, None]
    return V


def ring(V, c, n, lo, hi):
    """높이 lo~hi의 천을 둘레의 n방향으로 나눠 가장 바깥의 반지름을 잰다"""
    th = np.arange(n) * 2 * np.pi / n; q = V[(V[:, 1] > lo) & (V[:, 1] < hi)][:, [0, 2]] - np.array([0, c]); a = np.arctan2(q[:, 0], q[:, 1]) % (2 * np.pi); r = np.linalg.norm(q, axis=1)
    return nd.gaussian_filter1d(np.array([r[np.abs((a - t + np.pi) % (2 * np.pi) - np.pi) < .06].max() for t in th]), 2, mode="wrap")


def skirt(D, lift, P, waist):
    """치마의 고리들. 나오는 것: 점(고리 × 둘레), 삼각형, 부위(0 붉은 천, 3 밑단의 띠, 4 속 드레스)"""
    K = D["skirt"]; n = K["around"]; th = np.arange(n) * 2 * np.pi / n; out = []; tris = []; part = []; base = 0
    for lo, hi, m, kind, inset in ((K["hem"], D["waist"] + .02, K["rings"], 0, 0.0), (K["under"], K["hem"] + .06, 8, 4, K["inset"])):
        ys = np.linspace(hi, lo, m); V = []
        for y in ys:
            a, f, b = table(K["side"], y), table(K["front"], y), table(K["back"], y); u = step((D["waist"] - y) / (D["waist"] - K["hem"])); c = np.cos(th); s = np.sin(th); e = table(K["round"], y)
            rad = 1 / ((np.abs(s) / a) ** e + (np.abs(c) / np.where(c > 0, f, b)) ** e) ** (1 / e); fold = np.zeros(n)
            for k, amp, ph in K["folds"]: fold += amp * np.cos(k * th + ph)
            w = step((y - K["join"]) / (D["waist"] - K["join"])); rad = rad * (1 - w) + waist * w; rad = rad - inset + fold * u ** K["fold_grow"]; V.append(np.stack([rad * s, np.full(n, y), K["center"] + rad * c], 1))
        V = np.array(V); V[..., 1] = lift(V[..., 1]); c0 = np.array([0, K["center"]]); d = P[:, [0, 2]] - c0; pa = np.arctan2(d[:, 0], d[:, 1]) % (2 * np.pi); pr = np.linalg.norm(d, axis=1)
        need = np.zeros((m, n))
        for i in range(m):
            q = np.abs(P[:, 1] - V[i, 0, 1]) < .009
            if q.any(): dd = np.abs((pa[q][None] - th[:, None] + np.pi) % (2 * np.pi) - np.pi); need[i] = np.where(dd < .1, pr[q][None], 0).max(1) + K["clear"] - inset * .6
        w = V[:, :, [0, 2]] - c0; rr = np.linalg.norm(w, axis=2); grow = nd.gaussian_filter(np.maximum(need - rr, 0), (2, 9), mode=("nearest", "wrap")); grow = grow * np.clip(((need - rr) / np.maximum(grow, 1e-6)).max() if (need > rr).any() else 0, 0, K["grow"]); k = np.maximum(rr + np.maximum(grow, 0), .01) / rr; V[:, :, 0] = V[:, :, 0] * k; V[:, :, 2] = c0[1] + (V[:, :, 2] - c0[1]) * k; print("치마를 몸 밖으로 민 거리: 가장 많이 %.1f mm" % (max((need - rr).max(), 0) * 1000), "높이 %.2f m, 각도 %.0f도" % (V[np.unravel_index((need - rr).argmax(), rr.shape)[0], 0, 1], np.degrees(th[np.unravel_index((need - rr).argmax(), rr.shape)[1]])))
        out.append(V.reshape(-1, 3)); i = np.arange(m - 1)[:, None] * n + np.arange(n)[None]; r = np.roll(np.arange(n), -1)[None] + np.arange(m - 1)[:, None] * n
        tris.append(np.concatenate([np.stack([i, i + n, r], -1).reshape(-1, 3), np.stack([r, i + n, r + n], -1).reshape(-1, 3)]) + base); base += m * n; part.append(np.repeat(np.where(ys < K["hem"] + K["band"], 3, 0) if kind == 0 else np.full(m, 4), n))
    return np.concatenate(out), np.concatenate(tris), np.concatenate(part)


def belt(D, V):
    """허리띠: 윗옷과 치마의 둘레를 두께만큼 감싸는 고리"""
    B = D["belt"]; n = 96; th = np.arange(n) * 2 * np.pi / n; c = np.array([0, D["skirt"]["center"]])
    R = ring(V, c[1], n, B["from"] - .004, B["to"] + .004); prof = [(B["from"], 0), (B["from"], B["thick"]), (B["to"], B["thick"]), (B["to"], 0)]
    P = np.concatenate([np.stack([(R + o) * np.sin(th), np.full(n, y), c[1] + (R + o) * np.cos(th)], 1) for y, o in prof]); i = np.arange(3)[:, None] * n + np.arange(n)[None]; k = np.roll(np.arange(n), -1)[None] + np.arange(3)[:, None] * n
    return P, np.concatenate([np.stack([i, k, i + n], -1).reshape(-1, 3), np.stack([k, k + n, i + n], -1).reshape(-1, 3)]), np.full(len(P), 5)


def limb_uv(g):
    import head as HD
    for m in g.g["meshes"]:
        for p in m["primitives"]:
            if g.g["materials"][p["material"]]["name"] == "limb": return HD.accessor(g.g, g.b, p["attributes"]["TEXCOORD_0"]).astype(float)


def main():
    cfg = json.load(open(sys.argv[1])); work, glb, out = sys.argv[2:5]; D = cfg["gown"]; g = J.Glb(glb); q = next(p for p in g.prims if p["name"] == "limb"); sh = np.load(os.path.join(work, "shape.npz")); lm = sh["legs_map"]; dn = np.load(os.path.join(work, "down.npz")); Tt = sh["tris"]
    A, B = YUP(sh["v"]), YUP(dn["v"]); arm = np.isin(q["j"][np.arange(len(q["w"])), q["w"].argmax(1)], [i for i, m in enumerate(g.jname) if m.split(".")[0] in ARM]); jt = {s: [YUP(sh["j.%s.%s" % (n, s)][None])[0] for n in ("shoulder", "elbow")] for s in "LR"}
    PT, M = to_t(cfg, A, B, q["pos"], limb_uv(g)); _, one, inv = np.unique(np.round(q["pos"] * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); PT = relax(PT[one], inv[q["tri"]], .5, D["calm"])[inv]                                 # 다 만든 몸을 T 자세로
    V, T, C, al, edge = upper(D, PT, q["tri"], jt, surface(A, Tt, .008)); print("윗옷: 점 %d, 삼각형 %d" % (len(V), len(T))); W = Move(PT, q["pos"], q["tri"], M)(V, D["soft_move"])                                          # 옷을 묶는 자세로
    at = arm[q["tri"]]; skin = surface(q["pos"], q["tri"]); trunk = surface(q["pos"], q["tri"][~at.any(1)]); sleeve = al > D["sleeve"]["blend"][1]
    calm = 1 - step((al + .15) / .15); W = V + relax(W - V, T, .5, D["even"], calm); collar = step((V[:, 1] - 1.37) / .02) * (al < .2)      # 몸통에서는 옮긴 거리를 고르게 해서 가슴 밑에 꺾인 선이 생기지 않게 한다
    w = step((al - .0) / .15) * (1 - step((al - .35) / .2)) * .8 + .2
    for r in range(D["settle"]):
        W = relax(W, T, .5, 2, w); d, n, _ = skin(W); W = W + n * (np.maximum(D["gap"] - d, 0) - np.maximum(d - D["lie"], 0) * collar * .7)[:, None]; d, n, far = trunk(W); W = W + n * (np.maximum(D["gap"] * 2 - d, 0) * sleeve * (far < .03))[:, None]      # 몸통은 팔을 뗀 자리에서 열려 있으므로 가까운 곳만 민다
    X = dense(q["pos"], normals(q["pos"], q["tri"]), q["tri"][~at.any(1)], .012)[0]; S = skirt(D, lambda y: np.interp(y, lm[0], lm[1]), X, ring(W[al < 0], D["skirt"]["center"], D["skirt"]["around"], D["waist"], D["waist"] + .012)); R = belt(D, np.concatenate([W[al < 0], S[0]])); vs, ts, cs, b = [], [], [], 0
    for v, t, c in ((W, T, C), S, R): vs.append(v); ts.append(t + b); cs.append(c); b += len(v)
    np.savez(out, v=np.concatenate(vs), t=np.concatenate(ts), part=np.concatenate(cs), upper=len(W), skirt=len(S[0]), t_pose=V, body_t=PT, edge=edge); print("드레스: 점 %d, 삼각형 %d (윗옷 %d, 치마 %d, 띠 %d)" % (b, len(np.concatenate(ts)), len(T), len(S[1]), len(R[1])))


if __name__ == "__main__": main()
