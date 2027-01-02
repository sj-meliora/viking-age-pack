"""neckgrain.py: 목과 쇄골의 살에 정면 사진의 잔결을 입힌다. 색과 넓은 음영은 그대로 둔다.

    MODELS=<폴더> python3 pipeline/body/neckgrain.py <설정.json> <모델.glb> <살 텍스처.png> <몸 텍스처.png> <나갈 폴더>

얼굴에 모공을 입힌 뒤(photopaint.py의 grain)로 목만 밀랍처럼 매끈해 보였다. 가는 결이 정면에서 원본 0.028, 게임 0.006이었다(0.8 mm보다 가는 결의 log 표준편차).
- 정면 사진에서 턱 밑의 목 한 조각을 떼어, 넓은 음영을 빼고 가는 결만 남긴다. 그 조각을 그대로 이어 붙이면 거울 무늬가 보여서, 굵기와 방향의 분포(주파수의 크기)만 재고 자리는 난수로 정한 결을 새로 만든다. 사진의 목에는 점이 없고, 튀는 값은 limit로 누른다.
- 결의 자리는 텍스처의 화소로 정한다. 모형의 높이와 목의 둘레로 정하면 턱 밑처럼 눕혀진 면에서 결이 나이테처럼 늘어졌다. 두 텍스처에서 결의 굵기가 같도록 화소의 빽빽함을 재서 맞춘다.
- 이미 결이 있는 곳에는 모자라는 만큼만 더한다. 턱 끝과 두 귓불을 지나는 면의 아래에만 입히고, 쇄골 밑에서 옅어진다.
설정: neck_grain = {photo, patch 턱 끝에서 본 조각 [왼, 위, 오른, 아래](사진의 mm), band 남길 결의 굵기(mm), limit, gain, unit 사진의 1 mm가 모형에서 몇 mm인가, chin/lobe 면을 정하는 점(m, glb의 좌표), down 텍스처마다 얼굴의 아래쪽인 축, soft 면에서 옅어지는 폭(m), low [옅어지기 시작하는 높이, 사라지는 높이](m)}. 값은 Claude가 정했다
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F


def main(cfg, glb, skin, limb, dest):
    S = json.load(open(cfg))["neck_grain"]; T = F.Tools(); im = np.asarray(Image.open(os.path.join(F.ROOT, S["photo"])).convert("RGB")); P = T.points(im); mm = np.linalg.norm(P[468] - P[473]) / 69; x, y = P[152]; a, b, c, d = [v * mm for v in S["patch"]]
    L = np.log(F.lin(im).mean(-1) + 1e-3); hi = L - nd.gaussian_filter(L, S["band"] * mm / 2); hi = hi[int(y + b):int(y + d), int(x + a):int(x + c)]; hi = S["limit"] * np.tanh(hi / S["limit"]); w_ = np.outer(np.hanning(hi.shape[0]), np.hanning(hi.shape[1])); amp = np.abs(np.fft.rfft2((hi - hi.mean()) * w_, (1024, 1024))); amp = nd.gaussian_filter(amp, 1.2, mode="wrap"); std = hi.std(); hi = np.fft.irfft2(amp * np.exp(1j * np.angle(np.fft.rfft2(np.random.default_rng(7).standard_normal((1024, 1024))))), (1024, 1024)); hi *= std / hi.std()
    print("사진의 목: 결의 판 %dx%d 화소, 결의 크기 %.3f" % (hi.shape[1], hi.shape[0], hi.std()))
    sys.path.insert(0, os.path.join(F.ROOT, "pipeline", "people", "turn")); import common, ingame; from paint import texels
    pr = ingame.read_glb(glb)[0]; chin, lobe = np.array(S["chin"], float), np.array(S["lobe"], float); up = np.cross(lobe - chin, lobe * [-1, 1, 1] + [2 * chin[0], 0, 0] - chin); up *= np.sign(up[1]) / np.linalg.norm(up)
    for nm, src in (("skin", skin), ("limb", limb)):
        im = np.asarray(Image.open(src)).copy(); n = im.shape[0]; q = pr[nm]; t, w = texels(common.GL(n, n, 1), q["uv"][q["t"]], n); yy, xx = np.nonzero(t >= 0); X = np.einsum("ik,ikj->ij", w[yy, xx], q["v"][q["t"][t[yy, xx]]])
        k = np.clip(-((X - chin) @ up) / S["soft"], 0, 1) * np.clip((X[:, 1] - S["low"][1]) / (S["low"][0] - S["low"][1]), 0, 1) * (np.abs(X[:, 0] - chin[0]) < .13); k = k * k * (3 - 2 * k)
        if nm == "skin" and im.shape[2] > 3: k = k * np.clip(1 - (im[yy, xx, 3].astype(float) - 134) / 30, 0, 1)      # 머리카락을 그린 곳에는 입히지 않는다
        on = k > .003; yy, xx, X, k = yy[on], xx[on], X[on], k[on]
        if not len(k): continue
        den = q["uv"][q["t"]]; e1, e2 = den[:, 1] - den[:, 0], den[:, 2] - den[:, 0]; area = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) * n * n; real = np.linalg.norm(np.cross(q["v"][q["t"][:, 1]] - q["v"][q["t"][:, 0]], q["v"][q["t"][:, 2]] - q["v"][q["t"][:, 0]]), axis=1); tr = np.unique(t[yy, xx]); px = np.sqrt(np.median(area[tr] / np.maximum(real[tr], 1e-12))) / 1e3 * S["unit"]      # 사진의 1 mm에 텍스처의 화소가 몇 개인가
        tile = nd.gaussian_filter(hi, .45 * mm / px); u, v = (xx, yy) if S["down"][nm] == "y" else (yy, xx); g = nd.map_coordinates(tile, [v * mm / px % tile.shape[0], u * mm / px % tile.shape[1]], order=1, mode="grid-wrap")
        A = F.lin(im[..., :3]) + 1e-4; own = np.log(A.mean(-1)); win = np.zeros((n, n)); win[yy, xx] = 1; s0 = S["band"] * px / 2; f = nd.gaussian_filter(win, s0) + 1e-6; own = (own - nd.gaussian_filter(own * win, s0) / f) * win; W = 4 * px; have = nd.gaussian_filter(own ** 2, W) / (nd.gaussian_filter(win, W) + 1e-6); need = np.sqrt(np.clip(1 - have[yy, xx] / (tile.std() ** 2 * S["gain"] ** 2), 0, 1))
        add = np.zeros((n, n)); add[yy, xx] = g * k * need * S["gain"]; edge = (win == 0) & (t < 0); i = nd.distance_transform_edt(win == 0, return_distances=False, return_indices=True); near = edge & (nd.distance_transform_edt(win == 0) < 6); add[near] = add[i[0][near], i[1][near]]
        out = A * np.exp(add)[..., None] - 1e-4; out = np.where(out > .0031308, 1.055 * np.maximum(out, 1e-9) ** (1 / 2.4) - .055, 12.92 * out); hit = np.abs(add) > 1e-4; im[..., :3][hit] = np.clip(out[hit] * 255 + .5, 0, 255).astype(np.uint8)
        Image.fromarray(im).save(os.path.join(dest, os.path.basename(src))); print("%s: 화소 %d개, 1 mm에 %.1f화소, 있던 결 %.3f, 더한 결 %.3f" % (nm, len(k), px, np.sqrt(np.median(have[yy, xx][k > .8])) if (k > .8).any() else 0, add[yy, xx][k > .8].std() if (k > .8).any() else 0))


if __name__ == "__main__": main(*sys.argv[1:6])
