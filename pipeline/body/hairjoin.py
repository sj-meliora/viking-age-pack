"""hairjoin.py: 뒷머리의 위 조각과 아래 조각이 겹치는 자리에서 가닥이 가로로 끊겨 보이는 선을 지운다 (Claude가 01-02에 비스듬한 뒤에서 찾은 흠. 사용자의 목록 5번과 같은 종류다)

    python3 pipeline/body/hairjoin.py <설정.json> <모델.glb> <나갈 모델.glb>

두 조각은 3~5 cm 겹쳐 있는데, 아래 조각의 윗가장자리가 위 조각보다 1.5 mm 떠 있어서 비스듬히 보면 그 가장자리에서 가닥이 어긋난다. 아래 조각의 윗줄을 위 조각의 안으로 넣어서, 두 면이 사이가 벌어지지 않은 자리에서 앞뒤로 바뀌게 한다. 겹친 곳의 텍스처 좌표와 법선은 위 조각과 똑같게 맞추고, 아래로 가면서 원래의 값으로 서서히 돌아간다.
설정 hair_join: upper 위 조각의 가장 아래 세로 좌표(텍스처의 화소, 2048), lower 아래 조각의 가장 위 세로 좌표, tuck [[세로 좌표, 위 조각에서 밖으로 나온 거리(mm)], ...] 첫 줄은 이보다 안에 두고, 그 아래의 줄은 위 조각이 비치지 않게 적어도 이만큼 밖에 둔다, centre 머리카락의 안쪽을 가리키는 자리(m), near 맞닿았다고 보는 거리(m), fade 원래의 값으로 돌아가는 세로 길이(화소). 값은 Claude가 정했다
"""
import json, struct, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from earseam import closest
from lashes import read, get, put, pack
from sideeye import prim, step


def main(cfg, src, dst):
    o = json.load(open(cfg))["hair_join"]; j, b = read(src); q = prim(j, "hair"); A = q["attributes"]; P, N, U = (get(j, b, A[c]).astype(float) for c in ("POSITION", "NORMAL", "TEXCOORD_0")); T = get(j, b, q["indices"]).reshape(-1, 3).astype(int); U = U * 2048; n = len(P)
    c = connected_components(coo_matrix((np.ones(T.size), (T.ravel(), np.roll(T, -1, 1).ravel())), (n, n)), directed=False)[1]; big = [k for k in np.argsort(-np.bincount(c))[:6]]; lo = lambda k: U[c == k].min(0); hi = lambda k: U[c == k].max(0); up = next(k for k in big if lo(k)[1] < 50 and abs(hi(k)[1] - o["upper"]) < 40 and lo(k)[0] < 50); dn = next(k for k in big if abs(lo(k)[1] - o["lower"]) < 40 and lo(k)[0] < 50 and hi(k)[0] > 1400)
    F = T[c[T[:, 0]] == up]; a, e, g = (P[F[:, i]] for i in range(3)); i = np.nonzero(c == dn)[0]; i = i[U[i, 1] < o["upper"] + o["fade"]]; X = P[i]; r, t = closest(X, a, e, g); f = F[t]; v0, v1, v2 = P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]], r - P[f[:, 0]]; d00, d01, d11, d20, d21 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1), (v2 * v0).sum(1), (v2 * v1).sum(1); D = np.maximum(d00 * d11 - d01 * d01, 1e-18); y = (d11 * d20 - d01 * d21) / D; z = (d00 * d21 - d01 * d20) / D; W = np.clip(np.stack([1 - y - z, y, z], 1), 0, 1); W /= W.sum(1, keepdims=True)
    far = np.linalg.norm(X - r, axis=1); dU = (U[f] * W[..., None]).sum(1) - U[i]; n1 = (N[f] * W[..., None]).sum(1); ok = (U[i, 1] < o["upper"] - 8) & (far < o["near"]) & (np.abs(dU).max(1) < 60); print("겹친 점 %d, 텍스처 좌표의 어긋남 가운데값 %s화소, 면 사이의 거리 가운데값 %.1f mm" % (ok.sum(), np.median(np.abs(dU[ok]), 0).round(1), np.median(far[ok]) * 1000))
    tree = cKDTree(U[i[ok], 0][:, None]); k = tree.query(U[i, 0][:, None], k=min(6, ok.sum()))[1]; w = np.exp(-np.abs(U[i[ok], 0][k] - U[i, 0][:, None]) / 20) * np.exp(-np.maximum(U[i[ok], 1].max() - U[i[ok], 1][k], 0) / 40) + 1e-9; lead = (dU[ok][k] * w[..., None]).sum(1) / w.sum(1)[:, None]; fade = 1 - step(o["upper"] - 20, o["upper"] + o["fade"], U[i, 1]); move = np.where(ok[:, None], dU, lead) * fade[:, None]; dn_ = np.where(ok[:, None], n1, N[i]); s = np.where(ok, fade, 0)[:, None]; N[i] = N[i] * (1 - s) + dn_ * s; N[i] /= np.linalg.norm(N[i], axis=1, keepdims=True); U[i] += move; print("옮긴 점 %d, 가장 많이 옮긴 화소 %.1f" % ((np.abs(move).max(1) > .05).sum(), np.abs(move).max()))
    nn = np.cross(e - a, g - a)[t]; nn /= np.linalg.norm(nn, axis=1, keepdims=True); nn *= np.sign((nn * (r - o["centre"]) * [1, 0, 1]).sum(1))[:, None]; h = ((X - r) * nn).sum(1); v_ = U[i, 1]; k = ok; deep = np.interp(v_, *np.array(o["tuck"]).T) / 1000; to = np.where(v_ < o["tuck"][0][0] + 20, np.minimum(deep, h), np.maximum(deep, h)); P[i[k]] = r[k] + nn[k] * to[k][:, None]; print("아래 조각의 윗가장자리 점 %d: 위 조각에서 뜬 거리 가운데값 %.1f → %.1f mm" % (k.sum(), np.median(h[k]) * 1000, np.median(to[k]) * 1000))
    put(j, b, A["POSITION"], P); put(j, b, A["TEXCOORD_0"], U / 2048); put(j, b, A["NORMAL"], N); j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b); open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); pack(dst); print("저장", dst)


if __name__ == "__main__": main(*sys.argv[1:4])
