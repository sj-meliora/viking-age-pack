"""armfit.py: 원본의 팔을 게임의 팔 자리로 옮겨 놓는다. 앞, 옆, 뒤의 원본에서 팔의 자리가 서로 5~10 mm 달라서 한 자세로는 다 맞지 않는다. 텍스처를 옮길 때에는 자리가 맞아야 하므로 줄마다 팔의 폭을 맞춰 당긴다"""
import numpy as np
from scipy import ndimage as nd
Y = np.array([.2126, .7152, .0722])


def runs(row):
    d = np.diff(np.r_[0, row.astype(int), 0]); return np.stack([np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1], 1)


def fit(A, bodyA, real, z, mm, arms, side=False, reach=22, up=95):
    """반환: 팔을 옮긴 A, bodyA와 옮긴 화소의 지도. arms는 팔의 부위 번호(위팔, 아래팔). 어깨(부위 1)에서는 팔의 맨 위에서 옮긴 거리를 up(mm)에 걸쳐 서서히 0으로 줄인다. 팔만 옮겼더니 어깨에서 그림이 가로로 끊겨서, 엉뚱한 그늘이 위팔의 회색 자국으로 옮겨졌다(12-30)"""
    arm = np.isin(real, arms); lab, n = nd.label(arm); out, body = A.copy(), bodyA.copy(); done = np.zeros(arm.shape, bool); info = []
    e = nd.gaussian_filter1d(np.log2(np.maximum(((A / 255.) ** 2.2) @ Y, 2e-3)), 1.2 * mm, axis=1, order=1)
    mid = np.flatnonzero((bodyA & (real > 0)).any(0)).mean()
    for i in range(1, n + 1):
        m = lab == i
        if m.sum() < 1500 * mm * mm: continue
        # 어깨와 만나는 맨 위의 톱니 같은 줄은 폭이 좁아 엉뚱하게 당겨지므로 빼고 어깨로 친다
        left = np.flatnonzero(m.any(0)).mean() < mid; ys = np.flatnonzero(m.any(1)); wide = m[ys].sum(1); ys = ys[np.argmax(wide >= .97 * np.median(wide[:max(3, int(25 * mm))])):]; g = np.array([(np.flatnonzero(m[y])[0], np.flatnonzero(m[y])[-1]) for y in ys]); got = np.full((len(ys), 2), np.nan)
        for k, y in enumerate(ys):
            w = g[k, 1] - g[k, 0] + 1; c = g[k].mean()
            if side: continue
            for a, b in runs(bodyA[y]):
                if abs(b - a + 1 - w) < .3 * w and abs((a + b) / 2 - c) < reach * mm: got[k] = a, b
                elif b - a + 1 > 1.3 * w and a - reach * mm < c < b + reach * mm:      # 팔이 몸통이나 넓적다리에 붙어 보이는 줄: 바깥 가장자리만 믿는다
                    if left and abs(a - g[k, 0]) < reach * mm: got[k] = a, a + w - 1
                    if not left and abs(b - g[k, 1]) < reach * mm: got[k] = b - w + 1, b
        if side:                    # 몸 앞에 놓인 팔: 두 가장자리에서 명암이 바뀌는 자리를 줄마다 이어서 찾는다
            R = int(reach * mm / 2); sh = np.arange(-R, R + 1)
            for j in range(2):
                x = np.clip(g[:, j, None] + sh, 0, A.shape[1] - 1); s = np.abs(e[ys[:, None], x]); s = s / np.maximum(np.percentile(s, 95, axis=1)[:, None], .02); s = nd.gaussian_filter1d(np.minimum(s, 1.5), 3 * mm, axis=0) - .15 * np.abs(sh) / R
                best = np.zeros_like(s); back = np.zeros(s.shape, int); best[0] = s[0]
                for k in range(1, len(ys)):
                    cand = np.stack([np.roll(best[k - 1], q) - .25 * abs(q) for q in (-1, 0, 1)]); cand[0, -1] = cand[2, 0] = -1e9; back[k] = cand.argmax(0); best[k] = s[k] + cand.max(0)
                p = best[-1].argmax(); 
                for k in range(len(ys) - 1, -1, -1): got[k, j] = g[k, j] + sh[p]; p = np.clip(p - (back[k, p] - 1), 0, len(sh) - 1)
        ok = np.isfinite(got[:, 0]); 
        if ok.sum() < 30 * mm: continue
        d = got - g; d = np.stack([np.interp(ys, ys[ok], nd.median_filter(d[ok, j], int(15 * mm) | 1, mode="nearest")) for j in range(2)], 1)
        far = nd.distance_transform_edt(~ok); fade = np.clip(1 - (far - 5 * mm) / (30 * mm), 0, 1); d = nd.gaussian_filter1d(d, 5 * mm, axis=0, mode="nearest") * fade[:, None]
        for k, y in enumerate(ys):
            a, b = g[k]; x = np.arange(a, b + 1); t = (x - a) / max(b - a, 1); src = x + d[k, 0] * (1 - t) + d[k, 1] * t
            for q in range(3): out[y, x, q] = np.interp(src, np.arange(A.shape[1]), A[y, :, q])
            body[y, x] = bodyA[y, np.clip(np.round(src).astype(int), 0, A.shape[1] - 1)]; done[y, x] = fade[k] > .5
        cols = m[ys[0]:ys[0] + int(12 * mm)].any(0); a0, b0 = np.flatnonzero(cols)[[0, -1]]
        for y in range(max(0, int(ys[0] - up * mm)), ys[0]):
            t = 1 - (ys[0] - y) / (up * mm); w = t * t * (3 - 2 * t); own = (real[y] == 1) | m[y]; run = [r for r in runs(own) if r[1] >= a0 and r[0] <= b0]
            if not run: continue
            a, b = min(r[0] for r in run), max(r[1] for r in run); x = np.flatnonzero(own); x = x[(x >= a) & (x <= b)]; f = np.clip((x - a0) / max(b0 - a0, 1), 0, 1); src = x + w * (d[0, 0] * (1 - f) + d[0, 1] * f)
            for q in range(3): out[y, x, q] = np.interp(src, np.arange(A.shape[1]), A[y, :, q])
            body[y, x] = bodyA[y, np.clip(np.round(src).astype(int), 0, A.shape[1] - 1)]
        info.append((int(ys[0]), int(ys[-1]), int(ok.sum()), (np.abs(d).mean() / mm).round(1), (np.abs(d).max() / mm).round(1)))
    return out, body, done, info
