"""neckcone.py: 목에도 얼굴처럼 빛 가림의 값(원뿔)을 넣는다. 머리, 머리카락, 어깨가 가리는 쪽에서 오는 빛은 목과 턱 밑에 닿지 않는다

    python3 pipeline/body/neckcone.py <설정.json> <glb> <나갈 glb> <목의 그림.png> <나갈 그림.png>

얼굴과 머리카락에는 정점마다 "빛이 열린 쪽과 벌어진 각도"가 적혀 있는데(pipeline/people/occlude.py), 몸의 메시에는 없어서 목은 어느 쪽의 빛이든 다 받았다. 그래서 밤에 화덕을 등지고 서면 얼굴은 어두운데 목과 턱 밑만 주황색으로 빛났다(사용자, 12-31: "턱 아래 균일하게").
같은 방법으로 목의 값을 셈하고, 얼굴과 맞닿은 자리에서는 얼굴의 값으로 잇고, 어깨 쪽으로 내려가며 다 열린 값(-1)으로 돌려놓는다. 방향의 길이는 어디서나 1로 둔다(0에 가까우면 셰이더가 값이 없는 점으로 읽는다).
게임의 코드는 고치지 않는다. 셰이더가 정점의 값을 읽게 하려면 게임의 설정(lady-day.json의 look)에 marked를 true로 적고, 그림의 투명도를 살의 값(0.5)으로 채워야 한다.
설정 neck_cone: fade [셈한 값을 그대로 두는, 다 여는] 거리(m, 목의 한가운데에서 잰다. 어깨의 윗면에서는 열린 쪽이 몇 mm 사이에 앞에서 뒤로 뒤집혀서, 가림을 거기까지 두면 불빛에서 톱니 같은 경계가 생긴다. 그래서 어깨에 닿기 전에 다 연다), high 목의 한가운데의 높이(m), join [얼굴의 값을 그대로 쓰는, 셈한 값으로 돌아가는] 거리(mm, 얼굴과 맞닿은 곳에서 잰다), touch 맞닿았다고 보는 거리(mm), calm 이웃끼리 고르는 횟수, soft 가림을 옅게 하는 몫(0이면 셈한 그대로, 1이면 다 연다)
"""
import copy, os, sys
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, occlude
from chinseam import part
from haircurtain import write

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def main(cfg, src, dst, pic, out):
    o = C.config(cfg)["neck_cone"]; gl = J.Glb(src); ps = {n: part(gl, n) for n in ("skin", "limb", "hair", "strand")}; q, a, T = ps["limb"]; P, N = a["POSITION"].astype(float), unit(a["NORMAL"].astype(float)); lo, hi = o["fade"]
    n0 = np.cumsum([0] + [len(p[1]["POSITION"]) for p in ps.values()]); X = np.concatenate([p[1]["POSITION"].astype(float) for p in ps.values()]); F = np.concatenate([p[2] + i for p, i in zip(ps.values(), n0)])
    mid = np.array([0, o["high"], P[(np.abs(P[:, 0]) < .08) & (np.abs(P[:, 1] - 1.44) < .02), 2].mean()]); R = np.linalg.norm(P - mid, axis=1); use = np.flatnonzero(R < hi); b, c, f, e = occlude.cones(X, F, P[use], N[use], np.array([0, 1.46, 0.]))
    # 어깨 쪽으로 가며 각도를 열고 방향을 법선으로 돌린다. 고르기 전에 해야 뒤집히는 방향이 함께 풀린다
    k = np.clip((hi - R[use]) / (hi - lo), 0, 1) * (1 - o["soft"]); b = unit(b * k[:, None] + N[use] * (1 - k[:, None])); c = c * k - (1 - k)
    # 이웃끼리 고르게 한다. 이음매에서 갈라진 점은 한 점으로 센다
    _, at = np.unique(np.round(P, 5), axis=0, return_inverse=True); at = at.ravel(); n = at.max() + 1; x = np.zeros((n, 5)); np.add.at(x, at[use], np.c_[b, c, np.ones(len(use))]); x[:, :4] /= np.maximum(x[:, 4:], 1); on = x[:, 4] > 0
    E = np.unique(np.sort(np.concatenate([at[T[:, [0, 1]]], at[T[:, [1, 2]]], at[T[:, [2, 0]]]]), 1), axis=0); E = E[on[E].all(1) & (E[:, 0] != E[:, 1])]
    for _ in range(o["calm"]):
        y = np.zeros((n, 4)); m = np.zeros(n)
        for i, j in ((0, 1), (1, 0)): np.add.at(y, E[:, i], x[E[:, j], :4]); np.add.at(m, E[:, i], 1)
        k = m > 0; x[k, :4] = .5 * x[k, :4] + .5 * y[k] / m[k, None]
    b, c = unit(x[at[use], :3]), x[at[use], 3]
    # 얼굴과 맞닿은 자리에서는 얼굴의 값으로 잇는다
    s = ps["skin"][1]; full = np.iinfo(s["COLOR_0"].dtype).max if s["COLOR_0"].dtype.kind == "u" else 1.; S = s["POSITION"].astype(float); face = (s["COLOR_0"].astype(float) / full * 255 - 128) / 127; ok = np.flatnonzero((np.linalg.norm(face[:, :3], axis=1) > .8) & (S[:, 1] < 1.56)); d, i = cKDTree(S[ok]).query(P[use], k=12); g = np.exp(-((d - d[:, :1]) * 1000 / 3) ** 2 / 2); t = (face[ok][i] * g[..., None]).sum(1) / g.sum(1)[:, None]
    seam = P[use][d[:, 0] * 1000 < o["touch"]]; D = cKDTree(seam).query(P[use])[0] * 1000; k = st((o["join"][1] - D) / (o["join"][1] - o["join"][0])); b = unit(b * (1 - k[:, None]) + unit(t[:, :3]) * k[:, None]); c = c * (1 - k) + t[:, 3] * k
    v = np.c_[N, np.full(len(P), -1.)]; v[use] = np.c_[b, c]
    g = copy.deepcopy(gl.g); q2 = next(p for m in g["meshes"] for p in m["primitives"] if g["materials"][p["material"]]["name"] == "limb"); col = np.clip(np.round(v * 127 + 128), 0, 255).astype(np.uint8)
    if "COLOR_0" not in q2["attributes"]: q2["attributes"]["COLOR_0"] = len(g["accessors"]); g["accessors"].append({"bufferView": g["accessors"][q2["attributes"]["NORMAL"]]["bufferView"], "componentType": 5121, "normalized": True, "count": len(col), "type": "VEC4"})
    write(g, gl.b, {q2["attributes"]["COLOR_0"]: col}, dst)
    im = Image.open(pic).convert("RGB"); im.putalpha(128); im.save(out)
    print("목의 정점 %d개, 맞닿은 점 %d개, 벌어진 각도의 코사인 가운데값 %.2f(10%% %.2f, 90%% %.2f), 저장 %s" % (len(use), len(seam), np.median(c), np.percentile(c, 10), np.percentile(c, 90), dst))


if __name__ == "__main__": main(*sys.argv[1:6])
