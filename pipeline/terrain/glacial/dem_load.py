"""실제 피요르드 네 곳의 높이 타일을 이어 붙인다. 높이 = R*256 + G + B/256 - 32768 (Terrarium 형식).
SITES: 이름 -> (왼쪽 위 타일의 x, y, 위도). 한 곳은 5 x 5 타일이다."""
import math
import os

import numpy as np
from PIL import Image

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dem")
SITES = {"geiranger": (4255, 2277, 62.108), "naeroy": (4250, 2334, 60.92), "aurland": (4257, 2335, 60.90), "lysefjord": (4235, 2422, 58.99)}
def mosaic(name, z=13):
    x0, y0, lat = SITES[name]
    rows = []
    for ty in range(y0, y0 + 5):
        row = []
        for tx in range(x0, x0 + 5):
            a = np.asarray(Image.open(f"{D}/{name}_{z}_{tx}_{ty}.png").convert("RGB")).astype(np.float64)
            row.append(a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768)
        rows.append(np.hstack(row))
    h = np.vstack(rows)
    res = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
    return h, res
