"""seamfilm.py: 귀와 얼굴의 면이 만나는 가는 선을, 게임에서 찍은 그림으로 재서 텍스처에서 지운다 (사용자, 01-01: 옆모습의 흠을 목록대로 고치기)

    python3 pipeline/body/seamfilm.py <설정.json> <모델 폴더> <그림 폴더> <나갈 폴더> [확인 그림.png 또는 ""] [쓸 그림의 설정 이름: shots(완전한 옆, 기본), wide(60도와 75도), front(30도와 45도)]

귀의 그늘(셰이더의 ear)은 텍스처의 자리로 정해져서, 텍스처의 색을 똑같이 맞춰도 선의 양쪽이 게임에서는 다르게 보인다. 그래서 찍은 그림에서 선을 찾고, 선의 둘레를 바깥의 살에서 이어 온 색으로 채운 그림을 만든 뒤, 그 그림과 찍은 그림의 비를 살 텍스처에 곱한다. 찍고 고치기를 두 번 하면 선이 사라진다.
설정 ear_seam.film: shots 완전한 옆에서 찍은 그림(카메라 이름), wide 60도와 75도에서 찍은 그림(그 각도에서만 보이는 선이 따로 있다), front 30도와 45도에서 귓불까지 크게 찍은 그림, box_front 그때 볼 상자들(없으면 box 하나), jump 이만큼 텍스처의 자리가 건너뛰면 선으로 본다, band [바깥의 살에서 이어 온 색으로 다 채우는 거리, 그만두는 거리](mm), soft 바깥의 살을 읽을 때 흐리는 폭(mm), most 한 번에 바꾸는 한도(log2). 값은 Claude가 정했다
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
import bodyscore as B, closing as K
from sideeye import step


def fill(v, hole):
    """구멍을 둘레의 값에서 고르게 이어 채운다(라플라스 방정식)"""
    n = np.full(hole.shape, -1); n[hole] = np.arange(hole.sum()); r, c = np.nonzero(hole); I, J, W, b, d = [], [], [], np.zeros((len(r), v.shape[2])), np.zeros(len(r))
    for a, e in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        y, x = np.clip(r + a, 0, hole.shape[0] - 1), np.clip(c + e, 0, hole.shape[1] - 1); inside = hole[y, x]; ok = inside | np.isfinite(v[y, x, 0]); d += ok; k = np.nonzero(inside)[0]; I.append(k); J.append(n[y[k], x[k]]); W.append(-np.ones(len(k))); k = np.nonzero(~inside & ok)[0]; b[k] += v[y[k], x[k]]
    I.append(np.arange(len(r))); J.append(np.arange(len(r))); W.append(np.maximum(d, 1e-3)); A = coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J)))).tocsc(); out = v.copy(); out[hole] = np.stack([spsolve(A, b[:, q]) for q in range(v.shape[2])], 1); return out


def main(cfg, src, shots, dst, pic=None, which="shots"):
    c = json.load(open(cfg)); o = c["ear_seam"]; f = o["film"]; B3 = f.get("box_" + which, [o["box"]]); gl = K.model(src); skin = np.asarray(Image.open(os.path.join(src, "lady-skin.png"))).copy(); S = skin.shape[0]; sumv, sumw, reach, show = np.zeros((S, S, 3)), np.zeros((S, S)), np.zeros((S, S)), []
    for name in f[which]:
        png = os.path.join(shots, "noon-%s.png" % name); m = K.maps(gl, png); im = np.asarray(Image.open(png).convert("RGB")).astype(float); mm = float(m["mm"]); at, uv = m["at"], m["uv"]; side = 1 if at[..., 0][m["who"] == 1].mean() > 0 else -1; flesh = (m["who"] == 1) & (at[..., 0] * side > 0)
        box = flesh & np.any([(at[..., 0] * side > b[0][0]) & (at[..., 1] > b[1][0]) & (at[..., 1] < b[1][1]) & (at[..., 2] > b[2][0]) & (at[..., 2] < b[2][1]) for b in B3], axis=0); line = np.zeros(box.shape, bool)
        for a in (0, 1): d = np.zeros(box.shape); d[tuple(slice(0, -1) if k == a else slice(None) for k in (0, 1))] = np.abs(np.diff(uv, axis=a)).max(-1); near = np.roll(box, -1, a); line |= (d > f["jump"]) & box & near
        r, x = np.nonzero(line); y0, y1, x0, x1 = max(r.min() - 60, 0), r.max() + 60, max(x.min() - 90, 0), x.max() + 90; q = lambda v: v[y0:y1, x0:x1]; line, fl, im, uv = q(line), q(flesh), q(im), q(uv); d = distance_transform_edt(~line) / mm; hole = (d < f["band"][0]) & fl; L = np.log2(B.lin(im / 255.) + .002); k = fl & ~hole; s = f["soft"] * mm; w = gaussian_filter(k.astype(float), s); low = np.stack([gaussian_filter(np.where(k, L[..., e], 0), s) for e in range(3)], -1) / np.maximum(w, 1e-4)[..., None]; known = np.where(k[..., None], low, np.nan)
        T = fill(known, hole); fade = 1 - step(f["band"][0], f["band"][1], d); own = fl & (fade > 0); w = gaussian_filter(own.astype(float), .6); now = np.stack([gaussian_filter(np.where(own, L[..., e], 0), .6) for e in range(3)], -1) / np.maximum(w, 1e-4)[..., None]; D = np.clip((T - now), -f["most"], f["most"]) * fade[..., None]; D[~own] = 0
        p = uv[own] * S - .5; i = np.floor(p).astype(int); u = p - i; v = D[own]
        for a in (0, 1):
            for e in (0, 1): h = (u[:, 0] if a else 1 - u[:, 0]) * (u[:, 1] if e else 1 - u[:, 1]); yy, xx = np.clip(i[:, 1] + e, 0, S - 1), np.clip(i[:, 0] + a, 0, S - 1); np.add.at(sumv, (yy, xx), v * h[:, None]); np.add.at(sumw, (yy, xx), h)
        out = np.clip(np.where(own[..., None], B.srgb(np.maximum(2 ** (L + D) - .002, 0)) * 255, im), 0, 255).astype(np.uint8); show.append(Image.fromarray(np.concatenate([im.astype(np.uint8), out], 1))); h_ = hole & own; print("%-6s 선의 둘레 %d화소, 밝기의 변화 평균 %.3f단, 큰 곳 %.2f단" % (name, h_.sum(), np.abs(D[h_]).mean(), np.percentile(np.abs(D[h_]), 99)))
    r, x = np.nonzero(sumw > 0); w_ = gaussian_filter(sumw, 1.1); g = np.stack([gaussian_filter(sumv[..., e], 1.1) for e in range(3)], -1) / np.maximum(w_, 1e-6)[..., None]; k = w_ > .02; a = B.lin(skin[k][:, :3] / 255.); skin[k, :3] = np.clip(np.round(B.srgb(np.clip(a * 2 ** g[k], 0, 1)) * 255), 0, 255); os.makedirs(dst, exist_ok=True)
    for n in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, n), os.path.join(dst, n))
    Image.fromarray(skin).save(os.path.join(dst, "lady-skin.png")); print("고친 칸 %d, 저장 %s" % (k.sum(), dst))
    if pic: h = max(i.height for i in show); P = Image.new("RGB", (sum(i.width + 6 for i in show), h)); x = 0; [(P.paste(i, (sum(j.width + 6 for j in show[:n]), 0))) for n, i in enumerate(show)]; P.save(pic)


if __name__ == "__main__": main(*sys.argv[1:5], *([sys.argv[5] or None] if len(sys.argv) > 5 else []), *sys.argv[6:7])
