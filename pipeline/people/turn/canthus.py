#!/usr/bin/env python3
"""눈꼬리 바깥의 굴곡을 매끈하게 잇는다.

실행: python3 pipeline/people/turn/canthus.py <설정.json> <머리의 폴더>      (lidpaint.py 앞에, 한 번)

눈꺼풀을 눈알에 맞춰 앞으로 옮기면(eyefit.py, reseat.py) 눈꼬리에서 살이 뒤로 8 mm 떨어졌다가 평평해진다. 영상에서는 눈꼬리에서 관자놀이까지 비스듬히 이어진다.
게임의 빛 아래에서는 이 절벽이 눈꼬리의 검은 세로 틈으로 보였다. 비스듬한 장에서 보이는 정점만 골라, 둘레의 살과 눈꺼풀의 끝선을 지나는 매끈한 면을 구하고, 그 면보다 꺼진 정점을 얼굴의 옆앞으로 올린다.
오른쪽은 바탕 메시에서 짝이 되는 정점을 같은 만큼 옮긴다.
설정: turn.canthus = frame(보이는 정점을 고르는 장), tip(왼쪽 눈꼬리의 자리, mm), way(올리는 방향), wide(눈꼬리에서 바깥으로 [고치기 시작하는, 다 고치는, 옅어지기 시작하는, 끝나는] 거리, mm), tall(위와 아래로 [다 고치는, 끝나는] 거리), ring(면을 구할 때 보는 둘레의 폭, mm), hide(눈알을 뚫은 정점 ids와 옮기는 거리 by, mm)
"""
import os
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from common import GL, proj
import conf
import pose
import score
from throat import preview_save

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["canthus"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; C = np.load(os.environ["CAM"])["P"][o["frame"]]; st = lambda q: (lambda z: z * z * (3 - 2 * z))(np.clip(q, 0, 1))
    way = np.array(o["way"], float); way /= np.linalg.norm(way); side = np.array([-way[1], way[0], 0]); tip = np.array(o["tip"], float); Z = 4; q = proj(P, C); at = proj(tip[None], C)[0]; box = at[:2] - 60; gl = GL(120 * Z, 120 * Z); tid, _ = gl.ids_of((q - [*box, 0]) * [Z, Z, 1], T[K < 3])
    F = T[K < 3][np.unique(tid[tid >= 0])]; F = F[np.isin(F[:, 0], T[K == 0])]; see = np.unique(F); X = P[see] - tip; a, b, h = X @ side, X[:, 2], X @ way
    g = o["wide"]; w = st((a - g[0]) / (g[1] - g[0])) * st((g[3] - a) / (g[3] - g[2])) * st((o["tall"][1] - np.abs(b)) / (o["tall"][1] - o["tall"][0])); near = (a > g[0] - o["ring"]) & (a < g[3] + o["ring"]) & (np.abs(b) < o["tall"][1] + o["ring"]); ring = near & (w < .02)
    A = np.stack([a, b], 1); _, k = np.unique(A[ring].round(1), axis=0, return_index=True); fit = RBFInterpolator(A[ring][k], h[ring][k], kernel="thin_plate_spline", smoothing=o["smooth"])(A); up = np.maximum(fit - h, 0) * w * (w > 0); print("둘레의 점 %d, 올린 점 %d, 최대 %.1f mm, 가운데 %.1f mm" % (len(k), (up > .1).sum(), up.max(), np.median(up[up > .1])))
    D = np.zeros_like(P)
    if o.get("hide"): D[np.array(o["hide"]["ids"])] = o["hide"]["by"]      # 눈머리에서 눈알을 뚫고 나온 눈꺼풀의 안쪽 면을 눈알 속으로 민다
    D[see] += up[:, None] * way; m = np.flatnonzero(np.abs(D).sum(1) > 0); d, i = cKDTree(P[m]).query(P); D[d < .05] = D[m[i[d < .05]]]      # 텍스처의 이음매에서 겹친 정점은 함께 옮긴다. 하나만 옮기면 골이 생긴다
    tp = pose.Tpl(os.path.join(HERE, "..", "..", "templates", "makehuman", "body-%s.npz" % cfg["name"])); body = np.unique(tp.f[tp.group == 0]); far, j = cKDTree(tp.v[body]).query(tp.v[body] * [-1, 1, 1]); hit = np.linalg.norm(D[body[j]], axis=1) > 0; print("짝의 어긋남 최대 %.2f mm" % (far[hit].max() * 1e3)); D[body[hit]] = D[body[j[hit]]] * [-1, 1, 1]; m = body[hit]; d, i = cKDTree(P[m]).query(P); D[d < .05] = D[m[i[d < .05]]]
    preview_save(cfg, work, P, P + D)


if __name__ == "__main__":
    main()
