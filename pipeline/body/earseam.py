"""earseam.py: 옆에서 볼 때 귀 바로 앞에 세로로 보이는 가는 선을 지우고, 턱 밑에서 얼굴의 가장자리가 목에서 떠서 아래에서 볼 때 벌어져 보이는 틈을 붙인다 (사용자, 01-01: 옆모습의 흠을 목록대로 고치기)

    python3 pipeline/body/earseam.py <설정.json> <모델 폴더> <나갈 폴더>

귀의 면과 얼굴의 면은 이어져 있지 않고 서로 뚫고 지나가서, 만나는 선의 양쪽에 텍스처의 다른 자리가 보인다. 옆에서 본 그림으로 펴서 그 선을 찾고, 선에서 몇 mm 안쪽의 법선만 양쪽을 함께 고르게 한다. 색은 그다음에 seamfilm.py가 맞춘다.
턱 밑의 틈은 얼굴 메시의 가장자리 점 가운데 목의 면에서 떠 있는 점만 목에 붙인다. 안쪽의 점은 옮기지 않아서 턱의 모양은 그대로다.
설정 ear_seam: box [[x 작은 값, 큰 값], [y], [z]] 선을 찾는 범위(m, x는 가운데에서 잰 크기), jump 텍스처의 자리가 이만큼 건너뛰면 선으로 본다, normal [법선을 다 고르는 거리, 그만두는 거리, 흐리는 폭, 겉면에서 이 깊이까지](mm),
chin {top 붙이는 높이의 위끝(m), front 앞뒤 범위 [뒤, 앞](m), lift [이만큼 뜬 점부터, 남기는 틈](mm), most 옮기는 한도(mm)}. 값은 Claude가 정했다
"""
import json, os, shutil, struct, sys
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter
from lashes import read, get, put
from sideeye import prim, texels, step


def part(j, b, n):
    q = prim(j, n); A = q["attributes"]; return q, [get(j, b, A[c]).astype(float) for c in ("POSITION", "NORMAL", "TEXCOORD_0")], get(j, b, q["indices"]).reshape(-1, 3).astype(int)


def closest(p, A, B, C):
    """점마다 가장 가까운 삼각형 위의 자리와 그 면의 번호"""
    at, tri = [], []
    for q in p:
        ab, ac, ap, bp, cp = B - A, C - A, q - A, q - B, q - C; dot = lambda a, b: (a * b).sum(1); d1, d2, d3, d4, d5, d6 = dot(ab, ap), dot(ac, ap), dot(ab, bp), dot(ac, bp), dot(ab, cp), dot(ac, cp); va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2; safe = lambda x: np.where(abs(x) < 1e-18, 1e-18, x); s = safe(va + vb + vc); z = np.zeros(len(A))
        e, g, h = np.clip(d1 / safe(d1 - d3), 0, 1), np.clip(d2 / safe(d2 - d6), 0, 1), np.clip((d4 - d3) / safe(d4 - d3 + d5 - d6), 0, 1); best = (None, 9., 0)
        for n, w in enumerate((np.stack([va / s, vb / s, vc / s], 1), np.stack([1 - e, e, z], 1), np.stack([1 - g, z, g], 1), np.stack([z, 1 - h, h], 1))):
            r = A * w[:, :1] + B * w[:, 1:2] + C * w[:, 2:]; d = np.linalg.norm(r - q, axis=1); d = np.where((w < -1e-6).any(1), 9, d) if n == 0 else d; i = d.argmin(); best = (r[i], d[i], i) if d[i] < best[1] else best
        at.append(best[0]); tri.append(best[2])
    return np.array(at), np.array(tri)


def chin(j, b, o):
    q, (P, _, _), T = part(j, b, "skin"); _, (Q, _, _), R = part(j, b, "limb"); u, inv = np.unique(np.round(P * 1e6), axis=0, return_inverse=True); inv = inv.ravel(); W = inv[T]; E, n = np.unique(np.sort(np.concatenate([W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]]), 1), axis=0, return_counts=True)
    rim = np.unique(E[n == 1]); p = u[rim] / 1e6; k = (p[:, 1] < o["top"]) & (p[:, 2] > o["front"][0]) & (p[:, 2] < o["front"][1]); rim, p = rim[k], p[k]; c = Q[R].mean(1); R = R[(np.abs(c - p.mean(0)) < .09).all(1)]; A, B, C = (Q[R[:, i]] for i in range(3)); r, t = closest(p, A, B, C); N = np.cross(B - A, C - A)[t]; N /= np.linalg.norm(N, axis=1, keepdims=True); up = ((p - r) * N).sum(1) * 1000
    m = (up > o["lift"][0]) & (up < o["most"]) & (np.linalg.norm(p - r, axis=1) * 1000 < o["most"]); new = P.copy()
    for i, d, n_ in zip(rim[m], up[m], N[m]): new[inv == i] -= n_ * (d - o["lift"][1]) / 1000
    put(j, b, q["attributes"]["POSITION"], new.astype(np.float32)); print("턱 밑의 가장자리 %d점 가운데 %d점을 목에 붙임, 가장 많이 옮긴 거리 %.2f mm" % (len(rim), m.sum(), np.linalg.norm(new - P, axis=1).max() * 1000))


