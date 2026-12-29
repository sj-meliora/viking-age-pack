"""fine.py: 내보내기 직전에 몸의 일부만 잘게 나누고, 바탕 메시에 없는 뼈와 근육의 굴곡을 얹는다 (glb.py가 부른다).

바탕 메시는 어깨 둘레의 모서리가 2 cm라서 폭이 1.5 cm인 빗장뼈를 만들 수 없고, 어깨의 둥근 윤곽도 각이 졌다. 그래서 목에서 팔까지가 한 덩어리의 경사로
보여서 팔이 어깨에 붙은 방식이 부자연스러웠다(사용자, 12-28). 앞 단계(그림, 머리카락, 동작)는 점의 번호를 함께 쓰므로 메시를 나누는 일은 맨 뒤에서만 한다.

- 나누기: 상자 안의 삼각형은 모서리마다 가운데에 점을 넣어 넷으로 나눈다. 새 점은 두 끝의 법선이 만드는 곡선 위에 놓아서 윤곽이 둥글어진다.
  이웃한 삼각형은 나뉜 모서리만큼만 나눠서 틈이 없다. 목의 경계(0.1.102의 머리와 만나는 모서리)는 나누지 않는다.
- 굴곡: 이름 붙인 선(line, 살 위의 점들)을 따라 살을 법선 쪽으로 height만큼 밀거나 당긴다. 단면은 폭이 sigma인 종 모양이다. 선은 왼쪽 몸의 좌표로 적고 좌우를 똑같이 만든다.
"""
import numpy as np
from paint import normals


def weld_edges(T, src):
    """삼각형의 모서리를 점의 번호(src, UV의 이음매에서 나뉘기 전)로 묶는다: (모서리마다 번호 (m, 3), 모서리의 수, 한 번만 쓰인 모서리)"""
    E = np.sort(np.stack([src[T], src[np.roll(T, -1, 1)]], -1), -1).reshape(-1, 2)
    u, inv, cnt = np.unique(E, axis=0, return_inverse=True, return_counts=True); return inv.reshape(-1, 3), u, cnt == 1


def mix_weights(ja, wa, jb, wb):
    j = np.concatenate([ja, jb], 1); w = np.concatenate([wa, wb], 1) * 0.5
    for a in range(j.shape[1]):                                                    # 같은 뼈는 하나로 모은다
        for b in range(a):
            same = (j[:, a] == j[:, b]) & (w[:, a] > 0); w[same, b] += w[same, a]; w[same, a] = 0
    o = np.argsort(-w, 1)[:, :4]; j, w = np.take_along_axis(j, o, 1), np.take_along_axis(w, o, 1); return j, w / w.sum(1, keepdims=True)


def split(p, pick):
    """pick인 삼각형을 넷으로 나눈다. 반환: 새 메시 (p와 같은 항목)"""
    T, src, pos, nrm = p["tri"], p["src"], p["pos"], p["nrm"]; ei, u, edge1 = weld_edges(T, src)
    cut = np.zeros(len(u), bool); cut[ei[pick].reshape(-1)] = True; cut &= ~edge1
    a, b = T, np.roll(T, -1, 1); c = cut[ei]; key = np.sort(np.stack([a, b], -1), -1)[c]                                      # UV의 점의 짝마다 새 점 하나
    k, inv = np.unique(key, axis=0, return_inverse=True); n0 = len(pos); mid = -np.ones(T.shape, np.int64); mid[c] = n0 + inv.reshape(-1)
    A, B = k[:, 0], k[:, 1]; d = pos[B] - pos[A]
    m = (pos[A] + pos[B]) / 2 - ((d * nrm[A]).sum(1, keepdims=True) * nrm[A] - (d * nrm[B]).sum(1, keepdims=True) * nrm[B]) / 8
    nn = nrm[A] + nrm[B]; nn /= np.linalg.norm(nn, axis=1, keepdims=True); j, w = mix_weights(p["joints"][A], p["weights"][A], p["joints"][B], p["weights"][B])
    e = np.sort(np.stack([src[A], src[B]], -1), -1); _, si = np.unique(e, axis=0, return_inverse=True)
    out = []; s = c.sum(1)
    for t in range(len(T)):
        v, q = T[t], mid[t]
        if s[t] == 0: out.append(v); continue
        if s[t] == 3: out += [[v[0], q[0], q[2]], [q[0], v[1], q[1]], [q[2], q[1], v[2]], [q[0], q[1], q[2]]]; continue
        r = int(np.argmax(c[t])) if s[t] == 1 else int(np.argmin(c[t])); v, q = np.roll(v, -r), np.roll(q, -r)
        if s[t] == 1: out += [[v[0], q[0], v[2]], [q[0], v[1], v[2]]]               # 모서리 0만 나뉨
        else: out += [[v[0], v[1], q[1]], [v[0], q[1], q[2]], [q[2], q[1], v[2]]]   # 모서리 0만 그대로
    return {"name": p["name"], "pos": np.concatenate([pos, m]), "nrm": np.concatenate([nrm, nn]), "uv": np.concatenate([p["uv"], (p["uv"][A] + p["uv"][B]) / 2]),
            "joints": np.concatenate([p["joints"], j]), "weights": np.concatenate([p["weights"], w]), "tri": np.array(out, np.int64), "src": np.concatenate([src, src.max() + 1 + si.reshape(-1)])}


