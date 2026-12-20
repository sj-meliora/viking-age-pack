"""피요르드 농장의 땅을 게임에 넣을 데이터로 굽는다.

쓰는 법: python3 pipeline/terrain/bake.py [out_dir]   (기본: pipeline/results/terrain)

만드는 것 (모두 게임의 좌표: x = 동쪽, z = 남쪽, y = 위, 물의 높이 0):
- terrain.bin   땅의 메시(가까운 격자 4조각, 먼 고리 12조각)의 꼭짓점, 법선, 삼각형과, 높이를 찾는 격자, 풀의 밀도,
                가까운 땅의 색칠 그림(RGBA: R 자갈, G 바위, B 젖은 흙, A 숲의 바닥)과 가까운 물의 깊이(0~8 m를 0~255로)
- terrain.json  위 파일의 차례, 걸을 수 있는 범위의 테두리, 집과 처음 자리, 바위와 나무, 폭포, 물에 비치는 산의 높이
- splat.png, water.png  색칠 그림과 물의 깊이를 사람이 보는 그림 (게임은 terrain.bin의 것을 쓴다)
- preview.jpg   위에서 내려다본 확인 그림

메시의 짜임 (Claude가 정한 결정):
- 가까운 땅은 1 m 간격의 고른 격자다. 칸마다 같은 대각선으로 나누므로, 게임의 height()가 같은 삼각형으로
  높이를 찾아 발이 그려진 땅과 맞는다.
- 먼 땅은 가까운 격자의 둘레(528점)에서 바깥으로 퍼지는 고리다. 고리 사이의 간격은 1 m에서 시작해 거리의
  7%씩 늘고, 1.5 km 밖에서는 고리의 점을 반으로 줄인다. 첫 고리가 격자의 둘레와 같은 점이라 틈이 없다.
- 카메라 뒤의 조각은 그리지 않도록, 가까운 격자는 4조각, 먼 고리는 12조각으로 나눈다.
"""
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from skimage import measure

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fjord as F  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "results", "terrain")
os.makedirs(OUT, exist_ok=True)

N = F.NEAR
NX = int(round((N["x1"] - N["x0"]) / N["step"]))  # 칸의 수
NZ = int(round((N["y1"] - N["y0"]) / N["step"]))
X0 = N["x0"]
Z0 = -N["y1"]  # 게임의 z가 가장 작은 줄 (북쪽 끝)
STEP = N["step"]
RING_GROWTH = 0.07
RING_HALF_R = 1500.0
RING_MAX_R = 2900.0
SECTORS = 12


def G(x, z):
    """게임의 좌표로 땅의 높이."""
    return F.ground(np.asarray(x, float), -np.asarray(z, float))


def normals(x, z, eps):
    hx = (G(x + eps, z) - G(x - eps, z)) / (2 * eps)
    hz = (G(x, z + eps) - G(x, z - eps)) / (2 * eps)
    n = np.stack([-hx, np.ones_like(hx), -hz], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def fix_winding(pos, tris):
    """Godot의 앞면은 위에서 볼 때 시계 방향이다: (p1-p0)×(p2-p0)의 y가 음수가 되게 맞춘다."""
    p0, p1, p2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    a, b = p1 - p0, p2 - p0
    cy = a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]
    flip = cy > 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return tris


# ---------------------------------------------------------------- 가까운 격자

gx = X0 + np.arange(NX + 1) * STEP
gz = Z0 + np.arange(NZ + 1) * STEP
GXX, GZZ = np.meshgrid(gx, gz)  # [j, i]
H = G(GXX, GZZ).astype(np.float32)
NRM = normals(GXX, GZZ, 0.5).astype(np.float32)


