"""navelpaint.py: 배꼽을 팔을 내린 앞 그림의 모양 그대로 다시 칠한다

    MODELS=<폴더> python3 pipeline/body/navelpaint.py <설정.json> <작업 폴더> <찍은 glb> <지금 몸 텍스처.png> <고른 빛 폴더> <나갈 텍스처.png>

T 자세 그림에서 옮긴 배꼽은 가로로 누운 틈이고 둘레에 흰 조각이 있었다. 팔을 내린 원본은 세로로 선 쉼표 모양이다(12-29).
  1. 앞 그림(u0)을 게임에서 찍은 칸에 다시 그리고, 배꼽 둘레의 원을 바깥 테두리의 살빛으로 매끄럽게 메운 그림을 만든다. 원본을 메운 그림으로 나눈 값이 배꼽만의 명암이다.
  2. 텍스처에서도 같은 원을 메워 옛 배꼽을 지우고, 그 명암을 곱한다. 테두리에서는 명암이 1이라서 경계가 남지 않는다.
설정: navel_paint = {height: 배꼽을 찾기 시작하는 높이(묶은 자세, m. 둘레 35 mm 안에서 가장 어두운 곳을 찾는다), r: 원의 반지름(mm), edge: 테두리에서 서서히 돌아가는 폭(mm), amount: 명암의 세기(1이면 원본 그대로. rgb마다 따로 적을 수 있다. 게임의 빛에서는 속의 붉은 기가 원본만큼 어두워지지 않아 주황빛으로 보였다. 한낮에 잰 rgb가 원본과 같아지게 정했다)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW


def main(cfg_path, work, glb, tex, studio, out):
    cfg = C.config(cfg_path); o = cfg["navel_paint"]; gl = J.Glb(glb); G = B.Game(gl, os.path.join(studio, "noon-u0.png")); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))["u0"]["feet"][2]
    pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; A, bA, hA, mm = B.original(cfg, pics, work, B.VIEW["0"], G, VW.rise_of(glb)); A = B.lin(np.roll(A, B.sway(bA, hA, G.body, G.hair, mm), 1) / 255.)
    # 배꼽의 자리: 몸통 가운데에서 둘레보다 가장 어두운 곳
    l = np.log2(np.maximum(A @ [.2126, .7152, .0722], 1e-3)); d = nd.gaussian_filter(l, 1.5) - nd.gaussian_filter(l, 12 * mm); d[~(G.body & ~nd.binary_dilation(B.suit((BP.to_srgb(A) * 255).astype(np.uint8)), iterations=int(25 * mm)))] = 0
    p = next(p for p in gl.prims if p["name"] == "limb"); q = G.project(G.X["limb"])[0]; e = np.abs(p["pos"] - np.array([0, o["height"], p["pos"][:, 2].max()])) @ [1, 1, .05]; x0, y0 = q[e.argmin()]
    far = np.hypot(*(np.mgrid[:A.shape[0], :A.shape[1]] - np.array([y0, x0])[:, None, None])) / mm; d[far > 35] = 0; cy, cx = np.unravel_index(d.argmin(), d.shape)
    yy, xx = np.mgrid[:A.shape[0], :A.shape[1]]; D = np.hypot(yy - cy, xx - cx) / mm; R = o["r"]

    def fill(P, L, inn, ring):        # 테두리의 살빛을 거리의 역수 제곱으로 이어 안을 메운다
        t = cKDTree(P[ring]); q, i = t.query(P[inn], k=min(400, ring.sum())); w = 1 / np.maximum(q, 1.) ** 3; return np.exp((np.log(np.maximum(L[ring][i], 1e-3)) * w[..., None]).sum(1) / w.sum(1)[:, None])
    pp = np.stack([xx, yy], -1).reshape(-1, 2) / mm; Df = D.ravel(); Af = A.reshape(-1, 3); inn = Df < R; ring = (Df >= R) & (Df < R + 5); F = Af.copy(); F[inn] = fill(pp, Af, inn, ring); K = np.log2(np.maximum(Af, 1e-3) / np.maximum(F, 1e-3)).reshape(A.shape)
    prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); t = p["tri"][k]; at = lambda q: (q[t] * w[..., None]).sum(1); q = at(G.project(G.X["limb"])[0]); near = np.hypot(q[:, 0] - cx, q[:, 1] - cy) / mm; front = at(p["pos"])[:, 2] > 0
    s = front & (near < R + 6); r, c, q, near = r[s], c[s], q[s], near[s]; L = B.lin(im[r, c, :3] / 255.); inn = near < R; ring = (near >= R) & (near < R + 5)
    # 옛 텍스처의 배꼽을 지운 살빛
    T = L.copy(); T[inn] = fill(q / mm, L, inn, np.flatnonzero(ring)[::max(1, ring.sum() // 6000)] if ring.sum() > 6000 else ring)
    v = np.stack([nd.map_coordinates(K[..., i], [q[:, 1], q[:, 0]], order=3, mode="nearest") for i in range(3)], -1) * o["amount"]; m = np.clip((R - near) / o["edge"], 0, 1); m = (m * m * (3 - 2 * m))[:, None]
    got = L * (1 - m) + T * np.exp2(v) * m; new = im.copy(); new[r, c, :3] = BP.to_srgb(np.clip(got, 0, 1)) * 255
    has = np.zeros((N, N), bool); has[r[inn], c[inn]] = True; all_ = np.zeros((N, N), bool); (ra, ca), _, _ = BP.texels(uv, p["tri"], N); all_[ra, ca] = True; e = nd.distance_transform_edt(~all_, return_indices=True); pad = (e[0] > 0) & (e[0] < 9) & has[tuple(e[1])]; new[pad] = new[tuple(e[1][:, pad])]
    Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out); print("배꼽의 자리 (%d, %d), 고친 칸 %d, 가장 어두운 곳 %.2f단, 나간 파일 %s" % (cx, cy, inn.sum(), v[inn].min(), out))


if __name__ == "__main__": main(*sys.argv[1:7])
