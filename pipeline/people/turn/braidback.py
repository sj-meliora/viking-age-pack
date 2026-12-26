#!/usr/bin/env python3
"""땋은 머리를 머리띠에서 뒤로 물려, 영상에서 보이는 만큼 머리띠가 드러나게 한다.

실행: python3 pipeline/people/turn/braidback.py <설정.json> <모형 폴더>      (symm.py 뒤. 한 번만)

오른쪽 땋은 머리는 왼쪽을 뒤집은 것이었다. 오른쪽으로 도는 영상에 비추어 보니, 원본의 오른쪽 땋은 머리는 왼쪽보다 3~8 mm 뒤에 있어서 머리띠가 더 넓게 보인다.
줄마다 가운데를 지나는 선을 세우고, 그 선과 머리의 바깥쪽에 모두 직각인 쪽(뒤)으로 옮긴다. 모양과 텍스처의 자리는 그대로다.
땋은 머리가 물러난 만큼 머리띠의 뒤쪽 가장자리도 뒤로 넓힌다. 넓히지 않으면 두피가 틈으로 보인다. 영상의 머리띠도 뒤쪽의 흰 점선까지 드러난다.
설정: turn.braidback = side [l, r], under 땋은 머리 밑으로 머리띠를 더 넣는 거리(mm), ring 띠의 단면 여덟 점이 따라오는 몫, front 앞쪽 가장자리를 뒤로 물리는 거리 [[자리(정수리 0, 귀 위 1), mm], ...], rows [[자리(정수리 0, 귀 뒤 1), 옮기는 거리(mm)], ...], center [머리의 가운데 x, y, z](m)
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

import common      # 둘레의 폴더를 찾는 길을 먼저 연다
import conf
import crown
import pose


def main():
    cfg = conf.load(sys.argv[1]); p = os.path.join(sys.argv[2], "hair.npz"); o = cfg["turn"]["braidback"]; z = dict(np.load(p, allow_pickle=True)); rows = np.array(o["rows"], float)
    for s in o["side"]:
        v, w = z["braid_%s.v" % s].astype(float), z["braid_%s.uv" % s][:, 1]; at = np.linspace(0, 1, 60); c = np.stack([np.average(v, axis=0, weights=np.exp(-((w - a) / .02) ** 2) + 1e-12) for a in at]); c = nd.gaussian_filter1d(c, 2, axis=0, mode="nearest"); t = np.gradient(c, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); n = c - np.array(o["center"]); n -= (n * t).sum(1, keepdims=True) * t; n /= np.linalg.norm(n, axis=1, keepdims=True); b = np.cross(t, n); b *= np.sign(b[:, 1:2]); b = nd.gaussian_filter1d(b, 2, axis=0, mode="nearest")
        d = np.interp(w, rows[:, 0], rows[:, 1])[:, None] * 1e-3 * np.stack([np.interp(w, at, b[:, i]) for i in range(3)], 1); z["braid_%s.v" % s] = (v + d).astype(z["braid_%s.v" % s].dtype); print(s, "옮긴 거리(mm) 가장 큰 곳 %.1f, 평균 %.1f, 방향(평균)" % (1e3 * np.linalg.norm(d, axis=1).max(), 1e3 * np.linalg.norm(d, axis=1).mean()), b.mean(0).round(2).tolist())
        m = cfg["hair"]["crown"]["strips"]; K = z["knot.v"].astype(float).reshape(2 * m, 8, -1, 3); near = cKDTree(v); far = np.linalg.norm(d, axis=1); g = -1 if s == "r" else 1
        side = [k for k in range(2 * m) if K[k, 1, :, 0].mean() * g > 0]; n = K.shape[2]; P, Q = (np.concatenate([K[k, a] for k in side]) for a in (1, 6)); T = np.stack([nd.gaussian_filter1d(np.gradient(P[:, a]), 2, mode="nearest") for a in range(3)], 1); T /= np.linalg.norm(T, axis=1)[:, None]; e = Q - P; e -= (e * T).sum(1)[:, None] * T; e /= np.linalg.norm(e, axis=1)[:, None]
        b = nd.gaussian_filter1d(far[near.query(Q, k=24)[1]].mean(1), 2, mode="nearest"); by = e * (b + o["under"] * 1e-3 * np.clip(b / 2e-3, 0, 1))[:, None]
        for q in range(n, len(P), n): by[q - 1] = by[q] = (by[q - 1] + by[q]) / 2      # 조각의 끝은 다음 조각의 처음과 같은 자리다
        for k, q in zip(side, by.reshape(len(side), n, 3)): K[k] += np.array(o["ring"], float)[:, None, None] * q
        if "front" in o:      # 앞쪽 가장자리: 띠의 겉면을 따라 뒤로 물린다. 물리기 전의 자리는 right.py가 드러난 머리뿌리를 칠할 때 쓴다
            z["band.was"] = np.concatenate([K[k, 1] for k in side]).astype("f4"); f_ = np.interp(np.linspace(0, 1, len(side) * n), *np.array(o["front"], float).T) * 1e-3
            for k, q in zip(side, f_.reshape(len(side), n)):
                for i in range(n):
                    c = K[k, 1:7, i].copy(); d_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]; at_ = q[i] + (d_[-1] - q[i]) * d_ / d_[-1]; K[k, 1:7, i] = np.stack([np.interp(at_, d_, c[:, a]) for a in range(3)], 1); K[k, 0, i] += K[k, 1, i] - c[0]
        print("머리띠의 뒤쪽 가장자리를 넓힌 거리(mm) 가장 큰 곳 %.1f, 가운데 %.1f" % tuple(1e3 * f(np.linalg.norm(by, axis=1)) for f in (np.max, np.median)))
        z["knot.v"] = K.reshape(-1, 3).astype(z["knot.v"].dtype)
    tp = pose.Tpl(os.path.join(common.ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); t_ = tp.tris[tp.tri_group == 0]; was = z["cap_v"].copy(); z["cap_v"] = crown.reseat(cfg, was.astype(float), t_, np.unique(t_), z["hairy"].astype(bool), z["depth"], z["knot.v"].astype(float)).astype(was.dtype); dv = z["cap_v"] - was
    out = (dv[:, 0] * np.sign(was[:, 0]) > 2e-4) & (np.abs(was[:, 0]) > .06); z["cap_v"][out] = was[out]; print("띠 밑으로 민 두피: 정점 %d, 가장 크게 %.1f mm" % ((np.linalg.norm(z["cap_v"] - was, axis=1) > 1e-4).sum(), 1e3 * np.linalg.norm(z["cap_v"] - was, axis=1).max())); np.savez(p, **z)


if __name__ == "__main__":
    main()
