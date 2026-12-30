"""anglepaint.py: 눈꺼풀, 입술, 코를 여러 각도의 원본에 한꺼번에 맞춘다.

    MODELS=<폴더> python3 pipeline/body/anglepaint.py <설정.json> <모델.glb> <찍은 폴더> <지금 살 텍스처.png> <나갈 png> [차례의 이름]

photopaint.py는 정면 사진과 옆 장 하나씩만 보므로, 비스듬히만 보이는 자리에 두 그림의 어긋남이 남았다. 쌍꺼풀의 선이 흐리고 눈썹 밑이 허옇게 떴다.
원본을 텍스처에 펼쳐 보면 쌍꺼풀의 선은 어느 각도에서나 같은 자리에 있다. 그래서 각도마다 (원본 / 게임의 그림)을 텍스처에 펼치고, 잘 보이는 만큼의 몫으로 평균해서 텍스처를 되돌린다.
- 3D 속눈썹이 가린 화소는 셈에서 뺀다. 속눈썹의 그늘을 살의 색으로 읽지 않는다.
- 한 번에 gain만큼만 되돌리고, 다시 찍어서 되풀이한다.
- 여러 각도를 평균하면 눈꺼풀의 선처럼 굵은 것은 맞지만, 입술의 세로 주름처럼 텍스처의 두세 화소마다 되풀이되는 결은 번져 사라진다. 그런 자리는 정면 사진(1 mm에 5화소)만 쓰거나 정면의 몫을 키우고, sigma를 줄인다.
설정: angle_paint = {views 볼 각도, away 눈이 벌어진 곳에서 띄우는 거리(mm), box 텍스처의 상자 [x0, x1, y0, y1], bare: 속눈썹(3D)을 끄고 찍은 그림일 때 켠다. 속눈썹에 가려 고치지 못하던 눈꺼풀 가장자리까지 맞춘다, feather 보이는 자리의 경계에서 이만큼(텍스처의 화소)에 걸쳐 옅어진다, iris 눈동자의 [가운데 x, y, 반지름, 옅어지는 폭(텍스처의 화소), 색에 곱할 값(선형) 셋](없으면 건드리지 않는다),
passes [차례로 할 일: {name, on [[특징점의 번호 묶음들], 넓히는 폭(mm), 옅어지는 폭(mm)], weight {각도: 몫}(적지 않은 각도는 1), sigma 되돌릴 차이를 번지게 하는 폭(텍스처의 화소), wide 이보다 넓은 차이는 빛의 몫이라서 broad만큼만 되돌린다, gain, most 한 번에 바꾸는 한도(log), dark 어둡게 하는 쪽만 따로 두는 한도(log. 볼에 점이 옮겨 가지 않게 한다), off [피할 특징점의 묶음들, 띄우는 폭(mm), 짙어지는 폭(mm)], own [가는 쪽, 굵은 쪽](텍스처의 화소): 이것이 있으면 원본을 옮기지 않고, 텍스처가 이미 가진 이 굵기의 결만 gain만큼 더 세게 한다, under [닿지 않는 밝기, 다 닿는 밝기](log): own과 함께 쓴다. 텍스처가 이보다 어두운 곳에만 닿게 한다. 눈썹의 털만 세게 하고 곁의 살은 두려고 쓴다}]}
swap 눈썹의 털처럼 가는 결을 되돌리지 않고 통째로 옮길 때, 빛의 몫을 덜어 내는 폭(텍스처의 화소). 게임의 그림은 텍스처보다 거칠어서, 이미 있는 가는 결은 차이를 되돌려도 지워지지 않고 겹친다. 이때 pick은 가장 잘 보이는 각도 하나를 고르는 세기(클수록 섞지 않는다), hair는 털과 주름처럼 짙은 자리의 언저리에만 얹는다 [둘레에 대한 밝기의 비, 둘레의 폭, 넓히는 폭, 옅어지는 폭](텍스처의 화소), tone은 옮길 때 넓은 밝기의 차이를 얹는 몫(없으면 1), crisp는 옮기며 흐려지는 만큼 가는 결을 미리 세게 하는 몫,
soft [되돌린 양을 번지게 하는 폭, 구멍 속에서의 폭](텍스처의 화소), holes 콧구멍 [{at 텍스처의 자리, r 반지름, color 섞을 색, mix 섞는 몫}]. 원본의 콧구멍 속은 검은색이 아니라 짙은 붉은색이다
rounds {차례의 이름: 위의 값 가운데 이 차례에만 다른 것}: 마지막 인자로 차례의 이름을 주면 그 값을 덮어쓴다. match(원본에 맞추기), grain(모자란 결), lash(속눈썹 밑의 눈꺼풀) 순서로 돌린다.
pupil 동공의 크기를 바꾼다 {at, r 눈동자의 반지름, from 지금 동공의 반지름의 비, to 바꿀 비}
rings 눈동자의 고리마다 곱하는 색 {at 텍스처의 가운데, r 반지름, mul [[반지름에 대한 비, 빨강, 초록, 파랑], ...], box 이 상자 [x0, y0, x1, y1] 안에서만}(빛의 세기로 곱한다). holes나 rings만 할 때에는 views와 passes를 비우면 찍은 그림을 펼치지 않아서 금방 끝난다
- straight가 있으면 얼굴의 특징점 대신 카메라의 자리로 원본을 맞댄다. 값은 게임의 그림에서 1 mm의 화소이다. 코처럼 메시가 이미 원본과 맞는 곳에 쓴다: 특징점은 코에서 1 mm쯤 흔들려서 콧방울 옆의 골을 콧방울 위에 칠했다. 이때 nudge {각도: [옆, 위아래](mm)}로 각도마다 원본에서 읽을 자리를 조금 옮길 수 있다. photo를 켜면 정면은 영상 대신 두 배 반 촘촘한 정면 사진에서 읽는다.
- 살결의 세기는 굵기마다 다르게 모자랐다. 0.6 mm보다 가는 결은 원본과 같은데 0.6~1.4 mm(모공이 만드는 명암)는 60%뿐이어서 인형처럼 보였다. own은 그 굵기만 채운다.
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
import photopaint as PP
from faceturn import EYES


def straight(p, size, s, scale, nudge):
    """게임의 그림의 화소마다 원본의 어디를 읽을지를 카메라의 자리만으로 정한다. scale 게임의 그림에서 1 mm의 화소, nudge 원본에서 더 옮겨 읽을 거리(mm)"""
    yy, xx = np.mgrid[:size[0], :size[1]].astype(np.float32); at = lambda v, n: ((v + .5) / s - n / s / 2) / scale
    return (p[4] + (at(xx, size[1]) + nudge[0]) * p[3]).astype(np.float32), (p[5] + (at(yy, size[0]) + nudge[1]) * p[3]).astype(np.float32)


def finer(photo, frame, mx, my):
    """영상의 첫 장은 정면 사진을 줄인 것이다. 영상에서 읽을 자리를 사진에서 읽을 자리로 바꾼다. 크기와 자리를 찾은 뒤 화소보다 잘게 맞댄다"""
    a, b = [cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float32) for x in (photo, frame)]; best = (-1,)
    for k in np.linspace(.8, 1.6, 81) * b.shape[0] / a.shape[0]:
        d = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); h, w = d.shape; y, x = int(h * .25), int(w * .35); t = d[y:int(h * .6), x:int(w * .65)]
        if t.shape[0] < b.shape[0] and t.shape[1] < b.shape[1]: _, v, _, at = cv2.minMaxLoc(cv2.matchTemplate(b, t, cv2.TM_CCOEFF_NORMED)); best = max(best, (v, k, at[0] - x, at[1] - y))
    v, k, dx, dy = best; d = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); h, w = d.shape; m = np.zeros((h, w), np.uint8); m[int(h * .15):int(h * .7), int(w * .3):int(w * .7)] = 1
    e, M = cv2.findTransformECC(b, d, np.array([[1, 0, -dx], [0, 1, -dy]], np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), m, 5); print("정면 사진과 영상의 첫 장이 맞은 정도 %.4f, 배율 %.4f" % (e, k))
    return tuple(((M[i, 0] * mx + M[i, 1] * my + M[i, 2] + .5) / k - .5).astype(np.float32) for i in (0, 1))


def hair(src, t, o):
    """털과 주름처럼 둘레보다 짙은 자리와 그 언저리. o는 [둘레의 밝기에 대한 비, 둘레의 폭, 넓히는 폭, 옅어지는 폭] (텍스처의 화소)"""
    y = np.exp(src).mean(-1); ink = (t >= 0).astype(float); y = np.where(t >= 0, y, 0); wide = nd.gaussian_filter(y * ink, o[1]) / np.maximum(nd.gaussian_filter(ink, o[1]), 1e-3)
    skin = (y > wide * .9) * ink; wide = nd.gaussian_filter(y * skin, o[1]) / np.maximum(nd.gaussian_filter(skin, o[1]), 1e-3); dark = nd.binary_opening(nd.gaussian_filter(y, .7) < wide * o[0], np.ones((2, 2))) & (t >= 0)
    lab, k = nd.label(nd.binary_dilation(dark, iterations=2)); size = nd.sum(dark, lab, np.arange(k + 1)); dark &= size[lab] >= 60; v = np.clip((o[2] + o[3] - nd.distance_transform_edt(~dark)) / o[3], 0, 1); return v * v * (3 - 2 * v)


def main(cfg, glb, shots, tex, dest, turn=None):
    cfg = json.load(open(cfg)); S = cfg["angle_paint"]; S = {**S, **S["rounds"][turn]} if turn else S; near = cfg["photo_paint"]["near"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); whole = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = whole.shape[0]
    order = [k for k in pr if pr[k]["v"] is not None and not (S.get("bare") and "lash" in k)]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1])
    sel = np.nonzero((part == order.index("skin")) & ~eye)[0]; t, w = texels(common.GL(n, n, 1), uv[sel], n); b = S["box"]; cut = np.s_[b[2]:b[3], b[0]:b[1]]; t, w = t[cut].copy(), w[cut].copy(); src = np.log(F.lin(whole[cut][..., :3]) + 1e-4); kind = np.zeros(len(tri), int); s = 2.0; R, P, RAW = [], S["passes"], {}
    for k in S["views"]:
        q = cam[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3] * s; a = np.asarray(Image.open(os.path.join(F.ROOT, cfg["photo_paint"]["photo"])).convert("RGB")) if k == "y0" and not S.get("straight") else V.image(q["video"], q["frame"]); png = os.path.join(shots, "noon-%s.png" % k); im = np.asarray(Image.open(png).convert("RGB")); B = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC); size = B.shape[:2]; pa = T.points(a); pi = T.points(im, None if k == "y0" else pa + (im.shape[1] / 2 - p[4], im.shape[0] / 2 - p[5])); pb = pi * s; mx, my = straight(p, size, s, S["straight"], S.get("nudge", {}).get(k, [0, 0])) if S.get("straight") else PP.lay(pa, pb, size, near * mm)
        if S.get("photo") and k == "y0" and S.get("straight"): a = np.asarray(Image.open(os.path.join(F.ROOT, cfg["photo_paint"]["photo"])).convert("RGB")); mx, my = finer(a, V.image(q["video"], q["frame"]), mx, my); pa = T.points(a)
        la = F.lin(a); fa, fb = F.head(T, a, pa)["face"], F.head(T, im, pi)["face"]; K = np.median(F.lin(im)[fb], 0).mean() / np.median(la[fa], 0).mean(); a2 = cv2.remap(la.astype(np.float32) * K, mx, my, cv2.INTER_AREA if a.shape[0] >= 1000 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        g = np.zeros(size, np.uint8)
        for e in EYES: cv2.fillPoly(g, [np.round(pb[e]).astype(np.int32)], 1)
        far = np.clip((nd.distance_transform_edt(g == 0) / mm - S["away"]) / .6, 0, 1); sh = ingame.Shot(png); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[o]) for o in order])); Q[:, :2] *= s; gl = common.GL(size[1], size[0]); see = lambda x: ingame.view(gl, Q, tri, uv, kind, sel, (t, w), x.astype(np.float32), 1 / mm)
        C, W = see(a2); D, _ = see(F.lin(B)); W = np.clip(W, 0, 1) ** 1.5 * (t >= 0) * (W > .12); r = np.clip(np.log(C + 2e-3) - np.log(D + 2e-3), -1.2, 1.2); Z = []
        for i in range(0, len(P), 3):                                              # 자리의 가면은 그림의 세 색에 하나씩 실어 한꺼번에 펼친다
            z3 = np.zeros(size + (3,))
            for j, q_ in enumerate(P[i:i + 3]):
                ids, grow, soft = q_["on"]; g = np.zeros(size, np.uint8)
                for h in ids: cv2.fillPoly(g, [cv2.convexHull(np.round(pb[h]).astype(np.int32))], 1)
                v = np.clip((grow + soft - nd.distance_transform_edt(g == 0) / mm) / soft, 0, 1); z3[..., j] = v * v * (3 - 2 * v) * far
                if q_.get("off"):
                    g = np.zeros(size, np.uint8)
                    for h in q_["off"][0]: cv2.fillPoly(g, [cv2.convexHull(np.round(pb[h]).astype(np.int32))], 1)
                    z3[..., j] *= np.clip((nd.distance_transform_edt(g == 0) / mm - q_["off"][1]) / q_["off"][2], 0, 1)
            z3 = see(z3)[0]; Z += [z3[..., j] * (W > 0) for j in range(len(P[i:i + 3]))]
        R.append((k, r, W, Z)); RAW[k] = (np.log(C + 2e-3), np.log(D + 2e-3)) if any(q_.get("swap") for q_ in P) else None; print("%s: %s" % (k, ", ".join("%s %.3f" % (q_["name"], np.abs(r[(z > .5) & (W > .1)]).mean() if ((z > .5) & (W > .1)).any() else 0) for q_, z in zip(P, Z))))
    seen = np.zeros(t.shape); first = src
    for i, q_ in enumerate(P):
        num, den, near_ = np.zeros(t.shape + (3,)), np.zeros(t.shape), np.zeros(t.shape)
        for k, r, W, Z in R: u = W * q_.get("weight", {}).get(k, 1); num += r * u[..., None]; den += u; near_ = np.maximum(near_, Z[i] * (u > 0))
        r = num / np.maximum(den, 1e-4)[..., None]; f = np.clip(den, 0, .6) + 1e-6; blur = lambda x, g: nd.gaussian_filter(x * f[..., None], (g, g, 0)) / nd.gaussian_filter(f, g)[..., None]; wide = blur(r, q_["wide"]); d = (blur(r, q_["sigma"]) - wide) * q_["gain"] + wide * q_.get("broad", 1)
        if q_.get("own"): ink = (t >= 0).astype(float); lum = src.mean(-1); soft = lambda g: nd.gaussian_filter(lum * ink, g) / np.maximum(nd.gaussian_filter(ink, g), 1e-3); d = np.repeat(((soft(q_["own"][0]) - soft(q_["own"][1])) * q_["gain"] * ink)[..., None], 3, -1); d = d * (np.clip((q_["under"][0] - soft(2)) / (q_["under"][0] - q_["under"][1]), 0, 1)[..., None] if q_.get("under") else 1)
        if q_.get("swap"):                                                           # 원본의 결을 통째로 옮긴다. 빛의 몫만 넓게 번지게 한 (텍스처 / 게임의 그림)으로 덜어 낸다
            g, tot, d = q_["swap"], 1e-9, 0
            for k, _, W, _ in R:                                                     # 넓은 밝기는 빛의 세기로 평균한다. 로그로 평균하면 털이 짙은 파란 쪽이 더 어둡게 재져서 둘레가 주황빛이 된다
                ink = (t >= 0) * (W > .02) + 1e-6; low = lambda x: np.log(nd.gaussian_filter(np.exp(x) * ink[..., None], (g, g, 0)) / nd.gaussian_filter(ink, g)[..., None]); C, D = RAW[k]; e = q_.get("crisp", 0); u = ((W * q_.get("weight", {}).get(k, 1)) ** q_.get("pick", 4))[..., None]
                if e: C = C + e * (C - np.stack([nd.gaussian_filter(C[..., j], 1.2) for j in range(3)], -1))
                f = q_.get("tone", 1); d = d + u * (C - low(C) * (1 - f) - low(D) * f + low(src) - src); tot = tot + u
            d = d / tot * q_["gain"]
        lim = np.where(d < 0, q_.get("dark", q_["most"]), q_["most"]); d = lim * np.tanh(d / lim); v = np.clip(nd.distance_transform_edt(nd.binary_closing(den > .02, iterations=2)) / S.get("feather", 5) - .2, 0, 1); z = np.minimum(nd.gaussian_filter(near_, 1.0), near_) * v * v * (3 - 2 * v) * (hair(first, t, q_["hair"]) if q_.get("hair") else 1); src = src + d * z[..., None]; seen = np.maximum(seen, z); m = z > .5; print("%s: 바꾼 양(log) %.2f~%.2f, 평균 폭 %.3f" % (q_["name"], *np.percentile(d[m].mean(-1), [1, 99]), np.abs(d[m]).mean()))
    if S.get("soft"):                                                              # 되돌린 양을 조금 번지게 해서 얹는다. 구멍 속은 각도마다 보이는 벽이 달라 얼룩지므로 더 번지게 한다
        old = np.log(F.lin(whole[cut][..., :3]) + 1e-4); d = src - old; d = np.where((t >= 0)[..., None], d, 0); thin, wide = (np.stack([nd.gaussian_filter(d[..., i], g) for i in range(3)], -1) for g in S["soft"]); h = np.zeros(t.shape)
        yy, xx = np.mgrid[:t.shape[0], :t.shape[1]]; ring = lambda o: np.clip((1.25 - np.hypot((xx + b[0] - o["at"][0]) / o["r"][0], (yy + b[2] - o["at"][1]) / o["r"][1])) / .5, 0, 1)
        for o in S.get("holes", []): h = np.maximum(h, ring(o))
        src = old + thin * (1 - h[..., None]) + wide * h[..., None]; seen = np.where(np.abs(src - old).max(-1) > 1e-4, 1.0, seen)
        for o in S.get("holes", []):
            w = (ring(o) * o["mix"])[..., None]; src = src * (1 - w) + np.log(F.lin(np.array(o["color"], np.uint8)[None]) + 1e-4) * w
    z = seen; out = np.exp(src); out = np.where(out > .0031308, 1.055 * out ** (1 / 2.4) - .055, 12.92 * out); res = whole[cut].copy(); res[..., :3] = np.where(z[..., None] > .004, np.clip(out * 255 + .5, 0, 255), res[..., :3]).astype(np.uint8)
    e = t < 0; i = nd.distance_transform_edt(e, return_distances=False, return_indices=True); m = nd.distance_transform_edt(e); m = (m > 0) & (m < 5) & (z[i[0], i[1]] > .02); res[m, :3] = res[i[0][m], i[1][m], :3]; whole[cut] = res
    if S.get("iris"):
        x, y, rad, soft, mul = S["iris"]; yy, xx = np.mgrid[:n, :n]; v = np.clip((rad - np.hypot(xx - x, yy - y)) / soft, 0, 1)[..., None]; m = v[..., 0] > 0; lin = F.lin(whole[..., :3][m]) * (1 + v[m] * (np.array(mul) - 1)); whole[..., :3][m] = np.clip(np.where(lin > .0031308, 1.055 * lin ** (1 / 2.4) - .055, 12.92 * lin) * 255 + .5, 0, 255).astype(np.uint8)
    if S.get("pupil"):                                                             # 동공의 크기를 바꾼다. 눈동자의 바깥 둘레는 그대로 두고 안쪽의 무늬를 바깥으로 늘이거나 안으로 당긴다
        o = S["pupil"]; x, y, r = *o["at"], o["r"]; yy, xx = np.mgrid[:n, :n].astype(np.float32); q = np.hypot(xx - x, yy - y) / r; k = np.where(q < o["to"], o["from"] / o["to"], (o["from"] + (q - o["to"]) * (1 - o["from"]) / (1 - o["to"])) / np.maximum(q, 1e-6)); k = np.where(q < 1, k, 1).astype(np.float32); at = q < 1; whole[..., :3][at] = cv2.remap(whole[..., :3], x + (xx - x) * k, y + (yy - y) * k, cv2.INTER_CUBIC)[at]
    if S.get("rings"):                                                             # 눈동자의 고리마다 색을 곱한다
        o = S["rings"]; m = np.array(o["mul"], float); yy, xx = np.mgrid[:n, :n]; q = np.hypot(xx - o["at"][0], yy - o["at"][1]) / o["r"]; at = q < m[-1, 0]; e = o.get("box", [0, 0, n, n]); at &= (xx >= e[0]) & (yy >= e[1]) & (xx < e[2]) & (yy < e[3]); k = np.stack([np.interp(q[at], m[:, 0], m[:, i]) for i in (1, 2, 3)], -1); lin = F.lin(whole[..., :3][at]) * k
        whole[..., :3][at] = np.clip(np.where(lin > .0031308, 1.055 * lin ** (1 / 2.4) - .055, 12.92 * lin) * 255 + .5, 0, 255).astype(np.uint8)
    Image.fromarray(whole).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:7])
