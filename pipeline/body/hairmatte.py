"""hairmatte.py: 그림에서 머리카락만 배경(흰 벽, 살, 옷)에서 떼어 내고, 크게 키워 결을 따라 가는 가닥을 더한다

    pip install pymatting        # 투명도를 푸는 데에만 쓴다 (MIT)
    python3 pipeline/body/hairmatte.py <그림.png> <x0,y0,x1,y1> <모델 폴더> <나갈 그림.webp> [설정.json]

hairback.py가 머리카락 텍스처에 옮길 원본을 만든다. 나간 그림은 상자(x0,y0,x1,y1)를 다섯 배로 키운 투명한 그림이다.
1. 살은 붉고 머리카락은 노랗다. 밝기, 색, 색의 기운(a*/b*), 결의 거칠기로 머리카락과 살을 가르고, 갈리지 않는 가장자리만 닫힌 꼴 매팅으로 투명도를 푼다.
2. 원본의 머리카락은 1 cm에 9화소뿐이라 게임에서 가까이 보면 흐리다. 구조 텐서로 결의 방향을 구하고, 잡음을 그 방향으로 흘려(LIC) 머리카락 굵기의 옅은 명암을 더한다.
3. 설정을 주면(뒷모습) 어깨 아래를 한 번 더 떼어 낸다(fine). 1의 방법은 살 위로 가늘게 빠지는 끝을 놓쳐서, 양옆의 가닥이 뜯긴 듯 뭉툭하게 끝났다. 세 배로 키운 그림에서 둘레의 살보다 노란 정도와 밝은 줄을 결의 방향으로 모아 재고, 머리카락의 몸통과 이어진 것만 남긴다. 끝에 비친 살빛은 머리카락의 노란 기운으로 돌린다.
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.cluster.vq import kmeans2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import see as SEE

UP = 5                                                                                      # 키우는 배율
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
gam = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, None) ** (1 / 2.4) - .055)


def matte(im, box, models):
    from pymatting import estimate_alpha_cf, estimate_foreground_ml
    seg = SEE.hair(im, SEE.model_file(models, "selfie_multiclass.tflite", SEE.SEG_URL)).astype(np.float32); seg = cv2.resize(seg, im.shape[1::-1]) if seg.shape != im.shape[:2] else seg
    cut = np.s_[box[1]:box[3], box[0]:box[2]]; c, h = im[cut], seg[cut] > .5; a = c / 255.; L = a @ [.3, .59, .11]; rough = nd.gaussian_filter((L - nd.gaussian_filter(L, 2.5)) ** 2, 2) ** .5; lab = cv2.cvtColor(c, cv2.COLOR_RGB2LAB).astype(float)
    hue = nd.gaussian_filter(lab[..., 1] - 128, .7) / np.maximum(nd.gaussian_filter(lab[..., 2] - 128, .7), 4); wall = (lab[..., 0] > 232) & (np.hypot(lab[..., 1] - 128, lab[..., 2] - 128) < 14); y = np.arange(len(h))[:, None] * np.ones(h.shape[1])
    core = nd.binary_erosion(h, iterations=16) & (y < 380); skin = ~nd.binary_dilation(h, iterations=14) & ~wall; f = np.dstack([lab, hue * 60, np.log(rough + 2e-3) * 12])

    def one(q):
        d = f - q.mean(0); C = np.cov(q.T) + np.eye(q.shape[1]) * 2; return -.5 * np.einsum("...i,ij,...j", d, np.linalg.inv(C), d) - .5 * np.linalg.slogdet(C)[1]

    def mix(q, k): l = kmeans2(q, k, seed=1, minit="++")[1]; return np.logaddexp.reduce([one(q[l == i]) + np.log((l == i).mean()) for i in range(k) if (l == i).sum() > 60], 0)

    r = nd.gaussian_filter(mix(f[core], 4) - mix(f[skin], 3), .8); near = nd.binary_dilation(h, iterations=26); tri = np.full(h.shape, .5); tri[(r > 5) & nd.binary_erosion(h, iterations=5)] = 1; tri[core & (r > 1)] = 1
    tri[((r < -4) & ~wall) | ~near] = 0; tri[nd.binary_erosion(wall)] = 0; alpha = estimate_alpha_cf(a, tri); return estimate_foreground_ml(a, alpha), alpha


def fine(c, A0, height, low=150., U=3):
    """어깨 아래(height < low cm)에서 살 위로 가늘게 빠지는 끝까지 떼어 낸다. c 상자로 자른 그림, A0 matte()의 투명도, height 줄마다 게임의 높이(cm). U배로 키운 색과 투명도를 돌려준다"""
    from pymatting import estimate_foreground_ml
    st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1)); G = nd.gaussian_filter; f = c.astype(np.float32) / 255; big = lambda v: cv2.resize(v.astype(np.float32), None, fx=U, fy=U, interpolation=cv2.INTER_CUBIC); H = height[:, None] * np.ones(c.shape[1])
    lab = cv2.cvtColor(f, cv2.COLOR_RGB2LAB); red = lambda q, s: G(q[..., 1], s) / np.maximum(G(q[..., 2], s), 4); wall = (lab[..., 0] > 86) & (np.hypot(lab[..., 1], lab[..., 2]) < 13); skin = (A0 < .02) & ~nd.binary_dilation(wall, iterations=3) & (lab[..., 0] > 40) & (lab[..., 2] > 10)

    def ground(v, sig=22):          # 머리카락 밑에 있을 살의 값: 둘레의 살에서 번져 온 값
        w = G(skin.astype(float), sig) + 1e-6; g = G(np.where(skin, v, 0), sig) / w; e = nd.distance_transform_edt(w < .02, return_distances=False, return_indices=True); return g[e[0], e[1]]

    hue = red(lab, .6); own = np.median(hue[nd.binary_erosion(A0 > .5, iterations=6) & (H < 146) & (lab[..., 0] > 50)]); Ls, hs = big(ground(lab[..., 0])), big(ground(hue)); lb = cv2.cvtColor(big(f).clip(0, 1), cv2.COLOR_RGB2LAB); L = lb[..., 0]; gold = (hs - red(lb, .8 * U)) / np.maximum(hs - own, .08); ridge = G(L, .45 * U) - G(L, 3.2 * U)
    gy, gx = nd.sobel(G(L, .7 * U), 0), nd.sobel(G(L, .7 * U), 1); J = [G(q, 2.2 * U) for q in (gx * gx, gy * gy, gx * gy)]; th = .5 * np.arctan2(2 * J[2], J[0] - J[1]) + np.pi / 2; s = np.where(np.sin(th) < 0, -1, 1); vx, vy = (np.cos(th) * s).astype(np.float32), (np.sin(th) * s).astype(np.float32); yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]].astype(np.float32)

    def along(v, steps, pace=1.5):          # 결의 방향으로 앞뒤의 값을 모은다. 한 화소짜리 잡음이 가장자리를 톱니로 만들지 않는다
        v = v.astype(np.float32); acc = v.copy()
        for d in (1, -1):
            x, y = xx.copy(), yy.copy()
            for i in range(steps): a, b = (cv2.remap(q, x, y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT) for q in (vx, vy)); x += d * pace * a; y += d * pace * b; acc += cv2.remap(v, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return acc / (2 * steps + 1)

    ya, ra, A3 = along(gold, 9), along(ridge, 6), big(A0).clip(0, 1); yellow = st((ya - .46 - .2 * st((141 - big(H)) / 6)) / .30) * st((G(np.abs(ridge), 1.6 * U) - .7) / .8); line = st((ra - .8) / 1.5) * st((ya - .12) / .22); dark = st((Ls * .84 - L) / 7.) * st((A3 - .5) / .3) * nd.binary_erosion(A3 > .6, iterations=4 * U)          # 노란 곳, 조금이라도 노란 밝은 줄, 가닥 사이의 짙은 그늘
    core = nd.binary_erosion(A3 > .7, iterations=13 * U); E = np.where(nd.distance_transform_edt(~(A3 > .3)) < 42 * U, np.maximum(np.maximum(yellow, line), dark), 0); E = np.maximum(E, core * (L < Ls * .93)); m = nd.label(E > .4)[0]; E = np.where((m == 0) | np.isin(m, np.unique(m[core & (m > 0)])), E, 0)          # 머리카락의 몸통과 이어진 것만 남긴다
    n, m = nd.label(E <= .45)[::-1]; small = np.bincount(m.ravel(), minlength=n + 1) < 14 * U * U; E = np.where((m > 0) & small[m], 1, E); t = np.where(nd.binary_dilation(big(wall) > .3, iterations=3 * U), 0, st((low - big(H)) / 4)); A = A3 * (1 - t) + st((G(E, .35 * U) - .25) / .5) * t
    F = estimate_foreground_ml(big(f).clip(0, 1).astype(np.float64), A.astype(np.float64)); q = cv2.cvtColor(F.astype(np.float32), cv2.COLOR_RGB2LAB); q[..., 1] = np.where(big(H) < low - 2, np.minimum(q[..., 1] / np.maximum(q[..., 2], 4), own + .04) * q[..., 2], q[..., 1]); return cv2.cvtColor(q, cv2.COLOR_LAB2RGB).clip(0, 1), A


def strands(F, A, steps=22, pace=2.4, amount=.16, up=UP):
    big = cv2.resize(np.round(np.dstack([F, A]).clip(0, 1) * 255).astype(np.float32) / 255, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC).clip(0, 1); F, A = big[..., :3], big[..., 3]
    L = nd.gaussian_filter(F @ np.float32([.3, .59, .11]), UP * .6); gx, gy = nd.sobel(L, 1), nd.sobel(L, 0); J = [nd.gaussian_filter(q, UP * 2.2) for q in (gx * gx, gy * gy, gx * gy)]; th = .5 * np.arctan2(2 * J[2], J[0] - J[1]) + np.pi / 2
    s = np.where(np.sin(th) < 0, -1, 1); vx, vy = (np.cos(th) * s).astype(np.float32), (np.sin(th) * s).astype(np.float32); noise = nd.gaussian_filter(np.random.default_rng(3).standard_normal(L.shape), .8).astype(np.float32); yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]].astype(np.float32); acc = noise.copy()
    for d in (1, -1):
        x, y = xx.copy(), yy.copy()
        for i in range(steps): a, b = (cv2.remap(v, x, y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT) for v in (vx, vy)); x += d * pace * a; y += d * pace * b; acc += cv2.remap(noise, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    acc -= nd.gaussian_filter(acc, 6); acc /= acc.std(); return gam(lin(F) * (2 ** (amount * np.clip(acc, -2.5, 2.5)))[..., None]).clip(0, 1), np.clip(A + np.clip(A * (1 - A) * 4, 0, 1) * .22 * np.clip(acc, -2, 2), 0, 1)


if __name__ == "__main__":
    src, box, models, out = sys.argv[1:5]; im, box = np.asarray(Image.open(src).convert("RGB")), [int(v) for v in box.split(",")]; F, A = matte(im, box, models)
    if len(sys.argv) > 5: o = json.load(open(sys.argv[5]))["hair"]["locks"]; b = o["back"]; s = (b["foot"] - b["top"]) / o["tall"]; F, A = strands(*fine(im[box[1]:box[3], box[0]:box[2]], A, o["tall"] - (np.arange(box[3] - box[1]) + box[1] - b["top"]) / s), up=UP / 3)
    else: F, A = strands(F, A)
    q = np.dstack([F, A]); q[A < .004, :3] = 0
    Image.fromarray(np.round(q * 255).astype(np.uint8)).save(out, **({"quality": 95, "method": 6} if out.endswith(".webp") else {})); print("머리카락을 떼어 냄", out, q.shape)
