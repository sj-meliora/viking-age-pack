"""낚싯배가 다닐 범위의 안 (#59): 게임의 지형 자료를 위에서 내려다본 그림으로 그린다.

쓰는 법: python3 boat_range.py <게임의 data 폴더> <길.json> <출력.jpg>
길.json은 `--test=ride --out=<길.json>`이 적는다. 좌표는 게임의 것(x 동쪽, z 남쪽, m)이다.
"""
import json
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DATA, PATH, OUT = sys.argv[1:4]
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
X0, X1, Z0, Z1 = -270.0, 270.0, -70.0, 640.0
PX = 2.4
t = json.load(open(DATA + "/terrain.json"))
raw = open(DATA + "/terrain.bin", "rb").read()


def grid(k):
    g = t[k]
    return g, np.frombuffer(raw, np.float32, g["nx"] * g["nz"], g["off"]).reshape(g["nz"], g["nx"])


def sample(k, x, z):
    g, h = grid(k)
    u, v = (x - g["x0"]) / g["step"], (z - g["z0"]) / g["step"]
    ok = (u >= 0) & (v >= 0) & (u < g["nx"] - 1) & (v < g["nz"] - 1)
    i, j = np.clip(u.astype(int), 0, g["nx"] - 2), np.clip(v.astype(int), 0, g["nz"] - 2)
    a, b = np.clip(u - i, 0, 1), np.clip(v - j, 0, 1)
    return ok, (h[j, i] * (1 - a) + h[j, i + 1] * a) * (1 - b) + (h[j + 1, i] * (1 - a) + h[j + 1, i + 1] * a) * b


W, H = int((X1 - X0) * PX), int((Z1 - Z0) * PX)
x, z = np.meshgrid(np.linspace(X0, X1, W), np.linspace(Z0, Z1, H))
_, h = sample("far", x, z)
for k in ("hill", "near"):
    ok, q = sample(k, x, z)
    h = np.where(ok, q, h)
dep = np.clip(-h / 25.0, 0, 1)[..., None]
img = np.where(h[..., None] < 0, np.array([150, 190, 200]) * (1 - dep) + np.array([44, 84, 112]) * dep,
               np.array([176, 188, 140]) * (1 - np.clip(h / 120, 0, 1)[..., None]) + np.array([120, 118, 110]) * np.clip(h / 120, 0, 1)[..., None])
gy, gx = np.gradient(h, 1 / PX)
img = np.where(h[..., None] >= 0, img * (1 - 0.35 * np.clip(gx * 0.5 + gy * 0.5, -0.8, 0.8))[..., None], img)
im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
P = lambda a, b: ((a - X0) * PX, (b - Z0) * PX)

# 범위의 안: 물가에서 배 한 척만큼 떨어지고(깊이 1.5 m), 물가에서 130 m까지
RANGE_Z, RANGE_X = 160.0, 120.0
inside = (h < -1.5) & (((x + 5) / RANGE_X) ** 4 + np.maximum(z - 20, 0) ** 4 / (RANGE_Z - 20) ** 4 < 1) & (z > 20)
lay = np.zeros((H, W, 4), np.uint8)
lay[inside] = (255, 214, 92, 70)
edge = inside ^ (np.roll(inside, 2, 0) & np.roll(inside, -2, 0) & np.roll(inside, 2, 1) & np.roll(inside, -2, 1) & inside)
lay[edge] = (255, 205, 70, 255)
im = Image.alpha_composite(im, Image.fromarray(lay))
d = ImageDraw.Draw(im)
f = lambda s: ImageFont.truetype(FONT, s)


def tag(a, b, s, size=24, fill=(255, 255, 255), dx=0, dy=0):
    u, v = P(a, b)
    d.text((u + dx, v + dy), s, font=f(size), fill=fill, stroke_width=3, stroke_fill=(20, 30, 36), anchor="mm")


path = json.load(open(PATH))
d.line([P(*p) for p in path], fill=(255, 255, 255), width=4)
for i in range(20, len(path) - 4, 44):
    a, b = np.array(path[i], float), np.array(path[i + 3], float)
    u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]])
    d.polygon([P(*(b + u * 5)), P(*(a + n * 3)), P(*(a - n * 3))], fill=(255, 255, 255))
hw = 8.1
d.rectangle([*P(-hw, -17.1), *P(hw, -10.9)], fill=(120, 84, 54), outline=(40, 26, 16), width=2)
j = t["jetty"]
d.line([P(*j["a"]), P(*j["b"])], fill=(120, 84, 54), width=6)
wf = t["waterfall"][-1]  # 물에 닿는 자리
d.ellipse([P(wf[0], wf[2])[0] - 9, P(wf[0], wf[2])[1] - 9, P(wf[0], wf[2])[0] + 9, P(wf[0], wf[2])[1] + 9], fill=(255, 255, 255), outline=(20, 30, 36), width=2)
tag(0, -28, "집"); tag(7, 27, "선착장", dx=70)
tag(wf[0], wf[2], "폭포", dy=30)
tag(-5, 148, "낚싯배가 다닐 범위의 안", 28, (255, 226, 130), dy=0)
tag(-22, 78, "시험에서 도는 길", 21); tag(-22, 78, "266 m, 2분 20초", 18, dy=26)
south = next(v for v in np.arange(170, 638, 1.0) if h[int((v - Z0) * PX), int((0 - X0) * PX)] > 0)
tag(0, (160 + south) / 2, "건너편 벽까지 남은 물 %d m" % round(south - 160), 24)
d.line([P(-150, 160), P(-150, 30)], fill=(255, 226, 130), width=3)
tag(-150, 95, "물가에서 130 m", 22, (255, 226, 130), dx=-88)
u, v = 30, H - 40
d.line([(u, v), (u + 100 * PX, v)], fill=(255, 255, 255), width=5)
d.text((u, v - 34), "100 m", font=f(22), fill=(255, 255, 255), stroke_width=3, stroke_fill=(20, 30, 36))
im.convert("RGB").save(OUT, quality=90)
print(OUT, im.size, "건너편 물가 z %.0f" % south, "범위의 넓이 %.1f ha" % (inside.sum() / PX ** 2 / 1e4))
