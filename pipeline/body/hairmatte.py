"""hairmatte.py: 그림에서 머리카락만 배경(흰 벽, 살, 옷)에서 떼어 내고, 크게 키워 결을 따라 가는 가닥을 더한다

    pip install pymatting        # 투명도를 푸는 데에만 쓴다 (MIT)
    python3 pipeline/body/hairmatte.py <그림.png> <x0,y0,x1,y1> <모델 폴더> <나갈 그림.webp>

hairback.py가 머리카락 텍스처에 옮길 원본을 만든다. 나간 그림은 상자(x0,y0,x1,y1)를 다섯 배로 키운 투명한 그림이다.
1. 살은 붉고 머리카락은 노랗다. 밝기, 색, 색의 기운(a*/b*), 결의 거칠기로 머리카락과 살을 가르고, 갈리지 않는 가장자리만 닫힌 꼴 매팅으로 투명도를 푼다.
2. 원본의 머리카락은 1 cm에 9화소뿐이라 게임에서 가까이 보면 흐리다. 구조 텐서로 결의 방향을 구하고, 잡음을 그 방향으로 흘려(LIC) 머리카락 굵기의 옅은 명암을 더한다.
"""
import os, sys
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


def strands(F, A, steps=22, pace=2.4, amount=.16):
    big = cv2.resize(np.round(np.dstack([F, A]).clip(0, 1) * 255).astype(np.float32) / 255, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC).clip(0, 1); F, A = big[..., :3], big[..., 3]
    L = nd.gaussian_filter(F @ np.float32([.3, .59, .11]), UP * .6); gx, gy = nd.sobel(L, 1), nd.sobel(L, 0); J = [nd.gaussian_filter(q, UP * 2.2) for q in (gx * gx, gy * gy, gx * gy)]; th = .5 * np.arctan2(2 * J[2], J[0] - J[1]) + np.pi / 2
    s = np.where(np.sin(th) < 0, -1, 1); vx, vy = (np.cos(th) * s).astype(np.float32), (np.sin(th) * s).astype(np.float32); noise = nd.gaussian_filter(np.random.default_rng(3).standard_normal(L.shape), .8).astype(np.float32); yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]].astype(np.float32); acc = noise.copy()
    for d in (1, -1):
        x, y = xx.copy(), yy.copy()
        for i in range(steps): a, b = (cv2.remap(v, x, y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT) for v in (vx, vy)); x += d * pace * a; y += d * pace * b; acc += cv2.remap(noise, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    acc -= nd.gaussian_filter(acc, 6); acc /= acc.std(); return gam(lin(F) * (2 ** (amount * np.clip(acc, -2.5, 2.5)))[..., None]).clip(0, 1), np.clip(A + np.clip(A * (1 - A) * 4, 0, 1) * .22 * np.clip(acc, -2, 2), 0, 1)


if __name__ == "__main__":
    src, box, models, out = sys.argv[1:5]; F, A = strands(*matte(np.asarray(Image.open(src).convert("RGB")), [int(v) for v in box.split(",")], models)); q = np.dstack([F, A]); q[A < .004, :3] = 0
    Image.fromarray(np.round(q * 255).astype(np.uint8)).save(out, **({"quality": 95, "method": 6} if out.endswith(".webp") else {})); print("머리카락을 떼어 냄", out, q.shape)
