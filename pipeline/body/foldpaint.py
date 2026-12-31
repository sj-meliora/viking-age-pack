"""foldpaint.py: 허벅지 뒤 위쪽에 겹겹이 쌓인 짙은 띠를 걷어 내고, 원본 뒷모습의 가는 접힌 선 하나만 남긴다

    python3 pipeline/body/foldpaint.py <설정.json> <작업 폴더> <찍은 glb> <찍은 폴더> <지금 몸 텍스처.png> <나갈 텍스처.png> <지금 빛 지도.png> <나갈 빛 지도.png>

사용자는 이 자리를 흠으로 보았으므로 원본의 선도 line만큼만 옅게 남긴다.
원본은 안쪽에서 바깥으로 사라지는 폭 2 mm의 선인데, 게임에서는 넓은 갈색 띠와 선이 두 겹으로 보였다(사용자, 12-31: "엉덩이 바로 밑에 약간 주름"). 메시의 굴곡이 이미 그늘을 만드는데, T 자세 그림의 그늘이 텍스처에 0.6단, 각도별 빛 지도에 0.4단 더 들어 있어서 세 번 겹쳤다.
  1. 빛 지도: 높이 band 안의 그늘을 그 위와 아래의 값으로 잇는다(뒤와 양옆의 층).
  2. 텍스처: 아래쪽 뒤에서 찍은 그림(카메라 view)과 원본의 뒷모습을 같은 자리에 놓고, (원본 / 게임)만큼 되돌린다. 1에서 바뀌는 빛은 미리 셈에 넣는다. 넓은 밝기(broad보다 큰 것)는 지금 값을 지킨다.
설정 fold_paint: view 찍은 카메라, band [위, 아래, 옅어지는 폭](서 있는 자세의 높이, 게임 cm), layers 고칠 빛 지도의 층, broad(mm), soft 되돌릴 차이를 번지게 하는 폭(mm), thin 접힌 선으로 보는 폭(mm), line 원본의 선을 남기는 몫, most 한도(단), clear 수영복에서 띄우는 거리(mm), face [고치기 시작하는 각, 다 고치는 각의 코사인]. 값은 Claude가 정했다(12-31)
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import interp1d
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1)); K = 172 / 168 * 100


def main(cfg_path, work, glb, shots, tex, out, light, light_out):
    cfg = C.config(cfg_path); o = cfg["fold_paint"]; gl = J.Glb(glb); G = B.Game(gl, os.path.join(shots, "noon-%s.png" % o["view"])); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(shots, "cams.json")))[o["view"]]["feet"][2]
    pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; A, bA, hA, mm = B.original(cfg, pics, work, B.VIEW["180"], G, VW.rise_of(glb)); A = A.astype(float)
    limb = next(p for p in gl.prims if p["name"] == "limb"); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); X = G.X["limb"]; bone = lambda n: np.array(G.d["bones"][n.replace(".", "_") if n.replace(".", "_") in G.d["bones"] else n]).reshape(3, 4)[:, 3]; part = G.part(gl, limb, X, bone); hip = bone("hips"); hi, lo, fade = o["band"]
    fn = np.cross(X[limb["tri"][:, 1]] - X[limb["tri"][:, 0]], X[limb["tri"][:, 2]] - X[limb["tri"][:, 0]]); vn = np.zeros_like(X); [np.add.at(vn, limb["tri"][:, i], fn) for i in range(3)]; key = np.unique(np.round(limb["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); s = np.zeros((key.max() + 1, 3)); np.add.at(s, key, vn); vn = s[key]

    def lay(N):          # N x N 텍스처에서 뒤를 보는 다리의 화소: 자리, 높이(cm), 화면의 자리, 뒤를 보는 정도
        (r, c), k, w = BP.texels(uv, limb["tri"], N); t = limb["tri"][k]; P = (X[t] * w[..., None]).sum(1); n = (vn[t] * w[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12; h = (P[:, 1] - G.ground) * 100; leg = ~np.isin(np.median(part[t], 1), (1, 2)); i = np.flatnonzero(leg & (h < hi + 12) & (h > lo - 12)); return r[i], c[i], P[i], h[i], n[i]

    ease = lambda h: st((hi + fade - h) / fade) * st((h - lo + fade) / fade)
    im = np.asarray(Image.open(light).convert("RGB")).astype(float); n = im.shape[1]; V = (im.reshape(-1, n, n, 3) - 128) / 127 * 2; W = V.copy(); r, c, P, h, nn = lay(n); d = P - hip; right = np.array(G.c[:, 0]); x = d @ right * 100; back = d @ G.c[:, 2] * 100; leg = np.sign(x); ang = np.degrees(np.arctan2(x - leg * 8, back + 1)); use = np.abs(ang) < 150
    for z in o["layers"]:          # 다리마다 (각도, 높이)의 칸에 펼쳐서, band의 위와 아래를 곧게 잇는다
        for sg in (-1, 1):
            i = np.flatnonzero(use & (leg == sg)); a, b = ((ang[i] + 150) / 6).astype(int), ((h[i] - lo + 12) / .5).astype(int); H = int((hi - lo + 24) / .5) + 1; M = np.zeros((51, H, 4)); np.add.at(M, (a, b), np.c_[V[z][r[i], c[i]], np.ones(len(i))]); M = np.stack([nd.gaussian_filter(M[..., e], (1., 1.)) for e in range(4)], -1); v = M[..., :3] / np.maximum(M[..., 3:], 1e-3); e = nd.distance_transform_edt(M[..., 3] < .05, return_distances=False, return_indices=True); v = v[e[0], e[1]]; y = np.arange(H) * .5 + lo - 12
            j0, j1 = np.abs(y - lo + fade / 2).argmin(), np.abs(y - hi - fade / 2).argmin(); f = np.clip((y - y[j0]) / (y[j1] - y[j0]), 0, 1)[None, :, None]; line = v[:, j0:j0 + 1] * (1 - f) + v[:, j1:j1 + 1] * f; D = np.maximum(line - v, 0); p = [(ang[i] + 150) / 6 - .5, (h[i] - lo + 12) / .5 - .5]; g = np.stack([nd.map_coordinates(D[..., e], p, order=1, mode="nearest") for e in range(3)], -1); W[z][r[i], c[i]] += g * (ease(h[i]) * st((150 - np.abs(ang[i])) / 40))[:, None]
    on = np.zeros((n, n), bool); (r0, c0), _, _ = BP.texels(uv, limb["tri"], n); on[r0, c0] = True; e = nd.distance_transform_edt(~on, return_indices=True); pad = (e[0] > 0) & (e[0] < 4)
    for z in o["layers"]: W[z][pad] = W[z][e[1][0][pad], e[1][1][pad]]
    new = np.clip(np.round(W * 127 / 2 + 128), 0, 255).astype(np.uint8); Image.fromarray(new.reshape(-1, n, 3)).save(light_out); print("빛 지도의 그늘을 걷음: 가장 많이 %.2f단" % np.abs(W - V).max())

    tx = np.asarray(Image.open(tex).convert("RGB")).astype(float); N = len(tx); r, c, P, h, nn = lay(N); p, z = G.project(P); at = [p[:, 1], p[:, 0]]; here = np.where(G.z > 1e3, 1e3, G.z); seen = np.abs(z - nd.map_coordinates(here, at, order=0, mode="nearest")) < .006; eye = G.c[:, 3] - P; eye /= np.linalg.norm(eye, axis=1, keepdims=True); face = (nn * eye).sum(1); u = lambda F: np.stack([nd.map_coordinates(F[..., b], at, order=1, mode="nearest") for b in range(3)], -1)
    q2 = [(uv[:, 1] * n - .5), (uv[:, 0] * n - .5)]; gain = np.zeros((*G.z.shape, 3)); cnt = np.zeros(G.z.shape); dl = (W - V)[5][np.clip(r * n // N, 0, n - 1), np.clip(c * n // N, 0, n - 1)]; yi, xi = np.round(p[:, 1]).astype(int), np.round(p[:, 0]).astype(int); ok = seen & (yi >= 0) & (yi < G.h) & (xi >= 0) & (xi < G.w); np.add.at(gain, (yi[ok], xi[ok]), dl[ok]); np.add.at(cnt, (yi[ok], xi[ok]), 1.); sm = lambda a: nd.gaussian_filter(a, 1.5); gain = np.stack([sm(gain[..., b]) for b in range(3)], -1) / np.maximum(sm(cnt), 1e-3)[..., None]
    lg = lambda I: np.log2(np.maximum(B.lin(I / 255.), 2e-3)); LA, LG = lg(A), lg(G.im.astype(float)) + gain; blue = lambda I: I[..., 2].astype(float) > I[..., 0].astype(float) - 6; white = A.min(-1) > 225; ar = np.isin(G.real, (1, 2)); skin = (G.z < 1e3) & ~blue(A) & ~blue(G.im) & ~white & ~ar; skin = nd.binary_erosion(skin, iterations=max(1, int(o["clear"] * mm))); m = skin.astype(float)
    blur = lambda I, s: np.stack([nd.gaussian_filter(I[..., b] * m, s * mm) for b in range(3)], -1) / np.maximum(nd.gaussian_filter(m, s * mm), 1e-3)[..., None]; wideA = blur(LA, o["thin"]); LA = wideA + (LA - wideA) * o["line"]; D = LA - LG; D = np.where(m[..., None] > 0, D, 0); D = blur(D, o["soft"]) - blur(D, o["broad"]) * o.get("keep", 1.); D = np.clip(D, -o["most"], o["most"]); e = nd.distance_transform_edt(m < .5, return_distances=False, return_indices=True); rim = st(nd.gaussian_filter(m, 1.5 * mm) * 2 - 1); D = D[e[0], e[1]]
    g = u(D) * (seen * ease(h) * st((face - o["face"][0]) / (o["face"][1] - o["face"][0])) * nd.map_coordinates(rim, at, order=1, mode="nearest"))[:, None]; F = np.zeros((N, N, 4)); F[r, c] = np.c_[g, np.ones(len(g))]; F = nd.gaussian_filter(F, (.8, .8, 0)); g = (F[..., :3] / np.maximum(F[..., 3:], 1e-3))[r, c]; v = tx[r, c]; suit = v[:, 2] > v[:, 0] - 4; v2 = B.srgb(np.clip(B.lin(v / 255.) * 2 ** (g * (~suit)[:, None]), 0, 1)) * 255; new = tx.copy(); new[r, c] = v2
    on = np.zeros((N, N), bool); (r0, c0), _, _ = BP.texels(uv, limb["tri"], N); on[r0, c0] = True; hit = np.zeros((N, N), bool); hit[r, c] = np.abs(g).max(1) > .004; e = nd.distance_transform_edt(~on, return_indices=True); pad = (e[0] > 0) & (e[0] < 8) & hit[tuple(e[1])]; new[pad] = new[tuple(e[1][:, pad])]
    Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out); print("텍스처를 고침: 화소 %d개, %.2f~%.2f단, 저장 %s" % (hit.sum(), g.min(), g.max(), out))


if __name__ == "__main__": main(*sys.argv[1:9])
