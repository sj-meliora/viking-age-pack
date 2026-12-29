"""deltoid.py: 삼각근과 그 앞의 가슴 상단이 이어지는 모양을 팔을 내린 원본에 맞춰 다시 빚는다 (glb.py가 armround 다음, fine.refine 앞에서 부른다).

사용자(12-29): "어깨, 전면 삼각근과 가슴 상단이 이어지는 방식이 부자연스러워. 그래서 어깨와 상완이 이상해 보이는 것 같아."
어깨 앞의 살이 높이 1.30 m까지 곧게 비스듬히 내려오다가 처마처럼 꺾여 팔로 들어갔다. 앞 안쪽(-20도) 방향의 반지름이 79 mm에서 4 cm 아래의 52 mm로 줄었다. 그래서 살이 위를 보는
정도가 가로로 곧은 선 하나에서 바뀌고, 낮의 빛에서 어깨에 뚜껑을 얹은 것처럼 보였다. 바깥 윤곽도 뚜껑은 원본보다 3.6 mm 넘치고 그 밑은 3~4 mm 잘록했다. 좌우도 3~4 mm 달랐다.

방법: 위팔을 지나는 세로 축(center)에서 방향(도, 0 = 앞, 90 = 바깥)과 높이마다 살의 반지름을 재고, 설정의 표(table, mm)가 정한 반지름이 되게 살을 옮긴다. 표의 사이는 매끄럽게 잇는다.
좌우가 같은 표를 쓰므로 대칭이 된다. 겨드랑이 안쪽과 가슴은 옮기지 않는다(turn: 그 밖의 방향에서 옅어지는 범위).

설정(deltoid): center [x, y](왼쪽 몸, m), angles [...], heights [...](위에서 아래로, m), table [[높이마다 방향의 수만큼 mm], ...], turn [안쪽 끝, 안쪽에서 다, 바깥에서 다, 바깥 끝](도), fade [위 끝, 위에서 다, 아래에서 다, 아래 끝](m)
"""
import numpy as np
from scipy.interpolate import RectBivariateSpline, RegularGridInterpolator
from scipy import ndimage as nd


def step(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def radius(P, T, c, TH, ZZ):
    """높이 ZZ와 방향 TH(도)마다 축에서 처음 만나는 살의 거리(m)"""
    out = np.full((len(ZZ), len(TH)), np.nan); a = np.radians(TH); R = np.c_[np.sin(a), -np.cos(a)]; T = T[np.linalg.norm(P[T][:, :, :2] - c, axis=2).min(1) < 0.15]
    for i, z in enumerate(ZZ):
        h = P[:, 2] - z; seg = []
        for u, v, w in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):                              # 점 u만 반대쪽에 있는 삼각형
            t = T[(h[T[:, u]] > 0) != (h[T[:, v]] > 0)]; t = t[(h[t[:, u]] > 0) != (h[t[:, w]] > 0)]
            if len(t): cut = lambda m, n: P[m] + (P[n] - P[m]) * (h[m] / (h[m] - h[n]))[:, None]; seg.append(np.c_[cut(t[:, u], t[:, v])[:, :2], cut(t[:, u], t[:, w])[:, :2]])
        if not seg: continue
        g = np.concatenate(seg); A, d = g[:, :2] - c, g[:, 2:] - g[:, :2]
        for j, r in enumerate(R):
            det = -r[0] * d[:, 1] + r[1] * d[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det); t = (-A[:, 0] * d[:, 1] + A[:, 1] * d[:, 0]) / det; s = (r[0] * A[:, 1] - r[1] * A[:, 0]) / det; ok = (s >= 0) & (s <= 1) & (t > 0)
            if ok.any(): out[i, j] = t[ok].min()
    return out


def sculpt(p, D, log=print):
    P = p["pos"].astype(float); out = P.copy(); c = np.array(D["center"]); An, He, Ta = np.array(D["angles"], float), np.array(D["heights"], float), np.array(D["table"], float) / 1000
    TH = np.arange(An[0], An[-1] + 1e-6, 4.0); ZZ = np.arange(He[-1], He[0] + 1e-6, 0.004); want = RectBivariateSpline(He[::-1], An, Ta[::-1], s=0)(ZZ, TH)
    for s, nm in ((1.0, "왼쪽"), (-1.0, "오른쪽")):
        Q = P * [s, 1, 1]; now = radius(Q, p["tri"], c, TH, ZZ); gap = want - now; bad = ~np.isfinite(gap)
        if bad.any(): i = nd.distance_transform_edt(bad, return_distances=False, return_indices=True); gap = gap[tuple(i)]; now = now[tuple(i)]
        q = Q[:, :2] - c; r = np.linalg.norm(q, axis=1); th = np.degrees(np.arctan2(q[:, 0], -q[:, 1])); at = np.c_[np.clip(Q[:, 2], ZZ[0], ZZ[-1]), np.clip(th, TH[0], TH[-1])]
        f = lambda X: RegularGridInterpolator((ZZ, TH), X)(at)
        k = np.interp(th, D["turn"], [0, 1, 1, 0]) * np.interp(-Q[:, 2], -np.array(D["fade"]), [0, 1, 1, 0]); k = step(k) * (r < np.maximum(f(now), f(want)) + D["skin"]) * (r > np.minimum(f(now), f(want)) - D["skin"]) * (Q[:, 0] > 0)
        m = f(gap) * k; out[:, :2] += (q / np.maximum(r, 1e-6)[:, None] * m[:, None]) * [s, 1]
        log("삼각근을 다시 빚음(%s): 점 %d개, 반지름을 바꾼 거리 %.1f~%.1f mm" % (nm, (k > 0.01).sum(), m.min() * 1000, m.max() * 1000))
    p = dict(p); p["pos"] = out.astype(p["pos"].dtype); return p
