"""얼굴을 다시 깎는다. 특징점 478개에 하나하나 맞춘 얼굴은 그림과는 겹치지만, 원형(MakeHuman)에 있던 콧볼과 입술, 눈꺼풀의
생김새가 뭉개지고 턱 밑이 접힌다. 그래서 그림에서는 비례만 가져온다: 뼈대가 되는 점 몇십 개로 얼굴 전체를 매끄럽게 옮기고,
이목구비의 생김새는 원형의 것을 그대로 쓴다. 눈은 눈꺼풀과 눈알을 통째로 옮겨서 둥근 눈알이 눈꺼풀에 꼭 맞는다.

fit.py가 마지막에 부른다. 따로: python3 pipeline/people/carve.py <설정.json> <출력 폴더> (body_t.npz의 v를 고쳐 쓴다)
"""
import json
import os
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import raster as R  # noqa: E402

smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))
# 비례를 정하는 특징점: 얼굴의 테두리, 눈썹, 콧등, 콧볼, 입, 볼
KEYS = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 109, 67, 103, 54, 21, 162, 127, 234, 93, 132, 58, 172,
        168, 6, 197, 195, 5, 4, 2, 129, 358, 61, 291, 0, 17, 151, 9, 105, 334, 107, 336, 70, 300, 50, 280, 205, 425]


def spots(p, S):
    """가운데에서 radius만큼 퍼지는 옮김(move)과 늘임(scale). x가 0이 아니면 좌우에 함께 한다."""
    q = p.copy()
    for s in S.values():
        for g in ((1, -1) if s["center"][0] else (1,)):
            m = np.array([g, 1, 1]); a = np.array(s["center"]) * m
            w = np.exp(-(((p - a) / s["radius"]) ** 2).sum(-1))[..., None]
            q = q + w * (np.array(s.get("move", [0, 0, 0])) * m + (np.array(s.get("scale", [1, 1, 1])) - 1) * (p - a))
    return q


def shut(tp, V, V0, lift):
    """입을 다문다. 원형의 입술은 입꼬리 가까이에서 살짝 벌어져 있다. 안쪽 가장자리의 아랫입술만 윗입술 뒤로 밀어 올려서 겉으로
    보이는 입술의 모양은 바꾸지 않는다."""
    f = tp.f[tp.group == 0]; E = np.sort(np.concatenate([f[:, [a, (a + 1) % 4]] for a in range(4)]), 1)
    u, n = np.unique(E, axis=0, return_counts=True); b = np.unique(u[n == 1]); b = b[(V0[b, 2] < 1.50) & (V0[b, 2] > 1.44) & (V0[b, 1] < -0.06)]
    nz = R.vnormals(V, tp.tris[tp.tri_group == 0])[b, 2]; low = b[nz > 0]                    # 아랫입술의 안쪽은 위를 본다
    body = np.unique(f); D = np.zeros_like(V); D[low] = [0, 0.0012, lift]
    near = np.setdiff1d(body, b); d, _ = cKDTree(V[low]).query(V[near]); up = R.vnormals(V, tp.tris[tp.tri_group == 0])[near, 2] > 0.35; k = near[(d < 0.004) & up]
    dd, jj = cKDTree(V[low]).query(V[k]); D[k] = D[low[jj]] * smooth(1 - dd / 0.004)[:, None]
    print("입술의 안쪽 가장자리 %d점 가운데 아랫입술 %d점을 %.1f mm 올림" % (len(b), len(low), 1e3 * lift)); return V + D


def ball(v):
    """눈알의 정점에서 가운데를 구한다. 안쪽 끝은 눈머리의 틈을 막느라 늘여 두므로(lids), 옆의 가운데는 위아래 끝의 정점으로 정한다."""
    c = (v.min(0) + v.max(0)) / 2; k = np.abs(v[:, 2] - c[2]) > 0.6 * np.ptp(v[:, 2]) / 2; c[0] = (v[k, 0].min() + v[k, 0].max()) / 2; return c


