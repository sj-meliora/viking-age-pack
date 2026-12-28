"""eyeball.py: 눈알의 그림(살 텍스처의 구석)을 정면 사진의 눈동자에서 다시 그린다.

    MODELS=<폴더> python3 pipeline/body/eyeball.py <설정.json> <지금 살 텍스처.png> <나갈 png>

사용자: "45도에서 눈이 죽어보이는데 그것도 해결하면 좋겠네"(12-28). 맺힌 빛은 셰이더(look.lamp)가 그리고, 여기서는 눈동자의 크기, 색, 테두리를 원본에 맞춘다. 지금 것은 원본보다 5% 크고, 푸른빛이 세고, 테두리가 가는 선처럼 짙었다.
- 사진의 두 눈에서 눈꺼풀과 맺힌 빛이 가리지 않은 아래쪽만 극좌표로 펴서, 자리마다 두 눈 가운데 하나의 무늬를 쓰고 위쪽은 아래쪽을 뒤집어 채운다. 눈꺼풀의 그늘은 각도마다의 넓은 밝기를 고르게 해서 지운다. 테두리의 색은 아래 눈꺼풀이 닿지 않는 양옆에서만 잰다.
- 밝기는 지금 눈동자의 밝기에 tint를 곱한 것으로 맞춘다. 흰자는 지금의 색을 두고, 눈동자의 둘레만 부드럽게 잇는다.
설정: eye_ball = {photo 정면 사진, radius 눈동자의 반지름(눈알 그림의 반을 1로), tint 눈동자의 색에 곱하는 값, edge 테두리가 흰자로 번지는 폭(반지름의 비), detail 무늬의 세기, white 흰자의 색에 곱하는 값}. 값은 Claude가 정했다
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F


def polar(im, c, R, na=720, nr=64, far=1.25):
    a, r = np.meshgrid(np.radians(np.arange(na) * 360 / na), (np.arange(nr) + .5) / nr * far, indexing="ij"); x, y = c[0] + R * r * np.cos(a), c[1] + R * r * np.sin(a)
    return np.stack([nd.map_coordinates(im[..., k], [y, x], order=1) for k in range(3)], -1)


def circle(im, c, R):
    """눈동자의 테두리를 아래쪽에서 다시 잡는다: 밝기가 가장 가파르게 바뀌는 원"""
    g = nd.gaussian_filter(F.lin(im).mean(-1), 1.0); best = None; a = np.radians(np.r_[np.arange(-10, 50, 2), np.arange(130, 191, 2)])
    for dx in np.arange(-3, 3.1, .5):
        for dy in np.arange(-3, 3.1, .5):
            for r in np.arange(R * .88, R * 1.12, .5):
                f = lambda q: nd.map_coordinates(g, [c[1] + dy + q * np.sin(a), c[0] + dx + q * np.cos(a)], order=1).mean(); e = f(r + 1.5) - f(r - 1.5)
                if best is None or e > best[0]: best = (e, np.array([c[0] + dx, c[1] + dy]), r)
    return best[1], best[2]


def main(cfg, tex, dest):
    cfg = json.load(open(cfg)); S = cfg["eye_ball"]; T = F.Tools(); im = np.asarray(Image.open(os.path.join(F.ROOT, S["photo"])).convert("RGB")); P = T.points(im); A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; x0, y0, n = A["eye"]
    out = np.asarray(Image.open(tex)).copy(); old = F.lin(out[y0:y0 + n, x0:x0 + n, :3]); L = F.lin(im); eyes = []
    for i in (468, 473):
        c, R = circle(im, P[i], np.linalg.norm(P[i + 1] - P[i]) * .5 + np.linalg.norm(P[i + 3] - P[i]) * .5); print("사진의 눈동자", c.round(1), "반지름 %.1f 화소" % R); p = polar(L, c, R); side = np.r_[0:80, 280:360]; ring = np.r_[60:130, 230:300]; q = np.clip((np.arange(64) / 64 * 1.25 - .80) / .1, 0, 1)[:, None]; mean = (np.median(p[ring], 0) * (1 - q) + np.median(p[side], 0) * q)[None]; wide = nd.gaussian_filter1d(nd.uniform_filter1d(p, 9, axis=1), 14, axis=0, mode="wrap"); eyes.append((p / np.maximum(wide, 1e-4), mean[0]))
    half = np.arange(720); fold = np.where(half < 360, half, 719 - half); lo = 40; hi = 320; seg = np.clip(fold, lo, hi); seg = np.where(fold < lo, 2 * lo - fold, seg); seg = np.where(fold > hi, 2 * hi - fold, seg)          # 아래쪽 20~160도만 쓰고, 그 밖은 뒤집어 잇는다
    grain = np.where((half < 360)[:, None, None], eyes[0][0][seg], eyes[1][0][seg]); grain = 1 + (grain - 1) * np.clip((.95 - np.arange(64) / 64 * 1.25) / .1, 0, 1)[None, :, None]; grain = np.maximum(grain, 1e-3) ** S["detail"]; prof = (eyes[0][1] + eyes[1][1]) / 2                                               # 반지름마다의 색
    yy, xx = np.mgrid[:n, :n]; h = n / 2; dx, dy = (xx + .5 - h) / h, (yy + .5 - h) / h; r = np.hypot(dx, dy) / S["radius"]; an = np.degrees(np.arctan2(dy, dx)) % 360 * 2; far = 1.25; ri = np.clip(r / far * 64 - .5, 0, 63)
    I = np.stack([nd.map_coordinates(np.concatenate([grain, grain[:1]])[..., k], [an, ri], order=1) * np.interp(ri, np.arange(64), prof[:, k]) for k in range(3)], -1)
    r0 = np.hypot(dx, dy); mid_old = np.median(old[(r0 > .26) & (r0 < .38)], 0); mid = np.median(I[(r > .55) & (r < .8)], 0); I = I * (mid_old * np.array(S["tint"]) / mid)[None, None]
    pupil = 1 - np.clip((r - .30) / .12, 0, 1); I = I * (1 - .75 * pupil[..., None])          # 동공은 사진에서도 검지만, 흐려진 가장자리의 밝기는 줄인다
    far_ = r0 > .52; ang = np.stack([nd.gaussian_filter(np.where(far_, old[..., k], 0), 10) / np.maximum(nd.gaussian_filter(far_.astype(float), 10), 1e-3) for k in range(3)], -1) * np.array(S["white"]); w = np.clip((r - (1 - S["edge"])) / (2 * S["edge"]), 0, 1); w = (w * w * (3 - 2 * w))[..., None]
    white = np.where((r0 > .6)[..., None], old * np.array(S["white"]), ang); new = I * (1 - w) + white * w; new = np.where(new > .0031308, 1.055 * np.maximum(new, 1e-9) ** (1 / 2.4) - .055, 12.92 * new); out[y0:y0 + n, x0:x0 + n, :3] = np.clip(new * 255 + .5, 0, 255).astype(np.uint8); Image.fromarray(out).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:4])
