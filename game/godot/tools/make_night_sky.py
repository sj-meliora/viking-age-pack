"""밤하늘의 그림 셋을 만든다 (game/godot/assets/sky/stars.png, milkyway.png, moon.png).

쓰는 법: python3 game/godot/tools/make_night_sky.py <받은 파일을 둘 폴더> [결과 폴더]

- stars.png: 맨눈에 보이는 별(6등급까지) 5,044개. 히파르코스 목록(XHIP)의 자리와 밝기, 색이다. 하늘을 정육면체의 여섯 면으로
  펴고, 면마다 128x128칸에 별 하나씩을 적는다. R, G는 칸 속의 자리, B는 밝기, A는 색지수다. 면의 둘레에는 옆 면의 칸을 한 줄 더
  붙여서, 면의 경계에 걸친 별도 잘리지 않는다. 셰이더는 화소마다 둘레의 네 칸만 읽는다.
- milkyway.png: 은하수. 은위 -32~32도의 띠다. 가까운 별을 뺀 Gaia EDR3의 그림을 게임의 노출에 맞게 눌렀다.
- moon.png: 지구에서 본 달의 앞면. NASA의 LRO 지도를 공 모양으로 편 것이다.
별의 자리는 서기 845년의 하늘에 맞춰 세차를 되돌린다. 그때에는 하늘의 북극이 지금의 북극성에서 6도쯤 떨어져 있었다.
(Claude가 정한 결정, #41. 출처와 사용 조건은 game/godot/assets/sky/README.md)
"""
import hashlib, io, json, os, sys, tarfile, urllib.request
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

SRC = {
    "d3-celestial-0.7.35.tgz": "https://registry.npmjs.org/d3-celestial/-/d3-celestial-0.7.35.tgz",
    "astraeus-0.15.1.tgz": "https://registry.npmjs.org/astraeus/-/astraeus-0.15.1.tgz",
    "astraeus-data-0.15.1.tgz": "https://registry.npmjs.org/astraeus-data/-/astraeus-data-0.15.1.tgz",
}
YEAR = 845.0
N = 128       # 면 하나의 칸
MAG0 = 6.4    # B=0인 등급
MAGR = 7.9
BAND = 32.0   # 은하수 띠의 은위(도)

cache = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "../assets/sky")
os.makedirs(cache, exist_ok=True)


def member(tgz, name):
    p = os.path.join(cache, tgz)
    if not os.path.exists(p):
        urllib.request.urlretrieve(SRC[tgz], p)
    with tarfile.open(p) as t:
        b = t.extractfile("package/" + name).read()
    print(tgz, name, len(b), hashlib.sha256(b).hexdigest()[:16])
    return b


def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])


def precess(year):
    """J2000의 적도 좌표를 그해의 적도 좌표로 (IAU 1976)."""
    t = (year - 2000.0) / 100.0
    k = np.pi / 180 / 3600
    zeta = (2306.2181 * t + 0.30188 * t**2 + 0.017998 * t**3) * k
    z = (2306.2181 * t + 1.09468 * t**2 + 0.018203 * t**3) * k
    th = (2004.3109 * t - 0.42665 * t**2 - 0.041833 * t**3) * k
    return rz(-z) @ ry(th) @ rz(-zeta)


# J2000의 적도 좌표를 은하 좌표로 (히파르코스 목록의 정의)
GAL = np.array([[-0.0548755604, -0.8734370902, -0.4838350155],
                [0.4941094279, -0.4448296300, 0.7469822445],
                [-0.8676661490, -0.1980763734, 0.4559837762]])


def unit(ra, dec):
    ra, dec = np.radians(ra), np.radians(dec)
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], -1)


def faces(p):
    """셰이더(night_sky.gdshaderinc의 night_face)와 같은 여섯 면: (면, u, v)마다. 면의 둘레 한 칸까지 넣는다."""
    x, y, z = p
    lim = 1.0 + 2.0 / N
    for f, (d, u, v) in enumerate([(z, x, y), (-z, x, y), (y, x, z), (-y, x, z), (x, y, z), (-x, y, z)]):
        if d > 0.2 and abs(u) < d * lim and abs(v) < d * lim:
            yield f, u / d, v / d


