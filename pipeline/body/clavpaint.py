"""clavpaint.py: 쇄골 바로 위의 얕은 골에 생기는 가는 그늘을 몸의 텍스처에 칠한다

    python3 pipeline/body/clavpaint.py <설정.json> <작업 폴더> <glb> <지금 몸 텍스처.png> <나갈 텍스처.png>

원본에서 쇄골이 어깨선까지 이어져 보이는 것은 뼈가 솟아서가 아니라 이 가는 그늘 때문이다. 메시에도 골을 파 두었지만(roundness.py의 groove), 게임의 앞빛은 넓고 부드러워서 3 mm의 골이 만드는 명암이 거의 사라진다(12-30, 한낮의 정면).
reliefpaint.py로는 옮기지 못한다: 원본과 게임의 쇄골은 자리가 몇 mm 다르고, 끈이 그 위를 지나서 이어진 선이 끊긴다. 그래서 모양은 선으로 그리고, 세기만 원본에서 잰 값에 맞춘다.
  1. 쇄골의 선(shoulder_round.clavicle.line)을 다 만든 메시로 옮긴다: plain.npz(쇄골을 뺀 몸)와의 차이가 가장 큰 자리를 선을 따라 찾아 매끄럽게 잇는다. 왼쪽과 오른쪽은 평균 하나를 뒤집어 쓴다.
  2. 안쪽에는 앞 그림에서 옮긴 그늘이 이미 있다. 그 자리에 겹치게 off를 안쪽에서 줄인다. 1 cm 위에 칠했더니 두 줄이 서로를 지웠다.
  3. 선에서 위로 off만큼 떨어진 곳을 가늘게 어둡게, 능선을 넓고 옅게 밝게 한다. 수영복의 끈은 건드리지 않는다.
설정: clavicle_paint = {shade [안쪽 끝, 바깥쪽 끝의 어두운 정도(2의 거듭제곱)], width 그늘의 폭(시그마, mm), off [안쪽 끝, 바깥쪽 끝에서 능선과 그늘의 거리(mm)], ridge [밝은 정도, 폭], ends [안쪽, 바깥쪽에서 서서히 사라지는 몫(0~1)], red 그늘에 더하는 붉은 기(0~1)}
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodypaint as BP, bodyscore as B, common as C, judge as J
from roundness import curve, smoothstep


def main(cfg_path, work, glb, tex, out):
    cfg = C.config(cfg_path); o = cfg["clavicle_paint"]; gl = J.Glb(glb); p = next(p for p in gl.prims if p["name"] == "limb"); wk = lambda X: np.c_[X[:, 0], -X[:, 2], X[:, 1]]; P = wk(p["pos"].astype(float)); D = P - wk(np.load(os.path.join(work, "plain.npz"))["pos"].astype(float)); t = p["tri"]
    key = np.unique(np.round(P * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); f = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]); N = np.zeros((key.max() + 1, 3)); [np.add.at(N, key[t[:, k]], f) for k in range(3)]; N = N[key]; N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12); push = (D * N).sum(1)
    L0 = np.array(cfg["shoulder_round"]["clavicle"]["line"], float); got = []
    for g in (1, -1):                                                              # 선의 점마다, 둘레 14 mm에서 솟은 살의 가운데로 옮긴다
        L = curve(L0 * [g, 1, 1]); s = np.linspace(0, 1, len(L)); tan = np.gradient(L, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True); d = []
        for q, a in zip(L, tan):
            r = P - q; m = np.linalg.norm(r, axis=1) < .014; w = np.clip(push[m], 0, None) ** 2 + 1e-12; c = (r[m] * w[:, None]).sum(0) / w.sum(); d.append(c - a * (c @ a))
        d = np.array(d); w = smoothstep(s / .25) * smoothstep((1 - s) / .25) + .02; got.append((L + np.stack([np.polyval(np.polyfit(s, d[:, i], 3, w=w), s) for i in range(3)], 1)) * [g, 1, 1])
    line = np.mean(got, 0); apart = np.linalg.norm(got[0] - got[1], axis=1).max(); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); n = len(im); (r, c), k, w = BP.texels(uv, t, n); X = (P[t[k]] * w[..., None]).sum(1); M = (N[t[k]] * w[..., None]).sum(1); g = np.sign(X[:, 0]); X = X * np.c_[np.abs(g) * g, np.ones(len(g)), np.ones(len(g))]; M = M * np.c_[g, np.ones(len(g)), np.ones(len(g))]      # 오른쪽은 뒤집어 왼쪽의 선으로 셈한다
    d, i = cKDTree(line).query(X); near = d < .04; r, c, X, M, i = r[near], c[near], X[near], M[near], i[near]; tan = np.gradient(line, axis=0)[i]; up = np.cross(tan, M); up *= np.sign(up @ [0, .3, 1])[:, None]; up /= np.maximum(np.linalg.norm(up, axis=1, keepdims=True), 1e-12)
    v = ((X - line[i]) * up).sum(1) * 1000; u = i / (len(line) - 1); e = o["ends"]; k = smoothstep(u / e[0]) * smoothstep((1 - u) / e[1]); along = lambda q: q[0] + (q[1] - q[0]) * u; a = -along(o["shade"]) * np.exp(-.5 * ((v - along(o["off"])) / o["width"]) ** 2) * k; b = o["ridge"][0] * np.exp(-.5 * (v / o["ridge"][1]) ** 2) * k
    rgb = im[r, c, :3]; skin = np.clip((rgb[:, 0] - rgb[:, 2] - 8) / 25, 0, 1)      # 남색 끈은 뺀다
    got = B.lin(rgb / 255.) * np.exp2(((a + b)[:, None] + a[:, None] * o.get("red", 0) * np.array([-.77, .23, .23])) * skin[:, None]); new = im.copy(); new[r, c, :3] = BP.to_srgb(np.clip(got, 0, 1)) * 255
    has = np.zeros((n, n), bool); has[r, c] = True; every = np.zeros((n, n), bool); (ra, ca), _, _ = BP.texels(uv, t, n); every[ra, ca] = True; q = nd.distance_transform_edt(~every, return_indices=True); pad = (q[0] > 0) & (q[0] < 9) & has[tuple(q[1])]; new[pad] = new[tuple(q[1][:, pad])]
    Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out); print("쇄골의 그늘: 칸 %d, 선을 옮긴 거리 최대 %.1f mm, 좌우 차이 %.1f mm, 나간 파일 %s" % (len(r), np.linalg.norm(line - curve(L0), axis=1).max() * 1000, apart * 1000, out))


if __name__ == "__main__": main(*sys.argv[1:6])
