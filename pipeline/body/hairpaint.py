"""hairpaint.py: 머리띠 앞의 머리카락(살 텍스처에 그려진 것)을 원본 영상에서 다시 옮긴다.

    MODELS=<폴더> python3 pipeline/body/hairpaint.py <설정.json> <모델.glb> <찍은 폴더> <지금 살 텍스처.png> <나갈 png> [again]

사용자: "정면 사진을 잘 보다보니 원본에 비해 모델의 헤어라인이 살짝 더 넓고 이게 인상에 미치는 영향이 크네"(12-28). 정수리 쪽은 hairline.py로 맞췄지만 관자놀이의 위 모서리에서는 이마가 4~6 mm 넓었고,
띠와 이마 사이의 머리카락이 원본의 밝은 금발보다 짙은 갈색이었다. UV를 옮기는 것으로는 머리카락의 색과 결을 만들 수 없어서 그림을 옮긴다.
- facescore.py와 같은 카메라로 찍은 그림에, 영상의 장을 눈썹과 눈의 자리로 맞춰 겹친다(머리선은 두 그림이 서로 달라서 기준으로 쓰지 않는다).
- 머리카락과 그 앞 fade(mm)까지, 게임의 색이 영상의 색이 되도록 텍스처에 비를 곱한다. 텍스처의 화소마다 가장 바로 본 장의 것을 쓴다(여러 장을 고르게 섞으면 결이 흐려진다).
- 셰이더는 살 텍스처의 네 번째 채널로 머리카락을 가린다(반사와 채도가 다르다). 영상에서 머리카락인 곳에 맞춰 이 채널도 고친다. 그러면 색이 조금 달라지므로 다시 찍어서 again으로 한 번 더 한다. again은 결은 두고 넓은 색만 고친다.
- 처음에는 지금 텍스처의 결을 흐려서 지운 뒤에 영상의 결을 옮긴다. 지우지 않으면 화소 하나만 어긋나도 짙은 가닥 옆이 허옇게 탄다.
설정: hair_paint = {views 각도와 몫([처음, 다시]로 따로 줄 수 있다. 처음에 y0의 몫을 크게 주면 관자놀이의 머리선까지 정면의 것을 따른다), box 텍스처에서 고칠 자리[u0, u1, v0, v1](화소), skip 빼는 자리(귀)[가운데 u, v, 반지름 u, v], fade 머리선에서 이마 쪽으로 옅어지는 폭(mm), near 자리를 맞출 때 특징점의 몫이 줄어드는 거리(mm), limit 곱하는 값의 한계(log), blur [지금의 결을 지우는 폭(mm), 텍스처의 화소], sharp 결을 미리 또렷하게 하는 [몫, 결의 폭(화소), 밝기의 한계(log)], under 띠 밑으로 잇는 폭(화소), mid 얼굴의 가운데(m), core 두 귀 사이의 깊이(m), near_view [처음, 다시] 장을 고르는 폭(도), side_fade(mm)}
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F

FIRM = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46, 300, 293, 334, 296, 336, 285, 295, 282, 283, 276, 33, 133, 159, 145, 263, 362, 386, 374, 168, 6, 197, 9, 8]     # 눈썹, 눈, 미간


def lay(a, pa, pb, near):
    """영상의 장 a를 게임의 그림에 겹친다: 화소마다 가까운 특징점이 벗어난 만큼 옮긴 자리를 읽는 지도"""
    H, W = a.shape[:2]; yy, xx = np.mgrid[:H, :W].astype(np.float32); d = pa[FIRM] - pb[FIRM]; w = np.zeros((H, W)); u = np.zeros((H, W, 2))
    for (x, y), e in zip(pb[FIRM], d): k = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * near * near)) + 1e-6; w += k; u += k[..., None] * e
    u /= w[..., None]; return (xx + u[..., 0]).astype(np.float32), (yy + u[..., 1]).astype(np.float32)


def blur(c, m, sig):
    """m 안의 값만으로 흐린다"""
    w = nd.gaussian_filter(m.astype(float), sig); return nd.gaussian_filter(c * m[..., None], (sig, sig, 0)) / np.maximum(w, 1e-4)[..., None]


def main(cfg, glb, shots, tex, dest, again=""):
    cfg = json.load(open(cfg)); S = cfg["hair_paint"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); base = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = base.shape[0]
    order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); X = np.concatenate([pr[k]["v"] for k in order])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1])
    sel = np.nonzero((part == order.index("skin")) & ~eye)[0]; t, w = texels(common.GL(n, n, 1), uv[sel], n); box = S["box"]; u0, u1, v0, v1 = max(box[0] - 70, 0), min(box[1] + 70, n), max(box[2] - 70, 0), min(box[3] + 70, n); cut = np.s_[v0:v1, u0:u1]; whole = base; base = base[cut].copy()          # 고칠 자리만 떼어 셈한다(메모리)
    t, w = t[cut].copy(), w[cut].copy(); tx = t, w; n = t.shape; yy, xx = np.nonzero(t >= 0); x = np.zeros(t.shape); x[yy, xx] = (X[tri[sel][t[yy, xx]], 0] * w[yy, xx]).sum(1); z = np.zeros(t.shape); z[yy, xx] = (X[tri[sel][t[yy, xx]], 2] * w[yy, xx]).sum(1); az = np.degrees(np.arctan2(x - S["mid"], z - S["core"]))          # 머리의 가운데(두 귀 사이)에서 본 방향
    G, HA, den, all_ = np.zeros(n + (3,)), np.zeros(n), np.zeros(n), np.zeros(n); Z = np.zeros(n); kind = np.zeros(len(tri), int)
    for k, share in S["views"].items():
        share = share[1 if again else 0] if isinstance(share, list) else share
        if not share: continue
        q = cam[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3]; a = V.image(q["video"], q["frame"]); png = os.path.join(shots, "noon-%s.png" % k); im = np.asarray(Image.open(png).convert("RGB")); M = np.array([[1, 0, p[4] - im.shape[1] / 2], [0, 1, p[5] - im.shape[0] / 2]], float); b = cv2.warpAffine(im, M, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        pa = T.points(a); pb = T.points(b, pa); mx, my = lay(a, pa, pb, S["near"] * mm); ha, hb = F.head(T, a, pa), F.head(T, b, pb); put = lambda m: cv2.remap(m.astype(np.float32), mx, my, cv2.INTER_LINEAR)
        a2 = cv2.remap(a, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE); lab_, k_ = nd.label(ha["hair"]); big = np.r_[False, nd.sum(ha["hair"], lab_, range(1, k_ + 1)) > (10 * mm) ** 2]; hair, face, band = put(big[lab_]), put(ha["face"]), put(ha["band"])
        good = (hair + face > .6) & (nd.distance_transform_edt(band < .5) > 1.6 * mm) & (nd.distance_transform_edt(~hb["band"]) > 1.6 * mm) & hb["all"]                                  # 두 그림 모두에서 띠가 아닌 머리
        inside = nd.distance_transform_edt(hair < .5) / mm; zone = np.clip(1 - inside / S["fade"], 0, 1); zone = zone * zone * (3 - 2 * zone) * nd.gaussian_filter(nd.binary_erosion(good, iterations=2).astype(float), 1.5) * good          # 머리카락에서 1, 이마 쪽으로 fade mm에서 0
        la, lb = np.log(F.lin(a2) + .004), blur(np.log(F.lin(b) + .004), good, S["blur"][0] * mm)
        if S.get("sharp") and not again: e = la - nd.gaussian_filter(la, (S["sharp"][1], S["sharp"][1], 0)); la = la + np.clip(e.mean(-1, keepdims=True) * S["sharp"][0], -S["sharp"][2], S["sharp"][2])          # 텍스처로 옮기고 다시 그리면서 흐려지는 만큼 미리 또렷하게
        g = np.clip((blur(la, good, S["blur"][0] * mm) if again else la) - lb, -S["limit"], S["limit"]); soft = nd.gaussian_filter((hair > .5).astype(float), .8 * mm)
        sh = ingame.Shot(png); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[i]) for i in order])); Q[:, :2] = Q[:, :2] @ M[:, :2].T + M[:, 2]; gl = common.GL(a.shape[1], a.shape[0]); C, W = ingame.view(gl, Q, tri, uv, kind, sel, tx, g, 1 / mm); K, _ = ingame.view(gl, Q, tri, uv, kind, sel, tx, np.stack([zone, soft, nd.gaussian_filter(nd.binary_erosion(good, iterations=2).astype(float), 1.5)], -1), 1 / mm)
        W = np.clip(W, 0, 1) ** 2 * share / (1 + ((az - float(k[1:])) / S["near_view"][1 if again else 0]) ** 8)          # 자리마다 가장 바로 본 장의 것. 고르게 섞으면 결이 흐려진다
        if k != "y0": r = np.clip(((x - S["mid"]) * 1000 * (-1 if k.startswith("y-") else 1) - S["side_fade"][0]) / (S["side_fade"][1] - S["side_fade"][0]), 0, 1); W = W * r * r * (3 - 2 * r)
        A2 = W * np.clip(K[..., 2], 0, 1); HA += np.clip(K[..., 1], 0, 1) * A2; all_ += A2; G += (C * K[..., :1]) * A2[..., None]; den += A2; Z += np.clip(K[..., 0], 0, 1) * A2; W = A2 * (K[..., 0] > .004)          # 그 자리를 보는 장은 고칠 것이 없는 장까지 모두 센다. 고칠 것이 있는 장만 세면, 옆에서 본 장에서만 머리카락 둘레로 잡힌 이마에 얼룩이 생긴다
        print("%s: 옮길 화소 %d개, 밝기의 변화(가운데 80%%) %.2f~%.2f" % (k, (W > .05).sum(), *np.percentile(C[W > .05].mean(-1), [10, 90])))
    u, v = np.meshgrid(np.arange(u0, u1), np.arange(v0, v1)); edge = np.minimum.reduce([u - box[0], box[1] - u, v - box[2], box[3] - v]); ok = np.clip(edge / 16, 0, 1)
    for e in S.get("skip", []): ok = ok * np.clip((np.hypot((u - e[0]) / e[2], (v - e[1]) / e[3]) - 1) / .25, 0, 1)
    seen = np.clip(den / 1e-9, 0, 1); seen = seen * nd.gaussian_filter((seen > .5).astype(float), 3) * ok; G = G / np.maximum(den, 1e-12)[..., None] * seen[..., None]; HA = HA / np.maximum(all_, 1e-12); known = np.clip(all_ / 1e-9, 0, 1) * ok
    src = np.log(F.lin(base[..., :3]) + .004)
    if not again: m = np.clip(seen, 0, 1); src = src + (nd.gaussian_filter(src, (S["blur"][1], S["blur"][1], 0)) - src) * (m * np.clip(Z / np.maximum(den, 1e-12), 0, 1))[..., None]          # 지금의 결은 지우고 영상의 결만 남긴다
    new = np.maximum(np.exp(src + G) - .004, 0); new = np.where(new > .0031308, 1.055 * np.maximum(new, 1e-9) ** (1 / 2.4) - .055, 12.92 * new); out = base.copy(); out[..., :3] = np.clip(np.where((seen > 1e-3)[..., None], new * 255 + .5, base[..., :3]), 0, 255).astype(np.uint8)
    old = base[..., 3].astype(float); want = 128 + 127 * HA * known; out[..., 3] = np.where(old >= 127, np.maximum(old, want), old).round().astype(np.uint8)          # 128보다 작은 값은 다른 뜻(어두운 구멍)이라 건드리지 않는다. 이마 쪽의 옅은 비탈은 그대로 둔다(색을 거기에 맞춰 두었다)
    paint = (seen > .6) & (HA > .6); d, (iy, ix) = nd.distance_transform_edt(~paint, return_indices=True); f = np.clip(1.5 - d / S["under"], 0, 1) * (known < .5) * (ok > .5) * (d > 0); f = nd.gaussian_filter(f, 1.0) * ~paint          # 띠에 가려서 안 보인 자리: 가장 가까운 머리카락의 색으로 잇는다
    far = nd.gaussian_filter(out[..., :3].astype(float) * paint[..., None], (3, 3, 0)) / np.maximum(nd.gaussian_filter(paint.astype(float), 3), 1e-4)[..., None]; out[..., :3] = (out[..., :3] + (far[iy, ix] - out[..., :3]) * f[..., None]).round().astype(np.uint8); out[..., 3] = (out[..., 3] + (255 - out[..., 3].astype(float)) * f).round().astype(np.uint8)
    whole[cut] = out; Image.fromarray(whole).save(dest); print("저장 %s: 바뀐 화소 %d개" % (dest, (np.abs(out.astype(int) - base).max(-1) > 0).sum()))


if __name__ == "__main__": main(*sys.argv[1:7])
