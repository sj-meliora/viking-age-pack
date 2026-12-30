"""photopaint.py: 눈가, 눈썹, 입술, 코밑을 정면 사진에서 살 텍스처로 바로 옮긴다.

    MODELS=<폴더> python3 pipeline/body/photopaint.py <설정.json> <모델.glb> <찍은 폴더> <지금 살 텍스처.png> <나갈 png> [again | grain]

원본의 쌍꺼풀은 맑은 선 하나이고 눈 밑이 깨끗한데, 게임의 텍스처는 여러 번 옮기면서 갈색 줄이 겹치고 얼룩이 졌다. 도는 영상은 1 mm에 2화소뿐이라서, 정면에서 보이는 자리는 같은 얼굴의 정면 사진(1 mm에 5화소)을 쓰고, 옆으로 도는 자리만 영상의 옆 장을 쓴다.
- 사진을 게임의 정면 그림에 특징점으로 겹친다. 게임의 빛은 (게임 그림 / 지금 텍스처)를 넓게 번지게 해서 얻고, 새 텍스처 = 사진 / 게임의 빛으로 셈한다. 지금 텍스처의 얼룩은 남지 않는다.
- 첫 번째만으로는 눈꺼풀이 원본보다 30% 밝았다(3D 속눈썹이 드리운 그늘을 빛으로 잘못 읽었다). 그래서 다시 찍고 again으로 한두 번 더 돌린다.
- grain은 얼굴 전체에 모공과 잔결만 옮긴다. 원본의 살결은 게임의 세 배였고, 그것이 없으면 얼굴이 인형처럼 매끈해 보인다. 색과 음영은 건드리지 않는다.
- 눈이 벌어진 곳(흰자, 눈동자)은 가장 가까운 눈꺼풀의 색으로 채워서, 눈꺼풀의 가장자리에 흰자가 묻지 않게 한다.
설정: photo_paint = {photo, side {왼쪽, 오른쪽}에 쓸 영상의 장, front [정면에서 이만큼 보이면 사진을 쓰기 시작, 다 씀], areas {이름: [특징점의 번호], 넓히는 폭(mm), 옅어지는 폭(mm)}, blend 정면과 옆을 잇는 경계를 번지게 하는 폭(텍스처의 화소. 3이면 눈썹 꼬리 옆에 세모난 자국이 남았다), near 자리를 맞출 때 특징점의 몫이 줄어드는 거리(mm), light 빛을 번지게 하는 폭(텍스처의 화소), again 다시 찍은 뒤 남은 차이를 번지게 하는 폭(텍스처의 화소), grain {band 이보다 가는 결만(텍스처의 화소), limit 결의 한계(log), spot 이보다 어두운 점은 지운다(log), gain과 side_gain 세기, rim 얼굴의 가장자리와 away 눈, 눈썹, 입에서 띄우는 거리(mm)}, scale 셈하는 배율}. fill {areas 보이지 않는 자리를 메울 곳, dark 이보다 짙으면 콧속이나 입속으로 보고 둔다(선형 밝기)}. 값은 Claude가 정했다
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
from faceturn import EYES, BROWS, LIPS

OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
NOSTRIL = [98, 97, 2, 326, 327, 294, 64, 20, 250]

ANCHOR = sorted(set(sum(EYES, []) + sum(BROWS, []) + LIPS + [98, 97, 2, 326, 327, 1, 4, 168, 6, 197, 195, 5, 78, 308, 13, 14, 82, 87, 312, 317, 226, 446, 247, 467, 30, 260, 29, 259, 27, 257, 28, 258, 56, 286, 190, 414, 110, 339, 24, 254, 23, 253, 22, 252, 26, 256, 112, 341, 130, 359]))


def lay(pa, pb, size, near):
    """게임의 그림(pb)의 화소마다 사진(pa)의 어디를 읽을지. 비례를 먼저 맞추고, 가까운 특징점이 벗어난 만큼 더 옮긴다"""
    H, W = size; A, _ = cv2.estimateAffinePartial2D(pb[ANCHOR].astype(np.float32), pa[ANCHOR].astype(np.float32), method=cv2.LMEDS); q = pb[ANCHOR] @ A[:, :2].T + A[:, 2]; d = pa[ANCHOR] - q; k = 4; yy, xx = np.mgrid[:H:k, :W:k].astype(np.float32); w = np.zeros(xx.shape); u = np.zeros(xx.shape + (2,))
    for (x, y), e in zip(pb[ANCHOR], d): g = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * near * near)); w += g; u += g[..., None] * e
    u /= (w + .15)[..., None]; u = np.stack([cv2.resize(u[..., i].astype(np.float32), (W, H)) for i in range(2)], -1); yy, xx = np.mgrid[:H, :W].astype(np.float32); return (A[0, 0] * xx + A[0, 1] * yy + A[0, 2] + u[..., 0]).astype(np.float32), (A[1, 0] * xx + A[1, 1] * yy + A[1, 2] + u[..., 1]).astype(np.float32)


def fill(im, hole):
    i = nd.distance_transform_edt(hole, return_distances=False, return_indices=True); return im[i[0], i[1]]


def main(cfg, glb, shots, tex, dest, again=None):
    cfg = json.load(open(cfg)); S = cfg["photo_paint"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); base = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = base.shape[0]
    order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); X = np.concatenate([pr[k]["v"] for k in order])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1])
    sel = np.nonzero((part == order.index("skin")) & ~eye)[0]; t, w = texels(common.GL(n, n, 1), uv[sel], n); b0 = S["box_grain" if again == "grain" else "box"]; cut = np.s_[b0[2]:b0[3], b0[0]:b0[1]]; t, w = t[cut].copy(), w[cut].copy(); whole, base = base, base[cut].copy(); src = F.lin(base[..., :3]) + 1e-4; kind = np.zeros(len(tri), int); m0 = m = t.shape; yy, xx = np.nonzero(t >= 0); x = np.zeros(m); x[yy, xx] = (X[tri[sel][t[yy, xx]], 0] * w[yy, xx]).sum(1)
    R = []; s = 1.25 if again == "again" else S["scale"]                                     # 되돌리는 단계는 넓은 색만 보므로 작게 셈해서 메모리를 아낀다
    for k in ("y0", S["side"][0], S["side"][1]):
        q = cam[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3] * s; a = np.asarray(Image.open(os.path.join(F.ROOT, S["photo"])).convert("RGB")) if k == "y0" else V.image(q["video"], q["frame"]); png = os.path.join(shots, "noon-%s.png" % k); im = np.asarray(Image.open(png).convert("RGB")); b = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC); size = b.shape[:2]; pa = T.points(a); pi = T.points(im, None if k == "y0" else pa + (im.shape[1] / 2 - p[4], im.shape[0] / 2 - p[5])); pb = pi * s; mx, my = lay(pa, pb, size, S["near"] * mm)
        la, lb = F.lin(a), F.lin(b); hole = np.zeros(a.shape[:2], np.uint8)
        for e in EYES: cv2.fillPoly(hole, [np.round(pa[e]).astype(np.int32)], 1)
        la = fill(la, hole > 0); fa, fb = F.head(T, a, pa)["face"], F.head(T, im, pi)["face"]; K = np.median(F.lin(im)[fb], 0).mean() / np.median(la[fa], 0).mean(); a2 = cv2.remap(la.astype(np.float32) * K, mx, my, cv2.INTER_LINEAR if a.shape[0] < 1000 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        z = np.zeros(size); fz = np.zeros(size)
        for nm_, (ids, grow, soft) in S["areas"].items():
            g = np.zeros(size, np.uint8)
            for q_ in ids: cv2.fillPoly(g, [cv2.convexHull(np.round(pb[q_]).astype(np.int32))], 1)
            d = nd.distance_transform_edt(g == 0) / mm; v = np.clip((grow + soft - d) / soft, 0, 1); z = np.maximum(z, v * v * (3 - 2 * v)); fz = np.maximum(fz, v * v * (3 - 2 * v)) if nm_ in S.get("fill", {}).get("areas", []) else fz
        sh = ingame.Shot(png); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[o]) for o in order])); Q[:, :2] = Q[:, :2] * s; gl = common.GL(size[1], size[0]); C, W = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), a2, 1 / mm); B, _ = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), lb, 1 / mm); Z, _ = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), np.repeat(z[..., None], 3, -1), 1 / mm); W = np.clip(W, 0, 1)
        if k == "y0": FZ = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), np.repeat(fz[..., None], 3, -1), 1 / mm)[0][..., 0]
        if again == "grain":                                                       # 살결: 색과 음영은 그대로 두고, 모공과 잔결(가는 띠)만 사진의 것으로 바꾼다. 점은 옮기지 않는다
            G = S["grain"]; f = np.clip(W, 0, .5) * (t >= 0) + 1e-6; g = G["band"]; lg = np.log(C.mean(-1) + 1e-4); hi = lg - nd.gaussian_filter(lg * f, g) / nd.gaussian_filter(f, g); hi = np.clip(hi, -2 * G["limit"], 2 * G["limit"]); blob = nd.gaussian_filter(hi * f, 1.3) / nd.gaussian_filter(f, 1.3); hi = hi - np.minimum(blob + G["spot"], 0)
            hi = G["limit"] * np.tanh(hi / G["limit"]) * G["gain"]
            if k == "y0": size_ = np.std(hi[(W > .4) & (np.abs(hi) < 2 * G["limit"])])
            else: nz = np.random.default_rng(7).standard_normal(m0); nz = nd.gaussian_filter(nz, .7) - nd.gaussian_filter(nz, 1.8); hi = nz / nz.std() * size_ * G["side_gain"]      # 옆 영상의 살에는 점과 주근깨가 있어서 쓰지 않는다. 정면에서 잰 크기의 고운 결을 만들어 넣는다
            own = np.log(src); own = own - np.stack([nd.gaussian_filter(own[..., i], g) for i in range(3)], -1); m = np.zeros(size, np.uint8); cv2.fillPoly(m, [np.round(pb[OVAL]).astype(np.int32)], 1)
            keep = np.zeros(size, np.uint8); [cv2.fillPoly(keep, [cv2.convexHull(np.round(pb[q_]).astype(np.int32))], 1) for q_ in EYES + BROWS + [LIPS, NOSTRIL]]; d = nd.distance_transform_edt(m) / mm; e = nd.distance_transform_edt(keep == 0) / mm; v = np.clip((d - G["rim"]) / 5, 0, 1) * np.clip((e - G["away"]) / 3, 0, 1); Z, _ = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), np.repeat(v[..., None].astype(np.float32), 3, -1), 1 / mm)
            if G.get("even"): f2 = f * (Z[..., 0] > .5); loc = np.sqrt(nd.gaussian_filter(hi ** 2 * f2, G["even"][0]) / (nd.gaussian_filter(f2, G["even"][0]) + 1e-6)); top = np.percentile(loc[(W > .4) & (Z[..., 0] > .5)], G["even"][1]); hi = hi * np.minimum(1, top / np.maximum(loc, 1e-4)); print("%s: 결이 센 곳을 누름: 한도 %.3f, 가장 센 곳 %.3f" % (k, top, np.percentile(loc[(W > .4) & (Z[..., 0] > .5)], 99)))      # 그늘진 볼은 사진에서 결이 더 세게 재여서, 둘레보다 유난히 센 곳만 누른다(even = [둘레의 크기(화소), 한도로 삼을 백분위])
            hair = nd.gaussian_filter(np.clip((base[..., 3].astype(float) - 134) / 30, 0, 1), 3); R.append((np.log(src) - own + hi[..., None], W, Z[..., 0] * (1 - np.clip(hair * 2, 0, 1)))); inz = (Z[..., 0] > .8) & (W > .3); print("%s: 살결의 크기(log 표준편차) 전 %.3f, 사진 %.3f" % (k, own[inz].mean(-1).std(), hi[inz].std())); continue
        if again:                                                                  # 이미 사진의 결을 입은 텍스처: 게임의 그림이 사진에서 벗어난 만큼만 좁게 번지게 해서 되돌린다
            r = np.clip(np.log(C + 1e-4) - np.log(B + 1e-4), -.7, .7); f = np.clip(W, 0, .5) * (t >= 0) + 1e-6; g = S["again"]; lo = nd.gaussian_filter(r * f[..., None], (g, g, 0)) / nd.gaussian_filter(f, g)[..., None]; R.append((np.log(src) + lo, W, Z[..., 0])); inz = (Z[..., 0] > .5) & (W > .2); print("%s: 남은 차이(log) 밝기 %+.2f, 벌어진 폭 %.2f" % (k, r[inz].mean(), np.abs(lo[inz]).mean())); continue
        r = np.log(B + 1e-4) - np.log(src); ok = (W > .15) & (t >= 0); sig = S["light"]                                                             # 게임의 빛: 넓게 번지게 한다. 3D 속눈썹이 가려 어두운 자리와 텍스처의 잔결은 가운데 값에서 벗어나므로 뺀다
        for it in range(3): f = ok.astype(float); lo = nd.gaussian_filter(r * f[..., None], (sig, sig, 0)) / np.maximum(nd.gaussian_filter(f, sig), 1e-4)[..., None]; ok = ok & (np.abs(r - lo).mean(-1) < [.6, .35, .25][it])
        f = ok.astype(float); den = nd.gaussian_filter(f, sig); light = nd.gaussian_filter(r * f[..., None], (sig, sig, 0)) / np.maximum(den, 1e-5)[..., None]; R.append((np.log(C + 1e-4) - light, W * (den > 1e-3), Z[..., 0])); print("%s: 옮길 화소 %d개, 게임의 빛(log) %.2f~%.2f" % (k, ((Z[..., 0] > .5) & (W > .2)).sum(), *np.percentile(light[ok].mean(-1), [5, 95])))
    lo, hi = S["front"]; f = np.clip((R[0][1] - lo) / (hi - lo), 0, 1); f = nd.gaussian_filter(f * f * (3 - 2 * f), S.get("blend", 8)); left = x > S["mid"]; other = np.where(left[..., None], R[1][0], R[2][0]); wo = np.where(left, R[1][1], R[2][1]); zo = np.where(left, R[1][2], R[2][2])
    f = np.where(wo < .1, 1.0, f); f = np.where(R[0][1] < .05, 0.0, f); new = R[0][0] * f[..., None] + other * (1 - f)[..., None]; z = R[0][2] * f + zo * (1 - f); z = z * (np.maximum(R[0][1] * (f > .02), wo * (f < .98)) > .08) * (t >= 0); z = np.minimum(z, nd.gaussian_filter((z > .02).astype(float), 1.5) * 1.6).clip(0, 1)
    if S.get("fill") and again != "grain":                                               # 어느 그림에도 보이지 않는 자리(콧기둥 밑, 아랫입술 밑)에 옛 텍스처의 흰 자국이 남아서, 칠한 둘레의 색으로 메운다. 되돌릴 때에는 색이 아니라 되돌리는 양을 둘레에서 이어 온다. 콧속과 입속처럼 짙은 곳은 둔다
        was = np.log(src) if again else np.zeros(m + (3,)); val = new - was
        q = np.maximum(FZ, 0); ok = (z > .9 * q) & (z > .05) & (src.mean(-1) > S["fill"]["dark"]); far = np.zeros(m + (3,)); den = np.zeros(m)
        for g in (3, 8, 20): f = ok.astype(float); d = nd.gaussian_filter(f, g) + 1e-9; v = nd.gaussian_filter(val * f[..., None], (g, g, 0)) / d[..., None]; a_ = np.clip(d * 4, 0, 1) * (1 - den); far += v * a_[..., None]; den += a_
        gap = nd.gaussian_filter(((q > .05) & ~ok & (t >= 0) & (src.mean(-1) > S["fill"]["dark"])).astype(float), 1.2) * q; gap = np.clip(gap * 2.4, 0, 1) * (den > .5); new = was + val * (1 - gap[..., None]) + far / np.maximum(den, 1e-6)[..., None] * gap[..., None]; z = np.maximum(z, gap); print("보이지 않는 자리를 메움: 화소 %d개" % (gap > .5).sum())
    out = np.exp(np.log(src) * (1 - z[..., None]) + new * z[..., None]); out = np.where(out > .0031308, 1.055 * out ** (1 / 2.4) - .055, 12.92 * out); res = base.copy(); res[..., :3] = np.where(z[..., None] > .004, np.clip(out * 255 + .5, 0, 255), base[..., :3]).astype(np.uint8)
    edge = t < 0; i = nd.distance_transform_edt(edge, return_distances=False, return_indices=True); d = nd.distance_transform_edt(edge); near_ = (d > 0) & (d < 6); res[near_, :3] = res[i[0][near_], i[1][near_], :3]                    # 조각의 바깥 몇 화소도 함께 칠해서 이음매가 뜨지 않게 한다
    whole[cut] = res; Image.fromarray(whole).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:7])
