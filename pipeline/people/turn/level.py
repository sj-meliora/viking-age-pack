#!/usr/bin/env python3
"""칠한 색과 영상의 색이 넓은 자리에서 다른 만큼을 그림에 되먹인다. 가는 결과 무늬는 그대로 둔다.

실행: python3 pipeline/people/turn/level.py <설정.json> <모형 폴더> <시험대 폴더>   [--only=hair] [--near]   (grain.py 뒤, mirror.py 앞. mirror.py 뒤에는 --only=hair로만 한 번 더 돌린다. 살까지 돌리면 스치듯 본 오른쪽 귀를 다시 흐린다)

장마다 영상의 빛을 비춰 그린 모형과 영상을 넓게 번지게 하고(blur 화소) 그 비율을 잰다. 비율을 그림의 자리로 옮겨 모든 장의 평균을 내고, 그만큼
그림에 곱한다. 빛을 떼어 낸 모델(light.npz)이 설명하지 못하고 남은 밝기의 차이가 여기서 줄어든다. 눈과 속눈썹은 건드리지 않는다.
설정: turn.level = frames(시작, 끝, 간격), blur(화소), grid(되먹일 그림의 격자), smooth(격자 칸), see(이보다 비스듬히 본 화소는 쓰지 않는다), most(한 번에 바꾸는 가장 큰 비율), edge(윤곽에서 이만큼의 화소는 배경이 섞일 수 있어 쓰지 않는다), passes(되풀이), low(이 높이(mm)의 아래에서는 되먹이지 않고, 위로 가며 서서히 되먹인다. 목은 머리카락과 만나는 자리가 영상과 어긋나서 뺀다)
--near: turn.level.near에 적은 자리의 살만 되먹인다. 모양을 옮긴 뒤(axis.py)에 색이 어긋난 코 둘레에 쓴다. near의 값은 위의 값을 덮어쓴다. center와 radius는 앞에서 본 타원(mm, 가로와 높이), fade는 가장자리에서 옅어지는 몫, front는 이보다 앞(mm)에 있는 살만
"""
import sys

import numpy as np
from PIL import Image

