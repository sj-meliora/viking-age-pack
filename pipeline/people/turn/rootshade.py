#!/usr/bin/env python3
"""귀 뒤에서 흘러내린 머리가 시작하는 자리를 다듬는다.

실행: python3 pipeline/people/turn/rootshade.py <설정.json> <모형 폴더>      (fringe.py 다음, 한 번)

흘러내린 머리는 바깥 면과 안쪽 면으로 두께를 낸다. 비스듬히 보면 안쪽 면의 앞 가장자리가 귀 바로 뒤에서 앞으로 드러나, 귀 뒤에 매달린 납작한 조각으로 보였다.
색을 어둡게도 밝게도 맞춰 보았지만 조각의 모양은 그대로 남았다. 그 뒤에는 다른 머리카락 면이 있고 바깥 면은 양쪽에서 보이므로, 가장자리의 안쪽 면을 떼어 낸다.
영상이 비추지 못한 바깥 면의 맨 윗줄에는 엉뚱한 살색이 섞여 있어서, 원본의 귀 뒤처럼 옅은 그늘을 드리운다.
설정: turn.rootshade = drop [앞쪽 끝에서의 폭(판의 가로에 대한 몫), 이 높이보다 위(m)], side [a, b] 앞쪽 끝에서 a까지는 다, b에서 0, down [v0, v1] 위에서 아래로, color 그늘의 색(sRGB), keep 남길 결의 몫, amount 그늘의 몫
"""
import os
import sys

import numpy as np
from PIL import Image

from common import nd
import conf


def main():
    c = conf.load(sys.argv[1]); o = c["turn"]["rootshade"]; out = sys.argv[2]; f = os.path.join(out, "hair.png"); a = np.asarray(Image.open(f).convert("RGBA")).astype(float); A = c["atlas"]["hair"]; k = a.shape[0] / A["size"]
    s = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); x0, y0, w, h = (int(q * k) for q in A["fall"]); y, x = np.mgrid[-y0:h + 4, -4:w + 4]; u = np.clip((x + .5) / w, 0, 1); u = np.minimum(u, 1 - u); v = np.clip((y + .5) / h, 0, 1); b = np.s_[0:y0 + h + 4, x0 - 4:x0 + w + 4]
    z = a[b][..., :3]; m = (s((o["side"][1] - u) / (o["side"][1] - o["side"][0])) * s((o["down"][1] - v) / (o["down"][1] - o["down"][0])))[:z.shape[0], :z.shape[1], None] * o["amount"]; l = z.mean(-1, keepdims=True); grain = l / np.maximum(nd.gaussian_filter(l, (6, 6, 0)), 1)
    a[b][..., :3] = z * (1 - m) + np.array(o["color"], float) * grain ** o["keep"] * m; Image.fromarray(a.round().clip(0, 255).astype("u1")).save(f)
    p = os.path.join(out, "hair.npz"); q = os.path.join(out, "tex.npz"); hz, tx = dict(np.load(p)), dict(np.load(q)); t = hz["fall.t"]; X = A["inner"]; e = (tx["fall.uv"][..., 0].mean(1) * A["size"] - X[0]) / X[2]
    cut = (hz["fall.inner"][t].min(1) > .5) & (np.minimum(e, 1 - e) < o["drop"][0]) & (hz["fall.v"][t][..., 2].mean(1) > o["drop"][1]); hz["fall.t"], tx["fall.uv"] = t[~cut], tx["fall.uv"][~cut]; np.savez(p, **hz); np.savez(q, **tx); print("떼어 낸 안쪽 면 %d개" % cut.sum())
    g = os.path.join(out, "skin.npz")                          # 뼈대를 이미 묶은 폴더라면 그쪽의 삼각형도 같이 뗀다
    if os.path.exists(g): sz = dict(np.load(g)); assert len(sz["fall.t"]) == len(cut); sz["fall.t"] = sz["fall.t"][~cut]; np.savez(g, **sz)


if __name__ == "__main__":
    main()
