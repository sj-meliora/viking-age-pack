#!/usr/bin/env python3
"""윗눈꺼풀을 비스듬한 장면에서 다시 칠한다.

실행: python3 pipeline/people/turn/lidpaint.py <설정.json> <머리의 폴더> <시험대 폴더>      (tuck.py 뒤, 한 번)

쌍꺼풀 밑의 눈꺼풀은 정면에서 거의 옆으로 누워 있어서, 정면의 큰 사진으로 칠하면 속눈썹의 그림자가 길게 늘어나 줄무늬가 된다. 44도에서 보면 그 줄무늬가 드러나 눈매가 달라 보였다.
그래서 정면의 색을 눈꺼풀을 따라 옆으로만 고르게 펴고, 이 자리가 바로 보이는 영상의 비스듬한 장면에서 읽은 색을 조금 섞는다. 영상의 색으로 모두 바꾸면 눈머리 쪽의 그늘까지 옮겨져서 정면의 눈꺼풀이 어두워진다. 인물의 오른눈은 그런 장면이 없어서 좌우로 짝이 되는 정점을 따라 왼눈의 색을 옮기고, 둘레의 밝기에만 맞춘다.
설정: turn.lidpaint = frames(색을 읽는 장들), frame(네모를 그린 장), crease와 hem(그 장의 화소로 적은 쌍꺼풀의 선과 눈꺼풀의 끝선, 눈머리에서 눈꼬리로), fade(가장자리에서 옅어지는 폭, 화소), corner와 corner_fade(눈꼬리에서 둘레의 살색으로 메우는 여러모꼴과 그 폭), corner_soft(둘레의 색을 읽는 거리, mm), corner_keep(원래의 그늘을 남기는 몫), blur(화소), deep(눈알의 가운데에서 이보다 먼 살은 빼는 거리, mm), along과 across(정면의 색을 펴는 폭. 눈꺼풀을 따라 mm, 쌍꺼풀에서 끝선까지의 몫), video(영상의 색을 섞는 몫)
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

from common import GL, cams, frame, nd, proj, rot
import conf
import light
import pose
import score
from paint import texels

HERE = os.path.dirname(os.path.abspath(__file__))


def inside(q, pts, fade, Z=8):
    """화소로 적은 여러모꼴 안이면 1. 가장자리에서 fade 화소에 걸쳐 옅어진다."""
    pts = np.array(pts, float); lo = pts.min(0) - 6; size = np.ceil((pts.max(0) + 6 - lo) * Z).astype(int); m = Image.new("L", tuple(size)); ImageDraw.Draw(m).polygon([tuple(v) for v in (pts - lo) * Z], fill=255)
    r = (q - lo) * Z; v = nd.map_coordinates(np.minimum(nd.distance_transform_edt(np.asarray(m) > 127) / Z / fade, 1), [r[:, 1], r[:, 0]], order=1, mode="constant"); return v * v * (3 - 2 * v)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["lidpaint"]; P, T, UV, K, _ = score.load(cfg, work); cam = np.load(os.environ["CAM"] if "CAM" in os.environ else os.path.join(out, cams(out)))["P"]; lt = light.Light(os.path.join(out, "light.npz")); gl = GL()
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype(float); n = img.shape[0]; ball = K >= 3; F, U = T[K == 0], UV[K == 0]
    mid = np.array([(lambda q: (q.min(0) + q.max(0)) / 2)((lambda q: q[q[:, 0] * s > 0])(P[np.unique(T[ball])])) for s in (1, -1)])
    td, bc = texels(GL(n, n, 1), U, n); y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (P[F[t]] * w).sum(1); near = (np.linalg.norm(X[:, None] - mid[None], axis=2).min(1) < o["deep"] / 1e3); y, x, t, w, X = y[near], x[near], t[near], w[near], X[near]
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); nn = np.zeros_like(P); [np.add.at(nn, F[:, c], fn) for c in range(3)]; N = (nn[F[t]] * w).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    # 오른눈의 텍셀은 바탕 메시에서 좌우로 짝이 되는 정점을 따라 왼눈의 자리로 옮겨서 읽는다
    left = X[:, 0] > 0; tp = pose.Tpl(os.path.join(HERE, "..", "..", "templates", "makehuman", "body-%s.npz" % cfg["name"])); M = np.arange(len(P)); body = np.unique(tp.f[tp.group == 0]); far, j = cKDTree(tp.v[body]).query(tp.v[body] * [-1, 1, 1]); M[body] = body[j]; R = ~left; tw = M[F[t[R]]]; print("짝의 어긋남 최대 %.2f mm" % (far[np.isin(body, tw)].max() * 1e3)); X = X.copy(); N = N.copy(); X[R] = (P[tw] * w[R]).sum(1); N[R] = (nn[tw] * w[R]).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    q = proj(X * 1e3, cam[o["frame"]])[:, :2]; amt = inside(q, o["crease"] + o["hem"][::-1], o["fade"]); tail = inside(q, o["corner"], o["corner_fade"]) if "corner" in o else np.zeros(len(X)); c_ = np.array(o["corner"], float); ring = inside(q, (c_ - c_.mean(0)) * 1.35 + c_.mean(0), 1.0)
    col, wt = np.zeros((len(X), 3)), np.zeros(len(X))
    for i in o["frames"]:
        p = cam[i]; a = nd.gaussian_filter(frame(os.path.join(out, "f"), i).astype(float), (o["blur"], o["blur"], 0)); Q = proj(X * 1e3, p); G = proj(P * 1e3, p); tid, b = gl.ids_of(G, T); z = nd.maximum_filter(np.where(tid >= 0, (G[T[np.maximum(tid, 0)], 2] * b).sum(-1), 0), 3); see = (Q[:, 2] < nd.map_coordinates(z, [Q[:, 1] - .5, Q[:, 0] - .5], order=0) + 2.5) * np.clip((np.abs((N @ rot(*p[:3]).T)[:, 1]) - .15) / .4, 0, 1)
        v = np.stack([nd.map_coordinates(a[..., c], [Q[:, 1] - .5, Q[:, 0] - .5], order=1) for c in range(3)], 1) / lt.gain(N, p, i, np.ones(len(X), bool)); col += v * see[:, None]; wt += see
    seen = np.clip(wt / len(o["frames"]) / .3, 0, 1); amt, tail = amt * seen, tail * seen; col /= np.maximum(wt, 1e-6)[:, None]; old = img[y, x, :3]
    # 정면의 색은 눈꺼풀을 따라 옆으로만 고르게 편다: 쌍꺼풀에서 끝선까지의 밝기 변화는 남고, 세로로 늘어난 속눈썹 줄무늬만 없어진다
    far = lambda c: cKDTree(np.stack([np.interp(np.linspace(0, len(c) - 1, 400), np.arange(len(c)), np.array(c, float)[:, k]) for k in (0, 1)], 1)).query(q)[0]; dc, dh = far(o["crease"]), far(o["hem"]); g = np.stack([q[:, 0] / cam[o["frame"]][3] / o["along"], dc / (dc + dh + 1e-6) / o["across"]], 1)
    for name, s in (("왼눈", left), ("오른눈", ~left)):
        i, u = np.flatnonzero(s & (amt > 0)), np.flatnonzero(s & (amt > .3)); w_ = np.exp(-((g[i][:, None] - g[u][None]) ** 2).sum(2) / 2); even = (w_[..., None] * old[u][None]).sum(1) / (w_.sum(1)[:, None] + 1e-9); k = np.median(even, 0) / np.maximum(np.median(col[i], 0), 1); print("%s: 바꾸는 텍셀 %d, 영상의 색에 곱한 배율 %s" % (name, len(u), k.round(2))); col[i] = even * (1 - o["video"]) + col[i] * k * o["video"]
    new = old * (1 - amt[:, None]) + col * amt[:, None]
    # 눈꼬리: 정면의 사진에서 옆으로 뻗은 속눈썹이 살에 찍혀, 비스듬히 보면 검은 얼룩이 된다. 둘레의 살색으로 메우고 그늘만 옅게 남긴다
    for name, s in (("왼눈", left), ("오른눈", ~left)):
        i, e = np.flatnonzero(s & (tail > 0)), np.flatnonzero(s & (tail < .02) & (ring > .5))
        if not len(i) or not len(e): continue
        L_ = new[e].sum(1); e = e[L_ > np.percentile(L_, 30)]; d2 = ((X[i][:, None] - X[e][None]) ** 2).sum(2) * 1e6; w_ = np.exp(-(d2 - d2.min(1, keepdims=True)) / 2 / o["corner_soft"] ** 2); fill = (w_[..., None] * new[e][None]).sum(1) / w_.sum(1)[:, None]; k = tail[i][:, None] * (1 - o["corner_keep"]); print("%s의 눈꼬리: 메우는 텍셀 %d" % (name, (tail[i] > .5).sum())); new[i] = new[i] * (1 - k) + fill * k
    img[y, x, :3] = new; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)
    h = np.zeros((n, n), "f4"); h[y, x] = np.maximum(amt, tail); np.savez_compressed(os.path.join(work, "lidmask.npz"), m=(h * 255).round().astype("u1"))


if __name__ == "__main__":
    main()
