"""양과 돼지의 부위, 뼈, 털의 칠, 동작의 값. animals.py가 읽는다. (#23, Claude가 정한 결정)

크기의 기준은 바이킹 시대에 가까운 북유럽의 옛 품종이다: 짧은 꼬리 양(어깨 높이 0.66 m)과 털이 거친 검은 돼지(어깨 높이 0.68 m).
부위의 좌표는 (|x|, y 위, z 앞)이고, 좌우는 같다.
"""
import math

import numpy as np

cone = lambda a, b, r1, r2, k, bone, **kw: dict(kind="cone", a=a, b=b, r1=r1, r2=r2, k=k, bone=bone, **kw)
ell = lambda c, r, k, bone, **kw: dict(kind="ell", c=c, r=r, k=k, bone=bone, **kw)


def frame(u, n):
    """납작한 타원체의 축: 첫 줄이 길이 쪽(u), 둘째 줄이 납작한 쪽(n)."""
    u = np.array(u, float) / np.linalg.norm(u)
    n = np.array(n, float)
    n = n - u * (n @ u)
    n /= np.linalg.norm(n)
    return np.stack([u, n, np.cross(u, n)])


# ---------------------------------------------------------------- 양

def sheep(A):
    leg = 0.092  # 다리 사이의 반폭
    parts = [
        # 털로 덮인 몸통: 등은 곧고 배는 조금 처진다
        ell((0, 0.490, -0.275), (0.184, 0.192, 0.205), 0.05, "pelvis", wool=1, sigma=0.05),
        ell((0, 0.472, -0.02), (0.206, 0.208, 0.28), 0.10, "spine", wool=1, sigma=0.05),
        ell((0, 0.488, 0.215), (0.182, 0.196, 0.195), 0.10, "chest", wool=1, sigma=0.05),
        cone((0, 0.545, 0.27), (0, 0.725, 0.425), 0.148, 0.090, 0.09, ("chest", "neck", -0.1, 0.5), wool=1, sigma=0.04),
        cone((0.085, 0.45, -0.29), (leg, 0.315, -0.335), 0.120, 0.055, 0.05, ("pelvis", "hup", 0.0, 0.7), wool=1, sigma=0.03),
        cone((0.085, 0.45, 0.22), (leg, 0.320, 0.235), 0.105, 0.050, 0.05, ("chest", "fup", 0.0, 0.7), wool=1, sigma=0.03),
        cone((0, 0.560, -0.445), (0, 0.430, -0.500), 0.038, 0.026, 0.04, ("pelvis", "tail", -0.2, 0.3), wool=1),
        # 앞다리
        cone((leg, 0.340, 0.232), (leg, 0.205, 0.246), 0.036, 0.0235, 0.03, "fup"),
        cone((leg, 0.205, 0.246), (leg, 0.075, 0.236), 0.0235, 0.0165, 0.012, "flow"),
        ell((leg, 0.205, 0.250), (0.024, 0.030, 0.025), 0.012, "flow"),
        cone((leg, 0.072, 0.236), (leg, 0.040, 0.250), 0.0195, 0.0205, 0.012, "ffoot"),
        ell((leg + 0.012, 0.018, 0.259), (0.0138, 0.026, 0.028), 0.004, "ffoot"),
        ell((leg - 0.012, 0.018, 0.259), (0.0138, 0.026, 0.028), 0.003, "ffoot"),
        # 뒷다리
        cone((leg, 0.330, -0.325), (leg, 0.235, -0.385), 0.044, 0.0255, 0.03, "hup"),
        cone((leg, 0.235, -0.385), (leg, 0.075, -0.362), 0.0255, 0.0175, 0.012, "hlow"),
        cone((leg, 0.072, -0.362), (leg, 0.040, -0.348), 0.0200, 0.0205, 0.012, "hfoot"),
        ell((leg + 0.012, 0.018, -0.339), (0.0138, 0.026, 0.028), 0.004, "hfoot"),
        ell((leg - 0.012, 0.018, -0.339), (0.0138, 0.026, 0.028), 0.003, "hfoot"),
        # 머리: 콧등이 조금 볼록하고 입 쪽으로 가늘어진다
        ell((0, 0.795, 0.485), (0.058, 0.064, 0.075), 0.03, "head"),
        cone((0, 0.780, 0.510), (0, 0.704, 0.625), 0.052, 0.0315, 0.03, "head"),
        cone((0, 0.745, 0.495), (0, 0.690, 0.605), 0.040, 0.0235, 0.02, ("head", "jaw", 0.25, 0.7)),
        ell((0, 0.700, 0.640), (0.0265, 0.0215, 0.020), 0.012, "head"),
        ell((0.0125, 0.708, 0.660), (0.0095, 0.0032, 0.010), 0.004, "head", cut=1, axes=frame((0.80, 0.60, 0), (-0.60, 0.80, 0))),
        ell((0.044, 0.800, 0.535), (0.016, 0.012, 0.022), 0.014, "head"),  # 눈두덩
        ell((0.0505, 0.790, 0.539), (0.0105, 0.0115, 0.0125), 0.002, "head", eye=1),
        cone((0.048, 0.822, 0.470), (0.068, 0.826, 0.462), 0.018, 0.016, 0.02, "head"),
        ell((0.112, 0.812, 0.452), (0.062, 0.0085, 0.026), 0.010, "ear", axes=frame((1, -0.22, -0.18), (0.15, 0.75, -0.6)), ear=1, sigma=0.01),
        # 정수리의 털
        ell((0, 0.835, 0.445), (0.052, 0.038, 0.050), 0.03, "head", wool=1),
    ]
    J = dict(body=(0, 0.50, 0.0), pelvis=(0, 0.52, -0.16), spine=(0, 0.52, -0.05), chest=(0, 0.52, 0.10), neck=(0, 0.500, 0.250), head=(0, 0.765, 0.440),
             jaw=(0, 0.752, 0.505), tail=(0, 0.565, -0.440), ear=(0.055, 0.822, 0.465),
             fup=(leg, 0.470, 0.205), flow=(leg, 0.205, 0.246), ffoot=(leg, 0.072, 0.236),
             hup=(leg, 0.470, -0.270), hlow=(leg, 0.235, -0.385), hfoot=(leg, 0.072, -0.362))
    sp = dict(name="sheep", parts=parts, bones=bones(J), J=J, lo=(-0.24, -0.012, -0.58), hi=(0.24, 0.90, 0.70), voxel=0.0055, tris=5600, tex=1024,
              lumps=(0.014, 0.075), detail=[((0.02, 0.76, 0.55), 0.14), ((0.10, 0.81, 0.45), 0.09), ((leg, 0.03, 0.25), 0.07), ((leg, 0.03, -0.345), 0.07)],
              radius=0.42, paint=paint_sheep, muzzle=(0, 0.690, 0.645), toe=0.045)
    sp["clips"] = clips(sp, walk=dict(v=0.52, T=0.98, lift=0.055), slow=dict(v=0.24, T=1.50, lift=0.04), stagger=(0.05, -0.045), chew=1.35)
    return sp


