"""벽면의 옆 굴곡: 400 m 높이선이 물에서 떨어진 거리가 높이선을 따라 흔들리는 정도 (1 km 이동 평균을 뺀 값).
툭 튀어나온 등성이와 깊은 골이 많으면 크고, 빙하가 깎아 곧은 벽이면 작다."""
import numpy as np
from scipy import ndimage
from skimage import measure


def lateral(h, res, level=400.0, max_d=2000.0):
    water = h <= 0.5
    lab, n = ndimage.label(water)
    big = lab == (1 + np.argmax(ndimage.sum(water, lab, range(1, n + 1))))
    dist = ndimage.distance_transform_edt(~big) * res
    devs = []
    for c in measure.find_contours(h, level):
        dc = ndimage.map_coordinates(dist, c.T, order=1)
        ok = dc < max_d
        # 높이선을 물에 가까운 조각으로 나눈다
        idx = np.nonzero(ok)[0]
        if len(idx) < 10:
            continue
        splits = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
        for sp in splits:
            seg = c[sp]
            if len(seg) < 20:
                continue
            arc = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(seg, axis=0).T))]) * res
            if arc[-1] < 2500:
                continue
            s = np.arange(0, arc[-1], 10.0)
            dd = np.interp(s, arc, dc[sp])
            k = 101
            trend = ndimage.uniform_filter1d(dd, k, mode="nearest")
            devs.append((dd - trend)[k // 2: -k // 2])
    if not devs:
        return None
    v = np.concatenate(devs)
    mad = 1.4826 * np.median(np.abs(v - np.median(v)))
    return {"robust_std": round(float(mad), 1), "p90_abs": round(float(np.percentile(np.abs(v), 90)), 1), "km": round(len(v) * 0.01, 1)}
