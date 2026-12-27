"""배에 붙은 물(뱃전의 거품, 비친 배)이 깜박이는지 잰다: python3 ride_strip.py <구간 폴더>...

shimmer.py와 boil.py는 물의 면에 붙은 무늬를 좇는다. 배를 따라 움직이는 거품은 그 눈으로 보면 늘 틀리게 나온다. 배를 탄 구간의
카메라는 배를 따라가므로, 여기에서는 화면을 옮기지 않고 그대로 견준다. 물이 아닌 것(배)의 가장자리에서 10~40화소 떨어진 물만 보고,
이어진 세 장의 밝기의 둘째 차분(0~255)의 평균과 40을 넘게 튀는 화소의 몫을 낸다.
보지 않는 것: 배에서 먼 물, 배가 도는 구간(배가 화면에서 돌아간다).
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

WATER = (0, 255, 255) # review_mask.gdshaderinc의 RM_WATER


def grow(solid, px):
    w, h = solid.shape[1], solid.shape[0]
    im = Image.fromarray(solid.astype(np.uint8) * 255).resize((w // 4, h // 4))
    return np.asarray(im.filter(ImageFilter.MaxFilter(px // 4 * 2 + 1)).resize((w, h))) > 0


for d in sys.argv[1:]:
    files = sorted(glob.glob(os.path.join(d, "[0-9]*.png")))[:16]
    f = np.array([np.asarray(Image.open(p).convert("L"), np.float32) for p in files])
    size = (f.shape[2], f.shape[1])
    mask = np.asarray(Image.open(os.path.join(d, "m000.png")).convert("RGB").resize(size, Image.NEAREST), int)
    water = np.abs(mask - np.array(WATER)).sum(-1) < 60
    low = np.zeros_like(water)
    low[int(size[1] * 0.55):] = True # 건너편 물가와 땅의 가장자리는 뺀다
    near = water & low & grow(~water & low, 40) & ~grow(~water, 10)
    jump = np.abs(f[:-2] - 2 * f[1:-1] + f[2:])[:, near]
    print("%-40s %6d화소  평균 %5.2f  튀는 화소 %5.2f%%" % (d.rstrip("/")[-40:], near.sum(), jump.mean(), 100 * (jump > 40).mean()))