def curve(pts, step=0.002):
    """점들을 지나는 매끄러운 선(Catmull-Rom)을 step(m)마다 찍는다"""
    P = np.array(pts, float); Q = np.concatenate([[2 * P[0] - P[1]], P, [2 * P[-1] - P[-2]]]); out = []
    for i in range(1, len(Q) - 2):
        n = max(2, int(np.linalg.norm(Q[i + 1] - Q[i]) / step)); t = np.arange(n)[:, None] / n; a, b, c, d = Q[i - 1:i + 3]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.concatenate(out + [P[-1:]])


def smoothstep(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def bust(P, act, step, B, log):
    """가슴을 둥근 채로 앞으로 키운다(사용자, 12-28: "가슴 크기는 앞으로 좀 더 커져야해. 그래야 텍스처와 주름이랑 맞을 것 같아"). 가운데(center: x, z)와 둘레(reach: 안쪽, 바깥쪽, 위, 아래 m)로
    타원을 정하고, 그 안의 면을 fair번 펴서 끝의 각을 없앤 뒤 forward(m)만큼 앞으로 민다. 그냥 앞으로만 밀면 원뿔처럼 뾰족해졌다. 아래의 끝은 가슴 밑 주름이라 주름의 높이는 그대로다.
    그림은 키우기 전의 몸(shape.npz)에 칠하므로 컵과 주름의 자리는 살과 함께 움직이고 어긋나지 않는다"""
    c, r, q = B["center"], B["reach"], B["round"]; x, z = np.abs(P[:, 0]), P[:, 2]
    u = np.where(x < c[0], (x - c[0]) / r[0], (x - c[0]) / r[1]); v = np.where(z > c[1], (z - c[1]) / r[2], (z - c[1]) / r[3]); d = np.sqrt(u * u + v * v)
    front = act * np.clip((B["back"] - P[:, 1]) / 0.03, 0, 1); w = np.maximum(1 - d ** B["flat"], 0) ** (q[1] + (q[0] - q[1]) * np.clip(0.5 + v * 0.5, 0, 1)) * front      # 가장자리로 줄어드는 꼴: 위는 완만하게, 아래는 둥글게
    k = smoothstep((1 - d) / 0.35) * front; out = P.copy(); near = d < 1; y0 = P[near & (front > 0.5), 1].min()
    for _ in range(B["fair"]): out += (0.5 * k)[:, None] * step(out)
    sel = near & (front > 0.5); i = np.nonzero(sel)[0]
    for _ in range(4):                                                             # 편 만큼 들어간 끝을 되돌리고 forward만큼 더 민다
        j = i[out[i, 1].argmin()]; need = (out[j, 1] - (y0 - B["forward"])) / max(w[j], 1e-3); out[:, 1] -= w * need; out[:, 0] += np.sign(P[:, 0]) * w * need * B["out"]
    log("가슴을 앞으로 키움: 가장 앞이 %.1f → %.1f cm, 1 mm 넘게 옮긴 점 %d개" % (y0 * 100, out[i, 1].min() * 100, (np.linalg.norm(out - P, axis=1) > 0.001).sum())); return out


def fold(P, act, B, log):
    """가슴 밑의 홈을 메운다. 가슴을 둥글게 키운 뒤로 밑 주름이 갈비뼈의 면보다 9 mm 안으로 파여서, 비키니의 밑단 아래로 가슴의 밑면이 초승달처럼 비쳤다(사용자, 12-27: "브래지어 아래로 삐져나온 것처럼 보인다고").
    x마다 홈 아래에서 가장 앞으로 나온 갈비뼈의 자리(ridge: 찾는 높이)를 찾아, 그 위로는 그 면이 lean의 기울기로 이어져 가슴과 만나게 한다. 좌우의 평균을 쓴다.
    even = [아래 0, 아래 1, 위 1, 위 0](m): 메우기 전에 이 높이의 갈비뼈를 좌우의 평균으로 옮긴다. 왼쪽 갈비뼈가 1~2 mm 앞에 있어서, 메운 면과 만나는 자리가 위를 보며 낮의 빛에 흰 줄로 떴다(12-29)"""
    from scipy.interpolate import LinearNDInterpolator
    if "even" in B:
        e = B["even"]; q = (P[:, 1] < B["back"]) & (np.abs(P[:, 0]) < B["x"][1] + 0.03) & (P[:, 2] > e[0] - 0.03) & (P[:, 2] < e[3] + 0.03); other = LinearNDInterpolator(P[q][:, [0, 2]], P[q, 1])(P[:, 0] * -1, P[:, 2]); d = np.where(q & ~np.isnan(other), 0.5 * (other - P[:, 1]), 0); d = np.clip(d, -B["even_max"], B["even_max"])
        d *= smoothstep((P[:, 2] - e[0]) / (e[1] - e[0])) * smoothstep((e[3] - P[:, 2]) / (e[3] - e[2])) * smoothstep((B["x"][1] - np.abs(P[:, 0])) / (B["x"][1] - B["x"][0])); P = P.copy(); P[:, 1] += d; log("  가슴 밑의 갈비뼈를 좌우 평균으로 옮김: 최대 %.1f mm" % (np.abs(d).max() * 1000))
    a = np.abs(P[:, 0]); m = (P[:, 1] < B["back"]) & (a < B["x"][1] + 0.03) & (P[:, 2] > B["ridge"][0] - 0.03) & (P[:, 2] < B["top"] + 0.03); X = np.arange(0.0, B["x"][1] + 0.0101, 0.004); Z = np.arange(*B["ridge"], 0.0015); G = np.zeros((len(X), len(Z)))
    for g in (1, -1): h = m & (P[:, 0] * g > -0.02); G += 0.5 * LinearNDInterpolator(np.c_[P[h, 0] * g, P[h, 2]], P[h, 1])(np.stack(np.meshgrid(X, Z, indexing="ij"), -1))
    ok = ~np.isnan(G).any(1); X, G = X[ok], G[ok]; i = G.argmin(1); yr, zr = G[np.arange(len(X)), i], Z[i]; k = np.exp(-0.5 * ((X[:, None] - X[None]) / 0.008) ** 2); k /= k.sum(1, keepdims=True); yr, zr = k @ yr, k @ zr
    want = np.interp(a, X, yr) + B["lean"] * (P[:, 2] - np.interp(a, X, zr)); push = np.where(m & (P[:, 2] > np.interp(a, X, zr)) & (P[:, 2] < B["top"]), np.maximum(P[:, 1] - want, 0), 0) * smoothstep((B["x"][1] - a) / (B["x"][1] - B["x"][0]))
    push = push * smoothstep((B["deep"][1] - push) / (B["deep"][1] - B["deep"][0]))                 # 이보다 깊이 들어간 점은 홈이 아니라 옆구리의 면이다
    out = P.copy(); out[:, 1] -= push; log("  가슴 밑의 홈을 메움: 점 %d개, 최대 %.1f mm, 갈비뼈의 면 높이 %.3f~%.3f m, 나누지 않은 점 %d개" % ((push > 1e-4).sum(), push.max() * 1000, zr.min(), zr.max(), ((push > 1e-3) & ~act).sum())); return out


def slope(P, act, step, B, log):
    """목 옆에서 어깨로 내려오는 승모의 윗선을 원본의 높이(line: [x, z], m)로 내리고 좌우를 같게 한다. 윗선이 원본보다 8 mm쯤 높고 왼쪽이 오른쪽보다 7 mm 더 높아서, 가까이서 보면 승모근이 두툼해
    상체가 우람해 보였다(사용자, 12-29). 윗선에서 아래로 갈수록 덜 내려서 빗장뼈와 등은 제자리에 둔다. depth: 이 깊이(m)부터는 움직이지 않는다([앞, 등]), y: 앞과 등이 나뉘는 자리(m), x: 고치기 시작하는 자리와 끝(m), fair: 다시 고르게 펴는 횟수"""
    from scipy.interpolate import LinearNDInterpolator
    out = P.copy(); L = np.array(B["line"]); X = np.arange(B["x"][0], B["x"][3] + 1e-6, 0.004); ys = np.arange(-0.03, 0.07, 0.003); up = normals_up(P, B["tri"]); w_all = np.zeros(len(P))
    for g in (1, -1):
        a = P[:, 0] * g; m = up & (a > B["x"][0] - 0.03) & (a < B["x"][3] + 0.03) & (np.abs(P[:, 1] - 0.02) < 0.08) & (P[:, 2] > 1.3); f = LinearNDInterpolator(np.c_[a[m], P[m, 1]], P[m, 2]); top = np.array([np.nanmax(f(np.full_like(ys, x), ys)) for x in X]); k = np.exp(-0.5 * ((X[:, None] - X[None]) / 0.006) ** 2); top = (k / k.sum(1, keepdims=True)) @ top
        dz = (top - np.interp(X, L[:, 0], L[:, 1])) * smoothstep((X - B["x"][0]) / (B["x"][1] - B["x"][0])) * smoothstep((B["x"][3] - X) / (B["x"][3] - B["x"][2])); t = smoothstep((P[:, 1] - B["y"][0]) / (B["y"][1] - B["y"][0])); D = B["depth"][0] * (1 - t) + B["depth"][1] * t
        q = act & (a > B["x"][0]) & (a < B["x"][3]); w = np.where(q, smoothstep(1 - (np.interp(a, X, top) - P[:, 2]) / D), 0); out[:, 2] -= w * np.interp(a, X, dz); w_all = np.maximum(w_all, w); log("  승모의 윗선(%s): 가장 많이 내린 곳 %.1f mm, 평균 %.1f mm" % ("왼쪽" if g > 0 else "오른쪽", dz.max() * 1000, dz.mean() * 1000))
    for it in range(2 * B["fair"]): out += (0.5 if it % 2 == 0 else -0.52) * (w_all > 0.05)[:, None] * step(out)
    return out


def normals_up(P, T): f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); n = np.zeros(len(P)); [np.add.at(n, T[:, i], f[:, 2]) for i in range(3)]; return n > 0


