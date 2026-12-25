#!/usr/bin/env python3
"""속눈썹을 심는다 (#54). MakeHuman의 속눈썹 띠(얇은 판)를 길잡이로 써서, 눈꺼풀의 가장자리에서 띠의 끝까지 가는 가닥을 한 올씩 만든다.

실행: python3 pipeline/people/lash.py <설정.json> <작업 폴더>      (칠하기 앞에 한다. 색까지 칠한 모형에 다시 하면 가닥과 색을 함께 바꾼다)
결과: hair.npz의 lash.v, lash.t, lash.n(가닥의 뿌리에서 가장 가까운 살의 정점. 눈꺼풀과 함께 움직일 가중치를 여기서 가져온다)

- 한 가닥은 뿌리 두 점, 가운데 두 점, 끝 한 점의 삼각형 셋이다. 투명한 그림을 쓰지 않으므로 멀리서 깜박이지 않는다.
- 가까이에서만 보이는 크기라서 게임은 먼 거리에서 그리지 않는다 (people.gd). 멀리서는 눈꺼풀에 칠한 선이 대신한다.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); sys.path.insert(0, HERE)
import conf  # noqa: E402
import pose  # noqa: E402


def grid(F):
    """네모 면으로 된 띠를 격자로 편다: (긴 쪽, 짧은 쪽)의 정점 번호."""
    at = {}
    for i, q in enumerate(F):
        for k in range(4): at.setdefault(frozenset((q[k], q[(k + 1) % 4])), []).append(i)
    cnt = np.bincount(F.ravel()); nb = {}
    for e in at:
        a, b = tuple(e); nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
    def walk(a, b, stop):
        r = [a, b]
        while not stop(r[-1]):
            x = [c for c in nb[r[-1]] if c != r[-2] and not any(r[-2] in F[i] and c in F[i] for i in range(len(F)) if r[-1] in F[i])]
            if not x: break
            r.append(x[0])
        return r
    rim = {v for e, i in at.items() if len(i) == 1 for v in e}; c0 = np.flatnonzero(cnt == 1)[0]; ends = [v for v in nb[c0]]
    def edge(b):                                             # 테두리를 따라 다음 모서리까지
        r = [c0, b]
        while cnt[r[-1]] != 1: r.append(next(c for c in nb[r[-1]] if c != r[-2] and c in rim and len(at[frozenset((r[-1], c))]) == 1))
        return r
    A, B = sorted((edge(v) for v in ends), key=len); rows = [A]
    for b in B[1:]:
        p = rows[-1]; r = [b]
        for k in range(1, len(p)): q = next(q for q in F if p[k - 1] in q and p[k] in q and r[-1] in q); r.append(next(v for v in q if v not in (p[k - 1], p[k], r[-1])))
        rows.append(r)
    return np.array(rows)


def curve(p, s):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; d /= d[-1]; return np.stack([np.interp(s, d, p[:, k]) for k in range(3)], 1)


def tint(c, work, low):
    """이미 칠한 모형에 속눈썹의 색을 넣는다. 머리카락 그림의 속눈썹 칸을 둘로 나눠서, 왼쪽은 위 속눈썹, 오른쪽은 아래 속눈썹의 색으로 칠한다."""
    from PIL import Image
    sys.path.insert(0, os.path.join(HERE, "turn")); from paint import LASH
    p = os.path.join(work, "tex.npz"); tx = dict(np.load(p)); f = os.path.join(work, "hair.png"); im = np.asarray(Image.open(f).convert("RGBA")).copy(); q = im.shape[0] // 1024; x, y, w, h = (q * v for v in LASH); im[y:y + h, x:x + w // 2] = (*c["upper"].get("color", c["color"]), 255); im[y:y + h, x + w // 2:x + w] = (*c["lower"].get("color", c["color"]), 255); Image.fromarray(im).save(f)
    u = np.where(low, LASH[0] + LASH[2] * .75, LASH[0] + LASH[2] * .25) / 1024; tx["lash.uv"] = np.broadcast_to(np.stack([u, np.full(len(u), (LASH[1] + LASH[3] / 2) / 1024)], 1)[:, None], (len(u), 3, 2)).astype(float); np.savez(p, **tx)


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; c = cfg["lash"]; hp = os.path.join(work, "hair.npz"); hz = dict(np.load(hp)); tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V = np.load(os.path.join(work, "body_t.npz"))["v"].astype(float); b = np.unique(tp.f[tp.group == 0]); body = V.copy(); body[b] = hz["cap_v"][b]
    # 눈꺼풀의 가장자리: 살의 터진 테두리 가운데 눈 둘레의 것
    f = tp.f[tp.group == 0]; e = np.sort(np.concatenate([f[:, [k, (k + 1) % 4]] for k in range(4)]), 1); e, n = np.unique(e, axis=0, return_counts=True); rim = np.unique(e[n == 1])
    P, T, N, W, m = [], [], [], [], 0
    for g in range(3, 7):
        G = grid(tp.f[tp.group == g]); X = body[G]; up = X[..., 2].mean() > np.mean([body[np.unique(tp.f[tp.group == q]), 2].mean() for q in range(3, 7)]); o = c["upper" if up else "lower"]; rng = np.random.default_rng(845 + int(up))      # 왼눈과 오른눈의 가닥을 같게
        eye = V[np.unique(tp.f[tp.group == (1 if X[..., 0].mean() * V[np.unique(tp.f[tp.group == 1]), 0].mean() > 0 else 2)])].mean(0); far = np.linalg.norm(X - eye, axis=2).mean(0); root = X[:, far.argmin()]; tip = X[:, far.argmax()]; mid = X[:, (far.argmin() + far.argmax()) // 2]
        if abs(root[0, 0]) > abs(root[-1, 0]): root, mid, tip = root[::-1], mid[::-1], tip[::-1]             # 눈머리에서 눈꼬리로
        hem = root
        if o.get("rim"):                                     # 띠의 뿌리가 눈꺼풀에서 떨어져 있으면, 가닥의 뿌리를 눈꺼풀의 가장자리로 옮긴다
            sys.path.insert(0, os.path.join(HERE, "turn")); from lids import loop
            r = loop(tp, body, 1 if (X[..., 0].mean() > 0) == (V[np.unique(tp.f[tp.group == 1]), 0].mean() > 0) else 2)[0]; q = body[r]; i0, i1 = np.abs(q[:, 0]).argmin(), np.abs(q[:, 0]).argmax(); j = np.arange(len(r)); arcs = [q[np.r_[i0, [(i0 + d * t) % len(r) for t in range(1, ((i1 - i0) * d) % len(r) + 1)]].astype(int)] for d in (1, -1)]; hem = max(arcs, key=lambda c: c[:, 2].mean() * (1 if up else -1))
        k = o["count"]; s = np.clip((np.arange(k) + .5 + rng.uniform(-.35, .35, k)) / k, 0, 1); s = o["from"] + (o["to"] - o["from"]) * s; lean = o["lean"] * (s - .35) + rng.normal(0, .012, k); grow = o["length"] * np.interp(s, *zip(*o.get("grow", [[0, .55], [.3, .9], [.75, 1.08], [1, .72]]))) * rng.uniform(.8, 1.12, k)
        R0 = curve(root, s); R = curve(hem, s) + [0, -o.get("out", 0) / 1e3, 0]; q = body[rim]; q = q[np.linalg.norm(q - eye, axis=1) < .035]; from_rim = q[np.linalg.norm(R[:, None] - q[None], axis=2).argmin(1)]; d = np.linalg.norm(R - from_rim, axis=1)
        if o.get("clump"): u = np.argsort(np.argsort(s)) // o["clump"][0]; lean = lean + (np.array([(s + lean)[u == v].mean() for v in u]) - s - lean) * o["clump"][1]      # 끝이 몇 올씩 모인다
        M_ = R + (curve(mid, np.clip(s + lean * .4, 0, 1)) - R0) * grow[:, None]; E = R + (curve(tip, np.clip(s + lean, 0, 1)) - R0) * grow[:, None]
        if o.get("front"): ahead = np.interp(s, *zip(*o["front"])); M_[:, 1], E[:, 1] = R[:, 1] + (M_[:, 1] - R[:, 1]) * ahead, R[:, 1] + (E[:, 1] - R[:, 1]) * ahead      # 앞으로 나오는 만큼만 줄인다. 정면의 모양은 그대로이고, 옆에서 흰자를 가로지르지 않는다
        t = curve(hem, np.clip(s + .02, 0, 1)) - curve(hem, np.clip(s - .02, 0, 1)); t /= np.linalg.norm(t, axis=1)[:, None]; w = o["width"] / 2e3
        p = np.stack([R - t * w, R + t * w, M_ - t * w * .7, M_ + t * w * .7, E], 1); i = np.arange(k)[:, None, None] * 5 + m; T.append((np.array([[0, 1, 3], [0, 3, 2], [2, 3, 4]])[None] + i).reshape(-1, 3)); P.append(p.reshape(-1, 3)); m += 5 * k
        if o.get("liner"):                                   # 눈꺼풀의 가장자리를 따라 이어지는 짙은 선. 가닥만 있으면 게임의 해상도에서 점으로 끊긴다
            l = np.array(o["liner"], float); u = np.linspace(l[0, 0], l[-1, 0], 22); A = curve(hem, u); up_ = curve(tip, np.clip(u + o["lean"] * (u - .35), 0, 1)) - curve(root, u); up_ -= np.array([0, 1, 0]) * up_[:, 1:2]; up_ /= np.linalg.norm(up_, axis=1)[:, None]; h_ = np.interp(u, l[:, 0], l[:, 1])[:, None] / 1e3
            r_ = np.linalg.norm(A - eye, axis=1)[:, None]; B = A + up_ * h_; B = eye + (B - eye) / np.linalg.norm(B - eye, axis=1)[:, None] * r_; j = m; n_ = len(u); line = np.stack([A + [0, -1e-4, 0], B + [0, -3.5e-4, 0]], 1).reshape(-1, 3); q_ = np.arange(n_ - 1)[:, None] * 2 + j
        near = np.linalg.norm(R[:, None] - body[b][None], axis=2).argmin(1); N.append(np.repeat(b[near], 5)); W.append(np.full(3 * k, not up))
        if o.get("liner"):
            P.append(line); T.append(np.concatenate([q_ + [0, 1, 3], q_ + [0, 3, 2]])); N.append(np.repeat(b[np.linalg.norm(A[:, None] - body[b][None], axis=2).argmin(1)], 2)); W.append(np.zeros(2 * (n_ - 1), bool)); m += 2 * n_
        if k: print("%s %s: 띠 %s, 가닥 %d, 길이의 중앙 %.1f mm, 뿌리에서 눈꺼풀까지 %.1f mm" % ("왼눈" if X[..., 0].mean() > 0 else "오른눈", "위" if up else "아래", G.shape, k, 1e3 * np.median(np.linalg.norm(E - R, axis=1)), 1e3 * np.median(d)))
    hz["lash.v"], hz["lash.t"], hz["lash.n"] = np.concatenate(P).astype("f4"), np.concatenate(T).astype("i4"), np.concatenate(N).astype("i4"); np.savez(hp, **hz)
    if os.path.exists(os.path.join(work, "tex.npz")): tint(c, work, np.concatenate(W))


if __name__ == "__main__":
    main()