from common import GL, cams, frame, matte, nd, os, proj
import conf
import eyes
import light
import score


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["level"]; P, T, UV, K, e = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); Nv = score.normals(P, T); Nf = Nv.mean(1); Nf /= np.linalg.norm(Nf, axis=1)[:, None] + 1e-9
    lt = light.Light(os.path.join(out, "light.npz")); gz = eyes.gaze(out); Nv[K < 1] = light.even(cfg, work, P, T[K < 1]); fd = os.path.join(out, "f"); from pose import Tpl  # noqa: F401
    img = {n: np.asarray(Image.open(os.path.join(work, n + ".png")).convert("RGBA")).astype("f4") for n in ("skin", "hair", "cloth")}; mark = img["skin"][..., 3] > 200; n0 = o["grid"]; keep = {n: img[n].copy() for n in ("skin", "hair")}
    from common import rot
    near = "--near" in sys.argv; Z = None
    if near:
        o = {**o, **o["near"]}; n0 = o["grid"]; us = UV[K < 1]; g2 = GL(n0, n0, 1); td, bc = g2.ids_of(np.concatenate([us.reshape(-1, 2) * n0, np.zeros((us.size // 2, 1))], 1), np.arange(len(us) * 3).reshape(-1, 3)); X = (P[T[K < 1]][np.maximum(td, 0)] * bc[..., None]).sum(2) * 1e3
        d = np.hypot((X[..., 0] - o["center"][0]) / o["radius"][0], (X[..., 2] - o["center"][1]) / o["radius"][1]); Z = np.clip((1 - d) / o["fade"], 0, 1) * (td >= 0) * np.clip((o["front"] - X[..., 1]) / 8, 0, 1); Z = Z * Z * (3 - 2 * Z)
    if near: gl = GL()                                       # 화면이 둘이면 나중에 연 쪽이 쓰이므로 다시 연다
    for turn in range(o["passes"]):
        for n in img:
            a = img[n].copy(); a[..., 3] = a[..., 3] if n == "hair" else 255; gl.texture(n, a.clip(0, 255).astype("u1"))
        S = {n: np.zeros((n0 * n0, 3)) for n in keep}; W = {n: np.zeros(n0 * n0) for n in keep}; left = []; only = [a[7:] for a in sys.argv if a.startswith("--only=")] or (["skin"] if near else ["skin", "hair"])
        for i in range(*o["frames"]):
            p = cam[i]; Q = proj(P * 1e3, p); a = frame(fd, i).astype("f4"); m0 = score.solid(matte(a)[2]); im, _ = gl.shade(Q, T, UV, K, eye=e, **({} if gz is None else {"gaze": tuple(gz[i])})); tid, bc = gl.ids_of(Q, T); y, x = np.nonzero(tid >= 0); t = tid[y, x]; w = bc[y, x][..., None]
            q = (Nv[t] * w).sum(1); q /= np.linalg.norm(q, axis=1)[:, None] + 1e-9; uv = (UV[t] * w).sum(1).clip(0, .9999); u = (uv * mark.shape[0]).astype(int); im = np.array(im, "f4"); im[y, x] = (im[y, x] * np.where((K[t] < 2)[:, None], lt.gain(q, p, i, (K[t] == 1) | mark[u[:, 1], u[:, 0]]), 1)).clip(0, 255); kk = np.where(tid >= 0, K[np.maximum(tid, 0)], -1)
            full = np.zeros(tid.shape + (2,), int); full[y, x] = (uv * n0).astype(int); see = np.zeros(tid.shape, "f4"); see[y, x] = np.abs((Nf[t] * rot(*p[:3])[1]).sum(1)); hi = np.zeros(tid.shape, "f4"); hi[y, x] = (P[T[t]] * w).sum(1)[:, 2] * 1e3
            for n, c in (("skin", 0), ("hair", 1)):
                if n not in only: continue
                m = nd.binary_erosion(m0 & (kk == c), iterations=o["edge"][n]); f = m.astype("f4"); den = np.maximum(nd.gaussian_filter(f, o["blur"]), 1e-3); lp = lambda v: np.stack([nd.gaussian_filter(v[..., j] * f, o["blur"]) / den for j in range(3)], -1); r = ((lp(a) + 6) / (lp(im) + 6)); k = m & (see > o["see"])
                z0, z1 = o["low"][n]; ramp = np.clip((hi[k] - z0) / (z1 - z0), 0, 1); g = full[k]; s = g[:, 1] * n0 + g[:, 0]; ww = see[k]; W[n] += np.bincount(s, ww, n0 * n0); left.append(np.abs(np.log(r[k])).mean())
                for j in range(3): S[n][:, j] += np.bincount(s, ww * ramp * np.log(r[k][:, j]), n0 * n0)
        print("%d번째: 넓은 자리의 남은 차이 평균 %.1f%%" % (turn + 1, 100 * np.mean(left)))
        for n in only:
            w = W[n].reshape(n0, n0); q = S[n].reshape(n0, n0, 3); d = nd.gaussian_filter(np.minimum(w, w[w > 0].mean()), o["smooth"]); c = np.minimum(w, w[w > 0].mean()) / np.maximum(w, 1e-6); h = np.stack([nd.gaussian_filter(q[..., j] * c, o["smooth"]) / np.maximum(d, 1e-6) for j in range(3)], -1); h *= np.clip(d / (.15 * np.median(d[w > 0])), 0, 1)[..., None]
            if Z is not None: h *= nd.maximum_filter(Z, 3)[..., None]
            z = img[n].shape[0] / n0; G = np.exp(np.stack([nd.zoom(h[..., j], z, order=1, grid_mode=True, mode="nearest") for j in range(3)], -1).clip(-o["most"], o["most"])); a = cfg["atlas"]["skin"]
            if n == "skin": b = [int(round(v * img[n].shape[0] / a["size"])) for v in a["eye"]]; G[b[1]:b[1] + b[2], b[0]:b[0] + b[2]] = 1      # 눈
            img[n][..., :3] = (img[n][..., :3] * G).clip(0, 255)
    for n in keep:
        Image.fromarray(img[n].round().astype("u1")).save(os.path.join(work, n + ".png")); r = img[n][..., :3].mean(-1) / np.maximum(keep[n][..., :3].mean(-1), 1); print("%s: 밝기를 바꾼 비율 5%%~95%%: %.2f~%.2f" % (n, *np.percentile(r[keep[n][..., :3].mean(-1) > 20], [5, 95])))


if __name__ == "__main__":
    main()
