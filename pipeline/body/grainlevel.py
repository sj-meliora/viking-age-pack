"""grainlevel.py: 살결의 세기를 자리마다 정면 사진에 맞춘다.

    MODELS=<폴더> python3 pipeline/body/grainlevel.py <설정.json> <모델.glb> <찍은 폴더> <지금 살 텍스처.png> <나갈 png>

살결을 얼굴 전체에 같은 세기로 넣으면 볼의 옆과 턱은 원본보다 거칠고 이마의 위쪽은 매끈해진다. 정면 사진과 게임의 그림에서 굵기의 띠마다 결의 세기(둘레의 표준 편차)를 재고,
그 비만큼 텍스처의 같은 띠를 줄이거나 늘린다. 결의 무늬는 그대로 두고 세기만 바꾼다. 정면에서 비스듬해 재지 못하는 옆 볼은 가까운 자리의 비를 이어 쓴다.
도는 영상의 다른 장은 압축되어 결이 흐리므로 재는 데 쓰지 않는다.

설정(grain_level): bands [[가는 쪽, 굵은 쪽](mm), ...], unit 텍스처 1 mm의 화소, blur 사진을 게임의 해상도만큼 흐리는 폭(mm), near 세기를 재는 둘레의 폭(mm), low/high 곱하는 값의 한도, lift 띠마다 더 곱하는 값(한 번 돌리고 찍어서 남은 차이를 채운다),
off [피할 특징점의 묶음들, 띄우는 폭(mm), 짙어지는 폭(mm)], reach 재지 못한 자리로 이어 쓰는 거리(텍스처의 화소), box 텍스처의 상자 [x0, x1, y0, y1], hair 이 값보다 큰 알파는 머리카락이다,
spots [가는 쪽, 굵은 쪽(mm), 한도(log), 가장 큰 넓이(mm²), 눈, 코, 입에서 띄우는 거리(mm)]: 둘레보다 한도 넘게 짙은 작고 둥근 점을 한도까지 옅게 한다. 길쭉한 것은 주름이라서 둔다
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
sys.path.insert(0, os.path.join(F.ROOT, 'pipeline/people/turn'))
from anglepaint import finer, straight


def main(cfg, glb, shots, tex, dest):
    cfg = json.load(open(cfg)); S = cfg["grain_level"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); q = json.load(open(os.path.join(shots, "cams.json")))["y0"]; whole = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = whole.shape[0]
    order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order])
    part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1]); sel = np.nonzero((part == order.index("skin")) & ~eye)[0]
    t, w = texels(common.GL(n, n, 1), uv[sel], n); b = S["box"]; cut = np.s_[b[2]:b[3], b[0]:b[1]]; t, w = t[cut].copy(), w[cut].copy(); s = 2.0
    # 정면 사진을 게임의 그림에 겹친다
    p = V.P[q["video"]][q["frame"]]; png = os.path.join(shots, "noon-y0.png"); im = np.asarray(Image.open(png).convert("RGB")); B = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC); size = B.shape[:2]; mm = 2.06 * s
    photo = np.asarray(Image.open(os.path.join(F.ROOT, cfg["photo_paint"]["photo"])).convert("RGB")); mx, my = finer(photo, V.image(q["video"], q["frame"]), *straight(p, size, s, 2.06, [.3, .2])); O = cv2.remap(photo, mx, my, cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    pt0 = T.points(im); pt = pt0 * s; g = np.zeros(size, np.uint8); fill = lambda ids: cv2.fillPoly(g, [cv2.convexHull(np.round(pt[ids]).astype(np.int32))], 1)
    for h in S["off"][0]: fill(h)
    clear = nd.distance_transform_edt(g == 0) / mm; face = cv2.resize(F.head(T, im, pt0)["face"].astype(np.uint8), (size[1], size[0]), interpolation=cv2.INTER_NEAREST) > 0; inside = nd.distance_transform_edt(nd.binary_fill_holes(face)) / mm
    skin = ((clear > S["off"][1]) & (inside > 4)).astype(float); lum = lambda x: np.log(F.lin(x) @ np.array([.3, .59, .11]) + .01); a = nd.gaussian_filter(lum(O), S["blur"] * mm); d = lum(B); R = []
    near = lambda x: nd.gaussian_filter(x * skin, S["near"] * mm) / np.maximum(nd.gaussian_filter(skin, S["near"] * mm), 1e-3)
    for lo, hi in S["bands"]:
        e = [np.sqrt(near((nd.gaussian_filter(x, lo * mm) - nd.gaussian_filter(x, hi * mm)) ** 2)) for x in (a, d)]; r = np.log((e[0] + 1e-4) / (e[1] + 1e-4)); m = skin > 0; R.append(np.where(nd.gaussian_filter(skin, S["near"] * mm) > .05, r, 0)); print("띠 %.2f~%.2f mm: 원본/게임 가운데값 %.2f (10%% %.2f, 90%% %.2f)" % ((lo, hi) + tuple(np.exp(np.percentile(r[m], (50, 10, 90))))))
    # 텍스처에 펼치고, 재지 못한 자리는 가까운 값으로 잇는다
    sh = ingame.Shot(png); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[o]) for o in order])); Q[:, :2] *= s; gl = common.GL(size[1], size[0]); see = lambda x: ingame.view(gl, Q, tri, uv, np.zeros(len(tri), int), sel, (t, w), x.astype(np.float32), 1 / mm)
    C, W = see(np.stack([R[0], R[1], skin], -1)); W = np.clip(W, 0, 1) * (t >= 0) * np.clip(C[..., 2] * 2 - 1, 0, 1); W = np.where(W > .25, W, 0); far = nd.distance_transform_edt(W == 0); fade = np.clip(1 - far / S["reach"], 0, 1); fade = fade * fade * (3 - 2 * fade)
    keep = np.clip((clear - S["off"][1]) / S["off"][2], 0, 1); K, KW = see(np.repeat(keep[..., None], 3, -1)); i = nd.distance_transform_edt(KW <= .02, return_distances=False, return_indices=True); K = K[..., 0][i[0], i[1]]; yy, xx = np.mgrid[:t.shape[0], :t.shape[1]]; rim = np.clip(np.minimum.reduce([yy, xx, t.shape[0] - 1 - yy, t.shape[1] - 1 - xx]) / 30, 0, 1); alpha = nd.gaussian_filter((whole[cut][..., 3] > S["hair"]).astype(float), 5)
    z = fade * rim * nd.gaussian_filter(K, 2) * np.clip(1 - 2.5 * alpha, 0, 1) * (t >= 0); on = (t >= 0).astype(float); src = np.log(F.lin(whole[cut][..., :3]) + 1e-3); l = src @ np.array([.3, .59, .11]); soft = lambda g: nd.gaussian_filter(l * on, g) / np.maximum(nd.gaussian_filter(on, g), 1e-3); add = 0
    for i, (lo, hi) in enumerate(S["bands"]):
        G = [nd.gaussian_filter(x, 14) + 1e-3 * nd.gaussian_filter(x, 60) + 1e-6 * nd.gaussian_filter(x, 160) for x in (C[..., i] * W, W)]; k = np.clip(np.exp(G[0] / np.maximum(G[1], 1e-12)) * S["lift"][i], S["low"], S["high"]); add = add + (k - 1) * (soft(lo * S["unit"]) - soft(hi * S["unit"])); print("  곱한 값: 가운데 %.2f, 10%% %.2f, 90%% %.2f" % tuple(np.percentile(k[z > .5], (50, 10, 90))))
    if S.get("spots"):                                                             # 둘레보다 짙은 작은 점은 한도까지만 남긴다
        lo, hi, lim, most, apart = S["spots"]; d = soft(lo * S["unit"]) - soft(hi * S["unit"]); e = np.maximum(-lim - d, 0) * (z > .3); lab, k = nd.label(e > 0); ok = np.zeros(k + 1, bool)
        far, FW = see(np.repeat((clear > apart).astype(float)[..., None], 3, -1)); far = np.where(FW > .02, far[..., 0], 0 if apart else 1); side = FW <= .02; side &= nd.distance_transform_edt(~((K < .9) & (t >= 0))) > apart * S["unit"]; far = np.maximum(far, side)
        for o, w_ in enumerate(nd.find_objects(lab), 1):                             # 주름과 골은 길고, 점은 작고 둥글다
            y, x = np.nonzero(lab[w_] == o); area = len(y) / S["unit"] ** 2; v = np.linalg.eigvalsh(np.cov(np.stack([y, x])) + np.eye(2) * .1) if len(y) > 3 else np.ones(2); ok[o] = area < most and v[1] < 5 * v[0] and far[w_][y, x].mean() > .7
        e = e * ok[lab]; add = add + nd.gaussian_filter(e, .8); print("  옅게 한 점 %d개, 화소 %d개" % (ok.sum(), (e > .005).sum()))
    out = np.exp(src + (add * z)[..., None]) - 1e-3; out = np.where(out > .0031308, 1.055 * np.maximum(out, 1e-6) ** (1 / 2.4) - .055, 12.92 * out); res = whole[cut].copy(); res[..., :3] = np.where(z[..., None] > .004, np.clip(out * 255 + .5, 0, 255), res[..., :3]).astype(np.uint8); whole[cut] = res
    Image.fromarray(whole).save(dest); print("고친 화소 %d개, 저장 %s" % ((z > .5).sum(), dest))


if __name__ == "__main__": main(*sys.argv[1:6])
