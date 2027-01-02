# 살 위의 가늘고 긴 밝은 줄과 짙은 줄(튼살)만 찾아 지운다. 둘레의 결은 그대로 둔다.
#
#   python3 pipeline/people/skinlines.py <그림> <나갈 그림> <x0,y0,x1,y1 또는 x,y;x,y;...> [k=11] [t=2.0]
#
# 네모(x0,y0,x1,y1)나 다각형 안의 살에서, 지름 k화소의 원보다 가는 밝은 줄(top-hat)과 짙은 줄(black-hat) 가운데 밝기 차가 t(Lab의 L) 넘고
# 길쭉한(긴 축이 짧은 축의 2.5배 넘는) 것만 둘레의 밝기와 색으로 메운다. 몸의 윤곽, 남색 천의 가장자리, 팔의 가장자리처럼
# 지켜야 할 선은 네모나 다각형 밖에 두고 잡는다(윤곽에서 5화소, 천에서 4화소 안쪽부터 본다).
import sys, numpy as np, cv2
from PIL import Image
from scipy import ndimage as nd
from skimage.color import rgb2lab, lab2rgb
src, out, area = sys.argv[1], sys.argv[2], sys.argv[3]
k = int(sys.argv[4]) if len(sys.argv) > 4 else 11; t = float(sys.argv[5]) if len(sys.argv) > 5 else 2.0
A = np.asarray(Image.open(src).convert("RGB")); lab = rgb2lab(A / 255.); L = lab[..., 0].astype(np.float32)
se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
op = cv2.morphologyEx(L, cv2.MORPH_OPEN, se); cl = cv2.morphologyEx(L, cv2.MORPH_CLOSE, se)
top = L - op; blk = cl - L
fig = A.min(-1) < 225; navy = (A[..., 2] > A[..., 0] + 5) & (A.mean(-1) < 140)
inside = nd.binary_erosion(fig & ~nd.binary_dilation(navy, iterations=4), iterations=5)
zone = np.zeros(L.shape, np.uint8)
if ";" in area:                                                           # 다각형: 팔의 가장자리처럼 비스듬한 선을 피해 잡는다
    cv2.fillPoly(zone, [np.array([[int(v) for v in q.split(",")] for q in area.split(";")], np.int32)], 1)
else:
    x0, y0, x1, y1 = (int(v) for v in area.split(",")); zone[y0:y1, x0:x1] = 1
inside &= zone > 0
def pick(m):
    lab_, n = nd.label(m); keep = np.zeros_like(m)
    for i, sl in enumerate(nd.find_objects(lab_), 1):
        comp = lab_[sl] == i; a = comp.sum()
        if a < 20: continue
        ys, xs = np.nonzero(comp); c = np.cov(np.vstack([xs, ys])) if a > 2 else np.eye(2)
        ev = np.sort(np.linalg.eigvalsh(c)); el = np.sqrt(ev[1] / max(ev[0], 1e-3))
        if el >= 2.5: keep[sl] |= comp
    return keep
ml = pick((top > t) & inside); md = pick((blk > t) & inside)
wl = nd.gaussian_filter(nd.binary_dilation(ml, iterations=2).astype(np.float32), 1.0); wd = nd.gaussian_filter(nd.binary_dilation(md, iterations=2).astype(np.float32), 1.0)
L2 = L - top * np.clip(wl * 1.5, 0, 1) + blk * np.clip(wd * 1.5, 0, 1)
lab2 = lab.copy(); lab2[..., 0] = L2
# 줄의 색(붉은 기)도 둘레의 색으로
for c in (1, 2):
    bg = cv2.blur(lab[..., c].astype(np.float32), (9, 9)); w = np.clip((wl + wd) * 1.5, 0, 1); lab2[..., c] = lab[..., c] * (1 - w) + bg * w
R = (lab2rgb(lab2) * 255).round().clip(0, 255).astype(np.uint8)
Image.fromarray(R).save(out)
print("밝은 줄 %d화소, 짙은 줄 %d화소" % (ml.sum(), md.sum()))
