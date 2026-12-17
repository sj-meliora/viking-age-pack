"""걷기에서 팔을 앞뒤로 흔드는 모양의 기준값을 여러 사람의 모션 캡처에서 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/arm_reference.py <BVH 폴더> <결과.json> [--download]

--download를 주면 아래 CLIPS의 BVH를 GitHub의 una-dinosauria/cmu-mocap(pipeline/mocap/README.md의 출처와
같다)에서 BVH 폴더로 받는다. 받은 BVH는 저장소에 넣지 않는다. 결과는 pipeline/mocap/arm-swing-reference.json에 둔다.

팔마다 잰다(걷는 방향은 골반의 수평 속도로 정하고, 0.7 m/s보다 느린 프레임은 뺀다).
- front, back: 손목이 어깨관절보다 앞(+), 뒤(-)로 간 거리를 팔 길이(어깨관절~팔꿈치~손목)로 나눈 값. 가장 앞,
  가장 뒤에 있는 5%의 프레임의 중앙값이다.
- ua_f, ua_b: 그때 위팔이 수직에서 앞(+)으로 기운 각도(도)
- eb_f, eb_b: 그때 팔꿈치의 굽힘(도)
- stick_f, stick_b: 그때 팔꿈치와 손목의 자리(앞, 위)를 팔 길이로 나눈 값 (옆에서 본 팔의 그림)
같은 값을 주인공에 대해 재는 것은 motion_eval.py의 wrist_back_share다.
"""
import json
import os
import sys
import urllib.request

import numpy as np
from scipy.ndimage import gaussian_filter1d

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bvh import forward, parse_bvh  # noqa: E402

# CMU 모션 캡처의 색인에서 설명이 "walk"(69_01은 "walk forward")인 클립을 사람마다 하나씩(7, 8, 16, 35번은 둘)
# 골랐다. 27_01, 29_01, 120_20은 0.7 m/s 넘게 걷는 구간이 1.5초보다 짧아서 결과에서 빠진다. 133_21(팔을 등 뒤로
# 모음), 45_01, 46_01(팔꿈치를 60도 넘게 굽힘), 114_13(왼팔꿈치를 91도 굽힘)은 재지만 기준에서 뺀다(ODD).
CLIPS = ["02_01", "05_01", "06_01", "07_01", "07_02", "08_01", "08_02", "10_04", "111_34", "113_25", "114_13",
         "120_20", "12_01", "133_21", "141_19", "143_32", "16_15", "16_16", "26_01", "27_01", "29_01", "32_01",
         "35_01", "35_02", "38_01", "39_01", "43_01", "45_01", "46_01", "49_01", "55_04", "69_01", "81_03"]
ODD = ["133_21", "45_01", "46_01", "114_13"]
URL = "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/master/data/{sub:03d}/{clip}.bvh"
SCALE = 0.056444  # cgspeed 변환의 길이의 단위 -> m
UP = np.array([0, 0, 1.0])


def download(folder):
    os.makedirs(folder, exist_ok=True)
    for c in CLIPS:
        p = os.path.join(folder, c + ".bvh")
        if not os.path.exists(p):
            urllib.request.urlretrieve(URL.format(sub=int(c.split("_")[0]), clip=c), p)


def measure(path):
    b = parse_bvh(path)
    G, P = forward(b)
    fps = 1 / b["dt"]
    ix = {n: i for i, n in enumerate(b["names"])}

    def J(n):
        return P[1:, ix[n]]  # 첫 프레임은 변환한 사람이 넣은 T 자세

    mid = (J("LeftUpLeg") + J("RightUpLeg")) / 2
    vel = np.gradient(gaussian_filter1d(mid, 0.3 * fps, axis=0), axis=0) * fps * SCALE
    vel[:, 2] = 0
    spd = np.linalg.norm(vel, axis=1)
    ok = spd > 0.7
    if ok.sum() < fps * 1.5:
        return None
    fw = vel / np.maximum(spd[:, None], 1e-6)
    res = {"speed": float(np.median(spd[ok]))}
    for sd, pre in (("L", "Left"), ("R", "Right")):
        sh, el, wr = J(pre + "Arm"), J(pre + "ForeArm"), J(pre + "Hand")
        L = np.median(np.linalg.norm(el - sh, axis=1) + np.linalg.norm(wr - el, axis=1))
        ws = ((wr - sh) * fw).sum(1) / L
        du, df = el - sh, wr - el
        ua = np.degrees(np.arctan2((du * fw).sum(1), -(du @ UP)))
        eb = np.degrees(np.arccos(np.clip((du * df).sum(1) / np.linalg.norm(du, axis=1)
                                          / np.linalg.norm(df, axis=1), -1, 1)))
        lo, hi = np.percentile(ws[ok], 5), np.percentile(ws[ok], 95)
        F, B = ok & (ws >= hi), ok & (ws <= lo)

        def stick(M):
            return [[round(float((((x - sh) * fw).sum(1))[M].mean() / L), 4), round(float(((x - sh) @ UP)[M].mean() / L), 4)]
                    for x in (el, wr)]
        res[sd] = dict(front=float(np.median(ws[F])), back=float(np.median(ws[B])),
                       ua_f=float(np.median(ua[F])), ua_b=float(np.median(ua[B])),
                       eb_f=float(np.median(eb[F])), eb_b=float(np.median(eb[B])),
                       stick_f=stick(F), stick_b=stick(B))
        res[sd] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in res[sd].items()}
    res["speed"] = round(res["speed"], 3)
    return res


def summary(rows, sel):
    arms = [r[sd] for r in rows if r["clip"] not in ODD for sd in "LR" if sel(r, r[sd])]
    out = {"arms": len(arms)}
    for k in ("front", "back", "ua_f", "ua_b", "eb_f", "eb_b"):
        a = np.array([d[k] for d in arms])
        out[k] = [round(float(x), 3) for x in np.percentile(a, [10, 25, 50, 75, 90])]
    share = np.array([-d["back"] / (d["front"] - d["back"]) for d in arms])
    out["back_share"] = [round(float(x), 3) for x in np.percentile(share, [10, 25, 50, 75, 90])]
    return out


if __name__ == "__main__":
    folder, out_json = sys.argv[1], sys.argv[2]
    if "--download" in sys.argv:
        download(folder)
    rows = []
    for c in CLIPS:
        r = measure(os.path.join(folder, c + ".bvh"))
        if r is None:
            print(f"{c}: 0.7 m/s 넘게 걷는 구간이 짧아서 뺀다")
            continue
        rows.append({"clip": c, **r})
    tot = lambda d: d["front"] - d["back"]  # noqa: E731
    result = {
        "comment": "arm_reference.py가 잰 값. 길이는 팔 길이(어깨관절~손목)에 대한 비, 각도는 도. summary의 값은 "
                   "10, 25, 50, 75, 90번째 백분위수다. same_swing은 손목을 팔 길이의 0.40~0.65만큼 흔드는 팔이다.",
        "odd": ODD,
        "summary": {"all": summary(rows, lambda r, d: True),
                    "speed_1.0_1.35": summary(rows, lambda r, d: 1.0 <= r["speed"] <= 1.35),
                    "same_swing": summary(rows, lambda r, d: 0.40 < tot(d) < 0.65)},
        "clips": rows,
    }
    json.dump(result, open(out_json, "w"), ensure_ascii=False, indent=1)
    for k, v in result["summary"].items():
        print(k, v["arms"], "front", v["front"][2], "back", v["back"][2], "ua_b", v["ua_b"][2], "back_share", v["back_share"])
