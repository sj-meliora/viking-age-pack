"""hairlight.py: 머리카락(살에 그린 것과 메시)의 넓은 명암을 원본 영상에 맞춘 목표 그림을 만든다.

    MODELS=<폴더> python3 pipeline/body/hairlight.py <설정.json> <낮 폴더> <나갈 폴더>
    python3 pipeline/body/relight.py <설정.json> <모델.glb> <나갈 폴더> <낮 폴더> <지금 지도 폴더> <새 지도 폴더>            # 살에 그린 머리카락
    python3 pipeline/body/relight.py <설정.json> <모델.glb> <나갈 폴더> <낮 폴더> <지금 지도 폴더> <새 지도 폴더> --hair     # 머리카락의 메시

faceturn.py는 얼굴에서 30 mm 안의 머리카락만 살과 함께 재서, 정면에서 머리띠 앞의 머리카락이 원본보다 밝고 60도에서는 관자놀이의 머리카락이 원본보다 어두웠다(12-29).
여기서는 두 그림에서 모두 머리카락인 화소의 명암을 넓게(soft mm) 번지게 해서 비를 재고, 게임의 그림에 곱한다. 가닥의 결은 그대로 남는다. 얼굴과 머리띠는 건드리지 않는다. 노출은 얼굴의 살로 맞춘다.
설정: hair_light = {soft 번지는 폭(mm), step 한 번에 고치는 몫, limit 한 번에 고치는 한도(2의 거듭제곱), tint 색조의 차이를 따르는 몫}. 값은 Claude가 정했다
"""
import json, os, shutil, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F


def main(cfg, shots, dest):
    cfg = json.load(open(cfg)); E = {"soft": 4.0, "step": 0.9, "limit": 1.0, "tint": 0.4, **cfg.get("hair_light", {})}; os.makedirs(dest, exist_ok=True); T = F.Tools(); V = F.Video(cfg, os.environ.get("FRAMES", os.path.join(os.path.dirname(os.path.abspath(dest)), "video"))); cams = json.load(open(shots + "/cams.json")); shutil.copy(shots + "/cams.json", dest)
    for k in cfg["face_turn"]["shots"]:
        q = cams[k]; p = V.P[q["video"]][q["frame"]]; mm = p[3]; a = V.image(q["video"], q["frame"]); im = np.asarray(Image.open("%s/noon-%s.png" % (shots, k)).convert("RGB")); h, w = im.shape[:2]
        M = np.array([[1, 0, w / 2 - p[4]], [0, 1, h / 2 - p[5]]], float); a = cv2.warpAffine(a, M, (w, h), borderMode=cv2.BORDER_REPLICATE); pa = T.points(a); ha, hb = F.head(T, a, pa), F.head(T, im, T.points(im, pa)); la, lb = F.lin(a), F.lin(im)      # 카메라의 자리가 같으므로 가운데만 맞추면 겹친다
        s = nd.binary_erosion(ha["face"] & hb["face"], iterations=6); K = np.median(la[s], 0).mean() / np.median(lb[s], 0).mean(); m = nd.binary_erosion(ha["hair"] & hb["hair"], iterations=2); r = E["soft"] * mm; n = nd.gaussian_filter(m.astype(float), r) + 1e-6
        blur = lambda c: np.stack([nd.gaussian_filter(c[..., i] * m, r) for i in range(3)], -1) / n[..., None]; g = np.log2(blur(la) + 2e-3) - np.log2(blur(lb * K) + 2e-3); mean = g.mean(-1, keepdims=True); g = mean + E["tint"] * (g - mean)
        on = nd.gaussian_filter((hb["hair"] & (n > .12)).astype(float), .5 * mm) * np.clip((n - .12) / .15, 0, 1); out = lb * 2 ** (np.clip(g * E["step"], -E["limit"], E["limit"]) * on[..., None]); out = np.where(out > .0031308, 1.055 * np.maximum(out, 1e-9) ** (1 / 2.4) - .055, 12.92 * out)
        Image.fromarray(np.clip(out * 255 + .5, 0, 255).astype(np.uint8)).save("%s/noon-%s.png" % (dest, k)); print("%s: 머리카락의 화소 %d개, 밝기의 차이(2의 거듭제곱) 가운데 %+.2f, 5~95%% %+.2f~%+.2f" % (k, m.sum(), np.median(mean[m]), *np.percentile(mean[m], [5, 95])))


if __name__ == "__main__": main(*sys.argv[1:4])
