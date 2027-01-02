"""skinpatch.py: 살 텍스처에서 어느 그림에도 잘 보이지 않는 자리(입술 밑, 입꼬리, 콧구멍)에 남은 엉뚱한 색의 조각을 고친다.

    python3 pipeline/body/skinpatch.py <설정.json> <지금 텍스처.png> <나갈 png> [spots | limb]

원본 사진과 영상을 옮기는 단계는 잘 보이는 화소만 칠한다. 그래서 정면에서도 옆에서도 비스듬한 자리에는 옛 텍스처의 주황색, 흰색 조각이 남고, 게임에서는 콧구멍과 아랫입술에 주황색 테로 보인다.
설정: skin_patch.spots(얼굴의 텍스처)와 skin_patch.limb(몸의 텍스처) = [{name, how, at [x, y], r [x, y] 또는 poly [[x, y], ...], soft 옅어지는 폭(화소), ...}]
- how "around": 조각을 지우고 둘레의 색으로 잇는다(cv2.inpaint). 결이 끊기지 않게 둘레의 잔결만큼 고운 결을 얹는다.
- how "melt": 자리의 테두리에 있는 색을 안쪽으로 고르게 이어서 채운다(라플라스 방정식). 위는 그늘이고 아래는 밝은 살인 입꼬리처럼, 둘레의 색이 쪽마다 다른 자리에 쓴다. hole보다 어두운 화소(입 안)는 테두리로 보지 않고 그대로 둔다.
- how "mirror": 반대쪽 얼굴의 같은 자리를 뒤집어 옮긴다. 옮긴 것과 테두리의 색 차이는 안쪽으로 고르게 이어서(라플라스 방정식) 빛의 좌우 차이는 남긴다. sum은 뒤집는 축(두 자리의 y의 합)이고, off는 메시의 밖이라 테두리로 보지 않을 다각형이다.
- how "skin": 천의 곁에 남은 자국을 지운다. 천(남색)은 건드리지 않고, 색은 다각형 밖의 살에서만 가져온다. wide는 살을 모으는 폭이다.
- how "join": 끈과 천 사이의 가는 틈을 천의 색으로 메운다. gap 화소의 두 배보다 좁은 틈만 메워진다.
- how "dark": 빛이 닿지 않는 구멍. color의 색으로 amount만큼 덮는다.
- how "rim": 콧구멍처럼 까만 구멍의 가장자리를 부드럽게 잇는다. 구멍(at, r)의 color에서 둘레의 살까지 r의 out배 폭에 걸쳐 옅어진다. 가장자리에 남은 밝은 조각과 톱니가 사라진다.
- how "even": 결(fine 화소보다 가는 것)과 넓은 명암(wide 화소보다 넓은 것)은 두고, 그 사이의 얼룩만 편다. tone은 색조를, light는 밝기를 펴는 몫이다. 파란 천은 빼고 잰다.
- how "specks": 천이나 끈에서 떨어져 나온 짙은 점만 찾아 둘레의 살로 지운다. 둘레보다 dark만큼 어둡고 most 화소보다 작은 덩이이고, 천(굵은 남색)에서 apart 화소 넘게 떨어진 것만 지운다.
- how "warm": 밝기는 두고 색조만 color의 것으로 amount만큼 옮긴다. 둘레에 본받을 색이 없는 골에 쓴다.
- how "tone": 밝기는 두고 색조만 둘레의 살에 맞춘다. amount만큼 옮긴다. wide는 둘레를 보는 폭이다.
4번째 채널(머리카락의 자리 등)은 건드리지 않는다.
"""
import json, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd


def shape(sp, size):
    H, W = size
    if "poly" in sp:
        m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).polygon([tuple(p) for p in sp["poly"]], fill=1); m = np.asarray(m) > 0
    else:
        yy, xx = np.mgrid[:H, :W]; m = ((xx - sp["at"][0]) / sp["r"][0]) ** 2 + ((yy - sp["at"][1]) / sp["r"][1]) ** 2 <= 1
    v = np.clip(1 - nd.distance_transform_edt(~m) / max(sp.get("soft", 2), 1e-3), 0, 1); return m, v * v * (3 - 2 * v)


