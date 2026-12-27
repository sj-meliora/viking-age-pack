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
  3.2%씩 늘고, 1.9 km 밖에서는 고리의 점을 반으로 줄인다. 첫 고리가 격자의 둘레와 같은 점이라 틈이 없다.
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
import deep  # noqa: E402
import fjord as F  # noqa: E402
import hill  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "results", "terrain")
os.makedirs(OUT, exist_ok=True)

N = F.NEAR
NX = int(round((N["x1"] - N["x0"]) / N["step"]))  # 칸의 수
NZ = int(round((N["y1"] - N["y0"]) / N["step"]))
X0 = N["x0"]
Z0 = -N["y1"]  # 게임의 z가 가장 작은 줄 (북쪽 끝)
STEP = N["step"]
# 고리의 간격: 건너편 벽의 어깨(농장에서 1.3~1.6 km)가 각지지 않도록 그 둘레를 촘촘하게 둔다. 그 전에는 간격이 거리의
# 4.5%(1.5 km에서 68 m)이고 1.5 km 밖에서 점을 반으로 줄여서, 어깨가 둥근 언덕의 윤곽이 되었다. (Claude가 정한 결정)
RING_GROWTH = 0.032
RING_HALF_R = 420.0  # 밭 때문에 둘레의 점이 768개로 늘어서, 1,900 m이던 것을 당겼다. 이 거리에서 점의 간격은 7 m로, 고리의 간격(14 m)보다 촘촘하다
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

# 갈라진 바위(fjord.py의 rock_blocks)는 1 m 격자로 담기지 않는다: 턱이 1 m 너비로 눕고 모서리가 톱니가 된다. 그래서 바위가 있는
# 칸만 3 × 3으로 더 나눈다. 나누지 않은 칸과 만나는 변의 점은 그 변의 곧은 선에 두어 틈이 벌어지지 않게 한다. (#30, Claude가 정한 결정)
SUB = 3
_w = F.rock_weight(GXX, -GZZ)
_c = np.maximum(np.maximum(_w[:-1, :-1], _w[1:, :-1]), np.maximum(_w[:-1, 1:], _w[1:, 1:])) > 0.02
FINE = _c & (GXX[:-1, :-1] < F.ROCK_BOX[1])
_fj, _fi = np.nonzero(FINE)
FX0, FZ0 = int(_fi.min()), int(_fj.min())  # 촘촘한 격자의 첫 칸
FNX, FNZ = int(_fi.max()) + 1 - FX0, int(_fj.max()) + 1 - FZ0
fgx = gx[FX0] + np.arange(FNX * SUB + 1) * (STEP / SUB)
fgz = gz[FZ0] + np.arange(FNZ * SUB + 1) * (STEP / SUB)
FGX, FGZ = np.meshgrid(fgx, fgz)
FH_ = G(FGX, FGZ)
FNRM = normals(FGX, FGZ, 0.2)
# 나누지 않은 칸과 그 둘레의 점은 1 m 격자의 두 삼각형 위에 둔다
_cj, _ci = np.meshgrid(np.arange(FNZ * SUB + 1), np.arange(FNX * SUB + 1), indexing="ij")
_fine_pt = np.ones(FH_.shape, bool)
for dj in (0, -1):
    for di in (0, -1):
        qj, qi = (_cj + dj) // SUB + FZ0, (_ci + di) // SUB + FX0
        inside = (qj >= 0) & (qi >= 0) & (qj < NZ) & (qi < NX)
        _fine_pt &= np.where(inside, FINE[np.clip(qj, 0, NZ - 1), np.clip(qi, 0, NX - 1)], False)


def grid_tile(i0, i1, j0, j1):
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
    pos = np.stack([gx[ii], H[jj, ii], gz[jj]], -1).reshape(-1, 3)
    nrm = NRM[jj, ii].reshape(-1, 3)
    w = i1 - i0 + 1
    tris = []
    for j in range(j1 - j0):
        for i in range(i1 - i0):
            if FINE[j0 + j, i0 + i]:
                continue
            a = j * w + i
            b, c, d = a + 1, a + w, a + w + 1  # (i+1,j), (i,j+1), (i+1,j+1)
            tris += [(a, b, d), (a, d, c)]
    return pos, nrm, fix_winding(pos, np.array(tris, np.int32))


