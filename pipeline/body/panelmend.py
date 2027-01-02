"""panelmend.py: 목 옆에 댄 머리카락의 판(glb.py의 panel)이 귓불 뒤에서 꺾여 불거지고, 그 위의 줄무늬가 접은 종이처럼 보이던 것을 고친다 (사용자, 01-01: 옆모습의 흠을 목록대로 고치기)

    python3 pipeline/body/panelmend.py <설정.json> <모델.glb> <나갈 glb>

판은 세로줄(텍스처의 u)과 가로줄(v)의 격자다. 세로줄마다 점의 자리를 길이를 따라 매끄럽게 이어서 꺾인 곳을 펴고, 그 둘레의 줄 사이에 줄을 하나씩 더 넣어 윤곽이 각지지 않게 한다. 그림은 바꾸지 않는다(결을 옅게 해 보았더니 정면에서 목 옆의 머리카락이 흐려졌다).
설정 panel_mend: cells [[v0, v1], ...] 왼쪽과 오른쪽 판의 칸(가로 범위는 u), u [시작, 끝], smooth 펴는 길이(m), range [아래, 아래에서 다 펴는 높이, 위에서 다 펴는 높이, 위](m), back [높이(m), 더 물리는 거리(m), 퍼지는 폭(m)],
split [시작, 끝] 줄을 더 넣는 u의 범위. 값은 Claude가 정했다
"""
import json, struct, sys
import numpy as np
from scipy.interpolate import RectBivariateSpline
from scipy.ndimage import gaussian_filter
from lashes import read, get, put

step = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))


