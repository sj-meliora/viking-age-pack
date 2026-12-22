"""비친 폭포처럼 밝은 띠의 가장자리를 행마다 프레임마다 소수 화소로 찾아, 가장자리가 좌우로 오가는 몫을 잰다 (#27 셋째 판).
가장자리의 위치에서 1차 추세를 빼고 1.5 Hz보다 빠른 몫의 RMS(화소)와, 전체 오감의 RMS를 낸다.
쓰는 법: edge.py <폴더> <행0> <행1> <x0> <x1>"""
import sys, json, numpy as np
from PIL import Image
d = sys.argv[1]; r0, r1, x0, x1 = map(int, sys.argv[2:6])
N = 30
mk = np.asarray(Image.open(f"{d}/m000.png").convert("RGB"))[r0:r1, x0:x1]
wat = (mk[..., 0] < 40) & (mk[..., 1] > 215) & (mk[..., 2] > 215)
fr = np.stack([np.asarray(Image.open(f"{d}/{i:03d}.png").convert("L"), dtype=np.float32)[r0:r1, x0:x1] for i in range(N)])
f = np.fft.rfftfreq(N, 1 / 30.0)
hp, tot, n = [], [], 0
for y in range(0, r1 - r0, 2):
    prof = fr[:, y, :]
    prof = np.apply_along_axis(lambda p: np.convolve(p, np.ones(3) / 3, "same"), 1, prof)
    g = np.diff(prof, axis=1)
    mean_g = g.mean(axis=0)
    mg = mean_g.copy()
    okw = np.array([wat[y, max(k - 14, 0):k + 15].all() for k in range(len(mg))])
    mg[~okw] = 0.0
    for sign in (1, -1):
        k0 = int(np.argmax(sign * mg))
        if sign * mg[k0] < 2.0: continue
        pos = []
        lo, hi = max(k0 - 10, 1), min(k0 + 11, g.shape[1] - 1)
        for t in range(N):
            w = np.maximum(sign * g[t, lo:hi], 0.0) ** 2
            pos.append(lo + float((w * np.arange(hi - lo)).sum() / (w.sum() + 1e-6)))
        pos = np.array(pos)
        tt = np.arange(N); r = pos - np.polyval(np.polyfit(tt, pos, 1), tt)
        F = np.fft.rfft(r * np.hanning(N)); P = np.abs(F) ** 2 / (np.hanning(N) ** 2).sum()
        hp.append(np.sqrt(2 * P[f >= 1.5].sum() / N)); tot.append(r.std()); n += 1
hp = np.array(hp); tot = np.array(tot)
print(json.dumps({"edges": n, "tremble_px": round(float(np.median(hp)), 3), "tremble_p90": round(float(np.percentile(hp, 90)), 3),
                  "wander_px": round(float(np.median(tot)), 3)}))
