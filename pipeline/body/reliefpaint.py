"""reliefpaint.py: 원본의 은은한 굴곡(빗장뼈, 삼각근의 골, 갈비뼈의 아치 같은 몇 mm~2 cm의 명암)이 게임에서 약한 만큼만 몸의 텍스처에 더한다

    MODELS=<폴더> python3 pipeline/body/reliefpaint.py <설정.json> <작업 폴더> <glb> <지금 몸 텍스처.png> <고른 빛의 폴더> <나갈 텍스처.png> [--set=<이름>]

evenskin.py는 T 자세 그림에서 온 얼룩을 지우려고 살의 밝기를 9~24 mm로 편다. 그래서 얼룩과 함께 굴곡의 명암도 없어져, 게임의 살은 모양이 맞아도 매끈하기만 했다(12-29에 재니 굴곡의 세기가 원본의 1/3~1/2였다).
이 스크립트는 맨 마지막에 돌린다. 앞의 차례(bodypaint, evenskin, bowpaint, cuppaint, bottompaint)를 다시 돌리면 더한 굴곡이 지워지므로 이것도 다시 돌린다.
  1. 원본과 게임의 그림을 같은 칸에 놓고(bodyscore.py), 밝기의 로그에서 가는 결과 넓은 명암을 뺀 띠만 남긴다. 작은 어두운 점(점, 주근깨)은 먼저 메운다.
  2. 원본의 띠를 T, 게임의 띠를 C라고 하면, T 쪽으로 모자란 만큼만 더한다. C가 이미 더 세거나 T가 0에 가까우면 그대로 둔다. 그래서 우리가 더한 빗장뼈와 어깨뼈의 명암은 지워지지 않는다.
  3. 원본은 빛이 한쪽에서 왔으므로 좌우를 평균해서 쓴다. 수영복, 머리카락, 윤곽의 둘레, 팔이 몸통을 가리는 경계의 둘레는 빼고, 그 둘레에서는 서서히 0으로 줄인다.
설정의 relief_paint: spot 이보다 작은 어두운 점은 메운다(mm), limit 더하는 한도(2의 거듭제곱), face 살이 카메라를 보는 정도가 앞의 값이면 몫 0, 뒤의 값이면 1, edge 뺀 곳의 둘레에서 몫이 다 차는 거리(mm), apart 팔이 몸통을 가리는 경계에서 이만큼(mm)은 읽지 않는다, jump [깊이가 한 번에 바뀌는 정도, 거리](mm) 살이 살을 가리는 다른 경계에서 이 거리 안은 읽지 않는다,
parts 부위: [띠의 가는 쪽(mm), 넓은 쪽(mm), 더하는 몫, 읽을 장의 목록(없거나 null이면 모두), 원본에 없는 굴곡을 지우는 정도(0~1, 없으면 0)]. 적지 않은 부위는 고치지 않는다. 상완은 옆 그림만, 몸통은 앞과 뒤 그림만 읽는다: 팔과 몸통이 맞닿아 보이는 그림에서는 그 사이의 그늘이 세로 띠로 옮겨졌다.
red: [붉은 기에서 모자란 만큼 더하는 몫, 한도(2의 거듭제곱)]. 빗장뼈의 둘레, 무릎처럼 피가 비치는 자리의 붉은 기가 없으면 살이 인형 같아 보인다. 없으면 붉은 기는 고치지 않는다.
arm_fit: 참이면 원본의 팔을 게임의 팔 자리로 옮겨 놓고 읽는다(armfit.py)
agree: 좌우가 함께 가진 굴곡만 더하는 정도(0~1). 갈비뼈의 아치와 빗장뼈는 좌우에 다 있고, 살의 얼룩은 한쪽에만 있다. 1이면 좌우의 부호가 같을 때 작은 쪽만 더한다.
fade: 팔과 몸통의 경계나 살이 살을 가리는 경계에서 몫이 다 차는 거리(mm, 없으면 edge와 같다). 무게를 줄이기만 하면 뒤에서 무게로 나눌 때 되살아나서 선으로 끊겨 보였다. 가장 잘 보인 장의 몫을 마지막에 한 번 더 곱한다.
one_side: {부위: [밝기, 붉은 기]} 좌우를 평균하지 않고 읽은 쪽의 값을 그대로 쓰는 몫(0~1). 원본의 빛은 한쪽에서 와서, 빗장뼈의 머리처럼 볼록한 곳은 한쪽이 밝고 다른 쪽이 어둡다. 평균하면 서로 지워져 가슴팍의 굴곡이 8분의 1만 옮겨졌다(12-29).
sets: {이름: 위의 값 가운데 바꿀 것}. --set=이름으로 한 자리만 다른 값으로 한 번 더 옮긴다. 어깨뼈의 끝(견봉)은 끈과 머리카락, 윤곽에서 2~3 cm 안에 있어서, 가장자리에서 줄이는 거리(edge)를 짧게 해야 턱 밑의 그늘이 옮겨진다.
skip: [{at 묶은 자세의 자리(m, 왼쪽), r [안, 밖](m)}] 고치지 않을 자리. 겨드랑이의 주름은 자리가 몇 mm만 어긋나도 옆에 밝은 점이 생긴다.
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import scipy.sparse as sp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armfit as AF
import bodypaint as BP
import bodyscore as B
import common as C
import judge as J
import views as VW

Y = np.array([.2126, .7152, .0722])
RED = np.array([.77, -.23, -.23])                                                       # 밝기를 지키면서 붉은 기(R과 G의 비)만 1단 옮길 때 빛깔마다 더하는 값


key = lambda v: (*v[:2], v[4] if len(v) > 4 else 0)                                          # 띠의 두 굵기와, 원본에 없는 굴곡을 지우는 정도


class Low:
    """읽을 수 있는 화소(m)만으로 흐리게 한다. 화소마다 둘레의 값에 기울어진 평면을 맞추고 그 가운데의 값을 쓴다.
    둘레의 평균을 그대로 쓰면, 팔과 몸통이 맞닿은 경계에서는 한쪽 화소만 평균하게 되어 몸이 서서히 어두워지는 기울기가 굴곡으로 남는다. 등의 옆과 팔의 안쪽에 흉터 같은 선이 생겼다(12-29)"""

    def __init__(self, m, mm):
        self.m, self.mm, self.kept = m, mm, {}; self.y, self.x = np.mgrid[:m.shape[0], :m.shape[1]].astype(np.float32); self.m = m.astype(np.float32)

    def __call__(self, a, s):
        s = s * self.mm; f = lambda v: nd.gaussian_filter(v * self.m, s); x, y = self.x, self.y
        if s not in self.kept:
            w = np.maximum(f(np.ones_like(self.m)), 1e-3); mx, my = f(x) / w, f(y) / w; xx, yy, xy = f((x - self.x.mean()) ** 2) / w - (mx - self.x.mean()) ** 2, f((y - self.y.mean()) ** 2) / w - (my - self.y.mean()) ** 2, f((x - self.x.mean()) * (y - self.y.mean())) / w - (mx - self.x.mean()) * (my - self.y.mean())
            e = .15 * s * s; xx, yy = xx + e, yy + e; self.kept[s] = w, mx, my, xx, yy, xy, xx * yy - xy * xy                       # e: 읽을 화소가 적은 곳에서 평면이 멋대로 기울지 않게 한다
        w, mx, my, xx, yy, xy, det = self.kept[s]; out = []
        for i in range(a.shape[-1]):
            v = a[..., i].astype(np.float32); u = f(v) / w; cx, cy = f(v * (x - self.x.mean())) / w - u * (mx - self.x.mean()), f(v * (y - self.y.mean())) / w - u * (my - self.y.mean()); out.append(u + ((cx * yy - cy * xy) * (x - mx) + (cy * xx - cx * xy) * (y - my)) / det)
        return np.stack(out, -1)


def lack(A, bodyA, hairA, G, mm, o):
    """화소마다 원본의 굴곡 쪽으로 모자란 밝기(2의 거듭제곱, 띠마다)와, 쓸 수 있는 정도(0~1)"""
    hair = nd.binary_dilation(hairA | G.hair, iterations=max(2, int(5 * mm))); cloth = nd.binary_dilation(B.suit(A) | B.suit(G.im), iterations=max(1, int(3 * mm))); ok = nd.binary_erosion(bodyA & G.body, iterations=max(2, int(4 * mm))) & ~hair & ~cloth & (G.real > 0) & (G.real < 98)
    arm = np.isin(G.real, B.ARM + [1]); rest = (G.real > 1) & (G.real < 100) & ~arm; deep = np.where(G.z < 1e5, G.z, 0); line = nd.binary_dilation(arm, iterations=2) & nd.binary_dilation(rest, iterations=2) & (nd.grey_dilation(deep, size=3) - nd.grey_erosion(deep, size=3) > .018)
    far = np.full(ok.shape, 1e3); fade = o.get("fade", o["edge"])
    if line.any(): e = nd.distance_transform_edt(~line) / mm - o["apart"]; ok &= e > 0; far = e / fade
    jump = (nd.grey_dilation(deep, size=3) - nd.grey_erosion(deep, size=3) > o["jump"][0] / 1000) & (deep > 0); e = nd.distance_transform_edt(~jump) / mm - o["jump"][1] if jump.any() else far; ok &= e > 0; far = np.minimum(far, e / fade)       # 살이 살을 가리는 다른 곳(겨드랑이, 등 뒤의 팔)의 둘레
    A = np.stack([nd.grey_closing(A[..., i], size=max(3, int(o["spot"] * mm) | 1)) for i in range(3)], -1); m = ok.astype(float); F = []
    for x in (A, G.im): x = B.lin(x / 255.); f = np.log2(np.maximum(x, 2e-3)); F.append(np.stack([np.log2(np.maximum(x @ Y, 2e-3)), f[..., 0] - f[..., 1]], -1))                      # 밝기와 붉은 기
    low = Low(m, mm); bands = {}
    for v in o["parts"].values():
        a, b, u = key(v)
        if (a, b, u) not in bands: T, K = [low(f, a) - low(f, b) for f in F]; bands[a, b, u] = low((1 - u) * np.where(T > 0, np.clip(T - K, 0, np.maximum(T, 0)), np.clip(T - K, np.minimum(T, 0), 0)) + u * (T - K), 1.5)
    y, x = np.indices(ok.shape); far = np.minimum(far, np.minimum(np.minimum(y, ok.shape[0] - 1 - y), np.minimum(x, ok.shape[1] - 1 - x)) / mm / o.get("frame", 45))       # 사진의 가장자리에서 서서히 사라진다. 상반신 사진의 아래 끝이 허벅지에 곧은 가로선으로 남았다(12-29)
    t = np.clip(np.minimum(nd.distance_transform_edt(ok) / mm / o["edge"], far), 0, 1); return bands, np.where(ok, t * t * (3 - 2 * t), 0)


def shares(gl, p, k, w, names):
    """텍스처의 점마다 부위의 몫(부위가 바뀌는 곳에서 서서히 바뀐다). 부위를 삼각형마다 하나로 정하면 그 경계가 톱니처럼 보였다"""
    idx = {n: i for i, n in enumerate(gl.jname)}; at = lambda n: np.linalg.inv(gl.ibm[idx[n]])[:3, 3]; key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; t = key[p["tri"]]; part = np.zeros(n, int); part[key] = B.Game.part(gl, p, p["pos"], at)
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]); A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A = A + A.T; deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1); I = np.stack([part == list(B.PARTS).index(q) + 1 for q in names], 1).astype(float)
    for _ in range(24): I = .5 * I + .5 * (A @ I) / deg[:, None]
    return np.einsum("nk,nkd->nd", w, I[t[k]])


def main(cfg_path, work, glb, tex, studio, out, only=None):
    cfg = C.config(cfg_path); o = cfg["relief_paint"]; o = {**o, **o["sets"][only]} if only else o; gl = B.light_of(glb, J.Glb(glb)); rise = VW.rise_of(glb); pics = {k: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}
    im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = BP.texels(uv, p["tri"], size); T = p["tri"][k]; at = lambda V: np.einsum("nk,nkd->nd", w, V[T]); rest = at(p["pos"]); acc, tot, best = np.zeros((len(k), 2)), np.zeros(len(k)), np.zeros(len(k))
    legs = "다리" in o["parts"]
    P = shares(gl, p, k, w, list(o["parts"]))
    for shot in ("u0", "u90", "u180") + (("b0", "b90", "b180") if legs else ()):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot)); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bodyA, hairA, mm = B.original(cfg, pics, work, B.VIEW[shot[1:]], G, rise); dx = B.sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]
        if o.get("arm_fit"): A, bodyA, moved, info = AF.fit(A.astype(float), bodyA, G.real, G.z, mm, B.ARM, shot[1:] == "90"); A = np.clip(np.round(A), 0, 255).astype(np.uint8); print(shot, "팔을 옮긴 거리(mm, 평균과 최대)", [v[3:] for v in info])
        bands, ok = lack(A, bodyA, hairA, G, mm, o)
        X = at(G.X["limb"]); q, z = G.project(X); x, y = np.round(q[:, 0]).astype(int), np.round(q[:, 1]).astype(int); s = (x >= 0) & (x < G.w) & (y >= 0) & (y < G.h); x, y = np.clip(x, 0, G.w - 1), np.clip(y, 0, G.h - 1)
        nz = np.clip(G.n[y, x, 2], 0, 1); s &= np.abs(z - G.z[y, x]) < .006 + .0015 * np.sqrt(1 - nz ** 2) / np.maximum(nz, .1); t = np.clip((nz - o["face"][0]) / (o["face"][1] - o["face"][0]), 0, 1)
        read = {b: np.stack([nd.map_coordinates(d[..., i], [np.clip(q[:, 1], 0, G.h - 1), np.clip(q[:, 0], 0, G.w - 1)], order=1) for i in range(2)], -1) for b, d in bands.items()}; use = [i for i, v in enumerate(o["parts"].values()) if len(v) < 4 or not v[3] or shot in v[3]]; val = list(o["parts"].values())
        h = np.where(s, t * t * (3 - 2 * t) * ok[y, x], 0) * (BP.rim(s, r, c, k, p, uv, size, o["rim"]) if o.get("rim") else 1) * (4 if shot[0] == "u" else 1); acc += h[:, None] * sum((P[:, i, None] * val[i][2] * read[key(val[i])] for i in use), np.zeros((len(k), 2))); own = sum((P[:, i] for i in use), np.zeros(len(k))); tot += h * own; best = np.maximum(best, np.where(own > .02, h / (4 if shot[0] == "u" else 1), 0)); print(shot, "읽은 점 %d" % s.sum())
        del G, A, bands, read
    have = tot > .02; tree = cKDTree(rest[have]); di, ii = tree.query(rest * [-1, 1, 1], workers=-1); near = np.clip((.016 - di) / .008, 0, 1); ga, gb = near[:, None] * acc[have][ii], near * tot[have][ii]      # 몸의 좌우는 몇 mm 다르다. 4 mm 안에서만 찾았더니 평균한 곳과 한쪽만 읽은 곳이 톱니로 갈렸다
    g = (acc + ga) / np.maximum(tot + gb, 1e-6)[:, None]; own, other = acc / np.maximum(tot, 1e-6)[:, None], ga / np.maximum(gb, 1e-6)[:, None]; two = (np.clip(np.minimum(tot, gb) / .2, 0, 1) * o.get("agree", 0))[:, None]
    g = g * (1 - two) + np.where(own * other > 0, np.sign(own) * np.minimum(np.abs(own), np.abs(other)), 0) * two
    side = np.stack([sum(P[:, i] * v[c] for i, n in enumerate(o["parts"]) for q, v in o.get("one_side", {}).items() if q == n) if o.get("one_side") else np.zeros(len(k)) for c in (0, 1)], 1) * np.clip(tot / .2, 0, 1)[:, None]; g = g * (1 - side) + own * side; conf = np.clip(np.maximum(best, near * best[have][ii]) / .7, 0, 1); conf = conf * conf * (3 - 2 * conf); top = np.array([o["limit"], o.get("red", [0, 0])[1]]); g = np.clip(g * conf[:, None] * [1, o.get("red", [0, 0])[0]], -top, top)           # 좌우의 평균. 읽지 못한 곳에서는 0
    for q in o.get("skip", []): e = np.linalg.norm(np.c_[np.abs(rest[:, 0]), rest[:, 1:]] - np.array(q["at"]), axis=1); g *= np.clip((e - q["r"][0]) / (q["r"][1] - q["r"][0]), 0, 1)[:, None]
    cloth = nd.distance_transform_edt(~nd.binary_dilation(B.suit(im[..., :3]), iterations=2))[r, c]; g *= np.clip(cloth / 12, 0, 1)[:, None]      # 수영복은 고치지 않는다
    new = im[..., :3].astype(float); new[r, c] = BP.to_srgb(np.clip(B.lin(im[r, c, :3] / 255.) * 2 ** (g[:, :1] + g[:, 1:] * RED), 0, 1)) * 255; inside = np.zeros((size, size), bool); inside[r, c] = True
    i = nd.distance_transform_edt(~inside, return_distances=True, return_indices=True); pad = (i[0] > 0) & (i[0] < 9); new[pad] = new[tuple(i[1][:, pad])]; im[..., :3] = np.clip(np.round(new), 0, 255); Image.fromarray(im).save(out)
    print("더한 굴곡(2의 거듭제곱) p5~p95 %.3f~%.3f, 나간 파일 %s" % (*np.percentile(g[conf > .5, 0], (5, 95)), out))


if __name__ == "__main__": main(*sys.argv[1:7], only=next((v[6:] for v in sys.argv if v.startswith("--set=")), None))