def main(cfg, src, dst):
    o = json.load(open(cfg))["panel_mend"]; j, b = read(src); prim = next(p for m in j["meshes"] for p in m["primitives"] if j["materials"][p["material"]]["name"] == "hair"); A = prim["attributes"]; D = {k: get(j, b, i) for k, i in A.items()}; T = get(j, b, prim["indices"]).reshape(-1, 3).astype(int)
    P, U = D["POSITION"].astype(float), D["TEXCOORD_0"].astype(float); used = np.isin(np.arange(len(U)), T); new = P.copy(); grids = []; r = o["range"]
    for v0, v1 in o["cells"]:
        k = np.nonzero(used & (U[:, 0] > o["u"][0]) & (U[:, 0] < o["u"][1]) & (U[:, 1] > v0) & (U[:, 1] < v1))[0]; us = np.unique(U[k, 0].round(4)); vs = np.unique(U[k, 1].round(4)); near = lambda a, x: abs(a[:, None] - x[None]).argmin(1); iu, iv = near(U[k, 0], us), near(U[k, 1], vs)
        full = np.zeros((len(us), len(vs)), bool); G = np.zeros((len(us), len(vs), 3)); full[iu, iv] = True; G[iu, iv] = P[k]; cols = full[:20].all(0); rows = full[:, cols].all(1); R, V_ = us[rows], vs[cols]; G = G[rows][:, cols]; S = G.copy()      # 잘려 나간 아래 모서리를 뺀 고른 격자
        for c in range(G.shape[1]):
            L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(G[:, c], axis=0), axis=1))]; q = np.linspace(0, L[-1], 400); F = np.stack([np.interp(q, L, G[:, c, x]) for x in range(3)], 1); s = o["smooth"] / (q[1] - q[0]); pad = int(4 * s); E = np.concatenate([2 * F[:1] - F[pad:0:-1], F, 2 * F[-1:] - F[-2:-pad - 2:-1]]); E = np.stack([gaussian_filter(E[:, x], s) for x in range(3)], 1)[pad:-pad]; S[:, c] = np.stack([np.interp(L, q, E[:, x]) for x in range(3)], 1)
        w = step(r[0], r[1], G[..., 1]) * (1 - step(r[2], r[3], G[..., 1])); S = G + (S - G) * w[..., None]; S[..., 2] -= o["back"][1] * np.exp(-((G[..., 1] - o["back"][0]) / o["back"][2]) ** 2); ir = np.arange(len(R)); f = [RectBivariateSpline(ir, V_, S[..., x], kx=3, ky=1) for x in range(3)]; g = [RectBivariateSpline(ir, V_, G[..., x], kx=3, ky=1) for x in range(3)]
        u_ = np.interp(U[k, 0], R, ir); new[k] = P[k] + np.stack([a(u_, U[k, 1], grid=False) - c(u_, U[k, 1], grid=False) for a, c in zip(f, g)], 1); d = (new[k] - P[k]) * 100; print("판 %s: 세로 %d줄 가로 %d줄, 앞뒤로 %.1f~%.1f cm, 옆으로 %.1f~%.1f cm 옮김" % ([v0, v1], len(R), len(V_), d[:, 2].min(), d[:, 2].max(), d[:, 0].min(), d[:, 0].max())); grids.append((set(k.tolist()), R, ir, f))
    # 줄을 하나씩 더 넣는다: 줄을 건너는 모서리마다 가운데 점을 만들고, 이웃한 삼각형이 그 점을 함께 쓴다
    add = {k: [] for k in D}; mid = {}; n = len(P); tri = []
    for t in T:
        h = next((q for q in grids if int(t[0]) in q[0]), None); u = U[t, 0].round(4)
        if h is None or u.min() < o["split"][0] or u.max() > o["split"][1] or np.ptp(u) < 2e-4: tri.append(t); continue
        a = next((i for i in range(3) if abs(u[(i + 1) % 3] - u[(i + 2) % 3]) < 2e-4), None)
        if a is None: tri.append(t); continue
        p, q, s = int(t[a]), int(t[(a + 1) % 3]), int(t[(a + 2) % 3]); m = []
        for e in ((p, q), (p, s)):
            key = (min(e), max(e))
            if key not in mid:
                i, l = key; mid[key] = n + len(mid); ui = np.interp(U[[i, l], 0], h[1], h[2]).mean(); vi = U[[i, l], 1].mean(); base = np.array([x(ui, vi, grid=False) for x in h[3]])
                for c in D: add[c].append(D[c][i].astype(float) * .5 + D[c][l].astype(float) * .5 if c not in ("JOINTS_0", "WEIGHTS_0") else None)
                add["POSITION"][-1] = base; J = {}; top = float(np.iinfo(D["WEIGHTS_0"].dtype).max) if D["WEIGHTS_0"].dtype.kind != "f" else 1.
                for z in (i, l):
                    for x, y in zip(D["JOINTS_0"][z], D["WEIGHTS_0"][z]): J[int(x)] = J.get(int(x), 0) + float(y) / top / 2
                J = sorted(J.items(), key=lambda x: -x[1])[:4]; J += [(0, 0.)] * (4 - len(J)); y = np.array([x[1] for x in J]); add["JOINTS_0"][-1] = np.array([x[0] for x in J], float); add["WEIGHTS_0"][-1] = y / y.sum() * top
            m.append(mid[key])
        tri += [(p, m[0], m[1]), (m[0], q, s), (m[0], s, m[1])]
    T2 = np.array(tri); D["POSITION"] = new; E = {c: np.concatenate([D[c].astype(float), np.array(add[c])]) if add[c] else D[c].astype(float) for c in D}
    Q = E["POSITION"]; fn = np.cross(Q[T2[:, 1]] - Q[T2[:, 0]], Q[T2[:, 2]] - Q[T2[:, 0]]); N = np.zeros_like(Q); [np.add.at(N, T2[:, x], fn) for x in range(3)]; Q0 = P; f0 = np.cross(Q0[T[:, 1]] - Q0[T[:, 0]], Q0[T[:, 2]] - Q0[T[:, 0]]); N0 = np.zeros_like(Q0); [np.add.at(N0, T[:, x], f0) for x in range(3)]; unit = lambda a: a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
    old = E["NORMAL"]; N, N0 = unit(N), unit(N0); k = np.nonzero(np.linalg.norm(new - P, axis=1) > 1e-5)[0]                                                        # 법선은 면이 돌아간 만큼만 돌린다(glb.py가 옆으로 돌려 둔 몫을 지킨다)
    x = np.cross(N0[k], N[k]); c = (N0[k] * N[k]).sum(1, keepdims=True); ok = c[:, 0] > -.5; v = old[k]; v2 = v * c + np.cross(x, v) + x * (x * v).sum(1, keepdims=True) / np.maximum(1 + c, .1); old[k[ok]] = unit(v2)[ok]; old[:] = unit(old); E["NORMAL"] = old
    for c, x in E.items(): put(j, b, A[c], np.round(x) if D[c].dtype.kind != "f" else x)
    idx = j["accessors"][prim["indices"]]
    if len(E["POSITION"]) > 65535: idx["componentType"] = 5125
    put(j, b, prim["indices"], T2.reshape(-1, 1)); j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); print("저장", dst, "점 %d → %d, 면 %d → %d" % (len(P), len(Q), len(T), len(T2)))


if __name__ == "__main__": main(*sys.argv[1:4])
