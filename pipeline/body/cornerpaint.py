"""cornerpaint.py: 눈머리(눈물언덕)나 콧구멍 같은 작은 곳을 원본의 자리에 그대로 다시 그린다.

    python3 pipeline/body/cornerpaint.py <설정.json> <모델.glb> <낮 폴더> <지금 텍스처.png> <나갈 텍스처.png> [설정의 이름, 기본 eye_corner]

anglepaint.py는 두 그림의 눈꺼풀을 특징점으로 겹친 뒤에 옮긴다. 게임의 눈머리가 원본보다 몇 mm 짧게 끝나면 원본의 눈머리가 그만큼 눌려서 허연 얼룩이 된다(12-29).
여기서는 겹치지 않고, 같은 카메라로 찍은 두 그림의 같은 화소끼리 비를 내서 텍스처에 곱한다. 그래서 짧은 만큼 남는 살에 원본의 흰자 끝과 붉은 살이 제자리에 들어간다.
설정: eye_corner, nostril = {shot 쓸 그림의 이름, areas 눈마다의 다각형(얼굴의 가운데에서 잰 mm), soft 가장자리가 흐려지는 폭(mm), limit 한 번에 고치는 한도(2의 거듭제곱), low 가장 어두운 값}. 값은 Claude가 정했다
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "..", "people", "turn"), os.path.join(HERE, "..", "people"), HERE]
import facescore as F  # noqa: E402
from neckedge import look  # noqa: E402
sys.path[:0] = [os.path.join(HERE, "..", "people", "turn"), os.path.join(HERE, "..", "people")]
import common, ingame  # noqa: E402
from paint import texels  # noqa: E402


def main(cfg, glb, shots, tex, dest, key="eye_corner"):
    cfg = json.load(open(cfg)); E = cfg[key]; k = E["shot"]; V = F.Video(cfg, os.environ.get("FRAMES", os.path.join(os.path.dirname(os.path.abspath(dest)), "video"))); q = json.load(open(shots + "/cams.json"))[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3]
    png = "%s/noon-%s.png" % (shots, k); im = np.asarray(Image.open(png).convert("RGB")); H, W = im.shape[:2]; a = cv2.warpAffine(V.image(q["video"], q["frame"]), np.array([[1, 0, W / 2 - p[4]], [0, 1, H / 2 - p[5]]], float), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE); la, lb = F.lin(a), F.lin(im)
    m = np.zeros((H, W), np.uint8); [cv2.fillPoly(m, [np.round(np.array(z) * mm + [W / 2, H / 2]).astype(np.int32)], 1) for z in E["areas"]]; on = np.clip(nd.distance_transform_edt(m) / (E["soft"] * mm), 0, 1); on = on * on * (3 - 2 * on)
    ring = nd.binary_dilation(m > 0, iterations=int(4 * mm)) & (m == 0); K = np.median(la[ring], 0).mean() / np.median(lb[ring], 0).mean(); r = np.clip(np.log2(la + E["low"]) - np.log2(lb * K + E["low"]), -E["limit"], E["limit"])        # 둘레의 살로 노출을 맞춘다
    pr, names, inv = ingame.read_glb(glb); order = [o for o in pr if pr[o]["v"] is not None]; off = np.cumsum([0] + [len(pr[o]["v"]) for o in order]); tri = np.concatenate([pr[o]["t"] + n for o, n in zip(order, off)]); part = np.concatenate([np.full(len(pr[o]["t"]), i) for i, o in enumerate(order)])
    uv = np.concatenate([pr[o]["uv"][pr[o]["t"]] if pr[o]["uv"] is not None else np.zeros((len(pr[o]["t"]), 3, 2)) for o in order]); T = np.asarray(Image.open(tex)).copy(); s = T.shape[0]; x0, y0, _ = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]["eye"]; c = uv.mean(1) * s
    sel = np.nonzero((part == order.index("skin")) & ~((c[:, 0] > x0) & (c[:, 1] > y0)))[0]; t, w = texels(common.GL(s, s, 1), uv[sel], s); at = t >= 0; sh = ingame.Shot(png); Q = np.concatenate([sh.project(sh.pose(names, inv, pr[o])) for o in order]); px, see = look(common.GL(W, H), Q, tri, uv, np.zeros(len(tri), int), sel, (t, w), 1 / 2.06)
    g = np.stack([nd.map_coordinates(r[..., j], px[at].T[::-1], order=1, mode="nearest") for j in range(3)], -1); f = nd.map_coordinates(on, px[at].T[::-1], order=1) * (see[at] > .1); lin = F.lin(T[..., :3])
    v = np.zeros((s, s, 3)); z = np.zeros((s, s)); v[at] = g * f[:, None]; z[at] = f; lin = lin * 2 ** v; out = np.where(lin > .0031308, 1.055 * np.maximum(lin, 1e-9) ** (1 / 2.4) - .055, 12.92 * lin); T[z > 0, :3] = np.clip(out[z > 0] * 255 + .5, 0, 255).astype(np.uint8)
    Image.fromarray(T).save(dest); print("저장", dest, "고친 자리 %d개" % (z > .01).sum())


if __name__ == "__main__": main(*sys.argv[1:7])