def rims(V, tp, g):
    """앞에서 보아 살과 눈알이 만나는 선. 위와 아래의 점들(살의 자리)과 눈알의 가운데."""
    e = tp.tris[tp.tri_group == g]; c = ball(V[np.unique(e)]); b = tp.tris[tp.tri_group == 0]
    b = b[((np.abs(V[b] - c)[:, :, [0, 2]].max(2) < 0.034) & (V[b][:, :, 1] < c[1] + 0.02)).all(1)]; T = np.concatenate([b, e]); w, k = 560, 14000.0
    Q = np.stack([w / 2 + (V[:, 0] - c[0]) * k, w / 2 - (V[:, 2] - c[2]) * k, V[:, 1]], 1)
    tid, bc, _ = R.raster(Q, T, w, w); P = (V[T[np.maximum(tid, 0)]] * bc[..., None]).sum(2); on = tid >= len(b); skin = (tid >= 0) & ~on; up, dn = [], []
    for x in range(0, w, 3):
        y = np.flatnonzero(on[:, x])
        if len(y) > 8:
            a, b_ = np.flatnonzero(skin[:y[0], x]), np.flatnonzero(skin[y[-1]:, x])
            if len(a) and len(b_): up.append(P[a[-1], x]); dn.append(P[y[-1] + b_[0], x])
    return np.array(up), np.array(dn), c


def lids(tp, V, c):
    """뜬 눈의 가장자리를 그림에서 읽은 곡선으로 옮긴다. 원형의 눈은 눈꼬리가 뭉툭하고 윗눈꺼풀이 납작해서 흰자가 네모나게 드러났다."""
    V = V.copy(); body = np.unique(tp.f[tp.group == 0]); R2 = 1e-3
    for g in (1, 2):
        up, dn, o = rims(V, tp, g); sd = np.sign(o[0]); f = lambda p: np.stack([(p[:, 0] - o[0]) * sd, p[:, 2] - o[2]], 1)
        co = np.array(c["corners"]) * R2; A, B = [], []
        for pts, key in ((f(up), "upper"), (f(dn), "lower")):
            t = np.array(c[key]) * R2; t = t[np.argsort(t[:, 0])]; m = np.r_[pts, co]; m = m[np.argsort(m[:, 0])]
            x = np.linspace(co[1, 0], co[0, 0], 33); X = np.interp(x, co[::-1, 0], [t[0, 0], t[-1, 0]])
            A.append(np.stack([x, np.interp(x, m[:, 0], m[:, 1])], 1)); B.append(np.stack([X, np.interp(X, t[:, 0], t[:, 1])], 1))
        A, B = np.concatenate(A), np.concatenate(B); i = np.unique(np.round(A, 6), axis=0, return_index=True)[1]
        fn = RBFInterpolator(A[i], (B - A)[i], kernel="linear", smoothing=2e-4)
        k = body[(np.linalg.norm((V[body] - o)[:, [0, 2]], axis=1) < 0.036) & (V[body, 1] < o[1] + 0.02)]; q = f(V[k])
        d = cKDTree(A).query(q)[0]; w = smooth((c["far"] - d) / (c["far"] - c["near"])); mv = fn(q) * w[:, None]
        r = np.linalg.norm(V[k] - o, axis=1); V[k, 0] += mv[:, 0] * sd; V[k, 2] += mv[:, 1]
        # 눈꺼풀은 눈알의 겉면을 따라 미끄러진다
        h = np.sqrt(np.maximum(r ** 2 - ((V[k] - o)[:, [0, 2]] ** 2).sum(1), 1e-8)); s = smooth((0.0235 - r) / 0.004) * (V[k, 1] < o[1])
        V[k, 1] = V[k, 1] * (1 - s) + (o[1] - h) * s
        # 눈알의 안쪽 끝을 코 쪽으로 늘여 눈머리의 틈을 막는다. 비스듬히 보면 그 틈으로 머리의 안쪽이 비쳤다
        ev = np.unique(tp.f[tp.group == g]); q_ = -(V[ev, 0] - o[0]) * sd; w_ = smooth((q_ - 0.0135) / 0.0024) * (V[ev, 1] < o[1] + 0.006)
        V[ev, 0] -= 0.0075 * w_ * sd; V[ev, 1] += 0.0010 * smooth((q_ - 0.0105) / 0.003) * (1 - w_) - 0.0050 * w_
        up, dn, _ = rims(V, tp, g); a, b = f(up), f(dn); X = np.linspace(-0.012, 0.012, 9)
        print("눈의 가장자리와 그림의 차이(mm) 위", ((np.interp(X, *a[np.argsort(a[:, 0])].T) - np.interp(X, *np.array(c["upper"])[::-1].T * R2)) * 1e3).round(1), "아래",
              ((np.interp(X, *b[np.argsort(b[:, 0])].T) - np.interp(X, *np.array(c["lower"])[::-1].T * R2)) * 1e3).round(1))
    return V


