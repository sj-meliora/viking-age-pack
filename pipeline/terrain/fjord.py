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


def shore_wiggle(xs, d):
    """물가의 잔굽이: 물결이 자갈을 쓸어 모은 작은 만과 부리. 물가에서 12 m 안의 높이를 이만큼(m) 앞뒤로 민다. 물가의 줄이 자로 그은 것처럼
    곧아서 인공 호수의 가장자리처럼 보였다 (#29, #31, Claude가 정한 결정). shore(x)는 물건의 자리를 정하는 데에도 쓰므로 바꾸지 않는다."""
    ph = [0.7, 2.9, 5.1, 1.3, 4.2, 0.2]
    wl = [31.0, 17.3, 11.2, 7.1, 4.7, 3.3]
    am = [0.75, 0.70, 0.65, 0.45, 0.28, 0.16]
    s = sum(a * np.sin(2 * np.pi * xs / w + p + 0.9 * np.sin(xs / (w * 1.7) + p)) for a, w, p in zip(am, wl, ph))
    return s * ss(-12, -2, d) * (1 - ss(3, 12, d))


def shore_smooth(x):
    """물가의 큰 굽이만 (곶과 삼각주를 뺀 물가). 숲 비탈과 벽은 이 줄에서 잰다."""
    return -31.0 + 2.5 * (x / 50.0) ** 2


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


def west_ridge(xs, ys):
    """마당의 서쪽을 막는 바위 비탈: (높이에 더할 값, 바위가 드러나는 정도 0~1).

    처음에는 x = -53.5~-62에서 15 m를 오르는 턱이 남북으로 90 m 곧게 이어졌다. 밑선도 윗선도 기울기도 같아서, 마당에서 보면
    평평한 둑이나 무대의 막처럼 보였다. 빙하가 지나간 바위 비탈은 밑선이 들고 나고, 벼랑과 누운 비탈이 번갈아 나오며, 턱마다
    흙이 쌓여 풀과 나무가 자란다. 그래서 밑선, 기울기, 높이를 남북으로 바꾸고, 흙이 쌓인 골 둘과 4 m 간격의 턱을 넣는다.
    걸을 수 있는 땅(x -52보다 동쪽)은 건드리지 않는다. (#30, Claude가 정한 결정)"""
    xs, ys = np.broadcast_arrays(np.asarray(xs, float), np.asarray(ys, float))
    y0 = ys
    # 벼랑과 골의 경계를 남북 자리로만 정하면 옆구리가 자로 그은 듯 동서로 곧다. 안쪽으로 갈수록 굽이지게 한다
    ys = ys + (smooth_noise(47, xs, ys, 12, 3.4) + smooth_noise(48, xs, ys, 5, 1.0)) * ss(-55, -62, xs)
    wave = 0.45 * np.sin(ys / 7.9 + 0.2) + 0.25 * np.sin(ys / 4.3 + 2.1) + 0.3 * np.sin(ys / 13.0 + 4.0)
    gully = 0.9 * np.exp(-((ys - 5.0) / 4.5) ** 2) + np.exp(-((ys - 40.0) / 6.5) ** 2)
    foot = -56.0 + 1.8 * wave - 5.0 * gully
    warp = smooth_noise(41, xs, y0, 26, 1.7) + smooth_noise(43, xs, y0, 9, 0.7)
    u = np.minimum(foot - xs - warp, -53.0 - xs)
    crag = np.clip(0.6 + 0.6 * wave - 0.9 * gully, 0, 1)  # 1이면 벼랑, 0이면 누운 비탈
    # 골은 폭 14 m 안에서 차오른다. 25 m일 때는 가까운 격자 밖(x -72 너머)까지 깊은 골이 이어져, 매끈한 둥근 벽이 보였다
    width = 25.0 - 16.0 * crag - 11.0 * np.clip(gully, 0, 1) * (1 - crag)
    top = 9.5 + 2.5 * crag + 1.0 * np.sin(ys / 9.1 + 1.0)
    # 벼랑은 밑에서 곧게 서고 위에서 둥글게 눕는다 (빙하가 닦은 어깨)
    t = np.clip(u / width, 0, 1)
    rise = top * (ss(0, 1, t) * (1 - crag) + (1 - (1 - t) ** 2.4) * ss(0, 0.12, t) * crag) + (15.0 - top) * ss(14, 60, u)
    # 턱: 3.2 m 간격. 자리마다 높이가 어긋나고(phase), 벼랑에서 뚜렷하다
    phase = 0.5 * smooth_noise(45, xs, ys, 19, 0.7)
    q = rise / 3.2 + phase
    terr = (np.floor(q) + ss(0.45, 0.9, q - np.floor(q)) - phase) * 3.2
    k = (0.3 + 0.6 * crag) * ss(0.5, 3.0, rise) * (1 - 0.9 * ss(width, width + 14, u))  # 윗면은 턱 없이 눕는다
    rise = np.maximum(rise + k * (terr - rise), 0)
    ends = ss(-27, -15, y0 + 0.8 * warp) * (1 - ss(50, 95, y0))
    return rise * ends, crag * ss(0.3, 2.5, rise) * ends


HOUSE_H = float(PROFILE(HOUSE["y"] - shore(np.array(HOUSE["x"]))))  # 집터의 높이


