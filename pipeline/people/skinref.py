# 한 그림의 살결(잔무늬)을 같은 사람, 같은 구도의 다른 그림에서 빌려 온다. 명암과 넓은 색은 받는 그림의 것을 두고,
# 튼살 같은 줄, 거친 모공, 작은 붉은 자국처럼 좁은 폭의 무늬만 주는 그림의 것으로 바꾼다.
#
#   python3 pipeline/people/skinref.py <받는 그림> <주는 그림> <나갈 그림> --poly=x,y;x,y;... [--poly=...] [--own=x,y;...] [--sl=10] [--sc=20] [--feather=10]
#
# 주는 그림은 받는 그림 쪽으로 광류(DIS)로 맞춘 뒤 쓴다. 두 그림의 윤곽이 몇 화소 안에서 겹쳐야 한다(같은 자세의 다른 판).
# poly: 살결을 바꿀 곳(받는 그림의 좌표). 팔과 손처럼 주는 그림에 없는 것이 들어가지 않게 잡는다. 여러 번 줄 수 있다.
# own: 주는 그림의 같은 자리가 살이 아닐 때(두 그림의 천의 가장자리가 다를 때) 쓴다. 그 안에서는 받는 그림의 넓은 명암과 아주 고운 결(ofine, 기본 0.8화소)을 0.6배로만 남기고 그 사이 폭의 무늬를 지운다.
#      흐림은 own 안의 살끼리만 하므로, 팔의 가장자리처럼 지켜야 할 선은 own 밖에 두고 잡는다. 가장자리는 ofeather(기본 3화소)에 걸쳐 섞는다.
# sl: 밝기(L)에서 바꿀 무늬의 폭(가우스 흐림의 시그마, 화소). sc: 색(a, b)에서 바꿀 무늬의 폭.
# 두 그림 모두 살인 곳만 바꾼다(남색 천, 흰 배경, 끈은 뺀다). 몸의 윤곽 바로 안쪽은 두 그림이 어긋날 수 있어 6화소 들어와서부터 바꾼다.
import sys
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as nd
from skimage.color import rgb2lab, lab2rgb


def figure(a):
    m = a.min(-1) < 225
    m = nd.binary_opening(m, iterations=2); lab, n = nd.label(m)
    return nd.binary_fill_holes(lab == np.argmax(np.bincount(lab.ravel())[1:]) + 1)


def skin(a, fig):
    navy = (a[..., 2] > a[..., 0] + 5) & (a.mean(-1) < 140)
    dark = (a.mean(-1) < 70) & (a[..., 2] > a[..., 0] - 10)                 # 끈처럼 짙고 붉지 않은 것(점처럼 작은 짙은 자국은 아래에서 다시 살로 본다)
    dark = dark & ~np.isin(nd.label(dark)[0], np.nonzero(np.bincount(nd.label(dark)[0].ravel()) < 40)[0])
    return fig & ~nd.binary_dilation(navy | dark, iterations=3)


def main():
    pos = [x for x in sys.argv[1:] if not x.startswith("--")]
    opt = {}
    polys = []; owns = []
    for x in sys.argv[1:]:
        if x.startswith("--poly="): polys.append(x[7:])
        elif x.startswith("--own="): owns.append(x[6:])
        elif x.startswith("--"): k, _, v = x[2:].partition("="); opt[k] = v
    dst, src, out = pos
    sl, sc, feather = float(opt.get("sl", 10)), float(opt.get("sc", 20)), float(opt.get("feather", 10))
    A = np.asarray(Image.open(dst).convert("RGB")); B = np.asarray(Image.open(src).convert("RGB"))
    assert A.shape == B.shape, (A.shape, B.shape)
    ga, gb = cv2.cvtColor(A, cv2.COLOR_RGB2GRAY), cv2.cvtColor(B, cv2.COLOR_RGB2GRAY)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    flow = dis.calc(ga, gb, None)                                        # A(x) ≈ B(x + flow(x))
    flow = np.stack([nd.gaussian_filter(flow[..., i], 12) for i in range(2)], -1)
    flow = np.clip(flow, -20, 20)
    h, w = ga.shape; X, Y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    Bw = cv2.remap(B, X + flow[..., 0], Y + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    fa, fb = figure(A), figure(Bw)
    both = skin(A, fa) & skin(Bw, fb) & nd.binary_erosion(fa & fb, iterations=6)
    def fill(ps):
        M = np.zeros((h, w), np.uint8)
        for p in ps:
            pts = np.array([[int(v) for v in q.split(",")] for q in p.split(";")], np.int32)
            cv2.fillPoly(M, [pts], 1)
        return M > 0
    region = fill(polys) & both
    sa = skin(A, fa) & nd.binary_erosion(fa, iterations=6)
    oreg = fill(owns) & sa & ~region
    alpha = np.clip(nd.distance_transform_edt(region) / feather, 0, 1)
    oalpha = np.clip(nd.distance_transform_edt(oreg) / float(opt.get("ofeather", 3)), 0, 1)
    La, Lb = rgb2lab(A / 255.), rgb2lab(Bw / 255.)
    wgt = both.astype(float)
    def low(v, s):                                                        # 살끼리만 흐린다: 천이나 배경의 색이 살로 번지지 않게
        return nd.gaussian_filter(v * wgt, s) / np.maximum(nd.gaussian_filter(wgt, s), 1e-3)
    R = La.copy()
    for c, s in ((0, sl), (1, sc), (2, sc)):
        R[..., c] = low(La[..., c], s) + (Lb[..., c] - low(Lb[..., c], s))
    fine = float(opt.get("ofine", .8))                                  # 남길 고운 결의 폭(화소). 가는 튼살도 2~3화소라서 작게 잡는다
    wa = oreg.astype(float)                                              # own 안의 살끼리만 흐린다: 팔과 몸의 경계가 번지지 않게
    def lowa(v, s): return nd.gaussian_filter(v * wa, s) / np.maximum(nd.gaussian_filter(wa, s), 1e-3)
    O = La.copy()
    for c, s in ((0, sl), (1, sc), (2, sc)):
        O[..., c] = lowa(La[..., c], s) + (La[..., c] - nd.gaussian_filter(La[..., c], fine)) * .6
    Rr = lab2rgb(R) * 255.; Or = lab2rgb(O) * 255.
    res = Rr * alpha[..., None] + A * (1 - alpha[..., None])
    res = Or * oalpha[..., None] + res * (1 - oalpha[..., None])
    Image.fromarray(res.round().clip(0, 255).astype(np.uint8)).save(out)
    mv = np.hypot(flow[..., 0], flow[..., 1])[region]
    print("스스로 고르게 한 넓이 %d화소" % oreg.sum())
    print("바꾼 넓이 %d화소, 맞춘 움직임 중앙값 %.1f화소(가장 큰 값 %.1f)" % (region.sum(), np.median(mv) if mv.size else 0, mv.max() if mv.size else 0))


if __name__ == "__main__":
    main()
