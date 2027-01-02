"""lids.py: 윗눈꺼풀에 넓게 칠해진 속눈썹의 띠를 가는 선으로 바꾸고, 그 위에 깨끗한 눈꺼풀과 또렷한 쌍꺼풀 선을 남긴다.

    python3 pipeline/body/lids.py edge <수영복 glb> <게임에서 찍은 폴더> <나갈 lidline.json>
    python3 pipeline/body/lids.py thin <설정.json> <lidline.json> <지금 텍스처.png> <나갈 png>

정면 사진의 속눈썹은 눈꺼풀을 가리고 서 있다. 그 사진을 텍스처로 옮기면 속눈썹이 눈꺼풀에 눌어붙어, 고개를 돌렸을 때 2 mm 굵기의 검은 띠로 보인다(원본은 1 mm보다 가는 선과 따로 선 털이다).
속눈썹은 3D 털이 맡고, 텍스처에는 가장자리의 가는 선만 남긴다.
- edge: 게임의 정면 그림(noon-y0)에서 눈알 바로 위에 보이는 살이 텍스처의 어디인지 되짚어, 눈꺼풀 가장자리의 선을 적는다. 눈꺼풀의 메시나 텍스처의 배치가 바뀌면 다시 돌린다.
- thin: 가장자리에서 keep 텍셀까지는 두고, 그 위에서 접힌 선까지를 접힌 선 바로 밑의 밝기와 눈썹 밑의 살의 색조로 메운다. 접힌 선은 crease만큼 짙게 한다.
설정 lids: keep, fill(메우는 몫), beyond(눈꼬리 밖으로 더 가는 텍셀), shade [맞닿은 곳, 가장자리의 그늘], crease, eye {오른, 왼: {tint 살의 색조를 따르는 몫, dark 더 어둡게 하는 양}}, spots [[x, y, rx, ry], ...] 둘레의 색으로 뭉개는 조각. 텍스처의 x는 얼굴의 아래쪽, y는 좌우다.
"""
import sys, os, json, numpy as np
from PIL import Image
from scipy import ndimage as nd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../people/turn"), os.path.join(HERE, "../people")]
lin = lambda v: np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
srgb = lambda v: np.where(v > .0031308, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055, 12.92 * v)
ease = lambda t: (lambda t: t * t * (3 - 2 * t))(np.clip(t, 0, 1))


def edge(glb, shots, dest, s=6):
    import ingame, common
    pr, names, inv = ingame.read_glb(glb); order = [k for k in pr if pr[k]["v"] is not None and not any(w in k for w in ("lash", "hair", "strand"))]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)])
    A = json.load(open(os.path.join(HERE, "../characters/lady.json")))["atlas"]["skin"]; c = uv.mean(1); ball = (c[:, 0] * A["size"] > A["eye"][0]) & (c[:, 1] * A["size"] > A["eye"][1]); skin = order.index("skin"); out = {}
    sh = ingame.Shot(os.path.join(shots, "noon-y0.png")); Q = sh.project(np.concatenate([sh.pose(names, inv, pr[o]) for o in order])); Q[:, 0] = (Q[:, 0] - 550) * s; Q[:, 1] = (Q[:, 1] - 280) * s; Q[:, 2] -= np.median(Q[:, 2]); gl = common.GL(500 * s, 160 * s)     # 눈 둘레만 크게 그린다(1600화소 그림의 자리)
    tid, bc = gl.ids_of(Q, tri, uv, np.zeros(len(tri), int)); t0 = np.maximum(tid, 0); on = (tid >= 0) & (part[t0] == skin); isE, isS = on & ball[t0], on & ~ball[t0]
    xs = np.nonzero(isE.sum(0) > 2 * s)[0]; g = [q for q in np.split(xs, np.nonzero(np.diff(xs) > 20)[0] + 1) if len(q) > 60]
    for side, q in (("오른", g[0]), ("왼", g[-1])):
        r = []
        for x in np.linspace(q[0], q[-1], 41).astype(int):
            y = int(np.nonzero(isE[:, x])[0].min()) - 2
            if y >= 0 and isS[y, x]: t = tid[y, x]; r.append([round(float(v), 1) for v in (uv[t] * bc[y, x][:, None]).sum(0) * A["size"]])
        out[side] = r; print(side, "눈 가장자리", len(r), "점, 텍스처의 x", min(v[0] for v in r), "~", max(v[0] for v in r), "y", r[0][1], "~", r[-1][1])
    json.dump(out, open(dest, "w"))