def near_height(x, z):
    """게임의 height()와 같은 방법: 칸을 (0,0)-(1,1) 대각선으로 나눈 두 삼각형에서 높이를 찾는다."""
    fx = (x - X0) / STEP
    fz = (z - Z0) / STEP
    i = np.clip(np.floor(fx).astype(int), 0, NX - 1)
    j = np.clip(np.floor(fz).astype(int), 0, NZ - 1)
    u, v = fx - i, fz - j
    h00, h10, h01, h11 = H[j, i], H[j, i + 1], H[j + 1, i], H[j + 1, i + 1]
    return np.where(u >= v, h00 + u * (h10 - h00) + v * (h11 - h10), h00 + v * (h01 - h00) + u * (h11 - h01))


chunks = []  # (이름, 꼭짓점, 법선, 삼각형)


def grid_tile(i0, i1, j0, j1):
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
    pos = np.stack([gx[ii], H[jj, ii], gz[jj]], -1).reshape(-1, 3)
    nrm = NRM[jj, ii].reshape(-1, 3)
    w = i1 - i0 + 1
    tris = []
    for j in range(j1 - j0):
        for i in range(i1 - i0):
            a = j * w + i
            b, c, d = a + 1, a + w, a + w + 1  # (i+1,j), (i,j+1), (i+1,j+1)
            tris += [(a, b, d), (a, d, c)]
    return pos, nrm, fix_winding(pos, np.array(tris, np.int32))


hi, hj = NX // 2, NZ // 2
for k, (i0, i1, j0, j1) in enumerate([(0, hi, 0, hj), (hi, NX, 0, hj), (0, hi, hj, NZ), (hi, NX, hj, NZ)]):
    chunks.append((f"near{k}",) + grid_tile(i0, i1, j0, j1))

# ---------------------------------------------------------------- 먼 고리

border = [(i, 0) for i in range(NX)] + [(NX, j) for j in range(NZ)] + \
         [(i, NZ) for i in range(NX, 0, -1)] + [(0, j) for j in range(NZ, 0, -1)]
NB = len(border)
assert NB % (SECTORS * 4) == 0, NB
bxz = np.array([(gx[i], gz[j]) for i, j in border])
bh = np.array([H[j, i] for i, j in border])
bn = np.array([NRM[j, i] for i, j in border])
center = np.array([(gx[0] + gx[-1]) / 2, (gz[0] + gz[-1]) / 2])
ray = bxz - center
ray /= np.linalg.norm(ray, axis=1, keepdims=True)

radii = [0.0]
while radii[-1] < RING_MAX_R:
    radii.append(radii[-1] + 1.0 + RING_GROWTH * radii[-1])
radii = np.array(radii)
K_HALF = int(np.searchsorted(radii, RING_HALF_R))
ring_pos = []  # 고리마다 (NB, 3)
ring_nrm = []
for k, R in enumerate(radii):
    if k == 0:
        ring_pos.append(np.column_stack([bxz[:, 0], bh, bxz[:, 1]]))
        ring_nrm.append(bn)
        continue
    xz = bxz + ray * R
    h = G(xz[:, 0], xz[:, 1])
    step = radii[k] - radii[k - 1]
    ring_pos.append(np.column_stack([xz[:, 0], h, xz[:, 1]]))
    ring_nrm.append(normals(xz[:, 0], xz[:, 1], max(0.5, 0.35 * step)))
per = NB // SECTORS
for s in range(SECTORS):
    rays_full = [(s * per + t) % NB for t in range(per + 1)]
    rays_half = rays_full[::2]
    pos, nrm, rings = [], [], []
    for k in range(len(radii)):
        rr = rays_full if k <= K_HALF else rays_half
        rings.append(list(range(len(pos), len(pos) + len(rr))))
        pos += [ring_pos[k][r] for r in rr]
        nrm += [ring_nrm[k][r] for r in rr]
    tris = []
    for k in range(len(radii) - 1):
        A, B = rings[k], rings[k + 1]
        if len(A) == len(B):
            for t in range(len(A) - 1):
                tris += [(A[t], A[t + 1], B[t + 1]), (A[t], B[t + 1], B[t])]
        else:  # 점을 반으로 줄이는 띠
            for m in range(len(B) - 1):
                a0, a1, a2, b0, b1 = A[2 * m], A[2 * m + 1], A[2 * m + 2], B[m], B[m + 1]
                tris += [(a0, a1, b0), (a1, b1, b0), (a1, a2, b1)]
    pos = np.array(pos, float)
    chunks.append((f"far{s}", pos, np.array(nrm, float), fix_winding(pos, np.array(tris, np.int32))))

