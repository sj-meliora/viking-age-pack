"""hairback.py: 원본 뒷모습과 옆모습의 머리카락을 머리카락 텍스처의 뒤와 옆에 옮긴다. 색과 결뿐 아니라 가닥이 갈라진 윤곽(투명도)도 원본의 것을 쓴다

    python3 pipeline/body/hairback.py <설정.json> <glb> <머리카락 텍스처.png> <나갈 텍스처.png>

흘러내린 머리카락의 텍스처는 0.1.102의 드레스 차림에서 온 것이라 거친 선으로만 채워져 있었고, 윤곽은 V자로 모여 있었다. 원본 뒷모습은 굵은 가닥이 굽이치며 따로 떨어진다(사용자, 12-30: "굴껍데기마냥 붕 떠있는데").
서 있는 자세에서 텍스처의 화소마다 자리와 방향을 구하고, 뒤를 보는 자리는 뒷모습에서, 옆을 보는 자리는 왼쪽 옆모습(오른쪽은 뒤집어)에서 색을 읽는다. 두 그림의 머리카락은 hairmatte.py로 떼어 둔 것이다.
높이마다 메시의 폭을 그림의 폭에 맞춰서 읽으므로, 가장자리에 배경이 묻지 않는다. 넓은 명암과 색은 지금 텍스처의 것을 지킨다(게임의 빛에 이미 맞춰 두었다).
설정 hair.locks: tall 그림에서 머리끝부터 발끝까지가 게임에서 몇 cm인지, back과 left {file 떼어 낸 그림, box 그림에서 그 상자의 왼쪽 위, up 키운 배율, top과 foot 원본 그림에서 머리끝과 발끝의 줄, mid 몸의 가운데가 원본 그림에서 몇 번째 화소인지}, uv [흘러내린 머리의 오른쪽 끝, 아래 끝], wide 넓은 명암을 재는 폭(화소), contrast 가닥의 명암을 살리는 몫, tint 가닥마다 다른 색을 살리는 몫, edge 메시의 끝에서 가닥 사이를 비우는 폭(cm), wall [이 높이부터, 다 지우는 높이](cm) 어깨 아래에서 옆을 보는 벽을 지운다, tips [이 높이부터, 다 바꾸는 높이](cm) 아래로 갈수록 가닥 사이를 비운다, back.cut 원본에서 가닥 사이로 살이 보이는 곳 [[가로 cm, 높이 cm], ...]의 목록, bits 새 메시에서 이보다 작은 외딴 조각(화소)을 지운다, wisps {seed, gap 잔가닥 사이의 거리, len 길이, wide 굵기(cm), wave 물결의 세기}
card {h [위, 아래] 옆모습에서 읽는 높이(cm), x [앞, 뒤] 머리카락의 앞 가장자리에서 잰 거리(cm), tone [위, 아래] 밝기와 색을 맞출 뒷모습의 세로 자리, trim [[높이, cm], ...] 앞 끝을 잘라 내는 거리, jag 앞으로 삐져나온 가닥의 길이(cm), fray 앞 끝과 아래 끝에서 밝은 가닥만 남기는 폭(cm), lock [짧은, 긴] 가닥 하나의 높이(cm), seed, even 넓은 명암을 고르게 하는 몫, tint 가닥마다 다른 색을 살리는 몫, contrast 가닥의 명암을 살리는 몫, most 가장 밝은 자리가 평균의 몇 배까지인지(원본의 흰 배경이 묻은 끝을 누른다), shade 안쪽이라 어둡게 하는 배율, back [앞 끝, 뒤 끝] 있으면 옆모습 대신 뒷모습의 이 가로 자리(몸의 가운데에서 cm)에서 가닥을 읽는다}: haircurtain.py의 cards에 가닥을 칠한다. 옆모습은 가닥이 살과 겹쳐서 찢긴 조각처럼 옮겨졌고, 뒷모습의 가닥은 온전하다(이때 fray는 0으로 둔다).
panel {cell [u0, u1, v0, v1] 목 옆의 짙은 판이 쓰는 칸, lift [빨강, 초록, 파랑]의 배율, dark 이보다 밝은 곳은 덜 밝힌다}: 옆에서 그 판이 검은 천처럼 보이지 않게 그늘진 갈색으로 밝힌다.
"""
import os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import judge as J
from bodypaint import texels

