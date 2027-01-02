"""redline.py: 허벅지 뒤의 가는 붉은 가로줄만 지운다. 엉덩이 밑의 주름과 둘레의 명암은 건드리지 않는다

    python3 pipeline/body/redline.py <설정.json> <glb> <지금 몸 텍스처.png> <나갈 텍스처.png>

0.1.230의 엉덩이 밑을 고칠 때(foldpaint.py) 접힌 선 밑에 굵기 2~3 mm의 붉은 줄이 생겼다(사용자, 12-31 밤: "양쪽 허벅지 뒤에 가로로 붉은 줄"). 처음에는 그 둘레를 넓게 펴서 고쳤는데, 볼륨을 만들던 주름까지 없어져서 사용자가 물렸다("엉덩이의 주름은 볼륨감 때문에 좋았던거고 붉은 가로줄만 문제인데 둘다 날렸고").
그래서 둘레보다 붉은 정도(Lab의 a)로 줄을 찾고, 줄의 화소만 바로 위와 아래의 살로 바꾼다.
설정 red_line: band [위, 아래](묶은 자세의 높이, m), seed 줄의 씨로 볼 붉은 정도의 차이, edge 씨에서 이어지는 가장자리로 볼 차이, wide 둘레의 색을 재는 세로 폭(mm), grow 줄의 둘레로 더 넓히는 폭(mm), step 살을 가져오는 위아래의 거리(mm). 값은 Claude가 정했다
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP


def main(cfg, glb, tex, out):
    o = C.config(cfg)["red_line"]; gl = J.Glb(glb); p = next(p for p in gl.prims if p["name"] == "limb"); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float)
    raw = np.asarray(Image.open(tex)); im = raw.astype(float); (r, c), k, w = BP.texels(uv, p["tri"], len(im)); t = p["tri"][k]; P = (p["pos"].astype(float)[t] * w[..., None]).sum(1); legs = np.array([any(a in n for a in ("leg", "thigh", "hips")) for n in gl.jname]); leg = ((p["w"] * legs[p["j"]]).sum(1)[t] * w).sum(1) > .9      # 손은 같은 높이에 있어서 뼈로 가른다
    hi, lo = o["band"]; i = np.flatnonzero(leg & (P[:, 1] > lo - .02) & (P[:, 1] < hi + .02)); P, r, c = P[i], r[i], c[i]; v = B.lin(im[r, c, :3] / 255.); L = B.lab(v); hit = np.zeros(len(P), bool)
    for sg in (1, -1):          # 다리마다 (각도, 높이)의 칸에 편다
        s = np.flatnonzero((P[:, 0] * sg > 0) & (L[:, 2] > 4)); x, _, z = np.median(P[s], 0); a = ((np.degrees(np.arctan2((P[s, 0] - x) * sg, z - P[s, 2])) + 180) / 2).astype(int); b = ((P[s, 1] - lo + .02) / .0005).astype(int); S = (181, int((hi - lo + .04) / .0005) + 1); f = a * S[1] + b
        n = np.bincount(f, minlength=S[0] * S[1]).reshape(S).astype(float); A = nd.gaussian_filter(np.bincount(f, L[s, 1], S[0] * S[1]).reshape(S), (.8, 1)) / np.maximum(nd.gaussian_filter(n, (.8, 1)), 1e-6); m = (nd.gaussian_filter(n, (.8, 1)) > 1e-3).astype(float); mm = lambda e: nd.gaussian_filter(e, (0, o["wide"] / .5)); D = np.where(m > 0, A - mm(A * m) / np.maximum(mm(m), 1e-6), 0); D[:, :40] = 0; D[:, -40:] = 0
        lab, _ = nd.label(D > o["edge"]); good = [j for j in np.unique(lab[D > o["seed"]]) if j and np.ptp(np.nonzero(lab == j)[0]) > 2 * np.ptp(np.nonzero(lab == j)[1]) * .5 / 2.4 and np.ptp(np.nonzero(lab == j)[0]) >= 3]; M = np.isin(lab, good); M = nd.binary_dilation(M, np.ones((3, 1))) if M.any() else M; hit[s] = M[a, b]; print("다리 %s: 줄 %d개, 화소 %d개" % ("왼쪽" if sg > 0 else "오른쪽", len(good), hit[s].sum()))
    if not hit.any(): return Image.fromarray(raw).save(out)
    d = cKDTree(P[hit]).query(P)[0] * 1000; near = np.flatnonzero(d < o["grow"] + 1.5); mix = np.clip((o["grow"] + 1.5 - d[near]) / 1.5, 0, 1)[:, None]; clean = np.flatnonzero(d > o["grow"] + 1.5); T = cKDTree(P[clean]); up, dn = [(lambda e, j: (e, v[clean[j]]))(*T.query(P[near] + [0, s * o["step"] / 1000, 0])) for s in (1, -1)]
    new = (up[1] + dn[1]) / 2; got = v[near] * (1 - mix) + new * mix; res = raw.copy(); res[r[near], c[near], :3] = np.clip(np.round(B.srgb(got) * 255), 0, 255)
    full = np.zeros(raw.shape[:2], bool); (r0, c0), _, _ = BP.texels(uv, p["tri"], len(raw)); full[r0, c0] = True; put = np.zeros_like(full); put[r[near], c[near]] = True; e, at = nd.distance_transform_edt(~full, return_indices=True); pad = ~full & (e < 6) & put[tuple(at)]; res[pad, :3] = res[at[0][pad], at[1][pad], :3]; Image.fromarray(res).save(out); print("고친 화소 %d개, 저장 %s" % (len(near), out))


if __name__ == "__main__": main(*sys.argv[1:5])