def paint_sheep(sp, p, n):
    A = __import__("sys").modules["__main__"]
    c = A.coat(sp, p)
    # 곱슬한 양털: 뒤틀린 자리에서 본 칸마다 볼록한 뭉치. 옆구리에서는 아래로 조금 길다
    w = p + 0.010 * (np.stack([A.noise(p / 0.035, s) for s in (5, 6, 7)], -1) - 0.5)
    d1, r1 = A.worley(w / np.array([0.024, 0.036, 0.024]), 11)
    d2, r2 = A.worley(w / np.array([0.0105, 0.016, 0.0105]), 31)
    fine = A.noise(w / np.array([0.0035, 0.012, 0.0035]), 51)
    curl = np.clip(1 - d1 * 1.05, 0, 1) ** 0.8
    small = np.clip(1 - d2 * 1.1, 0, 1)
    hw = 0.0105 * curl + 0.0040 * small + 0.0012 * fine
    short = A.noise(p / np.array([0.003, 0.009, 0.004]), 61)
    hs = 0.0005 * short
    h = hs * (1 - c) + hw * c
    big = A.fbm(p / 0.14, 71, 3)
    v = 0.70 + 0.26 * curl + 0.14 * small + 0.08 * (fine - 0.5) + 0.20 * (big - 0.5)
    wool = np.array([0.86, 0.795, 0.675]) * np.clip(v, 0, 1.2)[:, None]
    wool = wool + (r1[:, None] - 0.5) * np.array([0.05, 0.045, 0.035])
    # 아래쪽과 엉덩이의 때, 등의 빗물 자국
    dirt = A.step(0.42, 0.27, p[:, 1] + 0.05 * (big - 0.5)) * 0.55 + A.step(-0.42, -0.50, p[:, 2]) * 0.25
    wool = wool * (1 - dirt[:, None] * np.array([0.22, 0.28, 0.36]))
    face = np.array([0.80, 0.745, 0.65]) * (0.88 + 0.20 * short[:, None])
    q = p.copy()
    q[:, 0] = np.abs(q[:, 0])
    ball = lambda c0, r: np.linalg.norm(q - np.array(c0), axis=1) / r
    pink = np.array([0.56, 0.42, 0.37])
    nose = A.step(1.10, 0.60, ball((0.004, 0.700, 0.657), 0.022)) * 0.55
    face = face * (1 - nose[:, None]) + pink * 1.12 * nose[:, None]
    u, v2 = 0.8 * (q[:, 0] - 0.0125) + 0.6 * (p[:, 1] - 0.708), -0.6 * (q[:, 0] - 0.0125) + 0.8 * (p[:, 1] - 0.708)
    hole = A.step(1.3, 0.7, np.sqrt((u / 0.0105) ** 2 + (v2 / 0.0040) ** 2)) * A.step(0.640, 0.648, p[:, 2])
    face = face * (1 - 0.7 * hole[:, None])
    mouth = np.exp(-((p[:, 1] - 0.6885 - 0.42 * (0.640 - p[:, 2])) / 0.0022) ** 2) * A.step(0.575, 0.60, p[:, 2]) * A.step(0.70, 0.695, p[:, 1])
    face = face * (1 - 0.55 * mouth[:, None])
    ear = A.step(0.066, 0.080, q[:, 0]) * A.step(0.76, 0.78, p[:, 1])
    inner = ear * A.step(0.10, 0.45, n[:, 2])
    face = face * (1 - inner[:, None] * 0.75) + pink * inner[:, None] * 0.75
    legs = A.step(0.30, 0.10, p[:, 1])
    face = face * (1 - legs[:, None] * np.array([0.16, 0.20, 0.26]))
    hoof = A.step(0.048, 0.040, p[:, 1])
    face = face * (1 - hoof[:, None]) + np.array([0.17, 0.15, 0.13]) * hoof[:, None]
    col = face * (1 - c[:, None]) + wool * c[:, None]
    return eyes(A, col, ball, (0.0505, 0.790, 0.539), 0.0125, (0.20, 0.14, 0.07), p), h


