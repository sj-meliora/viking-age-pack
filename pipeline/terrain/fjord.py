"""피요르드 농장의 땅: 높이 함수와 걸을 수 있는 범위.

사용자가 판정한 배치 초안(game/design/farm_map.py)의 땅을 그대로 옮기고, 게임에 넣으려고 고친 곳만 다르다.
이제부터는 이 파일이 땅의 기준이다. 초안의 지도는 판정을 받은 때의 기록으로 둔다.

좌표: 지도는 x = 동쪽, y = 북쪽(m)이고, 물의 높이가 0이다. 게임에서는 x는 같고 z = -y다.
"""
import math

import numpy as np
from scipy import ndimage
from scipy.interpolate import PchipInterpolator


def ss(a, b, v):
    t = np.clip((np.asarray(v, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smooth_noise(seed, xs, ys, wl, amp):
    """좌표의 함수인 부드러운 노이즈: 방향이 다른 사인파 여섯 개의 합."""
    rng = np.random.default_rng(seed)
    z = np.zeros(np.broadcast(xs, ys).shape, dtype=float)
    for _ in range(6):
        a = rng.uniform(0, math.pi)
        k = 2 * math.pi / (wl * rng.uniform(0.7, 1.3))
        z = z + np.sin(k * (xs * math.cos(a) + ys * math.sin(a)) + rng.uniform(0, 6.3))
    return z / math.sqrt(3) * amp


# ---------------------------------------------------------------- 농장 둘레 (초안과 같다)

def shore(x):
    """물가의 y: 얕은 만. 서쪽에는 바위 곶이 물로 내밀고, 동쪽에는 개울의 삼각주가 있다."""
    return (-31.0 + 2.5 * (x / 50.0) ** 2
            - 13.0 * np.exp(-((x + 64.0) / 11.0) ** 2)
            - 4.0 * np.exp(-((x - 60.0) / 7.0) ** 2))


def stream_x(y):
    """동쪽 개울의 가운뎃줄 x."""
    return 57.0 + 2.5 * np.sin(y / 13.0) + 0.04 * (y + 30)


HOUSE = dict(x=0.0, y=14.0, yaw=0.0)
KNOLL = (-64.0, -33.0)
# 물가에서 북쪽으로 잰 거리 d에 따른 높이: 해변, 낮은 둔덕, 아래 단, 위 단, 방목지, 숲 비탈.
# 위 단으로 오르는 곳(d 54~62)을 초안(2.8, 3.5 m)보다 낮춘다. 집터의 북쪽 가장자리와 겹쳐 7도를 넘었다.
PROFILE_D = [-60, -25, -10, -3, 0, 10, 26, 40, 54, 62, 80, 88, 98, 115, 160, 250, 400, 700]
PROFILE_H = [-30, -9, -2.2, -0.5, 0, 0.5, 1.7, 2.4, 2.75, 3.2, 5.0, 8.5, 17, 40, 105, 230, 480, 900]
PROFILE = PchipInterpolator(PROFILE_D, PROFILE_H, extrapolate=True)
WALK_D = 78.0  # 이보다 위는 숲 비탈 (가파름)
HOUSE_H = float(PROFILE(HOUSE["y"] - shore(np.array(HOUSE["x"]))))  # 집터의 높이


def heights(xs, ys, with_noise=True):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    d = ys - shore(xs)
    h = PROFILE(np.clip(d, -60, 700))
    # 동쪽 개울이 만든 부채꼴 땅: 조금 낮고 평평하다
    fan = ss(24, 50, xs) * (1 - ss(40, 75, d)) * ss(2, 14, d)
    h = h - 0.7 * fan
    # 서쪽: 바위 곶의 언덕과 그 북쪽의 바위 등성이 (벼랑)
    ang = np.arctan2(ys - KNOLL[1], xs - KNOLL[0])
    r = np.hypot(xs - KNOLL[0], ys - KNOLL[1]) * (1 + 0.12 * np.sin(3 * ang + 1.0) + 0.07 * np.sin(7 * ang))
    knoll = np.where((r < 13.0) & (d > -14), 1 - np.clip(r / 13.0, 0, 1) ** 2.5, 0.0)
    ridge = ss(-53.5, -62.0, xs) * ss(-26, -6, ys)
    h = h + 11.0 * knoll + 15.0 * ridge
    # 바위의 굴곡: 매끈한 언덕이 아니라 턱과 골이 진 바위가 되도록, 곶과 등성이에만 잔 굴곡(파장 7 m와 3 m)과
    # 1.8 m 간격의 턱을 더한다. 걸을 수 있는 범위 밖이다. (Claude가 정한 결정)
    rock = np.clip(knoll * 2.0, 0, 1) + ridge
    if with_noise:
        bump = smooth_noise(17, xs, ys, 7, 1.3) + smooth_noise(19, xs, ys, 3, 0.45)
        step = 1.8
        hr = h + bump
        q = hr / step
        terr = (np.floor(q) + ss(0.55, 1.0, q - np.floor(q))) * step
        h = h + rock * (bump + 0.6 * (terr - hr))
    # 개울 골짜기: 개울 바닥은 물보다 높고, 위로 갈수록 골이 깊다
    dx = np.abs(xs - stream_x(ys))
    dd = np.maximum(d, 0)
    bed = 0.15 + 0.03 * dd + 0.12 * np.maximum(dd - 60, 0)
    k = ss(1.5, 7.5, dx)
    h = np.where((d > -1) & (h > bed), bed + (h - bed) * k, h)
    # 개울 동쪽: 다시 오르는 비탈 (이웃의 땅)
    h = h + 4.0 * ss(64, 80, xs) * ss(0, 30, d)
    if with_noise:
        # 잔물결: 초안(0.18 m, 파장 45 m)보다 낮춘다. 초안대로면 비탈이 최대 5도까지 더해져서, 발을 땅에 맞추는 처리가
        # 없는 주인공에게 가파르다. 집 둘레(마당)는 더 평평하다. (Claude가 정한 결정)
        n = smooth_noise(3, xs, ys, 50, 0.11) + smooth_noise(5, xs, ys, 14, 0.035)
        near_house = 1 - ss(14.0, 30.0, np.hypot(xs - HOUSE["x"], ys - HOUSE["y"]))
        h = h + n * ss(2, 10, d) * ss(1.0, 8.0, dx) * (1 - 0.6 * near_house)
    h = np.where(d > 0.5, np.maximum(h, 0.1 + 0.02 * d), h)
    # 집터: 고르게 다진 단 (집 가운데의 높이로). 초안은 4 m 안에서 둘레의 땅과 이어서 앞마당이 15도까지 꺾였다.
    # 8 m에 걸쳐 잇는다. (Claude가 정한 결정)
    hx, hy = xs - HOUSE["x"], ys - HOUSE["y"]
    pad = (1 - ss(9.5, 17.0, np.abs(hx))) * (1 - ss(4.5, 12.5, np.abs(hy)))
    h = h * (1 - pad) + HOUSE_H * pad
    return h, d


# ---------------------------------------------------------------- 피요르드 전체 (초안과 같다)

def y_north(x):
    w = ss(80, 220, np.abs(x))
    far = -40 + 55 * np.sin((x + 100) / 380) + 30 * np.sin(x / 150 + 2) * ss(200, 400, np.abs(x))
    return shore(np.clip(x, -90, 90)) * (1 - w) + far * w


def y_south(x):
    return -560 + 60 * np.sin((x - 300) / 450) + 25 * np.sin(x / 170)


WATERFALL_X = 230.0


def heights_far(xs, ys):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    dN = ys - y_north(xs)
    dS = y_south(xs) - ys
    near, _ = heights(np.clip(xs, -200, 200), ys, False)
    wf = (1 - ss(100, 200, np.abs(xs))) * (1 - ss(110, 200, dN))
    # 뒷산: 초안은 520 m 안에서 665 m를 올라 가운데가 67도였다. 숲이 덮이도록 760 m에 걸쳐 오르게 한다
    # (가운데 53도). (Claude가 정한 결정)
    hN = 25 * ss(0, 30, dN) + 640 * ss(0, 760, dN) ** 1.2 + 380 * ss(600, 1200, dN)
    hN = near * wf + hN * (1 - wf)
    # 개울이 내려오는 옆 골짜기 (북동쪽)
    vx = 57 + 0.5 * np.maximum(ys - 40, 0)
    vw = 22 + 0.22 * np.maximum(ys, 0)
    hN = hN - 320 * np.exp(-((xs - vx) / vw) ** 2) * ss(90, 420, dN)
    # 건너편 벽: 처음 300 m에서 350 m쯤 오르고(평균 49도, 가운데 58도), 그 위로 1,000 m 남짓까지 오른다. 초안은 300 m에서
    # 640 m(평균 65도)를 올라서 벽 전체가 벼랑이 되었다. 참고 그림의 벽처럼 아래쪽에 숲이 덮이도록 낮췄다. (Claude가 정한 결정)
    hS = 640 * ss(-5, 600, dS) ** 0.9 + 400 * ss(450, 1000, dS)
    h = np.where(dN >= 0, hN, np.where(dS >= 0, hS, -np.minimum(-dN, -dS) * 0.6 - 2))
    ridge = smooth_noise(11, xs, ys, 420, 80) + smooth_noise(13, xs, ys, 160, 14)
    h = h + np.where(h > 40, ridge * ss(40, 200, h), 0)
    h = h + erosion(xs, ys, h)
    return h


def erosion(xs, ys, h):
    """벽에 새긴 침식 지형: 비탈을 따라 내려오는 골짜기와 그 사이의 바위 갈비뼈, 잔 굴곡.
    피요르드의 벽은 동서로 뻗어서 비탈이 남북을 향하므로, 골은 x를 따라 되풀이되고 y를 따라 구불구불 내려온다.
    처음에는 낮은 사인파만 겹쳐서 벽이 찰흙 덩어리처럼 매끈했다. (Claude가 정한 결정)"""
    wall = ss(50, 380, h) * (1 - 0.5 * ss(850, 1150, h))
    warp = smooth_noise(21, xs, ys * 0.35, 260, 45)
    u = xs + warp
    g1 = np.abs(np.sin(u * math.pi / 165.0)) ** 0.55
    g2 = np.abs(np.sin((u + smooth_noise(23, xs, ys, 120, 18)) * math.pi / 62.0)) ** 0.7
    gul = 26.0 * (g1 - 0.75) + 9.0 * (g2 - 0.7)
    rough = smooth_noise(25, xs, ys, 70, 7.0) + smooth_noise(27, xs, ys, 28, 2.5)
    return (gul + rough) * wall


# ---------------------------------------------------------------- 게임의 땅

# 가까운 땅의 격자(지도의 좌표, m): 걸을 수 있는 범위와 그 둘레의 비탈을 1 m 간격으로 덮는다.
# 둘레의 점은 528개(24의 배수)다. 먼 땅의 고리가 이 점에서 시작하고, 12조각으로 나누고, 반으로 두 번 줄일 수 있다.
NEAR = dict(x0=-72.0, x1=72.0, y0=-50.0, y1=70.0, step=1.0)


def ground(xs, ys):
    """게임의 땅의 높이: 농장 둘레는 잔물결이 있는 가까운 땅, 그 밖은 피요르드 전체. 가까운 격자의 가장자리에서
    피요르드 전체의 높이로 이어진다. (두 함수는 농장 둘레의 뭍에서 거의 같고, 다른 곳은 물속과 잔물결뿐이다.)"""
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    hn, _ = heights(xs, ys, True)
    hf = heights_far(xs, ys)
    wn = (1 - ss(57, 71, np.abs(xs))) * (1 - ss(-41, -49, ys)) * (1 - ss(59, 69, ys))
    return hn * wn + hf * (1 - wn)


def walk_mask(gs=0.25, max_slope=6.5):
    """걸을 수 있는 땅(지도의 격자). 초안의 범위에서, 바닥의 비탈이 max_slope도를 넘는 곳을 더 뺀다.
    주인공은 발을 땅에 맞추는 처리가 없어서 비탈이 완만해야 한다. (Claude가 정한 결정)
    선착장은 아직 없으므로(#21) 넣지 않는다."""
    xs = np.arange(-80.0, 80.0 + gs / 2, gs)
    ys = np.arange(-58.0, 72.0 + gs / 2, gs)
    GX, GY = np.meshgrid(xs, ys)
    gh = ground(GX, GY)
    _, gd = heights(GX, GY, False)
    gy_, gx_ = np.gradient(gh, gs)
    slope = np.degrees(np.arctan(np.hypot(gx_, gy_)))
    mask = ((gd >= 0.6) & (GX <= stream_x(GY) - 8.0) & (gd <= WALK_D) & (GX >= -52.0)
            & ~(np.hypot(GX - KNOLL[0], GY - KNOLL[1]) < 15.0))
    mask &= slope < max_slope
    mask = ndimage.binary_opening(mask, iterations=max(1, int(round(1.0 / gs))))
    lab, n = ndimage.label(mask)
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    mask = lab == (1 + int(np.argmax(sizes)))
    mask = ndimage.binary_fill_holes(mask)
    return xs, ys, mask, gh, gd, slope