def heights(xs, ys, with_noise=True):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    d = ys - shore(xs)
    # 숲 비탈(물가에서 70 m 너머)은 곶과 삼각주를 뺀 물가에서 잰다. 물가에서 잰 거리를 그대로 쓰면 곶(물가가 13 m
    # 내민 곳)이 숲 비탈과 벽 전체에 곧은 등성이로 밀려 올라가서, 집의 서쪽에 산꼭대기까지 곧은 줄이 생겼다.
    ds = ys - shore_smooth(xs)
    dw = d + shore_wiggle(xs, d)
    h = PROFILE(np.clip(dw + (ds - d) * ss(70, 110, d), -60, 700))
    # 동쪽 개울이 만든 부채꼴 땅: 조금 낮고 평평하다
    fan = ss(24, 50, xs) * (1 - ss(40, 75, d)) * ss(2, 14, d)
    h = h - 0.7 * fan
    # 서쪽: 바위 곶의 언덕과 그 북쪽의 바위 등성이 (벼랑)
    ang = np.arctan2(ys - KNOLL[1], xs - KNOLL[0])
    r = np.hypot(xs - KNOLL[0], ys - KNOLL[1]) * (1 + 0.12 * np.sin(3 * ang + 1.0) + 0.07 * np.sin(7 * ang))
    knoll = np.where((r < 13.0) & (d > -14), 1 - np.clip(r / 13.0, 0, 1) ** 2.5, 0.0)
    # 등성이는 마당의 서쪽 끝(걸을 수 있는 땅의 경계)에만 두고, 숲 비탈에서는 비탈에 묻힌다. (처음에는 숲 비탈까지 15 m 높은
    # 곧은 턱으로 이어져서, 집의 서쪽에 비탈을 따라 곧은 줄이 생겼다.) (Claude가 정한 결정)
    ridge, ridge_rock = west_ridge(xs, ys)
    h = h + 11.0 * knoll + ridge
    # 바위의 굴곡(파장 7 m)만 여기서 더하고, 갈라진 덩어리는 rock_blocks가 ground에서 만든다. 걸을 수 있는 범위 밖이다.
    if with_noise:
        rock = np.clip(knoll * 2.0, 0, 1) + ridge_rock
        h = h + rock * smooth_noise(17, xs, ys, 7, 0.8)
    # 개울 골짜기: 개울 바닥은 물보다 높고, 위로 갈수록 골이 깊다
    dx = np.abs(xs - stream_x(ys))
    dd = np.maximum(d, 0)
    bed = 0.15 + 0.03 * dd + 0.12 * np.maximum(dd - 60, 0)
    # 숲 비탈(물가에서 80 m 너머)에서는 개울이 3 m 남짓의 얕은 골로 흐른다. (처음에는 마당에서처럼 바닥이 천천히 오르는
    # 골을 그대로 이어서, 숲 비탈에 폭 15 m, 깊이 수십 m의 곧은 골이 패었다.)
    slope_part = ss(80, 130, d)
    bed = np.maximum(bed, h - 3.0) * slope_part + bed * (1 - slope_part)
    k = ss(1.5, 7.5 + 4.5 * slope_part, dx)
    h = np.where((d > -1) & (h > bed), bed + (h - bed) * k, h)
    # 개울 동쪽: 다시 오르는 비탈 (이웃의 땅). 숲 비탈에서는 없앤다.
    h = h + 4.0 * ss(64, 80, xs) * ss(0, 30, d) * (1 - ss(80, 130, d))
    if with_noise:
        # 잔물결: 초안(0.18 m, 파장 45 m)보다 낮춘다. 초안대로면 비탈이 최대 5도까지 더해져서, 발을 땅에 맞추는 처리가
        # 없는 주인공에게 가파르다. 집 둘레(마당)는 더 평평하다. (Claude가 정한 결정)
        n = smooth_noise(3, xs, ys, 50, 0.11) + smooth_noise(5, xs, ys, 14, 0.035)
        near_house = 1 - ss(14.0, 30.0, np.hypot(xs - HOUSE["x"], ys - HOUSE["y"]))
        h = h + n * ss(2, 10, d) * ss(1.0, 8.0, dx) * (1 - 0.6 * near_house)
    h = np.where(dw > 0.5, np.maximum(h, np.minimum(0.05 * dw, 0.1 + 0.02 * dw)), h)  # 물가에서는 0에서 고르게 오른다
    # 집터: 고르게 다진 단 (집 가운데의 높이로). 초안은 4 m 안에서 둘레의 땅과 이어서 앞마당이 15도까지 꺾였다.
    # 8 m에 걸쳐 잇는다. (Claude가 정한 결정)
    hx, hy = xs - HOUSE["x"], ys - HOUSE["y"]
    pad = (1 - ss(9.5, 17.0, np.abs(hx))) * (1 - ss(4.5, 12.5, np.abs(hy)))
    h = h * (1 - pad) + HOUSE_H * pad
    return h, d


# ---------------------------------------------------------------- 피요르드 전체: 빙하가 깎은 골짜기

# 양쪽 벽은 실제 피요르드에서 잰 단면을 따른다. 노르웨이의 피요르드 네 곳(게이랑에르, 네뢰위, 아울란, 뤼세)의 공개
# 표고 자료에서 벽을 가로로 자른 단면 1,150개를 잰 값이 기준이다(pipeline/terrain/README.md의 "빙하가 깎은 벽").
#   - 물가에서 벽 윗선(어깨)까지는 거의 곧은 비탈이다. 벽의 평균 기울기는 중앙값 43도(게이랑에르 47도)이고,
#     아래와 위의 기울기가 비슷하다. 벼랑의 띠에서는 60도를 넘는다.
#   - 어깨는 900~1,000 m에 있고, 그 너머는 기울기 12~16도의 둥근 언덕과 골이 이어지는 고원이다.
#   - 옆 골짜기는 피요르드 바닥까지 내려오지 못하고 벽의 중간에 걸려 있어서, 그 입구에서 폭포가 떨어진다.
# 그 전의 벽은 아래가 가파르고 위로 갈수록 둥글게 누워 산꼭대기로 이어졌고, 80 m 높이의 굴곡과 강물이 판 골과
# 갈비뼈를 새겨서, 가파른 보통의 산처럼 보였다. (Claude가 정한 결정)

def y_north(x, smooth=False):
    """북쪽 물가의 y. smooth이면 곶과 삼각주를 뺀 큰 굽이만 (벽은 이 줄에서 잰다)."""
    w = ss(80, 220, np.abs(x))
    far = -40 + 55 * np.sin((x + 100) / 380) + 30 * np.sin(x / 150 + 2) * ss(200, 400, np.abs(x))
    near = shore_smooth(np.clip(x, -90, 90)) if smooth else shore(np.clip(x, -90, 90))
    return near * (1 - w) + far * w


def y_south(x):
    return -560 + 60 * np.sin((x - 300) / 450) + 25 * np.sin(x / 170)


