"""foldpaint.py: 허벅지 뒤 위쪽에 겹겹이 쌓인 짙은 띠를 걷어 내고, 가는 접힌 선만 옅게 남긴다

    python3 pipeline/body/foldpaint.py <설정.json> <작업 폴더> <찍은 glb> <찍은 폴더> <지금 몸 텍스처.png> <나갈 텍스처.png> <지금 빛 지도.png> <나갈 빛 지도.png>

사용자는 이 자리를 두 번 흠으로 보았으므로 접힌 선은 남기지 않고, 원본에도 있는 둥근 그늘만 부드럽게 남긴다.
원본은 안쪽에서 바깥으로 사라지는 폭 2 mm의 선인데, 게임에서는 넓은 갈색 띠와 선이 두 겹으로 보였다(사용자, 12-31: "엉덩이 바로 밑에 약간 주름"). 메시의 굴곡이 이미 그늘을 만드는데, T 자세 그림의 그늘이 텍스처에 0.6단, 각도별 빛 지도에 0.4단 더 들어 있어서 세 번 겹쳤다.
  1. 빛 지도: 높이 band 안의 그늘을 그 위와 아래의 값으로 잇는다(뒤와 양옆의 층).
  2. 텍스처: 접힌 선과 얼룩을 둘레의 넓은 살빛 쪽으로 편다. 처음에는 원본의 그림과 게임의 그림을 겹쳐 (원본 / 게임)만큼 되돌렸는데, 원본에 없는 붉은 가로줄과 누런 얼룩이 생겼다(사용자, 12-31 밤: "양쪽 허벅지 뒤에 가로로 붉은 줄").
설정 fold_paint: view 찍은 카메라, band [위, 아래, 옅어지는 폭](서 있는 자세의 높이, 게임 cm), layers 고칠 빛 지도의 층, skin 텍스처를 펴는 값: band 텍스처의 [위, 아래, 옅어지는 폭](cm. 넓게 옅어지게 해서 엉덩이와 허벅지의 둥근 명암이 뚝 끊기지 않게 한다), fine 고운 살결로 보는 크기(mm), wide 넓은 살빛을 재는 크기(mm), odd 이만큼 다르면 얼룩으로 보고 넓은 살빛에서 뺀다(단), soft와 shade 엉덩이 밑의 둥근 그늘을 푸는 폭(mm)과 남기는 몫(밝기만, 좌우를 평균해서), grain 고운 살결이 둘레와 다를 수 있는 가장 큰 정도(단. 이보다 또렷한 가는 선은 깎는다), clear 수영복에서 띄우는 거리(mm), round [고치는 각도, 끝나는 각도](뒤가 0도)). 값은 Claude가 정했다.
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import interp1d
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1)); K = 172 / 168 * 100


def main(cfg_path, work, glb, shots, tex, out, light, light_out):
    cfg = C.config(cfg_path); o = cfg["fold_paint"]; gl = J.Glb(glb); G = B.Game(gl, os.path.join(shots, "noon-%s.png" % o["view"])); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(shots, "cams.json")))[o["view"]]["feet"][2]
    limb = next(p for p in gl.prims if p["name"] == "limb"); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); X = G.X["limb"]; bone = lambda n: np.array(G.d["bones"][n.replace(".", "_") if n.replace(".", "_") in G.d["bones"] else n]).reshape(3, 4)[:, 3]; part = G.part(gl, limb, X, bone); hip = bone("hips"); hi, lo, fade = o["band"]
    fn = np.cross(X[limb["tri"][:, 1]] - X[limb["tri"][:, 0]], X[limb["tri"][:, 2]] - X[limb["tri"][:, 0]]); vn = np.zeros_like(X); [np.add.at(vn, limb["tri"][:, i], fn) for i in range(3)]; key = np.unique(np.round(limb["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); s = np.zeros((key.max() + 1, 3)); np.add.at(s, key, vn); vn = s[key]

    J_ = np.array([any(a in n for a in ("arm", "hand", "thumb", "index", "middle", "ring", "little", "pinky", "finger", "wrist")) for n in gl.jname]); arm = (limb["w"] * J_[limb["j"]]).sum(1) > .3      # 손이 같은 높이에 있다: 팔과 손은 고치지 않는다

    def lay(N):          # N x N 텍스처에서 뒤를 보는 다리의 화소: 자리, 높이(cm), 화면의 자리, 뒤를 보는 정도
        (r, c), k, w = BP.texels(uv, limb["tri"], N); t = limb["tri"][k]; P = (X[t] * w[..., None]).sum(1); n = (vn[t] * w[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12; h = (P[:, 1] - G.ground) * 100; leg = ~np.isin(np.median(part[t], 1), (1, 2)) & ~arm[t].any(1); i = np.flatnonzero(leg & (h < hi + 12) & (h > lo - 12)); return r[i], c[i], P[i], h[i], n[i]

    ease = lambda h: st((hi + fade - h) / fade) * st((h - lo + fade) / fade)
    im = np.asarray(Image.open(light).convert("RGB")).astype(float); n = im.shape[1]; V = (im.reshape(-1, n, n, 3) - 128) / 127 * 2; W = V.copy(); r, c, P, h, nn = lay(n); d = P - hip; right = np.array(G.c[:, 0]); x = d @ right * 100; back = d @ G.c[:, 2] * 100; leg = np.sign(x); ang = np.degrees(np.arctan2(x - leg * 8, back + 1)); use = np.abs(ang) < 150
    for z in o["layers"]:          # 다리마다 (각도, 높이)의 칸에 펼쳐서, band의 위와 아래를 곧게 잇는다
        for sg in (-1, 1):
            i = np.flatnonzero(use & (leg == sg)); a, b = ((ang[i] + 150) / 6).astype(int), ((h[i] - lo + 12) / .5).astype(int); H = int((hi - lo + 24) / .5) + 1; M = np.zeros((51, H, 4)); np.add.at(M, (a, b), np.c_[V[z][r[i], c[i]], np.ones(len(i))]); M = np.stack([nd.gaussian_filter(M[..., e], (1., 1.)) for e in range(4)], -1); v = M[..., :3] / np.maximum(M[..., 3:], 1e-3); e = nd.distance_transform_edt(M[..., 3] < .05, return_distances=False, return_indices=True); v = v[e[0], e[1]]; y = np.arange(H) * .5 + lo - 12
            j0, j1 = np.abs(y - lo + fade / 2).argmin(), np.abs(y - hi - fade / 2).argmin(); f = np.clip((y - y[j0]) / (y[j1] - y[j0]), 0, 1)[None, :, None]; line = v[:, j0:j0 + 1] * (1 - f) + v[:, j1:j1 + 1] * f; D = np.maximum(line - v, 0); p = [(ang[i] + 150) / 6 - .5, (h[i] - lo + 12) / .5 - .5]; g = np.stack([nd.map_coordinates(D[..., e], p, order=1, mode="nearest") for e in range(3)], -1); W[z][r[i], c[i]] += g * (ease(h[i]) * st((150 - np.abs(ang[i])) / 40))[:, None]
    on = np.zeros((n, n), bool); (r0, c0), _, _ = BP.texels(uv, limb["tri"], n); on[r0, c0] = True; e = nd.distance_transform_edt(~on, return_indices=True); pad = (e[0] > 0) & (e[0] < 4)
    for z in o["layers"]: W[z][pad] = W[z][e[1][0][pad], e[1][1][pad]]
    new = np.clip(np.round(W * 127 / 2 + 128), 0, 255).astype(np.uint8); Image.fromarray(new.reshape(-1, n, 3)).save(light_out); print("빛 지도의 그늘을 걷음: 가장 많이 %.2f단" % np.abs(W - V).max())

    # 텍스처: 다리마다 (각도, 높이)로 편 판에서, 접힌 선과 얼룩(중간 크기의 명암)을 둘레의 넓은 살빛 쪽으로 편다. 고운 살결은 그대로 둔다
    q = o["skin"]; hi, lo, fade = q["band"]; tx = np.asarray(Image.open(tex).convert("RGB")).astype(float); N = len(tx); r, c, P, h, nn = lay(N); d = P - hip; x = d @ right * 100; back = d @ G.c[:, 2] * 100; leg = np.sign(x); ang = np.degrees(np.arctan2(x - leg * 8, back + 1)); v = tx[r, c]; lv = np.log2(np.maximum(B.lin(v / 255.), 2e-3)); suit = v[:, 2] > v[:, 0] - 4; g = np.zeros((len(r), 3))
    cm = [np.pi / 180 * 8 * 1., .1]; blur = lambda I, w, mm: np.stack([nd.gaussian_filter(I[..., e] * w, (mm / 10 / cm[0], mm / 10 / cm[1])) for e in range(I.shape[2])], -1) / np.maximum(nd.gaussian_filter(w, (mm / 10 / cm[0], mm / 10 / cm[1])), 1e-6)[..., None]; two = []
    for sg in (-1, 1):
        i = np.flatnonzero((leg == sg) & (np.abs(ang) < 150)); a, b = ((ang[i] + 150) / 1.).astype(int), ((h[i] - lo + 12) / .1).astype(int); S = (301, int((hi - lo + 24) / .1) + 1); bad = np.bincount(a * S[1] + b, suit[i], S[0] * S[1]).reshape(S) > 0; M = np.zeros(S + (4,)); np.add.at(M, (a, b), np.c_[lv[i], np.ones(len(i))])
        far = nd.distance_transform_edt(~bad, sampling=cm) * 10; M[far < q["clear"]] = 0; m = M[..., 3:] > 0; M = np.where(m, M / np.maximum(M[..., 3:], 1e-9), 0); w = m[..., 0].astype(float); mid = blur(M[..., :3], w, q["fine"]); wide = blur(M[..., :3], w, q["wide"])
        for _ in range(4): w2 = w * np.exp(-(np.abs(mid - wide).max(-1) / q["odd"]) ** 2); wide = blur(M[..., :3], w2, q["wide"])      # 접힌 선과 얼룩은 넓은 살빛을 셈할 때 뺀다
        two.append([i, far, mid, wide, ((blur(M[..., :3], w, q["soft"]) - wide) @ np.array([.2126, .7152, .0722]))[::sg], nd.gaussian_filter(w, 3)[::sg]])
    sh = (two[0][4] * two[0][5] + two[1][4] * two[1][5]) / np.maximum(two[0][5] + two[1][5], 1e-3)                                      # 엉덩이 밑의 둥근 그늘: 밝기만, 두 다리의 평균으로(좌우가 같게) 남긴다
    for sg, (i, far, mid, wide, _, _) in zip((-1, 1), two):
        D = wide + q["shade"] * sh[::sg][..., None] - mid; at = [(ang[i] + 150) - .5, (h[i] - lo + 12) / .1 - .5]; e, u0 = (np.stack([nd.map_coordinates(I[..., u], at, order=1, mode="nearest") for u in range(3)], -1) for I in (D, mid)); t = lv[i] - u0; e += np.clip(t, -q["grain"], q["grain"]) - t      # 살결보다 또렷한 가는 선은 살결만큼만 남긴다
        f = nd.map_coordinates(far, at, order=1, mode="nearest"); g[i] = e * (ease(h[i]) * st((f - q["clear"]) / 5) * st((q["round"][1] - np.abs(ang[i])) / (q["round"][1] - q["round"][0])))[:, None]
    new = tx.copy(); new[r, c] = B.srgb(np.clip(B.lin(v / 255.) * 2 ** (g * (~suit)[:, None]), 0, 1)) * 255
    on = np.zeros((N, N), bool); (r0, c0), _, _ = BP.texels(uv, limb["tri"], N); on[r0, c0] = True; hit = np.zeros((N, N), bool); hit[r, c] = np.abs(g).max(1) > .004; e = nd.distance_transform_edt(~on, return_indices=True); pad = (e[0] > 0) & (e[0] < 8) & hit[tuple(e[1])]; new[pad] = new[tuple(e[1][:, pad])]
    Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out); print("텍스처를 고침: 화소 %d개, %.2f~%.2f단, 저장 %s" % (hit.sum(), g.min(), g.max(), out))


if __name__ == "__main__": main(*sys.argv[1:9])
