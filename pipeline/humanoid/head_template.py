"""해부학적 기본 머리(MakeHuman의 기본 메시에서 잘라 낸 머리)를 입력 그림에 맞게 변형한다.

고리를 쌓아 만든 머리는 옆모습의 가운데 윤곽을 고리 전체에 써서, 코와 입술과 수염처럼 가운데만 나온 것이
귀에서 귀까지 가로 둔덕으로 번졌다. 기본 메시는 눈두덩, 광대, 입술, 턱, 귀가 이미 해부학적으로 맞게 생겼으므로,
그림의 윤곽과 얼굴의 기준점에 맞도록 공간을 부드럽게 휘기만 한다.

순서:
1. 높이: 기본 메시의 기준점(턱끝, 입, 코끝, 눈, 정수리)의 높이를 그림의 기준점의 높이로 옮기는 단조 함수.
   가로와 앞뒤는 전체 배율로 먼저 맞춘다.
2. 얇은 판 스플라인(thin plate spline)으로 남은 차이를 휜다. 조건은 세 가지다.
   - 앞모습의 윤곽: 높이마다 가장 바깥의 꼭짓점이 그림의 폭에 오게 한다(좌우 x만).
   - 옆모습의 윤곽: 가운데 선의 가장 앞과 가장 뒤의 꼭짓점이 그림의 앞선과 뒷선에 오게 한다(앞뒤 y만).
   - 얼굴의 기준점: 눈동자, 입꼬리, 콧방울의 좌우 자리.

이 파일은 bpy 없이 numpy와 scipy만 쓴다. build.py가 불러서 쓴다.
"""
import json
import math
import os

import numpy as np
from scipy.interpolate import PchipInterpolator, RBFInterpolator


def load(folder):
    """잘라 낸 머리(head.obj)와 기준점(head.json)을 읽는다. 면은 꼭짓점 번호의 목록이다."""
    V, F = [], []
    for line in open(os.path.join(folder, "head.obj")):
        if line.startswith("v "):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            F.append([int(t.split("/")[0]) - 1 for t in line.split()[1:]])
    meta = json.load(open(os.path.join(folder, "head.json")))
    return np.array(V), F, meta


def triangles(F):
    """사각형과 다각형의 면을 세모꼴로 나눈다."""
    return np.array([[f[0], f[k], f[k + 1]] for f in F for k in range(1, len(f) - 1)])


def slice_segments(V, tri, axis, value):
    """면들을 평면(axis 좌표 = value)으로 자른 선분들 (n, 2, 3)."""
    P = V[tri]
    d = P[:, :, axis] - value
    m = ((d > 0).sum(1) == 1) | ((d > 0).sum(1) == 2)
    P, d = P[m], d[m]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        c = d[:, a] * d[:, b] < 0
        t = np.where(c, d[:, a] / np.where(c, d[:, a] - d[:, b], 1), 0)[:, None]
        pts.append((P[:, a] + (P[:, b] - P[:, a]) * t, c))
    out = []
    for k in range(len(P)):
        q = [pp[k] for pp, cc in pts if cc[k]]
        if len(q) == 2:
            out.append(q)
    return np.array(out)


def cut(seg, axis, value):
    """선분들을 다시 평면(axis 좌표 = value)으로 잘라서 점들을 얻는다."""
    if not len(seg):
        return np.zeros((0, 3))
    d = seg[:, :, axis] - value
    c = d[:, 0] * d[:, 1] <= 0
    s, d = seg[c], d[c]
    t = (d[:, 0] / np.where(d[:, 0] != d[:, 1], d[:, 0] - d[:, 1], 1))[:, None]
    return s[:, 0] + (s[:, 1] - s[:, 0]) * t