def hash1(n, seed):
    """정수 n마다 0~1의 값."""
    v = np.sin(np.asarray(n, float) * 12.9898 + seed * 78.233) * 43758.5453
    return v - np.floor(v)


def smin(a, b, k):
    """부드러운 최솟값: 골짜기와 벽이 만나는 곳의 모서리를 둥글린다."""
    hh = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1 - hh) + a * hh - k * hh * (1 - hh)


_FIELDS = {}


def fractal(seed, x, y, lmin, lmax, amp, beta=3.4):
    """좌표의 함수인 프랙털 노이즈(표준편차 amp). 주기 12 km 남짓의 고르게 섞인 무작위 마당을 FFT로 한 번 만들고,
    파장 lmin~lmax의 성분만 남겨서 3차 보간으로 읽는다. 힘 스펙트럼은 파수의 -beta 제곱이라 실제 땅처럼 큰 굴곡이
    크고 잔 굴곡이 작다. 사인파를 겹친 노이즈와 달리 격자 무늬가 생기지 않는다."""
    key = (seed, lmin, lmax, beta)
    if key not in _FIELDS:
        n = 1024
        cell = lmin / 2.0
        rng = np.random.default_rng(seed)
        k = np.hypot(np.fft.fftfreq(n)[None, :], np.fft.fftfreq(n)[:, None]) / cell  # 1/m
        k[0, 0] = 1.0
        a = k ** (-beta / 2) * (1 - np.exp(-(k * lmax) ** 2))
        a[0, 0] = 0.0
        f = np.fft.ifft2(a * np.exp(2j * math.pi * rng.random((n, n)))).real
        # 3차 보간의 앞처리(스플라인 거르기)는 한 번만 한다. 부를 때마다 하면 1024 x 1024를 매번 걸러서 느리다.
        _FIELDS[key] = (ndimage.spline_filter(f / f.std(), order=3, mode="grid-wrap"), cell, n)
    f, cell, n = _FIELDS[key]
    xs = np.asarray(x, float) / cell
    ys = np.asarray(y, float) / cell
    xs, ys = np.broadcast_arrays(xs, ys)
    v = ndimage.map_coordinates(f, [np.mod(ys, n).ravel(), np.mod(xs, n).ravel()], order=3, mode="grid-wrap", prefilter=False)
    return v.reshape(xs.shape) * amp


FACE_DEG = 45.0
WATERFALL_X = 230.0
# 건너편 걸린 골짜기(x)의 안쪽 끝: 입구에서 안쪽으로 이 구간(m)에 걸쳐 바닥이 CIRQUE_RISE(m)만큼 올라가 고원에 닿는다
CIRQUE_RISE = 520.0
CIRQUE = {WATERFALL_X: (290.0, 1200.0), -660.0: (250.0, 1000.0)}
# 걸린 골짜기: (벽, x, 입구의 높이(m), 바닥의 반폭, 골짜기의 반폭, 입구 아래). 남쪽 벽의 첫째 골짜기에서 폭포가 떨어진다.
# 입구 아래가 "fall"이면 물이 곧게 떨어지는 벼랑이고, "dry"이면 입구 아래의 벽을 파지 않는다.
# 북쪽(집 쪽)의 골짜기는 농장의 개울이 내려오는 골짜기다("dry"). 처음에는 개울이 입구에서 벽을 V자로 판 골을 따라
# 농장의 부채꼴 땅으로 내려오게 했는데, 집의 동쪽에 산꼭대기까지 곧은 줄로 보여서 뺐다.
# (처음에는 개울 골짜기를 물가에서 북북동으로 천천히 오르는 긴 골짜기로 파고, 그 동쪽 600 m에 걸린 골짜기를 따로 두어서,
# 두 골짜기 사이의 등성이가 피라미드처럼 뾰족한 봉우리가 되었다. 집 쪽의 벽이 끊기고 울룩불룩해 보였다.) (Claude가 정한 결정)
STREAM_LIP_X = 85.0
HANGING = [("S", WATERFALL_X, 560.0, 55.0, 310.0, "fall"),
           ("S", -660.0, 650.0, 40.0, 250.0, "fall"),
           ("N", STREAM_LIP_X, 520.0, 60.0, 480.0, "dry")]


