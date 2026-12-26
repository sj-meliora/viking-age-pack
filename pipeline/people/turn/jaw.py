#!/usr/bin/env python3
"""하관의 윤곽(귀 앞의 볼, 턱의 모서리, 턱 끝)을 정면 사진에서 읽은 선에 맞춘다.

실행: python3 pipeline/people/turn/jaw.py <설정.json> <모형 폴더> <시험대 폴더>      (pore.py 앞이나 뒤, 여러 번 해도 된다)

영상은 정면에서 한쪽 옆으로만 돈다. 그래서 한 번도 돌아서 보이지 않은 쪽은 귀와 볼이 사진보다 4 mm 바깥에 있었고, 보인 쪽은 턱의 모서리가 3 mm 깎여 있었다.
시험대의 얼굴선은 배경과 만나는 옆얼굴만 재고, 특징점 478개의 턱선은 얼굴마다 비슷하게 매끈한 선을 돌려주므로 둘 다 이 차이를 보지 못했다. 사용자가 "하관이
다른 사람으로 보인다"고 해서, 모형의 깊이가 끊기는 선을 사진에 겹쳐 보고 찾았다.
사진에서 눈으로 읽은 점(설정)을 이어 목표의 선을 만들고, 모형의 선이 거기에 닿을 때까지 가까운 살을 매끈하게 옮긴다. 눈, 코, 입은 멀어서 움직이지 않는다.
설정: turn.jaw = line 턱의 선 [사진의 화소], ear [화면 왼쪽 귀의 바깥선, 볼과 귀의 경계], inner 안쪽으로 옮김이 사라지는 거리(mm), outer 바깥쪽, limit 한계(mm), rounds 되풀이
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import conf  # noqa: E402
import pose  # noqa: E402
from common import GL, proj, cams  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
smooth = lambda t: (lambda u: u * u * (3 - 2 * u))(np.clip(t, 0, 1))


def resample(p, step):
    p = np.asarray(p, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; t = np.linspace(0, s[-1], int(s[-1] / step) + 1); q = np.stack([np.interp(t, s, p[:, i]) for i in (0, 1)], 1); return np.stack([nd.gaussian_filter1d(q[:, i], 3, mode="nearest") for i in (0, 1)], 1)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["jaw"]; bz = dict(np.load(os.path.join(work, "body_t.npz"))); hz = dict(np.load(os.path.join(work, "hair.npz"), allow_pickle=True))
    cam = np.load(os.path.join(out, cams(out)) if "CAM" not in os.environ else os.environ["CAM"])["P"][0]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); Mi = np.linalg.inv(M[:, :2]); mm = cam[3] / M[0, 0]; w, h = Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).size
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); F = tp.f[tp.group == 0]; F = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]]) if F.shape[1] == 4 else F
    key = "cap_v" if "cap_v" in hz and len(hz["cap_v"]) == len(bz["v"]) else None; V = (hz[key] if key else bz["v"]).astype(float) * 1e3; F = F[V[F][..., 2].min(1) > 1300]; gl = GL(w, h); D = np.zeros_like(V); E = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); deg = np.bincount(E.ravel(), minlength=len(V))

    def at(X): q = proj(X, cam); return np.concatenate([(q[:, :2] - M[:, 2]) @ Mi.T, q[:, 2:]], 1)
    J = resample(o["line"], 5); n = np.gradient(J, axis=0); n = np.stack([n[:, 1], -n[:, 0]], 1); n /= np.linalg.norm(n, axis=1, keepdims=True); n *= np.sign((n * (J - [np.mean(o["line"], 0)[0], J[:, 1].min()])).sum(1))[:, None]      # 바깥을 보는 쪽
    ear, edge = (np.array(q, float) for q in o["ear"]); ys = np.arange(ear[0, 1], ear[-1, 1]); goal = np.interp(ys, ear[:, 1], ear[:, 0]); T = np.arange(-45, 46)
    for r in range(o["rounds"] + 1):
        Q = at(V + D); tid, bw = gl.ids_of(np.c_[Q[:, :2], Q[:, 2]], F); dep = np.where(tid >= 0, (Q[F[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), 1e4); rim = (nd.maximum_filter(dep, 3) - dep > 4) & (tid >= 0)
        # 귀: 줄마다 가장 바깥의 살. 턱: 목표의 선에서 바깥과 안쪽으로 훑어 만나는 선. 이웃한 자리와 이어지는 것을 고른다
        on = tid[ys.astype(int)] >= 0; e = nd.gaussian_filter1d(goal - np.argmax(on, 1), 10, mode="nearest")
        P = J[:, None] + T[None, :, None] * n[:, None]; hit = rim[P[..., 1].astype(int), P[..., 0].astype(int)] | rim[P[..., 1].astype(int), np.minimum(P[..., 0].astype(int) + 1, w - 1)]; C = np.where(hit, 0, 12.0) + .02 * np.abs(T); B = C[0].copy(); back = []
        for i in range(1, len(J)): c = B[None] + 1.5 * np.abs(T[:, None] - T[None]); k = c.argmin(1); back.append(k); B = c[np.arange(len(T)), k] + C[i]
        k = [int(B.argmin())]
        for b in back[::-1]: k.append(int(b[k[-1]]))
        k = np.array(k[::-1]); t = T[k].astype(float); ok = hit[np.arange(len(J)), k]; t = np.interp(np.arange(len(J)), np.flatnonzero(ok), t[ok]); t = nd.gaussian_filter1d(t, 3, mode="nearest"); now = J + t[:, None] * n
        print("%d번째: 턱선의 어긋남(mm) 가운데 %.2f, 가장 큰 %.2f, 귀 %.2f / %.2f, 못 찾은 몫 %.2f" % (r, np.median(np.abs(t)) / mm, np.abs(t).max() / mm, np.median(np.abs(e)) / mm, np.abs(e).max() / mm, 1 - ok.mean()))
        if r == o["rounds"]: break
        ex = np.interp(ys, edge[:, 1], edge[:, 0]); S = np.concatenate([np.stack([ex - e, ys], 1)[::5], now]); Nn = np.concatenate([np.tile([-1.0, 0.0], (len(ys[::5]), 1)), n]); dl = np.concatenate([np.stack([e, e * 0], 1)[::5], -t[:, None] * n]); isear = np.r_[np.ones(len(ys[::5]), bool), np.zeros(len(now), bool)]
        g = dep[np.clip(S[:, 1].astype(int), 0, h - 1), np.clip((S - 4 * Nn)[:, 0].astype(int), 0, w - 1)]; g = np.where(g > 5e3, np.median(g[g < 5e3]), g); g = nd.gaussian_filter1d(g, 4, mode="nearest")
        d, i = cKDTree(S).query(Q[:, :2], k=12); a = np.exp(-(d / (d[:, :1] + 6)) ** 2 * 1.5); a /= a.sum(1, keepdims=True); mv = (dl[i] * a[..., None]).sum(1); s = ((-(Q[:, None, :2] - S[i]) * Nn[i]).sum(-1) * a).sum(1) / mm; gd = (g[i] * a).sum(1); ie = (isear[i] * a).sum(1)
        far = d[:, 0] / mm; wgt = np.where(s > 0, 1 - smooth(far / o["inner"]), np.maximum(1 - smooth(far / o["outer"]), ie * (1 - smooth(far / 45)))) * (1 - smooth((Q[:, 2] - gd - 45) / 45)); D += np.stack([mv[:, 0], 0 * mv[:, 0], -mv[:, 1]], 1) / mm * wgt[:, None]
        for _ in range(o.get("smooth", 2)):                  # 이웃한 정점과 고르게: 턱 모서리가 각지지 않는다
            for u, v in ((D, deg),): z = np.zeros_like(u); np.add.at(z, E[:, 0], u[E[:, 1]]); np.add.at(z, E[:, 1], u[E[:, 0]]); D = np.where(v[:, None] > 0, .5 * u + .5 * z / np.maximum(v, 1)[:, None], u)
        L_ = np.linalg.norm(D, axis=1, keepdims=True); D *= np.minimum(1, o["limit"] / np.maximum(L_, 1e-6))
    print("가장 많이 옮긴 거리 %.1f mm, 0.3 mm 넘게 옮긴 정점 %d" % (np.linalg.norm(D, axis=1).max(), (np.linalg.norm(D, axis=1) > .3).sum()))
    for nm in {"v", "aim"} & set(bz): bz[nm] = bz[nm] + D[: len(bz[nm])] / 1e3
    if key: hz[key] = hz[key] + D / 1e3
    near = np.unique(F); tr = cKDTree(V[near])                # 살에 붙은 머리카락도 함께 옮겨서 귀 뒤에 틈이 벌어지지 않게 한다
    for nm in [q for q in hz if q.endswith(".v") and q != "lash.v"]:
        X = hz[nm].astype(float) * 1e3; d, i = tr.query(X, k=6); a = np.exp(-(d / 6) ** 2) + 1e-9; hz[nm] = ((X + (D[near[i]] * a[..., None]).sum(1) / a.sum(1, keepdims=True) * np.exp(-(d[:, :1] / o.get("hair", 14)) ** 2)) / 1e3).astype(hz[nm].dtype)
    np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz)


if __name__ == "__main__":
    main()
