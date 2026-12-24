#!/usr/bin/env python3
"""도는 영상에 맞춘 머리를 옷 입은 전신의 몸에 얹는다.

실행: python3 pipeline/people/stand.py <설정.json> <머리의 폴더> <몸의 폴더> <출력 폴더>      (turn/의 마지막 단계 다음, cloth.py 앞)

머리의 폴더에는 도는 영상의 크기로 만든 body_t.npz와 hair.npz, 텍스처가 있고, 몸의 폴더에는 같은 바탕 메시로 이미 만들어 둔 몸
(농부의 아내의 결과)이 있다. 두 메시는 정점의 차례가 같으므로, 목에서 두 자리를 섞기만 하면 이어진다.

1. 몸: 어깨와 팔을 옷 입은 그림의 높이와 길이로 옮긴다(join.body). 옷에 가려지는 몸은 게임에 넣지 않으므로 더 맞추지 않는다.
2. 머리: 그림에서 잰 비율로 줄여 정수리의 자리에 놓고(conf.joined), 목의 아래에서 몸과 섞는다(join.neck).
3. 머리카락, 머리띠, 속눈썹도 같은 자리로 옮긴다.
"""
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conf  # noqa: E402

smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


def main():
    cfg = conf.load(sys.argv[1]); head, body, out = sys.argv[2:5]; j = cfg["join"]; b, n = j["body"], j["neck"]; to = conf.joined(cfg)
    os.makedirs(out, exist_ok=True)
    A, B, hz = [dict(np.load(os.path.join(*p))) for p in ((head, "body_t.npz"), (body, "body_t.npz"), (head, "hair.npz"))]

    def warp(P):
        P = np.array(P, float); q = P.reshape(-1, 3); x = np.abs(q[:, 0])
        up = b["rise"][0] * smooth((q[:, 2] - b["from"][0]) / np.ptp(b["from"])) + (b["rise"][1] - b["rise"][0]) * smooth((x - b["arm"][0]) / 0.15) * (q[:, 2] > 1.1)
        up += b["hand"][1] * np.clip((x - b["hand"][0]) / (b["hand"][2] - b["hand"][0]), 0, 1.3) * (q[:, 2] > 1.1)      # 처진 손을 그림처럼 편다
        close = b["feet"] * np.clip((b["from"][0] - q[:, 2]) / (b["from"][0] - 0.1), 0, 1)      # 두 발의 간격. 다리는 치마에 가린다
        far = np.where(q[:, 2] > 1.1, np.maximum(x - b["arm"][0], 0) * (b["arm"][1] - 1), 0)
        q[:, 0] = np.sign(q[:, 0]) * np.maximum(x + far - close, x * 0.3); q[:, 2] += up
        return q.reshape(P.shape)

    def share(P):                                            # 머리의 몫: 목의 아래 0에서 턱 밑의 1까지. 어깨 쪽은 몸을 따른다
        q = np.asarray(P, float).reshape(-1, 3)
        return smooth((q[:, 2] - n["from"] - n["slope"] * np.maximum(np.abs(q[:, 0]) - n["half"], 0)) / (n["to"] - n["from"]))[:, None]

    def meet(h, base):                                       # h: 영상의 크기의 자리, base: 몸의 자리
        w = share(h); return (warp(base).reshape(-1, 3) * (1 - w) + to(h).reshape(-1, 3) * w).reshape(np.shape(h))

    V = meet(A["v"], B["v"]); R = {k: v for k, v in A.items()}
    for k in A:
        if k.startswith("j_"): R[k] = meet(A[k], B[k])
    R.update(v=V, aim=V.copy(), raw=V.copy())
    np.savez(os.path.join(out, "body_t.npz"), **R)
    w = share(A["v"]); hz["cap_v"] = V + (to(hz["cap_v"]) - to(A["v"])) * w
    for k in [k for k in hz if k.endswith(".v")]: hz[k] = to(hz[k]).astype(hz[k].dtype)
    np.savez(os.path.join(out, "hair.npz"), **hz)
    for f in ("skin.png", "hair.png", "tex.npz"): shutil.copy(os.path.join(head, f), out)
    f = R["fall.v"] if "fall.v" in R else hz["fall.v"]
    print("키 %.3f m, 팔끝 %.3f m, 어깨 관절의 높이 %.3f m, 머리끝의 높이 %.3f m" % (hz["cap_v"][:, 2].max(), np.abs(V[:, 0]).max(), R["j_shoulder.L"][2], f[:, 2].min()))


if __name__ == "__main__":
    main()