def wall(d, x, ys, side):
    """물가에서 뭍으로 d(m) 들어간 곳의 높이. side는 "S"(건너편 벽) 또는 "N"(뒷산)."""
    sd = 101 if side == "S" else 202
    yl = np.full_like(np.asarray(x, float), sd * 997.0)                      # x만의 노이즈를 읽는 줄
    hb = (950.0 if side == "S" else 900.0) + fractal(sd, x, yl, 300, 3000, 55)  # 어깨의 높이
    face = math.radians(FACE_DEG) + np.radians(fractal(sd + 1, x, yl, 300, 2000, 2.5))
    db = hb / np.tan(face)                                                    # 어깨까지의 거리
    # 벽 전체가 물가와 나란히 조금씩 들고 나는 버팀벽 (빙하가 잘라 낸 등성이의 밑동)
    shift = fractal(sd + 2, x, yl, 120, 1200, 34)
    # 물가(d = 0)에서는 0이고 위로 220 m에 걸쳐 커진다. 물가에서 바로 옮기면 물가에 높이 20~40 m의 턱과 물높이의 평평한
    # 턱이 번갈아 생겨서, 벽 밑동이 톱니처럼 보였다.
    de = d - shift * ss(0, 220, d)
    t = np.clip(de / db, 0, 1)
    h = hb * (t + 0.08 * np.sin(math.pi * t))
    # 벼랑의 띠: 높이 150 m 안팎마다 가파른 벼랑과 덜 가파른 턱이 번갈아 온다 (편마암의 결). 띠는 기울고 끊긴다.
    per = 210 + fractal(sd + 4, x, yl, 300, 2000, 25)
    ph = fractal(sd + 5, x, ys, 400, 3000, 55)
    mixk = 0.5 * np.clip(0.2 + fractal(sd + 6, x, ys, 250, 1500, 0.7), 0, 1)
    q = (h + ph) / per
    stair = (np.floor(q) + ss(0.35, 1.0, q - np.floor(q))) * per - ph
    h = h + mixk * (stair - h) * ss(30, 110, h) * (1 - ss(hb - 140, hb - 40, h))
    # 바위의 굴곡: 벽을 따라 세로로 길게 난 바위 갈비뼈와 골 (수십 m). 벽의 밑과 어깨로 갈수록 줄인다.
    # 굴곡을 비탈 방향으로 3배 늘인다. 둥근 굴곡은 벼랑 띠 사이의 턱에서 벽 안쪽으로 기운 우묵한 곳을 만들어서,
    # 가까이서 보면 벽이 둥근 바위 덩어리를 쌓은 것처럼 보였다. (Claude가 정한 결정)
    h = h + fractal(sd + 10, x, ys * 0.33, 24, 320, 13.0) * ss(0.04, 0.2, t) * (1 - ss(0.85, 1.0, t))
    # 어깨와 고원: 벽 위에서 둥글게 눕고, 그 너머는 천천히 오른다. 고원에는 빙하가 둥글게 닦은 언덕과 우묵한 곳.
    beyond = np.maximum(de - db, 0)
    # 어깨는 반지름 50 m 남짓으로 날카롭게 꺾인다 (벽 위 끝의 기울기 0.75에서 고원의 0.1로)
    plat = 0.65 * 50.0 * (1 - np.exp(-beyond / 50.0)) + 0.10 * beyond
    knobs = fractal(sd + 7, x, ys, 80, 1600, 60, beta=3.8)
    plat = plat + knobs * ss(0, 400, beyond)
    massif = 430 * ss(500, 1700, beyond) * np.clip(0.55 + fractal(sd + 8, x, ys, 300, 3000, 0.45), 0.1, 1.2)
    h = np.where(de < db, h, hb + plat + massif)
    # 눈사태 골: 어깨에서 시작해 비탈을 곧게 내려오는 얕은 골. 간격은 120~330 m로 고르지 않고, 셋 가운데 하나쯤만 깊다.
    # 같은 간격으로 늘어선 골과 그 밑의 부채꼴 더미가 벽 밑동에 아치를 줄지어 만들어서, 간격을 어긋나게 하고 더미는 없앴다.
    u = x + fractal(sd + 9, x, ys * 0.25, 120, 900, 14)
    u = u + fractal(sd + 14, u, float(sd), 300, 3000, 90)
    per_g = 210.0
    kk = np.floor(u / per_g)
    fr = u / per_g - kk - 0.5 - 0.7 * (hash1(kk, sd) - 0.5)
    on = ss(0.55, 0.75, hash1(kk, sd + 3))
    amp = on * (0.35 + 0.65 * hash1(kk, sd + 7))
    wg = 8.0 + 12.0 * hash1(kk, sd + 11)
    # 골의 위쪽 끝도 골마다 다르다 (어깨 바로 밑 ~ 벽의 중간)
    top = 0.6 + 0.35 * hash1(kk, sd + 13)
    gul = 26.0 * amp * np.exp(-(fr * per_g / wg) ** 2)
    h = h - gul * ss(0.05, 0.25, t) * (1 - ss(top - 0.08, top + 0.04, t)) * (de < db + 30)
    # 걸린 골짜기: 바닥이 평평하고 옆이 가파른 U자 골짜기가 벽의 중간에서 끝난다
    for s_, xv, hl, rf, rw, kind in HANGING:
        if s_ != side:
            continue
        dl = hl / hb * db                                   # 입구가 벽에 닿는 거리 (대략)
        # 골짜기는 안쪽으로 갈수록 조금 휘고, 바닥에도 빙하가 닦은 둥근 턱이 있다
        bend = fractal(sd + 12, de, np.full_like(de, xv), 200, 2500, 90) * ss(0, 600, de - dl)
        r = np.abs(x - xv - bend)
        floor = hl + 0.06 * np.maximum(de - dl, 0) + fractal(sd + 13, x, ys, 60, 800, 12) * ss(0, 200, de - dl)
        if side == "S":
            # 골짜기의 안쪽 끝(권곡): 바닥이 고원의 높이까지 오목하게 올라간다. 끝없이 이어진 골짜기는 처음 자리에서 보면 옆벽이
            # 시선과 나란해서, 하늘선이 곧은 수직으로 끊겼다. (Claude가 정한 결정)
            floor = floor + CIRQUE_RISE * ss(*CIRQUE[xv], de - dl) ** 1.5
        # 입구는 그대로 두고 안쪽으로 갈수록 넓힌다. 폭이 끝까지 같으면 옆의 고원이 높아지면서 벽이 70도를 넘게 서서, 처음 자리에서
        # 보이는 안쪽 벽이 성긴 메시(점 간격 40~90 m)에서 계단처럼 끊겼다. 골짜기의 반폭 밖에서는 기울기를 더 키우지 않는다.
        # (Claude가 정한 결정)
        rwi = rw + (240.0 if side == "S" else 0.0) * ss(400, 1200, de - dl)
        w_ = np.maximum(r - rf, 0) / (rwi - rf)
        uv = floor + (hb + 90 - hl) * np.where(w_ < 1, w_ ** 1.7, 1 + 1.7 * (w_ - 1))
        # 골짜기의 옆면은 고원처럼 둥근 굴곡이 있고, 반듯한 관이 되지 않도록 폭이 들쭉날쭉하다
        uv = uv + (fractal(sd + 7, x, ys, 80, 1600, 60, beta=3.8) + fractal(sd + 27, x, ys, 60, 600, 25)
                   + fractal(sd + 10, x, ys, 24, 320, 9.0)) * ss(0, 150, r - rf)
        inside = ss(dl - 60, dl + 20, de)
        h = np.where(inside > 0, smin(h, uv * inside + h * (1 - inside) + 1e-3, 25.0), h)
        # 입구 아래의 우묵한 벽: 떨어지는 물이 벽을 파서 옆의 벽보다 우묵하다.
        # (벽 전체를 가파르게 하면 입구가 양옆의 벽보다 튀어나와 혀처럼 되었다.)
        # 입구에서 높이의 55%까지는 80도의 벼랑이라 물이 곧게 떨어지고, 그 아래는 돌 부스러기와 숲의 비탈(약 28도)이다.
        # (처음에는 입구에서 물가까지 고르게 굽은 비탈로 두어서, 폭포가 45도로 비스듬히 흘러내렸다.)
        if kind == "dry":
            # 골짜기 바닥에 개울이 판 얕은 골. 입구 아래의 벽은 파지 않는다. (처음에는 개울이 벽을 V자로 판 골(깊이 30 m)을
            # 벽의 발치까지 내렸는데, 집의 동쪽에 산꼭대기까지 곧은 줄로 보였다. 사용자가 "집 옆의 두 줄짜리 벽"이 너무 눈에
            # 띈다고 해서 뺐다.) (Claude가 정한 결정)
            h = h - 5 * np.exp(-(r / 11.0) ** 2) * ss(dl - 15, dl + 30, de) * (1 - ss(dl + 250, dl + 600, de))
            continue
        hc = 0.45 * hl
        dc = dl - (hl - hc) / math.tan(math.radians(80.0))
        alc = np.where(de >= dc, hc + (hl - hc) * np.clip((de - dc) / (dl - dc), 0, 1),
                       hc * np.clip(de / dc, 0, 1) ** 1.15)
        wa = np.exp(-(np.abs(x - xv) / (rf + 45.0)) ** 2) * (de < dl + 5)
        h = h * (1 - wa) + np.minimum(h, alc) * wa
        # 입구를 물줄기가 깎은 좁은 골과, 그 아래 벽에 물이 흘러내린 얕은 골
        h = h - 16 * np.exp(-(r / 11.0) ** 2) * ss(dl - 15, dl + 30, de) * (1 - ss(dl + 250, dl + 600, de))
        h = h - 7 * np.exp(-(r / 15.0) ** 2) * (1 - ss(dl - 10, dl + 10, de)) * ss(0, 40, de)
    return h


