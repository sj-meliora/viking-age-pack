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
    low = np.clip((o["fade"][0] - z) / o["fade"][1], 0, 1)[:, None]; Q0 = Q.copy()                  # 살에서 띄우는 일도 앞끝을 물리는 높이에서만 한다. 높이를 가리지 않았더니 이마의 머리띠와 머리카락 뿌리까지 두피에서 2~8 mm 들려서, 띠 밑에 검은 털과 틈이 보였다(12-31)
    for _ in range(4):
        d, i = tree.query(Q, k=6); g = ((Q[:, None] - body[i]) * bn[i]).sum(-1).mean(1); bad = (g < o["gap"]) & free & (d[:, 0] < .04) & (z > o["front"][0][0]); n = bn[i].mean(1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6); Q[bad] += n[bad] * (o["gap"] - g[bad])[:, None]
    return Q0 + (Q - Q0) * low


def outer(P, s, h, w=.012):
    """높이마다 머리카락의 바깥 끝(가운데에서의 거리)"""
    v = np.array([(s * P[m, 0]).max() if (m := np.abs(P[:, 2] - z) < w).any() else np.nan for z in h]); return gaussian_filter1d(np.interp(h, h[~np.isnan(v)], v[~np.isnan(v)]), 1.5)


def even(P, E):
    """큰 머리카락의 바깥 끝이 왼쪽과 오른쪽에서 다르면 좁은 쪽을 넓힌다. E: z [시작, 끝](m), most 가장 많이 넓히는 배율, side [가운데에서 이만큼 안은 두고, 이만큼 밖은 다 옮김]"""
    h = np.arange(E["z"][0], E["z"][1] + .001, .01); W = {s: outer(P, s, h) for s in (-1, 1)}; Q = P.copy(); most = 0
    for s in (-1, 1):
        k = np.clip(np.maximum(W[s], W[-s]) / W[s], 1, E["most"]) - 1; f = np.minimum(np.clip((h - h[0]) / .03, 0, 1), np.clip((h[-1] - h) / .03, 0, 1)); m = s * P[:, 0] > 0
        x = np.clip((np.abs(P[m, 0]) - E["side"][0]) / (E["side"][1] - E["side"][0]), 0, 1); Q[m, 0] *= 1 + np.interp(P[m, 2], h, k * f, 0, 0) * x * x * (3 - 2 * x); most = max(most, (k * f * W[s]).max())
    print("큰 머리카락의 좁은 쪽을 넓힘: 가장 많이 %.0f mm" % (most * 1000)); return Q


def tuck(strand, hair, alpha, T):
    """옆머리의 바깥에 뜬 잔머리 띠(반투명한 판)를 큰 머리카락 쪽으로 옮겨 틈을 없앤다. 줄마다 텍스처에서 이어진 가장 넓은 머리카락의 안쪽 끝을 찾아, 큰 머리카락의 바깥 끝보다 over(m)만큼 안에 오게 한다. z [다 옮기는 높이, 0이 되는 높이](m)"""
    P, uv = strand["pos"], strand["uv"]; Q = P.copy(); H, W = alpha.shape; most = {}
    for s in (-1, 1):
        m = np.nonzero(s * P[:, 0] > 0)[0]; U = np.round(uv[m, 0], 4); rows = []
        for u in np.unique(U):
            i = m[U == u]; i = i[np.argsort(s * P[i, 0])]
            if len(i) < 3: continue
            x = np.linspace(s * P[i[0], 0], s * P[i[-1], 0], 120); v = np.interp(x, s * P[i, 0], uv[i, 1]); c = int(np.clip(u * W, 1, W - 2)); on = np.array([alpha[int(np.clip(a * H, 0, H - 1)), c - 1:c + 2].max() for a in v]) > T["alpha"]
            g = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])).reshape(-1, 2)
            if len(g): a, b = g[np.argmax(g[:, 1] - g[:, 0])]; rows.append((P[i, 2].mean(), x[a], x[b - 1], u))
        R = np.array(rows); R = R[np.argsort(R[:, 0])]; out = outer(hair, s, R[:, 0]) if len(R) > 3 else R[:, 0] * 0; need = np.clip(R[:, 1] - (out - T["over"]), 0, None); need = gaussian_filter1d(np.maximum(need, 0), 1.2)
        d = np.interp(P[m, 2], R[:, 0], need) * np.clip((T["z"][1] - P[m, 2]) / (T["z"][1] - T["z"][0]), 0, 1); Q[m, 0] -= s * d; most[s] = d.max()
    print("잔머리 띠를 큰 머리카락에 붙임: 왼쪽 %.0f mm, 오른쪽 %.0f mm까지 안으로" % (most[1] * 1000, most[-1] * 1000)); return Q
