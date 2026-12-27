"""물에 완전히 가려지는 깊은 바닥을 삼각형의 차례에서 뒤로 모은다 (#26, Claude가 정한 결정).

    python3 pipeline/terrain/deep.py    # 이미 구운 결과(pipeline/results/terrain)의 차례만 바꾼다

피요르드의 바닥은 깊이가 140 m까지 가서 땅의 삼각형의 23%를 차지하는데, 물이 가려서 한 화소도 보이지 않는다. 게임은 이 바닥을
가장 무거운 땅의 셰이더로 칠하고, 물에 비친 그림에서도 한 번 더 그린 뒤 잘라 버리고 있었다. 삼각형을 세 묶음으로 나눠 두면
게임이 묶음마다 다르게 그릴 수 있다. 꼭짓점과 삼각형의 모양은 그대로다.

- 첫 묶음: 물 위와 얕은 물. 땅의 셰이더로 그린다.
- 둘째 묶음: DEEP보다 깊은 바닥. 진흙색만 남긴 짧은 셰이더(terrain.gdshader의 DEEP_PASS)로 칠한다. 물의 셰이더는 바닥의 깊이가
  3 m면 99.7%, 5 m면 99.99%를 가린다. 다만 물가의 얕은 띠에서는 시선이 깊은 바닥까지 닿아서 색을 바꾸면 안 된다.
- 셋째 묶음: 그 가운데 비친 그림에서도 잘려 나가는 바닥. 비친 그림에서는 그리지 않는다. terrain.gdshader의 REFLECT_PASS는 카메라에서
  잰 거리의 2%보다 깊은 바닥을 언제나 자른다. 카메라는 농장의 가운데에서 REACH보다 멀리 가지 않는다.
"""
import json
import os

import numpy as np

DEEP = 5.0
CENTER = np.array([25.0, 20.0])  # 농장의 가운데 (terrain.gdshader의 VIEW_C)
REACH = 260.0                    # 카메라가 가운데에서 떨어지는 거리의 위 끝 (걸을 수 있는 땅의 끝은 130 m쯤이다)


def split(name, pos, tris):
    """(차례를 바꾼 삼각형, [첫 묶음의 수, 둘째 묶음까지의 수]). 가까운 격자는 나누지 않는다: 물가의 바닥은 자갈과 흙이 비친다"""
    pos = np.asarray(pos, float)
    tris = np.asarray(tris).reshape(-1, 3)
    if name.startswith("near"):
        return tris, [len(tris), len(tris)]
    top = pos[tris][:, :, 1].max(1)
    far = np.linalg.norm(pos[tris][:, :, [0, 2]] - CENTER, axis=2).max(1)
    kind = np.where(top < -DEEP, 1, 0)
    kind[(kind == 1) & (top < -0.02 * (far + REACH) - 1.0)] = 2
    order = np.argsort(kind, kind="stable")
    return tris[order], [int((kind == 0).sum()), int((kind <= 1).sum())]


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "terrain")
    meta = json.load(open(os.path.join(out, "terrain.json")))
    blob = bytearray(open(os.path.join(out, "terrain.bin"), "rb").read())
    total = np.zeros(3, int)
    for c in meta["chunks"]:
        (po, pl), (io, il) = c["pos"], c["idx"]
        pos = np.frombuffer(bytes(blob[po:po + pl]), np.float32).reshape(-1, 3)
        tris, cut = split(c["name"], pos, np.frombuffer(bytes(blob[io:io + il]), np.int32))
        blob[io:io + il] = np.ascontiguousarray(tris, np.int32).tobytes()
        c["cut"] = cut
        total += [cut[0], cut[1] - cut[0], len(tris) - cut[1]]
    open(os.path.join(out, "terrain.bin"), "wb").write(bytes(blob))
    json.dump(meta, open(os.path.join(out, "terrain.json"), "w"), ensure_ascii=False, indent=1)
    print("삼각형: 땅의 셰이더 %d, 짧은 셰이더 %d (그 가운데 비친 그림에서 빼는 것 %d)" % (total[0], total[1] + total[2], total[2]))
