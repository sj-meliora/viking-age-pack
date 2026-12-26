#!/usr/bin/env python3
"""구슬 줄의 구슬을 둥글게 한다(영주의 아내).

실행: python3 pipeline/people/beads.py <설정.json> <뼈대 폴더>      (rig.py 다음, export.py 앞. 다시 불러도 결과가 같다)

cloth.py의 구슬은 육각형이라 가까이서 각이 보였다. 구슬마다 원래의 자리와 크기, 무늬 좌표를 그대로 두고 옆을 아홉 각으로 늘린다.
천에 닿는 뒷면은 보이지 않으므로 없앤다. 은화는 그대로 둔다. 삼각형은 구슬 하나에 24개에서 27개가 된다.
"""
import os
import sys

import numpy as np

OLD, NEW, RING = 6, 9, (0.85, 1.7)                           # 옛 구슬과 새 구슬의 각의 수, 새 구슬의 두 고리의 자리(앞에서 잰 각, 라디안)


def ball(m, rings, cap):
    """반지름 1인 구슬의 정점과 삼각형. 앞은 -y이고, cap이 있으면 뒤를 닫는다."""
    a = np.arange(m) / m * 2 * np.pi; g = [[0, -1, 0]] + [[np.sin(p) * np.cos(b), -np.cos(p), np.sin(p) * np.sin(b)] for p in rings for b in a] + ([[0, cap, 0]] if cap else [])
    q = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)] + [w for i in range(m) for w in ((1 + i, 1 + m + i, 1 + (i + 1) % m), (1 + (i + 1) % m, 1 + m + i, 1 + m + (i + 1) % m))]
    return np.array(g, float), np.array(q)


def main():
    out = sys.argv[2]; p, q = os.path.join(out, "skin.npz"), os.path.join(out, "cloth-tex.npz"); s, x = dict(np.load(p)), dict(np.load(q)); t, uv = s["beads.t"], x["beads.uv"]
    import json
    E = json.load(open(sys.argv[1]))["cloth"]["beads"]; n = sum(len(r) for r in E["rows"]); a0, _ = ball(OLD, (0.9, 1.75), 0.8); a1, t1 = ball(NEW, RING, 0); k = len(a0)
    coins = len(s["beads.v"]) - n * k
    if coins != len(E["coins"]) * 25: print("이미 둥글다"); return
    M = np.linalg.pinv(np.c_[a0, np.ones(k)]); B = np.c_[a1, np.ones(len(a1))] @ M                       # 옛 정점의 자리에서 새 정점의 자리로 (구슬마다 돌고 커진 것을 그대로 따른다)
    pu = np.zeros((len(s["beads.v"]), 2)); pu[t.ravel()] = uv.reshape(-1, 2); near = np.linalg.norm(a1[:, None] - a0[None], axis=2).argmin(1)
    def turn(v): return np.concatenate([np.einsum("ij,njc->nic", B, v[:n * k].reshape(n, k, -1)).reshape(n * len(a1), -1), v[n * k:]]).astype(v.dtype)
    pick = np.concatenate([(np.arange(n)[:, None] * k + near).ravel(), np.arange(n * k, n * k + coins)])
    flip = np.cross(*(s["beads.vt"][t[0]][1:] - s["beads.vt"][t[0]][0]))[1] * np.cross(a1[t1[0]][1] - a1[t1[0]][0], a1[t1[0]][2] - a1[t1[0]][0])[1] < 0
    tb = (np.arange(n)[:, None, None] * len(a1) + (t1[:, ::-1] if flip else t1)[None]).reshape(-1, 3); tc = t[(t >= n * k).all(1)] - n * k + n * len(a1); pu = turn(pu)
    for f in ("beads.v", "beads.vt"): s[f] = turn(s[f])
    for f in ("beads.j", "beads.w"): s[f] = s[f][pick]
    s["beads.t"] = np.concatenate([tb, tc]).astype(t.dtype); x["beads.uv"] = pu[s["beads.t"]].astype(uv.dtype); np.savez(p, **s); np.savez(q, **x)
    c = os.path.join(out, "cloth.npz"); y = dict(np.load(c)); y["beads.v"] = turn(y["beads.v"]); y["beads.w"] = y["beads.w"][pick]; y["beads.t"] = s["beads.t"].astype(y["beads.t"].dtype); y["beads.uv"] = x["beads.uv"].astype(y["beads.uv"].dtype); np.savez(c, **y)      # preview.py가 읽는 옷의 그물
    print("구슬 %d개, 삼각형 %d → %d" % (n, len(t), len(s["beads.t"])))


if __name__ == "__main__":
    main()
