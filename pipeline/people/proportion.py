#!/usr/bin/env python3
"""전신 그림의 비례를 고친다: 머리를 줄이고, 줄어든 만큼 치마를 늘인다. 얼굴의 생김새와 옷의 무늬는 그대로다.

    python3 pipeline/people/proportion.py <그림> <나갈 그림> --marks=정수리,턱,깃,허리,겉단위,겉단,속단,발끝 [--heads=7.5] [--under=0.064] [--hem=0.93] [--torso=0.97]

--marks는 그림에서 읽은 높이(화소)다. 정수리와 발끝은 움직이지 않는다.
--heads: 키가 머리 높이의 몇 배인지, --under: 겉옷 아래로 보이는 속 드레스의 높이(키의 몫), --hem: 치마 폭의 배율, --torso: 깃에서 허리까지의 배율.
"""
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator


def main():
    opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--")); src, out = [a for a in sys.argv[1:] if not a.startswith("--")]
    a = np.asarray(Image.open(src).convert("RGB")).astype(float); h, w = a.shape[:2]; m = [float(v) for v in opt["marks"].split(",")]
    top, chin, neck, waist, trim, hem, low, toe = m; H = toe - top; k = H / float(opt.get("heads", 7.5)) / (chin - top)
    n = [top, top + (chin - top) * k]; n.append(n[1] + (neck - chin) * (1 + k) / 2); n.append(n[2] + (waist - neck) * float(opt.get("torso", .97)))
    hem1 = low - H * float(opt.get("under", .064)); n += [hem1 - (hem - trim), hem1, low, toe]
    Y = np.r_[0, m, h]; N = np.r_[0, n, h]; q = float(opt.get("hem", .93)); mid = float(opt.get("mid", w / 2)); y = np.arange(h, dtype=float)
    sy = PchipInterpolator(N, Y)(y); kx = nd.gaussian_filter1d(np.interp(y, [n[1], n[2], n[3], n[4], n[6], n[7]], [k, 1, 1, q, q, 1]), 6)
    sx = mid + (np.arange(w) - mid)[None] / kx[:, None]; g = np.stack([np.broadcast_to(sy[:, None], (h, w)), sx])
    Image.fromarray(np.stack([nd.map_coordinates(a[..., c], g, order=3, mode="nearest") for c in range(3)], -1).clip(0, 255).round().astype("u1")).save(out)
    print("머리 %.3f배, 키는 머리 높이의 %.2f배에서 %.2f배로. 겉옷의 세로 배율 %.2f, 속단 %.2f" % (k, H / (chin - top), H / (n[1] - n[0]), (n[4] - n[3]) / (trim - waist), (n[6] - n[5]) / (low - hem)))


if __name__ == "__main__":
    main()
