"""원해의 땅: 실제 노르웨이 로포텐 제도의 헤닝스베르(Henningsvær) 앞바다 (#76).

사용자가 2026-12-28에 "배경은 실제 지형 중에서 적당한 곳을 참고해"라고 해서 실제 높이 자료를 쓴다. 곳은 Claude가 골랐다:
오래된 대구 어장이고, 낮은 바위섬 뒤로 보가칼렌(Vågakallen) 산이 바로 솟는다. 후보 열한 곳을 바다에서 본 모습으로 견줬다.

자료: AWS의 공개 Terrain Tiles(Terrarium 형식). 노르웨이의 높이는 © Kartverket, CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). 물 밑의 깊이와 10 m보다 잔 굴곡은 자료에 없어서 여기에서 더한다.

좌표: 가운데(CENTER)에서 동쪽 x, 북쪽 y (m), 물 높이 0. 거리와 높이는 실제와 같다.
"""
import math
import os
import ssl
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fjord as F  # noqa: E402  (노이즈만 쓴다)

CENTER = (68.137, 14.225)     # 위도, 경도
# 배로 다닐 수 있는 어장: 가운데 x, y와 반지름 x, y (모서리가 둥근 네모). 처음에는 2.9 x 2.6 km였는데, 사용자가 너무 넓어서 섬까지 한참
# 기다린다고 해서 2026-12-29에 섬이 있는 북서쪽으로 옮기며 1.7 x 1.5 km로 줄였다
RANGE = (150.0, 450.0, 850.0, 750.0)
ENTER = (130.0, 600.0, 6.0)  # 배가 나타나는 곳과 뱃머리의 방위(도)
BANKS = [(180.0, 800.0, 150.0), (690.0, 420.0, 150.0), (60.0, 20.0, 150.0)]  # 물고기가 모이는 곳: x, y, 반지름
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png"
CACHE = Path(__file__).resolve().parent / "glacial" / "dem"  # .gitignore에 있다
HARBOUR = (-620.0, 160.0, 2440.0, 3020.0)  # 항구의 둘레: x, x, y, y
LAND = 0.6                    # 자료의 높이가 이보다 낮으면 물로 본다 (m)


def _tile(k):
    p = CACHE / ("%d_%d_%d.png" % k)
    if not p.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)
        with urllib.request.urlopen(URL % k, context=ctx, timeout=60) as r:
            p.write_bytes(r.read())
    a = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


