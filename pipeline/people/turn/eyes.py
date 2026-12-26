#!/usr/bin/env python3
"""정면의 큰 그림에서 눈동자를 펴서 눈알의 텍스처를 만들고, 영상의 장마다 눈동자가 향한 곳을 푼다.

실행: python3 pipeline/people/turn/eyes.py <설정.json> <모형 폴더> <시험대 폴더> [--gaze]      (paint.py 앞. --gaze는 시선만 푼다)

영상 속의 시선은 장마다 조금씩 흔들린다. 게임의 눈동자는 따로 움직이므로, 모형을 영상과 견줄 때에는 장마다의 시선으로 눈동자를 옮겨 놓고 잰다.
결과: skin.png의 눈알 네모, <시험대 폴더>/gaze.npz (장, 왼눈의 옆과 아래, 오른눈의 옆과 아래. 눈알의 반지름에 대한 비)
"""
import sys

import numpy as np
from PIL import Image

from common import GL, ROOT, cams, frame, nd, os, proj
import conf


def iris(big, o, n):
    """눈동자를 눈알의 네모(한 변이 눈알의 지름)로 편다. 위쪽 절반은 눈꺼풀에 가리고 그늘이 져서, 아래쪽을 위아래로 뒤집어 쓴다."""
    y, x = np.mgrid[0:n, 0:n]; x, y = (x + .5) / n * 2 - 1, (y + .5) / n * 2 - 1; r = np.hypot(x, y) / o["radius"]; t = np.arctan2(np.abs(y), x); cx, cy, R = o["at"]
    rr = np.clip(r, 0, 1.12); c = np.stack([nd.map_coordinates(big[..., k], [cy + R * rr * np.sin(t), cx + R * rr * np.cos(t)], order=1) for k in range(3)], -1)
    dark = np.clip((r - o["pupil"] / o["radius"]) / .10 + .5, 0, 1)[..., None]; c = np.array(o["black"], float) * (1 - dark) + c * dark      # 동공에 비친 빛을 지운다
    w = np.array(o["white"], float); far = np.clip((np.hypot(x, y) - o["radius"]) / (1 - o["radius"]), 0, 1)[..., None]; w = w * (1 - .22 * far * np.array([.7, 1.05, 1.1])); m = np.clip((1.04 - r) / .10, 0, 1)[..., None]; m = m * m * (3 - 2 * m); return (w * (1 - m) + c * m).clip(0, 255)


def solve(cfg, work, out):
    """장마다 눈동자의 무늬를 옮겨 가며 그 장의 밝기와 가장 닮은 자리를 찾는다."""
    import score
    P, T, UV, K, e = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); S = np.asarray(Image.open(os.path.join(work, "skin.png")).convert("L"), "f4"); n = S.shape[0]; x0, y0, w = (v * n for v in e); G = np.zeros((len(cam), 4)); C = np.zeros((len(cam), 2)); dx, dy = np.meshgrid(np.arange(-.44, .441, .02), np.arange(-.24, .241, .02)); dx, dy = dx.ravel(), dy.ravel(); S = nd.gaussian_filter(S, n / 2048 * 2.5)
    for i in range(len(cam)):
        a = frame(os.path.join(out, "f"), i); l = a @ [.3, .59, .11]; Q = proj(P * 1e3, cam[i]); tid, bc = gl.ids_of(Q, T)
        for j, kd in enumerate((3, 4)):
            m = (tid >= 0) & (K[np.maximum(tid, 0)] == kd); m = nd.binary_erosion(m, iterations=1); y, x = np.nonzero(m)
            if len(y) < 60: G[i, 2 * j:2 * j + 2] = np.nan; continue
            q = ((UV[tid[y, x]] * bc[y, x][..., None]).sum(1) - e[:2]) / e[2] * 2 - 1; v = l[y, x]; k = v < np.percentile(v, 97); q, v = q[k], v[k]; v = v - v.mean()
            t = nd.map_coordinates(S, [((q[:, 1][None] - dy[:, None]).clip(-1, 1) + 1) / 2 * w + y0 - .5, ((q[:, 0][None] - dx[:, None]).clip(-1, 1) + 1) / 2 * w + x0 - .5], order=1); t -= t.mean(1, keepdims=True); c = (t @ v) / (np.linalg.norm(t, axis=1) * np.linalg.norm(v) + 1e-6) - .10 * np.hypot(dx, dy); b = c.argmax(); G[i, 2 * j:2 * j + 2] = dx[b], dy[b]; C[i, j] = c[b]
    for q in range(4):
        v = G[:, q]; ok = np.isfinite(v) & (C[:, q // 2] > .55); G[:, q] = nd.gaussian_filter1d(nd.median_filter(np.interp(np.arange(len(v)), np.flatnonzero(ok), v[ok]), 7), 2)
    np.savez(os.path.join(out, "gaze.npz"), g=G); print("시선: 첫 장 왼눈 (%.2f, %.2f) 오른눈 (%.2f, %.2f), 닮은 정도의 중앙 %.2f" % (*G[0], np.median(C[C > 0]))); return G


def gaze(out):
    p = os.path.join(out, "gaze.npz"); return np.load(p)["g"] if os.path.exists(p) else None


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["iris"]
    if "--gaze" not in sys.argv:
        big = np.asarray(Image.open(os.path.join(ROOT, cfg["close"]["front"])).convert("RGB"), "f4"); f = os.path.join(work, "skin.png"); im = Image.open(f).convert("RGBA"); n = o["size"]; im = im.resize((n, n), Image.LANCZOS) if im.size[0] != n else im; s = np.asarray(im).copy(); A = cfg["atlas"]["skin"]; x, y, w = (int(round(v * n / A["size"])) for v in A["eye"]); s[y:y + w, x:x + w, :3] = iris(big, o, w); Image.fromarray(s).save(f)
    solve(cfg, work, out)


if __name__ == "__main__":
    main()
