"""hairlock.py: 등으로 흘러내린 머리카락의 아래(길이, 끝의 모양, 밝기)를 원본의 모양으로 다시 그린다

    python3 pipeline/body/hairlock.py <설정.json> <머리카락.png> <나갈 그림.png>

0.1.102의 머리카락은 드레스를 입은 어깨에 얹혀 있어서, 옆 가닥의 끝을 가로로 흐리게 지우기만 했다. 어깨를 드러내면 그 끝이 네모나게 잘린 조각으로 보이고, 어깨 앞으로 돌아가던 가로 띠가 겨드랑이 뒤에 검은 조각으로 흩어진다.
등의 머리는 원본보다 60 mm 길고, 끝이 뭉툭하고, 아래가 한 단계(2배) 넘게 어두웠다(12-29).
  1. squeeze: 가운데로 흘러내린 머리의 아래를 줄여 끝을 올린다.
  2. heal, clean: 구멍을 메우고, 끝의 가장자리에 묻은 어두운 색을 안쪽의 머리카락 색으로 바꾼다.
  3. lift: 줄마다 밝기를 원본에 맞춰 올린다. 그림의 아래가 게임의 그늘과 겹쳐 두 번 어두워져 있었다.
  4. 뭉툭한 끝(cut 아래)과 옆 가닥(top 아래)을 지우고, 물결치며 가늘어지는 다발을 그린다. 다발 하나는 굵은 것 하나와 그 위에서 조금씩 엇갈리는 가는 가닥 몇 개다. 결은 곧게 흐르는 윗머리(from)의 것을 다발의 휘어짐을 따라 옮겨 온다.
     물결의 마루는 밝고 골은 어둡다. 텍스처의 화소 하나는 등의 가운데에서 0.5 mm이고 옆에서는 0.08 mm라서, 다발은 화소가 아니라 mm로 그린다(arc). 화소로 그렸더니 옆 가닥이 너무 가늘어 점점이 부서져 보였다.
설정의 hair_lock(줄과 x는 2048 그림의 화소): width 머리의 칸이 차지하는 너비, arc [[x, 등의 가운데에서 잰 거리 mm], ...] 왼쪽 절반(오른쪽은 뒤집은 자리), top 이 줄부터 옆 가닥의 원래 그림을 지운다, side 가운데에서 이보다 먼 곳이 옆 가닥(mm), bottom 여기까지 고친다,
 squeeze [시작하는 줄, 지금의 끝, 새 끝], cards [위 줄, 아래 줄, 시작하는 x, 지금의 끝 x, 새 끝 x, 끝을 밝히는 정도] 세워 둔 잔머리 판의 칸, clean 가장자리에서 색을 바꿀 거리, lift [[줄, 밝히는 정도, 초록에 더 밝히는 정도, 파랑에 더 밝히는 정도(2의 거듭제곱)], ...], from [x, y, 너비, 높이] 옮겨 올 결의 자리, tone 옮겨 온 결의 밝기, wave 물결의 마루와 골의 명암, edge 다발 가장자리의 그늘, vary 다발마다 밝기가 다른 정도(2의 거듭제곱), blend 다발의 색이 나타나는 줄 수,
 start, cut, end [[가운데에서 잰 거리 mm, 줄], ...] 다발이 시작하는 줄, 원래의 머리를 자르는 줄, 다발이 끝나는 줄, jitter 끝의 길이를 흩는 정도(줄),
 every 다발의 간격(mm), half 반너비(mm), amp 물결의 폭(mm), period 물결의 길이(mm), strands 가는 가닥의 수, thin [가늘게, 굵게] 가는 가닥의 반너비(mm), gather 가운데로 모이는 정도, over [[거리 mm, 시작 줄, 끝 줄], ...] 메운 자국을 덮는 다발, seed
 rim [거리, 거리, 물결을 줄이는 몫, 안쪽으로 당기는 거리 mm, 당기는 줄 수] 가운데에서 앞의 거리부터 뒤의 거리까지 가면서 옆 가장자리의 다발로 바뀐다. 옆 가장자리는 뒤에서 모로 보여서, 가는 가닥이 점선처럼 끊긴다. 그래서 가는 가닥을 그리지 않고, 물결을 줄이고, 끝을 안쪽으로 당긴다. 많이 당기면(18 mm) 옆에서 본 머리가 꼬리처럼 가늘어진다.
 under [[거리, 시작 줄, 끝 줄, 반너비], ...] 옆 가장자리의 다발 밑에 먼저 까는, 물결 없는 넓은 다발(두 옆에 똑같이).
"""
import os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyscore as B
import common as C

