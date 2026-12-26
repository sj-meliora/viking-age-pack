#!/usr/bin/env python3
"""옆모습 전신 그림에 우리 옆얼굴 사진의 머리를 붙인다.

생성 도구가 그린 옆모습은 옆선(이마, 코, 입술, 턱)은 맞아도, 볼의 그늘과 머리선이 달라서 다른 사람처럼 보인다
(사용자: "옆모습 얼굴이 좀 다르지 않나?", 2026-12-26). 앞모습의 bodyref.py와 같은 일을 옆모습에서 한다.

    python3 pipeline/people/sidehead.py <옆모습 그림> <옆얼굴 사진> <나갈 그림> [--neck=0.5] [--sharp=0.6]

- 맞추기: 두 그림의 앞쪽 윤곽에서 코끝과 턱 아래가 꺾이는 줄을 찾고, 이마에서 턱까지의 윤곽이 가장 잘 겹치는 배율과 자리를 찾는다.
  옆얼굴은 MediaPipe가 점을 잘 찾지 못해서 윤곽으로 맞춘다.
- 붙이기: 옆얼굴 사진의 회색 배경을 걷어 내고(bodyref.matte), 바깥 윤곽 3화소는 옆모습 그림의 선명한 선을 남긴다.
  턱 아래(--neck, 코끝에서 턱까지 거리의 몫)와 귀 뒤의 머리카락에서 옆모습 그림으로 부드럽게 넘긴다.
- 살빛: 볼에서 잰 Lab의 차이(밝기는 모두, 색은 0.6)를 붙인 머리에 더한다. 옆얼굴 사진은 영상의 장을 키운 것이라 흐려서 --sharp만큼 또렷하게 한다.
"""
import sys, numpy as np, cv2
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, "pipeline/people"); from bodyref import matte
from align import figure
args = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
src, face, out = args[:3]; neck = float(opt.get("neck", .5)); sharp = float(opt.get("sharp", .6))
B = np.asarray(Image.open(src).convert("RGB")).astype(float); A = np.asarray(Image.open(face).convert("RGB"))
al, col = matte(A)                                                                # 회색 배경을 걷어 낸다
fa = al > .5; fb = figure(B.round().astype("u1"))
front = lambda f, y0, y1: np.array([np.nonzero(f[y])[0].min() if f[y].any() else np.nan for y in range(y0, y1)])
ca = front(fa, 0, A.shape[0]); yan = int(np.nanargmin(ca[300:1100]) + 300)
yac = max(range(yan + 40, yan + 500), key=lambda y: (ca[y + 12] - ca[y]) if not np.isnan(ca[y + 12]) else -1)
ys = np.nonzero(fb)[0]; top = ys.min(); cb = front(fb, 0, B.shape[0]); H = ys.max() - top
ybn = int(np.nanargmin(cb[int(top + .09 * H):int(top + .2 * H)]) + top + .09 * H)
ybc = max(range(ybn + 5, ybn + 100), key=lambda y: cb[y + 3] - cb[y])
# 이마에서 턱까지의 옆 윤곽이 가장 잘 겹치는 배율과 자리를 찾는다
rows_a = np.arange(yan - 330, yac); best = None
for k in np.linspace(.185, .22, 36):
    for dy in np.arange(-4, 4.5, .5):
        yb = ybn + dy + k * (rows_a - yan); xb = np.interp(yb, np.arange(B.shape[0]), cb)
        xa = cb[ybn] + k * (ca[rows_a] - ca[yan]); dx = np.nanmedian(xb - xa); e = np.nanmean(np.abs(xb - xa - dx))
        if best is None or e < best[0]: best = (e, k, dy, dx)
e, k, dy, dx = best; print("배율 %.4f, 위아래 %.1f, 좌우 %.1f, 윤곽의 어긋남 %.2f화소" % (k, dy, dx, e))
M = np.array([[k, 0, cb[ybn] + dx - k * ca[yan]], [0, k, ybn + dy - k * yan]])
h, w = B.shape[:2]
wa = lambda img, flag: cv2.warpAffine(img, M, (w, h), flags=flag, borderMode=cv2.BORDER_CONSTANT)
sm = cv2.resize(col.astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_AREA); sal = cv2.resize(al.astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
M2 = M.copy(); M2[:, :2] = np.eye(2)
c = cv2.warpAffine(sm, M2, (w, h), flags=cv2.INTER_CUBIC); a = cv2.warpAffine(sal, M2, (w, h), flags=cv2.INTER_LINEAR)
# 붙일 자리: 턱 아래와 귀 뒤의 머리카락에서 옆모습 그림으로 부드럽게 넘긴다
L = (yac - yan) * k; yy, xx = np.mgrid[0:h, 0:w].astype(float)
yc = ybn + dy + k * (yac - yan); X = lambda xa: cb[ybn] + dx + k * (xa - ca[yan])
fy = np.clip((yc + neck * L - yy) / (.4 * L), 0, 1)
fx = np.clip((X(1050) - xx) / (X(1050) - X(820)), 0, 1)                            # 귀의 뒤에서 머리카락이 흘러내리는 곳까지
inner = nd.gaussian_filter(nd.binary_erosion(a > .5, iterations=3).astype(float), 1.2)   # 바깥 윤곽은 옆모습 그림의 것을 쓴다 (윤곽은 0.6화소 안에서 겹친다)
wgt = nd.gaussian_filter(inner * fy * fx, 1.0)
# 살빛을 옆모습 그림에 맞춘다: 볼에서 잰 Lab의 차이를 붙인 머리 전체에 더한다
from skimage.color import rgb2lab, lab2rgb
cheek = (np.abs(yy - (ybn + .35 * L)) < .25 * L) & (np.abs(xx - X(560)) < .3 * L)
lb, lc = rgb2lab(B / 255.), rgb2lab(np.clip(c, 0, 255) / 255.)
dv = lb[cheek].mean(0) - lc[cheek].mean(0); print("살빛 보정(Lab)", dv.round(1))
c = lab2rgb(lc + dv * np.array([1, .6, .6])) * 255
c = c + sharp * (c - cv2.GaussianBlur(c.astype(np.float32), (0, 0), 1.2))   # 키운 영상의 장이라 흐리므로 조금 또렷하게
wgt = wgt[..., None]
o = c * wgt + B * (1 - wgt)
Image.fromarray(o.clip(0, 255).round().astype("u1")).save(out)
