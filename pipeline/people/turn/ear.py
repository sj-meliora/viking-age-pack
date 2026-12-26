#!/usr/bin/env python3
"""귓바퀴의 주름을 영상의 자리에 맞춘다. 색을 입히기 전에 한다.

실행: python3 pipeline/people/turn/ear.py <설정.json> <모형 폴더> <시험대 폴더>      (settle.py 다음)

템플릿의 귀는 주름의 자리가 영상의 귀와 다르다. 그대로 색을 비추면 그려진 주름과 만들어진 주름이 어긋나서 깨져 보인다. 옆에서 본 한
장에서 같은 자리(귓바퀴의 바깥선과 안쪽 선, 귓구멍 앞, 귓불)를 짝지어 두고, 그 짝을 지나는 매끄러운 휨으로 화면과 나란하게 옮긴다.
"""
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from common import ROOT, cams, os, proj, rot
import conf
import pose
from shape import sm


def mirror(h, v0):
    """오른쪽 귀의 정점에 왼쪽 귀의 몫을 옮긴다."""
    k = np.nonzero(h)[0]; d, j = cKDTree(v0 * [-1, 1, 1]).query(v0[k]); o = np.zeros_like(h); o[j[d < 1e-3]] = h[k][d < 1e-3]; return o


def tuck(hz, c):
    """흘러내린 머리카락이 시작하는 앞 모서리를 귀의 뒤로 밀어 넣는다. 그대로 두면 귀의 위쪽 뒤에 상자의 모서리처럼 튀어나온다."""
    if not c: return
    v = hz["fall.v"]; n = len(v) // 2; nv, nu = c["grid"]; g = v.reshape(2, nv, nu, 3); r = np.arange(nv)[:, None]; k = np.arange(nu)[None]; k = np.minimum(k, nu - 1 - k); w = sm(1 - r / c["rows"]) * sm(1 - k / c["cols"]); g[..., 0] -= np.sign(g[..., 0]) * w * c["in"]; g[..., 1] += w * c["back"]; g[..., 2] += w * c["up"]; 
    for j in range(c["slope_rows"][1], c["slope_rows"][0] - 1, -1):      # 앞 가장자리가 어깨 위에서 갑자기 뒤로 꺾이지 않게, 목 옆에서부터 비스듬히 넘긴다
        lim = g[:, j + 1, :, 1] - c["slope"] * (g[:, j, :, 2] - g[:, j + 1, :, 2]); e = lim - g[:, j, :, 1]; g[:, j, :, 1] += .5 * (e + np.sqrt(e * e + .006 ** 2)) * sm((np.abs(g[:, j, :, 0]) - .05) / .03)
    print("귀 뒤의 머리카락: 가장 많이 옮긴 곳 %.1f mm" % (np.linalg.norm([c["in"], c["back"], c["up"]]) * 1e3)); hz["fall.v"] = g.reshape(-1, 3)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; c = cfg["turn"]["ear"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); body = np.unique(tp.f[tp.group == 0])
    bz, hz = (dict(np.load(os.path.join(work, n))) for n in ("body_t.npz", "hair.npz")); p = np.load(os.path.join(out, cams(out)))["P"][c["frame"]]; m = rot(*p[:3]); a = np.array(c["pairs"], float); keep = np.array(c["keep"], float)
    a = np.concatenate([proj(np.einsum("nk,nkc->nc", a[:, 3:6], bz["v"][a[:, :3].astype(int)]) * 1e3, p)[:, :2], a[:, 6:]], 1)      # 표면의 자리를 이 장의 화소로
    src, dst = np.concatenate([a[:, :2], keep]), np.concatenate([a[:, 2:], keep]); f = RBFInterpolator(src, dst - src, kernel="thin_plate_spline", smoothing=float(c.get("smooth", 2)))
    V = bz["v"]; bx = cfg["fit"]["face"]["ear"]; v0 = bz["v0"]; core = body[(v0[body, 0] > bx["inner"]) & (v0[body, 1:] > np.array(bx["lo"])).all(1) & (v0[body, 1:] < np.array(bx["hi"])).all(1)]; D = np.zeros_like(V)
    for g in (1, -1):
        X = V * [g, 1, 1]; d, _ = cKDTree(V[core]).query(X); w = sm(1 - d / .009) * sm((X[:, 0] - (V[core, 0].min() - .010)) / .009); w[~np.isin(np.arange(len(V)), body)] = 0; k = w > 0; q = proj(X[k] * 1e3, p)[:, :2]; e = f(q) / p[3] * w[k][:, None]; r = np.stack([e[:, 0], np.zeros(len(e)), -e[:, 1]], 1) @ m / 1e3; D[k] += r * [g, 1, 1]
    T = tp.tris[tp.tri_group == 0]; E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); E = np.concatenate([E, E[:, ::-1]]); ax = m[1]      # 귓바퀴의 깊이만 고르게 한다. 주름의 그늘은 색에 이미 들어 있고, 튀어나온 꼭짓점은 비스듬히 볼 때 뾰족해 보인다
    Z = V + D
    if "flare" in c:      # 앞에서 본 귀: 앞쪽이 붙은 자리는 두고, 뒤쪽 위로 갈수록 귓바퀴를 바깥으로 벌린다
        q = c["flare"]; y0, y1 = np.percentile(Z[core, 1], [8, 97]); z0, z1 = np.percentile(Z[core, 2], [4, 90])
        for g in (1, -1):
            X = Z * [g, 1, 1]; d, _ = cKDTree(Z[core]).query(X); w = sm(1 - d / .006) * sm((X[:, 0] - (Z[core, 0].min() - .006)) / .008); w[~np.isin(np.arange(len(V)), body)] = 0
            Z[:, 0] += g * w * sm((X[:, 1] - y0) / (y1 - y0)) * np.interp(X[:, 2], [z0, z1], [q["low"], q["top"]])
        # 귀 바로 뒤의 두피는 귓바퀴에 끌려 나와 붉은 혹처럼 보였다. 둘레에 맞춰 평평하게 눕힌다
        u = v0 * [1, 1, 1]; ax_ = np.abs(u[:, 0]); d, _ = cKDTree(np.concatenate([v0[core], v0[core] * [-1, 1, 1]])).query(v0); both = np.zeros(len(V), bool); both[core] = True; both |= mirror(both.astype(float), v0) > 0
        back = np.isin(np.arange(len(V)), body) & ~both & (d < .022) & (v0[:, 1] > bx["lo"][1] * 0 + .026) & (v0[:, 2] > 1.49); Z0 = hz["cap_v"] + (Z - V); base = Z0.copy()
        for _ in range(60):
            s_ = np.stack([np.bincount(E[:, 0], base[E[:, 1], k_] * ~both[E[:, 1]], len(V)) for k_ in range(3)], 1) / np.maximum(np.bincount(E[:, 0], (~both[E[:, 1]]).astype(float), len(V)), 1)[:, None]; base[back] = s_[back]
        Z[back] += (base - Z0)[back]; print("귀 뒤의 두피: 정점 %d개, 가장 많이 눕힌 곳 %.1f mm" % (back.sum(), np.linalg.norm((base - Z0)[back], axis=1).max() * 1e3))
    if "again" in c:      # 벌린 뒤에 옆모습의 짝을 한 번 더 맞춘다. 벌린 만큼 옆에서 본 자리도 뒤로 밀리기 때문이다
        a = np.array(c["pairs"], float); a = np.concatenate([proj(np.einsum("nk,nkc->nc", a[:, 3:6], Z[a[:, :3].astype(int)]) * 1e3, p)[:, :2], a[:, 6:]], 1); src, dst = np.concatenate([a[:, :2], keep]), np.concatenate([a[:, 2:], keep]); f = RBFInterpolator(src, dst - src, kernel="thin_plate_spline", smoothing=float(c["again"])); D2 = np.zeros_like(Z)
        for g in (1, -1):
            X = Z * [g, 1, 1]; d, _ = cKDTree(Z[core]).query(X); w = sm(1 - d / .009) * sm((X[:, 0] - (Z[core, 0].min() - .010)) / .009); w[~np.isin(np.arange(len(V)), body)] = 0; k = w > 0; q = proj(X[k] * 1e3, p)[:, :2]; e = f(q) / p[3] * w[k][:, None]; D2[k] += np.stack([e[:, 0], np.zeros(len(e)), -e[:, 1]], 1) @ m / 1e3 * [g, 1, 1]
        print("벌린 뒤의 짝: 어긋남 중앙 %.1f 화소" % np.median(np.linalg.norm(a[:, 2:] - a[:, :2], axis=1))); Z = Z + D2
    for g in (1, -1):
        X = Z * [g, 1, 1]; h = np.zeros(len(V)); h[core] = np.clip((v0[core, 0] - bx["inner"]) / .006, 0, 1); h = h if g > 0 else mirror(h, v0)
        for _ in range(int(c.get("even", 0))):
            d = X @ ax; s_ = np.bincount(E[:, 0], d[E[:, 1]], len(V)) / np.maximum(np.bincount(E[:, 0], minlength=len(V)), 1); X += (h * .5 * (s_ - d))[:, None] * ax
        Z = X * [g, 1, 1]
    D = Z - V
    print("귀: 짝 %d개, 옮김 중앙 %.1f, 가장 큰 %.1f mm" % (len(a), *(lambda n: (np.median(n), n.max()))(np.linalg.norm(D[core], axis=1) * 1e3))); bz["v"] = V + D; bz["aim"] = bz["v"]; hz["cap_v"] = hz["cap_v"] + D; tuck(hz, c.get("tuck")); np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz)


if __name__ == "__main__":
    main()
