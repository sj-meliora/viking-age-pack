"""뛰는 자세와 팔 흔들기, 골반의 기준값을 여러 사람의 모션 캡처에서 잰다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/run_reference.py <BVH 폴더> <결과.json> [--download] [--hero <motion-eval.json>]

걷기는 22명의 기록(arm_reference.py)으로 맞췄지만 뛰기는 책의 넓은 범위와 한 사람(35번)의 기록만 있었다. 여기서는 뛰는 기록마다
한 주기씩 잘라, 주인공을 재는 함수(gait_metrics.metrics)로 그대로 잰다. 그래서 두 값의 뜻이 같다.

- 기록: CMU의 색인에서 설명이 "run"이나 "jog"인 것 (foot_angle_reference.py의 RUN과 아래 MORE). 받은 BVH는 저장소에 넣지 않는다.
- 한 주기: 두 넓적다리의 각도의 차이가 같은 때(가장 크거나 작거나 0을 지날 때)로 돌아올 때까지 (0.45~1.0초).
- 쓰는 주기: 2.2 m/s보다 빠르고, 나아가는 방향이 20도 안에서만 바뀌는 것. 나아간 몫은 빼서 제자리에서 뛰는 주인공과 같게 한다.
- 기록의 값은 주기들의 중앙값, 사람의 값은 그 사람의 기록들의 중앙값이다. 한 사람이 결과를 좌우하지 않게 사람마다 한 번만 센다.
"""
import json
import os
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gait_metrics  # noqa: E402
from arm_reference import SCALE  # noqa: E402
from bvh import forward, parse_bvh  # noqa: E402
from foot_angle_reference import RUN, download  # noqa: E402

MORE = ["141_01", "16_08"]
KEYS = ["elbow_min", "elbow_max", "elbow_mean", "arm_abduction_mean", "shoulder_sag_range", "wrist_front_rel", "wrist_back_rel",
        "wrist_swing_rel", "wrist_back_share", "arm_leg_corr", "pelvis_list_range", "pelvis_rot_range", "pelvis_bob_cm",
        "pelvis_sway_cm", "shoulder_sway_cm", "sway_ratio", "step_width_cm", "trunk_lean_mean", "trunk_lean_range",
        "knee_max", "knee_contact", "hip_sag_range"]
BJ = {"pelvis": "Hips", "c7": "Neck", "skull": "Head", "mid": "Spine1"}
for sd, S_ in (("L", "Left"), ("R", "Right")):
    BJ.update({"hip" + sd: S_ + "UpLeg", "knee" + sd: S_ + "Leg", "ankle" + sd: S_ + "Foot", "ball" + sd: S_ + "ToeBase",
               "sh" + sd: S_ + "Arm", "el" + sd: S_ + "ForeArm", "wr" + sd: S_ + "Hand"})


def cycles(path):
    b = parse_bvh(path)
    P = forward(b)[1]
    fps = 1 / b["dt"]
    ix = {n: i for i, n in enumerate(b["names"])}
    J = {k: P[1:, ix[n]] * SCALE for k, n in BJ.items()}  # 첫 프레임은 변환한 사람이 넣은 T 자세
    mid = (J["hipL"] + J["hipR"]) / 2
    vel = np.gradient(gaussian_filter1d(mid, 0.1 * fps, axis=0, mode="nearest"), axis=0) * fps
    vel[:, 2] = 0
    fw = vel / np.maximum(np.linalg.norm(vel, axis=1)[:, None], 1e-6)

    def thigh(sd):
        th = J["knee" + sd] - J["hip" + sd]
        return np.degrees(np.arctan2((th * fw).sum(1), -th[:, 2]))

    # 두 넓적다리의 각도의 차이로 주기를 찾는다. 기록이 1.1~1.4초로 짧아서, 네 가지 때(가장 클 때, 가장 작을 때, 0을 지날 때 둘)
    # 가운데 어느 것이든 두 번 나오면 한 주기로 쓴다
    d = gaussian_filter1d(thigh("L") - thigh("R"), 0.025 * fps)
    up = np.flatnonzero((d[:-1] < 0) & (d[1:] >= 0))
    dn = np.flatnonzero((d[:-1] >= 0) & (d[1:] < 0))
    mark = [up, dn, find_peaks(d, prominence=30)[0], find_peaks(-d, prominence=30)[0]]
    out = []
    for ev in mark:
        for p, q in zip(ev[:-1], ev[1:]):
            T = (q - p) / fps
            go = (mid[q] - mid[p]) * [1, 1, 0]
            v = float(np.linalg.norm(go) / T)
            u = go / max(np.linalg.norm(go), 1e-6)
            turn = np.degrees(np.arccos(np.clip(fw[p:q] @ u, -1, 1))).max()
            if not 0.45 <= T <= 1.0 or v < 2.2 or turn > 20 or np.ptp(d[p:q]) < 60:
                continue
            fr = np.round(np.linspace(p, q, max(int(round(T * gait_metrics.FPS)), 8), endpoint=False)).astype(int)
            drift = ((fr - p) / (q - p))[:, None] * (mid[q] - mid[p])  # 제자리에서 뛰는 주인공과 같게, 나아간 몫을 뺀다
            C = {k: x[fr] - drift for k, x in J.items()}
            z0 = min(C["ankleL"][:, 2].min(), C["ankleR"][:, 2].min())
            m = gait_metrics.metrics({k: x - np.array([0, 0, z0]) for k, x in C.items()}, "cycle", wrap=False)
            out.append({**{k: m[k] for k in KEYS if m.get(k) is not None}, "speed": v, "steps_per_min": 120 / T})
    return out


def med(rows):
    return {k: float(np.median([r[k] for r in rows if k in r])) for k in rows[0]}


def main():
    folder, outp = sys.argv[1], sys.argv[2]
    clips = RUN + MORE
    if "--download" in sys.argv:
        download(folder, clips)
    per = {}
    for c in clips:
        p = os.path.join(folder, c + ".bvh")
        rows = cycles(p) if os.path.exists(p) else []
        if rows:
            per.setdefault(c.split("_")[0], []).append({"clip": c, "cycles": len(rows), **med(rows)})
        else:
            print(c, "쓸 수 있는 주기가 없다")
    people = {s: {**med([{k: v for k, v in r.items() if k != "clip"} for r in rs]), "clips": [r["clip"] for r in rs]}
              for s, rs in per.items()}
    keys = KEYS + ["speed", "steps_per_min"]
    pct = {k: [round(float(x), 2) for x in np.percentile([p[k] for p in people.values() if k in p], [10, 25, 50, 75, 90])] for k in keys}
    res = {"comment": "run_reference.py가 잰 값. pct는 사람들의 10, 25, 50, 75, 90번째 백분위수다. 지표의 뜻은 motion_eval.py에 있다.",
           "people": len(people), "pct": pct,
           "rows": {s: {k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()} for s, p in people.items()}}
    json.dump(res, open(outp, "w"), ensure_ascii=False, indent=1)
    hero = json.load(open(sys.argv[sys.argv.index("--hero") + 1]))["run"]["model"] if "--hero" in sys.argv else {}
    print("사람", len(people), {s: [p["clips"], round(p["speed"], 2)] for s, p in people.items()})
    for k in keys:
        h = hero.get(k)
        lo, hi = pct[k][0], pct[k][4]
        print(f"{k:20s} {pct[k]}  주인공 {h}{'' if h is None or lo <= h <= hi else '  <- 10~90% 밖'}")


if __name__ == "__main__":
    main()