ROW = .365                                                                                    # 줄 하나의 높이(mm). 흘러내린 머리의 어디에서나 거의 같다


def squeeze(im, o):
    a, e0, e1 = o["squeeze"]; W, low = o["width"], o["bottom"]; d = np.arange(low, dtype=float); n = e1 - a; q = np.clip(d - a, 0, None); src = np.minimum(np.where(d <= a, d, a + q + (e0 - e1) / n ** 2 * q * np.minimum(q, n * 1.2)), e0 + 10)
    part = im[:low, :W].copy(); c = part[..., 3:] / 255; prem = np.dstack([part[..., :3] * c, part[..., 3]]); i = np.floor(src).astype(int); f = (src - i)[:, None, None]; part = prem[i] * (1 - f) + prem[i + 1] * f; keep = part[..., 3:] / 255
    im[:low, :W] = np.dstack([np.where(keep > .02, part[..., :3] / np.maximum(keep, .02), im[i, :W, :3]), part[..., 3]])


def cards(im, o):
    """등 뒤에 세워 둔 잔머리 판의 칸(가로로 누워 있다)도 같은 만큼 줄이고 밝힌다. 두지 않으면 옷을 입은 판에서 짧아진 머리 아래로 어둡고 반투명한 띠가 삐져나온다"""
    y0, y1, x0, e0, e1, gain = o["cards"]; part = im[y0:y1, x0:e0 + 90].copy(); n = part.shape[1]; src = np.minimum(np.arange(n) * (e0 - x0) / (e1 - x0), n - 1); i = np.minimum(np.floor(src).astype(int), n - 2); f = (src - i)[None, :, None]; c = part[..., 3:] / 255; prem = np.dstack([part[..., :3] * c, part[..., 3]])
    part = prem[:, i] * (1 - f) + prem[:, i + 1] * f; keep = part[..., 3:] / 255; rgb = np.where(keep > .02, part[..., :3] / np.maximum(keep, .02), im[y0:y1, x0:e0 + 90, :3]); up = gain * np.clip(np.arange(n) / (e1 - x0), 0, 1)[None, :, None]
    im[y0:y1, x0:e0 + 90] = np.dstack([B.srgb(np.clip(B.lin(rgb / 255) * 2 ** up, 0, 1)) * 255, part[..., 3]])


def heal(im, o):
    """가운데 머리에 뚫린 구멍(속에 어두운 조각이 남아 있다)을 둘레의 색으로 메우고, 다발 사이에 점점이 찍힌 어두운 점을 지운다"""
    W, a, b = o["width"], o["top"] - 60, o["bottom"]; part = im[a:b, :W]; solid = part[..., 3] > 235; ring = nd.binary_fill_holes(solid) & ~solid; R = nd.binary_dilation(nd.binary_fill_holes(nd.binary_dilation(ring, iterations=2)), iterations=5) & nd.binary_erosion(nd.binary_fill_holes(solid), iterations=3)
    rgb = np.clip(part[..., :3], 0, 255).astype(np.uint8); full = cv2.inpaint(rgb, R.astype(np.uint8), 6, cv2.INPAINT_TELEA).astype(float); part[..., :3] = np.where(R[..., None], full * .88, part[..., :3]); part[..., 3] = np.where(R, 255, part[..., 3])
    L = np.log2(np.maximum(part[..., :3] @ [.3, .6, .1], 4)); m = nd.median_filter(L, 9); dot = nd.gaussian_filter(((m - L > .22) & (part[..., 3] > 250)).astype(float), .8)[..., None]; med = np.stack([nd.median_filter(part[..., i], 9) for i in range(3)], -1); t = np.clip(dot * 1.5, 0, 1); part[..., :3] = part[..., :3] * (1 - t) + med * t