def main(cfg, src, dest, key="spots"):
    spots = json.load(open(cfg))["skin_patch"][key]; whole = np.asarray(Image.open(src).convert("RGBA")).copy(); im = whole[..., :3].astype(np.float32); rng = np.random.default_rng(5)
    for sp in spots:
        im = im.astype(np.float32); m, v = shape(sp, im.shape[:2]); was = im.copy()
        if sp["how"] == "around":
            ys, xs = np.nonzero(v > 0); pad = 24; c = np.s_[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad]
            new = cv2.inpaint(np.clip(im[c] + .5, 0, 255).astype(np.uint8), (v[c] > .5).astype(np.uint8), sp.get("radius", 4), cv2.INPAINT_TELEA).astype(np.float32)
            hi = im[c] - nd.gaussian_filter(im[c], (1.5, 1.5, 0)); ring = (v[c] <= 0) & (nd.distance_transform_edt(v[c] <= 0) < 10); g = rng.standard_normal(m[c].shape); g = nd.gaussian_filter(g, .6); new += (g / g.std() * np.median(np.abs(hi[ring])) * 1.2)[..., None]
            im[c] = im[c] * (1 - v[c][..., None]) + new * v[c][..., None]
        elif sp["how"] == "melt":
            ys, xs = np.nonzero(m); c = np.s_[ys.min() - 12:ys.max() + 12, xs.min() - 12:xs.max() + 12]; a = im[c]; hole = nd.binary_dilation(a.mean(-1) < sp.get("hole", 40), iterations=2); inside = m[c]; ring = ~inside & ~hole; b = np.stack([nd.gaussian_filter(a[..., i] * ring, 1.2) / (nd.gaussian_filter(ring.astype(np.float32), 1.2) + 1e-5) for i in range(3)], -1)
            at = nd.distance_transform_edt(~ring, return_indices=True)[1]; new = np.where(ring[..., None], b, b[at[0], at[1]]); free = inside | hole
            for _ in range(sp.get("steps", 3000)): q = np.pad(new, ((1, 1), (1, 1), (0, 0)), "edge"); new = np.where(free[..., None], (q[2:, 1:-1] + q[:-2, 1:-1] + q[1:-1, 2:] + q[1:-1, :-2]) / 4, new)
            hi = a - nd.gaussian_filter(a, (1.5, 1.5, 0)); g = nd.gaussian_filter(rng.standard_normal(inside.shape), .6); new = new + (g / g.std() * np.median(np.abs(hi[ring])) * 1.2)[..., None]; k = (v[c] * ~nd.binary_erosion(hole, iterations=2))[..., None]; im[c] = a * (1 - k) + new * k
        elif sp["how"] == "mirror":
            ys, xs = np.nonzero(m); c = np.s_[ys.min() - 12:ys.max() + 12, xs.min() - 12:xs.max() + 12]; a = im[c]; b = im[sp["sum"] - (ys.max() + 12) + 1:sp["sum"] - (ys.min() - 12) + 1, c[1]][::-1]; inside = m[c]; off = shape({"poly": sp["off"], "soft": 0}, im.shape[:2])[0][c] if "off" in sp else np.zeros_like(inside); free = inside | off
            ring = ~free; w = nd.gaussian_filter(ring.astype(np.float32), 3) + 1e-5; d = np.stack([nd.gaussian_filter((a - b)[..., i] * ring, 3) / w for i in range(3)], -1); at = nd.distance_transform_edt(~ring, return_indices=True)[1]; new = np.where(ring[..., None], d, d[at[0], at[1]])
            for _ in range(sp.get("steps", 6000)): q = np.pad(new, ((1, 1), (1, 1), (0, 0)), "edge"); new = np.where(free[..., None], (q[2:, 1:-1] + q[:-2, 1:-1] + q[1:-1, 2:] + q[1:-1, :-2]) / 4, new)
            k = v[c][..., None]; im[c] = a * (1 - k) + (b + new) * k
        elif sp["how"] == "skin":
            cloth = nd.binary_dilation((im[..., 2] > im[..., 0]) & (im.mean(-1) < 90), iterations=1); f = (~m & ~cloth & ~nd.binary_dilation(cloth, iterations=2)).astype(np.float32); den = nd.gaussian_filter(f, sp["wide"]) + 1e-5; new = np.stack([nd.gaussian_filter(im[..., i] * f, sp["wide"]) / den for i in range(3)], -1)
            v = v * ~cloth; im = im * (1 - v[..., None]) + new * v[..., None]
        elif sp["how"] == "join":
            cloth = (im[..., 2] > im[..., 0]) & (im.mean(-1) < 90); yy, xx = np.mgrid[-sp["gap"]:sp["gap"] + 1, -sp["gap"]:sp["gap"] + 1]; full = nd.binary_closing(cloth, yy ** 2 + xx ** 2 <= sp["gap"] ** 2) & m
            deep = nd.binary_erosion(cloth, iterations=1); at = nd.distance_transform_edt(~deep, return_indices=True)[1]; hit = full & ~deep; im = np.where(hit[..., None], im[at[0], at[1]], im); v = hit.astype(float)
        elif sp["how"] == "specks":
            ys, xs = np.nonzero(m); c = np.s_[max(ys.min() - 30, 0):ys.max() + 30, max(xs.min() - 30, 0):xs.max() + 30]; a = im[c]; L = a.mean(-1); blue = a[..., 2] > a[..., 0]
            lab, n = nd.label(blue & (L < 90), np.ones((3, 3))); size = np.bincount(lab.ravel()); size[0] = 0; cloth = nd.binary_dilation((size >= 400)[lab], iterations=sp.get("apart", 4))
            low = (nd.percentile_filter(L, 60, size=21) - L > sp["dark"]) & ~cloth & m[c]; lab, n = nd.label(low, np.ones((3, 3))); size = np.bincount(lab.ravel()); size[0] = 0; hit = nd.binary_dilation(((size >= 3) & (size <= sp["most"]))[lab], iterations=2) & ~cloth
            new = cv2.inpaint(np.clip(a + .5, 0, 255).astype(np.uint8), hit.astype(np.uint8), 4, cv2.INPAINT_TELEA).astype(np.float32); im[c] = np.where(hit[..., None], new, a); v = np.zeros_like(v); v[c] = hit
        elif sp["how"] == "warm": c = np.array(sp["color"], np.float32); im = im * (1 - v[..., None] * sp["amount"]) + c / c.mean() * im.mean(-1, keepdims=True) * v[..., None] * sp["amount"]
        elif sp["how"] == "dark": im = im * (1 - v[..., None] * sp["amount"]) + np.array(sp["color"], np.float32) * v[..., None] * sp["amount"]
        elif sp["how"] == "rim":
            yy, xx = np.mgrid[:im.shape[0], :im.shape[1]]; d = np.hypot((xx - sp["at"][0]) / sp["r"][0], (yy - sp["at"][1]) / sp["r"][1]); o = sp["out"]; st = lambda a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((d - a) / (b - a), 0, 1))
            f = ((d > 1 + o) & (im.mean(-1) > sp.get("dark", 90))).astype(np.float32); w = sp.get("wide", 3); den = nd.gaussian_filter(f, w) + 1e-5; skin = np.stack([nd.gaussian_filter(im[..., i] * f, w) / den for i in range(3)], -1)
            t = st(1 - sp.get("inner", .3), 1 + o)[..., None]; v = 1 - st(1 + o, 1 + 1.8 * o); new = np.array(sp["color"], np.float32) * (1 - t) + skin * t; hi = im - nd.gaussian_filter(im, (1.2, 1.2, 0)); im = im * (1 - v[..., None]) + (new + np.clip(hi, -4, 4) * t) * v[..., None]
        elif sp["how"] == "even":
            lab = cv2.cvtColor(im / 255, cv2.COLOR_RGB2LAB); f = nd.binary_erosion(im[..., 0] > im[..., 2], iterations=2).astype(np.float32); blur = lambda a, w: nd.gaussian_filter(a * f, w) / (nd.gaussian_filter(f, w) + 1e-4)
            for i, k in enumerate((sp["light"], sp["tone"], sp["tone"])): lab[..., i] -= (blur(lab[..., i], sp["fine"]) - blur(lab[..., i], sp["wide"])) * v * f * k
            im = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB) * 255
        else:
            lab = cv2.cvtColor(im / 255, cv2.COLOR_RGB2LAB); f = (v <= 0).astype(np.float32); w = sp["wide"]; den = nd.gaussian_filter(f, w) + 1e-4
            for i in (1, 2): lab[..., i] += (nd.gaussian_filter(lab[..., i] * f, w) / den - lab[..., i]) * v * sp["amount"]
            im = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB) * 255
        print("%s: %d화소, 바뀐 양의 평균 %.1f" % (sp["name"], (v > .1).sum(), np.abs(im - was)[v > .1].mean()))
    whole[..., :3] = np.clip(im + .5, 0, 255); Image.fromarray(whole).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:5])