def fine_tile():
    """바위가 있는 칸을 3 × 3으로 나눈 조각."""
    ids = -np.ones(FH_.shape, int)
    q = np.argwhere(FINE[FZ0:FZ0 + FNZ, FX0:FX0 + FNX])
    tris = []
    for j, i in q:
        for b in range(SUB):
            for a in range(SUB):
                jj, ii = j * SUB + b, i * SUB + a
                p = [(jj, ii), (jj, ii + 1), (jj + 1, ii), (jj + 1, ii + 1)]
                h = [FH_[t] for t in p]
                # 두 대각선 가운데 높이의 차이가 작은 쪽으로 나눈다: 턱의 모서리가 톱니가 되지 않는다
                if abs(h[0] - h[3]) <= abs(h[1] - h[2]):
                    tris += [(p[0], p[1], p[3]), (p[0], p[3], p[2])]
                else:
                    tris += [(p[0], p[1], p[2]), (p[1], p[3], p[2])]
    T = np.array(tris)  # (삼각형, 3, 2)
    key = T[..., 0] * FH_.shape[1] + T[..., 1]
    P3 = np.stack([fgx[T[..., 1]], FH_[T[..., 0], T[..., 1]], fgz[T[..., 0]]], -1)
    fn = np.cross(P3[:, 1] - P3[:, 0], P3[:, 2] - P3[:, 0])
    fn *= np.sign(fn[:, 1:2]) + (fn[:, 1:2] == 0)
    fu = fn / np.linalg.norm(fn, axis=1, keepdims=True)
    # 모서리에서 법선을 나눈다: 한 점을 함께 쓰는 면 가운데 38도 안에서 만나는 것끼리만 평균 낸다. 점마다 법선을 하나만 두면,
    # 턱의 위와 아래의 점이 모두 위를 보아서 곧게 선 면이 평평한 땅처럼 햇빛을 받고 풀의 칠이 세로로 늘어났다. 평가자가
    # "하얀 가시", "흘러내린 석회"라고 했다. (#30, Claude가 정한 결정)
    flat = key.ravel()
    order = np.argsort(flat, kind="stable")
    start = np.flatnonzero(np.r_[True, np.diff(flat[order]) != 0])
    end = np.r_[start[1:], len(flat)]
    CN = np.zeros((len(flat), 3))
    soft = ~_fine_pt  # 나누지 않은 땅과 만나는 점은 그 땅의 법선을 쓴다
    for a, b in zip(start, end):
        c = order[a:b]
        f = c // 3
        near = fu[f] @ fu[f].T > 0.788
        n = near @ fn[f]
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        jj, ii = divmod(int(flat[c[0]]), FH_.shape[1])
        if soft[jj, ii]:
            ok = fu[f] @ FNRM[jj, ii] > 0.788
            n[ok] = FNRM[jj, ii]
        CN[c] = n
    q3 = np.round(CN * 100).astype(int)
    uniq, first, inv = np.unique(np.column_stack([flat, q3]), axis=0, return_index=True, return_inverse=True)
    pos = P3.reshape(-1, 3)[first]
    return pos, CN[first].astype(np.float32), fix_winding(pos, inv.reshape(-1, 3).astype(np.int32))


_coarse = near_height(FGX, FGZ)
FH_ = np.where(_fine_pt, FH_, _coarse).astype(np.float32)
_pos, _nrm, _tri = fine_tile()
_zc = _pos[_tri].mean(1)[:, 2]
_cut = np.quantile(_zc, [0, 0.25, 0.5, 0.75, 1])
for _k in range(4):  # 남북으로 넷으로 나눠서, 화면 밖의 바위는 그리지 않는다
    _t = _tri[(_zc >= _cut[_k]) & ((_zc < _cut[_k + 1]) | (_k == 3))]
    _u, _inv = np.unique(_t, return_inverse=True)
    chunks.append((f"nearfine{_k}", _pos[_u], _nrm[_u], _inv.reshape(-1, 3).astype(np.int32)))


def near_height(x, z, _base=near_height):
    """게임의 height()와 같다: 바위 자리에서는 촘촘한 격자에서 읽는다."""
    x, z = np.broadcast_arrays(np.asarray(x, float), np.asarray(z, float))
    h = np.array(_base(x, z), float)
    fx, fz = (x - fgx[0]) * SUB / STEP, (z - fgz[0]) * SUB / STEP
    m = (fx >= 0) & (fz >= 0) & (fx < FNX * SUB) & (fz < FNZ * SUB)
    if m.any():
        h[m] = ndimage.map_coordinates(FH_.astype(float), [fz[m], fx[m]], order=1)
    return h


