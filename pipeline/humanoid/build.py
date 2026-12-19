"""입력 그림에서 사람의 모델을 만든다. (1단계: 형태와 뼈대)

실행: python3 pipeline/humanoid/build.py pipeline/characters/father.json <출력 폴더> [복장]

무엇을 만들지는 설정의 부품 목록(parts)을 따른다. 윤곽에서는 치수만 잰다.
부품별 지침은 pipeline/parts.md에 있다.

순서:
1. analyze.py로 앞모습과 옆모습의 윤곽을 재서 몸의 각 부분을 고리 모양의 관으로 만든다.
2. 겹쳐 놓은 관들을 한 덩어리로 합치고(복셀 리메시), 목표한 면의 수까지 줄인다.
3. 관에 적어 둔 뼈의 가중치를 합친 덩어리로 옮기고, 뼈대를 넣는다.
"""
import json
import math
import os
import sys

import bpy
import bmesh  # bpy를 먼저 불러와야 한다.
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
has = lambda kind: bool(A.parts_of(cfg, kind))
os.makedirs(OUT, exist_ok=True)
H = cfg["height"]
NAME = cfg["name"]
SEG = 48

# ---------------------------------------------------------------- 그림 분석
front = A.View(os.path.join(ROOT, cfg["views"]["front"]), H)
F = A.analyze_front(front, find_hems=has("tunic"), head_step=cfg.get("head_step", 0.8))
# 팔의 길이: 앞모습의 그림에서 팔이 조금 앞으로 나와 있으면 짧게 재어진다. 어깨에서 손목까지를
# 설정의 배율로 늘인다. 배율은 팔을 앞으로 뻗은 옆모습의 그림에서 잰 팔의 길이에 맞춘다.
if cfg.get("arm_subdiv", 1) > 1:
    # 팔의 고리를 촘촘하게 나눈다. 성기면 팔꿈치처럼 좁은 굴곡이 고리 사이로 빠진다.
    _q = cfg["arm_subdiv"]
    for _a in F["arms"].values():
        for _key in ("centers", "radii", "normals"):
            _v = _a[_key]
            _out = []
            for _i in range(len(_v) - 1):
                for _j in range(_q):
                    _t = _j / _q
                    if isinstance(_v[_i], (list, tuple)):
                        _out.append([p_ + (q_ - p_) * _t for p_, q_ in zip(_v[_i], _v[_i + 1])])
                    else:
                        _out.append(_v[_i] + (_v[_i + 1] - _v[_i]) * _t)
            _out.append(_v[-1])
            _a[_key] = _out
        for _key in ("shoulder", "elbow", "wrist"):
            _a[_key] *= _q
if cfg.get("arm_scale", 1.0) != 1.0:
    for _a in F["arms"].values():
        _c0 = _a["centers"][_a["shoulder"]]
        _k = cfg["arm_scale"]
        _a["centers"] = [c if i <= _a["shoulder"] else [_c0[0] + (c[0] - _c0[0]) * _k, _c0[1] + (c[1] - _c0[1]) * _k] + list(c[2:])
                         for i, c in enumerate(_a["centers"])]
CX, S = F["cx"], front.S


def X(px):
    return (px - CX) / S


zs_head = [front.z(r[0]) for r in F["head_rings"]]
zs_torso = [front.z(r[0]) for r in F["torso_rings"]]
zs_leg = None
if cfg.get("legs_from_side") and F["legs"]:
    zs_leg = [front.z(r[0]) for r in F["legs"]["L"]["rings"]]
sides = {}
for facing in ("left", "right"):
    if facing in cfg["views"]:
        v = A.View(os.path.join(ROOT, cfg["views"][facing]), H)
        sides[facing] = (v, A.analyze_side(v, facing, zs_head, zs_torso, zs_leg))