K = 172 / 168 * 100                                                                         # 파일 안의 미터에서 게임의 cm로
HS = np.arange(120, 172, 1.)
st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
gam = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, None) ** (1 / 2.4) - .055)


def standing(path):
    """서 있기의 평균 자세에서 머리카락의 점, UV, 법선, 삼각형"""
    g = J.Glb(path); h = {p["name"]: p for p in g.prims}["hair"]

    def read(i):
        a = g.g["accessors"][i]; v = g.g["bufferViews"][a["bufferView"]]; n = {"VEC2": 2, "VEC3": 3}[a["type"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); return np.frombuffer(bytes(g.b[o:o + a["count"] * n * 4]), np.float32).reshape(-1, n)

    q = next(q for m in g.g["meshes"] for q in m["primitives"] if g.g["materials"][q["material"]]["name"] == "hair")["attributes"]; W = g.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, g.joints] @ g.ibm).mean(0)
    A = np.einsum("nk,nkij->nij", h["w"] / h["w"].sum(1, keepdims=True), B[h["j"]]); return np.einsum("nij,nj->ni", A[:, :3], np.c_[h["pos"], np.ones(len(h["pos"]))]), read(q["TEXCOORD_0"]), np.einsum("nij,nj->ni", A[:, :3, :3], read(q["NORMAL"])), h["tri"]