def vertex_normals(V, F):
    tri = triangles(F)
    n = np.cross(V[tri[:, 1]] - V[tri[:, 0]], V[tri[:, 2]] - V[tri[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, tri[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def thicken_ears(V, F, meta, d):
    """귀를 겉면의 방향으로 d(m)만큼 부풀린다.

    귀는 얇아서(가장자리는 2 mm쯤) 복셀로 합칠 때 거의 사라진다. 앞뒤의 두 면이 서로 반대로 밀려서
    귀가 2d만큼 두꺼워진다. 귀의 자리는 기본 메시에서 잰 상자(head.json의 ears)다.
    """
    return V + vertex_normals(V, F) * (d * ear_weight(V, meta))[:, None]


def move_ears(V, meta, E):
    """귀를 그림의 자리와 크기로 옮긴다. 기본 메시의 좌표에서 하고, 새 귀의 자리를 적은 meta를 함께 돌려준다.

    기본 메시의 귀는 작고 둥글다(높이 4.8 cm, 너비 3.7 cm). 사람의 귀는 보통 눈썹의 높이에서 코밑의 높이까지
    걸치고(6~7 cm), 위가 뒤로 15도쯤 기울어 있다. E: center(옮기는 기준, 귀의 가운데), core_radii(통째로 옮기는
    타원체), falloff(타원체의 몇 배까지 차츰 덜 옮기는가), tilt_deg(옆에서 본 귀의 축이 뒤로 기운 각도),
    scale([축을 따라, 축에 수직으로]), shift([dy, dz]). 귀 둘레의 두개골은 함께 끌려가되 접히지 않게 넓게 푼다.
    """
    c = np.array(E["center"], float)
    r = np.array(E["core_radii"], float)
    fo = E.get("falloff", 2.5)
    q = np.stack([(np.abs(V[:, 0]) - c[0]) / r[0], (V[:, 1] - c[1]) / r[1], (V[:, 2] - c[2]) / r[2]], 1)
    t = np.clip((fo - np.linalg.norm(q, axis=1)) / (fo - 1), 0, 1)
    w = t * t * (3 - 2 * t)
    a = math.radians(E.get("tilt_deg", 15))
    u = np.array([math.sin(a), math.cos(a)])   # (y, z) 귀의 긴 축: 귓불에서 위로, 위가 뒤(+y)로 기운다
    v = np.array([math.cos(a), -math.sin(a)])
    s_al, s_ac = E.get("scale", [1.0, 1.0])
    sh = np.array(E.get("shift", [0.0, 0.0]), float)

    def tf(P):
        p = P[:, 1:3] - c[1:3]
        return np.outer(p @ u * s_al, u) + np.outer(p @ v * s_ac, v) + c[1:3] + sh

    out = np.array(V, float).copy()
    out[:, 1:3] += w[:, None] * (tf(out) - out[:, 1:3])
    m2 = json.loads(json.dumps(meta))
    ec = np.array(m2["ears"]["center"], float)
    ec[1:3] = tf(ec[None])[0]
    m2["ears"]["center"] = ec.tolist()
    m2["ears"]["radii"] = [m2["ears"]["radii"][0], m2["ears"]["radii"][1] * s_ac, m2["ears"]["radii"][2] * s_al]
    return out, m2


def ear_weight(V, meta):
    """귀를 덮는 타원체(head.json의 ears) 안에서 1, 가장자리로 가면서 0이 되는 값. 기본 메시의 좌표로 잰다."""
    e = meta["ears"]
    c, r = np.array(e["center"]), np.array(e["radii"])
    q = (np.abs(V[:, 0:1]) - c[0]) / r[0]
    q = np.concatenate([q, (V[:, 1:3] - c[1:3]) / r[1:3]], 1)
    return np.clip(1.5 * (1 - np.linalg.norm(q, axis=1)), 0, 1)


def fit(V, F, meta, T, sil, verbose=False):
    """기본 머리 V(기본 메시의 좌표)를 그림에 맞게 옮긴 꼭짓점을 돌려준다.

    T: 설정의 head_template. z(기준점의 높이 짝), scale(처음 배율), face(얼굴 기준점의 좌우 자리),
       front_z(앞모습의 윤곽을 쓸 높이의 범위), front_y_z(옆모습의 앞선을 쓸 범위), back_y_z(뒷선을 쓸 범위),
       smoothing(휘는 정도의 부드러움).
    sil: 그림의 윤곽을 재는 함수들. halfw(z) -> 앞모습의 반폭(m), fy(z) -> 옆모습의 앞선 y, by(z) -> 뒷선 y.
    """
    zt = np.array([p[0] for p in T["z"]])
    zh = np.array([p[1] for p in T["z"]])
    o = np.argsort(zt)
    zmap = PchipInterpolator(zt[o], zh[o], extrapolate=True)
    sx, sy = T.get("scale", [1.1, 1.12])
    yc_t, yc_h = T.get("y_center", [-0.06, -0.045])

    def stage1(V):
        W = np.array(V, float).copy()
        W[:, 2] = zmap(W[:, 2])
        W[:, 0] = W[:, 0] * sx
        W[:, 1] = yc_h + (W[:, 1] - yc_t) * sy
        return W

    W = stage1(V)
    # 얇은 판 스플라인의 조건: (조절점, 목표의 좌표). 조절점은 면 위의 점이다. 정하지 않은 축은 1단계의 값을 둔다.
    tri = triangles(F)
    P, Q = [], []
    step = T.get("step", 0.004)
    lo, hi = T.get("front_z", [1.62, 1.89])
    for z in np.arange(lo, hi + 1e-6, step):
        w = sil["halfw"](z)
        pts = cut(slice_segments(W, tri, 2, z), 2, z)
        if w is None or not len(pts):
            continue
        for sg in (-1, 1):
            p = pts[np.argmax(pts[:, 0] * sg)]
            t = p.copy()
            t[0] = sg * w
            P.append(p)
            Q.append(t)
    # 귀 높이의 머리 옆면: 앞모습의 윤곽은 귀의 바깥 끝이다. 위의 머리카락에 맞춰 늘어난 두개골이 귀 높이까지
    # 부풀면 귀와 머리 사이의 틈이 메워진다. 귀를 뺀 면에서 가장 바깥의 점을 사진에서 읽은 옆면의 폭에 둔다.
    hs = T.get("head_side_at_ears")
    if hs:
        hs = np.array(hs)
        no_ear = tri[ear_weight(V, meta)[tri].max(1) < 0.3]
        for z in np.arange(hs[0, 0], hs[-1, 0] + 1e-6, step):
            pts = cut(slice_segments(W, no_ear, 2, z), 2, z)
            if not len(pts):
                continue
            for sg in (-1, 1):
                p = pts[np.argmax(pts[:, 0] * sg)]
                t = p.copy()
                t[0] = sg * float(np.interp(z, hs[:, 0], hs[:, 1]))
                P.append(p)
                Q.append(t)
    mid = slice_segments(W, tri, 0, 0.002)  # 가운데 선. 꼭짓점이 x=0 위에 있으므로 2 mm 비켜서 자른다.
    for key, side in (("front_y_z", -1), ("back_y_z", 1)):
        rng = T.get(key, [1.633, 1.89] if side < 0 else [1.76, 1.89])
        rng = rng if isinstance(rng[0], (list, tuple)) else [rng]  # 범위 하나 또는 범위의 목록
        for z in np.concatenate([np.arange(lo, hi + 1e-6, step) for lo, hi in rng]):
            y = (sil["fy"] if side < 0 else sil["by"])(z)
            near = cut(mid, 2, z)
            if y is None or not len(near):
                continue
            p = near[np.argmin(near[:, 1])] if side < 0 else near[np.argmax(near[:, 1])]
            t = p.copy()
            t[1] = y
            P.append(p)
            Q.append(t)
    # 얼굴의 기준점: 기본 메시에서의 자리(m)를 1단계로 옮긴 꼭짓점 가운데 가장 가까운 것을 고른다.
    for name, (src, dst) in T.get("face", {}).items():
        if name.startswith("comment"):
            continue
        for sg in (-1, 1):
            # 조절점은 기본 메시의 그 자리를 1단계로 옮긴 점이다. 눈알의 가운데처럼 면 위에 있지 않아도 된다.
            p = stage1(np.array([[sg * src[0], src[1], src[2]]]))[0]
            t = p.copy()
            t[0] = sg * dst[0]
            if len(dst) > 1 and dst[1] is not None:
                t[2] = dst[1]
            P.append(p)
            Q.append(t)
    # 목의 끝은 움직이지 않는다. 몸의 목과 이어지는 자리다.
    zc = W[:, 2].min()
    for i in np.nonzero(W[:, 2] < zc + 0.006)[0][::3]:
        P.append(W[i])
        Q.append(W[i])
    P, Q = np.array(P), np.array(Q)
    rbf = RBFInterpolator(P, Q - P, kernel="thin_plate_spline", smoothing=T.get("smoothing", 1e-6), degree=1)
    out = W + rbf(W)

    def warp(pts):
        """기본 메시의 좌표에 있는 다른 점(눈알의 가운데 같은 것)을 같은 방식으로 옮긴다."""
        q = stage1(np.atleast_2d(pts))
        return q + rbf(q)

    if verbose:
        err = np.linalg.norm(P + rbf(P) - Q, axis=1)
        print(f"기본 머리: 조건 {len(P)}개, 조건에서 남은 차이: 평균 {err.mean() * 1000:.1f} mm, 최대 {err.max() * 1000:.1f} mm")
    return out, warp
