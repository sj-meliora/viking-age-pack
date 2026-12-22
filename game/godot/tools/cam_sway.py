#!/usr/bin/env python3
"""똑바로 걷고 뛸 때 카메라와 몸이 옆과 앞뒤로 얼마나 고르지 않게 움직이는지 잰다 (#27 넷째 판).
쓰는 법: godot --headless --path . -- --test=camera --out=camera.json 다음에 cam_sway.py camera.json

처음 2초를 빼고, 옆(x)은 1차 추세를, 앞뒤(z)는 고르게 나아가는 몫을 뺀 나머지를 본다.
- 폭: 그 나머지의 가장 큰 값과 작은 값의 차이(cm)
- 걸음: 이웃한 두 프레임 사이의 가장 큰 옆 이동(cm)
- 꺾임: 이웃한 두 이동의 차이의 RMS(cm). 고르게 오가면 작고, 톱니처럼 꺾이면 크다."""
import json
import sys

import numpy as np


def measure(rows, fps):
    a = np.asarray(rows)[int(fps * 2):] * 100.0
    t = np.arange(len(a))
    out = {}
    for name, k in (("camera", 0), ("root", 3), ("hips", 6)):
        r = {}
        for ax, i in (("side", 0), ("along", 2)):
            v = a[:, k + i]
            d = v - np.polyval(np.polyfit(t, v, 1), t)
            s = np.diff(d)
            r[ax] = {"p2p_cm": round(float(np.ptp(d)), 2), "step_max_cm": round(float(np.abs(s).max()), 2),
                     "kink_rms_cm": round(float(np.sqrt((np.diff(s) ** 2).mean())), 3)}
        out[name] = r
    return out


if __name__ == "__main__":
    data = json.load(open(sys.argv[1]))
    res = {k: measure(v, int(k.split("-")[1])) for k, v in data.items() if "-" in k}
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
    else:
        print("%-9s %-7s %22s %22s" % ("", "", "side p2p/step/kink", "along p2p/step/kink"))
        for k, v in res.items():
            for n, r in v.items():
                print("%-9s %-7s %22s %22s" % (k, n, *(" / ".join(str(x) for x in r[ax].values()) for ax in ("side", "along"))))