# ---------------------------------------------------------------- 돼지

def pig(A):
    leg = 0.108
    parts = [
        ell((0, 0.455, -0.33), (0.168, 0.192, 0.205), 0.05, "pelvis", sigma=0.05),
        ell((0, 0.440, -0.04), (0.198, 0.222, 0.31), 0.12, "spine", sigma=0.05),
        ell((0, 0.470, 0.235), (0.168, 0.205, 0.205), 0.12, "chest", sigma=0.05),
        ell((0, 0.612, 0.10), (0.050, 0.055, 0.30), 0.09, "chest", sigma=0.05),  # 억센 털이 선 등줄기
        cone((0, 0.488, 0.33), (0, 0.480, 0.475), 0.150, 0.112, 0.08, ("chest", "neck", 0.0, 0.7), sigma=0.04),
        cone((0.082, 0.425, -0.335), (leg, 0.275, -0.330), 0.128, 0.062, 0.05, ("pelvis", "hup", 0.0, 0.7), sigma=0.03),
        cone((0.082, 0.415, 0.255), (leg, 0.275, 0.262), 0.110, 0.056, 0.05, ("chest", "fup", 0.0, 0.7), sigma=0.03),
        cone((0, 0.505, -0.515), (0, 0.415, -0.560), 0.017, 0.010, 0.02, ("pelvis", "tail", -0.2, 0.2)),
        cone((0, 0.415, -0.560), (0.004, 0.330, -0.548), 0.010, 0.013, 0.006, "tail"),
        # 앞다리
        cone((leg, 0.295, 0.260), (leg, 0.178, 0.274), 0.046, 0.0300, 0.03, "fup"),
        cone((leg, 0.178, 0.274), (leg, 0.070, 0.264), 0.0300, 0.0225, 0.014, "flow"),
        cone((leg, 0.068, 0.264), (leg, 0.038, 0.280), 0.0245, 0.0245, 0.012, "ffoot"),
        ell((leg + 0.0145, 0.018, 0.293), (0.0175, 0.026, 0.036), 0.004, "ffoot"),
        ell((leg - 0.0145, 0.018, 0.293), (0.0175, 0.026, 0.036), 0.003, "ffoot"),
        ell((leg, 0.045, 0.238), (0.022, 0.014, 0.011), 0.008, "ffoot"),
        # 뒷다리
        cone((leg, 0.300, -0.325), (leg, 0.200, -0.405), 0.054, 0.0310, 0.03, "hup"),
        cone((leg, 0.200, -0.405), (leg, 0.070, -0.385), 0.0310, 0.0230, 0.014, "hlow"),
        cone((leg, 0.068, -0.385), (leg, 0.038, -0.369), 0.0250, 0.0245, 0.012, "hfoot"),
        ell((leg + 0.0145, 0.018, -0.356), (0.0175, 0.026, 0.036), 0.004, "hfoot"),
        ell((leg - 0.0145, 0.018, -0.356), (0.0175, 0.026, 0.036), 0.003, "hfoot"),
        ell((leg, 0.045, -0.411), (0.022, 0.014, 0.011), 0.008, "hfoot"),
        # 머리: 길고 곧은 주둥이
        ell((0, 0.478, 0.555), (0.092, 0.100, 0.105), 0.05, "head"),
        ell((0.056, 0.412, 0.560), (0.056, 0.070, 0.085), 0.05, "head"),  # 볼
        cone((0, 0.452, 0.600), (0, 0.352, 0.772), 0.078, 0.047, 0.035, "head"),
        cone((0, 0.380, 0.600), (0, 0.324, 0.735), 0.060, 0.030, 0.03, ("head", "jaw", 0.2, 0.7)),
        ell((0, 0.349, 0.800), (0.049, 0.047, 0.0165), 0.006, "head"),  # 코끝
        ell((0.0165, 0.350, 0.818), (0.0075, 0.0105, 0.012), 0.003, "head", cut=1),
        ell((0.064, 0.490, 0.630), (0.022, 0.017, 0.026), 0.02, "head"),
        ell((0.0775, 0.478, 0.642), (0.0105, 0.0110, 0.0115), 0.002, "head", eye=1),
        cone((0.060, 0.545, 0.545), (0.078, 0.562, 0.552), 0.028, 0.022, 0.02, "head"),
        # 앞으로 드리운 귀
        ell((0.112, 0.538, 0.606), (0.090, 0.0095, 0.056), 0.012, "ear", axes=frame((0.45, -0.34, 0.83), (0.45, 0.85, 0.1)), ear=1, sigma=0.012),
    ]
    J = dict(body=(0, 0.46, 0.0), pelvis=(0, 0.50, -0.20), spine=(0, 0.50, -0.06), chest=(0, 0.50, 0.12), neck=(0, 0.505, 0.340), head=(0, 0.485, 0.490),
             jaw=(0, 0.405, 0.580), tail=(0, 0.505, -0.510), ear=(0.075, 0.558, 0.550),
             fup=(leg, 0.430, 0.225), flow=(leg, 0.178, 0.274), ffoot=(leg, 0.068, 0.264),
             hup=(leg, 0.430, -0.300), hlow=(leg, 0.200, -0.405), hfoot=(leg, 0.068, -0.385))
    sp = dict(name="pig", parts=parts, bones=bones(J), J=J, lo=(-0.25, -0.012, -0.62), hi=(0.25, 0.72, 0.90), voxel=0.0055, tris=6400, tex=1024, keep=0.52,
              detail=[((0.03, 0.44, 0.66), 0.17), ((0.11, 0.55, 0.61), 0.10), ((leg, 0.03, 0.28), 0.07), ((leg, 0.03, -0.365), 0.07), ((0, 0.40, -0.55), 0.10)],
              radius=0.50, paint=paint_pig, muzzle=(0, 0.306, 0.805), toe=0.05)
    sp["clips"] = clips(sp, walk=dict(v=0.50, T=0.90, lift=0.045), slow=dict(v=0.22, T=1.35, lift=0.035), stagger=(0.045, -0.04), chew=0)
    return sp