keys = ["head_front", "head_back", "torso_front", "torso_back"] + (["leg_front", "leg_back"] if zs_leg else [])
prof = {k: np.mean([p[k] for _, p in sides.values()], axis=0) for k in keys}
if zs_leg:
    # 다리의 앞뒤 윤곽은 고르게 다듬는다. 속옷의 단이 끝나는 자리가 다리에 턱으로 남지 않게 한다.
    ker = np.array([1, 2, 3, 4, 3, 2, 1], float)
    for k in ("leg_front", "leg_back"):
        pad = np.pad(prof[k], 3, mode="edge")
        prof[k] = np.convolve(pad, ker / ker.sum(), mode="valid")
    nl = cfg.get("leg_front_near")
    if nl:
        # 옆모습에서 두 다리가 앞뒤로 엇갈려 서 있으면 윤곽의 앞선은 건너편 다리의 앞선이라서, 다리가 앞뒤로
        # 두꺼워진다. 가까운 다리의 앞선(윤곽 안의 밝기의 경계)을 찾아서, 두 앞선의 차이만큼 앞선을 뒤로 옮긴다.
        # 차이는 높이를 따라 고르게 하고, 찾기 어려운 발목 아래에서는 그 위의 값을 그대로 쓴다. (사용자의 판정:
        # 발목 위가 앞으로 튀어나오고 뒤로 쑥 들어가서 발목이 부러진 사람 같다)
        zl = np.asarray(zs_leg)
        near = np.nanmean([p["leg_front_near"] for _, p in sides.values()], axis=0)
        uni = np.mean([p["leg_front"] for _, p in sides.values()], axis=0)
        z0, z1 = nl["z_valid"]
        ok = (zl >= z0) & (zl <= z1) & np.isfinite(near)
        d = np.where(ok, near - uni, np.nan)
        o = np.argsort(zl)
        zs_, ds_ = zl[o], d[o]
        good = np.isfinite(ds_)
        dd = np.interp(zs_, zs_[good], ds_[good])  # 범위 밖에서는 끝의 값을 그대로 쓴다
        from scipy.ndimage import median_filter, gaussian_filter1d
        step_ = float(np.median(np.diff(zs_)))
        dd = median_filter(dd, size=max(3, int(round(nl.get("median", 0.04) / step_)) | 1), mode="nearest")
        dd = gaussian_filter1d(dd, nl.get("smooth", 0.03) / step_, mode="nearest")
        dd = np.maximum(dd, 0.0)  # 앞선을 앞으로 내지는 않는다
        wgt = np.clip((nl["z_end"] - zs_) / (nl["z_end"] - nl["z_full"]), 0, 1)
        wgt = wgt * wgt * (3 - 2 * wgt)
        shift = np.empty_like(dd); shift[o] = dd * wgt
        prof["leg_front"] = prof["leg_front"] + shift
        print("가까운 다리의 앞선으로 옮긴 거리(cm):", " ".join("z%.2f %.1f" % (zl[i], shift[i] * 100)
                                                 for i in range(0, len(zl), max(1, len(zl) // 12))))

# 뼈의 높이. 윤곽에서 찾은 경계와 키에 대한 비율로 정한다.
Z_NECK = front.z(F["head_bot"]) - 0.010 * H
Z_HEAD = Z_NECK + 0.045 * H
Z_CHEST = front.z(F["armpit"]) + 0.025 * H
Z_HIP = 0.49 * H
Z_SPINE = Z_HIP + 0.42 * (Z_CHEST - Z_HIP)
Z_KNEE, Z_ANKLE = 0.27 * H, 0.05 * H

# ---------------------------------------------------------------- 관 조립
bm = bmesh.new()
weights = {}
# 뼈대를 만드는 스크립트(rig.py)가 쓸 관절의 자리. 손가락과 발처럼 비율로 만든 부분의 마디를 적어 둔다.
JOINTS = {"fingers": {"L": {}, "R": {}}, "legs": {}, "feet": {}}
# 텍스처를 입힐 때 쓰는 표시: 머리카락과 수염, 묶은 머리의 관에 1을 적는다. 맨몸의 뒷모습 그림은
# 민 머리뿐이어서, 텍스처를 입히는 스크립트(texture.py)가 머리카락인 곳을 알아야 한다.
tags = {}
TAG = [0.0]
FRONT = Vector((0, -1, 0))
XAX = Vector((1, 0, 0))
UP = Vector((0, 0, 1))


def add_ring(c, a, b, ra, rb, w, n=SEG, ra_back=None):
    """ra_back: b의 반대쪽(몸의 뒤쪽) 절반에서 쓰는 폭. 달걀꼴의 단면을 만든다."""
    vs = []
    for k in range(n):
        t = 2 * math.pi * k / n
        r = ra
        if ra_back is not None and math.sin(t) < 0:
            u = -math.sin(t)
            r = ra + (ra_back - ra) * (u * u * (3 - 2 * u))
        v = bm.verts.new(Vector(c) + a * (r * math.cos(t)) + b * (rb * math.sin(t)))
        weights[v] = w(v.co) if callable(w) else dict(w)
        tags[v] = TAG[0]
        vs.append(v)
    return vs


def skin(rings, round_start=True, round_end=True):
    """고리들을 이어서 관을 만든다. 끝은 작은 고리를 하나 더 두어 둥글게 닫는다.

    옷의 밑단처럼 날카롭게 끝나야 하는 쪽은 둥글게 닫지 않는다.
    """
    rings = list(rings)
    for end, nxt in ((0, 1), (-1, -2)):
        if not (round_start if end == 0 else round_end):
            continue
        ring = rings[end]
        c = sum((v.co for v in ring), Vector()) / len(ring)
        c1 = sum((v.co for v in rings[nxt]), Vector()) / len(ring)
        d = (c - c1).normalized() if (c - c1).length > 1e-6 else Vector((0, 0, 0))
        rmin = min((v.co - c).length for v in ring)
        cap = []
        for v in ring:
            q = bm.verts.new(c + (v.co - c) * 0.6 + d * (0.4 * rmin))
            weights[q] = dict(weights[v])
            tags[q] = tags[v]
            cap.append(q)
        if end == 0:
            rings.insert(0, cap)
        else:
            rings.append(cap)
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for k in range(n):
            bm.faces.new((r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])


def clamp01(t):
    return min(1.0, max(0.0, t))


def torso_w(co):
    z = co.z
    if z >= Z_CHEST:
        return {"chest": 1}
    if z >= Z_SPINE:
        t = (z - Z_SPINE) / (Z_CHEST - Z_SPINE)
        return {"chest": t, "spine": 1 - t}
    if z >= Z_HIP:
        t = (z - Z_HIP) / (Z_SPINE - Z_HIP)
        return {"spine": t, "hips": 1 - t}
    # 치맛자락: 아래로 갈수록 허벅지를 따라간다.
    t = clamp01((Z_HIP - z) / (0.17 * H)) * 0.75
    left = clamp01(0.5 + co.x / (0.07 * H))
    return {"hips": 1 - t, "thigh.L": t * left, "thigh.R": t * (1 - left)}


def gauss(x, s):
    return math.exp(-(x / s) ** 2)


def sstep(t):
    t = clamp01(t)
    return t * t * (3 - 2 * t)


def torso_relief(u, dx, back, z, TL, sf=1.0):
    """몸통의 겉면에 넣는 근육과 뼈의 굴곡. 바깥쪽으로 미는 거리(m)를 돌려준다.

    윤곽에서는 폭과 두께만 잴 수 있다. 가슴과 배의 경계, 쇄골, 척추의 고랑처럼 바깥선 안쪽에
    있는 것은 어느 방향의 윤곽에도 나타나지 않으므로, 해부학의 구조를 알고 넣는다.
    u: 가운데에서 옆으로 간 정도(-1에서 1), dx: 같은 거리(m), back: 등 쪽인가, z: 높이.
    TL: 몸통의 기준 높이(어깨의 꼭대기, 겨드랑이, 가랑이).
    """
    M = cfg.get("muscle", 1.0)
    z_sh, z_ap, z_cr = TL
    D, T = z_sh - z_ap, z_ap - z_cr
    win = lambda lo, hi, soft: sstep((z - lo) / soft) * sstep((hi - z) / soft)
    au = abs(u)
    z_clav = z_sh - 0.10 * D
    o = 0.0
    sf2 = 0.45 + 0.55 * sf  # 옆구리까지 감싸는 근육(광배근, 외복사근)은 옆에서도 덜 줄인다.
    # 외복사근과 내복사근: 갈비뼈 아래에서 골반 위까지 옆구리를 채우는 덩어리. 앞과 뒤에 모두 걸친다.
    z_fl = z_cr + 0.50 * T
    o_wrap = M * 0.009 * gauss(au - 0.80, 0.28) * gauss(z - z_fl, 0.075)
    if not back:
        # 대흉근의 아래쪽 경계. 곧은 가로선이 아니라, 가운데와 겨드랑이 쪽으로 가면서 올라가는 활 모양이다.
        # 휘는 정도는 작게 둔다. 크게 두면 아래로 볼록한 주머니처럼 보인다. (사용자의 판정)
        # 복장뼈에서 젖꼭지의 자리까지는 평평하고, 거기에서부터 겨드랑이 쪽으로 조금씩 올라간다.
        # 처음부터 경사지면 안 된다. (사용자의 판정) 젖꼭지는 사진에서 몸통 반폭의 0.6쯤에 있다.
        u_nip = cfg.get("nipple_u", 0.6)
        t = max(0.0, au - u_nip)
        z_low = z_ap - 0.055 * T - 0.004 + cfg.get("pec_slope", 0.085) * t * sstep(t / 0.12)
        z_pc = z_ap + 0.20 * D
        z_nav = z_cr + 0.58 * T
        # 대흉근: 복장뼈에서 갈라진 두 장. 아래쪽은 경계가 뚜렷하고 위쪽은 쇄골로 완만하게 이어진다.
        # 좌우로 넓다: 복장뼈 바로 옆에서 겨드랑이의 앞벽까지 채운다.
        wide = 1.0 if 0.30 < au < 0.74 else gauss(au - (0.30 if au <= 0.30 else 0.74), 0.20)
        # 아래 경계의 턱(pec_edge: 높이가 바뀌는 폭, m)과 그 밑의 골(pec_groove: 깊이, pec_groove_w: 폭).
        # 아버지의 값(0.03, 0.005, 0.012)은 젖꼭지 높이에 가로로 깊은 주름을 남겨서, 주인공은 설정에서 넓고 얕게 한다.
        # pec_mid_lift: 복장뼈 쪽에서 아래 경계를 올리는 높이(m). 두 대흉근이 가운데에서 만나는 자리가 조금 높다.
        pe = cfg.get("pec_edge", 0.03)
        z_low += cfg.get("pec_mid_lift", 0.0) * gauss(au, cfg.get("pec_mid_w", 0.22))
        # pec_low_shift: 아래 경계 전체를 내리는 높이(m, -가 아래). 경계가 젖꼭지보다 위에 있으면 젖꼭지 바로 위에 가로줄이
        # 진다. 사람의 대흉근은 아래 경계가 젖꼭지보다 아래에 있다.
        z_low += cfg.get("pec_low_shift", 0.0)
        # pec_mid_fade: 복장뼈 쪽에서 턱을 줄이는 정도(0~1). 가운데에서는 두 대흉근이 얕은 골로 만나고 아래 경계가 흐리다.
        wide *= 1.0 - cfg.get("pec_mid_fade", 0.0) * gauss(au, 0.16)
        o += M * 0.019 * wide * gauss(z - z_pc, 0.09 if z > z_pc else 0.065) \
            * sstep((z - (z_low - 0.4 * pe)) / pe)
        o -= M * cfg.get("pec_groove", 0.005) * wide * gauss(z - (z_low - 0.014), cfg.get("pec_groove_w", 0.012))
        # 배곧은근: 가운데 선의 양옆에 선 두 기둥. 바깥쪽 경계의 골이 외복사근과 나눈다.
        z_b0 = z_ap - 0.055 * T
        o += M * 0.0045 * gauss(au - 0.22, 0.15) * win(z_nav - 0.07, z_b0 - 0.01, 0.04)
        o -= M * 0.0025 * gauss(au - 0.50, 0.05) * win(z_nav - 0.05, z_b0 - 0.03, 0.04)
        # 골반 위의 골: 옆구리에서 사타구니로 비스듬히 내려간다. 외복사근의 아래쪽 경계다.
        zi = z_cr + 0.14 * T + 0.25 * T * au ** 1.3
        o -= M * 0.004 * gauss(z - zi, 0.013) * sstep((au - 0.2) / 0.15) * sstep((1.0 - au) / 0.1)
        # 삼각근과 대흉근 사이의 골: 쇄골의 바깥쪽에서 겨드랑이로 비스듬히 내려간다.
        ug = 0.80 + 0.14 * clamp01((z_clav - z) / max(1e-6, z_clav - z_ap))
        o -= M * 0.004 * gauss(au - ug, 0.045) * win(z_ap + 0.01, z_clav - 0.01, 0.03)
        # 복장뼈의 골과 목 아래의 오목한 자리.
        o -= 0.006 * gauss(u, 0.075) * win(z_ap - 0.055 * T, z_clav - 0.01, 0.03)
        o -= 0.006 * gauss(u, 0.09) * gauss(z - (z_clav - 0.008), 0.012)
        # 쇄골: 목 아래에서 어깨의 끝으로 조금 올라가며 뻗는 뼈. 그 위는 오목하다.
        zc = z_clav - 0.012 + 0.03 * au
        o += 0.009 * gauss(z - zc, 0.009) * sstep((au - 0.06) / 0.06) * sstep((1.0 - au) / 0.15)
        o -= 0.007 * gauss(z - zc - 0.024, 0.016) * gauss(au - 0.45, 0.35)
        # 배의 가운데 선과 배꼽.
        o -= 0.003 * gauss(u, 0.05) * win(z_nav + 0.02, z_ap - 0.055 * T - 0.01, 0.03)
        # 갈비뼈의 아래쪽 경계: 복장뼈의 끝에서 옆구리로 비스듬히 내려가는 얕은 골.
        o -= 0.0025 * gauss(z - (z_ap - 0.075 * T - 0.16 * au), 0.012) * sstep((au - 0.08) / 0.1) * sstep((0.75 - au) / 0.15)
        o -= 0.007 * gauss(dx, 0.009) * gauss(z - z_nav, 0.008)
    else:
        z_cleft = z_cr + 0.28 * T  # 엉덩이의 골이 시작하는 높이
        z_lum = z_cr + 0.60 * T
        z_scap = z_ap + 0.35 * D
        # 척추의 고랑: 등 위쪽에서는 얕고 좁으며, 허리에서 깊고 넓다. 양옆에 척추를 세우는 근육이 기둥처럼 선다.
        lum = gauss(z - z_lum, 0.10)
        o -= (0.0035 + 0.0065 * lum) * gauss(u, 0.085 + 0.04 * lum) * win(z_cleft + 0.02, z_clav, 0.07)
        o += M * 0.0055 * gauss(au - 0.25, 0.13) * win(z_cleft + 0.03, z_ap - 0.03, 0.08)
        # 승모근: 목덜미에서 어깨뼈 사이로 내려오는 마름모. 등 위쪽의 가운데를 채운다.
        o += M * 0.008 * gauss(au - 0.24, 0.22) * gauss(z - (z_ap + 0.62 * D), 0.07)
        # 어깨뼈: 안쪽 가장자리에 골이 있고, 아래쪽 끝 밑은 조금 꺼진다.
        o += M * 0.015 * gauss(au - 0.52, 0.20) * gauss(z - z_scap, 0.055)
        o -= M * 0.003 * gauss(au - 0.30, 0.08) * gauss(z - z_scap, 0.07)
        o -= M * 0.003 * gauss(au - 0.5, 0.3) * gauss(z - (z_scap - 0.085), 0.035)
        # 광배근: 겨드랑이의 뒷벽에서 허리로 좁아지는 넓은 날개. 안쪽 경계와 아래쪽 경계에 얕은 골이 있다.
        zl = z_ap - 0.09
        o_wrap += M * 0.020 * gauss(au - 0.74, 0.24) * gauss(z - zl, 0.11 if z < zl else 0.06)
        o -= M * 0.002 * gauss(au - 0.42, 0.10) * win(z_lum, z_ap - 0.03, 0.06)
        o -= M * 0.0035 * gauss(z - (z_lum + 0.02 + 0.16 * au), 0.026) * sstep((au - 0.2) / 0.3) * sstep((0.9 - au) / 0.2)
        # 옆구리의 접힌 살: 광배근의 아래와 골반 위의 살 사이에 가로로 얕게 접힌다. (맨몸의 뒷모습 사진)
        o -= 0.003 * gauss(z - (z_fl + 0.055), 0.02) * sstep((au - 0.45) / 0.3)
        # 엉덩이: 대둔근을 기준으로 만든다. 좌우로 퍼진 둥근 혹 하나로 만들면 찌부러진 찰흙처럼 보인다. (사용자의 판정)
        # - 대둔근은 엉치뼈 옆에서 시작해서 바깥 아래로 비스듬히 내려간다. 안쪽 가장자리(골 쪽)는 가파르게 서고,
        #   바깥쪽은 넓적다리 옆으로 완만하게 넘어간다. 위쪽 바깥의 모서리는 비스듬히 잘려 있다(그 자리는 중둔근이다).
        # - 가장 나온 자리는 가운데가 아니라 아래쪽 3분의 1이다. 위로는 허리까지 길게 줄어들고, 아래로는 짧게 말려 들어간다.
        # - 두 덩어리 사이의 위쪽에는 엉치뼈를 덮은 평평한 세모꼴이 있고, 그 아래 꼭짓점에서 골이 시작한다.
        # 덩어리의 아래쪽 윤곽은 가로로 곧지 않다. 골 가까이에서 가장 낮고 바깥으로 갈수록 올라가는 활 모양이다.
        # 옆모습의 윤곽만 따르면 말려 들어가는 높이가 좌우로 똑같아서, 엉덩이 아래의 그늘이 곧은 가로 띠가 된다.
        z_pk = z_cr + 0.057 * H + 0.035 * H * (max(0.0, au - 0.35) / 0.65) ** 2  # 가장 나온 높이
        up = (0.050 - 0.020 * au) * H  # 위쪽으로 줄어드는 길이. 바깥으로 갈수록 짧다.
        gz = gauss(z - z_pk, up if z > z_pk else cfg.get("glute_under", 0.026 * H))
        gx = sstep((au - 0.04) / 0.22) * sstep((1.02 - au) / 0.42)
        o += M * cfg.get("glute", 0.030) * gx * gz
        # 바깥쪽은 말려 들어가지 않고 넓적다리의 옆으로 곧게 내려간다. 그 자리를 채워서 그늘이 바깥에서 끊기게 한다.
        o += M * 0.011 * gauss(au - 0.85, 0.24) * gauss(z - (z_cr + 0.02 * H), 0.035 * H)
        # 중둔근: 대둔근의 위쪽 바깥, 엉덩뼈 능선 아래의 작은 덩어리.
        o += M * 0.008 * gauss(au - 0.72, 0.20) * gauss(z - (z_cr + 0.130 * H), 0.03 * H)
        # 엉치뼈의 세모꼴: 두 덩어리 사이에서 조금 꺼진 평평한 자리.
        o -= 0.006 * gauss(u, 0.16) * gauss(z - (z_cr + 0.115 * H), 0.024 * H)
        # 골: 세모꼴의 아래 꼭짓점에서 시작해서 아래로 갈수록 깊어진다.
        o -= 0.020 * gauss(u, 0.065) * sstep((z_cleft - z) / 0.06)
    return o * sf + o_wrap * sf2


def apply_relief(ring, x, y, ra, rb, z, TL, k=1.0):
    y_front0, y_back0 = min(v.co.y for v in ring), max(v.co.y for v in ring)
    y0 = {v: v.co.y for v in ring}
    for v in ring:
        dx, dy = v.co.x - x, v.co.y - y
        side = sstep(abs(dy) / (0.3 * rb))  # 옆구리에서는 앞의 굴곡과 등의 굴곡을 모두 줄인다.
        o = k * torso_relief(dx / ra, dx, dy > 0, z, TL, side)
        nrm = Vector((dx / (ra * ra), dy / (rb * rb), 0))
        if nrm.length > 1e-9:
            nrm.normalize()
            v.co.x += nrm.x * o
            v.co.y += nrm.y * o
    # 옆모습의 윤곽은 이미 근육의 가장 나온 자리를 잰 것이다. 굴곡을 더한 뒤에 그보다 더 나오면
    # 나온 만큼 그쪽 면 전체를 뒤로 물린다. 물리지 않으면 가슴이 옆에서 너무 튀어나온다. (사용자의 판정)
    over_f = y_front0 - min(v.co.y for v in ring)
    over_b = max(v.co.y for v in ring) - y_back0
    for v in ring:
        w = sstep(abs(y0[v] - y) / (0.5 * rb))
        if y0[v] < y and over_f > 0:
            v.co.y += over_f * w
        elif y0[v] >= y and over_b > 0:
            v.co.y -= over_b * w


def build_torso():
    global torso_at, TORSO_TL
    k = cfg.get("torso_depth_scale", 1.0)
    rows, rings, kqs = [], [], []
    # 어깨의 꼭대기: 목에서 내려오는 비탈이 끝나고 폭이 다 벌어지는 줄.
    sh_top = next((r for r, c, h in F["torso_rings"] if h >= 0.95 * F["half_armpit"]), F["armpit"])
    taper = cfg.get("shoulder_depth_taper", 0.42)
    for (row, c, h), yf, yb in zip(F["torso_rings"], prof["torso_front"], prof["torso_back"]):
        # 어깨보다 위(목으로 올라가는 비탈)에서는 폭이 주는 만큼 두께도 줄인다.
        # trap_thin_above_shoulder가 참이면 어깨의 꼭대기보다 위에서만 줄인다. 거짓이면(아버지의 값) 폭이
        # 겨드랑이보다 좁은 줄 모두에서 줄어서, 허리가 좁은 역삼각형의 몸은 허리와 골반이 옆에서 얇아진다.
        kk = k
        if row < sh_top or not cfg.get("trap_thin_above_shoulder", False):
            kk = k * min(1.0, h / F["half_armpit"]) ** cfg.get("trap_thin", 0.6)
        # 승모근을 줄인다: 목에 가까울수록 폭을 더 줄여서, 목에서 어깨로 내려가는 비탈을 낮춘다.
        # 가운데만 줄이면 목 둘레에 깃 같은 턱이 생긴다.
        if row < sh_top and cfg.get("trap_reduce"):
            t = (row - F["head_bot"]) / max(1.0, sh_top - F["head_bot"])
            h = h * (1 - cfg["trap_reduce"] * (1 - clamp01(t)) ** 0.8)
        # 어깨는 가슴보다 얇다. 겨드랑이에서 어깨의 꼭대기로 올라가면서 두께를 줄인다.
        # 줄이지 않으면 몸통의 윗부분이 팔의 앞뒤로 튀어나와서 상자처럼 보인다.
        if row < F["armpit"]:
            kk *= 1 - taper * clamp01((F["armpit"] - row) / max(1.0, F["armpit"] - sh_top)) ** 1.5
        # 어깨의 모서리를 둥글린다. 그대로 두면 팔의 반구 위로 몸통의 모서리가 튀어나온다.
        if row >= sh_top:
            h = h * (1 - cfg.get("shoulder_round", 0.0) * clamp01(1 - (row - sh_top) / (0.04 * H * S)) ** 2)
        rows.append((row, X(c), (yf + yb) / 2, h / S, (yb - yf) / 2 * kk, (yb - yf) / 2 * k))
        # 맨몸에서는 몸통의 아래쪽 끝을 조금씩 줄여서 다리 안쪽으로 넣는다.
        # 같은 크기로 끝내면 몸통의 끝이 다리의 겉에 줄로 남는다.
        kq = 1.0
        if not F["hems"] and F["crotch"]:
            # 다리의 윗부분이 골반의 겉면을 대신하므로, 몸통은 그 구간에서 넉넉히 줄여서 속에 숨긴다.
            # 덜 줄이면 둥글어진 허벅지 사이로 몸통의 겉면이 비어져 나와서 엉덩이에 가로 띠가 생긴다.
            kq = 1 - 0.9 * sstep(1 - (F["crotch"] - row) / (0.062 * H * S))
        kqs.append(kq)
    T = np.column_stack([np.array(rows), kqs])
    sub = cfg.get("torso_subdiv", 1)
    if sub > 1:
        # 고리 사이를 곧게 이으면 몸통에 가로 줄무늬가 생긴다. 고리를 촘촘하게 나누고 고르게 다듬는다.
        for i in (2, 3, 4, 5):
            T[2:-2, i] = A._smooth(T[:, i], 3)[2:-2]
        rr = np.linspace(T[0, 0], T[-1, 0], (len(T) - 1) * sub + 1)
        T = np.column_stack([rr] + [np.interp(rr, T[:, 0], T[:, i]) for i in range(1, 7)])
        for i in (2, 3, 4, 5):
            T[sub:-sub, i] = A._smooth(T[:, i], 2 * sub + 1)[sub:-sub]
    relief = cfg.get("relief", False)
    TORSO_TL = (front.z(sh_top), front.z(F["armpit"]), front.z(F["crotch"]) if F["crotch"] else 0.43 * H)
    mid = cfg.get("midline_depth")
    for row, x, y, ra, rb, rb_full, kq in T:
        ring = add_ring((x, y, front.z(row)), XAX, FRONT, ra * kq, rb * kq, torso_w, n=128 if relief else SEG)
        # 가운데 선의 두께를 옆모습의 윤곽으로 되돌린다. 어깨 위에서 두께를 줄이는 처리(trap_thin, 어깨의
        # 두께 줄이기)는 고리 전체를 얇게 해서, 옆모습에서 목의 앞(목과 가슴이 만나는 곳)과 뒤(승모근)가
        # 사진보다 들어간다. 어깨의 옆은 얇은 채로 두고, 가운데에서 가까운 곳만 잰 두께로 늘린다.
        # 굴곡(쇄골 사이의 오목한 곳 등)을 넣기 전에 늘려야 굴곡의 깊이가 함께 커지지 않는다.
        if mid and rb > 1e-6 and rb_full > rb:
            sc = rb_full / rb - 1
            for v in ring:
                dy = v.co.y - y
                sig = mid.get("sigma_front", 0.06) if dy < 0 else mid.get("sigma_back", 0.09)
                v.co.y = y + dy * (1 + sc * gauss(v.co.x - x, sig))
        if relief:
            apply_relief(ring, x, y, ra, rb, front.z(row), TORSO_TL)
        rings.append(ring)
    skin(rings, round_end=not F["hems"])
    rows = np.array(rows)
    at = lambda row: [float(np.interp(row, rows[:, 0], rows[:, i])) for i in (1, 2, 3, 4)]
    torso_at = at

    # 허리띠: 조인 자리에 모서리가 선 띠를 두른다. 띠가 없으면 조인 자리가 살이 접힌 것처럼 보인다.
    if F["belt_row"] and has("belt"):
        t = cfg.get("belt_thickness", 0.004 * H)
        half = cfg.get("belt_width", 0.022 * H) / 2 * S
        band = []
        for row in (F["belt_row"] - half, F["belt_row"] + half):
            x, y, ra, rb = at(row)
            band.append(add_ring((x, y, front.z(row)), XAX, FRONT, ra + t, rb + t, torso_w))
        skin(band, False, False)

    # 허리에 매단 물건: 몸통의 앞쪽 옆에 붙인다.
    sides_hung = {-1 if p["side"] == "R" else 1 for p in A.parts_of(cfg, "hung_item")}
    for acc in F["accessories"]:
        if acc["side"] not in sides_hung:
            continue
        rg = []
        for row, h, ex in acc["rings"]:
            x, y, ra, rb = at(row)
            e = ex / S
            rg.append(add_ring((x + acc["side"] * (h / S - 0.2 * e), y - 0.5 * rb, front.z(row)), XAX, FRONT,
                               1.2 * e, max(0.45 * rb, 1.2 * e), torso_w))
        skin(rg)
    return (prof["torso_front"][0] + prof["torso_back"][0]) / 2


def face_landmarks():
    """옆모습의 앞쪽 윤곽에서 코끝, 미간(코의 뿌리), 코밑을 찾는다."""
    z, y = np.array(zs_head), np.array(prof["head_front"], float)
    zt, zb = z.max(), z.min()
    hh = zt - zb
    band = lambda lo, hi: [i for i in range(len(z)) if lo <= z[i] <= hi]
    i_tip = min(band(zb + 0.30 * hh, zb + 0.55 * hh), key=lambda i: y[i])
    i_nas = max(band(z[i_tip] + 0.03 * hh, z[i_tip] + 0.25 * hh), key=lambda i: y[i])
    i_sub = max(band(z[i_tip] - 0.12 * hh, z[i_tip] - 0.02 * hh), key=lambda i: y[i])
    return dict(tip=z[i_tip], nasion=z[i_nas], sub=z[i_sub], y_nas=y[i_nas], y_sub=y[i_sub],
                top=zt, bot=zb, hh=hh)


def detail_head_ring(ring, cx, yc, z, y_front, y_base, LM):
    """머리의 고리 하나에 얼굴의 굴곡을 넣는다.

    코는 얼굴의 가운데에만 있으므로 옆모습의 윤곽을 고리 전체에 쓰지 않고 가운데에만 더한다.
    눈두덩은 미간의 양옆을 눌러서 만든다. 수염과 머리카락은 경계에서 단이 지게 살짝 띄운다.
    """
    t_nose = clamp01((LM["nasion"] - z) / max(1e-6, LM["nasion"] - LM["tip"]))
    sig = (0.007 + 0.006 * t_nose) * H
    bump = min(0.0, y_front - y_base)
    z_eye = LM["nasion"] - 0.007 * H
    z_brow = LM["nasion"] + 0.009 * H
    for v in ring:
        dx, dy = v.co.x - cx, v.co.y - yc
        ang = math.degrees(math.atan2(abs(dx), -dy))  # 0: 정면, 90: 옆, 180: 뒤
        rad = Vector((dx, dy, 0))
        rad = rad.normalized() if rad.length > 1e-6 else Vector((0, -1, 0))
        off = 0.0
        if has("beard") and ang < 125:
            # 콧수염은 코밑에서 시작하고, 볼의 수염은 귀 쪽으로 가면서 코끝의 높이까지 올라간다.
            zl = (LM["sub"] - 0.002 * H) + sstep((ang - 30) / 65) * (LM["tip"] + 0.004 * H - (LM["sub"] - 0.002 * H))
            # 수염의 두께는 설정의 beard_step(키에 대한 비율)으로 정한다. 짧게 다듬은 수염은 얇게 둔다.
            off = max(off, cfg.get("beard_step", 0.003) * H * sstep((zl - z) / (cfg.get("step_soft", 0.004) * H))
                      * sstep((125 - ang) / 12))
        if has("hair"):
            if ang < 50:
                zl = LM["top"] - 0.17 * LM["hh"]
            elif ang < 88:
                zl = LM["top"] - 0.17 * LM["hh"] + sstep((ang - 50) / 38) * (LM["nasion"] + 0.012 * H - (LM["top"] - 0.17 * LM["hh"]))
            else:
                zl = LM["nasion"] + 0.012 * H + sstep((ang - 88) / 25) * (LM["bot"] + 0.22 * LM["hh"] - (LM["nasion"] + 0.012 * H))
            # 이마의 머리선에는 단을 두지 않는다. 얼굴 둘레에 단이 이어지면 두건을 쓴 것처럼 보인다.
            off = max(off, cfg.get("hair_step", 0.0022) * H * sstep((z - zl) / (cfg.get("step_soft", 0.004) * H))
                      * sstep((ang - 45) / 30))
        if dy < 0:
            v.co.y += bump * math.exp(-(dx / sig) ** 2)
            g = math.exp(-((abs(dx) - 0.019 * H) / (0.012 * H)) ** 2) * math.exp(-((z - z_eye) / (0.008 * H)) ** 2)
            v.co.y += 0.009 * H * g
            # 눈썹뼈: 눈두덩 위에서 앞으로 조금 나온다.
            g = math.exp(-((abs(dx) - 0.020 * H) / (0.018 * H)) ** 2) * math.exp(-((z - z_brow) / (0.006 * H)) ** 2)
            v.co.y -= 0.0035 * H * g
        v.co.x += rad.x * off
        v.co.y += rad.y * off


def side_y(px):
    """왼쪽 옆모습 그림의 가로 픽셀을 몸의 앞뒤 좌표 y(m)로 바꾼다."""
    sv, sp = sides["left"]
    return (px + sp["f0"]) / sv.S if sp["sign"] < 0 else -(px - sp["f0"]) / sv.S


def bald_profile():
    """머리카락과 수염을 민 그림에서 머리의 폭과 앞뒤의 선, 얼굴의 기준점을 잰다.

    민 그림은 몸의 그림에서 머리만 고친 것이어서 틀이 같다. 배율과 기준은 몸의 그림의 것을 쓴다.
    """
    hv = cfg["head_views"]
    bf = A.View(os.path.join(ROOT, hv["front"]), H)
    bs = A.View(os.path.join(ROOT, hv["left"]), H)
    sv, sp = sides["left"]
    z_top = front.z(bf.top)
    zz = np.arange(z_top - 0.002 * H, front.z(F["head_bot"]) - 0.01 * H, -0.0017 * H)
    zz = np.array([z for z in zz if bf.segs(front.row(z), 1) and bs.segs(sv.row(z), 1)])
    cx, w, yf, yb = [], [], [], []
    for z in zz:
        segs = [q for q in bf.segs(front.row(z), 2) if q[0] <= CX <= q[1]] or bf.segs(front.row(z), 1)
        a, b = segs[0]
        cx.append(X((a + b) / 2)); w.append((b - a) / 2 / S)
        a, b = max(bs.segs(min(max(sv.row(z), bs.top + 1), bs.bot - 1), 1), key=lambda q: q[1] - q[0])
        f, k = (side_y(a), side_y(b)) if sp["sign"] < 0 else (side_y(b), side_y(a))
        yf.append(f); yb.append(k)
    cx, w, yf, yb = np.array(cx), A._smooth(w, 5), A._smooth(yf, 3), A._smooth(yb, 7)
    # 턱의 밑: 앞의 선이 턱끝에서 뒤로 급하게 들어가는 자리.
    # 턱끝은 얼굴에서 가장 앞에 있는 점이 아니다(입술이 더 나온다). 정수리에서 키의 0.112배 아래부터
    # 내려가면서, 앞의 선이 바로 위보다 1.5 cm 넘게 뒤로 들어가는 첫 자리를 턱의 밑으로 본다.
    kq = max(2, int(0.015 * H / (zz[0] - zz[1])))
    i_end = int(np.argmax(zz < z_top - 0.112 * H))  # 코밑보다 아래에서 시작한다
    while i_end < len(zz) - 1 and yf[i_end] < yf[i_end - kq:i_end].min() + 0.015:
        i_end += 1
    i_pog = i_end - kq + int(np.argmin(yf[i_end - kq:i_end]))
    zc = float(zz[i_end])
    hh = z_top - zc
    band = lambda lo, hi: [i for i in range(len(zz)) if lo <= zz[i] <= hi]
    i_tip = min(band(zc + 0.30 * hh, zc + 0.55 * hh), key=lambda i: yf[i])
    i_nas = max(band(zz[i_tip] + 0.03 * hh, zz[i_tip] + 0.25 * hh), key=lambda i: yf[i])
    i_sub = max(band(zz[i_tip] - 0.12 * hh, zz[i_tip] - 0.02 * hh), key=lambda i: yf[i])
    # 입술: 코밑과 턱끝 사이에서 윗입술과 아랫입술이 앞으로 나오고, 그 사이가 입의 틈이다.
    mid = band(zz[i_pog] + 0.04 * hh, zz[i_sub] - 0.02 * hh)
    zm = (zz[mid[0]] + zz[mid[-1]]) / 2
    i_ul = min([i for i in mid if zz[i] >= zm], key=lambda i: yf[i])
    i_ll = min([i for i in mid if zz[i] < zm], key=lambda i: yf[i])
    i_sto = max(range(i_ul, i_ll + 1), key=lambda i: yf[i]) if i_ll > i_ul else (i_ul + i_ll) // 2
    # 귀는 머리의 폭에 넣지 않는다.
    ear_top, ear_bot = zz[i_nas] + 0.010 * H, zz[i_sub] - 0.004 * H
    eb = np.where((zz < ear_top) & (zz > ear_bot))[0]
    w_ear = float(w[eb].max())
    i0, i1 = eb[0], eb[-1]
    w[i0:i1 + 1] = np.minimum(w[i0:i1 + 1], np.interp(zz[i0:i1 + 1], [zz[i1 + 1], zz[i0 - 1]], [w[i1 + 1], w[i0 - 1]]))
    LMb = dict(top=z_top, bot=zc, hh=hh, tip=float(zz[i_tip]), nasion=float(zz[i_nas]), sub=float(zz[i_sub]),
               pog=float(zz[i_pog]), sto=float(zz[i_sto]), y_nas=float(yf[i_nas]), y_sub=float(yf[i_sub]),
               y_pog=float(yf[i_pog]), y_tip=float(yf[i_tip]), ear_top=float(ear_top), ear_bot=float(ear_bot))
    if os.environ.get("DBG"):
        print("BALD", {k: round(v, 3) for k, v in LMb.items()}, "w_ear", round(w_ear, 3))
    return dict(zz=zz, cx=cx, w=w, yf=yf, yb=yb, LM=LMb, i_end=i_end)


def hair_lines(ang, LM):
    """얼굴이 드러나는 범위. 수염의 윗선과 머리선의 높이(m)를 둘레의 각도(0은 정면, 90은 옆)로 돌려준다."""
    zb_, zh_ = -1e9, 1e9
    if has("beard"):
        # 콧수염은 코밑에서 시작한다. 볼의 수염은 입꼬리에서 귀 앞의 구레나룻까지 비스듬히 올라간다.
        # 윗선이 가로로 누우면 얼굴의 아래를 천으로 가린 것처럼 보인다.
        lo = LM["sub"] + 0.004 * H
        zb_ = lo + sstep((ang - 22) / 68) ** 1.3 * (LM["ear_top"] - 0.012 * H - lo)
    if has("hair"):
        # 뒤로 넘겨 묶은 머리: 이마의 머리선은 높고, 관자놀이를 지나 귀의 앞에서 귀의 위쪽으로 내려온다.
        fore = LM["top"] - 0.24 * LM["hh"]
        temple = LM["ear_top"] + 0.004 * H
        # 머리선은 곧은 가로선이 아니다. 이마의 가운데에서 가장 높고, 관자놀이로 가면서 둥글게 내려온다.
        # 곧은 선이면 모자의 테로 보인다.
        zh_ = fore + clamp01(ang / 88) ** 2.4 * (temple - fore)
        if ang > 92:
            zh_ = temple + sstep((ang - 92) / 22) * (LM["bot"] + 0.22 * LM["hh"] - temple)
    else:
        zh_ = -1e9
    return zb_, zh_


def bald_section(BL, i):
    """민 머리의 i번째 높이의 단면: 가운데, 바탕면의 앞, 윤곽과 바탕면의 차이, 뒤, 반폭."""
    zz, yf, yb, LM = BL["zz"], BL["yf"], BL["yb"], BL["LM"]
    line = lambda z, z0, y0, z1, y1: y0 + (y1 - y0) * (z - z0) / (z1 - z0)
    z = float(zz[i])
    z_occ = LM["sub"] - 0.004 * H              # 이 아래에서 뒤통수는 목이 된다
    i_occ = int(np.argmin(abs(zz - z_occ)))
    z_fore = LM["nasion"] + 0.030 * H           # 눈썹뼈 위의 이마
    y_fore = float(yf[int(np.argmin(abs(zz - z_fore)))])
    if z >= z_fore or z < LM["pog"]:
        base = float(yf[i])
    elif z >= LM["sub"]:
        base = line(z, z_fore, y_fore, LM["sub"], LM["y_sub"])
    else:
        base = line(z, LM["sub"], LM["y_sub"], LM["pog"], LM["y_pog"])
    bump = float(yf[i]) - base
    back = float(yb[i])
    if z < z_occ:  # 턱: 뒤쪽은 귀 밑에서 턱끝 쪽으로 당겨진다. 그 뒤는 목이 채운다.
        t = (z_occ - z) / max(1e-6, z_occ - zz[BL["i_end"]])
        back = float(yb[i_occ]) + (base + 0.085 - float(yb[i_occ])) * t ** 1.3
    # 턱은 입의 높이에서 턱끝으로 가면서 좁아진다. 앞모습의 윤곽에는 턱의 뒤에 있는 목이 섞여 있어서,
    # 폭을 그대로 쓰면 턱이 상자가 되고 그 위에 얹는 수염도 좁아지지 못한다. 목은 따로 만든다.
    hw = float(BL["w"][i])
    if z < LM["sto"]:
        hw *= 1 - 0.38 * clamp01((LM["sto"] - z) / max(1e-6, LM["sto"] - float(zz[BL["i_end"]]))) ** 1.5
    return float(BL["cx"][i]), base, bump, back, hw


def shell_ring(ring, cx, yc, z, LM, BL):
    """머리카락과 수염의 껍질. 수염과 머리카락이 있는 그림의 윤곽으로 만든 고리에서, 얼굴이 드러나는
    범위의 점을 민 머리의 속으로 밀어 넣는다. 그러면 그 자리에서는 민 머리의 얼굴이 겉으로 나온다.
    수염과 머리카락의 두께는 두 그림의 윤곽의 차이에서 나온다.

    경계에서는 넓은 구간에 걸쳐 조금씩 밀어 넣는다. 좁은 구간에서 한 번에 밀어 넣으면 경계에 단이 져서,
    머리카락은 모자처럼, 수염은 천처럼 보인다. 머리카락과 수염은 경계에서 두께가 0에서 시작한다.
    """
    L2 = BL["LM"]
    zz = BL["zz"]
    ib = int(np.argmin(abs(zz - z)))
    first = int(np.argmax(BL["w"] >= 0.3 * BL["w"].max()))
    inside = ib <= BL["i_end"] and z > float(zz[BL["i_end"]]) - 0.004 * H and z < L2["top"]
    if inside:
        cb, base, _, back, hw = bald_section(BL, max(ib, first))
        ycb, hd = (base + back) / 2, max((back - base) / 2, 0.02)
        if z > float(zz[first]):  # 정수리의 반구
            cs = math.sqrt(max(1e-4, 1 - clamp01((z - float(zz[first])) / max(1e-6, L2["top"] - float(zz[first]))) ** 2))
            hw, hd = hw * cs, hd * cs
    for v in ring:
        dx, dy = v.co.x - cx, v.co.y - yc
        ang = math.degrees(math.atan2(abs(dx), -dy))
        zb_, zh_ = hair_lines(ang, L2)
        rh = 0.016 * H   # 이 구간은 정수리의 반구가 시작하기 전에 끝나야 한다. 반구의 고리는 밀어 넣지 않는다.
        rb = (0.010 + 0.030 * sstep((ang - 20) / 40)) * H   # 콧수염은 좁게, 볼에서는 넓게
        covered = max(sstep((zb_ - z) / rb), sstep((z - zh_) / rh), sstep((ang - 108) / 10))
        # 민 머리의 겉면까지의 거리 tb (껍질의 점은 1). 가운데에서 같은 방향으로 쏜 반직선과 민 머리의
        # 타원이 만나는 자리다.
        tb, tr = 0.70, 0.0
        if inside:
            px, py = (cx - cb) / hw, (yc - ycb) / hd
            qx, qy = dx / hw, dy / hd
            a_, b_, c_ = qx * qx + qy * qy, 2 * (px * qx + py * qy), px * px + py * py - 1
            disc = b_ * b_ - 4 * a_ * c_
            if a_ > 1e-12 and disc > 0:
                tr = (-b_ + math.sqrt(disc)) / (2 * a_)
                tb = min(1.0, tr)
        eps = 0.002 / max(1e-6, math.hypot(dx, dy))
        # 드러나는 얼굴의 안쪽에서는 깊이 넣고, 경계의 바깥쪽 절반에서는 민 머리의 겉면 바로 밑을 따라가다가,
        # 안쪽 절반에서 두께가 0에서부터 자란다. 한 번에 튀어나오면 경계에 턱이 져서 끈이나 띠로 보인다.
        if covered < 0.5:
            k = 0.72 * tb + (tb - eps - 0.72 * tb) * sstep(covered * 2)
        else:
            # 민 그림의 머리가 머리카락이 있는 그림의 윤곽보다 큰 자리에서는 민 머리가 껍질을 뚫고 나와서
            # 이마에 차양 같은 턱이 진다. 껍질은 민 머리의 겉면보다 적어도 2 mm 밖에 있게 한다.
            full = max(1.0, tr + eps)
            k = (tb - eps) + (full - (tb - eps)) * sstep((covered - 0.5) * 2)
        # 콧수염과 입: 콧수염은 코밑에서 입꼬리의 바깥까지 덮는 두 갈래의 덩어리이고, 입꼬리 쪽으로 처진다.
        # 그 아래에 입의 틈이 가로 홈으로 지고, 아랫입술 밑이 조금 꺼진다. 이것이 없으면 코 아래가
        # 얼룩 하나로 보이고 수염이 턱받이처럼 읽힌다.
        if has("beard") and dy < 0 and covered > 0.5:
            adx, fade = abs(dx), sstep((covered - 0.5) * 2)
            zm = L2["sto"] + 0.0065 * H - 0.30 * max(0.0, adx - 0.006 * H)     # 콧수염의 등마루
            g = math.exp(-((adx - 0.010 * H) / (0.009 * H)) ** 2) * math.exp(-((z - zm) / (0.0055 * H)) ** 2)
            off = 0.0032 * H * g
            g = sstep((0.014 * H - adx) / (0.006 * H)) * math.exp(-((z - (L2["sto"] - 0.0015 * H)) / (0.0022 * H)) ** 2)
            off -= 0.0026 * H * g                                                # 입의 틈
            g = math.exp(-(adx / (0.012 * H)) ** 2) * math.exp(-((z - (L2["sto"] - 0.0085 * H)) / (0.0035 * H)) ** 2)
            off += 0.0020 * H * g                                                # 아랫입술
            k += off * fade / max(1e-6, math.hypot(dx, dy))
        v.co.x, v.co.y = cx + dx * k, yc + dy * k


def build_ponytail_auto(part):
    """묶은 머리. 옆모습에서 머리카락이 있는 그림과 민 그림의 뒷선의 차이로 묶은 자리와 끝을 찾고,
    바깥쪽 선은 머리카락이 있는 그림의 뒷선을 따른다. 굵기는 지침이다: 묶은 자리에서 조이고, 바로 아래에서
    가장 굵고, 끝으로 가면서 가늘어진다. 단면은 좌우로 넓은 타원이고 겉에 가닥의 골이 진다."""
    sv, sp = sides["left"]
    bv = A.View(os.path.join(ROOT, cfg["head_views"]["left"]), H)
    def back_y(view, z):
        m = np.where(view.mask[int(view.row(z))])[0]
        return max(side_y(m.max()), side_y(m.min())) if len(m) else None
    zs = np.arange(L_top := front.z(front.top) - 0.05 * H, front.z(front.top) - 0.30 * H, -0.004 * H)
    diff = np.array([(back_y(sv, z) or 0) - (back_y(bv, z) or 0) for z in zs])
    yo = np.array([back_y(sv, z) or 0 for z in zs])
    i_tie = int(np.argmax(diff > 0.022 * H))
    after = np.where(diff[i_tie + 12:] < 0.016 * H)[0]
    i_tip = i_tie + 12 + int(after[0]) if len(after) else len(zs) - 1
    yo = np.convolve(np.pad(yo, 3, mode="edge"), np.ones(7) / 7, mode="valid")
    if os.environ.get("DBG"):
        print("PONY tie %.3f tip %.3f" % (zs[i_tie], zs[i_tip]))
    uu = [0.0, 0.07, 0.28, 0.6, 0.85, 1.0]
    dd = [0.022, 0.018, 0.036, 0.031, 0.020, 0.006]     # 앞뒤 두께 / H
    ww = [0.028, 0.023, 0.050, 0.043, 0.026, 0.007]     # 좌우 폭 / H
    rings = []
    for i in range(max(0, i_tie - 3), i_tip + 1):
        u = clamp01((i - i_tie) / max(1, i_tip - i_tie))
        d, w_ = float(np.interp(u, uu, dd)) * H, float(np.interp(u, uu, ww)) * H
        yb_ = float(yo[i]) if i >= i_tie else float(yo[i_tie]) - 0.004 * H * (i_tie - i)
        c = (0.004 * H * math.sin(u * 6.0) * u, yb_ - d / 2, float(zs[i]))
        ring = add_ring(c, XAX, FRONT, w_ / 2, d / 2, {"head": 1}, 32)
        for v in ring:  # 가닥: 세 갈래가 내려가면서 조금 꼬인다. 묶은 자리에서는 골이 없다.
            a = math.atan2((v.co.y - c[1]) / (d / 2), (v.co.x - c[0]) / (w_ / 2))
            m = 1 + 0.085 * sstep(u / 0.15) * math.cos(3 * a + 7.0 * u)
            v.co.x, v.co.y = c[0] + (v.co.x - c[0]) * m, c[1] + (v.co.y - c[1]) * m
        rings.append(ring)
    skin(rings)
    # 묶은 끈: 조인 자리를 두르는 가는 고리.
    j = i_tie + max(1, int(round(0.07 * (i_tip - i_tie))))
    d, w_ = 0.018 * H + 0.004 * H, 0.023 * H + 0.004 * H
    skin([add_ring((0, float(yo[j]) - 0.009 * H, float(zs[j]) + dz), XAX, FRONT, w_ / 2 * q, d / 2 * q, {"head": 1}, 24)
          for dz, q in ((0.004 * H, 0.8), (0.002 * H, 1.0), (-0.002 * H, 1.0), (-0.004 * H, 0.8))])


def build_bald_head(BL):
    """민 머리: 두개골과 턱, 얼굴의 굴곡, 귀. 수염과 머리카락은 이 위에 얹는 껍질이다."""
    zz, cxs, w, yf, yb, LM = BL["zz"], BL["cx"], BL["w"], BL["yf"], BL["yb"], BL["LM"]
    i_end = BL["i_end"]
    line = lambda z, z0, y0, z1, y1: y0 + (y1 - y0) * (z - z0) / (z1 - z0)
    z_occ = LM["sub"] - 0.004 * H              # 이 아래에서 뒤통수는 목이 된다
    i_occ = int(np.argmin(abs(zz - z_occ)))
    z_eye = LM["nasion"] - 0.008 * H
    z_brow = LM["nasion"] + 0.008 * H
    z_fore = LM["nasion"] + 0.030 * H           # 눈썹뼈 위의 이마
    y_fore = float(yf[int(np.argmin(abs(zz - z_fore)))])
    rings = []
    first = int(np.argmax(w >= 0.3 * w.max()))
    for i in range(first, i_end + 1):
        z, c = float(zz[i]), float(cxs[i])
        # 얼굴의 바탕면. 옆모습의 윤곽은 얼굴의 가운데 선이다. 그대로 고리의 앞으로 쓰면 미간의 오목한
        # 자리가 얼굴의 폭 전체에 가로 홈으로 파여서 눈가리개처럼 보인다. 이마의 한 점에서 코밑까지,
        # 코밑에서 턱끝까지를 곧게 이은 면을 바탕으로 두고, 윤곽과의 차이는 가운데에만 더한다.
        _, base, bump, back, _ = bald_section(BL, i)
        _, _, _, _, hw = bald_section(BL, i)
        yc, hd = (base + back) / 2, max((back - base) / 2, 0.02)
        ring = add_ring((c, yc, z), XAX, FRONT, hw, hd, {"head": 1}, n=96)
        if i == first:  # 정수리: 반구로 닫는다.
            for a in (84, 72, 56, 40, 24, 10):
                sn, cs = math.sin(math.radians(a)), math.cos(math.radians(a))
                rings.append(add_ring((c, yc, z + (LM["top"] - z) * sn), XAX, FRONT, hw * cs, hd * cs, {"head": 1}, n=96))
        # 얼굴의 굴곡
        t_nose = clamp01((LM["nasion"] - z) / max(1e-6, LM["nasion"] - LM["tip"]))
        if z >= LM["nasion"]:
            sig = 0.010 * H                                     # 미간과 눈썹뼈의 가운데
        elif z >= LM["sub"]:
            sig = (0.006 + 0.007 * t_nose ** 1.5) * H          # 코: 뿌리에서 좁고 콧방울에서 넓다
        elif z >= LM["pog"] + 0.3 * (LM["sub"] - LM["pog"]):
            sig = 0.017 * H                                     # 입술
        else:
            sig = 0.024 * H                                     # 턱끝
        for v in ring:
            dx, dy = v.co.x - c, v.co.y - yc
            if dy >= 0:
                continue
            adx = abs(dx)
            fw = sstep(-dy / (0.35 * hd))  # 옆으로 갈수록 얼굴의 굴곡을 줄인다
            v.co.y += bump * math.exp(-(dx / sig) ** 2) * fw
            # 눈두덩: 미간의 양옆이 깊이 들어간다. 안쪽 위가 가장 깊다.
            g = math.exp(-((adx - 0.0185 * H) / (0.0088 * H)) ** 2) * math.exp(-((z - z_eye) / (0.0056 * H)) ** 2)
            v.co.y += 0.0085 * H * g * fw
            # 눈알과 눈꺼풀: 눈두덩 속에서 둥글게 나온다.
            g = math.exp(-((adx - 0.0185 * H) / (0.0060 * H)) ** 2) * math.exp(-((z - (z_eye - 0.001 * H)) / (0.0036 * H)) ** 2)
            v.co.y -= 0.0068 * H * g * fw
            # 눈썹뼈: 눈두덩 위에서 앞으로 나오고, 바깥으로 갈수록 낮아진다.
            g = math.exp(-((adx - 0.019 * H) / (0.019 * H)) ** 2) * math.exp(-((z - z_brow + 0.10 * adx) / (0.0055 * H)) ** 2)
            v.co.y -= 0.0030 * H * g * fw
            # 광대뼈: 눈 아래 바깥쪽에서 앞과 옆으로 나온다.
            g = math.exp(-((adx - 0.034 * H) / (0.012 * H)) ** 2) * math.exp(-((z - (z_eye - 0.016 * H)) / (0.010 * H)) ** 2)
            v.co.y -= 0.0035 * H * g
            v.co.x += math.copysign(0.0015 * H * g, dx)
            # 볼: 광대뼈 아래, 입의 옆이 조금 꺼진다.
            g = math.exp(-((adx - 0.030 * H) / (0.011 * H)) ** 2) * math.exp(-((z - (LM["sto"] + 0.006 * H)) / (0.011 * H)) ** 2)
            v.co.y += 0.0025 * H * g
            # 입의 틈: 두 입술 사이의 가로 홈. 입꼬리에서 끝난다.
            g = sstep((0.0155 * H - adx) / (0.004 * H)) * math.exp(-((z - LM["sto"]) / (0.0016 * H)) ** 2)
            v.co.y += 0.0022 * H * g
            # 인중: 코밑에서 윗입술까지의 얕은 골.
            if LM["sto"] < z < LM["sub"]:
                v.co.y += 0.0010 * H * math.exp(-(dx / (0.0035 * H)) ** 2)
        rings.append(ring)
    skin(rings)
    # 귀: 머리의 옆에 붙는 납작한 타원체. 위가 넓고 뒤로 조금 기운다.
    zc_, hz = (LM["ear_top"] + LM["ear_bot"]) / 2 + 0.002 * H, (LM["ear_top"] - LM["ear_bot"]) / 2
    j = int(np.argmin(abs(zz - zc_)))
    ye = (yf[j] + yb[j]) / 2 + 0.010 * H
    for sgn in (-1, 1):
        er = []
        for t in (-0.92, -0.65, -0.25, 0.2, 0.6, 0.9):
            k = math.sqrt(1 - t * t) * (0.8 + 0.2 * (t + 1) / 2)
            er.append(add_ring((cxs[j] + sgn * (w[j] + 0.0015 * H), ye + 0.005 * H * t, zc_ + hz * t), XAX, FRONT,
                               0.0065 * H * k, 0.0105 * H * k, {"head": 1}, 12))
        skin(er)


def build_template_head():
    """해부학적 기본 머리(설정의 head_template)를 그림에 맞게 휘어서 넣는다. 자세한 방법은 head_template.py에 있다.

    앞모습의 폭, 옆모습의 앞선과 뒷선은 그림의 윤곽에서 높이마다 잰다. 머리카락과 수염은 윤곽에 들어 있으므로
    기본 머리의 두개골과 턱이 머리카락과 수염의 겉면까지 늘어난다. 묶은 머리는 따로 관으로 만든다.
    """
    import head_template as HT
    T = cfg["head_template"]
    V, Fc, meta = HT.load(os.path.join(ROOT, T["mesh"]))
    V = HT.thicken_ears(V, Fc, meta, T.get("ear_thicken", 0.001))
    if T.get("ear"):
        V, meta = HT.move_ears(V, meta, T["ear"])
    sv, sp = sides["left"]
    px_of_y = (lambda y: y * sv.S - sp["f0"]) if sp["sign"] < 0 else (lambda y: sp["f0"] - y * sv.S)

    def seg(view, z, px):
        r = int(round(view.row(z)))
        m = np.where(view.mask[r])[0] if 0 <= r < view.mask.shape[0] else []
        if not len(m):
            return None
        g = [g for g in np.split(m, np.where(np.diff(m) > 1)[0] + 1) if g[0] <= px <= g[-1]]
        return g[0] if g else None

    def halfw(z):
        g = seg(front, z, CX)
        return None if g is None else (g[-1] - g[0]) / 2 / S

    def fy(z):
        g = seg(sv, z, px_of_y(T.get("side_center", -0.04)))
        return None if g is None else min(side_y(g[0]), side_y(g[-1]))

    def by(z):
        g = seg(sv, z, px_of_y(T.get("side_center", -0.04)))
        return None if g is None else max(side_y(g[0]), side_y(g[-1]))

    W, warp = HT.fit(V, Fc, meta, T, dict(halfw=halfw, fy=fy, by=by), verbose=True)
    # 기본 머리의 두개골은 면이 커서, 늘이면 겉이 모나게 보인다. 한 번 나누어서 둥글게 한다.
    me = bpy.data.meshes.new("tmpl")
    me.from_pydata(W.tolist(), [], Fc)
    ob = bpy.data.objects.new("tmpl", me)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("sub", "SUBSURF")
    mod.levels = T.get("subdiv", 1)
    dg = bpy.context.evaluated_depsgraph_get()
    me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    vs = []
    for v in me2.vertices:
        q = bm.verts.new(v.co)
        weights[q] = {"head": 1}
        tags[q] = 0.0
        vs.append(q)
    new_faces = [bm.faces.new([vs[i] for i in p.vertices]) for p in me2.polygons]
    bpy.data.objects.remove(ob)
    # 목: 기본 메시는 목을 수평으로 잘라 냈다(head.json의 cut). 잘린 가장자리의 꼭짓점마다 아래로 고리를
    # 내려서 몸통의 위 끝까지 틈 없이 잇는다. 이음매에 단이 생기지 않는다.
    rim = [e for f in new_faces for e in f.edges if e.is_boundary]
    nxt = {}
    for e in rim:
        a_, b_ = e.verts
        nxt.setdefault(a_, []).append(b_)
        nxt.setdefault(b_, []).append(a_)
    loop = [rim[0].verts[0]]
    prev = None
    while True:
        cand = [q for q in nxt[loop[-1]] if q is not prev]
        if not cand or cand[0] is loop[0]:
            break
        prev = loop[-1]
        loop.append(cand[0])
    for q in loop:
        weights.setdefault(q, {"head": 1})
        tags.setdefault(q, 0.0)
    P = np.array([q.co[:] for q in loop])
    # 목의 아래 끝은 몸통의 위 끝에서 키의 1.6%만큼 아래의 단면보다 조금 안쪽에 둔다. 기본 머리의 목 끝은 이미
    # 승모근이 시작하는 자리라서, 목을 좁은 타원으로 모으면 몸통의 위 끝이 목둘레에 선반처럼 드러난다.
    z1 = front.z(F["torso_rings"][0][0]) - T.get("neck_base_drop", 0.016) * H
    tx, ty, tra, trb = torso_at(front.row(z1))
    kin = T.get("neck_base_inset", 0.95)
    c0 = P.mean(0)
    ang = np.arctan2(P[:, 1] - c0[1], P[:, 0] - c0[0])
    E = np.stack([tx + tra * kin * np.cos(ang), ty + trb * kin * np.sin(ang), np.full(len(P), z1)], 1)
    prev_ring = loop
    nr = T.get("neck_rings", 6)
    for k in range(1, nr + 1):
        t = k / nr
        u = t * t * (3 - 2 * t)
        Q = P + (E - P) * u
        Q[:, 2] = P[:, 2] + (z1 - P[:, 2]) * t
        w = {"neck": 1} if t < 0.6 else {"neck": 0.5, "chest": 0.5}
        ring = []
        for p_ in Q:
            q = bm.verts.new(Vector(p_))
            weights[q] = dict(w)
            tags[q] = 0.0
            ring.append(q)
        n = len(ring)
        for i in range(n):
            try:
                bm.faces.new((prev_ring[i], prev_ring[(i + 1) % n], ring[(i + 1) % n], ring[i]))
            except ValueError:
                pass
        prev_ring = ring
    bm.faces.new(prev_ring)
    # 눈알: 기본 메시의 눈알의 가운데를 같은 방식으로 옮기고, 그 자리에 공을 둔다. 눈꺼풀 사이로 보이는 면이다.
    e = meta["eyes"]
    dirs = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    for sd in ("L", "R"):
        c0 = np.array(e[sd])
        c = warp(c0[None])[0]
        # 반지름도 같은 방식으로 옮긴다: 가운데에서 여섯 방향으로 반지름만큼 떨어진 점을 옮긴 거리의 평균.
        r = float(np.linalg.norm(warp(c0 + dirs * e["radius_fit"]) - c, axis=1).mean())
        rings = []
        for a in range(-80, 81, 16):
            z = c[2] + r * math.sin(math.radians(a))
            rr = r * math.cos(math.radians(a))
            rings.append(add_ring((c[0], c[1], z), XAX, FRONT, rr, rr, {"head": 1}, 20))
        skin(rings)


def build_head(y_torso_top):
    if cfg.get("head_template"):
        build_template_head()
        return
    detail = cfg.get("face_detail", False)
    shell = bool(cfg.get("head_views")) and "left" in sides
    BL = bald_profile() if shell else None
    LM = face_landmarks() if detail else None
    head_rings = F["head_rings"]
    hfront, hback = prof["head_front"], prof["head_back"]
    if detail:
        # 줄을 촘촘하게 재면 머리카락의 가닥 때문에 폭이 줄마다 흔들린다. 고르게 다듬는다.
        hr = np.array(head_rings, float)
        hr[:, 1], hr[:, 2] = A._smooth(hr[:, 1], 7), A._smooth(hr[:, 2], 5)
        # 수염의 끝은 평평하게 끊지 않고 둥글게 모은다.
        m = len(hr)
        if not (shell and has("beard")):   # 껍질 방식에서는 아래에서 U자로 좁히고 둥글게 닫는다.
            for i in range(m):
                hr[i, 2] *= 1 - 0.35 * sstep((i / (m - 1) - 0.9) / 0.1)
        # 귀는 머리의 폭에 넣지 않는다. 넣으면 귀의 높이에서 머리 전체가 넓어져서 투구처럼 보인다.
        zr = np.array([front.z(r) for r in hr[:, 0]])
        ear_top, ear_bot = LM["nasion"] + 0.010 * H, LM["sub"] - 0.004 * H
        band = (zr < ear_top) & (zr > ear_bot)
        if band.any() and band[0] == False and band[-1] == False:
            i0, i1 = np.where(band)[0][[0, -1]]
            hr[i0:i1 + 1, 2] = np.minimum(hr[i0:i1 + 1, 2],
                                          np.interp(zr[i0:i1 + 1], [zr[i1 + 1], zr[i0 - 1]], [hr[i1 + 1, 2], hr[i0 - 1, 2]]))
        keep = hr[:, 2] >= 0.3 * hr[:, 2].max()  # 꼭대기의 아주 작은 고리는 버리고 둥글게 닫는다.
        first = int(np.argmax(keep))
        hfront, hback = A._smooth(hfront, 3)[first:], A._smooth(hback, 7)[first:]
        head_rings = hr[first:].tolist()
    # 머리의 아래쪽은 앞(턱과 수염)이 넓고 뒤(목덜미)가 좁은 달걀꼴로 만든다.
    # 맨 아래에서는 뒤쪽 끝을 앞으로 당겨서, 턱과 수염이 목 앞으로 나오게 한다.
    rings = []
    n = len(head_rings)
    neck_r = 0.034 * H
    z_last = front.z(head_rings[-1][0])
    z_tip, beard_front = z_last, None
    if shell and has("beard"):
        # 수염의 길이: 앞모습에서는 수염이 목과 가슴에 겹쳐서 끝을 잴 수 없다. 옆모습에서 수염이 있는 그림의
        # 앞선이 민 그림의 앞선보다 키의 0.012배 넘게 앞에 있는 가장 낮은 자리가 수염의 끝이다.
        sv = sides["left"][0]
        bv = A.View(os.path.join(ROOT, cfg["head_views"]["left"]), H)
        def beard_front(view, z):
            m = np.where(view.mask[int(view.row(z))])[0]
            return min(side_y(m.max()), side_y(m.min())) if len(m) else 0.0
        z = BL["LM"]["pog"]
        while z > BL["LM"]["pog"] - 0.08 * H and beard_front(bv, z) - beard_front(sv, z) > 0.012 * H:
            z -= 0.002 * H
        z_tip = min(z_last, z + 0.002 * H)
        if os.environ.get("DBG"):
            print("BEARD last ring %.3f tip %.3f" % (z_last, z_tip))
    for i, ((row, c, h), yf, yb) in enumerate(zip(head_rings, hfront, hback)):
        f = i / (n - 1)
        t = clamp01((f - 0.55) / 0.35)
        back = h / S + (min(h / S, neck_r * 1.15) - h / S) * t
        yb = yb - clamp01((f - 0.8) / 0.2) * 0.45 * (yb - yf)
        z = front.z(row)
        if has("beard") and shell:
            # 수염은 앞에서 보면 U자다: 턱의 폭에서 시작해서 입의 높이부터 아래로 갈수록 좁아지고, 끝은 둥글다.
            # 앞모습의 그림에서는 수염이 목과 가슴에 겹쳐서 폭을 잴 수 없다. 폭이 그대로 내려가면 상자가 된다.
            u = clamp01((BL["LM"]["sto"] - z) / max(1e-6, BL["LM"]["sto"] - z_tip))
            # 수염의 앞선은 끝까지 옆모습의 윤곽을 따른다. 고르게 다듬은 앞선은 맨 아래 두세 줄에서 목 쪽으로
            # 끌려 들어가서, 수염의 밑에 좁은 혹이 달린 것처럼 만든다. (사용자가 목젖 부근의 돌기로 짚은 것)
            if z < BL["LM"]["pog"]:
                yf = min(yf, beard_front(sv, max(z, z_tip)))
            h = h * (1 - cfg.get("beard_taper", 0.50) * u ** 1.5)
        elif has("beard"):  # 수염의 끝은 아래로 갈수록 좁아진다.
            h = h * (1 - 0.3 * clamp01((f - 0.78) / 0.22))
        yf0 = yf
        if detail and LM["sub"] <= z <= LM["nasion"]:  # 코를 뺀 얼굴의 면
            yf = LM["y_sub"] + (LM["y_nas"] - LM["y_sub"]) * (z - LM["sub"]) / max(1e-6, LM["nasion"] - LM["sub"])
            yf = max(yf, yf0)
        yc = (yf + yb) / 2
        TAG[0] = 1.0 if shell else 0.0  # 껍질 방식에서는 이 관이 머리카락과 수염이고, 얼굴은 민 머리의 관이다.
        ring = add_ring((X(c), yc, z), XAX, FRONT, h / S, max((yb - yf) / 2, 0.004 * H), {"head": 1},
                        n=96 if detail else SEG, ra_back=back)
        if shell:
            shell_ring(ring, X(c), yc, z, LM, BL)
        elif detail:
            detail_head_ring(ring, X(c), yc, z, yf0, yf, LM)
        if detail and i == 0:  # 정수리: 반구로 닫는다.
            z_top = front.z(front.top)
            for a in (84, 72, 56, 40, 24, 10):
                sn, cs = math.sin(math.radians(a)), math.cos(math.radians(a))
                rings.append(add_ring((X(c), yc, z + (z_top - z) * sn), XAX, FRONT, h / S * cs,
                                      max((yb - yf) / 2, 0.004 * H) * cs, {"head": 1}, n=96))
        rings.append(ring)
        if shell and has("beard") and i == n - 1:
            # 수염의 밑은 평평하게 끊지 않고, 옆모습에서 찾은 수염의 끝(z_tip)까지 얕게 둥글려서 닫는다.
            # 깊은 반구로 닫으면 수염 밑에 혹이 달려서 목젖처럼 보이고, 얇은 고리 몇 개로 늘이면 판이 된다.
            # 합치고 다듬는 과정에서 끝이 키의 0.004배쯤 올라간다(재어 본 값). 그만큼 더 내린다.
            ra_, rb_ = h / S, max((yb - yf) / 2, 0.004 * H)
            cap, zb_ = 0.008 * H, z_tip - 0.006 * H
            zc_ = z
            while zc_ - 0.003 * H > zb_ + cap:      # 같은 단면으로 곧게 내린다
                zc_ -= 0.003 * H
                rings.append(add_ring((X(c), yc, zc_), XAX, FRONT, ra_, rb_, {"head": 1}, n=96))
            for a in (20, 40, 58, 74, 86):
                sn, cs = math.sin(math.radians(a)), math.cos(math.radians(a))
                rings.append(add_ring((X(c), yc, zc_ - cap * sn), XAX, FRONT, ra_ * cs, rb_ * cs, {"head": 1}, n=96))
    skin(rings)
    TAG[0] = 0.0
    if shell:
        build_bald_head(BL)
    if detail and not shell:  # 귀: 머리의 옆에 붙는 납작한 타원체.
        zc, hz = (ear_top + ear_bot) / 2 + 0.002 * H, (ear_top - ear_bot) / 2
        j = int(np.argmin(abs(zr[first:] - zc)))
        row, c, h = head_rings[j]
        ye = (hfront[j] + hback[j]) / 2 + 0.006 * H
        for sgn in (-1, 1):
            er = []
            for t in (-0.9, -0.6, -0.2, 0.2, 0.6, 0.9):
                k = math.sqrt(1 - t * t)
                er.append(add_ring((X(c) + sgn * (h / S + 0.001 * H), ye + 0.004 * H * t, zc + hz * t), XAX, FRONT,
                                   0.0065 * H * k, 0.0105 * H * k, {"head": 1}, 12))
            skin(er)
    if cfg.get("neck_views") and "left" in sides:
        build_neck()
        return
    y_head = (prof["head_front"][-1] + prof["head_back"][-1]) / 2
    zb = front.z(F["head_bot"])
    rings = []
    for t in (0.0, 0.5, 1.0):  # 목
        z = zb + (0.035 - 0.06 * t) * H
        y = y_head + (y_torso_top - y_head) * t + 0.01 * H
        w = {"neck": 1} if t < 0.6 else {"neck": 0.5, "chest": 0.5}
        rings.append(add_ring((0, y, z), XAX, FRONT, 0.034 * H, 0.036 * H, w, 12))
    skin(rings)



def neck_relief(a, t):
    """목의 근육과 뼈가 겉면을 미는 양(m). a: 둘레의 각도(0은 앞, 180은 뒤). t: 0은 턱 밑, 1은 목의 밑동."""
    g = ang_gauss
    o = 0.0
    # 목빗근: 귀 뒤에서 시작해서 앞으로 비스듬히 내려와 가슴뼈의 위 끝에서 모인다. 목의 옆과 앞을 나눈다.
    a_scm = 78 - 62 * t
    k = sstep(t / 0.15) * sstep((1.0 - t) / 0.12)
    o += 0.0045 * k * (g(a, a_scm, 13) + g(a, -a_scm, 13))
    # 목빗근의 앞쪽과 뒤쪽은 조금 꺼진다. 뒤쪽의 꺼진 자리가 목과 승모근 사이의 세모꼴이다.
    o -= 0.0025 * k * (g(a, a_scm + 30, 16) + g(a, -a_scm - 30, 16)) * sstep((t - 0.3) / 0.4)
    # 목젖(방패연골).
    o += 0.004 * g(a, 0, 16) * gauss(t - 0.42, 0.10)
    # 목덜미: 가운데의 얕은 고랑과 그 양옆의 근육 기둥. 밑동에는 일곱째 목뼈가 조금 나온다.
    o -= 0.003 * g(a, 180, 11) * sstep((0.75 - t) / 0.3)
    o += 0.003 * (g(a, 160, 13) + g(a, -160, 13)) * sstep((0.85 - t) / 0.3)
    o += 0.003 * g(a, 180, 16) * gauss(t - 0.86, 0.07)
    return o


def build_neck():
    """목: 머리카락과 수염을 민 그림에서 폭과 앞뒤의 선을 잰다. 수염이 있는 그림에서는 목이 보이지 않는다.

    민 머리의 그림은 몸의 그림과 틀이 같아야 한다(같은 그림에서 머리만 고친 것). 그래서 배율과
    기준은 몸의 그림의 것을 쓴다.
    """
    nv = cfg["neck_views"]
    bf = A.View(os.path.join(ROOT, nv["front"]), H)
    bs = A.View(os.path.join(ROOT, nv["left"]), H)
    sv, sp = sides["left"]
    ys = lambda px: (px + sp["f0"]) / sv.S if sp["sign"] < 0 else -(px - sp["f0"]) / sv.S

    def half_w(z):
        segs = [q for q in bf.segs(front.row(z)) if q[0] <= CX <= q[1]]
        return (segs[0][1] - segs[0][0]) / 2 / S if segs else None

    def side(z):
        segs = bs.segs(sv.row(z), 1)
        a, b = max(segs, key=lambda q: q[1] - q[0])
        f, k = (ys(a), ys(b)) if sp["sign"] < 0 else (ys(b), ys(a))
        return f, k

    zb = front.z(F["head_bot"])
    zz = np.arange(zb + 0.07 * H, zb - 0.045 * H, -0.004 * H)
    w = np.array([half_w(z) or 0 for z in zz])
    # 목의 가장 가는 자리. 그 위는 턱, 그 아래는 승모근의 비탈이다.
    lo = (zz < zb + 0.06 * H) & (zz > zb - 0.01 * H)
    i_min = int(np.where(lo)[0][np.argmin(w[lo])])
    w_min = float(w[i_min])
    fb = np.array([side(z) for z in zz])
    th = fb[:, 1] - fb[:, 0]
    # 옆모습에서 목만 보이는 구간: 두께가 가장 얇은 자리의 둘레. 위는 턱이, 아래는 어깨와 팔이 가린다.
    j_min = int(np.argmin(np.where(zz > zb - 0.02 * H, th, 9)))
    ok = (th < th[j_min] * 1.12) & (np.arange(len(zz)) >= j_min - 12) & (np.arange(len(zz)) <= j_min + 12)
    j0, j1 = np.where(ok)[0][[0, -1]]
    # 구간의 밖은 구간의 끝에서 잰 기울기로 곧게 잇는다. 위로는 머리 속으로, 아래로는 몸통 속으로 들어간다.
    def line(col, sl_up, sl_dn):
        v = fb[:, col].copy()
        v[:j0] = v[j0] + sl_up * (zz[:j0] - zz[j0])
        v[j1 + 1:] = v[j1] + sl_dn * (zz[j1 + 1:] - zz[j1])
        return A._smooth(v, 5)
    yf = line(0, 0.0, 0.0)                       # 앞: 턱 밑과 가슴뼈 위로는 곧게
    sl = (fb[j1, 1] - fb[j0, 1]) / min(-1e-6, zz[j1] - zz[j0])
    yb = line(1, -0.25, -min(max(sl, 0.0), 1.2))  # 뒤: 목덜미는 아래로 갈수록 뒤로 나가서 승모근이 된다
    rings = []
    n = len(zz)
    for i, z in enumerate(zz):
        t = clamp01((zz[max(0, j0 - 4)] - z) / max(1e-6, zz[max(0, j0 - 4)] - zz[-1]))
        hw = w_min * 1.02 if i <= i_min else min(w[i], w_min * (1 + 0.9 * sstep((i - i_min) / max(1, n - 1 - i_min))))
        hd = max((yb[i] - yf[i]) / 2, 0.8 * w_min)
        yc = (yb[i] + yf[i]) / 2
        wt = {"neck": 1} if z > zb - 0.005 * H else {"neck": 0.5, "chest": 0.5}
        ring = add_ring((0, yc, z), XAX, FRONT, hw, hd, wt, 40)
        if cfg.get("neck_relief", True):
            km = cfg.get("muscle", 1.0)
            for v in ring:
                dx, dy = v.co.x, v.co.y - yc
                a = math.degrees(math.atan2(dx / hw, -dy / hd))
                nrm = Vector((dx / (hw * hw), dy / (hd * hd), 0))
                if nrm.length > 1e-9:
                    v.co += nrm.normalized() * (km * neck_relief(a, t))
        rings.append(ring)
    skin(rings)
    if os.environ.get("DBG"):
        print("NECK zb", round(zb, 3), "w_min", round(w_min, 4), "z_min", round(float(zz[i_min]), 3), "side", round(float(zz[j0]), 3), round(float(zz[j1]), 3))
        for i in range(0, n, 3):
            print("NECK", round(float(zz[i]), 3), "w", round(float(w[i]), 3), "raw", fb[i].round(3), "yf", round(float(yf[i]), 3), "yb", round(float(yb[i]), 3))


def arm_relief(a, s):
    """팔의 근육과 뼈가 겉면을 안팎으로 미는 양(m). 굵기 0.045 m의 팔을 기준으로 한다.

    a: 팔의 둘레의 각도(도). 0은 앞, 90은 바깥(몸의 반대쪽), 180은 뒤, -90은 안쪽(몸 쪽).
    s: 팔의 길이를 따른 자리. 0은 어깨, 1은 팔꿈치, 2는 손목.
    A 자세에서 엄지가 앞을 향하므로, 이두근은 앞에, 삼두근은 뒤에 놓인다.
    """
    g = ang_gauss
    o = 0.0
    if s < 1.1:
        # 삼각근: 어깨를 덮는 한 덩어리. 아래쪽 경계는 V자다: 바깥쪽에서 가장 아래(위팔의 가운데)까지
        # 내려오고, 앞과 뒤로 갈수록 위로 올라간다. 경계의 아래에 얕은 골이 진다.
        da = (a - 90 + 180) % 360 - 180
        s_end = 0.52 - 0.24 * min(1.0, abs(da) / 80) ** 1.5
        wd = sstep((115 - abs(da)) / 40)
        o += 0.009 * wd * sstep((s_end - s) / 0.20)
        o -= 0.004 * wd * gauss(s - s_end - 0.035, 0.05)
        # 이두근: 앞에서 조금 안쪽. 삼각근의 아래에서 시작해서 팔꿈치 위에서 끝나는 방추형.
        o += 0.013 * g(a, -8, 40) * gauss(s - 0.62, 0.19)
        # 삼두근: 바깥 갈래는 바깥 뒤의 위쪽, 긴 갈래는 안쪽 뒤. 둘이 말굽처럼 팔꿈치 위의 납작한 힘줄을 감싼다.
        o += 0.011 * g(a, 142, 34) * gauss(s - 0.42, 0.17)
        o += 0.011 * g(a, -150, 38) * gauss(s - 0.46, 0.20)
        o -= 0.005 * g(a, 178, 26) * gauss(s - 0.80, 0.11)
        # 이두근과 삼두근 사이의 골: 바깥쪽과 안쪽.
        o -= 0.005 * g(a, 88, 20) * gauss(s - 0.76, 0.15)
        o -= 0.005 * g(a, -88, 22) * gauss(s - 0.58, 0.24)
    # 팔꿈치: 뒤의 팔꿈치머리는 좁고 뚜렷한 뼈다. 안쪽 위관절융기가 바깥쪽보다 크다. 앞은 오목하다.
    o += 0.010 * g(a, 180, 22) * gauss(s - 1.00, 0.045)
    o -= 0.003 * (g(a, 140, 14) + g(a, -140, 14)) * gauss(s - 1.00, 0.05)
    o += 0.006 * g(a, -95, 20) * gauss(s - 0.98, 0.04)
    o += 0.004 * g(a, 100, 20) * gauss(s - 1.00, 0.04)
    o -= 0.005 * g(a, 0, 30) * gauss(s - 1.02, 0.055)
    if s > 0.75:
        # 아래팔: 위팔노근과 폄근은 팔꿈치 위의 바깥 앞에서 시작해서 앞쪽을 채우고, 굽힘근은 안쪽 뒤를 채운다.
        o += 0.009 * g(a, 40, 42) * gauss(s - 1.22, 0.19)
        o += 0.005 * g(a, 120, 38) * gauss(s - 1.25, 0.19)
        o += 0.009 * g(a, -125, 46) * gauss(s - 1.25, 0.19)
        # 손목: 앞뒤로 넓고 납작하다. 새끼손가락 쪽 뒤에 자뼈의 머리가 나온다.
        o += 0.003 * (g(a, 0, 40) + g(a, 180, 40)) * sstep((s - 1.60) / 0.35)
        o += 0.003 * g(a, 150, 25) * gauss(s - 1.93, 0.04)
    return o


def apply_arm_relief(ring, c, a, r, rb, s, sg, k):
    so = 1 if a.x * sg > 0 else -1          # a가 바깥을 향하면 1
    sf = 1 if FRONT.y < 0 else -1           # FRONT가 앞(-y)을 향하면 1
    c = Vector(c)
    for v in ring:
        d = v.co - c
        pa, pb = d.dot(a), d.dot(FRONT)
        ang = math.degrees(math.atan2(so * pa / r, sf * pb / rb))
        o = k * arm_relief(ang, s)
        nrm = a * (pa / (r * r)) + FRONT * (pb / (rb * rb))
        if nrm.length > 1e-9:
            v.co += nrm.normalized() * o
        # 앞모습의 윤곽(팔의 폭)은 넘지 않는다.
        pa2 = (v.co - c).dot(a)
        if abs(pa2) > r:
            v.co -= a * (pa2 - math.copysign(r, pa2))


def build_arm(sd, y_arm):
    arm = F["arms"][sd]
    up, fo, ha = "upper_arm." + sd, "forearm." + sd, "hand." + sd
    sh, el, wr = arm["shoulder"], arm["elbow"], arm["wrist"]
    n = len(arm["centers"])
    rings = []
    hand = cfg.get("hand_detail", False)
    AQ = cfg.get("arm_subdiv", 1)
    for i, (c, r, nm) in enumerate(zip(arm["centers"], arm["radii"], arm["normals"])):
        if hand and i > wr:  # 손은 따로 만든다.
            break
        if i <= el:
            t = clamp01((i - sh) / max(1, el - sh))
            w = {"chest": 0.5 * (1 - clamp01(t * 3)), up: 1}
            if el - i <= 2 * AQ:
                b = 0.5 - 0.25 * (el - i) / AQ
                w = {up: 1 - b, fo: b}
        elif i <= wr:
            b = clamp01(0.5 - 0.25 * (i - el) / AQ) if i - el <= 2 * AQ else 0
            w = {up: b, fo: 1 - b}
            if wr - i <= AQ:
                hw_ = 0.4 - 0.25 * (wr - i) / AQ
                w = {fo: 1 - hw_, ha: hw_}
        else:
            w = {ha: 1}
        # 손의 두께는 폭에 비례시키지 않고 손목의 굵기에서 정한다.
        # 폭에 비례시키면 손끝이 얇아져서 옆에서 주걱처럼 보인다.
        rb = r / S * 0.95
        if i > wr:
            t = (i - wr) / max(1, n - 1 - wr)
            rb = arm["radii"][wr] / S * (0.9 - 0.3 * t) * cfg.get("hand_thickness", 1.0)
        a = Vector((nm[0], 0, -nm[1]))
        if i == 0:
            # 어깨의 근육: 팔의 시작을 반구로 닫는다. 평평하게 닫으면 몸통의 모서리와
            # 팔 사이에 틈이 생겨서 팔을 끼워 넣은 것처럼 보인다.
            c1 = arm["centers"][1]
            ax = Vector((X(c1[0]) - X(c[0]), 0, front.z(c1[1]) - front.z(c[1]))).normalized()
            c0 = Vector((X(c[0]), y_arm, front.z(c[1])))
            for ang in ((78, 66, 54, 42, 30, 20, 10) if AQ > 1 else (70, 45, 22)):
                sn, cs = math.sin(math.radians(ang)), math.cos(math.radians(ang))
                cap = add_ring(c0 - ax * (r / S * sn), a, FRONT, r / S * cs, rb * cs, w)
                if cfg.get("arm_relief"):
                    # 반구에도 삼각근의 굴곡을 넣는다. 넣지 않으면 반구와 팔 사이에 굴곡의 두께만큼 단이 져서,
                    # 어깨에 둥근 판을 덧댄 것처럼 보인다. 반구의 꼭대기로 갈수록 줄인다.
                    kk0 = cfg.get("muscle", 1.0) * cfg.get("arm_muscle", 1.0) * (arm["radii"][el] / S) / 0.045
                    apply_arm_relief(cap, c0 - ax * (r / S * sn), a, r / S * cs, rb * cs,
                                     (0 - sh) / max(1, el - sh), 1 if sd == "L" else -1, kk0 * cs)
                rings.append(cap)
        ring = add_ring((X(c[0]), y_arm, front.z(c[1])), a, FRONT, r / S, rb, w)
        if cfg.get("arm_relief") and i <= wr:
            s_ = (i - sh) / max(1, el - sh) if i <= el else 1 + (i - el) / max(1, wr - el)
            kk = cfg.get("muscle", 1.0) * cfg.get("arm_muscle", 1.0) * (arm["radii"][el] / S) / 0.045
            if os.environ.get("DBG") and sd == "L":
                print("ARM", i, round(s_, 2), round(r / S, 4), round(rb, 4), [round(q, 3) for q in a], sh, el, wr)
            apply_arm_relief(ring, (X(c[0]), y_arm, front.z(c[1])), a, r / S, rb, s_, 1 if sd == "L" else -1, kk)
        rings.append(ring)
    skin(rings)
    if hand:
        build_hand(sd, y_arm)


def build_hand(sd, y_arm):
    """손: 손바닥, 네 손가락, 엄지를 따로 만든다. 치수는 키에 대한 비율로 정한다.

    손은 사람마다 거의 같으므로 윤곽에서 재지 않는다. 윤곽에서는 손목의 위치와 팔의 방향,
    손목의 굵기만 가져온다. 손바닥은 몸 쪽을 보고, 엄지는 앞을 향한다.
    """
    arm = F["arms"][sd]
    sg = 1 if sd == "L" else -1
    wr = arm["wrist"]
    P3 = lambda c: Vector((X(c[0]), y_arm, front.z(c[1])))
    cw = P3(arm["centers"][wr])
    u = (cw - P3(arm["centers"][max(0, wr - 3 * cfg.get("arm_subdiv", 1))])).normalized()
    wv = Vector((0, -1, 0))  # 엄지 쪽
    npalm = u.cross(wv).normalized()
    # 손바닥은 몸 쪽을 본다. T 자세에서는 팔이 가로로 뻗어서 손바닥이 바닥을 본다.
    if (npalm.z > 0) if F.get("tpose") else (npalm.x * sg > 0):
        npalm = -npalm
    # 손의 길이는 해부학의 평균(키의 0.108배)보다 조금 크게 둔다. 평균대로 만들면 작아 보인다. (사용자의 판정)
    L = cfg.get("hand_length", 0.120 * H)
    PT = cfg.get("palm_thickness", 1.4)   # 손바닥의 두께
    FR = cfg.get("finger_radius", 1.15)   # 손가락의 굵기
    rw = arm["radii"][wr] / S
    wt = {"hand." + sd: 1}
    at = lambda s, a, b: cw + u * (s * L) + wv * (a * L) + npalm * (b * L)

    # 손바닥: 폭은 앞뒤(엄지에서 새끼손가락)로, 두께는 손바닥의 법선으로 둔다.
    rings = [add_ring(at(-0.02, 0, 0), wv, npalm, rw * 0.95, rw, wt, 20),
             add_ring(at(0.05, 0, 0), wv, npalm, (rw * 0.95 + 0.185 * L) / 2, (rw + 0.085 * L * PT) / 2, wt, 20)]
    for s, hw, ht in ((0.12, 0.195, 0.085), (0.26, 0.235, 0.088), (0.42, 0.240, 0.078), (0.53, 0.230, 0.062)):
        rings.append(add_ring(at(s, 0, 0), wv, npalm, hw * L, ht * L * PT, wt, 20))
    skin(rings)

    def tube(pts, radii, side):
        rg = []
        for i, (p, r) in enumerate(zip(pts, radii)):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            b = d.cross(side).normalized()
            a = b.cross(d).normalized()
            rg.append(add_ring(p, a, b, r * FR, r * FR * 0.95, wt, 10))
        skin(rg)

    # 네 손가락: 조금 벌어지고, 손바닥 쪽으로 조금씩 굽는다.
    fingers = ((0.170, 0.40, 0.056, 7, 0.52), (0.057, 0.44, 0.058, 2, 0.53),
               (-0.057, 0.41, 0.054, -4, 0.52), (-0.168, 0.33, 0.048, -11, 0.49))
    # 설정의 finger_fan(도, 검지에서 새끼의 순서)으로 손가락이 벌어지는 각도를 바꾼다. 쉬는 손은 손가락이 거의
    # 나란하고 뿌리 쪽 마디가 서로 닿는다. finger_taper는 마디마다 굵기의 비율(뿌리 쪽 마디, 가운데 마디, 끝 마디)이다.
    if cfg.get("finger_fan"):
        fingers = tuple((a0, ln, r, fan_, s0) for (a0, ln, r, _, s0), fan_ in zip(fingers, cfg["finger_fan"]))
    taper = cfg.get("finger_taper", [0.95, 0.88, 0.78])
    for a0, ln, r, fan, s0 in fingers:
        f = math.radians(fan)
        d0 = (u * math.cos(f) + wv * math.sin(f)).normalized()
        side = (wv * math.cos(f) - u * math.sin(f)).normalized()
        p = at(s0 - 0.05, a0, 0)
        pts, radii = [p], [r * L]
        p = p + d0 * (0.05 * L)
        pts.append(p)
        radii.append(r * L)
        # 굽힘(도)은 손바닥의 방향에서 잰 마디마다의 방향이다. 설정의 finger_bend로 바꾼다. 손가락을 곧게 편
        # 그림(주인공의 T 자세)에서는 작게 둔다. 동작에서 쓰는 쉬는 손의 굽힘은 motion.py가 더한다.
        fb = cfg.get("finger_bend", [14, 34, 54])
        for frac, bend, rk in ((0.45, fb[0], taper[0]), (0.30, fb[1], taper[1]), (0.25, fb[2], taper[2])):
            bd = math.radians(bend)
            d = (d0 * math.cos(bd) + npalm * math.sin(bd)).normalized()
            p = p + d * (frac * ln * L)
            pts.append(p)
            radii.append(r * L * rk)
        tube(pts, radii, side)
        # 마디: 손허리손가락관절(pts[1]), 몸쪽 손가락뼈사이관절, 먼쪽 손가락뼈사이관절, 손끝
        nm = ("index", "middle", "ring", "pinky")[fingers.index((a0, ln, r, fan, s0))]
        JOINTS["fingers"][sd][nm] = [list(q) for q in pts[1:]] + [list(npalm)]

    # 엄지: 손목 가까이의 앞쪽에서 비스듬히 나온다. 뿌리에는 두툼한 살이 있다.
    d0 = (u * 0.82 + wv * 0.48 + npalm * 0.30).normalized()
    side = d0.cross(npalm).normalized()
    p = at(0.08, 0.10, 0.02)
    pts, radii = [], []
    for k, r in ((0.0, 0.095), (0.14, 0.085), (0.28, 0.068), (0.40, 0.058)):
        pts.append(p + d0 * (k * L) + u * (0.5 * k * k * L))
        radii.append(r * L)
    tube(pts, radii, side)
    # 엄지의 마디: 손목손허리관절(뿌리), 손허리손가락관절, 손가락뼈사이관절, 끝. 끝은 관의 둥근 마개만큼 더 간다.
    tip = pts[-1] + (pts[-1] - pts[-2]).normalized() * (0.06 * L)
    JOINTS["fingers"][sd]["thumb"] = [list(q) for q in pts] + [list(tip), list(npalm)]
    JOINTS["fingers"][sd]["palm"] = dict(wrist=list(cw), axis=list(u), thumb_side=list(wv), normal=list(npalm), length=L)


LEG_TOP = {}


def build_foot_detail(heel, toe, fwd, sidev, sg, L, ft):
    """맨발. 발꿈치, 발등, 발바닥의 장심, 발볼, 다섯 발가락을 따로 만든다. 치수는 발의 길이 L에 대한 비율이다.

    - 발꿈치는 발목보다 뒤로 나오고, 뒤와 아래가 둥글다.
    - 발등은 발목 앞에서 가장 높고 발가락 쪽으로 낮아진다. 등마루는 가운데가 아니라 안쪽(엄지 쪽)에 치우쳐 있어서,
      안쪽은 가파르고 바깥쪽은 완만하게 내려간다.
    - 발바닥은 평평하지 않다. 안쪽 가운데가 떠 있고(장심), 바깥쪽 가장자리는 바닥에 닿는다.
    - 발볼은 발가락이 시작하는 자리에서 가장 넓다. 발가락의 끝을 이은 선은 엄지에서 새끼로 가면서 뒤로 물러난다.
    """
    ms = 1 if sidev.x * sg < 0 else -1  # sidev가 안쪽(다른 발 쪽)을 가리키면 1
    # (발꿈치에서 잰 자리, 반폭, 높이, 장심이 뜨는 정도)
    # 발꿈치를 발목보다 높거나 넓게 만들면 굽이 달린 신발처럼 보인다. 발꿈치의 높이는 복사뼈 아래까지만 온다.
    prof = [(0.00, 0.064, 0.145, 0.0), (0.03, 0.090, 0.195, 0.0), (0.10, 0.108, 0.245, 0.0), (0.26, 0.120, 0.31, 0.25),
            (0.40, 0.135, 0.29, 1.0), (0.54, 0.158, 0.225, 0.8), (0.66, 0.183, 0.158, 0.2), (0.75, 0.190, 0.115, 0.0),
            (0.82, 0.182, 0.098, 0.0)]
    # 설정의 foot_profile이 있으면 그것을 쓴다: 옆모습 그림의 가까운 발에 맞춘 발등의 높이(foot_fit.py).
    if cfg.get("foot_profile"):
        prof = [tuple(r) for r in cfg["foot_profile"]]
    fw = cfg.get("foot_width", 1.0)  # 발의 폭에 곱하는 값 (앞모습 그림의 발에 맞춘다)
    prof = [(t, hw * fw, hh, ar) for t, hw, hh, ar in prof]
    n = 24
    rings = []
    for t, hw, hh, arch in prof:
        cc = heel.lerp(toe, t)
        ring = add_ring(cc + Vector((0, 0, hh * L / 2)), sidev, UP, hw * L, hh * L / 2, {ft: 1}, n)
        for k, v in enumerate(ring):
            th = 2 * math.pi * k / n
            c_, s_ = math.cos(th), math.sin(th)
            med = ms * c_  # 안쪽이면 양수
            if s_ >= 0:  # 발등: 등마루를 안쪽으로 옮긴다.
                z = hh * L / 2 * (1 + s_)
                x = hw * L * c_ + ms * 0.24 * hw * L * s_ * s_
            else:  # 발바닥: 납작하게 누르고, 안쪽 가운데를 띄운다.
                z = hh * L / 2 * (1 - abs(s_) ** 0.45)
                z += arch * 0.055 * L * clamp01(0.5 + med) * abs(s_) ** 0.6
                x = hw * L * c_ * (1 - 0.10 * arch * clamp01(med) * abs(s_))
            v.co = cc + sidev * x + Vector((0, 0, z))
        rings.append(ring)
    skin(rings)
    # 발가락: (안쪽으로 치우친 정도, 시작하는 자리, 길이, 굵기, 벌어지는 각도)
    toes = ((0.60, 0.795, 0.205, 0.064, 3), (0.14, 0.800, 0.205, 0.043, 0), (-0.17, 0.785, 0.180, 0.040, -3),
            (-0.45, 0.760, 0.158, 0.037, -6), (-0.70, 0.730, 0.135, 0.034, -10))
    hw_ball = 0.188 * L * fw
    tk = cfg.get("foot_toe_thick", 1.0)  # 발가락의 굵기에 곱하는 값
    th = cfg.get("foot_toe_height", 1.0)  # 발가락의 높이에만 곱하는 값 (폭은 그대로 두고 발가락의 위 윤곽을 낮춘다)
    for mfrac, t0, ln, r, fan in toes:
        r *= tk
        f = math.radians(fan)
        d = (fwd * math.cos(f) + sidev * (ms * math.sin(f))).normalized()
        a = Vector((d.y, -d.x, 0))
        root = heel.lerp(toe, t0) + sidev * (ms * mfrac * hw_ball)
        rg = []
        # (길이에서의 자리, 폭, 높이, 들린 정도): 마디에서 조금 들리고, 끝의 살은 둥글게 부푼다.
        for q, kw, kh, lift in ((-0.25, 1.0, 1.0, 0.25), (0.15, 0.98, 0.95, 0.30), (0.45, 0.92, 0.86, 0.22),
                                (0.75, 1.04, 0.90, 0.0), (0.93, 0.88, 0.74, 0.0), (1.0, 0.50, 0.45, 0.05)):
            rv = 0.92 * r * L * kh * th
            cz = rv + lift * r * L
            rg.append(add_ring(root + d * (q * ln * L) + Vector((0, 0, cz)), a, UP, r * L * kw, rv, {ft: 1}, 10))
        skin(rg)


def ang_gauss(a, a0, s):
    """각도(도)의 차이에 대한 종 모양. 360도를 넘어가는 자리를 잇는다."""
    d = (a - a0 + 180) % 360 - 180
    return math.exp(-(d / s) ** 2)


def leg_relief(a, z, zc, zk, za):
    """다리의 근육과 뼈가 겉면을 안팎으로 미는 양(m).

    a: 다리 둘레의 각도(도). 0은 앞, 90은 바깥, 180은 뒤, -90은 안쪽(다른 다리 쪽).
    zc, zk, za: 가랑이, 무릎뼈의 가운데, 발목 위의 가장 가는 자리의 높이.
    윤곽은 다리의 폭과 두께만 준다. 어느 근육이 둘레의 어느 쪽을 채우는지는 해부학의 구조로 넣는다.
    """
    M = cfg.get("muscle", 1.0)
    g = ang_gauss
    o = 0.0
    if z > zk:  # 넓적다리
        t = (z - zk) / (zc - zk)  # 0은 무릎, 1은 가랑이
        up = sstep((t - 0.10) / 0.15)
        # 대퇴사두근. 대퇴직근은 앞의 가운데를 길게 지나고, 외측광근은 바깥 앞을 채우며 가운데 높이에서 가장 굵다.
        # 내측광근은 무릎 바로 위 안쪽에 물방울 모양으로 맺힌다.
        o += M * 0.011 * g(a, 8, 30) * gauss(t - 0.58, 0.36)
        o += M * 0.012 * g(a, 62, 30) * gauss(t - 0.42, 0.30)
        o += M * 0.013 * g(a, -48, 24) * gauss(t - 0.16, 0.14)
        o -= M * 0.003 * g(a, 34, 12) * gauss(t - 0.40, 0.28)   # 대퇴직근과 외측광근 사이의 얕은 골
        # 넙다리빗근: 바깥 위에서 안쪽 무릎으로 비스듬히 내려가는 얕은 골. 사두근과 모음근을 나눈다.
        o -= M * 0.003 * g(a, -78 + 62 * t, 10) * up * sstep((0.95 - t) / 0.2)
        # 모음근: 안쪽 위를 채운다.
        o += M * 0.006 * g(a, -100, 34) * gauss(t - 0.82, 0.26)
        # 엉덩정강띠: 바깥 옆은 납작하다.
        o -= M * 0.003 * g(a, 95, 14) * gauss(t - 0.40, 0.35)
        # 뒤: 대퇴이두근은 바깥 뒤, 반힘줄근과 반막근은 안쪽 뒤. 가운데 높이에서 가장 굵고,
        # 무릎으로 내려가면서 양옆으로 갈라져서 오금을 만든다.
        o += M * 0.012 * g(a, 150 + 14 * (1 - t), 26) * gauss(t - 0.50, 0.30)
        o += M * 0.012 * g(a, -152 - 12 * (1 - t), 26) * gauss(t - 0.54, 0.30)
        o -= M * 0.004 * g(a, 180, 12) * gauss(t - 0.30, 0.30)
    else:  # 정강이
        t = (z - za) / (zk - za)  # 0은 발목, 1은 무릎
        # 장딴지근: 안쪽 갈래가 더 크고 더 아래까지 내려온다. 두 갈래 사이에 얕은 골이 있다.
        o += M * 0.010 * g(a, -150, 30) * gauss(t - 0.66, 0.17)
        o += M * 0.008 * g(a, 150, 28) * gauss(t - 0.73, 0.15)
        o -= M * 0.003 * g(a, 180, 9) * gauss(t - 0.70, 0.15)
        # 가자미근: 장딴지근의 아래 양옆으로 비어져 나온다.
        o += M * 0.003 * (g(a, 105, 24) + g(a, -105, 24)) * gauss(t - 0.48, 0.20)
        # 아킬레스힘줄: 뒤의 가운데에 서고, 양옆은 꺼진다.
        o += M * 0.004 * g(a, 180, 14) * gauss(t - 0.10, 0.16)
        o -= M * 0.005 * (g(a, 125, 18) + g(a, -125, 18)) * gauss(t - 0.08, 0.12)
        # 정강뼈: 앞 안쪽에 모서리가 서고, 그 안쪽 면은 살이 없어서 납작하다. 앞정강근은 모서리의 바깥을 채운다.
        o += M * 0.003 * g(a, -12, 10) * sstep((t - 0.1) / 0.15) * sstep((0.9 - t) / 0.15)
        o -= M * 0.003 * g(a, -52, 20) * gauss(t - 0.45, 0.30)
        o += M * 0.004 * g(a, 38, 22) * gauss(t - 0.66, 0.20)
        # 복사뼈: 안쪽이 더 높고 바깥쪽이 더 낮다.
    # 무릎: 앞에는 무릎뼈가 나오고 그 양옆은 꺼진다. 뒤에는 오금이 꺼지고 양옆에 힘줄이 선다.
    o += 0.008 * g(a, 0, 32) * gauss(z - zk, 0.024 * H)
    o -= 0.002 * (g(a, 55, 16) + g(a, -55, 16)) * gauss(z - (zk - 0.005 * H), 0.020 * H)
    o += 0.003 * g(a, 0, 14) * gauss(z - (zk - 0.035 * H), 0.012 * H)  # 무릎뼈 아래의 정강뼈 거친면
    o -= 0.007 * g(a, 180, 24) * gauss(z - zk, 0.022 * H)
    o += 0.003 * (g(a, 140, 12) + g(a, -140, 12)) * gauss(z - (zk + 0.010 * H), 0.020 * H)
    return o


def malleoli(a, z):
    """복사뼈가 겉면을 미는 양(m). 안쪽이 더 높고 조금 앞에, 바깥쪽이 더 낮고 조금 뒤에 있다.

    높이는 바닥에서 잰다. 발을 키에 대한 비율로 만들기 때문이다. 복사뼈는 발목의 폭을 넓히는 뼈라서,
    앞모습의 폭을 넘지 않게 하는 제약을 받지 않는다. 제약을 받으면 튀어나오지 않고 둘레만 가늘어진다.
    """
    return (0.008 * ang_gauss(a, -84, 26) * gauss(z - 0.049 * H, 0.011 * H)
            + 0.007 * ang_gauss(a, 100, 26) * gauss(z - 0.042 * H, 0.011 * H))


def apply_leg_relief(ring, cx, cy, ra, rb, z, sg, zc, zk, za, k):
    ext0 = (min(v.co.x for v in ring), max(v.co.x for v in ring), min(v.co.y for v in ring), max(v.co.y for v in ring))
    p0 = {v: (v.co.x, v.co.y) for v in ring}
    for v in ring:
        dx, dy = v.co.x - cx, v.co.y - cy
        a = math.degrees(math.atan2(sg * dx / ra, -dy / rb))
        o = k * leg_relief(a, z, zc, zk, za)
        nrm = Vector((dx / (ra * ra), dy / (rb * rb), 0))
        if nrm.length > 1e-9:
            nrm.normalize()
            v.co.x += nrm.x * o
            v.co.y += nrm.y * o
    # 굴곡을 더한 뒤에도 앞모습의 폭과 옆모습의 두께는 잰 값을 넘지 않는다. 넘은 만큼 그쪽 면을 물린다.
    ext1 = (min(v.co.x for v in ring), max(v.co.x for v in ring), min(v.co.y for v in ring), max(v.co.y for v in ring))
    for v in ring:
        x0, y0 = p0[v]
        wx, wy = sstep(abs(x0 - cx) / (0.5 * ra)), sstep(abs(y0 - cy) / (0.5 * rb))
        if x0 < cx and ext1[0] < ext0[0]:
            v.co.x += (ext0[0] - ext1[0]) * wx
        if x0 >= cx and ext1[1] > ext0[1]:
            v.co.x -= (ext1[1] - ext0[1]) * wx
        if y0 < cy and ext1[2] < ext0[2]:
            v.co.y += (ext0[2] - ext1[2]) * wy
        if y0 >= cy and ext1[3] > ext0[3]:
            v.co.y -= (ext1[3] - ext0[3]) * wy
    if cfg.get("foot_detail") and z < 0.09 * H:
        for v in ring:
            dx, dy = p0[v][0] - cx, p0[v][1] - cy
            o = malleoli(math.degrees(math.atan2(sg * dx / ra, -dy / rb)), z)
            nrm = Vector((dx / (ra * ra), dy / (rb * rb), 0))
            if nrm.length > 1e-9:
                v.co += nrm.normalized() * o


def build_leg(sd, y_leg):
    leg = F["legs"][sd]
    sg = 1 if sd == "L" else -1
    th, sh, ft = "thigh." + sd, "shin." + sd, "foot." + sd
    kd = cfg.get("leg_depth_ratio", 1.05)

    def w(co):
        k = clamp01(0.5 + (co.z - Z_KNEE) / (0.08 * H))
        f = clamp01((0.075 * H - co.z) / (0.055 * H)) * 0.6
        return {th: k * (1 - f), sh: (1 - k) * (1 - f), ft: f}

    rows = list(leg["rings"])
    # 옆모습에서 잰 다리의 앞뒤 위치와 두께: 줄 → (중심 y, 반두께)
    side_at = None
    if "leg_front" in prof:
        zr = np.array([front.z(r[0]) for r in rows])[::-1]
        yc = ((prof["leg_front"] + prof["leg_back"]) / 2)[::-1]
        hb = ((prof["leg_back"] - prof["leg_front"]) / 2)[::-1]
        side_at = lambda z: (float(np.interp(z, zr, yc)), float(np.interp(z, zr, hb)))
    step = rows[1][0] - rows[0][0]
    bare = not F["hems"]  # 옷자락이 없으면 골반이 드러난다.
    # 맨몸에서는 다리를 골반 안쪽까지 올려서 몸통과 겹친다. 같은 높이에서 각각 닫으면 줄이 남는다.
    top = rows[0][0] - 0.08 * H * S if bare else front.row(Z_HIP - 0.05 * H)
    LEG_TOP[sd] = front.z(top)
    crotch_row = rows[0][0]
    r = rows[0][0] - (step / 4 if bare else step)
    while r > top:
        if bare:  # 다리의 윗부분이 골반의 절반을 채우게 해서 몸통과 턱 없이 잇는다.
            x, _, ra, _ = torso_at(r)
            rows.insert(0, (r, CX + (x + sg * ra * 0.5) * S, ra * 0.5 * S))
        else:  # 옷에 가려진 부분은 드러난 부분의 굵기를 그대로 쓴다.
            rows.insert(0, (r, rows[0][1], rows[0][2] * 0.99))
        # 골반에서는 고리를 촘촘하게 둔다. 성기면 엉덩이 아래로 말려 들어가는 곡면이 고리마다 꺾여서 가로 띠로 보인다.
        r -= step / 4 if bare else step
    r, c, h = rows[-1]
    # 맨발에서는 발목의 고리를 촘촘하게 둔다. 성기면 복사뼈가 들어갈 자리가 없다.
    low = ((0.068, 1.0), (0.058, 1.0), (0.048, 0.99), (0.039, 0.96), (0.03, 0.9)) if cfg.get("foot_detail") \
        else ((0.055, 0.95), (0.03, 0.9))
    for z, k in low:
        rows.append((front.row(z * H), c, h * k))
    # 근육을 놓을 기준 높이를 앞모습의 폭에서 찾는다. 무릎 아래의 가장 가는 자리와 발목 위의 가장 가는 자리.
    zw = np.array([(front.z(r), h) for r, c, h in rows])
    def narrowest(lo, hi):
        m = (zw[:, 0] > lo) & (zw[:, 0] < hi)
        return float(zw[m][np.argmin(zw[m][:, 1]), 0]) if m.any() else (lo + hi) / 2
    z_knee = narrowest(0.21 * H, 0.31 * H) + 0.025 * H  # 무릎뼈의 가운데는 가장 가는 자리보다 조금 위다.
    z_ank = narrowest(0.06 * H, 0.14 * H)
    JOINTS["legs"][sd] = dict(z_knee=z_knee, z_ank=z_ank, rings=[[X(c), front.z(r), h / S] for r, c, h in rows])
    z_crotch = front.z(crotch_row)
    if side_at and bare and cfg.get("shin_straight", True):
        # 정강이의 앞선은 무릎 아래에서 발목까지 곧다. 옆모습의 윤곽은 발목 가까이에서 건너편 다리와 발이
        # 앞으로 비어져 나와서(원근), 그대로 따르면 정강이가 발목 위에서 앞으로 휜다. (사용자의 판정)
        # 무릎 아래와 종아리 아래의 두 높이에서 잰 앞선을 발목까지 곧게 늘이고, 뒷선만 윤곽을 따른다.
        raw = side_at
        z_hi, z_lo = z_knee - 0.045 * H, z_ank + 0.06 * H
        f_hi, f_lo = (raw(z_hi)[0] - raw(z_hi)[1]), (raw(z_lo)[0] - raw(z_lo)[1])
        slope = min(max((f_lo - f_hi) / (z_hi - z_lo), 0.0), cfg.get("shin_slope_max", 0.13))
        f_lo = f_hi + slope * (z_hi - z_lo)
        def side_at(z):
            yc_, hb_ = raw(z)
            t = sstep((z_hi - z) / (0.03 * H))
            fr = (1 - t) * (yc_ - hb_) + t * (f_hi + slope * (z_hi - z))
            bk = yc_ + hb_
            # 발목의 두께는 폭보다 조금 두껍다. 뒷선이 건너편 다리에 가려서 얇게 재어지면 앞선에서 두께를 채운다.
            bk = max(bk, fr + t * 2 * 1.2 * float(np.interp(z, zw[::-1, 0], zw[::-1, 1])) / S) if t > 0 else bk
            # 두께가 넘치면(발꿈치가 윤곽에 섞이면) 앞선은 두고 뒷선을 당긴다.
            # 발목은 폭보다 두껍다(정강뼈의 앞에서 아킬레스힘줄까지). 묶는 비율은 설정으로 바꿀 수 있다.
            bk = min(bk, fr + 2 * cfg.get("ankle_depth_cap", 1.35) * float(np.interp(z, zw[::-1, 0], zw[::-1, 1])) / S) \
                if t >= 1 else bk
            # 종아리: 옆모습의 두께는 건너편 다리가 겹쳐서 부풀어 있다. 폭에 대한 비율로 두께를 묶는다. (사용자의 판정: 종아리가 너무 크다)
            kc = cfg.get("calf_depth", 1.2)
            cap = fr + 2 * kc * float(np.interp(z, zw[::-1, 0], zw[::-1, 1])) / S
            # 무릎 뒤에서부터 넓은 구간에 걸쳐 묶는다. 좁은 구간에서 묶으면 오금 아래에 턱이 생긴다.
            tc = sstep((z_hi + 0.04 * H - z) / (0.09 * H)) * sstep((z - z_ank - 0.02 * H) / (0.05 * H))
            bk = bk - tc * max(0.0, bk - cap)
            return (fr + bk) / 2, (bk - fr) / 2
    if side_at and bare and cfg.get("shin_straight", True):
        # 종아리의 뒷선을 높이 방향으로 고르게 한다. 잰 값을 그대로 쓰면 뒷선이 잘게 꺾인다. (사용자의 판정)
        base = side_at
        zs = np.linspace(z_ank - 0.03 * H, z_knee + 0.02 * H, 120)
        fb = np.array([(base(z)[0] - base(z)[1], base(z)[0] + base(z)[1]) for z in zs])
        sg_ = cfg.get("calf_smooth", 0.022) * H / (zs[1] - zs[0])
        kx = np.arange(-int(3 * sg_), int(3 * sg_) + 1)
        ker = np.exp(-(kx / sg_) ** 2 / 2); ker /= ker.sum()
        pad = np.pad(fb[:, 1], len(kx) // 2, mode="edge")
        sm = np.convolve(pad, ker, mode="valid")
        # 양 끝에서는 원래의 값으로 돌아가서 무릎과 발목에 턱이 생기지 않게 한다.
        e = np.minimum(1, np.minimum(zs - zs[0], zs[-1] - zs) / (0.035 * H))
        e = e * e * (3 - 2 * e)
        bks = fb[:, 1] * (1 - e) + sm * e
        def side_at(z):
            if z <= zs[0] or z >= zs[-1]:
                return base(z)
            fr = base(z)[0] - base(z)[1]
            bk = float(np.interp(z, zs, bks))
            return (fr + bk) / 2, (bk - fr) / 2
    rings = []
    for r, c, h in rows:
        y, rb = y_leg, h / S * kd
        kl = 1.0
        if side_at:
            y, rb = side_at(front.z(min(max(r, leg["rings"][0][0]), leg["rings"][-1][0])))
            rb = min(max(rb, 0.8 * h / S), cfg.get("ankle_depth_cap", 1.35) * h / S)
        ring = add_ring((X(c), y, front.z(r)), XAX, FRONT, h / S, rb, w)
        if bare:
            # 골반: 다리의 맨 위는 몸통 단면의 절반 모양에서 시작해서, 가랑이 아래로
            # 내려가면서 다리의 타원으로 옮겨 간다. 타원 두 개를 그대로 몸통에 꽂으면
            # 몸통의 바닥이 선반처럼 남는다.
            tx, ty, ta, tb = torso_at(min(r, crotch_row - 4))
            tb0 = tb
            t = clamp01((r - crotch_row) / (0.075 * H * S))
            t = t * t * (3 - 2 * t)
            kl = t  # 골반에서는 다리의 근육을 넣지 않는다.
            for k, v in enumerate(ring):
                an = 2 * math.pi * k / SEG
                # 몸통과 겹치는 구간에서는 다리를 몸통보다 조금 작게 시작해서 가랑이 위에서 같은 크기가 된다.
                # 골반에서는 다리의 겉면이 몸통의 겉면을 그대로 대신한다. 다리를 몸통보다 아주 조금(리메시의 한 칸보다
                # 작게) 크게 해서, 겹치는 구간 전체에서 다리의 겉면만 남게 한다. 다리가 중간 높이에서 몸통 밖으로
                # 나오게 하면 그 높이에 가로 띠가 생기고, 두 겉면이 똑같이 겹치면 얇은 흠이 생긴다.
                kq = 1.003
                # 꼭짓점마다 tb에 다시 곱하면 고리를 한 바퀴 도는 동안 계속 줄어든다. 따로 둔다.
                ta_, tb_ = ta * kq, tb0 * kq
                px = tx + ta_ * (0.5 * sg + 0.5 * math.cos(an))
                d = tb_ * math.sqrt(max(0.0, 1 - ((px - tx) / ta) ** 2))
                sn = math.sin(an)
                # 허벅지는 가랑이 위에서부터 한쪽씩 둥글어지기 시작한다. 몸통 단면의 절반을 그대로 쓰면
                # 앞면과 뒷면이 넓고 평평해서, 사타구니 둘레의 허벅지가 앞뒤로 눌린 것처럼 보인다. (사용자의 판정)
                # 몸통이 줄어들기 시작한 높이보다 조금 아래에서 시작한다. 더 위에서 시작하면 들어간 자리로
                # 몸통의 겉면이 비어져 나와서 엉덩이의 가운데 높이에 띠가 생긴다.
                r0 = F["crotch"] - 0.055 * H * S
                q = cfg.get("thigh_round", 0.5) * sstep((r - r0) / max(1.0, crotch_row - r0))
                q *= 1.0 if sn > 0 else cfg.get("thigh_round_back", 0.6)
                d = (1 - q) * d + q * tb_ * abs(sn)
                py = ty - max(-1.0, min(1.0, sn / 0.5)) * d  # 바깥쪽은 몸통의 단면과 정확히 겹친다.
                v.co.x += (px - v.co.x) * (1 - t)
                v.co.y += (py - v.co.y) * (1 - t)
            # 엉덩이의 굴곡은 다리의 윗부분까지 이어지고, 가랑이 아래에서 조금씩 줄어서 없어진다.
            # 어느 높이에서 한 번에 끊으면 그 자리에 턱이 생겨서 엉덩이 아래에 곧은 가로 띠가 남는다.
            fade = 1 - sstep((r - crotch_row) / (cfg.get("glute_fade", 0.075) * H * S))
            if cfg.get("relief") and fade > 0:
                apply_relief(ring, tx, ty, ta, tb0, front.z(r), TORSO_TL, fade)
        if cfg.get("leg_relief") and kl > 0 and front.z(r) > 0.028 * H:
            apply_leg_relief(ring, X(c), y, h / S, rb, front.z(r), sg, z_crotch, z_knee, z_ank, kl)
        rings.append(ring)
    skin(rings)
    if side_at:
        y_leg = side_at(Z_ANKLE)[0]

    # 발: 앞쪽 바깥으로 뻗는 관. 치수는 키에 대한 비율로 정한다.
    Lf = cfg.get("foot_length", 0.15 * H)
    ax = X(c)
    splay = (X(leg["toe_x"]) - ax) * 0.9
    # 맨발의 발꿈치는 발목 뒤로 조금만 나온다. (사용자의 판정: 발꿈치가 너무 크다)
    hb = cfg.get("heel_back", 0.215) if cfg.get("foot_detail") else 0.28
    heel = Vector((ax - splay * 0.25, y_leg + hb * Lf, 0))
    toe = Vector((ax + splay, y_leg - (1 - hb) * Lf, 0))
    if cfg.get("foot_toe_out") is not None:
        # 발끝이 바깥으로 돌아간 각도(도)를 직접 준다. 앞모습의 발끝의 폭(toe_x)은 발 전체의 윤곽의 가운데라서,
        # 발이 바깥으로 많이 돌아간 사람에게서는 각도가 작게 나온다. 발목을 중심으로 돌린다.
        th = math.radians(cfg["foot_toe_out"])
        d = Vector((sg * math.sin(th), -math.cos(th), 0))
        heel = Vector((ax, y_leg, 0)) - d * (hb * Lf)
        toe = Vector((ax, y_leg, 0)) + d * ((1 - hb) * Lf)
    fwd = (toe - heel).normalized()
    sidev = Vector((fwd.y, -fwd.x, 0))
    JOINTS["feet"][sd] = dict(heel=list(heel), toe=list(toe), length=Lf, ankle_y=y_leg)
    if cfg.get("foot_detail"):
        build_foot_detail(heel, toe, fwd, sidev, sg, Lf, ft)
        return heel, toe
    prof_f = [(0.00, 0.12, 0.26), (0.06, 0.17, 0.40), (0.16, 0.19, 0.45), (0.32, 0.21, 0.46),
              (0.50, 0.22, 0.38), (0.68, 0.215, 0.30), (0.84, 0.20, 0.25), (0.94, 0.165, 0.21),
              (1.00, 0.11, 0.15)]
    rings = []
    for t, hw, hh in prof_f:
        cc = heel.lerp(toe, t) + Vector((0, 0, hh * Lf / 2))
        rings.append(add_ring(cc, sidev, UP, hw * Lf, hh * Lf / 2, {ft: 1}, 16))
    skin(rings)
    return heel, toe


y_top = build_torso()
build_head(y_top)
i_arm = int(np.argmin([abs(r[0] - F["armpit"]) for r in F["torso_rings"]]))
y_arm = float((prof["torso_front"][i_arm] + prof["torso_back"][i_arm]) / 2)
y_leg = float((prof["torso_front"][-1] + prof["torso_back"][-1]) / 2)
feet = {}
for sd in "LR":
    build_arm(sd, y_arm)
    if F["legs"]:
        feet[sd] = build_leg(sd, y_leg)
TAG[0] = 1.0
for part in A.parts_of(cfg, "ponytail"):
    if part.get("auto") and cfg.get("head_views") and "left" in sides:
        build_ponytail_auto(part)
        continue
    # tube의 줄: [x, y, z, 반지름] 또는 [x, y, z, 좌우 반지름, 앞뒤 반지름] (m)
    skin([add_ring(tuple(t[:3]), XAX, FRONT, t[3], t[4] if len(t) > 4 else t[3] * 0.9, {"head": 1}, 24)
          for t in part["tube"]])

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def nape_trim(nt):
    """목의 밑동 뒤에서 등 위쪽의 가운데를 앞으로 깎는다. 몸은 팔을 든 T 자세의 그림으로 만들어서, 목 바로 밑의
    승모근이 팔을 내린 사진(A 자세의 옆모습)보다 1.4~1.8 cm 뒤로 불룩하다. 그래서 옆에서 보면 뒷목이 거의 곧게
    내려오다가 이 혹에서 갑자기 뒤로 꺾인다. 높이(z)마다 앞으로 옮길 거리(dy, m)를 z_dy에서 곧게 섞어 읽고,
    가운데에서 옆으로 갈수록 가우스(sigma_x)로 줄인다. 뒤나 위를 보는 겉면만 옮기고, 묶은 머리의 관은 건드리지
    않는다. 한 덩어리로 합치기 전에 깎는다. 합친 뒤에 깎으면 합칠 때 묶은 머리의 끝이 깎기 전의 등에 붙는다."""
    zd = np.array(nt["z_dy"], float)
    zd = zd[np.argsort(zd[:, 0])]
    sx = nt.get("sigma_x", 0.05)
    bm.normal_update()
    moved = 0
    for v in bm.verts:
        c, nv = v.co, v.normal
        if not (zd[0, 0] < c.z < zd[-1, 0]) or abs(c.x) > 3 * sx or c.y <= 0.0 or tags[v] > 0.5:
            continue
        if nv.y + nv.z <= 0.2:   # 뒤나 위를 보는 겉면
            continue
        d = float(np.interp(c.z, zd[:, 0], zd[:, 1])) * math.exp(-(c.x / sx) ** 2)
        v.co.y += d
        moved += abs(d) > 0.0005
    print(f"목의 밑동 뒤를 깎음: 꼭짓점 {moved}개, 가장 많이 옮긴 거리 {1000 * abs(zd[:, 1]).max():.1f} mm")


if cfg.get("nape_trim"):
    nape_trim(cfg["nape_trim"])

bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
bm.verts.index_update()

# ---------------------------------------------------------------- 한 덩어리로 합치기
bpy.ops.wm.read_factory_settings(use_empty=True)
src_mesh = bpy.data.meshes.new("src")
bm.to_mesh(src_mesh)
src = bpy.data.objects.new("src", src_mesh)
bpy.context.scene.collection.objects.link(src)
m = src.modifiers.new("remesh", "REMESH")
m.mode = "VOXEL"
m.voxel_size = cfg.get("voxel_size", 0.0035 * H)
m = src.modifiers.new("smooth", "SMOOTH")
m.factor, m.iterations = 0.5, cfg.get("smooth_iterations", 2)
dg = bpy.context.evaluated_depsgraph_get()
dense = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
ntri_dense = sum(len(p.vertices) - 2 for p in dense.polygons)
obj = bpy.data.objects.new(NAME, dense)
bpy.context.scene.collection.objects.link(obj)
if cfg.get("blend_seams"):
    # 관과 관이 만나는 자리(어깨, 가랑이)는 그 둘레만 따로 고르게 다듬어서 이음매를 없앤다.
    co = np.empty(len(dense.vertices) * 3)
    dense.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    wgt = np.zeros(len(co))
    for sd in "LR":
        arm = F["arms"][sd]
        c = arm["centers"][0]
        p = np.array([X(c[0]), y_arm, front.z(c[1])])
        # 다듬는 중심은 팔의 시작보다 몸 쪽 위로 둔다. 골은 삼각근과 몸통(쇄골의 끝, 승모근)이 만나는
        # 안쪽에 지고, 바깥쪽의 삼각근은 다듬으면 굴곡이 뭉개진다.
        R = cfg.get("shoulder_blend", 1.45) * arm["radii"][0] / S
        p = p + np.array([-math.copysign(0.25 * R, p[0]), 0, 0.15 * R]) if cfg.get("shoulder_blend") else p
        wgt = np.maximum(wgt, np.clip(1.6 * (1 - np.linalg.norm(co - p, axis=1) / R), 0, 1))
    if cfg.get("foot_detail"):
        # 정강이의 관이 발의 덩어리에 꽂힌 자리에 턱이 생긴다. 발목 둘레를 다듬어서 아킬레스힘줄에서 발꿈치로,
        # 정강이에서 발등으로 이어지게 한다. 복사뼈가 뭉개지지 않도록 세기는 낮춘다.
        for sd in feet:
            heel, toe = feet[sd]
            p = np.array(heel.lerp(toe, 0.27)) + np.array([0, 0, 0.040 * H])
            dd = (co - p) * np.array([1.0, 0.75, 1.0])  # 앞뒤로 길게 다듬는다.
            wgt = np.maximum(wgt, 0.7 * np.clip(1.5 * (1 - np.linalg.norm(dd, axis=1) / (0.05 * H)), 0, 1))
    if F["crotch"] and not F["hems"]:
        zc = front.z(F["crotch"])
        band = np.clip(1.5 * (1 - abs(co[:, 2] - zc) / (0.05 * H)), 0, 1)
        # 허벅지가 둥글어지기 시작하는 높이와 다리의 꼭대기가 옆구리에 가는 가로 흠으로 드러난다.
        # 그 높이의 옆구리만 좁게 다듬는다. 앞과 뒤는 건드리지 않는다.
        side = (np.abs(co[:, 0]) > 0.07 * H) & (np.abs(co[:, 0]) < 0.14 * H) & (np.abs(co[:, 1]) < 0.06 * H)
        for zt in [zc + 0.055 * H] + list(LEG_TOP.values()):
            wgt = np.maximum(wgt, side * np.clip(1.5 * (1 - abs(co[:, 2] - zt) / (0.025 * H)), 0, 1))
        # 엉덩이 쪽: 옆모습의 윤곽을 그대로 따르면 엉덩이 아래로 말려 들어가는 면이 평평한 비탈이 되고,
        # 비탈이 시작하고 끝나는 두 높이가 꺾여서 가로 띠로 보인다. 꺾이는 두 높이를 모두 덮는 넓은 구간을
        # 다듬어서 둥근 곡면으로 만든다. 구간이 좁아서 꺾이는 자리에 닿지 않으면 띠가 그대로 남는다.
        # 엉덩이의 골은 다듬지 않는다. 다듬으면 골이 메워진다.
        back = np.clip(1.6 * (1 - abs(co[:, 2] - (zc + 0.035 * H)) / (0.085 * H)), 0, 1)
        back *= 1 - np.exp(-(co[:, 0] / (0.02 * H)) ** 2)
        back *= cfg.get("blend_back", 1.0)
        band = np.where(co[:, 1] > 0.02, back, band)
        wgt = np.maximum(wgt, band)
    nb_cfg = cfg.get("neck_blend")
    if isinstance(nb_cfg, dict):
        nb_cfg = [nb_cfg]
    for nb in nb_cfg or []:
        # 목의 밑동 앞: 머리 쪽의 목과 몸통의 윗 끝이 만나는 자리에 가로 주름이 생기고, 쇄골 사이의 오목한
        # 곳이 구멍처럼 깊어진다. 그 둘레만 다듬어서 목에서 가슴으로 비스듬히 이어지게 한다.
        # 목의 밑동 뒤도 같다: 목의 관이 몸통의 윗면을 뚫고 나온 자리가 가로의 턱으로 남는다.
        p = np.array(nb["center"], float)
        r = np.asarray(nb.get("radii", [0.05, 0.04, 0.03]), float)
        d = np.linalg.norm((co - p) / r, axis=1)
        k = nb.get("strength", 1.0) * np.clip(1.6 * (1 - d), 0, 1)
        if nb.get("skip_hair"):
            # 묶은 머리의 관은 목덜미 가까이에 떠 있다. 함께 다듬으면 관의 끝이 줄어든다.
            hair_tree = BVHTree.FromBMesh(bm)
            for i in np.nonzero(k > 0)[0]:
                _, _, fi, _ = hair_tree.find_nearest(Vector(co[i]))
                if fi is not None and max(tags[q] for q in bm.faces[fi].verts) > 0.5:
                    k[i] = 0.0
        wgt = np.maximum(wgt, k)
    vg = obj.vertex_groups.new(name="blend")
    for i in np.nonzero(wgt > 0.01)[0]:
        vg.add([int(i)], float(wgt[i]), "REPLACE")
    m = obj.modifiers.new("blend", "SMOOTH")
    m.factor, m.iterations, m.vertex_group = 0.5, cfg.get("blend_iterations", 80), "blend"
m = obj.modifiers.new("decimate", "DECIMATE")
m.ratio = cfg.get("target_tris", 4000) / ntri_dense
if cfg.get("post_smooth", 0):
    # 면의 수를 줄일 때 생기는 가늘고 뒤틀린 세모꼴이 흰 점 같은 흠으로 보인다. 줄인 뒤에 아주 약하게 한 번 더 다듬는다.
    m = obj.modifiers.new("post", "SMOOTH")
    m.factor, m.iterations = 0.5, int(cfg["post_smooth"])
dg = bpy.context.evaluated_depsgraph_get()
mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
mesh.name = NAME
obj.modifiers.clear()
obj.data = mesh
bpy.data.objects.remove(src)
for p in mesh.polygons:
    p.use_smooth = True
ntri = sum(len(p.vertices) - 2 for p in mesh.polygons)

# ---------------------------------------------------------------- 가중치 옮기기
tree = BVHTree.FromBMesh(bm)
names = sorted({k for w in weights.values() for k in w})
W = np.zeros((len(mesh.vertices), len(names)))
HAIR = np.zeros(len(mesh.vertices))
for v in mesh.vertices:
    loc, _, fi, _ = tree.find_nearest(v.co)
    fv = bm.faces[fi].verts
    d = np.array([(loc - q.co).length for q in fv]) + 1e-5
    k = (1 / d) / (1 / d).sum()
    for q, kk in zip(fv, k):
        HAIR[v.index] += kk * tags[q]
        for nme, val in weights[q].items():
            W[v.index, names.index(nme)] += kk * val
nb = [[] for _ in mesh.vertices]
for e in mesh.edges:
    a, b = e.vertices
    nb[a].append(b)
    nb[b].append(a)
for _ in range(cfg.get("weight_smooth", 2)):  # 관이 만나는 자리의 경계를 부드럽게 한다.
    W = np.array([0.5 * W[i] + 0.5 * W[nb[i]].mean(0) if nb[i] else W[i] for i in range(len(W))])
W[W < 0.02] = 0
W /= W.sum(1, keepdims=True)
bm.free()

# ---------------------------------------------------------------- 뼈대
def P(c, y=0.0):
    return Vector((X(c[0]), y, front.z(c[1])))


BONES = [("hips", (0, y_leg, Z_HIP), (0, y_leg, Z_SPINE), None),
         ("spine", (0, y_leg, Z_SPINE), (0, y_arm, Z_CHEST), "hips"),
         ("chest", (0, y_arm, Z_CHEST), (0, y_arm, Z_NECK), "spine"),
         ("neck", (0, y_top + 0.01 * H, Z_NECK), (0, y_top, Z_HEAD), "chest"),
         ("head", (0, y_top, Z_HEAD), (0, y_top, H), "neck")]
for sd in "LR":
    a = F["arms"][sd]
    c = a["centers"]
    BONES += [("upper_arm." + sd, P(c[a["shoulder"]], y_arm), P(c[a["elbow"]], y_arm), "chest"),
              ("forearm." + sd, P(c[a["elbow"]], y_arm), P(c[a["wrist"]], y_arm), "upper_arm." + sd),
              ("hand." + sd, P(c[a["wrist"]], y_arm), P(c[-1], y_arm), "forearm." + sd)]
    if F["legs"]:
        rg = np.array(F["legs"][sd]["rings"])
        xk = X(float(np.interp(front.row(Z_KNEE), rg[:, 0], rg[:, 1])))
        xa = X(rg[-1, 1])
        heel, toe = feet[sd]
        BONES += [("thigh." + sd, (X(rg[0, 1]), y_leg, Z_HIP), (xk, y_leg - 0.005 * H, Z_KNEE), "hips"),
                  ("shin." + sd, (xk, y_leg - 0.005 * H, Z_KNEE), (xa, y_leg + 0.01 * H, Z_ANKLE), "thigh." + sd),
                  ("foot." + sd, (xa, y_leg + 0.01 * H, Z_ANKLE), (toe.x, toe.y, 0.012 * H), "shin." + sd)]

arm = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", arm)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for nme, h, t, parent in BONES:
    b = arm.edit_bones.new(nme)
    b.head, b.tail = Vector(h), Vector(t)
    if parent:
        b.parent = arm.edit_bones[parent]
        b.use_connect = (arm.edit_bones[parent].tail - Vector(h)).length < 1e-4
bpy.ops.object.mode_set(mode="OBJECT")
for nme, *_ in BONES:
    obj.vertex_groups.new(name=nme)
for i in range(len(W)):
    for j, nme in enumerate(names):
        if W[i, j] > 0 and nme in obj.vertex_groups:
            obj.vertex_groups[nme].add([i], float(W[i, j]), "REPLACE")
mesh.attributes.new("hair", "FLOAT", "POINT").data.foreach_set("value", HAIR)
obj.parent = rig
obj.modifiers.new("Armature", "ARMATURE").object = rig

mat = bpy.data.materials.new(NAME)
mat.diffuse_color = (0.6, 0.6, 0.6, 1)
mesh.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))

# 평가 스크립트가 쓸 수 있도록, 그림마다 모델의 좌표를 그림의 좌표로 옮기는 방법을 적어 둔다.
reg = {"front": dict(axis="x", sign=1, c=CX, S=S, bot=front.bot)}
if "back" in cfg["views"]:
    vb = A.View(os.path.join(ROOT, cfg["views"]["back"]), H)
    reg["back"] = dict(axis="x", sign=-1, c=A.analyze_front(vb)["cx"], S=vb.S, bot=vb.bot)
for facing, (v, p) in sides.items():
    # y = -(sign * px - f0) / S 이므로 px = sign * (f0 - y * S)
    reg[facing] = dict(axis="y", sign=-p["sign"], c=p["sign"] * p["f0"], S=v.S, bot=v.bot)
JOINTS["arms"] = {sd: dict(centers=[[X(c[0]), y_arm, front.z(c[1])] for c in F["arms"][sd]["centers"]],
                           radii=[r / S for r in F["arms"][sd]["radii"]],
                           shoulder=F["arms"][sd]["shoulder"], elbow=F["arms"][sd]["elbow"], wrist=F["arms"][sd]["wrist"])
                  for sd in "LR"}
JOINTS.update(y_arm=y_arm, y_leg=y_leg, y_top=y_top, tpose=bool(F.get("tpose")),
              z_head_bot=front.z(F["head_bot"]), z_armpit=front.z(F["armpit"]),
              z_crotch=front.z(F["crotch"]) if F["crotch"] else None, torso_tl=list(TORSO_TL))
info = dict(name=NAME, height=H, tris=ntri, verts=len(mesh.vertices), bones=len(BONES), views=reg, joints=JOINTS,
            landmarks=dict(head_bot=F["head_bot"], armpit=F["armpit"], crotch=F["crotch"],
                           z_neck=Z_NECK, z_chest=Z_CHEST, z_hip=Z_HIP))
json.dump(info, open(os.path.join(OUT, "analysis.json"), "w"), indent=1)
print(f"삼각형 {ntri}개, 꼭짓점 {len(mesh.vertices)}개, 뼈 {len(BONES)}개")