# 화면 밖의 땅을 그리지 않도록 한 변이 60~72 m인 조각으로 나눈다
xi = [int(round(v)) for v in np.linspace(0, NX, max(2, round(NX / 66)) + 1)]
zi = [0, NZ // 2, NZ]
for k, (a_, b_) in enumerate((a, b) for b in range(2) for a in range(len(xi) - 1)):
    chunks.append((f"near{k}",) + grid_tile(xi[a_], xi[a_ + 1], zi[b_], zi[b_ + 1]))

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
s_d = SY - F.y_north(SX)  # 물가에서의 거리
gzs, gxs = np.gradient(s_h, SP)
s_slope = np.degrees(np.arctan(np.hypot(gxs, gzs)))
s_dx = np.abs(SX - F.stream_x(SY))
n1 = F.smooth_noise(21, SX, SY, 9.0, 1.0)
n2 = F.smooth_noise(23, SX, SY, 3.0, 1.0)
# 자갈: 물가에서 7~10 m까지(물속도 자갈), 개울이 만든 삼각주와 개울 바닥
beach_edge = 8.0 + 1.6 * n1 + 0.6 * n2
gravel = 1 - F.ss(beach_edge - 1.2, beach_edge + 0.6, s_d)
# 해변의 자갈은 물결이 닿는 높이까지만이다. 곶에서는 물가에서 8 m 안에 2~4 m 높이의 바위 턱이 서 있어서, 거리만 보면 턱 위에
# 자갈이 깔려 그늘진 벽 앞에 하얀 날개처럼 떠 보였다. (#30)
gravel *= 1 - F.ss(0.9, 1.4, s_h)
delta = (1 - F.ss(2.5, 5.5 + 1.5 * n1, s_dx)) * (1 - F.ss(10, 22, s_d))
gravel = np.maximum(gravel, delta)
gravel = np.maximum(gravel, (1 - F.ss(1.2, 2.4, s_dx)) * F.ss(-1, 2, s_d))
# 해변과 떨어진 작은 자갈 섬은 지운다: 해변의 끝을 정하는 노이즈가 풀밭 안에 2~4 m의 자갈 얼룩을 남겼다
_lab, _n = ndimage.label(gravel > 0.06)
_area = np.bincount(_lab.ravel(), minlength=_n + 1) * 0.25 ** 2
_small = _area < 60.0
_small[0] = False
gravel = np.where(_small[_lab], 0.0, gravel)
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
# 마당 서쪽의 바위 비탈: 가파른 곳만 바위이고, 턱과 골에는 흙이 쌓여 숲의 바닥이 된다 (나무도 여기에 선다). (#30)
_rise, _ = F.west_ridge(SX, SY)
west = F.ss(0.6, 2.2, _rise) * (1 - forest_zone) * F.ss(-1, 3, s_d) * (1 - F.ss(12, 15, 27 - kr))
steep_lo = 16 + 24 * forest_zone + 17 * west
rock = np.maximum(rock, F.ss(steep_lo, steep_lo + 8, s_slope + 3 * n2 + 3 * n1 * west))
forest = np.maximum(forest, 0.38 * west * (1 - rock))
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


def trace(m, tol=0.6):
    """격자의 바깥 윤곽을 게임의 좌표(x, z)의 닫힌 선으로 바꾼다."""
    c = max(measure.find_contours(np.pad(m, 1).astype(float), 0.5), key=len)
    lp = [(float(mx[0] + (b - 1) * gs), float(-(my[0] + (a - 1) * gs))) for a, b in measure.approximate_polygon(c, tolerance=tol)]
    return lp[:-1] if lp[0] == lp[-1] else lp


wade = F.wade_mask(mx, my, mask, m_h, m_d)
walk_loop = trace(wade)  # 주인공이 갈 수 있는 범위: 걸을 수 있는 땅에 허리 깊이까지의 물가를 더한 것
seg_len = [math.dist(loop[i], loop[(i + 1) % len(loop)]) for i in range(len(loop))]

# 풀의 밀도 (0.5 m 칸): 뭍이고, 자갈과 바위와 흙이 아니고, 숲의 바닥에서는 성기다
GP = 0.5
gw, gh_ = int(round((N["x1"] - N["x0"]) / GP)), int(round((N["y1"] - N["y0"]) / GP))
# 층마다 따로 평균을 낸다. 2026-12-22까지는 RGBA 그림으로 줄였는데, PIL은 RGBA를 줄일 때 투명도(여기서는 숲의 바닥)를 곱해서,
# 숲이 아닌 곳의 자갈, 바위, 흙이 모두 0이 되었다. 그래서 개울과 해변의 자갈 위에도 풀이 났다.
gk = int(round(GP / SP))
gsp = np.clip(splat, 0, 1).reshape(gh_, gk, gw, gk, 4).mean((1, 3))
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
    r_ = float(rng.uniform(0.6, 1.5))
    # 밭의 울타리와 다리로 가는 길에 걸리는 바위는 개울 쪽으로 옮긴다 (#19)
    x = min(x, F.EAST_FARM[0][0] - 0.8 - r_)
    off = 1.9 + r_ - float(F.line_dist(np.array(x), np.array(float(y)), F.CROSSING))
    rocks.append((x, -float(y) - (max(off, 0.0) if y > 12 else 0.0), r_, "gorge"))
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
    # 밭과 다리로 가는 길에 걸리는 개울가의 나무는 뺀다 (#19)
    fd_ = float(F.line_dist(np.array(x), np.array(y), F.EAST_FARM + F.EAST_FARM[:1]))
    if bool(F.in_poly(x, y, F.EAST_FARM)) or fd_ < 1.6 or float(F.line_dist(np.array(x), np.array(y), F.CROSSING)) < 2.6:
        trees_out.append([round(x, 2), round(-y, 2), False, True])  # 심지 않는다. 게임이 난수를 쓰는 순서를 지키려고 남긴다
        continue
    trees_out.append([round(x, 2), round(-y, 2), bool(mask_pts(x, y))])
# 바위와 나무 밑에는 풀이 나지 않는다
for x, z, s, kind, ob in rocks_out:
    dens_u8[(gxx_ - x) ** 2 + (gzz_ - z) ** 2 < (s * 0.85) ** 2] = 0
for x, z, ob, *cut in trees_out:
    if cut:
        continue
    dens_u8[(gxx_ - x) ** 2 + (gzz_ - z) ** 2 < 0.35 ** 2] = 0

# ---------------------------------------------------------------- 개울의 물

# 개울의 물줄기: 숲 비탈에서 물가까지 1 m마다 [x, z, 물의 높이, 반폭]. 물은 바닥보다 12 cm쯤 높고, 아래로만 흐른다. (#19)
stream = []
_w = 1e9
for y in np.arange(70.0, -31.0, -1.0):
    x = float(F.stream_x(np.array(y)))
    bed = near_height(x + np.linspace(-1.0, 1.0, 9), np.full(9, -y))
    bed_ = float(np.median(bed))
    if bed_ < 0.0:
        break
    _w = min(_w - 0.004, bed_ + 0.12 * min(1.0, bed_ / 0.35))  # 어귀에서는 얕아져서 피요르드의 물에 잠긴다
    stream.append([round(x, 3), round(-float(y), 3), round(_w, 3), round(1.35 + 0.35 * math.sin(y * 0.31) + 0.2 * math.sin(y * 0.83 + 1), 2)])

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

# ---------------------------------------------------------------- 폭포: 걸린 골짜기의 입구에서 떨어진다

# 남쪽 벽의 걸린 골짜기 바닥이 벽에 닿는 입구(물가에서 오르다가 비탈이 15도 밑으로 누운 곳)에서, 그 아래의 벼랑을
# 따라 물까지 떨어진다. 그려진 메시는 고리 사이를 곧게 잇는다. 메시가 높이 함수보다 몇 m 앞으로 나올 수 있으므로,
# 폭포의 띠를 벽의 법선을 따라 8 m 앞에 띄운다. 600 m 밖에서는 붙어 보인다.
wf = []
y_s = float(F.y_south(np.array(F.WATERFALL_X)))
_hl = [hv[2] for hv in F.HANGING if hv[0] == "S" and hv[1] == F.WATERFALL_X][0]
_dd = np.arange(0.0, 1500.0, 2.0)
_ph = G(np.full_like(_dd, F.WATERFALL_X), -(y_s - _dd))
_gr = np.gradient(ndimage.uniform_filter1d(_ph, 9), 2.0)
D_LIP = float(_dd[np.nonzero((_ph > 0.6 * _hl) & (_gr < math.tan(math.radians(15.0))))[0][0]])
print("waterfall lip", D_LIP, "m from the shore, height", round(float(np.interp(D_LIP, _dd, _ph)), 1))
for dS in np.linspace(D_LIP, -2, 64):
    z = -(y_s - dS)
    h = float(G(np.array([F.WATERFALL_X]), np.array([z]))[0])
    n = normals(np.array([F.WATERFALL_X]), np.array([z]), 6.0)[0]
    p = np.array([F.WATERFALL_X, max(h, 0.0), z]) + n * 8.0
    wf.append([round(float(v), 2) for v in p])

# ---------------------------------------------------------------- 먼 땅의 상세 그림 (far.png)

# 먼 고리의 메시는 지름 방향으로 20~60 m마다 점이 하나라서, 벽의 골과 갈비뼈가 메시만으로는 매끈해진다.
# 그래서 농장을 가운데 둔 4,096 m 네모(2 m 간격, 2048 x 2048)에 높이를 다시 재서 그림으로 굽고, 땅의 셰이더가
# 먼 땅을 칠할 때 읽는다. (Claude가 정한 결정)
#   R, G: 땅의 법선의 x, z (0~1로 옮김. y는 셰이더가 되살린다)
#   B: 골과 등성이 (0.5가 평평함. 높이를 24 m 둘레의 평균과 견준 값. 골은 어둡고 등성이는 밝다)
#   A: 나무가 덮는 정도 (0~1)
FAR_MAP_N = 2048
FAR_MAP_SIZE = 4096.0
fm = (np.arange(FAR_MAP_N) + 0.5) / FAR_MAP_N * FAR_MAP_SIZE - FAR_MAP_SIZE / 2
FX, FZ = np.meshgrid(fm, fm)  # [j, i] = (z, x)
FH = G(FX, FZ)
# 메시보다 잔 굴곡(그림에만 넣는다): 골 속의 작은 골, 바위의 턱
fy = -FZ
# 벽(25~40도보다 가파른 곳)에는 빙하가 닦은 바위판의 잔 굴곡과, 편마암의 결을 따라 난 얕은 턱을 넣는다. 그 전에는
# 26 m 간격의 세로 잔골을 넣어서, 강물이 판 비탈처럼 보였다. 고원에는 둥근 잔 굴곡만 넣는다. (Claude가 정한 결정)
_sz0, _sx0 = np.gradient(ndimage.gaussian_filter(FH, 2.0), FAR_MAP_SIZE / FAR_MAP_N)
wall = F.ss(25, 40, np.degrees(np.arctan(np.hypot(_sx0, _sz0))))
slab = F.fractal(31, FX, fy, 6, 120, 1.5, beta=3.0)
ledge = 1.2 * F.ss(0.6, 1.0, np.mod(FH / 23.0 + F.fractal(35, FX, fy, 60, 600, 0.5), 1.0))
FHd = FH + (slab + ledge) * wall + F.fractal(39, FX, fy, 6, 200, 0.8) * (1 - wall)
# 벽에서는 높이를 비탈을 따라 내려가는 방향으로만 1화소(2 m) 둘레로 편 뒤에 법선을 구한다. 가파른 벽은 위에서
# 내려다본 2 m 지도가 화면에서 그 방향으로 몇 배 늘어나서, 그 방향으로 화소마다 오르내리는 바위판의 잔 굴곡과 턱의
# 끊긴 자리가 날 선 네모 조각과 점선으로 보였다(게임의 wall 장면). 비탈을 가로지르는 방향(세로 줄과 골)은 펴지 않아
# 벽의 결은 남는다. 고르게 편 판은 독립 평가자가 다섯 장면 가운데 넷에서 벽의 결이 흐려졌다고 골랐다. (Claude가 정한 결정)
_g = np.hypot(_sx0, _sz0) + 1e-6
_dx, _dz = _sx0 / _g, _sz0 / _g
_jj, _ii = np.mgrid[0:FAR_MAP_N, 0:FAR_MAP_N].astype(np.float32)
_acc = np.zeros_like(FHd)
_wsum = 0.0
for _t in (-2.0, -1.0, 0.0, 1.0, 2.0):
    _w = math.exp(-0.5 * _t * _t)
    _acc += _w * ndimage.map_coordinates(FHd, [_jj + _t * _dz, _ii + _t * _dx], order=1, mode="nearest")
    _wsum += _w
FHn = FHd + wall * (_acc / _wsum - FHd)  # 법선에만 쓴다. 골과 등성이(B)와 나무는 펴지 않은 높이로 잰다.
del _jj, _ii, _acc
dz, dx = np.gradient(FHn, FAR_MAP_SIZE / FAR_MAP_N)
fn = np.stack([-dx, np.ones_like(dx), -dz], -1)
fn /= np.linalg.norm(fn, axis=-1, keepdims=True)
cav = FHd - ndimage.gaussian_filter(FHd, 6.0)
# 나무는 잔 굴곡이 아니라 10 m 둘레로 편 비탈을 본다. 벽의 평균은 45도라서, 나무는 덜 가파른 아래쪽과 벼랑 띠
# 사이의 턱, 폭포 아래의 비탈에 붙고, 55도를 넘는 벼랑에는 드물다. 나무 한계선(600 m 안팎) 위의 벽과
# 고원에는 나무가 없다. (Claude가 정한 결정)
sz, sx = np.gradient(ndimage.gaussian_filter(FH, 5.0), FAR_MAP_SIZE / FAR_MAP_N)
slope_deg = np.degrees(np.arctan(np.hypot(sx, sz)))
frng = np.random.default_rng(43)
blob = ndimage.gaussian_filter(frng.normal(size=FH.shape), 22.0, mode="wrap")
blob = blob / blob.std() + 0.6 * ndimage.gaussian_filter(frng.normal(size=FH.shape), 6.0, mode="wrap") / 0.05
blob = blob / blob.std()
tl = 600 + F.smooth_noise(37, FX, fy, 600, 80) + 40 * blob
cover = (1 - F.ss(tl - 40, tl + 40, FH)) * (1 - F.ss(48, 60, slope_deg + 6 * blob))
cover *= 1 - 0.45 * F.ss(1.5, 5.0, cav)          # 바위 갈비뼈에는 나무가 적다
cover *= F.ss(-0.5, 2.0, FH)                    # 물 밑과 물가의 띠
cover *= 1 - 0.8 * F.ss(0.9, 1.6, blob)         # 숲 사이의 빈터와 돌 비탈
far_img = np.stack([fn[..., 0] * 0.5 + 0.5, fn[..., 2] * 0.5 + 0.5, np.clip(0.5 + cav / 16.0, 0, 1), np.clip(cover, 0, 1)], -1)
Image.fromarray((far_img * 255 + 0.5).astype(np.uint8), "RGBA").save(os.path.join(OUT, "far.png"), optimize=True)
far_map = {"x0": -FAR_MAP_SIZE / 2, "z0": -FAR_MAP_SIZE / 2, "size": FAR_MAP_SIZE, "n": FAR_MAP_N}

# 숲의 나무: 상세 지도의 숲(cover)과 가까운 격자의 숲의 바닥(splat의 A)을 따라 7 m 간격의 흔든 격자에 심는다.
# 게임은 이 나무를 멀리서 쓰는 그림(pipeline/vegetation의 아틀라스)으로 그린다. 높이는 게임이 그리는 땅의 메시에서
# 잰다: 먼 땅의 높이 격자(32 m)로 재면 60도 비탈에서 나무가 수 m 뜨거나 묻혔다. 걸을 수 있는 곳과 그 둘레 3 m,
# 집 둘레, 물가에는 심지 않는다. 종은 바위 갈비뼈와 높은 곳에 소나무, 골과 비탈에 가문비나무, 낮은 물가와 개울가에
# 자작나무를 많이 둔다. (Claude가 정한 결정)
from scipy.interpolate import LinearNDInterpolator
far_vs = np.concatenate([np.asarray(c[1]) for c in chunks if c[0].startswith("far")])
mesh_h = LinearNDInterpolator(far_vs[:, [0, 2]], far_vs[:, 1])
frs = np.random.default_rng(57)
FOREST_SP = 7.0
tx_, tz_ = np.meshgrid(np.arange(-950, 950, FOREST_SP), np.arange(-520, 760, FOREST_SP))
tx_ = (tx_ + frs.uniform(-0.45, 0.45, tx_.shape) * FOREST_SP).ravel()
tz_ = (tz_ + frs.uniform(-0.45, 0.45, tz_.shape) * FOREST_SP).ravel()
ci = np.clip(((tx_ + FAR_MAP_SIZE / 2) / FAR_MAP_SIZE * FAR_MAP_N).astype(int), 0, FAR_MAP_N - 1)
cj = np.clip(((tz_ + FAR_MAP_SIZE / 2) / FAR_MAP_SIZE * FAR_MAP_N).astype(int), 0, FAR_MAP_N - 1)
p_tree = np.clip(cover[cj, ci], 0, 1) ** 1.2
t_cav = cav[cj, ci]
# 심을지와 종, 크기를 정하는 난수는 격자를 동쪽으로 넓히기 전의 범위(x 71까지)로 쓴다. 그래야 사용자가 판정한 숲의 나무가 같은 자리에
# 남는다. 밭과 그 둘레의 나무는 난수를 쓴 뒤에 뺀다. (#19)
OLD_X1 = 72.0
in_near = (tx_ > X0 + 1) & (tx_ < OLD_X1 - 2) & (tz_ > Z0 + 1) & (tz_ < Z0 + (NZ - 1) * STEP - 1)
in_grid = (tx_ > X0) & (tx_ < X0 + NX * STEP) & (tz_ > Z0) & (tz_ < Z0 + NZ * STEP)
si = np.clip(((tx_ - X0) / SP).astype(int), 0, sw - 1)
sj = np.clip(((tz_ - Z0) / SP).astype(int), 0, sh - 1)
p_tree = np.where(in_near, splat_u8[sj, si, 3] / 255.0 * (1 - splat_u8[sj, si, 1] / 255.0), p_tree)
keep = frs.random(tx_.size) < p_tree
# 종과 크기의 난수는 자리마다 미리 뽑는다. 땅의 높이가 조금 바뀌어 나무 하나가 빠져도 다른 나무의 종과 크기가 바뀌지 않는다.
# (2026-12-22까지는 심은 순서대로 뽑아서, 땅을 고칠 때마다 그 뒤의 나무가 모두 바뀌었다.)
t_rnd = frs.random((tx_.size, 3))[keep]
tx_, tz_, t_cav, in_near, in_grid = tx_[keep], tz_[keep], t_cav[keep], in_near[keep], in_grid[keep]
t_y = np.where(in_grid, near_height(tx_, tz_), mesh_h(tx_, tz_))
t_clear = F.in_poly(tx_, -tz_, F.EAST_FARM) | (F.line_dist(tx_, -tz_, F.EAST_FARM + F.EAST_FARM[:1]) < 4.5) \
    | (F.line_dist(tx_, -tz_, F.CROSSING) < 3.5)
forest_trees = []
for x, z, cv, y, nr, clr, (r, r_s, r_v) in zip(tx_, tz_, t_cav, t_y, in_near, t_clear, t_rnd):
    if not np.isfinite(y):
        continue
    y = float(y)
    if nr and any(mask_pts(x + ox, -z + oz) for ox, oz in ((0, 0), (3, 0), (-3, 0), (0, 3), (0, -3))):
        continue
    if y < 1.2 or math.hypot(x - F.HOUSE["x"], -z - F.HOUSE["y"]) < 22:
        continue
    if y < 70 and r < 0.35 + 0.25 * (y < 25):
        sp_ = 2  # 자작나무
    elif cv > 1.2 or y > 380 or r > 0.82:
        sp_ = 0  # 소나무
    else:
        sp_ = 1  # 가문비나무
    scale = (0.75 + 0.37 * r_s) * (0.7 if y > 450 else 1.0)
    # 마당 서쪽의 바위 비탈에는 어린 나무와 덤불이 많다: 턱에 뿌리를 내린 나무는 크게 자라지 못한다 (#30)
    if nr and x < -53.5 and -z < 62 and y > 1.5:
        sp_ = 2 if r < 0.45 else (1 if r < 0.85 else 0)
        scale = 0.22 + 0.62 * r_s ** 1.6
    var_ = int(r_v * 6)
    if not clr:
        forest_trees.append((x, y - 0.4, z, sp_ * 6 + var_, scale))
forest_trees = np.array(forest_trees, np.float32).reshape(-1, 5)
print("forest trees", len(forest_trees), "species", np.bincount((forest_trees[:, 3] // 6).astype(int), minlength=3))
del FX, FZ, FH, FHd, fn, dx, dz, sx, sz, cav, slope_deg, cover, far_img, blob, wall, slab, ledge, _sz0, _sx0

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
    tris, cut = deep.split(name, pos, tris)  # 물에 가려지는 바닥을 뒤로 모은다 (#26)
    po, pl = put(pos, np.float32)
    no, nl = put(nrm, np.float32)
    io, il = put(tris.reshape(-1), np.int32)
    lo = pos.min(0)
    hi_ = pos.max(0)
    meta_chunks.append({"name": name, "verts": len(pos), "tris": len(tris), "pos": [po, pl], "nrm": [no, nl],
                        "idx": [io, il], "cut": cut, "aabb": [lo.round(2).tolist(), hi_.round(2).tolist()]})
h_off = put(H, np.float32)
FAR_STEP = 32.0
far_x = np.arange(-3200, 3200 + 1, FAR_STEP)
far_z = np.arange(-3200, 3200 + 1, FAR_STEP)
FH = G(*np.meshgrid(far_x, far_z)).astype(np.float32)
fi_off = put(FH_, np.float32)
fh_off = put(FH, np.float32)
g_off = put(dens_u8, np.uint8)
sp_off = put(splat_u8, np.uint8)
wa_off = put(water_u8, np.uint8)
fo_off = put(forest_trees, np.float32)
# 집 쪽 비탈의 고운 높이 격자. hill.py가 따로 덧붙일 수 있게 언제나 맨 끝에 둔다 (#30)
hill_h, hill_miss = hill.grid([(c[1], c[3]) for c in chunks])
assert hill_miss == 0, hill_miss
hill_off = put(hill_h, np.float32)
open(os.path.join(OUT, "terrain.bin"), "wb").write(bytes(blob))

# 처음 자리: 마당에 서서 피요르드를 따라 동남동(북쪽에서 124도)을 본다. 화면에 하늘과 물이 멀리 이어지고, 오른쪽에
# 건너편 벽의 폭포가, 왼쪽에 집의 처마가 든다. 건너편 벽을 정면으로 보면(155도) 벽이 화면 위까지 차서 하늘이
# 보이지 않았다. 자리는 초안(-7, 5)에서 서쪽으로 3 m 옮겼다.
# 초안의 자리에서는 카메라를 가장 멀리(9 m) 당기면 카메라가 집의 서쪽 처마 바로 옆에 와서, 처마가 화면의 왼쪽을
# 가렸다. (Claude가 정한 결정)
START = (-10.0, 5.0)
bear = math.radians(124.0)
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
    "wade_area_m2": round(float(wade.sum() * gs * gs), 0),
    "boundary_segments": len(loop),
    "boundary_length_m": round(sum(seg_len), 1),
    "tris": {"near": int(sum(c[3].shape[0] for c in chunks if c[0].startswith("near"))),
             "far": int(sum(c[3].shape[0] for c in chunks if c[0].startswith("far")))},
    "rings": len(radii),
}
meta = {
    "note": "pipeline/terrain/bake.py가 만든다. 좌표는 게임의 것(x 동쪽, z 남쪽, 물의 높이 0)이다.",
    "near": {"x0": X0, "z0": Z0, "step": STEP, "nx": NX + 1, "nz": NZ + 1, "off": h_off[0]},
    # 갈라진 바위 자리의 촘촘한 격자: 이 안에서는 height()가 이것을 읽는다
    "fine": {"x0": float(fgx[0]), "z0": float(fgz[0]), "step": STEP / SUB, "nx": len(fgx), "nz": len(fgz), "off": fi_off[0]},
    "far": {"x0": float(far_x[0]), "z0": float(far_z[0]), "step": FAR_STEP, "nx": len(far_x), "nz": len(far_z),
            "off": fh_off[0]},
    "grass": {"x0": X0, "z0": Z0, "step": GP, "nx": gw, "nz": gh_, "off": g_off[0]},
    "splat": {"x0": X0, "z0": Z0, "w": N["x1"] - N["x0"], "h": N["y1"] - N["y0"], "px": [sw, sh], "off": sp_off[0]},
    "water": {"x0": X0, "z0": Z0, "w": N["x1"] - N["x0"], "h": N["y1"] - N["y0"],
              "px": [int(water_u8.shape[1]), int(water_u8.shape[0])], "off": wa_off[0], "depth_m": 8.0},
    "chunks": meta_chunks,
    "boundary": [[round(x, 3), round(z, 3)] for x, z in loop],
    "walk": [[round(x, 3), round(z, 3)] for x, z in walk_loop],
    "house": {"pos": [F.HOUSE["x"], round(F.HOUSE_H, 4), -F.HOUSE["y"]], "yaw": F.HOUSE["yaw"]},
    "start": {"pos": [START[0], -START[1]], "height": round(start_h, 3),
              "hero_yaw": round(math.atan2(look[0], look[1]), 4),
              "cam_yaw": round(math.atan2(-look[0], -look[1]), 4)},
    "rocks": rocks_out,
    "trees": trees_out,
    "skyline": {"origin": W0.tolist(), "elev": skyline},
    "waterfall": wf,
    "far_map": far_map,
    "stream": stream,
    # 개울을 건너는 다리의 두 끝 (게임의 x, z)과 걸을 수 있는 반폭
    "bridge": {"a": [F.BRIDGE[0][0], -F.BRIDGE[0][1]], "b": [F.BRIDGE[1][0], -F.BRIDGE[1][1]], "half": F.BRIDGE_HALF,
               "deck": F.DECK_H},
    "jetty": {"a": [F.JETTY[0][0], -F.JETTY[0][1]], "b": [F.JETTY[1][0], -F.JETTY[1][1]], "half": F.JETTY_HALF, "deck": F.JETTY_DECK},
    # 숲의 나무: x, y, z, 아틀라스의 칸(종 × 6 + 변형, 종은 소나무 0, 가문비나무 1, 자작나무 2), 크기
    "forest": {"n": int(len(forest_trees)), "stride": 5, "off": fo_off[0], "species": ["pine", "spruce", "birch"]},
    "stats": stats,
    "hill": hill.meta(hill_off[0], hill_h.shape),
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
sp_big = np.clip(splat, 0, 1)  # PX와 SP가 같은 간격(0.25 m)이다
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
for x, z, ob, *cut in trees_out:
    if cut:
        continue
    d.ellipse([P(x - 1.2, z - 1.2), P(x + 1.2, z + 1.2)], fill=(40, 90, 40) if ob else (90, 130, 70))
hx, hz = F.HOUSE["x"], -F.HOUSE["y"]
d.rectangle([P(hx - 8.12, hz - 3.12), P(hx + 8.12, hz + 3.12)], outline=(90, 60, 30), width=3)
sx_, sz_ = START[0], -START[1]
d.line([P(sx_, sz_), P(sx_ + look[0] * 12, sz_ + look[1] * 12)], fill=(250, 220, 40), width=3)
im.save(os.path.join(OUT, "preview.jpg"), quality=88)