def paint_pig(sp, p, n):
    A = __import__("sys").modules["__main__"]
    q = p.copy()
    q[:, 0] = np.abs(q[:, 0])
    ball = lambda c0, r: np.linalg.norm(q - np.array(c0), axis=1) / r
    # 억센 털: 몸을 따라 뒤로 눕고, 옆구리에서는 아래로 처진다
    g = p[:, 1:2] * 0.9
    s = np.concatenate([p[:, 0:1], p[:, 1:2] + 0.35 * p[:, 2:3], p[:, 2:3] - 0.35 * p[:, 1:2]], 1)
    w = s + 0.006 * (np.stack([A.noise(p / 0.05, k) for k in (5, 6, 7)], -1) - 0.5)
    f1 = A.noise(w / np.array([0.0042, 0.0042, 0.040]), 11)
    f2 = A.noise(w / np.array([0.0020, 0.0020, 0.022]), 12)
    clump = A.noise(w / np.array([0.012, 0.012, 0.06]), 13)
    big = A.fbm(p / 0.16, 21, 3)
    head = A.step(0.60, 0.74, p[:, 2])
    leg = A.step(0.24, 0.12, p[:, 1])
    bare = np.clip(head * 0.75 + leg * 0.55, 0, 1)
    ridge = A.step(0.10, 0.0, np.abs(p[:, 0])) * A.step(0.55, 0.64, p[:, 1])
    h = (0.0022 * f1 + 0.0010 * f2 + 0.0030 * clump) * (1 - 0.7 * bare) * (1 + 0.8 * ridge)
    # 볼과 목의 주름
    h = h + 0.0035 * np.sin((p[:, 2] * 1.0 - p[:, 1] * 0.35) / 0.0125 + 2.5 * (big - 0.5)) * A.step(0.43, 0.48, p[:, 2]) * A.step(0.60, 0.54, p[:, 2]) * A.step(0.50, 0.42, p[:, 1]) * 0.6
    h = h + 0.0022 * np.sin((p[:, 2] * 0.88 - p[:, 1] * 0.48) / 0.0062) * A.step(0.66, 0.70, p[:, 2]) * A.step(0.80, 0.77, p[:, 2]) * A.step(0.36, 0.42, p[:, 1] + 0.55 * (p[:, 2] - 0.70))
    skin = np.array([0.255, 0.215, 0.195])
    dark = np.array([0.125, 0.105, 0.090])
    tip = np.array([0.47, 0.395, 0.315])
    t = np.clip(0.30 + 0.75 * (f1 - 0.5) + 0.45 * (f2 - 0.5) + 0.5 * (big - 0.45) + 0.20 * A.step(0.30, 0.62, p[:, 1]), 0, 1)[:, None]
    hair = dark * (1 - t) + tip * t
    hair = hair * (1 - 0.30 * ridge[:, None])
    k = (0.35 * bare + 0.25 * A.step(0.33, 0.27, p[:, 1]))[:, None]
    col = hair * (1 - k) + skin * k
    # 진흙: 다리와 배, 주둥이
    mud = np.clip(A.step(0.30, 0.10, p[:, 1] + 0.16 * (A.fbm(p / 0.05, 31, 3) - 0.5)) * 0.9 + A.step(0.74, 0.82, p[:, 2]) * 0.35 * big, 0, 1)[:, None]
    col = col * (1 - mud) + np.array([0.27, 0.215, 0.160]) * (0.75 + 0.5 * f1[:, None]) * mud
    pink = np.array([0.47, 0.345, 0.305])
    disc = A.step(0.796, 0.806, p[:, 2])[:, None]
    col = col * (1 - disc * 0.8) + pink * (0.85 + 0.3 * big[:, None]) * disc * 0.8
    hole = A.step(1.25, 0.8, np.sqrt(((q[:, 0] - 0.0165) / 0.0095) ** 2 + ((p[:, 1] - 0.350) / 0.0125) ** 2)) * A.step(0.79, 0.80, p[:, 2])
    col = col * (1 - 0.8 * hole[:, None])
    mouth = np.exp(-((p[:, 1] - 0.331 - 0.36 * (0.755 - p[:, 2])) / 0.0028) ** 2) * A.step(0.64, 0.68, p[:, 2]) * A.step(0.785, 0.775, p[:, 2])
    col = col * (1 - 0.6 * mouth[:, None])
    ear = A.step(0.10, 0.12, q[:, 0]) * A.step(0.49, 0.51, p[:, 1]) * A.step(0.55, 0.57, p[:, 2])
    inner = (ear * A.step(-0.1, -0.5, n[:, 1]))[:, None]
    col = col * (1 - 0.6 * inner) + pink * 0.8 * 0.6 * inner
    hoof = A.step(0.042, 0.035, p[:, 1])[:, None]
    col = col * (1 - hoof) + np.array([0.115, 0.098, 0.082]) * hoof
    return eyes(A, col, ball, (0.0775, 0.478, 0.642), 0.0115, (0.13, 0.085, 0.05), p), h


