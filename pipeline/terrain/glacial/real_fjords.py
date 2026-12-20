"""실제 피요르드 네 곳의 벽을 잰다: 물의 뼈대에서 물가에 수직인 단면을 뽑아 wall_metrics로 지표를 낸다.
결과는 dem/real.json. 사용: python3 pipeline/terrain/glacial/real_fjords.py (먼저 fetch_dem.py)"""
import json
import os
import sys

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from dem_load import D, mosaic, SITES
import wall_metrics as W

allrows, report, profiles = {}, {}, {}
for name in SITES:
    h, res = mosaic(name)
    water = h <= 1.0
    lab, n = ndimage.label(water)
    big = lab == (1 + np.argmax(ndimage.sum(water, lab, range(1, n + 1))))
    sk = skeletonize(big)
    ys, xs = np.nonzero(sk)
    pts = np.column_stack([xs, ys]).astype(float)
    rows, d400s = [], []
    rng = np.random.default_rng(0)
    pick = pts[(pts[:, 0] > 330) & (pts[:, 0] < 950) & (pts[:, 1] > 330) & (pts[:, 1] < 950)]
    pick = pick[rng.permutation(len(pick))[:220]]
    prof_keep = []
    for px, py in pick:
        nb = pts[np.hypot(pts[:, 0] - px, pts[:, 1] - py) < 40]
        if len(nb) < 20:
            continue
        c = nb - nb.mean(0)
        _, _, vt = np.linalg.svd(c, full_matrices=False)
        t = vt[0]
        nrm = np.array([-t[1], t[0]])
        for sgn in (1, -1):
            r = np.arange(0, 4200 / res, W.STEP / res)
            qx, qy = px + sgn * nrm[0] * r, py + sgn * nrm[1] * r
            if qx.min() < 0 or qy.min() < 0 or qx.max() > h.shape[1] - 1 or qy.max() > h.shape[0] - 1:
                continue
            hp = ndimage.map_coordinates(h, [qy, qx], order=1)
            land = np.nonzero(hp > 1.0)[0]
            if not len(land):
                continue
            i0 = land[0]
            if i0 * W.STEP > 1500:  # 축이 넓은 만에 있으면 건너뛴다
                continue
            prof = hp[i0:i0 + int(3500 / W.STEP)]
            if len(prof) < int(3500 / W.STEP):
                continue
            m, _ = W.wall(prof)
            m["half_width"] = i0 * W.STEP
            rows.append(m)
            prof_keep.append(prof[: int(2500 / W.STEP)].tolist())
    allrows[name] = rows
    report[name] = W.summarize(rows)
    report[name]["half_width"] = [round(float(np.percentile([r["half_width"] for r in rows], q))) for q in (25, 50, 75)]
    profiles[name] = prof_keep[:40]
    print(name, json.dumps(report[name], ensure_ascii=False))
pool = sum(allrows.values(), [])
report["all"] = W.summarize(pool)
print("all", json.dumps(report["all"]))
json.dump({"report": report, "profiles": profiles}, open(os.path.join(D, "real.json"), "w"))
