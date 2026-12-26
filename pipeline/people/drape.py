#!/usr/bin/env python3
"""치마와 흘러내린 머리를 천처럼 풀어서 뼈의 움직임으로 옮긴다.

실행: python3 pipeline/people/drape.py <설정.json> <출력 폴더>

bones.npz(몸의 동작)와 rig.npz(쉬는 자세의 모델)를 읽어서 skin.npz(치마와 머리의 뼈를 더한 모델)와 motion.npz(뼈마다의
변환)를 만든다. 차례는 다음과 같다. (Claude가 정한 결정)
1. 치마와 머리를 성긴 그물로 보고, 중력과 천의 길이, 다리와 등에 닿는 것을 프레임마다 푼다(position based dynamics).
2. 풀린 그물을 가장 가깝게 따라가는 뼈의 자리와 방향을 구한다. 치마의 뼈는 골반의, 머리의 뼈는 머리뼈의 자식이고 서로 이어지지 않는다.
3. 게임과 같은 방법으로 메시를 굽혀서, 다리가 치마를 뚫는 깊이를 잰다.
"""
import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conf  # noqa: E402
import raster as R  # noqa: E402

G = np.array([0, 0, -9.81])
smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))
lerp = lambda a, b, t: a + (b - a) * t


def lbs(v, j, w, D):
    p = np.einsum("nkij,nj->nki", D[j][..., :3, :3], v) + D[j][..., :3, 3]
    return (p * w[..., None]).sum(1)


class Net:
    """R x C의 그물. ring이면 열이 한 바퀴 이어진다."""
    def __init__(self, X0, ring, c):
        self.X0, self.ring, self.c = X0, ring, c
        n, m = X0.shape[:2]; I = np.arange(n * m).reshape(n, m)
        E = []
        def add(a, b, lo, hi, k):
            L = np.linalg.norm(X0.reshape(-1, 3)[a.ravel()] - X0.reshape(-1, 3)[b.ravel()], axis=1)
            E.append((a.ravel(), b.ravel(), L * lo, L * hi, k))
        for s in (0, 1):                                     # 세로: 늘지도 줄지도 않는다
            add(I[s:-1:2], I[s + 1::2], 1.0, 1.0, 1.0)
        J = np.roll(I, -1, 1)
        for s in (0, 1):                                     # 가로: 접힌 천이 펴지는 만큼까지 늘고, 주름지며 준다
            a, b = (I[:, s::2], J[:, s::2]) if ring else (I[:, s:-1:2], I[:, s + 1::2])
            add(a, b, c["squeeze"], c["open"], 1.0)
        a, b, a2, b2 = (I[:-1], J[1:], J[:-1], I[1:]) if ring else (I[:-1, :-1], I[1:, 1:], I[:-1, 1:], I[1:, :-1])
        for p, q in ((a, b), (a2, b2)):
            for s in (0, 1):
                add(p[s::2], q[s::2], 0.85, 1.15, 0.5)
        self.E = E

    def project(self, X, free):
        for a, b, lo, hi, k in self.E:
            d = X[b] - X[a]; L = np.linalg.norm(d, axis=1) + 1e-9
            e = np.where(L > hi, L - hi, np.where(L < lo, L - lo, 0)) * k
            wa, wb = free[a], free[b]
            s = (e / (np.maximum(wa + wb, 1e-9) * L))[:, None] * d
            np.add.at(X, a, s * wa[:, None]); np.add.at(X, b, -s * wb[:, None])