def eyes(A, col, ball, c, r, iris, p):
    """눈동자는 검고 둘레는 어둡다. 반짝이는 점은 게임의 셰이더가 거칠기로 만든다(어두운 눈 → 매끈하게)."""
    d = ball(c, r)
    rim = A.step(1.60, 1.15, d)[:, None]
    col = col * (1 - 0.50 * rim)
    e = A.step(1.18, 1.02, d)[:, None]
    return col * (1 - e) + np.array(iris) * 0.42 * e


# ---------------------------------------------------------------- 뼈

def bones(J):
    B = [("body", None), ("pelvis", "body"), ("spine", "body"), ("chest", "body"), ("neck", "chest"), ("head", "neck"), ("jaw", "head"), ("tail", "pelvis")]
    out = [dict(name=n, parent=p, head=J[n]) for n, p in B]
    for s, sg in (("L", 1), ("R", -1)):
        m = lambda n: (J[n][0] * sg, J[n][1], J[n][2])
        out.append(dict(name="ear" + s, parent="head", head=m("ear")))
        for a, base in (("f", "chest"), ("h", "pelvis")):
            out += [dict(name=a + "up" + s, parent=base, head=m(a + "up")), dict(name=a + "low" + s, parent=a + "up" + s, head=m(a + "low")),
                    dict(name=a + "foot" + s, parent=a + "low" + s, head=m(a + "foot"))]
    return out