def clean(im, o):
    part = im[o["top"] - 60:o["bottom"], :o["width"]]; good = nd.distance_transform_edt(part[..., 3] > 250) > o["clean"]; j = nd.distance_transform_edt(~good, return_indices=True)[1]; soft = np.clip(nd.gaussian_filter((~good).astype(float), 2) * 1.6, 0, 1)[..., None]; part[..., :3] = part[..., :3] * (1 - soft) + part[..., :3][j[0], j[1]] * soft


class Brush:
    """다발을 mm로 그리는 붓"""

    def __init__(self, im, straight, o):
        self.o, self.part = o, im[:o["bottom"], :o["width"]]; W = o["width"]; x, s = np.array(o["arc"], float).T; full = np.r_[x, W - 1 - x[::-1][1:]], np.r_[s, -s[::-1][1:]]; self.s = np.interp(np.arange(W), *full); self.y = np.arange(o["bottom"], dtype=float)
        fx, fy, fw, fh = o["from"]; top = o["top"]; src = B.lin(straight[..., :3] / 255); mid = self.part[top:top + 260, W // 2 - 280:W // 2 + 280]; self.src = src * (B.lin(mid[mid[..., 3] > 250][:, :3] / 255).mean(0) / src[fy:fy + fh, fx:fx + fw].mean((0, 1)))

    def stroke(self, start, end, mid, half, crest, tone, num, taper=.5):
        """mid(줄) → mm, half mm. crest(줄) → 라디안"""
        o = self.o; a, b = max(int(start), 0), min(int(end), len(self.y)); y = self.y[a:b]; t = (y - start) / (end - start); m = mid(y, t); r = half * np.clip((1 - t) / taper, 0, 1) ** .7; cols = np.nonzero((self.s > m.min() - half - 2) & (self.s < m.max() + half + 2))[0]
        if not len(cols) or b - a < 4: return
        v0, v1 = cols[0], cols[-1] + 1; off = self.s[None, v0:v1] - m[:, None]; q = np.abs(off); px = np.maximum(np.gradient(self.s)[v0:v1], .05); cover = np.clip((r[:, None] - q) / np.maximum(px * 1.6, .35) + .5, 0, 1) * (r[:, None] > .12); rim = np.clip(1 - q / np.maximum(r[:, None], .1), 0, 1)
        fx, fy, fw, fh = o["from"]; gx = fx + (off * 3.0 + num * 37) % fw; z = (y[:, None] - start + num * 53) % (2 * fh); gy = np.broadcast_to(fy + np.where(z < fh, z, 2 * fh - 1 - z), gx.shape); grain = np.stack([nd.map_coordinates(self.src[..., k], [gy, gx], order=1) for k in range(3)], -1)
        dim = o["tone"] + tone + o["wave"] * np.cos(crest(y, t)[:, None] + off / np.maximum(r[:, None], 1) * .8) + o["edge"] * np.log2(np.clip(.45 + .55 * np.clip(rim * 2.2, 0, 1), .1, 1)); col = B.srgb(np.clip(grain * 2 ** dim[..., None], 0, 1)) * 255
        P = self.part[a:b, v0:v1]; seen = np.clip((y - start) / o["blend"], 0, 1)[:, None]; empty = P[..., 3] < 128; f = np.where(empty, cover > .02, cover * seen)[..., None]; P[..., :3] = P[..., :3] * (1 - f) + col * f; P[..., 3] = np.maximum(P[..., 3], cover * 255)


def main(cfg_path, src, dest):
    o = C.config(cfg_path)["hair_lock"]; im = np.asarray(Image.open(src)).astype(float).copy(); W, top, low = o["width"], o["top"], o["bottom"]; straight = im.copy(); squeeze(im, o); cards(im, o); heal(im, o)
    clean(im, o); table = np.array(o["lift"], float); all_, green, blue = (np.interp(np.arange(low), table[:, 0], table[:, i]) for i in (1, 2, 3)); gain = np.stack([all_, all_ + green, all_ + blue], -1)[:, None]; im[:low, :W, :3] = B.srgb(np.clip(B.lin(im[:low, :W, :3] / 255) * 2 ** gain, 0, 1)) * 255
    brush = Brush(im, straight, o); y = np.arange(low)[:, None]; at = lambda k, s: np.interp(np.abs(s), *np.array(o[k], float).T); part = im[:low, :W]; part[..., 3] *= np.clip((at("cut", brush.s)[None] - y) / 6 + .5, 0, 1) * ~((np.abs(brush.s)[None] > o["side"]) & (y >= top))
    rng = np.random.default_rng(o["seed"]); far = abs(brush.s[0]); m = int(np.ceil((far - 3) / o["every"])); s = np.arange(-m, m + 1) * (far - 3) / m; s = s + rng.uniform(-.2, .2, len(s)) * o["every"]; phase = np.cumsum(rng.normal(0, .9, len(s))); locks = [(c, min(at("start", c) + rng.uniform(-1, 1) * o["blend"] * .8, top - o["blend"] if abs(c) > o["side"] - 8 else 1e9), at("end", c) + rng.uniform(-1, 1) * o["jitter"], f) for c, f in zip(s, phase)]
    for n, (c, a, b, half) in enumerate(o.get("under", [])):                                    # 옆 가장자리의 밑바탕: 다발 사이의 틈으로 가장 바깥 다발만 따로 떠서 점선처럼 보였다. 물결 없는 넓은 다발로 틈을 먼저 메운다
        for k in (-1, 1): brush.stroke(a, b, lambda y, t: k * c * (1 - o["gather"] * t), half, lambda y, t: 0 * y + k * n, -.12, 100 + n * 7 + k, taper=.6)
    order = [(c, a, b, rng.uniform(0, 6)) for c, a, b in o.get("over", [])] + [locks[i] for i in rng.permutation(len(locks))]
    for n, (c, a, b, f) in enumerate(order):
        amp, lam, half, tone, pull = o["amp"] * rng.uniform(.75, 1.2), o["period"] * rng.uniform(.88, 1.12), o["half"] * rng.uniform(.8, 1.2), rng.normal(0, o["vary"]), o["gather"]; rim = np.clip((abs(c) - o["rim"][0]) / (o["rim"][1] - o["rim"][0]), 0, 1); amp *= 1 - o["rim"][2] * rim; half *= 1 + .4 * rim
        def path(d, k, g): return lambda y, t: c * (1 - pull * t) - np.sign(c) * o["rim"][3] * rim * np.clip((y - a) / o["rim"][4], 0, 1) ** 1.5 + d * half * (1 - .35 * t) + amp * k * (.55 + .6 * t) * np.sin(2 * np.pi * (y - a) * ROW / lam + f + g)
        def crest(g): return lambda y, t: 2 * np.pi * (y - a) * ROW / lam + f + g
        brush.stroke(a, b, path(0, 1, 0), half, crest(0), tone, n * 5)
        fat = 1 + 1.2 * np.clip((abs(c) - 120) / 20, 0, 1)                                    # 옆 가장자리는 뒤에서 모로 보여서, 가는 가닥이 점점이 끊겨 보였다. 굵게, 적게 그린다
        for k, d in enumerate(np.linspace(-.85, .85, o["strands"]) if rim < .3 else [-.5 * np.sign(c)]):
            g = rng.normal(0, .3); brush.stroke(a + rng.uniform(0, 80), b + rng.uniform(-.9, .6) * o["jitter"] * 1.6, path(d + rng.uniform(-.15, .15), rng.uniform(.85, 1.35), g), fat * rng.uniform(*o["thin"]), crest(g), tone + rng.normal(.05, .16), n * 5 + k + 1, taper=.8)
    Image.fromarray(np.clip(np.round(im), 0, 255).astype(np.uint8)).save(dest); print("흘러내린 머리의 아래를 다시 그림: 다발 %d개, 나간 파일 %s" % (len(order), dest))


if __name__ == "__main__": main(*sys.argv[1:4])