def stars():
    j = json.loads(member("d3-celestial-0.7.35.tgz", "data/stars.6.json"))["features"]
    P = precess(YEAR)
    W = N + 2
    cell = {}
    for s in j:
        ra, dec = s["geometry"]["coordinates"]
        mag = float(s["properties"]["mag"])
        try: bv = float(s["properties"]["bv"])
        except (TypeError, ValueError): bv = 0.6
        for f, u, v in faces(P @ unit(ra, dec)):
            c = np.array([(u * 0.5 + 0.5) * N + 1, (v * 0.5 + 0.5) * N + 1])
            i = np.floor(c).astype(int)
            if (i < 0).any() or (i >= W).any(): continue
            cell.setdefault((f, i[0], i[1]), []).append((mag, bv, *(c - i)))
    im = np.zeros((W, W * 6, 4), np.uint8)
    im[..., 3] = 255
    two = 0
    for (f, i, k), l in cell.items():
        # 한 칸에 둘이 들면 빛을 합쳐 하나로 그린다
        w = np.array([10 ** (-0.4 * s[0]) for s in l])
        two += len(l) > 1
        mag = -2.5 * np.log10(w.sum())
        a = np.average(np.array(l)[:, 1:], axis=0, weights=w)
        im[k, f * W + i] = [round(a[1] * 255), round(a[2] * 255), np.clip(round((MAG0 - mag) / MAGR * 255), 1, 255), np.clip(round((a[0] + 0.4) / 2.4 * 254) + 1, 1, 255)]
    print("별", len(j), "칸", len(cell), "둘이 든 칸", two)
    Image.fromarray(im, "RGBA").save(os.path.join(out, "stars.png"), optimize=True)


def milkyway():
    a = Image.open(io.BytesIO(member("astraeus-data-0.15.1.tgz", "src/textures/milky-way.jpg"))).convert("RGB")
    w, h = a.size
    y0, y1 = round(h * (0.5 - BAND / 180)), round(h * (0.5 + BAND / 180))
    a = (np.asarray(a, np.float32)[y0:y1] / 255.0) ** 2.2

    def blur(sig): return np.stack([gaussian_filter(a[..., k], sig, mode=("nearest", "wrap")) for k in range(3)], -1)
    w3 = np.array([0.2126, 0.7152, 0.0722], np.float32)
    fine, soft = blur(1.3), blur(9.0)
    lf = fine @ w3
    # 그림은 먼지의 가장자리가 찢은 종이처럼 또렷하다. 넓게 흐린 그림을 섞어 부드럽게 하고, 하늘의 바탕빛은 뺀다.
    # 0.7 제곱은 겨울 쪽(은경 150~200도)의 옅은 띠도 보이게 하면서, 밝은 자리가 한 덩어리로 뭉치지 않는 값이다
    x = np.maximum(0.65 * lf + 0.35 * (soft @ w3) - 0.006, 0.0)
    hue = 1.0 + (np.clip(fine / np.maximum(lf, 1e-3)[..., None], 0.2, 2.2) - 1.0) * 0.35 # 맨눈에는 거의 잿빛이다
    c = np.clip(hue * (0.9 * x ** 0.7)[..., None], 0, 1) ** (1 / 2.2)
    im = Image.fromarray((c * 255 + 0.5).astype(np.uint8)).resize((4096, 728), Image.LANCZOS)
    im.save(os.path.join(out, "milkyway.png"), optimize=True)
    print("은하수", im.size)


def moon(size=256):
    a = np.asarray(Image.open(io.BytesIO(member("astraeus-0.15.1.tgz", "src/assets/textures/moon-lroc-2k.jpg"))).convert("RGB"), np.float32) / 255.0
    h, w = a.shape[:2]
    ss = 4
    g = (np.arange(size * ss) + 0.5) / (size * ss) * 2 - 1
    x, y = np.meshgrid(g, -g)
    r = np.sqrt(x * x + y * y)
    k = np.minimum(1.0, 0.9995 / np.maximum(r, 1e-6)) # 둘레 밖은 둘레의 색으로 채워서 밉맵의 가장자리가 어두워지지 않게 한다
    x, y = x * k, y * k
    z = np.sqrt(np.maximum(1 - x * x - y * y, 0))
    lon, lat = np.arctan2(x, z), np.arcsin(np.clip(y, -1, 1))
    i = np.clip(((lon / (2 * np.pi) + 0.5) * w).astype(int), 0, w - 1)
    j = np.clip(((0.5 - lat / np.pi) * h).astype(int), 0, h - 1)
    d = (a ** 2.2)[j, i]
    lum = d.mean(-1, keepdims=True)
    lo, hi = np.percentile(lum[r < 0.95], [3, 97])
    t = np.clip((lum - lo) / (hi - lo), 0, 1.15)
    # 달의 바다와 고지의 밝기 차이는 실제로 두 배쯤이다. 작게 보이는 화면에서도 무늬가 읽히게 네 배쯤으로 벌린다
    c = (0.17 + 0.83 * t) * np.array([1.0, 0.965, 0.89])
    c = np.clip(c, 0, 1).reshape(size, ss, size, ss, 3).mean((1, 3)) ** (1 / 2.2)
    Image.fromarray((np.clip(c, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, "moon.png"), optimize=True)


stars(); milkyway(); moon()
M = GAL @ precess(YEAR).T
print("night_sky.gdshaderinc의 GAL0~2 (845년의 적도 좌표를 은하 좌표로):")
for r in M: print("vec3(%.7f, %.7f, %.7f)" % tuple(r))
for n in ("stars", "milkyway", "moon"): print(n, os.path.getsize(os.path.join(out, n + ".png")))
