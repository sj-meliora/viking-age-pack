"""rim.py: 얼굴 둘레가 매끄러운지 모든 방향에서 잰다 (Claude가 정한 방법. 사용자, 01-02: "얼굴 둘레를 전반적으로 체크해서 매끄러운지 체크해줘")

    python3 pipeline/body/rim.py <설정.json> <모델 폴더> <그림 폴더,...> <나갈 폴더> [이름의 조각,...]

shoot.py가 찍은 그림마다, 얼굴과 목이 만나는 선을 따라 폭 1~4 mm의 줄이 얼마나 센지를 jawlines.py의 줄 재기로 잰다. 견주는 값은 같은 그림에서 그 선에서 12~30 mm 떨어진 볼과 목의 살이다.
자리: 귀 앞(귀 앞의 선), 귀 밑(귓불에서 뒷목까지), 턱 옆(귓불에서 턱의 앞까지), 턱 밑. 왼쪽과 오른쪽을 따로 잰다. 몫이 1에 가까울수록 둘레와 구별되지 않는다.
나갈 폴더에 rim.json과, 몫이 큰 그림부터 줄의 세기를 겹쳐 그린 rim.jpg를 남긴다.
"""
import json, os, sys
import multiprocessing as mp
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import bodyscore as B, closing as K, common as C, jawlines as JL

PX = JL.PX; G = {}
ZONE = ["귀 앞", "귀 밑", "턱 옆", "턱 밑"]


def one(a):
    png, name = a; m = K.maps(G["gl"], png); mm = float(m["mm"]); s = PX / mm; g = lambda x: cv2.resize(x, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST); im = cv2.resize(np.asarray(Image.open(png).convert("RGB")), None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR).astype(float); who, at, face, z = g(m["who"]), g(m["at"]), g(m["face"]), g(m["z"]); q = ((who == 1) | (who == 2)) & (face > .15)
    use = q & ~(nd.maximum_filter(z, 5) - nd.minimum_filter(z, 5) > .008); use = nd.binary_erosion(use, iterations=max(int(.8 * PX), 1)); far = np.full(who.shape, 99.); k = use & (at[..., 1] < 1.56) & (at[..., 1] > 1.40); d, i = G["tree"].query(at[k], distance_upper_bound=.05); far[k] = d * 1000; near = np.zeros(who.shape + (3,)); ok = np.isfinite(d); j = np.argwhere(k)[ok]; near[j[:, 0], j[:, 1]] = G["seam"][i[ok]]
    e, _ = JL.lines(im, use, G["jl"]); out = {}; rest = use & (far > 12) & (far < 30) & (nd.distance_transform_edt(use) > 2 * PX); base = float(np.percentile(e[rest], 90)) if rest.sum() > 400 else None
    if base is None: return name, {}, None
    y, zz = near[..., 1], near[..., 2]; band = use & (far < 6); cut = [band & (y > 1.500) & (zz > .02), band & (zz <= .012), band & (y <= 1.500) & (zz > .012) & (zz < .075), band & (zz >= .075)]; worst = (0, None)
    for n, c in zip(ZONE, cut):
        for sd, t in ((1, "왼"), (-1, "오")):
            w = c & (at[..., 0] * sd > .004)
            if w.sum() < 250: continue
            sm = nd.uniform_filter(np.where(w, e, 0), 2 * PX) / np.maximum(nd.uniform_filter(w.astype(float), 2 * PX), .3); p = np.unravel_index(np.where(w, sm, 0).argmax(), w.shape); v = float(np.percentile(e[w], 90)); out[n + " " + t] = [round(v / base, 2), round(float(sm[p]) / base, 2), [int(p[1] / s), int(p[0] / s)]]
            if sm[p] / base > worst[0]: worst = (float(sm[p]) / base, n + " " + t)
    h = np.clip(e / base / 4, 0, 1); v = im.copy(); v[use] = v[use] * .75 + 40; heat = (use & (h > .45)); v[heat] = v[heat] * .35 + np.array([255, 30, 30]) * .65; yy, xx = np.nonzero(far < 30); c = (slice(max(yy.min() - 60, 0), yy.max() + 60), slice(max(xx.min() - 60, 0), xx.max() + 60)) if len(yy) else (slice(None),) * 2
    return name, out, (worst, np.concatenate([im[c], v[c]], 1).clip(0, 255).astype(np.uint8))


def main(cfg, model, films, dest, only=""):
    cv2.setNumThreads(1); os.makedirs(dest, exist_ok=True); c = C.config(cfg); gl = K.model(model); sm = JL.seam(gl); G.update(gl=gl, jl=c["jaw_lines"], seam=sm, tree=cKDTree(sm)); jobs = [(os.path.join(f, p), (os.path.basename(f) + "/" if "," in films else "") + p[:-4]) for f in films.split(",") for p in sorted(os.listdir(f)) if p.endswith(".png") and "warm" not in p and (not only or any(x in p for x in only.split(",")))]
    with mp.get_context("fork").Pool(3) as po: R = po.map(one, jobs, 1)
    json.dump({n: o for n, o, _ in R if o}, open(dest + "/rim.json", "w"), ensure_ascii=False, indent=0); keys = [z + " " + t for z in ZONE for t in ("왼", "오")]; print("%-24s" % "그림", " ".join("%-7s" % k for k in keys), "(90%의 몫/가장 센 2 mm의 몫)")
    for n, o, _ in R:
        if o: print("%-24s" % n, " ".join("%3.1f/%-3.1f" % tuple(o[k][:2]) if k in o else "   ·   " for k in keys))
    S = sorted([(w[0], n, w[1], im) for n, o, x in R if x for w, im in [x] if w[1]], key=lambda a: -a[0])[:12]; f = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 22); T = []
    for v, n, k, im in S: t = Image.fromarray(im); t = t.resize((int(t.width * 420 / t.height), 420), Image.LANCZOS); o = Image.new("RGB", (t.width, 450), "white"); o.paste(t, (0, 30)); ImageDraw.Draw(o).text((4, 2), "%s  %s  %.1f" % (n.replace("noon-", ""), k, v), fill=(0, 0, 0), font=f); T.append(o)
    W = max(t.width for t in T); O = Image.new("RGB", (W * 2 + 10, 456 * ((len(T) + 1) // 2)), "white"); [O.paste(t, (i % 2 * (W + 10), i // 2 * 456)) for i, t in enumerate(T)]; O.save(dest + "/rim.jpg", quality=90); print(O.size)


if __name__ == "__main__": main(*sys.argv[1:6])
