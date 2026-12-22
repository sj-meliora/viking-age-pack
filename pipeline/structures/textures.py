"""구조물에 쓰는 이음매 없는(타일) 텍스처를 numpy로 그린다.

쓰는 법:
    python3 pipeline/structures/textures.py <out_dir> [크기 배율]

만드는 그림 (모두 가로와 세로로 이음매 없이 이어진다):
- wood-color.jpg, wood-normal.png (1024 × 2048): 풍화한 판자의 면. 가로 2 m × 세로 4 m. 결은 세로로 난다.
  판자의 경계는 그리지 않는다. 판자는 메시로 하나씩 만들고, 판자마다 이 그림의 다른 곳을 쓴다.
- turf-color.jpg, turf-normal.jpg (1024 × 1024): 지붕의 뗏장. 가로 4 m × 세로 4 m. v는 비탈의 아래쪽이다.
- grass-color.png (1024 × 512, RGBA): 지붕에 세우는 풀 다발의 카드 네 가지. 알파로 잎의 모양을 낸다.
- stone-color.jpg, stone-normal.png (512 × 512): 이끼가 낀 회색 돌. 1 m × 1 m.
- floor-color.jpg, floor-normal.jpg (1024 × 1024): 실내의 다져진 흙바닥. 2 m × 2 m. 짚 부스러기와 재, 잔돌이 섞인다.
- ember-color.jpg, ember-emit.jpg (512 × 512): 화덕의 재와 숯. 빛나는 숯의 갈라진 틈은 따로 빛(emission) 그림에 둔다.

방법 (Claude가 정한 결정):
- 노이즈는 무작위 격자를 주기 경계로 3차 보간해서 키운 것을 옥타브마다 더한다. 그래서 그림의 끝과 끝이 이어진다.
- 색은 여기서 정하지 않는다. 회색조의 무늬(0~1)와 색의 기준값을 함께 받아서 칠한다. 기준값은 longhouse.py가
  참고 그림과 같은 빛에서 맞춘 값을 넘긴다.
- 노멀 맵은 높이 그림의 기울기에서 만든다(OpenGL 방식, glTF와 같다).
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import zoom, gaussian_filter


def tnoise(rng, H, W, cells, octaves=4, persistence=0.5):
    """이음매 없는 값 노이즈. cells=(세로 칸, 가로 칸)은 가장 큰 옥타브의 격자다. 평균 0, 표준편차 1쯤."""
    out = np.zeros((H, W))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        ch, cw = int(cells[0] * 2 ** o), int(cells[1] * 2 ** o)
        if ch > H or cw > W:
            break
        g = rng.standard_normal((ch, cw))
        up = zoom(g, (H / ch, W / cw), order=3, mode="grid-wrap", grid_mode=True)
        out += amp * up[:H, :W]
        tot += amp
        amp *= persistence
    out /= tot
    return (out - out.mean()) / (out.std() + 1e-9)


def normal_from_height(h, strength, wrap=True):
    """높이(0~1 m가 아니라 임의 단위)에서 노멀 맵(0~255)을 만든다. 이음매가 이어지게 주기 경계로 미분한다."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    nx, ny, nz = -dx * strength, dy * strength, np.ones_like(h)
    n = np.stack([nx, ny, nz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).round().clip(0, 255).astype(np.uint8)


def srgb_to_lin(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055) * 255.0


def mix(a, b, t):
    t = t[..., None]
    return a * (1 - t) + b * t


# ---------------------------------------------------------------- 판자

def wood(rng, C, H=2048, W=1024):
    """풍화한 판자. 가로 2 m, 세로 4 m. 결은 세로(v)로 난다."""
    v = np.linspace(0, 1, H, endpoint=False)[:, None]
    u = np.linspace(0, 1, W, endpoint=False)[None, :]
    # 결: 가로로 70번 되풀이하는 줄무늬를 낮은 노이즈로 굽힌다 (약 2.9 cm 간격)
    warp = tnoise(rng, H, W, (3, 6), 3) * 0.9 + tnoise(rng, H, W, (12, 24), 2) * 0.25
    phase = u * 70 + warp
    rings = 0.5 + 0.5 * np.sin(2 * np.pi * phase)
    rings = rings ** 3  # 가는 어두운 늦은재(晩材)의 줄
    fine = tnoise(rng, H, W, (8, 220), 3, 0.6)  # 세로로 늘인 잔결
    streak = tnoise(rng, H, W, (4, 40), 3)  # 판자 안의 넓은 결
    # 갈라짐: 잔결의 0 근처를 따라 가늘게, 짧은 토막으로만 남긴다
    crack_line = np.abs(tnoise(rng, H, W, (2, 160), 2, 0.4))
    crack_mask = (tnoise(rng, H, W, (10, 6), 2) > 1.1).astype(float)
    crack = np.clip(1 - crack_line / 0.05, 0, 1) * crack_mask
    # 넓은 얼룩: 비에 씻긴 밝은 회색과 덜 씻긴 갈색
    blot = tnoise(rng, H, W, (4, 3), 4)
    stain = np.clip((tnoise(rng, H, W, (6, 5), 4, 0.55) - 0.8) / 1.2, 0, 1)  # 어두운 얼룩
    lichen = np.clip((tnoise(rng, H, W, (60, 44), 2, 0.5) - 2.1) / 0.6, 0, 1)  # 옅은 이끼 점
    # 옹이: 몇 개를 타원으로 넣는다 (그림 끝을 넘으면 감싸서 이어지게)
    knot = np.zeros((H, W))
    yy, xx = np.mgrid[0:H, 0:W]
    for _ in range(int(C.get("knots", 7))):
        cy, cx = rng.uniform(0, H), rng.uniform(0, W)
        ry, rx = rng.uniform(14, 30), rng.uniform(9, 16)
        dy = (yy - cy + H / 2) % H - H / 2
        dx = (xx - cx + W / 2) % W - W / 2
        d = np.sqrt((dy / ry) ** 2 + (dx / rx) ** 2)
        knot = np.maximum(knot, np.clip(1.4 - d, 0, 1))
    # 색 (선형 공간에서 섞는다)
    base = srgb_to_lin(C["wood"])
    grey = srgb_to_lin(C["wood_grey"])
    brown = srgb_to_lin(C["wood_brown"])
    t_brown = np.clip(0.45 + 0.35 * blot + 0.2 * streak, 0, 1)
    col = mix(np.broadcast_to(grey, (H, W, 3)), np.broadcast_to(brown, (H, W, 3)), t_brown * 0.6)
    col = col * (base / ((grey + brown) * 0.5))[None, None, :]
    lum = 1.0 + 0.10 * fine + 0.10 * streak - 0.30 * rings - 0.35 * stain
    lum = lum - 0.55 * crack - 0.45 * knot
    col = col * np.clip(lum, 0.15, 1.6)[..., None]
    col = mix(col, np.broadcast_to(srgb_to_lin(C["lichen"]), (H, W, 3)), lichen * 0.35)
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    # 높이: 결의 골, 갈라짐, 옹이의 턱
    h = -0.5 * rings + 0.25 * fine - 2.0 * crack + 0.4 * knot + 0.15 * streak
    nrm = normal_from_height(gaussian_filter(h, 0.7, mode="wrap"), C.get("wood_bump", 2.2))
    return rgb, nrm


# ---------------------------------------------------------------- 뗏장

def turf(rng, C, N=1024):
    """지붕의 뗏장. 4 m × 4 m (256 px/m). 비탈 아래로 빗질한 듯 누운 긴 풀이 덩이를 이룬다. v가 늘수록 비탈의 아래쪽이다.

    풀잎은 뿌리가 어둡고 끝이 밝다. 비탈 위쪽에 뿌리를 둔 잎이 아래쪽 잎의 뿌리를 덮도록, 아래쪽 잎부터 그린다.
    덩이 사이의 골에는 잎이 적어서 어두운 흙과 짙은 풀이 보인다."""
    soil = srgb_to_lin(C["soil"])
    deep = srgb_to_lin(C["blades"][0]) * 0.45
    big = tnoise(rng, N, N, (4, 4), 4)
    tus = tnoise(rng, N, N, (16, 12), 3, 0.45)  # 덩이
    patch = tnoise(rng, N, N, (8, 8), 3)
    # 바탕은 짙은 풀이고, 덩이 사이의 가장 깊은 골에만 흙이 조금 보인다
    t_soil = np.clip(-tus - 0.9, 0, 1) * 0.6
    base = mix(np.broadcast_to(deep, (N, N, 3)), np.broadcast_to(soil, (N, N, 3)), t_soil)
    img = Image.fromarray(lin_to_srgb(base).round().astype(np.uint8))
    hgt = Image.new("L", (N, N), 0)
    d, dh = ImageDraw.Draw(img), ImageDraw.Draw(hgt)
    pal = [np.array(c, float) for c in C["blades"]]  # sRGB
    wts = np.array(C["blade_weights"], float)
    wts /= wts.sum()
    n = int(C.get("blades_n", 72000) * (N / 1024) ** 2)
    # 덩이가 높은 곳에 잎을 더 많이 둔다 (거부 표본)
    xs, ys = [], []
    while len(xs) < n:
        x, y = rng.uniform(0, N, n), rng.uniform(0, N, n)
        keep = rng.random(n) < 0.35 + 0.65 / (1 + np.exp(-2.2 * tus[y.astype(int) % N, x.astype(int) % N]))
        xs.extend(x[keep])
        ys.extend(y[keep])
    xs, ys = np.array(xs[:n]), np.array(ys[:n])
    order = np.argsort(-ys)  # 아래쪽(큰 v)부터 그린다
    kinds = rng.choice(len(pal), n, p=wts)
    lens = rng.uniform(16, 50, n)
    angs = rng.normal(np.pi / 2, 0.38, n)
    shade = rng.uniform(0.8, 1.12, n)
    late = []
    for i in order:
        x, y = xs[i], ys[i]
        k = kinds[i]
        p = patch[int(y) % N, int(x) % N] + 0.6 * big[int(y) % N, int(x) % N]
        if p > 0.8 and rng.random() < 0.55:
            k = len(pal) - 1  # 마른 풀이 모인 곳
        elif p < -0.9 and rng.random() < 0.5:
            k = 0  # 짙은 풀이 모인 곳
        c = pal[k] * shade[i]
        ln = lens[i] * (0.75 + 0.35 * (tus[int(y) % N, int(x) % N] > 0))
        # 잎은 조금 휘며 내려간다
        bend = rng.normal(0, 0.25)
        pts = []
        for t in (0.0, 0.4, 0.75, 1.0):
            a = angs[i] + bend * t
            pts.append((x + np.cos(a) * ln * t, y + np.sin(a) * ln * t))
        segs = [(pts[0], pts[1], 0.55, 2, 70), (pts[1], pts[2], 0.85, 1, 140), (pts[2], pts[3], 1.12, 1, 210)]
        wrap_x = (0, -N, N) if (x < 60 or x > N - 60) else (0,)
        wrap_y = (0, -N, N) if (y < 60 or y > N - 60) else (0,)
        for p0, p1, k_c, wd, hv in segs:
            cc = tuple(int(v) for v in np.clip(c * k_c, 0, 255))
            for ox in wrap_x:
                for oy in wrap_y:
                    seg = [(p0[0] + ox, p0[1] + oy), (p1[0] + ox, p1[1] + oy)]
                    if oy < 0:
                        # 그림의 아래 끝을 넘어 위 끝으로 이어지는 잎은 맨 나중에 그린다. 차례대로 그리면 위 끝에 뿌리를 둔 잎이
                        # 이 잎을 덮어서, 이음매마다 어두운 뿌리가 한 줄로 드러났다 (지붕을 가로지르는 검은 줄)
                        late.append((seg, cc, hv, wd))
                        continue
                    d.line(seg, fill=cc, width=wd)
                    dh.line(seg, fill=hv, width=wd)
    for seg, cc, hv, wd in late:
        d.line(seg, fill=cc, width=wd)
        dh.line(seg, fill=hv, width=wd)
    # 작은 꽃: 흰 꽃과 노란 꽃을 드문드문
    nf = int(C.get("flowers_n", 380) * (N / 1024) ** 2)
    for i in range(nf):
        x, y = rng.uniform(0, N), rng.uniform(0, N)
        c = tuple(C["flower_white"]) if rng.random() < 0.6 else tuple(C["flower_yellow"])
        r = rng.uniform(0.8, 1.6)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
        dh.ellipse([x - r, y - r, x + r, y + r], fill=255)
    rgb = np.asarray(img).astype(float)
    rgb *= (1 + 0.07 * big)[..., None]
    rgb = rgb.round().clip(0, 255).astype(np.uint8)
    h = np.asarray(hgt).astype(float) / 255.0
    nrm = normal_from_height(gaussian_filter(h, 0.7, mode="wrap"), C.get("turf_bump", 2.5))
    return rgb, nrm


# ---------------------------------------------------------------- 풀 다발의 카드

def grass_cards(rng, C, H=512, W=1024, variants=4):
    """풀 다발 네 가지. 각 다발은 폭 256 px, 높이 512 px이고, 아래 끝이 뿌리다. 알파로 잎을 오린다."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pal = [np.array(c, float) for c in C["blades"]]
    wts = np.array(C["blade_weights"], float)
    wts /= wts.sum()
    S = 4  # 크게 그려서 줄인다 (잎의 가장자리가 매끈해진다)
    for vi in range(variants):
        tile = Image.new("RGBA", (256 * S, H * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        nb = int(C.get("card_blades", 90))
        dry_bias = vi / max(variants - 1, 1)  # 오른쪽 다발일수록 마른 풀이 많다
        for _ in range(nb):
            x0 = np.clip(rng.normal(128, 30), 60, 196) * S
            hgt = rng.uniform(0.35, 0.98) * H * S
            # 잎 끝이 다발의 칸(폭 256 px)을 넘지 않게 기울기를 줄인다
            lean = float(np.clip(rng.normal(0, 0.3), (8 * S - x0) / hgt, (248 * S - x0) / hgt))
            k = rng.choice(len(pal), p=wts)
            if rng.random() < 0.35 * dry_bias:
                k = len(pal) - 1
            c = np.clip(pal[k] * rng.uniform(0.8, 1.15), 0, 255)
            wb = rng.uniform(3.5, 6.5) * S
            pts_l, pts_r = [], []
            segs = 8
            for s in range(segs + 1):
                t = s / segs
                x = x0 + lean * hgt * t * t
                y = H * S - hgt * t
                w = wb * (1 - t) ** 0.8
                pts_l.append((x - w / 2, y))
                pts_r.append((x + w / 2, y))
            poly = pts_l + pts_r[::-1]
            shade = 0.75 + 0.25 * rng.random()
            d.polygon(poly, fill=(int(c[0] * shade), int(c[1] * shade), int(c[2] * shade), 255))
        tile = tile.resize((256, H), Image.LANCZOS)
        ta = np.asarray(tile).astype(float)
        grad = np.linspace(1.12, 0.62, H)[:, None, None]  # 위(잎 끝)가 밝다
        ta[..., :3] = np.clip(ta[..., :3] * grad, 0, 255)
        img.alpha_composite(Image.fromarray(ta.round().astype(np.uint8)), (vi * 256, 0))
    a = np.asarray(img).copy()
    # 알파를 자를 자리의 색이 검게 번지지 않도록, 빈 곳의 색을 가까운 잎의 색으로 채운다
    rgb = a[..., :3].astype(float)
    al = a[..., 3:].astype(float) / 255.0
    blur_rgb = gaussian_filter(rgb * al, (6, 6, 0))
    blur_a = gaussian_filter(al, (6, 6, 0)) + 1e-6
    fill = blur_rgb / blur_a
    rgb = np.where(al > 0.02, rgb / np.maximum(al, 1e-3) * np.minimum(al * 50, 1), fill)
    a[..., :3] = rgb.round().clip(0, 255).astype(np.uint8)
    return a


# ---------------------------------------------------------------- 돌

def stone(rng, C, N=512):
    big = tnoise(rng, N, N, (3, 3), 5, 0.55)
    fine = tnoise(rng, N, N, (32, 32), 3, 0.5)
    lichen = np.clip((tnoise(rng, N, N, (6, 6), 4, 0.55) - 0.7) / 0.8, 0, 1)
    dark = np.clip((tnoise(rng, N, N, (5, 5), 4) - 0.6) / 1.0, 0, 1)
    col = np.broadcast_to(srgb_to_lin(C["stone"]), (N, N, 3)) * (1 + 0.12 * big + 0.08 * fine - 0.35 * dark)[..., None]
    col = mix(col, np.broadcast_to(srgb_to_lin(C["stone_lichen"]), (N, N, 3)), lichen * 0.6)
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(big * 0.6 + fine * 0.4, 1.0, mode="wrap"), 2.0)
    return rgb, nrm


def floor(rng, C, N=1024):
    """실내의 다져진 흙바닥. 2 m × 2 m (512 px/m). 짚 부스러기, 재가 흩어진 얼룩, 박힌 잔돌."""
    big = tnoise(rng, N, N, (3, 3), 5, 0.55)
    mid = tnoise(rng, N, N, (14, 14), 3, 0.5)
    fine = tnoise(rng, N, N, (96, 96), 2, 0.5)
    base = np.broadcast_to(srgb_to_lin(C["floor"]), (N, N, 3))
    col = base * (1 + 0.16 * big + 0.08 * mid + 0.06 * fine)[..., None]
    # 재가 흩어진 잿빛 얼룩
    ash = np.clip((tnoise(rng, N, N, (5, 5), 4, 0.6) - 0.5) / 1.2, 0, 1)
    col = mix(col, np.broadcast_to(srgb_to_lin(C["floor_ash"]), (N, N, 3)), ash * 0.35)
    h = big * 0.3 + mid * 0.5 + fine * 0.35
    # 짚 부스러기: 짧고 가는 선, 아무 방향
    img = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(img)
    for _ in range(int(N * N / 900)):
        x, y = rng.uniform(0, N, 2)
        a = rng.uniform(0, np.pi)
        ln = rng.uniform(6, 26)
        dx, dy = np.cos(a) * ln, np.sin(a) * ln
        v = int(rng.uniform(90, 255))
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                d.line([(x + ox, y + oy), (x + dx + ox, y + dy + oy)], fill=v, width=int(rng.integers(1, 3)))
    straw = np.asarray(img, float) / 255.0
    straw *= np.clip(0.5 + 0.5 * tnoise(rng, N, N, (6, 6), 3), 0, 1)
    col = mix(col, np.broadcast_to(srgb_to_lin(C["floor_straw"]), (N, N, 3)), straw * 0.7)
    # 박힌 잔돌
    img = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(img)
    for _ in range(int(N * N / 6000)):
        x, y = rng.uniform(0, N, 2)
        r = rng.uniform(1.5, 5.5)
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                d.ellipse([x - r + ox, y - r * 0.8 + oy, x + r + ox, y + r * 0.8 + oy], fill=int(rng.uniform(120, 255)))
    peb = gaussian_filter(np.asarray(img, float) / 255.0, 0.8, mode="wrap")
    col = mix(col, np.broadcast_to(srgb_to_lin(C["stone"]), (N, N, 3)) * 0.9, np.clip(peb * 1.4, 0, 1) * 0.8)
    h = h + straw * 0.8 + peb * 1.5
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(h, 0.7, mode="wrap"), 1.6)
    return rgb, nrm


def ember(rng, C, N=512):
    """화덕의 재와 숯. 1 m × 1 m. 숯 덩이의 갈라진 틈이 빛난다. 빛은 따로 그린다(emission)."""
    cells = tnoise(rng, N, N, (10, 10), 3, 0.45)
    big = tnoise(rng, N, N, (3, 3), 4, 0.55)
    coal = np.clip((tnoise(rng, N, N, (6, 6), 4, 0.6) + 0.2) / 1.2, 0, 1)  # 숯이 있는 곳 (0이면 재)
    ash = np.broadcast_to(srgb_to_lin(C["ember_ash"]), (N, N, 3)) * (1 + 0.2 * big)[..., None]
    char = np.broadcast_to(srgb_to_lin(C["ember_char"]), (N, N, 3)) * (1 + 0.3 * cells)[..., None]
    col = mix(ash, char, coal)
    # 갈라진 틈: 노이즈의 0 근처를 가는 선으로
    crack = np.clip(1 - np.abs(tnoise(rng, N, N, (8, 8), 3, 0.5)) / 0.18, 0, 1) ** 2
    glow = crack * coal * np.clip(0.4 + 0.6 * tnoise(rng, N, N, (4, 4), 3), 0, 1)
    glow = gaussian_filter(glow, 1.2, mode="wrap")
    glow = np.clip(glow / (glow.max() + 1e-9) * 1.3, 0, 1)
    hot = np.broadcast_to(srgb_to_lin(C["ember_glow"]), (N, N, 3))
    col = mix(col, hot * 0.6, glow * 0.6)
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    emit = lin_to_srgb(hot * glow[..., None]).round().clip(0, 255).astype(np.uint8)
    return rgb, emit


DEFAULT = {
    "seed": 7,
    # sRGB. 참고 그림의 롱하우스와 같은 흐린 빛(render.py)에서 구운 그림의 벽과 지붕의 중앙값을
    # 참고 그림의 값에 맞춘 것이다(compare.py). Claude가 정한 결정이다.
    "wood": [112, 99, 82],
    "wood_grey": [120, 111, 98],
    "wood_brown": [114, 91, 68],
    "lichen": [128, 132, 104],
    "soil": [52, 42, 32],
    "blades": [[78, 88, 38], [112, 116, 54], [140, 128, 66], [166, 146, 86]],
    "blade_weights": [0.25, 0.35, 0.25, 0.15],
    "flower_white": [214, 210, 196],
    "flower_yellow": [206, 180, 72],
    "stone": [94, 92, 86],
    "stone_lichen": [118, 120, 96],
    "floor": [74, 62, 48],
    "floor_ash": [86, 82, 76],
    "floor_straw": [150, 128, 82],
    "ember_ash": [70, 66, 61],
    "ember_char": [30, 27, 25],
    "ember_glow": [255, 120, 40],
}


def make_all(out, C=None, scale=1.0):
    C = dict(DEFAULT, **(C or {}))
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(C["seed"])
    s = scale
    w_rgb, w_n = wood(rng, C, int(2048 * s), int(1024 * s))
    Image.fromarray(w_rgb).save(f"{out}/wood-color.jpg", quality=90)
    Image.fromarray(w_n).save(f"{out}/wood-normal.png")
    t_rgb, t_n = turf(rng, C, int(1024 * s))
    Image.fromarray(t_rgb).save(f"{out}/turf-color.jpg", quality=90)
    # 풀잎의 노멀은 잡음과 같아서 PNG로는 거의 줄지 않는다. JPEG로 둔다.
    Image.fromarray(t_n).save(f"{out}/turf-normal.jpg", quality=92)
    g = grass_cards(rng, C, int(512 * s), int(1024 * s))
    Image.fromarray(g).save(f"{out}/grass-color.png")
    s_rgb, s_n = stone(rng, C, int(512 * s))
    Image.fromarray(s_rgb).save(f"{out}/stone-color.jpg", quality=90)
    Image.fromarray(s_n).save(f"{out}/stone-normal.png")
    f_rgb, f_n = floor(rng, C, int(1024 * s))
    Image.fromarray(f_rgb).save(f"{out}/floor-color.jpg", quality=90)
    Image.fromarray(f_n).save(f"{out}/floor-normal.jpg", quality=92)
    e_rgb, e_em = ember(rng, C, int(512 * s))
    Image.fromarray(e_rgb).save(f"{out}/ember-color.jpg", quality=90)
    Image.fromarray(e_em).save(f"{out}/ember-emit.jpg", quality=90)
    return C


if __name__ == "__main__":
    out = sys.argv[1]
    sc = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    cfg = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    make_all(out, cfg, sc)
    print("done", out)
