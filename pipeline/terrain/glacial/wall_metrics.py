"""피요르드 벽의 단면 지표. d는 물가에서 뭍으로 잰 거리(m), h는 높이(m), 간격은 고르다."""
import numpy as np
from scipy import ndimage

STEP = 5.0  # m


def slope_deg(h, base=40.0):
    k = int(round(base / 2 / STEP))
    hp = np.concatenate([np.full(k, h[0]), h, np.full(k, h[-1])])
    g = (hp[2 * k:] - hp[:-2 * k]) / (2 * k * STEP)
    return np.degrees(np.arctan(np.abs(g)))


def wall(h):
    """h: 물가(d=0)부터 STEP 간격의 높이. 벽 윗선(어깨)을 찾고 지표를 낸다."""
    n = len(h)
    d = np.arange(n) * STEP
    s = slope_deg(h)
    hm = np.max(h[: int(2000 / STEP)])
    w = int(300 / STEP)
    mean_ahead = np.array([s[i:i + w].mean() if i + w <= n else np.nan for i in range(n)])
    brink = None
    for i in range(n - w):
        if h[i] > 0.35 * hm and h[i] > 250 and mean_ahead[i] < 20.0 and s[i] < 25.0:
            brink = i
            break
    out = {"hmax2km": float(hm)}
    if brink is None:
        out["brink"] = False
        return out, s
    hb, db = float(h[brink]), float(d[brink])
    face = (h > 0.05 * hb) & (d <= db)
    lo = face & (h >= 0.1 * hb) & (h <= 0.4 * hb)
    hi = face & (h >= 0.6 * hb) & (h <= 0.9 * hb)
    beyond = slice(brink, min(n, brink + int(1000 / STEP)))
    out.update(brink=True, hb=hb, db=db, face_mean=float(np.degrees(np.arctan(hb / max(db, 1.0)))),
               face_lo=float(np.median(s[lo])) if lo.any() else np.nan,
               face_hi=float(np.median(s[hi])) if hi.any() else np.nan,
               face_max=float(np.percentile(s[face], 90)) if face.any() else np.nan,
               plateau_slope=float(np.mean(s[beyond])),
               plateau_relief=float(np.ptp(h[beyond])),
               plateau_rise=float(h[beyond][-1] - hb))
    return out, s


def summarize(rows):
    keys = ["hmax2km", "hb", "db", "face_mean", "face_lo", "face_hi", "face_max", "plateau_slope", "plateau_relief", "plateau_rise"]
    br = [r for r in rows if r.get("brink")]
    res = {"n": len(rows), "brink_frac": len(br) / max(1, len(rows))}
    for k in keys:
        v = np.array([r[k] for r in (br if k != "hmax2km" else rows) if k in r and np.isfinite(r[k])])
        if len(v):
            res[k] = [round(float(np.percentile(v, q)), 1) for q in (25, 50, 75)]
    return res
