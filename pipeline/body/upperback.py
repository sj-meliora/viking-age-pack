"""upperback.py: 어깨뼈 높이의 윗등이 뒤로 모나게 튀어나온 것을, 목덜미에서 등으로 이어지는 완만한 선으로 들인다. glb.py가 부른다

등을 원본의 옆모습만큼 뒤로 민 자리(shape.fit.skin_back)가 1.33 m에서 끝나고 그 위 6 cm 안에서 0으로 줄어서, 1.36 m에 2 cm마다 1.4 cm씩 꺾이는 턱이 생겼다.
그 위에 어깨뼈의 능선(fine.reliefs.scap_spine)이 2~3 mm 더 얹혀 모서리가 섰다. 긴 머리카락에 가려 있다가 옆머리를 뒤로 물리자 드러났다(사용자, 12-30).
설정 upper_back: in [[높이, 들이는 거리], ...](m), across [[가운데에서의 거리, 몫], ...], front 이보다 앞의 점은 두는 자리(y, m)
"""
import numpy as np
from scipy.interpolate import PchipInterpolator


def soften(limb, U):
    """뒤쪽 반만 앞으로 옮긴다. 몸의 가운데 두께에서 0이고 뒤 끝에서 다 옮긴다"""
    P = limb["pos"]; key, one, back = np.unique(np.round(P * 1e4).astype(int), axis=0, return_index=True, return_inverse=True); back = back.ravel(); z, x = P[:, 2], np.abs(P[:, 0])
    f = lambda k, v: PchipInterpolator(*np.array(sorted(U[k]), float).T, extrapolate=False)(np.clip(v, min(a[0] for a in U[k]), max(a[0] for a in U[k])))
    r = f("in", z) * f("across", x); G = np.arange(1.1, 1.5, .01); near = [(np.abs(z - h) < .015) & (x < .13) for h in G]; rear = np.array([P[m, 1].max() if m.any() else 0 for m in near])      # 높이마다 등의 뒤 끝
    t = np.clip((P[:, 1] - U["front"]) / np.maximum(np.interp(z, G, rear) - U["front"], .02), 0, 1); d = r * t * t * (3 - 2 * t); Q = P.copy(); Q[:, 1] -= d
    T = back[limb["tri"]]; V = Q[one]; n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); N = np.zeros_like(V); [np.add.at(N, T[:, k], n) for k in range(3)]; N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    out = dict(limb); out["pos"] = Q; out["nrm"] = np.where(d[:, None] > 1e-5, N[back], limb["nrm"]).astype(limb["nrm"].dtype); print("윗등을 들임: 가장 많이 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (d.max() * 1000, (d > .001).sum())); return out
