#!/usr/bin/env python3
"""흘러내린 머리의 길이를 뒷모습의 그림에 맞춘다.

실행: python3 pipeline/people/turn/ends.py <설정.json> <모형 폴더>      (lash.py 다음, paint.py 앞)

hair.py가 만든 판은 그림의 머리끝보다 8 cm쯤 길었고, 안쪽 면이 바깥 면과 같은 높이에서 끝나서 성긴 머리끝 밑으로 어두운 띠가 삐져나왔다.
굴곡을 누르지 않도록, 세로줄마다 겉면을 따라 그대로 내려오다가 새 끝에서 멈추게 한다. 안쪽 면은 끝보다 위에서 끝내고, 두 면을 잇던 맨 아래의
띠는 뺀다. 도는 영상에 보이는 곳(from보다 위)은 바꾸지 않는다.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PEOPLE  # noqa: E402,F401
import conf  # noqa: E402


def cut(G, top, end):
    """세로줄마다 top 아래의 점들을 end에서 끝나도록 같은 곡선 위에서 다시 고른다. G: (줄, 칸, 3)."""
    G = G.copy()
    for c in range(G.shape[1]):
        p = G[:, c].copy(); z = p[:, 2]; k = z < top; zn = np.where(k, top + (z - top) * (end - top) / (z.min() - top), z); o = np.argsort(z)
        for a in (0, 1): G[:, c, a] = np.where(k, np.interp(zn, z[o], p[o, a]), p[:, a])
        G[:, c, 2] = zn
    return G


def main():
    cfg = conf.load(sys.argv[1]); p = os.path.join(sys.argv[2], "hair.npz"); hz = dict(np.load(p)); o = cfg["turn"]["ends"]
    if "fall.cut" in hz: print("머리끝은 이미 맞췄다"); return
    if "behind" in o:                                        # 귀 옆에서는 머리카락의 앞 가장자리를 귀의 뒤로 보낸다. 옆으로 나온 자리는 그대로여서 앞에서 본 윤곽은 바뀌지 않는다
        zz, yy = np.array(o["behind"]["at"], float)[::-1].T; v = hz["fall.v"].astype(float); m = len(v) // 2; k = np.interp(v[:, 2], zz, yy) + np.where(np.arange(len(v)) < m, 0, .003); s = o["behind"]["soft"]; w = np.clip((zz[-1] - v[:, 2]) / .015, 0, 1) * np.clip((v[:, 2] - zz[0]) / .03, 0, 1); d = s * np.logaddexp(0, (k - v[:, 1]) / s) * w; v[:, 1] += d; hz["fall.v"] = v.astype(hz["fall.v"].dtype); print("귀 뒤로 보낸 머리카락: 가장 많이 옮긴 곳 %.1f mm" % (d.max() * 1e3))
    v, t = hz["fall.v"], hz["fall.t"]; n = len(v) // 2; nu = len(np.unique(hz["fall.uv"][:n, 0])); A, B = v[:n].reshape(-1, nu, 3), v[n:].reshape(-1, nu, 3); a, b = cut(A, o["from"], o["z"]), cut(B, o["from"], o["z"] + o["inner"])
    last = lambda i: (i >= n - nu) & (i < n) | (i >= 2 * n - nu); drop = last(t).all(1) & (t < n).any(1) & (t >= n).any(1); hz["fall.t"] = t[~drop]; hz["fall.v"] = np.concatenate([a.reshape(-1, 3), b.reshape(-1, 3)]).astype(v.dtype); hz["fall.cut"] = np.array(o["z"])
    np.savez(p, **hz); print("머리끝의 높이 %.3f -> %.3f m, 뺀 띠의 삼각형 %d개" % (A[..., 2].min(), a[..., 2].min(), drop.sum()))


if __name__ == "__main__":
    main()
