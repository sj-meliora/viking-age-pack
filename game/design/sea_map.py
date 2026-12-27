"""원해의 지도 (#76, 제안): offshore.py의 실제 땅을 위에서 내려다본 그림에 어장과 배가 다닐 범위를 적는다.

쓰는 법: python3 sea_map.py <출력.jpg> [배에서 본 그림 ...]
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pipeline/terrain"))
import offshore as O  # noqa: E402

OUT, VIEWS = sys.argv[1], sys.argv[2:]
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
SAIL, ROW = 6.0, 2.2  # 뒤바람을 받은 돛과 노의 빠르기 (m/s, 제안)
X0, X1, Y0, Y1 = -2100.0, 3300.0, -1650.0, 3350.0
M = 3.6               # 화소 하나의 길이 (m)
W, H = int((X1 - X0) / M), int((Y1 - Y0) / M)
f = lambda s: ImageFont.truetype(FONT, s)  # noqa: E731
P = lambda x, y: ((x - X0) / M, (Y1 - y) / M)  # noqa: E731


def ground(*a):
    return O.paint(*a).convert("RGBA")


def text(d, xy, s, size=23, fill=(255, 255, 255), anchor="lm", edge=(20, 34, 46)):
    d.text(xy, s, font=f(size), fill=fill, anchor=anchor, stroke_width=3, stroke_fill=edge)


def dashed(d, pts, fill, width=3, on=14, gap=10):
    p = np.asarray(pts, float)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    at = lambda t: (float(np.interp(t, s, p[:, 0])), float(np.interp(t, s, p[:, 1])))  # noqa: E731
    for t in np.arange(0, s[-1], on + gap):
        d.line([at(t), at(min(t + on, s[-1]))], fill=fill, width=width)


def arrow(d, a, b, fill, width=5, head=20):
    d.line([a, b], fill=fill, width=width)
    t = math.atan2(b[1] - a[1], b[0] - a[0])
    d.polygon([b] + [(b[0] - head * math.cos(t + k), b[1] - head * math.sin(t + k)) for k in (0.45, -0.45)], fill=fill)


def bird(d, x, y, s=9):
    d.line([(x - s, y - s * 0.45), (x - s * 0.35, y - s * 0.6), (x, y), (x + s * 0.35, y - s * 0.6), (x + s, y - s * 0.45)], fill=(255, 255, 255), width=3)


im = ground(X0, Y1, M, W, H)
cx, cy, rx, ry = O.RANGE
t = np.linspace(0, 2 * math.pi, 400)
pw = lambda v: np.sign(v) * np.abs(v) ** 0.5  # noqa: E731  (네 제곱 식의 둥근 네모)
edge = [P(cx + rx * u, cy + ry * v) for u, v in zip(pw(np.cos(t)), pw(np.sin(t)))]
lay = Image.new("RGBA", im.size)
ImageDraw.Draw(lay).polygon(edge, fill=(255, 220, 110, 26))
im = Image.alpha_composite(im, lay)
d = ImageDraw.Draw(im)
dashed(d, edge, (255, 214, 92))
text(d, P(cx + rx - 60, cy - ry + 95), "배로 다니는 어장 (%.1f x %.1f km)" % (2 * rx / 1000, 2 * ry / 1000), 26, (255, 224, 130), "rm")

enter = P(*O.ENTER[:2])
SIDE = (1, 1, 1)
for (bx, by, br), nm, sub in zip(O.BANKS, ("바위섬 곁", "동쪽 깊은 물", "바깥 바다"), ("작은 대구", "대구와 고등어", "큰 대구와 넙치")):
    p = P(bx, by)
    dashed(d, [enter, p], (255, 255, 255, 190), 2, 8, 9)
    k = br / M
    d.ellipse([p[0] - k, p[1] - k, p[0] + k, p[1] + k], outline=(255, 255, 255), width=3)
    for u, v in ((-14, -6), (12, -16), (4, 8), (24, 2), (-26, 10)):
        bird(d, p[0] + u, p[1] + v)
    n = math.dist((bx, by), O.ENTER[:2])
    text(d, (p[0] + k + 14, p[1] - 14), nm, 27)
    text(d, (p[0] + k + 14, p[1] + 17), "%s, 돛 %.1f분, 노 %.0f분" % (sub, n / SAIL / 60, n / ROW / 60), 21, (222, 236, 244))
d.ellipse([enter[0] - 11, enter[1] - 11, enter[0] + 11, enter[1] + 11], fill=(226, 90, 60), outline=(255, 255, 255), width=3)
text(d, (enter[0] + 20, enter[1] + 24), "\"원해로 나가기\"를 누르면 여기에 나타난다", 23, (255, 226, 214))
text(d, P(-560, 1330), "낮은 바위섬들", 25, (255, 246, 214), "mm")
text(d, P(520, 3240), "보가칼렌 산 (942 m)으로 이어지는 벽", 25, (255, 246, 214), "mm")
s0 = (34, H - 44)
d.line([s0, (s0[0] + 1000 / M, s0[1])], fill=(255, 255, 255), width=6)
text(d, (s0[0] + 1000 / M + 12, s0[1]), "1 km", 22)
# 둘레의 지도
q = 300
km = 30000.0 / q
o = ground(-15000 - 0, 21000, km, q, q)
e = ImageDraw.Draw(o)
g = lambda x, y: ((x + 15000) / km, (21000 - y) / km)  # noqa: E731
e.rectangle([g(cx - rx, cy + ry), g(cx + rx, cy - ry)], outline=(255, 214, 92), width=3)
e.rectangle([0, 0, q - 1, q - 1], outline=(255, 255, 255), width=3)
im.paste(o, (W - q - 24, 24))
d = ImageDraw.Draw(im)
text(d, (W - q - 14, q + 46), "로포텐 제도, 30 km 네모", 22)
d.rounded_rectangle([W - q - 24, q + 84, W - 24, q + 226], 14, fill=(18, 30, 42), outline=(255, 190, 170), width=3)
for i, (v, z) in enumerate((("집으로 돌아가기", 26), ("빠른 메뉴에서 고르면", 20), ("바로 집의 선착장이다", 20))):
    d.text((W - q - 4, q + 98 + (0, 48, 80)[i]), v, font=f(z), fill=(255, 214, 200) if i == 0 else (255, 255, 255))

head, gap = 104, 54
vs = [Image.open(v).convert("RGB") for v in VIEWS]
vs = [v.resize((W, int(v.height * W / v.width)), Image.LANCZOS) for v in vs]
out = Image.new("RGB", (W, H + head + sum(v.height + gap for v in vs)), (24, 34, 44))
out.paste(im.convert("RGB"), (0, head))
d = ImageDraw.Draw(out)
d.text((26, 14), "원해의 어장: 로포텐, 헤닝스베르 앞바다 (제안)", font=f(40), fill=(255, 255, 255))
d.text((26, 66), "위쪽이 북쪽. 땅은 실제 높이 자료(© Kartverket, CC BY 4.0). 시간은 돛 %d m/s, 노 %.1f m/s일 때다." % (SAIL, ROW), font=f(22), fill=(188, 204, 216))
y = H + head
for i, v in enumerate(vs):
    d.text((26, y + 11), "어장에서 북쪽을 본 모습 (게임에서 찍은 것, 만드는 중)" if i == 0 else "", font=f(26), fill=(255, 255, 255))
    out.paste(v, (0, y + gap))
    y += v.height + gap
out.save(OUT, quality=88)
print(out.size)