def thin(cfg, line, src, dest):
    S = json.load(open(cfg))["lids"]; J = json.load(open(line)); im = np.asarray(Image.open(src).convert("RGBA")).copy(); far = S["beyond"]
    for side, sg in (("오른", 1), ("왼", -1)):                                       # sg: 눈꼬리가 있는 쪽(텍스처의 y가 커지는 쪽이 오른눈의 눈꼬리)
        e = np.array(sorted(J[side], key=lambda p: p[1])); v0, v1 = int(e[0, 1]) + 1, int(e[-1, 1]) - 1; vo = v1 if sg > 0 else v0; r0, r1 = (v0, v1 + far) if sg > 0 else (v0 - far, v1); V = np.arange(r0, r1 + 1)
        k = np.polyfit(*e[np.argsort(abs(e[:, 1] - vo))[:6]][:, ::-1].T, 1)[0]; past = np.maximum((V - vo) * sg, 0); E = nd.gaussian_filter1d(np.interp(V, e[:, 1], e[:, 0]) + np.where(past > 0, (V - vo) * np.clip(k, -1, 1) * .8, 0), 2)
        a0, a1 = int(E.min()) - 44, int(E.max()) + 6; A = np.log(lin(im[r0:r1 + 1, a0:a1, :3] / 255.) + 2e-3); d = E[:, None] - np.arange(a0, a1)[None]; end = (ease(np.where(sg > 0, V - r0, r1 - V) / 7.) * ease(1 - past / far))[:, None]
        L = A.mean(-1); Ls = nd.gaussian_filter(L, (1.5, .5)); Bs = nd.gaussian_filter(A, (1.5, .8, 0)); lo, hi = S["fold"]; fold = nd.gaussian_filter1d(nd.median_filter(np.array([d[i][q][np.argmin(Ls[i][q])] for i in range(len(V)) for q in [(d[i] >= lo) & (d[i] <= hi)]]), 9), 3)     # 접힌 선: 가장자리 위의 가장 어두운 줄
        band = lambda a, b, q: nd.gaussian_filter1d(np.stack([np.percentile(Bs[i][(d[i] >= a) & (d[i] <= b)], q, axis=0) for i in range(len(V))]), 5, axis=0); lid, skin = band(9, 17, 75), band(23, 34, 50); m, sk = lid.mean(-1, keepdims=True), skin.mean(-1, keepdims=True); mid = np.median(m - sk); o = S["eye"][side]
        ref = sk + np.maximum(m - sk, mid - .12) + o["tint"] * (skin - sk) + np.array([.02, -.01, -.01]) - o["dark"]; keep = S["keep"]; w = (S["fill"] * ease((d - keep) / 2.6) * ease((fold[:, None] - 1.2 - d) / 2.2) * end)[..., None]; t = np.clip((d - keep) / 11., 0, 1)[..., None]
        B = A * (1 - w) + (ref[:, None] - S["shade"][0] - S["shade"][1] * (1 - t) ** 1.8 + np.clip(.4 * (nd.gaussian_filter(L, .5) - nd.gaussian_filter(L, 3)), -.05, .05)[..., None]) * w
        B = B - (S["crease"] * np.exp(-(d - fold[:, None]) ** 2 / (2 * 1.15 ** 2)) * np.maximum(end, .3 * (end > 0)))[..., None] * np.array([.95, 1.02, 1.03]); im[r0:r1 + 1, a0:a1, :3] = np.clip(srgb(np.clip(np.exp(B) - 2e-3, 0, 1)) * 255 + .5, 0, 255).astype(np.uint8)
        print("%s 눈: 텍스처의 줄 %d~%d, 접힌 선은 가장자리에서 %.1f~%.1f 텍셀, 눈꺼풀이 눈썹 밑의 살보다 %+.2f(log)" % (side, r0, r1, fold.min(), fold.max(), mid))
    for x, y, rx, ry in S.get("spots", []):
        c = np.s_[y - 30:y + 30, x - 30:x + 30]; yy, xx = np.mgrid[-30:30, -30:30]; w = np.clip((1.3 - np.hypot(yy / ry, xx / rx)) / .5, 0, 1)[..., None]; a = lin(im[c][..., :3] / 255.); b = np.stack([nd.gaussian_filter(nd.median_filter(a[..., i], 7), 2.5) for i in range(3)], -1); im[c][..., :3] = np.clip(srgb(a * (1 - w) + b * w) * 255 + .5, 0, 255).astype(np.uint8)
    Image.fromarray(im).save(dest); print("저장:", dest)


if __name__ == "__main__": {"edge": edge, "thin": thin}[sys.argv[1]](*sys.argv[2:])
