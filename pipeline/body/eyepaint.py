"""eyepaint.py: 살 텍스처에 있는 눈알 그림(홍채와 흰자)과 눈꺼풀의 테두리를 원본의 눈빛에 맞춰 손본다.

    python3 pipeline/body/eyepaint.py <설정.json> <지금 살 텍스처.png> <나갈 png>

원본의 홍채는 무늬가 거의 없는 고른 회청색인데 게임의 그림은 방사형 무늬가 진해서, 가까이에서 유리알처럼 보였다. 흰자는 원본보다 누렇고 어두웠다.
설정: eye_paint = {box 눈알 그림의 자리[u0, v0, 한 변](화소), iris 홍채의 반지름, pupil 동공의 반지름(화소), contrast 무늬를 남기는 몫, tint 홍채에 곱하는 색, ring 둘레의 짙은 테를 옅게 하는 몫(0이면 그대로), white 흰자에 곱하는 색,
  lid 눈꺼풀 [[가운데 u, v, 반지름 u, v]…]: 가장자리에 낀 주황색 테를 없앤다. 밝기는 두고 색조만 lid_soft [번지는 폭(화소), 몫]만큼 고르게 한다,
  smooth 살결만 있는 자리에 남은 가는 흉터 [[가운데 u, v, 반지름 u, v, 번지는 폭]…]}
"""
import json, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd


def main(cfg, tex, dest):
    S = json.load(open(cfg))["eye_paint"]; a = np.asarray(Image.open(tex).convert("RGBA")).copy(); u, v, n = S["box"]; e = a[v:v + n, u:u + n, :3].astype(float); yy, xx = np.mgrid[:n, :n]; r = np.hypot(xx - (n - 1) / 2, yy - (n - 1) / 2); R = S["iris"]
    k = np.arange(0, R + 3); mean = np.stack([np.interp(k, k, [e[(r >= q - 1) & (r < q + 1)][:, c].mean() for q in k]) for c in range(3)], -1); flat = np.stack([np.interp(r, k, mean[:, c]) for c in range(3)], -1)          # 반지름마다의 평균 색
    mid = mean[int(R * .72)]; lift = S["ring"] * np.clip((r / R - .78) / .2, 0, 1)[..., None]; flat = flat + (mid * .82 - flat) * lift
    new = (flat + (nd.gaussian_filter(e, (.7, .7, 0)) - flat) * S["contrast"]) * np.array(S["tint"]); inside = np.clip((R - .5 - r) / 1.5, 0, 1) * np.clip((r - S["pupil"]) / 3, 0, 1); out = e + (new - e) * inside[..., None]
    out = out * (1 + (np.array(S["white"]) - 1) * np.clip((r - R) / 2, 0, 1)[..., None]); a[v:v + n, u:u + n, :3] = np.clip(out + .5, 0, 255).astype(np.uint8)
    n = a.shape[0]; uu, vv = np.meshgrid(np.arange(n), np.arange(n)); oval = lambda q, soft: np.clip((1 + soft - np.hypot((uu - q[0]) / q[2], (vv - q[1]) / q[3])) / soft, 0, 1); c = a[..., :3].astype(np.float32)
    for q in S.get("smooth", []): m = oval(q, .5); c = c + (nd.gaussian_filter(c, (q[4], q[4], 0)) - c) * m[..., None]
    if S.get("lid"):
        lab = cv2.cvtColor((c / 255).astype(np.float32), cv2.COLOR_RGB2LAB); m = np.maximum.reduce([oval(q, .2) for q in S["lid"]]) * S["lid_soft"][1]; w = S["lid_soft"][0]; lab[..., 1:] += (nd.gaussian_filter(lab[..., 1:], (w, w, 0)) - lab[..., 1:]) * m[..., None]; c = np.where(m[..., None] > 0, cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2RGB) * 255, c)
    a[..., :3] = np.clip(c + .5, 0, 255).astype(np.uint8); Image.fromarray(a).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:4])