# ---------------------------------------------------------------- 동작
# 각은 x축(왼쪽)으로 돌린 값이다. 양수면 코가 아래로 숙는다. 다리는 발목의 자리를 먼저 정하고 두 마디의 역운동학으로 푼다.

R = lambda a, y, z: (y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a))
ease = lambda t: t * t * (3 - 2 * t)
clamp = lambda x, a=0.0, b=1.0: max(a, min(b, x))


def pulse(t, c, w):
    """한 바퀴(0~1)에서 c를 가운데로 폭 w인 부드러운 봉우리."""
    d = abs((t - c + 0.5) % 1.0 - 0.5) / w
    return 0.0 if d >= 1 else (1 - d * d) ** 2


def solve(sp, body, th, feet):
    """body: 몸의 옮김 (x, y, z). th: 뼈 이름 → x 각(그 뼈만의 각). feet: 'fL' → (dz, dy, 발의 각). 다리의 각을 더해 돌려준다."""
    J = sp["J"]
    rot = {k: ([v, 0, 0] if not isinstance(v, (tuple, list)) else list(v)) for k, v in th.items()}
    by, bz = J["body"][1] + body[1], J["body"][2] + body[2]
    B = rot.get("body", [0, 0, 0])[0]
    off = {}
    for key, (dz, dy, pitch, *sw) in feet.items():
        sw = sw[0] if sw else 0.0  # 1이면 공중에 뜬 발
        a, s = key[0], key[1]
        base = "chest" if a == "f" else "pelvis"
        bw = B + rot.get(base, [0, 0, 0])[0]
        # 몸 → 몸통 뼈 → 다리 뿌리
        y, z = R(B, J[base][1] - J["body"][1], J[base][2] - J["body"][2])
        y0, z0 = by + y, bz + z
        y, z = R(bw, J[a + "up"][1] - J[base][1], J[a + "up"][2] - J[base][2])
        hy, hz = y0 + y, z0 + z
        fr = J[a + "foot"]
        toe = (0.0, fr[2] + sp["toe"])  # 발끝을 축으로 들린다
        y, z = R(pitch, fr[1] - toe[0], fr[2] - toe[1])
        ty, tz = toe[0] + y + dy, toe[1] + z + dz
        k, u, f = J[a + "low"], J[a + "up"], J[a + "foot"]
        l1, l2 = math.hypot(k[1] - u[1], k[2] - u[2]), math.hypot(f[1] - k[1], f[2] - k[2])
        d = math.hypot(ty - hy, tz - hz)
        rest = math.hypot(f[1] - u[1], f[2] - u[2]) * (0.998 if a == "f" else 0.985)
        lim = 0.045 if a == "f" else 0.030
        sl = max(-lim, min(lim, d - rest)) * (1 - sw) + max(0.0, min(lim, d - rest)) * sw
        hy, hz = hy + (ty - hy) / d * sl, hz + (tz - hz) / d * sl
        off[a + "up" + s] = R(-bw, (ty - hy) / d * sl, (tz - hz) / d * sl)
        d = min(math.hypot(ty - hy, tz - hz), (l1 + l2) * 0.9995)
        ang = math.atan2(tz - hz, ty - hy)
        c = math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1))
        side = 1 if a == "f" else -1  # 앞다리의 무릎은 앞으로, 뒷다리의 비절은 뒤로 굽는다
        # 아래로 뻗은 다리에서 각이 작아지는 쪽이 앞(+z)이다
        a1 = ang - side * c
        ky, kz = hy + l1 * math.cos(a1), hz + l1 * math.sin(a1)
        a2 = math.atan2(tz - kz, ty - ky)
        r1 = math.atan2(k[2] - u[2], k[1] - u[1])
        r2 = math.atan2(f[2] - k[2], f[1] - k[1])
        w1, w2 = wrap(a1 - r1), wrap(a2 - r2)
        lx = -body[0] / max(hy, 0.1)  # 몸이 옆으로 흔들려도 발은 제자리에 둔다
        rot[a + "up" + s] = [w1 - bw, 0, -lx]
        rot[a + "low" + s] = [w2 - w1, 0, 0]
        rot[a + "foot" + s] = [pitch - w2, 0, lx]
    return {"root": np.array(body, float), "rot": rot, "off": off}