def seam(j, b, o):
    """귀와 얼굴의 면이 서로 뚫고 지나가는 선을 옆에서 본 그림(z, y)에서 찾아, 그 둘레의 법선을 고르게 한다. 선에서는 두 면의 법선이 달라서 빛이 어긋난다. 색은 seamfilm.py가 게임에서 찍은 그림으로 맞춘다"""
    q0, (P, N, U), T = part(j, b, "skin"); N1 = N.copy(); c = P[T].mean(1); B = o["box"]; W = 4096; g = .0003
    for side in (1, -1):
        k = (c[:, 0] * side > B[0][0]) & (c[:, 0] * side < B[0][1]) & (c[:, 1] > B[1][0] - .006) & (c[:, 1] < B[1][1] + .006) & (c[:, 2] > B[2][0] - .008) & (c[:, 2] < B[2][1] + .008); X = texels(P, N, U, T[k], W); X = X[X[:, 5] * side > .2 * np.linalg.norm(X[:, 5:8], axis=1)]; uv = (X[:, :2] + .5) / W; pos = X[:, 2:5]
        q = np.floor((pos[:, [1, 2]] - pos[:, [1, 2]].min(0)) / g).astype(int); n = q.max(0) + 1; top = np.full(n, -9.); np.maximum.at(top, (q[:, 0], q[:, 1]), pos[:, 0] * side); out = np.nonzero(pos[:, 0] * side > maximum_filter(top, 3)[q[:, 0], q[:, 1]] - .0006)[0]; q = q[out]
        cnt = np.zeros(n); np.add.at(cnt, (q[:, 0], q[:, 1]), 1); mean = lambda v: (lambda a: (np.add.at(a, (q[:, 0], q[:, 1]), v), a / np.maximum(cnt, 1)[..., None])[1])(np.zeros(tuple(n) + (v.shape[1],))); R = mean(uv[out]); ok = cnt > 0                                                                 # 칸마다 그림의 자리
        y, z = (np.indices(n) + .5) * g + pos[:, [1, 2]].min(0)[:, None, None]; spread = np.zeros(n); np.maximum.at(spread, (q[:, 0], q[:, 1]), np.abs(uv[out] - R[q[:, 0], q[:, 1]]).max(1)); jump = spread > o["jump"]
        for a in (0, 1): d = np.abs(np.diff(R, axis=a)).max(-1) > o["jump"]; both = np.diff(ok.astype(int), axis=a) == 0; d &= both & (ok[:-1] if a == 0 else ok[:, :-1]); jump[:-1] |= d if a == 0 else False; jump[:, :-1] |= d if a == 1 else False
        jump &= (y > B[1][0]) & (y < B[1][1]) & (z > B[2][0]) & (z < B[2][1]); G = X[out, 5:8] / np.linalg.norm(X[out, 5:8], axis=1, keepdims=True); G *= (G[:, :1] * side > .5); NF = mean(G); sn = o["normal"][2] / 1000 / g; NF = gaussian_filter(NF, (sn, sn, 0)); mn = 1 - step(o["normal"][0], o["normal"][1], distance_transform_edt(~jump) * g * 1000)
        v = np.floor((P[:, [1, 2]] - pos[:, [1, 2]].min(0)) / g).astype(int); k = (v >= 0).all(1) & (v < n).all(1) & (P[:, 0] * side > 0); i = np.nonzero(k)[0]; v = v[i]; k = (mn[v[:, 0], v[:, 1]] > 0) & (P[i, 0] * side > maximum_filter(top, 5)[v[:, 0], v[:, 1]] - o["normal"][3] / 1000) & (np.linalg.norm(NF[v[:, 0], v[:, 1]], axis=1) > .05); i, v = i[k], v[k]; F = NF[v[:, 0], v[:, 1]]; F /= np.linalg.norm(F, axis=1, keepdims=True); w = mn[v[:, 0], v[:, 1]][:, None]; x = N[i] * (1 - w) + F * w; N1[i] = x / np.linalg.norm(x, axis=1, keepdims=True)
        print("쪽 %+d: 선 %d칸, 법선을 고른 점 %d" % (side, jump.sum(), len(i)))
    put(j, b, q0["attributes"]["NORMAL"], N1.astype(np.float32))


def main(cfg, src, dst):
    o = json.load(open(cfg))["ear_seam"]; os.makedirs(dst, exist_ok=True); j, b = read(os.path.join(src, "lady-swim.glb"))
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    seam(j, b, o); chin(j, b, o["chin"]); j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b); open(os.path.join(dst, "lady-swim.glb"), "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); print("저장", dst)


if __name__ == "__main__": main(*sys.argv[1:4])
