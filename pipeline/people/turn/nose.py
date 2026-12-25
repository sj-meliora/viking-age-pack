#!/usr/bin/env python3
"""콧방울의 아래 가장자리를 영상의 콧구멍 자리로 옮긴다. 색을 입히기 전에 한다.

실행: python3 pipeline/people/turn/nose.py <설정.json> <모형 폴더>      (eyefit.py 다음)

특징점에는 콧구멍의 가장자리가 없어서, 형태를 맞춘 뒤에도 가장자리가 1~2 mm 높이 남는다. 그러면 콧구멍의 위쪽에 밝은 살이 띠로 드러나고
코 옆에 갈고리 같은 자국이 보인다. 설정에 적은 정점마다의 내림(mm)을 둘레로 매끄럽게 이어서 옮긴다. 0인 정점은 움직이지 않는 자리다.
"""
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from common import ROOT, os
import conf
import pose
from shape import sm


def move(cfg, work, scale=1.0, mid=0.0):
    """콧방울의 가장자리를 내린다. scale은 설정한 값의 배율(hollow.py와 axis.py가 나중에 조금 더 내릴 때 쓴다), mid는 코의 가운데 x(m)."""
    c = cfg["turn"]["nostril"].get("rim")
    if not c: return
    bz, hz = (dict(np.load(os.path.join(work, n))) for n in ("body_t.npz", "hair.npz")); V = bz["v"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); body = np.isin(np.arange(len(V)), tp.f[tp.group == 0])
    i = np.array([q[0] for q in c["down"]]); z = np.array([q[1] for q in c["down"]], float) / 1e3 * scale; f = RBFInterpolator(V[i], z, kernel="linear", smoothing=1e-4); r = c["reach"] / 1e3; D = np.zeros(len(V)); far = cKDTree(V[i[z > 0]])
    for g in (1, -1):
        X = (V - [mid, 0, 0]) * [g, 1, 1] + [mid, 0, 0]; d, _ = far.query(X); w = sm(1 - d / r) * body * sm((X[:, 0] - mid - .001) / .003); k = w > 0; D[k] = np.maximum(D[k], np.clip(f(X[k]), 0, None) * w[k])
    for n in {"v", "aim"} & set(bz): bz[n] = bz[n] - D[:, None] * [0, 0, 1]
    hz["cap_v"] = hz["cap_v"] - D[:, None] * [0, 0, 1]; np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz); print("콧방울: 정점 %d개를 옮김, 가장 큰 %.1f mm" % ((D > 1e-5).sum(), D.max() * 1e3))


def main():
    move(conf.load(sys.argv[1]), sys.argv[2])


if __name__ == "__main__":
    main()
