"""bodypaint.py: 팔을 내린 원본 세 장의 명암과 살빛을 게임의 그림과 견줘, 다른 만큼을 몸의 텍스처에 옮긴다
(사용자, 12-29: "어깨랑 삼각근, 상완은 아직도 갈길이 멀어보여")

    MODELS=<폴더> python3 pipeline/body/bodypaint.py <설정.json> <작업 폴더> <glb> <지금 몸 텍스처.png> <고른 빛의 폴더> <낮의 폴더> <나갈 텍스처.png>

몸의 텍스처는 T 자세 그림에서 칠했다(paint.py). 게임에서는 늘 팔을 내리고 있으므로, 팔을 들었을 때의 어깨와 겨드랑이의 그늘이 엉뚱한 곳에 남고, 팔을 내렸을 때의 그늘(삼각근의 가장자리, 쇄골, 겨드랑이의 골)은 없다.
찍은 폴더는 bodyscore.py와 같다(지금 텍스처로 찍은 것). 순서:
  1. 원본과 게임의 그림을 같은 칸에 놓고(bodyscore.py), 밝기의 비는 고른 빛의 그림에서, 색조의 비는 낮의 그림에서 잰다. 노출의 차이와 빛이 온 방향의 차이는 뺀다. 우리가 더한 굴곡(빗장뼈, 어깨뼈)이 만든 명암도 뺀다. 빼지 않으면 원본에 없는 명암이라고 보고 텍스처가 그 굴곡을 지운다. 머리카락, 수영복, 가장자리의 화소는 뺀다.
  2. 텍스처의 점마다 그 점이 보이는 장에서 비를 읽어 모은다. 정면으로 보이는 장일수록 몫이 크다. 비스듬히 보이는 살(face)과 읽을 수 없는 곳의 둘레(edge)에서는 몫을 서서히 0으로 줄인다.
     처음에는 몫을 nz의 제곱으로만 줄였더니 앞 그림과 옆 그림이 만나는 곳에 세로 띠가 생겼고, 앞과 옆과 뒤만 재는 점수에는 나타나지 않았다. 그래서 고친 뒤에는 45도의 그림(u45, u-45, u135)도 본다. 왼쪽 옆 그림만 있으므로 오른쪽은 왼쪽의 거울을 쓴다. 좌우는 sym의 몫만큼 섞어 고르게 한다.
  3. 비를 텍스처에 곱한다. 게임의 톤 매핑은 곱셈이 아니어서 한 번에 다 맞지 않는다. 다시 찍어서 두세 번 되풀이한다.
수영복(cloth)은 살과 따로 고친다: 원본보다 1.5배쯤 밝고 컵의 위쪽만 파랗게 떠 있었다(12-29에 잼). 낮의 그림에서 두 그림이 모두 수영복인 곳의 비를 넓게(broad, mm) 읽어 step의 몫만큼 곱하고, limit 안에서만 바꾼다.
설정의 body_paint: arm_fit 참이면 원본의 팔을 게임의 팔 자리로 옮겨 놓고 읽는다(armfit.py), face 살이 카메라를 보는 정도가 앞의 값이면 몫 0, 뒤의 값이면 1, edge 가장자리에서 몫이 다 차는 거리(mm), fine 밝기를 읽는 굵기(mm), calm [굵기, 거리] 팔과, 팔이 몸통을 가리는 경계에서 이 거리(mm) 안은 이 굵기로 읽는다(윤곽이 몇 mm 어긋나서 가는 결을 읽으면 세로줄과 밝은 점이 된다), broad 색조를 읽는 굵기(mm), step 한 번에 고치는 몫, limit 한 번에 고치는 한도(2의 거듭제곱), sym 좌우를 섞는 몫, apart [팔 쪽, 몸통 쪽] 팔이 몸통을 가리는 경계에서 이만큼(mm)은 읽지 않는다, spot 이보다 작은 어두운 점은 옮기지 않는다(mm), neck [아래, 위] 목에서 고치는 몫이 줄어드는 높이(목 관절에서 m).
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import scipy.sparse as sp
import scipy.sparse.linalg as spl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodylight as LT
import armfit as AF
import bodyscore as B
import common as C
import judge as J
import views as VW

to_srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, None) ** (1 / 2.4) - .055)


def texels(uv, tri, size):
    """텍스처의 화소마다 삼각형의 번호와 무게중심. 반환: (화소의 행, 열), 삼각형, 무게"""
    idx = np.full((size, size), -1, np.int32); P = uv[tri] * size - .5
    for i, t in enumerate(P): cv2.fillConvexPoly(idx, np.round(t * 16).astype(np.int32), i, cv2.LINE_8, 4)
    r, c = np.nonzero(idx >= 0); k = idx[r, c]; a, b, d = P[k, 0], P[k, 1], P[k, 2]; q = np.stack([c, r], 1).astype(float); x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    area = x(b - a, d - a); area = np.where(np.abs(area) < 1e-9, 1e-9, area); w1, w2 = x(q - a, d - a) / area, x(b - a, q - a) / area; w = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); return (r, c), k, w / w.sum(1, keepdims=True)


def rim(s, r, c, k, p, uv, size, width):
    """보이는 살의 가장자리에서 몫을 0으로 줄인다(0~1): 텍스처 위에서, 보이지 않는 살까지의 거리를 mm로 잰다. 팔과 가슴 사이의 틈으로 조금만 보인 살이 네모난 조각과 가는 선으로 남았다(12-30)"""
    a = np.linalg.norm(np.cross(*[p["pos"][p["tri"][:, i]] - p["pos"][p["tri"][:, 0]] for i in (1, 2)]), axis=1); u, v = [(uv[p["tri"][:, i]] - uv[p["tri"][:, 0]]) * size for i in (1, 2)]; px = 1000 * np.sqrt(a / np.maximum(np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]), 1e-6))
    m = np.ones((size, size), bool); m[r, c] = s; m = nd.binary_closing(m, iterations=2, border_value=1); t = np.clip(nd.distance_transform_edt(m)[r, c] * px[k] / width, 0, 1); return t * t * (3 - 2 * t)


def ratio(A, bodyA, hairA, G, day, mm, o):
    """원본 / 게임의 비(2의 거듭제곱, 화소마다 rgb)와 쓸 수 있는 화소"""
    hair = nd.binary_dilation(hairA | G.hair, iterations=max(2, int(6 * mm))); cloth = nd.binary_dilation(B.suit(A) | B.suit(G.im), iterations=max(1, int(3 * mm))); ok = nd.binary_erosion(bodyA & G.body, iterations=max(2, int(3 * mm))) & ~hair & ~cloth & (G.real > 0) & (G.real < 100)
    arm = np.isin(G.real, B.ARM + [1]); rest_ = (G.real > 1) & (G.real < 100) & ~arm; deep = np.where(G.z < 1e5, G.z, 0); line = nd.binary_dilation(arm, iterations=2) & nd.binary_dilation(rest_, iterations=2) & (nd.grey_dilation(deep, size=3) - nd.grey_erosion(deep, size=3) > .018)
    near = nd.distance_transform_edt(~line) / mm if line.any() else np.full(line.shape, 1e3); ok &= ~(arm & (near < o["apart"][0])) & ~(rest_ & (near < o["apart"][1]))      # 팔이 몸통을 가리는 경계의 둘레는 팔의 자리가 조금만 달라도 엉뚱한 살을 읽으므로 쓰지 않는다(어깨처럼 이어진 살은 쓴다). 몸통 쪽은 더 넓게 뺀다: 팔이 몸통에 드리운 그늘은 팔이 움직이면 따라가야 하므로 텍스처에 새기지 않는다
    A = np.stack([nd.grey_closing(A[..., i], size=max(3, int(o["spot"] * mm) | 1)) for i in range(3)], -1)                                          # 작은 어두운 점(주근깨)을 메운다
    F = [np.log2(np.maximum(B.lin(x / 255.), 2e-3)) for x in (A, G.flat, day)]; m = ok.astype(float)
    bl = lambda a, s: np.stack([nd.gaussian_filter(a[..., i] * m, s * mm) for i in range(a.shape[-1])], -1) / np.maximum(nd.gaussian_filter(m, s * mm), 1e-3)[..., None]
    Y = np.array([.2126, .7152, .0722]); raw = ((F[0] - F[1]) @ Y)[..., None]; limb = np.isin(G.real, B.ARM); sharp = nd.gaussian_filter((~limb & (near > o["calm"][1])).astype(float), 6 * mm); d = (bl(raw, o["fine"]) * sharp[..., None] + bl(raw, o["calm"][0]) * (1 - sharp[..., None]))[..., 0]; on = ok & (G.real < 98); wide = nd.gaussian_filter((G.real > 0).astype(float), 8 * mm); N = LT.basis(np.stack([nd.gaussian_filter(G.n[..., i] * (G.real > 0), 8 * mm) / np.maximum(wide, 1e-3) for i in range(3)], -1))          # 법선으로 설명되는 빛은 텍스처에 새기지 않는다. 그 빛은 각도별 지도(bodylight.py)가 옮긴다
    d = d - N @ np.linalg.lstsq(N[on], d[on], rcond=None)[0]; leg = nd.binary_dilation(G.real == B.LEG, iterations=int(4 * mm)); F[2] = np.where(leg[..., None], F[1], F[2]); c = bl(F[0] - F[2], o["broad"]);          # 낮의 그림에서는 풀과 꽃이 다리를 가린다. 다리의 색조는 고른 빛의 그림에서 읽는다
    c = c - (c @ Y)[..., None]; return d[..., None] + c, ok


def cloth_ratio(A, bodyA, hairA, G, day, mm, o):
    """수영복의 색: 원본 / 게임(낮)의 비. 두 그림에서 모두 수영복인 화소만 넓게 읽는다(주름은 텍스처의 것을 그대로 둔다)"""
    hair = nd.binary_dilation(hairA | G.hair, iterations=max(2, int(4 * mm))); ok = nd.binary_erosion(B.suit(A) & bodyA, iterations=max(1, int(3 * mm))) & nd.binary_erosion(B.suit(day) & (G.real > 0) & (G.real < 98), iterations=max(1, int(3 * mm))) & ~hair; m = ok.astype(float); s = o["cloth"]["broad"] * mm
    F = [np.stack([nd.gaussian_filter(B.lin(x[..., i] / 255.) * m, s) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(m, s), 1e-3)[..., None] for x in (A, day)]; return np.log2(np.maximum(F[0], 1e-3)) - np.log2(np.maximum(F[1], 1e-3)), ok


def spread(p, k, w, g, W):
    """보이지 않는 곳(팔의 안쪽, 겨드랑이)의 비를 둘레에서 이어 온다: 읽은 값을 메시의 점에 모으고, 점 사이의 차이가 가장 작아지는 값을 푼다. 읽은 곳에서 멀면 0으로 돌아간다"""
    key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; t = key[p["tri"]]; v = t[k]; h = w * np.minimum(W, 2)[:, None]; cw = np.bincount(v.ravel(), h.ravel(), n); s = np.stack([np.bincount(v.ravel(), (h * g[:, i:i + 1]).ravel(), n) for i in range(3)], 1) / np.maximum(cw, 1e-9)[:, None]
    e = np.unique(np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1), axis=0); e = e[e[:, 0] != e[:, 1]]; A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)); A = A + A.T; c = np.clip(cw / 40, 0, 1) * .15
    M = (sp.diags(np.asarray(A.sum(1)).ravel()) - A + sp.diags(c * 3 + .002)).tocsc(); lu = spl.splu(M); return np.stack([lu.solve(c * 3 * s[:, i]) for i in range(3)], 1)[key]


def main(cfg_path, work, glb, tex, studio, noon, out):
    cfg = C.config(cfg_path); o = cfg["body_paint"]; gl = B.light_of(glb, J.Glb(glb)); rise = VW.rise_of(glb); plain = B.plain_of(work, gl); pics = {k: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}
    im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = texels(uv, p["tri"], size); T = p["tri"][k]; at = lambda V: np.einsum("nk,nkd->nd", w, V[T]); rest = at(p["pos"]); acc, tot = np.zeros((len(k), 3)), np.zeros(len(k)); accC, totC = np.zeros((len(k), 3)), np.zeros(len(k))
    for shot in ("u0", "u90", "u180", "b0", "b90", "b180"):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot), plain); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]; view = B.VIEW[shot[1:]]
        A, bodyA, hairA, mm = B.original(cfg, pics, work, view, G, rise); dx = B.sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]
        if o.get("arm_fit"): A, bodyA = AF.fit(A.astype(float), bodyA, G.real, G.z, mm, B.ARM, shot[1:] == "90")[:2]; A = np.clip(np.round(A), 0, 255).astype(np.uint8)
        d, ok = ratio(A, bodyA, hairA, G, day := np.asarray(Image.open(os.path.join(noon, "noon-%s.png" % shot)).convert("RGB")), mm, o)
        X = at(G.X["limb"]); q, z = G.project(X); x, y = np.round(q[:, 0]).astype(int), np.round(q[:, 1]).astype(int); s = (x >= 0) & (x < G.w) & (y >= 0) & (y < G.h); x, y = np.clip(x, 0, G.w - 1), np.clip(y, 0, G.h - 1)
        nz = np.clip(G.n[y, x, 2], 0, 1); s &= (np.abs(z - G.z[y, x]) < .006 + .0015 * np.sqrt(1 - nz ** 2) / np.maximum(nz, .1))
        seenrim = rim(s, r, c, k, p, uv, size, o["rim"]) if o.get("rim") else 1
        if "cloth" in o: dc, okc = cloth_ratio(A, bodyA, hairA, G, day, mm, o); h = np.where(s & okc[y, x], nz ** 2, 0) * (4 if shot[0] == "u" else 1); accC += h[:, None] * dc[y, x]; totC += h
        s &= ok[y, x]          # 비스듬한 면에서는 화소 하나의 깊이 차이가 커서 더 넉넉히 본다
        frame = ok.copy(); frame[[0, -1]] = False; frame[:, [0, -1]] = False; e = nd.distance_transform_edt(frame)[y, x] / mm; soft = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
        h = np.where(s, soft((nz - o["face"][0]) / (o["face"][1] - o["face"][0])) * soft(e / o["edge"]) * seenrim, 0) * (4 if shot[0] == "u" else 1); acc += h[:, None] * np.stack([nd.map_coordinates(d[..., i], [np.clip(q[:, 1], 0, G.h - 1), np.clip(q[:, 0], 0, G.w - 1)], order=1) for i in range(3)], -1); tot += h      # 화소 사이를 이어 읽는다(가장 가까운 화소만 읽으면 비스듬한 살에 지문 같은 물결이 남는다)
        print(shot, "읽은 점 %d" % s.sum(), "몸의 자리 차이 %.1f mm" % (dx / mm))
    have = tot > .05; g = acc / np.maximum(tot, 1e-6)[:, None]; tree = cKDTree(rest[have]); mirror = rest * [-1, 1, 1]; di, ii = tree.query(mirror, workers=-1); gm = np.where((di < .012)[:, None], g[have][ii], 0); wm = np.where(di < .012, tot[have][ii], 0)
    a = np.where(have, tot, 0); b = wm * o["sym"]; W = a + b; g = (g * a[:, None] + gm * b[:, None]) / np.maximum(W, 1e-6)[:, None]; seen = W > .05
    wide = spread(p, k, w, g, np.where(seen, W, 0)); conf = np.clip((W - .05) / 1.5, 0, 1)[:, None]; conf = conf * conf * (3 - 2 * conf); g = g * conf + at(wide) * (1 - conf); grid = np.zeros((size, size, 3)); grid[r, c] = g
    idx = {n: i for i, n in enumerate(gl.jname)}; neck = np.linalg.inv(gl.ibm[idx["neck"]])[:3, 3]; lo, hi = o["neck"]; fade = 1 - np.clip((rest[:, 1] - neck[1] - lo) / (hi - lo), 0, 1); f = np.zeros((size, size)); f[r, c] = fade; cloth = nd.binary_dilation(B.suit(im[..., :3]), iterations=2)
    grid = np.clip(grid * o["step"], -o["limit"], o["limit"]) * (f * ~cloth)[..., None]; new = to_srgb(np.clip(B.lin(im[..., :3] / 255.) * 2 ** grid, 0, 1)) * 255; inside = np.zeros((size, size), bool); inside[r, c] = True
    if "cloth" in o:                                                                # 수영복은 살과 따로 고친다. 보이지 않는 곳은 둘레의 값을 잇는다
        q = o["cloth"]; suit = B.suit(im[..., :3]); on = suit[r, c]; gc = accC / np.maximum(totC, 1e-6)[:, None]; gc = at(spread(p, k, w, gc, np.where(on, totC, 0))); soft = nd.gaussian_filter(suit.astype(float), .8)[r, c]; gc = np.clip(gc * q["step"], *q["limit"]) * np.where(on, 1, 0)[:, None] * soft[:, None]
        new[r, c] = np.where(on[:, None], to_srgb(np.clip(B.lin(im[r, c, :3] / 255.) * 2 ** gc, 0, 1)) * 255, new[r, c]); v = gc[on & (totC > .5)] @ [.2126, .7152, .0722]; print("수영복을 고친 정도 p5~p95 %.2f~%.2f" % tuple(np.percentile(v, (5, 95))))
    new = np.where(inside[..., None], new, im[..., :3]); i = nd.distance_transform_edt(~inside, return_distances=True, return_indices=True); pad = (i[0] > 0) & (i[0] < 9); new[pad] = new[tuple(i[1][:, pad])]; im[..., :3] = np.clip(np.round(new), 0, 255); Image.fromarray(im).save(out)
    v = grid[r, c]; print("고친 정도(2의 거듭제곱) 밝기 p5~p95 %.2f~%.2f" % tuple(np.percentile(v @ [.2126, .7152, .0722], (5, 95))), "빨강-파랑 p5~p95 %.2f~%.2f" % tuple(np.percentile(v[:, 0] - v[:, 2], (5, 95))), "나간 파일", out)


if __name__ == "__main__": main(*sys.argv[1:8])
