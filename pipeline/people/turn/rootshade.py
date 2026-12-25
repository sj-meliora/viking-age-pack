#!/usr/bin/env python3
"""귀 뒤에서 흘러내린 머리가 시작하는 자리를 그늘로 가라앉힌다.

실행: python3 pipeline/people/turn/rootshade.py <설정.json> <모형 폴더>      (canthus.py와 lash.py 다음, 한 번)

땋은 머리가 귀 위에서 끝나서, 흘러내린 머리의 맨 윗줄이 귀 옆에 밝고 각진 조각으로 드러났다. 영상이 비추지 못한 자리라 색도 엉뚱한 살색과 밝은 가닥이 섞여 있다.
원본에서 이 자리는 귀 뒤의 짙은 그늘이다. 앞쪽 끝의 윗줄에 가까울수록 그 둘레의 머리카락의 색을 뭉개서 어둡게 한다.
설정: turn.rootshade = side [a, b] 앞쪽 끝에서 a까지는 다, b에서 0 (판의 가로에 대한 몫), down [v0, v1] 위에서 아래로, color 그늘의 색(sRGB), keep 남길 결의 몫
"""
import os
import sys

import numpy as np
from PIL import Image

from common import nd
import conf


def main():
    c = conf.load(sys.argv[1]); o = c["turn"]["rootshade"]; f = os.path.join(sys.argv[2], "hair.png"); a = np.asarray(Image.open(f).convert("RGBA")).astype(float); A = c["atlas"]["hair"]; k = a.shape[0] / A["size"]
    s = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); most = 0
    for part in ("fall", "inner"):
        x0, y0, w, h = (int(q * k) for q in A[part]); y, x = np.mgrid[-y0:h + 4, -4:w + 4]; u = np.clip((x + .5) / w, 0, 1); u = np.minimum(u, 1 - u); v = np.clip((y + .5) / h, 0, 1); b = np.s_[0:y0 + h + 4, x0 - 4:x0 + w + 4]
        m = s((o["side"][1] - u) / (o["side"][1] - o["side"][0])) * s((o["down"][1] - v) / (o["down"][1] - o["down"][0])); z = a[b][..., :3]; m = m[:z.shape[0], :z.shape[1], None]; l = z.mean(-1, keepdims=True); grain = l / np.maximum(nd.gaussian_filter(l, (6, 6, 0)), 1)
        a[b][..., :3] = z * (1 - m) + np.array(o["color"], float) * grain ** o["keep"] * m; most = max(most, (m > .5).sum())
    Image.fromarray(a.round().clip(0, 255).astype("u1")).save(f); print("그늘로 가라앉힌 화소 %d" % most)


if __name__ == "__main__":
    main()