def wrap(a):
    return (a + math.pi) % math.tau - math.pi


def head_down(sp, by=0.0, pitch=0.0, want=0.02, tilt=0.95, chest=0.20):
    """입이 땅에서 want 높이에 닿는 가슴, 목, 머리의 각을 찾는다. tilt는 머리가 세상에서 숙인 각이다."""
    J = sp["J"]

    def muzzle(a):
        y = J["body"][1] + by
        for nm, nx, ang in (("body", "chest", pitch), ("chest", "neck", pitch + a * chest), ("neck", "head", pitch + a), ("head", None, tilt)):
            t = J[nx] if nx else sp["muzzle"]
            y += R(ang, t[1] - J[nm][1], t[2] - J[nm][2])[0]
        return y
    lo, hi = 0.0, 2.1
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if muzzle(m) > want else (lo, m)
    a = (lo + hi) / 2
    return a * chest, a * (1 - chest), tilt - pitch - a


def clips(sp, walk, slow, stagger, chew):
    st = {"fL": (stagger[0], 0, 0), "fR": (stagger[1], 0, 0), "hL": (stagger[1] * 0.8, 0, 0), "hR": (stagger[0] * 0.8, 0, 0)}
    J = sp["J"]
    is_pig = sp["name"] == "pig"
    tau = math.tau

    def ears(t, flick):
        out = {}
        for s, sg, c in (("L", 1, flick[0]), ("R", -1, flick[1])):
            f = pulse(t, c, 0.030) - 0.7 * pulse(t, c + 0.035, 0.03) + 0.5 * pulse(t, c + 0.075, 0.025)
            out["ear" + s] = [0.25 * f, 0, sg * (0.45 * f)]
        return out

    def tail(t, bursts, n):
        w = sum(pulse(t, c, 0.10) for c in bursts)
        return [0.10 * w, 0, (0.50 if is_pig else 0.30) * w * math.sin(tau * n * t)]

    def idle(sp, t):
        br = math.sin(tau * 3 * t)
        look = 0.30 * (pulse(t, 0.30, 0.20) - 0.8 * pulse(t, 0.74, 0.17))
        nod = 0.10 * pulse(t, 0.52, 0.10)
        ch = 0.0
        if chew:
            n = round(8.0 * chew)
            ch = 0.5 - 0.5 * math.cos(tau * n * t)
        th = {"body": [0.004 * br, 0, 0], "chest": [-0.006 * br, 0, 0], "neck": [-0.02 + 0.012 * br + nod, 0.55 * look, 0], "head": [0.02 + nod * 0.6, 0.45 * look, 0.10 * look],
              "jaw": [0.10 * ch, 0.10 * ch * math.sin(tau * 0.5 * t), 0], "tail": tail(t, (0.12, 0.62), 24), **ears(t, (0.22, 0.60))}
        return solve(sp, (0.006 * math.sin(tau * t), -0.006 + 0.0016 * br, 0), th, st)

    by, pit = (-0.022, 0.05) if not is_pig else (-0.012, 0.03)
    tilt = 0.95 if not is_pig else 0.62
    dn = head_down(sp, by, pit, 0.022 if not is_pig else 0.012, tilt)

    def graze(sp, t):
        # 뜯을 때마다 머리를 짧게 당기고, 천천히 옆으로 옮겨 간다
        n = 12 if not is_pig else 10
        b = (t * n) % 1.0
        tug = pulse(b, 0.35, 0.22)
        up = pulse(t, 0.86, 0.10)  # 한 바퀴에 한 번 고개를 조금 들고 씹는다
        side = 0.20 * math.sin(tau * t) + 0.06 * math.sin(tau * 3 * t)
        push = 0.0
        if is_pig:  # 코로 땅을 밀어 올린다
            push = 0.10 * pulse(b, 0.55, 0.35)
        k = 1 - 0.22 * up
        th = {"body": [pit, 0, 0], "chest": [dn[0] * k, 0.15 * side, 0], "neck": [dn[1] * k - 0.035 * tug, 0.5 * side, 0],
              "head": [dn[2] - 0.25 * up + (0.07 * tug if not is_pig else 0.05 - push), 0.25 * side, 0.3 * side],
              "jaw": [0.13 * (0.5 - 0.5 * math.cos(tau * n * 2 * t)) * (0.5 + 0.5 * up), 0, 0], "tail": tail(t, (0.30, 0.70), 30), **ears(t, (0.15, 0.48))}
        return solve(sp, (0.004 * math.sin(tau * t), by + 0.001 * tug, 0.004 * math.sin(tau * 2 * t)), th, st)

    def walker(w, down):
        """옆 순서 걸음: 왼뒤, 왼앞, 오른뒤, 오른앞이 1/4 바퀴씩 늦게 딛는다."""
        duty, v, T, lift = 0.66, w["v"], w["T"], w["lift"]
        half = v * T * duty / 2  # 디딘 동안 몸이 나아간 거리의 절반
        ph = {"hL": 0.0, "fL": 0.25, "hR": 0.5, "fR": 0.75}

        def fn(sp, t):
            feet = {}
            for k, o in ph.items():
                u = (t - o) % 1.0
                if u < duty:
                    s = u / duty
                    z, y, sw = half - 2 * half * s, 0.0, 0.0
                    pi = 0.55 * ease(clamp((s - 0.80) / 0.20))  # 뒤꿈치가 먼저 들린다
                else:
                    s = (u - duty) / (1 - duty)
                    m = -2 * half / duty * (1 - duty)  # 땅에 닿기 전후의 빠르기를 디딘 발에 맞춘다
                    h00, h10, h01, h11 = 2 * s**3 - 3 * s**2 + 1, s**3 - 2 * s**2 + s, -2 * s**3 + 3 * s**2, s**3 - s**2
                    z = h00 * -half + h10 * m + h01 * half + h11 * m * 0.6
                    y = lift * math.sin(math.pi * s ** 0.85) ** 1.2
                    sw = min(1.0, math.sin(math.pi * s) * 2.5)
                    pi = 0.55 * (1 - ease(clamp(s / 0.75))) + 0.55 * pulse(s, 0.28, 0.28) - 0.06 * pulse(s, 0.86, 0.14)
                feet[k] = (z, y, pi, sw)
            c2 = math.cos(tau * 2 * (t - 0.08))
            c1 = math.sin(tau * (t + 0.05))
            hd = head_down(sp, by, 0.0, 0.035, tilt) if down else (0, 0, 0)
            th = {"body": [0.006 * math.sin(tau * 2 * t), 0, 0], "pelvis": [0, 0.030 * c1, 0.018 * c1], "chest": [hd[0], -0.025 * c1, 0],
                  "neck": [hd[1] + (0.05 if not is_pig else 0.02) * c2 * (0.4 if down else 1), 0.02 * c1, 0],
                  "head": [hd[2] - 0.02 * c2, 0.01 * c1, 0],
                  "tail": [0.05 * c2, 0, 0.16 * c1 * (1.6 if is_pig else 1)], "earL": [0.05 * c2, 0, 0.05 * c2], "earR": [0.05 * c2, 0, -0.05 * c2]}
            return solve(sp, (0.007 * c1, (by if down else 0.0) - 0.006 - 0.005 * c2, 0), th, feet)
        return fn

    return {"idle": dict(fn=idle, T=8.0), "graze": dict(fn=graze, T=9.0), "walk": dict(fn=walker(walk, False), T=walk["T"], speed=walk["v"]),
            "graze_walk": dict(fn=walker(slow, True), T=slow["T"], speed=slow["v"])}


def build(name, A):
    return {"sheep": sheep, "pig": pig}[name](A)
