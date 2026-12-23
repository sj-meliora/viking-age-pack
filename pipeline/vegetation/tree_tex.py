"""나무의 텍스처(껍질과 잎)를 numpy와 PIL로 그린다. bpy를 쓰지 않는다.

쓰는 법:
    python3 pipeline/vegetation/tree_tex.py <out_dir> [pine,spruce,birch] [--scale 0.5]

만드는 그림 (종마다, <종>-*.jpg/png):
- <종>-bark-color.jpg, <종>-bark-normal.jpg (1024 × 1024): 껍질. 가로로 256 px의 띠 넷이다.
  A(줄기의 아래), T(A에서 B로 넘어가는 띠, 아래가 A이고 위가 B), B(줄기의 위), Br(가지).
  띠마다 가로(둘레)로 이어지고, A, B, Br은 세로로도 이어진다. T의 아래 끝은 A의 끝과, 위 끝은 B의 끝과 같다.
  그래서 줄기는 A를 몇 번 되풀이하고, T를 한 번 지나, B를 되풀이한다. 띠의 가로세로비(1:4)는 둘레 1에 높이 4다.
- <종>-leaves-color.png (1024 × 1024, RGBA, 곧은 알파): 잎 카드. 알파로 모양을 오린다. 투명한 곳의 색은
  가까운 잎의 색으로 채워서(번지기) 밉맵에 검은 테두리가 생기지 않는다.
- <종>-leaves-normal.jpg (1024 × 1024): 잎 카드의 노멀 맵(OpenGL 방식, 초록이 위).

잎 카드의 칸 (FOLIAGE, 아래): 소나무는 512 px 칸 넷(바늘잎 뭉치), 가문비나무는 1024 × 341 px 줄 셋
(가지 하나: 왼쪽 끝이 줄기, 오른쪽 끝이 가지 끝, 아래쪽에 늘어진 잔가지), 자작나무는 512 px 칸 넷(늘어진 잔가지와 잎).

방법 (Claude가 정한 결정):
- 껍질은 주기 경계의 보로노이(판, 비늘, 벗겨진 조각)와 값 노이즈로 높이와 색을 만든다. 노멀은 높이의 기울기에서 만든다.
- 잎은 바늘잎과 잎을 3배 크기에서 하나씩 그린다. 하나하나에 3차원 방향이 있어서, 앞에 있는 것이 뒤의 것을 가리고(화가의
  알고리즘), 노멀 맵에는 바늘잎의 원기둥 면과 잎의 기운 면이 그대로 들어간다. 그 뒤에 1/3로 줄인다.
- 색은 빛을 넣지 않은 바탕색이다. 다만 뭉치의 안쪽(뒤쪽) 바늘잎은 조금 어둡게 둔다(뭉치 안의 그늘).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "structures"))
from textures import tnoise, srgb_to_lin, lin_to_srgb  # noqa: E402

SPECIES = ("pine", "spruce", "birch")

# 잎 카드의 칸. uv는 Blender의 uv(왼쪽 아래가 0)로 (u0, v0, u1, v1)이다.
# size는 카드가 나타내는 실제 크기(m)이고, anchor는 카드를 붙이는 점의 uv다(칸 안에서 0~1, 왼쪽 아래가 0).
FOLIAGE = {
    # 바늘잎 뭉치. 가운데가 뭉치의 가운데다.
    "pine": [{"uv": (0.5 * (i % 2), 0.5 * (1 - i // 2), 0.5 * (i % 2) + 0.5, 0.5 * (1 - i // 2) + 0.5),
              "size": (1.3, 1.3), "anchor": (0.5, 0.5)} for i in range(4)],
    # 가지 하나. 왼쪽 끝(u=0)이 줄기, 가운뎃줄은 위에서 36% 아래(v=0.64)다. 그 아래로 잔가지가 늘어진다.
    "spruce": [{"uv": (0.0, 1 - (i + 1) / 3, 1.0, 1 - i / 3), "size": (3.0, 1.0), "anchor": (0.0, 0.64)}
               for i in range(3)],
    # 늘어진 잔가지. 위의 가운데(v=0.97)에 붙어서 아래로 늘어진다. 그림은 칸의 가운데를 원점으로 그린다(draw_at). 붙는 점을 원점으로
    # 그리던 때에는 가지의 위쪽 절반이 칸 밖으로 잘려서, 잎 뭉치의 윗변이 칼로 자른 듯 반듯하고 아래 절반은 비어 있었다 (#28)
    "birch": [{"uv": (0.5 * (i % 2), 0.5 * (1 - i // 2), 0.5 * (i % 2) + 0.5, 0.5 * (1 - i // 2) + 0.5),
               "size": (1.0, 1.0), "anchor": (0.5, 0.97), "draw_at": (0.5, 0.5)} for i in range(4)],
}

# 껍질의 띠 (u0, u1). 모든 종이 같다.
BARK_COLS = {"A": (0.0, 0.25), "T": (0.25, 0.5), "B": (0.5, 0.75), "Br": (0.75, 1.0)}
BARK_ASPECT = 4.0  # 띠의 높이 / 둘레


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def col(c):
    """sRGB 0~255 → 선형 (배열)."""
    return srgb_to_lin(np.asarray(c, float))


# ---------------------------------------------------------------- 껍질

def worley(rng, H, W, cy, cx, warp=None, aniso=1.0):
    """주기 경계의 보로노이. (F1, F2, 칸 번호)를 px 단위로 돌려준다. warp=(dy, dx) px. aniso > 1이면 세로로 긴 칸."""
    ch, cw = H / cy, W / cx
    jit = rng.random((cy, cx, 2)) * 0.8 + 0.1
    Y, X = np.mgrid[0:H, 0:W].astype(float) + 0.5
    if warp is not None:
        Y = Y + warp[0]
        X = X + warp[1]
    iy = np.floor(Y / ch).astype(int)
    ix = np.floor(X / cw).astype(int)
    f1 = np.full((H, W), 1e9)
    f2 = np.full((H, W), 1e9)
    idx = np.zeros((H, W), int)
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-1, 0, 1):
            ny, nx = iy + dy, ix + dx
            my, mx = ny % cy, nx % cx
            py = (ny + jit[my, mx, 0]) * ch
            px = (nx + jit[my, mx, 1]) * cw
            d = np.hypot((Y - py) / aniso, X - px)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            idx = np.where(closer, my * cx + mx, idx)
            f1 = np.where(closer, d, f1)
    return f1, f2, idx


def cellrand(rng, idx, n):
    return rng.random(n)[idx]


def lerp3(a, b, t):
    t = np.asarray(t)[..., None]
    return a * (1 - t) + b * t


def bark_fields(species, rng, H, W):
    """띠 하나의 크기(H × W)로 A, B, Br의 (색(선형), 높이)와 T의 섞는 틀을 만든다."""
    S = W / 256.0
    nz = lambda cells, oct=4, p=0.5: tnoise(rng, H, W, cells, oct, p)
    out = {}
    if species == "pine":
        # A: 잿빛 밤색의 두꺼운 판. 판은 세로로 길고, 사이는 깊게 갈라지며, 갈라진 벽은 붉은 밤색이다.
        warp = (nz((3, 2)) * 16 * S, nz((10, 3)) * 6 * S)
        f1, f2, idx = worley(rng, H, W, 9, 9, warp, aniso=2.6)
        edge = f2 - f1
        wid = (2.5 + 3.5 * smooth(-1, 1.5, nz((12, 4), 3))) * S
        fis = smooth(0.3 * S, wid, edge)
        pr = cellrand(rng, idx, 81)
        pr2 = cellrand(rng, idx, 81)
        # 판 안의 얕은 가로 금과 겹겹이 벗겨진 층
        g1, g2, gi = worley(rng, H, W, 40, 12, (nz((8, 4)) * 4 * S, nz((8, 4)) * 4 * S), aniso=0.6)
        sub = smooth(0, 1.6 * S, g2 - g1)
        gr = cellrand(rng, gi, 480)
        fine = nz((96, 24), 3)
        streak = tnoise(rng, H, W, (6, 80), 3)
        h = fis ** 0.5 * (0.7 + 0.3 * pr) + 0.12 * sub * (0.5 + gr) + 0.05 * fine + 0.05 * streak
        plate = lerp3(col((100, 92, 86)), col((122, 102, 88)), pr2)
        plate = plate * (0.72 + 0.32 * gr)[..., None] * (0.86 + 0.18 * smooth(-1, 1.5, fine))[..., None]
        plate = plate * (0.82 + 0.18 * sub)[..., None]
        flake = smooth(0.7, 1.2, nz((24, 6), 3)) * fis
        plate = lerp3(plate, col((140, 86, 60)), flake * 0.8)
        lichen = smooth(1.0, 1.7, nz((8, 3), 3)) * 0.55
        plate = lerp3(plate, col((128, 132, 114)), lichen)
        wall = col((88, 52, 36))
        deep = col((28, 20, 16))
        c = lerp3(deep, wall, smooth(0, 0.3, fis))
        c = lerp3(c, plate, smooth(0.3, 0.85, fis))
        out["A"] = (c, h * 2.6)
        # B: 주황빛 밤색의 얇게 벗겨지는 껍질. 조각은 가로로 길고 가장자리가 살짝 들린다.
        warp = (nz((6, 2)) * 4 * S, nz((6, 2)) * 12 * S)
        f1, f2, idx = worley(rng, H, W, 70, 5, warp, aniso=0.45)
        e = f2 - f1
        r = cellrand(rng, idx, 350)
        r2 = cellrand(rng, idx, 350)
        fine = nz((128, 32), 3)
        streak = tnoise(rng, H, W, (4, 40), 3)
        base = col((170, 104, 66)) * (0.8 + 0.32 * r)[..., None] * (0.96 + 0.04 * streak)[..., None]
        grey = smooth(0.78, 0.97, r2)
        base = lerp3(base, col((150, 128, 110)), grey * 0.6)
        lite = smooth(1.5 * S, 0.0, e) * (r > 0.45)
        base = lerp3(base, col((200, 152, 112)), lite * 0.45)
        crack = 0.72 + 0.28 * smooth(0, 1.2 * S, e)
        c = base * (crack * (0.93 + 0.07 * fine))[..., None]
        h = 0.3 * smooth(0, 3 * S, e) * (0.5 + r) + 0.05 * fine
        out["B"] = (c, h)
        # Br: 가지. B보다 조각이 작고 조금 잿빛이다.
        f1, f2, idx = worley(rng, H, W, 110, 5, (nz((6, 2)) * 3 * S, nz((6, 2)) * 6 * S), aniso=0.6)
        e = f2 - f1
        r = cellrand(rng, idx, 110 * 5)
        c = col((148, 100, 72)) * (0.8 + 0.3 * r)[..., None] * (0.7 + 0.3 * smooth(0, 1.5 * S, e))[..., None]
        out["Br"] = (c, 0.3 * smooth(0, 2.5 * S, e) * (0.5 + r))
        tmask_center, tmask_width = 0.55, 0.3
    elif species == "spruce":
        def scales(cy, cx, base, alt, dark, rough, aniso):
            warp = (nz((5, 2)) * 6 * S, nz((5, 2)) * 5 * S)
            f1, f2, idx = worley(rng, H, W, cy, cx, warp, aniso=aniso)
            e = f2 - f1
            r = cellrand(rng, idx, cy * cx)
            r2 = cellrand(rng, idx, cy * cx)
            fine = nz((96, 24), 3)
            low = nz((6, 2), 3)
            c = col(base) * (0.82 + 0.26 * r)[..., None] * (0.92 + 0.08 * low)[..., None]
            c = lerp3(c, col(alt), smooth(0.65, 0.95, r2))
            c = lerp3(c, col((136, 138, 124)), smooth(1.1, 1.9, nz((6, 2), 3)) * 0.5)
            k = smooth(0, rough * S, e)
            c = lerp3(col(dark), c, 0.35 + 0.65 * k)
            c = c * (0.9 + 0.1 * fine)[..., None]
            # 비늘의 아래 끝이 들린다: 칸 안에서 아래로 갈수록 높다
            return c, (k ** 0.7 * (0.6 + 0.4 * r) + 0.08 * fine)
        a = scales(30, 9, (92, 82, 74), (112, 86, 70), (40, 32, 28), 3.0, 1.3)
        out["A"] = (a[0], a[1] * 1.6)
        out["B"] = scales(56, 12, (106, 88, 76), (124, 90, 70), (64, 50, 42), 2.0, 1.0)
        out["Br"] = scales(90, 8, (92, 70, 56), (110, 76, 58), (56, 40, 32), 1.6, 1.0)
        tmask_center, tmask_width = 0.5, 0.4
    else:  # birch
        # B: 흰 껍질과 검은 가로 숨구멍, 가로로 긴 검은 얼룩, 군데군데 벗겨진 분홍빛 밤색
        fine = nz((64, 16), 4)
        low = nz((6, 2), 3)
        c = col((226, 222, 210)) * (0.93 + 0.05 * fine + 0.03 * low)[..., None]
        warm = smooth(0.8, 1.5, tnoise(rng, H, W, (30, 2), 3))
        c = lerp3(c, col((200, 176, 156)), warm * 0.4)
        grey = smooth(0.2, 1.2, nz((12, 3), 3)) * 0.3
        c = lerp3(c, col((176, 174, 166)), grey)
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        n = int(900 * (H * W) / (1024 * 256))
        for _ in range(n):
            y = rng.uniform(0, H)
            x = rng.uniform(0, W)
            L = min(W * 0.8, (rng.exponential(12) + 4) * S)
            t = rng.uniform(0.9, 2.4) * S
            v = int(rng.uniform(120, 250))
            for ox in (-W, 0, W):
                for oy in (-H, 0, H):
                    d.ellipse([x + ox - L / 2, y + oy - t / 2, x + ox + L / 2, y + oy + t / 2], fill=v)
        # 가지가 떨어진 자리의 검은 세모꼴 표시
        for _ in range(int(4 * H / 1024)):
            y = rng.uniform(0, H)
            x = rng.uniform(0, W)
            s = rng.uniform(14, 34) * S
            for ox in (-W, 0, W):
                for oy in (-H, 0, H):
                    d.polygon([(x + ox - s, y + oy - s * 0.2), (x + ox - s * 0.3, y + oy - s * 0.32),
                               (x + ox + s, y + oy - s * 0.15), (x + ox + s * 0.2, y + oy + s * 0.25),
                               (x + ox, y + oy + s * 0.8)], fill=200)
        lent = gaussian_filter(np.asarray(im, float) / 255.0, 0.5 * S, mode="wrap")
        blot = smooth(1.35, 1.8, tnoise(rng, H, W, (40, 2), 4, 0.6))
        dark = np.maximum(lent, blot)
        rough = nz((120, 30), 2)
        c = lerp3(c, col((34, 32, 31)) * (0.8 + 0.4 * smooth(-1, 1, rough))[..., None], dark * 0.92)
        h = 0.12 * fine - 0.35 * lent - 0.25 * blot + 0.1 * low + 0.1 * rough * dark
        out["B"] = (c, h)
        # A: 밑동의 검게 갈라진 껍질. 등은 거친 잿빛 검정이고, 위쪽에 흰 껍질이 조금 남는다.
        warp = (nz((3, 2)) * 18 * S, nz((8, 3)) * 7 * S)
        f1, f2, idx = worley(rng, H, W, 8, 8, warp, aniso=3.0)
        e = f2 - f1
        r = cellrand(rng, idx, 64)
        fis = smooth(1.0 * S, (8 + 6 * smooth(-1, 1, nz((10, 3), 3))) * S, e)
        fine = nz((80, 20), 3)
        ridge = col((84, 80, 74)) * (0.75 + 0.35 * r)[..., None] * (0.85 + 0.2 * fine)[..., None]
        ridge = lerp3(ridge, col((130, 126, 118)), smooth(0.7, 1.0, fis) * smooth(0.3, 1.0, fine) * 0.5)
        c2 = lerp3(col((24, 22, 21)), ridge, fis)
        out["A"] = (c2, (fis ** 0.6 * (0.7 + 0.3 * r) + 0.1 * fine) * 2.6)
        # Br: 굵은 가지는 희고, 숨구멍과 검은 얼룩이 더 빽빽하다.
        blot2 = smooth(0.9, 1.5, tnoise(rng, H, W, (36, 3), 4, 0.6))
        c3 = lerp3(c, col((50, 44, 40)), blot2 * 0.8)
        out["Br"] = (c3 * 0.9, h - 0.3 * blot2)
        tmask_center, tmask_width = 0.3, 0.22
    # T: 아래(v=0)는 A, 위(v=1)는 B. 경계는 노이즈로 들쭉날쭉하고, 세로로 긴 혀 모양으로 A가 B 쪽으로 올라간다.
    v = 1.0 - (np.arange(H)[:, None] + 0.5) / H  # 그림의 위쪽이 v=1
    tongue = tnoise(rng, H, W, (1, 9), 3, 0.55)
    m = smooth(tmask_center - tmask_width, tmask_center + tmask_width, v - 0.16 * tongue - 0.05 * tnoise(rng, H, W, (16, 8), 3))
    vv = np.broadcast_to(v, m.shape)
    m[vv > 0.97] = 1.0
    m[vv < 0.03] = 0.0
    out["Tmask"] = gaussian_filter(m, 1.0)
    return out


def make_bark(species, rng, out_dir, scale=1.0):
    W = int(256 * scale)
    H = int(1024 * scale)
    f = bark_fields(species, rng, H, W)
    m = f["Tmask"][..., None]
    cT = f["A"][0] * (1 - m) + f["B"][0] * m
    hT = f["A"][1] * (1 - m[..., 0]) + f["B"][1] * m[..., 0]
    cols = [f["A"][0], cT, f["B"][0], f["Br"][0]]
    hs = [f["A"][1], hT, f["B"][1], f["Br"][1]]
    color = np.concatenate(cols, axis=1)
    height = np.concatenate(hs, axis=1)
    # 노멀: 띠마다 주기 경계로 미분한다 (T는 세로로 이어지지 않지만 줄기에서 한 번만 쓰므로 괜찮다)
    strength = {"pine": 9.0, "spruce": 6.0, "birch": 5.0}[species] * scale
    nrm = []
    for hh in hs:
        dx = (np.roll(hh, -1, 1) - np.roll(hh, 1, 1)) * 0.5
        dy = (np.roll(hh, -1, 0) - np.roll(hh, 1, 0)) * 0.5
        n = np.stack([-dx * strength, dy * strength, np.ones_like(hh)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        nrm.append(n)
    nrm = np.concatenate(nrm, axis=1)
    rgb = lin_to_srgb(color).round().clip(0, 255).astype(np.uint8)
    Image.fromarray(rgb).save(os.path.join(out_dir, f"{species}-bark-color.jpg"), quality=90)
    Image.fromarray(((nrm * 0.5 + 0.5) * 255).round().clip(0, 255).astype(np.uint8)).save(
        os.path.join(out_dir, f"{species}-bark-normal.jpg"), quality=92)
    return {"bark_cols": BARK_COLS, "bark_aspect": BARK_ASPECT, "size": [color.shape[1], color.shape[0]]}


# ---------------------------------------------------------------- 잎 카드를 그리는 바탕

class Canvas:
    """카드 한 칸. 좌표는 m(x 오른쪽, y 위, z 보는 쪽)이고, 3배 크기의 px로 그린다."""

    def __init__(self, wpx, hpx, size_m, origin_uv, ss=3):
        self.W, self.H, self.ss = wpx * ss, hpx * ss, ss
        self.ppm = self.W / size_m[0]
        self.ox = origin_uv[0] * self.W
        self.oy = (1 - origin_uv[1]) * self.H
        self.prims = []

    def px(self, p):
        return (self.ox + p[0] * self.ppm, self.oy - p[1] * self.ppm)

    def segment(self, p0, p1, width_m, color, depth_ao=1.0, kind_round=True):
        """3차원 선분 (원기둥). 노멀은 원기둥의 면을 따라 바뀐다."""
        p0 = np.asarray(p0, float)
        p1 = np.asarray(p1, float)
        a = p1 - p0
        L = np.linalg.norm(a)
        if L < 1e-6:
            return
        a /= L
        view = np.array([0.0, 0.0, 1.0])
        nc = view - a * a[2]
        if np.linalg.norm(nc) < 1e-3:
            nc = np.array([0.0, 1.0, 0.0])
        nc /= np.linalg.norm(nc)
        side = np.cross(a, nc)
        side /= np.linalg.norm(side) + 1e-9
        wpx = width_m * self.ppm
        k = max(1, int(round(wpx)))
        z = 0.5 * (p0[2] + p1[2])
        c = tuple(int(x) for x in lin_to_srgb(np.asarray(color) * depth_ao).round().clip(0, 255))
        for j in range(k):
            o = (j + 0.5) / k * 2 - 1 if k > 1 else 0.0
            th = math.asin(max(-0.95, min(0.95, o * 0.85)))
            n = nc * math.cos(th) + side * math.sin(th)
            off = side * (o * width_m * 0.5)
            q0 = self.px(p0 + off)
            q1 = self.px(p1 + off)
            self.prims.append((z + math.cos(th) * width_m * 0.5, 0, (q0, q1), c, n))

    def polygon(self, pts3, color, normal=None):
        pts3 = np.asarray(pts3, float)
        if normal is None:
            n = np.cross(pts3[1] - pts3[0], pts3[2] - pts3[0])
            normal = n / (np.linalg.norm(n) + 1e-9)
        normal = np.asarray(normal, float)
        if normal[2] < 0:
            normal = -normal
        c = tuple(int(x) for x in lin_to_srgb(np.asarray(color)).round().clip(0, 255))
        self.prims.append((float(pts3[:, 2].mean()), 1, [self.px(p) for p in pts3], c, normal))

    def render(self):
        """(색 sRGB uint8, 알파 0~1, 노멀 -1~1)을 1배 크기로 돌려준다."""
        self.prims.sort(key=lambda t: t[0])
        ci = Image.new("RGB", (self.W, self.H), (0, 0, 0))
        ni = Image.new("RGB", (self.W, self.H), (128, 128, 255))
        ai = Image.new("L", (self.W, self.H), 0)
        dc, dn, da = ImageDraw.Draw(ci), ImageDraw.Draw(ni), ImageDraw.Draw(ai)
        for z, kind, geo, c, n in self.prims:
            ne = tuple(int(round((x * 0.5 + 0.5) * 255)) for x in n)
            if kind == 0:
                dc.line(geo, fill=c, width=1)
                dn.line(geo, fill=ne, width=1)
                da.line(geo, fill=255, width=1)
            else:
                dc.polygon(geo, fill=c)
                dn.polygon(geo, fill=ne)
                da.polygon(geo, fill=255)
        s = self.ss
        a = np.asarray(ai, float) / 255.0
        cl = srgb_to_lin(np.asarray(ci, float))
        nn = np.asarray(ni, float) / 255.0 * 2 - 1
        h, w = self.H // s, self.W // s

        def down(x):
            return x.reshape(h, s, w, s, *x.shape[2:]).mean(axis=(1, 3))

        A = down(a)
        C = down(cl * a[..., None]) / np.maximum(A[..., None], 1e-6)
        N = down(nn * a[..., None])
        N[..., 2] += (1 - A) * 1e-3
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
        return lin_to_srgb(C), A, N


def dilate(rgb, alpha, nrm, thr=0.35):
    """알파가 낮은 곳의 색과 노멀을 가장 가까운 잎의 값으로 채운다 (밉맵의 검은 테두리를 막는다)."""
    empty = alpha < thr
    if empty.all():
        return rgb, nrm
    _, (iy, ix) = distance_transform_edt(empty, return_indices=True)
    rgb2 = rgb[iy, ix]
    nrm2 = nrm[iy, ix]
    # 멀리 번진 색은 부드럽게 흐린다
    blur = np.stack([gaussian_filter(rgb2[..., k], 3) for k in range(3)], -1)
    far = np.clip(distance_transform_edt(empty) / 6.0, 0, 1)[..., None]
    rgb2 = rgb2 * (1 - far) + blur * far
    nrm2 = nrm2 * (1 - far) + np.array([0.0, 0.0, 1.0]) * far
    nrm2 /= np.linalg.norm(nrm2, axis=-1, keepdims=True)
    keep = (~empty)[..., None]
    out_rgb = np.where(keep, rgb, rgb2)
    out_n = np.where(keep, nrm, nrm2)
    return out_rgb, out_n


def rot(v, axis, ang):
    """로드리게스 회전."""
    axis = axis / np.linalg.norm(axis)
    return v * math.cos(ang) + np.cross(axis, v) * math.sin(ang) + axis * np.dot(axis, v) * (1 - math.cos(ang))


def any_perp(a):
    t = np.array([0.0, 0.0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    p = np.cross(a, t)
    return p / np.linalg.norm(p)


def needles_on_shoot(cv, rng, p0, p1, nlen, spacing, fwd_deg, needled_from, palette, ao_fn, width=0.0016,
                     twig_w=0.004, twig_col=(110, 78, 52), per_ring=2, tip_light=0.0):
    """가는 가지(p0→p1)를 따라 바늘잎을 단다. 바늘잎은 가지의 둘레로 돌아가며 앞쪽으로 fwd_deg만큼 기운다."""
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    ax = p1 - p0
    L = np.linalg.norm(ax)
    if L < 1e-4:
        return
    a = ax / L
    cv.segment(p0, p1, twig_w, col(twig_col) * ao_fn(0.5 * (p0 + p1)))
    perp = any_perp(a)
    n = max(1, int(L * (1 - needled_from) / spacing))
    phase = rng.uniform(0, 2 * math.pi)
    for i in range(n):
        t = needled_from + (1 - needled_from) * (i + rng.uniform(0, 1)) / n
        base = p0 + ax * t
        for k in range(per_ring):
            phase += 2.39996  # 황금각
            d = rot(perp, a, phase)
            fwd = math.radians(fwd_deg + rng.uniform(-12, 12))
            nd = a * math.cos(fwd) + d * math.sin(fwd)
            ln = nlen * rng.uniform(0.75, 1.15) * (0.75 + 0.25 * t)
            tip = base + nd * ln
            c = col(palette[rng.integers(len(palette))]) * rng.uniform(0.85, 1.12)
            if tip_light > 0:
                c = c * (1 + tip_light * smooth(0.75, 1.0, t))
            cv.segment(base, tip, width, c * ao_fn(0.5 * (base + tip)))


# ---------------------------------------------------------------- 소나무: 바늘잎 뭉치

PINE_NEEDLE = [(70, 90, 64), (78, 98, 68), (62, 80, 60), (86, 104, 70), (72, 94, 76)]
PINE_NEW = [(104, 120, 74), (112, 124, 78)]


def pine_clump(cv, rng, variant):
    """가지 끝의 바늘잎 뭉치(구름 같은 덩어리). 가운데의 가지에서 짧은 가지가 사방으로 퍼지고, 가지마다 솔처럼 바늘잎이 붙는다."""
    R = 0.58
    flat = [0.72, 0.6, 0.82, 0.68][variant]
    ao = lambda p: 0.62 + 0.38 * smooth(-0.3, 0.25, p[2])
    hub = np.array([rng.uniform(-0.08, 0.08), -0.1, -0.2])
    nshoot = [110, 125, 100, 115][variant]
    for s in range(nshoot):
        ang = rng.uniform(0, 2 * math.pi)
        rr = R * math.sqrt(rng.uniform(0.0, 1.0))
        # 가운데의 가지는 앞(z > 0)에 두어 가지의 살이 보이지 않게 한다
        z = rng.uniform(-0.25, 0.25) + 0.25 * (1 - rr / R)
        tip = np.array([math.cos(ang) * rr, math.sin(ang) * rr * flat + 0.06 * (1 - rr / R), z])
        d = tip - hub
        d[0] += rng.normal(0, 0.25)
        d /= np.linalg.norm(d)
        d = d + np.array([0, 0.45, 0])
        d /= np.linalg.norm(d)
        slen = rng.uniform(0.12, 0.26)
        start = tip - d * slen
        needles_on_shoot(cv, rng, start, tip, nlen=rng.uniform(0.05, 0.07), spacing=0.0042, fwd_deg=rng.uniform(40, 55),
                         needled_from=0.0, palette=PINE_NEEDLE, ao_fn=ao, width=0.0018, twig_w=0.003,
                         per_ring=3, tip_light=0.3)
        # 새순 (끝의 밝은 바늘잎)
        needles_on_shoot(cv, rng, tip, tip + d * 0.045, nlen=0.035, spacing=0.005, fwd_deg=30, needled_from=0.0,
                         palette=PINE_NEW, ao_fn=ao, width=0.0016, twig_w=0.003, per_ring=3)


# ---------------------------------------------------------------- 가문비나무: 가지 하나

SPRUCE_NEEDLE = [(40, 60, 46), (46, 66, 50), (36, 54, 42), (52, 72, 52), (44, 64, 54)]


def spruce_frond(cv, rng, variant):
    """줄기(x=0)에서 끝(x=2.9 m)으로 뻗는 가지. 곁가지가 앞으로 비스듬히 나고, 곁가지에서 잔가지가 아래로 늘어진다(빗 모양)."""
    Lm = 2.92
    ao = lambda p: (0.45 + 0.55 * smooth(0.0, 1.6, p[0])) * (0.65 + 0.35 * smooth(-0.15, 0.15, p[2]))
    n = 14
    xs = np.linspace(0, Lm, n)
    sag = [0.0, -0.05, 0.03, -0.025][variant]
    ys = sag * np.sin(xs / Lm * math.pi) + 0.06 * (xs / Lm) ** 3
    pts = np.stack([xs, ys, np.zeros(n)], -1)
    for i in range(n - 1):
        w = 0.018 * (1 - xs[i] / Lm) + 0.005
        cv.segment(pts[i] - np.array([0, 0, 0.05]), pts[i + 1] - np.array([0, 0, 0.05]), w, col((70, 54, 42)) * ao(pts[i]) * 0.8)
    needles_on_shoot(cv, rng, pts[n - 5], pts[-1] + np.array([0.06, 0.015, 0]), nlen=0.02, spacing=0.0025, fwd_deg=55,
                     needled_from=0.0, palette=SPRUCE_NEEDLE, ao_fn=ao, width=0.0015, twig_w=0.003, per_ring=3,
                     tip_light=0.5)

    def shoot(p0, p1, nlen=0.018, tl=0.4):
        needles_on_shoot(cv, rng, p0, p1, nlen=nlen, spacing=0.0032, fwd_deg=62, needled_from=0.0,
                         palette=SPRUCE_NEEDLE, ao_fn=ao, width=0.0014, twig_w=0.0028, per_ring=3, tip_light=tl)

    x = 0.12
    k = 0
    while x < Lm - 0.05:
        t = x / Lm
        i = min(n - 2, int(x / Lm * (n - 1)))
        base = pts[i] + (pts[i + 1] - pts[i]) * ((x - xs[i]) / (xs[i + 1] - xs[i]))
        llen = (0.62 * (1 - t) ** 0.7 + 0.08) * rng.uniform(0.8, 1.15)
        ang = math.radians(rng.uniform(48, 66))
        up = rng.uniform(-0.3, 0.65)
        zdir = (1 if k % 2 else -1) * rng.uniform(0.2, 1.0)
        d = np.array([math.cos(ang), math.sin(ang) * up, math.sin(ang) * zdir])
        d /= np.linalg.norm(d)
        lat = [base + d * llen * (j / 3) + np.array([0, -0.12 * llen * (j / 3) ** 2, 0]) for j in range(4)]
        over = max(lat[3][1] - 0.3, -0.58 - lat[3][1], 0.0)
        if over > 0:
            lat = [q - np.array([0, np.sign(lat[3][1]) * over * (j / 3), 0]) for j, q in enumerate(lat)]
        for j in range(3):
            shoot(lat[j], lat[j + 1])
        # 곁가지의 잔가지 (앞으로 비스듬히)
        s = 0.05
        side = 1
        while s < llen - 0.02:
            q = lat[0] + (lat[3] - lat[0]) * (s / llen)
            e = np.cross(d, np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0, 0]))
            e /= np.linalg.norm(e)
            sd = d * 0.7 + e * side * 0.7 + np.array([0, rng.uniform(-0.15, 0.25), 0])
            sd /= np.linalg.norm(sd)
            shoot(q, q + sd * rng.uniform(0.05, 0.13) * (1.1 - s / llen))
            s += rng.uniform(0.035, 0.06)
            side = -side
        # 늘어진 잔가지
        nh = int(round(rng.integers(3, 7) * (0.5 + 0.8 * (1 - t))))
        for _ in range(nh):
            q = lat[0] + (lat[3] - lat[0]) * rng.uniform(0.2, 0.95)
            hl = rng.uniform(0.15, 0.5) * (0.6 + 0.7 * math.sin(math.pi * min(1, t * 1.3)))
            hd = np.array([rng.uniform(0.05, 0.35), -1.0, rng.uniform(-0.3, 0.3)])
            hd /= np.linalg.norm(hd)
            hl = min(hl, (q[1] + 0.6) / 1.05)
            if hl < 0.05:
                continue
            m1 = q + hd * hl * 0.5 + np.array([0.02, 0, 0])
            m2 = q + hd * hl + np.array([0.05, 0.02, 0])
            shoot(q, m1, tl=0.2)
            shoot(m1, m2, tl=0.35)
        x += rng.uniform(0.035, 0.055)
        k += 1


# ---------------------------------------------------------------- 자작나무: 늘어진 잔가지와 잎

BIRCH_LEAF = [(96, 120, 58), (108, 130, 64), (88, 112, 54), (116, 136, 70), (102, 126, 64), (122, 140, 76)]
BIRCH_UNDER = [(130, 150, 92), (140, 156, 100)]


def birch_leaf(cv, rng, attach, hang_dir, size, color):
    """마름모꼴의 잎(가장자리에 겹톱니). 잎자루 끝에서 잎이 비스듬히 매달린다."""
    pet = hang_dir * size * 0.45
    base = attach + pet
    cv.segment(attach, base, 0.0012, col((86, 76, 50)))
    a = hang_dir + rng.normal(0, 0.35, 3)
    a[2] *= 0.6
    a /= np.linalg.norm(a)
    nn = np.array([rng.normal(0, 0.6), rng.normal(0.2, 0.5), 1.0])
    nn -= a * np.dot(nn, a)
    nn /= np.linalg.norm(nn)
    b = np.cross(nn, a)
    L = size
    ts = np.linspace(0, 1, 11)
    half = L * 0.42 * np.where(ts < 0.32, np.sin(np.clip(ts / 0.32, 0, 1) * math.pi / 2) ** 0.7,
                               np.clip((1 - ts) / 0.68, 0, 1) ** 1.15)
    fold = math.radians(rng.uniform(8, 25))
    under = nn[2] < 0.15
    for s in (-1, 1):
        nh = rot(nn, a, s * fold)
        pts = [base]
        for j, t in enumerate(ts):
            w = half[j] * (1 + (0.08 if j % 2 else -0.04))
            pts.append(base + a * (t * L) + (b * s * w) * math.cos(fold) + nn * (w * math.sin(fold)))
        c = col(color) * (0.92 if s > 0 else 1.0)
        if under:
            c = col(BIRCH_UNDER[rng.integers(2)]) * (col(color).mean() / col(BIRCH_LEAF[0]).mean()) ** 0.5
        cv.polygon(pts, c, nh)


def birch_twigs(cv, rng, variant):
    """위 가운데에서 아래로 늘어진 가는 잔가지 여럿과 잎."""
    ntw = [10, 12, 9, 11][variant]
    ao = lambda p: 0.62 + 0.38 * smooth(-0.25, 0.2, p[2])
    top = np.array([0.0, 0.47, 0.0])
    tw_col = col((66, 52, 44))
    # 위의 가로 가지: 잔가지가 여기에서 늘어진다
    span = [0.3, 0.36, 0.26, 0.33][variant]
    # 가운데에서 양쪽으로 휘어 처지는 활 모양이고, 끝의 높이가 서로 다르다
    dl, dr = rng.uniform(0.05, 0.16), rng.uniform(0.05, 0.16)
    bow = lambda f: top + np.array([f * span, -(dl if f < 0 else dr) * abs(f) ** 1.7 - 0.012 * abs(math.sin(f * 7.0)), 0.0])
    fs = np.linspace(-1, 1, 11)
    for f0, f1 in zip(fs[:-1], fs[1:]):
        cv.segment(bow(f0), bow(f1), 0.0045 - 0.002 * max(abs(f0), abs(f1)), tw_col)

    def leaf_at(q, n_leaves, size=(0.035, 0.06)):
        for _ in range(n_leaves):
            hang = np.array([rng.uniform(-0.9, 0.9), rng.uniform(-1.0, -0.15), rng.uniform(-0.6, 0.6)])
            hang /= np.linalg.norm(hang)
            c = np.asarray(BIRCH_LEAF[rng.integers(len(BIRCH_LEAF))]) * rng.uniform(0.9, 1.08)
            at = q + rng.normal(0, 0.008, 3)
            birch_leaf(cv, rng, at, hang, rng.uniform(*size), tuple(c * (0.5 + 0.5 * ao(at))))

    for k in range(ntw):
        # 잔가지는 가로 가지의 위에서 고르게 떨어져 시작한다
        f = -1 + 2 * (k + rng.uniform(0.1, 0.9)) / ntw
        p = bow(f)
        a0 = math.radians(rng.uniform(-25, 25) + 15 * f)
        d = np.array([math.sin(a0) * 0.6, -1.0, rng.uniform(-0.3, 0.3)])
        d /= np.linalg.norm(d)
        L = rng.uniform(0.40, 0.92)
        nseg = 14
        pts = [p]
        for i in range(nseg):
            d = d + np.array([rng.normal(0, 0.08), -0.2, rng.normal(0, 0.08)])
            d /= np.linalg.norm(d)
            q = pts[-1] + d * (L / nseg)
            if abs(q[0]) > 0.45:
                d[0] = -d[0] * 0.5
                q = pts[-1] + d * (L / nseg)
            if q[1] < -0.455: # 칸의 아래 끝에서 자르지 않고 가지를 거기에서 끝낸다
                break
            pts.append(q)
        nseg = len(pts) - 1
        for i in range(nseg):
            cv.segment(pts[i], pts[i + 1], 0.0026 * (1 - i / nseg) + 0.0013, tw_col * ao(pts[i]))
        for i in range(1, nseg + 1):
            q = pts[i]
            leaf_at(q, int(rng.integers(2, 5)), (0.030, 0.050))
            if i % 2 == 0 and i < nseg:
                sd = np.array([rng.choice([-1, 1]) * rng.uniform(0.4, 1.0), -rng.uniform(0.2, 1.0), rng.uniform(-0.6, 0.6)])
                sd /= np.linalg.norm(sd)
                e = q + sd * rng.uniform(0.06, 0.16)
                e[0] = np.clip(e[0], -0.47, 0.47)
                e[1] = max(e[1], -0.47)
                cv.segment(q, e, 0.0016, tw_col * ao(q))
                for j in range(int(rng.integers(3, 7))):
                    leaf_at(q + (e - q) * rng.uniform(0.25, 1.0), 1, (0.026, 0.044))


def make_foliage(species, rng, out_dir, scale=1.0):
    S = 1024
    full_rgb = np.zeros((S, S, 3))
    full_a = np.zeros((S, S))
    full_n = np.zeros((S, S, 3))
    full_n[..., 2] = 1
    cells = FOLIAGE[species]
    for i, cell in enumerate(cells):
        u0, v0, u1, v1 = cell["uv"]
        x0, x1 = int(round(u0 * S)), int(round(u1 * S))
        y0, y1 = int(round((1 - v1) * S)), int(round((1 - v0) * S))
        w, h = int((x1 - x0) * scale), int((y1 - y0) * scale)
        cv = Canvas(w, h, cell["size"], cell.get("draw_at", cell["anchor"]), ss=3)
        if species == "pine":
            pine_clump(cv, rng, i)
        elif species == "spruce":
            spruce_frond(cv, rng, i)
        else:
            birch_twigs(cv, rng, i)
        rgb, a, n = cv.render()
        if scale != 1.0:
            rgb = zoom(rgb, (1 / scale, 1 / scale, 1), order=1)
            a = zoom(a, 1 / scale, order=1)
            n = zoom(n, (1 / scale, 1 / scale, 1), order=1)
        hh, ww = min(y1 - y0, a.shape[0]), min(x1 - x0, a.shape[1])
        full_rgb[y0:y0 + hh, x0:x0 + ww] = rgb[:hh, :ww]
        full_a[y0:y0 + hh, x0:x0 + ww] = a[:hh, :ww]
        full_n[y0:y0 + hh, x0:x0 + ww] = n[:hh, :ww]
    rgb, n = dilate(full_rgb, full_a, full_n)
    rgba = np.concatenate([rgb.round().clip(0, 255), (full_a * 255).round()[..., None]], -1).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(os.path.join(out_dir, f"{species}-leaves-color.png"), optimize=True)
    Image.fromarray(((n * 0.5 + 0.5) * 255).round().clip(0, 255).astype(np.uint8)).save(
        os.path.join(out_dir, f"{species}-leaves-normal.jpg"), quality=92)
    return {"coverage": float(full_a.mean())}


def make_all(out_dir, species=SPECIES, scale=1.0, seed=7):
    os.makedirs(out_dir, exist_ok=True)
    info = {}
    for k, sp in enumerate(species):
        rng = np.random.default_rng(seed + 101 * SPECIES.index(sp))
        info[sp] = {"bark": make_bark(sp, rng, out_dir, scale), "leaves": make_foliage(sp, rng, out_dir, scale)}
        print(sp, json.dumps(info[sp]))
    return info


if __name__ == "__main__":
    out = sys.argv[1]
    sp = SPECIES
    sc = 1.0
    args = sys.argv[2:]
    for i, a in enumerate(args):
        if a == "--scale":
            sc = float(args[i + 1])
        elif not a.startswith("--") and (i == 0 or args[i - 1] != "--scale"):
            sp = tuple(a.split(","))
    make_all(out, sp, sc)
