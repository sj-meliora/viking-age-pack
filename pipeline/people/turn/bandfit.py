#!/usr/bin/env python3
"""머리띠의 앞 가장자리를 영상의 여러 장에 맞춘다.

실행: python3 pipeline/people/turn/bandfit.py <설정.json> <모형 폴더> <시험대 폴더> [--measure]      (lock.py 다음, 한 번)

머리띠의 앞 가장자리가 영상보다 가로로 9~11화소(4.5~5.5 mm) 뒤에 있어서, 귀 위에서 띠가 좁아지고 그 앞에 두피의 어두운 색이 비쳤다.
가장자리의 점마다 띠에 수직이고 머리 겉면을 따라가는 쪽으로 얼마나 옮기면 모든 장의 가장자리에 닿는지를 풀어서, 앞쪽만 넓힌다. 뒤쪽은 땋은 머리에 가려지므로 그대로 둔다. 오른쪽은 왼쪽과 똑같이 옮긴다.
설정: turn.bandfit = frames 쓰는 장, blue 띠로 보는 파랑과 빨강의 차이, edge 흐려서 바깥으로 번진 만큼 되돌리는 화소, smooth 옮긴 거리를 띠를 따라 고르게 하는 폭(칸), most 가장 크게 옮기는 거리(mm), ring 띠의 단면 여덟 점이 따라오는 몫, tip [칸 수, 바깥, 뒤, 위(mm)] 귀 위의 끝을 더 옮기는 거리
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd

from common import ROOT, frame, proj      # 둘레의 폴더를 찾는 길을 먼저 연다
import conf
import crown
import pose


def ribbon(a, o):
    b = nd.gaussian_filter(a[..., 2] - a[..., 0], 1.0) > o["blue"]; b = nd.binary_opening(nd.binary_closing(b, iterations=3), iterations=2); lb, k = nd.label(b); return lb == 1 + np.argmax(nd.sum(b, lb, range(1, k + 1)))


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["bandfit"]; C = np.load(os.environ["CAM"])["P"]; f = os.path.join(work, "hair.npz"); hz = dict(np.load(f, allow_pickle=True)); m = cfg["hair"]["crown"]["strips"]; nu = 91 // m + 1; K = hz["knot.v"].astype(float).reshape(2 * m, 8, nu, 3) * 1e3
    left = [s for s in range(2 * m) if K[s, 1, :, 0].mean() > 0]; right = [s for s in range(2 * m) if s not in left]; B = {i: ribbon(np.asarray(frame(os.path.join(bench, "f"), i)).astype("f4"), o) for i in o["frames"]}
    P = np.concatenate([K[s, 1] for s in left]); Q = np.concatenate([K[s, 6] for s in left]); T = np.stack([nd.gaussian_filter1d(np.gradient(P[:, k]), 2, mode="nearest") for k in range(3)], 1); T /= np.linalg.norm(T, axis=1)[:, None]; e = P - Q; e -= (e * T).sum(1)[:, None] * T; e /= np.linalg.norm(e, axis=1)[:, None]; num, den, res = np.zeros(len(P)), np.zeros(len(P)), []
    for i, b in B.items():
        p, t = proj(P, C[i])[:, :2], proj(P + T, C[i])[:, :2]; t = t - p; u = proj(P + e, C[i])[:, :2] - p; k = np.abs(t[:, 1]) > .45 * np.linalg.norm(t, axis=1); go = u[:, 0] - u[:, 1] * t[:, 0] / np.where(k, t[:, 1], 1)
        for j in np.flatnonzero(k & (np.abs(go) > .5)):
            y = int(round(p[j, 1]));
            if not 2 < y < b.shape[0] - 3: continue
            r = np.flatnonzero(b[y - 1:y + 2].mean(0) > .5)
            if not len(r): continue
            g = min(np.split(r, np.flatnonzero(np.diff(r) > 3) + 1), key=lambda q: abs(q.mean() - p[j, 0] - 10)); d = g[0] + o["edge"] - p[j, 0]
            if abs(d) < 24: w = 1 / (1 + (d / 14) ** 2); num[j] += w * go[j] * d; den[j] += w * go[j] ** 2; res.append(d)
    ok = den > .5; d = np.interp(np.arange(len(P)), np.flatnonzero(ok), (num / np.maximum(den, 1e-6))[ok]); d = nd.gaussian_filter1d(np.clip(d, 0, o["most"]), o["smooth"], mode="nearest"); print("머리띠의 앞 가장자리: 가로로 벗어난 화소 가운데 %.1f, 옮길 거리 가운데 %.1f, 가장 큰 %.1f mm" % (np.median(res), np.median(d), d.max()))
    if "--measure" in sys.argv: return
    mv = (e * d[:, None]).reshape(len(left), nu, 3); w = np.array(o["ring"], float)[:, None, None]
    for s, v in zip(left, mv): K[s] += w * v
    for s in right: near = min(range(len(left)), key=lambda a: np.linalg.norm(K[s, 6].mean(0) * [-1, 1, 1] - K[left[a], 6].mean(0))); K[s] += w * mv[near] * [-1, 1, 1]
    if "tip" in o:      # 귀 위의 끝: 귀 뒤로 묻히게 조금 더 내린다
        n, *t = o["tip"]; r = np.clip((np.arange(nu) - (nu - 1 - n)) / n, 0, 1)[None, :, None] ** 1.3
        for s in range(2 * m):
            e_ = K[s] if K[s][:, -1, 2].mean() < K[s][:, 0, 2].mean() else K[s][:, ::-1]
            if e_[:, -1, 2].mean() < 1580: e_ += r * (np.array(t) * [np.sign(e_[:, -1, 0].mean()), 1, 1]) * np.maximum(w, .35)
    hz["knot.v"] = (K / 1e3).reshape(-1, 3).astype(hz["knot.v"].dtype); tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); t_ = tp.tris[tp.tri_group == 0]; was = hz["cap_v"].copy(); hz["cap_v"] = crown.reseat(cfg, hz["cap_v"].astype(float), t_, np.unique(t_), hz["hairy"].astype(bool), hz["depth"], hz["knot.v"].astype(float)).astype(hz["cap_v"].dtype)
    dv = hz["cap_v"] - was; out = (dv[:, 0] * np.sign(was[:, 0]) > 2e-4) & (np.abs(was[:, 0]) > .06); size = np.minimum(np.linalg.norm(dv[out], axis=1), .003); hz["cap_v"][out] = was[out] - np.c_[np.sign(was[out, 0]) * size, 0 * size, 0 * size]      # 귀가 붙는 자리는 겉면의 방향이 뒤집혀 있어서 바깥으로 밀려 띠를 뚫는다. 그런 점은 안쪽으로 민다
    print("안쪽으로 돌린 점 %d," % out.sum(), end=" "); print("띠 밑으로 민 두피 %.1f mm" % (np.linalg.norm(hz["cap_v"] - was, axis=1).max() * 1e3)); np.savez(f, **hz)


if __name__ == "__main__":
    main()
