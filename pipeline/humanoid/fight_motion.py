"""검이나 손도끼와 둥근 방패로 싸우는 동작 (#68). training_motion.py가 부른다.

사용자가 앞 판(모션 캡처의 가벼운 검술)을 보고 "6세 아이가 휘두르는 느낌"이라고 했다. 골반이 서 있을 때보다 2 cm만 낮았고, 발이
묶인 채 팔만 움직였다. 이 판은 전투의 몸 쓰기를 키 자세로 적는다. 근거는 wiki/world/training-yard.md, 수치는 Claude가 정한 결정이다.

- 무릎을 굽혀 골반을 12~20 cm 낮추고, 방패를 앞세운다. 벨 때에는 앞발이나 뒷발을 내디디며 몸무게를 앞으로 옮긴다.
- 골반이 먼저 돌고, 가슴, 손, 칼끝의 차례로 따라온다(LEAD). 왼팔과 방패는 반대로 당겨 몸을 돌린다.
- 닿을 때까지는 말뚝을 지나칠 것처럼 빠르게 가고, 닿은 뒤에는 말뚝에 막혀 튄다. 그래서 닿기 앞뒤의 손을 따로 잇는다.
- 막다가 베는 것은 그냥 베기와 다른 공격이다: 방패로 들이받고 그 위로 내려찍거나, 방패 밑으로 다리를 벤다.

좌표: 원점은 준비 자세의 두 발 사이, +Z가 앞, +X가 왼쪽이다. 각도는 도이고, 몸의 방향(yaw)은 왼쪽으로 도는 쪽이 +다.
손목의 자리는 그쪽 어깨에서 잰 것이다.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator

import train_rig as T
from train_rig import UP, m2q, norm, q2m, rot

FPS = 60
V = lambda *a: np.array(a, float)
TILT = 38.0            # 쥔 자루가 손날에 대해 손끝 쪽으로 기운 각도
POST_R = 0.118         # 말뚝의 반지름 (training.py의 pell)
GEAR = {"sword": dict(at=0.60, edge=0.022), "axe": dict(at=0.335, edge=0.085)}  # 쥔 자리에서 닿는 곳까지, 자루의 가운데에서 날까지(m)
POST = {"sword": 1.42, "axe": 1.16}   # 준비 자세에서 말뚝까지
LEAD = dict(hip=0.030, hy=0.050, cy=0.020, pitch=0.020, roll=0.020, lw=0.015, ln=0.015)   # 손보다 먼저 가는 시간(초)
BOSS = 0.115           # 주먹의 가운데에서 방패의 쇠 꼭지 끝까지


def grip(d, e, tilt=TILT):
    """자루가 d를, 날이 e를 향하게 쥔 오른손의 세 축."""
    d = norm(d); e = norm(np.asarray(e, float) - (np.asarray(e, float) @ d) * d); c, k = np.cos(np.radians(tilt)), np.sin(np.radians(tilt))
    f, l = c * e + k * d, c * d - k * e; return np.stack([f, l, np.cross(f, l)], 1)


def boss(n, up=UP):
    """방패의 앞이 n을 보게 쥔 왼손: 주먹의 마디가 앞을 보고 엄지가 위에 있다."""
    f = norm(n); l = norm(np.asarray(up, float) - (np.asarray(up, float) @ f) * f); return np.stack([f, l, np.cross(f, l)], 1)


def stick(q, tilt=TILT):
    f, l = q.palm["R"][:, 0], q.palm["R"][:, 1]; c, k = np.cos(np.radians(tilt)), np.sin(np.radians(tilt)); return c * l + k * f, c * f - k * l


def hold_point(q): return q.wrist["R"] + q.palm["R"] @ V(0.085, 0.0, -0.028)
def fist_point(q): return q.wrist["L"] + q.palm["L"] @ V(0.085, 0.0, 0.028)


# 키의 값. 적지 않은 것은 앞 키의 값을 잇는다.
#   hip 골반(x, y, z)  hy, cy 골반과 가슴의 방향  pitch 앞으로 숙임  roll 오른쪽으로 기울임  look 머리(방향, 숙임)
#   rw, d, e, re 오른 손목, 자루, 날, 팔꿈치  lw, ln, le 왼 손목, 방패의 앞, 팔꿈치  L, R 발(x, z, 방향)  up 두 발을 든 높이  heel 두 뒤꿈치를 든 각도
READY = dict(hip=(-0.02, 0.770, -0.02), hy=-32, cy=-34, pitch=9, roll=0, look=(-4, 4),
             rw=(-0.20, 0.03, 0.03), d=(-0.10, 0.90, -0.42), e=(0.10, 0.42, 0.90), re=(-0.75, -0.55, -0.35),
             lw=(-0.05, -0.17, 0.385), ln=(-0.12, 0.05, 1), le=(0.75, -0.65, -0.1),
             L=(0.12, 0.29, -8), R=(-0.17, -0.33, -58), up=(0, 0), heel=(0, 6))
# 막는 자세: 더 낮게 웅크리고, 방패의 테 너머로 눈만 내놓는다. 칼끝은 방패 위로 앞을 겨눈다
SHIELD = dict(READY, hip=(-0.02, 0.695, 0.01), hy=-42, cy=-46, pitch=15, look=(-2, 5),
              rw=(-0.20, 0.10, 0.02), d=(0.22, 0.72, 0.66), e=(-0.10, -0.66, 0.74), re=(-0.75, -0.45, -0.45),
              lw=(-0.10, -0.03, 0.33), ln=(-0.08, 0.12, 1), le=(0.85, -0.50, -0.1), heel=(0, 12))

# 공격마다: hit(닿는 때, 높이, 말뚝의 어느 쪽 -1 오른쪽/+1 왼쪽), keys(닿을 때까지와 지나칠 자리), after(닿은 뒤의 손), body(닿은 뒤의 몸)
MOVES = {
    # 오른쪽 어깨 뒤에서 왼쪽 아래로. 앞발을 내디딘다
    "cut1": dict(hit=0.48, y=1.30, side=-1, end=1.25, keys=[
        (0.24, dict(hip=(-0.07, 0.785, -0.13), hy=-62, cy=-88, pitch=2, roll=5, look=(6, 2), rw=(-0.24, 0.17, -0.20), d=(0.10, 0.25, -0.96), e=(-0.25, 0.94, 0.22), re=(-0.75, 0.1, -0.65),
                    lw=(-0.02, -0.10, 0.42), ln=(-0.1, 0.0, 1), le=(0.7, -0.7, 0), heel=(6, 0))),
        (0.33, dict(hip=(-0.05, 0.760, -0.02), hy=-30, cy=-66, pitch=6, L=(0.13, 0.42, -8), up=(0.055, 0), heel=(-8, 14))),
        (0.42, dict(hip=(0.0, 0.730, 0.13), hy=14, cy=-12, pitch=12, rw=(-0.25, 0.20, 0.20), d=(-0.62, 0.78, 0.05), e=(0.55, 0.42, 0.72), re=(-0.7, -0.2, -0.65),
                    lw=(0.16, -0.18, 0.28), ln=(0.75, 0.0, 0.65), le=(0.6, -0.7, -0.4), L=(0.13, 0.50, -8), up=(0, 0), heel=(0, 30))),
        (0.48, dict(hip=(0.02, 0.715, 0.18), hy=26, cy=22, pitch=14, roll=-4, look=(-4, 8), rw=(0.04, -0.06, 0.45), d=(0.14, 0.34, 0.93), e=(0.80, -0.58, 0.05), re=(-0.6, -0.75, -0.2),
                    lw=(0.24, -0.26, 0.08), ln=(0.97, 0.0, 0.25), le=(0.3, -0.5, -0.85), heel=(0, 42))),
        (0.55, dict(rw=(0.34, -0.26, 0.30), d=(0.86, -0.10, 0.50), e=(0.42, -0.60, -0.68)))],
        after=[(0.09, dict(rw=(-0.02, -0.02, 0.40), d=(-0.10, 0.52, 0.85), e=(0.80, -0.45, 0.40))), (0.26, dict(rw=(-0.05, -0.04, 0.36), d=(-0.22, 0.62, 0.75), e=(0.75, -0.30, 0.55)))],
        body=[(0.10, dict(hip=(0.03, 0.705, 0.20), hy=32, cy=32, pitch=16)), (0.28, dict(hip=(0.02, 0.720, 0.16), hy=24, cy=24, pitch=13, heel=(0, 34)))]),
    # 왼쪽 어깨 너머로 감았다가 손등 쪽으로 가른다
    "cut2": dict(hit=0.46, y=1.20, side=1, end=1.25, keys=[
        (0.11, dict(hip=(0.0, 0.765, -0.05), hy=-8, cy=2, rw=(0.10, 0.22, 0.20), d=(0.15, 0.93, -0.33), e=(0.45, 0.25, 0.85), re=(-0.6, -0.6, 0.3), lw=(0.10, -0.36, 0.30), ln=(0.3, -0.1, 0.95))),
        (0.23, dict(hip=(0.03, 0.745, -0.06), hy=20, cy=42, pitch=8, roll=-4, look=(-10, 4), rw=(0.36, 0.08, 0.22), d=(0.45, 0.72, -0.52), e=(0.72, 0.05, 0.68), re=(-0.2, -0.6, 0.75),
                    lw=(0.16, -0.42, 0.20), ln=(0.55, -0.15, 0.8), le=(0.7, -0.6, -0.4), heel=(0, 22))),
        (0.32, dict(hip=(0.02, 0.735, 0.05), hy=2, cy=34, L=(0.15, 0.40, -8), up=(0.05, 0), heel=(-8, 22))),
        (0.40, dict(hip=(0.05, 0.715, 0.17), hy=-28, cy=2, pitch=12, rw=(0.36, 0.05, 0.32), d=(0.86, 0.30, 0.40), e=(-0.40, -0.05, 0.92), re=(-0.4, -0.7, 0.4),
                    lw=(0.24, -0.36, 0.10), ln=(0.85, -0.1, 0.5), L=(0.17, 0.54, -8), up=(0, 0))),
        (0.46, dict(hip=(0.06, 0.705, 0.25), hy=-40, cy=-18, pitch=13, roll=3, look=(2, 6), rw=(0.26, -0.03, 0.38), d=(0.10, 0.16, 0.98), e=(-0.99, -0.08, 0.0), re=(-0.75, -0.55, -0.1),
                    lw=(0.26, -0.30, -0.02), ln=(0.95, -0.1, -0.2), le=(0.3, -0.4, -0.9), heel=(0, 14))),
        (0.53, dict(rw=(-0.22, 0.02, 0.40), d=(-0.92, 0.10, 0.36), e=(-0.36, -0.05, -0.93)))],
        after=[(0.09, dict(rw=(0.28, 0.00, 0.34), d=(0.30, 0.40, 0.90), e=(-0.95, 0.05, 0.25))), (0.26, dict(rw=(0.24, 0.00, 0.30), d=(0.30, 0.60, 0.78), e=(-0.85, 0.20, 0.45)))],
        body=[(0.10, dict(hip=(0.05, 0.700, 0.26), hy=-46, cy=-30)), (0.28, dict(hip=(0.03, 0.720, 0.17), hy=-42, cy=-32, heel=(0, 10)))]),
    # 뒷발이 앞으로 나오며 머리 위에서 내려찍는다. 셋 가운데 가장 크다
    "cut3": dict(hit=0.66, y=1.42, side=-1, end=1.55, keys=[
        (0.32, dict(hip=(-0.02, 0.800, -0.08), hy=-58, cy=-80, pitch=-3, roll=4, look=(6, -2), rw=(-0.10, 0.33, -0.16), d=(0.18, -0.20, -0.96), e=(-0.10, 0.96, -0.20), re=(-0.75, 0.35, 0.2),
                    lw=(-0.02, 0.02, 0.42), ln=(-0.1, 0.25, 1), le=(0.8, -0.6, 0), heel=(0, 16))),
        (0.46, dict(hip=(-0.02, 0.785, 0.04), hy=-20, cy=-52, pitch=6, R=(-0.17, 0.08, -30), up=(0, 0.11), heel=(14, 24))),
        (0.59, dict(hip=(0.02, 0.745, 0.13), hy=26, cy=6, pitch=16, rw=(-0.16, 0.38, 0.20), d=(-0.22, 0.90, -0.38), e=(0.20, 0.42, 0.88), re=(-0.75, 0.2, 0.1),
                    lw=(0.18, -0.20, 0.22), ln=(0.8, 0.0, 0.6), le=(0.6, -0.6, -0.5), R=(-0.20, 0.36, -10), up=(0, 0.0), heel=(26, 0))),
        (0.66, dict(hip=(0.0, 0.690, 0.17), hy=40, cy=34, pitch=22, roll=-4, look=(-6, 6), rw=(-0.02, 0.03, 0.32), d=(0.08, 0.58, 0.81), e=(0.45, -0.75, 0.48), re=(-0.75, -0.55, 0),
                    lw=(0.24, -0.24, -0.02), ln=(0.97, 0.0, 0.2), le=(0.2, -0.4, -0.9), heel=(40, 0))),
        (0.73, dict(rw=(0.16, -0.32, 0.34), d=(0.35, -0.60, 0.72), e=(0.25, -0.70, -0.66)))],
        after=[(0.10, dict(rw=(-0.05, 0.05, 0.28), d=(0.0, 0.74, 0.67), e=(0.42, -0.72, 0.52))), (0.34, dict(rw=(-0.08, 0.0, 0.25), d=(-0.08, 0.80, 0.60), e=(0.42, -0.62, 0.62)))],
        body=[(0.11, dict(hip=(0.0, 0.675, 0.19), hy=46, cy=44, pitch=25)), (0.36, dict(hip=(0.0, 0.705, 0.14), hy=34, cy=30, pitch=17, heel=(30, 0))),
              (0.62, dict(hip=(0.0, 0.765, 0.05), hy=-8, cy=-10, pitch=9, heel=(4, 12)))]),
    # 막다가 1: 방패로 들이받아 밀어붙인 채, 테 너머로 내려찍는다
    "cut1s": dict(hit=0.62, y=1.50, side=-1, end=1.45, bash=0.28, keys=[
        (0.12, dict(hip=(-0.04, 0.670, -0.07), hy=-48, cy=-40, pitch=16, lw=(-0.10, -0.03, 0.25), heel=(8, 0))),
        (0.20, dict(L=(0.13, 0.42, -8), up=(0.05, 0))),
        (0.28, dict(hip=(0.02, 0.700, 0.31), hy=-52, cy=-66, pitch=16, look=(4, 5), rw=(-0.20, 0.24, -0.16), d=(0.05, 0.62, -0.78), e=(-0.05, 0.78, 0.62), re=(-0.8, 0.2, -0.5),
                    lw=(-0.12, -0.05, 0.44), ln=(0.0, 0.05, 1), le=(0.8, -0.6, 0), L=(0.14, 0.64, -8), up=(0, 0), heel=(0, 38))),
        (0.40, dict(hip=(0.02, 0.735, 0.28), hy=-34, cy=-58, pitch=12, rw=(-0.16, 0.33, -0.14), d=(0.10, 0.0, -1.0), e=(-0.1, 1.0, 0.0), lw=(-0.10, -0.07, 0.42))),
        (0.55, dict(hip=(0.01, 0.735, 0.29), hy=6, cy=-14, pitch=17, rw=(-0.20, 0.36, 0.16), d=(-0.30, 0.94, -0.10), e=(0.25, 0.15, 0.95), re=(-0.75, 0.1, 0), lw=(-0.02, -0.10, 0.37), heel=(0, 46))),
        (0.62, dict(hip=(0.01, 0.700, 0.29), hy=18, cy=14, pitch=20, roll=-3, look=(-6, 7), rw=(-0.06, 0.12, 0.26), d=(0.10, 0.50, 0.86), e=(0.45, -0.78, 0.40), re=(-0.8, -0.4, 0), lw=(0.06, -0.14, 0.30), ln=(0.10, 0.05, 1))),
        (0.69, dict(rw=(0.06, -0.16, 0.34), d=(0.30, -0.50, 0.80), e=(0.25, -0.72, -0.64)))],
        after=[(0.09, dict(rw=(-0.09, 0.16, 0.22), d=(0.0, 0.70, 0.71), e=(0.42, -0.72, 0.52))), (0.26, dict(rw=(-0.14, 0.12, 0.18), d=(0.0, 0.74, 0.67), e=(0.3, -0.70, 0.62)))],
        body=[(0.10, dict(hip=(0.02, 0.690, 0.29), hy=22, cy=20, pitch=21)), (0.30, dict(hip=(0.0, 0.715, 0.20), hy=-6, cy=-10, pitch=16, heel=(0, 30)))]),
    # 막다가 2: 방패로 위를 가린 채 주저앉으며 그 밑으로 다리를 벤다
    "cut2s": dict(hit=0.48, y=0.60, side=-1, end=1.30, keys=[
        (0.22, dict(hip=(-0.06, 0.655, -0.08), hy=-62, cy=-82, pitch=15, roll=8, look=(8, 8), rw=(-0.30, -0.12, -0.18), d=(-0.35, 0.10, -0.93), e=(-0.85, -0.30, 0.30), re=(-0.6, 0.0, -0.8),
                    lw=(-0.06, 0.08, 0.38), ln=(-0.05, 0.25, 1), le=(0.85, -0.5, 0), heel=(6, 4))),
        (0.32, dict(hip=(-0.03, 0.620, 0.04), hy=-28, cy=-58, pitch=20, L=(0.17, 0.44, -8), up=(0.045, 0), heel=(-6, 22))),
        (0.42, dict(hip=(0.0, 0.575, 0.15), hy=12, cy=-14, pitch=27, rw=(-0.38, -0.22, 0.12), d=(-0.88, -0.10, 0.42), e=(0.42, -0.05, 0.90), re=(-0.8, -0.1, -0.6),
                    lw=(0.02, 0.10, 0.36), ln=(0.05, 0.40, 0.9), L=(0.17, 0.50, -8), up=(0, 0), heel=(0, 40))),
        (0.48, dict(hip=(0.02, 0.555, 0.19), hy=26, cy=16, pitch=31, roll=4, look=(-2, 16), rw=(-0.02, -0.30, 0.36), d=(0.10, -0.22, 0.97), e=(0.98, -0.10, -0.1), re=(-0.8, -0.3, -0.4),
                    lw=(0.08, 0.10, 0.34), ln=(0.12, 0.45, 0.9), heel=(0, 52))),
        (0.55, dict(rw=(0.30, -0.30, 0.24), d=(0.90, -0.15, 0.40), e=(0.40, 0.0, -0.9)))],
        after=[(0.09, dict(rw=(-0.09, -0.27, 0.34), d=(-0.16, -0.06, 0.98), e=(0.96, -0.10, 0.2))), (0.26, dict(rw=(-0.14, -0.20, 0.30), d=(-0.15, 0.25, 0.95), e=(0.80, -0.50, 0.3)))],
        body=[(0.10, dict(hip=(0.02, 0.550, 0.20), hy=30, cy=24)), (0.30, dict(hip=(0.0, 0.620, 0.13), hy=6, cy=0, pitch=22, heel=(0, 34)))]),
}
# 손도끼는 검과 다르게 친다: 짧고 무거워서 손목을 채며 찍고, 날이 나무에 박힌다. 박힌 것은 몸을 뒤로 빼며 뽑고, 턱(beard)으로 걸어 당긴다.
# HOLD는 닿은 자세 그대로 있는 것이다
HOLD = "hold"
AXE = {
    # 어깨 위에서 곧게 찍고, 박힌 날을 뽑는다
    "cut1": dict(hit=0.46, y=1.36, side=-1, end=1.25, keys=[
        (0.22, dict(hip=(-0.05, 0.790, -0.12), hy=-60, cy=-84, pitch=0, roll=4, look=(6, 0), rw=(-0.18, 0.27, -0.16), d=(0.05, 0.10, -0.99), e=(-0.10, 0.99, 0.10), re=(-0.80, 0.2, -0.45),
                    lw=(-0.03, -0.08, 0.42), ln=(-0.1, 0.0, 1), le=(0.7, -0.7, 0), heel=(8, 0))),
        (0.31, dict(hip=(-0.03, 0.770, 0.00), hy=-26, cy=-60, pitch=7, L=(0.13, 0.42, -8), up=(0.06, 0), heel=(-10, 16))),
        (0.41, dict(hip=(0.01, 0.720, 0.15), hy=16, cy=-6, pitch=17, rw=(-0.18, 0.34, 0.24), d=(-0.12, 0.95, -0.30), e=(0.15, 0.30, 0.94), re=(-0.78, -0.1, -0.3),
                    lw=(0.17, -0.20, 0.22), ln=(0.80, 0.0, 0.6), le=(0.6, -0.7, -0.4), L=(0.13, 0.52, -8), up=(0, 0), heel=(0, 32))),
        (0.46, dict(hip=(0.02, 0.690, 0.19), hy=26, cy=20, pitch=23, roll=-3, look=(-4, 8), rw=(-0.02, 0.00, 0.42), d=(0.06, 0.42, 0.90), e=(0.42, -0.80, 0.36), re=(-0.7, -0.65, -0.1),
                    lw=(0.24, -0.26, 0.02), ln=(0.97, 0.0, 0.2), le=(0.3, -0.5, -0.85), heel=(0, 44))),
        (0.52, dict(rw=(0.08, -0.34, 0.34), d=(0.15, -0.55, 0.82), e=(0.3, -0.75, -0.58)))],
        after=[(0.13, HOLD), (0.27, dict(rw=(-0.12, 0.05, 0.22), d=(-0.05, 0.72, 0.68), e=(0.30, -0.65, 0.68)))],
        body=[(0.13, dict(hip=(0.03, 0.680, 0.20), hy=28, cy=22, pitch=24)), (0.27, dict(hip=(0.0, 0.735, 0.06), hy=2, cy=-16, pitch=6, heel=(0, 14)))]),
    # 왼쪽에서 손등으로 찍고, 턱으로 걸어 당긴다
    "cut2": dict(hit=0.46, y=1.16, side=1, end=1.30, keys=[
        (0.11, dict(hip=(0.0, 0.765, -0.05), hy=-8, cy=2, rw=(0.10, 0.22, 0.20), d=(0.15, 0.93, -0.33), e=(0.45, 0.25, 0.85), re=(-0.6, -0.6, 0.3), lw=(0.10, -0.36, 0.30), ln=(0.3, -0.1, 0.95))),
        (0.23, dict(hip=(0.03, 0.730, -0.06), hy=26, cy=54, pitch=10, roll=-5, look=(-12, 4), rw=(0.36, 0.10, 0.20), d=(0.45, 0.72, -0.52), e=(0.72, 0.05, 0.68), re=(-0.2, -0.6, 0.75),
                    lw=(0.16, -0.42, 0.20), ln=(0.55, -0.15, 0.8), le=(0.7, -0.6, -0.4), heel=(0, 26))),
        (0.32, dict(hip=(0.02, 0.720, 0.05), hy=4, cy=42, L=(0.15, 0.40, -8), up=(0.05, 0), heel=(-8, 24))),
        (0.40, dict(hip=(0.03, 0.700, 0.15), hy=-28, cy=4, pitch=15, rw=(0.36, 0.05, 0.32), d=(0.80, 0.40, 0.44), e=(-0.44, -0.05, 0.89), re=(-0.4, -0.7, 0.4),
                    lw=(0.24, -0.36, 0.10), ln=(0.85, -0.1, 0.5), L=(0.17, 0.54, -8), up=(0, 0))),
        (0.46, dict(hip=(0.04, 0.690, 0.22), hy=-44, cy=-24, pitch=16, roll=3, look=(2, 6), rw=(0.22, -0.02, 0.38), d=(0.12, 0.22, 0.97), e=(-0.99, -0.08, 0.0), re=(-0.75, -0.55, -0.1),
                    lw=(0.26, -0.30, -0.02), ln=(0.95, -0.1, -0.2), le=(0.3, -0.4, -0.9), heel=(0, 16))),
        (0.53, dict(rw=(-0.22, 0.02, 0.38), d=(-0.92, 0.10, 0.36), e=(-0.36, -0.05, -0.93)))],
        after=[(0.10, HOLD), (0.28, dict(rw=(0.16, 0.00, 0.26), d=(0.20, 0.55, 0.81), e=(-0.88, 0.30, 0.10)))],
        body=[(0.10, dict(hip=(0.04, 0.685, 0.22), hy=-46, cy=-28)), (0.28, dict(hip=(0.0, 0.690, 0.05), hy=-56, cy=-46, pitch=4, heel=(6, 0)))]),
    "cut3": dict(MOVES["cut3"], y=1.44, after=[(0.17, HOLD), (0.36, dict(rw=(-0.12, 0.10, 0.18), d=(-0.05, 0.86, 0.50), e=(0.30, -0.45, 0.80)))],
                 body=[(0.17, dict(hip=(0.0, 0.660, 0.20), hy=46, cy=42, pitch=28)), (0.38, dict(hip=(-0.02, 0.745, 0.05), hy=14, cy=-4, pitch=6, heel=(18, 0))), (0.64, dict(hip=(0.0, 0.765, 0.03), hy=-10, cy=-14, pitch=9, heel=(4, 12)))]),
    # 막다가 1: 방패 너머로 걸어 당기고, 끌려온 자리에 방패로 들이받는다. 검과 차례가 반대다
    "cut1s": dict(hit=0.42, y=1.46, side=-1, end=1.60, bash=0.86, keys=[
        (0.18, dict(hip=(-0.05, 0.725, -0.08), hy=-54, cy=-72, pitch=8, rw=(-0.18, 0.33, -0.12), d=(0.10, 0.25, -0.96), e=(-0.1, 0.96, 0.25), re=(-0.8, 0.2, -0.4), lw=(-0.10, -0.08, 0.36), heel=(6, 0))),
        (0.28, dict(hip=(-0.02, 0.735, 0.04), hy=-26, cy=-48, pitch=12, L=(0.13, 0.42, -8), up=(0.05, 0), heel=(-6, 18))),
        (0.37, dict(hip=(0.0, 0.725, 0.15), hy=0, cy=-12, pitch=18, rw=(-0.18, 0.36, 0.22), d=(-0.12, 0.95, -0.28), e=(0.15, 0.28, 0.95), re=(-0.78, 0.0, -0.2), lw=(-0.02, -0.16, 0.30), L=(0.13, 0.50, -8), up=(0, 0), heel=(0, 34))),
        (0.42, dict(hip=(0.01, 0.710, 0.18), hy=10, cy=10, pitch=21, look=(-4, 7), rw=(-0.04, 0.10, 0.40), d=(0.06, 0.36, 0.93), e=(0.42, -0.84, 0.32), re=(-0.75, -0.5, 0), lw=(0.06, -0.20, 0.24), ln=(0.25, 0.0, 1))),
        (0.48, dict(rw=(0.06, -0.24, 0.34), d=(0.15, -0.55, 0.82), e=(0.3, -0.75, -0.58)))],
        after=[(0.09, HOLD), (0.25, dict(rw=(-0.16, -0.04, 0.12), d=(-0.05, 0.62, 0.78), e=(0.25, -0.70, 0.60))), (0.46, dict(rw=(-0.22, 0.10, -0.12), d=(-0.05, 0.92, -0.38), e=(0.0, 0.38, 0.92)))],
        body=[(0.09, dict(hip=(0.01, 0.700, 0.18), hy=12, cy=10)), (0.25, dict(hip=(-0.02, 0.660, -0.02), hy=-26, cy=-46, pitch=8, lw=(-0.08, -0.10, 0.26), ln=(-0.05, 0.05, 1), heel=(4, 0))),
              (0.44, dict(hip=(0.02, 0.700, 0.26), hy=-52, cy=-70, pitch=17, look=(4, 5), lw=(-0.12, -0.02, 0.45), ln=(0.0, 0.05, 1), le=(0.8, -0.6, 0), heel=(0, 40))),
              (0.56, dict(hip=(0.02, 0.700, 0.25), hy=-52, cy=-70, lw=(-0.12, -0.03, 0.43)))]),
    "cut2s": dict(MOVES["cut2s"], y=0.52, after=[(0.10, HOLD), (0.30, dict(rw=(-0.16, -0.22, 0.10), d=(-0.05, 0.10, 0.99), e=(0.90, -0.30, 0.2)))],
                  body=[(0.10, dict(hip=(0.02, 0.550, 0.20), hy=28, cy=18)), (0.30, dict(hip=(-0.02, 0.625, -0.02), hy=-20, cy=-34, pitch=14, heel=(4, 10)))]),
}
HAND = ("rw", "d", "e", "re")
OVER = {"cut3c": (0.13, dict(rw=(0.02, 0.27, 0.14), d=(0.02, 0.92, -0.38), e=(0.0, 0.38, 0.92), re=(-0.75, -0.2, 0.2)))}   # 왼쪽에서 머리 위로 넘기는 자리
CHAIN = 0.34   # 닿고 이만큼 뒤에 다음 베기로 잇는다(초)
# 이어 치기: 앞 동작에서 내디딘 자리에서 바로 나간다. 이름: (키를 가져올 동작, 앞 동작)
LINK = {"cut2c": ("cut2", "cut1"), "cut3c": ("cut3", "cut2c"), "cut2sc": ("cut2s", "cut1s")}


def quats(ms):
    q = np.array([m2q(m) for m in ms])
    for i in range(1, len(q)):
        if q[i] @ q[i - 1] < 0: q[i] *= -1
    return q


class Track:
    """키를 부드럽게 잇는다. 손의 방향(d, e)은 회전으로 바꿔 잇고, 칼은 늘 가까운 쪽으로 돈다."""
    def __init__(s, keys):
        s.f, s.lo, s.hi = {}, keys[0][0], keys[-1][0]; full = []; cur = {}
        for t, k in keys: cur = {**cur, **k}; full.append((t, cur))
        for c in cur:
            if c == "e": continue
            ks = [(t, v) for (t, v), (_, k) in zip(full, keys) if c in k or (c == "d" and "e" in k)]
            if not ks: continue
            if len(ks) == 1: ks.append((ks[0][0] + 1.0, ks[0][1]))
            y = quats([grip(v["d"], v["e"]) for _, v in ks]) if c == "d" else np.array([np.atleast_1d(np.asarray(v[c], float)) for _, v in ks])
            s.f[c] = (PchipInterpolator([t for t, _ in ks], y, axis=0), ks[0][0], ks[-1][0])

    def __call__(s, t, lead=True):
        out = {}
        for c, (f, a, b) in s.f.items(): out[c] = f(np.clip(t + (LEAD.get(c, 0.0) if lead else 0.0), a, b))
        if "d" in out: out["d"] = q2m(out["d"] / np.linalg.norm(out["d"]))
        return out


class Fight:
    def __init__(s, rig, idle):
        s.rig, s.idle = rig, idle; s.ay = 0.5 * (rig.IH["foot.L"][1] + rig.IH["foot.R"][1])
        s.fq = {k: idle.foot[k] for k in "LR"}; s.leg = sum(rig.len[a, b, "L"] for a, b in (("thigh", "shin"), ("shin", "foot"))); s.stretch = 0.0; s.last = {}

    def shoulder(s, q, side):
        R, _ = T.solve(s.rig, q); k = f"upper_arm.{side}"

        def head(k): return q.hips if k == "hips" else head(s.rig.par[k]) + R[s.rig.par[k]] @ s.rig.t[k]
        return head(k)

    def pose(s, v, shift=(0, 0, 0), dy=0.0):
        q = s.idle.copy(); q.hips = np.asarray(v["hip"], float) + shift; hy, cy, pi, ro = (float(v[k][0]) if np.ndim(v[k]) else float(v[k]) for k in ("hy", "cy", "pitch", "roll"))
        # 골반에서 가슴까지 조금씩 더 돌고 더 숙인다. 숙이는 쪽은 늘 앞(+Z)이다
        for k, w, b in (("hips", 0.0, 0.45), ("spine", 0.30, 0.65), ("chest", 0.65, 0.85), ("upper_chest", 1.0, 1.0)):
            q.torso[k] = rot([1, 0, 0], pi * b) @ rot([0, 0, 1], ro * b) @ rot(UP, hy + (cy - hy) * w)
        lk = v["look"]; q.torso["head"] = rot(UP, float(lk[0]) + 0.10 * cy) @ rot([1, 0, 0], float(lk[1])); q.torso["neck"] = T.slerp(q.torso["upper_chest"], q.torso["head"], 0.5)
        for i, (k, sg) in enumerate((("L", 1), ("R", -1))):
            x, z, yaw = (float(a) for a in v[k]); F = rot(UP, yaw) @ s.fq[k]; pitch = float(v["heel"][i]); ball = V(0, -s.ay + 0.030, 0.135)
            turn = rot(UP, yaw); th = q.hips + q.torso["hips"] @ (s.rig.IH[f"thigh.{k}"] - s.rig.IH["hips"])
            for _ in range(30):   # 다리가 닿지 않으면 뒤꿈치를 더 든다
                P = rot([1, 0, 0], pitch); an = V(x, s.ay + float(v["up"][i]), z) + turn @ (ball - P @ ball if pitch > 0 else V(0, 0, 0))
                if np.linalg.norm(an - th) < 0.985 * s.leg or pitch > 58 or v["up"][i] > 0.03: break
                pitch = max(pitch, 0) + 2.0
            s.stretch = max(s.stretch, np.linalg.norm(an - th) / s.leg); q.ankle[k] = an; q.foot[k] = turn @ P @ s.fq[k]; q.toe[k] = np.array(max(pitch, 0.0))
            q.knee[k] = norm(turn @ V(0, 0, 1) + V(0.10 * sg, 0, 0.25))
        q.clav = {"L": V(4, 10), "R": V(4 + 26 * max(0.0, float(v["rw"][1])), 6 + 26 * max(0.0, float(v["rw"][2])))}
        q.fist = {"L": np.array(1.0), "R": np.array(1.0)}; q.hook = {"L": np.array(0.0), "R": np.array(0.0)}
        q.palm["R"] = v["d"]; q.palm["L"] = boss(v["ln"], V(0.18, 1, 0)); q.elbow = {"R": norm(v["re"]), "L": norm(v["le"])}
        q.wrist["R"] = s.shoulder(q, "R") + v["rw"] + V(0, dy, 0); q.wrist["L"] = s.shoulder(q, "L") + v["lw"]
        return q

    def rest(s, k): return Track([(0, k)])(0)

    def between(s, a, b, n):
        tr = Track([(0, a), (1, b)]); return [s.pose(tr(i / n, False)) for i in range(n + 1)]

    def loop(s, k, T1, amp=1.0):
        """몸무게를 두 다리 사이에서 천천히 옮기며 숨 쉰다. 처음과 끝이 같다."""
        out = []; n = int(round(T1 * FPS)); base = s.rest(k)
        for i in range(n + 1):
            a = 2 * np.pi * i / n; v = {c: np.array(x, float) for c, x in base.items()}
            v["hip"] = v["hip"] + amp * V(0.012 * np.sin(a), -0.010 * (0.5 - 0.5 * np.cos(2 * a)), 0.020 * np.sin(a + 0.6)); v["cy"] = v["cy"] + 2.5 * amp * np.sin(a - 0.4); v["pitch"] = v["pitch"] + 1.0 * amp * np.sin(2 * a)
            v["rw"] = v["rw"] + amp * V(0, 0.010 * np.sin(a - 0.8), 0.012 * np.sin(a - 0.5)); v["lw"] = v["lw"] + amp * V(0, 0.010 * np.sin(a - 0.3), 0.008 * np.sin(a)); v["d"] = rot([1, 0, 0], 3 * amp * np.sin(a - 1.0)) @ v["d"]; out.append(s.pose(v))
        return out

    def attack(s, name, gear):
        """돌려주는 것: 자세들, 닿는 일들 [때, 높이, 무엇이, 말뚝의 어느 쪽]."""
        base, prev = LINK.get(name, (name, None)); m = (AXE if gear == "axe" else MOVES)[base]; rest = SHIELD if "s" in base else READY; g = GEAR[gear]; bash = m.get("bash")
        start = s.last[prev, gear] if prev else rest
        d = round(m["hit"] * FPS) / FPS - m["hit"]; hit = m["hit"] + d   # 닿는 때는 꼭 한 프레임 위에 있다
        ks = [(t + d, k) for t, k in m["keys"]]; ks[0] = (ks[0][0], {**{k: start[k] for k in ("L", "R", "up")}, **ks[0][1]})   # 당기는 동안 두 발은 땅에 있다
        if prev:   # 앞발이 나가 있는 만큼 몸도 앞에서 감는다
            f = 0.6 * (start["L"][1] - rest["L"][1]); ks = [(t, {**k, "hip": (k["hip"][0], k["hip"][1] - 0.02, k["hip"][2] + f)} if "hip" in k and t < hit - 0.10 else k) for t, k in ks]
            if name in OVER: ks.insert(0, (OVER[name][0], OVER[name][1]))
        into = Track([(0, start)] + ks); strip = lambda k: {a: b for a, b in k.items() if a not in HAND}
        # 몸: 닿은 뒤에도 앞으로 밀다가 돌아온다. 내디딘 발은 하나씩 들어 제자리로 옮긴다
        final = {**{f: start[f] for f in "LR"}, **{f: k[f] for f in "LR" for t, k in ks if f in k and t <= hit}}; moved = [f for f in "LR" if tuple(final[f]) != tuple(rest[f])]
        keys = [(t, strip(k)) for t, k in ks if t <= hit] + [(hit + t, dict(k)) for t, k in m["body"]]; ref = max(hit, bash or 0.0); t0 = ref + CHAIN + 0.02; end = max(m["end"] + d, t0 + 0.26 * len(moved) + 0.12); end = np.ceil(end * FPS - 1e-6) / FPS; feet = []
        for f in moved:
            i = "LR".index(f); lift = lambda h: tuple(h if j == i else 0.0 for j in range(2)); a, b = np.array(final[f], float), np.array(rest[f], float)
            feet += [(t0, {f: a, "up": (0, 0)}), (t0 + 0.12, {f: 0.45 * a + 0.55 * b, "up": lift(0.05)}), (t0 + 0.24, {f: b, "up": (0, 0)})]; t0 += 0.26
        back = [(end, strip({k: v for k, v in rest.items() if k not in ("L", "R", "up")}))]; body = Track([(0, strip(start))] + keys + back); foot = Track([(0, {k: start[k] for k in ("L", "R", "up")})] + [(t, {k: v for k, v in c.items() if k in ("L", "R", "up")}) for t, c in [k for k in keys if k[0] <= hit] + feet] + [(end, {k: rest[k] for k in ("L", "R", "up")})])
        at = lambda t: {**into(t), **body(t), **foot(t)}
        y = m["y"]; want = V(m["side"] * POST_R * 0.92, y, POST[gear] - POST_R * 0.35); shift, dy = V(0, 0, 0), 0.0
        for _ in range(8):   # 날이 닿는 점이 말뚝의 겉에 오게 몸을 옮긴다. 높이는 손으로 맞춘다
            q = s.pose(at(hit), shift, dy); a, e = stick(q); o = want - (s.reach(q) + a * g["at"] + e * g["edge"]); shift = shift + V(o[0], 0, o[2]); dy += o[1]
        push = V(0, 0, 0)
        if bash:
            for _ in range(6): push = push + V(0, 0, POST[gear] - POST_R - BOSS - s.reach(s.pose(at(bash), push), "L")[2])
        last = at(hit); after = Track([(hit, {k: last[k] for k in ("rw", "re")} | dict(zip("de", s.axes(last["d"]))))] + [(hit + t, ({k: last[k] for k in ("rw", "re")} | dict(zip("de", s.axes(last["d"])))) if k == HOLD else k) for t, k in m["after"]] + [(end, {k: rest[k] for k in HAND})])
        ease = lambda x: (lambda u: u * u * (3 - 2 * u))(np.clip(x, 0, 1)); b0 = bash if bash and bash < hit else 0.10

        def state(t):
            v = at(t)
            if t > hit + 1e-6: v = {**v, **after(t)}
            stop = end - 0.08 if ref == hit else hit + 0.42; w = ease((t - b0) / (hit - b0)) * (1 - ease((t - hit - 0.16) / (stop - hit - 0.16))); b = 0.0 if not bash else ease(t / bash) * (1 - w) if t < hit and bash < hit else ease((t - hit - 0.12) / (bash - hit - 0.12)) * (1 - ease((t - bash - 0.12) / 0.3)) if bash > hit else 0.0
            v["hip"] = v["hip"] + shift * w + push * b; v["rw"] = v["rw"] + V(0, dy * ease((t - hit + 0.10) / 0.10) * (1 - ease((t - hit) / 0.35)), 0); return v
        v = state(ref + CHAIN); d_, e_ = s.axes(v["d"]); s.last[name, gear] = {k: (x if np.size(x) > 1 else float(np.ravel(x)[0])) for k, x in v.items() if k != "d"} | {"d": d_, "e": e_}
        ev = sorted(([[round(bash, 3), 1.05, "shield", 0]] if bash else []) + [[round(hit, 4), y, "blade", m["side"]]])
        print(f"{gear} {name}: 몸을 옮긴 거리 {np.round(shift, 3)}, 손의 높이 {dy:+.3f}" + (f", 들이받을 때 {push[2]:+.3f}" if bash else "")); return [s.pose(state(i / FPS)) for i in range(int(round(end * FPS)) + 1)], ev

    def axes(s, m):
        c, k = np.cos(np.radians(TILT)), np.sin(np.radians(TILT)); return c * m[:, 1] + k * m[:, 0], c * m[:, 0] - k * m[:, 1]

    def reach(s, q, side="R"):
        """팔이 실제로 닿는 손목으로 잰 쥔 자리."""
        o = s.shoulder(q, side); d = q.wrist[side] - o; n = np.linalg.norm(d); L = 0.9985 * (s.rig.len["upper_arm", "forearm", side] + s.rig.len["forearm", "hand", side])
        w = o + d * min(1.0, L / n); return w + q.palm[side] @ V(0.085, 0, -0.028 if side == "R" else 0.028)


SHIELD_R, SHIELD_OUT = 0.42, 0.016   # 방패의 반지름, 주먹의 가운데에서 널까지 (m)


def check(f, ps, gear):
    """무기가 방패나 몸을 뚫는 프레임의 수, 방패까지의 거리, 손목이 꺾인 각도, 디딘 발이 밀린 거리(mm)."""
    n, near, bend, slide = 0, 9.0, 0.0, 0.0; L = GEAR[gear]["at"] + (0.16 if gear == "sword" else 0.07); old = {}; low = 9.0
    for q in ps:
        d, _ = stick(q); h = f.reach(q); fw = q.palm["L"][:, 0]; c = f.reach(q, "L") + fw * SHIELD_OUT; R, _ = T.solve(f.rig, q); neck = f.shoulder(q, "R") * 0.5 + f.shoulder(q, "L") * 0.5; m = body = 9.0; low = min(low, q.hips[1])
        for u in np.linspace(-0.09, L, 24):
            x = h + d * u; a = abs((x - c) @ fw); b = np.linalg.norm((x - c) - ((x - c) @ fw) * fw); m = min(m, np.hypot(a, max(b - SHIELD_R, 0)))
            if u > 0.12: w = np.clip((x - q.hips) @ (neck - q.hips) / ((neck - q.hips) @ (neck - q.hips)), 0, 1.45); body = min(body, np.linalg.norm(x - q.hips - w * (neck - q.hips)))
        near = min(near, m); n += m < 0.02 or body < 0.10
        fa = R["forearm.R"] @ f.rig.R["forearm.R"].T @ norm(f.rig.H["hand.R"] - f.rig.H["forearm.R"]); bend = max(bend, np.degrees(np.arccos(np.clip(fa @ q.palm["R"][:, 0], -1, 1))))
        for s in "LR":
            ball = q.ankle[s] + q.foot[s] @ f.fq[s].T @ V(0, -f.ay + 0.03, 0.135)
            if ball[1] < 0.0315:
                if s in old: slide = max(slide, np.linalg.norm((ball - old[s])[[0, 2]]) * 1000)
                old[s] = ball
            else: old.pop(s, None)
    return n, near, bend, slide, low