def solve(net, pin, shape, obst, wind, fps, k, margin, warm, sub=5, it=10):
    """pin(f): 고정한 줄의 자리, shape(f): 돌아가려는 모양, obst(f): 닿는 면의 정점과 법선. warm: 적기 전에 돌려서 가라앉히는 프레임."""
    c = net.c; F = len(pin); n, m = net.X0.shape[:2]
    free = np.repeat((np.arange(n) >= c["pinned"]).astype(float), m)
    X = shape[0].reshape(-1, 3).copy(); Xp = X.copy(); dt = 1 / (fps * sub); out = np.zeros((F, n * m, 3))
    kk = np.repeat(k, m)[:, None]; seq = []
    for r in range(-warm, F):
        for f in (r % F,):
            f1 = (f + 1) % F
            for s in range(sub):
                t = (s + 1) / sub
                P, S = lerp(pin[f], pin[f1], t), lerp(shape[f], shape[f1], t).reshape(-1, 3)
                V = (X - Xp) / dt * c["damp"] ** (1 / sub); V += (wind - V) * c["air"] * dt
                Y = X + V * dt + (G + (S - X) * kk) * dt * dt
                Xp = X.copy(); X = Y; h = P.reshape(-1, 3); X[:len(h)] = h
                vb, nb = lerp(obst[0][f], obst[0][f1], t), lerp(obst[1][f], obst[1][f1], t)
                tree = cKDTree(vb)
                for q in range(it):
                    net.project(X, free)
                    if q % 3 == 2 or q == it - 1:
                        d, i = tree.query(X, 3, distance_upper_bound=0.16)
                        ok = np.isfinite(d); i2 = np.where(ok, i, 0); w = np.where(ok, 1 / (d + 0.004), 0)
                        ws = w.sum(1); nn = (nb[i2] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
                        dd = (((X[:, None] - vb[i2]) * nn[:, None]).sum(2) * w).sum(1) / np.maximum(ws, 1e-9)
                        push = np.where((ws > 0) & (free > 0), np.clip(margin - dd, 0, 0.05), 0)
                        X += nn * push[:, None]
                        hit = push > 0
                        Xp[hit] += (X[hit] - Xp[hit]) * c["friction"]
            seq.append(X.copy())
    S = np.array(seq[-F:])
    before = seq[-F - 1]                                     # 한 바퀴 앞의 마지막 프레임
    print("   한 바퀴 앞과의 차이 %.1f mm" % (1000 * np.linalg.norm(S[-1] - before, axis=1).max()))
    n1 = min(F, 45); S[-n1:] -= (S[-1] - before)[None] * smooth(np.linspace(0, 1, n1))[:, None, None]    # 처음과 끝을 잇는다
    # 풀이가 낸 프레임은 f1의 자리다
    return np.roll(S, 1, 0).reshape(F, n, m, 3)


# ---------------------------------------------------------------- 뼈로 옮기기
def hats(u, n, ring):
    """u: 0~n의 자리. 이웃한 두 뼈의 번호와 몫."""
    if ring:
        i = np.floor(u).astype(int); t = u - i
        return i % n, (i + 1) % n, 1 - t, t
    u = np.clip(u, 0, n - 1); i = np.minimum(u.astype(int), n - 2); t = u - i
    return i, i + 1, 1 - t, t


class Cage:
    """열 nc, 높이 lv의 뼈들. top보다 위는 원래의 가중치를 쓴다."""
    def __init__(self, lv, nc, ring, top, first):
        self.lv, self.nc, self.ring, self.top, self.first = np.array(lv), nc, ring, top, first

    def weights(self, u, z, j0, w0):
        """u: 열의 자리. j0, w0: 원래의 가중치. 돌려주는 값: 넷까지의 뼈와 몫."""
        L = np.r_[self.top, self.lv]; q = np.interp(-z, -L, np.arange(len(L)))
        a, b, wa, wb = hats(u, self.nc, self.ring); n = len(z)
        W = np.zeros((n, self.first + self.nc * len(self.lv)))
        i = np.minimum(q.astype(int), len(L) - 2); t = q - i
        for lev, s in ((i, 1 - t), (i + 1, t)):
            g = lev == 0
            for c in range(j0.shape[1]):
                np.add.at(W, (np.flatnonzero(g), j0[g, c]), (s * w0[:, c])[g])
            h = ~g
            for cc, ww in ((a, wa), (b, wb)):
                np.add.at(W, (np.flatnonzero(h), self.first + (lev[h] - 1) * self.nc + cc[h]), (s * ww)[h])
        return W

    def centers(self, X0, u, z):
        C = np.zeros((self.nc * len(self.lv), 3))
        for l, zz in enumerate(self.lv):
            for c in range(self.nc):
                du = np.abs((u - c + self.nc / 2) % self.nc - self.nc / 2) if self.ring else np.abs(u - c)
                w = np.exp(-(du / 0.3) ** 2 - ((z - zz) / 0.03) ** 2); C[l * self.nc + c] = (X0 * w[:, None]).sum(0) / w.sum()
        return C


def rigid(p, q, w):
    """w로 잰 p -> q의 강체 변환(프레임마다). p (n,3), q (F,n,3), w (n)."""
    s = w.sum(); pc = (p * w[:, None]).sum(0) / s; qc = (q * w[None, :, None]).sum(1) / s
    H = np.einsum("n,ni,fnj->fij", w, p - pc, q - qc[:, None])
    U, _, Vt = np.linalg.svd(H); d = np.sign(np.linalg.det(np.einsum("fji,fkj->fik", Vt, U)))
    Vt = Vt.copy(); Vt[:, 2] *= d[:, None]
    Rm = np.einsum("fji,fkj->fik", Vt, U)
    return Rm, qc - np.einsum("fij,j->fi", Rm, pc)


def fit_bones(X0, X, W, first, D, it=12):
    """W: (n, 모든 뼈). first부터의 뼈의 변환을 구해서 D(F, 뼈, 4, 4)에 채운다."""
    F = len(X); P = np.c_[X0, np.ones(len(X0))]
    fixed = np.einsum("nb,fbij,nj->fni", W[:, :first], D[:, :first], P)[..., :3]
    use = [b for b in range(first, W.shape[1])]
    T = {}
    for b in use:
        T[b] = rigid(X0, X, W[:, b] ** 2 + 1e-9)
    part = lambda b: W[:, b][None, :, None] * (np.einsum("fij,nj->fni", T[b][0], X0) + T[b][1][:, None])
    cur = fixed + sum(part(b) for b in use)
    for _ in range(it):
        for b in use:
            s = W[:, b] > 1e-4; cur -= part(b); w = W[s, b]
            q = (X - cur)[:, s] / w[None, :, None]
            T[b] = rigid(X0[s], q, w ** 2); cur += part(b)
    for b in use:
        D[:, b, :3, :3], D[:, b, :3, 3], D[:, b, 3, 3] = T[b][0], T[b][1], 1
    return np.linalg.norm(cur - X, axis=2)


def frame_of(D, keep):
    """몸의 뼈의 변환에서 수직축으로 도는 몫만 keep보다 크게 남긴 변환. 처진 천은 골반의 기울기를 다 따라가지 않는다."""
    from scipy.spatial.transform import Rotation as Ro
    q = Ro.from_matrix(D[:, :3, :3]); e = q.as_euler("ZYX"); e[:, 1:] *= keep
    return Ro.from_euler("ZYX", e).as_matrix()


def forked(fn, keys):
    """fn(열쇠)를 프로세스마다 하나씩 돌려서 {열쇠: 결과}로 모은다."""
    import multiprocessing as mp
    cx = mp.get_context("fork"); qs = {}
    for k in keys:
        a, b = cx.Pipe(False); p = cx.Process(target=lambda k=k, b=b: b.send(fn(k))); p.start(); qs[k] = (p, a)
    return {k: (a.recv(), p.join())[0] for k, (p, a) in qs.items()}


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; dc = cfg["drape"]
    z0 = np.load(os.path.join(out, "rig.npz")); bz = np.load(os.path.join(out, "bones.npz"))
    S = {k: z0[k] for k in z0.files}; names = [str(n) for n in S["names"]]; parent = [int(p) for p in S["parent"]]; ix = {n: i for i, n in enumerate(names)}
    inv = np.linalg.inv(S["rest"]); clips = {k: bz[k][:-1] @ inv for k in bz.files}   # 마지막 프레임은 처음과 같다
    meta = json.load(open(os.path.join(out, "analysis.json")))["motion"]
    speed = {k: v.get("speed", 0.0) for k, v in meta.items() if isinstance(v, dict) and "frames" in v}
    nb = len(names)

    # ---- 치마의 그물: 드레스와 속치마의 겉면에서 읽는다 (치마가 없는 차림은 머리카락만 셈한다)
    two, k = "under.v" in S, dc["skirt"]; skirt_on = "dress.v" in S
    if skirt_on:
        cols = k["net"][1]; low = S["under.v" if two else "dress.v"][:, 2].min() + (0 if two else 0.002)
        zs = np.r_[np.linspace(k["pin"][0], k["pin"][1], 3)[:-1], np.linspace(k["pin"][1], low, k["net"][0] - 2)]
        from scipy.interpolate import LinearNDInterpolator
        dv, uv = S["dress.v"], S["under.v" if two else "dress.v"]; ax = np.array(k["axis"]); hem = dv[:, 2].min()
        ang = lambda v: np.arctan2(v[:, 0] - ax[0], -(v[:, 1] - ax[1]))
        rad = lambda v: np.hypot(v[:, 0] - ax[0], v[:, 1] - ax[1])
        def surf(v):
            a = ang(v); q = np.concatenate([a - 2 * np.pi, a, a + 2 * np.pi]); zz = np.tile(v[:, 2], 3)
            return LinearNDInterpolator(np.c_[q, zz * 8], np.tile(rad(v), 3))
        fd, fu = surf(dv), surf(uv)
        th = np.arange(cols) * 2 * np.pi / cols; A, Z = np.meshgrid(th, zs); A2 = np.where(A > np.pi, A - 2 * np.pi, A)
        r = fd(A2, np.maximum(Z, hem + 1e-4) * 8)
        if two:
            r = np.where(Z >= hem, r, fu(A2, np.clip(Z, uv[:, 2].min() + 1e-4, 0.399) * 8) + 0.004)
        X0 = np.stack([ax[0] + r * np.sin(A), ax[1] - r * np.cos(A), Z], -1); assert np.isfinite(X0).all()
        skirt = Net(X0, True, k)
    # ---- 머리의 그물: 머리 뭉치의 앞뒤 면의 가운데
    h = dc["hair"]; fv = S["fall.v"].astype(float); fa = fv; fv = fv[:int(S["fall.grid"])] if "fall.grid" in S else fv; zh = np.linspace(h["pin"][0], fv[:, 2].min() + 0.03, h["net"][0]); H0 = np.zeros((h["net"][0], h["net"][1], 3))
    for a, zz in enumerate(zh):
        m = fv[np.abs(fv[:, 2] - zz) < 0.015]; half = np.abs(m[:, 0]).max() * 0.94
        for b, x in enumerate(np.linspace(-half, half, h["net"][1])):
            s = m[np.abs(m[:, 0] - x) < 0.02]; H0[a, b] = [x, (s[:, 1].min() + s[:, 1].max()) / 2, zz]
    hair = Net(H0, False, h)

    cs = Cage(k["levels"], k["bones"], True, k["top"], nb) if skirt_on else None
    ch = Cage(h["levels"], h["bones"], False, h["top"], nb + (k["bones"] * len(k["levels"]) if skirt_on else 0)); total = ch.first + h["bones"] * len(h["levels"])

    def pick(part, m=None):
        v, j, w, t = S[part + ".v"].astype(float), S[part + ".j"].astype(int), S[part + ".w"].astype(float), S[part + ".t"]
        n = np.nan_to_num(R.vnormals(v, t)); m = (np.ones(len(v), bool) if m is None else m) & (np.linalg.norm(n, axis=1) > 0.5)
        return v[m], j[m], w[m], n[m]
    b = S["body.v"]; g = np.zeros(len(b), bool); g[np.unique(S["body.t"])] = True
    legs = [pick("body", g & (b[:, 2] < 1.02) & (b[:, 2] > 0.09) & (np.abs(b[:, 0]) < 0.24))] + [pick(a) for a in ("shoe_l", "shoe_r") if a + ".v" in S]
    back = [pick("body", g & (b[:, 2] > 1.30) & (b[:, 2] < 1.56) & (np.abs(b[:, 0]) < 0.15))]
    if "shift.v" in S: sv = S["shift.v"]; back.append(pick("shift", (sv[:, 2] > 1.02) & (np.abs(sv[:, 0]) < 0.24)))
    if "dress.v" in S: dvz = S["dress.v"]; back.append(pick("dress", (dvz[:, 2] > 0.98) & (dvz[:, 1] > -0.02)))
    back += [pick(a) for a in ("strap_l", "strap_r") if a + ".v" in S]
    cat = lambda a: [np.concatenate([q[i] for q in a]) for i in range(4)]
    legs, back = cat(legs), cat(back)
    def moving(o, D):
        v = np.stack([lbs(*o[:3], d) for d in D]); n = np.stack([(np.einsum("nkij,nj->nki", d[o[1]][..., :3, :3], o[3]) * o[2][..., None]).sum(1) for d in D])
        return v, n / np.linalg.norm(n, axis=2, keepdims=True)
    def rest_gap(X, o):
        d, i = cKDTree(o[0]).query(X.reshape(-1, 3), 3); w = 1 / (d + 0.004); nn = (o[3][i] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True)
        return (((X.reshape(-1, 3)[:, None] - o[0][i]) * nn[:, None]).sum(2) * w).sum(1) / w.sum(1)
    near = lambda X, part: (lambda i: (S[part + ".j"][i].astype(int), S[part + ".w"][i].astype(float)))(cKDTree(S[part + ".v"]).query(X.reshape(-1, 3))[1])
    drop = np.array([("thigh" in n or "shin" in n) for n in names])
    if skirt_on: pj, pw = near(X0[:k["pinned"]], "dress"); pw = pw * ~drop[pj]; pw /= pw.sum(1, keepdims=True)

    # ---- 가중치
    def bind(part, cage, u, z, head=None):
        j, w = S[part + ".j"].astype(int), S[part + ".w"].astype(float)
        if head is None:
            w = w * np.where((z < k["pin"][0] + 0.05)[:, None], ~drop[j], 1.0); w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
        else:
            j, w = np.full((len(z), 1), ix["head"]), np.ones((len(z), 1))
        W = cage.weights(u, z, j, w); W = np.pad(W, ((0, 0), (0, total - W.shape[1])))
        o = np.argsort(-W, 1)[:, :4]; w4 = np.take_along_axis(W, o, 1); w4 /= w4.sum(1, keepdims=True)
        S[part + ".j"], S[part + ".w"] = o.astype("i2"), w4.astype("f4")
    ucol = lambda v: (ang(v) % (2 * np.pi)) / (2 * np.pi) * k["bones"]
    for part in [a for a in ("dress", "under") if a + ".v" in S]:
        bind(part, cs, ucol(S[part + ".v"]), S[part + ".v"][:, 2])
    fv = fa; hx = np.interp(-fv[:, 2], -zh, H0[:, -1, 0]); uh = (fv[:, 0] / hx + 1) / 2 * (h["bones"] - 1)
    bind("fall", ch, uh, fv[:, 2], "head")
    if "front.v" in S:                                       # 목 옆의 앞면: 바깥 가장자리는 흘러내린 머리와 함께 움직이고, 안쪽은 목에 붙어 있다
        v = S["front.v"].astype(float); bind("front", ch, (v[:, 0] / np.interp(-v[:, 2], -zh, H0[:, -1, 0]) + 1) / 2 * (h["bones"] - 1), v[:, 2], "head"); nj, nw = near(v, "body")
        c = cfg["turn"]["front"]["cols"]; t = np.tile(np.linspace(0, 1, c), len(v) // c); s = smooth(t / 0.9)[:, None]; W = np.zeros((len(v), total)); r = np.arange(len(v))[:, None]
        np.add.at(W, (r, S["front.j"].astype(int)), S["front.w"] * s); np.add.at(W, (r, nj), nw * (1 - s)); o = np.argsort(-W, 1)[:, :4]; w4 = np.take_along_axis(W, o, 1); w4 /= w4.sum(1, keepdims=True)
        S["front.j"], S["front.w"] = o.astype("i2"), w4.astype("f4")
    if "fringe.v" in S:                                      # 옆머리의 가장자리의 판(turn/fringe.py)은 흘러내린 머리의 가장자리와 함께 움직인다
        v = S["fringe.v"].astype(float); bind("fringe", ch, np.clip((v[:, 0] / np.interp(-v[:, 2], -zh, H0[:, -1, 0]) + 1) / 2, 0, 1) * (h["bones"] - 1), v[:, 2], "head")
    # 그물 자신의 가중치
    if skirt_on:
        nu = np.tile(np.arange(cols) * k["bones"] / cols, len(zs)); WN = cs.weights(nu, Z.ravel(), *[q for q in near(X0, "dress")])
        WN = np.pad(WN, ((0, 0), (0, total - WN.shape[1])))
    hu = np.tile(np.linspace(0, h["bones"] - 1, h["net"][1]), h["net"][0])
    WH = np.pad(ch.weights(hu, H0[..., 2].ravel(), np.full((H0[..., 0].size, 1), ix["head"]), np.ones((H0[..., 0].size, 1))), ((0, 0), (0, 0)))
    CS, CH = cs.centers(X0.reshape(-1, 3), nu, Z.ravel()) if skirt_on else np.zeros((0, 3)), ch.centers(H0.reshape(-1, 3), hu, H0[..., 2].ravel())

    def run(nm):
        D0 = clips[nm]
        F = len(D0); D = np.tile(np.eye(4), (F, total, 1, 1)); D[:, :nb] = D0; v = speed.get(nm, 0.0)
        print("%s: %d프레임, %.2f m/s" % (nm, F, v))
        wind = np.array([0, v, 0.0])
        if skirt_on:
            # 치마
            hipD = D0[:, ix["hips"]]; hh = S["rest"][ix["hips"]][:3, 3]; Rf = frame_of(hipD, k["tilt"]); hp = np.einsum("fij,j->fi", hipD[:, :3, :3], hh) + hipD[:, :3, 3]
            shape = np.einsum("fij,rcj->frci", Rf, X0 - hh) + hp[:, None, None]
            pin = np.stack([lbs(X0[:k["pinned"]].reshape(-1, 3), pj, pw, d) for d in D0])
            kz = np.interp(-zs, -np.array(k["stiff"][0]), k["stiff"][1]); mg = np.clip(rest_gap(X0, legs) - 0.002, 0.004, k["margin"])
            X = solve(skirt, pin, shape, moving(legs, D0), wind, 30, kz, mg, 45 if F > 60 else 4 * F, 3 if F > 60 else 5)
            e = fit_bones(X0.reshape(-1, 3), X.reshape(F, -1, 3), WN[:, :ch.first], nb, D)
            Y = X.reshape(F, -1, 3); check(S, D, legs, nm)
            for _ in range(k["clear"]):
                Y = clear(S, D, legs, Y); fit_bones(X0.reshape(-1, 3), Y, WN[:, :ch.first], nb, D, 6)
            print("   치마의 뼈와 그물의 차이: 중앙값 %.1f mm, 99%% %.1f mm" % (1000 * np.median(e), 1000 * np.percentile(e, 99)))
        # 머리
        hd = D0[:, ix["head"]]; hh = S["rest"][ix["head"]][:3, 3]; hp = np.einsum("fij,j->fi", hd[:, :3, :3], hh) + hd[:, :3, 3]
        a = np.einsum("fij,rcj->frci", hd[:, :3, :3], H0 - hh) + hp[:, None, None]; b2 = np.einsum("fij,rcj->frci", frame_of(hd, 0.0), H0 - hh) + hp[:, None, None]
        t = smooth((h["pin"][1] - zh) / 0.25)[None, :, None, None]; shape = a * (1 - t) + b2 * t
        kz = np.interp(-zh, -np.array(h["stiff"][0]), h["stiff"][1]); mg = np.clip(rest_gap(H0, back) - 0.001, 0.002, h["margin"])
        XH = solve(hair, a[:, :h["pinned"]].reshape(F, -1, 3), shape, moving(back, D0), wind, 30, kz, mg, 45 if F > 60 else 4 * F, 3 if F > 60 else 5)
        W2 = np.concatenate([WH[:, :nb], WH[:, ch.first:]], 1); D2 = np.concatenate([D[:, :nb], D[:, ch.first:]], 1)
        e = fit_bones(H0.reshape(-1, 3), XH.reshape(F, -1, 3), W2, nb, D2); D[:, ch.first:] = D2[:, nb:]
        print("   머리의 뼈와 그물의 차이: 중앙값 %.1f mm, 99%% %.1f mm; 머리 끝의 움직임 %s cm" % (1000 * np.median(e), 1000 * np.percentile(e, 99), np.round(100 * np.ptp((XH - a)[:, -1, 1], 0), 1)))
        if skirt_on: check(S, D, legs, nm)
        return D
    motion = forked(run, list(clips))
    for l in range(len(k["levels"]) if skirt_on else 0):
        for c in range(k["bones"]):
            names.append("skirt.%02d.%d" % (c, l + 1)); parent.append(ix["hips"])
    for l in range(len(h["levels"])):
        for c in range(h["bones"]):
            names.append("hair.%d.%d" % (c, l + 1)); parent.append(ix["head"])
    M = np.tile(np.eye(4), (total, 1, 1)); M[:nb] = S["rest"]; M[nb:, :3, 3] = np.concatenate([CS, CH])
    S.update(names=np.array(names), parent=np.array(parent), rest=M)
    np.savez_compressed(os.path.join(out, "skin.npz"), **S); np.savez_compressed(os.path.join(out, "motion.npz"), **motion)
    json.dump({"speed": speed}, open(os.path.join(out, "speed.json"), "w"))
    print("뼈 %d개" % total)


def poke(S, d, legs):
    """다리의 정점이 치마의 면보다 바깥에 있는 깊이(음수는 안쪽)와 그 자리의 치마의 결."""
    lv = lbs(*legs[:3], d); Q, N, O, K = [], [], [], []
    for part in [a for a in ("dress", "under") if a + ".v" in S]:
        v = lbs(S[part + ".v"].astype(float), S[part + ".j"].astype(int), S[part + ".w"].astype(float), d); t = S[part + ".t"]
        n = np.nan_to_num(R.vnormals(v, t)); q = lv[lv[:, 2] < 0.95]
        dist, i = cKDTree(v).query(q, 3); w = 1 / (dist + 0.003); nn = (n[i] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
        o = (((q[:, None] - v[i]) * nn[:, None]).sum(2) * w).sum(1) / w.sum(1)
        # 치마의 가장자리보다 아래로 나온 다리는 뚫은 것이 아니다: 가장 가까운 정점이 가장자리이면 뺀다
        rim = np.zeros(len(v), bool); e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); rim[u[c == 1]] = True
        low = v[:, 2] < np.median(v[:, 2]); ok = (dist[:, 0] < 0.08) & ~(rim & low)[i[:, 0]]
        Q.append(q[ok]); N.append(nn[ok]); O.append(o[ok]); K.append(np.full(ok.sum(), len(K)))
    return [np.concatenate(a) for a in (Q, N, O, K)]


def clear(S, D, legs, X, gap=0.003):
    """뼈로 옮긴 뒤에도 다리가 나온 자리의 그물을 바깥으로 민다. 이웃한 프레임으로 고르게 번지게 한다."""
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d
    P = np.zeros_like(X)
    for f, d in enumerate(D):
        q, n, o, _ = poke(S, d, legs); m = o > -gap
        if not m.any():
            continue
        dist, i = cKDTree(q[m]).query(X[f], 1); w = np.exp(-(dist / 0.035) ** 2)
        P[f] = n[m][i] * ((o[m][i] + 2 * gap) * w)[:, None]
    a = np.linalg.norm(P, axis=2); b = maximum_filter1d(a, 3, axis=0, mode="wrap"); g = gaussian_filter1d(P, 1.2, axis=0, mode="wrap")
    g *= (b / np.maximum(np.linalg.norm(g, axis=2), 1e-4)).clip(0, 3)[..., None]
    return X + gaussian_filter1d(g, 0.7, axis=0, mode="wrap")


def check(S, D, legs, nm):
    worst, per = 0.0, []
    for d in D[::max(1, len(D) // 35)]:
        o = poke(S, d, legs)[2]; worst = max(worst, o.max()); per.append((o > 0.001).sum())
    print("   다리가 치마를 뚫은 가장 깊은 곳 %.1f mm, 뚫은 정점의 수(프레임마다) 최대 %d, 평균 %.1f" % (1000 * worst, max(per), np.mean(per)))


if __name__ == "__main__":
    main()
