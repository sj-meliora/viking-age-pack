"""facedetail.py: 얼굴의 한쪽 살에, 원본(도는 영상)에서 그쪽을 보고 읽은 가는 결을 옮긴 살 텍스처를 따로 만든다.

    MODELS=<폴더> python3 pipeline/body/facedetail.py <설정.json> <모델.glb> <찍은 폴더> <지금 살 텍스처.png> <나갈 png>

0.1.102의 오른쪽 살은 왼쪽을 뒤집어 옮긴 색에 정면 사진에서 보이는 자리만 남긴 것이라, 오른쪽 영상을 보고 칠한 적이 없었다. 원본의 오른쪽은 왼쪽의 거울이 아니어서 눈썹, 눈둘레, 코 옆의 음영이 다르다.
- facescore.py와 같은 카메라로 찍은 그림에 영상의 장을 얼굴의 특징점으로 맞춰 휜다. 넓은 명암(band의 큰 쪽보다 넓은 것)은 게임의 것을 두고 가는 결의 차이만 뽑아, 텍스처의 화소마다 곱할 값으로 바꾼다.
- 볼과 이마에서는 점을 옮기지 않는다(사용자가 점 없는 살을 원한다): 짙은 점을 메우고(spot), band의 작은 쪽보다 가는 결은 버리거나 pore의 한계 안에서만 옮긴다. 게임의 텍스처에 있던 점은 함께 지워진다.
- 눈알과 속눈썹이 비치는 자리(눈구멍에서 lash 안)는 옮기지 않는다.
설정: face_detail = {views 각도와 몫, side 옮길 쪽(-1 오른쪽, 1 왼쪽, 0 양쪽), mid 얼굴의 가운데(m), fade [가운데에서 이만큼 넘어간 곳에서 0, 이만큼 들어온 곳에서 1](mm), band [가는 쪽, 넓은 쪽](mm), spot 메울 점의 반지름(mm), lash (mm), limit 곱하는 값의 한계(log), gain 옮기는 몫, pore [고운 살결을 옮기는 몫, 밝기(L)의 한계], skip 옮기지 않는 자리(귀), split 참이면 각도의 부호와 같은 쪽의 살에만 옮긴다(side가 0일 때)}
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import Delaunay
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F

EYE = [[33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246], [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]]
FINE = [([[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]], 3), ([[2, 98, 327, 64, 294, 129, 358, 48, 278, 4]], 2), ([[61, 291, 0, 17, 37, 267, 84, 314, 39, 269, 181, 405]], 3), (EYE, 6)]     # 가는 결까지 그대로 옮기는 곳: 눈썹, 콧방울, 입, 눈둘레
LAB = lambda x: cv2.cvtColor(x, cv2.COLOR_RGB2LAB).astype(float)
RGB = lambda x: cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)


def warp(im, src, dst):
    """im에서 src의 자리에 있는 것을 dst의 자리로. 특징점으로 나눈 세모마다 옮긴다"""
    H, W = im.shape[:2]; e = np.array([[0, 0], [W / 2, 0], [W - 1, 0], [0, H / 2], [W - 1, H / 2], [0, H - 1], [W / 2, H - 1], [W - 1, H - 1]], float); s, d = np.r_[src, e], np.r_[dst, e]; t = Delaunay(d); yy, xx = np.mgrid[:H, :W]; q = np.c_[xx.ravel(), yy.ravel()].astype(float)
    f = np.maximum(t.find_simplex(q), 0); M = t.transform[f]; b = np.einsum("nij,nj->ni", M[:, :2], q - M[:, 2]); m = (s[t.simplices[f]] * np.c_[b, 1 - b.sum(1)][..., None]).sum(1).reshape(H, W, 2).astype(np.float32); return cv2.remap(im, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def region(p, sets, grow, shape):
    h = np.zeros(shape, np.uint8)
    for q in sets: cv2.fillConvexPoly(h, cv2.convexHull(p[q].astype(np.int32)), 1)
    return nd.distance_transform_edt(h == 0) <= grow


def gains(T, S, a, b, mm):
    """원본의 장 a와 게임의 그림 b(같은 자리) → 게임의 색에 곱할 값(선형, log)과 믿는 곳"""
    pa = T.points(a); pb = T.points(b, pa); face = lambda im, p: F.head(T, im, p)["face"]; a2 = warp(a, pa, pb); f = face(b, pb) & (warp((face(a, pa) * 255).astype(np.uint8)[..., None].repeat(3, 2), pa, pb)[..., 0] > 127)
    f &= ~region(pb, EYE, S["lash"] * mm, f.shape); f = nd.binary_erosion(f, iterations=2); fine = np.zeros(f.shape, bool)
    for s, g in FINE: fine |= region(pb, s, g * mm, f.shape)
    fine = nd.gaussian_filter(fine.astype(float), 1.0 * mm)[..., None]; la, lb = LAB(a2), LAB(b); r = int(round(S["spot"] * mm)); k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)); ca = la.copy(); shut = cv2.morphologyEx(la[..., 0].astype(np.float32), cv2.MORPH_CLOSE, k); spot = nd.gaussian_filter(np.clip((shut - la[..., 0] - 3) / 6, 0, 1), .5 * mm)
    med = np.stack([cv2.medianBlur(np.clip(la[..., i], 0, 255).astype(np.uint8), 4 * r + 1) for i in range(3)], -1).astype(float); ca += (med - la) * np.clip(spot * 2, 0, 1)[..., None]; lo = lambda x, s: nd.gaussian_filter(x * f[..., None], (s, s, 0)) / np.maximum(nd.gaussian_filter(f.astype(float), s), .02)[..., None]
    plain = lo(ca, S["band"][0] * mm) - lo(lb, S["band"][0] * mm)
    if S.get("pore"):                                                             # 고운 살결: 점을 메운 원본에서 밝기만, 정한 크기 안에서 옮긴다. 게임의 살결은 그만큼 물러난다
        h = lambda c: (c - lo(c, S["band"][0] * mm))[..., 0]; plain[..., 0] += np.clip(h(ca), -S["pore"][1] * .6, S["pore"][1]) * S["pore"][0] - h(lb)
    d = (la - lb) * fine + plain * (1 - fine); d -= lo(d, S["band"][1] * mm); g = np.log(F.lin(RGB(lb + d)) + .004) - np.log(F.lin(RGB(lb)) + .004); g = np.clip(g, -S["limit"], S["limit"]); broad = nd.gaussian_filter(g, (1.0 * mm, 1.0 * mm, 0)); return broad, g - broad, f


def main(cfg, glb, shots, tex, dest):
    cfg = json.load(open(cfg)); S = cfg["face_detail"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); base = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = base.shape[0]
    order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); X = np.concatenate([pr[k]["v"] for k in order])
    c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1]); sel = np.nonzero((part == order.index("skin")) & ~eye)[0]; tools = common.GL(n, n, 1); tx = texels(tools, uv[sel], n); t, w = tx; yy, xx = np.nonzero(t >= 0); x = np.zeros(t.shape); x[yy, xx] = (X[tri[sel][t[yy, xx]], 0] * w[yy, xx]).sum(1); num, den, numh, denh = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n, 3)), np.zeros((n, n))
    for k, share in S["views"].items():
        q = cam[k]; p = V.P[q["video"]][q["frame"]]; a = V.image(q["video"], q["frame"]); png = os.path.join(shots, "noon-%s.png" % k); im = np.asarray(Image.open(png).convert("RGB")); M = np.array([[1, 0, p[4] - im.shape[1] / 2], [0, 1, p[5] - im.shape[0] / 2]], float); g, gh, f = gains(T, S, a, cv2.warpAffine(im, M, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE), p[3])
        z = ingame.Shot(png); Q = z.project(np.concatenate([z.pose(names, inv, pr[i]) for i in order])); Q[:, :2] = Q[:, :2] @ M[:, :2].T + M[:, 2]; gl = common.GL(a.shape[1], a.shape[0]); C, W = ingame.view(gl, Q, tri, uv, np.zeros(len(tri), int), sel, tx, g, 1 / p[3]); CH, _ = ingame.view(gl, Q, tri, uv, np.zeros(len(tri), int), sel, tx, gh, 1 / p[3]); K, _ = ingame.view(gl, Q, tri, uv, np.zeros(len(tri), int), sel, tx, np.repeat(nd.gaussian_filter(nd.binary_erosion(f, iterations=2).astype(float), 1.5)[..., None], 3, 2), 1 / p[3])
        W = W ** 2 * np.clip(K[..., 0], 0, 1) * share
        if S.get("split") and k != "y0":     # 오른쪽 영상은 오른쪽 살에만, 왼쪽 영상은 왼쪽 살에만 쓴다. 두 영상은 서로 달라서 가운데에서 섞으면 결이 겹쳐 흐려진다
            r = np.clip(((x - S["mid"]) * 1000 * (-1 if k.startswith("y-") else 1) - S["fade"][0]) / (S["fade"][1] - S["fade"][0]), 0, 1); W = W * r * r * (3 - 2 * r)
        if S.get("skip"):                                                         # 옮기지 않는 자리(귀): 텍스처의 [가운데 u, v, 반지름 u, v](화소)
            for e in S["skip"]: W = W * np.clip((np.hypot((np.arange(n) - e[0]) / e[2], ((np.arange(n) - e[1]) / e[3])[:, None]) - 1) / .25, 0, 1)
        num += C * W[..., None]; den += W; wh = W ** 4; numh += CH * wh[..., None]; denh += wh; print("%s: 옮길 화소 %d개, 밝기의 변화(가운데 80%%) %.2f~%.2f" % (k, (W > .1).sum(), *np.percentile(C[W > .1].mean(-1), [10, 90])))
    if S["side"]: s = (x - S["mid"]) * 1000 * S["side"]; r = np.clip((s - S["fade"][0]) / (S["fade"][1] - S["fade"][0]), 0, 1); side = np.where(t >= 0, r * r * (3 - 2 * r), 0)
    else: side = (t >= 0).astype(float)
    G = (num / (den + .12)[..., None] + numh / (denh + .0002)[..., None] * np.clip(den / .12, 0, 1)[..., None]) * side[..., None]                # 가는 결은 가장 바로 본 장에서만 가져온다. 여러 장을 섞으면 흐려진다
    new = F.lin(base[..., :3]) * np.exp(G * S["gain"]); new = np.where(new > .0031308, 1.055 * np.maximum(new, 1e-9) ** (1 / 2.4) - .055, 12.92 * new); out = base.copy(); out[..., :3] = np.clip(np.where(np.abs(G).max(-1, keepdims=True) > 1e-4, new * 255 + .5, base[..., :3]), 0, 255).astype(np.uint8); Image.fromarray(out).save(dest)
    ch = np.abs(out[..., :3].astype(int) - base[..., :3]).max(-1); print("저장 %s: 바뀐 화소 %d개, 바뀐 양의 95%% %d/255" % (dest, (ch > 0).sum(), np.percentile(ch[ch > 0], 95)))


if __name__ == "__main__": main(*sys.argv[1:6])
