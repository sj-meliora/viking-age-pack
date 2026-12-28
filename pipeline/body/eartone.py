"""eartone.py: 빛을 등진 귀의 밝기를 원본에 맞춘다(각도별 빛 지도의 귀 자리만).

    python3 pipeline/body/eartone.py <설정.json> <모델.glb> <찍은 폴더> <지금 지도.png> <나갈 png>

셰이더는 귀에 그늘을 지우지 않는다(귀의 골이 새까매지지 않게). 그래서 정면에서 빛을 등진 쪽의 귀가 원본보다 두 배쯤 밝다. 원본과 게임의 귀는 테두리가 몇 mm 어긋나서 화소끼리 맞댈 수 없으므로,
두 그림에서 귀의 같은 부분(귓바퀴, 안쪽, 귓불)을 상자로 정해 가운데값을 재고, 그 비를 귀의 높이를 따라 이어서 그 각도의 층에만 곱한다. 다른 각도는 바뀌지 않는다.

설정(ear_tone): tint 색을 옮기는 한도(2의 거듭제곱), list [{view 재는 각도, layer 지도에서 그 각도의 층(0 오른쪽 옆 ~ 4 왼쪽 옆, 정면은 2), at [[높이(m), 원본의 상자 [x0, y0, x1, y1], 게임의 상자], ...](얼굴의 가운데에서 mm),
step 재서 나온 차이 가운데 더하는 몫, poly 텍스처(2048)에서 귀의 다각형, feather 가장자리가 옅어지는 폭(화소)}]. 지도의 한도는 face_turn.range를 쓴다
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
sys.path.insert(0, os.path.join(F.ROOT, "pipeline/people/turn"))


def main(cfg, glb, shots, old, dest):
    cfg = json.load(open(cfg)); S = cfg["ear_tone"]; R = cfg["face_turn"].get("range", 1.0); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]; pr = ingame.read_glb(glb)[0]["skin"]; cam = json.load(open(os.path.join(shots, "cams.json"))); im = np.asarray(Image.open(old).convert("RGB"), float); s = im.shape[1]; n = A["size"]
    out = (im.reshape(5, s, s, 3) - 128) / 127 * R; uv = pr["uv"][pr["t"]]; c = uv.mean(1) * n; ok = ~((c[:, 0] > A["eye"][0]) & (c[:, 1] > A["eye"][1])); X = pr["v"][pr["t"]][ok]; t, w = texels(common.GL(s, s, 1), uv[ok], s); on = t >= 0; high = np.zeros((s, s)); high[on] = (X[t[on]][..., 1] * w[on]).sum(1)
    med = lambda a, cx, cy, q, b: np.median(F.lin(a[int(cy + b[1] * q):int(cy + b[3] * q) + 1, int(cx + b[0] * q):int(cx + b[2] * q) + 1]).reshape(-1, 3), 0)
    for o in S["list"]:
        q = cam[o["view"]]; p = V.P[q["video"]][q["frame"]]; a = V.image(q["video"], q["frame"]); g = np.asarray(Image.open(os.path.join(shots, "noon-%s.png" % o["view"])).convert("RGB")); H, W = g.shape[:2]; r = []
        for z, bo, bg in o["at"]:
            x, y = med(a, p[4], p[5], p[3], bo), med(g, W / 2, H / 2, 2.06, bg); r.append(np.log2((x + 2e-3) / (y + 2e-3))); print("%s 높이 %.3f: 원본 %s, 게임 %s, 비 %s" % (o["view"], z, np.round(x, 3), np.round(y, 3), np.round(2 ** r[-1], 2)))
        r = np.array(r); r = r.mean(1, keepdims=True) + np.clip(r - r.mean(1, keepdims=True), -S["tint"], S["tint"]); zs = np.array([v[0] for v in o["at"]]); k = np.argsort(zs); add = np.stack([np.interp(high, zs[k], r[k, j]) for j in range(3)], -1) * o["step"]
        m = Image.new("L", (n, n)); ImageDraw.Draw(m).polygon([tuple(v) for v in o["poly"]], fill=255); f = o["feather"]; m = nd.gaussian_filter(np.clip(nd.distance_transform_edt(np.asarray(m) > 0) / f, 0, 1), f / 4).reshape(s, n // s, s, n // s).mean((1, 3)) * on
        was = out[o["layer"]].copy(); out[o["layer"]] = np.clip(was + add * m[..., None], -R, R); print("  귀의 칸 %d개, 한도에 걸려 못 더한 몫(가운데값) %.2f" % ((m > .9).sum(), np.median((out[o["layer"]] - was - add * m[..., None])[m > .9])))
    e = nd.distance_transform_edt(~on, return_indices=True); ring = (e[0] > 0) & (e[0] < 4); out[:, ring] = out[:, e[1][0][ring], e[1][1][ring]]
    Image.fromarray((128 + 127 * np.clip(out / R, -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:6])
