"""toes.py: 바탕 메시의 길고 벌어진 발가락을 원본 그림처럼 짧고 가지런하게 모은다. glb.py가 메시를 쓰기 전에 부른다.

바탕 메시(MakeHuman)의 발가락은 부채처럼 벌어져 있고, 둘째와 셋째가 엄지보다 1 cm 앞으로 나와서, 위에서 보면 손가락처럼 보였다(사용자 12-30: "발가락이 이상해").
발가락마다 뿌리를 잡고, 정한 방향으로 돌리고, 정한 자리까지 길이를 줄이고, 이웃과 닿을 만큼 너비를 키운다. 발등은 뿌리가 옮겨 간 만큼 뒤꿈치 쪽으로 풀어 가며 따라간다.
발바닥 면 안에서만 옮기고, 높이는 그대로 둔다. 왼발의 값을 오른발에 뒤집어 쓴다.

설정(toes): width 발가락마다의 너비(m, 엄지부터), tip 엄지의 끝에 견준 끝의 자리(m, 앞이 +), lean 발의 축에서 안쪽(엄지 쪽)으로 기우는 각(도), root 뿌리의 줄이 엄지에서 뒤로 물러나는 양(m),
gap 이웃한 발가락 사이(m, 음수면 겹침), forward 발가락 전체를 앞으로 옮기는 거리(m), fade 발등으로 풀어 주는 거리(m), smooth 발가락 사이를 고르는 횟수,
profile [뿌리에서 끝까지의 몫, 너비의 몫] 목록, from 너비를 맞추기 시작하는 곳과 다 맞추는 곳(뿌리에서 끝까지의 몫)
"""
import numpy as np
from scipy.sparse import csr_matrix


