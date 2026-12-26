#!/usr/bin/env python3
"""뒷머리를 높이마다 앞뒤로 옮겨 옆에서 본 뒤쪽 윤곽을 영상에 맞춘다.

실행: python3 pipeline/people/turn/tuck.py <설정.json> <모형 폴더>      (lock.py 다음, 한 번)

옆에서 보면 뒷머리가 영상보다 1~5 mm 뒤로 나와서 머리가 앞뒤로 길어 보였다. 두피와 흘러내린 머리를 같은 거리만큼 옮기므로 서로 뚫지 않는다.
설정: turn.tuck = by [[높이, 앞뒤로 옮길 거리]..] (mm. 음수가 앞), from [y0, y1] 이 깊이(mm)에서 0, 뒤로 갈수록 1
"""
import os
import sys

import numpy as np

import common      # noqa: F401  (둘레의 폴더를 찾는 길을 연다)
import conf


def main():
    c = conf.load(sys.argv[1]); o = c["turn"]["tuck"]; f = os.path.join(sys.argv[2], "hair.npz"); hz = dict(np.load(f, allow_pickle=True)); by = np.array(sorted(o["by"]), float); a, b = o["from"]; most = 0
    for k in ("cap_v", "fall.v"):
        v = hz[k].astype(float); u = np.clip((v[:, 1] * 1e3 - a) / (b - a), 0, 1); d = np.interp(v[:, 2] * 1e3, by[:, 0], by[:, 1], left=0, right=by[-1, 1]) * u * u * (3 - 2 * u); v[:, 1] += d / 1e3; hz[k] = v.astype(hz[k].dtype); most = max(most, np.abs(d).max())
    np.savez(f, **hz); print("뒷머리를 옮긴 거리 최대 %.1f mm" % most)


if __name__ == "__main__":
    main()
