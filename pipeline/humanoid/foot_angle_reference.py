"""걷고 뛸 때 발끝이 바깥으로 벌어진 각도의 기준값을 여러 사람의 모션 캡처에서 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/foot_angle_reference.py <BVH 폴더> <결과.json> [--download]

--download를 주면 걷기(arm_reference.py의 CLIPS)와 아래 RUN의 BVH를 GitHub의 una-dinosauria/cmu-mocap에서 받는다.
받은 BVH는 저장소에 넣지 않는다. 결과는 pipeline/mocap/foot-angle-reference.json에 둔다.

- 발의 축: 발목(Foot)에서 발볼(ToeBase)로 가는 선의 수평 방향. 주인공에서는 foot_angle_eval.py의 stance_ankle_axis다.
- 나아가는 방향: 골반의 수평 속도. 걷기는 0.7~2.0 m/s, 뛰기는 2.0 m/s가 넘는 프레임만 쓴다.
- 디딘 프레임: 발목과 발볼이 모두 거의 멈춘(수평 0.25 m/s 미만) 프레임. 발마다 그 프레임들의 중앙값을 쓰고, 디딘 프레임이
  6개보다 적은 발은 뺀다. 바깥이 +.
"""
import glob
import json
import os
import sys
import urllib.request

import numpy as np
from scipy.ndimage import gaussian_filter1d

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arm_reference import CLIPS as WALK, URL, SCALE  # noqa: E402
from bvh import forward, parse_bvh  # noqa: E402

# CMU 모션 캡처의 색인에서 설명이 "run" 또는 "jog"인 클립. 2.0 m/s 넘게 달리는 동안 디딘 프레임이 6개 넘는 발만 남는다.
RUN = ["02_03", "09_01", "09_02", "09_03", "09_06", "16_35", "16_36", "16_45", "35_17", "35_22", "35_25", "38_03",
       "127_03", "127_06", "143_04", "77_10"]


def download(folder, clips):
    os.makedirs(folder, exist_ok=True)
    for c in clips:
        p = os.path.join(folder, c + ".bvh")
        if not os.path.exists(p):
            urllib.request.urlretrieve(URL.format(sub=int(c.split("_")[0]), clip=c), p)


def measure(path, vmin, vmax):
    b = parse_bvh(path)
    G, P = forward(b)
    fps = 1 / b["dt"]
    ix = {n: i for i, n in enumerate(b["names"])}

    def J(n):
        return P[1:, ix[n]] * SCALE  # 첫 프레임은 변환한 사람이 넣은 T 자세

    mid = (J("LeftUpLeg") + J("RightUpLeg")) / 2
    vel = np.gradient(gaussian_filter1d(mid, 0.4 * fps, axis=0), axis=0) * fps
    vel[:, 2] = 0
    spd = np.linalg.norm(vel, axis=1)
    fwd = vel / np.maximum(spd[:, None], 1e-9)
    left = J("LeftUpLeg") - J("RightUpLeg")
    left[:, 2] = 0
    left /= np.linalg.norm(left, axis=1, keepdims=True)
    out = {}
    for sd, S_ in (("L", "Left"), ("R", "Right")):
        a, t = J(S_ + "Foot"), J(S_ + "ToeBase")
        va = np.linalg.norm(np.gradient(a, axis=0)[:, :2], axis=1) * fps
        vt = np.linalg.norm(np.gradient(t, axis=0)[:, :2], axis=1) * fps
        ax = t - a
        ax[:, 2] = 0
        ax /= np.linalg.norm(ax, axis=1, keepdims=True)
        outward = left if sd == "L" else -left
        ang = np.degrees(np.arctan2((ax * outward).sum(1), (ax * fwd).sum(1)))
        ok = (va < 0.25) & (vt < 0.25) & (spd > vmin) & (spd < vmax)
        out[sd] = (round(float(np.median(ang[ok])), 2) if ok.sum() >= 6 else None, int(ok.sum()))
    sp = spd[(spd > vmin) & (spd < vmax)]
    return out, round(float(np.median(sp)), 2) if len(sp) else 0.0


def main():
    folder, outp = sys.argv[1], sys.argv[2]
    if "--download" in sys.argv:
        download(folder, WALK + RUN)
    res = {"comment": "foot_angle_reference.py가 잰 값. 발목에서 발볼로 가는 선이 나아가는 방향에서 바깥으로 벌어진 각도(도)의 "
                      "발마다의 중앙값. pct는 10, 25, 50, 75, 90번째 백분위수다."}
    for kind, clips, vmin, vmax in (("walk", WALK, 0.7, 2.0), ("run", RUN, 2.0, 8.0)):
        rows = []
        for c in clips:
            p = os.path.join(folder, c + ".bvh")
            if not os.path.exists(p):
                continue
            o, v = measure(p, vmin, vmax)
            for sd in "LR":
                if o[sd][0] is not None:
                    rows.append({"clip": c, "side": sd, "deg": o[sd][0], "stance_frames": o[sd][1], "speed": v})
        a = np.array([r["deg"] for r in rows])
        res[kind] = {"feet": len(rows), "people": len({r["clip"].split("_")[0] for r in rows}),
                     "pct": np.percentile(a, [10, 25, 50, 75, 90]).round(1).tolist() if len(a) else None, "rows": rows}
        print(kind, "발", len(rows), "사람", res[kind]["people"], "백분위수(10, 25, 50, 75, 90)", res[kind]["pct"])
    json.dump(res, open(outp, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