def _north(xs, ys):
    """북쪽 뭍의 높이 (물 밖). 농장 둘레는 가까운 땅의 함수로 이어진다."""
    dN = ys - y_north(xs, smooth=True)
    near, _ = heights(np.clip(xs, -200, 200), ys, False)
    # 가까운 땅의 함수는 숲 비탈의 발치(물가에서 110 m)까지 쓰고, 160 m까지 벽으로 넘어간다. (처음에는 200 m까지 썼다.
    # 가까운 땅의 숲 비탈은 55도의 매끈한 비탈이라, 집 뒤에 나무도 굴곡도 없는 큰 바위 등처럼 보였다.)
    wf = (1 - ss(100, 200, np.abs(xs))) * (1 - ss(110, 160, dN))
    # 뒷산: 농장 뒤에서는 벽이 농장의 단 뒤(물가에서 100 m)에서 시작한다. 단의 높이는 물가에서 40 m에 걸쳐 오른다.
    # (처음에는 단의 높이를 물가에서 바로 더해서, 농장의 양옆(|x| 100~330 m)의 물가에 높이 10 m 남짓의 턱이 생겼다.)
    terr = 100.0 * (1 - ss(140, 330, np.abs(xs)))
    h0 = 17.0 * (1 - ss(140, 330, np.abs(xs))) * ss(0, 40, dN)
    hN = h0 + wall(dN - terr, xs, ys, "N")
    return near * wf + hN * (1 - wf)


FJORD_DEPTH = 150.0


def heights_far(xs, ys):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    xs, ys = np.broadcast_arrays(xs, ys)
    dN = ys - y_north(xs)
    dS = y_south(xs) - ys
    h = np.zeros(xs.shape)
    m = dN >= 0
    h[m] = _north(xs[m], ys[m])
    m = (dN < 0) & (dS >= 0)
    h[m] = wall(dS[m], xs[m], ys[m], "S")
    # 물 밑: 가까운 물가의 비탈을 그대로 이어받아 내려가다가, 깊이 150 m 남짓에서 바닥으로 눕는다. 빙하가 판 골짜기는
    # 벽이 물 밑으로도 이어진다. (처음에는 물 밑을 31도의 고른 비탈로 두고 물가에서 2 m 내려서, 51도의 벽과 물가에서
    # 꺾이고 끊겼다. 그 꺾임을 먼 땅의 메시가 비스듬히 지나서 벽 밑동에 톱니 무늬가 생겼다.) (Claude가 정한 결정)
    m = (dN < 0) & (dS < 0)
    if m.any():
        x, y, dn, ds = xs[m], ys[m], -dN[m], -dS[m]
        north = dn < ds
        dep = np.where(north, dn, ds)
        s0 = np.empty(x.shape)
        if north.any():
            xn = x[north]
            s0[north] = _north(xn, y_north(xn) + 4.0) / 4.0
        if (~north).any():
            xs_ = x[~north]
            s0[~north] = wall(np.full_like(xs_, 4.0), xs_, y_south(xs_) - 4.0, "S") / 4.0
        s0 = np.clip(s0, 0.12, 1.6)
        hw = -FJORD_DEPTH * (1 - np.exp(-s0 * dep / FJORD_DEPTH))
        # 농장 둘레의 물 밑은 뭍과 같이 가까운 땅의 함수로 이어진다 (곶의 바위가 물속으로 이어진다)
        wn = np.where(north, 1 - ss(100, 200, np.abs(x)), 0.0)
        if (wn > 0).any():
            k = wn > 0
            near, _ = heights(x[k], y[k], False)
            hw[k] = near * wn[k] + hw[k] * (1 - wn[k])
        h[m] = hw
    return h


# ---------------------------------------------------------------- 게임의 땅

# 가까운 땅의 격자(지도의 좌표, m): 걸을 수 있는 범위와 그 둘레의 비탈을 1 m 간격으로 덮는다.
# 둘레의 점은 528개(24의 배수)다. 먼 땅의 고리가 이 점에서 시작하고, 12조각으로 나누고, 반으로 두 번 줄일 수 있다.
# 2026-12-22에 동쪽 끝을 72에서 192 m로 넓혔다. 다섯 식구가 먹을 밭을 개울 건너에 두기 때문이다(#19). 둘레의 점은 768개(48의 배수)다.
NEAR = dict(x0=-96.0, x1=192.0, y0=-50.0, y1=70.0, step=1.0)

