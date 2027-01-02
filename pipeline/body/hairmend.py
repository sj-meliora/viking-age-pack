"""hairmend.py: 머리카락 텍스처에 남은 두 가지 흠을 지운다. 둘 다 완전한 옆모습에서 보인다 (사용자, 01-01: 옆모습의 흠을 목록대로 고치기)

    python3 pipeline/body/hairmend.py <설정.json> <머리카락.png> <나갈 그림.png>

  흰 점(flecks): 옆머리를 옮겨 칠할 때 배경이 끼어든 밝은 조각이다. 반대쪽 머리카락의 같은 자리를 뒤집어 와서, 둘레와 색이 이어지게 메운다.
  끊긴 선(cuts): 위와 아래를 다른 그림에서 옮겨 와 가닥이 가로로 끊긴 자리다. 위의 가닥은 아래로, 아래의 가닥은 위로 결을 따라 늘여서, 서로 서서히 바뀌게 한다.
설정 hair_mend: axis 좌우의 가운데(화소), flecks [[x0, y0, x1, y1], ...] 흠을 찾는 상자, bright 둘레보다 이만큼(단) 밝거나 어두우면 흠으로 본다, grow 흠의 둘레로 넓히는 화소, whole [[x0, y0, x1, y1], ...] 통째로 메우는 상자, soft 그 상자의 아래 끝에서 원래의 그림으로 돌아가는 길이(화소),
cuts [{line [[x, y], ...] 끊긴 선, flow [가로, 세로] 결의 방향, reach 위아래로 섞는 길이(화소)}]. 자리는 모두 2048 화소의 텍스처에서 잰다. 값은 Claude가 정했다
"""
import json, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import spsolve

lin = lambda r: np.where(r <= .04045, r / 12.92, ((r + .055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.clip(x, 1e-9, None) ** (1 / 2.4) - .055)


def harmonic(D, m):
    """m 안을, 둘레의 값 D에서 매끄럽게 이은 값으로 채운다"""
    y, x = np.nonzero(m); n = len(y); I = np.full(m.shape, -1); I[y, x] = np.arange(n); r, c, v, b = [np.arange(n)], [np.arange(n)], [np.full(n, 4.)], np.zeros((n, D.shape[2]))
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        q = I[y + dy, x + dx]; i = q >= 0; r.append(np.nonzero(i)[0]); c.append(q[i]); v.append(np.full(i.sum(), -1.)); b[~i] += D[y + dy, x + dx][~i]
    A = csr_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c))), (n, n)); out = D.copy(); out[y, x] = np.stack([spsolve(A, b[:, k]) for k in range(D.shape[2])], 1); return out


def flecks(E, o):
    """E: 밝기의 단(log2). 흠이 있는 자리를 반대쪽의 같은 자리로 바꾼다"""
    H, W = E.shape[:2]; Y = E @ np.array([.3, .6, .1]); m = np.zeros((H, W), bool); xx = np.clip(2 * o["axis"] - np.arange(W), 0, W - 1); xi = np.round(xx).astype(int); M = E[:, xi]
    for x0, y0, x1, y1 in o["flecks"]:
        p = 60; a, b, c, d = max(y0 - p, 0), y1 + p, max(x0 - p, 0), x1 + p; med = nd.median_filter(Y[a:b, c:d], 41); k = np.zeros((b - a, d - c), bool); k[y0 - a:y1 - a, x0 - c:x1 - c] = (abs(Y[a:b, c:d] - med) > o["bright"])[y0 - a:y1 - a, x0 - c:x1 - c]; m[a:b, c:d] |= nd.binary_dilation(k, iterations=o["grow"])
    fade = np.ones((H, W))
    for x0, y0, x1, y1 in o.get("whole", []): m[y0:y1, x0:x1] = True; q = np.clip((y1 - np.arange(y0, y1)) / o["soft"], 0, 1); fade[y0:y1, x0:x1] = (q * q * (3 - 2 * q))[:, None]      # 아래 끝은 서서히 원래의 그림으로 돌아간다
    out = E.copy(); lab, n = nd.label(m)
    for i, s in enumerate(nd.find_objects(lab), 1):
        s = tuple(slice(max(v.start - 2, 0), v.stop + 2) for v in s); k = lab[s] == i; d = harmonic(E[s] - M[s], k); v = fade[s][..., None]; out[s][k] = ((M[s] + d) * v + E[s] * (1 - v))[k]
    print("흰 점: 조각 %d개, %d화소" % (n, m.sum())); return out


