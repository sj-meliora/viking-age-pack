#!/usr/bin/env python3
"""새 전신 그림을 기준 화면(가로 2304, 세로 1728, 정수리와 발끝이 raster.py의 TOP과 SPAN)에 맞추고, 기준 자세에서 벗어난 만큼을 잰다.

    python3 pipeline/people/align.py <그림> <나갈 그림> --view=front|left|back [--height=1.72]

자세를 글로만 적어 만든 그림은 인물의 크기와 자리가 그림마다 다르다. measure.py와 fit.py, cloth.py는 정수리와 발끝이 늘 같은 높이에
있다고 보고 셈하므로, 그 앞에 이것을 돌린다. 크기와 자리, 작은 기울기는 여기서 고친다. 팔꿈치가 굽었거나 손끝이 잘린 그림은 다시 만든다.
"""
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from raster import SPAN, TOP

W, H = 2304, 1728


def figure(a):
    """흰 배경에서 사람을 가른다. 어둡거나 색이 있는 화소 가운데 가장 큰 덩어리."""
    a = a.astype(float)
    m = nd.binary_opening((a.min(2) < 175) | ((a.max(2) - a.min(2)) > 38), iterations=2)
    l, n = nd.label(m)
    return nd.binary_fill_holes(l == 1 + int(np.argmax(nd.sum(m, l, range(1, n + 1)))))


def arms(m, y0, h):
    """두 팔의 가운데 선: 바깥으로 갈수록 처지는 각도(도, +가 아래)와, 곧은 선에서 벗어난 가장 큰 거리(키의 몫)."""
    x = np.where(m)[1]; c = np.median(x); out = []
    for s in (-1, 1):
        d = np.arange(int(.15 * h), int(.40 * h), 4); p = []
        for k in d:
            i = int(c + s * k)
            r = np.where(m[y0:y0 + int(.45 * h), i])[0] if 0 <= i < m.shape[1] else []
            if len(r):
                p.append((k, (r[0] + r[-1]) / 2))
        p = np.array(p); q = np.polyfit(p[:, 0], p[:, 1], 1)
        out.append((np.degrees(np.arctan(q[0])), np.abs(p[:, 1] - np.polyval(q, p[:, 0])).max() / h))
    return out


def main():
    src, dst = [a for a in sys.argv[1:] if not a.startswith("--")][:2]
    opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
    view, tall = opt.get("view", "front"), float(opt.get("height", 1.72))
    im = Image.open(src).convert("RGB"); a = np.asarray(im); m = figure(a)
    ys, xs = np.where(m.any(1))[0], np.where(m.any(0))[0]; y0, y1 = ys[0], ys[-1]; h = y1 - y0 + 1
    warn = []
    if y0 < 3 or y1 > im.height - 4 or (view != "left" and (xs[0] < 3 or xs[-1] > im.width - 4)):
        warn.append("인물이 화면의 가장자리에 닿았다")
    k = h / (SPAN * H)                                        # 기준 화면의 한 화소가 그림에서 몇 화소인가
    low = np.where(m[int(y0 + .55 * h):int(y0 + .95 * h)])[1]  # 치마의 가운데를 화면의 가운데로 놓는다. 팔은 좌우가 다를 수 있다
    cx = np.median(low) if view != "left" else (xs[0] + xs[-1]) / 2
    bg = tuple(int(v) for v in np.median(np.concatenate([a[:8].reshape(-1, 3), a[:, :8].reshape(-1, 3)]), 0))
    im.transform((W, H), Image.AFFINE, (k, 0, cx - k * W / 2, 0, k, y0 - k * TOP * H), Image.BICUBIC, fillcolor=bg).save(dst)
    print("그림 %dx%d, 정수리 %.4f, 키의 몫 %.4f → 배율 %.3f, 옆으로 %+.0f 화소" % (im.width, im.height, y0 / im.height, h / im.height, 1 / k, im.width / 2 - cx))
    cm = tall * 100 / h
    print("폭(cm):", " ".join("%.2f:%.1f" % (q, (lambda r: (r[-1] - r[0]) * cm)(np.where(m[int(y0 + q * h)])[0])) for q in (.33, .36, .40, .50, .60, .70, .80, .90)))
    if view != "left":
        t = arms(m, y0, h); reach = (xs[-1] - xs[0]) / h
        print("팔: 처짐 %.1f도와 %.1f도, 곧은 선에서 %.1f mm와 %.1f mm, 두 손끝 사이는 키의 %.3f배, 좌우 차이 %.1f mm"
              % (t[0][0], t[1][0], t[0][1] * tall * 1000, t[1][1] * tall * 1000, reach, abs((xs[0] + xs[-1]) / 2 - cx) * 2 * cm * 10))
        if max(abs(t[0][0]), abs(t[1][0])) > 6: warn.append("팔이 수평에서 6도 넘게 벗어났다")
        if max(t[0][1], t[1][1]) * tall * 1000 > 23: warn.append("팔꿈치가 굽었다")
        if not .88 < reach < 1.05: warn.append("팔의 길이가 키와 맞지 않는다")
    print("판정:", "; ".join(warn) if warn else "그대로 쓸 수 있다")


if __name__ == "__main__":
    main()
