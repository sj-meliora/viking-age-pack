"""게임의 피요르드(pipeline/terrain/fjord.py)의 벽을 실제 피요르드와 같은 방법으로 잰다.
결과는 dem/model_<이름>.json. 사용: python3 pipeline/terrain/glacial/model_walls.py pipeline/terrain <이름>"""
import importlib.util
import json
import os
import sys

import numpy as np
from scipy import ndimage
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import wall_metrics as W
from dem_load import D
spec = importlib.util.spec_from_file_location("fjord", sys.argv[1] + "/fjord.py")
F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)
G = getattr(F, "heights_far")
rows = {"south": [], "north": []}
profiles = {"south": [], "north": []}
dd = np.arange(0, 3500, W.STEP)
for x in np.arange(-900, 901, 10.0):
    ys = float(F.y_south(np.array(x)))
    # 물가: 남쪽으로 가며 높이가 처음 0을 넘는 곳
    yy = ys + 200 - np.arange(0, 400, 1.0)
    hh = G(np.full_like(yy, x), yy)
    i0 = np.nonzero(hh > 0.0)[0][0]
    y0 = yy[i0]
    h = G(np.full_like(dd, x), y0 - dd)
    m, _ = W.wall(h); m["x"] = float(x); rows["south"].append(m)
    if int(x) % 100 == 0: profiles["south"].append([float(x)] + h[: int(2500 / W.STEP)].round(1).tolist())
    if True:  # 북쪽(집 쪽)도 농장 뒤까지 잰다. (처음에는 농장의 양옆 |x| < 250 m를 빼고 재서, 집 뒤의 골짜기를 놓쳤다.)
        yn = float(F.y_north(np.array(x)))
        yy = yn - 200 + np.arange(0, 400, 1.0)
        hh = G(np.full_like(yy, x), yy)
        i0 = np.nonzero(hh > 0.0)[0][0]
        y0 = yy[i0]
        h = G(np.full_like(dd, x), y0 + dd)
        m, _ = W.wall(h); m["x"] = float(x); rows["north"].append(m)
        if int(x) % 100 == 0: profiles["north"].append([float(x)] + h[: int(2500 / W.STEP)].round(1).tolist())
rep = {k: W.summarize(v) for k, v in rows.items()}
rep["all"] = W.summarize(rows["south"] + rows["north"])
# 벽의 옆 굴곡: 400 m 높이선이 물가에서 떨어진 거리(d400)가 x를 따라 흔들리는 정도. 1 km 이동 평균을 빼고 잰다.
for side in ("south",):
    d400 = []
    for x in np.arange(-900, 901, 10.0):
        ys = float(F.y_south(np.array(x)))
        h = G(np.full_like(dd, x), ys - dd)
        k = np.nonzero(h > 400)[0]
        d400.append(dd[k[0]] if len(k) else np.nan)
    d400 = np.array(d400)
    dt = d400 - ndimage.uniform_filter1d(d400, 101, mode="nearest")
    rep["lateral_d400_std"] = round(float(np.nanstd(dt)), 1)
print(sys.argv[2], json.dumps(rep, ensure_ascii=False))
os.makedirs(D, exist_ok=True)
json.dump({"report": rep, "profiles": profiles}, open(os.path.join(D, f"model_{sys.argv[2]}.json"), "w"))
