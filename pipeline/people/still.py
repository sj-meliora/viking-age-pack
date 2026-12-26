#!/usr/bin/env python3
"""동작에서 목과 머리의 흔들림을 줄인다. 자세의 평균은 그대로 두고, 평균에서 벗어난 만큼만 줄인다.

실행: python3 pipeline/people/still.py <설정.json> <뼈대 폴더>      (bake.py 다음, drape.py 앞. 원래 동작은 bones-raw.npz에 남기므로 다시 불러도 된다)

세 인물이 같은 녹화의 대기 동작을 쓴다. 3.5초마다 고개가 0.4초 만에 17도를 돌아서(가장 빠를 때 초당 56도), 가만히 선 영주의 아내가 고개를 휙휙 돌리는 사람으로 보였다.
머리카락이 고개를 따라 흔들리므로 drape.py보다 먼저 줄인다.
평균이 왼쪽으로 돌아가 있으면 게임에서 상대를 볼 때에도 그만큼 비껴 본다. 그래서 평균도 정면으로 되돌린다.
설정: still = {동작의 이름: {뼈의 이름: [흔들림에서 남기는 몫, 정면으로 되돌리는 몫]}}
"""
import os
import sys

import numpy as np
from scipy.spatial.transform import Rotation as Ro

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conf  # noqa: E402


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; raw, dst = os.path.join(out, "bones-raw.npz"), os.path.join(out, "bones.npz")
    if not os.path.exists(raw): os.rename(dst, raw)
    B = {k: v for k, v in np.load(raw).items()}; r = np.load(os.path.join(out, "rig.npz")); names = [str(n) for n in r["names"]]; up = [int(p) for p in r["parent"]]
    for clip, keep in cfg.get("still", {}).items():
        if clip not in B: continue
        M = B[clip]; N = M.copy(); face = lambda A: np.degrees(np.unwrap(np.arctan2(*(A[:, names.index("head"), :3, :3] @ np.linalg.inv(r["rest"][names.index("head")][:3, :3]) @ [0, -1, 0])[:, :2].T * [[1], [-1]])))
        for i, n in enumerate(names):                        # 부모가 늘 앞에 온다
            assert up[i] < i
            if up[i] < 0: continue
            l = np.linalg.inv(M[:, up[i]]) @ M[:, i]
            N[:, i] = N[:, up[i]] @ l
            if n in keep:                                    # 몸이 흔들려도 시선은 제자리에 둔다. 그래서 부모가 아니라 세계에 대한 방향으로 줄인다
                q = Ro.from_matrix(M[:, i, :3, :3]); m = q[:-1].mean(); k, front = keep[n]; f = (m * Ro.from_matrix(r["rest"][i][:3, :3]).inv()).apply([0, -1, 0]); d = (m.inv() * q).as_rotvec() * k
                N[:, i, :3, :3] = (Ro.from_euler("z", -np.arctan2(f[0], -f[1]) * front) * m * Ro.from_rotvec(d)).as_matrix()      # 평균이 옆을 보고 있으면 front만큼 정면으로 되돌린다
        a, b = face(M), face(N); B[clip] = N; print("%s: 고개의 폭 %.1f → %.1f도, 가장 빠를 때 초당 %.0f → %.0f도, 평균의 방향 %.1f → %.1f도" % (clip, np.ptp(a), np.ptp(b), np.abs(np.diff(a)).max() * 30, np.abs(np.diff(b)).max() * 30, a.mean(), b.mean()))
    np.savez_compressed(dst, **B)


if __name__ == "__main__":
    main()
