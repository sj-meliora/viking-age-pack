"""bowpaint.py: 등의 끈과 매듭을 팔을 내린 뒤 그림의 모양 그대로 다시 칠하고, 그 둘레에 남은 옛 끈의 그림자와 흰 자국을 지운다

    MODELS=<폴더> python3 pipeline/body/bowpaint.py <설정.json> <작업 폴더> <찍은 glb> <지금 몸 텍스처.png> <고른 빛 폴더> <나갈 텍스처.png>

뒤 그림을 텍스처로 옮길 때 고리와 늘어진 끈이 텍스처의 칸 사이에서 토막토막 끊겼다(12-29).
  1. 뒤 그림(u180)을 게임에서 찍은 칸에 다시 그려서, 끈이 얼마나 덮는지(0~1)를 붉은색의 어두운 정도로 잰다.
  2. 등의 텍스처에서 옛 끈을 지우고, 넓게 고른 살빛으로 메운다. 등의 텍스처는 등뼈에서 둘로 나뉘어 있어서, 살을 따라 놓은 1 mm 칸에 모아 고른다.
  3. 텍스처의 칸이 화면에서 놓이는 자리의 값을 읽어 끈을 칠한다. 살에는 끈의 옅은 그림자를 더한다.
설정: back_bow = {x: 고치는 폭(가운데에서 m), z: [아래, 위](m), edge: 둘레에서 서서히 돌아가는 폭(m), even: 살빛을 고르는 반지름(m), hue: 빛깔을 고르는 반지름(m), cut: [끈으로 보기 시작하는 정도, 다 끈인 정도], shadow: 그림자의 세기, drop: 그림자가 놓이는 쪽(화소), join: 옛 끈과 만나는 바깥 폭(m)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW


def main(cfg_path, work, glb, tex, studio, out):
    cfg = C.config(cfg_path); o = cfg["back_bow"]; gl = J.Glb(glb); G = B.Game(gl, os.path.join(studio, "noon-u180.png")); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))["u180"]["feet"][2]
    pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; A, bA, hA, mm = B.original(cfg, pics, work, B.VIEW["180"], G, VW.rise_of(glb)); A = np.roll(A, B.sway(bA, hA, G.body, G.hair, mm), 1).astype(float)
    skin = nd.gaussian_filter(nd.grey_closing(A[..., 0], size=int(14 * mm) | 1), 4); ink_ = np.percentile(A[..., 0][B.suit(A.astype(np.uint8))], 30); a = np.clip((skin - A[..., 0]) / np.maximum(skin - ink_, 1), 0, 1); s = np.clip((a - o["cut"][0]) / (o["cut"][1] - o["cut"][0]), 0, 1); a = s * s * (3 - 2 * s)
    p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); t = p["tri"][k]; at = lambda q: (q[t] * w[..., None]).sum(1); P = at(p["pos"]); q = at(G.project(G.X["limb"])[0]); px = im[r, c, :3]; L = B.lin(px / 255.)
    d = np.stack([o["x"] - np.abs(P[:, 0]), P[:, 1] - o["z"][0], o["z"][1] - P[:, 1]], 1).min(1); box = (P[:, 2] < 0) & (d > -.02); inn = np.clip(d / o["edge"], 0, 1) * box                    # 등의 고치는 자리와 몫
    m_ = np.zeros((N, N), bool); m_[r, c] = B.suit(px[None].astype(np.uint8))[0]; lab, n = nd.label(m_, np.ones((3, 3))); old = nd.binary_dilation(m_, iterations=5)[r, c]
    # 살빛: 1 mm 칸에 모아서, 옛 끈과 둘레보다 튀는 살(그림자, 흰 자국)을 빼고 고른다
    X, Z = ((P[:, 0] + .2) * 1000).astype(int), ((P[:, 1] - o["z"][0] + .05) * 1000).astype(int); shape = (int((o["z"][1] - o["z"][0] + .1) * 1000) + 2, 402); use = box & (X >= 0) & (X < 402) & (Z >= 0) & (Z < shape[0]); good = use & ~old
    def grid(g, sg):
        S_, W_ = np.zeros(shape + (3,)), np.zeros(shape); np.add.at(S_, (Z[g], X[g]), L[g]); np.add.at(W_, (Z[g], X[g]), 1.); W_ = nd.gaussian_filter(W_, sg); return np.stack([nd.gaussian_filter(S_[..., i], sg) for i in range(3)], -1) / np.maximum(W_, 1e-6)[..., None]
    for _ in range(3):
        f = grid(good, o["even"] * 2000); e = np.zeros(len(P)); e[use] = np.abs(np.log2(np.maximum(L[use], 1e-3) / np.maximum(f[Z[use], X[use]], 1e-3))).max(1); good = use & ~old & (e < o.get("odd", .22))
    f = grid(good, o["even"] * 1000); F = L.copy(); F[use] = np.stack([nd.map_coordinates(f[..., i], [(P[use, 1] - o["z"][0] + .05) * 1000 - .5, (P[use, 0] + .2) * 1000 - .5], order=1) for i in range(3)], -1)
    if o.get("hue"):                                                                           # 빛깔은 더 넓게 고른다. 옛 끈의 둘레에 남은 노란 기가 좁게 고른 살에는 그대로 남았다
        g_ = grid(good, o["hue"] * 1000); H = np.stack([nd.map_coordinates(g_[..., i], [(P[use, 1] - o["z"][0] + .05) * 1000 - .5, (P[use, 0] + .2) * 1000 - .5], order=1) for i in range(3)], -1); lu = np.array([.2126, .7152, .0722]); F[use] = H * ((F[use] @ lu) / np.maximum(H @ lu, 1e-4))[:, None]
    read = lambda v: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=1, mode="nearest"); navy = m_[r, c] & (P[:, 2] < 0) & (np.abs(P[:, 1] - o["z"][1]) < .06); ink = np.median(L[navy], 0) if navy.any() else np.array([.012, .016, .04])
    # 바깥의 옛 끈과 높이가 어긋나지 않게, 만나는 자리에서 잰 높이의 차이만큼 옮겨 읽는다
    for sg in (1, -1):
        e = use & (np.abs(P[:, 0] * sg - o["x"]) < .004); u = e & m_[r, c] & (P[:, 1] > o["z"][1] - .05); v = e & (read(a) > .5) & (P[:, 1] > o["z"][1] - .05)
        if u.any() and v.any(): dz = q[u, 1].mean() - q[v, 1].mean(); g = P[:, 0] * sg > 0; q[g, 1] -= dz * np.clip((P[g, 0] * sg - o["x"] + o["join"]) / o["join"], 0, 1); print("바깥에서 옛 끈과의 높이 차이 %.1f 화소" % dz)
    cover = read(a); lum = B.lin(A / 255.) @ [.2126, .7152, .0722]; tone = read(nd.gaussian_filter(lum, .6)); ref = np.median(tone[use & (cover > .95)]); shade = np.clip((np.maximum(tone, 1e-4) / ref) ** .6, .7, 1.8)
    dark = read(nd.shift(nd.gaussian_filter(a, 3 * mm), (o["drop"][1], o["drop"][0]))) * o["shadow"]; base = np.where((old & (d > 0))[:, None], F, L); got = (base * (1 - inn[:, None]) + F * inn[:, None]) * (1 - dark * inn)[:, None]        # 살은 서서히, 끈은 고치는 폭의 끝까지 다 칠한다
    cover = cover * (box & (d > 0)); got = got * (1 - cover[:, None]) + (ink * shade[:, None]) * cover[:, None]; new = im.copy(); new[r, c, :3] = BP.to_srgb(np.clip(got, 0, 1)) * 255
    has = np.zeros((N, N), bool); has[r, c] = True; i = nd.distance_transform_edt(~has, return_indices=True); pad = (i[0] > 0) & (i[0] < 9); new[pad] = new[tuple(i[1][:, pad])]; Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out)
    print("등의 끈 %d칸, 고른 살 %d칸, 뺀 자국 %d칸, 1 mm는 %.2f 화소, 나간 파일 %s" % ((cover * inn > .5).sum(), (inn > .5).sum(), (use & ~old & ~good).sum(), mm, out))


if __name__ == "__main__": main(*sys.argv[1:7])