# ---------------------------------------------------------------- 개울 동쪽의 밭 (#19)

# 밭의 울타리 (x, y). 이 안과 다리까지의 길만 걸을 수 있다. 울타리와 개울 둑이 범위를 막으므로 보이지 않는 벽은 없다.
# 배치는 game/design/field_map.py의 안을 따른다 (사용자가 집 옆의 밭을 빼고 개울 건너로 넓히자고 했다).
EAST_FARM = [(68.5, 1.5), (97, 2.8), (123, 4.8), (147, 7), (170, 11.5), (183, 22), (184, 49.5), (172, 62.5), (145, 62.5), (98, 60.5),
             (83, 61), (68.5, 57.5)]
# 다리로 가는 길의 가운뎃줄. 개울을 건너는 통나무 다리는 BRIDGE의 두 끝 사이다.
CROSSING = [(41.0, 7.9), (50.0, 9.5), (55.4, 10.6), (63.5, 12.4), (71.0, 14.0)]
BRIDGE = (CROSSING[2], CROSSING[3])
BRIDGE_HALF = 0.95  # 다리에서 걸을 수 있는 반폭
# 선착장 (#21): 뭍 쪽 끝과 물 쪽 끝. 바닥의 높이는 뭍 쪽 끝에서 잰 거리마다 적는다. 자갈밭에서 3.9도로 올라가 물 위에서 평평하다
JETTY = ((7.0, -27.2), (7.0, -39.2))
JETTY_HALF = 0.85  # 선착장에서 걸을 수 있는 반폭. 말뚝(가운데에서 1.05 m)에 손이 닿지 않는 만큼이다
BOAT = (9.15, -36.9, 0.05)  # 선착장에 묶은 배: 가운데와 돌린 각도
JETTY_DECK = [(0.0, 0.25), (4.8, 0.58), (13.0, 0.58)]
DECK_H = 1.95  # 다리의 바닥의 높이. 서쪽 둑(1.84 m)보다 11 cm 높다


def in_poly(xs, ys, poly):
    """점이 다각형 안에 있는지 (배열)."""
    xs, ys = np.broadcast_arrays(np.asarray(xs, float), np.asarray(ys, float))
    c = np.zeros(xs.shape, bool)
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i - 1], poly[i]
        if ay == by:
            continue
        c ^= ((ay > ys) != (by > ys)) & (xs < (bx - ax) * (ys - ay) / (by - ay) + ax)
    return c


def line_dist(xs, ys, pts):
    """꺾은선까지의 거리 (배열)."""
    d = np.full(np.broadcast(xs, ys).shape, 1e9)
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        vx, vy = bx - ax, by - ay
        t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / (vx * vx + vy * vy), 0, 1)
        d = np.minimum(d, np.hypot(ax + vx * t - xs, ay + vy * t - ys))
    return d


def field_bench(xs, ys, h):
    """개울 동쪽의 땅을 밭으로 고르게 다듬는다: 물가와 개울 쪽으로 약 5도 기운다. 원래 3~12도로 기울던 땅이라 흙을 깎는 깊이는
    대부분 3 m 안이다. 주인공은 발을 땅에 맞추는 처리가 없어서 6.5도보다 완만해야 한다. (Claude가 정한 결정)"""
    t = 1.72 + 0.075 * (ys - 2) + 0.051 * (np.minimum(xs, 150) - 68) + 0.028 * np.maximum(xs - 150, 0)
    t = t + smooth_noise(71, xs, ys, 34, 0.08) + smooth_noise(73, xs, ys, 11, 0.018)
    south = 1.0 + 0.075 * (xs - 68)
    k = ss(62, 68.5, xs) * (1 - ss(185, 199, xs)) * ss(-13, -1, ys - south) * (1 - ss(62.5, 71, ys))
    out = h * (1 - k) + t * k
    # 다리의 동쪽 끝에서 밭의 문까지: 둑에 흙을 돋우고 깎은 완만한 경사로(6.4도). 다듬기 전에는 7 m 사이에 2 m를 올랐다.
    x1 = BRIDGE[1][0]
    r = DECK_H + 0.112 * (xs - x1)
    w = (1 - ss(2.0, 11.0, line_dist(xs, ys, CROSSING[3:] + [(84.0, 17.2)]))) * ss(x1 - 1.2, x1 - 0.2, xs) * (1 - ss(70, 82, xs))
    out = out * (1 - w) + r * w
    # 다리의 서쪽 끝: 둑을 다리의 바닥까지 10 cm쯤 돋운다
    x0 = BRIDGE[0][0]
    w = (1 - ss(1.4, 4.0, line_dist(xs, ys, CROSSING[1:3]))) * ss(51.0, 54.0, xs) * (1 - ss(x0 + 0.2, x0 + 1.2, xs))
    return out * (1 - w) + (DECK_H - 0.01) * w


# ---------------------------------------------------------------- 갈라진 바위

ROCK_BOX = (-96.0, -50.0, -52.0, 104.0)  # 곶의 언덕과 마당 서쪽의 바위 비탈
# 갈라진 덩어리의 두 단계: 씨앗, 결을 따라 간 길이, 결을 가로지른 폭(m), 결의 방향(도), 높이의 어긋남(m), 윗면의 기움
BLOCK_LEVELS = ((301, 5.4, 3.3, 82.0, 0.45, 0.10), (302, 1.9, 1.35, 74.0, 0.20, 0.16))
_blocks_cache = {}


