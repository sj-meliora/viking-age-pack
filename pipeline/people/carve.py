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
