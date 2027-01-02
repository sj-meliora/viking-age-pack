"""faceturn.py: 얼굴의 각도별 빛의 지도(turn.gdshaderinc)를 원본 영상에 다시 맞춘다.

    MODELS=<폴더> python3 pipeline/body/faceturn.py <설정.json> <모델.glb> <낮에 찍은 폴더> <지금 지도.png> <나갈 지도.png> [fine]

사용자: "정면 같은 경우 얼굴의 위아래 길이가 원본보다 살짝 길어보이고, 특히 중안부가 그래보여"(12-28). 눈, 코, 입, 턱의 세로 자리는 원본과 0.8 mm 안에서 같았고, 얼굴의 양옆이 원본보다 어두워서 폭이 좁아 보였다.
0.1.102의 지도는 옛 두상에서 잰 것이라, 두상과 빛을 바꾼 지금의 얼굴에는 맞지 않는 곳이 있다. 여기서는 지금의 게임 그림에서 남은 차이를 재서 지도에 더한다.
- facescore.py와 같은 카메라의 그림에 영상의 장을 특징점으로 겹치고, 살에서만 넓은 명암(soft mm)의 비를 잰다. 눈, 눈썹, 콧구멍, 입술은 빼고 둘레의 값으로 잇는다.
- 얼굴 전체의 노출만 맞추고 색조의 차이는 지도에 담는다.
- 지도의 한 층(오른쪽 옆, 오른쪽, 정면, 왼쪽, 왼쪽 옆)마다 그 각도의 그림을 쓴다. 층에서 보이지 않는 자리는 가까운 자리의 값으로 잇고, reach(mm)를 넘으면 그대로 둔다.
두 번쯤 되풀이하면 멈춘다. 결은 옮기지 않으므로 점이나 주근깨는 생기지 않는다. 이미 멈춘 지도에 또 되풀이하면 재지 않는 입술 옆까지 색이 쌓여 입꼬리가 주황빛이 된다(12-28). 끝에 fine을 붙이면 넓은 명암은 그대로 두고 코의 윤기(fine)만 더한다. between을 붙이면 face_turn.between의 값으로 바꿔서 돌린다: 층의 사이에 있는 각도(20도, 60도)의 차이를 양쪽 층이 나눠 맡게 할 때 쓴다. 60도에서 이마와 관자놀이가 원본보다 어두웠다. 정면의 층과 코까지 고치면 정면의 콧대에서 빛이 사라지므로 그 둘은 뺀다(12-29).
설정: face_turn = {shots 다섯 층에 쓸 그림의 이름(여럿이면 평균, 비우면 그 층은 그대로), skip 재지 않을 특징점의 묶음들, soft 번지는 폭(mm), step 한 번에 더하는 몫, limit 한 번에 더하는 한계(2의 거듭제곱), reach, rim 윤곽에서 빼는 폭(mm), range 지도에 적는 값의 한도(2의 거듭제곱. 게임의 look.turn_at의 셋째 값과 같아야 한다. 없으면 1), size 지도 한 층의 크기(없으면 받은 지도 그대로. 512면 한 칸이 1.3 mm), fine = {on 특징점의 묶음들, grow, fade(mm), soft(mm), most, dark}: 코끝과 콧등에 작게 맺히는 윤기는 이만큼 가는 폭으로 재서 더한다. 윤기는 고개를 돌리면 자리가 옮겨 가므로 텍스처에 칠하면 옆에서 흰 줄로 남는다. dark는 어둡게 하는 쪽의 한도로, 작게 두면 영상의 주근깨가 옮겨 오지 않는다, near 자리를 맞출 때 특징점의 몫이 줄어드는 거리(mm), hair 살에서 이만큼(mm) 안의 그려진 머리카락도 맞춘다(없으면 살만)}. 값은 Claude가 정했다
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F

EYES = [[33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]]
BROWS = [[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]]
LIPS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]; NOSTRIL = [[98, 97, 2, 326, 327]]


def shapes(p, size, mm, grow, more=()):
    """살의 명암을 재지 않을 곳: 눈, 눈썹, 입술, 콧구멍"""
    m = np.zeros(size, np.uint8)
    for q in EYES + BROWS + [LIPS] + NOSTRIL + list(more): cv2.fillPoly(m, [cv2.convexHull(np.round(p[q]).astype(np.int32))], 1)
    return nd.binary_dilation(m > 0, iterations=max(int(round(grow * mm)), 1))


def main(cfg, glb, shots, old, dest, only=""):
    cfg = json.load(open(cfg)); S = cfg["face_turn"]; S["step"] *= only != "fine"; S.update(S.get("between", {}) if only == "between" else {}); S = {k: v for k, v in S.items() if v is not None}; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels; import hairpaint
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); lay = np.asarray(Image.open(old).convert("RGB"), float); s = lay.shape[1]; far = S.get("range", 1.0); lay = (lay.reshape(5, s, s, 3) - 128) / 127 * far; f = S.get("fine")
    if S.get("size", s) != s: s = S["size"]; lay = np.stack([cv2.resize(x, (s, s), interpolation=cv2.INTER_LINEAR) for x in lay])
    order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); X = np.concatenate([pr[k]["v"] for k in order])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); c = uv.mean(1); eye = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1])
    n = s * 2; sel = np.nonzero((part == order.index("skin")) & ~eye)[0]; t, w = texels(common.GL(n, n, 1), uv[sel], n); on = t >= 0; P = (X[tri[sel][t[on]]] * w[on][..., None]).sum(1) * 1000; kind = np.zeros(len(tri), int)
    for i, ks in enumerate(S["shots"]):
        if not ks: continue
        G, D, H = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n, 3))
        for k in ks if isinstance(ks, list) else [ks]:
            q = cam[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3]; a = V.image(q["video"], q["frame"]); png = os.path.join(shots, "noon-%s.png" % k); im = np.asarray(Image.open(png).convert("RGB")); M = np.array([[1, 0, p[4] - im.shape[1] / 2], [0, 1, p[5] - im.shape[0] / 2]], float); b = cv2.warpAffine(im, M, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE)
            pa = T.points(a); pb = T.points(b, pa); FIRM = hairpaint.FIRM; hairpaint.FIRM = FIRM + [1, 2, 98, 327, 61, 291, 0, 17, 152, 148, 377, 205, 425, 50, 280]; mx, my = hairpaint.lay(a, pa, pb, S["near"] * mm); hairpaint.FIRM = FIRM; put = lambda m: cv2.remap(m, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            ha, hb = F.head(T, a, pa), F.head(T, b, pb); m = (put(ha["face"].astype(np.float32)) > .9) & hb["face"]; m = nd.binary_erosion(m, iterations=max(int(round(S["rim"] * mm)), 1)) & ~shapes(pb, m.shape, mm, 1.2, S.get("skip", ())) & (put(shapes(pa, m.shape, mm, 1.2, S.get("skip", ())).astype(np.float32)) < .1)
            la, lb = put(F.lin(a).astype(np.float32)), F.lin(b); K = np.median(la[m], 0).mean() / np.median(lb[m], 0).mean(); g = np.log2(hairpaint.blur(la, m, S["soft"] * mm) + 2e-3) - np.log2(hairpaint.blur(lb * K, m, S["soft"] * mm) + 2e-3); wide = (nd.distance_transform_edt(~m) < 1.5 * S["soft"] * mm) & hb["face"]
            if S.get("hair"):                                                     # 살의 텍스처에 그려진 머리카락(머리띠의 앞, 관자놀이): 두 그림에서 모두 머리카락인 곳만 살과 따로 잰다. 관자놀이의 머리카락이 원본보다 짙으면 얼굴이 좁고 길어 보인다
                mh = (put(ha["hair"].astype(np.float32)) > .9) & hb["hair"] & (nd.distance_transform_edt(~hb["face"]) < S["hair"] * mm); mh = nd.binary_erosion(mh, iterations=max(int(round(.6 * mm)), 1)); gh = np.log2(hairpaint.blur(la, mh, S["soft"] * mm) + 2e-3) - np.log2(hairpaint.blur(lb * K, mh, S["soft"] * mm) + 2e-3); wh = (nd.distance_transform_edt(~mh) < S["soft"] * mm) & hb["hair"]; g = np.where(wh[..., None], gh, g); wide = wide | wh
                if mh.any(): print("  머리카락의 화소 %d개, 차이 가운데 값 %+.2f" % (mh.sum(), np.median(gh[mh].mean(-1))))
            sh = ingame.Shot(png); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[o]) for o in order])); Q[:, :2] = Q[:, :2] @ M[:, :2].T + M[:, 2]; gl = common.GL(a.shape[1], a.shape[0]); C, W = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), g, 1 / mm)
            if f:
                z = np.zeros(m.shape, np.uint8); [cv2.fillPoly(z, [cv2.convexHull(np.round(pb[h]).astype(np.int32))], 1) for h in f["on"]]; z = np.clip((f["grow"] + f["fade"] - nd.distance_transform_edt(z == 0) / mm) / f["fade"], 0, 1); z = z * z * (3 - 2 * z) * np.clip(nd.distance_transform_edt(wide) / mm / 1.5 - .3, 0, 1)
                h = np.log2(hairpaint.blur(la, m, f["soft"] * mm) + 2e-3) - np.log2(hairpaint.blur(lb * K, m, f["soft"] * mm) + 2e-3) - g; h = np.clip(h, -f["dark"], f["most"]); C2, W2 = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), h * z[..., None], 1 / mm); H += C2 * np.clip(W2, 0, 1)[..., None] ** .5; print("%s: 윤기의 차이(정면의 가장 밝은 0.5%%) %.2f" % (k, np.percentile((h * z[..., None])[z > .5].mean(-1), 99.5)))
            O, _ = ingame.view(gl, Q, tri, uv, kind, sel, (t, w), np.repeat(wide.astype(float)[..., None], 3, -1), 1 / mm)
            W = np.clip(W, 0, 1) * (O[..., 0] > .95); G += C * W[..., None]; D += W; print("%s: 얼굴의 화소 %d개, 밝기의 차이(2의 거듭제곱, 5~95%%) %.2f~%.2f" % (k, m.sum(), *np.percentile(g[m].mean(-1), [5, 95])))
        v = (G / np.maximum(D, 1e-9)[..., None])[on]; have = np.nonzero(D[on] > .02)[0]; have = have[::max(len(have) // 40000, 1)]; dist, near = cKDTree(P[have]).query(P, k=24); ww = np.exp(-(dist / 2.5) ** 2 / 2) + 1e-6 / (1 + dist ** 2); val = (v[have][near] * ww[..., None]).sum(1) / ww.sum(1)[:, None] * np.clip(1 - (dist[:, :1] - 2) / S["reach"], 0, 1)
        e = np.zeros((n, n, 3)); e[on] = np.clip(val * S["step"], -S["limit"], S["limit"]); d, (iy, ix) = nd.distance_transform_edt(~on, return_indices=True); e = e[iy, ix] * (d < 6)[..., None]; lay[i] += e.reshape(s, 2, s, 2, 3).mean((1, 3))          # 텍스처의 조각 밖으로 몇 칸 넓혀서 이음매를 막는다
        if f: lay[i] += nd.gaussian_filter(H, (.8, .8, 0)).reshape(s, 2, s, 2, 3).mean((1, 3)) * f.get("step", 1)
    Image.fromarray((128 + 127 * np.clip(lay / far, -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:7])
