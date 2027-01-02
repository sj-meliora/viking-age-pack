"""pitpaint.py: 겨드랑이 앞의 접힌 선을 팔을 내린 앞 그림의 가는 선 그대로 다시 칠한다

    MODELS=<폴더> python3 pipeline/body/pitpaint.py <설정.json> <작업 폴더> <찍은 glb> <지금 몸 텍스처.png> <고른 빛 폴더> <나갈 텍스처.png> [<빛 지도.png> <나갈 빛 지도.png>]

텍스처의 바탕은 T 자세 그림이라 팔을 내렸을 때의 접힌 선이 없다. 오른쪽에는 T 자세의 그늘이 1 cm 넘게 번진 갈색 자국으로, 왼쪽에는 거의 아무것도 없이 남아 있었다. 원본은 폭 3 mm의 가는 선이 위로 가늘게 사라진다(12-31).
  1. 앞 그림(u0)을 게임에서 찍은 칸에 놓고, 둘레보다 어두운 골을 줄마다 이어서 찾는다. 게임에서는 팔과 몸통이 앞뒤로 갈라지는 줄이 접힌 선이고, 그 위로는 원본의 선을 이어 붙인다.
  2. 선에서 잰 거리(mm)와 높이로 원본의 명암을 읽는다. 1은 접힌 선이 없을 때의 살빛(선에서 ring만큼 떨어진 살)이다. 원본의 빛은 한쪽에서 오므로 좌우를 섞어(mix) 양쪽에 같은 선을 쓴다.
  3. 텍스처에서는 둘레의 살로 옛 자국을 메우고, 읽은 명암을 곱한다. 앞에서 보이지 않는 안쪽은 선에서 멀어질수록 서서히 살빛으로 돌아간다(팔이 뒤로 갈 때 보인다).
  4. 각도별 빛 지도를 주면 거기에 번져 있던 그늘도 둘레의 빛으로 메운다. 오른쪽의 갈색 자국은 텍스처가 아니라 이 지도에 있었다.
설정: pit_paint = {rows [위, 갈라지기 시작, 아래](묶은 자세가 아니라 서 있는 자세의 높이, 게임 cm), reach 선의 양쪽으로 고치는 거리(mm), ring [안, 밖] 살빛을 읽는 거리(mm), mix 그림 왼쪽(인물의 오른팔)의 몫, amount 명암의 세기, inner 갈라진 아래에서 팔 뒤에 놓인 몸통 쪽의 몫(비스듬히 보면 넓게 드러난다), tint 선의 빛깔을 옮기는 몫(게임의 살 셰이더가 붉은 기를 더하므로 원본의 빛깔을 다 옮기면 주황빛으로 보인다), deep 안쪽으로 그늘이 이어지는 거리(mm), slope 앞에서 잰 거리 대신 살을 따라 잰 거리를 쓰는 몫(0~1), soft 고친 값을 텍스처에서 펴는 굵기(화소), at [인물의 오른쪽, 왼쪽] 선을 찾기 시작하는 자리(가운데에서 cm)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


def main(cfg_path, work, glb, tex, studio, out, light=None, light_out=None):
    cfg = C.config(cfg_path); o = cfg["pit_paint"]; gl = J.Glb(glb); G = B.Game(gl, os.path.join(studio, "noon-u0.png")); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))["u0"]["feet"][2]
    pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; A, bA, hA, mm = B.original(cfg, pics, work, B.VIEW["0"], G, VW.rise_of(glb)); A = np.roll(A, B.sway(bA, hA, G.body, G.hair, mm), 1)
    blue = nd.binary_dilation(A[..., 2].astype(int) > A[..., 0].astype(int) + 4, iterations=3); L = np.log2(np.maximum(B.lin(A / 255.), 2e-3)); Y = L @ [.2126, .7152, .0722]; dark = nd.gaussian_filter(Y, [1.2, .8]) - nd.gaussian_filter(Y, [1.2, 7 * mm])
    limb = next(p for p in gl.prims if p["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")["attributes"]["TEXCOORD_0"]).astype(float); X = G.X["limb"]; hip = np.array(G.d["bones"]["hips"]).reshape(3, 4)[:, 3]
    row = lambda cm: int(round(G.project(np.array([[hip[0], G.ground + cm / 100, hip[2]]]) + G.c[:, 2] * 0)[0][0, 1])); mid = G.project(hip[None])[0][0, 0]; top, split, low = [row(h) for h in o["rows"]]; ys = np.arange(top, low + 1); U = np.arange(-o["ring"][1], o["ring"][1] + .1, .5); K = []; path = []
    for side, sg in ((0, 1), (1, -1)):          # sg: 팔에서 몸통 쪽이 화소의 어느 방향인지
        x = int(mid - sg * o["at"][side] * 10 * mm); xo = {}
        for y in ys[::-1]:
            w = np.arange(x - 5, x + 6) if y < ys[-1] else np.arange(x - 12, x + 13); v = np.where(blue[y, w], 9, dark[y, w]) + .02 * np.abs(w - x) * (y < ys[-1]); x = w[v.argmin()]; xo[y] = x
        xo = nd.gaussian_filter1d(np.array([xo[y] for y in ys], float), 2); arm = np.isin(G.real, (1, 2)); xg = np.full(len(ys), np.nan)
        for i, y in enumerate(ys):          # 게임의 선: 원본의 선에서 15 mm 안에서 팔이 끝나고 몸통이 시작되는 화소
            if y < split: continue
            a = np.arange(int(xo[i] - 15 * mm), int(xo[i] + 15 * mm)); c = a[:-1][arm[y, a[:-1]] != arm[y, a[1:]]]
            if len(c): xg[i] = c[np.abs(c - xo[i]).argmin()] + .5
        ok = np.isfinite(xg); shift = np.interp(ys, ys[ok], (xg - xo)[ok]); xg = nd.gaussian_filter1d(xo + shift, 1.5); path.append(xg)
        S = np.stack([nd.map_coordinates(L[..., c], [np.repeat(ys, len(U)), (xo[:, None] + sg * U * mm).ravel()], order=1).reshape(len(ys), -1) for c in range(3)], -1); bad = nd.map_coordinates(blue.astype(float), [np.repeat(ys, len(U)), (xo[:, None] + sg * U * mm).ravel()], order=1).reshape(len(ys), -1) > .2
        e = nd.distance_transform_edt(bad, return_distances=False, return_indices=True, sampling=[.4, 1]); S = S[e[0], e[1]]; far = np.abs(U) >= o["ring"][0]; base = np.stack([np.median(S[:, far & (U * q > 0)], 1) for q in (-1, 1)], 1); base = nd.gaussian_filter1d(base, 5, axis=0)          # 줄마다 양쪽의 살빛
        high = min(len(ys) - 1, split - top); base[high:, 1] = base[high, 1]          # 갈라진 아래로는 몸통 쪽이 컵뿐이라 바로 위의 살빛을 쓴다
        t = st((U / o["ring"][0] + 1) / 2)[None, :, None]; k = S - (base[:, :1] * (1 - t) + base[:, 1:] * t); q = np.arange(len(ys)) - high - 6; inner = U > 0          # 갈라진 아래의 몸통은 팔과 컵 뒤에 있다: 바로 위의 줄을 서서히 옅게 이어 쓴다
        for i in np.flatnonzero(q > 0): k[i, inner] = k[high + 6, inner] * st(1 - q[i] / (.7 * q[-1]))
        K.append(k)
        print("인물의 %s쪽: 원본의 선과 게임의 선이 %.1f mm 떨어짐, 가장 어두운 곳 %.2f단" % (("오른", "왼")[side], np.abs(shift).mean() / mm, k.min()))
    K = K[0] * o["mix"] + K[1] * (1 - o["mix"]); K = np.minimum(nd.gaussian_filter(K, [1.5, .8, 0]), 0) * o["amount"]; k = (K @ [.2126, .7152, .0722])[..., None]; K = k + (K - k) * o["tint"]; K *= (st((o["reach"] - np.abs(U)) / (o["reach"] * .4)) * st((ys[-1] - ys) / (.75 * (low - split)))[:, None])[..., None]
    bone = lambda n: np.array(G.d["bones"][n.replace(".", "_") if n.replace(".", "_") in G.d["bones"] else n]).reshape(3, 4)[:, 3]; part = G.part(gl, limb, X, bone); depth = np.where(G.z > 1e3, 1e3, G.z)

    def lay(N):          # N x N 텍스처에서 접힌 선 둘레의 화소: 자리, 어느 팔인지, 선에서 잰 거리, 앞에서 보이는지
        (r, c), k, w = BP.texels(uv, limb["tri"], N); t = limb["tri"][k]; P = (X[t] * w[..., None]).sum(1); q, z = G.project(P); arm = np.isin(np.median(part[t], 1), (1, 2)); seen = z < nd.map_coordinates(depth, [q[:, 1], q[:, 0]], order=0, mode="nearest") + .006; all_ = np.zeros((N, N), bool); all_[r, c] = True; out = []
        for side, sg in ((0, 1), (1, -1)):
            u = sg * (q[:, 0] - np.interp(q[:, 1], ys, path[side])) / mm; i = np.flatnonzero((q[:, 1] > top - 12 * mm) & (q[:, 1] < low + 12 * mm) & (np.abs(u) < o["ring"][1] + 8) & ((P - hip) @ G.c[:, 2] > -.02)); out.append((r[i], c[i], P[i], q[i], u[i], arm[i], seen[i]))
        return all_, out

    def gain(y, u): return np.stack([nd.map_coordinates(K[..., b], [np.clip(y - top, 0, len(ys) - 1), np.clip((u - U[0]) / .5, 0, len(U) - 1)], order=1) * (y >= top - 1) for b in range(3)], -1)

    def paint(r, c, P, q, u, arm, seen, V, skip, crease):          # V는 로그로 잰 값. 선 둘레를 바깥 살의 값으로 메우고, crease면 접힌 선의 명암을 더한다
        y = q[:, 1]; got = V.copy(); fix = np.zeros(len(V)); hidden = []; below = y > split; wrong = below & ((u > 0) == arm); R = o["ring"][0] + 2          # wrong: 자기 쪽이 아닌 자리에 겹쳐 보이는 화소(접힌 속)
        m = st((R - np.abs(u)) / 5) * st((y - top + 10 * mm) / (8 * mm)) * st((low + 8 * mm - y) / ((8 if crease else 34) * mm))
        for a in (True, False):
            ring = np.flatnonzero(seen & ~skip & ~wrong & ((u < 0) == a) & (np.abs(u) > o["ring"][0]) & (np.abs(u) < o["ring"][1])); inn = np.flatnonzero(seen & ~skip & np.where(below, arm == a, (u < 0) == a) & (m > 0))
            if len(ring) < 8 or not len(inn): continue
            ring = ring[::max(1, len(ring) // 5000)]; d, j = cKDTree(q[ring] / mm).query(q[inn] / mm, k=min(300, len(ring))); w = 1 / np.maximum(d, 1.) ** 3; F = (V[ring][j] * w[..., None]).sum(1) / w.sum(1)[:, None]
            if crease:          # 앞에서 보면 좁아도 살을 따라서는 넓게 비탈진 자리가 있다. 그대로 칠하면 비스듬히 볼 때 넓은 얼룩이 되므로, 살을 따라 잰 거리를 섞는다
                line = P[seen & (np.abs(u) < .8) & (~below | (arm == a)) & (y > top)]; d = cKDTree(line).query(P[inn])[0] * 1000 if len(line) else np.abs(u[inn]); e = np.abs(u[inn]); e = np.where(wrong[inn], 0, np.sign(u[inn]) * (e + o["slope"] * np.maximum(d - e - .5, 0))); F = F + gain(y[inn], e) * (np.where(wrong[inn], np.exp(-(u[inn] / o["deep"]) ** 2), 1) * np.where(arm[inn] | (u[inn] < 0) & ~below[inn], 1, 1 - (1 - o["inner"]) * st((y[inn] - split) / (5 * mm) + 1)))[:, None]
            got[inn] = V[inn] * (1 - m[inn, None]) + F * m[inn, None]; fix[inn] = m[inn]
            back = np.flatnonzero(~seen & ~skip & (arm == a)); line = np.flatnonzero(seen & (m > .02) & (arm == a))          # 앞에서 보이지 않는 안쪽: 가장 가까운 보이는 살의 고친 만큼을 멀어질수록 옅게 이어 쓴다
            if len(back) and len(line): d, j = cKDTree(P[line]).query(P[back]); hidden.append((back, line[j], np.exp(-(d * 1000 / o["deep"]) ** 2)))
        for back, near, e in hidden: got[back] = V[back] + (got[near] - V[near]) * e[:, None]; fix[back] = e
        return got, fix > .003

    im = np.asarray(Image.open(tex)).astype(float); new = im.copy(); has = np.zeros(im.shape[:2], bool); all_, sides = lay(len(im))
    for r, c, P, q, u, arm, seen in sides:
        v = im[r, c, :3]; suit = v[:, 2] > v[:, 0] + 4; near = cKDTree(np.c_[r, c][suit]).query(np.c_[r, c], distance_upper_bound=12)[0] < 6 if suit.any() else suit; V = np.log2(np.maximum(B.lin(v / 255.), 1e-4)); got, s = paint(r, c, P, q, u, arm, seen, V, suit | near, True); f = np.zeros((*has.shape, 4)); f[r, c] = np.c_[got - V, np.ones(len(V))]; f = nd.gaussian_filter(f, [o["soft"], o["soft"], 0])[r, c]; got = V + f[:, :3] / np.maximum(f[:, 3:], .05) * (~(suit | near))[:, None]; s = np.abs(got - V).max(1) > .004; new[r[s], c[s], :3] = BP.to_srgb(np.clip(np.exp2(got[s]), 0, 1)) * 255; has[r[s], c[s]] = True
    e = nd.distance_transform_edt(~all_, return_indices=True); pad = (e[0] > 0) & (e[0] < 9) & has[tuple(e[1])]; new[pad] = new[tuple(e[1][:, pad])]
    Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(out); print("고친 칸 %d, 선의 가장 어두운 곳 %.2f단, 나간 파일 %s" % (has.sum(), K.min(), out))
    if light:          # 각도별 빛 지도: 접힌 자리의 법선이 만든 번진 그늘을 둘레의 빛으로 메운다
        im = np.asarray(Image.open(light)).astype(float); n = im.shape[1]; new = im.copy(); has = np.zeros((n, n), bool); all_, sides = lay(n)
        for r, c, P, q, u, arm, seen in sides:
            for k in range(len(im) // n): got, s = paint(r, c, P, q, u, arm, seen, im[r + k * n, c, :3], np.zeros(len(r), bool), False); new[r[s] + k * n, c[s], :3] = got[s]
            has[r[s], c[s]] = True
        e = nd.distance_transform_edt(~all_, return_indices=True); pad = (e[0] > 0) & (e[0] < 4) & has[tuple(e[1])]; ry, rx = np.nonzero(pad)
        for k in range(len(im) // n): new[ry + k * n, rx] = new[e[1][0][pad] + k * n, e[1][1][pad]]
        Image.fromarray(np.clip(np.round(new), 0, 255).astype(np.uint8)).save(light_out); print("빛 지도의 고친 칸 %d, 나간 파일 %s" % (has.sum(), light_out))


if __name__ == "__main__": main(*sys.argv[1:9])
