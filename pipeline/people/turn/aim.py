#!/usr/bin/env python3
"""장마다 카메라를 다시 푼다. 형태와 색은 그대로 두고, 색을 입혀 그린 모형이 실제 장과 겹치도록 한 장씩 따로 맞춘다.

실행: python3 pipeline/people/turn/aim.py <설정.json> <모형 폴더> <시험대 폴더> [--from=0 --to=240 --step=1 --part=이름] [--join]      (paint.py 다음)

settle.py는 카메라를 40장 간격으로만 고쳐서, 몇 장 사이에 생긴 어긋남(20도 둘레에서 3도)을 고치지 못했다. 그린 그림에서 실제 장까지의
어긋남(광학 흐름)과 윤곽의 거리를 카메라의 여섯 값으로 푼다. --part로 나눠 돌리고, --join으로 합쳐 settled.npz를 고쳐 쓴다
"""
import glob
import json
import sys

import cv2
import numpy as np
from PIL import Image

from common import GL, H, W, cams, edge, frame, matte, nd, os, proj, signed
import conf
from score import load

US = np.array([.01, .01, .01, .01, 1, 1])


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; opt = dict(x[2:].split("=") if "=" in x else (x[2:], "1") for x in sys.argv[4:]); src = os.path.join(out, cams(out)); cam = np.load(src)["P"].copy()
    if "join" in opt:
        z = dict(np.load(src)); n = 0; bad = []
        for f in sorted(glob.glob(os.path.join(out, "aim-*.npz"))): q = np.load(f); z["P"][q["i"]] = q["P"]; n += len(q["i"]); bad.append(q["r"]); os.remove(f)
        p0 = z["P"].copy(); z["P"] = nd.gaussian_filter1d(p0, float(opt.get("smooth", .8)), axis=0, mode="nearest"); r = np.concatenate(bad); print("장 %d | 어긋남 %.2f -> %.2f 화소 | 고르게 한 옮김 %.2f도" % (n, np.median(r[:, 0]), np.median(r[:, 1]), np.degrees(np.abs(z["P"] - p0)[:, :3]).max())); np.savez(os.path.join(out, "settled.npz"), **z); return
    P, T, UV, K, e = load(cfg, work); gl = GL(); fd = os.path.join(out, "f")
    for n, f in (("skin", "skin.png"), ("hair", "hair.png"), ("cloth", "cloth.png")):
        a = np.asarray(Image.open(os.path.join(work, f)).convert("RGBA")).copy()
        if n != "hair": a[..., 3] = 255
        gl.texture(n, a)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); dis.setFinestScale(0); rg = np.random.default_rng(0); I = np.arange(int(opt.get("from", 0)), int(opt.get("to", len(cam))), int(opt.get("step", 1))); res = []; new = []
    def even(g, m):                                          # 밝기의 넓은 차이를 빼고 결만 견준다
        g = g.astype("f4"); w = nd.gaussian_filter(m.astype("f4"), 12) + 1e-3; mu = nd.gaussian_filter(g * m, 12) / w; sd = np.sqrt(nd.gaussian_filter((g - mu) ** 2 * m, 12) / w) + 4; return np.where(m, (128 + 40 * (g - mu) / sd), 128).clip(0, 255).astype("u1")
    for i in I:
        p = cam[i].copy(); a = frame(fd, i); _, rb, m0 = matte(a); s0 = signed(m0); r01 = []
        for it in range(int(opt.get("rounds", 4))):
            Q = proj(P * 1e3, p); im, m1 = gl.shade(Q, T, UV, K, eye=e); tid, bc = gl.ids_of(Q, T); m = tid >= 0; t = np.maximum(tid, 0); X = np.einsum("hwk,hwkc->hwc", bc, P[T[t]]).astype("f4") * 1e3; kd = np.where(m, K[t], -1); both = m & m0 & (X[..., 2] > 1425)
            g0, g1 = (even(cv2.cvtColor(v.clip(0, 255).astype("u1"), cv2.COLOR_RGB2GRAY), both) for v in (im.astype("f4"), a)); bx = np.s_[30:H - 10, max(0, int(p[4]) - 300):int(p[4]) + 300]; f = np.zeros((H, W, 2), "f4"); f[bx] = dis.calc(g0[bx].copy(), g1[bx].copy(), None)
            gx = nd.uniform_filter(cv2.Sobel(g1.astype("f4"), cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(g1.astype("f4"), cv2.CV_32F, 0, 1) ** 2, 9); ok = nd.binary_erosion(both, iterations=7) & (np.linalg.norm(f, axis=-1) < 30) & (gx > np.percentile(gx[both], 30)) & (kd < 3); y, x = np.nonzero(ok); k = rg.permutation(len(y))[:6000]; y, x = y[k], x[k]
            Xs = X[y, x].astype(float); r = f[y, x].astype(float); base = proj(Xs, p)[:, :2]; w = np.where(kd[y, x] == 0, 1.0, .25) / np.maximum(1, np.linalg.norm(r - np.median(r, 0), axis=1) / 1.5)
            ex, ey, en = edge(tid); Xe = X[ey, ex].astype(float); re = -s0[ey, ex].astype(float); q = (Xe[:, 2] > 1437) & (np.abs(re) < 25) & (kd[ey, ex] == 0) & (Xe[:, 2] < 1555); Xe, re, en = Xe[q], re[q], en[q]; be = proj(Xe, p)[:, :2]; we = 6.0 / np.maximum(1, np.abs(re) / 3)
            J, Je = np.zeros((len(Xs), 2, 6)), np.zeros((len(Xe), 2, 6))
            for c in range(6): d = p.copy(); d[c] += US[c]; J[:, :, c] = proj(Xs, d)[:, :2] - base; Je[:, :, c] = proj(Xe, d)[:, :2] - be
            A = np.einsum("n,nck,ncl->kl", w, J, J) + np.diag([20, 20, 20, 400, 1, 1.]); b = np.einsum("n,nck,nc->k", w, J, r); Jn = (Je * en[..., None]).sum(1); A += (Jn * we[:, None]).T @ Jn; b += Jn.T @ (we * re); p += np.linalg.solve(A, b) * US; r01.append(float(np.median(np.linalg.norm(r, axis=1))))
        new.append(p); res.append([r01[0], r01[-1]])
        if "v" in opt: print("%3d 돌림 %.1f -> %.1f 도, 끄덕임 %.1f -> %.1f | 어긋남 %s 화소" % (i, np.degrees(cam[i, 0]), np.degrees(p[0]), np.degrees(cam[i, 1]), np.degrees(p[1]), " ".join("%.2f" % v for v in r01)), flush=True)
    np.savez(os.path.join(out, "aim-%s.npz" % opt.get("part", "0")), i=I, P=np.array(new), r=np.array(res))


if __name__ == "__main__":
    main()