def rock_weight(xs, ys):
    """바위 덩어리로 바꾸는 정도 (0~1)."""
    ang = np.arctan2(ys - KNOLL[1], xs - KNOLL[0])
    r = np.hypot(xs - KNOLL[0], ys - KNOLL[1]) * (1 + 0.12 * np.sin(3 * ang + 1.0) + 0.07 * np.sin(7 * ang))
    k = 1 - ss(12.5, 13.7, r)
    k = k * ss(-13, -9, ys - shore(xs))
    # 골의 옆구리처럼 흙이 붙지 못할 만큼 가파른 비탈도 바위로 갈라지게 한다. 빼 두었을 때는 골짜기 옆에 매끈한 흰 면이 남았다
    e = 0.8
    rx = (west_ridge(xs + e, ys)[0] - west_ridge(xs - e, ys)[0]) / (2 * e)
    ry = (west_ridge(xs, ys + e)[0] - west_ridge(xs, ys - e)[0]) / (2 * e)
    k = np.maximum(k, ss(0.65, 1.0, np.hypot(rx, ry)))
    # 등성이의 뒤쪽 위(x -80 너머)는 흙이 덮인 숲의 바닥이라 갈라지게 하지 않는다. 거기까지 갈랐더니 바위의 삼각형이 두 배가 됐다
    k = np.maximum(k, ss(0.05, 0.25, west_ridge(xs, ys)[1]) * ss(-82, -76, xs))
    return np.clip(k, 0, 1) * (1 - ss(-54.0, -52.5, xs)) * ss(-95, -88, xs)


def _block_cells(level):
    """덩어리마다 가운데의 자리와 높이, 비탈을 한 번만 셈해 둔다."""
    if level not in _blocks_cache:
        seed, su, sv, deg, jump, tilt = BLOCK_LEVELS[level]
        a = np.radians(deg)
        cu = np.array([np.cos(a), np.sin(a)])
        cv = np.array([-np.sin(a), np.cos(a)])
        cor = np.array([(x, y) for x in ROCK_BOX[:2] for y in ROCK_BOX[2:]])
        u0, u1 = np.floor((cor @ cu).min() / su) - 2, np.ceil((cor @ cu).max() / su) + 2
        v0, v1 = np.floor((cor @ cv).min() / sv) - 2, np.ceil((cor @ cv).max() / sv) + 2
        I, J = np.meshgrid(np.arange(u0, u1 + 1), np.arange(v0, v1 + 1), indexing="ij")
        rng = np.random.default_rng(seed)
        # 벽돌처럼 줄마다 어긋나게 놓고 흔든다
        U = (I + 0.5 * (J % 2) + rng.uniform(-0.34, 0.34, I.shape)) * su
        V = (J + rng.uniform(-0.30, 0.30, I.shape)) * sv
        X, Y = U * cu[0] + V * cv[0], U * cu[1] + V * cv[1]
        e = 1.2
        g = [(_ground0(X + e, Y) - _ground0(X - e, Y)) / (2 * e), (_ground0(X, Y + e) - _ground0(X, Y - e)) / (2 * e)]
        _blocks_cache[level] = dict(u0=u0, v0=v0, U=U, V=V, X=X, Y=Y, H=_ground0(X, Y), gx=g[0], gy=g[1], cu=cu, cv=cv,
                                    o=rng.uniform(-jump, jump, I.shape), tx=rng.normal(0, tilt, I.shape),
                                    ty=rng.normal(0, tilt, I.shape))
    return _blocks_cache[level]


def _block_field(level, xs, ys, big):
    """가장 가까운 덩어리의 윗면의 높이. 덩어리 사이의 턱은 곧게 서고, 모서리만 좁게 둥글다."""
    c = _block_cells(level)
    su, sv = BLOCK_LEVELS[level][1:3]
    u, v = xs * c["cu"][0] + ys * c["cu"][1], xs * c["cv"][0] + ys * c["cv"][1]
    j0 = np.round(v / sv).astype(int)
    out, wsum = np.zeros(xs.shape), np.zeros(xs.shape)
    ds, vs = [], []
    for dj in (-1, 0, 1):
        j = j0 + dj
        i0 = np.round(u / su - 0.5 * (j % 2)).astype(int)
        for di in (-1, 0, 1):
            a, b = i0 + di - int(c["u0"]), j - int(c["v0"])
            a, b = np.clip(a, 0, c["U"].shape[0] - 1), np.clip(b, 0, c["U"].shape[1] - 1)
            du, dv = np.abs(u - c["U"][a, b]) / su, np.abs(v - c["V"][a, b]) / sv
            ds.append(0.6 * np.maximum(du, dv) + 0.4 * np.hypot(du, dv))  # 네모에 가까운 덩어리
            dx, dy = xs - c["X"][a, b], ys - c["Y"][a, b]
            val = c["o"][a, b] + c["tx"][a, b] * dx + c["ty"][a, b] * dy
            if big:  # 큰 덩어리의 윗면은 언덕의 비탈보다 훨씬 덜 기운다: 그래서 덩어리마다 턱이 선다
                val = val + c["H"][a, b] + 0.28 * (np.clip(c["gx"][a, b], -1.6, 1.6) * dx + np.clip(c["gy"][a, b], -1.6, 1.6) * dy)
            vs.append(val)
    ds = np.stack(ds)
    dmin = ds.min(0)
    for d, val in zip(ds, vs):
        w = np.exp(-(d - dmin) / 0.022)
        out += w * val
        wsum += w
    return out / wsum


def rock_blocks(xs, ys, h):
    """바위 자리의 매끈한 굴곡을, 결을 따라 갈라진 덩어리로 바꾼다. 빙하가 뜯어낸 벼랑은 둥근 주름이 아니라, 눕다시피 한
    윗면과 곧게 선 턱이 계단처럼 이어진다. 매끈한 노이즈로만 만들었을 때는 평가자마다 "늘어뜨린 천", "녹은 양초"라고 했다.
    (#30, Claude가 정한 결정)"""
    w = rock_weight(xs, ys)
    b = _block_field(0, xs, ys, True) + _block_field(1, xs, ys, False)
    b = np.maximum(b, h - 3.2)
    return h + w * (np.minimum(b, h + 2.6) - h)


def ground(xs, ys):
    """게임의 땅의 높이: _ground0에 갈라진 바위를 더한 것."""
    xs, ys = np.broadcast_arrays(np.asarray(xs, float), np.asarray(ys, float))
    h = _ground0(xs, ys)
    m = (xs > ROCK_BOX[0]) & (xs < ROCK_BOX[1]) & (ys > ROCK_BOX[2]) & (ys < ROCK_BOX[3])
    if m.any():
        h = np.array(h, float)
        h[m] = rock_blocks(xs[m], ys[m], h[m])
    return h


