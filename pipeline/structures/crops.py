"""밭의 작물(보리, 귀리)의 그림을 코드로 그린다. (#19)

쓰는 법:
    python3 pipeline/structures/crops.py <out_dir>

만드는 것 (<out_dir>):
- crops.png: 가까이에서 보는 줄기의 그림(RGBA). 가로로 네 칸이다: 보리 둘, 귀리 둘. 한 칸이 폭 0.5 m, 높이 1.0 m를 덮는다.
- crops_barley.png, crops_oats.png: 멀리서 보는 밭의 윗면 그림(RGB, 위아래와 좌우가 이어진다). 한 장이 2 m다.
- crops_edge.png: 25 m 밖의 밭에 세우는 이삭 띠의 그림(RGBA, 좌우가 이어진다). 폭 3.2 m, 높이 0.4 m다. 윗줄이 보리, 뒤집은 아랫줄이
  귀리다. RGB는 색이 아니라 평균과의 비율(선형, 절반)이고, 게임이 먼 밭의 색에 곱한다. 그래서 윗면과 색이 어긋나지 않는다.

모양 (Claude가 정한 결정): 늦여름에 거의 익은 밭이다. 보리는 이삭이 고개를 숙이고 긴 까끄라기가 뻗는다. 귀리는 이삭이 가지에
성기게 매달리고 보리보다 희고 푸른 기가 남는다. 색의 기준은 references/farm-summer.jpg와 farm-autumn.jpg의 밭이다.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

CW, CH = 384, 768  # 한 칸의 화소
SS = 3
PXM = CH * SS / 1.0  # 1 m의 화소 (초과 표본)


def finish(im):
    """초과 표본으로 그린 RGBA 그림을 줄이고, 투명한 곳을 둘레의 색으로 채운다. garden.py도 쓴다."""
    a = np.asarray(im).astype(float) / 255
    H, W = a.shape[:2]
    # 투명한 곳의 색을 가까운 줄기의 색으로 채운 뒤 줄인다. 그래야 밉맵에서 가장자리가 검어지지 않는다
    al = a[..., 3]
    A = a[..., 3].reshape(H // SS, SS, W // SS, SS).mean((1, 3))
    rgb = np.stack([(a[..., c] * al).reshape(H // SS, SS, W // SS, SS).mean((1, 3)) for c in range(3)], -1)
    num, den = rgb.copy(), A.copy()
    fill, wsum = np.zeros_like(rgb), np.zeros_like(A)
    for sg in (0.0, 1.5, 4, 12, 40):
        n_ = num if sg == 0 else np.stack([ndimage.gaussian_filter(num[..., c], sg) for c in range(3)], -1)
        w_ = den if sg == 0 else ndimage.gaussian_filter(den, sg)
        k = np.clip(1 - wsum, 0, 1) * np.clip(w_ * 60, 0, 1)
        fill += n_ / np.maximum(w_, 1e-5)[..., None] * k[..., None]
        wsum += k
    fill /= np.maximum(wsum, 1e-5)[..., None]
    return np.dstack([np.clip(fill, 0, 1), np.clip(A * 1.25, 0, 1)])


def stalks(kind, seed):
    rng = np.random.default_rng(seed)
    W, H = CW * SS, CH * SS
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pal = {"barley": dict(stem=(176, 148, 82), leaf=(150, 134, 74), ear=(208, 172, 96), awn=(222, 194, 124)),
           "oats": dict(stem=(172, 164, 100), leaf=(140, 140, 80), ear=(210, 196, 142), awn=(196, 184, 126))}[kind]

    def col(c, k):
        return tuple(int(min(255, v * k)) for v in c) + (255,)

    def curve(p, w0, w1, c0, c1):
        """점들을 잇는 줄. 아래에서 위로 가며 폭과 밝기가 바뀐다."""
        n = len(p) - 1
        for i in range(n):
            t = i / n
            w = (w0 * (1 - t) + w1 * t) * PXM
            c = tuple(int(a * (1 - t) + b * t) for a, b in zip(c0, c1))
            d.line([tuple(p[i]), tuple(p[i + 1])], fill=c, width=max(1, int(round(w))))

    n = 15 if kind == "barley" else 13
    order = rng.permutation(n)
    for j, k in enumerate(order):
        back = j / n  # 먼저 그린 줄기(뒤)는 어둡다
        sh = 0.62 + 0.42 * back
        x0 = (0.10 + 0.80 * (k + rng.uniform(0.1, 0.9)) / n) * W
        h = rng.uniform(0.70, 0.86) * H * (0.97 if kind == "barley" else 1.0)
        lean = rng.normal(0.035, 0.05) * H
        t = np.linspace(0, 1, 14)[:, None]
        stem = np.hstack([x0 + lean * t ** 2, H - h * t])
        dark = col(pal["stem"], 0.42 * sh)
        curve(stem, 0.0042, 0.0030, dark, col(pal["stem"], sh))
        # 마른 잎: 줄기에서 비스듬히 나와 꺾인다
        for _ in range(rng.integers(1, 3)):
            s = rng.uniform(0.25, 0.72)
            b = np.array([x0 + lean * s ** 2, H - h * s])
            sd = rng.choice([-1, 1])
            Lf = rng.uniform(0.12, 0.22) * PXM
            u = np.linspace(0, 1, 9)[:, None]
            up = rng.uniform(0.3, 0.8)
            leaf = np.hstack([b[0] + sd * Lf * 0.75 * u, b[1] - Lf * (up * u - 1.1 * up * u ** 2.4)])
            kk = sh * (0.45 + 0.55 * s)
            curve(leaf, 0.0085, 0.0015, col(pal["leaf"], kk), col(pal["leaf"], kk * 1.1))
        top = stem[-1]
        if kind == "barley":
            # 이삭: 고개를 숙인 두 줄 보리. 낟알이 어긋나게 붙고 까끄라기가 이삭보다 길게 뻗는다
            sd = 1 if rng.random() < 0.72 else -1
            nod = rng.uniform(0.3, 1.9)  # 숙인 각도
            Le = rng.uniform(0.075, 0.10) * PXM
            a = np.linspace(0, 1, 11)
            ang = np.array([-math.pi / 2 + sd * nod * v ** 0.8 for v in a])
            pts = [top]
            for i in range(10):
                pts.append(pts[-1] + np.array([math.cos(ang[i]), math.sin(ang[i])]) * Le / 10)
            for i in range(10):
                dr = np.array([math.cos(ang[i]), math.sin(ang[i])])
                nr = np.array([-dr[1], dr[0]])
                for s_ in (-1, 1):
                    f = dr * 0.97 + nr * s_ * rng.uniform(0.10, 0.24)
                    La = rng.uniform(0.09, 0.13) * PXM
                    q0 = pts[i] + nr * s_ * 0.003 * PXM
                    q1 = q0 + f * La * 0.5
                    q2 = q0 + f * La + np.array([0, 0.012 * PXM])
                    d.line([tuple(q0), tuple(q1), tuple(q2)], fill=col(pal["awn"], sh * rng.uniform(0.8, 1.02)), width=max(1, int(0.0011 * PXM)))
            for i in range(10):
                dr = np.array([math.cos(ang[i]), math.sin(ang[i])])
                nr = np.array([-dr[1], dr[0]])
                for s_ in (-1, 1):
                    c = pts[i] + nr * s_ * 0.0032 * PXM
                    g = [c - dr * 0.006 * PXM, c + nr * s_ * 0.0034 * PXM, c + dr * 0.0075 * PXM, c - nr * s_ * 0.002 * PXM]
                    d.polygon([tuple(v) for v in g], fill=col(pal["ear"], sh * rng.uniform(0.82, 1.1)))
        else:
            # 이삭: 가는 가지가 층층이 나오고, 끝에 이삭알이 매달린다
            for lv in range(6):
                s = 1 - 0.034 * lv * 1.6
                b = np.array([x0 + lean * s ** 2, H - h * s])
                for sd in (-1, 1):
                    if rng.random() < 0.15:
                        continue
                    Lb = (0.018 + 0.009 * lv) * rng.uniform(0.7, 1.35) * PXM
                    e = b + np.array([sd * Lb, -Lb * rng.uniform(0.0, 0.7)])
                    m = (b + e) / 2 + np.array([0, -0.25 * Lb])
                    d.line([tuple(b), tuple(m), tuple(e)], fill=col(pal["stem"], sh), width=max(1, int(0.0012 * PXM)))
                    for _ in range(rng.integers(1, 3)):
                        c = e + rng.normal(0, 0.004, 2) * PXM
                        Lg = rng.uniform(0.017, 0.023) * PXM
                        tx = rng.normal(sd * 0.25, 0.15) * Lg
                        g = [c, c + np.array([-0.0036 * PXM + tx * 0.5, Lg * 0.55]), c + np.array([tx, Lg]), c + np.array([0.0036 * PXM + tx * 0.5, Lg * 0.5])]
                        d.polygon([tuple(v) for v in g], fill=col(pal["ear"], sh * rng.uniform(0.85, 1.1)))
    return finish(im)



def top(kind, seed, N=512):
    """밭의 윗면: 한쪽으로 고개를 숙인 이삭들. 2 m가 한 장이고 가장자리가 이어진다."""
    rng = np.random.default_rng(seed)
    S = 2
    M = N * S
    ppm = M / 2.0
    base = {"barley": (104, 80, 42), "oats": (106, 98, 58)}[kind]
    ear = {"barley": (206, 170, 96), "oats": (204, 190, 136)}[kind]
    im = Image.new("RGB", (M, M), base)
    d = ImageDraw.Draw(im)
    n = 2600 if kind == "barley" else 9500
    for i in range(n):
        x, y = rng.uniform(0, M, 2)
        k = 0.50 + 0.55 * (i / n) ** 1.3  # 나중에 그린 것(위)이 밝다
        a = rng.normal(0.35, 0.55 if kind == "barley" else 1.1)
        L = rng.uniform(0.08, 0.17) * ppm if kind == "barley" else rng.uniform(0.02, 0.045) * ppm
        dx, dy = math.cos(a) * L, math.sin(a) * L
        k *= rng.uniform(0.86, 1.14)
        c = tuple(int(min(255, v * k)) for v in ear)
        for ox in (-M, 0, M):
            for oy in (-M, 0, M):
                if -200 < x + ox < M + 200 and -200 < y + oy < M + 200:
                    p = (x + ox, y + oy)
                    if kind == "barley":
                        d.line([p, (p[0] + dx * 0.55, p[1] + dy * 0.55)], fill=c, width=int(0.011 * ppm))
                        for s in (-0.13, 0.0, 0.13):
                            q = (p[0] + dx * 0.4, p[1] + dy * 0.4)
                            d.line([q, (q[0] + math.cos(a + s) * L * 0.8, q[1] + math.sin(a + s) * L * 0.8)], fill=c, width=2)
                    else:
                        d.line([p, (p[0] + dx, p[1] + dy)], fill=c, width=int(0.009 * ppm))
    return np.asarray(im.resize((N, N), Image.LANCZOS)).astype(float) / 255


def edge(sheet, kind, seed, W=1024, H=128):
    """밭을 낮게 옆에서 본 이삭의 띠. crops.png의 이삭 쪽을 뒤에서 앞으로 겹쳐 놓는다."""
    rng = np.random.default_rng(seed)
    ppm = W / 3.2
    out = np.zeros((H, W, 4))
    lin = sheet.copy()
    lin[..., :3] = lin[..., :3] ** 2.2
    base = np.array({"barley": (0.20, 0.135, 0.045), "oats": (0.19, 0.165, 0.065)}[kind]) * 0.7
    c0 = 0 if kind == "barley" else 2
    yy = np.arange(H)[:, None] / H
    # 줄기 사이의 어두운 속: 아래쪽은 꽉 차 있고, 위로 가며 들쭉날쭉하게 끝난다
    n = ndimage.gaussian_filter1d(rng.normal(size=W), 7, mode="wrap")
    rim = 0.60 + 0.05 * n / n.std()
    out[..., :3] = base
    out[..., 3] = np.clip((yy - rim) * H / 2.0, 0, 1)
    # 가까운 줄기는 17~25 m에서 밉맵의 옅은 알파를 0.14에서 잘라 그려서, 이삭이 한 뼘 남짓한 덩어리로 보인다. 띠도 같은 덩어리로 그려야
    # 줄기가 끝나는 자리에서 결이 이어진다. 이삭을 한 올씩 그린 첫 판은 멀리서 평균으로 뭉개져 매끈한 판이 되었다.
    D = 8
    layers = 6
    for j in range(layers):
        f = j / (layers - 1)  # 0 뒤, 1 앞
        for x0 in np.arange(0, W, 0.21 * ppm) + rng.uniform(0, 0.21 * ppm):
            k = c0 + int(rng.integers(2))
            cell = lin[:CH // 2, k * CW:(k + 1) * CW]
            if rng.random() < 0.5:
                cell = cell[:, ::-1]
            pre = np.dstack([cell[..., :3] * cell[..., 3:], cell[..., 3:]]).reshape(CH // 2 // D, D, CW // D, D, 4).mean((1, 3))
            z = ppm / CH * D * rng.uniform(0.9, 1.15)
            size = (int(pre.shape[1] * z), int(pre.shape[0] * z))
            m = np.stack([np.asarray(Image.fromarray(pre[..., q].astype(np.float32)).resize(size, Image.BICUBIC)) for q in range(4)], -1)
            al = np.clip((m[..., 3] - 0.17) * 12 + 0.5, 0, 1)
            col = np.clip(m[..., :3], 0, None) / np.maximum(m[..., 3:], 1e-3) * rng.uniform(0.70, 1.22)
            top_ = int(H * (0.02 + 0.34 * f + rng.uniform(-0.06, 0.06))) - int((0.06 if kind == "barley" else 0.27) * size[1])
            y0, y1 = max(0, -top_), min(size[1], H - top_)
            if y1 <= y0:
                continue
            xs = (int(x0 + rng.uniform(-0.1, 0.1) * ppm) + np.arange(size[0])) % W
            ys = np.arange(y0, y1) + top_
            # 뒤의 이삭에 드리우는 그늘
            sh = 1 - 0.45 * np.clip(ndimage.gaussian_filter(al, 3.5)[y0:y1], 0, 1)[..., None]
            a = al[y0:y1, :, None]
            old = out[np.ix_(ys, xs)]
            new = np.dstack([old[..., :3] * sh * (1 - a) + col[y0:y1] * a, np.maximum(old[..., 3], al[y0:y1])])
            out[np.ix_(ys, xs)] = new
    out[..., :3] *= (1.25 - 0.75 * np.clip((yy - 0.15) / 0.6, 0, 1))[..., None]  # 위의 이삭은 하늘빛을 받고 아래는 그늘진다
    w = out[..., 3:] * (yy < 0.72)[..., None]
    mean = (out[..., :3] * w).sum((0, 1)) / w.sum((0, 1))
    # 투명한 곳은 둘레의 색으로 채운다 (밉맵에서 가장자리가 검어지지 않게)
    a = out[..., 3:]
    f = np.dstack([ndimage.gaussian_filter(out[..., q] * a[..., 0], (6, 6), mode=("nearest", "wrap")) for q in range(3)])
    g = ndimage.gaussian_filter(a[..., 0], (6, 6), mode=("nearest", "wrap"))[..., None]
    rgb = out[..., :3] * a + (1 - a) * (f + mean * 1e-3) / (g + 1e-3)
    return np.dstack([np.clip(rgb / mean * 0.5, 0, 1), a])


def main(out):
    os.makedirs(out, exist_ok=True)
    sheet = np.concatenate([stalks("barley", 5), stalks("barley", 6), stalks("oats", 7), stalks("oats", 8)], 1)
    Image.fromarray((sheet * 255).round().astype(np.uint8), "RGBA").save(os.path.join(out, "crops.png"), optimize=True)
    e = np.concatenate([edge(sheet, "barley", 21), edge(sheet, "oats", 22)[::-1]], 0)
    Image.fromarray((e * 255).round().astype(np.uint8), "RGBA").save(os.path.join(out, "crops_edge.png"), optimize=True)
    t = np.concatenate([top("barley", 11), top("oats", 12)], 1)
    for i, k in enumerate(("barley", "oats")):
        Image.fromarray((t[:, i * 512:(i + 1) * 512] * 255).round().astype(np.uint8)).save(os.path.join(out, f"crops_{k}.png"), optimize=True)
    cov = [round(float(sheet[:, i * CW:(i + 1) * CW, 3].mean()), 3) for i in range(4)]
    mean = [(t[:, i * 512:(i + 1) * 512].mean((0, 1)) * 255).round().astype(int).tolist() for i in range(2)]
    print("coverage", cov, "top mean", mean, [os.path.getsize(os.path.join(out, f)) // 1000 for f in ("crops.png", "crops_barley.png", "crops_oats.png")], "KB")


if __name__ == "__main__":
    main(sys.argv[1])
