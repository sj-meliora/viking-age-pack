#!/usr/bin/env python3
"""영상의 마지막 몇 장의 카메라를 다시 푼다. settle.py는 앞뒤의 장을 함께 보고 풀기 때문에, 뒤가 없는 마지막 장들에서 각도와 크기가 밀린다.

실행: python3 pipeline/people/turn/tail.py <설정.json> <모형 폴더> <시험대 폴더>      (settle.py 다음)

믿을 만한 장(turn.tail)에서 얼굴 겉면의 점을 잡고, 그 점을 다음 장으로 하나씩 따라간 다음, 따라간 자리에 맞는 카메라를 장마다 따로 푼다.
"""
import sys

import cv2
import numpy as np
from PIL import Image
from scipy.optimize import least_squares

from common import GL, ROOT, cams, frame, os, proj
import conf
import pose


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; k = cfg["turn"].get("tail")
    if not k: return
    f = os.path.join(out, "settled.npz"); d = dict(np.load(f)); P = d["P"]; fd = os.path.join(out, "f"); tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); V = np.load(os.path.join(work, "body_t.npz"))["v"]; T = tp.tris[tp.tri_group == 0]
    Q = proj(V * 1e3, P[k]); tid, bc = GL().ids_of(Q, T); y, x = np.mgrid[4:716:7, 4:1276:7]; y, x = y.ravel(), x.ravel(); on = tid[y, x] >= 0; y, x = y[on], x[on]; t = T[tid[y, x]]; X = (V[t] * bc[y, x][..., None]).sum(1); u = V[t][:, :, 2].min(1) > 1.44; X, x, y = X[u], x[u], y[u]
    gray = lambda i: cv2.cvtColor(np.asarray(frame(fd, i)).astype("u1"), cv2.COLOR_RGB2GRAY); a = gray(k); q = np.stack([x, y], 1).astype("f4")[:, None]; ok = np.ones(len(q), bool); base = proj(X * 1e3, P[k])[:, :2]; p = P[k].copy()
    for i in range(k + 1, len(P)):
        b = gray(i); n, s, _ = cv2.calcOpticalFlowPyrLK(a, b, q, None, winSize=(21, 21), maxLevel=2); r, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, n, None, winSize=(21, 21), maxLevel=2); ok &= (s.ravel() > 0) & (np.linalg.norm((r - q)[:, 0], axis=1) < .4); q, a = n, b; g = q[ok][:, 0] - np.stack([x, y], 1)[ok] + base[ok]
        s_ = np.array([.01, .01, .01, .01, 1, 1]); res = lambda v: np.concatenate([(proj(X[ok] * 1e3, p + v * s_)[:, :2] - g).ravel(), v * .3]); v = least_squares(res, np.zeros(6), loss="soft_l1", f_scale=.5).x; p = p + v * s_; e = np.abs(res(v * 0 + v)[:-6]); P[i] = p
        if i % 4 == 3 or i == len(P) - 1: print("장 %d: 점 %d개, 남은 차이 %.2f 화소, 각도 %.1f, 크기 %.3f" % (i, ok.sum(), np.median(e), np.degrees(p[0]), p[3]))
    d["P"] = P; np.savez(f, **d)


if __name__ == "__main__":
    main()
