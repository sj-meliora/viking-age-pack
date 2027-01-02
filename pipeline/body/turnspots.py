"""turnspots.py: 각도별 빛 지도(lady-turn-skin.png)에 번져 들어간 점을 지운다.

    python3 pipeline/body/turnspots.py <설정.json> <지금 지도.png> <나갈 png>

빛 지도는 도는 영상에 게임을 맞춰 만들므로, 영상에만 있는 점이 흐린 얼룩으로 남는다(영주의 아내의 살에는 점을 넣지 않는다).
설정(turn_spots): 자리마다 layers 고칠 층, at 살 텍스처의 화소 [x, y], r [가로, 세로] 반지름(살 텍스처의 화소). 타원의 안을 둘레의 값으로 매끄럽게(라플라스 방정식) 메운다.
"""
import json, sys
import numpy as np
from PIL import Image


def main(cfg, src, dest):
    spots = json.load(open(cfg))["turn_spots"]; m = np.asarray(Image.open(src).convert("RGB")).astype(float).copy(); n = m.shape[1]; k = n / 2048
    yy, xx = np.mgrid[:n, :n]
    for s in spots:
        a = np.deg2rad(s.get("turn", 0)); dx, dy = xx - s["at"][0] * k, yy - s["at"][1] * k; u, v = dx * np.cos(a) + dy * np.sin(a), dy * np.cos(a) - dx * np.sin(a); hole = (u / (s["r"][0] * k)) ** 2 + (v / (s["r"][1] * k)) ** 2 < 1
        for L in s["layers"]:
            q = m[L * n:(L + 1) * n]; was = q[hole].copy()
            for _ in range(4000):
                mean = (np.roll(q, 1, 0) + np.roll(q, -1, 0) + np.roll(q, 1, 1) + np.roll(q, -1, 1)) / 4; step = np.abs(mean[hole] - q[hole]).max(); q[hole] = mean[hole]
                if step < .01: break
            print("층 %d, 자리 %s: 화소 %d개, 가장 많이 밝힌 값 %.0f" % (L, s["at"], hole.sum(), (q[hole] - was).max()))
    Image.fromarray(np.clip(m + .5, 0, 255).astype(np.uint8)).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:4])
