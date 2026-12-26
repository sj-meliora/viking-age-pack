#!/usr/bin/env python3
"""몸에 밤에 입는 헐렁한 아마 옷과, 발목 아래로 오는 낮은 가죽신을 입힌다. T 자세에서 만든다.

실행: python3 pipeline/people/night.py <설정.json>#night <출력 폴더>      (fit.py 다음. cloth.py 대신 돌린다)

방법 (Claude가 정한 결정)
1. 어깨와 가슴 위, 소매: 몸의 겉면을 부풀려 매끈하게 다듬는다. 소매는 앞모습에서 잰 위아래의 선 사이의 통으로 바꾼다.
2. 몸통: 높이마다 앞모습의 폭과 옆모습의 두께에 맞춘 고리다. 가슴에서 아랫단까지 조이는 곳이 없이 퍼진다.
   윗부분의 아래쪽을 고리에 맞춰 옮긴 뒤, 두 가장자리를 삼각형으로 이어서 틈이 없게 한다.
3. 신발: 낮의 신발과 같은 방법으로 발을 감싼 뒤, 발목 아래의 선으로 잘라 낸다. 발등이 드러나는 실내용 신이다.

결과: cloth.npz. 부위의 이름은 낮의 옷과 같게 해서(shift 윗부분, dress 몸통, cuffs, shoe_l, shoe_r) 뒤의 스크립트를 그대로 쓴다.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import cloth as CL  # noqa: E402
import conf  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402

smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


def adjacency(T, n):
    import scipy.sparse as sp
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A = ((A + A.T) > 0).astype(float)
    return sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def ring_at(H, th, z, a):
    """높이 z, 방향 a에서 고리(H: 높이의 행, 방향의 열)의 반지름과 중심의 y."""
    zz = H[::-1, 0, 2]; yc = (H[:, :, 1].max(1) + H[:, :, 1].min(1))[::-1] / 2
    c = np.interp(z, zz, yc); m = H.shape[1]; k = (np.mod(a - th[0], 2 * np.pi)) / (2 * np.pi) * m; j = k.astype(int) % m; t = k - np.floor(k)
    q = np.zeros((len(z), 2))
    for i, w in ((j, 1 - t), ((j + 1) % m, t)):
        for d in (0, 1):
            col = np.array([np.interp(z[n], zz, H[::-1, i[n], d]) for n in range(len(z))]); q[:, d] += col * w
    return q, c


def upper(tp, V, T, cc, H, th):
    c = cc["shift"]; N = R.vnormals(V, T); A = adjacency(T, len(V)); W = tp.w.astype(float); P = V + N * c["ease"]
    for _ in range(c["relax"]):
        P = P + 0.5 * (A @ P - P); d = ((P - V) * N).sum(1); P += N * np.maximum(c["ease"] * 0.7 - d, 0)[:, None]
    # 소매: 앞모습에서 잰 위와 아래의 선 사이의 통. 위쪽은 팔에 얹히고, 아래쪽은 처지면서 좁아진다
    s = np.array(c["sleeve"], float); x = np.abs(P[:, 0]); top, bot, hy = (np.interp(x, s[:, 0], s[:, k]) for k in (1, 2, 3))
    arm = np.asarray(sum(W[:, i] for i, b in enumerate(tp.bones) if b.startswith(CL.ARM[2:])))
    yc = np.interp(x, [0.16, 0.25, 0.40, 0.63], c["arm_y"]); zc, hz = (top + bot) / 2, (top - bot) / 2
    ax_z = np.interp(x, [0.16, 0.63], c["arm_z"]); a = np.arctan2(P[:, 1] - yc, P[:, 2] - ax_z)
    tz = np.cos(a); taper = 1 - 0.30 * np.clip(-tz, 0, 1)
    Q = P.copy(); Q[:, 1] = yc + hy * np.sin(a) * taper; Q[:, 2] = zc + hz * tz
    k = (smooth((x - c["sleeve_from"][0]) / (c["sleeve_from"][1] - c["sleeve_from"][0])) * (arm > 0.2))[:, None]; P = P * (1 - k) + Q * k
    # 몸통의 아래쪽을 고리에 맞춘다. 팔이 붙은 높이에서는 앞뒤로만 옮겨서, 천이 가슴의 굴곡을 건너뛰어 곧게 내려오게 한다
    zz, yq = H[::-1, 0, 2], (H[:, :, 1].max(1) + H[:, :, 1].min(1))[::-1] / 2; lo, hi, up = c["blend"]
    for _ in range(3):
        m = np.flatnonzero((np.abs(V[:, 0]) < 0.24) & (P[:, 2] > 1.0) & (P[:, 2] < up) & (arm < 0.6)); p = P[m]; z = p[:, 2]
        ang = np.arctan2(p[:, 0], -(p[:, 1] - np.interp(z, zz, yq))); q, _ = ring_at(H, th, z, ang)
        t = smooth((hi - z) / (hi - lo)) * smooth((c["torso"] - np.abs(p[:, 0])) / 0.03); f = p.copy(); f[:, :2] = p[:, :2] * (1 - t[:, None]) + q * t[:, None]
        t = smooth((up - z) / (up - lo)) * smooth((0.185 - np.abs(p[:, 0])) / 0.05); f[:, 1] = f[:, 1] * (1 - t) + np.where(p[:, 1] < np.interp(z, zz, yq), np.minimum(q[:, 1], f[:, 1]), np.maximum(q[:, 1], f[:, 1])) * t
        P[m] = f
    # 겨드랑이와 가슴의 둘레를 고르게 편다
    g = smooth(1.5 * (1 - np.linalg.norm(np.abs(P) * [1, 0, 1] - [c["pit"][0], 0, c["pit"][1]], axis=1) / c["pit"][2])); e = smooth((np.array(up) + 0.03 - P[:, 2]) / 0.04) * smooth((P[:, 2] - c["bottom"] - 0.01) / 0.03) * (np.abs(P[:, 0]) < 0.24)
    g = np.maximum(g, e * 0.8)[:, None]
    for _ in range(c["pit_smooth"]):
        P = P + 0.5 * g * (A @ P - P)
    from scipy.spatial import cKDTree
    tree = cKDTree(V)
    for _ in range(6):                                       # 몸 안으로 들어간 곳은 둘레와 함께 부드럽게 민다
        r, i = tree.query(P, 6); w = 1 / (r + 0.004) ** 2; w /= w.sum(1, keepdims=True); n = (N[i] * w[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        d = np.clip(0.005 - (((P[:, None] - V[i]) * n[:, None]).sum(2) * w).sum(1), 0, 0.01) * (x < 0.30) * (P[:, 2] > c["bottom"] + 0.02); q = d.copy()
        for _ in range(8):
            q = np.maximum(A @ q, d)
        P += n * q[:, None]
    nk = np.array(c["neck"], float); az = np.degrees(np.arctan2(np.abs(P[:, 0]), -(P[:, 1] - c["neck_y"])))
    k = smooth(1 - np.abs(np.interp(az, nk[:, 0], nk[:, 1]) - P[:, 2]) / 0.03)[:, None] * (np.abs(P[:, :1]) < 0.15); P = P + (V + N * c["neck_ease"] - P) * k * 0.9    # 목둘레의 단은 살에 얹힌다
    P, T, W = CL.clip(P, T, W, np.where(np.abs(P[:, 0]) < 0.16, np.interp(az, nk[:, 0], nk[:, 1]) - P[:, 2], 1))
    P, T, W = CL.clip(P, T, W, c["cuff"] - np.abs(P[:, 0]))
    P, T, W = CL.clip(P, T, W, np.where(np.abs(P[:, 0]) < 0.30, P[:, 2] - c["bottom"], 1))
    T = T[CL.largest(T)]; u, inv = np.unique(T, return_inverse=True); P, T, W = P[u], inv.reshape(-1, 3), W[u]; u = np.arange(len(P)); inv = T
    for l in CL.boundary(T):                                 # 목둘레의 들쭉날쭉한 선을 고르게 편다
        if P[l][:, 2].min() > 1.28 and np.abs(P[l][:, 0]).max() < 0.2:
            for _ in range(c["neck_smooth"]):
                q = P[l]; P[l] = q + 0.5 * ((np.roll(q, 1, 0) + np.roll(q, -1, 0)) / 2 - q)
    return P[u], inv.reshape(-1, 3), W[u]


def zipper(a, b, ha, hb):
    """두 고리(위 a, 아래 b)를 방향 ha, hb의 차례로 잇는 삼각형. 정점 번호는 a 다음에 b."""
    na, nb = len(a), len(b); T, i, j = [], 0, 0
    ha, hb = np.r_[ha, ha[0] + 2 * np.pi], np.r_[hb, hb[0] + 2 * np.pi]
    while i < na or j < nb:
        if j == nb or (i < na and ha[i + 1] <= hb[j + 1]):
            T.append((i % na, na + j % nb, (i + 1) % na)); i += 1
        else:
            T.append((i % na, na + j % nb, na + (j + 1) % nb)); j += 1
    return np.array(T)


def join(P, T, v, t, z, r, n):
    """윗부분과 몸통이 만나는 높이 z의 위아래 r만큼을 한 장의 천처럼 고르게 편다. 높이는 그대로 둔다."""
    a = np.concatenate([P, v]); key, i = np.unique(np.round(a * 1e5).astype(np.int64), axis=0, return_inverse=True); i = i.ravel(); u = np.zeros((len(key), 3)); u[i] = a
    A = adjacency(np.concatenate([i[T], i[t + len(P)]]), len(u)); g = smooth(1.3 * (1 - np.abs(u[:, 2] - z) / r))[:, None] * (np.abs(u[:, :1]) < 0.24) * [1, 1, 0]
    for _ in range(n):
        q = u + 0.5 * g * (A @ u - u); u = q - 0.45 * g * (A @ q - q) if _ % 2 else q
    a = u[i]; return a[:len(P)], a[len(P):]


def foot_s(tp, V, p):
    """발의 길이를 따라 잰 자리: 뒤꿈치 0, 발끝 1. 왼발."""
    foot = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.endswith(".L") and b.startswith(("foot", "toe")))) > 0.3
    f = V[foot & (V[:, 2] < 0.10)]; h, t = f[np.argmax(f[:, 1])][:2], f[np.argmin(f[:, 1])][:2]; d = t - h
    return ((p[:, :2] - h) @ d) / (d @ d)


def low_shoe(tp, V, cc):
    c = cc["shoe"]; v, t = CL.shoe(tp, V, cc); o = np.array(c["opening"], float); s = foot_s(tp, V, v)
    v, t, _ = CL.clip(v, t, np.zeros((len(v), 1)), np.interp(s, o[:, 0], o[:, 1]) - v[:, 2]); v, t = CL.decimate(v, t, c["triangles"])
    t = t[CL.largest(t)]; u, inv = np.unique(t, return_inverse=True); v, t = v[u], inv.reshape(-1, 3)
    # 트인 가장자리의 가죽의 두께: 안으로 접혀 내려가는 띠
    l = max(CL.boundary(t), key=len); q = v[l]; m = len(l); n = len(v); e = np.roll(q, -1, 0) - np.roll(q, 1, 0); side = np.cross(e, [0, 0, 1.0]); side /= np.linalg.norm(side, axis=1)[:, None] + 1e-9
    side *= np.sign(((q.mean(0) - q) * side).sum(1).mean()); a = q + side * 0.0030 + [0, 0, 0.0008]; b = q + side * 0.0045 - [0, 0, 0.012]; L = []
    for i in range(m):
        j = (i + 1) % m
        for x, y in (((l[i], l[j]), (n + i, n + j)), ((n + i, n + j), (n + m + i, n + m + j))):
            L += [(x[1], x[0], y[0]), (x[1], y[0], y[1])]
    return np.concatenate([v, a, b]), t, np.array(L)


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; cc = cfg["cloth"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V = np.load(os.path.join(out, "body_t.npz"))["v"]; T = tp.tris[tp.tri_group == 0]; S = {}
    def put(name, v, t, uv, w):
        S[name + ".v"], S[name + ".t"], S[name + ".uv"], S[name + ".w"] = v, t, uv, w.astype("f4")
        print("%-8s 정점 %5d 삼각형 %5d" % (name, len(v), len(t)))
    D = cc["dress"]; arm = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.startswith(CL.ARM[2:]))) > 0.35; torso = T[~arm[T].any(1)]
    m = D["columns"]; th = np.arange(m) / m * 2 * np.pi + np.pi; H = CL.rings(V, torso, D, th, np.array(D["rows"], float), D["body_from"])
    # 옷이 몸보다 안으로 들어가지 않게 민다
    for i, z in enumerate(H[:, 0, 2]):
        q = CL.section(V, torso, z); q = q[np.abs(q[:, 0]) < D["side_limit"] + 0.02]; yc = (H[i, :, 1].max() + H[i, :, 1].min()) / 2
        a = np.arctan2(H[i, :, 0], -(H[i, :, 1] - yc)); r = np.hypot(H[i, :, 0], H[i, :, 1] - yc); k = CL.radial(q, np.array([0, yc]), a) + D["clear"]; g = np.maximum(k / np.maximum(r, 1e-6), 1)
        H[i, :, 0] *= g; H[i, :, 1] = yc + (H[i, :, 1] - yc) * g
        if z > 0.7: print("   높이 %.2f: 옷의 폭 %.1f cm, 앞 %.1f 뒤 %.1f cm, 몸 때문에 민 거리 최대 %.1f mm" % (z, 200 * H[i, :, 0].max(), 100 * H[i, :, 1].min(), 100 * H[i, :, 1].max(), 1000 * ((g - 1) * r).max()))
    P, TT, W = upper(tp, V, T, cc, H, th)
    q = CL.cuffs(P, TT, W, cc["shift"]["cuff"]); put("cuffs", q[0], q[1], CL.None_uv(q[1]), q[2])
    # 몸통: 윗부분의 가장자리에서 시작해 고리로 이어진다
    H = H[H[:, 0, 2] < cc["shift"]["bottom"] - 0.012]
    loop = [l for l in CL.boundary(TT) if np.abs(P[l][:, 2] - cc["shift"]["bottom"]).max() < 0.004]; loop = np.array(max(loop, key=len)); yc = (H[0, :, 1].max() + H[0, :, 1].min()) / 2
    hd = lambda p: np.mod(np.arctan2(p[:, 0], -(p[:, 1] - yc)) - th[0], 2 * np.pi)
    o = np.argsort(hd(P[loop])); loop = loop[o]; v, t, uv = CL.grid(H); a, b = P[loop], H[0]; hb = hd(b); hb = np.where((hb > 6.2) & (np.arange(m) < 3), 0, hb)
    z0, z1 = cc["shift"]["bottom"], H[-1, 0, 2]; tz = zipper(a, b, hd(a), hb); av, bv = np.concatenate([hd(a), hb]) / (2 * np.pi), np.concatenate([a[:, 2], b[:, 2]])
    uz = np.stack([av[tz], (z0 - bv[tz]) / (z0 - z1)], -1); wide = np.ptp(uz[..., 0], axis=1) > 0.5; uz[wide, :, 0] = np.where(uz[wide, :, 0] < 0.5, uz[wide, :, 0] + 1, uz[wide, :, 0])
    vg = np.concatenate([v, a, b]); tz = tz + len(v); uv = np.stack([uv[:, 0], (z0 - v[:, 2]) / (z0 - z1)], 1); tg = np.concatenate([t, tz]); ug = np.concatenate([uv[t], uz])
    n = np.cross(vg[tg[:, 1]] - vg[tg[:, 0]], vg[tg[:, 2]] - vg[tg[:, 0]]); c = vg[tg].mean(1) - [0, yc, 0]; flip = (n[:, :2] * c[:, :2]).sum(1) < 0
    tg[flip], ug[flip] = tg[flip][:, ::-1], ug[flip][:, ::-1]; wg = CL.body_weights(tp, V, vg, CL.ARM[2:]); wg[len(v):len(v) + len(a)] = W[loop]
    P, vg = join(P, TT, vg, tg, z0, cc["shift"]["join"], cc["shift"]["join_smooth"]); put("shift", P, TT, CL.None_uv(TT), W); put("dress", vg, tg, np.clip(ug, 0, 1), wg)
    sv, st, sl = low_shoe(tp, V, cc); w = CL.body_weights(tp, V, sv); put("shoe_l", sv, np.concatenate([st, sl]), CL.None_uv(np.concatenate([st, sl])), w)
    mir = [tp.bones.index(b[:-2] + (".R" if b.endswith(".L") else ".L")) if b.endswith((".L", ".R")) else i for i, b in enumerate(tp.bones)]
    put("shoe_r", sv * [-1, 1, 1], np.concatenate([st, sl])[:, ::-1], CL.None_uv(np.concatenate([st, sl])), w[:, mir]); S["shoe_lip"] = np.arange(len(st) + len(sl)) >= len(st)
    np.savez(os.path.join(out, "cloth.npz"), **S)


if __name__ == "__main__":
    main()