def refine(p, F, log=print):
    n0, t0 = len(p["pos"]), len(p["tri"]); fine_src = []
    for lv in F["levels"]:
        c = p["pos"][p["tri"]].mean(1); pick = np.zeros(len(c), bool)
        for b in lv.get("boxes", []): lo, hi = np.array(b[:3]), np.array(b[3:]); q = c * [1, 1, 1]; q[:, 0] = np.abs(q[:, 0]); pick |= ((q >= lo) & (q <= hi)).all(1)
        for nm in lv.get("lines", []):
            L = curve(F["reliefs"][nm]["line"]); q = c.copy(); q[:, 0] = np.abs(q[:, 0]); pick |= np.linalg.norm(q[:, None] - L[None], axis=2).min(1) < lv["near"]
        q = p["pos"][p["tri"]]; pick &= np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 1e-8               # 한 점에 모아 둔 삼각형(몸 안쪽에 접어 넣은 가랑이의 세부)은 나누지 않는다
        small = np.linalg.norm(q - np.roll(q, 1, 1), axis=2).max(1) < lv.get("min_edge", 0.0); fine_src.append(np.unique(p["src"][p["tri"][pick & small]])); pick &= ~small                    # 이미 촘촘한 곳(젖꼭지 둘레)은 더 나누지 않지만 함께 움직인다
        p = split(p, pick)
    src, V = p["src"], p["pos"]; S, first, inv = np.unique(src, return_index=True, return_inverse=True); T = inv[p["tri"]]; P = V[first].copy(); N0 = p["nrm"][first]; N = N0.copy()
    ei, u, one = weld_edges(p["tri"], src); hold = np.isin(S, u[one]); rim = P[hold]                                                 # 머리와 만나는 경계는 움직이지 않는다
    new = np.isin(S, src[n0:]); act = np.zeros(len(S), bool); done = new[T].any(1) | np.isin(S[T], np.concatenate(fine_src)).all(1); act[T[done].reshape(-1)] = True; act[T[~done].reshape(-1)] = False; act &= ~hold      # 나뉜 곳의 안쪽 점(원래의 점도 함께)
    e = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0); e = np.concatenate([e, e[:, ::-1]]); cnt = np.bincount(e[:, 0], minlength=len(S))
    def step(P): m = np.zeros_like(P); np.add.at(m, e[:, 0], P[e[:, 1]]); return m / np.maximum(cnt, 1)[:, None] - P                     # 이웃의 가운데로 가는 거리
    if F.get("smooth"):                                                            # 바탕 메시의 울퉁불퉁한 법선이 나눈 면에 그대로 남으므로, 부피를 지키며(Taubin) 편다
        P0 = P.copy()
        for it in range(2 * F["smooth"]):
            m = step(P); P[act] += (0.5 if it % 2 == 0 else -0.52) * m[act]
        log("  나눈 곳을 고르게 폄(%d번): 옮긴 거리 최대 %.1f mm" % (F["smooth"], np.linalg.norm(P - P0, axis=1).max() * 1000)); N0 = normals(P, T)
    for B in F.get("soft", []):                                                    # 겨드랑이의 오목한 구멍과 팔 뒤의 겹주름처럼 좁은 곳만 더 편다(좌우 똑같이)
        c = np.array(B["at"]); d = np.linalg.norm((P * [1, 1, 1] - c) * [0, 1, 1] + (np.abs(P[:, :1]) - c[0]) * [1, 0, 0], axis=1); k = (smoothstep((1 - d / B["r"]) / 0.6) * act)[:, None]; P0 = P.copy()
        for _ in range(B["times"]): P = P + 0.5 * k * step(P)
        log("  좁은 곳(%.3f, %.3f, %.3f)을 더 폄: 점 %d개, 최대 %.1f mm" % (*c, (k > 0.05).sum(), np.linalg.norm(P - P0, axis=1).max() * 1000)); N0 = normals(P, T)
    if "bust" in F: P = bust(P, act.astype(float), step, F["bust"], log); N0 = normals(P, T)
    if "fold" in F: P0 = P; P = fold(P, act, F["fold"], log); D0 = np.linalg.norm(P - P0, axis=1); N0 = normals(P, T)
    if "slope" in F: P0 = P; P = slope(P, act, step, dict(F["slope"], tri=T), log); D0 = np.maximum(D0 if "fold" in F else 0, np.linalg.norm(P - P0, axis=1)); N0 = normals(P, T)
    q = P.copy(); q[:, 0] = np.abs(q[:, 0]); far = np.min(np.linalg.norm(P[:, None] - rim[None], axis=2), 1) if len(rim) else np.full(len(P), 1.0)
    D = np.zeros(len(P))
    for nm, r in F["reliefs"].items():
        L = curve(r["line"]); d = np.linalg.norm(q[:, None] - L[None], axis=2); i = d.argmin(1); s = i / (len(L) - 1); e = r.get("ends", [0.15, 0.15])
        fade = smoothstep(s / e[0] if e[0] else 1.0) * smoothstep((1 - s) / e[1] if e[1] else 1.0) if "ends" in r else 1.0
        g = r["height"] * np.exp(-0.5 * (d.min(1) / r["sigma"]) ** 2) * fade
        if "facing" in r: g = g * smoothstep(((N0 * (np.array(r["facing"]) * np.where(P[:, :1] < 0, [-1.0, 1, 1], [1.0, 1, 1]))).sum(1) + 0.1) / 0.4)        # 팔 안쪽처럼 가까이 있는 다른 면은 건드리지 않는다
        D += g; log("  굴곡 %s: 높이 %.1f mm, 폭 %.0f mm, 1 mm 넘게 옮긴 점 %d개" % (nm, r["height"] * 1000, r["sigma"] * 1000, (np.abs(g) > 0.001).sum()))
    D *= smoothstep(far / F.get("rim", 0.02)); P += N0 * D[:, None]
    Nn = normals(P, T); touched = np.zeros(len(P), bool); touched[T[new[T].any(1) | ((np.abs(D) > 1e-5) | (("fold" in F or "slope" in F) and D0 > 1e-5))[T].any(1)].reshape(-1)] = True
    N[touched & ~hold] = Nn[touched & ~hold]
    p = dict(p); p["pos"], p["nrm"] = P[inv], N[inv]
    log("몸의 일부를 잘게 나눔: 점 %d → %d, 삼각형 %d → %d, 굴곡으로 옮긴 거리 %.1f~%.1f mm" % (n0, len(p["pos"]), t0, len(p["tri"]), D.min() * 1000, D.max() * 1000))
    return p
