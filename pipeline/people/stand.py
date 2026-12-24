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

def hands(cfg, V, out):
    """손의 살빛을 얼굴에 맞춘다. 손은 다른 인물의 텍스처에서 왔으므로, 그림에서 잰 손과 볼의 색의 비를 이 얼굴의 볼에 곱한다."""
    from PIL import Image
    sys.path.insert(0, os.path.join(HERE, "turn"))
    from common import GL
    from paint import texels
    o = cfg["join"]["skin"]; f = os.path.join(out, "skin.png"); a = np.asarray(Image.open(f).convert("RGBA")).copy(); n = a.shape[0]; tx = np.load(os.path.join(out, "tex.npz")); t, w = texels(GL(n, n, 1), tx["skin_uv"], n); y, x = np.nonzero(t >= 0); X = (V[tx["skin_t"][t[y, x]]] * w[y, x][..., None]).sum(1)
    S = np.abs(X[:, 0]); c = np.array(o["cheek"]); face = (np.abs(S - c[0]) < .012) & (np.abs(X[:, 2] - c[2]) < .012) & (X[:, 1] < c[1]); hand = S > o["from"]; want = np.median(a[y[face], x[face], :3], 0) * o["ratio"]; g = want / np.median(a[y[hand], x[hand], :3], 0); k = np.clip((S - o["from"] + .03) / .03, 0, 1)[:, None]
    a[y, x, :3] = (a[y, x, :3] * (1 + (g - 1) * k)).clip(0, 255)
    on = np.zeros((n, n), bool); on[y, x] = True; hm = np.zeros((n, n), bool); hm[y[S > o["from"] - .02], x[S > o["from"] - .02]] = True      # 이음매에 바탕색이 번지지 않게, 손의 섬 둘레를 가까운 살빛으로 채운다
    from scipy import ndimage as nd
    d, ix = nd.distance_transform_edt(~nd.binary_erosion(on, iterations=2), return_indices=True); q = nd.binary_dilation(hm, iterations=12) & (d > 0) & (d < 16); a[q, :3] = a[ix[0][q], ix[1][q], :3]; Image.fromarray(a).save(f); print("손의 색에 곱한 값", g.round(2).tolist(), "볼", np.median(a[y[face], x[face], :3], 0).tolist())


def recede(P, o, ease=None):
    """어깨끈이 지나는 가슴의 옆쪽을 옆모습의 그림만큼 뒤로 둥글리고, 목 옆의 어깨선을 앞모습의 그림만큼 내린다. 앞뒤로만 줄이므로 어깨 관절의 자리는 그대로다."""
    P = P.copy(); q = P.reshape(-1, 3); x = np.abs(q[:, 0]); at = np.array(o["at"]); m = (np.abs(x - o["x"][1]) < .012) & (q[:, 1] < 0.02) & (q[:, 2] > at[0, 0] - .03); zz = at[:, 0]
    have = np.array([q[m & (np.abs(q[:, 2] - z) < .012), 1].min(initial=.0) for z in zz]); want = at[:, 1] + (o["ease"] if ease is None else ease); b = o["fixed"]; f = np.clip((b - np.maximum(want, have)) / (b - have), .15, 1); w = smooth((x - o["x"][0]) / (o["x"][1] - o["x"][0])) * (1 - smooth((x - o["x"][2]) / (o["x"][3] - o["x"][2])))
    k = 1 + (np.interp(q[:, 2], zz, f) - 1) * w * np.clip((q[:, 2] - zz[0] + .08) / .08, 0, 1); q[:, 1] = np.where(q[:, 1] < b, b + (q[:, 1] - b) * k, q[:, 1]); print("가슴의 옆쪽: 앞선 %s mm → %s mm" % ((have * 1e3).round().tolist(), ((b + (have - b) * f) * 1e3).round().tolist()))
    if ease is None:                                         # 옷은 이미 내려간 몸에서 만들어진다
        z = q[:, 2].copy(); q[:, 2] -= np.interp(x, *np.array(o["drop"]).T) * smooth((z - 1.33) / .06)
        if "lift" in o: q[:, 2] += np.interp(x, *np.array(o["lift"]).T) * smooth((q[:, 1] + .03) / .03) * smooth((z - 1.375) / .025)      # 목 옆의 살을 그림의 높이로 올린다. 가슴 쪽의 살이 깃을 뚫지 않게 어깨의 윗선에서만
    return P


def pose_hands(V, J, tp, o):
    """엄지를 그림처럼 손에 붙이고, 손을 그림의 길이로 늘인다."""
    w = tp.w[:, [i for i, b in enumerate(tp.bones) if b.startswith("finger1-")]].sum(1); a, c = np.radians(o["thumb"][0]), o["thumb"][1]
    for s, k in ((1, "L"), (-1, "R")):
        n = J["j_finger1-1." + k].copy(); r = np.array([[np.cos(a), 0, -s * np.sin(a)], [0, 1, 0], [s * np.sin(a), 0, np.cos(a)]])
        f = lambda P: n + (P - n) @ r.T * c
        m = (w > 0) & (V[:, 0] * s > 0); V[m] += (f(V[m]) - V[m]) * w[m][:, None]
        for j in [j for j in J if j.startswith("j_finger1-") and j.endswith("." + k)]: J[j] = f(J[j])
        x = J["j_wrist." + k][0]; g = lambda P: P + np.stack([np.where((P[..., 0] - x) * s > 0, (P[..., 0] - x) * (o["long"] - 1), 0), 0 * P[..., 0], 0 * P[..., 0]], -1); m = V[:, 0] * s > abs(x); V[m] = g(V[m])
        for j in [j for j in J if j.startswith("j_finger") and j.endswith("." + k)]: J[j] = g(J[j])


smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


def main():
    cfg = conf.load(sys.argv[1]); head, body, out = sys.argv[2:5]; j = cfg["join"]; b, n = j["body"], j["neck"]; to = conf.joined(cfg)
    os.makedirs(out, exist_ok=True)
    A, B, hz = [dict(np.load(os.path.join(*p))) for p in ((head, "body_t.npz"), (body, "body_t.npz"), (head, "hair.npz"))]

    def warp0(P):
        P = np.array(P, float); q = P.reshape(-1, 3); x = np.abs(q[:, 0])
        up = b["rise"][0] * smooth((q[:, 2] - b["from"][0]) / np.ptp(b["from"])) + (b["rise"][1] - b["rise"][0]) * smooth((x - b["arm"][0]) / 0.15) * (q[:, 2] > 1.1)
        up += b["hand"][1] * np.clip((x - b["hand"][0]) / (b["hand"][2] - b["hand"][0]), 0, 1.3) * (q[:, 2] > 1.1)      # 처진 손을 그림처럼 편다
        close = b["feet"] * np.clip((b["from"][0] - q[:, 2]) / (b["from"][0] - 0.1), 0, 1)      # 두 발의 간격. 다리는 치마에 가린다
        far = np.where(q[:, 2] > 1.1, np.maximum(x - b["arm"][0], 0) * (b["arm"][1] - 1), 0)
        q[:, 0] = np.sign(q[:, 0]) * np.maximum(x + far - close, x * 0.3); q[:, 2] += up
        if "sway" in b: q[:, 1] += np.interp(x, *np.array(b["sway"]).T) * (q[:, 2] > 1.1)      # 앞뒤로 뻗은 팔의 자리
        return q.reshape(P.shape)

    warp = warp0

    def share(P):                                            # 머리의 몫: 목의 아래 0에서 턱 밑의 1까지. 어깨 쪽은 몸을 따른다
        q = np.asarray(P, float).reshape(-1, 3)
        return smooth((q[:, 2] - n["from"] - n["slope"] * np.maximum(np.abs(q[:, 0]) - n["half"], 0)) / (n["to"] - n["from"]))[:, None]

    def meet(h, base):                                       # h: 영상의 크기의 자리, base: 몸의 자리
        w = share(h); return (warp(base).reshape(-1, 3) * (1 - w) + to(h).reshape(-1, 3) * w).reshape(np.shape(h))

    if "round" in b:                                         # 옷의 바탕이 되는 몸의 가슴과 어깨선
        fix = lambda P: recede(P, b["round"])
        warp = lambda P: fix(warp0(P)) if np.ndim(P) == 2 and len(P) > 1000 else warp0(P)
    V = meet(A["v"], B["v"]); R = {k: v for k, v in A.items()}
    for k in A:
        if k.startswith("j_"): R[k] = meet(A[k], B[k])
    if "pose" in b:
        import pose
        J = {k: np.array(R[k], float) for k in R if k.startswith("j_")}; pose_hands(V, J, pose.Tpl(os.path.join(HERE, "..", "templates", "makehuman", "body-%s.npz" % cfg["name"])), b["pose"]); R.update(J)
    R.update(v=V, aim=V.copy(), raw=V.copy())
    np.savez(os.path.join(out, "body_t.npz"), **R)
    w = share(A["v"]); hz["cap_v"] = V + (to(hz["cap_v"]) - to(A["v"])) * w
    for k in [k for k in hz if k.endswith(".v")]: hz[k] = to(hz[k]).astype(hz[k].dtype)
    for f in ("skin.png", "hair.png", "tex.npz"): shutil.copy(os.path.join(head, f), out)
    if "hair" in j:                                          # 머리카락을 이 몸의 어깨에 맞게 늘어뜨리고, 윤곽을 다발로 푼다
        import strands
        tx = dict(np.load(os.path.join(out, "tex.npz"))); t0 = hz["fall.t"].copy(); o0 = hz["fall.inner"][t0].min(1) < .5; q0 = hz["fall.uv"][t0][o0].reshape(-1, 2); M = np.linalg.lstsq(np.c_[q0, np.ones(len(q0))], tx["fall.uv"][o0].reshape(-1, 2), rcond=None)[0]
        t1, q1 = strands.loosen(hz, j["hair"]); n0 = len(hz["fall.v"]) - len(q1); c = q1[t1 - n0]; tx["fall.uv"] = np.concatenate([tx["fall.uv"], (np.c_[c.reshape(-1, 2), np.ones(c.size // 2)] @ M).reshape(-1, 3, 2)]); np.savez(os.path.join(out, "tex.npz"), **tx)
    np.savez(os.path.join(out, "hair.npz"), **hz)
    if "skin" in j: hands(cfg, V, out)
    f = R["fall.v"] if "fall.v" in R else hz["fall.v"]
    print("키 %.3f m, 팔끝 %.3f m, 어깨 관절의 높이 %.3f m, 머리끝의 높이 %.3f m" % (hz["cap_v"][:, 2].max(), np.abs(V[:, 0]).max(), R["j_shoulder.L"][2], f[:, 2].min()))


if __name__ == "__main__":
    main()
