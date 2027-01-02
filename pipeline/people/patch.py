# 한 그림의 일부를 다른 그림(같은 사람, 같은 구도)에서 옮겨 온다. 옮겨 올 곳은 다각형으로 정하고, 가장자리는 부드럽게 섞는다.
#
#   python3 pipeline/people/patch.py <받는 그림> <주는 그림> <나갈 그림> --shift=dx,dy --poly=x,y;x,y;... [--feather=6] [--keep=cx,cy,rx,ry;...] [--clean=x0,y0,x1,y1]
#
# shift: 주는 그림의 (x+dx, y+dy) 화소가 받는 그림의 (x, y)에 온다. 두 그림의 윤곽을 맞춰서 정한다.
# poly: 받는 그림의 좌표로 적은 다각형. 이 안을 주는 그림으로 바꾼다.
# keep: 다각형 안이라도 받는 그림을 그대로 두는 타원들(손가락처럼 두 그림에서 자리가 조금 다른 것). 경계는 1화소만 섞는다.
# clean: 이 네모 안에서 섞은 결과가 주는 그림보다 눈에 띄게 어두운 화소(받는 그림의 천이 비쳐 남은 것)와, keep 타원 안에 들어온 받는 그림의 천은 주는 그림의 화소로 바꾼다.
#        다각형의 경계가 손가락처럼 받는 그림에 남겨야 하는 것과 바짝 붙을 때 쓴다.
# 살빛: 다각형의 가장자리 띠에서 두 그림이 모두 살인 화소의 Lab 차이(중앙값)를 주는 그림 쪽에 더해서 맞춘다.
# 2026-12-27에 사용자가 "6-1b는 가슴 정렬이 맞으니 이걸 새 판에 옮겨오면 어때? 가슴 부분만"이라고 해서 만들었다.
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from skimage import color


def main():
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
    dst, src, out = pos
    dx, dy = (int(v) for v in opt["shift"].split(","))
    poly = [tuple(int(v) for v in p.split(",")) for p in opt["poly"].split(";")]
    feather = float(opt.get("feather", 6))
    B = np.asarray(Image.open(dst).convert("RGB")).astype(np.float64) / 255
    A = np.asarray(Image.open(src).convert("RGB")).astype(np.float64) / 255
    A = np.roll(A, (-dy, -dx), axis=(0, 1))
    m = Image.new("L", (B.shape[1], B.shape[0]), 0); ImageDraw.Draw(m).polygon(poly, fill=255)
    M = np.asarray(m) > 0
    alpha = np.clip(nd.distance_transform_edt(M) / feather, 0, 1)
    if "keep" in opt:
        yy, xx = np.mgrid[0:B.shape[0], 0:B.shape[1]]
        for e in opt["keep"].split(";"):
            cx, cy, rx, ry = (float(v) for v in e.split(","))
            r = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
            alpha = alpha * np.clip((r - 1) * min(rx, ry), 0, 1)   # 타원 안은 0, 밖으로 1화소에 걸쳐 1
    LA, LB = color.rgb2lab(A), color.rgb2lab(B)
    skin = lambda p: (p[..., 0] > 120 / 255) & (p[..., 0] > p[..., 2] + 15 / 255) & (p.min(-1) < 232 / 255)
    band = M & ~nd.binary_erosion(M, iterations=12) | (~M & nd.binary_dilation(M, iterations=12))
    both = band & skin(A) & skin(B)
    d = np.median(LB[both] - LA[both], 0)
    LA = LA + d
    A2 = np.clip(color.lab2rgb(LA), 0, 1)
    R = A2 * alpha[..., None] + B * (1 - alpha[..., None])
    if "clean" in opt:
        x0, y0, x1, y1 = (int(v) for v in opt["clean"].split(","))
        r, a = R[y0:y1, x0:x1], A2[y0:y1, x0:x1]
        keep = alpha[y0:y1, x0:x1] < 0.5
        b = B[y0:y1, x0:x1]; bnavy = (b[..., 2] > b[..., 0]) & (b.mean(-1) < 120 / 255)
        bmix = (b.mean(-1) < a.mean(-1) - 25 / 255) & (b[..., 2] >= b[..., 0] - 10 / 255)   # 천과 살이 섞인 가장자리(붉은 그늘은 빼고)
        dark = ((r.mean(-1) < a.mean(-1) - 20 / 255) & ~keep) | (keep & (bnavy | bmix))   # 타원 안에 들어온 받는 그림의 천도 바꾼다
        r[dark] = a[dark]
        med = np.stack([nd.median_filter(r[..., c], size=3) for c in range(3)], -1)
        spot = r.mean(-1) < med.mean(-1) - 40 / 255                              # 홀로 어두운 점(천과 살의 경계가 남긴 것)
        r[spot] = med[spot]
        print("clean: 바꾼 화소 %d, 홀로 어두운 점 %d" % (dark.sum(), spot.sum()))
    Image.fromarray((R * 255).round().astype(np.uint8)).save(out)
    print("옮긴 넓이 %d화소, 살빛 보정(Lab) %s, 비교한 살 화소 %d" % (M.sum(), np.round(d, 1), both.sum()))


if __name__ == "__main__":
    main()