def solve_depth(P, sd, F, L, c):
    """정면(F)과 비스듬한 그림(L)의 특징점(화소)에서 깊이 y를 푼다. P: 지금 모형의 특징점(좌우의 짝을 찾는 데만 쓴다), sd: 옆모습에서
    읽은 가운데 점의 [번호, y, z](cm). 도는 각도는 좌우 짝의 폭이 줄어든 몫에서, 기울임은 가운데 점들에서 나온다."""
    k = c["px"]; n = 468; x = (F[:, 0] - F[[468, 473], 0].mean()) / k; z = -F[:, 1] / k
    d, j = cKDTree(P[:n]).query(P[:n] * [-1, 1, 1])
    i = np.array([a for a in range(n) if 0.008 < P[a, 0] < 0.042 and d[a] < 0.0025 and P[a, 1] < -0.06])
    w = x[i] - x[j[i]]; cs = (w @ (L[i, 0] - L[j[i], 0]) / k) / (w @ w); sn = np.sqrt(1 - cs * cs)
    m = np.array([(int(a), b / 100) for a, b, _ in sd if abs(P[int(a), 0]) < 0.004 and P[int(a), 1] < -0.08]); q = m[:, 0].astype(int)
    A = np.stack([np.ones(len(q)), z[q]], 1); t = np.linalg.lstsq(A, L[q, 0] / k - m[:, 1] * sn, rcond=None)[0]
    y = (L[:, 0] / k - t[0] - t[1] * z - x * cs) / sn + c["lean"] * np.abs(x)
    print("비스듬한 그림: %.1f도 돌고 %.1f도 기울음, 가운데 점의 깊이가 옆모습과 중앙 %.1f mm 차이" % (np.degrees(np.arccos(cs)), np.degrees(np.arctan(t[1])), np.median(np.abs(y[q] - m[:, 1])) * 1e3))
    return y[:n]