def step(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def frame(V, T, side):
    """발의 틀: 원점은 발가락 뿌리의 가운데, 축은 앞, 바깥, 위. 발바닥의 기울기는 발가락 다섯 개의 가운데로 잰다"""
    c = np.array([np.average(V, axis=0, weights=T[:, k]) for k in range(5)]); out = c[4] - c[0]; out[1] = 0; out /= np.linalg.norm(out)      # 바깥(새끼발가락 쪽), 발의 좌우 기울기를 따른다
    fw = np.array([0., -1., 0.]); up = np.cross(out, fw) * (1 if side == "R" else -1); up /= np.linalg.norm(up); up *= np.sign(up[2]); return fw, out, up


def shape(V, weight, F, D, say=True):
    """V: 점(m, z가 위, 앞이 -y), weight(k, side): 발가락 k(1~5)의 가중치, F: 삼각형"""
    X = V.astype(float).copy()
    for s in ("L", "R"):
        T = np.stack([weight(k, s) for k in range(1, 6)], 1); tot = T.sum(1); near = np.nonzero(tot > 0)[0]
        fw, out, up = frame(V, T, s); M = np.stack([fw, out, up], 1); O = np.average(V, axis=0, weights=T[:, 0]); Q = (V - O) @ M          # 앞, 바깥, 위
        Y = Q.copy(); base, tip, d, wid = [], [], [], []
        for k in range(5):
            t = T[:, k]; own = t > .6; q = Q[own]; r = (t > .15) & (t < .75); b = Q[r].mean(0) if r.sum() > 3 else q[q[:, 0] < np.percentile(q[:, 0], 15)].mean(0); e = q[np.argsort(-q[:, 0])[:10]].mean(0)
            v = e[:2] - b[:2]; v /= np.linalg.norm(v); far = q[(q[:, :2] - b[:2]) @ v > .45 * np.ptp((q[:, :2] - b[:2]) @ v)]; n = np.array([-v[1], v[0]]); base.append(b); tip.append(((q[:, :2] - b[:2]) @ v).max()); d.append(v); wid.append(np.ptp((far[:, :2] - b[:2]) @ n))
        base, tip, wid = np.array(base), np.array(tip), np.array(wid); W = np.array(D["width"]); lean = np.radians(D["lean"]); g = D["gap"]
        big = base[0, 0] + tip[0] * d[0][0] + D["forward"]                                    # 엄지의 끝이 놓일 자리(앞)
        side = np.concatenate([[0], np.cumsum((W[:-1] + W[1:]) / 2 + g)]); mid = side + (base[0, 1] - D.get("in", 0.0))          # 뿌리의 줄에서 발가락마다의 가운데(바깥)
        new = np.stack([base[0, 0] + D["forward"] - np.array(D["root"]), mid + np.array(D.get("splay", [0] * 5))], 1); move = new - base[:, :2]
        # 발등: 뿌리가 옮겨 간 양을 바깥 자리로 이어서, 뒤꿈치 쪽으로 풀어 준다
        o = np.argsort(base[:, 1]); f = np.stack([np.interp(Q[:, 1], base[o, 1], move[o, j]) for j in (0, 1)], 1); root = np.interp(Q[:, 1], base[o, 1], base[o, 0]); foot = weight(0, s)
        k0 = step(1 - (root - Q[:, 0]) / D["fade"]); Z = Q[:, :2] + f * k0[:, None]; A = Z * np.clip(1 - tot, 0, 1)[:, None]
        for k in range(5):
            v = d[k]; n = np.array([-v[1], v[0]]); a = (Q[:, :2] - base[k, :2]) @ v; c = (Q[:, :2] - base[k, :2]) @ n; w1 = np.array([np.cos(lean[k]), -np.sin(lean[k])]); n1 = np.array([-w1[1], w1[0]])
            L = (big + D["tip"][k] - new[k, 0]) / np.cos(lean[k]); u = a / tip[k]; own = T[:, k] > .4; at = np.linspace(.05, .86, 10); lo, hi = (np.array([np.percentile(c[own & (np.abs(u - x) < .1)], q) for x in at]) for q in (1, 99))      # 발가락을 따라가며 잰 양옆의 가장자리
            c0, w0 = np.interp(u, at, (lo + hi) / 2), np.interp(u, at, hi - lo); h = step((u - D["from"][0]) / (D["from"][1] - D["from"][0])); full = np.interp(u, *np.array(D["profile"]).T)      # 구부러진 가운데 선을 펴고, 너비를 정한 옆모양에 맞춘다
            c = c * (1 - h) + (c - c0) * W[k] * full / w0 * h; a = np.where(a > 0, a * L / tip[k], a); A += T[:, k:k + 1] * (new[k] + a[:, None] * w1 + c[:, None] * n1)
            if say: print("발가락 %s%d: 길이 %.1f → %.1f mm, 너비 %.1f → %.1f mm, 뿌리를 앞으로 %.1f, 바깥으로 %.1f mm" % (s, k + 1, tip[k] * 1e3, L * 1e3, wid[k] * 1e3, W[k] * 1e3, *(move[k] * 1e3)))
        on = ((foot + tot) > 0) & (V[:, 0] * (1 if s == "L" else -1) > 0); m = np.clip(foot + tot, 0, 1)[:, None]; Y[:, :2] = Q[:, :2] + (A - Q[:, :2]) * m * on[:, None]; X = np.where(on[:, None], O + Y @ M.T, X)
        if D.get("smooth"):                                                                   # 발가락 사이의 골에서 접힌 메시를 고르게 편다
            e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); N = len(X); G = csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (N, N)); deg = np.maximum(np.asarray(G.sum(1)).ravel(), 1)[:, None]
            srt = np.sort(T, 1)[:, ::-1]; web = np.clip(1 - np.abs(tot - .5) * 2, 0, 1) + (srt[:, 1] > .05); web = np.clip(web, 0, 1)[:, None]
            for _ in range(D["smooth"]): X += .5 * web * (G @ X / deg - X)
    return X


def names(k, s): return tuple("toe%d-%d.%s" % (k, j, s) for j in (1, 2, 3)) if k else ("foot." + s,)


def template_weight(tp):
    """바탕 메시의 가중치에서 발가락과 발의 몫을 꺼내는 함수"""
    return lambda k, s: np.clip(tp.weight(("toe%d-" % k,) if k else ("foot",), s), 0, 1)