class Dem:
    """가운데에서 km 안의 높이. at(x, y)로 읽는다."""

    def __init__(self, z, km):
        lat, lon = CENTER
        n = 256 * 2 ** z
        self.cx = (lon + 180) / 360 * n
        self.cy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        self.res = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
        r = km * 1000 / self.res
        xs = range(int((self.cx - r) // 256), int((self.cx + r) // 256) + 1)
        ys = range(int((self.cy - r) // 256), int((self.cy + r) // 256) + 1)
        with ThreadPoolExecutor(12) as ex:
            t = list(ex.map(_tile, [(z, x, y) for y in ys for x in xs]))
        w = len(xs)
        self.h = np.vstack([np.hstack(t[i * w:(i + 1) * w]) for i in range(len(ys))])
        self.ox, self.oy = xs[0] * 256, ys[0] * 256
        self._no_harbour()
        # 물에서는 물가까지의 거리로 깊이를 짓는다. 섬 둘레는 얕고, 60 m 밖에서는 배에 넉넉히 깊다
        d = ndimage.distance_transform_edt(self.h < LAND) * self.res
        self.h = np.where(self.h < LAND, -np.minimum(0.16 * np.maximum(d - self.res * 0.5, 0) + 1e-3 * d ** 1.2, 80.0), self.h)

    def _no_harbour(self):
        """지금의 헤닝스베르 항구의 방파제를 지운다. 845년에는 없던 것이다. 가늘고 긴 둑만 지우고 섬은 남긴다."""
        x0, x1, y0, y1 = HARBOUR
        i0, i1 = [int(self.cx + v / self.res - self.ox) for v in (x0, x1)]
        j0, j1 = [int(self.cy - v / self.res - self.oy) for v in (y1, y0)]
        a = self.h[j0:j1, i0:i1]
        n = max(int(round(28.0 / self.res)), 1)
        k = np.hypot(*np.mgrid[-n:n + 1, -n:n + 1]) <= n
        keep = ndimage.binary_dilation(ndimage.binary_opening(a >= LAND, k), iterations=1)
        a[(a >= LAND) & ~keep] = 0.0

    def at(self, x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        v = [(self.cy - y / self.res - self.oy - 0.5).ravel(), (self.cx + x / self.res - self.ox - 0.5).ravel()]
        return ndimage.map_coordinates(self.h, v, order=1, mode="nearest").reshape(x.shape)


_D = {}


def heights(x, y):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    if not _D:
        _D["near"], _D["far"] = Dem(13, 7.0), Dem(12, 21.0)
    r = np.maximum(np.abs(x), np.abs(y))
    h = _D["far"].at(x, y)
    k = r < 6400
    if k.any():
        w = np.clip((6400 - r[k]) / 800, 0, 1)
        h[k] = h[k] * (1 - w) + _D["near"].at(x[k], y[k]) * w
    # 자료보다 잔 바위의 굴곡. 물가는 들쭉날쭉해지고, 산에서는 골과 등이 살아난다
    small = F.fractal(661, x, y, 14, 90, 1.0)
    big = F.fractal(662, x, y, 40, 260, 1.0)
    up = np.clip(h, 0, 400)
    # 빙하가 간 바위섬: 북북동으로 길게 누운 등과 고랑. 높이 자료는 이 크기의 굴곡을 뭉개서 잔디 언덕처럼 보인다
    k = (h > -2.5) & (h < 90)
    if k.any():
        a = math.radians(24)
        u, v = x[k] * math.sin(a) + y[k] * math.cos(a), x[k] * math.cos(a) - y[k] * math.sin(a)
        back = 1 - 2 * np.abs(F.fractal(663, u / 2.6, v, 9, 46, 1.0))        # 등은 둥글고 고랑은 좁다
        step = F.fractal(664, u, v / 1.7, 16, 70, 1.0)
        w = np.clip((h[k] + 2.5) / 3.0, 0, 1) * np.clip((90 - h[k]) / 40, 0, 1)
        h[k] += w * (1.7 * (back - 0.35) + 1.1 * np.round(step * 2.2) / 2.2)
    return h + small * np.where(h > -1.5, 0.55 + 0.012 * up, np.clip(1.5 + h, -8, 0) * 0.0) + big * 0.018 * up


def outside(x, y):
    """어장의 밖이면 양수(m에 가까운 값). 모서리가 둥근 네모다."""
    cx, cy, rx, ry = RANGE
    return (((np.abs(np.asarray(x) - cx) / rx) ** 4 + (np.abs(np.asarray(y) - cy) / ry) ** 4) ** 0.25 - 1) * min(rx, ry)


def paint(x0, y1, m, w, h):
    """위에서 내려다본 그림. (x0, y1)이 왼쪽 위, m은 화소 하나의 길이(m). 지도와 게임의 빠른 메뉴가 쓴다."""
    x, y = np.meshgrid(x0 + m * (np.arange(w) + 0.5), y1 - m * (np.arange(h) + 0.5))
    q = np.concatenate([heights(x[j:j + 128], y[j:j + 128]) for j in range(0, h, 128)])
    gy, gx = np.gradient(q, m)
    s = ((gx * 0.62 + gy * 0.5 + 0.8) / np.sqrt(gx ** 2 + gy ** 2 + 1)).clip(0.25, 1.3)[..., None]
    t = lambda a, b: np.clip((q - a) / (b - a), 0, 1)[..., None]  # noqa: E731
    c = np.array([163, 170, 122.0]) * (1 - t(25, 260)) + np.array([140, 138, 126.0]) * t(25, 260)
    c = c * (1 - t(560, 800)) + np.array([226, 229, 233.0]) * t(560, 800)
    c = c * (0.52 + 0.52 * s)
    d = np.clip(-q / 75.0, 0, 1)[..., None] ** 0.6
    b = np.array([140, 186, 194.0]) * (1 - d) + np.array([48, 88, 118.0]) * d
    return Image.fromarray(np.where((q > 0)[..., None], c, b).clip(0, 255).astype(np.uint8))


if __name__ == "__main__":
    X, Y = np.meshgrid(np.arange(-3000, 3000, 20.0), np.arange(-3000, 5000, 20.0))
    q = heights(X, Y)
    m = outside(X, Y) < 0
    print("높이 %.0f ~ %.0f m, 어장 안의 뭍 %.1f%%, 배가 못 가는 얕은 물까지 %.1f%%" % (q.min(), q.max(), 100 * (q[m] > 0).mean(), 100 * (q[m] > -0.5).mean()))
    print("고기 떼의 자리 깊이", [round(float(heights(np.array([b[0]]), np.array([b[1]]))[0]), 1) for b in BANKS])
