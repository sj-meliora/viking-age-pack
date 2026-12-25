#!/usr/bin/env python3
"""코를 얼굴의 가운데선으로 옮긴다. 색은 영상에서 보이던 자리에 그대로 남도록 새 겉면에 다시 입힌다.

실행: python3 pipeline/people/turn/axis.py <설정.json> <모형 폴더>      (hollow.py 다음, lids.py 앞. 한 번만)

정면에 맞춘 형태는 x=0을 가운데로 삼았는데, 영상의 얼굴은 눈과 콧구멍과 입의 가운데가 4 mm쯤 옆에 있다. 뒤의 단계가 눈과 입, 턱은 옮겼지만 코는 뻣뻣해서
남았다. 색은 영상에서 입혔으므로 빛을 뺀 그림에서는 티가 나지 않고, 콧구멍의 자리와 게임의 음영에서만 코가 비뚤어져 보인다.
설정: turn.axis = mid([높이 mm, 옮길 거리 mm]의 목록), flat과 reach(가운데에서 그대로 옮기는 폭과 옅어지는 폭, mm), depth(y가 이보다 앞이면 모두, 뒤면 옮기지
않음, mm), forward(코끝을 앞으로 내미는 거리, mm), lower(콧구멍의 위 가장자리를 더 내리는 양, turn.nostril.rim의 배율)
"""
import sys

import numpy as np
from PIL import Image

from common import C0, GL, ROOT, nd, os, rot
import conf
import nose
import score
from mend import smooth
from paint import texels


def carry(P0, P1, T, uv, img, region, step=12.5, k=8.0, size=(1100, 1300), keep=0.5):
    """texel마다 새 겉면의 그 점을 마주 보는 쪽에서 바라볼 때, 옛 겉면의 같은 자리에 보이던 색을 가져온다. region: 정점마다 옮긴 거리(mm)."""
    n = img.shape[0]; td, bc = texels(GL(n, n, 1), uv, n); y, x = np.nonzero(td >= 0); t = td[y, x]; b = bc[y, x][..., None]; mv = (region[T[t]] * b[..., 0]).sum(1); j = mv > .1; y, x, t, b, mv = y[j], x[j], t[j], b[j], mv[j]
    X = (P1[T[t]] * b).sum(1) * 1e3; N = (score.normals(P1, T)[t] * b).sum(1); a = np.degrees(np.arctan2(N[:, 0], -N[:, 1])); a = np.clip(a, -75, 75); src = img[..., :3].astype("f4"); acc = np.zeros((len(X), 3)); wt = np.zeros(len(X)); gl = GL(*size, 1); w, h = size; o = np.array([0, -90, 1510.0])
    q = lambda V, R: (lambda r: np.stack([w / 2 + k * r[..., 0], h / 2 - k * r[..., 2], r[..., 1]], -1))((V - o) @ R.T)
    for v in np.arange(-75, 75.1, step):
        i = np.flatnonzero(np.abs(a - v) < step)
        if not len(i): continue
        R = rot(np.radians(v), 0, 0); d = []
        for V in (P0, P1):
            Q = q(V * 1e3, R); tid, bb = gl.ids_of(Q, T); d.append((tid, bb, np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bb).sum(-1), 1e9)))
        g = q(X[i], R); gx, gy = (g[:, c].round().astype(int).clip(0, m - 1) for c, m in ((0, w), (1, h))); tid, bb, z0 = d[0]; ok = (tid[gy, gx] >= 0) & (g[:, 2] < d[1][2][gy, gx] + keep) & (np.abs(z0[gy, gx] - g[:, 2]) < 9); i, gx, gy = i[ok], gx[ok], gy[ok]
        u = (uv[tid[gy, gx]] * bb[gy, gx][..., None]).sum(1) * n - .5; c = np.stack([nd.map_coordinates(src[..., m], [u[:, 1], u[:, 0]], order=1, mode="nearest") for m in range(3)], 1); f = 1 - np.abs(a[i] - v) / step + 1e-4; acc[i] += c * f[:, None]; wt[i] += f
    old = src[y, x]; new = np.where(wt[:, None] > .2, acc / np.maximum(wt, 1e-6)[:, None], old); f = smooth(mv, .1, .5)[:, None]; img[y, x, :3] = (old + (new - old) * f).clip(0, 255); print("다시 입힌 칸 %d, 가려져서 옛 색을 둔 몫 %.0f%%" % (len(X), 100 * (wt <= .2).mean()))
    dist, ij = nd.distance_transform_edt(td < 0, return_indices=True); e = (dist > 0) & (dist < 7); img[e, :3] = img[ij[0][e], ij[1][e], :3]; return img


def main():
    import pose
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["axis"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); fb, fh, fs = (os.path.join(work, n) for n in ("body_t.npz", "hair.npz", "skin.png"))
    P0, T, UV, K, _ = score.load(cfg, work); P0 = P0.copy(); b = dict(np.load(fb)); hz = dict(np.load(fh)); skin = np.unique(tp.f[tp.group == 0])
    def shift(V):
        X = V * 1e3; m = np.array(o["mid"], float); m = m[np.argsort(m[:, 0])]; A = np.interp(X[:, 2], m[:, 0], m[:, 1]); w = (1 - smooth(np.abs(X[:, 0] - 3), o["flat"], o["reach"])) * (1 - smooth(X[:, 1], *o["depth"])); f = o.get("forward", 0) * np.interp(X[:, 2], *np.array(o["tip"], float).T) * (1 - smooth(np.abs(X[:, 0] - 3), 4, 18)) * (1 - smooth(X[:, 1], -128, -112)) if "tip" in o else 0
        return np.stack([A * w, -f * np.ones(len(V)), np.zeros(len(V))], 1) / 1e3
    s = np.zeros((len(b["v"]), 3)); s[skin] = shift(hz["cap_v"][skin].astype(float)); print("옮긴 정점 %d, 가장 큰 %.1f mm" % ((np.abs(s).max(1) > 1e-5).sum(), 1e3 * np.abs(s).max()))
    b["v"] = (b["v"] + s).astype(b["v"].dtype); hz["cap_v"] = (hz["cap_v"] + s).astype(hz["cap_v"].dtype); np.savez(fb, **b); np.savez(fh, **hz)
    if o.get("lower"): nose.move(cfg, work, o["lower"], np.interp(1500, *np.array(sorted(o["mid"]), float).T) / 1e3 + .001)      # 콧구멍의 위 가장자리를 사진의 높이까지 내린다
    P1 = score.load(cfg, work)[0]; k = K == 0; img = np.asarray(Image.open(fs).convert("RGBA")).copy(); Image.fromarray(carry(P0, P1, T[k], UV[k], img, 1e3 * np.linalg.norm(P1 - P0, axis=1))).save(fs)


if __name__ == "__main__":
    main()
