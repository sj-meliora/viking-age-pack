"""얼굴 사진의 살에서 작은 점과 주근깨만 둘레의 살로 메운다.

생성 도구에 첨부하는 얼굴 사진에 주근깨가 있으면, 글로 "없어"라고 적어도 나온 그림에 옮겨 온다.
그래서 첨부하기 전에 지운다. 영주의 아내의 살에는 점과 주근깨를 넣지 않는다(사용자의 결정, 2026-12-26).

    python3 pipeline/people/despot.py <얼굴 사진> <나갈 그림> <지운 자리를 칠한 확인 그림>

- 살: 살빛이고, 결이 고운(머리카락의 올이 없는) 가장 큰 덩어리를 살로 본다. 코끝과 눈가, 입술은 결이 거칠어서 빠진다.
- 점: 밝기를 닫힘 연산으로 메운 값보다 2.5 넘게 어둡고, 넓이가 4~90 화소, 긴 변이 14 화소 이하이고 가늘지 않은 덩어리.
  눈썹, 속눈썹, 귀의 주름은 크거나 길어서 걸러진다.
- 메우기: 밝기는 닫힘 연산의 값으로, 색(a, b)은 둘레의 살에서 흐려 온다. 살결의 큰 명암은 그대로다.
"""
import sys, numpy as np, cv2
from scipy import ndimage as nd
from skimage.color import rgb2lab, lab2rgb
from PIL import Image
src, out, dbg = sys.argv[1:4]
a = np.asarray(Image.open(src).convert("RGB")).astype(float)
lab = rgb2lab(a / 255.); L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
mu = nd.uniform_filter(L, 7); tex = nd.gaussian_filter(np.sqrt(np.maximum(nd.uniform_filter(L * L, 7) - mu * mu, 0)), 6)   # 머리카락은 올이 있어 결이 거칠다
skin = (L > 38) & (A > 5) & (A < 30) & (B > 8) & (B < 24) & (tex < 2.0)
skin = nd.binary_opening(skin, iterations=3); skin = nd.binary_fill_holes(skin)
lab_, n = nd.label(skin); big = np.argmax(nd.sum(skin, lab_, range(1, n + 1))) + 1; skin = nd.binary_erosion(lab_ == big, iterations=6)
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
close = cv2.morphologyEx(L.astype(np.float32), cv2.MORPH_CLOSE, k); hat = close - L
cand = (hat > 2.5) & skin
cl, m = nd.label(cand); keep = np.zeros_like(cand)
for i, sl in enumerate(nd.find_objects(cl), 1):
    r = cl[sl] == i; area = r.sum(); h, w = r.shape
    if 4 <= area <= 90 and max(h, w) <= 14 and max(h, w) / max(1, min(h, w)) < 3 and hat[sl][r].max() < 16:
        keep[sl] |= r
mask = nd.binary_dilation(keep, iterations=2)
fill = lab.copy(); fill[..., 0] = np.where(mask, close + 0.0, L)
w = (~mask).astype(float); g = lambda v: nd.gaussian_filter(v, 4)
for c in (1, 2): fill[..., c] = np.where(mask, g(lab[..., c] * w) / np.maximum(g(w), 1e-3), lab[..., c])
soft = nd.gaussian_filter(mask.astype(float), 1.0)[..., None]
res = lab2rgb(fill) * 255 * soft + a * (1 - soft)
Image.fromarray(res.clip(0, 255).round().astype("u1")).save(out)
d = a.copy(); d[mask] = d[mask] * .3 + np.array([0, 255, 0]) * .7; d[~skin] *= .6
Image.fromarray(d.astype("u1")).save(dbg); print("지운 점", int(nd.label(keep)[1]))