def relief(tp, V, tri, bc, face, side, c):
    """얼굴의 깊이를 그림에서 푼 깊이로 옮긴다. 옆모습의 윤곽만 맞춘 얼굴은 콧등과 이마만 앞으로 나오고 눈과 볼이 8~10 mm 뒤에
    남아서, 눈구멍이 깊고 볼이 마른 얼굴이 됐다. 이목구비의 결은 그대로 두고 부드러운 옮김만 준다. 눈알과 눈꺼풀은 함께 옮긴다."""
    ok = (tri[:468] >= 0).all(1); P = np.full((468, 3), np.nan); P[ok] = (V[tri[:468][ok]] * bc[:468][ok][..., None]).sum(1)
    P_ = np.where(np.isfinite(P), P, 9.0)
    y = solve_depth(P_, side, np.array(face["close_front"]["points"], float), np.array(face["close_left45"]["points"], float), c)
    eye = []
    for g in (1, 2):
        ev = np.unique(tp.f[tp.group == g]); eye.append((ev, ball(V[ev])))
    # 그림에서 왼쪽 얼굴이 잘 보이므로 왼쪽(+x)의 점만 쓰고 거울로 옮긴다
    k = np.flatnonzero(ok & (P_[:, 0] > -0.002) & (P_[:, 0] < 0.066) & (P_[:, 1] < -0.02))
    far = np.min([np.linalg.norm((P_[k] - o)[:, [0, 2]], axis=1) for _, o in eye], 0); k = k[far > 0.017]
    a = P[k]; dy = np.clip(y[k] - a[:, 1], -0.014, 0.006)
    body = np.unique(tp.f[tp.group == 0]); b = V[body]
    still = b[((b[:, 1] > -0.012) | (b[:, 2] > 1.625) | (b[:, 2] < 1.425)) & (b[:, 2] > 1.38) & (b[:, 1] < 0.03)]
    still = still[np.random.default_rng(2).permutation(len(still))[:220]]
    A = np.r_[a, a * [-1, 1, 1], still]; D = np.r_[dy, dy, np.zeros(len(still))]
    i = np.unique(np.round(A, 5), axis=0, return_index=True)[1]
    f = RBFInterpolator(A[i], D[i], kernel="thin_plate_spline", smoothing=c["smooth"] * 1e-4)
    hd = np.flatnonzero(V[:, 2] > 1.40); hd = np.setdiff1d(hd, np.concatenate([e for e, _ in eye]))
    fade = smooth((0.004 - V[hd, 1]) / 0.03) * smooth((1.645 - V[hd, 2]) / 0.03) * smooth((V[hd, 2] - 1.405) / 0.03)
    M = np.zeros(len(V)); M[hd] = f(V[hd]) * fade
    e = c["eye"]; mm = 1e-3
    for ev, o in eye:
        sd = np.sign(o[0]); up, dn, _ = rims(V, tp, 1 if ev is eye[0][0] else 2); r = np.r_[up, dn]; q = (r[:, 0] - o[0]) * sd
        go = e["front"] * mm - V[ev, 1].min(); xo, xi = q.max(), q.min()
        out_ = e["outer"] * mm - (r[q.argmax(), 1] + go); in_ = e["inner"] * mm - (r[q.argmin(), 1] + go)
        wrap = lambda p: (lambda t: out_ * np.clip((t - 0.001) / (xo - 0.001), 0, 1.35) ** 2 + in_ * np.clip((-t - 0.001) / (-xi - 0.001), 0, 1.35) ** 2)((p[:, 0] - o[0]) * sd)
        M[ev] = go + wrap(V[ev])
        near = hd[np.linalg.norm((V[hd] - o) * [1, 0.7, 1], axis=1) < 0.05]
        d = np.linalg.norm((V[near] - o)[:, [0, 2]] * [0.85, 1.15], axis=1); w = smooth((0.029 - d) / 0.0145) * smooth((o[1] + 0.012 - V[near, 1]) / 0.012)
        M[near] = M[near] * (1 - w) + (go + wrap(V[near])) * w
        print("눈을 앞으로 %.1f mm, 눈꼬리 쪽 %+.1f mm, 눈머리 쪽 %+.1f mm" % (-go * 1e3, out_ * 1e3, in_ * 1e3))
    # 귀: 통째로 옮기고 둘레는 부드럽게 잇는다
    q = np.abs(V[hd] * [1, 0, 0]) + V[hd] * [0, 1, 1]
    w = smooth((q[:, 0] - 0.060) / 0.012) * smooth((0.052 - np.linalg.norm((q - [0.08, 0.014, 1.529])[:, 1:] * [1, 0.8], axis=1)) / 0.024)
    M[hd] = M[hd] * (1 - w) + c["ear"] * w
    W = V.copy(); W[:, 1] += M; g = {"이마": 299, "눈썹": 334, "눈밑": 450, "광대": 280, "볼": 425, "볼 아래": 434, "콧볼": 358, "입꼬리": 291, "턱선": 365}
    at = lambda X, i: (X[tri[i]] * bc[i][..., None]).sum(-2)[1]
    print("옮긴 깊이(mm):", {n: round((at(W, i) - at(V, i)) * 1e3, 1) for n, i in g.items()}, "그림과 남은 차이:", {n: round((y[i] - at(W, i)) * 1e3, 1) for n, i in g.items()})
    return W