def cut(E, o):
    """끊긴 선의 위아래에서 가닥을 결을 따라 늘여 섞는다"""
    H, W = E.shape[:2]; L = np.array(o["line"], float); L = L[np.argsort(L[:, 0])]; x = np.arange(int(L[0, 0]), int(L[-1, 0]) + 1); y = np.interp(x, L[:, 0], L[:, 1]); Y = E @ np.array([.3, .6, .1]); r = o["reach"]; f = np.array(o["flow"], float); f /= f[1]
    j = np.arange(-7, 8); G = np.stack([abs(nd.map_coordinates(Y, [y + k + 2, x], order=1) - nd.map_coordinates(Y, [y + k - 1, x], order=1)) for k in j], 1); best = y + j[nd.gaussian_filter1d(G, 1.2, axis=0).argmax(1)]; y = nd.gaussian_filter1d(nd.median_filter(best, 9), 1.5)
    X0, X1 = x[0], x[-1]; yy, xx = np.mgrid[int(y.min()) - r - 4:int(y.max()) + r + 4, X0 - r:X1 + r]; edge = lambda q: np.interp(q, x, y); t = yy - edge(xx)
    for _ in range(6): t = yy - edge(xx - t * f[0])                                                             # 결을 따라 거슬러 올라가 선과 만나는 자리까지의 세로 길이
    hx = xx - t * f[0]; hy = edge(hx); S = nd.gaussian_filter1d(E, .6, axis=0); at = lambda k: np.mean([np.stack([nd.map_coordinates(S[..., c], [hy + k * s, hx + k * s * f[0]], order=1, mode="nearest") for c in range(3)], -1) for s in (3, 5, 7)], 0); up, low = at(-1), at(1)
    w = .5 * (1 - np.clip(abs(t) / r, 0, 1) ** 2 * (3 - 2 * np.clip(abs(t) / r, 0, 1))); side = np.clip((hx - X0) / o.get("ends", 14), 0, 1) * np.clip((X1 - hx) / o.get("ends", 14), 0, 1); w = (w * side)[..., None]; now = E[yy, xx]; thin = (abs(t) < 3.5)[..., None] & (side[..., None] > 0); now = np.where(thin, np.where(t[..., None] > 0, low, up) * side[..., None] + now * (1 - side[..., None]), now); new = np.where(t[..., None] > 0, now * (1 - w) + up * w, now * (1 - w) + low * w); E = E.copy(); E[yy, xx] = new
    jump = lambda A: np.median(abs(nd.map_coordinates(A @ np.array([.3, .6, .1]), [y + 3, x], order=1) - nd.map_coordinates(A @ np.array([.3, .6, .1]), [y - 2, x], order=1))[10:-10]); return E, jump


def main(cfg, src, dst):
    o = json.load(open(cfg))["hair_mend"]; im = np.asarray(Image.open(src).convert("RGBA")).copy(); E = np.log2(lin(im[..., :3] / 255.) + 1e-4); N = flecks(E, o)
    for c in o["cuts"]: old = N; N, jump = cut(N, c); print("끊긴 선 (%d, %d): 위아래의 밝기 차이 %.2f → %.2f단" % (*c["line"][0], jump(old), jump(N)))
    k = (N != E).any(2); im[k, :3] = np.clip(srgb(2 ** N[k] - 1e-4) * 255 + .5, 0, 255).astype(np.uint8); Image.fromarray(im).save(dst); print("저장", dst, "바꾼 화소", k.sum())


if __name__ == "__main__": main(*sys.argv[1:4])
