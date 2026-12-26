#!/usr/bin/env python3
"""정면의 옆머리 윤곽을 맡은 반투명한 판(fringe.py)의 색을 게임에서 재서 사진에 맞춘다.

실행: CAM=<카메라.npz> python3 pipeline/people/turn/plate.py <설정.json> <머리 폴더> <영상을 푼 폴더> <glb 폴더> <게임의 정면 그림.png> <plate.npz> [--measure]

이 판은 시험대의 모형에 없어서 ingame.py의 되먹임을 받지 못했다. 흘러내린 머리보다 어두워서, 판이 끊긴 자리마다 뒤의 밝은 머리카락이 살색 조각으로 비쳤다.
얼굴의 자리로 사진과 게임의 그림을 겹치고, 판이 보이는 화소의 밝기를 높이의 칸마다 견준다. 색조는 건드리지 않는다.
색조까지 맞추자, 머리카락의 가장자리에 섞인 사진의 회색 배경을 따라가서 판이 보랏빛이 되었다. 값은 쌓인다. export.py가 색의 마지막에 곱한다.
설정: turn.plate = bins 높이의 칸 수, limit [어둡게, 밝게] 곱하는 값의 한계, step 한 번에 옮기는 몫, photo 정면 사진, rows [v0, v1, v2] 판이 쓰는 줄(왼쪽 판과 오른쪽 판의 경계 v1), cols [u0, u1]
"""
import os
import sys

import numpy as np
from PIL import Image

import common
import conf
import ingame
import preview
from common import nd
from paint import texels


LUM = np.array([.2126, .7152, .0722])


def place(cfg, head, pr, names, inv, z):
    """사진의 화소를 게임의 화소로 옮기는 2×3 행렬. 얼굴의 앞쪽 살이 같은 자리에 오게 돌리고 키운다."""
    M = np.array(cfg["ribbon"]["head"]["photo2frame"]); P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; q = pr["skin"]; tl = common.GL(512, 512, 1); s = np.nonzero(K == 0)[0]
    tb, wb = texels(tl, UV[s], 512); tg, wg = texels(tl, q["uv"][q["t"]], 512); y, x = np.nonzero((tb >= 0) & (tg >= 0)); X = (P[T[s][tb[y, x]]] * wb[y, x][..., None]).sum(1); k = (X[:, 2] > 1430) & (X[:, 1] < -20) & (x < 283); y, x, X = y[k], x[k], X[k]
    G = (z.project(z.pose(names, inv, q))[q["t"][tg[y, x]]] * wg[y, x][..., None]).sum(1)[:, :2]; V = common.proj(X, np.load(os.environ["CAM"])["P"][0])[:, :2]; V = (V - M[:, 2]) @ np.linalg.inv(M[:, :2]).T
    A, B = V - V.mean(0), G - G.mean(0); U, S, Vt = np.linalg.svd(A.T @ B); r = (U @ Vt).T * S.sum() / (A ** 2).sum(); return np.c_[r, G.mean(0) - r @ V.mean(0)]


def main():
    a = [q for q in sys.argv[1:] if not q.startswith("--")]; cfg = conf.load(a[0]); o = cfg["turn"]["plate"]; pr, names, inv = ingame.read_glb(os.path.join(a[3], "%s-day.glb" % cfg["name"])); z = ingame.Shot(a[4]); H = place(cfg, a[1], pr, names, inv, z)
    src = np.asarray(Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", o["photo"])).convert("RGB")).astype("f4") / 255; h, w = z.im.shape[:2]; yy, xx = np.mgrid[:h, :w]; I = np.linalg.inv(H[:, :2])
    s = np.sqrt(abs(np.linalg.det(I))); f = np.stack([nd.gaussian_filter(ingame.lin(src[..., i]), s * .5) for i in range(3)], -1); p = np.stack([xx + .5 - H[0, 2], yy + .5 - H[1, 2]], -1) @ I.T; photo = np.stack([nd.map_coordinates(f[..., i], [p[..., 1] - .5, p[..., 0] - .5], order=1, mode="nearest") for i in range(3)], -1)
    order = [k for k in ("skin", "hair", "cloth", "strand") if k in pr]; F, base, Q, own = [], 0, [], []
    for k in order: F.append(pr[k]["t"] + base); own += [k == "strand"] * len(pr[k]["t"]); base += len(pr[k]["v"]); Q.append(z.project(z.pose(names, inv, pr[k])))
    F, own, Q = np.concatenate(F), np.array(own), np.concatenate(Q); Q[:, 2] -= np.median(Q[:, 2]); U = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); gl = common.GL(w, h, 1)
    Q[np.unique(F[own]), 2] -= 5; tid, bc = gl.ids_of(Q, F, U, np.zeros(len(F), int)); on = (tid >= 0) & own[np.maximum(tid, 0)]; y, x = np.nonzero(on); uv = (U[tid[y, x]] * bc[y, x][..., None]).sum(1)      # 게임도 판을 앞으로 당겨 그린다
    al = np.asarray(Image.open(os.path.join(a[3], "%s-hair.png" % cfg["name"])).convert("RGBA"))[..., 3]; n = al.shape[0]; k = al[np.clip((uv[:, 1] * n).astype(int), 0, n - 1), np.clip((uv[:, 0] * n).astype(int), 0, n - 1)] > 128; k &= (uv[:, 1] > o["rows"][0]) & (uv[:, 1] < o["rows"][2]) & (uv[:, 0] > o["cols"][0] - .003); y, x, uv = y[k], x[k], uv[k]
    lb = ingame.lab(photo[y, x]); q = p[y, x]; hair = (lb[:, 2] > 14) & (lb[:, 0] > 10) & (q > 4).all(1) & (q[:, 0] < src.shape[1] - 4) & (q[:, 1] < src.shape[0] - 4); u0, u1 = o["cols"]; b = np.clip(((uv[:, 0] - u0) / (u1 - u0) * o["bins"]).astype(int), 0, o["bins"] - 1); side = (uv[:, 1] > o["rows"][1]).astype(int); G = np.zeros((2, o["bins"], 3)); W = np.zeros((2, o["bins"]))
    for i in (0, 1):
        for j in range(o["bins"]):
            m = (side == i) & (b == j); r = m & hair
            if r.sum() > 12: G[i, j] = np.log2(max(photo[y[r], x[r]].mean(0) @ LUM, 2e-3) / max(z.im[y[m], x[m]].mean(0) @ LUM, 2e-3)); W[i, j] = r.sum()
        c = nd.gaussian_filter1d(G[i] * W[i][:, None], 1.0, axis=0, mode="nearest") / np.maximum(nd.gaussian_filter1d(W[i], 1.0, mode="nearest"), 1e-6)[:, None]; seen = W[i] > 0
        print(("왼쪽", "오른쪽")[i], "판의 화소 %d, 사진/게임(초록)" % W[i].sum(), [round(float(2 ** G[i, j, 1]), 2) if seen[j] else None for j in range(o["bins"])]); G[i] = np.stack([np.interp(np.arange(o["bins"]), np.flatnonzero(seen), c[seen, e]) for e in range(3)], 1) if seen.any() else 0
    if "--measure" in sys.argv: return
    old = np.load(a[5])["gain"] if os.path.exists(a[5]) else 0; np.savez(a[5], gain=np.clip(old + G * o["step"], np.log2(o["limit"][0]), np.log2(o["limit"][1])).astype("f4"))


if __name__ == "__main__":
    main()