class Picture:
    def __init__(self, o, tall):
        a = np.asarray(Image.open(C.at(o["file"])).convert("RGBA")).astype(np.float32) / 255; self.F, self.A = a[..., :3], a[..., 3]; i = nd.distance_transform_edt(self.A < .85, return_distances=False, return_indices=True); self.F = np.where(self.A[..., None] < .6, self.F[i[0], i[1]], self.F); Y = self.F @ np.float32([.3, .59, .11]) * self.A; q = 5 * o["up"]; self.D = np.where(self.A > .3, self.F @ np.float32([.3, .59, .11]) - nd.gaussian_filter(Y, q) / np.maximum(nd.gaussian_filter(self.A, q), .05), -.2).astype(np.float32); self.o, self.s, self.tall = o, (o["foot"] - o["top"]) / tall, tall

    def at(self, x, h):
        """몸의 가운데에서 오른쪽으로 x cm, 높이 h cm인 자리의 색, 투명도, 둘레보다 밝은 정도"""
        o = self.o; u = (x * self.s + o["mid"] - o["box"][0]) * o["up"]; v = ((self.tall - h) * self.s + o["top"] - o["box"][1]) * o["up"]; n = len(u); p = lambda a: np.concatenate([a, np.zeros(-n % 512)]).astype(np.float32).reshape(-1, 512); u, v = p(u), p(v)
        r = lambda I: np.concatenate([cv2.remap(I, u[i:i + 20000], v[i:i + 20000], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0) for i in range(0, len(u), 20000)]).reshape(len(u) * 512, -1)[:n]; return r(self.F), r(self.A)[:, 0], r(self.D)[:, 0]

    def ends(self, least):
        """높이마다 머리카락의 왼쪽 끝과 오른쪽 끝(cm): 그 줄에서 least보다 많이 덮인 자리"""
        o, r = self.o, []
        for h in HS:
            i = int(((self.tall - h) * self.s + o["top"] - o["box"][1]) * o["up"]); b = np.nonzero(self.A[max(i - 15, 0):i + 20].mean(0) > least)[0] if 0 <= i < len(self.A) else []; r.append([((e / o["up"] + o["box"][0]) - o["mid"]) / self.s for e in (b[0], b[-1])] if len(b) > 25 else [np.nan] * 2)
        return even(np.array(r))

    def fray(self, tips, wisps, loose):
        """어깨 아래의 가장자리를 다듬는다: 옆으로 외따로 떨어진 가닥과 작은 조각을 버리고, 아래로 갈수록 가닥 사이를 비우고, 끝마다 가늘게 빠지는 잔가닥을 더한다"""
        o = self.o; A, cm = self.A, self.s * o["up"]; H, W = A.shape; h = self.tall - ((np.arange(H) / o["up"] + o["box"][1]) - o["top"]) / self.s; x = ((np.arange(W) / o["up"] + o["box"][0]) - o["mid"]) / self.s; e = self.ends(.5); left, right = (np.interp(h, HS, e[:, i])[:, None] for i in (0, 1)); low = st((143 - h) / 4)[:, None]
        for poly in o.get("cut", ()):          # 원본에서 가닥 사이로 살이 보이는 곳을 연다. [[가로 cm, 높이 cm], ...]
            m = np.zeros((H, W), np.uint8); cv2.fillPoly(m, [np.round(np.c_[(np.array(poly)[:, 0] * self.s + o["mid"] - o["box"][0]) * o["up"], ((self.tall - np.array(poly)[:, 1]) * self.s + o["top"] - o["box"][1]) * o["up"]]).astype(np.int32)], 255); A = A * (1 - nd.gaussian_filter(m / 255., .12 * cm)).astype(np.float32); self.D = np.where(m > 0, np.minimum(self.D, -.1), self.D)
        A = A * (1 if loose else 1 - low * st((np.maximum(x[None] - right, left - x[None]) - .3) / .5)) * np.where(h[:, None] < tips[0] + 2, st((self.D - np.interp(h, tips[1::-1], [-.02, -.25])[:, None]) / .06 + .5), 1)
        n, m = nd.label(A > .45)[::-1]; big = np.bincount(m.ravel(), minlength=n + 1) > cm * cm * .5; A = np.where((m == 0) | big[m], A, 0); holes, m = nd.label(A <= .45)[::-1]; small = np.bincount(m.ravel(), minlength=holes + 1) < cm * cm * .2; A = np.where((m > 0) & small[m], 1, A).astype(np.float32)
        Y = nd.gaussian_filter(self.F @ np.float32([.3, .59, .11]), 3); gx, gy = nd.sobel(Y, 1), nd.sobel(Y, 0); J = [nd.gaussian_filter(q, 14) for q in (gx * gx, gy * gy, gx * gy)]; a = .5 * np.arctan2(2 * J[2], J[0] - J[1]) + np.pi / 2; a = np.where(np.sin(a) < 0, a + np.pi, a)          # 결이 아래로 흐르는 각도
        soft = np.stack([nd.gaussian_filter(self.F[..., k] * A, .5 * cm) for k in range(3)], -1) / np.maximum(nd.gaussian_filter(A, .5 * cm), 1e-3)[..., None]          # 잔가닥은 둘레 1 cm의 평균 색으로 칠한다. 가장자리의 그늘진 색을 쓰면 검은 실처럼 보인다
        g = np.random.default_rng(wisps["seed"]); M = A > .5; r, c = np.nonzero(M & ~nd.binary_erosion(M, iterations=2) & (h[:, None] < 142)); d = a[r, c]; q = np.clip(np.round(r + 14 * np.sin(d)).astype(int), 0, H - 1), np.clip(np.round(c + 14 * np.cos(d)).astype(int), 0, W - 1); k = ~M[q]; r, c = r[k], c[k]; order = g.permutation(len(r)); used = np.zeros((H, W), bool); F = self.F.copy(); N = 0
        for i in order:
            if used[r[i], c[i]]: continue
            gap = int(g.uniform(*wisps["gap"]) * cm); used[max(r[i] - gap, 0):r[i] + gap, max(c[i] - gap, 0):c[i] + gap] = True; L = g.uniform(*wisps["len"]) * cm; back = .8 * cm; t = np.arange(0, L + back, 4.); d0 = np.clip(a[r[i], c[i]], np.pi / 2 - .9, np.pi / 2 + .9); wave, ph, turn = g.uniform(*wisps["wave"]), g.uniform(0, 6.3), np.exp(-t / (1.4 * cm)); d = np.pi / 2 + (d0 - np.pi / 2) * turn + wave * (1 - turn) * np.sin(t / (g.uniform(3.5, 6) * cm) * 6.28 + ph); px, py = c[i] - back * np.cos(d0) + np.cumsum(np.cos(d)) * 4, r[i] - back * np.sin(d0) + np.cumsum(np.sin(d)) * 4
            full = g.uniform(*wisps["wide"]) * cm / 2; wide = full * np.clip((L + back - t) / (L + back), 0, 1) ** .7 + .6; nxy = np.c_[-np.sin(d), np.cos(d)] * wide[:, None]; p = np.c_[px, py]; poly = np.concatenate([p + nxy, (p - nxy)[::-1]]); x0, y0 = np.floor(poly.min(0)).astype(int) - 2; x1, y1 = np.ceil(poly.max(0)).astype(int) + 3; x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
            if x1 - x0 < 3 or y1 - y0 < 3: continue
            m, v = np.zeros((2, y1 - y0, x1 - x0), np.uint8); cv2.fillPoly(m, [np.round((poly - [x0, y0]) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4); m = m / 255.; [cv2.polylines(v, [np.round((p + nxy * e - [x0, y0]) * 16).astype(np.int32)], False, int(b), max(int(full * .35), 1), cv2.LINE_AA, 4) for e, b in zip(g.uniform(-.8, .8, 4), g.uniform(40, 255, 4))]; v = .92 + .2 * v / 255.; seed = np.clip([py[0], px[0]], 0, [H - 1, W - 1]).astype(int); tone = soft[seed[0], seed[1]] * g.uniform(.85, 1.15); z = np.s_[y0:y1, x0:x1]; b = (m > A[z])[..., None]; F[z] = np.where(b, tone * v[..., None], F[z]); A[z] = np.maximum(A[z], m); self.D[z] = np.where(b[..., 0], .1, self.D[z]); N += 1
        self.F, self.A = F.astype(np.float32).clip(0, 1), A; print("잔가닥 %d개를 더함" % N)


def even(o): g = np.isfinite(o[:, 0]); return np.stack([nd.gaussian_filter1d(np.interp(HS, HS[g], o[g, i]), 1.5) for i in (0, 1)], 1)


def girth(v, u, Q, nv=90, nu=120):
    """텍스처의 자리마다 몸의 가운데에서 머리카락의 면을 따라 잰 거리(cm)와, 그 높이에서 옆면 끝까지의 거리"""
    i, j = np.clip((v * nv).astype(int), 0, nv - 1), np.clip((u * nu).astype(int), 0, nu - 1); W = nd.gaussian_filter(np.bincount(i * nu + j, minlength=nv * nu).reshape(nv, nu).astype(float), 1.0, mode="nearest"); G = np.stack([nd.gaussian_filter(np.bincount(i * nu + j, Q[:, k], minlength=nv * nu).reshape(nv, nu), 1.0, mode="nearest") / np.maximum(W, 1e-6) for k in (0, 1)], -1)
    a = np.concatenate([np.zeros((nv, 1)), np.cumsum(np.linalg.norm(np.diff(G, axis=1), axis=-1), 1)], 1); mid = np.array([np.interp(0, G[k, :, 0], a[k]) if G[k, -1, 0] > G[k, 0, 0] else a[k, nu // 2] for k in range(nv)]); d = a - mid[:, None]; at = lambda I: nd.map_coordinates(I, [v * nv - .5, u * nu - .5], order=1, mode="nearest")
    return np.abs(at(d)), np.where(u > .5, at(np.repeat(d[:, -1:], nu, 1)), at(np.repeat(-d[:, :1], nu, 1)))


def main(cfg, glb, tex, out):
    hair = C.config(cfg)["hair"]; cur = hair.get("curtain"); o = hair["locks"]; X, uv, N, T = standing(glb); old = np.asarray(Image.open(tex).convert("RGBA")) / 255.; n = old.shape[0]; T = T[T.max(1) < len(X) - ((cur["under"]["rows"] + 1) * (cur["cols"] + 1) + (2 * len(cur["cards"]["at"]) * (cur["cards"]["rows"] + 1) * (cur["cards"]["cols"] + 1) if "cards" in cur else 0) if cur else 0)]          # 안쪽의 면은 바깥 면의 텍스처를 뒤집어 쓰므로 뺀다
    T = T[(uv[T][:, :, 0].max(1) < o["uv"][0]) & (uv[T][:, :, 1].max(1) < o["uv"][1])]; (r, c), k, w = texels(uv, T, n); P = np.einsum("nk,nkc->nc", w, X[T[k]])
    f = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-12); f[(f * N[T[:, 0]]).sum(1) < 0] *= -1; vn = np.zeros_like(X); [np.add.at(vn, T[:, i], f) for i in range(3)]; vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
    nz, nx = -np.einsum("nk,nk->n", w, vn[T[k], 2]), np.abs(np.einsum("nk,nk->n", w, vn[T[k], 0])); right, rear, h = -P[:, 0] * K, -P[:, 2] * K, P[:, 1] * K; B, L = Picture(o["back"], o["tall"]), Picture(o["left"], o["tall"]); at = lambda q, i: np.interp(h, HS, q[:, i])
    mesh = lambda v, keep: even(np.array([(np.percentile(v[m], 1), np.percentile(v[m], 99)) if m.sum() > 50 else (np.nan, np.nan) for m in ((np.abs(h - y) < .8) & keep for y in HS)]))
    # 뒷모습: 어깨 위에서는 메시의 끝을 그림의 안쪽에 두고, 어깨 아래에서는 메시의 끝까지 그림의 가닥이 닿게 한다
    own = mesh(right, np.ones(len(P), bool)); full = B.ends(.5); side = right > 0; pick = lambda q: np.where(side, at(q, 1), -at(q, 0)); low = st((143 - h) / 4); mine, edge = pick(own), pick(full); fresh = st((r / n - cur["v"][1] + .005) / .03) if cur else np.zeros(len(P)); B.fray(o["tips"], o["wisps"], bool(cur)); u = right * np.where(mine > 1, np.clip((edge - .5 + .9 * low) / np.maximum(mine, 1), .75, 1.05), 1) * (1 - fresh) + right * fresh          # 새 메시(haircurtain.py)에서는 그림을 제 크기로 옮긴다
    if cur: v = r / n; arc = st((v - cur["v"][0] - .01) / .04) * (1 - st((v - cur["v"][2] + .07) / .09)); g, far = girth(r / n, c / n / o["uv"][0], np.c_[right, rear]); u = u * (1 - arc) + np.sign(right) * np.where(g < 9, g, 9 + (g - 9) * np.maximum(edge - .4 - 9, .5) / np.maximum(far - 9, 1)) * arc          # 이음매 바로 아래의 옆면은 옆을 보므로, 둘레의 길이로 나눠 그림의 끝까지 고르게 편다
    colB, aB, dB = B.at(u, h); aB = aB * np.where((h < 146) & (fresh == 0), st((dB - np.interp(mine - np.abs(right), [0, o["edge"]], [.05, -.25])) / .06 + .5), 1)          # 메시의 끝에서는 밝은 가닥만 남겨, 윤곽이 곧게 잘리지 않게 한다
    # 옆모습: 어깨 아래에서는 메시의 앞 끝과 뒤 끝을 그림의 것에 맞춘다
    pic, own = L.ends(.5), mesh(rear, (np.abs(right) > 4) | (h > 150)); down = st((147 - h) / 5); t = np.clip((rear - at(own, 0)) / np.maximum(at(own, 1) - at(own, 0), 1), 0, 1); colL, aL, _ = L.at(rear * (1 - down) + down * (at(pic, 0) + .6 + t * (at(pic, 1) - .9 - at(pic, 0))), h)
    turn = st((nx / np.maximum(nx + np.maximum(nz, 0), 1e-3) - .47) / .14) * (1 - fresh); above = st((h - 139) / 5); clear = st((nz + .35) / .3) * np.where(h > 160, st((rear - .8) / 1.5), 1)          # 땋은 머리와 얼굴 쪽에는 칠하지 않는다
    brim = st((156 - h) / 2) * (1 - st((r / n - cur["v"][1] - .03) / .05)) if cur else np.zeros(len(P))          # 이음매 둘레에서는 그림이 비어 있어도 가까운 가닥의 색으로 채운다
    wB, wL = (1 - turn * np.maximum(np.clip(aL * 1.6, 0, 1), brim)) * np.maximum(np.maximum(st((nz - .05) / .2), st((146 - h) / 4)), fresh) * np.maximum(np.clip(aB * 1.5, 0, 1), brim), turn * clear * np.maximum(np.clip(aL * 1.5, 0, 1), brim); all_ = wB + wL; col = (colB * wB[:, None] + colL * wL[:, None]) / np.maximum(all_, 1e-6)[:, None]
    a = (aB * (1 - turn * above) + aL * turn * above) * (1 - (1 - st((nz - .05) / .25)) * st((o["wall"][0] - h) / (o["wall"][0] - o["wall"][1])) * (1 - fresh))
    new, W, mine, Q, D = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n), bool), np.zeros((n, n)), np.zeros((n, n)); new[r, c] = col; W[r, c] = np.clip(all_, 0, 1) * (1 - brim * (1 - np.clip(np.where(turn > .5, aL, aB) * 1.6, 0, 1))); rim = np.zeros((n, n), bool); rim[r, c] = brim > .5; mine[r, c] = True; Q[r, c] = a; D[r, c] = st((r / n - cur["v"][1] - .025) / .035) if cur else down; under = np.zeros((n, n), bool); under[r, c] = h < 153; sure = np.zeros((n, n)); sure[r, c] = (a > .6) | (brim > .5)
    q = o["wide"]; A = old[..., 3]; mean = lambda I, m: np.stack([nd.gaussian_filter(I[..., i] * m, q) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(m, q), 1e-4)[..., None]; a0, a1 = lin(old[..., :3]), lin(new); R = (mean(a0, A * mine) + 1e-3) / (mean(a1, sure) + 1e-3); near = np.clip(nd.gaussian_filter(A * mine, q) / .15, 0, 1)[..., None]
    g = np.median(R[(A * mine > .5) & (sure > .5)], 0); R = R * near + g * (1 - near); y1 = np.maximum(a1 @ [.21, .72, .07], 1e-4)[..., None]; m1 = mean(a1, sure) + 1e-3; ym = (m1 @ [.21, .72, .07])[..., None]; a1 = np.where(W[..., None] > 0, m1 * R * (y1 / ym) ** o["contrast"] * ((a1 / y1) / (m1 / ym)) ** o["tint"], 0); im = old.copy(); im[..., :3] = gam(a0 * (1 - W[..., None]) + a1 * W[..., None]); im[..., 3] = np.where(mine, A * (1 - D) + Q * D, A)
    k = mine & (im[..., 3] > .02) & (A < .05); im[k, :3] = gam(a1[k]).clip(0, 1); good = mine & (im[..., 3] > .5) & ((W > .6) | ((A > .5) & ~under)); e = nd.distance_transform_edt(~good, return_distances=False, return_indices=True); hole = mine & ~good; im[hole, :3] = im[e[0][hole], e[1][hole], :3]      # 투명한 자리에도 가까운 머리카락의 색을 채워 가장자리가 검게 번지지 않게 한다
    if cur:          # 이음매 둘레에서 그림이 비어 있는 띠는 한 가지 색으로 뭉개지므로, 위와 아래의 가닥을 거울처럼 비춰 채운다
        gap = nd.binary_opening(rim & hole, np.ones((3, 1)))
        for x in np.nonzero(gap.any(0))[0]:
            y = np.nonzero(gap[:, x])[0]
            for run in np.split(y, np.nonzero(np.diff(y) > 1)[0] + 1):
                t, b = run[0], run[-1]; k = st((run - t + 1) / (b - t + 2))[:, None]; im[run, x, :3] = im[2 * t - run - 1, x, :3] * (1 - k) + im[np.minimum(2 * b - run + 1, n - 1), x, :3] * k
        # 외따로 떨어진 작은 조각은 등에 찍힌 점으로 보이므로 지운다
        m, q = nd.label((im[..., 3] > .2) & (np.arange(n)[:, None] > cur["v"][2] * n) & (np.arange(n)[None] < o["uv"][0] * n)); bits = np.bincount(m.ravel(), minlength=q + 1) < o["bits"]; bits[0] = False; im[..., 3] = np.where(bits[m], 0, im[..., 3])
    if "card" in o:          # 등과 바깥 면 사이에 세운 가닥(haircurtain.py의 cards): 원본 옆모습의 어깨 아래 머리카락을 빈 칸에 옮긴다
        q = o["card"]; u0, u1, v0, v1 = cur["cards"]["cell"]; ys, xs = np.arange(int(np.ceil(v0 * n)), int(v1 * n)), np.arange(int(np.ceil(u0 * n)), int(u1 * n)); b, a_ = np.meshgrid((ys + .5 - v0 * n) / ((v1 - v0) * n), (xs + .5 - u0 * n) / ((u1 - u0) * n), indexing="ij"); hh = q["h"][0] + (q["h"][1] - q["h"][0]) * a_; lead = np.interp(hh, HS, nd.gaussian_filter1d(pic[:, 0], 1.5)); F_, A_, D_ = (v.reshape(*b.shape, -1) for v in (B.at((q["back"][0] + (q["back"][1] - q["back"][0]) * b).ravel(), hh.ravel()) if "back" in q else L.at((lead + q["x"][0] + (q["x"][1] - q["x"][0]) * b).ravel(), hh.ravel()))); dice = np.random.default_rng(q["seed"]); hx, jag = hh[0], np.zeros(len(xs)); top_ = q["h"][0]
        while top_ > q["h"][1]:          # 가닥 하나: 아래로 갈수록 앞으로 삐져나오다가, 끝에서 가늘게 끊어져 안으로 돌아간다
            L_, w_ = dice.uniform(*q["lock"]), dice.uniform(.45, 1); k = (top_ - hx) / L_; jag = np.where((k >= 0) & (k < 1), w_ * (1 - st(k / .85)) + w_ * st((k - .88) / .12), jag); top_ -= L_
        d_ = b * (q["x"][1] - q["x"][0]); in_ = d_ - np.interp(hh, *np.array(sorted(q["trim"]), float).T) - q["jag"] * jag[None]; A_ = A_[..., 0] * st(in_ / .2) * (st((D_[..., 0] - np.interp(np.minimum(in_, (hh - q["h"][1]) * .6), [0, q["fray"]], [.05, -.25])) / .06 + .5) if q["fray"] else st((hh - q["h"][1]) / .4))          # 앞 끝이 등 위에서 곧은 선으로 보이지 않게 들쭉날쭉하게 자른다
        t = lin(F_); m = A_ > .6; ref = (im[..., 3] > .9) & (np.arange(n)[:, None] > q["tone"][0] * n) & (np.arange(n)[:, None] < q["tone"][1] * n) & (np.arange(n)[None] < o["uv"][0] * n); t0 = lin(im[..., :3][ref]); y_ = np.maximum(t @ [.21, .72, .07], 1e-4)[..., None]; hue = t / y_; hue = hue[m].mean(0) * (hue / hue[m].mean(0)) ** q["tint"]; broad = nd.gaussian_filter(y_[..., 0] * A_, 14) / np.maximum(nd.gaussian_filter(A_, 14), 1e-3); y_ = y_ * (y_[m].mean() / np.maximum(broad, 1e-3))[..., None] ** q["even"]; y_ = y_ / y_[m].mean(); y_ = y_ ** q["contrast"]; y_ = np.where(y_ > 1.2, 1.2 + (q["most"] - 1.2) * (1 - np.exp(-(y_ - 1.2) / (q["most"] - 1.2))), y_); t = hue * y_; t = t * (t0.mean(0) / t[m].mean(0)) * q["shade"]; e = nd.distance_transform_edt(~m, return_distances=False, return_indices=True); t = np.where(m[..., None], t, t[e[0], e[1]]); z = np.ix_(ys, xs); im[..., :3][z] = gam(t); im[..., 3][z] = A_
    if "panel" in o:
        q = o["panel"]; h_, w_ = im.shape[:2]; a, b, c, e = q["cell"]; box = (slice(int(np.ceil(c * h_)), int(e * h_)), slice(int(np.ceil(a * w_)), int(b * w_))); t = np.where(im[box][..., :3] <= .04045, im[box][..., :3] / 12.92, ((im[box][..., :3] + .055) / 1.055) ** 2.4); L = t @ np.array([.3, .6, .1]); t = t * (1 + (np.array(q["lift"]) - 1) * np.exp(-L / q["dark"])[..., None]); im[box][..., :3] = np.where(t <= .0031308, t * 12.92, 1.055 * np.clip(t, 1e-9, None) ** (1 / 2.4) - .055)      # 목 옆의 짙은 판: 어두운 곳만 그늘진 갈색으로 밝힌다
    Image.fromarray((im.clip(0, 1) * 255 + .5).astype(np.uint8)).save(out); print("원본의 머리카락을 옮김: 칠한 화소 %.0f%%, 넓은 명암의 배율 %s" % (100 * (W > .5).sum() / mine.sum(), g.round(2)))


if __name__ == "__main__":
    main(*sys.argv[1:5])