def _ground0(xs, ys):
    """갈라진 바위를 넣기 전의 땅의 높이: 농장 둘레는 잔물결이 있는 가까운 땅, 그 밖은 피요르드 전체. 가까운 격자의 가장자리에서
    피요르드 전체의 높이로 이어진다. (두 함수는 농장 둘레의 뭍에서 거의 같고, 다른 곳은 물속과 잔물결뿐이다.)"""
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    hn, _ = heights(xs, ys, True)
    hf = heights_far(xs, ys)
    wn = (1 - ss(57, 71, np.abs(xs))) * (1 - ss(-41, -49, ys)) * (1 - ss(59, 69, ys))
    h = hn * wn + hf * (1 - wn)
    m = (xs > 51) & (xs < 200) & (ys > -16) & (ys < 72)
    if m.any():
        h = np.array(h, float)
        xb, yb = np.broadcast_arrays(xs, ys)
        h[m] = field_bench(xb[m], yb[m], h[m])
    return h


def walk_mask(gs=0.25, max_slope=6.5):
    """걸을 수 있는 땅(지도의 격자). 초안의 범위에서, 바닥의 비탈이 max_slope도를 넘는 곳을 더 뺀다.
    주인공은 발을 땅에 맞추는 처리가 없어서 비탈이 완만해야 한다. (Claude가 정한 결정)
    선착장(#21)은 다리처럼 땅이 아니라 널 위를 걷는다(게임의 floor_y).
    개울 동쪽은 밭의 울타리 안과, 다리에서 밭의 문까지의 길이다. 다리는 땅이 아니라 다리의 바닥을 걷는다(게임의 floor_y)."""
    xs = np.arange(-80.0, 196.0 + gs / 2, gs)
    ys = np.arange(-58.0, 72.0 + gs / 2, gs)
    GX, GY = np.meshgrid(xs, ys)
    gh = ground(GX, GY)
    gd = GY - y_north(GX)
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
    # 밭: 울타리가 선 줄까지 (울타리가 막는다)
    pad = ndimage.binary_dilation(in_poly(GX, GY, EAST_FARM), iterations=2)
    # 다리로 가는 길: 개울 둑에서는 길의 양옆 1.7 m, 다리에서는 다리의 폭
    way = line_dist(GX, GY, CROSSING) < 1.7
    on = line_dist(GX, GY, list(BRIDGE))
    along = (GX >= BRIDGE[0][0]) & (GX <= BRIDGE[1][0])
    way &= ~along | (on < BRIDGE_HALF)
    way |= (np.abs(GX - JETTY[0][0]) < JETTY_HALF) & (GY <= JETTY[0][1]) & (GY >= JETTY[1][1] + 0.35)
    mask = ndimage.binary_fill_holes(mask | pad | way)
    return xs, ys, mask, gh, gd, slope


WADE_DEPTH = 0.9  # 걸어 들어갈 수 있는 물의 깊이(m). 키 1.85 m인 주인공의 엉덩이까지다


def wade_mask(xs, ys, mask, gh, gd):
    """주인공이 갈 수 있는 땅: 걸을 수 있는 땅(walk_mask)에 허리 깊이까지의 물가를 더한다. (Claude가 정한 결정)
    물가의 0.6 m 앞에서 보이지 않는 벽에 막히던 것을 없애고, 개울과 양쪽 둑도 넣는다. 풀과 나무의 자리와 짐승은 여전히 walk_mask를 쓴다.
    선착장의 옆과 배의 자리는 뺀다: 선착장에서 물로 떨어지거나, 물에서 널 위로 솟아오르지 않는다."""
    GX, GY = np.meshgrid(xs, ys)
    gs = xs[1] - xs[0]
    gy_, gx_ = np.gradient(gh, gs)
    slope = np.degrees(np.arctan(np.hypot(gx_, gy_)))
    sea = ((gh > -WADE_DEPTH) & (gh < 0.45) & (gd < 2.5) & (gd > -9.0) & (slope < 17.0) & (GX > -49.0)
           & (GX < stream_x(GY) - 8.0) & ~(np.hypot(GX - KNOLL[0], GY - KNOLL[1]) < 16.0))
    side = np.abs(GX - JETTY[0][0])
    sea &= ~((side < 1.4) & (GY < JETTY[0][1] - 2.9))
    c, k = math.cos(BOAT[2]), math.sin(BOAT[2])
    u, v = (GX - BOAT[0]) * c + (GY - BOAT[1]) * k, -(GX - BOAT[0]) * k + (GY - BOAT[1]) * c
    sea &= ~((np.abs(u) < 1.1) & (np.abs(v) < 3.6))
    sea = ndimage.binary_opening(sea, iterations=2)
    m = mask | sea
    # 개울 (사용자가 0.1.76에서 "바다도 들어가는 마당에 개천을 못넘는건 좀 이상해"라고 했다): 마당의 울타리 밖부터 밭의 울타리까지와,
    # 밭 아래의 동쪽 해변. 막는 것은 울타리와 가파른 비탈, 깊은 물이다. 개울이 깎은 둑은 0.5 m쯤의 턱이라 가팔라도 오르내린다.
    # 다리의 옆은 게임이 벽으로 막는다(world.gd의 _bridge).
    bank = np.abs(GX - stream_x(GY)) < 7.5
    brook = ((GX > stream_x(GY) - 8.5) & (GX < 152.0) & (gh > -WADE_DEPTH) & (gd > -9.0) & (gd <= WALK_D) & (GY < 50.0)
             & ((slope < 17.0) | (bank & (slope < 38.0) & (GY < 40.0))))
    m |= ndimage.binary_opening(brook, iterations=2)
    # 두 땅이 만나는 자리의 한두 칸짜리 틈을 메운다. 선착장의 옆은 다시 비운다
    m |= ndimage.binary_closing(m, iterations=2) & (gd < 3.0) & (gd > -6.0) & ~((side < 1.4) & (side > JETTY_HALF) & (GY < JETTY[0][1] - 2.9))
    lab, n = ndimage.label(m)
    m = lab == (1 + int(np.argmax(ndimage.sum(m, lab, range(1, n + 1)))))
    return ndimage.binary_fill_holes(m)
