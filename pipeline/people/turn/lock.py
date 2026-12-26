#!/usr/bin/env python3
"""귀 밑으로 흘러내린 앞머리를 영상의 자리까지 앞으로 낸다.

실행: python3 pipeline/people/turn/lock.py <설정.json> <모형 폴더> <시험대 폴더>      (reseat.py와 pinna.py --skin 다음, 한 번. --paint를 붙이면 칠하기만 한다)

front.py가 만든 목 옆 머리의 앞면은 목에 붙은 자리에서 바깥 가장자리까지 거의 납작하게 이어진다. 영상에서는 머리 다발이 귓불 바로 밑에서 앞으로 둥글게 나와 목의 옆을 가린다.
그래서 옆에서 보면 모형의 머리카락이 5~18 mm 뒤에 있었고, 목이 더 드러나고 검은 틈이 보였다. 장마다 다발의 앞 가장자리를 읽어 높이마다 한 점(edge)을 풀고, 앞면이 그 점을 지나게 둥글린다.
새 형태에는 영상의 여러 장을 다시 비춰 칠한다. 돌아서 보이지 않은 쪽(인물의 오른쪽)은 정면에 가까운 장에서 보이는 만큼만 칠하고 나머지는 왼쪽을 뒤집어 쓴다.
설정: turn.lock = jobs 칠할 부분의 목록 [part, frames(다르게 쓸 때), box [[x, y, z 아래], [위]](mm), fade 네모의 가장자리에서 옅어지는 폭(mm), keep 정면을 보는 정도가 이 범위보다 크면 옛 그림을 둔다, only 영상에서 보인 자리만, near 머리띠의 앞 가장자리에서 이 거리(mm) 안만, blue 머리띠로 보는 파랑과 빨강의 차이, dim 가운데 밝기의 이 몫보다 어두우면 띠의 그늘로 본다]. part가 skin이면 두피(skin.png)를 칠한다, edge [[z, x, y]..] 다발의 앞 가장자리(mm. y가 null이면 그 높이에서는 옮기지 않는다), frames 쓰는 장, blur 색조와 잔결을 나누는 흐림(화소), behind 가려짐을 봐주는 깊이(mm), skin 이보다 붉으면 살로 보고 버린다, shade 세 색의 합이 이보다 어두우면 그늘진 머리카락으로 본다,
      mix 장이 바뀌는 자리를 섞는 폭(텍셀), patch 이 넓이(텍셀) 안에서는 같은 장을 고른다, sure 보이는 정도가 앞의 값이면 둘레의 색, 뒤의 값이면 영상의 색
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL, cams, frame, matte, proj, rot, signed
import conf
import light
import score
from paint import blur, texels
from under import off_ear


def shape(cfg, work):
    o = cfg["turn"]["lock"]; f = os.path.join(work, "hair.npz"); hz = dict(np.load(f, allow_pickle=True)); nc = cfg["turn"]["front"]["cols"]; V = hz["front.v"].astype(float).reshape(2, -1, nc, 3) * 1e3; st = lambda u: (lambda q: q * q * (3 - 2 * q))(np.clip(u, 0, 1)); most = 0
    for q in V:
        s = np.sign(q[..., 0].mean()); x = q[..., 0] * s; z = np.median(q[..., 2], 1); mv = np.zeros(len(q)); ex = np.zeros(len(q)); e = o["edge"]
        zz = [r[0] for r in e][::-1]; ex = np.interp(z, zz, [r[1] for r in e][::-1]); d = []
        for r in e: j = np.argmin(np.abs(z - r[0])); d.append(0 if r[2] is None else r[2] - np.interp(r[1], x[j], q[j, :, 1]))
        mv = np.interp(z, zz, d[::-1], left=0, right=0); a, b = x[:, :1], x[:, -1:]; ex = ex[:, None]; w = np.where(x < ex, st((x - a) / np.maximum(ex - a, 1)), st((b - x) / np.maximum(b - ex, 1))); q[..., 1] += mv[:, None] * w; most = max(most, np.abs(mv).max())
    print("앞으로 낸 거리 %.1f mm" % most); hz["front.v"] = (V / 1e3).reshape(-1, 3).astype(hz["front.v"].dtype); np.savez(f, **hz)


def paint(cfg, work, out, job):
    o = dict(cfg["turn"]["lock"], **job); g = o["part"]; P, T, UV, K, _ = score.load(cfg, work); hz = np.load(os.path.join(work, "hair.npz"), allow_pickle=True); tx = np.load(os.path.join(work, "tex.npz")); cam = np.load(os.path.join(out, cams(out)))["P"]; lt = light.Light(os.path.join(out, "light.npz")); gl = GL(); bald = g == "skin"
    V, F, U = (P, T[K == 0], UV[K == 0]) if bald else (hz[g + ".v"].astype(float), hz[g + ".t"], tx[g + ".uv"])
    f = os.path.join(work, "skin.png" if bald else "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; td, bc = texels(GL(n, n, 1), U, n); y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (V[F[t]] * w).sum(1); both = lambda q: np.concatenate([np.abs(q[:, :1]), q[:, 1:]], 1)      # 네모는 왼쪽에 적고 오른쪽에도 똑같이 쓴다
    if "box" in o: B_ = both(X) * 1e3; k = ((B_ > np.array(o["box"][0])) & (B_ < np.array(o["box"][1]))).all(1); y, x, t, w, X = y[k], x[k], t[k], w[k], X[k]
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); nn = np.zeros_like(V); [np.add.at(nn, F[:, c], fn) for c in range(3)]; N = (nn[F[t]] * w).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; lows, highs, ws = [], [], []
    for i in o["frames"]:
        p = cam[i]; a = frame(os.path.join(out, "f"), i); mt = matte(a)[2]; lo = blur(a, mt, o["blur"]); sd = signed(mt); Q = proj(P * 1e3, p); tid, b = gl.ids_of(Q, T); z = nd.maximum_filter(np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * b).sum(-1), 0), 3); bare = nd.binary_dilation((tid >= 0) & (K[np.maximum(tid, 0)] == 0), iterations=2).astype("f4")
        q = proj(X * 1e3, p); s = lambda v, r=1: nd.map_coordinates(v, [q[:, 1] - .5, q[:, 0] - .5], order=r, mode="nearest"); cs = np.abs((N @ rot(*p[:3]).T)[:, 1]); l_ = np.stack([s(lo[..., c]) for c in range(3)], 1); f_ = np.stack([s(a[..., c].astype("f4")) for c in range(3)], 1); red = (l_[:, 0] - l_[:, 1]) / np.maximum(l_[:, 1] - l_[:, 2], 4); lg = lt.gain(N, p, i, np.ones(len(X), bool))
        ok = (q[:, 2] < s(z, 0) + o["behind"]) & (s(sd) < -2)
        if bald: ok &= s(nd.binary_dilation(nd.gaussian_filter(a[..., 2] - a[..., 0].astype("f4"), 1.0) > o["blue"], iterations=4).astype("f4")) < .1      # 영상의 머리띠를 두피에 칠하지 않는다
        else: ok &= ((red < o["skin"]) | (l_.sum(1) < o["shade"])) & (s(bare) < .5)
        ws.append(np.where(ok, np.clip((cs - .15) / .85, 0, 1) ** 2, 0)); lows.append(l_ / lg); highs.append((f_ - l_) / lg)
    W, A, B = np.array(ws), np.array(lows), np.array(highs); best = W.max(0)
    lay = np.zeros((n, n), "f4"); lay[y, x] = 1; far = nd.gaussian_filter(lay, o["patch"]); G = np.stack([nd.gaussian_filter(np.bincount(y * n + x, w_, n * n).reshape(n, n), o["patch"])[y, x] / far[y, x] for w_ in W]); win = np.argmax(np.minimum(G, W * 4), 0); share = np.stack([nd.gaussian_filter(np.bincount(y * n + x, win == k, n * n).reshape(n, n), o["mix"])[y, x] * (W[k] > .01) for k in range(len(W))]); some = share.sum(0); share /= some + 1e-12      # 이웃한 자리는 같은 장을 고르게 해서, 여러 장의 가닥이 섞여 흐려지지 않게 한다
    col = ((A + B) * share[..., None]).sum(0); sure = np.clip((best - o["sure"][0]) / (o["sure"][1] - o["sure"][0]), 0, 1) * (some > 1e-3); left = X[:, 0] > 0; print("영상에서 읽은 몫: 왼쪽 %.2f, 오른쪽 %.2f" % ((sure[left] > .5).mean(), (sure[~left] > .5).mean()))
    if bald: lum = col.sum(1); sure[lum < o["dim"] * np.median(lum[sure > .8])] = 0      # 띠의 그늘진 가장자리가 두피에 묻지 않게 한다
    src = np.flatnonzero(left & (sure > .6)); r = np.flatnonzero(~left)
    if len(r) and len(src): dd, jj = cKDTree(X[src]).query(X[r] * [-1, 1, 1], k=4); c = col[src[jj]].mean(1); k = sure[r][:, None]; mirror = np.clip(1 - dd[:, 0] / .006, 0, 1); col[r] = col[r] * k + c * (1 - k); sure[r] = np.maximum(sure[r], mirror)
    v = np.flatnonzero(sure < 1); src = np.flatnonzero(sure > .8); dd, jj = cKDTree(X[src]).query(X[v], k=24); q = np.exp(-(dd / (dd[:, :1] + .002)) ** 2); q /= q.sum(1, keepdims=True); c = (col[src][jj] * q[..., None]).sum(1); old = img[y, x, :3]; c = c if bald else c * .5 + .5 * old[v] * np.median(c.mean(1)) / max(np.median(old[v].mean(1)), 1); col[v] = col[v] * sure[v, None] + c * (1 - sure[v, None])      # 어느 장에도 보이지 않는 자리(귀의 뒤, 다발의 속)
    st = lambda u: (lambda q: q * q * (3 - 2 * q))(np.clip(u, 0, 1)); amt = np.ones(len(X))
    if "keep" in o: f0 = -(N @ rot(*cam[0][:3]).T)[:, 1]; f0 = f0 * np.sign(np.median(f0[W[0] > .3])) if 0 in o["frames"] and (W[0] > .3).any() else np.abs(f0); amt *= 1 - st((f0 - o["keep"][0]) / (o["keep"][1] - o["keep"][0]))      # 정면의 큰 사진에서 이미 또렷하게 칠한 자리는 둔다
    if "box" in o: e = np.minimum(both(X) * 1e3 - np.array(o["box"][0]), np.array(o["box"][1]) - both(X) * 1e3).min(1); amt *= st(e / o["fade"]) * (1 if bald else sure > .5)
    if "near" in o: K_ = hz["knot.v"].reshape(-1, 8, 91 // cfg["hair"]["crown"]["strips"] + 1, 3)[:, 1].reshape(-1, 3); amt *= st((o["near"][1] - cKDTree(K_).query(X)[0] * 1e3) / (o["near"][1] - o["near"][0]))      # 머리띠의 앞 가장자리 둘레만
    if bald: red = (col[:, 0] - col[:, 1]) / np.maximum(col[:, 1] - col[:, 2], 4); amt *= np.maximum(off_ear(cfg, work, X * 1e3), st((1.15 - red) / .15) * (sure > .5)); k = (amt > .05) & (amt < .6) & (sure > .8); col *= np.median(old[k], 0) / np.maximum(np.median(col[k], 0), 1); print("둘레의 색에 맞춤", k.sum())
    if o.get("only"): amt *= st((sure - .3) / .5)
    amt = amt[:, None]; lay = np.zeros((n, n), bool); lay[y, x] = True; img[y, x, :3] = (old * (1 - amt) + col * amt).clip(0, 255); far, at = nd.distance_transform_edt(~lay, return_indices=True); e = (far > 0) & (far < 5) & (td < 0) & (img[..., 3] < 250); img[e, :3] = img[at[0][e], at[1][e], :3]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    c = conf.load(sys.argv[1])
    if "--paint" not in sys.argv: shape(c, sys.argv[2])
    for j in c["turn"]["lock"]["jobs"]:
        if not any(a.startswith("--job=") for a in sys.argv) or "--job=" + j["part"] in sys.argv: print("==", j["part"]); paint(c, sys.argv[2], sys.argv[3], j)