def carve(tp, V, V0, cfg):
    c = cfg["carve"]; body = np.unique(tp.f[tp.group == 0])
    z = np.load(os.path.join(ROOT, "pipeline", "templates", "makehuman", "face478.npz")); tri, bc = tp.of[z["tri"]], z["bc"].astype(float)
    lm = np.array(json.load(open(os.path.join(ROOT, cfg["fit"]["face"]["landmarks"])))["front"], float)
    at = lambda X, i: (X[tri[i]] * bc[i][..., None]).sum(-2)
    N = R.vnormals(V0, tp.tris[tp.tri_group == 0])
    k = np.array([i for i in KEYS if (tri[i] >= 0).all() and at(N, i)[1] < -0.12])
    print("뼈대로 쓴 특징점 %d개, 원형에서 앞을 보지 않아 뺀 점 %s" % (len(k), sorted(set(KEYS) - set(k.tolist()))))
    x0 = np.median(lm[k, 0] - at(V0, k)[:, 0]); mir = np.array([-1, 1, 1])
    a = at(V0, k); b = np.stack([lm[k, 0] - x0, a[:, 1], lm[k, 1]], 1)
    # 좌우를 같게: 거울로 뒤집은 짝도 함께 넣는다
    a2, b2 = np.r_[a, a * mir], np.r_[b, b * mir]
    # 얼굴 밖(머리통, 귀, 목)은 fit.py의 결과를 그대로 잇는다
    out = body[(V0[body, 2] > 1.40) & ((V0[body, 1] > c["back"]) | (V0[body, 2] > 1.615) | (V0[body, 2] < 1.415)) & (np.abs(V0[body, 0]) < 0.11)]
    out = out[np.random.default_rng(1).permutation(len(out))[:260]]
    # 턱 끝: 원형에서 가장 낮은 앞쪽의 살을 그림의 턱 끝으로
    j = body[(np.abs(V0[body, 0]) < 0.006) & (V0[body, 1] < -0.055) & (V0[body, 2] > 1.40)]; j = j[np.argmin(V0[j, 2])]
    front = body[(np.abs(V0[body, 0]) < 0.006) & (V0[body, 2] < V0[j, 2] + 0.022) & (V0[body, 2] > V0[j, 2] + 0.006) & (V0[body, 1] < -0.05)]; m = front[np.argmin(V0[front, 1])]
    ch = np.array(c["chin"], float) / 100                   # [턱 밑 y, z], [턱 앞 y, z] (cm)
    ch[0, 0] = ch[1, 0] + V0[j, 1] - V0[m, 1]               # 턱 밑의 둥근 모양은 원형의 것
    P = np.r_[a2, V0[out], V0[[j, m]]]; Q = np.r_[b2, V[out], [[0, *ch[0]], [0, *ch[1]]]]
    w = np.r_[np.full(len(a2), c["stiff"]), np.full(len(out), 0.3), 0.3, 0.3]
    xz = RBFInterpolator(P, (Q - P)[:, [0, 2]], kernel="thin_plate_spline", smoothing=w * 1e-4)
    # 깊이는 옆모습에서 잰 점으로 정한다
    sd = np.array(cfg["fit"]["face"]["side"], float); i = sd[:, 0].astype(int); ok = (tri[i] >= 0).all(1); i, sd = i[ok], sd[ok]
    ok = (at(N, i)[:, 1] < -0.05) & (at(V0, i)[:, 1] < -0.065); i, sd = i[ok], sd[ok]      # 원형에서 턱 밑이나 목에 놓인 점은 뺀다
    s = at(V0, i); dy = sd[:, 1] / 100 - s[:, 1]; s2 = np.r_[s, s * mir]; dy = np.r_[dy, dy]
    PY = np.r_[s2, V0[out], V0[[j, m]]]; QY = np.r_[dy, V[out, 1] - V0[out, 1], ch[:, 0] - V0[[j, m], 1]]
    u = np.unique(np.round(PY, 5), axis=0, return_index=True)[1]
    yy = RBFInterpolator(PY[u], QY[u, None], kernel="thin_plate_spline", smoothing=c["stiff"] * 1e-4)
    move = lambda p: np.stack([(d := xz(p))[:, 0], yy(p)[:, 0], d[:, 1]], 1)
    hd = body[V0[body, 2] > 1.385]; D = np.zeros_like(V0); D[hd] = move(V0[hd])
    # 눈: 눈알의 가운데를 그림의 눈동자로 옮기고, 둘레를 통째로 따라 옮긴다
    e = []
    for g, l in ((1, 468), (2, 473)):
        ev = np.unique(tp.f[tp.group == g]); o = V0[ev].mean(0); e.append((ev, o, l if o[0] * lm[l, 0] > 0 else 941 - l))
    ex = np.mean([abs(lm[l, 0] - x0) for _, _, l in e]); ez = np.mean([lm[l, 1] for _, _, l in e]); R0 = c["eye"]
    V1 = V0 + D; sy = np.mean([move(o[None])[0, 1] for _, o, _ in e])
    for ev, o, l in e:
        t = np.array([np.sign(o[0]) * ex, o[1] + sy + R0["back"], ez]); d = np.linalg.norm((V0 - o) * [1, 0.8, 1], axis=1)
        w = smooth((R0["blend"] - d) / (R0["blend"] - R0["rigid"]))[:, None]; w[ev] = 1
        s = np.array([R0["wide"], R0["wide"], R0["open"]]); r = (V0 - o) * np.where(np.isin(np.arange(len(V0)), ev)[:, None], R0["wide"], s)
        V1 = V1 * (1 - w) + (t + r) * w; V1[ev, 1] += R0["ball"]      # 눈꺼풀을 내린 만큼 눈알을 물려서 살을 뚫지 않게 한다
    ls = np.unique(tp.f[tp.group >= 3])
    f = smooth((V0[:, 2] - 1.385) / 0.03) * smooth((c["back"] + 0.02 - V0[:, 1]) / 0.04) * smooth((1.64 - V0[:, 2]) / 0.05); f[np.concatenate([q[0] for q in e])] = 1; f[ls] = 1
    keep = np.setdiff1d(np.arange(len(V0)), np.r_[hd, ls, np.concatenate([q[0] for q in e])]); f[keep] = 0
    dd, jj = cKDTree(V0[hd]).query(V0[ls], k=4); ww = 1 / (dd + 1e-4); ww /= ww.sum(1, keepdims=True); V1[ls] = V0[ls] + ((V1 - V0)[hd[jj]] * ww[..., None]).sum(1)
    V2 = V * (1 - f[:, None]) + V1 * f[:, None]
    V2 = shut(tp, V2, V0, c["lip_lift"])
    V2 = lids(tp, V2, c["lids"])
    if "relief" in c:
        ls = np.unique(tp.f[tp.group >= 3]); V3 = relief(tp, V2, tri, bc, json.load(open(os.path.join(ROOT, cfg["fit"]["face"]["landmarks"]))), cfg["fit"]["face"]["side"], c["relief"])
        hd_ = np.setdiff1d(hd, ls); dd, jj = cKDTree(V2[hd_]).query(V2[ls], k=4); ww = 1 / (dd + 1e-4); ww /= ww.sum(1, keepdims=True)
        V3[ls] = V2[ls] + ((V3 - V2)[hd_[jj]] * ww[..., None]).sum(1); V2 = V3      # 속눈썹 따위는 살을 따라간다
    aim = V2.copy()                                          # 그림에 맞는 자리. 색은 이 자리에서 읽는다 (texture.py, hair.py)
    V2[hd] = spots(V2[hd], c["spots"]); g = np.concatenate([q[0] for q in e]); V2[g] = spots(V2[g], c["spots"])
    er = np.linalg.norm(at(V2, k)[:, [0, 2]] - (lm[k, :2] - [x0, 0]), axis=1)
    print("깎은 얼굴과 그림의 특징점: 중앙 %.1f mm, 가장 먼 점 %.1f mm" % (np.median(er) * 1e3, er.max() * 1e3))
    return V2, aim


if __name__ == "__main__":
    import conf
    import pose
    cfg = conf.load(sys.argv[1]); p = os.path.join(sys.argv[2], "body_t.npz"); z = dict(np.load(p))
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    raw = z.get("raw", z["v"]).astype(float)
    v, aim = carve(tp, raw, z["v0"].astype(float), cfg); np.savez(p, **{**z, "raw": raw, "v": v, "aim": aim})
