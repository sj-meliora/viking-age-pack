"""hairopen.py: 목 옆으로 흘러내린 머리카락의 앞끝을 승모의 등성이 뒤로 물려, 목에서 어깨로 내려오는 비탈을 드러낸다. glb.py가 부른다

원본의 옆모습에서는 머리카락의 앞끝이 귀 뒤에서 시작해 어깨 뒤로 비스듬히 물러난다. 게임의 머리카락은 어깨 위까지 앞으로 나와서 승모를 덮었고, 그래서 어깨가 목에서 끊긴 덩어리로 보였다.
높이마다 옆머리의 앞끝과 뒤끝을 재서, 앞끝이 front의 자리에 오도록 앞뒤로만 눌러 모은다. 뒤끝과 폭은 그대로 둔다(정면에서 본 머리카락의 폭은 원본이 오히려 넓다). 살 속에 든 점은 밖으로 민다.
설정 hair.open: front [[높이, 앞끝의 자리(앞이 +)], ...](m, 몸을 만드는 자리), side [가운데에서 이만큼 안은 두고, 이만큼 밖은 다 옮김](m), fade [이 높이부터 아래로, 다 옮기는 높이까지의 길이](m), least 남길 두께의 몫, gap 살에서 띄울 거리(m)
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree


def edges(P, o):
    """높이마다 옆머리의 앞끝과 뒤끝"""
    h = np.arange(o["front"][0][0], o["fade"][0] + .04, .01); s = np.abs(P[:, 0]) > .05; rows = [P[s & (np.abs(P[:, 2] - z) < .015), 1] for z in h]
    f, b = (np.array([np.percentile(-r, q) if len(r) > 5 else np.nan for r in rows]) for q in (99, 3)); return h, gaussian_filter1d(f, 2), gaussian_filter1d(b, 2)


def pull(P, line, o, body, bn):
    """앞뒤로만 옮긴다. line은 옆머리 전체(큰 면)에서 잰 앞끝과 뒤끝"""
    h, f, b = line; z = P[:, 2]; f, b = np.interp(z, h, f), np.interp(z, h, b); K = np.array(o["front"], float); want = np.minimum(np.interp(z, K[:, 0], K[:, 1]), f); a, c = o["side"]
    x = np.clip((np.abs(P[:, 0]) - a) / (c - a), 0, 1); on = x * x * (3 - 2 * x) * np.clip((o["fade"][0] - z) / o["fade"][1], 0, 1); y = -P[:, 1]; k = np.clip(np.where(f - b > .02, (want - b) / np.maximum(f - b, .02), 1), o["least"], 1)
    Q = P.copy(); Q[:, 1] = -np.where(y > b, b + (y - b) * (1 + (k - 1) * on), y); tree = cKDTree(body); i0 = tree.query(P, k=6)[1]; free = ((P[:, None] - body[i0]) * bn[i0]).sum(-1).mean(1) > 0
    for _ in range(4):
        d, i = tree.query(Q, k=6); g = ((Q[:, None] - body[i]) * bn[i]).sum(-1).mean(1); bad = (g < o["gap"]) & free & (d[:, 0] < .04) & (z > o["front"][0][0]); n = bn[i].mean(1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6); Q[bad] += n[bad] * (o["gap"] - g[bad])[:, None]
    return Q