# ---------------------------------------------------------------- 색칠 그림과 물의 깊이 (가까운 격자의 범위)

SP = 0.25  # 색칠 그림의 한 칸 (m)
sw, sh = int(round((N["x1"] - N["x0"]) / SP)), int(round((N["y1"] - N["y0"]) / SP))
sx = X0 + (np.arange(sw) + 0.5) * SP
sz = Z0 + (np.arange(sh) + 0.5) * SP
SX, SZ = np.meshgrid(sx, sz)
SY = -SZ
s_h = G(SX, SZ)
_, s_d = F.heights(SX, SY, False)
gzs, gxs = np.gradient(s_h, SP)
s_slope = np.degrees(np.arctan(np.hypot(gxs, gzs)))
s_dx = np.abs(SX - F.stream_x(SY))
n1 = F.smooth_noise(21, SX, SY, 9.0, 1.0)
n2 = F.smooth_noise(23, SX, SY, 3.0, 1.0)
# 자갈: 물가에서 7~10 m까지(물속도 자갈), 개울이 만든 삼각주와 개울 바닥
beach_edge = 8.0 + 1.6 * n1 + 0.6 * n2
gravel = 1 - F.ss(beach_edge - 1.2, beach_edge + 0.6, s_d)
delta = (1 - F.ss(2.5, 5.5 + 1.5 * n1, s_dx)) * (1 - F.ss(10, 22, s_d))
gravel = np.maximum(gravel, delta)
gravel = np.maximum(gravel, (1 - F.ss(1.2, 2.4, s_dx)) * F.ss(-1, 2, s_d))
# 바위: 곶의 언덕, 서쪽 등성이의 벼랑, 개울 골짜기의 벽, 숲 비탈의 벼랑
kr = np.hypot(SX - F.KNOLL[0], SY - F.KNOLL[1])
rock = (1 - F.ss(7.5 + 2 * n1, 11.5 + 2 * n1, kr)) * F.ss(-14, -8, s_d)
# 숲의 바닥: 숲 비탈 (나무는 #17에서 심는다)
forest = F.ss(80 + 3 * n1, 88 + 3 * n1, s_d)
# 가파른 곳은 바위가 드러난다. 숲 비탈은 나무와 이끼가 덮으므로 벼랑(40도 넘게)만 바위다. 처음에는 숲 비탈에도
# 16~24도부터 바위로 칠해서, 집 뒤의 비탈 전체가 바위가 되었다. (Claude가 정한 결정)
# 경계는 노이즈 없이 매끈하게 잡는다. 숲의 바닥(노이즈로 들쭉날쭉한 경계)을 그대로 쓰면, 경계 둘레의 30도 비탈에
# 바위 얼룩이 생겨서 해를 받는 비탈에 하얀 얼룩으로 보였다.
forest_zone = F.ss(60, 75, s_d)
steep_lo = 16 + 24 * forest_zone
rock = np.maximum(rock, F.ss(steep_lo, steep_lo + 8, s_slope + 3 * n2))
# (숲 비탈의 아래쪽에 두었던 바위 무리는 뺐다. 해를 받는 비탈에서 눈 덮인 자리처럼 하얗게 보였다.)
rock = np.clip(rock, 0, 1)
# 젖은 흙: 개울 바닥의 가운데
soil = (1 - F.ss(0.7, 1.4, s_dx)) * F.ss(-1, 3, s_d)
splat = np.stack([gravel, rock * (1 - gravel * 0.5), soil, forest], -1)
splat = np.where((s_h < -0.05)[..., None], np.array([1.0, 0, 0, 0]), splat)  # 물속은 자갈
splat_u8 = (np.clip(splat, 0, 1) * 255).astype(np.uint8)
Image.fromarray(splat_u8, "RGBA").save(os.path.join(OUT, "splat.png"))
depth = np.clip(-s_h / 8.0, 0, 1)
water_img = Image.fromarray((depth * 255).astype(np.uint8), "L").resize((sw // 2, sh // 2), Image.BILINEAR)
water_img.save(os.path.join(OUT, "water.png"))
water_u8 = np.asarray(water_img)

# ---------------------------------------------------------------- 걸을 수 있는 범위와 풀

mx, my, mask, m_h, m_d, m_slope = F.walk_mask(0.25)
contours = measure.find_contours(np.pad(mask, 1).astype(float), 0.5)
outer = max(contours, key=len)
poly = measure.approximate_polygon(outer, tolerance=0.6)  # 0.25 m 칸으로 0.15 m
gs = 0.25
loop = [(float(mx[0] + (c - 1) * gs), float(-(my[0] + (r - 1) * gs))) for r, c in poly]
if loop[0] == loop[-1]:
    loop = loop[:-1]
seg_len = [math.dist(loop[i], loop[(i + 1) % len(loop)]) for i in range(len(loop))]

# 풀의 밀도 (0.5 m 칸): 뭍이고, 자갈과 바위와 흙이 아니고, 숲의 바닥에서는 성기다
GP = 0.5
gw, gh_ = int(round((N["x1"] - N["x0"]) / GP)), int(round((N["y1"] - N["y0"]) / GP))
grass_img = Image.fromarray((np.clip(splat, 0, 1) * 255).astype(np.uint8), "RGBA").resize((gw, gh_), Image.BILINEAR)
gsp = np.asarray(grass_img).astype(float) / 255
gxx_, gzz_ = np.meshgrid(X0 + (np.arange(gw) + 0.5) * GP, Z0 + (np.arange(gh_) + 0.5) * GP)
g_h = G(gxx_, gzz_)
g_sl = np.degrees(np.arctan(np.hypot(*np.gradient(g_h, GP))))
dens = (1 - gsp[..., 0]) * (1 - gsp[..., 1]) * (1 - gsp[..., 2]) * (1 - 0.8 * gsp[..., 3])
dens *= F.ss(0.15, 0.5, g_h) * (1 - F.ss(28, 36, g_sl))
dens_u8 = (np.clip(dens, 0, 1) * 255).astype(np.uint8)

# ---------------------------------------------------------------- 바위와 나무 (#17에서 다시 놓는다. 지금은 땅에 맞게만)

rng = np.random.default_rng(31)
mask_pts = lambda x, y: bool(mask[int(round((y - my[0]) / gs)), int(round((x - mx[0]) / gs))]) \
    if (mx[0] <= x <= mx[-1] and my[0] <= y <= my[-1]) else False


def heights1(x, y):
    h, d = F.heights(np.array([x]), np.array([y]), False)
    return float(G(np.array([x]), np.array([-y]))[0]), float(d[0])


rocks = []
for _ in range(400):  # 해변의 돌
    x = rng.uniform(-50, 52)
    y = float(F.shore(np.array(x))) + rng.uniform(-1.5, 9)
    if len([r for r in rocks if r[3] == "beach"]) >= 26:
        break
    s = float(rng.choice([0.35, 0.5, 0.7, 1.0, 1.4], p=[0.3, 0.3, 0.2, 0.13, 0.07]))
    if any(math.hypot(x - r[0], -y - r[1]) < (s + r[2]) * 1.6 for r in rocks):
        continue
    rocks.append((x, -y, s, "beach"))
for k in range(9):  # 곶의 발치와 언덕의 큰 바위
    a = rng.uniform(0, 2 * math.pi)
    rr = rng.uniform(6, 13)
    rocks.append((F.KNOLL[0] + math.cos(a) * rr, -(F.KNOLL[1] + math.sin(a) * rr), float(rng.uniform(1.6, 3.2)), "knoll"))
for y in np.linspace(-26, 40, 9):  # 개울 골짜기의 바위
    x = float(F.stream_x(np.array(y))) + rng.choice([-1, 1]) * rng.uniform(2.5, 6)
    rocks.append((x, -float(y), float(rng.uniform(0.6, 1.5)), "gorge"))
for x, y, s in [(-30, 28, 1.1), (22, 40, 0.9), (-42, 2, 0.8), (34, -12, 0.7), (-18, 46, 1.3), (44, 18, 0.8)]:
    rocks.append((x, -y, s, "field"))  # 풀밭에 박힌 바위
rocks_out = []
for x, z, s, kind in rocks:
    obstacle = mask_pts(x, -z) or any(mask_pts(x + dx_, -z + dz_) for dx_, dz_ in ((s, 0), (-s, 0), (0, s), (0, -s)))
    rocks_out.append([round(x, 2), round(z, 2), round(s, 2), kind, bool(obstacle)])

trees = []
for x, y in [(-12, 23), (-30, 30), (24, 30), (-44, 8), (44, 32), (-20, -12), (30, -14), (-34, -18), (40, -20),
             (52, 8), (-48, 40), (20, 44), (-28, 46)]:  # 초안의 자작나무
    trees.append((x, y))
for y in np.arange(-18, 60, 6.5):  # 개울가
    for side in (-1, 1):
        x = float(F.stream_x(np.array(y))) + side * rng.uniform(8.5, 13)
        if rng.random() < 0.75:
            trees.append((x, float(y) + rng.uniform(-2, 2)))
for x in np.arange(-60, 66, 7):  # 숲 비탈의 아래 끝
    y = float(F.shore(np.array(x))) + rng.uniform(80, 96)
    if rng.random() < 0.8:
        trees.append((float(x) + rng.uniform(-2.5, 2.5), y))
trees_out = []
for x, y in trees:
    h, d = heights1(x, y)
    if h < 0.6 or math.hypot(x - F.HOUSE["x"], y - F.HOUSE["y"]) < 13:
        continue
    trees_out.append([round(x, 2), round(-y, 2), bool(mask_pts(x, y))])
# 바위와 나무 밑에는 풀이 나지 않는다
for x, z, s, kind, ob in rocks_out:
    dens_u8[(gxx_ - x) ** 2 + (gzz_ - z) ** 2 < (s * 0.85) ** 2] = 0
for x, z, ob in trees_out:
    dens_u8[(gxx_ - x) ** 2 + (gzz_ - z) ** 2 < 0.35 ** 2] = 0

# ---------------------------------------------------------------- 물에 비치는 산: 물 위의 한 점에서 본 산등성이의 높이각

W0 = np.array([0.0, 42.0])  # 게임의 (x, z): 집 앞바다
sky_n = 360
dist = np.geomspace(4.0, 6000.0, 700)
skyline = []
for k in range(sky_n):
    a = 2 * math.pi * k / sky_n
    px = W0[0] + math.cos(a) * dist
    pz = W0[1] + math.sin(a) * dist
    h = G(px, pz)
    skyline.append(round(float(np.max(np.arctan2(h, dist))), 4))

# ---------------------------------------------------------------- 폭포: 건너편 벽의 골을 타고 내린다

# 그려진 메시는 고리 사이(이 거리에서 30 m 남짓)를 곧게 잇는다. 아래쪽이 오목한 벽이라 메시가 높이 함수보다 몇 m
# 앞으로 나오므로, 폭포의 띠를 벽의 법선을 따라 8 m 앞에 띄운다. 600 m 밖에서는 붙어 보인다.
wf = []
y_s = float(F.y_south(np.array(F.WATERFALL_X)))
for dS in np.linspace(175, -2, 48):
    z = -(y_s - dS)
    h = float(G(np.array([F.WATERFALL_X]), np.array([z]))[0])
    n = normals(np.array([F.WATERFALL_X]), np.array([z]), 6.0)[0]
    p = np.array([F.WATERFALL_X, max(h, 0.0), z]) + n * 8.0
    wf.append([round(float(v), 2) for v in p])

# ---------------------------------------------------------------- 쓰기

blob = bytearray()
meta_chunks = []


def put(arr, dtype):
    global blob
    off = len(blob)
    b = np.ascontiguousarray(arr, dtype=dtype).tobytes()
    blob += b
    while len(blob) % 4:
        blob += b"\0"
    return off, len(b)


for name, pos, nrm, tris in chunks:
    po, pl = put(pos, np.float32)
    no, nl = put(nrm, np.float32)
    io, il = put(tris.reshape(-1), np.int32)
    lo = pos.min(0)
    hi_ = pos.max(0)
    meta_chunks.append({"name": name, "verts": len(pos), "tris": len(tris), "pos": [po, pl], "nrm": [no, nl],
                        "idx": [io, il], "aabb": [lo.round(2).tolist(), hi_.round(2).tolist()]})
h_off = put(H, np.float32)
FAR_STEP = 32.0
far_x = np.arange(-3200, 3200 + 1, FAR_STEP)
far_z = np.arange(-3200, 3200 + 1, FAR_STEP)
FH = G(*np.meshgrid(far_x, far_z)).astype(np.float32)
fh_off = put(FH, np.float32)
g_off = put(dens_u8, np.uint8)
sp_off = put(splat_u8, np.uint8)
wa_off = put(water_u8, np.uint8)
open(os.path.join(OUT, "terrain.bin"), "wb").write(bytes(blob))

# 처음 자리: 마당에 서서 선착장과 건너편 벽의 폭포 쪽(북쪽에서 155도)을 본다. 초안(-7, 5)에서 서쪽으로 3 m 옮겼다.
# 초안의 자리에서는 카메라를 가장 멀리(9 m) 당기면 카메라가 집의 서쪽 처마 바로 옆에 와서, 처마가 화면의 왼쪽을
# 가렸다. (Claude가 정한 결정)
START = (-10.0, 5.0)
bear = math.radians(155.0)
look = (math.sin(bear), -math.cos(bear))  # 게임의 (x, z)
start_h = float(near_height(np.array(START[0]), np.array(-START[1])))

# 걸을 수 있는 곳의 비탈: 게임이 그리는 삼각형(가까운 격자)으로 잰다
cx_ = (gx[:-1] + gx[1:]) / 2
cz_ = (gz[:-1] + gz[1:]) / 2
CX, CZ = np.meshgrid(cx_, cz_)
inside = np.zeros_like(CX, bool)
for j in range(NZ):
    for i in range(NX):
        y = -CZ[j, i]
        x = CX[j, i]
        inside[j, i] = mask_pts(x, y)
h00, h10, h01, h11 = H[:-1, :-1], H[:-1, 1:], H[1:, :-1], H[1:, 1:]
# 삼각형 (00,10,11): 기울기 (h10-h00, h11-h10), 삼각형 (00,11,01): (h11-h01, h01-h00)
s1 = np.degrees(np.arctan(np.hypot(h10 - h00, h11 - h10) / STEP))
s2 = np.degrees(np.arctan(np.hypot(h11 - h01, h01 - h00) / STEP))
ws = np.concatenate([s1[inside], s2[inside]])

stats = {
    "walk_area_m2": round(float(mask.sum() * gs * gs), 0),
    "walk_slope_deg": {"median": round(float(np.median(ws)), 2), "p90": round(float(np.percentile(ws, 90)), 2),
                       "p99": round(float(np.percentile(ws, 99)), 2), "max": round(float(ws.max()), 2)},
    "boundary_segments": len(loop),
    "boundary_length_m": round(sum(seg_len), 1),
    "tris": {"near": int(sum(c[3].shape[0] for c in chunks if c[0].startswith("near"))),
             "far": int(sum(c[3].shape[0] for c in chunks if c[0].startswith("far")))},
    "rings": len(radii),
}
meta = {
    "note": "pipeline/terrain/bake.py가 만든다. 좌표는 게임의 것(x 동쪽, z 남쪽, 물의 높이 0)이다.",
    "near": {"x0": X0, "z0": Z0, "step": STEP, "nx": NX + 1, "nz": NZ + 1, "off": h_off[0]},
    "far": {"x0": float(far_x[0]), "z0": float(far_z[0]), "step": FAR_STEP, "nx": len(far_x), "nz": len(far_z),
            "off": fh_off[0]},
    "grass": {"x0": X0, "z0": Z0, "step": GP, "nx": gw, "nz": gh_, "off": g_off[0]},
    "splat": {"x0": X0, "z0": Z0, "w": N["x1"] - N["x0"], "h": N["y1"] - N["y0"], "px": [sw, sh], "off": sp_off[0]},
    "water": {"x0": X0, "z0": Z0, "w": N["x1"] - N["x0"], "h": N["y1"] - N["y0"],
              "px": [int(water_u8.shape[1]), int(water_u8.shape[0])], "off": wa_off[0], "depth_m": 8.0},
    "chunks": meta_chunks,
    "boundary": [[round(x, 3), round(z, 3)] for x, z in loop],
    "house": {"pos": [F.HOUSE["x"], round(F.HOUSE_H, 4), -F.HOUSE["y"]], "yaw": F.HOUSE["yaw"]},
    "start": {"pos": [START[0], -START[1]], "height": round(start_h, 3),
              "hero_yaw": round(math.atan2(look[0], look[1]), 4),
              "cam_yaw": round(math.atan2(-look[0], -look[1]), 4)},
    "rocks": rocks_out,
    "trees": trees_out,
    "skyline": {"origin": W0.tolist(), "elev": skyline},
    "waterfall": wf,
    "stats": stats,
}
json.dump(meta, open(os.path.join(OUT, "terrain.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(stats, ensure_ascii=False))
print("terrain.bin", len(blob), "bytes")

# ---------------------------------------------------------------- 확인 그림

PX = 4
base = np.zeros((NZ * PX, NX * PX, 3))
hh = np.asarray(Image.fromarray(H.astype(np.float32)).resize((NX * PX, NZ * PX), Image.BILINEAR))
base[:] = (128, 140, 92)
base[hh < 0] = (80, 100, 112)
sp_big = np.asarray(Image.fromarray((np.clip(splat, 0, 1) * 255).astype(np.uint8), "RGBA").resize(
    (NX * PX, NZ * PX), Image.BILINEAR)).astype(float) / 255
for ch, col in ((0, (170, 165, 150)), (1, (120, 118, 112)), (2, (80, 64, 48)), (3, (70, 84, 60))):
    a = sp_big[..., ch:ch + 1] * (hh >= 0)[..., None]
    base = base * (1 - a) + np.array(col) * a
gy2, gx2 = np.gradient(hh, 1.0 / PX)
shade = np.clip(0.75 + 0.5 * (-gx2 * 0.6 - gy2 * 0.6) / np.sqrt(1 + gx2 ** 2 + gy2 ** 2), 0.4, 1.2)
base *= np.where(hh < 0, 1.0, shade)[..., None]
im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(im)
P = lambda x, z: ((x - X0) * PX, (z - Z0) * PX)
d.line([P(*p) for p in loop + loop[:1]], fill=(220, 40, 40), width=2)
for x, z, s, kind, ob in rocks_out:
    d.ellipse([P(x - s, z - s), P(x + s, z + s)], outline=(30, 30, 30), fill=(150, 150, 150) if ob else None)
for x, z, ob in trees_out:
    d.ellipse([P(x - 1.2, z - 1.2), P(x + 1.2, z + 1.2)], fill=(40, 90, 40) if ob else (90, 130, 70))
hx, hz = F.HOUSE["x"], -F.HOUSE["y"]
d.rectangle([P(hx - 8.12, hz - 3.12), P(hx + 8.12, hz + 3.12)], outline=(90, 60, 30), width=3)
sx_, sz_ = START[0], -START[1]
d.line([P(sx_, sz_), P(sx_ + look[0] * 12, sz_ + look[1] * 12)], fill=(250, 220, 40), width=3)
im.save(os.path.join(OUT, "preview.jpg"), quality=88)
